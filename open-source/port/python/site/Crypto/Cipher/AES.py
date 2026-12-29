"""AES as Crypto.Cipher.AES gives it, for ECB, CBC and CTR, over OpenSSL's EVP functions (the CPU's AES instructions; the interpreter lock is free while they run)."""
import ctypes, os

MODE_ECB, MODE_CBC, MODE_CTR = 1, 2, 6
block_size, key_size = 16, (16, 24, 32)
_NAMES = {MODE_ECB: 'ecb', MODE_CBC: 'cbc', MODE_CTR: 'ctr'}
_PIECE = 1 << 30   # EVP lengths are C ints


def _load():
    d = os.environ.get('TU_LIBDIR', '')
    for name in ([os.path.join(d, 'libcrypto_python.so')] if d else []) + ['libcrypto_python.so', 'libcrypto.so.3']:
        try: return ctypes.CDLL(name)
        except OSError: pass
    raise ImportError('AES needs libcrypto_python.so, and it does not load')


_c = _load()
_p, _i = ctypes.c_void_p, ctypes.c_int
for _n, _r, _a in (('EVP_CIPHER_CTX_new', _p, []), ('EVP_CIPHER_CTX_free', None, [_p]), ('EVP_get_cipherbyname', _p, [ctypes.c_char_p]), ('EVP_CIPHER_CTX_set_padding', _i, [_p, _i]),
                   ('EVP_CipherInit_ex', _i, [_p, _p, _p, ctypes.c_char_p, ctypes.c_char_p, _i]), ('EVP_CipherUpdate', _i, [_p, _p, ctypes.POINTER(_i), _p, _i])):
    _f = getattr(_c, _n); _f.restype, _f.argtypes = _r, _a


class _Cipher:
    block_size = 16

    def __init__(self, key, mode, iv):
        self.mode, self._key, self._iv, self._ctx, self._way = mode, bytes(key), iv, None, None
        if iv is not None and mode == MODE_CBC: self.iv = self.IV = iv

    def _run(self, data, output, way):
        if self._way is None:
            alg = _c.EVP_get_cipherbyname(b'aes-%d-%s' % (len(self._key) * 8, _NAMES[self.mode].encode()))
            self._ctx = _c.EVP_CIPHER_CTX_new()
            if not (alg and self._ctx and _c.EVP_CipherInit_ex(self._ctx, alg, None, self._key, self._iv, way)): raise ValueError('OpenSSL cannot start AES')
            _c.EVP_CIPHER_CTX_set_padding(self._ctx, 0); self._way = way
        elif self._way != way: raise TypeError(f'{"encrypt" if way else "decrypt"}() cannot be called after {"decrypt" if way else "encrypt"}()')
        n = len(data) if isinstance(data, (bytes, bytearray)) else memoryview(data).nbytes
        if self.mode != MODE_CTR and n % 16: raise ValueError(f'Data must be aligned to block boundary in {_NAMES[self.mode].upper()} mode')
        if output is not None and memoryview(output).nbytes != n: raise ValueError('output must have the same length as the input')
        out = bytearray(n) if output is None else output
        if n:
            src = data if isinstance(data, bytes) else (ctypes.c_char * n).from_buffer(data) if not memoryview(data).readonly else bytes(data)
            a = ctypes.cast(ctypes.c_char_p(src), _p).value if isinstance(src, bytes) else ctypes.addressof(src)
            dst = (ctypes.c_char * n).from_buffer(out); b = ctypes.addressof(dst); got = _i()
            for at in range(0, n, _PIECE):
                m = min(_PIECE, n - at)
                if not _c.EVP_CipherUpdate(self._ctx, b + at, ctypes.byref(got), a + at, m) or got.value != m: raise ValueError('OpenSSL AES failed')
            del dst, src
        return bytes(out) if output is None else None

    def encrypt(self, plaintext, output=None): return self._run(plaintext, output, 1)
    def decrypt(self, ciphertext, output=None): return self._run(ciphertext, output, 0)

    def __del__(self):
        if self._ctx: _c.EVP_CIPHER_CTX_free(self._ctx); self._ctx = None


def new(key, mode, iv=None, **kw):
    if len(key) not in key_size: raise ValueError(f'Incorrect AES key length ({len(key)} bytes)')
    iv = kw.pop('IV', iv)
    if mode == MODE_CTR:
        nonce, first = kw.pop('nonce', None), kw.pop('initial_value', None)
        if iv is not None or kw: raise TypeError(f'AES CTR here takes nonce and initial_value only, not {", ".join(kw) or "iv"}')
        nonce = os.urandom(8) if nonce is None else bytes(nonce)
        if len(nonce) > 15: raise ValueError('Nonce is too long')
        rest = 16 - len(nonce)
        first = 0 if first is None else first if isinstance(first, int) else int.from_bytes(first, 'big')
        if first >> (8 * rest): raise ValueError('Initial counter value is too large')
        c = _Cipher(key, mode, nonce + first.to_bytes(rest, 'big')); c.nonce = nonce
        return c
    if mode not in _NAMES: raise ValueError(f'AES mode {mode} is not in this build (ECB, CBC and CTR are)')
    if kw: raise TypeError(f'unexpected parameters: {", ".join(kw)}')
    if mode == MODE_CBC:
        iv = os.urandom(16) if iv is None else bytes(iv)
        if len(iv) != 16: raise ValueError('Incorrect IV length (it must be 16 bytes long)')
    elif iv is not None: raise TypeError('ECB takes no IV')
    return _Cipher(key, mode, iv)
