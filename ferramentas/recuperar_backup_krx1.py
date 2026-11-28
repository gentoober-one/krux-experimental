"""Recupera um backup KRX1 em um terminal local. Requer cryptography e mnemonic."""
import argparse
import base64
import getpass
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ALFABETO = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ$*+-./:"


def ler_qr(texto):
    if not texto.startswith("KRX1:") or not 5 < len(texto) <= 645:
        raise ValueError("QR KRX1 inválido")
    numero = 0
    for caractere in texto[5:]:
        numero = numero * 43 + ALFABETO.index(caractere)
    if texto[5] == ALFABETO[0]:
        raise ValueError("Representação base43 inválida")
    return numero.to_bytes((numero.bit_length() + 7) // 8, "big")


def recuperar(dados, senha, rotulo=None):
    if len(dados) < 6 or dados[:5] != bytes.fromhex("fd4b525801"):
        raise ValueError("Cabeçalho desconhecido")
    fim_rotulo = 6 + dados[5]
    inicio_corpo = fim_rotulo + 28
    if dados[5] > 252 or len(dados) - inicio_corpo not in (32, 48):
        raise ValueError("Tamanho incorreto")
    if rotulo is not None and rotulo.encode("utf-8") != dados[6:fim_rotulo]:
        raise ValueError("Rótulo do arquivo divergente")
    sal = dados[fim_rotulo:fim_rotulo + 16]
    nonce = dados[fim_rotulo + 16:inicio_corpo]
    chave = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=sal,
                       iterations=600_000).derive(senha)
    return AESGCM(chave).decrypt(nonce, dados[inicio_corpo:], dados[:inicio_corpo])


def sem_duplicatas(pares):
    resultado = {}
    for nome, valor in pares:
        if nome in resultado:
            raise ValueError("Chave duplicada no JSON")
        resultado[nome] = valor
    return resultado


def principal():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("arquivo", type=Path, help="QR em texto ou arquivo JSON de registros")
    argumentos.add_argument("--rotulo", help="Registro a recuperar no JSON")
    argumentos.add_argument("--arquivo-senha", type=Path, help="Bytes exatos da senha usada por QR")
    argumentos.add_argument("--mostrar-palavras", action="store_true",
                            help="Exibe a frase recuperada neste terminal")
    opcoes = argumentos.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        argumentos.error("Use um terminal interativo local")
    with opcoes.arquivo.open("rb") as arquivo:
        conteudo = arquivo.read(8 * 1024 * 1024 + 1)
    if len(conteudo) > 8 * 1024 * 1024:
        raise ValueError("Arquivo muito grande")
    texto = conteudo.decode("utf-8").strip()
    if opcoes.rotulo is None:
        dados = ler_qr(texto)
    else:
        registros = json.loads(texto, object_pairs_hook=sem_duplicatas)
        dados = base64.b64decode(registros[opcoes.rotulo]["b64_kef"], validate=True)
    if opcoes.arquivo_senha is None:
        senha = getpass.getpass("Senha do backup: ").encode("utf-8")
    else:
        with opcoes.arquivo_senha.open("rb") as arquivo:
            senha = arquivo.read(801)
        if not 1 <= len(senha) <= 800:
            raise ValueError("Comprimento da senha inválido")
    entropia = recuperar(dados, senha, opcoes.rotulo)
    if opcoes.mostrar_palavras:
        from mnemonic import Mnemonic
        print(Mnemonic("english").to_mnemonic(entropia))
    else:
        print("Backup autenticado com sucesso.")


if __name__ == "__main__":
    from cryptography.exceptions import InvalidTag
    try:
        principal()
    except (InvalidTag, KeyError, ValueError, TypeError, OSError):
        sys.exit("Falha ao recuperar. Confira o arquivo, o rótulo e a senha.")
