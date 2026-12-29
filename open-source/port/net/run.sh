#!/system/bin/sh
# Checks libdmshxlate.so and libnxextract.so on a device against the outputs of the .NET (JIT, x64) build, on made-up inputs. Usage: [QUICK=1] [KEEP=1] sh run.sh [folder with the two files, default: here]
# QUICK: without the batch and the stress runs; KEEP: leaves out/ for a look
cd "${0%/*}" || exit 1
B=${1:-.}; case $B in /*) ;; *) B=$PWD/$B;; esac
X=$B/libdmshxlate.so; N=$B/libnxextract.so; chmod 755 "$X" "$N" 2>/dev/null; rm -rf out; mkdir -p out; bad=0
now() { date +%s%N | cut -c1-13; }
ok() { echo "PASS $1 (${2} ms)${3:+  $3}"; }
no() { echo "FAIL $1: $2"; bad=$((bad + 1)); }
# same <dir> <list>: the folder holds exactly the listed files with these hashes
same() { [ "$( (cd "$1" 2>/dev/null && find . -type f | wc -l) )" -eq "$(wc -l < "$2")" ] || return 1; [ -s "$2" ] || return 0; l=$PWD/$2; (cd "$1" && sha256sum -c "$l" >/dev/null 2>&1); }

for d in tiny gs probe mix; do   # translator sets; probe holds programs that must fail, with the same messages
  t=$(now); (cd shaders/$d && "$X" jobs.json "$OLDPWD/out/$d" > "$OLDPWD/out/$d.log" 2> "$OLDPWD/out/$d.err"); r=$?; t=$(($(now) - t))
  [ $r -eq "$(cat shaders/$d.rc)" ] || { no "translate $d" "exit code $r"; head -3 out/$d.err; continue; }
  if same out/$d shaders/$d.sha256 && cmp -s out/$d.err shaders/$d.err; then ok "translate $d" $t "$(cat out/$d.log)"; else no "translate $d" "different output"; fi
done
[ -n "$QUICK" ] || for p in 1 4 6; do   # the batch as shader_vk.py runs it: chunks spread over p processes
  t=$(now); i=0
  while [ $i -lt $p ]; do (c=$i; while [ -f shaders/batch/jobs$c.json ]; do (cd shaders/batch && "$X" jobs$c.json "$OLDPWD/out/batch$p" >> "$OLDPWD/out/batch$p.$i.log" 2>&1) || echo bad >> out/batch$p.bad; c=$((c + p)); done) & i=$((i + 1)); done
  wait; t=$(($(now) - t))
  if [ ! -f out/batch$p.bad ] && same out/batch$p shaders/batch.sha256; then ok "batch, $p processes" $t "$(($(wc -l < shaders/batch.sha256) / 2 * 1000 / t)) shaders/s"; else no "batch, $p processes" "different output"; fi
done
if [ -z "$QUICK" ]; then t=$(now); r=0   # start-up and shut-down under load: 100 rounds of 6 processes at once
while [ $r -lt 100 ]; do i=0; while [ $i -lt 6 ]; do (cd shaders/batch; "$X" s12.json "$OLDPWD/out/st$r" > "$OLDPWD/out/st.$r.$i.log" 2>&1; c=$?; [ $c -eq 0 ] || echo "round $r: exit code $c: $(tail -2 "$OLDPWD/out/st.$r.$i.log")" >> "$OLDPWD/out/st.bad") & i=$((i + 1)); done; wait; r=$((r + 1)); done
r=1; while [ $r -lt 100 ]; do for f in out/st0/*; do cmp -s "$f" "out/st$r/${f##*/}" || echo "round $r: ${f##*/} differs" >> out/st.bad; done; r=$((r + 1)); done; t=$(($(now) - t))
if [ -f out/st.bad ]; then no "stress, 600 runs" "$(wc -l < out/st.bad) bad"; head -5 out/st.bad; else ok "stress, 600 runs" $t; fi; fi
while read -r name rc args; do
  a=$(echo "$args" | sed "s,IN/,nca/,g; s,OUT,out/$name,g"); t=$(now); "$N" $a > out/$name.stdout 2> out/$name.stderr; r=$?; t=$(($(now) - t))
  [ "$rc" = error ] && [ $r -ne 0 ] && rc=$r   # an unhandled exception: only "not 0" is promised
  [ $r -eq "$rc" ] || { no "extract $name" "exit code $r, expected $rc"; head -5 out/$name.stderr; continue; }
  mkdir -p out/$name
  if ! same out/$name expected/$name.sha256; then no "extract $name" "different files"; elif ! cmp -s out/$name.stdout expected/$name.stdout; then no "extract $name" "different messages"; else ok "extract $name" $t; fi
done < nca/cases.txt
t=$(now); for i in 1 2 3 4; do rm -rf out/direct_base; "$N" nca/direct.keys nca/direct_base.nsp - out/direct_base >/dev/null 2>&1; done; t=$(($(now) - t)); s=$(wc -c < nca/direct_base.nsp); echo "extract speed: $((s * 4 / t / 1049)) MB/s (4 x $((s / 1048576)) MB, start-up and file writing included)"
[ $bad -eq 0 ] && echo "ALL PASS" || echo "$bad FAILED"
[ -z "$KEEP" ] && rm -rf out
exit $bad
