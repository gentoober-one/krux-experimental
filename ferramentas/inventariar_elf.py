"""Inventário das bibliotecas ELF ARM do APK. Requer pyelftools."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
from zipfile import ZipFile
from elftools.elf.elffile import ELFFile


def descrever(nome, dados):
    elf = ELFFile(io.BytesIO(dados))
    dinamica = elf.get_section_by_name(".dynamic")
    dependencias = sorted(t.needed for t in dinamica.iter_tags("DT_NEEDED")) if dinamica else []
    identificacoes = sorted(item_bruto.decode("ascii") for item_bruto in set(
        re.findall(rb"OpenSSL [0-9]+\.[0-9]+\.[0-9]+[a-z]*(?= )", dados)))
    return {"arquivo":nome, "sha256":hashlib.sha256(dados).hexdigest(),
            "maquina":elf.header.e_machine, "necessarias":dependencias,
            "alinhamento_minimo_load": min(s["p_align"] for s in elf.iter_segments(type="PT_LOAD")),
            "identificacoes_openssl":identificacoes}


def inventariar(apk):
    inventario=[]
    with ZipFile(apk) as pacote:
        for nome in sorted(n for n in pacote.namelist() if n.startswith("lib/") and n.endswith(".so")):
            dados=pacote.read(nome)
            if dados.startswith(b"\x7fELF"):
                inventario.append(descrever(nome,dados))
            elif nome.endswith("/libpybundle.so"):
                with tarfile.open(fileobj=io.BytesIO(dados),mode="r:*") as extensoes:
                    for membro in extensoes:
                        if membro.isfile() and membro.name.endswith(".so"):
                            conteudo=extensoes.extractfile(membro).read()
                            if conteudo.startswith(b"\x7fELF"):
                                inventario.append(descrever(nome+"!/"+membro.name,conteudo))
    return inventario


if __name__ == "__main__":
    argumentos=argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("apk",type=Path)
    argumentos.add_argument("saida",type=Path)
    opcoes=argumentos.parse_args()
    with opcoes.apk.open("rb") as entrada:
        resumo=hashlib.file_digest(entrada,"sha256").hexdigest()
    itens=inventariar(opcoes.apk)
    opcoes.saida.write_text(json.dumps({"apk_sha256":resumo,"bibliotecas":itens},indent=2)+"\n",encoding="utf-8")
    print(f"{len(itens)} bibliotecas ELF inventariadas")
