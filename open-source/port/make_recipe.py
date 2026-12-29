#!/usr/bin/env python3
# The recipes of the on-device port (CONTRACT.md "Recipes"): our data for a game, and the Android host compiled from its profile, so the handheld needs no compiler. Never anything from a game.
#   make_recipe.py [<title ID>...] [--out <dir>] [--ndk <NDK>] [--jobs 2] [--cache <dir>] [--profiles <dir>]     (no title ID: every row of recipes.tsv)
# <out>/<title ID>.zip   recipe.json; profile/ (dm/games/<title ID> without pages, tables only the iOS chain reads, and the shader tables, which the port makes again from the player's files:
#                        recipe.json keeps the hashes of ours); host/libdmhost.so (release); host/dmhost (the same as a program) for a game whose shaders its own decoder unpacks
# <out>/common.zip       the Turnip drivers and libadrenotools, once for every recipe that needs them (recipe.json common: {name beside the host: name here})
# <out>/recipes.json     every recipe.json's main fields, without unzipping
# --profiles: folders <title ID>/ with a whole profile that is not in the repository: a survey game's, from <game folder>/<title ID>_build/profile of a port made on a computer.
# A game whose host does not compile is reported and left out; the others go on. Exit code 1 then.
import argparse, hashlib, io, json, os, re, shutil, subprocess, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; REPO = HERE.parents[1]; DM = REPO / 'nxnative/dm'
sys.path[:0] = [str(HERE), str(REPO)]; import cc_cache   # noqa: E402
TURNIP = {'r8': 'kimchi-v26.0.0-R8', 'r11': 'kimchi-v25.3.0-R11'}
DRIVER = {'010075101EF84000': 'r11'}   # Stray: R8 hangs the GPU there (its android.tsv); every other turnip profile was tested with R8
ADRENOTOOLS = ('libadrenotools.so', 'libhook_impl.so', 'libmain_hook.so', 'libfile_redirect_hook.so', 'libgsl_alloc_hook.so')
# Games whose shader archives only the game's own Oodle / LZ5 decodes: the port runs it (host/dmhost). From porter's check_graphics (profile_guess.py shader_sources), which needs the game files
DECODER = {'0100606026F12000', '010075101EF84000', '0100AD80208A8000', '01001300232F4000', '01005270232F2000', '01001F5010DFA000', '0100F43008C44000', '01006C300E9F0000', '0100B8A026F14000'}
LEFT_OUT = {'0100AD80208A8000': 'main has 134.6 MB of code and the game 128,463 shaders: more memory than an 8 GB handheld has free', '0100C49025D3E000': 'main has 185 MB of code: the rewrite does not fit in 8 GB of memory'}
# Versions a profile does not register (porter derives a profile for them) but that ran on this handheld from a port made on a computer: {title ID: [(version, display, {module: build ID})]}. The
# recipe registers them, and its host gets the alias headroom such a derived port has (porter/pipeline.py alias_headroom): address space only
ALSO = {'0100ECD018EBE000': [('v0', '1.0.0', {'main': '78f37bb55d015be3b368ec22af595455'})]}   # Paper Mario: The Thousand-Year Door, its base game; patches.py has this build's patches
TABLES = ('shader_map.tsv', 'shader_facts.tsv', 'shader_pairs.tsv')
SKIP = re.compile(r'README\.md|shader_map\.tsv\.conflicts\.tsv|pso_manifest\.tsv(\.gz)?|bf_want\.tsv|c1_full\.tsv|cb_extent\.tsv|vk_capture\.tsv|gl_capture\.tsv|\.DS_Store')


def rows():   # recipes.tsv
    out = {}
    for ln in (HERE / 'recipes.tsv').read_text(encoding='utf-8').splitlines():
        if ln.strip() and not ln.startswith('#'):
            t, fps, tested, size, ram, note = ln.split('\t')
            out[t] = dict(fps=int(fps) if fps != '-' else None, tested=tested == '1', size_hint=int(float(size) * 2**30) if size != '-' else None, ram_mb=int(ram) if ram != '-' else None, notes_th=note)
    return out


def data_hash(p):   # a table's rows without its comment lines, as nsp.split_shaders compares them
    return hashlib.sha256(b'\n'.join(ln for ln in p.read_bytes().splitlines() if not ln.startswith(b'#'))).hexdigest()


def write_zip(path, files):   # reproducible: no times
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n in sorted(files, key=lambda n: (n != 'recipe.json', n)):
            i = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; i.external_attr = 0o644 << 16; z.writestr(i, files[n], compresslevel=9)
    tmp = path.with_suffix('.tmp'); tmp.write_bytes(b.getvalue()); tmp.replace(path)
    return len(b.getvalue())


