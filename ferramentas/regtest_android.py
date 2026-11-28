"""Confere o núcleo do APK no AVD de laboratório com Bitcoin Core em regtest."""
import argparse
import base64
import hashlib
import importlib.util
import io
import json
import marshal
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time
from xml.etree import ElementTree

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils
from recuperar_backup_krx1 import recuperar
from testar_regtest import executar

PACOTE = "local.krux.ensaio.nucleo"


def comando(*argumentos, ambiente=None):
    processo = subprocess.run(list(map(str, argumentos)), capture_output=True, env=ambiente, timeout=240)
    if processo.returncode:
        raise RuntimeError((processo.stderr or processo.stdout).decode("utf-8", "replace")[-1500:])
    return processo.stdout.decode("utf-8", "replace").strip()


def preparar_entrada(arquivo, transacao, etiqueta):
    base64.b64decode(transacao, validate=True)
    modelo = (Path(__file__).parent / "entrada_regtest_android.py").read_text("utf-8")
    modelo = modelo.replace("KRXEnsaio", etiqueta).replace("PSBT_PUBLICA_REGTEST", transacao)
    codigo = compile(modelo, "ensaio_krux.py", "exec", optimize=0)
    modulo = importlib.util.MAGIC_NUMBER + bytes(12) + marshal.dumps(codigo)
    memoria = io.BytesIO()
    quantidade = 0
    with tarfile.open(arquivo, "r:gz") as entrada, tarfile.open(fileobj=memoria, mode="w:gz") as saida:
        for item in entrada:
            if item.name == "main.pyc":
                item.size = len(modulo)
                saida.addfile(item, io.BytesIO(modulo))
                quantidade += 1
            else:
                saida.addfile(item, entrada.extractfile(item) if item.isfile() else None)
    if quantidade != 1:
        raise ValueError("Ponto de entrada divergente")
    arquivo.write_bytes(memoria.getvalue())


def construir_sonda(opcoes, pasta, transacao, etiqueta):
    destino = pasta / "decodificado"
    ferramenta = ("java", "-jar", opcoes.apktool)
    comando(*ferramenta, "d", "-s", "-p", pasta / "framework", "-o", destino, opcoes.apk)
    caminho = destino / "AndroidManifest.xml"
    documento = ElementTree.parse(caminho)
    manifesto = documento.getroot()
    original = manifesto.get("package")
    if original != "selfcustody.github.io.krux.experimental":
        raise ValueError("Identificador de origem divergente")
    manifesto.set("package", PACOTE)
    chave = "{http://schemas.android.com/apk/res/android}authorities"
    for provedor in manifesto.findall("application/provider"):
        provedor.set(chave, provedor.get(chave).replace(original, PACOTE))
    documento.write(caminho, encoding="utf-8", xml_declaration=True)
    preparar_entrada(destino / "assets/private.tar", transacao, etiqueta)
    apk = pasta / "ensaio.apk"
    alinhado = pasta / "alinhado.apk"
    comando(*ferramenta, "b", "-p", pasta / "framework", "-o", apk, destino)
    comando(opcoes.zipalign, "-P", "16", "4", apk, alinhado)
    ambiente = dict(os.environ, SENHA_EFEMERA=secrets.token_urlsafe(32))
    chave = pasta / "efemera.p12"
    comando(opcoes.keytool, "-genkeypair", "-alias", "ensaio", "-dname", "CN=Ensaio local", "-keyalg", "RSA",
            "-validity", "2", "-keystore", chave, "-storepass:env", "SENHA_EFEMERA", ambiente=ambiente)
    comando("java", "-jar", opcoes.apksigner, "sign", "--ks", chave, "--ks-pass", "env:SENHA_EFEMERA",
            "--v4-signing-enabled", "false", alinhado, ambiente=ambiente)
    return alinhado


def aguardar_resultado(adb, etiqueta):
    limite = time.monotonic() + 180
    iniciou = False
    while time.monotonic() < limite:
        linhas = comando(*adb, "logcat", "-d", "-v", "raw", "-s", etiqueta + ":I")
        if "FALHA" in linhas:
            raise RuntimeError(linhas)
        if "RESULTADO " in linhas:
            return json.loads(linhas.split("RESULTADO ", 1)[1].splitlines()[0])
        processo = subprocess.run([*map(str, adb), "shell", "pidof", PACOTE], capture_output=True, timeout=10)
        if iniciou and processo.returncode == 1:
            raise RuntimeError("O processo Android encerrou antes de concluir o ensaio")
        iniciou = iniciou or processo.returncode == 0
        time.sleep(1)
    raise TimeoutError("O Android não entregou o resultado da sonda")


