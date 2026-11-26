# Reconstrução da Krux Experimental 2

A candidata usa o identificador `selfcustody.github.io.krux.experimental`, versão `26.06.0-exp.2`, código `1024260602`. Ela instala em um espaço de dados próprio. A instalação não importa carteiras do Krux oficial ou da primeira experimental.

## Material de origem

- APK Android 0.2 da tag `26.06.beta1.A_02`, SHA-256 `f662b9d3f76e30d7785d0acc0e7d7358a595504ac9f62bcab28e5cb80b98ea28`. [Lançamento da base](https://github.com/selfcustody/KruxMobileApp/releases/tag/26.06.beta1.A_02).
- Fontes da mesma tag, commit `5adaa56a01c4ec477abf44c77339b1d2d5f4c77a`. O processo compara os oito módulos que serão recompilados com os objetos de código do APK original. [Árvore da versão](https://github.com/selfcustody/KruxMobileApp/tree/5adaa56a01c4ec477abf44c77339b1d2d5f4c77a).
- Python para a ferramenta de construção (3.11 ou superior), CPython 3.11 para compilar o conteúdo do APK, Git, Java 17, Apktool 3.0.3 e Android Build Tools 35.0.0. Usei CPython 3.11.9 com otimização 2 para reproduzir os módulos da origem.

## Construção

Execute na raiz do repositório. Ajuste os quatro caminhos de entrada conforme a instalação local.

```powershell
$env:KRUX_FONTES = (Resolve-Path .\KruxMobileApp).Path
$env:KRUX_PYTHON311 = (Resolve-Path .\python311\python.exe).Path
$original = (Resolve-Path .\Krux_26.06.beta1_Android_0.2.apk).Path
$ferramentas = Join-Path $env:LOCALAPPDATA 'Android\Sdk\build-tools\35.0.0'
python ferramentas\reconstruir_exp2.py --original $original --apktool .\apktool_3.0.3.jar --zipalign "$ferramentas\zipalign.exe" --saida .\krux-exp2-alinhada.apk
```

O processo aplica os patches de entropia, persistência, sessão e transações sobre cópias temporárias dos fontes. Recompila os módulos Python, remonta as classes Android e inclui regras de backup. O carregador recebe uma identificação nova para o conteúdo Python. Os binários ARM da base são preservados. As duas entradas x86 que continham apenas uma biblioteca auxiliar são omitidas.

## Assinatura e testes

Utilize uma chave própria para assinar outra compilação. O Android exige o mesmo certificado para atualizar a instalação existente com o mesmo identificador de pacote. O comando de conferência da carteira executa os módulos do APK identificado pelo hash. Use-o somente sobre o binário construído e conferido por você.

```powershell
& "$ferramentas\apksigner.bat" sign --ks .\chave-local.p12 --out .\Krux-Experimental-2.apk .\krux-exp2-alinhada.apk
& "$ferramentas\apksigner.bat" verify --verbose --print-certs .\Krux-Experimental-2.apk
& "$ferramentas\zipalign.exe" -c -P 16 4 .\Krux-Experimental-2.apk
& $env:KRUX_PYTHON311 ferramentas\conferir_pacote_exp2.py $original .\Krux-Experimental-2.apk
$resumo = (Get-FileHash .\Krux-Experimental-2.apk -Algorithm SHA256).Hash.ToLower()
& $env:KRUX_PYTHON311 ferramentas\testar_carteira.py .\Krux-Experimental-2.apk --sha256 $resumo
```

Para comparar os métodos DEX, execute `python ferramentas/verificar_dex_exp2.py ORIGINAL.apk CANDIDATA.apk` em um ambiente com Androguard 4.1.4. Os testes de concorrência e de falha de gravação exigem um sistema POSIX. Em Linux, execute `python3 -m unittest discover -s testes -v` na raiz.

Para repetir a medição de entropia, prepare uma cópia dos fontes da tag, aplique `git apply` com o caminho absoluto de `alteracoes/entropia-android.patch` nessa cópia e passe o diretório resultante a `ferramentas/testar_entropia.py`. O ensaio mede o SHA-256 de um quadro sintético no computador. A velocidade de captura e leitura de QR no Android exige medição separada.

Para repetir a validação independente no Windows, extraia o Bitcoin Core 29.2 e guarde o ZIP oficial junto ao arquivo `SHA256SUMS` da mesma versão. A ferramenta compara os executáveis com o ZIP e a soma registrada, inicia um nó temporário em regtest com as conexões P2P desativadas e o encerra ao final. [Distribuição do Bitcoin Core 29.2](https://bitcoincore.org/bin/bitcoin-core-29.2/).

```powershell
$pastaCore = (Resolve-Path .\bitcoin-29.2\bin).Path
& $env:KRUX_PYTHON311 ferramentas\testar_regtest.py .\Krux-Experimental-2.apk --sha256 $resumo --bitcoind "$pastaCore\bitcoind.exe" --bitcoin-cli "$pastaCore\bitcoin-cli.exe" --pacote-core .\bitcoin-29.2-win64.zip --saida .\teste-regtest.json
```
