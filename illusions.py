# -*- coding: utf-8 -*-
"""Плагін Rozpack. Illusions Gaming Company: бітовий LZSS Scooby-Doo Mystery (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Illusions Gaming (Scooby-Doo Mystery)'
PLATFORMS = ('md',)
ORDER = 79
FORMATS = {'iglz': 'Illusions бітовий LZSS (Scooby-Doo Mystery)'}


# =====================================================================
#  Scooby-Doo Mystery (Mega Drive): потік бітів (старший першим, гра читає словами), без заголовка.
#  1 + 8 біт — байт; 0 + 12 біт — позиція в кільці 4 КБ (0 — кінець) + 4 біти: (n + 2) байтів звідти.
#  Запис у кільце починається з позиції 1; кільце не очищається — посилання лише на вже записане.
#  Блоки шукаємо перебором парних адрес (потік має закінчитися позначкою кінця й не брати незаписане);
#  блоки з 32-бітним вказівником можна переносити, решту (кімнати в архівах зі зсувами) — лише на місці.
# =====================================================================
_IG_SIG = bytes.fromhex('53416a000008323c001f2018d0806476')


def ig_decode(r, o, maxo=0x20000):
    """(дані, довжина потоку) або None."""
    if o & 1 or o < 0:
        return None
    acc = nb = 0
    q = o
    ring = bytearray(4096)
    wr = bytearray(4096)
    w = 1
    out = bytearray()
    n = len(r)
    try:
        while True:
            while nb <= 24:
                if q >= n + 4:
                    return None
                acc = (acc << 8) | (r[q] if q < n else 0)
                q += 1
                nb += 8
            nb -= 1
            if (acc >> nb) & 1:
                nb -= 8
                c = (acc >> nb) & 0xFF
                out.append(c)
                ring[w] = c
                wr[w] = 1
                w = (w + 1) & 4095
            else:
                nb -= 12
                p = (acc >> nb) & 0xFFF
                if not p:
                    break
                nb -= 4
                for i in range(((acc >> nb) & 15) + 2):
                    t = (p + i) & 4095
                    if not wr[t]:
                        return None
                    c = ring[t]
                    out.append(c)
                    ring[w] = c
                    wr[w] = 1
                    w = (w + 1) & 4095
                if len(out) > maxo:
                    return None
            acc &= (1 << nb) - 1
    except IndexError:
        return None
    bits = (q - o) * 8 - nb
    return bytes(out), max(4, (bits + 15) // 16 * 2)


def _ig_probe(r, o, maxo=0x10000):
    acc = nb = 0
    q = o
    w = 1
    wrapped = False
    cnt = 0
    try:
        while True:
            while nb <= 24:
                acc = (acc << 8) | r[q]
                q += 1
                nb += 8
            nb -= 1
            if (acc >> nb) & 1:
                nb -= 8
                cnt += 1
                w += 1
                if w == 4096:
                    w = 0
                    wrapped = True
            else:
                nb -= 12
                p = (acc >> nb) & 0xFFF
                if not p:
                    break
                nb -= 4
                L = ((acc >> nb) & 15) + 2
                if not wrapped and p >= w:
                    return None
                cnt += L
                w += L
                if w >= 4096:
                    w -= 4096
                    wrapped = True
                if cnt > maxo:
                    return None
            acc &= (1 << nb) - 1
    except IndexError:
        return None
    bits = (q - o) * 8 - nb
    return cnt, (bits + 15) // 16 * 2


def ig_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    heads = {}
    best = [(0, 0)] * n
    for i in range(n):
        key = d[i:i + 2]
        bl = bs = 0
        if len(key) == 2:
            lim = min(17, n - i)
            c = 0
            for s in reversed(heads.get(key, ())):
                if i - s > 4095 - 17 or c > 256:
                    break
                c += 1
                if (1 + s) & 4095 == 0:          # позиція 0 — позначка кінця
                    continue
                L = 2
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bs = L, s
                    if L == lim:
                        break
            heads.setdefault(key, []).append(i)
        best[i] = (bl, bs)
    cost = [0] * (n + 1)
    how = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = cost[i + 1] + 9, 0
        for L in range(2, best[i][0] + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    bits = []
    i = 0
    while i < n:
        L = how[i]
        if not L:
            bits.append((1 << 8 | d[i], 9))
            i += 1
        else:
            p = (1 + best[i][1]) & 4095
            bits.append(((p << 4) | (L - 2), 17))
            i += L
    bits.append((0, 13))
    out = bytearray()
    acc = nb = 0
    for v, k in bits:
        acc = (acc << k) | v
        nb += k
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    if nb:
        out.append((acc << (8 - nb)) & 0xFF)
    if len(out) & 1:
        out.append(0)
    while len(out) < 4:
        out += b'\x00\x00'
    return bytes(out)


def ig_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_IG_SIG) < 0:
        return []
    refs = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, w in enumerate(a):
            if 0x200 <= w < n and not w & 1:
                refs.setdefault(w, []).append(st + 4 * k)
    res = []
    last = 0
    for o in range(0x200, n - 8, 2):
        if o < last or not r[o] & 0x80 or r[o:o + 16].count(r[o]) == 16:
            continue
        x = _ig_probe(r, o)
        if not x or x[0] < 64 or x[1] >= x[0]:
            continue
        y = ig_decode(r, o)
        if not y:
            continue
        res.append([o, len(y[0]), y[1], 'iglz', {'refs': tuple(refs.get(o, ()))}])
        last = o + y[1]
    return res


class IGFmt(MDGameBigFmt):
    def pointers(self, app, e):
        a = e[0].to_bytes(4, 'big')
        return [p for p in e[4].get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Блок лежить в архіві (адреса — зсувом від початку архіву): замінити можна лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt == e[0] and len(blob) > e[2] and not self.pointers(dlg.app, e):
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок.' % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = ig_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'iglz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ig_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'iglz', m]]


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_IG_SIG) >= 0


def scan_tables(rom, platform):
    return ig_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return ig_decode(rom, e[0])


def pack(data, kind, meta):
    return ig_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ig_decode(rom, off, max(max_size, 0x20000))
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'iglz': IGFmt}
