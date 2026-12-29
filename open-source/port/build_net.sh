#!/bin/bash
# The two .NET tools as standalone arm64 Android programs (NativeAOT, no .NET on the device):
#   dm/gfx/tools/dmsh_xlate → libdmshxlate.so      dm/tools/nx_extract → libnxextract.so
#   build_net.sh [out dir]          builds both (default out dir: ../tugame/app/src/main/jniLibs/arm64-v8a beside this repository)
#   build_net.sh --test <out.tgz>   also builds the JIT and the x64 NativeAOT versions, records the JIT outputs on made-up inputs, checks the x64 NativeAOT build against them
#                                   and packs inputs, expected hashes, both arm64 programs and run.sh for a device (needs python3 with `cryptography`)
# Environment: NDK (default /opt/sdk/ndk/27.2.12479018), TU_AOT (work folder, default ../aot beside this repository: SDK, NuGet packages, OpenSSL, copies of the sources; may be deleted)
# Sources are compiled from a copy: nothing is written into the tools' own folders, and their files are used unchanged.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd); W=${TU_AOT:-$(dirname "$REPO")/aot}; NDK=${NDK:-/opt/sdk/ndk/27.2.12479018}
SDK=10.0.405; SDK_SHA=04194d97c08e371b9a91fa0617ad23dc6b228d3f7c776201c01af1433d569f95f3f30c88c6617c3bbc70f54eb8b4c4333a8b02bdb3ec80fb684dce54e2a37da5
SSL=3.5.10; SSL_SHA=809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03
TEST=; [ "${1:-}" = --test ] && { TEST=$2; shift 2; }
OUT=${1:-$(dirname "$REPO")/tugame/app/src/main/jniLibs/arm64-v8a}
mkdir -p "$W/dl" "$OUT"; cd "$W"
export DOTNET_ROOT=$W/dotnet PATH=$W/dotnet:$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin:$PATH NUGET_PACKAGES=$W/nuget DOTNET_CLI_HOME=$W/clihome DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 \
       MSBUILDDISABLENODEREUSE=1 DOTNET_CLI_USE_MSBUILD_SERVER=0 ANDROID_NDK_ROOT=$NDK

[ -x dotnet/dotnet ] || { curl -fsSL -o dl/sdk.tgz "https://builds.dotnet.microsoft.com/dotnet/Sdk/$SDK/dotnet-sdk-$SDK-linux-x64.tar.gz"; echo "$SDK_SHA  dl/sdk.tgz" | sha512sum -c -; mkdir -p dotnet; tar xzf dl/sdk.tgz -C dotnet; }

# The sources in a copy, with the NativeAOT settings beside each project
X=nxnative/dm/gfx/tools/dmsh_xlate; N=nxnative/dm/tools/nx_extract
copy() { rm -rf "$1"; mkdir -p "$1"; tar cf - -C "$REPO" --exclude=obj --exclude=bin $X $N nxnative/dm/third_party/ryujinx | tar xf - -C "$1"; }
copy src; for t in $X $N; do cp "$HERE"/net/Directory.Build.{props,targets} src/$t/; done

# OpenSSL (Apache-2.0), only what .NET's shim needs to compile, static. Android has no libssl for apps, and both tools need it: SHA-256 (dmsh_xlate), AES, SHA-256, HMAC and an RSA check (LibHac)
if [ ! -f ossl-arm64/inst/lib/libcrypto.a ]; then
    [ -f dl/openssl.tgz ] || curl -fsSL -o dl/openssl.tgz "https://deb.debian.org/debian/pool/main/o/openssl/openssl_$SSL.orig.tar.gz"   # Debian's unmodified copy of openssl-$SSL.tar.gz
    echo "$SSL_SHA  dl/openssl.tgz" | sha256sum -c -; rm -rf ossl-src ossl-arm64; mkdir -p ossl-src ossl-arm64/build; tar xzf dl/openssl.tgz -C ossl-src --strip-components=1
    (cd ossl-arm64/build; perl ../../ossl-src/Configure android-arm64 -D__ANDROID_API__=30 no-shared no-module no-tests no-apps no-docs no-engine no-dso no-legacy no-autoload-config no-async no-ui-console \
        no-comp no-quic no-dtls no-ssl3 no-idea no-seed no-camellia no-aria no-bf no-cast no-sm2 no-sm3 no-sm4 no-whirlpool no-md4 no-mdc2 no-rmd160 no-siphash no-blake2 no-scrypt no-srp no-gost no-ct no-cmp \
        no-cms no-ts no-argon2 no-ec2m no-rfc3779 no-rc5 no-ktls no-afalgeng --prefix="$W/ossl-arm64/inst" --libdir=lib --openssldir=/nonexistent -ffunction-sections -fdata-sections \
        && make -j2 build_libs && make install_dev) > ossl-arm64/build.log 2>&1 || { tail -20 ossl-arm64/build.log; exit 1; }
