import importlib.util
import ast
import base64
import json
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def abrir(caminho):
    fonte = Path(__file__).resolve().parents[1] / "alteracoes/modulos/armazenamento_atomico_exp3.py"
    especificacao = importlib.util.spec_from_file_location("armazenamento_atomico", fonte)
    modulo = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(modulo)
    return modulo.ArmazemAtomico(caminho)


def inserir(dados):
    caminho, numero = dados
    abrir(caminho).put(str(numero), b64_kef="ficticio")


def criar_mesmo_id(dados):
    caminho, numero = dados
    try:
        abrir(caminho).criar("mesmo-id", b64_kef=str(numero))
        return True
    except KeyError:
        return False


@unittest.skipUnless(os.name == "posix", "Testes do sistema de arquivos POSIX usado no Android")
class Armazenamento(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("KRUX_FONTES"), "Requer os fontes conferidos do Android")
    def test_fluxo_de_registros_no_cartao(self):
        raiz = Path(__file__).resolve().parents[1]
        nome = "src/krux/encryption.py"
        with tempfile.TemporaryDirectory() as temporaria:
            pasta = Path(temporaria)
            fonte = pasta / nome
            fonte.parent.mkdir(parents=True)
            fonte.write_bytes((Path(os.environ["KRUX_FONTES"]) / nome).read_bytes().replace(b"\r\n", b"\n"))
            for correcao in ("persistencia-android.patch", "privacidade-e-scripts.patch", "backup-e-leitura-limitada.patch"):
                subprocess.run(["git", "apply", "--whitespace=nowarn", "--include=" + nome,
                                str(raiz / "alteracoes" / correcao)], cwd=pasta, check=True)
            arvore = ast.parse(fonte.read_text("utf-8"))
            classe = next(no for no in arvore.body if isinstance(no, ast.ClassDef) and no.name == "MnemonicStorage")
            ambiente = {"ArmazemAtomico": abrir, "STORE_FILE_PATH": str(pasta / "interno.json"),
                        "SDHandler": SimpleNamespace(PATH_STR=str(pasta / "%s")), "MNEMONICS_FILE": "cartao.json",
                        "base_encode": lambda valor, base: base64.b64encode(valor).decode("ascii")}
            exec(compile(ast.Module(body=[classe], type_ignores=[]), nome, "exec"), ambiente)
            armazenador = ambiente["MnemonicStorage"]()
            self.assertTrue(armazenador.store_encrypted_kef("registro", b"interno"))
            self.assertTrue(armazenador.store_encrypted_kef("registro", b"externo", sd_card=True))
            self.assertFalse(armazenador.store_encrypted_kef("registro", b"duplicado", sd_card=True))
            self.assertEqual(armazenador.list_mnemonics(True), ["registro"])
            armazenador.del_mnemonic("registro", sd_card=True)
            self.assertEqual(armazenador.list_mnemonics(True), [])
            self.assertEqual(armazenador.list_mnemonics(), ["registro"])
            cartao = pasta / "cartao.json"
            cartao.write_bytes(b'{"registro":')
            self.assertFalse(armazenador.store_encrypted_kef("outro", b"ficticio", sd_card=True))
            self.assertEqual(cartao.read_bytes(), b'{"registro":')

    def test_criacao_concorrente_nao_substitui(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "ficticio.json"
            with ProcessPoolExecutor(max_workers=3) as processos:
                resultados = list(processos.map(criar_mesmo_id, [(str(caminho), i) for i in range(12)]))
            self.assertEqual(resultados.count(True), 1)
            self.assertIn(abrir(caminho).get("mesmo-id")["b64_kef"], [str(i) for i in range(12)])

    def test_formato_anterior_e_concorrencia(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "ficticio.json"
            legado = {"version": 1, "data": "ficticio", "key_iterations": 1}
            caminho.write_text(json.dumps({"antigo": legado}), encoding="utf-8")
            with ProcessPoolExecutor(max_workers=3) as processos:
                list(processos.map(inserir, [(str(caminho), i) for i in range(12)]))
            cofre = abrir(caminho)
            self.assertEqual(len(list(cofre)), 13)
            self.assertEqual(cofre.get("antigo"), legado)
            self.assertEqual(caminho.stat().st_mode & 0o777, 0o600)
            cofre.delete("antigo")
            self.assertNotIn("antigo", list(cofre))

    def test_falha_antes_da_troca(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "ficticio.json"
            cofre = abrir(caminho)
            cofre.put("inicial", b64_kef="ficticio")
            anterior = caminho.read_bytes()
            for chamada in ("os.replace", "os.fsync"):
                with patch(chamada, side_effect=OSError("falha simulada")), self.assertRaises(OSError):
                    cofre.put("novo", b64_kef="outro")
                self.assertEqual(caminho.read_bytes(), anterior)
                self.assertFalse(list(Path(pasta).glob(".krux-*")))

    def test_falha_de_leitura_preserva_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "ficticio.json"
            for conteudo in (b"", b"{", b"[]", b'{"a":1,"a":2}', b'{"a":{"data":1,"data":2}}',
                             b" " * (8 * 1024 * 1024 + 1)):
                caminho.write_bytes(conteudo)
                with self.assertRaises(ValueError):
                    abrir(caminho).put("novo", b64_kef="ficticio")
                self.assertEqual(caminho.read_bytes(), conteudo)

    def test_gravacao_acima_do_limite_preserva_versao_anterior(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "ficticio.json"
            cofre = abrir(caminho)
            cofre.criar("antigo", b64_kef="ficticio")
            anterior = caminho.read_bytes()
            with self.assertRaises(ValueError):
                cofre.criar("grande", b64_kef="a" * (8 * 1024 * 1024))
            self.assertEqual(caminho.read_bytes(), anterior)
