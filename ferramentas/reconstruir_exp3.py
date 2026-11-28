"""Constrói a revisão experimental 2 em um pacote Android independente."""
import hashlib
from xml.etree import ElementTree as xml

if __package__:
    from .reconstruir import ANDROID, aplicar_alteracoes, principal
else:
    from reconstruir import ANDROID, aplicar_alteracoes, principal

PACOTE = "selfcustody.github.io.krux.experimental"
ATIVIDADE = "org.kivy.android.PythonActivity"
ATIVIDADE_ORIGINAL = "50fe0140f83aa9bb2dc6d6ab6e4dea7d3d536299fb223c2683721cf8805358d0"
CARGA_ORIGINAL = "421a232aba80dd9d9ba9ad802319478c9f907c16b50940972cbb9a67d31d77ac"
UTILITARIOS_ORIGINAIS = "0e8204594050956c98e2308c8e938f18ec164b026e59797a62516fb4a3f055bd"
BIBLIOTECAS_ARM = {
    "libSDL2.so", "libSDL2_image.so", "libSDL2_mixer.so", "libSDL2_ttf.so", "libcrypto1.1.so",
    "libffi.so", "libfreetype.so", "libiconv.so", "libimage_processing_util_jni.so", "libmain.so",
    "libpng16.so", "libpybundle.so", "libpython3.11.so", "libsqlite3.so", "libssl1.1.so", "libzbar.so",
}
RESUMOS_X86 = {
    "x86": "723027573b57c5fd3523df28f8aaa604f3756c41f6c3ed7bbd6618ae1aea4337",
    "x86_64": "db5793f6be2305d0ac1ff6dc3a60154df355e27119380432bc68b580a74121b5",
}

# A janela já existe quando o Android chama onCreate. Protege-a antes do SDL.
INICIO_PROTEGIDO = """    invoke-virtual {p0}, Landroid/app/Activity;->getWindow()Landroid/view/Window;
    move-result-object v0
    const/16 v1, 0x2000
    invoke-virtual {v0, v1}, Landroid/view/Window;->addFlags(I)V

    sget v1, Landroid/os/Build$VERSION;->SDK_INT:I
    const/16 v2, 0x1f
    if-lt v1, v2, :janela_protegida
    const/4 v1, 0x1
    invoke-virtual {v0, v1}, Landroid/view/Window;->setHideOverlayWindows(Z)V

    :janela_protegida
    new-instance v0, Landroid/content/Intent;
    const-string v1, "android.intent.action.MAIN"
    invoke-direct {v0, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V
    invoke-virtual {p0, v0}, Landroid/app/Activity;->setIntent(Landroid/content/Intent;)V
"""

def trocar_unico(texto, antes, depois):
    if texto.count(antes) != 1:
        raise ValueError("Trecho esperado ausente ou ambíguo")
    return texto.replace(antes, depois)


def ler_smali(arquivo, resumo):
    texto = arquivo.read_text(encoding="utf-8")
    if hashlib.sha256(texto.encode()).hexdigest() != resumo:
        raise ValueError(f"Classe de origem divergente: {arquivo.name}")
    return texto


def corrigir_arquiteturas(bibliotecas):
    if {p.name for p in bibliotecas.iterdir()} != {"arm64-v8a", "armeabi-v7a", *RESUMOS_X86}:
        raise ValueError("Arquiteturas de origem divergentes")
    for arquitetura in ("arm64-v8a", "armeabi-v7a"):
        if {p.name for p in (bibliotecas / arquitetura).iterdir() if p.is_file()} != BIBLIOTECAS_ARM:
            raise ValueError(f"Conjunto ARM incompleto em {arquitetura}")
    remover = []
    for arquitetura, resumo in RESUMOS_X86.items():
        pasta = bibliotecas / arquitetura
        arquivo = pasta / "libimage_processing_util_jni.so"
        if list(pasta.iterdir()) != [arquivo] or hashlib.sha256(arquivo.read_bytes()).hexdigest() != resumo:
            raise ValueError(f"Conteúdo de origem divergente em {arquitetura}")
        remover.append(arquivo)
    for arquivo in remover:
        arquivo.unlink()
        arquivo.parent.rmdir()


def proteger_atividade(pasta):
    arquivo = pasta / "PythonActivity.smali"
    texto = ler_smali(arquivo, ATIVIDADE_ORIGINAL)
    metodo = ".method protected onCreate(Landroid/os/Bundle;)V\n"
    texto = trocar_unico(texto, metodo + "    .locals 2", metodo + "    .locals 3\n\n" + INICIO_PROTEGIDO)
    cabecalho = ".method protected onNewIntent(Landroid/content/Intent;)V\n    .locals 3"
    texto = trocar_unico(texto, cabecalho, cabecalho + """
    invoke-virtual {p0}, Landroid/app/Activity;->getIntent()Landroid/content/Intent;
    move-result-object p1
""")
    arquivo.write_text(texto, encoding="utf-8")

    # O carregador inicia exclusivamente a partir da raiz privada do aplicativo.
    carga = pasta / "PythonActivity$UnpackFilesTask.smali"
    texto = ler_smali(carga, CARGA_ORIGINAL)
    inicio = texto.index("    .line 130\n")
    fim = texto.index("    .line 157\n    :cond_2\n", inicio) + len("    .line 157\n    :cond_2\n")
    ambiente = """    const-string v1, "ANDROID_APP_PATH"
    const-string v2, "ANDROID_ARGUMENT"
    const-string v3, "ANDROID_ENTRYPOINT"
    const/4 v4, 0x1

"""
    texto = texto[:inicio] + ambiente + texto[fim:]
    texto = trocar_unico(texto, "    :catch_0\n    :goto_1\n", "")
    carga.write_text(texto, encoding="utf-8")


