#!/bin/bash
# สร้าง ffmpeg ตัวเล็ก (LGPL 2.1) ใช้แปลงคลิป H.264 4:4:4 ของ ArcadeDB ให้ชิปมือถือเล่นได้
# ใช้: ./build-ffmpeg.sh <โฟลเดอร์ซอร์ส FFmpeg n7.1> <โฟลเดอร์ NDK r27>
set -e
SRC=$1; NDK=$2; OUT=$(cd "$(dirname "$0")" && pwd)/app/src/main/jniLibs/arm64-v8a
T=$(echo "$NDK"/toolchains/llvm/prebuilt/*/bin)
cd "$SRC"
./configure --target-os=android --arch=aarch64 --cpu=armv8-a --enable-cross-compile \
  --cc="$T/aarch64-linux-android30-clang" --cxx="$T/aarch64-linux-android30-clang++" \
  --ar="$T/llvm-ar" --nm="$T/llvm-nm" --ranlib="$T/llvm-ranlib" --strip="$T/llvm-strip" \
  --disable-everything --disable-autodetect --disable-doc --disable-debug --disable-network --disable-avdevice --disable-postproc \
  --disable-ffplay --disable-ffprobe --enable-ffmpeg --enable-pic \
  --enable-protocol=file --enable-demuxer=mov --enable-muxer=mp4 --enable-parser=h264,aac \
  --enable-decoder=h264,aac --enable-encoder=mpeg4 --enable-bsf=aac_adtstoasc,h264_mp4toannexb \
  --enable-filter=scale,format,null,anull,aresample,crop,pad \
  --extra-ldflags="-Wl,-z,max-page-size=16384"
make -j"$(nproc)" ffmpeg
mkdir -p "$OUT"; cp ffmpeg "$OUT/libffmpeg.so"; "$T/llvm-strip" "$OUT/libffmpeg.so"; ls -la "$OUT"
