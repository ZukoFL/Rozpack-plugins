# -*- coding: utf-8 -*-
"""Плагін Rozpack. Western Technologies: LZ Spider-Man: The Animated Series (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Western Technologies (Spider-Man: The Animated Series)'
PLATFORMS = ('md',)
ORDER = 82
FORMATS = {'wtsm': 'Western Technologies LZ (Spider-Man MD)'}


# =====================================================================
#  Spider-Man: The Animated Series (Mega Drive): [розмір (слово)] + байт прапорців (старший біт першим),
#  0 — байт як є, 1 — 2 байти b0 b1: довжина (b0 >> 4) + 3, відстань назад ((b0 & 0Fh) << 8 | b1) (1…4095).
#  Розпаковується рівно «розмір» байтів (тайли рівнів і заставок у RAM). Адреси — 32-бітні вказівники
#  у таблицях рівнів і в коді (MOVE.L #адреса,-(SP) / LEA). Блок можна переносити.
# =====================================================================
_WS_SIG = bytes.fromhex('34195342323c00071019e308')
_WS_OPS = (b'\x2f\x3c', b'\x41\xf9', b'\x43\xf9', b'\x45\xf9', b'\x47\xf9', b'\x49\xf9', b'\x4b\xf9',
           b'\x20\x7c', b'\x22\x7c', b'\x24\x7c', b'\x26\x7c', b'\x28\x7c', b'\x2a\x7c')


def ws_decode(r, o, maxn=0x10000):
    """(дані, довжина блоку) або None."""
    if o < 0 or o + 3 > len(r):
        return None
    n = r[o] << 8 | r[o + 1]
    if not 0 < n <= maxn:
        return None
    q = o + 2
    out = bytearray()
    try:
        while True:
            f = r[q]
            q += 1
            for _ in range(8):
                if f & 0x80:
                    b0, b1 = r[q], r[q + 1]
                    q += 2
                    d = (b0 & 15) << 8 | b1
                    if not d or d > len(out):
                        return None
                    for _ in range((b0 >> 4) + 3):
                        out.append(out[-d])
                else:
                    out.append(r[q])
                    q += 1
                f = (f << 1) & 255
                if len(out) >= n:
                    return (bytes(out), q - o) if len(out) == n else None
    except IndexError:
        return None


def ws_encode(data):
    data = bytes(data)
    n = len(data)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                cnt = 0
                for s0 in reversed(lst):
                    d = i - s0
                    if d > 4095:
                        break
                    L = 3
                    while L < lim and data[s0 + L] == data[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, d
                        if L == lim:
                            break
                    cnt += 1
                    if cnt > 2048:
                        break
                lst.append(i)
            else:
                heads[key] = [i]
    # точний розбір з урахуванням байтів прапорців (стан — позиція в групі з 8 команд)
    cost = [[0] * 8 for _ in range(n + 1)]
    how = [[1] * 8 for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        b = bl[i]
        for k in range(8):
            k1 = (k + 1) & 7
            base = 1 if k == 0 else 0
            c = base + 1 + cost[i + 1][k1]
            h = 1
            for L in range(3, b + 1):
                v = base + 2 + cost[i + L][k1]
                if v < c:
                    c, h = v, L
            cost[i][k] = c
            how[i][k] = h
    out = bytearray(struct.pack('>H', n))
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i][b]
            if L == 1:
                out.append(data[i])
            else:
                f |= 0x80 >> b
                d = bd[i]
                out += bytes(((L - 3) << 4 | d >> 8, d & 255))
            i += L
        out[fpos] = f
    return bytes(out)


def ws_scan(rom):
    r = bytes(rom)
    if r.find(_WS_SIG) < 0:
        return []
    n = len(r)

    def u32(i):
        return int.from_bytes(r[i:i + 4], 'big') if 0 <= i <= n - 4 else -1
    refs = {}
    for i in range(0, n - 4, 2):
        a = u32(i)
        if 0x200 <= a < n and not a & 1:
            refs.setdefault(a, []).append(i)
    found = {}
    for a, ps in refs.items():
        # вказівник у таблиці (поруч ще адреса ROM) або стала в коді перед викликом
        good = [p for p in ps if 0x200 <= u32(p + 4) < n or 0x200 <= u32(p - 4) < n or r[p - 2:p] in _WS_OPS]
        if not good:
            continue
        x = ws_decode(r, a)
        if x and len(x[0]) >= 32 and not len(x[0]) & 31 and x[1] < len(x[0]):
            found[a] = (x, good)
    res = []
    end = 0
    for a in sorted(found):
        if a < end:
            continue
        x, ps = found[a]
        res.append([a, len(x[0]), x[1], 'wtsm', {'refs': tuple(ps)}])
        end = a + x[1]
    return res


class WesternTechFmt(MDGameBigFmt):
    """Spider-Man MD: адреси — 32-бітні вказівники; Rozpack переписує їх при перенесенні."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = ws_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'wtsm', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ws_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'wtsm', m]]


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_WS_SIG) >= 0


def scan_tables(rom, platform):
    return ws_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return ws_decode(rom, e[0])


def pack(data, kind, meta):
    return ws_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ws_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'wtsm': WesternTechFmt}
