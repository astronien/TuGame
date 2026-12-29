# check_elf.py <llvm-readelf> <jniLibs folder> <py folder> <jni file>...: the arm64 files need only Android's public libraries or the package's own, and every segment is 16 KB aligned
import re, subprocess, sys
from pathlib import Path
SYSTEM = {'libc.so', 'libm.so', 'libdl.so', 'liblog.so', 'libz.so', 'libandroid.so'}
readelf, jni, py, names = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:]
bad = 0
for f in [jni / n for n in names] + sorted(py.rglob('*.so')):
    t = subprocess.run([readelf, '-hdlW', str(f)], capture_output=True, text=True, check=True).stdout
    need = set(re.findall(r'\(NEEDED\).*\[(.+?)\]', t)); lost = need - SYSTEM - set(names)
    small = [x for x in re.findall(r'^\s*LOAD .* (0x[0-9a-f]+)$', t, re.M) if int(x, 16) < 0x4000]
    if lost or small or 'AArch64' not in t: bad += 1; print(f'[RED] {f.name}: needs {sorted(lost)}, small alignment {small}')
    if f.parent == jni: print(f'{f.name}: {re.search(r"Type:\s+(\S+)", t)[1]}, needs {", ".join(sorted(need))}' + (', runpath ' + m[1] if (m := re.search(r'RUNPATH.*\[(.+?)\]', t)) else ''))
print('ELF check:', 'failed' if bad else 'ok'); sys.exit(bool(bad))
