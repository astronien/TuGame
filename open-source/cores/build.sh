#!/bin/bash
# คอมไพล์ตัวรันแกน libretro ของแอป -> app/src/main/jniLibs/arm64-v8a/libtgemu.so
set -e
NDK=${ANDROID_NDK:-/opt/sdk/ndk/27.2.12479018}; HERE=$(cd "$(dirname "$0")" && pwd); OUT=$HERE/../../app/src/main/jniLibs/arm64-v8a/libtgemu.so
$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android30-clang++ -std=c++17 -O3 -ffast-math -march=armv8.2-a -mtune=cortex-a76 -fPIC -shared -static-libstdc++ -fvisibility=hidden \
  -Wall -Wno-unused-parameter -DEGL_EGLEXT_PROTOTYPES -Wl,-z,max-page-size=16384 -Wl,--gc-sections -s "$HERE/emu.cpp" -o "$OUT" -lEGL -lGLESv3 -laaudio -landroid -llog -ldl
ls -l "$OUT"
