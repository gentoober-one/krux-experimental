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


def conferir(original, candidato, fontes):
    if resumo(original) != RESUMO_ORIGINAL:
        raise ValueError("O APK original tem hash divergente.")
    with ZipFile(original) as origem, ZipFile(candidato) as revisao:
        if revisao.testzip() is not None or len(revisao.namelist()) != len(set(revisao.namelist())):
            raise ValueError("O APK de revisão contém entrada duplicada ou inválida.")
        bibliotecas = {n for n in origem.namelist() if n.startswith(("lib/arm64-v8a/", "lib/armeabi-v7a/"))}
        revisadas = {n for n in revisao.namelist() if n.startswith("lib/")}
        if bibliotecas != revisadas or len(bibliotecas) != 32:
            raise ValueError("O conjunto de bibliotecas ARM diverge.")
        modificadas = []
        for nome in sorted(bibliotecas):
            antes = origem.read(nome)
            depois = revisao.read(nome)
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
            recompilar(pacote, fontes)
            if pacote.read_bytes() != revisao.read("assets/private.tar"):
                raise ValueError("O conteúdo Python não corresponde à reconstrução.")
    return {
        "sha256_original": resumo(original),
        "sha256_candidato": resumo(candidato),
        "bibliotecas_arm": len(bibliotecas),
        "inicializadores_modificados": modificadas,
        "conteudo_python_reproduzido": True,
        "entradas_zip_unicas_e_crc": True,
    }


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("original", type=Path)
    argumentos.add_argument("candidato", type=Path)
    argumentos.add_argument("--fontes", type=Path, required=True)
    opcoes = argumentos.parse_args()
    print(json.dumps(conferir(opcoes.original, opcoes.candidato, opcoes.fontes),
                     indent=2, ensure_ascii=False))
