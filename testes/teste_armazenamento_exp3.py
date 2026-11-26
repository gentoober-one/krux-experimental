import importlib.util
import json
import os
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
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
            for conteudo in (b"", b"{", b"[]"):
                caminho.write_bytes(conteudo)
                with self.assertRaises(ValueError):
                    abrir(caminho).put("novo", b64_kef="ficticio")
                self.assertEqual(caminho.read_bytes(), conteudo)
