# Compilação das bibliotecas da exp.3.3

Uso Linux x86-64 para compilar o código ARM e o SDK Android para alinhar e conferir o APK. O APK original tem SHA-256 `f662b9d3f76e30d7785d0acc0e7d7358a595504ac9f62bcab28e5cb80b98ea28`. O diretório de trabalho precisa ter espaço para o NDK extraído, duas árvores de compilação e os fontes.

## Linux

Os comandos abaixo partem da raiz do repositório. Requerem Git, curl, unzip, tar, Perl, CMake, make, GCC e os pacotes de desenvolvimento para compilar o CPython do anfitrião, incluindo zlib. O script confere as fontes e a distribuição do Google antes da compilação.

```bash
repositorio="$PWD"
trabalho="$HOME/krux-compilacao"
original="/caminho/absoluto/Krux_26.06.beta1_Android_0.2.apk"
bash ferramentas/preparar_fontes_nativas.sh "$trabalho" "$original"
for arquitetura in armeabi-v7a arm64-v8a; do
    bash ferramentas/compilar_nativas.sh "$trabalho" "$arquitetura"
    destino="$trabalho/compilacao/$arquitetura/saida"
    PYTHONHASHSEED=0 "$trabalho/anfitriao/python" \
      "$repositorio/ferramentas/atualizar_biblioteca_python.py" \
      "$original" "$arquitetura" "$trabalho" "$destino/stdlib.zip"
    mkdir -p "$trabalho/nativas/$arquitetura"
    cp "$destino"/*.so "$destino/stdlib.zip" "$trabalho/nativas/$arquitetura/"
done
```

Cada arquitetura produz quatro bibliotecas ELF e um arquivo `stdlib.zip`. A relação dos dez SHA-256 está em [nativas-exp33.json](../metadados/nativas-exp33.json). A compilação usa os fontes de OpenSSL extraídos em `$trabalho/openssl-3.5.9`. Um link simbólico para uma árvore externa pode mudar os caminhos incorporados às mensagens da biblioteca.

## APK

Uso o APK Android 0.2 original, a tag `26.06.beta1.A_02` com o submódulo embit, o Apktool 3.0.3 e o `zipalign` do Android. Além das verificações do APK original, a ferramenta compara o bytecode dos módulos modificados com o fonte antes de aplicar cada conjunto de alterações.

```powershell
$env:KRUX_FONTES = 'D:\preparo\KruxMobileApp'
$env:KRUX_PYTHON311 = 'D:\preparo\python311\python.exe'
$env:KRUX_NATIVAS = 'D:\preparo\nativas'
python ferramentas\reconstruir_exp33.py --original $original --apktool $apktool --zipalign $zipalign --saida $alinhado
& $env:KRUX_PYTHON311 ferramentas\conferir_pacote_exp3.py $original $alinhado --fontes $env:KRUX_FONTES --nativas
```

As variáveis `$original`, `$apktool`, `$zipalign` e `$alinhado` representam os caminhos locais. A assinatura é feita depois do alinhamento. O certificado da série experimental tem SHA-256 `cb5ce3814683547aefd6005e8d711a9f5929d8358fb72ee6bba12f78c0c9b426`.

## Transação de ensaio

`ferramentas/regtest_android.py --help` lista os caminhos para o ADB, Android Build Tools, Java e Bitcoin Core. O executor usa CPython 3.11 com `cryptography` e as dependências de recuperação de KRX1. Recebe o SHA-256 do APK e exige um AVD identificado por nome e serial. Cria uma sonda com outro identificador e chave efêmera, executa o núcleo empacotado e remove a sonda. Os dados são gerados em regtest com P2P desligado.

O ensaio de tela usa o APK assinado de distribuição. A sonda usa o mesmo núcleo e substitui o ponto de entrada para permitir a conferência da transação fora do Android. O teste de QR da sonda alimenta o callback da câmera com os pixels gerados pelo codificador.

[OpenSSL](https://openssl-library.org/source/) · [libsecp256k1](https://github.com/bitcoin-core/secp256k1/releases/tag/v0.8.0) · [CPython](https://www.python.org/downloads/release/python-31118/) · [Android NDK](https://developer.android.com/ndk/downloads)
