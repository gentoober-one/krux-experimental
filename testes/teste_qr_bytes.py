import ast
import os
import unittest
from pathlib import Path
from types import SimpleNamespace


class TesteLeituraQR(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("KRUX_FONTES_TESTE"), "Defina KRUX_FONTES_TESTE para os fontes modificados")
    def test_preserva_bytes_e_recusa_multiplos(self):
        origem = Path(os.environ["KRUX_FONTES_TESTE"]) / "mocks/qrreader.py"
        arvore = ast.parse(origem.read_text(encoding="utf-8"))
        classe = next(no for no in arvore.body if isinstance(no, ast.ClassDef) and no.name == "QRReader")
        metodo = next(no for no in classe.body if isinstance(no, ast.FunctionDef) and no.name == "analyze_pixels_callback")
        modulo = ast.Module(body=[metodo], type_ignores=[])
        resultado = []
        codigos = []
        imagem = SimpleNamespace(frombytes=lambda **argumentos: None)
        decodificador = SimpleNamespace(decode=lambda *argumentos, **opcoes: codigos)
        ambiente = {"Image": imagem, "pyzbar": decodificador, "ZBarSymbol": SimpleNamespace(QRCODE=1),
                    "Mockqrcode": lambda dados: dados}
        exec(compile(modulo, str(origem), "exec"), ambiente)
        leitor = SimpleNamespace(make_thread_safe=lambda encontrados, pixels: resultado.append(encontrados))
        for dados, esperado in [(b"texto", "texto"), (b"\xff\x00", b"\xff\x00")]:
            codigos[:] = [SimpleNamespace(data=dados)]
            ambiente["analyze_pixels_callback"](leitor, b"", (1, 1), None, None, None)
            self.assertEqual(resultado.pop(), [esperado])
        codigos[:] = [SimpleNamespace(data=b"um"), SimpleNamespace(data=b"dois")]
        ambiente["analyze_pixels_callback"](leitor, b"", (1, 1), None, None, None)
        self.assertEqual(resultado.pop(), [])


if __name__ == "__main__":
    unittest.main()
