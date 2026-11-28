"""Confere as bibliotecas e reconstrói o conteúdo Python da exp.3."""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proteger_conteudo_exp3 import recompilar

RESUMO_ORIGINAL = "f662b9d3f76e30d7785d0acc0e7d7358a595504ac9f62bcab28e5cb80b98ea28"
CHAMADA_AMBIENTE = b"print('os.environ is', os.environ)"
CHAMADA_REMOVIDA = b"#" + b" " * (len(CHAMADA_AMBIENTE) - 1)


def resumo(arquivo):
    with arquivo.open("rb") as entrada:
        return hashlib.file_digest(entrada, "sha256").hexdigest()


def conferir(original, candidato, fontes, nativas=False):
    if resumo(original) != RESUMO_ORIGINAL:
        raise ValueError("O APK original tem hash divergente.")
    with ZipFile(original) as origem, ZipFile(candidato) as revisao:
        if revisao.testzip() is not None or len(revisao.namelist()) != len(set(revisao.namelist())):
            raise ValueError("O APK de revisão contém entrada duplicada ou inválida.")
        bibliotecas = {n for n in origem.namelist() if n.startswith(("lib/arm64-v8a/", "lib/armeabi-v7a/"))}
        revisadas = {n for n in revisao.namelist() if n.startswith("lib/")}
        if nativas:
            from reconstruir_exp33 import ANTIGAS, ARQUITETURAS, artefatos, substituir_extensoes
            compiladas = {arq: artefatos(arq) for arq in ARQUITETURAS}
            for nome in ("OpenSSL.txt", "libsecp256k1.txt", "CPython.txt"):
                texto = Path(__file__).resolve().parents[1] / "licencas" / nome
                if revisao.read("assets/licencas-nativas/" + nome) != texto.read_bytes():
                    raise ValueError("Licença divergente: " + nome)
            for arq in ARQUITETURAS:
                bibliotecas -= {f"lib/{arq}/{nome}" for nome in ANTIGAS}
                bibliotecas.add(f"lib/{arq}/libkrux_secp256k1.so")
        if bibliotecas != revisadas or len(bibliotecas) != (30 if nativas else 32):
            raise ValueError("O conjunto de bibliotecas ARM diverge.")
        modificadas = []
        for nome in sorted(bibliotecas):
            depois = revisao.read(nome)
            _, arquitetura, arquivo = nome.split("/")
            if nativas and arquivo in ("libpython3.11.so", "libkrux_secp256k1.so"):
                if depois != compiladas[arquitetura][arquivo]:
                    raise ValueError("Biblioteca nativa divergente: " + nome)
                modificadas.append(nome)
                continue
            antes = origem.read(nome)
            if nativas and arquivo == "libpybundle.so":
                if depois != substituir_extensoes(antes, compiladas[arquitetura]):
                    raise ValueError("Extensões nativas divergentes: " + nome)
                modificadas.append(nome)
                continue
            if nome.endswith("/libmain.so"):
                if antes.count(CHAMADA_AMBIENTE) != 1:
                    raise ValueError("Inicializador de origem divergente: " + nome)
                if depois != antes.replace(CHAMADA_AMBIENTE, CHAMADA_REMOVIDA):
                    raise ValueError("Inicializador modificado inesperadamente: " + nome)
                modificadas.append(nome)
            elif depois != antes:
                raise ValueError("Biblioteca alterada inesperadamente: " + nome)
        with tempfile.TemporaryDirectory(prefix="krux-conferencia-") as temporaria:
            pacote = Path(temporaria) / "private.tar"
            pacote.write_bytes(origem.read("assets/private.tar"))
            recompilar(pacote, fontes, nativas=nativas)
            if pacote.read_bytes() != revisao.read("assets/private.tar"):
                raise ValueError("O conteúdo Python não corresponde à reconstrução.")
    return {
        "sha256_original": resumo(original),
        "sha256_candidato": resumo(candidato),
        "bibliotecas_arm": len(bibliotecas),
        "inicializadores_modificados": [n for n in modificadas if n.endswith("/libmain.so")],
        "arquivos_nativos_alterados": modificadas,
        "conteudo_python_reproduzido": True,
        "entradas_zip_unicas_e_crc": True,
    }


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("original", type=Path)
    argumentos.add_argument("candidato", type=Path)
    argumentos.add_argument("--fontes", type=Path, required=True)
    argumentos.add_argument("--nativas", action="store_true")
    opcoes = argumentos.parse_args()
    print(json.dumps(conferir(opcoes.original, opcoes.candidato, opcoes.fontes, opcoes.nativas),
                     indent=2, ensure_ascii=False))
