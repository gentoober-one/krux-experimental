"""Confere a interface C do bytecode do APK em Linux com chaves públicas de teste."""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils
from testar_carteira_exp3 import extrair_nucleo


def testar(apk, resumo, biblioteca):
    if sys.platform != "linux" or sys.version_info[:2] != (3, 11):
        raise ValueError("Use Linux x86-64 com CPython 3.11 e libsecp256k1 compilada para o anfitrião")
    if hashlib.sha256(apk.read_bytes()).hexdigest() != resumo:
        raise ValueError("APK divergente")
    with tempfile.TemporaryDirectory() as temporaria:
        pasta = Path(temporaria)
        extrair_nucleo(apk, pasta)
        (pasta / "libkrux_secp256k1.so").symlink_to(biblioteca.resolve(strict=True))
        atividade = SimpleNamespace(getApplicationInfo=lambda: SimpleNamespace(nativeLibraryDir=str(pasta)))
        java = SimpleNamespace(autoclass=lambda _: SimpleNamespace(mActivity=atividade))
        with patch.dict(sys.modules, {"jnius": java}), patch.object(sys, "path", [str(pasta), *sys.path]):
            from embit.util import secp256k1 as curva
            chave = (1).to_bytes(32, "big")
            publica = curva.ec_pubkey_create(chave)
            resumo_mensagem = hashlib.sha256(b"Krux - vetor de regressao publico").digest()
            assinatura = curva.ecdsa_sign(resumo_mensagem, chave)
            assinatura_der = curva.ecdsa_signature_serialize_der(assinatura)
            ec.derive_private_key(1, ec.SECP256K1()).public_key().verify(
                assinatura_der, resumo_mensagem, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
            assert curva.ecdsa_verify(assinatura, resumo_mensagem, publica)
            assert not curva.ecdsa_verify(assinatura, bytes(32), publica)
            assert curva.ec_privkey_add(chave, chave) == (2).to_bytes(32, "big")
            assert curva.ec_pubkey_add(publica, chave) == curva.ec_pubkey_create((2).to_bytes(32, "big"))
            recuperavel = curva.ecdsa_sign_recoverable(resumo_mensagem, chave)
            compacta, indice = curva.ecdsa_recoverable_signature_serialize_compact(recuperavel)
            assert curva.ecdsa_recover(curva.ecdsa_recoverable_signature_parse_compact(compacta, indice), resumo_mensagem) == publica
            assinatura_schnorr = curva.schnorrsig_sign(resumo_mensagem, chave)
            assert curva.schnorrsig_verify(assinatura_schnorr, resumo_mensagem, curva.xonly_pubkey_from_pubkey(publica)[0])
            assert curva.ecdh(publica, chave, lambda x, y, dados: bytes(32)) == bytes(32)
            for dados in (b"", b"x"):
                try:
                    curva.ecdsa_sign(resumo_mensagem, chave, extra_data=dados)
                except ValueError:
                    continue
                raise AssertionError("Comprimento de entropia adicional inválido aceito")


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("apk", type=Path)
    argumentos.add_argument("sha256")
    argumentos.add_argument("biblioteca", type=Path)
    opcoes = argumentos.parse_args()
    testar(opcoes.apk, opcoes.sha256, opcoes.biblioteca)
    print("Assinatura ECDSA, recuperação, derivação, Schnorr, ECDH e limites conferidos em Linux")
