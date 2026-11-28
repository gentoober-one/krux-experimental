"""Reconstrói a exp.3.3 com as bibliotecas ARM conferidas por SHA-256."""
import copy
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
from reconstruir import RAIZ, principal
from reconstruir_exp3 import preparar, trocar_unico

ARQUITETURAS = ("arm64-v8a", "armeabi-v7a")
EXTENSOES = ("_hashlib.cpython-311.so", "_ssl.cpython-311.so")
NATIVAS = ("libpython3.11.so", "libkrux_secp256k1.so", "stdlib.zip", *EXTENSOES)
ANTIGAS = ("libcrypto1.1.so", "libssl1.1.so")


def artefatos(arquitetura):
    registros = json.loads((RAIZ / "metadados/nativas-exp33.json").read_text("utf-8"))
    pasta = Path(os.environ["KRUX_NATIVAS"]) / arquitetura
    esperados = registros[arquitetura]
    if set(esperados) != set(NATIVAS):
        raise ValueError("Relação de bibliotecas divergente")
    dados = {}
    for nome, esperado in esperados.items():
        dados[nome] = (pasta / nome).read_bytes()
        if hashlib.sha256(dados[nome]).hexdigest() != esperado:
            raise ValueError(f"Biblioteca divergente em {arquitetura}/{nome}")
    return dados


def substituir_extensoes(original, arquivos):
    saida = io.BytesIO()
    esperados = {"_python_bundle/modules/" + nome: arquivos[nome] for nome in EXTENSOES}
    esperados["_python_bundle/stdlib.zip"] = arquivos["stdlib.zip"]
    with tarfile.open(fileobj=io.BytesIO(original), mode="r:gz") as entrada:
        with gzip.GzipFile(fileobj=saida, mode="wb", filename="", compresslevel=6, mtime=0) as comprimido:
            with tarfile.open(fileobj=comprimido, mode="w") as destino:
                nomes = set()
                for membro in entrada:
                    if membro.name in nomes:
                        raise ValueError("Nome repetido no pacote Python")
                    nomes.add(membro.name)
                    if membro.name in esperados:
                        conteudo = esperados.pop(membro.name)
                        novo = copy.copy(membro)
                        novo.size = len(conteudo)
                        destino.addfile(novo, io.BytesIO(conteudo))
                    else:
                        destino.addfile(membro, entrada.extractfile(membro) if membro.isfile() else None)
    if esperados:
        raise ValueError("Extensão Python ausente")
    return saida.getvalue()


def construir(pasta):
    preparar(pasta, nativas=True)
    licencas = pasta / "assets/licencas-nativas"
    licencas.mkdir()
    for nome in ("OpenSSL.txt", "libsecp256k1.txt", "CPython.txt"):
        (licencas / nome).write_bytes((RAIZ / "licencas" / nome).read_bytes())
    for arquitetura in ARQUITETURAS:
        bibliotecas = pasta / "lib" / arquitetura
        dados = artefatos(arquitetura)
        for nome in ANTIGAS:
            (bibliotecas / nome).unlink()
        for nome in ("libpython3.11.so", "libkrux_secp256k1.so"):
            (bibliotecas / nome).write_bytes(dados[nome])
        pacote = bibliotecas / "libpybundle.so"
        pacote.write_bytes(substituir_extensoes(pacote.read_bytes(), dados))
    arquivo = pasta / "apktool.yml"
    texto = trocar_unico(arquivo.read_text("utf-8"), "1024260605", "1024260606")
    arquivo.write_text(trocar_unico(texto, "26.06.0-exp.3.2", "26.06.0-exp.3.3"), "utf-8")


if __name__ == "__main__":
    principal(construir, extrair_codigo=True, normalizar=True)
