# -*- coding: utf-8 -*-
"""Плагін Rozpack. Clockwork Tortoise: LZ (The Adventures of Batman & Robin, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Clockwork Tortoise'
PLATFORMS = ('md',)
ORDER = 66
FORMATS = {'ctlz': 'Clockwork Tortoise LZ'}


# =====================================================================
#  Формат блоку: [L (u32 BE)] [потік керувальних бітів — слова BE, біти від старшого] … [літерали з src+L].
#  Біт 0 — літерал (наступний байт потоку літералів). Біт 1 — копія:
#    довжина: 0 → 2; 1 vv (vv≠0) → vv+2 (3–5); 1 00 vvvv (≠0) → vvvv+5 (6–20);
#             1 00 0000 vvvvvvvv (≠0) → vvvvvvvv+20 (21–275); 1 00 0000 00000000 — кінець;
#    відстань: 00 + 5 біт +1 (1–32); 01 + 7 біт +0x21 (33–160); 10 + 9 біт +0xA1 (161–672);
#              11 + 10 біт +0x2A1 (673–1696).
#  Розпаковувач лежить у ROM за адресою 0xA23E; блоки вказано в скриптах гри командами
#  71 08 / 71 20 [номер буфера (слово)] [адреса блоку (u32)].
# =====================================================================
_CTLZ_SIG = bytes.fromhex('2448d5d8600612da51cf0008321848417e0fd28164f07401')
_CTLZ_CMDS = (b'\x71\x08', b'\x71\x20')
_CTLZ_DIST = ((5, 1), (7, 0x21), (9, 0xA1), (10, 0x2A1))
CTLZ_MAX_DIST = 0x2A1 + 1023
CTLZ_MAX_LEN = 275


def ctlz_decompress(rom, off, max_out=0x20000):
    """Повертає (дані, довжина_стисненого) або None. Стиснене закінчується там, де закінчились літерали
    (або керувальні слова, якщо вони далі)."""
    n = len(rom)
    if off & 1 or off + 6 > n:
        return None
    L = int.from_bytes(rom[off:off + 4], 'big')
    if L < 6 or L & 1 or off + L > n:
        return None
    lit = off + L
    p = off + 4
    buf = nb = 0
    out = bytearray()

    def bits(k):
        nonlocal p, buf, nb
        v = 0
        for _ in range(k):
            if nb == 0:
                if p + 2 > off + L:          # керувальні слова не можуть заходити в літерали
                    raise IndexError
                buf = (rom[p] << 8) | rom[p + 1]
                p += 2
                nb = 16
            nb -= 1
            v = (v << 1) | ((buf >> nb) & 1)
        return v
    try:
        while True:
            if not bits(1):
                out.append(rom[lit])
                lit += 1
                continue
            ln = 2
            if bits(1):
                v = bits(2)
                if v:
                    ln = v + 2
                else:
                    v = bits(4)
                    if v:
                        ln = v + 5
                    else:
                        v = bits(8)
                        if not v:
                            break
                        ln = v + 20
            nbits, base = _CTLZ_DIST[bits(2)]
            d = bits(nbits) + base
            if d > len(out):
                return None
            for _ in range(ln):
                out.append(out[-d])
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    if not out:
        return None
    return bytes(out), max(lit, p) - off


def _dist_cost(d):
    return 7 if d <= 32 else 9 if d <= 160 else 11 if d <= 672 else 12


def _len_cost(ln):
    return 1 if ln == 2 else 3 if ln <= 5 else 7 if ln <= 20 else 15


def ctlz_compress(data):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    # для кожної групи відстаней (однакова ціна) — найдовший збіг і найближча відстань до нього
    groups = ((1, 32, 7), (33, 160, 9), (161, 672, 11), (673, CTLZ_MAX_DIST, 12))
    heads = {}
    nxt = [-1] * n                      # попередня позиція з тими самими двома байтами
    cand = [None] * n
    for i in range(n - 1):
        key = data[i:i + 2]
        prv = heads.get(key, -1)
        nxt[i] = prv
        heads[key] = i
        if prv < 0:
            continue
        lim = min(CTLZ_MAX_LEN, n - i)
        opts = []
        top = 1
        s = prv
        gi = 0
        steps = 0
        while s >= 0 and gi < 4:
            d = i - s
            while gi < 4 and d > groups[gi][1]:
                gi += 1
            if gi == 4:
                break
            # кращий за наявний лише якщо довший за top
            if data[s + top] == data[i + top] if top < lim else False:
                ln = 2
                while ln < lim and data[s + ln] == data[i + ln]:
                    ln += 1
                if ln > top:
                    dc = groups[gi][2]
                    if opts and opts[-1][2] == dc:
                        opts[-1] = (ln, d, dc)
                    else:
                        opts.append((ln, d, dc))
                    top = ln
                    if ln >= lim:
                        break
            elif not opts:
                opts.append((2, d, groups[gi][2]))
                top = 2
            steps += 1
            if steps > 512:
                break
            s = nxt[s]
        if opts:
            cand[i] = opts
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        b = 9 + cost[i + 1]
        h = None
        opts = cand[i]
        if opts:
            lo = 2
            for ln_max, d, dc in opts:
                for ln in range(lo, ln_max + 1):
                    v = 1 + _len_cost(ln) + dc + cost[i + ln]
                    if v < b:
                        b, h = v, (ln, d)
                lo = ln_max + 1
        cost[i], how[i] = b, h
    words = bytearray()
    acc = [0, 0]                        # біти, кількість

    def put(v, k):
        for j in range(k - 1, -1, -1):
            acc[0] = (acc[0] << 1) | ((v >> j) & 1)
            acc[1] += 1
            if acc[1] == 16:
                words.extend(acc[0].to_bytes(2, 'big'))
                acc[0] = acc[1] = 0
    lits = bytearray()
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            put(0, 1)
            lits.append(data[i])
            i += 1
            continue
        ln, d = h
        put(1, 1)
        if ln == 2:
            put(0, 1)
        elif ln <= 5:
            put(1, 1); put(ln - 2, 2)
        elif ln <= 20:
            put(1, 1); put(0, 2); put(ln - 5, 4)
        else:
            put(1, 1); put(0, 2); put(0, 4); put(ln - 20, 8)
        for t, (nbits, base) in enumerate(_CTLZ_DIST):
            if d < base + (1 << nbits):
                put(t, 2)
                put(d - base, nbits)
                break
        i += ln
    put(1, 1); put(1, 1); put(0, 2); put(0, 4); put(0, 8)      # кінець
    if acc[1]:
        put(0, 16 - acc[1])
    out = (4 + len(words)).to_bytes(4, 'big') + bytes(words) + bytes(lits)
    return out + (b'\x00' if len(out) & 1 else b'')


def ctlz_refs(rom):
    """{адреса блоку: [позиції 32-бітних вказівників у командах скриптів]}."""
    res = {}
    n = len(rom)
    for cmd in _CTLZ_CMDS:
        i = rom.find(cmd)
        while 0 <= i < n - 8:
            if not i & 1 and rom[i + 2] == 0 and rom[i + 3] < 0x40 and not rom[i + 3] & 3 and rom[i + 4] == 0:
                s = int.from_bytes(rom[i + 4:i + 8], 'big')
                if s < n and not s & 1:
                    res.setdefault(s, []).append(i + 4)
            i = rom.find(cmd, i + 1)
    return res


def ctlz_scan(rom):
    if rom.find(_CTLZ_SIG, 0, min(len(rom), 0x80000)) < 0:
        return []
    res = []
    for s, ps in sorted(ctlz_refs(rom).items()):
        r = ctlz_decompress(rom, s)
        if r and len(r[0]) >= 16:
            res.append([s, len(r[0]), r[1], 'ctlz', None])
    return res


class CTLZFmt(MDGameBigFmt):
    """Блок вказано в скриптах гри: переносимо, переписуючи адреси в командах розпакування."""

    def pointers(self, app, e):
        if app.platform != 'md':
            return None
        return ctlz_refs(app.rom).get(e[0]) or None


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and rom.find(_CTLZ_SIG, 0, min(len(rom), 0x80000)) >= 0


def scan_tables(rom, platform):
    return ctlz_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return ctlz_decompress(rom, e[0])


def pack(data, kind, meta):
    return ctlz_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    r = ctlz_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'ctlz': CTLZFmt}
