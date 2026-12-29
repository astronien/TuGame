#!/usr/bin/env python3
# engine.zip: what the port runs on the handheld, and nothing else: porter/, ondevice/, the Python tools of nxnative/, their data files, the gamepad themes of the recipes' games, the overlay's font.
# No C sources, no tests, no pages, no game profile (a recipe brings its own).   make_engine.py <engine.zip> --recipes <recipes.json> [--tiny <tiny_xlate folder>] [--unpack <dir>]
# The list is checked: the engine is unpacked alone and its modules imported from there.
import argparse, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]; NX = REPO / 'nxnative'; DM = NX / 'dm'
CHECK = '''import sys, pathlib; root = pathlib.Path(sys.argv[1]); sys.path[:0] = [str(root), str(root / "ondevice")]
import events, commands, recipes, fake, port, porter.pipeline as p, porter.dumps, porter.romfs_pack
from porter.upstream import nsp, NXNATIVE
assert root in pathlib.Path(p.__file__).parents and root in pathlib.Path(NXNATIVE).parents
need = [*nsp.tool_files(NXNATIVE), p.UI_FONT, p.DM / "tools/make_ext_font.py", p.DM / "tools/patch_nso.py", p.DM / "android/apk/mkapk.py", p.DM / "settings.tsv", p.DM / "android/overlay_default.tsv",
        *(p.DM / "android/tools" / n for n in ("shader_vk.py", "dmsv.py", "shader_products.py", "spv_module.py", "spv_builder.py", "spv_half.py", "spv_precise.py", "spv_texture_offsets.py", "spv_nonuniform.py"))]
bad = [str(f) for f in need if not f.is_file()]
assert not bad, bad
for t in sys.argv[2:]:
    d = p.android_profile.theme(t); assert all((d / f).is_file() for f in ("theme.tsv", *(f"{l}.png" for l in p.android_profile.LAYOUTS))), d'''


def files(titles, tiny):   # {name in the engine: file}
    out = {}
    def add(p, name=None): out[name or p.relative_to(REPO).as_posix()] = p
    for d in (REPO / 'porter', REPO / 'ondevice', DM / 'games', DM / 'tools', DM / 'gfx/tools', DM / 'android/tools', DM / 'android/apk'):
        for p in sorted(d.glob('*.py')): add(p)
    for p in (NX / 'scripts/build_ipa_from_nsp.py', DM / 'settings.tsv', DM / 'games/settings.tsv', DM / 'gfx/tools/dmsh_chain.lock', DM / 'ios/tools/ios_metal.py', DM / 'android/overlay_default.tsv', DM / 'android/themes/themes.tsv'):
        if p.is_file(): add(p)
    for p in (*REPO.glob('LICENSE*'), *NX.glob('LICENSE*')): add(p)
    sys.path[:0] = [str(DM / 'android/tools')]; import android_profile   # noqa: E402
    for t in {android_profile.theme(t) for t in titles} | {android_profile.THEMES / 'ergo'}:
        for p in sorted(t.iterdir()):
            if p.is_file(): add(p)
    for p in sorted((DM / 'android/themes').glob('LICENSE*')): add(p)
    font = DM / 'third_party/fusion-pixel-font'
    for p in sorted(font.rglob('*')):
        if p.is_file() and (p.suffix == '.txt' or p.name.endswith('zh_tw.nxpf')): add(p)
    if tiny:
        for p in sorted(Path(tiny).rglob('*')):
            if p.is_file(): add(p, 'ondevice/tiny_xlate/' + p.relative_to(tiny).as_posix())
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--recipes', required=True); ap.add_argument('--tiny'); ap.add_argument('--unpack', help='also unpack the engine there (tests)'); a = ap.parse_args()
    titles = [r['title_id'] for r in json.loads(Path(a.recipes).read_text(encoding='utf-8'))]; fs = files(titles, a.tiny); out = Path(a.out); tmp = out.with_suffix('.tmp')
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in sorted(fs): i = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; i.external_attr = 0o644 << 16; z.writestr(i, fs[n].read_bytes())
    with tempfile.TemporaryDirectory(prefix='nx2a_engine_') as t:
        dst = Path(a.unpack) if a.unpack else Path(t) / 'engine'; shutil.rmtree(dst, ignore_errors=True)
        with zipfile.ZipFile(tmp) as z: z.extractall(dst)
        env = {k: v for k, v in os.environ.items() if not k.startswith(('DM_', 'PYTHON'))}
        r = subprocess.run([sys.executable, '-c', CHECK, str(dst), *titles], env=dict(env, NX2A_HOME=t, PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=os.environ.get('PYTHONPATH', '')), cwd=t, capture_output=True, text=True)
    if r.returncode: tmp.unlink(); sys.exit(f'[RED] the engine does not run alone:\n{r.stderr[-2000:]}')
    tmp.replace(out); print(f'{out.name}: {len(fs)} files, {out.stat().st_size / 2**20:.1f} MB; its modules import from it alone')


if __name__ == '__main__': main()
