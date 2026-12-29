# -*- coding: utf-8 -*-
"""Плагін Rozpack. Fluid Studios (GBA): Worms World Party — власне LZ гри (тип 0).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Fluid Studios (GBA): Worms World Party'
PLATFORMS = ('gba',)
ORDER = 66
FORMATS = {'t17z': 'Fluid Studios: LZ із трьома видами повторів (Worms World Party)'}

# =====================================================================
#  Перший байт — тип (0). Далі команди, байт b:
#   $01–$3F — b байтів як є;  $41–$7F — 2 байти з відстані (b&$3F)+1;
#   $80–$BF — ((b>>3)&7)+3 байтів з відстані ((b&7)<<8 | наступний байт)+1;
#   $C0–$FF — (b&$3F)+4 байтів з абсолютного зсуву u16 від початку виводу;
#   $00 + u16: $FFFF — кінець, інакше — перейти на цей зсув у виводі (тут блоки з переходами пропускаються).
#  Розпаковувач — у IWRAM (копіюється з ROM). Вивід — 4 байти заголовка і тайли.
# =====================================================================
_CODES = (b'AWYE', b'AWYP', b'AWYF', b'AWYD', b'AWYS', b'AWYI', b'AWYX')


def t17_dec(r, o, maxn=0x20000):
    """(дані, довжина потоку) або None; блоки з переходами (крім кінця) не приймаються."""
    N = len(r)
    if o + 4 > N or r[o] != 0:
        return None
    q = o + 1
    out = bytearray()
    while True:
        if q >= N:
            return None
        b = r[q]
        q += 1
        if b == 0:
            if q + 2 > N:
                return None
            v = r[q] | r[q + 1] << 8
            q += 2
            if v == 0xFFFF:
                break
            if v != len(out):
                return None
            continue
        if b < 0x80:
            if not b & 0x40:
                if q + b > N:
                    return None
                out += r[q:q + b]
                q += b
            else:
                s = len(out) - (b & 0x3F) - 1
                if s < 0:
                    return None
                out.append(out[s])
                out.append(out[s + 1])
        else:
            if not b & 0x40:
                if q >= N:
                    return None
                L = ((b >> 3) & 7) + 3
                s = len(out) - (((b & 7) << 8 | r[q]) + 1)
                q += 1
            else:
                if q + 2 > N:
                    return None
                L = (b & 0x3F) + 4
                s = r[q] | r[q + 1] << 8
                q += 2
            if s < 0 or s >= len(out):
                return None
            for k in range(L):
                out.append(out[s + k])
        if len(out) > maxn:
            return None
    return bytes(out), q - o


def t17_enc(data):
    d = bytes(data)
    n = len(d)
    INF = 1 << 60
    # кандидати збігів: позиції з тими самими 3 байтами (останні 64)
    heads = {}
    cands = [None] * n
    for i in range(n - 2):
        k = d[i:i + 3]
        lst = heads.get(k)
        if lst is None:
            lst = heads[k] = []
        cands[i] = (lst, len(lst))      # кандидати — lst[:len] (лише попередні позиції)
        lst.append(i)
    pairs = {}
    near2 = [None] * n
    for i in range(n - 1):
        k = d[i:i + 2]
        lst = pairs.get(k)
        near2[i] = lst[-4:] if lst else []
        if lst is None:
            pairs[k] = [i]
        else:
            lst.append(i)
    near2[n - 1] = []
    from collections import deque
    dq = deque()
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        # літерали: мінімум cost[j] + j на вікні j = i+1 … i+63 (черга з монотонними значеннями)
        j = i + 1
        while dq and cost[dq[-1]] + dq[-1] >= cost[j] + j:
            dq.pop()
        dq.append(j)
        while dq[0] > i + 63:
            dq.popleft()
        j = dq[0]
        best, h = 1 + (j - i) + cost[j], ('L', j - i)
        # 2 байти з відстані 1–64
        if i + 1 < n:
            if i >= 1 and d[i - 1] == d[i] == d[i + 1]:
                dd = 1
            else:
                dd = 0
                for p2 in reversed(near2[i]):
                    if i - p2 > 64:
                        break
                    if i - p2 >= 2:
                        dd = i - p2
                        break
            if dd:
                c = 1 + cost[i + 2]
                if c < best:
                    best, h = c, ('S', dd)
        # довші збіги: найдовший близький (до 2048) і найдовший узагалі (зсув до $FFFF)
        if i + 2 < n and cands[i] and cands[i][1]:
            bm = ba = 0
            pm = pa = 0
            lim = min(67, n - i)
            lst, ln = cands[i]
            for k in range(ln - 1, max(-1, ln - 257), -1):
                p = lst[k]
                if bm >= 10 and (ba >= lim or p > 0xFFFF):
                    break
                L = 3
                while L + 8 <= lim and d[p + L:p + L + 8] == d[i + L:i + L + 8]:
                    L += 8
                while L < lim and d[p + L] == d[i + L]:
                    L += 1
                if i - p <= 2048 and L > bm:
                    bm, pm = L, p
                if p <= 0xFFFF and L > ba:
                    ba, pa = L, p
            for m in range(3, min(10, bm) + 1):
                c = 2 + cost[i + m]
                if c < best:
                    best, h = c, ('M', m, i - pm)
            for m in (list(range(4, min(ba, 12) + 1)) + list(range(max(13, ba - 7), ba + 1)) if ba > 12 else range(4, ba + 1)):
                c = 3 + cost[i + m]
                if c < best:
                    best, h = c, ('A', m, pa)
        cost[i] = best
        how[i] = h
    out = bytearray(b'\x00')
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'L':
            out.append(h[1])
            out += d[i:i + h[1]]
            i += h[1]
        elif h[0] == 'S':
            out.append(0x40 | (h[1] - 1))
            i += 2
        elif h[0] == 'M':
            dd = h[2] - 1
            out += bytes((0x80 | (h[1] - 3) << 3 | dd >> 8, dd & 255))
            i += h[1]
        else:
            out += bytes((0xC0 | (h[1] - 4), h[2] & 255, h[2] >> 8))
            i += h[1]
    out += b'\x00\xff\xff'
    return bytes(out)


def t17_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    tg = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n - 4})
    out = []
    for t in tg:
        if r[t] or r[t + 1] == 0:
            continue
        x = t17_dec(r, t)
        if not x or len(x[0]) < 68 or len(x[0]) % 32 != 4:
            continue
        out.append([t, len(x[0]), x[1], 't17z', {'n': len(x[0])}])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class T17Fmt(Fmt):
    """Вказівники гри стоять на початок блоку: стандартний пошук і перенесення."""
    WARN_BIGGER = True

    def reprobe(self, app, e):
        x = t17_dec(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), x[1], 't17z', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = t17_dec(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1], 't17z', {'n': len(x[0])}]]


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return t17_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = t17_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів (4 байти заголовка й тайли).' % n)
    return t17_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'t17z': T17Fmt}
