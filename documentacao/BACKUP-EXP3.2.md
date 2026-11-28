# Backup e recuperação na exp.3.2

A opção de salvar um mnemônico, em memória interna, cartão ou QR, grava a entropia das 12 ou 24 palavras em um envelope KRX1. É um formato desta revisão da Krux Experimental. Para recuperar uma carteira protegida por passphrase BIP39 também é preciso conhecer a passphrase e usar a mesma derivação, conta e rede da carteira original.

## Formato

O cabeçalho contém os bytes hexadecimais FD 4B 52 58, o número de versão 01, um byte de comprimento do rótulo e o rótulo em UTF-8. Em seguida vêm 16 bytes aleatórios de sal e 12 bytes aleatórios de nonce obtidos do sistema operacional. A senha digitada é codificada em UTF-8, sem normalização. Uma senha binária lida por QR usa os bytes entregues pelo leitor.

O corpo usa AES-256-GCM. PBKDF2-HMAC-SHA256 deriva a chave de 32 bytes com o sal e 600.000 iterações. O cabeçalho inteiro, incluindo sal e nonce, é dado autenticado adicional. O arquivo termina com o texto cifrado, do mesmo comprimento que a entropia, e uma etiqueta de 16 bytes. O rótulo fica visível. O QR começa com o prefixo literal **KRX1:** seguido da representação em base 43 do envelope. O JSON local guarda o envelope em base64 no campo histórico b64_kef.

## Recuperação sem o telefone

A ferramenta `ferramentas/recuperar_backup_krx1.py` lê o QR exportado como texto ou uma cópia do JSON. Ela usa a biblioteca `cryptography` para autenticar o arquivo. A opção `--mostrar-palavras` precisa também do pacote Python `mnemonic` e exibe a frase em um terminal interativo. Prepare as dependências antes de usar o computador desconectado. Os exemplos abaixo usam arquivos fictícios.

```powershell
python ferramentas/recuperar_backup_krx1.py qr-ficticio.txt
python ferramentas/recuperar_backup_krx1.py registros-ficticios.json --rotulo ensaio
python ferramentas/recuperar_backup_krx1.py qr-ficticio.txt --mostrar-palavras
```

A ferramenta solicita a senha sem eco no terminal. Para uma senha que foi lida como bytes por QR, a opção `--arquivo-senha` recebe um arquivo com os bytes exatos, inclusive eventuais quebras de linha. A autenticação confirma a integridade do registro. Para confirmar qual carteira foi recuperada, derive e compare um endereço completo numa segunda implementação, usando a passphrase e a conta correspondentes.

## Migração dos registros antigos

A exp.3.2 mantém o leitor de KEF. Para migrar, abra o registro antigo, confira a carteira e exporte uma **nova** cópia. Para gravar no mesmo armazenamento, escolha outro rótulo. Guarde o registro anterior e confira a recuperação da nova cópia antes de qualquer descarte. Um registro KRX1 requer esta revisão ou um leitor compatível. O teste leu um vetor sintético de cada uma das 12 versões KEF que a base conhece e migrou um registro KEF-20. Ainda faltam amostras de exportadores históricos independentes.

## Alcance dos testes

O ensaio em CPython 3.11 carrega o bytecode do APK, substitui teclado e câmera por entradas de teste e exercita os caminhos de armazenamento e QR. A recuperação independente verifica a mesma entropia por outra biblioteca. No Linux, os ensaios de arquivos cobrem concorrência, falha de leitura, falha antes da substituição do arquivo e rejeição de registros duplicados. Interrupção de energia em um cartão físico, recuperação a partir de uma cópia externa no A10s e avaliação criptográfica independente do formato continuam pendentes.
