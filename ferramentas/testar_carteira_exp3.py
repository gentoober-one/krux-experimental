"""Vetores públicos e PSBT fictícia, sem nó, rede, carteira pessoal ou interface Android."""
import argparse
import base64
import hashlib
import io
import re
import sys
import tarfile
import tempfile
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def extrair_nucleo(apk, destino):
    with zipfile.ZipFile(apk) as pacote:
        with tarfile.open(fileobj=io.BytesIO(pacote.read("assets/private.tar")), mode="r:*") as recursos:
            for item in recursos:
                nome = item.name.removeprefix("./")
                for prefixo in ("src/krux/", "vendor/embit/src/embit/"):
                    if not nome.startswith(prefixo):
                        continue
                    partes = nome[len(prefixo):].split("/")
                    if not item.isfile() or not nome.endswith(".pyc"):
                        continue
                    if any(not re.fullmatch(r"[a-zA-Z0-9_]+(?:\.pyc)?", parte) for parte in partes):
                        raise ValueError("Caminho de módulo inesperado")
                    saida = destino / prefixo.split("/")[-2]
                    caminho = saida.joinpath(*partes)
                    caminho.parent.mkdir(exist_ok=True, parents=True)
                    caminho.write_bytes(recursos.extractfile(item).read())


def testar(referencia):
    from embit import bip32, bip39, ec, psbt, script, transaction
    from embit.networks import NETWORKS
    from krux.key import Key, TYPE_SINGLESIG
    from krux.wallet import Wallet
    from krux.psbt import PSBTSigner, CHANGE, SPEND
    from krux.format import format_btc, format_address

    class TestesCarteira(unittest.TestCase):
        def setUp(self):
            self.frase = "abandon " * 11 + "about"
            self.carteira = Wallet(Key(self.frase, TYPE_SINGLESIG, NETWORKS["test"]))
            self.outra = Wallet(Key(self.frase, TYPE_SINGLESIG, NETWORKS["test"], passphrase="TREZOR"))

        def test_recuperacao_bip39_bip84(self):
            self.assertEqual(bip39.mnemonic_from_bytes(bytes(16)), self.frase)
            self.assertEqual(bip39.mnemonic_to_seed(self.frase, "TREZOR").hex(),
                             "c55257c360c07c72029aebc1b53c05ed0362ada38ead3e3e9efa3708e5349553"
                             "1f09a6987599d18264c1e1c92f2cf141630c7a3c4ab7c81b2f001698e7463b04")
            restaurada = Wallet(Key(self.frase, TYPE_SINGLESIG, NETWORKS["main"]))
            self.assertEqual(next(restaurada.obtain_addresses(limit=1)),
                             "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu")
            self.assertEqual(next(restaurada.obtain_addresses(limit=1, branch_index=1)),
                             "bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el")

        @unittest.skipIf(referencia, "Derivação Unicode da nova revisão")
        def test_bip39_unicode_e_recuperacao_legada(self):
            from krux.key import PassphraseLegada
            import unicodedata

            composta = "café"
            decomposta = unicodedata.normalize("NFKD", composta)
            normal = Key.extract_root(self.frase, composta, NETWORKS["test"])
            equivalente = Key.extract_root(self.frase, decomposta, NETWORKS["test"])
            legada = Key.extract_root(self.frase, PassphraseLegada(composta), NETWORKS["test"])
            anterior = bip32.HDKey.from_seed(bip39.mnemonic_to_seed(self.frase, composta),
                                             version=NETWORKS["test"]["xprv"])
            referencia = hashlib.pbkdf2_hmac("sha512", self.frase.encode("utf-8"),
                                             ("mnemonic" + decomposta).encode("utf-8"), 2048, 64)
            raiz_referencia = bip32.HDKey.from_seed(referencia, version=NETWORKS["test"]["xprv"])
            self.assertEqual(normal.to_base58(), equivalente.to_base58())
            self.assertEqual(normal.to_base58(), raiz_referencia.to_base58())
            self.assertEqual(legada.to_base58(), anterior.to_base58())
            self.assertNotEqual(normal.to_base58(), legada.to_base58())

        @unittest.skipIf(referencia, "Verificação de scripts da nova revisão")
        def test_compromisso_de_script(self):
            pacote, _ = self.preparar()
            testemunha = script.Script(b"\x51")
            pacote.inputs[0].witness_utxo.script_pubkey = script.p2wsh(testemunha)
            pacote.inputs[0].witness_script = testemunha
            assinador = PSBTSigner.__new__(PSBTSigner)
            assinador.psbt = pacote
            self.assertEqual(assinador._conferir_valores(), 100_000)
            assinador.psbt.inputs[0].witness_script = script.Script(b"\x52")
            with self.assertRaisesRegex(ValueError, "Script testemunha divergente"):
                assinador._conferir_valores()
            assinador.psbt.inputs[0].witness_script = None
            with self.assertRaisesRegex(ValueError, "Script testemunha ausente"):
                assinador._conferir_valores()
            resgate = script.p2wsh(testemunha)
            assinador.psbt.inputs[0].witness_utxo.script_pubkey = script.p2sh(resgate)
            assinador.psbt.inputs[0].redeem_script = resgate
            assinador.psbt.inputs[0].witness_script = testemunha
            self.assertEqual(assinador._conferir_valores(), 100_000)
            assinador.psbt.inputs[0].redeem_script = script.Script(b"\x52")
            with self.assertRaisesRegex(ValueError, "Script de resgate"):
                assinador._conferir_valores()

        @unittest.skipIf(referencia, "Verificação de scripts da nova revisão")
        def test_compromisso_com_transacao_anterior_completa(self):
            testemunha = script.Script(b"\x51")
            for aninhada in (False, True):
                with self.subTest(aninhada=aninhada):
                    programa = script.p2wsh(testemunha)
                    bloqueio = script.p2sh(programa) if aninhada else programa
                    anterior = transaction.Transaction(
                        vin=[transaction.TransactionInput(bytes.fromhex("13" * 32), 0)],
                        vout=[transaction.TransactionOutput(100_000, bloqueio)],
                    )
                    transacao = transaction.Transaction(
                        vin=[transaction.TransactionInput(anterior.txid(), 0)],
                        vout=[transaction.TransactionOutput(99_000, bloqueio)],
                    )
                    pacote = psbt.PSBT(transacao)
                    entrada = pacote.inputs[0]
                    entrada.non_witness_utxo = anterior
                    entrada.witness_utxo = anterior.vout[0]
                    entrada.witness_script = testemunha
                    if aninhada:
                        entrada.redeem_script = programa
                    assinador = PSBTSigner.__new__(PSBTSigner)
                    assinador.psbt = pacote
                    self.assertEqual(assinador._conferir_valores(), 100_000)
                    entrada.witness_script = script.Script(b"\x52")
                    with self.assertRaisesRegex(ValueError, "Script testemunha divergente"):
                        assinador._conferir_valores()

        def preparar(self, taxa=1000):
            caminho = bip32.parse_path("m/84h/1h/0h")
            raiz = self.carteira.key.root
            chave_entrada = raiz.derive(caminho + [0, 0]).key.get_public_key()
            chave_troco = raiz.derive(caminho + [1, 0]).key.get_public_key()
            chave_destino = self.outra.key.root.derive(caminho + [0, 0]).key.get_public_key()
            transacao = transaction.Transaction(vin=[transaction.TransactionInput(bytes.fromhex("12" * 32), 1)],
                vout=[transaction.TransactionOutput(60_000, script.p2wpkh(chave_destino)),
                      transaction.TransactionOutput(40_000 - taxa, script.p2wpkh(chave_troco))])
            pacote = psbt.PSBT(transacao)
            pacote.inputs[0].witness_utxo = transaction.TransactionOutput(100_000, script.p2wpkh(chave_entrada))
            for escopo, chave, sufixo in [(pacote.inputs[0], chave_entrada, [0, 0]),
                                           (pacote.outputs[1], chave_troco, [1, 0])]:
                escopo.bip32_derivations[chave] = psbt.DerivationPath(raiz.my_fingerprint, caminho + sufixo)
            return pacote, chave_entrada

        def test_assinatura_destino_troco_taxa(self):
            pacote, publica = self.preparar()
            assinador = PSBTSigner(self.carteira, pacote.serialize(), 0)
            for indice, tipo in enumerate((SPEND, CHANGE)):
                self.assertEqual(assinador._classify_output(assinador.policy, assinador.psbt.outputs[indice]), tipo)
            resumo, percentual = assinador.outputs()
            self.assertEqual(percentual, 1.7)
            self.assertIn("Fee: ₿ " + format_btc(1_000), resumo[0])
            for indice, categoria in enumerate(("Spend:", "Change:")):
                endereco = pacote.tx.vout[indice].script_pubkey.address(NETWORKS["test"])
                self.assertIn(categoria, resumo[indice + 1])
                self.assertIn(format_address(endereco), resumo[indice + 1])
            assinador.sign(trim=False)
            assinado = psbt.PSBT.parse(assinador.psbt.serialize())
            self.assertEqual(assinado.tx.serialize(), pacote.tx.serialize())
            assinatura, = assinado.inputs[0].partial_sigs.values()
            self.assertEqual(assinatura[-1], 1)
            resumo_assinado = pacote.tx.sighash_segwit(0, script.p2pkh(publica), 100_000, sighash=1)
            self.assertTrue(publica.verify(ec.Signature.parse(assinatura[:-1]), resumo_assinado))
            para_qr = PSBTSigner(self.carteira, pacote.serialize(), 1)
            para_qr.sign()
            conteudo_qr, formato = para_qr.psbt_qr()
            self.assertEqual(formato, 1)
            reaberto = psbt.PSBT.parse(base64.b64decode(conteudo_qr, validate=True))
            self.assertEqual(reaberto.tx.serialize(), pacote.tx.serialize())
            assinatura_qr = reaberto.inputs[0].partial_sigs[publica]
            self.assertEqual(assinatura_qr[-1], 1)
            self.assertTrue(publica.verify(ec.Signature.parse(assinatura_qr[:-1]), resumo_assinado))

        def test_chave_incorreta_e_tipo_de_assinatura(self):
            pacote, _ = self.preparar()
            errado = PSBTSigner(self.outra, pacote.serialize(), 0)
            with self.assertRaisesRegex(ValueError, "cannot sign"):
                errado.sign(trim=False)
            self.assertFalse(errado.psbt.inputs[0].partial_sigs)
            pacote.inputs[0].sighash_type = 2
            invalido = PSBTSigner(self.carteira, pacote.serialize(), 0)
            with self.assertRaisesRegex(ValueError, "non-standard sighash"):
                invalido.sign(trim=False)
            self.assertFalse(invalido.psbt.inputs[0].partial_sigs)

        def test_taxa_elevada_no_resumo(self):
            pacote, _ = self.preparar(taxa=20_000)
            resumo, percentual = PSBTSigner(self.carteira, pacote.serialize(), 0).outputs()
            self.assertEqual(percentual, 33.4)
            self.assertIn("Fee: ₿ " + format_btc(20_000), resumo[0])

        def test_taxa_nao_e_diluida_pelo_troco(self):
            pacote, _ = self.preparar(taxa=1000)
            pacote.outputs[0].value = 1000
            pacote.outputs[1].value = 98_000
            _, percentual = PSBTSigner(self.carteira, pacote.serialize(), 0).outputs()
            self.assertEqual(percentual, 100.0)

        def test_modalidades_pendentes_recusam_antes_de_assinar(self):
            from krux.key import TYPE_MULTISIG, TYPE_MINISCRIPT, TYPE_SILENT_PAYMENT, P2TR

            for modalidade in (TYPE_MULTISIG, TYPE_MINISCRIPT, TYPE_SILENT_PAYMENT, "taproot", "saida-sp"):
                with self.subTest(modalidade=modalidade):
                    self.carteira.key.policy_type = TYPE_SINGLESIG
                    pacote, _ = self.preparar()
                    assinador = PSBTSigner(self.carteira, pacote.serialize(), 0)
                    if modalidade == "taproot":
                        assinador.policy["type"] = P2TR
                    elif modalidade == "saida-sp":
                        assinador._has_sp = True
                    else:
                        assinador.wallet.key.policy_type = modalidade
                    for operacao in (assinador.sign, assinador.add_signatures):
                        with self.assertRaisesRegex(ValueError, "modalidade está desativada"):
                            operacao()
                        self.assertFalse(assinador.psbt.inputs[0].partial_sigs)

        def test_troco_independe_da_ordem_das_derivacoes(self):
            pacote, _ = self.preparar()
            assinador = PSBTSigner(self.carteira, pacote.serialize(), 0)
            saida = assinador.psbt.outputs[1]
            raiz = self.carteira.key.root
            caminho = bip32.parse_path("m/84h/1h/0h")
            chave = raiz.derive(caminho + [0, 5]).key.get_public_key()
            derivacao = psbt.DerivationPath(raiz.my_fingerprint, caminho + [0, 5])
            originais = list(saida.bip32_derivations.items())
            saida.bip32_derivations.clear()
            saida.bip32_derivations[chave] = derivacao
            saida.bip32_derivations.update(originais)
            self.assertEqual(assinador._classify_output(assinador.policy, saida), CHANGE)
            mensagens, _ = assinador.outputs()
            self.assertTrue(any("Change:" in mensagem for mensagem in mensagens))

        def preparar_prevouts(self):
            pacote, _ = self.preparar()
            assinador = PSBTSigner(self.carteira, pacote.serialize(), 0)
            entrada = assinador.psbt.inputs[0]
            saida = entrada.witness_utxo
            anterior = transaction.Transaction(
                vin=[transaction.TransactionInput(bytes.fromhex("34" * 32), 0)],
                vout=[transaction.TransactionOutput(saida.value, saida.script_pubkey)])
            entrada.txid = anterior.txid()
            entrada.vout = 0
            entrada.non_witness_utxo = anterior
            return assinador, entrada

        def preparar_duas_entradas(self, completas):
            base, chave = self.preparar()
            bloqueio = script.p2wpkh(chave)
            anteriores = [
                transaction.Transaction(
                    vin=[transaction.TransactionInput(bytes([indice + 1]) * 32, 0)],
                    vout=[transaction.TransactionOutput(50_000, bloqueio)])
                for indice in range(2)
            ]
            pacote = psbt.PSBT(transaction.Transaction(
                vin=[transaction.TransactionInput(anterior.txid(), 0) for anterior in anteriores],
                vout=base.tx.vout))
            pacote.outputs[1].bip32_derivations = base.outputs[1].bip32_derivations.copy()
            for indice, (entrada, anterior) in enumerate(zip(pacote.inputs, anteriores)):
                entrada.bip32_derivations = base.inputs[0].bip32_derivations.copy()
                entrada.witness_utxo = anterior.vout[0]
                if indice in completas:
                    entrada.non_witness_utxo = anterior
            return pacote, chave

        @unittest.skipIf(referencia, "Regra exclusiva da candidata")
        def test_varias_entradas_com_anteriores_assinadas(self):
            pacote, chave = self.preparar_duas_entradas({0, 1})
            assinador = PSBTSigner(self.carteira, pacote.serialize(), 0)
            resumo, _ = assinador.outputs()
            self.assertIn("Fee: ₿ " + format_btc(1_000), resumo[0])
            assinador.sign(trim=False)
            for indice, entrada in enumerate(assinador.psbt.inputs):
                assinatura = entrada.partial_sigs[chave]
                self.assertEqual(assinatura[-1], 1)
                resumo_mensagem = pacote.tx.sighash_segwit(indice, script.p2pkh(chave), 50_000, sighash=1)
                self.assertTrue(chave.verify(ec.Signature.parse(assinatura[:-1]), resumo_mensagem))

        @unittest.skipIf(referencia, "Regra exclusiva da candidata")
        def test_varias_entradas_exigem_todas_as_anteriores(self):
            for completas in ({0}, {1}, set()):
                with self.subTest(completas=completas):
                    pacote, _ = self.preparar_duas_entradas(completas)
                    assinador = PSBTSigner(self.carteira, pacote.serialize(), 0)
                    for operacao in (assinador.outputs, assinador.sign):
                        with self.assertRaisesRegex(ValueError, "todas as transações anteriores"):
                            operacao()
                        self.assertTrue(all(not entrada.partial_sigs for entrada in assinador.psbt.inputs))

        @unittest.skipIf(referencia, "Regra exclusiva da candidata")
        def test_referencias_consistentes(self):
            assinador, entrada = self.preparar_prevouts()
            self.assertEqual(assinador._conferir_valores(), 100_000)
            assinador.outputs()
            assinador.sign(trim=False)
            self.assertEqual(len(entrada.partial_sigs), 1)
            entrada.witness_utxo = None
            self.assertEqual(assinador._conferir_valores(), 100_000)

        @unittest.skipIf(referencia, "Regra exclusiva da candidata")
        def test_inconsistencias_bloqueiam_revisao_e_assinatura(self):
            from embit.psbt import PSBTError

            for caso in ("taxa", "valor", "script", "indice", "txid"):
                with self.subTest(caso=caso):
                    assinador, entrada = self.preparar_prevouts()
                    if caso == "taxa":
                        assinador.psbt.outputs[0].value = 100_001
                    elif caso == "valor":
                        entrada.witness_utxo.value += 1
                    elif caso == "script":
                        entrada.witness_utxo.script_pubkey = assinador.psbt.outputs[0].script_pubkey
                    elif caso == "indice":
                        entrada.vout = 2
                    else:
                        entrada.txid = bytes(32)
                    for caminho in (assinador.outputs, assinador.sign):
                        with self.assertRaises((ValueError, PSBTError)):
                            caminho()
                        self.assertFalse(entrada.partial_sigs)

        @unittest.skipIf(referencia, "Regra exclusiva da candidata")
        def test_entrada_witness_com_resgate(self):
            assinador, entrada = self.preparar_prevouts()
            entrada.non_witness_utxo = None
            programa = entrada.witness_utxo.script_pubkey
            entrada.witness_utxo.script_pubkey = script.p2sh(programa)
            entrada.redeem_script = programa
            self.assertEqual(assinador._conferir_valores(), 100_000)
            entrada.redeem_script = None
            with self.assertRaises(ValueError):
                assinador._conferir_valores()

    print("Backend secp256k1 usado no computador:", ec.secp256k1.ecdsa_sign.__module__)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestesCarteira)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)


