import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as xml

from ferramentas.reconstruir_exp2 import ANDROID, ATIVIDADE, BIBLIOTECAS_ARM, PACOTE, corrigir_arquiteturas, proteger_manifesto


class TesteManifestoExperimental(unittest.TestCase):
    def test_anuncia_somente_arquiteturas_completas(self):
        with tempfile.TemporaryDirectory() as temporaria:
            raiz = Path(temporaria)
            for abi in ("arm64-v8a", "armeabi-v7a", "x86", "x86_64"):
                pasta = raiz / abi
                pasta.mkdir()
                for nome in BIBLIOTECAS_ARM if abi.startswith("arm") else ["libimage_processing_util_jni.so"]:
                    (pasta / nome).write_bytes(b"teste")
            with self.assertRaises(ValueError):
                corrigir_arquiteturas(raiz)
            resumo = hashlib.sha256(b"teste").hexdigest()
            with patch("ferramentas.reconstruir_exp2.RESUMOS_X86", {"x86": resumo, "x86_64": resumo}):
                corrigir_arquiteturas(raiz)
            self.assertEqual({p.name for p in raiz.iterdir()}, {"arm64-v8a", "armeabi-v7a"})

    def preparar(self):
        raiz = xml.Element("manifest", package="selfcustody.github.io.krux")
        for nome in ("CAMERA", "RECORD_AUDIO"):
            xml.SubElement(raiz, "uses-permission", {ANDROID + "name": "android.permission." + nome})
        aplicativo = xml.SubElement(raiz, "application", {ANDROID + "allowBackup": "false"})
        xml.SubElement(aplicativo, "activity", {ANDROID + "name": ATIVIDADE})
        xml.SubElement(aplicativo, "provider", {ANDROID + "authorities": "selfcustody.github.io.krux.androidx-startup"})
        return raiz

    def test_permissoes_e_pacote_independente(self):
        raiz = self.preparar()
        proteger_manifesto(raiz)
        self.assertEqual(raiz.get("package"), PACOTE)
        self.assertEqual(raiz.find("application/provider").get(ANDROID + "authorities"), PACOTE + ".androidx-startup")
        self.assertEqual(raiz.find("application").get(ANDROID + "allowBackup"), "false")
        permissoes = {p.get(ANDROID + "name") for p in raiz.findall("uses-permission")}
        self.assertEqual(permissoes, {"android.permission.CAMERA", "android.permission.HIDE_OVERLAY_WINDOWS"})

    def test_rejeita_origem_inesperada(self):
        raiz = self.preparar()
        xml.SubElement(raiz, "uses-permission", {ANDROID + "name": "android.permission.INTERNET"})
        with self.assertRaises(ValueError):
            proteger_manifesto(raiz)
