#!/usr/bin/env bash
# Dependências de compilação: NDK r30, make, cmake, Perl e CPython 3.11 para o anfitrião.
set -euo pipefail
raiz=$(realpath "${1:?diretório de trabalho}")
abi=${2:?arquitetura Android}
case "$abi" in
  arm64-v8a) plataforma=android-arm64; alvo=aarch64-linux-android; hospedeiro=aarch64-linux-android ;;
  armeabi-v7a) plataforma=android-arm; alvo=armv7a-linux-androideabi; hospedeiro=arm-linux-androideabi ;;
  *) exit 2 ;;
esac
export ANDROID_NDK_ROOT="$raiz/android-ndk-r30"
export PATH="$ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/bin:$PATH"
export LC_ALL=C SOURCE_DATE_EPOCH=0
compilador="${alvo}24-clang"
destino="$raiz/compilacao/$abi"
mkdir -p "$destino/openssl" "$destino/python" "$destino/saida"
cd "$destino/openssl"
if [[ ! -f Makefile ]]; then
  "$raiz/openssl-3.5.9/Configure" "$plataforma" -D__ANDROID_API__=24 no-shared no-module no-dso no-tests no-engine no-legacy no-autoload-config -fPIC "-ffile-prefix-map=../../..=/krux" --prefix=/krux/openssl --openssldir=/krux/openssl/ssl
fi
make -j"${TRABALHOS:-5}" build_libs
cmake -S "$raiz/secp256k1" -B "$destino/secp" \
  -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_ROOT/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI="$abi" -DANDROID_PLATFORM=android-24 -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=OFF \
  -DSECP256K1_BUILD_TESTS=OFF -DSECP256K1_BUILD_EXHAUSTIVE_TESTS=OFF \
  -DSECP256K1_BUILD_BENCHMARK=OFF -DSECP256K1_BUILD_EXAMPLES=OFF \
  -DSECP256K1_ENABLE_MODULE_RECOVERY=ON
cmake --build "$destino/secp" -j4
mapfile -t arquivos < <(find "$destino/secp" -name libsecp256k1.a)
[[ ${#arquivos[@]} == 1 ]]
"$compilador" -shared -Wl,-soname,libkrux_secp256k1.so,-z,max-page-size=16384,-z,relro,-z,now,--no-undefined \
  -Wl,--whole-archive "${arquivos[0]}" -Wl,--no-whole-archive -o "$destino/saida/libkrux_secp256k1.so"
cd "$destino/python"
if [[ ! -f pyconfig.h ]]; then
  CC="$compilador" AR=llvm-ar RANLIB=llvm-ranlib READELF=llvm-readelf ac_cv_file__dev_ptmx=yes ac_cv_file__dev_ptc=no \
    "$raiz/cpython/configure" --host="$hospedeiro" --build="$(sh "$raiz/cpython/config.guess")" \
    --with-build-python="$raiz/anfitriao/python" --without-ensurepip --enable-shared --enable-ipv6 --config-cache
fi
for modulo in _ssl _hashlib; do
  fonte=_ssl.c
  [[ $modulo != _hashlib ]] || fonte=_hashopenssl.c
  "$compilador" -shared -O2 -fPIC -fstack-protector-strong -D_FORTIFY_SOURCE=2 \
    "-ffile-prefix-map=$raiz=/krux" -I. -I"$raiz/cpython/Include" -I"$raiz/cpython/Include/internal" \
    -I"$destino/openssl/include" -I"$raiz/openssl-3.5.9/include" "$raiz/cpython/Modules/$fonte" \
    -Wl,--exclude-libs,ALL,-z,relro,-z,now,-z,max-page-size=16384,--no-undefined \
    "$destino/openssl/libssl.a" "$destino/openssl/libcrypto.a" -L"$raiz/base/$abi" -lpython3.11 -ldl -lm \
    -o "$destino/saida/$modulo.cpython-311.so"
done
# O local de preparação não faz parte dos caminhos do interpretador instalado.
if grep -F -- '-DVPATH=' Makefile | grep -Fq '$(VPATH)'; then
  sed -i '/-DVPATH=/s@$(VPATH)@/krux/cpython@' Makefile
fi
make -j"${TRABALHOS:-5}" CFLAGS="-fPIC -O2 -fstack-protector-strong -ffile-prefix-map=$raiz=/krux" \
  CFLAGSFORSHARED=-fPIC INSTSONAME=libpython3.11.so \
  LDFLAGS="-Wl,-soname,libpython3.11.so,-z,max-page-size=16384,-z,relro,-z,now,--no-undefined" libpython3.11.so
cp libpython3.11.so "$destino/saida/"
llvm-strip --strip-unneeded "$destino"/saida/*.so
