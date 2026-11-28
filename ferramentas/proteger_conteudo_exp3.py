"""Recompila somente os módulos autorizados para o CPython do APK original."""
import copy
import gzip
import hashlib
import importlib.util
import io
import marshal
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

RAIZ = Path(__file__).resolve().parents[1]
MODULOS = ("main.py", "mocks/sensor.py", "src/krux/key.py", "src/krux/pages/capture_entropy.py",
           "src/krux/pages/login.py", "src/krux/pages/mnemonic_loader.py", "src/krux/encryption.py",
           "src/krux/psbt.py", "src/krux/pages/datum_tool.py", "src/krux/pages/qr_view.py",
           "src/krux/pages/home_pages/bip85.py", "src/krux/pages/home_pages/addresses.py",
           "mocks/qrreader.py", "src/krux/pages/wallet_settings.py", "src/krux/pages/qr_capture.py",
           "src/krux/pages/encryption_ui.py", "src/krux/qr.py", "src/krux/bbqr.py", "mocks/deflate.py")
MODULOS_NOVOS = {
    "src/krux/armazenamento_atomico.py": "armazenamento_atomico_exp3.py",
    "src/krux/backup_mnemonico.py": "backup_mnemonico.py",
}


def recompilar(arquivo, fontes, nativas=False):
    if sys.version_info[:2] != (3, 11):
        raise ValueError("O APK requer o bytecode CPython 3.11")
    if hashlib.sha256(arquivo.read_bytes()).hexdigest() != "43f27e8cf7317de0db7ceae6e65547e9d379e83053586262a1a5b86ca760be47":
        raise ValueError("O conteúdo Python difere do APK de origem")
    with tempfile.TemporaryDirectory() as trabalho, tarfile.open(arquivo, "r:gz") as origem:
        pasta = Path(trabalho)
        modulos = MODULOS
        if nativas:
            modulos += tuple("vendor/embit/src/embit/util/" + nome for nome in
                             ("secp256k1.py", "ctypes_secp256k1.py"))
        for nome in modulos:
            fonte = (fontes / nome).read_bytes().replace(b"\r\n", b"\n")
            dados = origem.extractfile(nome + "c").read()
            anterior = marshal.loads(dados[16:])
            if dados[:4] != importlib.util.MAGIC_NUMBER or compile(fonte, anterior.co_filename, "exec", optimize=2) != anterior:
                raise ValueError("O fonte não reproduz o bytecode original de " + nome)
            destino = pasta / nome
            destino.parent.mkdir(exist_ok=True, parents=True)
            destino.write_bytes(fonte)
        for alteracao in ("entropia-android.patch", "persistencia-android.patch", "sessao-android.patch",
                          "transacao-android.patch", "privacidade-e-scripts.patch", "datum-sem-copia.patch",
                          "qr-binario.patch", "derivacao-bip39.patch", "alerta-de-taxa.patch",
                          "classificacao-troco.patch", "revisao-transacao.patch",
                          "modalidades-pendentes.patch", "qr-texto-unicode.patch", "backup-e-leitura-limitada.patch"):
            subprocess.run(["git", "apply", "--whitespace=nowarn", str(RAIZ / "alteracoes" / alteracao)], cwd=pasta, check=True)
        if nativas:
            subprocess.run(["git", "apply", "--whitespace=nowarn", str(RAIZ / "alteracoes/secp-nativa-android.patch")],
                           cwd=pasta, check=True)
        for nome, fonte in MODULOS_NOVOS.items():
            (pasta / nome).write_bytes((RAIZ / "alteracoes/modulos" / fonte).read_bytes())
        substituicoes = {}
        for nome in (*modulos, *MODULOS_NOVOS):
            codigo = compile((pasta / nome).read_bytes(), nome, "exec", optimize=2)
            substituicoes[nome + "c"] = importlib.util.MAGIC_NUMBER + bytes(12) + marshal.dumps(codigo)
        conteudo = io.BytesIO()
        with gzip.GzipFile(fileobj=conteudo, mode="wb", filename="", mtime=0) as comprimido:
            with tarfile.open(fileobj=comprimido, mode="w") as saida:
                for item in origem:
                    dados = substituicoes.pop(item.name, None)
                    if dados is None:
                        saida.addfile(item, origem.extractfile(item) if item.isfile() else None)
                    else:
                        modificado = copy.copy(item)
                        modificado.size = len(dados)
                        saida.addfile(modificado, io.BytesIO(dados))
                if set(substituicoes) != {nome + "c" for nome in MODULOS_NOVOS}:
                    raise ValueError("Conjunto de módulos inesperado")
                for nome, dados in substituicoes.items():
                    novo = tarfile.TarInfo(nome)
                    novo.size = len(dados)
                    saida.addfile(novo, io.BytesIO(dados))
    arquivo.write_bytes(conteudo.getvalue())


def proteger_arquivo(arquivo, nativas=False):
    fontes = os.environ.get("KRUX_FONTES")
    if not fontes:
        raise ValueError("Defina KRUX_FONTES para a tag 26.06.beta1.A_02")
    interpretador = os.environ.get("KRUX_PYTHON311", sys.executable)
    ambiente = dict(os.environ, PYTHONHASHSEED="0")
    argumentos = ["--nativas"] if nativas else []
    subprocess.run([interpretador, str(Path(__file__).resolve()), str(arquivo), fontes, *argumentos], env=ambiente, check=True)


if __name__ == "__main__":
    recompilar(Path(sys.argv[1]), Path(sys.argv[2]), "--nativas" in sys.argv[3:])
