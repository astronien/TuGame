#!/bin/bash
# คอมไพล์แกน libretro ของเครื่องอื่นๆ ด้วยสคริปต์ของแต่ละโครงการเอง (jni/Android.mk) -> app/src/main/jniLibs/arm64-v8a/libcore_<ชื่อ>.so
# ใช้แกนเดียวกับที่ TuGame เปิดผ่าน RetroArch อยู่เดิม ชุดไฟล์เกมและเซฟจึงใช้ต่อกันได้
# วิธีใช้: cores.sh [ชื่อแกน …]
NDK=${ANDROID_NDK:-/opt/sdk/ndk/27.2.12479018}; HERE=$(cd "$(dirname "$0")" && pwd); SRC=${EMU_SRC:-$(cd "$HERE/../../.." && pwd)/emu}; OUT=$HERE/../../app/src/main/jniLibs/arm64-v8a
declare -A REPO=( [fceumm]=libretro-fceumm [snes9x2010]=snes9x2010 [gambatte]=gambatte-libretro [genesis_plus_gx]=Genesis-Plus-GX [picodrive]=picodrive [mednafen_pce_fast]=beetle-pce-fast-libretro
  [mednafen_ngp]=beetle-ngp-libretro [mednafen_wswan]=beetle-wswan-libretro [mednafen_vb]=beetle-vb-libretro [handy]=libretro-handy [stella]=stella2014-libretro [mame2003_plus]=mame2003-plus-libretro
  [fake08]=fake-08 [gw]=gw-libretro [yabasanshiro]=yabause ); declare -A OWNER=( [fake08]=jtothebell )   # commit ที่ใช้อยู่ใน cores.tsv เปลี่ยนรุ่นที่นั่น
# แก้แล้วจาก patches/: fake08 = ตารางที่ไม่มีค่าได้ฟังก์ชันชื่อซ้ำมาแทน เซฟจุดใช้ไม่ได้เลย และ local a-=b; yabasanshiro = ไม่มี BIOS ก็เปิดได้ เซฟแยกไฟล์ต่อเกม และสูตรที่มีเงื่อนไขไม่ปิดสูตรอื่น
for c in ${@:-fceumm snes9x2010 gambatte genesis_plus_gx picodrive mednafen_pce_fast mednafen_ngp mednafen_wswan mednafen_vb handy stella mame2003_plus fake08 gw yabasanshiro}; do
  r=${REPO[$c]}; d=$SRC/$r; pin=$(awk -F'\t' -v c="$c" '$1==c{print $4}' "$HERE/cores.tsv"); [ -d "$d" ] || { git init -q "$d" && git -C "$d" fetch -q --depth 1 "https://github.com/${OWNER[$c]:-libretro}/$r" "${pin:?}" && git -C "$d" checkout -q FETCH_HEAD && git -C "$d" submodule -q update --init --recursive --depth 1 && {
    [ -f "$HERE/patches/$c.patch" ] && git -C "$d" apply "$HERE/patches/$c.patch"; [ $c = fake08 ] && git -C "$d/libs/z8lua" apply "$HERE/patches/fake08.z8lua.patch"; true; }; } || { echo "$c clone ไม่ได้"; continue; }
  # ซอร์สที่โหลดไว้ก่อนจะมีแพตช์นี้ (mame2003_plus = รับสูตรทีละข้อจากแอป)
  [ -f "$HERE/patches/$c.patch" ] && git -C "$d" apply --check "$HERE/patches/$c.patch" 2>/dev/null && git -C "$d" apply "$HERE/patches/$c.patch"
  # Android โหลดไลบรารีที่ใช้ TLS แบบ initial-exec ด้วย dlopen ไม่ได้
  [ $c = mame2003_plus ] && sed -i 's/__thread __attribute__((tls_model("initial-exec")))/__thread/' "$d/src/vidhrdw/stvvid.c"
  mk=$(find "$d" -path '*jni/Android.mk' -not -path '*/deps/*' -not -path '*sh2_dynarec*' | head -1); [ -n "$mk" ] || { echo "$c ไม่มี Android.mk"; continue; }
  p=$(dirname "$(dirname "$mk")")
  if "$NDK/ndk-build" -j2 -C "$(dirname "$mk")" NDK_PROJECT_PATH="$p" APP_BUILD_SCRIPT="$mk" APP_ABI=arm64-v8a APP_PLATFORM=android-30 APP_SUPPORT_FLEXIBLE_PAGE_SIZES=true APP_CFLAGS="-ffile-prefix-map=$SRC/= -O3 -march=armv8.2-a -mtune=cortex-a76 -w" > "$SRC/$c.log" 2>&1; then
    so=$(ls "$p"/libs/arm64-v8a/*.so | grep -v c++_shared | head -1); cp "$so" "$OUT/libcore_$c.so"; "$NDK"/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip --strip-unneeded "$OUT/libcore_$c.so"
    echo "$c $(git -C "$d" rev-parse --short HEAD) $(stat -c %s "$OUT/libcore_$c.so")"
  else echo "$c คอมไพล์ไม่ผ่าน"; tail -5 "$SRC/$c.log"; fi
done
