# Krux Experimental 3.3 para Android

**Decisão de 28 de novembro de 2026. Mantenho esta versão para testes.** As transações de ensaio passaram pela validação independente. No Galaxy A10s, a atualização, a restauração pela câmera e a assinatura de uma PSBT de ensaio também passaram. Ainda falta concluir a revisão da pilha de câmera e das demais dependências nativas. A carteira pública usada nos ensaios, com fingerprint `73c5da0a` e endereço terminado em `306fyu`, é conhecida e pode ser gasta por qualquer pessoa.

## O que alterei

- **OpenSSL 3.5.9 LTS.** Recompilei as extensões `_ssl` e `_hashlib` para ARM de 32 e 64 bits. O código do OpenSSL está vinculado estaticamente a elas. Retirei do APK as duas bibliotecas compartilhadas da série 1.1.1. Conferi as dependências ELF dos 368 objetos, inclusive os que ficam dentro do arquivo Python. Encontrei zero referências dinâmicas às duas bibliotecas retiradas. [OpenSSL](https://openssl-library.org/source/)
- **CPython 3.11.18.** Recompilei o interpretador, comparei seus símbolos com os exigidos pelos módulos da distribuição e atualizei 118 módulos da biblioteca padrão em cada arquitetura. Preservei as adaptações Android de `site.py` e `ctypes/util.py`. [Versão de segurança do CPython](https://www.python.org/downloads/release/python-31118/)
- **libsecp256k1 0.8.0.** A derivação de chaves e a assinatura ECDSA em Android usam a biblioteca nativa do APK. O vinculador usa o diretório nativo da instalação Android, confere a inicialização do contexto e valida os comprimentos dos parâmetros. Corrigi também o tamanho do índice de recuperação na interface C e o uso de memória gravável nos resultados. Retirei a seleção automática do assinador Python no Android. O teste de ausência da biblioteca, com o bytecode do APK e a interface Java simulada, interrompeu a importação. [Código e versão da libsecp256k1](https://github.com/bitcoin-core/secp256k1/releases/tag/v0.8.0)

## Resultados com o APK assinado

| Ambiente | O que conferi | Resultado |
|---|---|---|
| Android 11 em AVD, aplicativo de distribuição, ARM de 32 bits | Atualização da exp.3.2 para a exp.3.3, abertura do Kivy, proteção da janela e encerramento da sessão ao sair | Passou |
| Android 11 em AVD, sonda com o núcleo ARM de 32 bits do APK | Carregamento efetivo de OpenSSL, PBKDF2, RIPEMD-160, criação de contexto TLS, BIP84, assinatura, releitura dos pixels do QR e recuperação independente de backup | Passou nas duas transações |
| ARM64 em QEMU com Bionic do Android API 24 | Interpretador, OpenSSL e assinador extraídos do APK. Derivação, assinatura e backup com adaptadores de interface simulados | As duas assinaturas passaram no Bitcoin Core. Interface e câmera fora deste ensaio |
| Windows, CPython 3.11 | 15 testes de carteira, 4 de QR, recuperação independente de backups de 12 e 24 palavras e conferência de alterações em backups | Passou. O teste de carteira no Windows usa o assinador Python de referência |
| Linux | 15 testes do repositório executados e 228 testes do projeto libsecp256k1 | Passaram. Os 4 testes de QR que dependem do APK e dos fontes foram executados separadamente no Windows |
| Galaxy A10s, Android 11, ARM de 32 bits | Atualização sobre a exp.3, SHA-256 da cópia instalada, abertura do Kivy, restauração por SeedQR, leitura óptica da PSBT, revisão dos valores e assinatura | Passou. A geração de carteira nova e a recuperação após instalação limpa ficaram fora deste ensaio |

Cada ambiente de assinatura produziu duas transações BIP84 com `SIGHASH_ALL`. Usei uma e duas entradas maduras, conferi destinatário e troco e validei a taxa de 1.000 satoshis. No Android de 32 bits o retorno utilizado pelo coordenador veio da releitura dos quadros gerados pelo aplicativo. Em cada caso, Bitcoin Core 29.2 concluiu `finalizepsbt` e aceitou a transação em `testmempoolaccept`. Rodei o nó em regtest, sem pares e sem transmissão.

## Ensaio no Galaxy A10s

O aparelho é um SM-A107M com Android 11, firmware `A107MUBS6CWD3` e patch de segurança de 1º de março de 2023. Instalei a exp.3.3 sobre a exp.3 sem desinstalar. As configurações foram preservadas, e o SHA-256 da cópia instalada coincidiu com o do arquivo de entrega. O registro do processo não mostrou falhas de OpenSSL ou de bibliotecas nativas. A captura de tela pelo ADB saiu vazia, como esperado com a proteção da janela.

Restaurei a carteira pública de ensaio pelo SeedQR com a câmera do aparelho e obtive a fingerprint `73c5da0a`. Em seguida, li pela câmera uma PSBT de mainnet com entrada fictícia de 100.000 satoshis, destino de 60.000, troco de 39.000 e taxa de 1.000. Conferi esses valores na tela antes de assinar. Li as duas partes do QR assinado com a webcam do computador. A transação devolvida coincidiu com a original e a chave foi a de `m/84h/0h/0h/0/0`. Recalculei a mensagem BIP143 e verifiquei a assinatura ECDSA com a biblioteca `cryptography`. Como a entrada é fictícia, o Bitcoin Core não se aplica a este ensaio.

## Tempos no emulador Android 11

| Entradas | Assinatura | Quadros do QR | Leitura por quadro | Cifrar e abrir o backup |
|---:|---:|---:|---:|---:|
| 1 | 38 ms | 3 | 33–133 ms | 6848 ms |
| 2 | 91 ms | 8 | 20–189 ms | 6594 ms |

A interface do APK de distribuição chegou ao laço principal do Kivy em 19905 ms e 15235 ms, em duas aberturas com o processo parado. Os valores são observações desse computador com tradução ARM. A conversão e a decodificação do QR foram medidas com quadros RGBA sintéticos. Foco, iluminação e latência da câmera física precisam de medição no aparelho.

## Pendências para custódia

1. **Aparelho e recuperação.** O A10s usado nos ensaios está no patch de março de 2023, o último que a Samsung registra para a variante SM-A107M. Faltam a geração de uma carteira nova e a recuperação de uma cópia externa após instalação limpa. A segurança do sistema que recebe a frase e mostra o destinatário também afeta a custódia. [Firmware do Galaxy A10s](https://doc.samsungmobile.com/SM-A107M/009387190927/por-br.html)
2. **ARM64 pelo aplicativo completo.** No AVD Android 11, a tradução ARM64 parou em uma instrução válida de `_Py_HashDouble`. A imagem Android 13 disponível recusou a ABI arm64-v8a. A execução separada com QEMU e Bionic permitiu verificar o núcleo e as assinaturas. Ainda falta o teste da interface ARM64 em um aparelho.
3. **Dependências e compatibilidade.** A distribuição herdou, entre outros componentes, Pillow 8.4.0, Kivy 2.3.0 e NumPy 1.22.3. O callback da câmera usa Pillow para converter quadros antes da leitura por ZBar. Os metadados de versão identificam o que deve ser revisto. Atribuir uma falha específica exige conferir o código e o caminho utilizado. Há 360 objetos ELF com alinhamento de segmentos inferior a 16 KiB. A compatibilidade com aparelhos que usam essas páginas está pendente. [Compatibilidade de páginas no Android](https://developer.android.com/guide/practices/page-sizes)
4. **Modalidades.** Os resultados de assinatura se aplicam ao fluxo testado de chave única BIP84. Taproot e políticas complexas continuam bloqueados para assinatura nesta revisão. O projeto original também desaconselha usar a versão móvel para poupança ou chaves importantes. [FAQ da Krux](https://selfcustody.github.io/krux/faq/)

## Identidade e reprodução

| Item | Valor |
|---|---|
| Arquivo | `Krux-Experimental-3.3.apk` |
| Pacote | `selfcustody.github.io.krux.experimental` |
| Versão | `26.06.0-exp.3.3`, código `1024260606` |
| SHA-256 do APK assinado | `df2070311467d2536aea5cb13de36b6c193087a89777a7edbd95c99f9f11a885` |
| SHA-256 do certificado | `cb5ce3814683547aefd6005e8d711a9f5929d8358fb72ee6bba12f78c0c9b426` |
| SHA-256 das duas construções alinhadas antes da assinatura | `8ba6e4e8d9d2d805423cc7cfb40849c0818014055b86a20d0cdb0ee6706994bc` |

Repeti a compilação em outro diretório e conferi os dez resultados, cinco por arquitetura. Os arquivos coincidiram byte a byte. A reconstrução do APK alinhado também coincidiu em duas execuções. As três licenças das bibliotecas recompiladas estão incluídas no APK.

Conferi as assinaturas Android v2 e v3. Recuperei pelo ADB a cópia instalada no AVD e comparei o SHA-256 com o arquivo de entrega. O manifesto declara câmera e proteção contra sobreposição de janela. A permissão de internet está ausente.
