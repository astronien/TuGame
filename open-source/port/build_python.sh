#!/bin/bash
# The Python runtime of the on-device port: libtupy.so (python/tupy.c), CPython for Android from python.org, capstone (AArch64 only), lz4, and our small Crypto / PIL modules.
#   tools/ondevice/build_python.sh [--test]     --test: also a runtime of this Linux computer with the same modules, in $PYRT/host, for tests
# Writes app/src/main/jniLibs/arm64-v8a/{libtupy,libpython3.14,libcrypto_python,libcapstone}.so and app/src/main/assets/port/python.zip in $TUGAME, and out/py_test.tgz beside the work folder.
# Needs the NDK, cmake, ninja, curl and a Python 3.14 of this computer ($HOSTPY, else uv installs one in the work folder). Every download has a fixed SHA-256.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd); SRC=$HERE/python
PYRT=${PYRT:-$(dirname "$REPO")/pyrt}; TUGAME=${TUGAME:-$(dirname "$REPO")/tugame}; OUT=${OUT:-$(dirname "$REPO")/out}
NDK=${NDK:-/opt/sdk/ndk/27.2.12479018}; API=30; J=${J:-2}
TC=$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin; CC="$TC/clang --target=aarch64-linux-android$API"
LD="-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=4096 -Wl,--build-id=sha1 -Wl,--gc-sections -Wl,-z,relro,-z,now"
PYV=3.14.11
get() {   # file sha256 url
    mkdir -p "$PYRT/dl"
    [ -f "$PYRT/dl/$1" ] || curl -fsSL --retry 3 -o "$PYRT/dl/$1" "$3"
    echo "$2  $PYRT/dl/$1" | sha256sum -c --quiet || { echo "$1: the SHA-256 differs" >&2; exit 1; }
}
unpack() { local d=$PYRT/src/$1; [ -d "$d" ] || { mkdir -p "$d.tmp"; case $2 in *.whl) unzip -q "$PYRT/dl/$2" -d "$d.tmp";; *) tar xzf "$PYRT/dl/$2" -C "$d.tmp" ${3:-};; esac; mv "$d.tmp" "$d"; }; }
get python-$PYV-aarch64-linux-android.tar.gz 7d4ee7897a964d7045a4f0938d19491583a5e747165d69ad25dfa038189e8ab4 https://www.python.org/ftp/python/$PYV/python-$PYV-aarch64-linux-android.tar.gz
get capstone-5.0.9.tar.gz 0429af292ddc604d3c9344696807e281d5e728db029f00e6a4ea9e3bff1aac9e https://files.pythonhosted.org/packages/39/01/6516910f546fbb996068207b9dd0229b14bc8dae223114d5e0e27d3cad11/capstone-5.0.9.tar.gz
get lz4-4.4.5.tar.gz 5f0b9e53c1e82e88c10d7c180069363980136b9d7a8306c4dca4f760d60c39f0 https://files.pythonhosted.org/packages/57/51/f1b86d93029f418033dddf9b9f79c8d2641e7454080478ee2aab5123173e/lz4-4.4.5.tar.gz
get pyyaml-6.0.5.tar.gz 0a4ff1cc504d5eb9d6b29df2b701379809d9a98a6d30c09a0ae135feb9b3b5f4 https://files.pythonhosted.org/packages/e8/84/61687654a726c5a28b92f74c70745ee9bf769167e0222135399fe183abbe/pyyaml-6.0.5.tar.gz
get fonttools-4.69.1-py3-none-any.whl 20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835 https://files.pythonhosted.org/packages/43/ef/3575cacafe63d7d78b639e815bb3637cd0a66c6365efc5aed636a92cdb12/fonttools-4.69.1-py3-none-any.whl
get stb_image.h dfc2aadda6295f67f677587773f25e5bf8c8ad427ed0db7c518525c91e72e020 https://raw.githubusercontent.com/nothings/stb/21866938dc8288aec83f31bb02e655a0d3847cd7/stb_image.h
get openssl-LICENSE.txt 7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a https://raw.githubusercontent.com/openssl/openssl/openssl-3.5.10/LICENSE.txt
unpack android-python python-$PYV-aarch64-linux-android.tar.gz
unpack capstone capstone-5.0.9.tar.gz --strip-components=1; unpack lz4 lz4-4.4.5.tar.gz --strip-components=1; unpack yaml pyyaml-6.0.5.tar.gz --strip-components=1; unpack fonttools fonttools-4.69.1-py3-none-any.whl
mkdir -p "$PYRT/src/stb"; cp "$PYRT/dl/stb_image.h" "$PYRT/src/stb/"; sed -n '/^ALTERNATIVE A - MIT/,$p' "$PYRT/dl/stb_image.h" | grep -v '^\*/' > "$PYRT/src/stb/LICENSE"
HOSTPY=${HOSTPY:-$(ls -d "$PYRT"/hostpy/cpython-3.14*-linux-*-gnu/bin/python3.14 2>/dev/null | head -1 || true)}
[ -x "$HOSTPY" ] || { UV_PYTHON_INSTALL_DIR=$PYRT/hostpy uv python install 3.14; HOSTPY=$(ls -d "$PYRT"/hostpy/cpython-3.14*-linux-*-gnu/bin/python3.14 | head -1); }
P=$PYRT/src/android-python/prefix; S=$PYRT/src

