# -*- coding: utf-8 -*-
"""Плагін Rozpack. Бітовий LZ із заголовком «ZY» (Baby Felix: Halloween, GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'ZY LZ (Baby Felix: Halloween)'
PLATFORMS = ('gb',)
ORDER = 79
FORMATS = {'zylz': 'ZY бітовий LZ (Baby Felix: Halloween)'}


# =====================================================================
#  Блок: «ZY» + потік. Біти — старші першими; новий байт бітів читається одразу, щойно
#  використано 8 бітів попереднього (тому він стоїть перед наступними байтами даних).
#  Команда — кількість одиниць до нуля:
#    0  байт як є                     1  копія 2 байтів, зсув — байт
#    2  3 біти + 3 байти, зсув        3  3 біти + 1 байт (+2 біти, що не використовуються), зсув
#    4  зсув, довжина (0 = 256)        5  2 старші біти зсуву, молодший байт, довжина
#    6  4 біти + 5 байтів як є        7  кінець
#  Розпаковувач — $155F у банку 0 (з $157A — ще 2 байти перед потоком). Розміру в заголовку
#  немає. Адреси блоків розкидані по таблицях рівнів разом із банком — лише заміна на місці.
# =====================================================================
_ZY_SIG = _re.compile(rb'\x2a\xfe\x5a\x20\x03\x2a\xfe\x59\xe1\x28\x02\xc7\xc9\x01\x02\x00\x09\x06\x08', _re.S)


def zy_decode(r, o, maxd=0x10000):
    """(дані, довжина блоку) або None. Потік не виходить за межі свого банку."""
    lim = min(len(r), (o // 0x4000 + 1) * 0x4000)
    if r[o:o + 2] != b'ZY' or o + 3 > lim:
        return None
    st = [o + 3, r[o + 2], 8]

    def byte():
        if st[0] >= lim:
            raise IndexError
        v = r[st[0]]
        st[0] += 1
        return v

    def bit():
        b = st[1] >> 7
        st[1] = (st[1] << 1) & 0xFF
        st[2] -= 1
        if not st[2]:
            st[2] = 8
            st[1] = byte()
        return b

    def bits(k):
        v = 0
        for _ in range(k):
            v = v << 1 | bit()
        return v
    out = bytearray()
    try:
        while True:
            c = 0
            while bit():
                c += 1
                if c > 7:
                    return None
            if c == 0:
                out.append(byte())
                continue
            if c == 6:
                for _ in range(bits(4) + 5):
                    out.append(byte())
            elif c == 7:
                break
            else:
                if c == 1:
                    L, d = 2, byte()
                elif c == 2:
                    L = bits(3) + 3
                    d = byte()
                elif c == 3:
                    L = bits(3) + 1
                    bits(2)
                    d = byte()
                elif c == 4:
                    d = byte()
                    L = byte() or 256
                else:
                    hi = bits(2)
                    d = hi << 8 | byte()
                    L = byte() or 256
                if not 0 < d <= len(out):
                    return None
                for _ in range(L):
                    out.append(out[-d])
            if len(out) > maxd:
                return None
    except IndexError:
        return None
    if not out:
        return None
    return bytes(out), st[0] - o


def zy_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    INF = 1 << 40
    heads = {}
    ml = [None] * n                      # [(довжина, зсув)] — найдовші для зсуву ≤255 і ≤1023
    for i in range(n):
        if i + 2 <= n:
            k = d[i:i + 2]
            lst = heads.get(k)
            if lst:
                b8 = b10 = (0, 0)
                lim = min(256, n - i)
                for s in reversed(lst):
                    o = i - s
                    if o > 1023:
                        break
                    L = 2
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if o <= 255:
                        if L > b8[0]:
                            b8 = (L, o)
                    elif L > b10[0]:
                        b10 = (L, o)
                    if L == lim and o <= 255:
                        break
                ml[i] = (b8, b10)
                lst.append(i)
                if len(lst) > 512:
                    del lst[:256]
            else:
                heads[k] = [i]
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 8
    for i in range(n - 1, -1, -1):
        best, h = 9 + cost[i + 1], ('l',)
        for L in range(5, min(20, n - i) + 1):
            v = 11 + 8 * L + cost[i + L]
            if v < best:
                best, h = v, ('r', L)
        if ml[i]:
            (L8, o8), (L10, o10) = ml[i]
            if L8 >= 2:
                v = 10 + cost[i + 2]
                if v < best:
                    best, h = v, ('m', 2, o8)
                for L in range(3, min(L8, 10) + 1):
                    v = 14 + cost[i + L]
                    if v < best:
                        best, h = v, ('m', L, o8)
                for L in range(11, L8 + 1):
                    v = 21 + cost[i + L]
                    if v < best:
                        best, h = v, ('m', L, o8)
            if L10 >= 3:
                for L in range(3, L10 + 1):
                    v = 24 + cost[i + L]
                    if v < best:
                        best, h = v, ('m', L, o10)
        cost[i], how[i] = best, h
    out = bytearray(b'ZY\x00')
    st = [2, 8]                          # байт бітів, скільки ще вільно

    def bit(x):
        if x:
            out[st[0]] |= 1 << (st[1] - 1)
        st[1] -= 1
        if not st[1]:
            st[0] = len(out)
            out.append(0)
            st[1] = 8

    def bits(v, k):
        for j in range(k - 1, -1, -1):
            bit((v >> j) & 1)

    def pre(c):
        for _ in range(c):
            bit(1)
        if c < 7:
            bit(0)
    i = 0
    while i < n:
        t = how[i]
        if t[0] == 'l':
            pre(0)
            out.append(d[i])
            i += 1
        elif t[0] == 'r':
            L = t[1]
            pre(6)
            bits(L - 5, 4)
            out += d[i:i + L]
            i += L
        else:
            _, L, o = t
            if L == 2 and o <= 255:
                pre(1)
                out.append(o)
            elif L <= 10 and o <= 255:
                pre(2)
                bits(L - 3, 3)
                out.append(o)
            elif o <= 255:
                pre(4)
                out += bytes((o, L & 0xFF))
            else:
                pre(5)
                bits(o >> 8, 2)
                out += bytes((o & 0xFF, L & 0xFF))
            i += L
    pre(7)
    bit(0)
    return bytes(out)


def zy_scan(rom):
    r = bytes(rom)
    if not _ZY_SIG.search(r, 0, min(len(r), 0x4000)):
        return []
    res = []
    end = 0
    for m in _re.finditer(b'ZY', r):
        o = m.start()
        if o < end or o < 0x4000:
            continue
        x = zy_decode(r, o)
        if x and len(x[0]) >= 16:
            res.append([o, len(x[0]), x[1], 'zylz', None])
            end = o + x[1]
    return res


class ZyFmt(Fmt):
    """Адреси блоків — у таблицях рівнів разом із банком: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреса блоку записана в таблицях гри разом із банком.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреса блоку записана в таблицях гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = zy_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'zylz', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _ZY_SIG.search(bytes(rom), 0, min(len(rom), 0x4000)) is not None


def scan_tables(rom, platform):
    return zy_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    return zy_decode(rom, e[0])


def pack(data, kind, meta):
    return zy_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = zy_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'zylz': ZyFmt}
