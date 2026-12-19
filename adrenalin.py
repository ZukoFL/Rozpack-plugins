# -*- coding: utf-8 -*-
"""Плагін Rozpack. Adrenalin Entertainment: LZSS у бітовому потоці (Doom Troopers, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Adrenalin Entertainment'
PLATFORMS = ('md',)
ORDER = 70
FORMATS = {'adrlz': 'Adrenalin LZSS'}


# =====================================================================
#  Неперервний бітовий потік, біти від старшого, без заголовка:
#    1 + 8 біт — байт як є;
#    0 + 12 біт v + 4 біти L — копія L+2 байт (2–17) з позиції v-1 кільця 4 КБ (запис з 0);
#    0 + 12 нульових біт — кінець (4 біти довжини гра лише «підглядає» з наступного байта).
#  Розпаковувач у ROM — 0x566F4; блоки вказано 32-бітними адресами в таблицях рівнів.
#  Кільце перед розпаковкою не очищується — справжні блоки читають лише вже записане.
# =====================================================================
_ADR_SIG = bytes.fromhex('70002200260 02a00383c1000740710180500 6722'.replace(' ', ''))


def adr_decompress(rom, off, max_out=0x10000, strict=True):
    """(дані, довжина_стисненого) або None."""
    n = len(rom) * 8
    p = off * 8
    ring = bytearray(0x1000)
    wr = bytearray(0x1000)
    w = 0
    out = bytearray()

    def bits(k):
        nonlocal p
        if p + k > n:
            raise IndexError
        v = 0
        for _ in range(k):
            v = (v << 1) | ((rom[p >> 3] >> (7 - (p & 7))) & 1)
            p += 1
        return v
    try:
        while True:
            if bits(1):
                c = bits(8)
                out.append(c)
                ring[w] = c
                wr[w] = 1
                w = (w + 1) & 0xFFF
            else:
                v = bits(12)
                if v == 0:
                    break
                q = v - 1
                for _ in range(bits(4) + 2):
                    if strict and not wr[q]:
                        return None
                    c = ring[q]
                    q = (q + 1) & 0xFFF
                    out.append(c)
                    ring[w] = c
                    wr[w] = 1
                    w = (w + 1) & 0xFFF
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    if not out:
        return None
    return bytes(out), (p + 7) // 8 - off


def adr_compress(data):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    bl = [0] * n
    bd = [0] * n
    heads = {}
    prev = [-1] * n
    for i in range(n):
        if i + 2 <= n:
            key = data[i:i + 2]
            s = heads.get(key, -1)
            prev[i] = s
            heads[key] = i
            lim = min(17, n - i)
            tries = 0
            while s >= 0 and i - s <= 0xFFF and tries < 1024:
                if (s & 0xFFF) != 0xFFF:              # позицію $FFF закодувати не можна (v = 0 — кінець)
                    top = bl[i]
                    if top < lim and (top < 2 or data[s + top] == data[i + top]):
                        L = 0
                        while L < lim and data[s + L] == data[i + L]:
                            L += 1
                        if L > top:
                            bl[i], bd[i] = L, i - s
                            if L == lim:
                                break
                s = prev[s]
                tries += 1
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(2, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    acc = 0
    nb = 0
    out = bytearray()

    def put(v, k):
        nonlocal acc, nb
        acc = (acc << k) | v
        nb += k
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    i = 0
    while i < n:
        L = how[i]
        if L == 1:
            put(1, 1)
            put(data[i], 8)
        else:
            pos = (i - bd[i]) & 0xFFF
            put(0, 1)
            put(pos + 1, 12)
            put(L - 2, 4)
        i += L
    put(0, 13)                       # кінець; 4 біти довжини гра лише підглядає з наступного байта
    if nb:
        put(0, 8 - nb)
    return bytes(out)               # розпаковувач читає побайтно — вирівнювання не потрібне


def adr_scan(rom):
    n = len(rom)
    if rom.find(_ADR_SIG) < 0:
        return []
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w for w in a if 0x200 <= w < n and not w & 1)
    res = []
    for o in sorted(cand):
        r = adr_decompress(rom, o)
        if r and len(r[0]) >= 64 and r[1] <= len(r[0]) * 9 // 8 + 16:
            res.append([o, len(r[0]), r[1], 'adrlz', None])
    out = []
    end = -1
    for e in res:
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and rom.find(_ADR_SIG) >= 0


def scan_tables(rom, platform):
    return adr_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return adr_decompress(rom, e[0], strict=False)


def pack(data, kind, meta):
    return adr_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    r = adr_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'adrlz': MDGameBigFmt}
