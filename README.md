# Krux Experimental

## Experimental exp.3.3

Atualizei o OpenSSL para 3.5.9 e o interpretador para CPython 3.11.18. No Android, a derivação e a assinatura ECDSA usam a libsecp256k1 0.8.0 incluída no APK. A avaliação usa carteiras fictícias, Bitcoin Core em regtest e um ensaio de assinatura pela câmera no Galaxy A10s. Esta versão continua destinada a testes, sem fundos reais. [Resultados da exp.3.3](documentacao/REVISAO-EXP3.3.md) · [Compilação das bibliotecas](documentacao/COMPILACAO-NATIVA.md) · [Baixar a exp.3.3](https://github.com/gentoober-one/krux-experimental/releases/tag/v26.06.beta1-android.0.2-exp.3.3).

| Identificação | Valor |
|---|---|
| Pacote | `selfcustody.github.io.krux.experimental` |
| Versão | `26.06.0-exp.3.3`, código `1024260606` |
| SHA-256 do APK | `df2070311467d2536aea5cb13de36b6c193087a89777a7edbd95c99f9f11a885` |
| SHA-256 do certificado | `cb5ce3814683547aefd6005e8d711a9f5929d8358fb72ee6bba12f78c0c9b426` |

## Revisão anterior exp.3.2

A exp.3.2 está em testes com carteiras fictícias. Os novos backups usam AES-GCM com etiqueta de 128 bits e podem ser recuperados fora do aplicativo. A revisão também corrige a leitura de CompactSeedQR e a gravação dos registros no cartão SD. A avaliação para custódia real continua em aberto. [Resultados da exp.3.2](documentacao/REVISAO-EXP3.2.md) · [Backup e recuperação](documentacao/BACKUP-EXP3.2.md).

## Revisão anterior exp.2

Nesta revisão alterei a geração de entropia, a conferência de entradas e taxas antes da assinatura, a gravação dos envelopes cifrados e a proteção da interface Android. A candidata usa um identificador separado. Seu uso indicado continua sendo o teste com carteiras fictícias. [Resultados e limitações](documentacao/REVISAO-EXP2.md) · [Reconstrução da exp.2](documentacao/REPRODUCAO-EXP2.md).

## Primeira experimental publicada

Minha versão de testes do Krux Mobile para Android, baseada na `26.06.beta1.A_02`. Alterei as regras de backup porque o aplicativo pode manter dados de carteira no armazenamento privado. A versão de origem também é destinada a testes com carteiras fictícias. [Lançamento original](https://github.com/selfcustody/KruxMobileApp/releases/tag/26.06.beta1.A_02).

## O que alterei

Desativei o backup no manifesto. Para o Android 12 em diante, acrescentei regras explícitas de exclusão para o backup em nuvem e a transferência entre aparelhos. Cada regra cobre os nove domínios de armazenamento enumerados no XML. [Diferença no manifesto](alteracoes/manifesto.patch) · [Regras de extração](alteracoes/auditoria_exclusao_backup.xml).

Comparei os dois APKs. As 36 entradas de DEX, bibliotecas nativas e assets permaneceram idênticas. O manifesto e a tabela de recursos mudaram. O Apktool também regravou caminhos de recursos. Conferi a assinatura e o alinhamento do pacote. O comportamento de uma restauração entre dois aparelhos ainda precisa de teste. [Resultado da comparação](metadados/validacao.json) · [Análise técnica](documentacao/ACHADOS.md).

## Download

O pré-lançamento reúne o APK, a soma SHA-256 e a comparação com o original. [Baixar a versão experimental](https://github.com/gentoober-one/krux-experimental/releases/tag/v26.06.beta1-android.0.2-exp.1).

| Identificação | Valor |
|---|---|
| Pacote | `selfcustody.github.io.krux` |
| Versão interna do Android | `26.06.0` (código `1024260600`) |
| Android mínimo | 7.0 (API 24) |
| SHA-256 do APK experimental | `633abbba7edc06f57372a6d7830d71334f7c18d2e0fcc9f0cea535658b25f17a` |
| SHA-256 do certificado experimental | `9fbbf468259d4f9d3f84e43eb689bd5ec910d9b9f1574479b70434451700254f` |

O Android identifica esta compilação pelo mesmo nome de pacote do Krux original e por outra assinatura. Para testar, use um aparelho ou emulador dedicado com o pacote livre. [Instalação](documentacao/INSTALACAO.md).

## Reconstrução

Registrei os comandos de reconstrução, assinatura e comparação, além dos testes que dependem de um aparelho. [Reprodução](documentacao/REPRODUCAO.md) · [Testes de regressão](documentacao/REGRESSAO.md).

## Créditos

O aplicativo é do projeto Krux. Minha alteração se concentra no empacotamento Android. [Créditos e licenças](AVISOS.md).
