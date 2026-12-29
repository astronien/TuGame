#!/bin/bash
# คอมไพล์แกน mGBA (MPL-2.0) สำหรับตัวเล่นในแอป -> app/src/main/jniLibs/arm64-v8a/libcore_mgba.so
# ใช้: ANDROID_NDK=/opt/sdk/ndk/27.2.12479018 bash tools/emu/core_mgba.sh <ที่เก็บซอร์ส>
set -e
REV=0756cfb
NDK=${ANDROID_NDK:-/opt/sdk/ndk/27.2.12479018}; HERE=$(cd "$(dirname "$0")/../.." && pwd); SRC=${1:-$(dirname "$HERE")/emu/mgba}
[ -d "$SRC" ] || git clone https://github.com/libretro/mgba "$SRC"
[ "$(git -C "$SRC" rev-parse --short=7 HEAD)" = $REV ] || { git -C "$SRC" fetch --depth 1 origin $REV && git -C "$SRC" checkout -q FETCH_HEAD; }
# ปิดสูตรแล้วต้องเอาจุดที่ฝังไว้ในตลับออก ไม่งั้นเปิดใหม่แล้วเกมค้าง และแยกชุดสูตรต่อไฟล์
git -C "$SRC" apply --check "$HERE/tools/emu/patches/mgba.patch" 2>/dev/null && git -C "$SRC" apply "$HERE/tools/emu/patches/mgba.patch"
B=$SRC/build-android; rm -rf "$B"
cmake -S "$SRC" -B "$B" -G Ninja -DCMAKE_TOOLCHAIN_FILE=$NDK/build/cmake/android.toolchain.cmake -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-30 \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="-march=armv8.2-a -mtune=cortex-a76" -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-z,max-page-size=16384" \
  -DBUILD_LIBRETRO=ON -DSKIP_LIBRARY=ON -DBUILD_QT=OFF -DBUILD_SDL=OFF -DBUILD_GL=OFF -DBUILD_GLES2=OFF -DBUILD_GLES3=OFF -DUSE_FFMPEG=OFF -DUSE_DISCORD_RPC=OFF -DUSE_MINIZIP=OFF -DUSE_LIBZIP=OFF -DUSE_LZMA=OFF -DUSE_ZLIB=ON -DUSE_PNG=OFF -DUSE_SQLITE3=OFF -DUSE_ELF=OFF -DUSE_EPOXY=OFF -DUSE_FREETYPE=OFF -DUSE_JSON_C=OFF -DUSE_LUA=OFF -DUSE_EDITLINE=OFF -DENABLE_SCRIPTING=OFF -DENABLE_DEBUGGERS=OFF > "$B.log" 2>&1
ninja -C "$B" >> "$B.log" 2>&1
SO=$(find "$B" -name "mgba_libretro*.so" | head -1)
cp "$SO" "$HERE/app/src/main/jniLibs/arm64-v8a/libcore_mgba.so"
$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip "$HERE/app/src/main/jniLibs/arm64-v8a/libcore_mgba.so"
ls -l "$HERE/app/src/main/jniLibs/arm64-v8a/libcore_mgba.so"
