"""Aplica as revisões do CPython aos módulos do stdlib.zip com fonte de origem comprovada."""
import argparse
import importlib.util
import io
import marshal
from pathlib import Path
import tarfile
from zipfile import ZipFile


def atualizar(apk, arquitetura, pasta, destino):
    with ZipFile(apk) as pacote:
        with tarfile.open(fileobj=io.BytesIO(pacote.read("lib/" + arquitetura + "/libpybundle.so"))) as membros:
            original = membros.extractfile("_python_bundle/stdlib.zip").read()
    preservados_android = set()
    atualizados = []
    with ZipFile(io.BytesIO(original)) as origem, ZipFile(destino, "w") as revisao:
        for item in origem.infolist():
            nome = item.filename
            dados = origem.read(item)
            fonte = nome[:-1]
            anterior = pasta / "cpython-anterior/Lib" / fonte
            nova = pasta / "cpython/Lib" / fonte
            if nome.endswith(".pyc") and anterior.is_file() and nova.is_file() and anterior.read_bytes() != nova.read_bytes():
                if dados[:4] != importlib.util.MAGIC_NUMBER:
                    raise ValueError("Interpretador incompatível com " + nome)
                codigo = marshal.loads(dados[16:])
                nivel = next((n for n in (2, 1, 0) if
                              compile(anterior.read_bytes(), codigo.co_filename, "exec", optimize=n) == codigo), None)
                if nivel is None:
                    preservados_android.add(nome)
                else:
                    novo = compile(nova.read_bytes(), fonte, "exec", optimize=nivel)
                    dados = importlib.util.MAGIC_NUMBER + bytes(12) + marshal.dumps(novo)
                    atualizados.append(nome)
            revisao.writestr(item, dados)
    if preservados_android != {"ctypes/util.pyc", "site.pyc"} or len(atualizados) != 118:
        raise ValueError("A seleção de fontes diverge da distribuição examinada")
    print(arquitetura, len(atualizados), "módulos atualizados")


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("apk", type=Path)
    argumentos.add_argument("arquitetura", choices=("arm64-v8a", "armeabi-v7a"))
    argumentos.add_argument("fontes", type=Path)
    argumentos.add_argument("saida", type=Path)
    opcoes = argumentos.parse_args()
    atualizar(opcoes.apk, opcoes.arquitetura, opcoes.fontes, opcoes.saida)
