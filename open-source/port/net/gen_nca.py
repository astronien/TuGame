#!/usr/bin/env python3
"""Synthetic encrypted containers for checking nx_extract builds: every key, ID, file and name here is made up (seeded random), nothing comes from a game or a console.
  gen_nca.py <out dir> [MB of the large RomFS file, default 24]
Writes the containers, two made-up key files, cases.txt (one line a case: name, exit code (error = any but 0), arguments; IN = this folder, OUT = the case's output folder) and
truth/<case>.sha256 (the plain files the extraction must produce, hashed here from the plain data: independent of LibHac)."""
import hashlib, os, random, struct, sys, zlib
from pathlib import Path
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

R = random.Random('tugame nx_extract fixture 1')
rb = lambda n: R.randbytes(n)
sha = lambda b: hashlib.sha256(b).digest()
MU = 0x200
def crypt(mode, key, data, enc):
    c = Cipher(algorithms.AES(key), mode); x = c.encryptor() if enc else c.decryptor(); return x.update(data) + x.finalize()
ecb_e = lambda k, d: crypt(modes.ECB(), k, d, True)
ecb_d = lambda k, d: crypt(modes.ECB(), k, d, False)
def ctr(key, upper, off, data):   # upper = secure value << 32 | generation, off = offset in the NCA
    lead = off % 16
    return crypt(modes.CTR(struct.pack('>QQ', upper, off >> 4)), key, bytes(lead) + data, True)[lead:]