fi

aot() {   # aot <project folder> <RID> <out> [msbuild arguments]
    local p=$1 rid=$2 o=$3 n; n=$(basename "$1"); shift 3; rm -rf "$o"
    dotnet publish "src/$p/$n.csproj" -c Release -m:1 -r "$rid" -o "$W/$o" "$@" < /dev/null > "$o.log" 2>&1 || { grep -v "IL2026\|IL3050" "$o.log" | tail -20; exit 1; }
    if grep "warning IL" "$o.log" | grep -v "Program.cs(23[0-4]"; then echo "[RED] new trim / AOT warnings (above): check that nothing in use is trimmed"; exit 1; fi   # known: dmsh_xlate's JsonArray.Add calls
}
mkdir -p pub pubx
dotnet restore src/$N/nx_extract.csproj -r linux-bionic-arm64 < /dev/null > pub/restore.log 2>&1 || { cat pub/restore.log; exit 1; }   # brings the ILCompiler package, which has the shim's source
if [ ! -f shim-arm64/libSystem.Security.Cryptography.Native.OpenSsl.a ] || [ ossl-arm64/inst/lib/libcrypto.a -nt shim-arm64/libSystem.Security.Cryptography.Native.OpenSsl.a ]; then
    S=$(ls -d nuget/runtime.linux-x64.microsoft.dotnet.ilcompiler/*/native/src/libs/System.Security.Cryptography.Native | tail -1); I=$W/ossl-arm64/inst; rm -rf shim-arm64
    { cmake -S "$S" -B shim-arm64 -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=30 -DCMAKE_BUILD_TYPE=Release -DLOCAL_BUILD=1 \
        -DOPENSSL_INCLUDE_DIR="$I/include" -DOPENSSL_CRYPTO_LIBRARY="$I/lib/libcrypto.a" -DOPENSSL_SSL_LIBRARY="$I/lib/libssl.a" "-DCMAKE_C_FLAGS=-ffunction-sections -fdata-sections" && make -C shim-arm64 -j2; } > shim.log 2>&1 || { tail -20 shim.log; exit 1; }
fi
for t in $X $N; do aot $t linux-bionic-arm64 pub/$(basename $t) -p:CppCompilerAndLinker=aarch64-linux-android30-clang -p:TuSsl="$W/ossl-arm64/inst" -p:TuShim="$W/shim-arm64"; done
check() {   # an Android program: PIE through linker64, 16 KB pages, only libraries every Android has
    llvm-readelf -hlWd "$1" > pub/elf.txt; grep -q "/system/bin/linker64" pub/elf.txt && grep -q "NOW PIE" pub/elf.txt || { echo "[RED] $1: not a PIE for linker64"; exit 1; }
    awk '$1 == "LOAD" && $NF != "0x4000" { bad = 1 } END { exit bad }' pub/elf.txt || { echo "[RED] $1: not aligned for 16 KB pages"; exit 1; }
    if grep NEEDED pub/elf.txt | grep -v '\[lib\(c\|m\|dl\|z\|log\)\.so\]'; then echo "[RED] $1: needs a library Android does not have"; exit 1; fi
}
install -m 755 pub/dmsh_xlate/dmsh_xlate "$OUT/libdmshxlate.so"; install -m 755 pub/nx_extract/nx_extract "$OUT/libnxextract.so"
for f in libdmshxlate libnxextract; do check "$OUT/$f.so"; done
ls -l "$OUT"/lib{dmshxlate,nxextract}.so | awk '{print $5, $NF}'
[ -n "$TEST" ] || exit 0

# ---- the test package: made-up inputs, the JIT build's outputs as the reference ----
copy srcj; for t in $X $N; do n=$(basename $t); dotnet build srcj/$t/$n.csproj -c Release -m:2 -v:q -o "$W/jit/$n" < /dev/null > pub/jit_$n.log 2>&1 || { tail pub/jit_$n.log; exit 1; }; aot $t linux-x64 pubx/$n; done
XJ="dotnet $W/jit/dmsh_xlate/dmsh_xlate.dll"; NJ="dotnet $W/jit/nx_extract/nx_extract.dll"; IT=$REPO/nxnative/dm/third_party/ryujinx/src/Ryujinx.Graphics.Shader/Decoders/InstTable.cs
P=$W/net_test; rm -rf "$P" ref; mkdir -p "$P/shaders" "$P/expected" ref; G="python3 $HERE/net/gen_shaders.py"
hashes() { [ -d "$1" ] || return 0; (cd "$1" && find . -type f | LC_ALL=C sort | tr '\n' '\0' | xargs -0r sha256sum); }
$G probe "$IT" "$P/shaders/probe" 6; (cd "$P/shaders/probe" && $XJ jobs.json "$W/ref/probe" > /dev/null 2>&1) || true; ls ref/probe | sed -n 's/\.spv$//p' > ref/good.txt
$G tiny "$P/shaders/tiny"; $G gs "$P/shaders/gs"; $G mix "$IT" "$P/shaders/mix" 600 ref/good.txt; $G mix "$IT" "$P/shaders/batch" 3600 ref/good.txt
for d in tiny gs probe mix; do rm -rf ref/$d; r=0; (cd "$P/shaders/$d" && $XJ jobs.json "$W/ref/$d" > /dev/null 2> "../$d.err") || r=$?; echo $r > "$P/shaders/$d.rc"; hashes ref/$d > "$P/shaders/$d.sha256"; done
(cd "$P/shaders/batch" && $XJ jobs.json "$W/ref/batch" > /dev/null 2> "$W/ref/batch.err") || true
python3 - "$P/shaders/batch" ref/batch.err <<'PY'
import json, re, sys
from pathlib import Path
d = Path(sys.argv[1]); bad = set(re.findall(r'^\[RED\] (\S+):', Path(sys.argv[2]).read_text(), re.M)); jobs = [j for j in json.loads((d / 'jobs.json').read_text()) if j['key'] not in bad]   # the few programs that do not translate
for k in bad: (d / f'{k}.bin').unlink()
(d / 'jobs.json').unlink(); (d / 's12.json').write_text(json.dumps(jobs[:12]))
for c in range(24): (d / f'jobs{c}.json').write_text(json.dumps(jobs[c::24]))
PY
hashes ref/batch > "$P/shaders/batch.sha256"
python3 "$HERE/net/gen_nca.py" "$P/nca"
while IFS=$'\t' read -r name rc args; do
    a=$(echo "$args" | sed "s,IN/,nca/,g; s,OUT,out/$name,g"); r=0; (cd "$P" && $NJ $a > "expected/$name.stdout" 2>/dev/null) || r=$?
    [ "$rc" = error ] && [ $r -ne 0 ] || [ "$r" = "$rc" ] || { echo "[RED] JIT $name: exit code $r, expected $rc"; exit 1; }
    hashes "$P/out/$name" > "$P/expected/$name.sha256"
    t=$P/nca/truth/$name.sha256; if [ -f "$t" ]; then diff <(sed 's,  ,  ./,' "$t" | sort) <(grep -v romfs_manifest.tsv "$P/expected/$name.sha256" | sort) > /dev/null || { echo "[RED] JIT $name: not the plain files"; exit 1; }; fi
done < "$P/nca/cases.txt"
rm -rf "$P/out"; cp "$HERE/net/run.sh" "$P/"; mkdir -p x64lib; cp pubx/dmsh_xlate/dmsh_xlate x64lib/libdmshxlate.so; cp pubx/nx_extract/nx_extract x64lib/libnxextract.so
echo "== x64: NativeAOT against JIT"; bash "$P/run.sh" "$W/x64lib"
cp "$OUT"/lib{dmshxlate,nxextract}.so "$P/"; tar czf "$TEST" -C "$W" net_test; ls -l "$TEST"