def ensaiar(opcoes, transacao, quantidade):
    adb = (opcoes.adb, "-s", opcoes.serial)
    if comando(*adb, "shell", "getprop", "ro.kernel.qemu") != "1":
        raise ValueError("Este executor requer um emulador")
    if opcoes.avd not in comando(*adb, "emu", "avd", "name").splitlines():
        raise ValueError("Emulador divergente do ambiente de testes indicado")
    if comando(*adb, "shell", "pm", "list", "packages", PACOTE):
        raise ValueError("Já existe uma sonda instalada no ambiente de testes")
    api = int(comando(*adb, "shell", "getprop", "ro.build.version.sdk"))
    if api >= 30:
        comando(*adb, "shell", "cmd", "connectivity", "airplane-mode", "enable")
    else:
        comando(*adb, "shell", "settings", "put", "global", "airplane_mode_on", "1")
        comando(*adb, "shell", "am", "broadcast", "-a", "android.intent.action.AIRPLANE_MODE", "--ez", "state", "true")
        comando(*adb, "shell", "svc", "data", "disable")
    comando(*adb, "shell", "svc", "wifi", "disable")
    if comando(*adb, "shell", "settings", "get", "global", "airplane_mode_on") != "1":
        raise ValueError("Modo avião indisponível")
    etiqueta = "KRX" + secrets.token_hex(5)
    with tempfile.TemporaryDirectory() as temporaria:
        apk = construir_sonda(opcoes, Path(temporaria), transacao, etiqueta)
        comando(*adb, "install", "--no-incremental", "--abi", opcoes.abi, apk)
        try:
            comando(*adb, "shell", "am", "start", "-W", "-n", PACOTE + "/org.kivy.android.PythonActivity")
            dados = aguardar_resultado(adb, etiqueta)
        finally:
            try:
                comando(*adb, "shell", "am", "force-stop", PACOTE)
            finally:
                comando(*adb, "uninstall", PACOTE)
    if dados["bits"] != {"arm64-v8a": 64, "armeabi-v7a": 32}[opcoes.abi]:
        raise ValueError("ABI efetiva divergente")
    if recuperar(bytes.fromhex(dados.pop("backup")), b"Vetor de ensaio KRX1", "ensaio") != bytes(range(16)):
        raise ValueError("A recuperação independente do backup divergiu")
    resumo_mensagem = hashlib.sha256(b"Krux Android - vetor publico sem transacao").digest()
    publica = ec.derive_private_key(1, ec.SECP256K1()).public_key()
    publica.verify(bytes.fromhex(dados.pop("assinatura_der")), resumo_mensagem, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
    assinada = dados.pop("psbt")
    cpu = comando(*adb, "shell", "getprop", "ro.product.cpu.abi")
    dados.update(ambiente=f"AVD Android API {api}, sistema {cpu}, processo {opcoes.abi}", backup_independente=True,
                 assinatura_de_vetor_independente=True, apk_base_sha256=opcoes.sha256)
    arquivo = opcoes.saida.parent / ("nucleo-" + opcoes.abi + "-" + str(quantidade) + ".json")
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return assinada, dados["backend"] + " / " + opcoes.abi


if __name__ == "__main__":
    if sys.version_info[:2] != (3, 11):
        raise SystemExit("Use CPython 3.11")
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("apk", type=Path)
    for nome in ("adb", "apktool", "apksigner", "zipalign", "keytool", "bitcoind", "bitcoin-cli", "pacote-core", "saida"):
        argumentos.add_argument("--" + nome, required=True, type=Path)
    for nome in ("serial", "avd", "sha256"):
        argumentos.add_argument("--" + nome, required=True)
    argumentos.add_argument("--abi", required=True, choices=("armeabi-v7a", "arm64-v8a"))
    opcoes = argumentos.parse_args()
    resultado = executar(opcoes, lambda transacao, quantidade: ensaiar(opcoes, transacao, quantidade))
    opcoes.saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("Bitcoin Core aceitou as duas transações assinadas no Android", opcoes.abi)
