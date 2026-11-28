import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from ferramentas import conferir_pacote_exp3 as conferencia


class TesteConferenciaPacote(unittest.TestCase):
    def preparar(self, pasta, alterar_biblioteca=False):
        original = pasta / "original.apk"
        candidato = pasta / "candidato.apk"
        with ZipFile(original, "w") as origem, ZipFile(candidato, "w") as revisao:
            for abi in ("arm64-v8a", "armeabi-v7a"):
                for numero in range(16):
                    nome = "lib/" + abi + ("/libmain.so" if numero == 0 else "/lib%d.so" % numero)
                    antes = b"cabecalho" + (conferencia.CHAMADA_AMBIENTE if numero == 0 else bytes([numero]))
                    depois = antes.replace(conferencia.CHAMADA_AMBIENTE, conferencia.CHAMADA_REMOVIDA)
                    if alterar_biblioteca and abi == "armeabi-v7a" and numero == 1:
                        depois += b"alteracao"
                    origem.writestr(nome, antes)
                    revisao.writestr(nome, depois)
            origem.writestr("assets/private.tar", b"original")
            revisao.writestr("assets/private.tar", b"reconstruido")
        return original, candidato

    def test_aceita_conteudo_reconstruido_e_rejeita_biblioteca_alterada(self):
        with tempfile.TemporaryDirectory() as temporaria:
            pasta = Path(temporaria)
            original, candidato = self.preparar(pasta)
            def recompilar_simulado(arquivo, fontes, nativas=False):
                self.assertFalse(nativas)
                arquivo.write_bytes(b"reconstruido")
            with (
                patch.object(conferencia, "RESUMO_ORIGINAL", conferencia.resumo(original)),
                patch.object(conferencia, "recompilar", recompilar_simulado),
            ):
                self.assertTrue(conferencia.conferir(original, candidato, pasta)["conteudo_python_reproduzido"])
            original, candidato = self.preparar(pasta, alterar_biblioteca=True)
            with (
                patch.object(conferencia, "RESUMO_ORIGINAL", conferencia.resumo(original)),
                patch.object(conferencia, "recompilar", recompilar_simulado),
            ):
                with self.assertRaisesRegex(ValueError, "Biblioteca alterada"):
                    conferencia.conferir(original, candidato, pasta)


if __name__ == "__main__":
    unittest.main()
