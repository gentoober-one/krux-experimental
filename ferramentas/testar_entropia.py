"""Verificações locais do patch Android com quadros e índices de palavras sintéticos."""
import argparse
import ast
import hashlib
import json
import os
import random
import statistics
import sys
import timeit
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


def carregar_funcao(fonte, nome, ambiente):
    # Isola a função real e substitui apenas as fronteiras Kivy, hardware e embit.
    arvore = ast.parse(fonte.read_text(encoding="utf-8"))
    funcao, = [no for no in ast.walk(arvore) if isinstance(no, ast.FunctionDef) and no.name == nome]
    funcao.decorator_list = []
    exec(compile(ast.Module([funcao], []), str(fonte), "exec"), ambiente)
    return ambiente[nome]


class TestesEntropia(unittest.TestCase):
    def setUp(self):
        self.quadro = bytes(range(64))

    def test_vetor_de_combinacao(self):
        aleatorio = bytes(range(32))
        esperado = hashlib.sha256(b"Krux Android camera v2\x00" + aleatorio + self.quadro).digest()
        with patch.object(os, "urandom", return_value=aleatorio) as obter:
            self.assertEqual(self.combinar(self.quadro), esperado)
            obter.assert_called_once_with(32)
            self.assertNotEqual(self.combinar(self.quadro[::-1]), esperado)
        with patch.object(os, "urandom", return_value=aleatorio[::-1]):
            self.assertNotEqual(self.combinar(self.quadro), esperado)

    def simular_captura(self, quadro, indice=10):
        imagem = Mock()
        imagem.to_bytes.return_value = quadro
        imagem.width.return_value = imagem.height.return_value = 4
        pagina = Mock(stdev_index=indice)
        pagina._callback.return_value = 1
        sensor = Mock()
        sensor.snapshot.return_value = imagem
        medicao = Mock()
        medicao.entropy_img24b.return_value = 8
        adaptadores = {
            "sensor": sensor, "shannon": medicao, "krux.wdt": SimpleNamespace(wdt=Mock()),
            "krux.camera": SimpleNamespace(ENTROPY_MODE=1),
            "krux.format": SimpleNamespace(replace_decimal_separator=str, generate_thousands_separator=str),
        }
        with patch.dict(sys.modules, adaptadores):
            resultado = self.capturar(pagina, False)
        sensor.run.assert_called_once_with(0)
        return resultado

    def test_captura_completa_e_falhas(self):
        self.assertEqual(len(self.simular_captura(self.quadro)), 32)
        with patch.object(os, "urandom", side_effect=OSError):
            self.assertIsNone(self.simular_captura(self.quadro))
        with patch.object(os, "urandom", return_value=b""):
            self.assertIsNone(self.simular_captura(self.quadro))
        with patch.object(os, "urandom") as obter:
            self.assertIsNone(self.simular_captura(b""))
            self.assertIsNone(self.simular_captura(self.quadro[:-1]))
            self.assertIsNone(self.simular_captura(self.quadro, indice=0))
            obter.assert_not_called()

    def test_palavra_final(self):
        for tamanho, quantidade in ((11, 128), (23, 8)):
            palavras = [0] * tamanho
            opcoes = self.candidatas(palavras)
            self.assertEqual(len(set(opcoes)), quantidade)
            for ultima in opcoes:
                bits_soma = (tamanho + 1) // 3
                entropia = (ultima >> bits_soma).to_bytes(bits_soma * 4, "big")
                soma = hashlib.sha256(entropia).digest()[0] >> (8 - bits_soma)
                self.assertEqual(ultima % (1 << bits_soma), soma)
            self.assertIn(self.escolher(0, palavras), opcoes)
            with patch.object(random, "_urandom", side_effect=OSError):
                with self.assertRaises(OSError):
                    self.escolher(42, palavras)
        with self.assertRaises(ValueError):
            self.escolher(42, [0] * 12)


def executar(fontes):
    captura = fontes / "src/krux/pages/capture_entropy.py"
    chave = fontes / "src/krux/key.py"
    ambiente = {"os": os, "hashlib": hashlib, "__package__": "krux.pages", "t": str,
                "NOT_PRESSED": 0, "CANCEL_PRESSED": 2, "INSUFFICIENT_VARIANCE_TH": 5,
                "INSUFFICIENT_SHANNONS_ENTROPY_TH": 3, "theme": SimpleNamespace(error_color=0)}
    combinar = carregar_funcao(captura, "combinar_entropia", ambiente)
    TestesEntropia.combinar = staticmethod(combinar)
    TestesEntropia.capturar = staticmethod(carregar_funcao(captura, "capture", ambiente))
    ambiente_chave = {"WORDLIST": range(2048), "sha256": hashlib.sha256, "SystemRandom": random.SystemRandom}
    candidatas = carregar_funcao(chave, "get_final_word_candidates", ambiente_chave)
    ambiente_chave["Key"] = SimpleNamespace(get_final_word_candidates=candidatas)
    TestesEntropia.candidatas = staticmethod(candidatas)
    TestesEntropia.escolher = staticmethod(carregar_funcao(chave, "pick_final_word", ambiente_chave))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestesEntropia)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)
    quadro = bytes(range(256)) * (640 * 480 * 4 // 256)

    def calcular_antigo():
        resumo = hashlib.sha256()
        posicao = 0
        while posicao < len(quadro):
            resumo.update(quadro[posicao:posicao + 128])
            posicao += 128
        return resumo.digest()

    def medir(funcao):
        amostras = timeit.repeat(funcao, number=20, repeat=9)
        return round(statistics.median(amostras) * 1000 / 20, 3)

    print(json.dumps({"quadro_rgba_bytes": len(quadro), "chamadas_por_amostra": 20, "amostras": 9,
                      "mediana_anterior_ms": medir(calcular_antigo),
                      "mediana_nova_com_aleatoriedade_ms": medir(lambda: combinar(quadro))}, indent=2))


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("fontes", type=Path, help="Pasta da tag com o patch de entropia aplicado")
    executar(argumentos.parse_args().fontes)
