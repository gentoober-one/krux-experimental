"""Exercita o bytecode de backup e de QR do APK usando dados fictícios em CPython 3.11."""
import argparse
import base64
import hashlib
import importlib.util
import io
import marshal
from pathlib import Path
import sys
import tarfile
import types
from unittest.mock import Mock, patch
import zipfile
import zlib

from Crypto.Cipher import AES
from cryptography.exceptions import InvalidTag
from mnemonic import Mnemonic
from recuperar_backup_krx1 import ler_qr, recuperar


def exigir(condicao, descricao):
    if not condicao:
        raise ValueError(descricao)


def exigir_recusa(funcao, *entradas):
    try:
        funcao(*entradas)
    except (ValueError, KeyError, InvalidTag):
        return
    raise AssertionError("Uma entrada inválida foi aceita")


def carregar(pacote, nome):
    dados = pacote.extractfile(nome + ".pyc").read()
    exigir(dados[:4] == importlib.util.MAGIC_NUMBER, "Execute com a versão correspondente de CPython")
    return marshal.loads(dados[16:])


def modulo(nome, codigo, ambiente=None):
    resultado = types.ModuleType(nome)
    resultado.__dict__.update(ambiente or {})
    exec(codigo, resultado.__dict__)
    return resultado


def ensaiar(apk, hash_esperado):
    with apk.open("rb") as arquivo:
        exigir(hashlib.file_digest(arquivo, "sha256").hexdigest() == hash_esperado.lower(), "APK divergente")
    with zipfile.ZipFile(apk) as arquivo:
        with tarfile.open(fileobj=io.BytesIO(arquivo.read("assets/private.tar")), mode="r:gz") as pacote:
            codigos = {nome: carregar(pacote, nome) for nome in (
                "src/krux/backup_mnemonico", "src/krux/baseconv", "mocks/baseconv",
                "src/krux/kef", "src/krux/encryption", "src/krux/pages/encryption_ui",
                "src/krux/qr", "src/krux/bbqr", "mocks/deflate", "src/krux/pages/mnemonic_loader")}
    carteira = types.ModuleType("krux")
    carteira.__path__ = []
    paginas = types.ModuleType("krux.pages")
    paginas.__path__ = []
    class PaginaDeTeste:
        def __init__(self, contexto, *argumentos):
            self.ctx = contexto
    paginas.Page = PaginaDeTeste
    for nome in ("Menu", "MENU_CONTINUE", "ESC_KEY", "LETTERS", "UPPERCASE_LETTERS", "NUM_SPECIAL_1", "NUM_SPECIAL_2", "DIGITS"):
        setattr(paginas, nome, object())
    def valores(**atributos):
        return types.SimpleNamespace(**atributos)
    bip = Mnemonic("english")
    bip39 = valores(mnemonic_to_bytes=lambda frase: bytes(bip.to_entropy(frase)),
                    mnemonic_from_bytes=bip.to_mnemonic)
    with patch.dict(sys.modules, {
        "krux": carteira, "krux.pages": paginas, "qrcode": valores(),
        "embit": valores(bip39=bip39), "embit.bip39": bip39,
        "krux.display": valores(DEFAULT_PADDING=0, FONT_HEIGHT=8, BOTTOM_PROMPT_LINE=0),
        "krux.krux_settings": valores(t=lambda texto: texto, Settings=lambda: valores(
            encryption=valores(pbkdf2_iterations=10000,version="AES-GCM"))),
        "krux.themes": valores(theme=Mock()), "krux.settings": valores(FLASH_PATH="flash", MNEMONICS_FILE="seeds.json"),
        "krux.sd_card": valores(SDHandler=valores(PATH_STR="/sd/%s")),
        "krux.armazenamento_atomico": valores(ArmazemAtomico=Mock()),
        "ucryptolib": valores(aes=AES.new, MODE_ECB=AES.MODE_ECB, MODE_CBC=AES.MODE_CBC,
                              MODE_GCM=AES.MODE_GCM, MODE_CTR=AES.MODE_CTR),
        "uhashlib_hw": valores(pbkdf2_hmac_sha256=lambda senha,sal,n: hashlib.pbkdf2_hmac("sha256",senha,sal,n),
                               sha256=hashlib.sha256)
    }):
        for nome in ("baseconv", "backup_mnemonico", "kef", "encryption", "bbqr", "qr"):
            if nome == "encryption":
                modulo("simulacao_baseconv",codigos["mocks/baseconv"])
            item = modulo("krux."+nome,codigos["src/krux/"+nome])
            sys.modules["krux."+nome] = item
            setattr(carteira,nome,item)
        interface = modulo("krux.pages.encryption_ui",codigos["src/krux/pages/encryption_ui"])
        interface.time = valores(ticks_ms=lambda: 1, sleep_ms=lambda milissegundos: None)
        modulo("simulacao_deflate",codigos["mocks/deflate"])
        armazenamento = carteira.encryption.MnemonicStorage()
        senha = "vetor público sintético"
        rotulo = "recuperação"
        contexto = Mock()
        # As entradas físicas da interface são simuladas; cifras, codificação e caminhos do APK são reais.
        with patch.object(interface.KEFEnvelope,"__init__",lambda self,contexto: setattr(self,"ctx",contexto)), \
             patch.object(interface.KEFEnvelope,"input_label_ui",lambda self,*argumentos: setattr(self,"label",rotulo)), \
             patch.object(interface.EncryptionKey,"encryption_key",return_value=senha):
            tela = interface.EncryptMnemonic.__new__(interface.EncryptMnemonic)
            tela.ctx = contexto
            for entropia in (bytes(16), bytes(range(32))):
                frase = bip.to_mnemonic(entropia)
                contexto.wallet.key.mnemonic = frase
                dados, identificador = tela._encrypt_mnemonic_with_label()
                exigir(identificador == rotulo, "Rótulo incorreto")
                armazenamento.stored.get.return_value = {"b64_kef": base64.b64encode(dados).decode()}
                exigir(armazenamento.decrypt(senha,rotulo) == frase,"Recuperação no armazenamento")
                texto = "KRX1:" + carteira.baseconv.base_encode(dados,43)
                exigir(interface.decrypt_kef(contexto,texto) == entropia,"Recuperação pelo texto do QR")
                exigir(recuperar(ler_qr(texto),senha.encode(),rotulo) == entropia,"Recuperação independente")
                exigir(dados != carteira.backup_mnemonico.cifrar(senha,rotulo,entropia),"Sal ou nonce reutilizados")
                exigir_recusa(recuperar,dados,b"senha incorreta")
                exigir_recusa(armazenamento.decrypt,senha,"outro registro")
                for posicao in (4,6,6+len(rotulo.encode()),-29,-20,-1):
                    modificado = bytearray(dados)
                    modificado[posicao] ^= 1
                    exigir_recusa(carteira.backup_mnemonico.abrir,senha,bytes(modificado))
                    exigir_recusa(recuperar,bytes(modificado),senha.encode())
                exigir_recusa(interface.decrypt_kef,contexto,"KRX1:INVALIDO!")
                exigir_recusa(carteira.backup_mnemonico.abrir,senha,dados[:-1])

            with patch.object(interface.EncryptionKey,"encryption_key",side_effect=[senha,"outra"]):
                tela.flash_error = Mock()
                exigir(tela._encrypt_mnemonic_with_label() == (None,None),"Confirmação de senha divergente")
            # Envelope GCM-20 legado com etiqueta de quatro bytes.
            entropia = bytes(range(16))
            cifra = carteira.kef.Cipher(senha, rotulo, 10000)
            envelope = carteira.kef.wrap(rotulo,20,10000,cifra.encrypt(entropia,20,bytes(range(12))))
            registro = {"b64_kef":base64.b64encode(envelope).decode()}
            armazenamento.stored.get.return_value = registro
            frase = armazenamento.decrypt(senha,rotulo)
            exigir(frase == bip.to_mnemonic(entropia),"Leitura KEF legado")
            contexto.wallet.key.mnemonic = frase
            novo,_ = tela._encrypt_mnemonic_with_label()
            exigir(recuperar(novo,senha.encode(),rotulo) == entropia,"Migração do KEF legado")
            exigir(registro["b64_kef"] == base64.b64encode(envelope).decode(),"Backup anterior alterado")
            for versao, opcoes in carteira.kef.VERSIONS.items():
                tamanho_iv = carteira.kef.MODE_IVS.get(opcoes["mode"], 0)
                corpo = cifra.encrypt(entropia, versao, bytes(range(tamanho_iv)))
                legado = carteira.kef.wrap(rotulo, versao, 10000, corpo)
                armazenamento.stored.get.return_value = {"b64_kef":base64.b64encode(legado).decode()}
                exigir(armazenamento.decrypt(senha,rotulo) == frase, f"Falha na leitura do KEF {versao}")

        leitor = carteira.qr.QRPartParser()
        leitor.parse("p2of2 SEGUNDO")
        leitor.parse("p2of2 SEGUNDO")
        exigir_recusa(leitor.parse,"p2of2 ALTERADO")
        exigir_recusa(leitor.parse,"p1of3 PRIMEIRO")
        leitor.parse("p1of2 PRIMEIRO")
        exigir(leitor.result() == "PRIMEIROSEGUNDO","Montagem das partes")
        leitor = carteira.qr.QRPartParser()
        leitor.parse("B$HP020001")
        exigir_recusa(leitor.parse,"B$HT020102")
        exigir_recusa(leitor.parse,"B$HP02-102")
        leitor.parse("B$HP020102")
        exigir(leitor.result() == b"\x01\x02","Montagem BBQr")
        def comprimir(dados):
            compressor = zlib.compressobj(wbits=-10)
            return compressor.compress(dados)+compressor.flush()
        pequeno = comprimir(b"ficticio")
        exigir(carteira.bbqr.deflate_decompress(pequeno) == b"ficticio","DEFLATE válido")
        for invalido in (pequeno[:-1],pequeno+b"x",comprimir(bytes(4*1024*1024+1))):
            exigir_recusa(carteira.bbqr.deflate_decompress,invalido)
        classe = next(item for item in codigos["src/krux/pages/mnemonic_loader"].co_consts
                      if isinstance(item, types.CodeType) and "load_key_from_qr_code" in item.co_names)
        metodo = next(item for item in classe.co_consts if isinstance(item, types.CodeType)
                      and item.co_name == "load_key_from_qr_code")
        ler = types.FunctionType(metodo, {"__package__":"krux.pages", "FORMAT_UR":carteira.qr.FORMAT_UR,
            "WORDLIST":bip.wordlist, "MENU_CONTINUE":paginas.MENU_CONTINUE, "t":str})
        leitor = Mock()
        leitor._load_key_from_words.side_effect = lambda palavras: " ".join(palavras)
        camera = Mock()
        sys.modules["krux.pages.qr_capture"] = valores(QRCodeCapture=lambda contexto: camera)
        sys.modules["krux.pages.encryption_ui"] = interface
        for tamanho in (16,32):
            entropia = ("é" + "a" * (tamanho-2)).encode("utf-8")
            camera.qr_capture_loop.return_value = (entropia.decode(),carteira.qr.FORMAT_NONE)
            exigir(ler(leitor) == bip.to_mnemonic(entropia),"CompactSeedQR UTF-8 alterou a carteira")
        camera.qr_capture_loop.return_value = ("9999"*12,carteira.qr.FORMAT_NONE)
        exigir(ler(leitor) is paginas.MENU_CONTINUE,"Índice SeedQR inválido aceito")
    print("Backup de 12 e 24 palavras, recuperação independente, KEF-20, integridade e limites de QR aprovados.")


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("apk", type=Path)
    argumentos.add_argument("--sha256", required=True)
    opcoes = argumentos.parse_args()
    ensaiar(opcoes.apk,opcoes.sha256)
