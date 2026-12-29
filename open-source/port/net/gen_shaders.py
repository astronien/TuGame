#!/usr/bin/env python3
"""Synthetic Maxwell programs for checking that two builds of dmsh_xlate (JIT / NativeAOT, x64 / arm64) translate alike. No game data: every instruction is made
here, from the bit patterns of the translator's own decoder table (Decoders/InstTable.cs) with seeded random fields.
  gen_shaders.py probe <InstTable.cs> <out dir> <variants>          one short program per table entry and variant
  gen_shaders.py tiny|gs <out dir>                                  the one-shader self-test job / a few geometry programs
  gen_shaders.py mix <InstTable.cs> <out dir> <count> <good keys>   longer programs from the instructions whose probes translated (a text file of probe keys)
Writes <out>/*.bin and <out>/jobs.json (code paths relative to <out>'s parent working directory: run the translator with cwd = <out>)"""
import json, random, re, struct, sys
from pathlib import Path

EXIT = 0xe30000000007000f
SKIP = {'Bpt', 'Bra', 'Brk', 'Brx', 'Cal', 'Cont', 'Exit', 'Ide', 'Jcal', 'Jmp', 'Jmx', 'Longjmp', 'Pbk', 'Pcnt', 'Pexit', 'Plongjmp', 'Pret', 'Ret', 'Rtt', 'Ssy', 'Sync', 'Kil',
        'Ram', 'Sam', 'Setcrsptr', 'Getcrsptr', 'Setlmembase', 'Getlmembase'}
FMTS = ['R8G8B8A8Unorm', 'R32G32B32A32Float', 'R32Uint', 'R16G16B16A16Float', 'R32Float', 'R32G32Uint', 'R8Unorm', 'R32Sint', 'R16G16Unorm', 'R11G11B10Float']
TEX = ['2d', '2darray', 'cube', 'cubearray', '3d', 'buffer', '1d', '1darray', '2dms', '2dmsarray']


def bits(pat):   # '0101x' → instruction word with x = 0, mask of the x bits
    return int(pat.replace('x', '0'), 2), int(pat.replace('0', '0').replace('1', '0').replace('x', '1'), 2)


