#!/usr/bin/env bash
# Linux x86_64. Use um diretório dedicado para as fontes e o NDK.
set -euo pipefail
mkdir -p "${1:?diretório de trabalho}"
cd "$1"
original=$(realpath "${2:?caminho absoluto do APK de origem}")
echo "f662b9d3f76e30d7785d0acc0e7d7358a595504ac9f62bcab28e5cb80b98ea28  $original" | sha256sum -c -
obter() {
  local endereco=$1 arquivo=$2 resumo=$3
  if [[ ! -f "$arquivo" ]]; then
    curl --fail --show-error --location --retry 3 --continue-at - --output "$arquivo.parcial" "$endereco"
    echo "$resumo  $arquivo.parcial" | sha256sum -c -
    mv "$arquivo.parcial" "$arquivo"
  fi
  echo "$resumo  $arquivo" | sha256sum -c -
}
obter https://dl.google.com/android/repository/android-ndk-r30-linux.zip ndk.zip 753611f410d002cfcd3f3dc2ef49aad532089d3180b436c060a90bf0fcb64df2
obter https://github.com/openssl/openssl/releases/download/openssl-3.5.9/openssl-3.5.9.tar.gz openssl.tar.gz 603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a
unzip -qo ndk.zip
tar xf openssl.tar.gz
conferir_fonte() {
  local endereco=$1 pasta=$2 versao=$3 revisao=$4
  if [[ ! -d "$pasta/.git" ]]; then git clone --depth 1 --branch "$versao" "$endereco" "$pasta"; fi
  test "$(git -C "$pasta" rev-parse HEAD)" = "$revisao"
  test -z "$(git -C "$pasta" status --porcelain)"
}
conferir_fonte https://github.com/bitcoin-core/secp256k1.git secp256k1 v0.8.0 6e2c8bc4ecdc6e71dbe7a368f360d8d453ce435d
conferir_fonte https://github.com/python/cpython.git cpython v3.11.18 26badd80b6dc7786cd8fb63c3608a31f04754219
conferir_fonte https://github.com/python/cpython.git cpython-anterior v3.11.5 cce6ba91b3a0111110d7e1db828bd6311d58a0a7
for abi in arm64-v8a armeabi-v7a; do
  mkdir -p "base/$abi"
  for nome in libpython3.11.so libssl1.1.so libcrypto1.1.so; do
    unzip -p "$original" "lib/$abi/$nome" > "base/$abi/$nome"
  done
done
mkdir -p anfitriao
cd anfitriao
../cpython/configure --without-ensurepip
make -j"${TRABALHOS:-5}"
