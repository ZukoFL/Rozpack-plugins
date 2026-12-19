# -*- coding: utf-8 -*-
"""Плагін Rozpack. Wolf Team / Namco: LZSS Tales of Phantasia (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Wolf Team (Tales of Phantasia)'
PLATFORMS = ('snes',)
ORDER = 78
FORMATS = {'wtlz': 'Wolf Team LZSS (Tales of Phantasia)'}


# =====================================================================
#  Tales of Phantasia (SNES): заголовок [тип 81h/83h][розмір стиснених даних, u32][розмір даних, u32],
#  далі байт прапорців (молодший біт першим), 1 — байт як є, 0 — 2 байти b0 b1:
#  відстань назад = b0 + (b1 & 0Fh) × 256, довжина = (b1 >> 4) + 3.
#  Тип 83h: b1 ≥ F0h — серія: b1 & 0Fh ≠ 0 — (b1 & 0Fh) + 3 байтів b0;
#  b1 = F0h — b0 + 13h байтів наступного байта (3 байти команди).
#  Блоки шукаємо за заголовком: потік має закінчитися точно на записаному розмірі. Лише на місці.
# =====================================================================
_WT_SIG = _re.compile(rb'\xa9\x08\x85(.)\x1a\x85(.)\x64(.)\x8b\x68\xc9\x7e', _re.S)
_WT_HDR = _re.compile(rb'[\x81\x83]..\x00\x00..\x00\x00', _re.S)


def wt_decode(r, o, maxd=0x10000):
    """(дані, довжина блоку) або None."""
    if o + 9 > len(r):
        return None
    t = r[o]
    if t not in (0x81, 0x83):
        return None
    cs, ds = struct.unpack_from('<II', r, o + 1)
    if not 2 <= cs <= 0x10000 or not 1 <= ds <= maxd or o + 9 + cs > len(r):
        return None
    q = o + 9
    end = q + cs
    out = bytearray()
    fl = nb = 0
    while q < end:
        if not nb:
            fl = r[q]
            q += 1
            nb = 8
            if q >= end:
                break
        bit = fl & 1
        fl >>= 1
        nb -= 1
        if bit:
            out.append(r[q])
            q += 1
        else:
            if q + 2 > end:
                return None
            b0, b1 = r[q], r[q + 1]
            if t == 0x83 and b1 >= 0xF0:
                if b1 & 15:
                    n = (b1 & 15) + 3
                    v = b0
                    q += 2
                else:
                    if q + 3 > end:
                        return None
                    n = b0 + 0x13
                    v = r[q + 2]
                    q += 3
                out += bytes((v,)) * n
            else:
                d = b0 | (b1 & 15) << 8
                L = (b1 >> 4) + 3
                q += 2
                if not d or d > len(out):
                    return None
                for k in range(L):
                    out.append(out[-d])
        if len(out) > ds:
            return None
    if q != end or len(out) != ds:
        return None
    return bytes(out), 9 + cs


def wt_encode(data, meta=None):
    data = bytes(data)
    n = len(data)
    t = (meta or {}).get('t', 0x83)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    maxl = 17 if t == 0x83 else 18             # у типі 83h b1 ≥ F0h — серія, не копія
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(maxl, n - i)
                best = 0
                for s0 in reversed(lst):
                    d = i - s0
                    if d > 4095:
                        break
                    L = 3
                    while L < lim and data[s0 + L] == data[i + L]:
                        L += 1
                    if L > best:
                        best, bd[i] = L, d
                        if L == lim:
                            break
                bl[i] = best
                lst.append(i)
                if len(lst) > 8192:
                    del lst[:4096]
            else:
                heads[key] = [i]
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if data[i] == data[i + 1]:
            run[i] = min(run[i + 1] + 1, 0x112)
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], None
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v <= c:
                c, h = v, ('M', L, bd[i])
        if t == 0x83 and run[i] >= 4:
            for L in range(4, min(run[i], 18) + 1):
                v = 17 + cost[i + L]
                if v < c:
                    c, h = v, ('S', L, 0)
            for L in range(19, run[i] + 1):
                v = 25 + cost[i + L]
                if v < c:
                    c, h = v, ('R', L, 0)
        cost[i], how[i] = c, h
    toks = []
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            toks.append((1, data[i:i + 1]))
            i += 1
        else:
            k, L, d = h
            if k == 'M':
                toks.append((0, bytes((d & 255, (L - 3) << 4 | d >> 8))))
            elif k == 'S':
                toks.append((0, bytes((data[i], 0xF0 | (L - 3)))))
            else:
                toks.append((0, bytes((L - 0x13, 0xF0, data[i]))))
            i += L
    body = bytearray()
    for g in range(0, len(toks), 8):
        grp = toks[g:g + 8]
        body.append(sum(x[0] << k for k, x in enumerate(grp)))
        for x in grp:
            body += x[1]
    return bytes((t,)) + struct.pack('<II', len(body), n) + bytes(body)


def wt_scan(rom):
    r = bytes(rom)
    if not _WT_SIG.search(r):
        return []
    res = []
    end = 0
    for m in _WT_HDR.finditer(r):
        o = m.start()
        if o < end:
            continue
        x = wt_decode(r, o)
        if x:
            res.append([o, len(x[0]), x[1], 'wtlz', {'t': r[o]}])
            end = o + x[1]
    return res


class WolfTeamFmt(Fmt):
    """Адресу блоку записано в коді гри (банк і адреса окремо): лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу блоку записано в коді гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в коді гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = wt_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'wtlz', {'t': app.rom[e[0]]}] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = wt_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'wtlz', {'t': app.rom[target]}]] if x else []


def detect(rom, platform):
    return platform == 'snes' and _WT_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return wt_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return wt_decode(rom, e[0])


def pack(data, kind, meta):
    return wt_encode(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = wt_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'wtlz': WolfTeamFmt}
