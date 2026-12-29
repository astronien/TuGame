#!/bin/bash
# Everything of the on-device port into the app (CONTRACT.md "Files in the APK"): app/src/main/assets/port/{python.zip,engine.zip,recipes/,recipes.json,VERSION} and jniLibs/arm64-v8a.
#   tools/ondevice/stage.sh [--recipes] [--runtime]     --recipes: make the recipes again; --runtime: the Python runtime and the two native tools too (else only when they are missing)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd); W=$(dirname "$REPO"); TUGAME=${TUGAME:-$W/tugame}; OUT=${OUT:-$W/out}; export TUGAME OUT NDK=${NDK:-/opt/sdk/ndk/27.2.12479018}
PORT=$TUGAME/app/src/main/assets/port; JNI=$TUGAME/app/src/main/jniLibs/arm64-v8a; RECIPES=0; RUNTIME=0
for a in "$@"; do case $a in --recipes) RECIPES=1;; --runtime) RUNTIME=1;; *) echo "stage.sh [--recipes] [--runtime]" >&2; exit 2;; esac; done
mkdir -p "$PORT" "$JNI" "$OUT"
missing() { for f in "$@"; do [ -f "$f" ] || return 0; done; return 1; }
if [ $RUNTIME = 1 ] || missing "$PORT/python.zip" "$JNI"/{libtupy,libpython3.14,libcapstone}.so; then bash "$HERE/build_python.sh"; fi
if [ $RUNTIME = 1 ] || missing "$JNI"/{libnxextract,libdmshxlate}.so; then bash "$HERE/build_net.sh"; fi
# the recipes: again when asked, when there are none, or when a source of theirs is newer (the host's code, the profiles, the list)
if [ $RECIPES = 1 ] || missing "$OUT/recipes/recipes.json" || [ -n "$(find "$HERE/recipes.tsv" "$HERE/make_recipe.py" "$REPO/nxnative/dm/host" "$REPO/nxnative/dm/gfx" "$REPO/nxnative/dm/android" "$REPO/nxnative/dm/games" \
    -newer "$OUT/recipes/recipes.json" -type f \( -name '*.[chS]' -o -name '*.inc' -o -name '*.tsv' -o -name 'make_recipe.py' -o -name 'build.py' \) -print -quit)" ]; then
  python3 "$HERE/make_recipe.py" --out "$OUT/recipes" --cache "$OUT/recipe-cache" --jobs 2 || echo '[RED] some recipes were left out (see above); the others are used'
fi
rm -rf "$PORT/recipes"; mkdir -p "$PORT/recipes"; cp "$OUT"/recipes/*.zip "$PORT/recipes/"; cp "$OUT/recipes/recipes.json" "$PORT/recipes.json"
TINY=$OUT/tiny_xlate; [ -d "$TINY" ] || { TINY=; echo '[RED] no tiny_xlate folder: the self-test on the device cannot check a translation'; }
python3 "$HERE/make_engine.py" "$PORT/engine.zip" --recipes "$PORT/recipes.json" ${TINY:+--tiny "$TINY"} --unpack "$OUT/engine"
(cd "$PORT" && find . -type f ! -name VERSION -print0 | sort -z | xargs -0 sha256sum; cd "$JNI" && sha256sum lib{tupy,python3.14,capstone,nxextract,dmshxlate}.so) | sha256sum | cut -c1-12 > "$PORT/VERSION"
echo "VERSION $(cat "$PORT/VERSION"); assets $(du -sm "$PORT" | cut -f1) MB, native libraries $(du -sm "$JNI" | cut -f1) MB"
