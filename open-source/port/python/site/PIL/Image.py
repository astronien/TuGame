"""See PIL/__init__.py"""
import builtins, ctypes, os, struct, zlib
from enum import IntEnum


class Resampling(IntEnum):
    NEAREST = 0; LANCZOS = 1; BILINEAR = 2; BICUBIC = 3; BOX = 4; HAMMING = 5


NEAREST, LANCZOS, BILINEAR, BICUBIC, BOX = Resampling.NEAREST, Resampling.LANCZOS, Resampling.BILINEAR, Resampling.BICUBIC, Resampling.BOX
_KERNEL = {NEAREST: 0, BOX: 0, BILINEAR: 1, BICUBIC: 2, LANCZOS: 3}
_BANDS = {'L': 1, 'RGB': 3, 'RGBA': 4}
_c = ctypes.CDLL(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_tuimg.so'))
_ip = ctypes.POINTER(ctypes.c_int)
_c.tuimg_load.restype, _c.tuimg_load.argtypes = ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_int, _ip, _ip, _ip]
_c.tuimg_free.restype, _c.tuimg_free.argtypes = None, [ctypes.c_void_p]
_c.tuimg_scale.argtypes = [ctypes.c_char_p] + [ctypes.c_int] * 3 + [ctypes.c_char_p] + [ctypes.c_int] * 3 + [ctypes.c_double]


class UnidentifiedImageError(OSError): pass


class Image:
    format = None

    def __init__(self, mode, size, data): self.mode, self.size, self._d = mode, tuple(size), bytes(data)
    width = property(lambda s: s.size[0])
    height = property(lambda s: s.size[1])
    def __enter__(self): return self
    def __exit__(self, *exc): pass
    def close(self): pass
    def load(self): pass
    def copy(self): return Image(self.mode, self.size, self._d)
    def tobytes(self): return self._d
    def getbands(self): return tuple(self.mode)

    def getpixel(self, xy):
        n = _BANDS[self.mode]; at = (xy[1] * self.size[0] + xy[0]) * n
        return self._d[at] if n == 1 else tuple(self._d[at:at + n])

    def convert(self, mode):
        if mode not in _BANDS: raise NotImplementedError(f'mode {mode}')
        if mode == self.mode: return self.copy()
        d, n = self._d, _BANDS[self.mode]
        r, g, b = (d, d, d) if n == 1 else (d[0::n], d[1::n], d[2::n])
        if mode == 'L': return Image('L', self.size, bytes((x * 19595 + y * 38470 + z * 7471 + 0x8000) >> 16 for x, y, z in zip(r, g, b)))
        out = bytearray(self.size[0] * self.size[1] * _BANDS[mode]); m = _BANDS[mode]
        out[0::m], out[1::m], out[2::m] = r, g, b
        if m == 4: out[3::4] = b'\xff' * (len(out) // 4)
        return Image(mode, self.size, out)

    def _scale(self, size, kernel, radius=0.0):
        w, h = (int(x) for x in size)
        if w < 1 or h < 1: raise ValueError('height and width must be > 0')
        n = _BANDS[self.mode]; out = ctypes.create_string_buffer(w * h * n)
        if not _c.tuimg_scale(self._d, *self.size, n, out, w, h, kernel, radius): raise MemoryError
        return Image(self.mode, (w, h), out.raw)

    def resize(self, size, resample=BICUBIC, box=None, reducing_gap=None): return (self.crop(box) if box else self)._scale(size, _KERNEL[resample])
    def filter(self, f): return self._scale(self.size, 4, float(f.radius)) if f.radius > 0 else self.copy()

    def crop(self, box):
        x0, y0, x1, y1 = (int(v) for v in box); W, H = self.size; n = _BANDS[self.mode]
        if not (0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H): raise NotImplementedError('crop outside the picture')
        return Image(self.mode, (x1 - x0, y1 - y0), b''.join(self._d[(y * W + x0) * n:(y * W + x1) * n] for y in range(y0, y1)))

    def paste(self, im, box=(0, 0), mask=None):
        if mask is not None: raise NotImplementedError('paste with a mask')
        im = im.convert(self.mode); n = _BANDS[self.mode]; (W, H), (w, h) = self.size, im.size; x0, y0 = int(box[0]), int(box[1])
        out, a, b = bytearray(self._d), max(0, -x0), min(w, W - x0)
        if a < b:
            for y in range(max(0, -y0), min(h, H - y0)):
                at = ((y + y0) * W + x0 + a) * n; out[at:at + (b - a) * n] = im._d[(y * w + a) * n:(y * w + b) * n]
        self._d = bytes(out)

    def save(self, fp, format=None, **_):
        name = os.fspath(fp) if isinstance(fp, (str, os.PathLike)) else ''
        if (format or os.path.splitext(name)[1].lstrip('.') or 'png').lower() != 'png': raise NotImplementedError('only PNG is written')
        n, (w, h) = _BANDS[self.mode], self.size; row = w * n
        raw = b''.join(b'\0' + self._d[y * row:(y + 1) * row] for y in range(h))
        def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {1: 0, 3: 2, 4: 6}[n], 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
        if name:
            with builtins.open(name, 'wb') as f: f.write(png)
        else: fp.write(png)


def new(mode, size, color=0):
    n = _BANDS[mode]; px = bytes(color) if isinstance(color, (tuple, list)) else bytes([color] * n)
    if len(px) != n: raise ValueError(f'a colour of {n} values is needed for {mode}')
    return Image(mode, size, px * (size[0] * size[1]))


def frombytes(mode, size, data):
    if len(data) != size[0] * size[1] * _BANDS[mode]: raise ValueError('not enough or too much image data')
    return Image(mode, size, data)


def open(fp, mode='r', formats=None):
    if isinstance(fp, (str, os.PathLike)):
        with builtins.open(fp, 'rb') as f: d = f.read()
    else: d = fp.read()
    w, h, c = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    p = _c.tuimg_load(d, len(d), ctypes.byref(w), ctypes.byref(h), ctypes.byref(c))
    if not p: raise UnidentifiedImageError(f'cannot identify image file {fp!r} (JPEG and PNG are read)')
    try: im = Image({1: 'L', 3: 'RGB', 4: 'RGBA'}[c.value], (w.value, h.value), ctypes.string_at(p, w.value * h.value * c.value))
    finally: _c.tuimg_free(p)
    im.format = 'PNG' if d[:4] == b'\x89PNG' else 'JPEG'
    return im
