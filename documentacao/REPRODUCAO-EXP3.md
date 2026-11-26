# Reconstrução da Krux Experimental 3

A revisão está em desenvolvimento. Os testes registrados abrangem arquivos fictícios e transações regtest. A leitura óptica, o ciclo completo de carteira e a compatibilidade no telefone ainda precisam ser verificados.

## Insumos

- APK original Android 0.2, SHA-256 `f662b9d3f76e30d7785d0acc0e7d7358a595504ac9f62bcab28e5cb80b98ea28`.
- Fontes da tag `26.06.beta1.A_02`, commit `5adaa56a01c4ec477abf44c77339b1d2d5f4c77a`. Os módulos recompilados são comparados com o bytecode original antes da aplicação dos patches.
- CPython 3.11, Java 17, Git, Apktool 3.0.3 e Android Build Tools. Os hashes conhecidos do APK original e do Apktool são conferidos pelo construtor.

## Construção

Na raiz do repositório, ajuste os caminhos de acordo com o computador.

```powershell
$env:KRUX_FONTES = (Resolve-Path .\KruxMobileApp).Path
$env:KRUX_PYTHON311 = (Resolve-Path .\python311\python.exe).Path
$original = (Resolve-Path .\Krux_26.06.beta1_Android_0.2.apk).Path
$ferramentas = Join-Path $env:LOCALAPPDATA 'Android\Sdk\build-tools\35.0.0'
python ferramentas\reconstruir_exp3.py --original $original --apktool .\apktool_3.0.3.jar --zipalign "$ferramentas\zipalign.exe" --saida .\krux-exp3-alinhada.apk
```

Assine o APK alinhado usando sua chave e confira o certificado com `apksigner verify --verbose --print-certs`. Um arquivo assinado com certificado diferente não atualiza diretamente uma instalação existente com o mesmo identificador.

## Ensaios

```powershell
$resumo = (Get-FileHash .\krux-exp3.apk -Algorithm SHA256).Hash.ToLower()
& $env:KRUX_PYTHON311 ferramentas\testar_carteira_exp3.py .\krux-exp3.apk --sha256 $resumo
$env:KRUX_APK_TESTE = (Resolve-Path .\krux-exp3.apk).Path
& $env:KRUX_PYTHON311 -m unittest discover -s testes -p teste_qr_bytes.py -v
```

Os testes de bloqueio de armazenamento exigem POSIX. No Linux, execute `python3 -m unittest discover -s testes -v`. Para repetir o ensaio de transação, consulte o comando do Bitcoin Core em [Reconstrução da exp.2](REPRODUCAO-EXP2.md) e aponte para o APK e o hash da exp.3.