def xts(key, data):   # 0x200-byte sectors, the sector number big-endian
    return b''.join(crypt(modes.XTS(struct.pack('>QQ', 0, i // 0x200)), key, data[i:i + 0x200], True) for i in range(0, len(data), 0x200))
pad = lambda b, n: b + bytes(-len(b) % n)


class Keys:   # direct: every key as such. derived: a master key and the sources, all made up
    def __init__(s, derived):
        s.lines = {}; s.derived = derived; k = s.lines
        s.xcihdr = rb(16); k['xci_header_key'] = s.xcihdr
        if derived:
            kg, yg, ts, hk, hs = rb(16), rb(16), rb(16), rb(16), rb(32); app, ssrc = rb(16), rb(16); k.update(aes_kek_generation_source=kg, aes_key_generation_source=yg, titlekek_source=ts, header_kek_source=hk,
                header_key_source=hs, key_area_key_application_source=app, key_area_key_system_source=ssrc)
            s.master = {g: rb(16) for g in (0, 4)}
            for g, m in s.master.items(): k[f'master_key_{g:02x}'] = m
            kek = lambda m, src: ecb_d(ecb_d(ecb_d(m, kg), src), yg)
            s.header = ecb_d(kek(s.master[0], hk), hs)
            s.titlekek = {g: ecb_d(m, ts) for g, m in s.master.items()}
            s.kak = {(g, 0): kek(m, app) for g, m in s.master.items()} | {(g, 2): kek(m, ssrc) for g, m in s.master.items()}
        else:
            s.header = rb(32); s.titlekek = {g: rb(16) for g in (0, 4)}; s.kak = {(g, i): rb(16) for g in (0, 4) for i in (0, 2)}
            k['header_key'] = s.header
            for g, v in s.titlekek.items(): k[f'titlekek_{g:02x}'] = v
            for (g, i), v in s.kak.items(): k[f'key_area_key_{"application" if i == 0 else "system"}_{g:02x}'] = v
    def write(s, p): p.write_text(''.join(f'{a} = {b.hex()}\n' for a, b in s.lines.items()))


def pfs0(files):
    names = b''; ents = b''; off = 0
    for n, d in files: ents += struct.pack('<QQII', off, len(d), len(names), 0); names += n.encode() + b'\0'; off += len(d)
    names = pad(names, 0x20)
    return b'PFS0' + struct.pack('<III', len(files), len(names), 0) + ents + names + b''.join(d for _, d in files)
def hfs0(files):
    names = b''; ents = b''; off = 0
    for n, d in files: ents += struct.pack('<QQII8x', off, len(d), len(names), min(len(d), 0x200)) + sha(d[:0x200]); names += n.encode() + b'\0'; off += len(d)
    names = pad(names, 0x200 - (0x10 + len(ents)) % 0x200 or 0x200) if len(names) < 0x200 else names
    return b'HFS0' + struct.pack('<III', len(files), len(names), 0) + ents + names + b''.join(d for _, d in files)


def romfs(files):   # {'/a/b.bin': bytes} → a RomFS image
    dirs = {'': None}
    for p in files:
        parts = p.strip('/').split('/')[:-1]
        for i in range(len(parts)): dirs.setdefault('/' + '/'.join(parts[:i + 1]), None)
    dl, fl = sorted(dirs), sorted(files); parent = lambda p: p.rsplit('/', 1)[0]
    def h(par, name):
        v = par ^ 123456789
        for c in name: v = ((v >> 5) | (v << 27)) & 0xffffffff; v ^= c
        return v
    doff, o = {}, 0
    for d in dl: doff[d] = o; o += 0x18 + (len(d.rsplit('/', 1)[-1].encode()) + 3 & ~3)
    dsize = o; foff, o = {}, 0
    for f in fl: foff[f] = o; o += 0x20 + (len(f.rsplit('/', 1)[-1].encode()) + 3 & ~3)
    fsize = o
    def buckets(n): return max(3, n | 1)
    db, fb = [0xffffffff] * buckets(len(dl)), [0xffffffff] * buckets(len(fl)); data = bytearray(); dt, ft = bytearray(dsize), bytearray(fsize)
    nxt = lambda lst, off, p: next((off[q] for q in lst[lst.index(p) + 1:] if q != '' and parent(q) == parent(p)), 0xffffffff) if p != '' else 0xffffffff
    for d in dl:
        name = d.rsplit('/', 1)[-1].encode(); par = doff[parent(d)] if d else 0; b = h(par, name) % len(db)
        struct.pack_into('<6I', dt, doff[d], par, nxt(dl, doff, d), next((doff[q] for q in dl if q and parent(q) == d), 0xffffffff), next((foff[q] for q in fl if parent(q) == d), 0xffffffff), db[b], len(name))
        dt[doff[d] + 0x18:doff[d] + 0x18 + len(name)] = name; db[b] = doff[d]
    for f in fl:
        name = f.rsplit('/', 1)[-1].encode(); par = doff[parent(f)]; b = h(par, name) % len(fb); data += bytes(-len(data) % 16); at = len(data); data += files[f]
        struct.pack_into('<IIQQII', ft, foff[f], par, nxt(fl, foff, f), at, len(files[f]), fb[b], len(name)); ft[foff[f] + 0x20:foff[f] + 0x20 + len(name)] = name; fb[b] = foff[f]
    start = 0x200; tail = start + len(data); tail += -tail % 4; dbb, fbb = struct.pack(f'<{len(db)}I', *db), struct.pack(f'<{len(fb)}I', *fb)
    head = [0x50, tail, len(dbb), tail + len(dbb), len(dt), tail + len(dbb) + len(dt), len(fbb), tail + len(dbb) + len(dt) + len(fbb), len(ft), start]
    return pad(struct.pack('<10Q', *head), start) + bytes(data) + bytes(tail - start - len(data)) + dbb + bytes(dt) + fbb + bytes(ft)


def ivfc(img):   # (section image: hash levels then the data, the IVFC part of the FS header)
    B = 0x4000; lv = [img]
    for _ in range(5): d = pad(lv[0], B); lv.insert(0, b''.join(sha(d[i:i + B]) for i in range(0, len(d), B)))
    out = b''; hd = b''
    for l in lv: hd += struct.pack('<QQII', len(out), len(l), 14, 0); out += pad(l, B)
    return out, pad(b'IVFC' + struct.pack('<III', 0x20000, 0x20, 7) + hd, 0xa0) + bytes(0x20) + sha(pad(lv[0], B)) + bytes(0x18)
def hsha(img, B=0x1000):
    tab = b''.join(sha(img[i:i + B]) for i in range(0, len(img), B)); at = len(pad(tab, 0x200))
    return pad(tab, 0x200) + img, pad(sha(tab) + struct.pack('<II4Q', B, 2, 0, len(tab), at, len(img)), 0xf8)


def tree(entries, esize, end):   # a bucket tree of one entry set: the node with the set's start offset, then the set
    n = (0x4000 - 16) // esize; sets = [entries[i:i + n] for i in range(0, len(entries), n)]; starts = [struct.unpack_from('<q', s[0])[0] for s in sets]
    node = pad(struct.pack('<iiq', 0, len(sets), end) + b''.join(struct.pack('<q', o) for o in starts), 0x4000)
    return node + b''.join(pad(struct.pack('<iiq', i, len(s), (starts + [end])[i + 1]) + b''.join(s), 0x4000) for i, s in enumerate(sets)), b'BKTR' + struct.pack('<IiI', 1, len(entries), 0)


def patch_section(base_sec, new_sec, secure):   # layer new_sec over base_sec: 0x4000 pieces the base has at the same place come from it, the rest from the patch
    B = 0x4000; ents = []; phys = b''; last = None
    for v in range(0, len(new_sec), B):
        piece = new_sec[v:v + B]; src = 0 if base_sec[v:v + B] == piece else 1; p = v if src == 0 else len(phys)
        if src: phys += piece
        if last and last[0] == src and v - last[1] == p - last[2]: continue
        last = (src, v, p); ents.append(struct.pack('<qqi', v, p, src))
    reloc_at = len(phys); reloc, rh = tree(ents, 0x14, len(new_sec)); gens = []; o = 0; g = 3
    while o < reloc_at: gens.append((o, g)); o += R.choice([0x4000, 0x8000, 0x10000, 0x30000]); g += 1   # AES-CTR-EX pieces, each with its own generation
    gens.append((reloc_at, 2)); enc_at = reloc_at + len(reloc)
    sub, sh = tree([struct.pack('<qB3xi', a, 0, c) for a, c in gens], 0x10, enc_at)
    raw = pad(phys + reloc + sub, MU); info = struct.pack('<qq', reloc_at, len(reloc)) + rh + struct.pack('<qq', enc_at, len(sub)) + sh
    def encrypt(key, at):
        out = b''
        for i, (a, c) in enumerate(gens[:-1]): out += ctr(key, secure << 32 | c, at + a, raw[a:gens[i + 1][0]])
        return out + ctr(key, secure << 32 | 2, at + reloc_at, raw[reloc_at:])
    return raw, info, encrypt, 2, len(ents)


def nca(keys, ctype, tid, secs, gen=0, rights=None, kaidx=0, dist=0):
    """secs: [(format 0 RomFS / 1 PFS0, plain section, hash info, patch or None)]; → the encrypted NCA, its content ID"""
    rev = max(0, gen - 1); key = rb(16); h = bytearray(0xc00); body = b''; at = 0xc00
    for i, (fmt, sec, info, patch) in enumerate(secs):
        secure = R.randrange(1, 1 << 30); g = 1
        if patch: sec, pinfo, enc, g, _ = patch_section(patch, sec, secure)
        sec = pad(sec, MU); fh = bytearray(0x200); struct.pack_into('<HBBB', fh, 0, 2, fmt, 3 if fmt == 0 else 2, 4 if patch else 3); fh[8:8 + len(info)] = info
        if patch: fh[0x100:0x140] = pinfo
        struct.pack_into('<II', fh, 0x140, g, secure); h[0x400 + 0x200 * i:0x600 + 0x200 * i] = fh; h[0x280 + 32 * i:0x2a0 + 32 * i] = sha(bytes(fh))
        struct.pack_into('<IIII', h, 0x240 + 16 * i, at // MU, (at + len(sec)) // MU, 1, 0)
        body += pad(enc(key, at) if patch else ctr(key, secure << 32 | g, at, sec), MU); at += len(sec)
    h[0x200:0x204] = b'NCA3'; struct.pack_into('<BBBBQQII', h, 0x204, dist, ctype, min(gen, 2), kaidx, at, tid, 0, 0x000c1100); h[0x220] = gen if gen > 2 else 0
    if rights: h[0x230:0x240] = rights
    else: h[0x300:0x340] = ecb_e(keys.kak[rev, kaidx], rb(32) + key + rb(16))
    out = xts(keys.header, bytes(h)) + body
    return out, sha(out)[:16], key
def ticket(keys, rights, key, gen):
    t = bytearray(0x2c0); struct.pack_into('<I', t, 0, 0x10004); t[0x180:0x190] = ecb_e(keys.titlekek[max(0, gen - 1)], key); t[0x285] = gen; t[0x2a0:0x2b0] = rights
    return bytes(t)
def nacp(name, ver, packed=False):
    t = bytearray(0x4000); ent = lambda n: pad(n.encode(), 0x200) + pad(b'Nobody', 0x100)
    if packed: z = zlib.compressobj(9, zlib.DEFLATED, -15); d = z.compress(ent(name) * 32) + z.flush(); struct.pack_into('<H', t, 0, len(d)); t[2:2 + len(d)] = d
    else: t[:0x300] = ent(name)
    t[0x3060:0x3060 + len(ver)] = ver.encode(); return bytes(t)
def cnmt(kind, tid, ver, contents):
    ext = struct.pack('<QII', tid ^ 0x800, 0, 0); ents = b''.join(cid + cid + cid + struct.pack('<IHBB', size, 0, t, 0) for cid, size, t in contents)
    return pad(struct.pack('<QIBBHHHB', tid, ver, kind, 0, len(ext), len(contents), 0, 0), 0x20) + ext + ents + (struct.pack('<IiqqIHHI', *[0] * 8) if kind == 0x81 else b'') + bytes(0x200)


def main():
    out = Path(sys.argv[1]); big = int(sys.argv[2]) if len(sys.argv) > 2 else 24; out.mkdir(parents=True, exist_ok=True); (out / 'truth').mkdir(exist_ok=True); cases = []
    def case(name, rc, args, truth=None):
        cases.append(f'{name}\t{rc}\t{args}\n')
        if truth is not None: (out / 'truth' / f'{name}.sha256').write_text(''.join(f'{sha(d).hex()}  {p}\n' for p, d in sorted(truth.items())))
    nso = lambda n: b'NSO0' + struct.pack('<III', 0, 0, 0) + bytes(0x30) + sha(n.encode()) + rb(n and 70000)
    tree_of = lambda ex, rom, ctl: {f'ExeFS/{a}': b for a, b in ex} | {f'RomFS{a}': b for a, b in rom.items()} | {'control.nacp': ctl['/control.nacp'], 'icon.jpg': ctl['/icon_AmericanEnglish.dat']}
    keysets = {'direct': Keys(False), 'derived': Keys(True)}
    for n, k in keysets.items(): k.write(out / f'{n}.keys')
    for label, keys, gen in (('direct', keysets['direct'], 0), ('derived', keysets['derived'], 5)):
        tid = 0x0500000000010000 if gen == 0 else 0x0500000000020000
        ex1 = [('main', nso('main1')), ('main.npdm', rb(900)), ('sdk', nso('sdk1')), ('rtld', nso('rtld'))]
        rom1 = {'/data/a.bin': rb(100000), '/data/deep/er/b.bin': rb(1), '/data/empty.bin': b'', '/data/ไทย.txt': 'สวัสดี'.encode() * 99, '/big.bin': rb((big << 20) + 12345 if gen == 0 else 3 << 20), '/zz/tail.bin': rb(0x4000)}
        for i in range(60): rom1[f'/many/f{i:03d}.dat'] = rb(R.randrange(0, 9000))
        ctl1 = {'/control.nacp': nacp('Made-up Game', '1.0.0'), '/icon_AmericanEnglish.dat': b'\xff\xd8' + rb(30000)}
        prog = lambda ex, rom, **k: nca(keys, 0, tid, [(1, *hsha(pfs0(ex)), None), (0, *ivfc(romfs(rom)), k.pop('patch', None))], gen=gen, **k)
        rid = lambda t: struct.pack('>QQ', t, gen); r1, r2 = rid(tid), rid(tid | 0x800)
        sec1 = ivfc(romfs(rom1))[0]
        n1, id1, k1 = prog(ex1, rom1, rights=r1); c1, cid1, _ = nca(keys, 2, tid, [(0, *ivfc(romfs(ctl1)), None)], gen=gen)
        base = [(id1.hex() + '.nca', n1), (cid1.hex() + '.nca', c1), (r1.hex() + '.tik', ticket(keys, r1, k1, gen))]
        # the update: one file changed in place, one replaced by another size, one new, one gone; the ExeFS whole
        rom2 = dict(rom1); b = bytearray(rom2['/big.bin']); b[1 << 20:(1 << 20) + 300000] = rb(300000); rom2['/big.bin'] = bytes(b); rom2['/data/a.bin'] = rb(150000); rom2['/new/n.bin'] = rb(77777); del rom2['/many/f007.dat']
        ex2 = [('main', nso('main2')), ('main.npdm', rb(900)), ('sdk', nso('sdk2')), ('rtld', ex1[3][1]), ('subsdk0', nso('sub'))]
        ctl2 = {'/control.nacp': nacp('Made-up Game Two', '1.2.0', packed=True), '/icon_AmericanEnglish.dat': b'\xff\xd8' + rb(20000)}
        n2, id2, k2 = prog(ex2, rom2, rights=r2, patch=sec1); c2, cid2, _ = nca(keys, 2, tid, [(0, *ivfc(romfs(ctl2)), None)], gen=gen)
        upd = [(id2.hex() + '.nca', n2), (cid2.hex() + '.nca', c2), (r2.hex() + '.tik', ticket(keys, r2, k2, gen))]
        (out / f'{label}_base.nsp').write_bytes(pfs0(base)); (out / f'{label}_upd.nsp').write_bytes(pfs0(upd)); K = f'IN/{label}.keys'
        t1, t2 = tree_of(ex1, rom1, ctl1), tree_of(ex2, rom2, ctl2)
        case(f'{label}_base', 0, f'{K} IN/{label}_base.nsp - OUT', t1); case(f'{label}_update', 0, f'{K} IN/{label}_base.nsp IN/{label}_upd.nsp OUT', t2)
        case(f'{label}_manifest', 0, f'{K} IN/{label}_base.nsp IN/{label}_upd.nsp OUT --manifest', {p: d for p, d in t2.items() if not p.startswith('RomFS')})
        if gen:   # the smaller set: everything else
            meta = lambda name, c: nca(keys, 1, tid, [(1, *hsha(pfs0([(name, c)])), None)], gen=gen)
            m1, mi1, _ = meta('Application_x.cnmt', cnmt(0x80, tid, 0, [(id1, len(n1), 1), (cid1, len(c1), 3)])); m2, mi2, _ = meta('Patch_x.cnmt', cnmt(0x81, tid | 0x800, 0x20000, [(id2, len(n2), 1), (cid2, len(c2), 3)]))
            dlc = {'/dlc/x.bin': rb(50000), '/dlc/y.bin': rb(3)}; dt = tid + 0x1001; dr = rid(dt); dn, di, dk = nca(keys, 5, dt, [(0, *ivfc(romfs(dlc)), None)], gen=gen, rights=dr); dlcf = [(di.hex() + '.nca', dn), (dr.hex() + '.tik', ticket(keys, dr, dk, gen))]
            allf = base + [(mi1.hex() + '.cnmt.nca', m1)] + upd + [(mi2.hex() + '.cnmt.nca', m2)] + dlcf
            (out / 'dlc.nsp').write_bytes(pfs0(dlcf)); (out / 'merged.nsp').write_bytes(pfs0(allf))
            case('merged', 0, f'{K} --merged IN/merged.nsp OUT', t2); case('merged_v0', 0, f'{K} --merged IN/merged.nsp OUT --version 0', t1); case('merged_v9', 'error', f'{K} --merged IN/merged.nsp OUT --version 9')
            case('dlc', 0, f'{K} --aoc IN/dlc.nsp OUT', {k[1:]: v for k, v in dlc.items()}); case('dlc_merged', 0, f'{K} --aoc IN/merged.nsp OUT {dt:016x}', {k[1:]: v for k, v in dlc.items()})
            # a card image: NCAs with their keys in the key area
            g1, gi1, _ = prog(ex1, rom1, dist=1); card = hfs0([(gi1.hex() + '.nca', g1), (cid1.hex() + '.nca', c1)]); root = hfs0([('update', hfs0([])), ('normal', hfs0([])), ('secure', card)])
            hd = bytearray(0x200); hd[:0x100] = rb(0x100); hd[0x100:0x104] = b'HEAD'; hd[0x120:0x130] = rb(16); struct.pack_into('<QQ', hd, 0x130, 0x200, 0x200); hd[0x140:0x160] = sha(root[:0x200]); hd[0x190:0x200] = rb(0x70)
            (out / 'card.xci').write_bytes(bytes(hd) + root); case('card', 0, f'{K} IN/card.xci - OUT', t1)
            sysf = {'/sys/m.bin': rb(40000)}; sn, si, _ = nca(keys, 4, 0x0500000000000802, [(0, *ivfc(romfs(sysf)), None)], gen=1, kaidx=2); fw = out / 'firmware'; (fw / (si.hex() + '.nca')).mkdir(parents=True, exist_ok=True)
            (fw / (si.hex() + '.nca') / '00').write_bytes(sn[:0x9000]); (fw / (si.hex() + '.nca') / '01').write_bytes(sn[0x9000:]); (fw / 'other.nca').write_bytes(c1)
            case('sysdata', 0, f'{K} --sysdata IN/firmware 0500000000000802 OUT', {'sys/m.bin': sysf['/sys/m.bin']})
            # damage: a byte in the middle of /big.bin, encrypted as it is (AES-CTR: the same plain byte flips)
            bad = bytearray((out / f'{label}_base.nsp').read_bytes()); flip = bytearray(rom1['/big.bin']); mid = 0x155555; plain_at = sec1.find(rom1['/big.bin'][:64]) + mid
            nca_at = pfs0(base).find(n1[:64]); s0 = len(pad(hsha(pfs0(ex1))[0], MU)); bad[nca_at + 0xc00 + s0 + plain_at] ^= 0x40; flip[mid] ^= 0x40; (out / 'damaged.nsp').write_bytes(bad)
            case('damaged', 3, f'{K} IN/damaged.nsp - OUT', {p: d for p, d in t1.items() if p != 'RomFS/big.bin'}); case('damaged_allowed', 0, f'{K} IN/damaged.nsp - OUT --allow-damaged', t1 | {'RomFS/big.bin': bytes(flip)})
            case('wrong_keys', 4, f'IN/direct.keys IN/{label}_base.nsp - OUT')
    (out / 'cases.txt').write_text(''.join(cases))
if __name__ == '__main__': main()
