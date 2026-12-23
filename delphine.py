# -*- coding: utf-8 -*-
"""Плагін Rozpack. Delphine Software: RLE-графіка Flashback (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Delphine Software (Flashback)'
PLATFORMS = ('snes',)
ORDER = 82
FORMATS = {'fbrle': 'Delphine RLE (Flashback)'}


# =====================================================================
#  Набори тайлів у контейнерах: [N записів × (u32 зсув від початку контейнера, u16 кількість тайлів)],
#  далі потоки. Потік: [u16 кількість пакетів], пакет: b < 80h — b+1 повторів наступного байта;
#  b ≥ 80h — 256−b байтів як є. Розпаковувач ($C2:CEAA) пише в буфер WRAM, звідти DMA у VRAM.
#  Записи контейнера Rozpack не переписує: лише заміна на місці, кількість тайлів незмінна.
# =====================================================================
_FB_SIG = _re.compile(rb'\xb7\x20\x10\x1e\xa9\x00\x38\xf7\x20\x85\x04\xc8\xb7\x20\xc8\x9f..\x7e\xe8\xc6\x04\xd0\xf4', _re.S)


def fb_decode(r, o):
    try:
        n = r[o] | r[o + 1] << 8
        p = o + 2
        out = bytearray()
        for _ in range(n or 0x10000):
            b = r[p]
            if b < 0x80:
                out += bytes((r[p + 1],)) * (b + 1)
                p += 2
            else:
                k = 256 - b
                if p + 1 + k > len(r):
                    return None
                out += r[p + 1:p + 1 + k]
                p += 1 + k
        return bytes(out), p - o
    except IndexError:
        return None


def fb_encode(data):
    d = bytes(data)
    n = len(d)
    INF = 1 << 40
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        run[i] = run[i + 1] + 1 if d[i] == d[i + 1] else 1
    C = [INF] * (n + 1)
    H = [None] * (n + 1)
    C[n] = 0
    for i in range(n - 1, -1, -1):
        best, h = INF, None
        for L in range(2, min(run[i], 128) + 1):
            v = 2 + C[i + L]
            if v < best:
                best, h = v, ('r', L)
        for L in range(1, min(128, n - i) + 1):
            v = 1 + L + C[i + L]
            if v < best:
                best, h = v, ('l', L)
        C[i] = best
        H[i] = h
    out = bytearray()
    i = cnt = 0
    while i < n:
        t, L = H[i]
        if t == 'r':
            out += bytes((L - 1, d[i]))
        else:
            out += bytes((256 - L,)) + d[i:i + L]
        i += L
        cnt += 1
    if cnt > 0xFFFF:
        raise ValueError('Забагато пакетів.')
    return bytes((cnt & 0xFF, cnt >> 8)) + bytes(out)


def _fb_cont(r, b):
    if b + 6 > len(r):
        return None
    o0 = struct.unpack_from('<I', r, b)[0]
    if o0 % 6 or not 6 <= o0 <= 6 * 512:
        return None
    N = o0 // 6
    ents = []
    for k in range(N):
        o, w = struct.unpack_from('<IH', r, b + 6 * k)
        if b + o >= len(r) or not 0 < w <= 0x400:
            return None
        ents.append((o, w))
    if any(ents[k + 1][0] <= ents[k][0] for k in range(N - 1)):
        return None
    res = []
    for k, (o, w) in enumerate(ents):
        x = fb_decode(r, b + o)
        if not x or len(x[0]) != w * 32:
            return None
        if k + 1 < N:
            gap = ents[k + 1][0] - o - x[1]
            if gap < 0 or (gap and any(r[b + o + x[1]:b + ents[k + 1][0]])):   # після перепакування — нулі
                return None
        res.append([b + o, len(x[0]), x[1], 'fbrle', {'n': w * 32}])
    return res


def fb_scan(rom):
    r = bytes(rom)
    if not _FB_SIG.search(r):
        return []
    res = []
    i = 0
    while i < len(r) - 6:
        x = _fb_cont(r, i)
        if x:
            res += x
            i = x[-1][0] + x[-1][2]
            continue
        i += 1
    return res


class FBFmt(Fmt):
    """Зсуви в записах контейнера Rozpack не переписує: лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить блок за зсувом у контейнері: замінити можна лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок.' % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = fb_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and _FB_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return fb_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return fb_decode(rom, e[0])


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (кількість тайлів записана в контейнері).' % n)
    return fb_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'fbrle': FBFmt}
