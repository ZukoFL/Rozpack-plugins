# -*- coding: utf-8 -*-
"""Плагін Rozpack. 3d6 Games / Blue Planet (GBA): Tetris Worlds — ресурси з 4-байтовим типом перед даними.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = '3d6 Games (GBA): Tetris Worlds'
PLATFORMS = ('gba',)
ORDER = 66
FORMATS = {'twrs': 'Tetris Worlds: ресурс [тип][LZ77 / Хаффман / RLE / власне RLE][+ різницевий фільтр]'}

# =====================================================================
#  Кожен ресурс починається з u32 типу, далі — стиснені дані. Вказівники гри стоять на тип, тому
#  стандартний пошук блоків BIOS їх не бачить (вказівника на сам заголовок LZ77 немає).
#  Типи: 1 — LZ77, 2 — Хаффман, 3 — RLE (BIOS); 6/7 — LZ77, потім Diff8/Diff16 (BIOS);
#  9/10 — RLE + Diff8/Diff16; 11/12 — Хаффман + Diff8/Diff16; 8 — власне RLE гри:
#  [u32 розмір], далі команди: байт = тип (старша тетрада) і лічильник c (молодша):
#   0 — c+2 байтів FF; 1 — c+2 нулів; 2 — байт b, потім c+1 разів (b&15)·$11; 3 — нічого;
#   4 — байт v, c+1 пар (0,v); 5 — c+1 пар (v,0); 6 — байт b, потім c+1 разів (b&$F0)|(b>>4);
#   7 — c+1 разів (b&15)·$11, потім b; 8 — байт v ×(c+2); 9 — пара (a,b) ×(c+2);
#   10 — f, далі c+2 разів (f, новий байт); 11 — c+2 разів (новий байт, f); 12 — v, v+1… (c+2);
#   13 — c+1 разів (b&$F0)|(b>>4), потім b; 14 — c+1 байтів, кожен двічі; 15 — c+1 байтів як є.
#  Плагін показує кінцеві дані (після фільтра) і додає лише графіку (розмір кратний 32).
# =====================================================================
_CODES = (b'ATWE', b'ATWP', b'ATWJ', b'ATWD', b'ATWF', b'ATWS', b'ATWI', b'ATWX')
_STAGE = {1: 'lz', 2: 'hf', 3: 'rl', 6: 'lz', 7: 'lz', 8: 'bp', 9: 'rl', 10: 'rl', 11: 'hf', 12: 'hf'}
_DIFF = {6: 8, 7: 16, 9: 8, 10: 16, 11: 8, 12: 16}


def _dup(b):
    return (b & 0xF0) | (b >> 4)


def _low(b):
    return (b & 15) * 0x11


def bp_dec(r, o, maxn=0x40000):
    N = len(r)
    if o + 4 > N:
        return None
    n = struct.unpack_from('<I', r, o)[0]
    if not 0 < n <= maxn:
        return None
    q = o + 4
    out = bytearray()
    try:
        while len(out) < n:
            b = r[q]
            q += 1
            op, c = b >> 4, b & 15
            if op == 0:
                out += b'\xff' * (c + 2)
            elif op == 1:
                out += bytes(c + 2)
            elif op == 2:
                v = r[q]; q += 1
                out.append(v); out += bytes([_low(v)]) * (c + 1)
            elif op == 3:
                return None
            elif op == 4:
                v = r[q]; q += 1
                out += bytes((0, v)) * (c + 1)
            elif op == 5:
                v = r[q]; q += 1
                out += bytes((v, 0)) * (c + 1)
            elif op == 6:
                v = r[q]; q += 1
                out.append(v); out += bytes([_dup(v)]) * (c + 1)
            elif op == 7:
                v = r[q]; q += 1
                out += bytes([_low(v)]) * (c + 1); out.append(v)
            elif op == 8:
                v = r[q]; q += 1
                out += bytes([v]) * (c + 2)
            elif op == 9:
                out += bytes((r[q], r[q + 1])) * (c + 2); q += 2
            elif op == 10:
                f = r[q]; q += 1
                for _ in range(c + 2):
                    out += bytes((f, r[q])); q += 1
            elif op == 11:
                f = r[q]; q += 1
                for _ in range(c + 2):
                    out += bytes((r[q], f)); q += 1
            elif op == 12:
                v = r[q]; q += 1
                for k in range(c + 2):
                    out.append((v + k) & 255)
            elif op == 13:
                v = r[q]; q += 1
                out += bytes([_dup(v)]) * (c + 1); out.append(v)
            elif op == 14:
                for _ in range(c + 1):
                    out += bytes((r[q], r[q])); q += 1
            else:
                if q + c + 1 > N:
                    return None
                out += r[q:q + c + 1]; q += c + 1
            if q > N:
                return None
    except IndexError:
        return None
    if len(out) != n:
        return None
    return bytes(out), q - o


def bp_enc(data):
    """Оптимальний розбір (динамічне програмування) по всіх командах."""
    d = bytes(data)
    n = len(d)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        h = None
        b = d[i]

        def take(c, L, cmd):
            nonlocal best, h
            cc = c + cost[i + L]
            if cc < best:
                best = cc
                h = (L, cmd)
        # літерали
        for k in range(1, min(16, n - i) + 1):
            take(1 + k, k, ('lit', k))
        # повтор байта
        k = 1
        while i + k < n and d[i + k] == b and k < 17:
            k += 1
        for L in range(2, k + 1):
            if b == 0xFF:
                take(1, L, (0x00 | (L - 2),))
            elif b == 0:
                take(1, L, (0x10 | (L - 2),))
            else:
                take(2, L, (0x80 | (L - 2), b))
        # зростання
        k = 1
        while i + k < n and d[i + k] == (b + k) & 255 and k < 17:
            k += 1
        for L in range(2, k + 1):
            take(2, L, (0xC0 | (L - 2), b))
        # байт b, потім (b&15)*$11 або (b&$F0)|(b>>4)
        for op, f in ((0x20, _low), (0x60, _dup)):
            v = f(b)
            k = 0
            while i + 1 + k < n and d[i + 1 + k] == v and k < 16:
                k += 1
            for c in range(1, k + 1):
                take(2, 1 + c, (op | (c - 1), b))
        # (b&15)*$11 ×c, потім v (7) або (v&$F0)|(v>>4) ×c, потім v (13)
        k = 1
        while i + k < n and d[i + k] == b and k < 16:
            k += 1
        for c in range(1, k + 1):
            if i + c < n:
                v = d[i + c]
                if _low(v) == b:
                    take(2, c + 1, (0x70 | (c - 1), v))
                if _dup(v) == b:
                    take(2, c + 1, (0xD0 | (c - 1), v))
        if i + 1 < n:
            a2, b2 = d[i], d[i + 1]
            # повтор пари
            k = 1
            while i + 2 * k + 1 < n and d[i + 2 * k] == a2 and d[i + 2 * k + 1] == b2 and k < 17:
                k += 1
            for K in range(2, k + 1):
                take(3, 2 * K, (0x90 | (K - 2), a2, b2))
            # (f, x) і (x, f)
            for first in (True, False):
                f = a2 if first else b2
                k = 0
                while i + 2 * k + 1 < n and k < 17 and d[i + 2 * k + (0 if first else 1)] == f:
                    k += 1
                for K in range(2, k + 1):
                    take(2 + K, 2 * K, ((0xA0 if first else 0xB0) | (K - 2), f, first, K))
            # (0, v) / (v, 0) з постійним v
            if a2 == 0:
                k = 1
                while i + 2 * k + 1 < n and d[i + 2 * k] == 0 and d[i + 2 * k + 1] == b2 and k < 16:
                    k += 1
                for K in range(1, k + 1):
                    take(2, 2 * K, (0x40 | (K - 1), b2))
            if b2 == 0:
                k = 1
                while i + 2 * k + 1 < n and d[i + 2 * k] == a2 and d[i + 2 * k + 1] == 0 and k < 16:
                    k += 1
                for K in range(1, k + 1):
                    take(2, 2 * K, (0x50 | (K - 1), a2))
            # подвоєні байти
            k = 0
            while i + 2 * k + 1 < n and d[i + 2 * k] == d[i + 2 * k + 1] and k < 16:
                k += 1
            for K in range(1, k + 1):
                take(1 + K, 2 * K, ('dbl', K))
        cost[i] = best
        how[i] = h
    out = bytearray(struct.pack('<I', n))
    i = 0
    while i < n:
        L, cmd = how[i]
        if cmd[0] == 'lit':
            out.append(0xF0 | (cmd[1] - 1))
            out += d[i:i + cmd[1]]
        elif cmd[0] == 'dbl':
            out.append(0xE0 | (cmd[1] - 1))
            out += bytes(d[i + 2 * j] for j in range(cmd[1]))
        elif len(cmd) == 4:
            op, f, first, K = cmd
            out += bytes((op, f))
            out += bytes(d[i + 2 * j + (1 if first else 0)] for j in range(K))
        else:
            out += bytes(cmd)
        i += L
    return bytes(out)


def _undiff(d, bits):
    if len(d) < 4:
        return None
    h = struct.unpack_from('<I', d, 0)[0]
    if h & 0xFF != (0x81 if bits == 8 else 0x82):
        return None
    n = h >> 8
    src = d[4:]
    if bits == 8:
        if len(src) < n:
            return None
        out = bytearray(n)
        acc = 0
        for i in range(n):
            acc = (acc + src[i]) & 255
            out[i] = acc
        return bytes(out)
    if len(src) < n or n & 1:
        return None
    out = bytearray(n)
    acc = 0
    for i in range(0, n, 2):
        acc = (acc + (src[i] | src[i + 1] << 8)) & 0xFFFF
        out[i] = acc & 255
        out[i + 1] = acc >> 8
    return bytes(out)


def _diff(d, bits):
    n = len(d)
    out = bytearray(struct.pack('<I', (0x81 if bits == 8 else 0x82) | n << 8))
    if bits == 8:
        prev = 0
        for x in d:
            out.append((x - prev) & 255)
            prev = x
    else:
        prev = 0
        for i in range(0, n, 2):
            v = d[i] | d[i + 1] << 8
            dv = (v - prev) & 0xFFFF
            out += bytes((dv & 255, dv >> 8))
            prev = v
    return bytes(out)


def tw_unpack1(r, o, T):
    """(кінцеві дані, довжина потоку з типом) або None."""
    st = _STAGE.get(T)
    if st is None or struct.unpack_from('<I', r, o)[0] != T:
        return None
    if st == 'bp':
        x = bp_dec(r, o + 4)
        if not x:
            return None
        d, cl = x
    else:
        b = bios_probe(r, o + 4, 0x40000, strict=True)
        if not b or {'lz': ('lz77',), 'hf': ('huff4', 'huff8'), 'rl': ('rle',)}[st].count(b[2]) == 0:
            return None
        if st == 'lz':
            d = decompress(r, o + 4)
            if isinstance(d, tuple):
                d = d[0]
        elif st == 'hf':
            d = huff_decompress(r, o + 4)[0]
        else:
            d = rle_decompress(r, o + 4)[0]
        d = bytes(d[:b[0]])
        cl = b[1]
    if T in _DIFF:
        d = _undiff(d, _DIFF[T])
        if d is None:
            return None
    return d, 4 + cl


def tw_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    tg = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n - 12 and not w & 3})
    out = []
    for t in tg:
        T = a[t >> 2]
        if T not in _STAGE:
            continue
        x = tw_unpack1(r, t, T)
        if not x or len(x[0]) < 32 or len(x[0]) % 32:
            continue
        m = {'T': T, 'n': len(x[0])}
        if x[1] & 3:
            m['room'] = (x[1] + 3) & ~3          # ресурси вирівняні на 4 байти
        if T in (2, 11, 12):
            m['bits'] = r[t + 4] & 15
        out.append([t, len(x[0]), x[1], 'twrs', m])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


def tw_pack(data, m):
    data = bytes(data)
    if len(data) != m['n']:
        raise ValueError('Розмір має бути рівно %d байтів.' % m['n'])
    T = m['T']
    d = _diff(data, _DIFF[T]) if T in _DIFF else data
    st = _STAGE[T]
    if st == 'bp':
        z = bp_enc(d)
    elif st == 'lz':
        z = compress(d, False)
    elif st == 'hf':
        z = huff_compress(d, m.get('bits', 8))
    else:
        z = rle_compress(d)
    z = struct.pack('<I', T) + z
    return z + bytes(-len(z) % 4)


class TwFmt(Fmt):
    """Ресурс із типом: вказівники гри стоять на початок ресурсу, тож стандартний пошук і перенесення працюють."""
    WARN_BIGGER = True

    def reprobe(self, app, e):
        x = tw_unpack1(app.rom, e[0], e[4]['T'])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), (x[1] + 3) & ~3)
        return [e[0], len(x[0]), x[1], 'twrs', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = tw_unpack1(app.rom, target, entry[4]['T'])
        if not x:
            return []
        m = dict(entry[4])
        m['room'] = (x[1] + 3) & ~3
        return [[target, len(x[0]), x[1], 'twrs', m]]


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return tw_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = tw_unpack1(bytes(rom), e[0], e[4]['T'])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    return tw_pack(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'twrs': TwFmt}