native() {   # cc flags, python include, python lib folder, out folder, extension suffix, extra link flags
    local cc=$1 inc=$2 lib=$3 out=$4 suf=$5 ld=$6 c="-O2 -fPIC -fvisibility=hidden -ffunction-sections -Wall"
    rm -rf "$out"; mkdir -p "$out/lz4/block" "$out/lz4/frame" "$out/PIL"
    $cc $c -Wextra -fPIE -pie "$SRC/tupy.c" -I"$inc" -L"$lib" -lpython3.14 $ld -Wl,-rpath,'$ORIGIN' -Wl,--enable-new-dtags -o "$out/libtupy.so"
    local z="$S/lz4/lz4libs" x="-shared -DXXH_NAMESPACE=PYLZ4_ -DPY_SSIZE_T_CLEAN -I$inc -I$S/lz4/lz4libs -L$lib -lpython3.14 $ld -Wno-unused-parameter"
    # The Python lz4 package's own C files with the lz4 sources it carries; PYLZ4_USE_SYSTEM_LZ4 stays off
    $cc $c $S/lz4/lz4/_version.c $z/lz4.c $z/lz4hc.c $x -o "$out/lz4/_version$suf"
    $cc $c -O3 $S/lz4/lz4/block/_block.c $z/lz4.c $z/lz4hc.c $x -o "$out/lz4/block/_block$suf"
    $cc $c -O3 $S/lz4/lz4/frame/_frame.c $z/lz4.c $z/lz4hc.c $z/lz4frame.c $z/xxhash.c $x -o "$out/lz4/frame/_frame$suf"
    $cc $c -shared "$SRC/tuimg.c" -I"$S/stb" -lm $ld -o "$out/PIL/_tuimg.so"
}
capstone() {   # build folder, cmake arguments
    local b=$1; shift
    [ -f "$b/libcapstone.so" ] || { cmake -S "$S/capstone/src" -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCAPSTONE_ARCHITECTURE_DEFAULT=OFF -DCAPSTONE_ARM64_SUPPORT=ON -DBUILD_SHARED_LIBS=ON -DCAPSTONE_BUILD_SHARED=ON \
        -DCAPSTONE_BUILD_STATIC=OFF -DCAPSTONE_BUILD_TESTS=OFF -DCAPSTONE_BUILD_CSTOOL=OFF -DCAPSTONE_INSTALL=OFF "$@" > "$b.log" 2>&1 && ninja -C "$b" -j "$J" >> "$b.log" 2>&1; } || { tail -30 "$b.log" >&2; exit 1; }
}
packages() {   # native folder, out folder: the Python packages with their native parts beside them
    local n=$1 o=$2; rm -rf "$o"; mkdir -p "$o/lz4"
    cp -r "$S/capstone/capstone" "$S/fonttools/fontTools" "$S/yaml/lib/yaml" "$SRC/site/Crypto" "$SRC/site/PIL" "$o/"; rm -rf "$o/capstone/lib" "$o/capstone/include"
    (cd "$S/lz4/lz4" && cp __init__.py version.py "$o/lz4/" && cp -r block frame "$o/lz4/")
    cp -r "$n/lz4" "$n/PIL" "$o/"
}
LIC=(PYTHON="$P/lib/python3.14/LICENSE.txt" CAPSTONE="$S/capstone/LICENSE.TXT" LZ4="$S/lz4/LICENSE" PYYAML="$S/yaml/LICENSE" FONTTOOLS="$(ls "$S"/fonttools/fonttools-*.dist-info/licenses/LICENSE)" STB_IMAGE="$S/stb/LICENSE" OPENSSL="$PYRT/dl/openssl-LICENSE.txt" NOTICE="$SRC/NOTICE")
make_tree() { "$HOSTPY" -I "$SRC/make_tree.py" --stdlib "$1" --lib "$SRC/lib" --site "$2"/* --licenses "${LIC[@]}" --out "$3" ${4:+--zip "$4"}; }

A=$PYRT/arm64; JNI=$TUGAME/app/src/main/jniLibs/arm64-v8a; SUF=.cpython-314-aarch64-linux-android.so
native "$CC" "$P/include/python3.14" "$P/lib" "$A" $SUF "$LD"
capstone "$PYRT/capstone-arm64" -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-$API -DCMAKE_SHARED_LINKER_FLAGS="$LD" -DCMAKE_C_VISIBILITY_PRESET=default
packages "$A" "$PYRT/site-arm64"
find "$PYRT/site-arm64" "$A" -name '*.so' -exec "$TC/llvm-strip" --strip-unneeded {} +
mkdir -p "$JNI"
for f in "$A/libtupy.so" "$P/lib/libpython3.14.so" "$P/lib/libcrypto_python.so" "$PYRT/capstone-arm64/libcapstone.so"; do "$TC/llvm-strip" --strip-unneeded -o "$JNI/$(basename "$f")" "$(readlink -f "$f")"; chmod 755 "$JNI/$(basename "$f")"; done
make_tree "$P/lib/python3.14" "$PYRT/site-arm64" "$PYRT/py-arm64" "$TUGAME/app/src/main/assets/port/python.zip"

# every library an arm64 file asks for is Android's own or in the package, and segments are 16 KB aligned
"$HOSTPY" -I "$SRC/check_elf.py" "$TC/llvm-readelf" "$JNI" "$PYRT/py-arm64" libtupy.so libpython3.14.so libcrypto_python.so libcapstone.so

if [ "${1:-}" = --test ]; then
    H=$(dirname "$(dirname "$HOSTPY")"); X=$PYRT/x64
    native cc "$H/include/python3.14" "$H/lib" "$X" .cpython-314-x86_64-linux-gnu.so "-Wl,-rpath,$H/lib"
    capstone "$PYRT/capstone-x64"
    packages "$X" "$PYRT/site-x64"; make_tree "$H/lib/python3.14" "$PYRT/site-x64" "$PYRT/host/py"
    cp "$X/libtupy.so" "$PYRT/capstone-x64/libcapstone.so" "$PYRT/host/"
    echo "this computer's runtime: $PYRT/host/libtupy.so"
fi

# the test folder for a device: adb push to /data/local/tmp/tupy, then sh run.sh
D=$PYRT/device/tupy; rm -rf "$PYRT/device"; mkdir -p "$D/engine/ondevice" "$D/engine/nxnative/dm/gfx/tools" "$OUT"
cp "$JNI"/lib{tupy,python3.14,crypto_python,capstone}.so "$D/"; cp -r "$PYRT/py-arm64" "$D/py"; cp "$SRC/run.sh" "$D/"
cp "$REPO/ondevice/selftest.py" "$D/engine/ondevice/" 2>/dev/null || true
cp "$REPO/nxnative/dm/gfx/tools/forkpool.py" "$D/engine/nxnative/dm/gfx/tools/"
for f in libnxextract.so libdmshxlate.so; do if [ -f "$JNI/$f" ]; then cp "$JNI/$f" "$D/"; fi; done
if [ -d "$OUT/tiny_xlate" ]; then cp -r "$OUT/tiny_xlate" "$D/engine/ondevice/"; fi
chmod 755 "$D"/*.so "$D/run.sh"; tar czf "$OUT/py_test.tgz" -C "$PYRT/device" tupy
ls -la "$JNI" "$TUGAME/app/src/main/assets/port/python.zip" "$OUT/py_test.tgz"
