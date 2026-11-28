"""Ponto de entrada exclusivo do APK de ensaio no emulador descartável."""
import json
import sys
import time
import traceback
sys.path.extend(["./src", "./vendor/embit/src"])
from jnius import autoclass

def reler_qr_assinado(conteudo):
    from krux.qr import to_qr_codes, get_size, QRPartParser, FORMAT_PMOFN
    from mocks.qrreader import QRReader
    from types import SimpleNamespace
    leitor = QRPartParser()
    fluxo = to_qr_codes(conteudo, 49, FORMAT_PMOFN)
    branco = bytes((255, 255, 255, 255))
    preto = bytes((0, 0, 0, 255))
    decodificacao_ms = []
    for matriz, total in fluxo:
        if not 1 <= total <= 50:
            raise ValueError("Quantidade de quadros fora do ensaio")
        lado = get_size(matriz)
        escala = 4
        largura = (lado + 8) * escala
        margem = branco * (largura * escala * 4)
        linhas = [margem]
        for y in range(lado):
            linha = bytearray(branco * (4 * escala))
            for x in range(lado):
                indice = y * lado + x
                cor = preto if matriz[indice // 8] & (1 << (indice % 8)) else branco
                linha.extend(cor * escala)
            linha.extend(branco * (4 * escala))
            linhas.append(bytes(linha) * escala)
        linhas.append(margem)
        pixels = b"".join(linhas)
        achados = []
        camera = SimpleNamespace(make_thread_safe=lambda codigos, _: achados.extend(codigos))
        inicio = time.monotonic()
        QRReader.analyze_pixels_callback(camera, pixels, (largura, largura), None, None, False)
        decodificacao_ms.append(round((time.monotonic() - inicio) * 1000))
        if len(achados) != 1:
            raise ValueError("Quadro da assinatura ilegível")
        leitor.parse(achados[0].payload())
        if len(decodificacao_ms) == total:
            assert leitor.is_complete()
            return leitor.result(), decodificacao_ms

jornal = autoclass("android.util.Log")
try:
    from embit import ec
    from krux import backup_mnemonico
    inicio = time.monotonic()
    entropia = bytes(range(16))
    senha = b"Vetor de ensaio KRX1"
    dados = backup_mnemonico.cifrar(senha, "ensaio", entropia)
    assert backup_mnemonico.abrir(senha,dados,"ensaio") == entropia
    duracao = round((time.monotonic()-inicio)*1000)
    for incorreto in (dados[:-1], dados[:-1] + bytes([dados[-1] ^ 1])):
        try:
            backup_mnemonico.abrir(senha,incorreto)
        except ValueError:
            continue
        raise RuntimeError("Integridade não conferida")
    from hashlib import sha256
    chave = ec.PrivateKey((1).to_bytes(32,"big"))
    resumo_mensagem = sha256(b"Krux Android - vetor publico sem transacao").digest()
    assinatura = chave.sign(resumo_mensagem).serialize()
    resultado = {"backend": ec.secp256k1.ecdsa_sign.__module__,
                 "backup": dados.hex(), "assinatura_der": assinatura.hex(), "ciclo_backup_ms": duracao}
    import ssl, _hashlib, hashlib, base64
    import mocks.load_mocks
    from krux.key import Key, TYPE_SINGLESIG
    from krux.wallet import Wallet
    from krux.psbt import PSBTSigner, SPEND, CHANGE
    from embit.networks import NETWORKS
    assert ssl.OPENSSL_VERSION.startswith("OpenSSL 3.5.9 ") and sys.version_info[:3] == (3, 11, 18)
    assert ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).check_hostname
    assert _hashlib.pbkdf2_hmac("sha256",b"password",b"salt",1).hex() == "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b"
    assert _hashlib.new("ripemd160",b"").hexdigest() == "9c1185a5c5e9fc54612808977ee8f548b2258d31"
    assert resultado["backend"] == "embit.util.ctypes_secp256k1"
    assert "embit.util.py_secp256k1" not in sys.modules
    carteira = Wallet(Key("abandon "*11+"about", TYPE_SINGLESIG, NETWORKS["regtest"]))
    entrada = base64.b64decode("PSBT_PUBLICA_REGTEST")
    assinador = PSBTSigner(carteira, entrada, 1)
    assinador.outputs()
    tipos = [assinador._classify_output(assinador.policy, item) for item in assinador.psbt.outputs]
    assert tipos == [SPEND, CHANGE]
    inicio = time.monotonic()
    assinador.sign()
    duracao_assinatura = round((time.monotonic()-inicio)*1000)
    qr, formato = assinador.psbt_qr()
    assert formato == 1
    conteudo = qr.decode("ascii") if isinstance(qr, bytes) else qr
    relido, tempos_qr = reler_qr_assinado(conteudo)
    assert relido == conteudo
    import struct
    from embit.util.ctypes_secp256k1 import _secp
    import os
    with open("/proc/self/maps") as entrada_mapas:
        mapeadas = {linha.split()[-1] for linha in entrada_mapas}
    assert _secp._name in mapeadas
    assert not {"libcrypto1.1.so", "libssl1.1.so"} & {os.path.basename(p) for p in mapeadas}
    resultado.update(bits=struct.calcsize("P")*8, vinculador_nativo_mapeado=True,
                     psbt=relido, decodificacao_qr_ms=tempos_qr,
                     assinatura_ms=duracao_assinatura, openssl=ssl.OPENSSL_VERSION,
                     python=sys.version.split()[0], pbkdf2_ripemd160_tls=True)
    jornal.i("KRXEnsaio", "RESULTADO " + json.dumps(resultado))
    # A atividade de teste mantém o processo vivo até o encerramento pelo executor.
    import threading
    threading.Event().wait(180)
except Exception:
    jornal.e("KRXEnsaio", "FALHA " + traceback.format_exc())
