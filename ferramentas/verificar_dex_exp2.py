"""Confere as instruções Dalvik desassembladas do original e da revisão 2 (Androguard 4.1.4)."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile

from androguard.core.dex import DEX
from loguru import logger

ATIVIDADE = "Lorg/kivy/android/PythonActivity;"
CARGA = "Lorg/kivy/android/PythonActivity$UnpackFilesTask;"
UTILITARIOS = "Lorg/kivy/android/PythonUtil;"
EXTRACAO = "(Landroid/content/Context; Ljava/lang/String; Ljava/io/File; Z)V"
ESPERADOS = {
    (ATIVIDADE, "onCreate", "(Landroid/os/Bundle;)V"),
    (ATIVIDADE, "onNewIntent", "(Landroid/content/Intent;)V"),
    (CARGA, "onPostExecute", "(Ljava/lang/String;)V"),
    (UTILITARIOS, "unpackAsset", EXTRACAO),
    (UTILITARIOS, "unpackPyBundle", EXTRACAO),
}


def examinar(caminho):
    with ZipFile(caminho) as pacote:
        if [nome for nome in pacote.namelist() if nome.endswith(".dex")] != ["classes.dex"]:
            raise ValueError("Conjunto de arquivos DEX inesperado")
        dex = DEX(pacote.read("classes.dex"))
    resumos = {}
    trechos = {}
    saltos = {}
    for metodo in dex.get_encoded_methods():
        identidade = (metodo.get_class_name(), metodo.get_name(), metodo.get_descriptor())
        instrucoes = [(i.get_name(), i.get_output()) for i in metodo.get_instructions()]
        dados = repr((metodo.get_access_flags(), instrucoes)).encode("utf-8", errors="backslashreplace")
        resumos[identidade] = hashlib.sha256(dados).digest()
        if identidade in ESPERADOS:
            trechos[identidade] = instrucoes
            por_endereco = list(metodo.get_instructions_idx())
            indices = {endereco: i for i, (endereco, _) in enumerate(por_endereco)}
            saltos[identidade] = {i: indices[endereco + 2 * instrucao.get_ref_off()]
                                  for i, (endereco, instrucao) in enumerate(por_endereco)
                                  if instrucao.get_name().startswith(("if-", "goto"))}
    return resumos, trechos, saltos


def verificar(original, candidato):
    antes, _, _ = examinar(original)
    depois, trechos, saltos = examinar(candidato)
    if antes.keys() != depois.keys():
        raise ValueError("Conjunto de métodos alterado")
    mudaram = {chave for chave in antes if antes[chave] != depois[chave]}
    if mudaram != ESPERADOS:
        raise ValueError(f"Métodos divergentes do esperado: {sorted(mudaram ^ ESPERADOS)[:12]}")
    inicio = trechos[ATIVIDADE, "onCreate", "(Landroid/os/Bundle;)V"]
    aquecido = trechos[ATIVIDADE, "onNewIntent", "(Landroid/content/Intent;)V"]
    carga = trechos[CARGA, "onPostExecute", "(Ljava/lang/String;)V"]
    instrucoes = "\n".join(operacao + " " + operandos for operacao, operandos in inicio)
    requeridos = ["getWindow()", "8192", "addFlags(I)V", "SDK_INT", "if-lt",
                  "setHideOverlayWindows(Z)V", "android.intent.action.MAIN", "setIntent(", "SDLActivity;->onCreate"]
    anterior = -1
    for requerido in requeridos:
        anterior = instrucoes.index(requerido, anterior + 1)
    if "getIntent()" not in aquecido[0][1] or aquecido[1][0] != "move-result-object":
        raise ValueError("Novo Intent não normalizado")
    codigo = "\n".join(operandos for _, operandos in carga)
    if "getAppRoot()" not in codigo or "getEntryPoint(" not in codigo or "getIntent()" in codigo or "scanDirectory(" in codigo:
        raise ValueError("Caminho de carga Python divergente")
    for nome in ("unpackAsset", "unpackPyBundle"):
        identidade = (UTILITARIOS, nome, EXTRACAO)
        operacoes = trechos[identidade]
        indice = next(i for i, (_, argumentos) in enumerate(operacoes) if "->extractTar(" in argumentos)
        falha = next(i for i in range(indice, len(operacoes)) if operacoes[i][0] == "throw")
        aviso = next(i for i in range(indice, falha) if "->toastError(" in operacoes[i][1])
        if ([op for op, _ in operacoes[indice + 1:indice + 3]] != ["move-result", "if-nez"]
                or "IllegalStateException;" not in operacoes[falha - 1][1]
                or saltos[identidade].get(indice + 2) != falha + 1
                or saltos[identidade].get(aviso + 1) != falha - 2
                or "Log;->v(" not in operacoes[falha - 3][1]
                or not any("FileOutputStream;->write(" in operandos_texto for _, operandos_texto in operacoes[falha + 1:])):
            raise ValueError(f"Tratamento da falha de extração divergente em {nome}")
    print(f"{len(depois)} métodos conferidos. {len(mudaram)} com instruções diferentes.")


if __name__ == "__main__":
    logger.remove()
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("original", type=Path)
    argumentos.add_argument("candidato", type=Path)
    opcoes = argumentos.parse_args()
    verificar(opcoes.original, opcoes.candidato)
