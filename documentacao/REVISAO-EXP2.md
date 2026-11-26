# Krux Experimental 2 para Android

**Decisão de uso em 26/11/2026.** A exp.2 é uma candidata para testes com fundos fictícios. Corrigi falhas na geração de entropia, na apresentação de dados da carteira, na conferência de transações e no armazenamento. Ainda não considero esta versão adequada para guardar economias ou assinar transações com BTC real.

## O que examinei

Parti do APK Android 0.2 e conferi o SHA-256 da primeira experimental baixada do GitHub. Para cada módulo Python que alterei, compilei o fonte da tag original e comparei o objeto de código com o bytecode que já vinha no APK. O carregador Android, as bibliotecas e o conteúdo Python foram examinados separadamente. A base documenta finalidade educacional e limitações de manutenção. [Versão de origem](https://github.com/selfcustody/KruxMobileApp/releases/tag/26.06.beta1.A_02) · [Documentação da base](https://github.com/selfcustody/KruxMobileApp/blob/26.06.beta1.A_02/README.md).

| Identificação | SHA-256 |
|---|---|
| Original Android 0.2 | `f662b9d3f76e30d7785d0acc0e7d7358a595504ac9f62bcab28e5cb80b98ea28` |
| Primeira experimental publicada | `633abbba7edc06f57372a6d7830d71334f7c18d2e0fcc9f0cea535658b25f17a` |
| APK exp.2 assinado | `a692e81f7fc708a3e9afaed8fe63cc26788d2047c44d2c1a2b150d11205b754f` |
| Certificado exclusivo da exp.2 | `cb5ce3814683547aefd6005e8d711a9f5929d8358fb72ee6bba12f78c0c9b426` |

Usei o pacote `selfcustody.github.io.krux.experimental` e uma chave de assinatura dedicada. O Android trata a candidata como aplicativo separado. Ela não precisa sobrescrever o original nem importar um arquivo de carteira. O manifesto pede câmera e proteção contra sobreposições. As regras de exclusão de backup e migração da primeira experimental continuam presentes.

## Achados corrigidos

| Área | Evidência e impacto | Alteração na candidata |
|---|---|---|
| Geração da última palavra BIP39 | A escolha automática entre palavras válidas usava um gerador de uso geral inicializado com a temporização da interface. A limitação diz respeito a essa escolha específica. | Usei o gerador criptográfico do sistema e preservei a verificação das palavras candidatas. |
| Geração por câmera | O resumo SHA-256 do quadro servia diretamente de entropia. O fluxo mostrava esse material em hexadecimal antes de formar a frase. O adaptador ainda devolvia um desvio padrão predefinido em certos erros de formato. | Retirei a exibição do material intermediário. O mesmo quadro é avaliado e processado. Misturo 32 bytes do gerador do sistema ao quadro com SHA-256 e um identificador fixo de finalidade. Uma falha na fonte aleatória ou um quadro inválido interrompe essa geração. |
| Revisão e assinatura de PSBT | O resumo somava os valores apresentados nas entradas. Quando as duas representações da saída anterior estavam presentes, faltava conciliar os valores e scripts nesse caminho. Com várias entradas, a assinatura SegWit v0 de uma entrada não autentica os valores das demais. | A revisão e a assinatura conferem os valores, os índices, as referências anteriores, a consistência dos scripts e a taxa não negativa. Para duas ou mais entradas, exijo a transação anterior verificável de cada uma. A regra também se aplica a lotes Taproot. Uma entrada única SegWit compatível continua aceitando a saída testemunhada. Uma entrada legada exige a transação anterior inteira. [Regras de assinatura da BIP174](https://bips.dev/174/#signer). |
| Arquivo privado de envelopes cifrados | Um único arquivo JSON concentra múltiplos registros. Uma gravação interrompida ou duas alterações concorrentes podem afetar mais de um registro. | Cada alteração relê o arquivo sob bloqueio, grava o substituto no mesmo diretório, sincroniza e faz a troca atômica. Um JSON existente inválido interrompe a alteração. Os campos do formato anterior são preservados. Esta mudança se aplica ao armazenamento privado. |
| Entrada do aplicativo e exposição da tela | A atividade exportada continha seleção alternativa de projeto. A atividade principal não estabelecia a proteção de captura antes do SDL. | O carregador usa o projeto empacotado. A janela ativa `FLAG_SECURE` antes do SDL e solicita bloqueio de sobreposições no Android 12 em diante. Removi a permissão de microfone. [Controles de janela no Android](https://developer.android.com/security/fraud-prevention/activities). |
| Sessão de assinatura | O temporizador usado na adaptação do hardware passa por uma simulação. Havia pouca evidência de que o limite de inatividade encerrasse a sessão Android. | Após iniciar o fluxo Krux, a candidata usa relógio monotônico e o limite de inatividade configurado. Quando o Kivy entrega a pausa de uma sessão iniciada ou o limite vence, o aplicativo solicita o fechamento da tarefa e encerra o próprio processo. Um fluxo em andamento pode precisar ser refeito. |
| Inicialização e compatibilidade | A base anuncia x86 e x86_64 embora essas pastas só contenham uma biblioteca auxiliar. O runtime completo existe nas arquiteturas ARM. Duas rotinas de extração podiam prosseguir depois de uma falha. | Mantive as duas arquiteturas ARM, removi as entradas x86 incompletas e fiz as duas rotinas abortarem antes da gravação do marcador de sucesso. |

## Conferências do binário

- Assinaturas Android v2 e v3, estrutura ZIP e alinhamento verificados. As 32 entradas em `lib/arm64-v8a` e `lib/armeabi-v7a` coincidem com o original.
- O pacote Python passou de 242 para 243 entradas. Oito módulos existentes mudaram e um módulo de armazenamento foi acrescentado. A comparação do conteúdo confirmou a lista exata.
- Comparei as instruções desassembladas de 19.632 métodos DEX. Cinco métodos mudaram: a criação da atividade, o recebimento de novas intenções, a conclusão da extração e as duas rotinas de descompactação.
- No bytecode de carteira do APK assinado, nove testes passaram em CPython 3.11 no Windows. Verifiquei recuperação BIP39/BIP84, destinatário, troco, taxa, assinatura SegWit e serialização da PSBT de saída. Os casos com referências inconsistentes, chave errada ou tipo de assinatura não admitido foram rejeitados. No caso de duas entradas, confirmei a recusa na revisão e na assinatura quando faltava a primeira transação anterior, a segunda ou ambas. Esse ensaio usou o backend Python da embit.
- Três grupos de testes exercitaram o fluxo de entropia com dados sintéticos. Oito testes em Linux cobriram manifesto, arquiteturas, backup, integridade e persistência. Entre eles estão doze gravações concorrentes e falhas simuladas antes da substituição do arquivo.
- Repeti a construção a partir de uma segunda cópia dos fontes do commit de origem. O conteúdo descompactado das 96 entradas dos dois APKs alinhados coincidiu. As datas gravadas nas 96 entradas e os hashes dos contêineres ZIP diferiram. A reconstrução reproduziu o conteúdo, sem reproduzir o arquivo byte a byte.

Trecho Smali acrescentado no início de `PythonActivity.onCreate`, antes de iniciar o SDL. O valor `0x2000` corresponde a `FLAG_SECURE`.

```smali
invoke-virtual {p0}, Landroid/app/Activity;->getWindow()Landroid/view/Window;
move-result-object v0
const/16 v1, 0x2000
invoke-virtual {v0, v1}, Landroid/view/Window;->addFlags(I)V
```

## Validação com o Bitcoin Core

Criei uma rede local descartável em `regtest` e usei o código de carteira extraído do APK assinado para assinar duas transações BIP84. O Bitcoin Core 29.2 recombinou cada retorno compacto com a PSBT original, finalizou ambas e as aceitou em `testmempoolaccept`. Cada uma pagou 600.000 satoshis fictícios ao destinatário com taxa de 1.000 satoshis e assinatura `SIGHASH_ALL`. A de uma entrada devolveu 4.999.399.000 satoshis de troco e mediu 141 vbytes. A de duas entradas devolveu 9.999.399.000 satoshis de troco e mediu 208 vbytes. Mantive as conexões com pares desativadas e a mempool ficou vazia.

Esta conferência usou o backend Python no Windows. A passagem da PSBT para o Bitcoin Core foi feita em memória. A leitura dos códigos QR pela câmera e a assinatura no telefone físico continuam pendentes. O APK contém os módulos da embit para seleção de backend e a implementação Python. Ainda é necessário identificar o backend que o processo escolhe no aparelho e avaliar sua resistência a canais laterais.

**Compatibilidade com a carteira que monta a transação.** Ao gastar duas ou mais entradas, exporte a PSBT com as transações anteriores completas. Algumas carteiras omitem esses dados para encurtar o QR. Nesse caso, a exp.2 recusa a assinatura porque a taxa mostrada depende da soma de todas as entradas.

## O que observei no Android

No emulador Android 11, executei o APK definitivo em ARM de 32 bits por tradução. Nas quatro aberturas, o aplicativo chegou ao laço principal da interface Kivy. O Android confirmou a janela protegida e recusou a captura, que retornou zero bytes. A exp.1 permitiu capturar o menu. Após tocar na região de início e voltar à tela inicial do Android, o processo da exp.2 encerrou em até quatro segundos. O processo da exp.1 continuou ativo. A proteção da captura impediu conferir visualmente o menu interno da exp.2. O bloqueio de sobreposições exige Android 12 ou posterior e ficou fora deste ensaio.

Na tradução de ARM64 do mesmo emulador, a exp.1 e uma compilação intermediária da exp.2 encerraram antes do laço principal. O rastreamento indicou instrução ilegal (`SIGILL`) na biblioteca de tradução do emulador. O resultado deixa em aberto o comportamento do APK definitivo em ARM64 físico.

## Desempenho

Para o trecho que resume um quadro RGBA de 640 × 480, a mediana no Windows passou de **2,142 ms para 0,651 ms**. Foram nove amostras de vinte chamadas por implementação. O trecho novo inclui a chamada à fonte aleatória do sistema e evita criar milhares de fatias Python de 128 bytes. A medição cobre apenas essa etapa. Ela não estima o tempo para abrir a câmera, calcular as estatísticas do quadro ou assinar no celular.

Nas três reaberturas do emulador com o processo parado, a mediana para apresentar a atividade foi de 924 ms na exp.1 e 902 ms na exp.2. O primeiro sinal do laço Kivy apareceu em mediana aos 6,804 s e 6,619 s, respectivamente, com sondagem em intervalos de cerca de um segundo. A variação entre medições e a resolução da sondagem impedem concluir que o aplicativo abre mais rápido.

## O que ainda impede a recomendação para BTC real

1. **Dependências nativas.** Identifiquei OpenSSL 1.1.1w no binário ARM64. A série 1.1.1 saiu do suporte público. O manifesto não solicita internet, mas isso não elimina a necessidade de revisar o código nativo empacotado. Não atribuí uma CVE com base somente na versão. Os 15 ELF ARM64 também têm segmentos com alinhamento mínimo de 4 KiB. Uma recompilação das dependências e ensaios em Android com páginas de 16 KiB continuam necessários. [Política de versões do OpenSSL](https://openssl-library.org/policies/releasestrat/) · [Tamanhos de página no Android](https://developer.android.com/guide/practices/page-sizes).
2. **Custódia e recuperação.** Os formatos KEF 20 e 21 usam autenticação GCM de quatro bytes. Preservei o formato para evitar tornar os backups anteriores ilegíveis. Uma evolução desse formato precisa de revisão criptográfica, vetores de compatibilidade e restauração independente. O aplicativo manipula o material secreto no processo Python e não há evidência de isolamento dessa chave em hardware.
3. **Confirmação pelo usuário.** A consistência interna de uma PSBT não comprova sozinha o estado da blockchain. Faltam cobertura ponta a ponta dos formatos multisig, Taproot e Silent Payments, comparação do que é mostrado com o que é assinado em cada fluxo e uma revisão independente.
4. **Ensaios físicos.** Ainda é necessário verificar captura óptica por QR, leitura de retorno por outra carteira, assinatura e recuperação no aparelho ARM, interrupção de energia durante a gravação e comportamento de segundo plano em diferentes versões Samsung/Android. Dados de ensaio devem ser descartáveis.

As alterações, os testes e as instruções de reconstrução estão no projeto local. [Reprodução da exp.2](REPRODUCAO-EXP2.md).