def proteger_extracao(pasta):
    arquivo = pasta / "PythonUtil.smali"
    texto = ler_smali(arquivo, UTILITARIOS_ORIGINAIS)
    for nome in ("unpackAsset", "unpackPyBundle"):
        inicio = texto.index(f".method public static {nome}(")
        fim = texto.index(".end method", inicio)
        metodo = texto[inicio:fim]
        # Os dois caminhos de erro (aviso visual ou log) abortam antes do marcador.
        metodo = trocar_unico(metodo, "    goto :goto_1", "    goto :falha_de_extracao")
        metodo = trocar_unico(metodo, "    :cond_3\n    :goto_1", """    :falha_de_extracao
    new-instance p3, Ljava/lang/IllegalStateException;
    invoke-direct {p3, p1}, Ljava/lang/IllegalStateException;-><init>(Ljava/lang/String;)V
    throw p3

    :cond_3""")
        texto = texto[:inicio] + metodo + texto[fim:]
    arquivo.write_text(texto, encoding="utf-8")


def remover_registro_ambiente(bibliotecas):
    chamada = b"print('os.environ is', os.environ)"
    substituicao = b"#" + b" " * (len(chamada) - 1)
    for arquitetura in ("arm64-v8a", "armeabi-v7a"):
        arquivo = bibliotecas / arquitetura / "libmain.so"
        conteudo = arquivo.read_bytes()
        if conteudo.count(chamada) != 1:
            raise ValueError("Inicializador inesperado em " + arquitetura)
        arquivo.write_bytes(conteudo.replace(chamada, substituicao))


def proteger_manifesto(raiz):
    original = "selfcustody.github.io.krux"
    if raiz.get("package") != original:
        raise ValueError("Identificador de origem divergente")
    aplicativo = raiz.find("application")
    atividades = aplicativo.findall("activity")
    if len(atividades) != 1 or atividades[0].get(ANDROID + "name") != ATIVIDADE:
        raise ValueError("Atividade divergente")
    permissoes = {item.get(ANDROID + "name"): item for item in raiz.findall("uses-permission")}
    if set(permissoes) != {"android.permission.CAMERA", "android.permission.RECORD_AUDIO"}:
        raise ValueError("Permissões de origem divergentes")
    permissoes["android.permission.RECORD_AUDIO"].set(ANDROID + "name", "android.permission.HIDE_OVERLAY_WINDOWS")
    raiz.set("package", PACOTE)
    provedores = aplicativo.findall("provider")
    if len(provedores) != 1 or provedores[0].get(ANDROID + "authorities") != original + ".androidx-startup":
        raise ValueError("Provedor de origem divergente")
    provedores[0].set(ANDROID + "authorities", PACOTE + ".androidx-startup")


def preparar(pasta, nativas=False):
    if __package__:
        from .proteger_conteudo_exp3 import proteger_arquivo
    else:
        from proteger_conteudo_exp3 import proteger_arquivo
    aplicar_alteracoes(pasta)
    arquivo = pasta / "AndroidManifest.xml"
    arvore = xml.parse(arquivo)
    proteger_manifesto(arvore.getroot())
    xml.register_namespace("android", ANDROID[1:-1])
    arvore.write(arquivo, encoding="utf-8", xml_declaration=True)

    corrigir_arquiteturas(pasta / "lib")
    remover_registro_ambiente(pasta / "lib")
    classes = pasta / "smali/org/kivy/android"
    proteger_atividade(classes)
    proteger_extracao(classes)
    conteudo = pasta / "assets/private.tar"
    proteger_arquivo(conteudo, nativas)
    with conteudo.open("rb") as entrada:
        marca = hashlib.file_digest(entrada, "sha256").hexdigest()
    arquivo = pasta / "res/values/strings.xml"
    texto = trocar_unico(arquivo.read_text(encoding="utf-8"), ">KruxApp<", ">Krux Experimental 3<")
    texto = trocar_unico(texto, ">a2e0f04060110f925911d292e443ca04e0a996d2<", f">{marca}<")
    arquivo.write_text(texto, encoding="utf-8")

    arquivo = pasta / "apktool.yml"
    texto = trocar_unico(arquivo.read_text(encoding="utf-8"), "versionCode: 1024260600", "versionCode: 1024260605")
    texto = trocar_unico(texto, "versionName: 26.06.0\n", "versionName: 26.06.0-exp.3.2\n")
    arquivo.write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    principal(preparar, extrair_codigo=True, normalizar=True)
