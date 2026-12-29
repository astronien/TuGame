# The Python library folder of the on-device runtime, and its zip. Runs with a Python of the same minor version as the runtime's (3.14), whose bytecode it writes.
# Usage: make_tree.py --stdlib <lib/python3.14 of the runtime> --out <py folder> [--zip <python.zip>] --site <package folder or .py>... --lib <replacement library folder> [--licenses name=file...]
# The library holds compiled modules only (x.pyc in x.py's place): Python imports them with no source beside them, does not compare times and never writes, so an unpacked zip starts as fast as
# it ever will. Tracebacks through the library show files and lines without the source text. The engine's own .py files are not made here.
import argparse, importlib._bootstrap_external as be, os, shutil, sys, zipfile
from pathlib import Path

DROP = {'test', 'idlelib', 'tkinter', 'turtledemo', 'turtle.py', 'ensurepip', 'venv', 'pydoc_data', 'pydoc.py', '_pyrepl', 'sqlite3', 'curses', 'dbm', 'wsgiref', 'xmlrpc', '__phello__', '__hello__.py',
        'antigravity.py', 'this.py', '_aix_support.py', '_apple_support.py', '_ios_support.py', '_osx_support.py', 'site-packages', '__pycache__', 'lib2to3', 'cProfile.py', 'webbrowser.py',
        'smtplib.py', 'poplib.py', 'imaplib.py', 'ftplib.py', 'nturl2path.py', 'zipapp.py', 'pyclbr.py', 'mailbox.py', 'wave.py', 'multiprocessing/dummy'}
DROP_START = ('config-3.14', 'EXTERNALLY', '_sysconfig_vars', 'build-details')
DROP_EXT = ('_test', 'xx', '_xx', '_ctypes_test', '_ssl', '_sqlite3', '_curses', '_tkinter', '_dbm', '_gdbm', '_remote_debugging', '_lsprof', '_codecs_cn', '_codecs_hk', '_codecs_iso2022', '_codecs_kr',
            '_codecs_tw', 'readline')
SITE_DROP = {'fontTools': {'voltLib', 'mtiLib', 'svgLib', 'ufoLib', 't1Lib', 'tfmLib.py', 'afmLib.py', 'ttx.py', 'help.py', '__main__.py'}}


def compiled(src, dst, shown):   # dst: x.pyc, hash-based and unchecked (no time of the source in it: the same bytes on every build)
    code = compile(src.read_bytes(), shown, 'exec', dont_inherit=True, optimize=0)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(be._code_to_hash_pyc(code, bytes(8), False))


def put(src, dst, shown):
    if src.suffix == '.py': compiled(src, dst.with_suffix('.pyc'), shown)
    else: dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, dst)


def tree(src, dst, shown, drop=frozenset(), keep=lambda rel: True):
    for p in sorted(src.rglob('*')):
        rel = p.relative_to(src)
        if p.is_dir() or p.is_symlink() and not p.exists() or '__pycache__' in rel.parts or p.suffix in ('.pyc', '.pyi', '.typed', '.pyx', '.c', '.h', '.exe', '.bat', '.ps1'): continue
        if any('/'.join(rel.parts[:i + 1]) in drop for i in range(len(rel.parts))) or not keep(rel): continue
        put(p, dst / rel, f'{shown}/{rel.as_posix()}')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stdlib', type=Path, required=True); ap.add_argument('--out', type=Path, required=True); ap.add_argument('--zip', type=Path)
    ap.add_argument('--site', type=Path, nargs='*', default=[]); ap.add_argument('--lib', type=Path, required=True); ap.add_argument('--licenses', nargs='*', default=[]); a = ap.parse_args()
    if sys.version_info[:2] != (3, 14): sys.exit('make_tree.py needs Python 3.14: it writes that version\'s bytecode')
    shutil.rmtree(a.out, ignore_errors=True); std = a.out / 'lib/python3.14'
    def keep(rel):
        if rel.parts[0].startswith(DROP_START): return False
        return rel.parts[0] != 'lib-dynload' or not rel.name.startswith(DROP_EXT)
    tree(a.stdlib, std, '<python>', DROP, keep)
    (std / 'lib-dynload').mkdir(exist_ok=True)
    tree(a.lib, std, '<python>')   # our replacements of library modules
    for s in a.site:
        if s.is_dir(): tree(s, std / 'site-packages' / s.name, f'<python>/{s.name}', SITE_DROP.get(s.name, frozenset()))
        else: put(s, std / 'site-packages' / s.name, f'<python>/{s.name}')
    for x in a.licenses:
        n, f = x.split('=', 1); (a.out / 'LICENSES').mkdir(exist_ok=True); shutil.copyfile(f, a.out / 'LICENSES' / n)
    for p in sorted(a.out.rglob('*'), reverse=True):
        if p.is_dir() and p.name != 'lib-dynload' and not any(p.iterdir()): p.rmdir()
    files = sorted(p for p in a.out.rglob('*') if p.is_file())
    if a.zip:
        a.zip.parent.mkdir(parents=True, exist_ok=True); tmp = a.zip.with_suffix('.tmp')
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in files:
                i = zipfile.ZipInfo(p.relative_to(a.out).as_posix(), (1980, 1, 1, 0, 0, 0)); i.external_attr = 0o644 << 16; i.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(i, p.read_bytes(), compresslevel=9)
        os.replace(tmp, a.zip)
    print(f'{a.out}: {len(files)} files, {sum(p.stat().st_size for p in files) / 2**20:.1f} MB' + (f'; {a.zip.name} {a.zip.stat().st_size / 2**20:.1f} MB' if a.zip else ''))


if __name__ == '__main__': main()
