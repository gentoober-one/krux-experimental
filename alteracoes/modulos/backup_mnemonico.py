"""Formato de backup de mnemônicos da Krux Experimental para Android."""
import hashlib
import os

from Crypto.Cipher import AES

MARCA = b"\xfdKRX"
VERSAO = 1
ITERACOES = 600_000
TAMANHO_SAL = 16
TAMANHO_NONCE = 12
TAMANHO_ETIQUETA = 16


def _cabecalho(rotulo):
    if isinstance(rotulo, str):
        rotulo = rotulo.encode("utf-8")
    if not isinstance(rotulo, bytes) or len(rotulo) > 252:
        raise ValueError("Rótulo inválido")
    return MARCA + bytes((VERSAO, len(rotulo))) + rotulo


def _cifra(senha, sal, nonce, cabecalho):
    if isinstance(senha, str):
        senha = senha.encode("utf-8")
    if not isinstance(senha, bytes) or not senha:
        raise ValueError("Senha vazia ou inválida")
    chave = hashlib.pbkdf2_hmac("sha256", senha, sal, ITERACOES, dklen=32)
    cifra = AES.new(chave, AES.MODE_GCM, nonce=nonce, mac_len=TAMANHO_ETIQUETA)
    cifra.update(cabecalho)
    return cifra


def cifrar(senha, rotulo, entropia):
    if not isinstance(entropia, bytes) or len(entropia) not in (16, 32):
        raise ValueError("Esperada entropia de 12 ou 24 palavras")
    sal = os.urandom(TAMANHO_SAL)
    nonce = os.urandom(TAMANHO_NONCE)
    cabecalho = _cabecalho(rotulo) + sal + nonce
    cifra = _cifra(senha, sal, nonce, cabecalho)
    corpo, etiqueta = cifra.encrypt_and_digest(entropia)
    return cabecalho + corpo + etiqueta


def examinar(dados):
    if not isinstance(dados, bytes) or len(dados) < 6 or dados[:4] != MARCA:
        raise ValueError("Cabeçalho do backup inválido")
    if dados[4] != VERSAO:
        raise ValueError("Versão de backup desconhecida")
    fim = 6 + dados[5]
    inicio_corpo = fim + TAMANHO_SAL + TAMANHO_NONCE
    if dados[5] > 252 or len(dados) - inicio_corpo - TAMANHO_ETIQUETA not in (16, 32):
        raise ValueError("Comprimento do backup inválido")
    return dados[6:fim], inicio_corpo


def abrir(senha, dados, rotulo_esperado=None):
    rotulo, inicio = examinar(dados)
    if rotulo_esperado is not None and rotulo != rotulo_esperado.encode("utf-8"):
        raise ValueError("O rótulo do registro difere do backup")
    nonce = dados[inicio-TAMANHO_NONCE:inicio]
    sal = dados[inicio-TAMANHO_NONCE-TAMANHO_SAL:inicio-TAMANHO_NONCE]
    cifra = _cifra(senha, sal, nonce, dados[:inicio])
    return cifra.decrypt_and_verify(dados[inicio:-TAMANHO_ETIQUETA], dados[-TAMANHO_ETIQUETA:])