def f(v, sh): return v << sh
def mov32(rd, imm): return bits('000000010000' + 'x' * 52)[0] | f(0xf, 12) | f(7, 16) | f(imm & 0xffffffff, 20) | rd
def movc(rd, slot, off): return bits('0100110010011' + 'x' * 51)[0] | f(0xf, 39) | f(7, 16) | f(slot, 34) | f(off // 4, 20) | rd
def ald(rd, attr, n=1): return bits('1110111111011' + 'x' * 51)[0] | f(n - 1, 47) | f(255, 39) | f(255, 8) | f(7, 16) | f(attr, 20) | rd
def ast(rs, attr, n=1): return bits('1110111111110' + 'x' * 51)[0] | f(n - 1, 47) | f(255, 39) | f(255, 8) | f(7, 16) | f(attr, 20) | rs
def ipa(rd, attr, op=1, rb=255): return bits('11100000' + 'x' * 56)[0] | f(op, 54) | f(7, 47) | f(255, 39) | f(attr, 28) | f(rb, 20) | f(255, 8) | f(7, 16) | rd
def fadd(rd, ra, rb): return bits('0101110001011' + 'x' * 51)[0] | f(rb, 20) | f(7, 16) | f(ra, 8) | rd
def ffma(rd, ra, rb, rc): return bits('010110011' + 'x' * 55)[0] | f(rc, 39) | f(rb, 20) | f(7, 16) | f(ra, 8) | rd
def stg(rs, ra, off, size=4): return bits('1110111011011' + 'x' * 51)[0] | f(size, 48) | f(1, 45) | f(off, 20) | f(7, 16) | f(ra, 8) | rs
def ldg(rd, ra, off, size=4): return bits('1110111011010' + 'x' * 51)[0] | f(size, 48) | f(1, 45) | f(off, 20) | f(7, 16) | f(ra, 8) | rd
def isetp(pd, ra, imm, op=1): return bits('0011011x0110' + 'x' * 52)[0] | f(op, 49) | f(7, 39) | f(imm & 0x7ffff, 20) | f(7, 16) | f(ra, 8) | f(pd, 3) | 7
def iaddi(rd, ra, imm): return bits('0011100x00010' + 'x' * 51)[0] | f(imm & 0x7ffff, 20) | f(7, 16) | f(ra, 8) | rd
def bra(rel, pred=7, inv=0): return bits('111000100100' + 'x' * 52)[0] | f(rel & 0xffffff, 20) | f(pred, 16) | f(inv, 19) | 0xf
def ssy(rel): return bits('111000101001' + 'x' * 52)[0] | f(rel & 0xffffff, 20)
def sync(pred=7, inv=0): return bits('1111000011111' + 'x' * 51)[0] | f(pred, 16) | f(inv, 19) | 0xf


class Asm:   # instructions in 32-byte bundles, a scheduling word first; labels resolve the relative branches
    def __init__(s): s.w = []; s.fix = []
    def pos(s): return s.addr(len(s.w))
    @staticmethod
    def addr(i): return (i // 3) * 32 + 8 + (i % 3) * 8
    def add(s, *ops): s.w.extend(ops); return s
    def jump(s, make, label): s.fix.append((len(s.w), make, label)); s.w.append(0)
    def code(s, labels):
        for i, make, label in s.fix: s.w[i] = make(s.addr(labels[label]) - (s.addr(i) + 8))
        out = bytearray()
        for i in range(0, len(s.w), 3):
            three = s.w[i:i + 3] + [0x50b0000000070f00] * (3 - len(s.w[i:i + 3]))
            out += struct.pack('<4Q', 0x001f8000fc0007e0, *three)
        return bytes(out)


def sph(stage, local=0x100, double=False):
    h = [0] * 20
    h[0] = 0x60 | (1 if stage != 'ps' else 2) | {'vs': 1, 'ps': 5, 'gs': 4}[stage] << 10 | 1 << 26 | 1 << 14
    h[1] = local
    if stage == 'ps':
        for i in range(8): h[6 + i // 4] |= [0xaa, 0x55, 0xff, 0xaa][i % 4] << (8 * (i % 4))   # perspective, constant, screen linear
        h[18] = 0xff; h[19] = 0
    return struct.pack('<20I', *h)


def table(path):
    out = []
    for m in re.finditer(r'Add\("([01x]{64})",\s*InstName\.(\w+),\s*InstEmit\.(\w+)(?:,\s*([^)]*))?\)', Path(path).read_text(encoding='utf-8')):
        if m[2] not in SKIP: out.append((m[1], m[2], m[3], m[4] or ''))
    return out


def instr(r, e):   # one random instruction of a table entry, its fields kept in ranges a compiler would write
    pat, name, emit, props = e
    w, x = bits(pat)
    v = r.getrandbits(64) & x
    if name not in ('Vmad', 'Vadd') and r.random() < .5: v &= ~(r.getrandbits(64) & 0x0000ff0000000000)   # fewer odd modifier bits half of the time
    def put(val, sh, n):
        nonlocal v
        m = ((1 << n) - 1) << sh
        if m & ~x: return
        v = v & ~m | (val << sh) & m
    reg = lambda: r.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 255])
    form = 'C' if emit.endswith(('C', 'Rc')) else 'I' if emit.endswith('I') or emit.endswith('32i') else 'R'
    if 'Rd' in props or 'Ra' in props: put(reg() if name not in ('Tex', 'Texs') else r.choice([0, 4, 8]), 0, 8)
    if name not in ('Mov32i',): put(reg(), 8, 8)
    put(7 if r.random() < .9 else r.randrange(4), 16, 3); put(0, 19, 1)
    if form == 'R' and name not in ('Ipa', 'Ald', 'Ast', 'Ldc', 'Ldg', 'Stg', 'Atom', 'Red', 'S2r', 'Cs2r', 'Txq', 'Al2p'): put(reg(), 20, 8)
    if form == 'C': put(r.randrange(64), 20, 14); put(r.choice([3, 4, 5]), 34, 5)
    if name != 'Lop3' or form == 'R': put(reg(), 39, 8) if form != 'I' and name in ('Ffma', 'Dfma', 'Imad', 'Lea', 'Iadd3', 'Bfi', 'Fcmp', 'Icmp', 'Prmt', 'Shf', 'Xmad', 'Lop3', 'Vmad') else None
    if name == 'Ldc': put(r.choice([3, 4]), 36, 5); put(r.randrange(64) * 4, 20, 16); put(r.randrange(7), 48, 3)
    if name in ('Ald', 'Ast'): put(r.choice([0x70, 0x80, 0x84, 0x90, 0xa0, 0xb8]), 20, 10); put(255, 39, 8); put(255, 8, 8); put(0, 31, 2)
    if name == 'Ipa': put(r.choice([0x70, 0x74, 0x78, 0x7c, 0x80, 0x84, 0x90, 0xa0, 0x3fc]), 28, 10); put(255, 8, 8); put(255, 20, 8); put(255, 39, 8); put(0, 38, 1)
    if name in ('Ldg', 'Stg'): put(20, 8, 8); put(1, 45, 1); put(r.randrange(16) * 16, 20, 24); put(r.randrange(8), 48, 3)
    if name in ('Atom', 'AtomCas', 'Red'): put(20, 8, 8); put(1, 48, 1); put(r.randrange(16) * 4, 28, 20)
    if name in ('Lds', 'Sts', 'Ldl', 'Stl', 'Atoms', 'AtomsCas'): put(255 if r.random() < .5 else reg(), 8, 8); put(r.randrange(16) * 4, 20, 24) if name in ('Lds', 'Sts', 'Ldl', 'Stl') else None
    if name in ('S2r', 'Cs2r'): put(r.choice([0, 2, 3, 0x11, 0x12, 0x20, 0x21, 0x22, 0x23, 0x25, 0x26, 0x27, 0x34, 0x35, 0x36, 0x37, 0x38, 0x3c, 0x50, 0x51]), 20, 8)
    if name in ('Tex', 'Texs', 'TexsF16', 'Tld', 'Tlds', 'TldsF16', 'Tld4', 'Tld4s', 'Tld4sF16', 'Tmml', 'Txd', 'Txq'): put((0x20 + 8 * r.randrange(16)) // 4, 36, 13)   # c2 texture slots 0..15
    if name.startswith('Su') and not emit.endswith('B') and 'B' not in name[2:]: put((0x120 + 8 * r.randrange(8)) // 4, 36, 13)
    return w | v


def tables(r, sparse):
    tex = {str(i): r.choice(TEX) for i in range(16) if not sparse or r.random() < .6}
    img = {str(i): {'type': r.choice(['2d', '2darray', '3d', 'buffer', '2d']), 'fmt': r.choice(FMTS)} for i in range(8) if not sparse or r.random() < .7}
    return tex, img


def job(r, key, stage, out, code, sparse=False):
    (out / f'{key}.bin').write_bytes(code)
    tex, img = tables(r, sparse)
    j = {'key': key, 'stage': stage, 'code': f'{key}.bin', 'tex': tex, 'img': img, 'attr': {}, 'fout': {}, 'c1': bytes(r.getrandbits(8) for _ in range(256)).hex(),
         'debug': False, 'reduced': True, 'sb_align': 256, 'subgroup': 128, 'gather_bias': 8, 'gs_passthrough': False, 'draw_parameters': True, 'viewport_mask': False, 'render_scale': False}
    if stage == 'cs': j.update(local=[r.choice([1, 4, 8]), r.choice([1, 8]), 1], shared=r.choice([0, 256, 4096]))
    if stage == 'vs': j['attr'] = {str(i): r.choice(['float', 'float', 'sint', 'uint']) for i in range(6)}
    if stage == 'ps': j['fout'] = {str(i): r.choice(['float', 'float', 'sint', 'uint']) for i in range(4)}; j['early_z'] = r.random() < .2
    if r.random() < .15: j.update(debug=True)
    if r.random() < .15: j.update(reduced=False, sb_align=64, subgroup=32, gather_bias=0, render_scale=True)
    if stage == 'vs' and r.random() < .2: j['xfb'] = [{'stride': 16, 'words': [0x20, 0x21, 0x22, 0x23]}, None]
    return j


SSBO = {'vs': 0x110, 'cs': 0x310, 'ps': 0x510}
def prologue(r, a, stage):
    for i in range(6):
        k = r.randrange(4)
        if k == 0: a.add(mov32(i, struct.unpack('<I', struct.pack('<f', r.uniform(-8, 8)))[0]))
        elif k == 1: a.add(movc(i, r.choice([3, 4]), r.randrange(64) * 4))
        elif k == 2 and stage == 'vs': a.add(ald(i, 0x80 + 16 * r.randrange(4) + 4 * r.randrange(4)))
        elif k == 2 and stage == 'ps': a.add(ipa(i, 0x80 + 16 * r.randrange(4) + 4 * r.randrange(4), r.randrange(3)))
        else: a.add(mov32(i, r.randrange(1 << 16)))
    for i in range(6, 12): a.add(movc(i, 3, r.randrange(64) * 4))
    base = SSBO[stage] + 16 * r.randrange(4)
    a.add(movc(20, 0, base), movc(21, 0, base + 4))


def epilogue(r, a, stage):
    if stage == 'vs':
        for c in range(4): a.add(ast(c, 0x70 + 4 * c))
        for c in range(4): a.add(ast(4 + c, 0x80 + 4 * c))
    if stage == 'cs': a.add(stg(0, 20, 0), stg(4, 20, 16))


def probe(tab, out, variants):
    jobs = []
    for n, e in enumerate(tab):
        for v in range(variants):
            r = random.Random(f'probe {n} {v}')
            stage = r.choice(['cs'] if e[1] in ('Lds', 'Sts', 'Atoms', 'AtomsCas') else ['vs'] if e[1] == 'Ast' and v % 2 else ['ps', 'cs', 'vs'])
            a = Asm(); prologue(r, a, stage); a.add(instr(r, e)); epilogue(r, a, stage); a.add(EXIT)
            code = a.code({})
            jobs.append(job(r, f'p{n:03d}_{v}_{e[2]}', stage, out, (sph(stage) if stage != 'cs' else b'') + code, sparse=v % 3 == 2))
    return jobs


def mix(tab, out, count, good):
    bank = {}
    for k in good:   # an instruction whose probe translated, in the same stage
        n, v, _ = re.fullmatch(r'p(\d+)_(\d+)_(\w+)', k).groups(); n, v = int(n), int(v); e = tab[n]
        r = random.Random(f'probe {n} {v}')
        stage = r.choice(['cs'] if e[1] in ('Lds', 'Sts', 'Atoms', 'AtomsCas') else ['vs'] if e[1] == 'Ast' and v % 2 else ['ps', 'cs', 'vs'])
        a = Asm(); prologue(r, a, stage)
        bank.setdefault(stage, []).append((e[1], instr(r, e)))
    jobs = []
    for i in range(count):
        r = random.Random(f'mix {i}'); stage = ['vs', 'ps', 'cs'][i % 3]
        a = Asm(); labels = {}; prologue(r, a, stage)
        body = lambda n: [r.choice(bank[stage])[1] for _ in range(n)]
        size = r.choice([12, 30, 60, 120])
        a.add(*body(size // 3))
        if i % 2:   # if / else that joins through SSY / SYNC
            a.add(isetp(0, r.randrange(6), r.randrange(100), r.randrange(1, 7))); a.jump(ssy, 'join')
            a.jump(lambda d: bra(d, 0), 'else'); a.add(*body(size // 6), sync()); labels['else'] = len(a.w); a.add(*body(size // 6), sync()); labels['join'] = len(a.w)
        if i % 4 >= 2:   # a counted loop
            a.add(mov32(22, 0)); labels['loop'] = len(a.w); a.add(*body(size // 6), iaddi(22, 22, 1), isetp(1, 22, r.randrange(2, 64), 1)); a.jump(lambda d: bra(d, 1), 'loop')
        a.add(*body(size // 3)); epilogue(r, a, stage); a.add(EXIT)
        jobs.append(job(r, f'm{i:04d}_{stage}', stage, out, (sph(stage) if stage != 'cs' else b'') + a.code(labels), sparse=i % 5 == 0))
    return jobs


def tiny(out):
    a = Asm(); a.add(*[ald(i, 0x80 + 4 * i) for i in range(4)], *[movc(4 + i, 3, 4 * i) for i in range(4)], *[ffma(i, i, 4 + i, 4) for i in range(4)],
                     *[ast(i, 0x70 + 4 * i) for i in range(4)], *[ast(4 + i, 0x80 + 4 * i) for i in range(4)], EXIT)
    (out / 'tiny.bin').write_bytes(sph('vs') + a.code({}))
    return [{'key': 'tiny', 'stage': 'vs', 'code': 'tiny.bin', 'tex': {}, 'img': {}, 'attr': {}, 'fout': {}, 'c1': '', 'debug': False, 'reduced': True, 'sb_align': 256, 'subgroup': 128,
             'gather_bias': 8, 'gs_passthrough': False, 'draw_parameters': True, 'viewport_mask': False, 'render_scale': False}]


def geometry(out):   # passthrough geometry shaders that write a viewport mask (tests/test_spirv_per_vertex.py), also with a compute-side vertex reader (geometry_topology)
    jobs = []
    for mask in (0, 1):
        for topo in (None, 0, 1, 3):
            for native in (False, True):
                h = [0] * 20; h[0] = 0x61 | 4 << 10 | 1 << 24; h[2] = 1 << 24; h[3] = 7 << 24; h[4] = 1
                a = Asm(); a.add(bits('000000010000' + 'x' * 52)[0] | f(7, 16) | f(15, 12) | f(mask, 20), ast(0, 0x3a0), EXIT); key = f'g{mask}_{topo}_{int(native)}'
                (out / f'{key}.bin').write_bytes(struct.pack('<20I', *h) + a.code({}))
                j = {'key': key, 'stage': 'gs', 'code': f'{key}.bin', 'tex': {}, 'img': {}, 'attr': {}, 'fout': {}, 'debug': False, 'reduced': True, 'gs_passthrough': False, 'gs_input': 3, 'viewport_mask': native,
                     'gs_passthrough_mask': 0xffe}
                if topo is not None: j['geometry_topology'] = topo
                jobs.append(j)
    return jobs


if __name__ == '__main__':
    mode, out = sys.argv[1], Path(sys.argv[3 if sys.argv[1] not in ('tiny', 'gs') else 2]); out.mkdir(parents=True, exist_ok=True)
    jobs = tiny(out) if mode == 'tiny' else geometry(out) if mode == 'gs' else probe(table(sys.argv[2]), out, int(sys.argv[4])) if mode == 'probe' else mix(table(sys.argv[2]), out, int(sys.argv[4]), Path(sys.argv[5]).read_text().split())
    (out / 'jobs.json').write_text(json.dumps(jobs, indent=None if len(jobs) > 1 else 1), encoding='utf-8')
    print(len(jobs), 'jobs')
