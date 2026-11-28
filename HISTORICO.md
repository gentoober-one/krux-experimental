# Histórico

## 26.06.beta1 · Android 0.2 · Experimental 3.3

Atualizei o OpenSSL para 3.5.9 e o CPython para 3.11.18. A assinatura no Android passou a usar a libsecp256k1 0.8.0 do APK. Esta versão reúne também as alterações das revisões exp.2 e exp.3.2: geração de entropia, conferência de entradas e taxas, backups AES-GCM e correções na leitura de QR. Usei identificador próprio, `selfcustody.github.io.krux.experimental`.

## 26.06.beta1 · Android 0.2 · Experimental 1

Desativei o backup no manifesto e acrescentei exclusões para armazenamento em nuvem e migração entre aparelhos. Mantive o identificador do aplicativo, o DEX, as bibliotecas nativas e os assets da versão original.
