import ast
import io
import marshal
import os
import tarfile
import types
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace


class TesteLeituraQR(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("KRUX_FONTES_TESTE"), "Defina KRUX_FONTES_TESTE para os fontes modificados")
    def test_texto_unicode_e_bytes_no_android(self):
        origem = Path(os.environ["KRUX_FONTES_TESTE"]) / "src/krux/pages/qr_capture.py"
        arvore = ast.parse(origem.read_text(encoding="utf-8"))
        funcao = next(no for no in arvore.body if isinstance(no, ast.FunctionDef) and no.name == "qr_str_to_bytes")
        ambiente = {"board": SimpleNamespace(config={"type": "android"})}
        exec(compile(ast.Module(body=[funcao], type_ignores=[]), str(origem), "exec"), ambiente)
        converter = ambiente["qr_str_to_bytes"]
        for entrada in ("café", "漢字", "teste", "", b"\xff\x00", b"\xc3\xa9"):
            with self.subTest(entrada=entrada):
                self.assertEqual(converter(entrada), entrada)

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

    @unittest.skipUnless(os.environ.get("KRUX_APK_TESTE"), "Defina KRUX_APK_TESTE para o APK de ensaio")
    def test_bytecode_do_apk_preserva_qr_binario(self):
        with zipfile.ZipFile(os.environ["KRUX_APK_TESTE"]) as apk:
            with tarfile.open(fileobj=io.BytesIO(apk.read("assets/private.tar")), mode="r:*") as pacote:
                codigo = marshal.loads(pacote.extractfile("mocks/qrreader.pyc").read()[16:])
        classe = next(item for item in codigo.co_consts if isinstance(item, types.CodeType) and item.co_name == "QRReader")
        metodo = next(item for item in classe.co_consts if isinstance(item, types.CodeType) and item.co_name == "analyze_pixels_callback")
        encontrados = []
        dados = [SimpleNamespace(data=b"\xff\x00")]
        ambiente = {
            "Image": SimpleNamespace(frombytes=lambda **argumentos: None),
            "pyzbar": SimpleNamespace(decode=lambda *argumentos, **opcoes: dados),
            "ZBarSymbol": SimpleNamespace(QRCODE=1),
            "Mockqrcode": lambda conteudo: conteudo,
        }
        leitor = SimpleNamespace(make_thread_safe=lambda codigos, pixels: encontrados.append(codigos))
        types.FunctionType(metodo, ambiente)(leitor, b"", (1, 1), None, None, None)
        self.assertEqual(encontrados, [[b"\xff\x00"]])

    @unittest.skipUnless(os.environ.get("KRUX_APK_TESTE"), "Defina KRUX_APK_TESTE para o APK de ensaio")
    def test_bytecode_do_apk_preserva_texto_unicode(self):
        with zipfile.ZipFile(os.environ["KRUX_APK_TESTE"]) as apk:
            with tarfile.open(fileobj=io.BytesIO(apk.read("assets/private.tar")), mode="r:*") as pacote:
                codigo = marshal.loads(pacote.extractfile("src/krux/pages/qr_capture.pyc").read()[16:])
        funcao = next(item for item in codigo.co_consts if isinstance(item, types.CodeType) and item.co_name == "qr_str_to_bytes")
        ambiente = {"board": SimpleNamespace(config={"type": "android"})}
        converter = types.FunctionType(funcao, ambiente)
        for entrada in ("café", "漢字", "teste", "", b"\xff\x00"):
            with self.subTest(entrada=entrada):
                self.assertEqual(converter(entrada), entrada)


if __name__ == "__main__":
    unittest.main()
