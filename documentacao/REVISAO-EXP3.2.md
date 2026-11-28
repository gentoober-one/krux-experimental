# Krux Experimental 3.2 para Android

**Decisão de uso em 28 de novembro de 2026.** A candidata permanece experimental. A recuperação de backups e a assinatura BIP84 têm testes com vetores fictícios. Ainda faltam a validação física da candidata e a revisão da implementação que manipula as chaves durante a assinatura. A base Android também conserva dependências antigas. Não recomendo depositar BTC nesta versão.

## Identificação

| Item | Valor |
| --- | --- |
| Versão Android | 26.06.0-exp.3.2, código 1024260605 |
| Pacote | selfcustody.github.io.krux.experimental |
| SHA-256 do APK assinado | 7d4030e5661220e92e29baa7f0be94171466853e003be20ddfb3f13bab9c7183 |
| SHA-256 do certificado v2/v3 | cb5ce3814683547aefd6005e8d711a9f5929d8358fb72ee6bba12f78c0c9b426 |
| SHA-256 das duas construções alinhadas antes da assinatura | 71f2c3408a71f9acf0c248926ab76df51da50762f14b4c56d486a2ae3c9afbeb |
| Plataformas do APK | ARMv7 e ARM64, Android API mínima 24, alvo 32 |

## O que mudou

- A criação de backups de 12 e 24 palavras pede confirmação da senha e usa um sal e um nonce aleatórios por registro. A etiqueta de autenticação passou de 4 bytes no KEF-20 para 16 bytes no novo formato. A recuperação confere também o rótulo antes de retornar as palavras. O formato e o procedimento de migração estão em [Backup e recuperação](BACKUP-EXP3.2.md).
- O aplicativo agora lê e grava os registros do cartão com a mesma implementação de substituição atômica usada na memória interna. Antes, uma falha na leitura do cartão podia fazer a gravação seguinte partir de um dicionário vazio. A revisão recusa sobrescrever um identificador existente, chaves JSON duplicadas e registros cujo arquivo exceda 8 MiB.
- A recuperação por CompactSeedQR preserva os bytes UTF-8 que o decodificador Android entregou. Na revisão anterior, a conversão posterior para Latin-1 podia encurtar os dados. O teste reproduziu a falha na candidata anterior e recuperou a frase esperada na nova, tanto para 16 como para 32 bytes de entropia.
- Em sequências pMofN e BBQr, a montagem rejeita mudanças de formato, totais incompatíveis e conteúdo divergente para o mesmo índice. O adaptador Android limita a saída da descompressão a 4 MiB. A análise de UR, CBOR e PSBT completos continua em aberto.

## Evidência

| Ensaio | Resultado e alcance |
| --- | --- |
| Recuperação em CPython 3.11 | O bytecode do APK cifrou vetores de 12 e 24 palavras. A leitura do registro e do texto do QR produziu a mesma frase. Uma segunda implementação com a biblioteca cryptography confirmou a entropia original. |
| Compatibilidade | Um vetor sintético de cada uma das 12 variantes da tabela KEF foi recuperado com a senha correta. A migração de KEF-20 para KRX1 preservou a entropia. |
| Alterações no backup | Senha incorreta, rótulo trocado, versão desconhecida, truncamento e alterações no sal, nonce, texto cifrado ou etiqueta foram recusados. |
| Carteira e PSBT | Passaram 15 testes de carteira e quatro de tratamento de QR. O Bitcoin Core 29.2 finalizou e aceitou em regtest duas transações BIP84 fictícias, com uma e duas entradas. A assinatura nessas transações foi produzida no computador. |
| Armazenamento POSIX | As gravações concorrentes preservaram os registros. Falhas simuladas antes da substituição, JSON inválido, duplicatas e excesso de tamanho preservaram os bytes do arquivo anterior. |
| Núcleo ARM no emulador | Num pacote de ensaio separado com as mesmas bibliotecas ARMv7 e ponto de entrada substituído, o Android cifrou e recuperou o vetor fictício. Outra biblioteca no Windows autenticou o backup e verificou a assinatura ECDSA de uma mensagem conhecida. O ciclo de cifrar e abrir levou 8,032 s nessa execução sob tradução de ARM. A assinatura de mensagem exercitou o núcleo criptográfico, sem passar pela interface da PSBT. |
| APK assinado no emulador | A atividade chegou ao Kivy em quatro aberturas no Android 11 com tradução ARMv7. A mediana das três reaberturas foi 1.281 ms para apresentar a atividade. A janela estava protegida e o processo original encerrou após Home. Esses tempos se referem ao emulador. |
| Reconstrução | Duas reconstruções a partir do APK de origem tiveram SHA-256 idêntico antes da assinatura. A conferência separada reproduziu o conteúdo Python, verificou o ZIP e comparou as 32 entradas de bibliotecas ARM externas. As extensões contidas nos pacotes Python estão no inventário de 370 objetos ELF. |
| Galaxy A10s | Na exp.3 anterior foram conferidos o endereço e os valores da PSBT, e o aparelho exibiu um QR assinado em duas partes. A assinatura física continua sem verificação independente. A exp.3.2 ainda exige ensaio no aparelho. |

