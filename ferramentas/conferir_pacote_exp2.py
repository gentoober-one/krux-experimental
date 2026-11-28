"""Confere o TAR, as bibliotecas ARM e o ciclo de sessão no bytecode CPython 3.11."""
import argparse
import hashlib
import io
import json
import marshal
from pathlib import Path
import tarfile
from types import CodeType, FunctionType, SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile


def inventariar(conteudo):
    with tarfile.open(fileobj=io.BytesIO(conteudo), mode="r:gz") as pacote:
        itens = pacote.getmembers()
        if len(itens) != len({item.name for item in itens}):
            raise ValueError("Entrada TAR duplicada")
        return {item.name: (hashlib.sha256(pacote.extractfile(item).read()).hexdigest()
                            if item.isfile() else item.type.hex()) for item in itens}


def metodo(codigo, nome, ambiente):
    classe, funcao = nome.split(".")
    bloco = next(item for item in codigo.co_consts if isinstance(item, CodeType) and item.co_name == classe)
    corpo = next(item for item in bloco.co_consts if isinstance(item, CodeType) and item.co_name == funcao)
    return FunctionType(corpo, ambiente)


def conferir_sessao(conteudo):
    with tarfile.open(fileobj=io.BytesIO(conteudo), mode="r:gz") as pacote:
        codigo = marshal.loads(pacote.extractfile("main.pyc").read()[16:])
    relogio = Mock()
    relogio.monotonic.return_value = 1000
    modulo = SimpleNamespace(shutdown_time=60)
    importar = __import__
    def importar_teste(nome, *argumentos_extras):
        if nome == "src.krux.auto_shutdown":
            return SimpleNamespace(auto_shutdown=modulo)
        return importar(nome, *argumentos_extras)
    import builtins
    ambiente = {"time": relogio, "platform": "android",
                "__builtins__": {**vars(builtins), "__import__": importar_teste}}
    janela = SimpleNamespace(ultimo_toque=941, stop=False, encerrar_sessao=Mock())
    verificar = metodo(codigo, "RootWidget.shut_down_monitor", ambiente)
    verificar(janela, 1)
    janela.encerrar_sessao.assert_not_called()
    relogio.monotonic.return_value = 1001
    verificar(janela, 1)
    janela.encerrar_sessao.assert_called_once()
    tocar = metodo(codigo, "RootWidget.registrar_atividade", ambiente)
    tocar(janela, None, "begin", SimpleNamespace(is_touch=True))
    assert janela.ultimo_toque == 1001
    janela.encerrar_sessao.reset_mock()
    verificar(janela, 1)
    janela.encerrar_sessao.assert_not_called()


def principal():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("original", type=Path)
    argumentos.add_argument("experimental", type=Path)
    opcoes = argumentos.parse_args()
    with ZipFile(opcoes.original) as antigo, ZipFile(opcoes.experimental) as novo:
        assert novo.testzip() is None
        assert len(novo.namelist()) == len(set(novo.namelist()))
        nomes = {n for n in novo.namelist() if n.startswith("lib/")}
        arm = {n for n in antigo.namelist() if n.startswith(("lib/arm64-v8a/", "lib/armeabi-v7a/"))}
        assert nomes == arm and len(arm) == 32
        assert all(novo.read(n) == antigo.read(n) for n in arm)
        conteudo = novo.read("assets/private.tar")
        antes = inventariar(antigo.read("assets/private.tar"))
        depois = inventariar(conteudo)
        esperados = {"main.pyc", "mocks/sensor.pyc", "src/krux/key.pyc", "src/krux/encryption.pyc",
                     "src/krux/psbt.pyc", "src/krux/pages/capture_entropy.pyc", "src/krux/pages/login.pyc",
                     "src/krux/pages/mnemonic_loader.pyc"}
        alterados = {n for n in antes if antes[n] != depois[n]}
        novos = depois.keys() - antes.keys()
        assert alterados == esperados and novos == {"src/krux/armazenamento_atomico.pyc"}
        conferir_sessao(conteudo)
    print(json.dumps({"sha256": hashlib.sha256(opcoes.experimental.read_bytes()).hexdigest(),
                      "bibliotecas_e_pacotes_arm_identicos": len(arm), "itens_tar_anterior": len(antes),
                      "itens_tar_experimental": len(depois), "modulos_alterados": sorted(alterados),
                      "modulos_novos": sorted(novos), "limiar_de_inatividade_e_toque_no_bytecode": "aprovado"},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    principal()
