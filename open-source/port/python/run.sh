#!/system/bin/sh
# The check of the on-device Python: push the folder (adb push tupy /data/local/tmp/), then: adb shell sh /data/local/tmp/tupy/run.sh
# Runs with an environment as the app gives it, and once with none. Prints PASS / FAIL lines and a last line.
D=$(cd "$(dirname "$0")" && pwd); T=$D/tmp; mkdir -p "$T"; chmod 755 "$D"/*.so
export TUPY_HOME="$D/py" TU_LIBDIR="$D" NX2A_HOME="$T/nx2a" HOME="$T" TMPDIR="$T" LD_LIBRARY_PATH="$D"
P=$D/libtupy.so; bad=0
t() { name=$1; want=$2; shift 2; got=$("$@" 2>"$T/err"); if [ "$got" = "$want" ]; then echo "PASS $name"; else echo "FAIL $name: got '$got'"; head -5 "$T/err"; bad=$((bad + 1)); fi; }
t start 3.14 "$P" -c 'import sys; print("%d.%d" % sys.version_info[:2])'
t executable "$P $P" "$P" -c 'import sys; print(sys.executable, sys._base_executable)'
t utf8 'utf-8 1 ก' "$P" -I -E -u -X utf8 -c 'import sys; print(sys.stdout.encoding, sys.flags.utf8_mode, chr(0xe01))'
t module 'ok' sh -c "echo '{}' | $P -m json.tool >/dev/null && echo ok"
t child 'child 2' "$P" -c 'import subprocess, sys; print(subprocess.run([sys.executable, "-c", "print(\"child\", 1 + 1)"], capture_output=True, text=True).stdout.strip())'
t bare-environment 'openssl ok' env -i "$P" -c 'import _hashlib, capstone, lz4.block; print("openssl ok")'
t bare-child 'aes' env -i "$P" -c 'import subprocess, sys; print(subprocess.run([sys.executable, "-c", "from Crypto.Cipher import AES; print(\"aes\")"], env={}, capture_output=True, text=True).stdout.strip())'
t cpu-bound 3 env J=3 "$P" -c 'import os; print(os.cpu_count())'
"$P" -c 'import time; time.sleep(30)' & k=$!; sleep 1; kill -TERM $k; wait $k; c=$?; if [ $c = 143 ]; then echo 'PASS sigterm'; else echo "FAIL sigterm: exit $c"; bad=$((bad + 1)); fi
s=$(date +%s%N); "$P" -c pass; e=$(date +%s%N); echo "start time: $(((e - s) / 1000000)) ms"
if [ -f "$D/engine/ondevice/selftest.py" ]; then "$P" "$D/engine/ondevice/selftest.py" || bad=$((bad + 1)); fi
if [ $bad = 0 ]; then echo 'ALL PASS'; else echo "$bad FAILED"; fi
rm -rf "$T"; [ $bad = 0 ]
