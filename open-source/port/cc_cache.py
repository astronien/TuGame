#!/usr/bin/env python3
# A small compile cache for tools/ondevice/make_recipe.py: the host is built once for each recipe, and all but a few of its 230 sources compile to the same code for every game.
# make_recipe.py makes an NDK folder of links whose clang is this script (overlay()). A compile (-c) is keyed by its preprocessed source (-E -P: a macro of game_profile.h that the source does not
# use leaves no trace) and its flags without paths; anything else (links, C++, assembly) goes to the real clang as it is.
import hashlib, os, shutil, stat, subprocess, sys, tempfile
from pathlib import Path


def overlay(ndk, cache):
    """An NDK in <cache>/ndk whose bin/clang is this script; everything else links to the real one → its folder"""
    ndk, cache = Path(ndk).resolve(), Path(cache).resolve(); top = cache / 'ndk'
    prebuilt = 'toolchains/llvm/prebuilt/linux-x86_64'
    shutil.rmtree(top, ignore_errors=True); (top / prebuilt / 'bin').mkdir(parents=True); (cache / 'objects').mkdir(exist_ok=True)
    def link_rest(rel, skip):
        for p in (ndk / rel).iterdir():
            if p.name not in skip: (top / rel / p.name).symlink_to(p)
    link_rest('.', {'toolchains'}); link_rest('toolchains', {'llvm'}); link_rest('toolchains/llvm', {'prebuilt'}); link_rest(prebuilt, {'bin'}); link_rest(prebuilt + '/bin', {'clang'})
    cc = top / prebuilt / 'bin/clang'
    cc.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{Path(__file__).resolve()}" "{ndk / prebuilt / "bin/clang"}" "{cache / "objects"}" "$@"\n')
    cc.chmod(cc.stat().st_mode | stat.S_IXUSR)
    return top


def main(real, objects, args):
    if '-c' not in args or not any(a.endswith('.c') for a in args): os.execv(real, [real] + args)
    o, dep, src = args[args.index('-o') + 1], args[args.index('-MF') + 1] if '-MF' in args else None, args[args.index('-c') + 1]
    plain, skip = [], False   # the flags without the output, the dependency file, the source and the include folders (their content is in the preprocessed source)
    for a in args:
        if skip: skip = False; continue
        if a in ('-o', '-MF', '-c', '-include'): skip = True; continue
        if a.startswith('-I') or a == '-MMD': continue
        plain.append(a)
    pre = [a for i, a in enumerate(args) if a not in ('-c', '-o', '-MMD', '-MF', o, dep)]
    r = subprocess.run([real, '-E', '-P'] + pre + (['-MMD', '-MT', o, '-MF', dep] if dep else []), capture_output=True)
    if r.returncode: sys.stderr.buffer.write(r.stderr); return r.returncode
    h = hashlib.sha256('\0'.join([real] + plain).encode() + b'\0' + r.stdout).hexdigest(); hit = Path(objects) / (h + '.o')
    if not hit.is_file():
        fd, tmp = tempfile.mkstemp(dir=objects, suffix='.tmp.o'); os.close(fd)
        c = subprocess.run([real] + [tmp if a == o else a for a in args], capture_output=True)
        sys.stderr.buffer.write(c.stderr)
        if c.returncode: os.unlink(tmp); return c.returncode
        if dep and Path(dep).is_file(): Path(dep).write_text(Path(dep).read_text().replace(tmp, o))
        os.replace(tmp, hit)
    shutil.copyfile(hit, o)
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