def strip(ndk, src, dst):
    subprocess.run([str(ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip'), '--strip-unneeded', str(src), '-o', str(dst)], check=True); return dst.read_bytes()


class Maker:
    def __init__(self, a):
        self.a, self.ndk = a, Path(a.ndk); self.work = Path(a.cache); self.out = Path(a.out); self.out.mkdir(parents=True, exist_ok=True); self.work.mkdir(parents=True, exist_ok=True)
        self.cc = cc_cache.overlay(self.ndk, self.work); self.common = {}; self.rows = rows()

    def profile(self, tid):   # the game's whole profile without its pages, in <cache>/profiles/<title ID>
        src = next((d for d in ([Path(self.a.profiles) / tid] if self.a.profiles else []) + [DM / 'games' / tid] if (d / 'game.tsv').is_file()), None)
        if not src:
            survey = (DM / 'games' / tid / 'android.tsv').is_file()
            raise ValueError('a survey profile: its game.tsv is made from the game files at each port, so no host can be compiled for it (--profiles <folder> with one from a port made on a computer)' if survey else 'no profile')
        dst = self.work / 'profiles' / tid; shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst, ignore=lambda d, ns: [n for n in ns if SKIP.fullmatch(n) or n == '__pycache__'])
        if src != DM / 'games' / tid and (DM / 'games' / tid).is_dir():   # a survey game's Android files, as they are now (porter does the same)
            for f in (DM / 'games' / tid).iterdir():
                if f.is_dir(): shutil.copytree(f, dst / f.name, dirs_exist_ok=True)
                elif f.name != 'game.tsv' and not SKIP.fullmatch(f.name): shutil.copyfile(f, dst / f.name)
        at = dst / 'android.tsv'
        if not at.is_file(): raise ValueError('not ported to Android (no android.tsv)')
        at.write_text(''.join(ln for ln in at.read_text(encoding='utf-8').splitlines(True) if not ln.startswith('readme_')), encoding='utf-8')   # the pages' rows name pictures of the repository
        for ver, disp, mods in ALSO.get(tid, []):
            from porter.pipeline import ALIAS_HEADROOM, alias_headroom
            t = dst / 'game.tsv'; row = '\t'.join(['build', ver, disp] + [f'{k}={v}' for k, v in mods.items()]); lines = t.read_text(encoding='utf-8').splitlines()
            at = next(i for i, ln in enumerate(lines) if ln.startswith('build\t')); t.write_text('\n'.join(lines[:at] + [row] + lines[at:]) + '\n', encoding='utf-8'); alias_headroom(t, ALIAS_HEADROOM >> 30)
        return dst

    def host(self, tid, exe, adreno):
        env = dict(os.environ, DM_GAMES_DIR=str(self.work / 'profiles'), DM_GAMES_FIRST='1'); out = self.work / 'host' / tid
        r = subprocess.run([sys.executable, str(DM / 'android/build.py'), '--game', tid, '--ndk', str(self.cc), '--out', str(out), '--jobs', str(self.a.jobs), '--release', '--lib']
                           + (['--exe'] if exe else []) + (['--adrenotools'] if adreno else []), capture_output=True, text=True, errors='replace', env=env)
        log = self.work / f'{tid}.log'; log.write_text(r.stdout + r.stderr, encoding='utf-8')
        if r.returncode or not (out / 'libdmhost.so').is_file(): raise ValueError(f'the host did not compile (see {log}): {(r.stderr.strip().splitlines() or ["?"])[-1][:300]}')
        return out

    def make(self, tid):
        if tid in LEFT_OUT and not self.a.force: raise ValueError(LEFT_OUT[tid])
        prof = self.profile(tid)
        sys.path[:0] = [p for p in (str(DM / 'games'), str(DM / 'android/tools')) if p not in sys.path]
        import android_profile, game
        g = game.Game(prof); ap = android_profile.AndroidProfile(g); builds = g.builds(); turnip = ap.vulkan_driver == 'turnip'
        if (prof / 'shader_map.tsv').is_file() and b'/glslc_capture/' in (prof / 'shader_map.tsv').read_bytes():
            raise ValueError('the game compiles shaders when it starts: their capture on the handheld itself was never tried')
        out = self.host(tid, tid in DECODER, turnip); files = {'host/libdmhost.so': (out / 'libdmhost.so').read_bytes()}
        if tid in DECODER: files['host/dmhost'] = strip(self.ndk, out / 'dmhost', out / 'dmhost.stripped')
        common = {}
        if turnip:
            k = DRIVER.get(tid, 'r8'); common = {'libvulkan_freedreno.so': f'turnip-{k}.so', **{n: n for n in ADRENOTOOLS}}
            if f'turnip-{k}.so' not in self.common: self.common[f'turnip-{k}.so'] = strip(self.ndk, REPO / 'tools/turnip' / TURNIP[k] / 'libvulkan_freedreno.so', self.work / f'turnip-{k}.so')
            for n in ADRENOTOOLS: self.common.setdefault(n, strip(self.ndk, out / n, self.work / n))
        tables = {n: data_hash(prof / n) for n in TABLES if (prof / n).is_file()}
        n = sum(1 for ln in (prof / 'shader_map.tsv').read_text(encoding='utf-8').splitlines() if ln and not ln.startswith(('#', 'package\t'))) if tables else None
        for p in sorted(prof.rglob('*')):
            if p.is_file() and p.name not in TABLES: files['profile/' + p.relative_to(prof).as_posix()] = p.read_bytes()
        row = self.rows.get(tid) or dict(fps=None, tested=False, size_hint=None, ram_mb=None, notes_th='ยังไม่เคยลองบนเครื่องนี้')
        shown = {v: b.get('display', '') for v, b in builds.items()}; vers = sorted(builds, key=lambda v: int(v[1:]))
        info = dict(format=1, title_id=tid, name=ap.name, display=shown[vers[-1]], versions=vers, displays=shown, builds={v: {m: i for m, i in b.items() if m != 'display'} for v, b in builds.items()}, **row,
                    driver='turnip' if turnip else 'system', driver_lib='libvulkan_freedreno.so' if turnip else None, common=common, shaders=n, tables=tables, package=ap.package)
        files['recipe.json'] = json.dumps(info, ensure_ascii=False, indent=1).encode()
        size = write_zip(self.out / f'{tid}.zip', files)
        print(f'{tid}  {ap.name}: {size / 2**20:.1f} MB (host {len(files["host/libdmhost.so"]) / 2**20:.1f} MB{", with the decoder" if tid in DECODER else ""}; {n or "?"} shaders; {info["driver"]})', flush=True)
        return info


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('titles', nargs='*'); ap.add_argument('--out', default=str(REPO.parent / 'out/recipes')); ap.add_argument('--ndk', default=os.environ.get('NDK') or '/opt/sdk/ndk/27.2.12479018')
    ap.add_argument('--jobs', type=int, default=2); ap.add_argument('--cache', default=str(REPO.parent / 'out/recipe-cache')); ap.add_argument('--profiles'); ap.add_argument('--force', action='store_true', help='also a game LEFT_OUT says no to')
    a = ap.parse_args(); m = Maker(a); done, bad = [], []
    for tid in [t.upper() for t in a.titles] or list(m.rows):
        try: done.append(m.make(tid))
        except Exception as e: bad.append(tid); print(f'[RED] {tid}: left out: {e}', flush=True)
    if m.common:
        at = DM / 'third_party/libadrenotools'
        m.common['NOTICE.txt'] = '\n\n'.join(['turnip-*.so: Turnip, the Vulkan driver of Mesa for Adreno GPUs (https://mesa3d.org, MIT License), in the builds KIMCHI v26.0.0 R8 and v25.3.0 R11.',
            'libadrenotools.so, libhook_impl.so, lib*_hook.so: libadrenotools and liblinkernsbypass.'] + [f'{p.relative_to(at)}\n{p.read_text(encoding="utf-8")}' for p in sorted(at.rglob('LICENSE*'))]).encode()
        if a.titles and (m.out / 'common.zip').is_file():   # some games only: what the other recipes use stays
            with zipfile.ZipFile(m.out / 'common.zip') as z: m.common = {**{n: z.read(n) for n in z.namelist()}, **m.common}
        print(f'common.zip: {write_zip(m.out / "common.zip", m.common) / 2**20:.1f} MB ({", ".join(sorted(m.common))})')
    if not a.titles:   # a whole run: no recipe of an earlier one stays
        for p in m.out.glob('*.zip'):
            if p.stem != 'common' and p.stem not in {d['title_id'] for d in done}: p.unlink()
    keep = ('format', 'title_id', 'name', 'display', 'versions', 'fps', 'tested', 'size_hint', 'driver', 'ram_mb', 'notes_th', 'displays', 'package'); infos = []
    for p in sorted(m.out.glob('*.zip')):
        if p.stem != 'common':
            with zipfile.ZipFile(p) as z: i = json.loads(z.read('recipe.json')); infos.append({k: i[k] for k in keep})
    (m.out / 'recipes.json').write_text(json.dumps(infos, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(infos)} recipes, {sum(p.stat().st_size for p in m.out.iterdir()) / 2**20:.1f} MB in {m.out}' + (f'; left out: {", ".join(bad)}' if bad else ''))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