## Condições para reavaliar a custódia

1. **Assinatura e proteção da chave.** No ensaio ARMv7 traduzido, a embit selecionou a implementação Python. A rotina ECDSA usa operações em inteiros Python, inclusive inversão modular com número variável de iterações. A assinatura de teste foi válida. Não foi demonstrada extração de chave. É necessário integrar e testar uma implementação adequada ao tratamento de escalares secretos nas duas ABIs e conferir o caminho realmente selecionado em hardware. A frase permanece acessível ao processo durante o uso. O modelo de ameaça deve explicitar o que acontece se o sistema operacional já estiver comprometido.
2. **Dependências nativas.** O inventário encontrou OpenSSL 1.1.1w e dependências diretas em libpython3.11, _hashlib e _ssl no ARM64. A série 1.1.1 encerrou o suporte público. A reconstrução desta candidata reaproveita esses objetos. A próxima atualização precisa recompilar os consumidores, identificar as versões efetivas nas duas arquiteturas e repetir os testes. A versão identificada, isoladamente, não atribui uma CVE. [Política do OpenSSL](https://openssl-library.org/policies/releasestrat/).
3. **Recuperação e assinatura físicas.** No A10s, criar uma carteira fictícia, restaurar uma cópia externa após uma instalação limpa, conferir um endereço completo em uma segunda implementação, revisar destino, troco e taxa e verificar a assinatura devolvida. Repetir a recuperação com passphrase acentuada, o teste de interrupção da gravação e as medições de câmera, QR e assinatura. Verificar também uma instalação ARM64 física.
4. **Revisão do escopo suportado.** Revisar de forma independente a geração de entropia, os dados que chegam à tela antes da assinatura, os limites de entrada e o formato de recuperação. Multisig, Miniscript, Taproot e Silent Payments continuam com assinatura desativada. O aplicativo Android que deu origem ao projeto também é distribuído para testes. [Lançamento de origem](https://github.com/selfcustody/KruxMobileApp/releases/tag/26.06.beta1.A_02).

## Repetição dos testes

A reconstrução usa os insumos descritos em [Reconstrução da Experimental 3](REPRODUCAO-EXP3.md). Para o ensaio de backup em CPython 3.11, instale PyCryptodome, cryptography e mnemonic em um ambiente isolado. Informe o caminho do APK e o hash conferido. O teste usa entradas públicas e simula o teclado e a câmera. O inventário ELF requer pyelftools.

```powershell
python ferramentas/testar_backup_exp3.py .\Krux-Experimental-3.2.apk --sha256 7d4030e5661220e92e29baa7f0be94171466853e003be20ddfb3f13bab9c7183
python ferramentas/inventariar_elf.py .\Krux-Experimental-3.2.apk .\dependencias-arm.json
```