@contextmanager
def carregar_nucleo(apk, esperado):
    if sys.version_info[:2] != (3, 11):
        raise SystemExit("O bytecode desta versão exige CPython 3.11.")
    with apk.open("rb") as entrada:
        resumo = hashlib.file_digest(entrada, "sha256").hexdigest()
    if resumo != esperado.lower():
        raise SystemExit("SHA-256 do APK diferente do esperado.")
    auxiliares = {
        "uUR": SimpleNamespace(UR=type("UR", (), {}), Types=SimpleNamespace(CRYPTO_PSBT_TYPE="crypto-psbt")),
        "urandom": __import__("random"),
        "krux.settings": SimpleNamespace(THIN_SPACE=" ", ELLIPSIS="...", TEST_TXT="test"),
        "krux.krux_settings": SimpleNamespace(t=str, DEFAULT_LOCALE="en-US",
                              Settings=lambda: SimpleNamespace(i18n=SimpleNamespace(locale="en-US"))),
        "krux.qr": SimpleNamespace(FORMAT_PMOFN=1, FORMAT_BBQR=3, FORMAT_NONE=0),
    }
    with tempfile.TemporaryDirectory() as pasta, patch.dict(sys.modules, auxiliares):
        extrair_nucleo(apk, Path(pasta))
        sys.path.insert(0, pasta)
        try:
            yield
        finally:
            sys.path.remove(pasta)


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("apk", type=Path)
    argumentos.add_argument("--sha256", required=True, help="Hash previamente conferido do APK de testes")
    argumentos.add_argument("--referencia", action="store_true", help="Usar a suíte anterior à validação de prevouts")
    opcoes = argumentos.parse_args()
    with carregar_nucleo(opcoes.apk, opcoes.sha256):
        testar(opcoes.referencia)
