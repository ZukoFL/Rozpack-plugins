# -*- coding: utf-8 -*-
"""Плагін Rozpack. Camelot: Golden Sun і Golden Sun: The Lost Age (GBA) — формати 0, 1, 2 і архів спрайтів;
кадри спрайтів обох частин; Mario Tennis: Power Tour (GBA) — той самий LZ; Shining Force II (Mega Drive) — стиснення basic; Mario Tennis і Mario Golf (GBC) — LZSS.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Camelot (Golden Sun, Mario Tennis: Power Tour, Shining Force II, Mario Tennis GBC, Mario Golf GBC)'
PLATFORMS = ('gba', 'nds', 'gb', 'md')
ORDER = 80
FORMATS = {'gsun': 'Camelot LZ', 'gslh': 'Camelot, архів спрайтів', 'gscn': 'Camelot LZ у файлі-контейнері', 'cmlz': 'Camelot LZSS (Mario Tennis GBC)',
           'cmgolf': 'Camelot LZSS (Mario Golf GBC)', 'gssp': 'Golden Sun, кадри спрайтів', 'sfbc': 'Shining Force II (MD), стиснення basic'}


# ---------------------------------------------------------------------------
#  GBA: Camelot (Golden Sun). Файли гри — у таблиці вказівників (її адресу дає функція «взяти файл»).
#  Перший байт стисненого файлу — формат:
#    0 — LZ з бітовим потоком (біти від молодшого): «1» + 8 біт — байт; «0» + код довжини (2…137)
#        + відстань: «1» + 5 біт (1…32) або «0» + N біт (+33), N залежить від уже розпакованого;
#    1 — LZ з байтами прапорців (від старшого біта): 0 — байт; 1 — [lo][d]: відстань 12 біт,
#        довжина (lo & 15) + 1, при 0 — ще байт + 17; відстань 0 — кінець;
#    2 — як 0, але байти кодуються двома півбайтами через список «перемістити на початок».
#  Архів спрайтів: таблиця 16-бітних зсувів, кожен шматок — формат 1 без байта формату.
# ---------------------------------------------------------------------------
_GSUN_SIG = bytes.fromhex('e0422de90120d0e4000052e3')

_GSUN_GETFILE = bytes.fromhex('014b800018587047')

class _GsBits:
    __slots__ = ('r', 'p', 'buf', 'n')

    def __init__(self, rom, p):
        self.r = rom
        self.p = p
        self.buf = 0
        self.n = 0

    def get(self, k):
        while self.n < k:
            self.buf |= self.r[self.p] << self.n
            self.p += 1
            self.n += 8
        v = self.buf & ((1 << k) - 1)
        self.buf >>= k
        self.n -= k
        return v

def _gs_lzbits(rom, p, mtf, lim=0x40000):
    b = _GsBits(rom, p)
    o = bytearray()
    lst = list(range(16))
    while True:
        if b.get(1):
            if not mtf:
                o.append(b.get(8))
            else:
                w = 2 if b.get(1) else (3 if b.get(1) else 4)
                i1 = b.get(w)
                i2 = b.get(w)
                lo = lst.pop(i1)
                lst.insert(0, lo)
                hi = lst.pop(i2)
                lst.insert(0, hi)
                o.append(lo | hi << 4)
            if len(o) > lim:
                return None
            continue
        if not b.get(1):
            L = 2
        elif not b.get(1):
            L = 3
        elif not b.get(1):
            L = 4
        elif not b.get(1):
            L = 5
        elif not b.get(1):
            L = 7 if b.get(1) else 6
        else:
            x = b.get(2)
            if x:
                L = x + 7
            else:
                x = b.get(7)
                if not x:
                    return bytes(o), b.p
                L = x + 10
        if b.get(1):
            d = b.get(5) + 1
        else:
            rel = len(o) - 0x21
            d = b.get(12 if rel < 0 or rel >= 0x800 else rel.bit_length()) + 0x21
        if d > len(o):
            return None
        for _ in range(L):
            o.append(o[-d])
        if len(o) > lim:
            return None

def _gs_lzbyte(rom, p, lim=0x40000):
    o = bytearray()
    q = p
    while True:
        f = rom[q]
        q += 1
        for k in range(7, -1, -1):
            if not f >> k & 1:
                o.append(rom[q])
                q += 1
            else:
                b1 = rom[q]
                d = (b1 & 0xF0) << 4 | rom[q + 1]
                q += 2
                L = (b1 & 15) + 1
                if L == 1:
                    if not d:
                        return bytes(o), q
                    L = rom[q] + 0x11
                    q += 1
                if not d or d > len(o):
                    return None
                for _ in range(L):
                    o.append(o[-d])
            if len(o) > lim:
                return None

def gsun_stream(rom, p):
    try:
        f = rom[p]
        if f == 1:
            return _gs_lzbyte(rom, p + 1)
        if f in (0, 2):
            return _gs_lzbits(rom, p + 1, f == 2)
    except IndexError:
        pass
    return None

def gsun_decompress(rom, e):
    try:
        r = _gs_lzbyte(rom, e[0]) if e[3] == 'gslh' else gsun_stream(rom, e[0])
    except IndexError:
        r = None
    return (r[0], r[1] - e[0]) if r else None

def _gs_matches(d, maxlen, short_max=0, maxdist=0x1020):
    """Для кожної позиції: (найдовший збіг, відстань) і, якщо short_max, найкращий збіг з відстанню ≤ short_max."""
    n = len(d)
    heads = {}
    best = [(0, 0)] * n
    bshort = [(0, 0)] * n
    for i in range(n):
        if i + 2 <= n:
            key = d[i:i + 2]
            lst = heads.get(key)
            bl = bd = sl = sd = 0
            if lst:
                tried = 0
                for k in reversed(lst):
                    dist = i - k
                    if dist > maxdist:
                        break
                    mx = min(maxlen, n - i)
                    tried += 1
                    if tried >= 8192:
                        break
                    # швидке відсіювання: кандидат, що не продовжує найкращий збіг, його не поб'є
                    need = sl if (short_max and dist <= short_max) else bl
                    if bl >= 2 and need >= 2 and need < mx and d[k + need] != d[i + need] and (not short_max or dist > short_max or sl >= bl):
                        continue
                    L = 2
                    while L < mx and d[k + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, dist
                    if short_max and dist <= short_max and L > sl:
                        sl, sd = L, dist
                    if L == mx and (not short_max or sl == mx or dist > short_max):
                        break
                best[i] = (bl, bd)
                bshort[i] = (sl, sd)
            heads.setdefault(key, []).append(i)
    return best, bshort

def _gs_lencost(L):
    if L <= 5:
        return L
    if L <= 7:
        return 7
    if L <= 10:
        return 8
    return 15

def _gs_longw(pos):
    rel = pos - 0x21
    return 12 if rel < 0 or rel >= 0x800 else rel.bit_length()

def _gs_pack_bits(d, mtf):
    n = len(d)
    best, bshort = _gs_matches(d, 137, 32)
    litc = [9] * n
    for _pass in range(2 if mtf else 1):
        cost = [0] * (n + 1)
        ch = [None] * (n + 1)
        for i in range(n - 1, -1, -1):
            c = cost[i + 1] + litc[i]
            pick = None
            sl, sd = bshort[i]
            for L in range(2, sl + 1):
                cc = cost[i + L] + _gs_lencost(L) + 6
                if cc < c:
                    c, pick = cc, (L, sd)
            bl, bd = best[i]
            if bd > 32:
                w = _gs_longw(i)
                if bd - 0x21 < (1 << w):
                    for L in range(2, bl + 1):
                        cc = cost[i + L] + _gs_lencost(L) + 1 + w
                        if cc < c:
                            c, pick = cc, (L, bd)
            cost[i] = c
            ch[i] = pick
        if mtf and _pass == 0:
            # реальна ціна байтів за списком «на початок» уздовж знайденого шляху
            lst = list(range(16))
            i = 0
            while i < n:
                if ch[i] is None:
                    v = d[i]
                    i1 = lst.index(v & 15)
                    lst.insert(0, lst.pop(i1))
                    i2 = lst.index(v >> 4)
                    lst.insert(0, lst.pop(i2))
                    m = max(i1, i2)
                    litc[i] = 6 if m < 4 else (9 if m < 8 else 11)
                    i += 1
                else:
                    i += ch[i][0]
    out = bytearray()
    acc = 0
    na = 0

    def put(v, k):
        nonlocal acc, na
        acc |= v << na
        na += k
        while na >= 8:
            out.append(acc & 255)
            acc >>= 8
            na -= 8

    lst = list(range(16))
    i = 0
    while i < n:
        if ch[i] is None:
            v = d[i]
            put(1, 1)
            if not mtf:
                put(v, 8)
            else:
                i1 = lst.index(v & 15)
                lst.insert(0, lst.pop(i1))
                i2 = lst.index(v >> 4)
                lst.insert(0, lst.pop(i2))
                m = max(i1, i2)
                if m < 4:
                    put(1, 1)
                    w = 2
                elif m < 8:
                    put(2, 2)
                    w = 3
                else:
                    put(0, 2)
                    w = 4
                put(i1, w)
                put(i2, w)
            i += 1
            continue
        L, dist = ch[i]
        put(0, 1)
        if L <= 5:
            put((1 << (L - 2)) - 1, L - 1)          # L-2 одиниць і нуль
        elif L <= 7:
            put(0b11111 >> 1 | 0, 4)                 # 1111
            put(0, 1)
            put(L - 6, 1)
        elif L <= 10:
            put(0b11111, 5)
            put(L - 7, 2)
        else:
            put(0b11111, 5)
            put(0, 2)
            put(L - 10, 7)
        if dist <= 32 and L <= bshort[i][0] and dist == bshort[i][1]:
            put(1, 1)
            put(dist - 1, 5)
        else:
            put(0, 1)
            put(dist - 0x21, _gs_longw(i))
        i += L
    put(0, 1)
    put(0b11111, 5)
    put(0, 2)
    put(0, 7)
    if na:
        out.append(acc & 255)
    return bytes(out)

def _gs_pack_byte(d):
    n = len(d)
    best, _ = _gs_matches(d, 272, 0, 0xFFF)
    cost = [0] * (n + 1)
    ch = [None] * (n + 1)
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        pick = None
        bl, bd = best[i]
        if bd <= 0xFFF:
            for L in range(2, bl + 1):
                cc = cost[i + L] + (17 if L <= 16 else 25)
                if cc < c:
                    c, pick = cc, L
        cost[i] = c
        ch[i] = pick
    out = bytearray()
    i = 0
    fpos = -1
    bit = 0
    while True:
        if bit == 0:
            fpos = len(out)
            out.append(0)
            bit = 8
        bit -= 1
        if i >= n:
            out[fpos] |= 1 << bit
            out += b'\x00\x00'
            return bytes(out)
        L = ch[i]
        if L is None:
            out.append(d[i])
            i += 1
        else:
            dist = best[i][1]
            out[fpos] |= 1 << bit
            if L <= 16:
                out += bytes(((dist >> 4) & 0xF0 | (L - 1), dist & 255))
            else:
                out += bytes(((dist >> 4) & 0xF0, dist & 255, L - 0x11))
            i += L

def gsun_compress(data, fmt_, meta=None):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    if fmt_ == 'gslh':
        return _gs_pack_byte(d)
    f = meta.get('f', 1) if isinstance(meta, dict) else 1
    if f == 1:
        return b'\x01' + _gs_pack_byte(d)
    return bytes((f,)) + _gs_pack_bits(d, f == 2)

def gsun_scan(rom):
    rom = bytes(rom)
    n = len(rom)
    if _GSUN_SIG not in rom[:0x100000]:
        return []
    g = rom.find(_GSUN_GETFILE, 0, 0x100000)
    if g >= 0:
        lit = ((g + 4) & ~3) + 4      # LDR R3,[PC,#4]
        tab = int.from_bytes(rom[lit:lit + 4], 'little') - 0x08000000
        if not 0 <= tab < n - 4:
            return []
    else:
        tab = n                       # без таблиці файлів (Mario Tennis: Power Tour) — лише вказівники
    files = []
    i = tab
    while i + 4 <= n:
        w = int.from_bytes(rom[i:i + 4], 'little')
        if w and not 0x08000000 <= w < 0x08000000 + n:
            break
        if w:
            files.append(w - 0x08000000)
        i += 4
        if len(files) > 8192:
            break
    starts = sorted(set(files) | {tab})
    nxt = {a: b for a, b in zip(starts, starts[1:] + [n])}
    found = {}
    raw = []
    for t in sorted(set(files)):
        r = gsun_stream(rom, t) if rom[t] <= 2 else None
        if r and len(r[0]) >= 16 and r[1] <= nxt[t] + 4:
            found[t] = [t, len(r[0]), r[1] - t, 'gsun', {'f': rom[t]}]
        else:
            raw.append(t)
    # архіви: таблиця 16-бітних зсувів, кожен шматок — формат 1 без байта формату
    for t in raw:
        size = nxt[t] - t
        h0 = rom[t] | rom[t + 1] << 8
        if not 4 <= h0 < min(size, 0x2000) or h0 & 1:
            continue
        offs = [rom[t + 2 * k] | rom[t + 2 * k + 1] << 8 for k in range(h0 // 2)]
        if offs != sorted(offs) or offs[-1] >= size:
            continue
        got = []
        for o in sorted(set(offs)):
            try:
                r = _gs_lzbyte(rom, t + o)
            except IndexError:
                r = None
            if r and len(r[0]) >= 16 and r[1] <= nxt[t]:
                got.append([t + o, len(r[0]), r[1] - t - o, 'gslh', {'arc': t}])
        if len(got) >= max(2, len(set(offs)) * 4 // 5):
            for e in got:
                found[e[0]] = e
    # контейнери: файл із заголовком, де 32-бітні зсуви (від початку файлу) вказують на стиснені шматки
    for t in raw:
        if any(t <= x < nxt[t] for x in found):
            continue
        size = nxt[t] - t
        offs = []
        for k in range(min(64, size // 4)):
            v = int.from_bytes(rom[t + 4 * k:t + 4 * k + 4], 'little')
            if 16 <= v < size and v not in offs:
                offs.append(v)
        got = []
        for v in sorted(offs):
            q = t + v
            if rom[q] > 2:
                continue
            r = gsun_stream(rom, q)
            if r and r[1] <= nxt[t] and len(r[0]) >= 2:
                got.append([q, len(r[0]), r[1] - q, 'gscn', {'f': rom[q], 'cont': t}])
        got = [e for e in got if True]
        ok = []
        last = 0
        for e in got:
            if e[0] >= last:
                ok.append(e)
                last = e[0] + e[2]
        if ok and sum(e[1] for e in ok) >= 256 and len(ok) * 2 >= len(got):
            for e in ok:
                if e[1] >= 16:
                    found[e[0]] = e
    # інші вказівники на стиснені дані (поза таблицею файлів)
    a = array('I')
    a.frombytes(rom[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    fset = set(files)
    cand = {}
    for w in set(a):
        t = w - 0x08000000
        if not 0 <= t < n or t in fset or rom[t] > 2:
            continue
        r = gsun_stream(rom, t)
        if r and len(r[0]) >= 64 and r[1] - t < len(r[0]):
            cand[t] = [t, len(r[0]), r[1] - t, 'gsun', {'f': rom[t]}]
    ends = {e[0] + e[2] for e in cand.values()} | {e[0] + e[2] for e in found.values()}
    sts = set(cand) | set(found) | fset
    for t, e in cand.items():
        chained = any(e[0] + e[2] + k in sts for k in range(4)) or any(t - k in ends for k in range(4))
        if e[1] % 32 == 0 or chained:
            found.setdefault(t, e)
    res = []
    last = 0
    for t in sorted(found):
        e = found[t]
        if t < last:
            continue
        res.append(e)
        last = t + e[2]
    return res

class CamelotArcFmt(Fmt):
    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        if entry_fmt(dlg.entry) == 'gscn':
            return 'зсув шматка записано всередині файлу-контейнера'
        return 'зсув шматка записано 16-бітним числом в архіві'


# ---------------------------------------------------------------------------
#  Golden Sun і The Lost Age (GBA): кадри спрайтів. Таблиця описів спрайтів (у TLA адреса — у пулі літералів
#  перед функцією розпаковки кадру; у першій частині — найдовший ряд таких записів), запис 20 байтів: [ширина][висота][…][стиснено?]…[кадри (u32)][анімації (u32)].
#  Кадр — рядок пікселів полотна ширина × висота (8 біт на піксель): байт 1…$DF — піксель, > $DF — пропуск
#  (байт − $DF) прозорих пікселів, 0 — кінець. У стиснених спрайтах перед кадром [u16 зсув]: 0 — далі сам рядок;
#  інакше LZ: байти з +2, прапорці (від молодшого) і команди — із зсуву; команда [hi][lo]: відстань 12 біт
#  назад від початку байтів кадру (повтори беруть із попередніх кадрів у ROM!), довжина hi >> 4 (0 — ще байт + 16) + 2.
#  Rozpack показує кадр як тайли 8×8 по 8 біт (рядками полотна) і пакує без LZ (зсув 0) — кадр переноситься
#  (вказівник у таблиці кадрів), на місці — лише якщо інші кадри не беруть із нього повтори.
# ---------------------------------------------------------------------------
_GSSP_LZ = bytes.fromhex('e0b5437804781b021c430d1c861c002c')


def _gssp_rle(r, p, maxo):
    out = bytearray()
    q = p
    while True:
        b = r[q]
        q += 1
        if not b:
            return out, q - p
        if b > 0xDF:
            out += bytes(b - 0xDF)
        else:
            out.append(b)
        if len(out) > maxo:
            return None


def _gssp_lz(r, p, srcs=None):
    off = r[p] | r[p + 1] << 8
    base = lit = p + 2
    c = p + off
    out = bytearray()
    fl = r[c] | 0x100
    c += 1
    while True:
        if fl & 1:
            out.append(r[lit])
            lit += 1
        else:
            w = r[c] << 8 | r[c + 1]
            c += 2
            if not w:
                return bytes(out), c - p
            L = w >> 12
            if not L:
                L = r[c] + 16
                c += 1
            L += 2
            s = base - (w & 0xFFF)
            if s < 0:
                return None
            if srcs is not None:
                srcs.append((s, s + L))
            out += r[s:s + L]
        fl >>= 1
        if fl == 1:
            fl = r[c] | 0x100
            c += 1
        if len(out) > 0x10000 or c > base + 0x10000:
            return None


def gssp_frame(r, p, w, h, hdr, srcs=None):
    """(рядок пікселів полотна, довжина в ROM) або None."""
    try:
        if not hdr:
            x = _gssp_rle(r, p, w * h)
        else:
            off = r[p] | r[p + 1] << 8
            if not off:
                x = _gssp_rle(r, p + 2, w * h)
                x = (x[0], x[1] + 2) if x else None
            else:
                y = _gssp_lz(r, p, srcs)
                if not y:
                    return None
                z = _gssp_rle(y[0], 0, w * h)
                x = (z[0], y[1]) if z else None
    except IndexError:
        return None
    if not x or not x[0] or len(x[0]) > w * h or x[1] > w * h * 5 // 4 + 16:
        return None
    return bytes(x[0]) + bytes(w * h - len(x[0])), x[1]


def _gssp_to_tiles(c, w, h):
    out = bytearray()
    for ty in range(h // 8):
        for tx in range(w // 8):
            for y in range(8):
                o = (ty * 8 + y) * w + tx * 8
                out += c[o:o + 8]
    return bytes(out)


def _gssp_from_tiles(t, w, h):
    c = bytearray(w * h)
    k = 0
    for ty in range(h // 8):
        for tx in range(w // 8):
            for y in range(8):
                o = (ty * 8 + y) * w + tx * 8
                c[o:o + 8] = t[k:k + 8]
                k += 8
    return bytes(c)


def gssp_encode(data, meta):
    w, h = meta['w'], meta['h']
    data = bytes(data)
    if len(data) != w * h:
        raise ValueError('Розмір кадру має бути %d байтів (%d×%d пікселів, 8 біт).' % (w * h, w, h))
    c = _gssp_from_tiles(data, w, h)
    if max(c) > 0xDF:
        raise ValueError('Кольори кадру спрайта — лише 0…223 ($DF): більші значення гра читає як пропуск.')
    n = len(c)
    while n and not c[n - 1]:
        n -= 1
    out = bytearray(b'\x00\x00' if meta.get('hdr') else b'')
    i = 0
    while i < n:
        if not c[i]:
            j = i
            while j < n and not c[j] and j - i < 0x20:
                j += 1
            out.append(0xDF + j - i)
            i = j
        else:
            out.append(c[i])
            i += 1
    out.append(0)
    return bytes(out)


def gssp_scan(rom, skip=()):
    """skip — початки блоків Camelot LZ: спрайти, кадри яких стиснені ним, лишаємо форматам gsun."""
    r = bytes(rom)
    n = len(r)
    i = r.find(_GSSP_LZ)
    if i < 4:
        return []
    def valid(a):
        w, h = r[a], r[a + 1]
        fp, ap = struct.unpack_from('<II', r, a + 12)
        return (w and h and not w & 7 and not h & 7 and w <= 128 and h <= 128
                and 0x08000000 < fp < 0x08000000 + n and 0x08000000 < ap < 0x08000000 + n)
    Z = bytes(20)
    base = int.from_bytes(r[i - 4:i], 'little') - 0x08000000
    if not (0 <= base < n - 60 and valid(base)):
        # Golden Sun 1: адреса таблиці — не в пулі літералів; шукаємо найдовший ряд записів (з порожніми)
        best = None
        a = 0
        while a < n - 60:
            if valid(a) and valid(a + 20) and valid(a + 40):
                b = a
                while b < n - 20 and (valid(b) or r[b:b + 20] == Z):
                    b += 20
                k = sum(1 for x in range(a, b, 20) if r[x])
                if k >= 50 and (best is None or k > best[1]):
                    best = (a, k)
                a = b
            else:
                a += 4
        if not best:
            return []
        base = best[0]
    recs = []
    a = base
    while a + 20 <= n:
        if r[a:a + 20] == Z:
            a += 20
            continue
        if not valid(a):
            break
        recs.append((r[a], r[a + 1], struct.unpack_from('<I', r, a + 12)[0] - 0x08000000))
        a += 20
    if len(recs) < 8:
        return []
    fps = sorted(set(x[2] for x in recs))
    found = {}
    srcs = []
    for w, h, fp in recs:
        k = fps.index(fp)
        end = fps[k + 1] if k + 1 < len(fps) else fp + 4 * 64
        ps = []
        for q in range(fp, min(end, n - 4), 4):
            v = int.from_bytes(r[q:q + 4], 'little')
            if 0x08000000 <= v < 0x08000000 + n:
                ps.append(v - 0x08000000)
        # стиснений спрайт чи ні — за тим, як читається більшість кадрів
        a1 = sum(1 for p in ps if gssp_frame(r, p, w, h, True))
        a0 = sum(1 for p in ps if gssp_frame(r, p, w, h, False))
        hdr = a1 >= a0
        if sum(1 for p in ps if p in skip) * 2 >= len(ps):
            continue
        for p in ps:
            if p in skip:
                continue
            if p in found:
                continue
            x = gssp_frame(r, p, w, h, hdr, srcs)
            if x:
                found[p] = [p, w * h, x[1], 'gssp', {'w': w, 'h': h, 'hdr': hdr}]
    # кадри, з байтів яких інші кадри беруть повтори: перезаписувати на місці не можна
    if srcs:
        srcs.sort()
        starts = [s for s, _ in srcs]
        import bisect
        for p, e in found.items():
            k = bisect.bisect_left(starts, p + e[2])
            if k and any(se > p for _, se in srcs[max(0, k - 64):k]):
                e[4]['dict'] = True
    # кадри, що налазять один на одного: «сирий» (без заголовка) — хибне прочитання, лишаємо кадр із заголовком
    res = []
    for p in sorted(found):
        e = found[p]
        if res and res[-1][0] + res[-1][2] > p:
            if res[-1][4]['hdr'] or not e[4]['hdr']:
                continue
            res.pop()
        res.append(e)
    return res


class GSSpriteFmt(Fmt):
    """Кадр спрайта: вказівник у таблиці кадрів — Rozpack його перепише; пакуємо без LZ."""
    WARN_BIGGER = False

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] if isinstance(dlg.entry[4], dict) else {}
        if tgt == dlg.entry[0] and m.get('dict'):
            return ('Інші кадри беруть повтори з байтів цього кадру: на місці замінити не можна — '
                    'вставте кадр в інше місце (вказівник Rozpack перепише).', True)
        need = 2 if m.get('hdr') else 0
        if (tgt + need) & 3:
            return ('Кадр має починатися з адреси, що дає остачу %d при діленні на 4 '
                    '(гра читає пікселі цілими словами).' % ((4 - need) & 3), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Невдала адреса', p[0]) if p else None

    def reprobe(self, app, e):
        x = gssp_frame(app.rom, e[0], e[4]['w'], e[4]['h'], e[4]['hdr'])
        return [e[0], e[1], x[1], 'gssp', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(entry[4])
        m.pop('dict', None)
        x = gssp_frame(app.rom, target, m['w'], m['h'], m['hdr'])
        return [[target, entry[1], x[1], 'gssp', m]] if x else []


# =====================================================================
#  Shining Force II (Mega Drive): стиснення «basic». Потік бітів зі слів (старший біт першим), без заголовка.
#  Групи по 16 елементів: спершу маска (4 півбайти: 0 — «0», 10x — 1 << x, 110 — 4, 1110 — 8, 1111 + 4 біти — як є),
#  біт 0 — слово з 4 півбайтів через список «перемістити на початок» (16 значень, спершу 0…15):
#  00/01 — позиції 0/1, 10x — 2/3, 110 — 4, 111 + 2 біти (0…2 → 5…7; 3 — ще 2 біти: 8…10; 3 — ще 2: 11…13; 3 — ще біт: 14/15);
#  біт 1 — повтор: 11 біт відстані в словах (0 — кінець), довжина 2, далі «1» — кінець, «01» — ще 1, «00» — ще 2 і далі.
#  Блоки — за 32-бітними вказівниками; одразу за 2 МБ ROM — пам'ять збережень, тож ROM не збільшується.
# =====================================================================
_SFB_SIG = bytes.fromhex('2afc000400052afc000600072afc00080009')


class _SFBits:
    __slots__ = ('r', 'p', 'acc', 'n')

    def __init__(self, r, p):
        self.r, self.p, self.acc, self.n = r, p, 0, 0

    def get(self, k):
        v = 0
        for _ in range(k):
            if not self.n:
                self.acc = self.r[self.p] << 8 | self.r[self.p + 1]
                self.p += 2
                self.n = 16
            self.n -= 1
            v = (v << 1) | ((self.acc >> self.n) & 1)
        return v


def sfb_decode(r, o, maxo=0x10000):
    if o & 1 or o < 0:
        return None
    b = _SFBits(r, o)
    mtf = list(range(16))
    out = []
    try:
        while True:
            m = 0
            for _ in range(4):
                if not b.get(1):
                    nib = 0
                elif not b.get(1):
                    nib = 1 << b.get(1)
                elif not b.get(1):
                    nib = 4
                elif not b.get(1):
                    nib = 8
                else:
                    nib = b.get(4)
                m = (m << 4) | nib
            for k in range(16):
                if not (m >> (15 - k)) & 1:
                    w = 0
                    for _ in range(4):
                        if not b.get(1):
                            i = b.get(1)
                        elif not b.get(1):
                            i = 2 + b.get(1)
                        elif not b.get(1):
                            i = 4
                        else:
                            v = b.get(2)
                            if v < 3:
                                i = 5 + v
                            else:
                                v = b.get(2)
                                if v < 3:
                                    i = 8 + v
                                else:
                                    v = b.get(2)
                                    i = 11 + v if v < 3 else 14 + b.get(1)
                        x = mtf.pop(i)
                        mtf.insert(0, x)
                        w = (w << 4) | x
                    out.append(w)
                else:
                    d = b.get(11)
                    if not d:
                        return b''.join(x.to_bytes(2, 'big') for x in out), b.p - o
                    if d > len(out):
                        return None
                    L = 2
                    while True:
                        if b.get(1):
                            break
                        if b.get(1):
                            L += 1
                            break
                        L += 2
                        if L > 0x8000:
                            return None
                    for _ in range(L):
                        out.append(out[-d])
                if len(out) * 2 > maxo:
                    return None
    except IndexError:
        return None


class _SFWriter:
    def __init__(self):
        self.out = bytearray()
        self.acc = self.n = 0

    def put(self, v, k):
        for i in range(k - 1, -1, -1):
            self.acc = (self.acc << 1) | ((v >> i) & 1)
            self.n += 1
            if self.n == 16:
                self.out += self.acc.to_bytes(2, 'big')
                self.acc = self.n = 0

    def done(self):
        if self.n:
            self.out += (self.acc << (16 - self.n)).to_bytes(2, 'big')
        return bytes(self.out)


_SFB_MASK = {0: (0, 1), 1: (0b100, 3), 2: (0b101, 3), 4: (0b110, 3), 8: (0b1110, 4)}


def _sfb_nib(i):
    if i < 2:
        return i, 2
    if i < 4:
        return 0b100 | (i - 2), 3
    if i == 4:
        return 0b110, 3
    if i < 8:
        return (0b111 << 2) | (i - 5), 5
    if i < 11:
        return (0b11111 << 2) | (i - 8), 7
    if i < 14:
        return (0b1111111 << 2) | (i - 11), 9
    return (0b111111111 << 1) | (i - 14), 10


def sfb_encode(data):
    d = bytes(data)
    if not d or len(d) & 1:
        raise ValueError('Розмір даних має бути парним і ненульовим.')
    w = [d[i] << 8 | d[i + 1] for i in range(0, len(d), 2)]
    n = len(w)
    heads = {}
    toks = []
    i = 0
    while i < n:
        bl = bd = 0
        if i + 1 < n:
            c = 0
            for s in reversed(heads.get((w[i], w[i + 1]), ())):
                if i - s > 2047 or c > 128:
                    break
                c += 1
                L = 2
                while i + L < n and w[s + L] == w[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s
        step = bl if bl >= 2 else 1
        for k in range(step):
            if i + k + 1 < n:
                heads.setdefault((w[i + k], w[i + k + 1]), []).append(i + k)
        toks.append(('m', bd, bl) if bl >= 2 else ('l', w[i]))
        i += step
    toks.append(('e',))
    b = _SFWriter()
    mtf = list(range(16))
    for g in range(0, len(toks), 16):
        grp = toks[g:g + 16]
        m = 0
        for k, t in enumerate(grp):
            if t[0] != 'l':
                m |= 1 << (15 - k)
        for sh in (12, 8, 4, 0):
            nib = (m >> sh) & 15
            if nib in _SFB_MASK:
                b.put(*_SFB_MASK[nib])
            else:
                b.put(0b1111, 4)
                b.put(nib, 4)
        for t in grp:
            if t[0] == 'l':
                for sh in (12, 8, 4, 0):
                    x = (t[1] >> sh) & 15
                    idx = mtf.index(x)
                    b.put(*_sfb_nib(idx))
                    mtf.pop(idx)
                    mtf.insert(0, x)
            elif t[0] == 'm':
                b.put(t[1], 11)
                k2, extra = divmod(t[2] - 2, 2)
                b.put(0, 2 * k2)
                if extra:
                    b.put(1, 2)
                else:
                    b.put(1, 1)
            else:
                b.put(0, 11)
    return b.done()


def sfb_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_SFB_SIG) < 0:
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
    found = {}
    lea = {0x41F9, 0x43F9, 0x45F9, 0x47F9, 0x49F9, 0x4BF9, 0x4DF9, 0x203C, 0x223C, 0x243C, 0x263C, 0x283C, 0x2A3C}
    for p, rs in refs.items():
        # у коді (перші 64 КБ) збіги з адресою випадкові — рахуємо лише LEA / MOVE.L #адреса
        rs = [q for q in rs if q >= 0x10000 or (q >= 2 and (r[q - 2] << 8 | r[q - 1]) in lea)]
        if not rs:
            continue
        x = sfb_decode(r, p)
        # короткі «блоки» трапляються випадково в коді — беремо від 512 байтів
        if x and len(x[0]) >= 512 and x[1] < len(x[0]):
            found[p] = [p, len(x[0]), x[1], 'sfbc', {'refs': tuple(rs)}]
    res = []
    last = 0
    for p in sorted(found):
        if p < last:
            continue
        res.append(found[p])
        last = p + found[p][2]
    return res


class SFBFmt(Fmt):
    """Shining Force II: 32-бітні вказівники — Rozpack переписує їх; ROM не можна збільшувати."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        a = e[0].to_bytes(4, 'big')
        return [p for p in e[4].get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def rom_limit(self, dlg):
        return 0x200000, "2 МБ (вище — пам'ять збережень гри)"

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = sfb_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'sfbc', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sfb_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'sfbc', m]]


# =====================================================================
#  Підключення до Rozpack
# =====================================================================

# ---------------------------------------------------------------------------
#  GBC: Camelot (Mario Tennis). LZSS без заголовка: байт прапорців молодшим бітом уперед,
#  1 — байт як є, 0 — повтор [lo][hi]: відстань $800 − ((hi >> 5) << 8 | lo) (1…2048),
#  довжина (hi & $1F) + 3; [00][00] — кінець. Блоки знаходимо за таблицями адрес на початку
#  банків, за кодом (LD HL/LD DE + CALL розпаковувача) і за таблицями, з яких код бере адресу.
#  Таблиці Rozpack не переписує — лише заміна на місці.
# ---------------------------------------------------------------------------
_CM_SIG = _re.compile(rb'\x2a\x46\x23\xe5\x6f\xb0\x28.\x78\x07\x07\x07\xf6\xf8\x67\x19', _re.S)


def cm_decode(r, o, maxo=0x8000):
    out = bytearray()
    q = o
    try:
        while True:
            f = r[q]
            q += 1
            for b in range(8):
                if f >> b & 1:
                    out.append(r[q])
                    q += 1
                else:
                    lo, hi = r[q], r[q + 1]
                    q += 2
                    if not (lo | hi):
                        return bytes(out), q - o
                    d = 0x800 - ((hi >> 5) << 8 | lo)
                    if d > len(out):
                        return None
                    for i in range((hi & 0x1F) + 3):
                        out.append(out[-d])
                if len(out) > maxo:
                    return None
    except IndexError:
        return None


def cm_encode(data):
    d = bytes(data)
    n = len(d)
    ml = [0] * n
    md = [0] * n
    heads = {}
    for i in range(n - 2):
        key = d[i:i + 3]
        lst = heads.get(key)
        if lst:
            lim = min(34, n - i)
            for s in reversed(lst):
                dist = i - s
                if dist > 0x800:
                    break
                L = 3
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if dist == 0x800 and L == 3:
                    continue            # [00][00] — це кінець потоку
                if L > ml[i]:
                    ml[i], md[i] = L, dist
                    if L == lim:
                        break
        else:
            lst = heads[key] = []
        lst.append(i)
        if len(lst) > 2048:
            del lst[:1024]
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, ml[i] + 1):
            if md[i] == 0x800 and L == 3:
                continue
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    items = []
    while i < n:
        L = how[i]
        if L == 1:
            items.append((1, d[i:i + 1]))
        else:
            v = 0x800 - md[i]
            items.append((0, bytes((v & 0xFF, (v >> 8) << 5 | (L - 3)))))
        i += L
    items.append((0, b'\x00\x00'))
    for k in range(0, len(items), 8):
        grp = items[k:k + 8]
        out.append(sum(f << j for j, (f, _) in enumerate(grp)))
        for _, b in grp:
            out += b
    return bytes(out)


def cm_scan(rom):
    r = bytes(rom)
    if not _CM_SIG.search(r, 0, 0x4000):
        return []
    m = _CM_SIG.search(r, 0, 0x4000)
    ent = r.rfind(b'\xf5\xc5\xd5\xd5\x2a\x37\x1f\x4f', 0, m.start())
    if ent < 0:
        return []
    call = bytes((0xCD, ent & 0xFF, ent >> 8))
    nb = len(r) // 0x4000
    cache = {}

    def dec(o, mn=16):
        if o not in cache:
            x = cm_decode(r, o)
            cache[o] = x if x and (o & 0x3FFF) + x[1] <= 0x4000 else None
        x = cache[o]
        return x if x and len(x[0]) >= mn else None

    def ptr(bk, w):
        return bk * 0x4000 + w - 0x4000 if bk and 0x4000 <= w < 0x8000 else None

    found = {}

    def add(o):
        found[o] = cache[o]

    def tab(o0, bk):
        p = o0
        miss = 0
        while p + 2 <= (bk + 1) * 0x4000 and miss < 2:
            o = ptr(bk, r[p] | r[p + 1] << 8)
            p += 2
            if o is not None and dec(o):
                add(o)
                miss = 0
                continue
            k = 0
            if o is not None:
                q = o
                while q + 2 <= (bk + 1) * 0x4000:
                    oo = ptr(bk, r[q] | r[q + 1] << 8)
                    if oo is None or not dec(oo):
                        break
                    add(oo)
                    k += 1
                    q += 2
            miss = 0 if k else miss + 1
    # таблиці на початку банків
    for b in range(1, nb):
        base = b * 0x4000
        k = 0
        mn = 0x8000
        while 0x4000 + 2 * k + 2 <= mn:
            w = r[base + 2 * k] | r[base + 2 * k + 1] << 8
            if not 0x4000 <= w < 0x8000:
                break
            mn = min(mn, w)
            k += 1
        for j in range(k):
            o = ptr(b, r[base + 2 * j] | r[base + 2 * j + 1] << 8)
            if o is not None and dec(o):
                add(o)
    # код
    for mc in _re.finditer(_re.escape(call), r):
        i = mc.start()
        bk = i // 0x4000
        w = r[max(0, i - 26):i]
        mm = _re.search(rb'(?:\x21(..)\x11..|\x11..\x21(..))$', w, _re.S)
        if mm:
            g = mm.group(1) or mm.group(2)
            a = g[0] | g[1] << 8
            o = ptr(bk, a) if bk else (a if a < 0x4000 else None)
            if o is not None and dec(o, 4):
                add(o)
            continue
        if b'\x2a\x66\x6f' not in w and b'\x2a\x56\x5f' not in w:
            continue
        cands = [x.group(1)[0] | x.group(1)[1] << 8 for x in _re.finditer(rb'[\x01\x11\x21](..)', w, _re.S)]
        cands += [x.group(1)[0] | x.group(2)[0] << 8 for x in _re.finditer(rb'\xc6(.)\x6f\xce(.)', w, _re.S)]
        for a in cands:
            o = ptr(bk, a)
            if o is not None:
                tab(o, bk)
    res = []
    end = 0
    for o in sorted(found):
        if o < end:
            continue
        x = found[o]
        res.append([o, len(x[0]), x[1], 'cmlz', {}])
        end = o + x[1]
    return res


class CamelotGBFmt(Fmt):
    """Mario Tennis (GBC): адреси блоків у таблицях і коді гри — лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить ці блоки через свої таблиці й код, які Rozpack не переписує: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = cm_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# ---------------------------------------------------------------------------
#  GBC: Camelot (Mario Golf). Потік без заголовка: байт прапорців (молодший біт першим): 1 — літерал, 0 — пара lo, hi:
#  довжина (hi & $1F) + 3, відстань $800 - ((hi >> 5) << 8 | lo); пара 00 00 — кінець.
#  Розпаковувач у банку 0 ($1F2F: HL = потік, DE = куди), дані — у WRAM, звідти HDMA у VRAM.
#  Блоки знаходяться за таблицями адрес у тому ж банку (щонайменше дві адреси поспіль на коректні
#  потоки) і за командами LD HL,адреса / LD DE,… / CALL розпаковувача. Лише заміна на місці.
# ---------------------------------------------------------------------------
_MG_SIG = bytes.fromhex('2a0f304a3c28e12fc6814f2a1213cb3938')
_MG_SIG2 = bytes.fromhex('78070707f6f8671978e61f')


def mg_decode(r, q, maxo=0x10000):
    out = bytearray()
    try:
        while True:
            t = r[q]
            q += 1
            for k in range(8):
                if t >> k & 1:
                    out.append(r[q])
                    q += 1
                else:
                    lo, hi = r[q], r[q + 1]
                    q += 2
                    if not lo and not hi:
                        return bytes(out), q
                    s = len(out) - (0x800 - ((hi >> 5) << 8 | lo))
                    if s < 0:
                        return None
                    for i in range((hi & 0x1F) + 3):
                        out.append(out[s + i])
                if len(out) > maxo:
                    return None
    except IndexError:
        return None

def mg_encode(data):
    d = bytes(data)
    N = len(d)
    chains = {}
    ml = [0] * N
    md = [0] * N
    for i in range(N):
        if i + 3 <= N:
            key = d[i:i + 3]
            ch = chains.get(key)
            if ch:
                lim = min(34, N - i)
                bl = 0
                cnt = 0
                for s in reversed(ch):
                    dist = i - s
                    if dist > 0x800:
                        break
                    cnt += 1
                    if cnt > 4096:
                        break
                    if bl >= 3 and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if dist == 0x800 and L == 3:
                        continue
                    if L > bl:
                        bl, ml[i], md[i] = L, L, dist
                        if L == lim:
                            break
                ch.append(i)
            else:
                chains[key] = [i]
    INF = 1 << 60
    cost = [INF] * (N + 1)
    how = [1] * (N + 1)
    cost[N] = 0
    for i in range(N - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
            if md[i] == 0x800 and L == 3:
                continue
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = 0
    done = False
    while not done:
        fp = len(out)
        out.append(0)
        t = 0
        for k in range(8):
            if i >= N:
                out += b'\0\0'
                done = True
                break
            L = how[i]
            if L == 1:
                t |= 1 << k
                out.append(d[i])
                i += 1
            else:
                x = 0x800 - md[i]
                out += bytes((x & 0xFF, (x >> 8) << 5 | (L - 3)))
                i += L
        out[fp] = t
    return bytes(out)


def mg_scan(rom):
    r = bytes(rom)
    if r.find(_MG_SIG, 0, 0x4000) < 0 or r.find(_MG_SIG2, 0, 0x4000) < 0:
        return []
    import re
    N = len(r)
    cache = {}

    def ok(o):
        if o in cache:
            return cache[o]
        v = None
        if r[o] & 1:
            x = mg_decode(r, o, 0x4000)
            if (x and len(x[0]) >= 16 and len(x[0]) % 16 == 0 and (x[1] - 1) // 0x4000 == o // 0x4000
                    and x[1] - o <= len(x[0]) + 32):
                v = (len(x[0]), x[1] - o)
        cache[o] = v
        return v

    good = {}
    for b in range(1, N // 0x4000):
        base = b * 0x4000
        for par in (0, 1):
            run = []
            for i in range(par, 0x3FFF, 2):
                w = r[base + i] | r[base + i + 1] << 8
                if 0x4000 <= w < 0x8000 and ok(base + w - 0x4000):
                    run.append((base + w - 0x4000, base + i))
                    continue
                if len(run) >= 2:
                    for o, p in run:
                        good.setdefault(o, set()).add(p)
                run = []
    # LD HL,потік / LD DE,куди / CALL розпаковувача
    ent = 0x1F2F if r[0x1F2F:0x1F33] == b'\xf5\xc5\xd5\x18' else None
    if ent is not None:
        pat = re.compile(rb'\x21(..)\x11..\xcd' + re.escape(bytes((ent & 0xFF, ent >> 8))), re.S)
        for m in pat.finditer(r):
            a = m.group(1)[0] | m.group(1)[1] << 8
            b = m.start() // 0x4000
            if b and 0x4000 <= a < 0x8000 and ok(b * 0x4000 + a - 0x4000):
                good.setdefault(b * 0x4000 + a - 0x4000, set()).add(m.start() + 1)
    # перекриття: лишаємо блок, на який більше посилань
    out = []
    for o in sorted(good):
        n, c = ok(o)
        if out and o < out[-1][0] + out[-1][2]:
            prev = out[-1]
            if len(good[o]) > len(good[prev[0]]):
                out[-1] = [o, n, c, 'cmgolf', {}]
            continue
        out.append([o, n, c, 'cmgolf', {}])
    return out


class MGFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків — у таблицях і коді гри'

    def reprobe(self, app, e):
        x = mg_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []



def scan_tables(rom, platform):
    if platform == 'md':
        return sfb_scan(rom)
    if platform == 'gb':
        return cm_scan(rom) + mg_scan(rom)
    g = gsun_scan(rom)
    return g + (gssp_scan(rom, {e[0] for e in g}) if platform == 'gba' else [])


def unpack(rom, e):
    if e[3] == 'sfbc':
        return sfb_decode(rom, e[0])
    if e[3] == 'gssp':
        m = e[4]
        x = gssp_frame(rom, e[0], m['w'], m['h'], m['hdr'])
        return (_gssp_to_tiles(x[0], m['w'], m['h']), x[1]) if x else None
    if e[3] == 'cmlz':
        return cm_decode(rom, e[0])
    if e[3] == 'cmgolf':
        x = mg_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    return gsun_decompress(rom, e)


def pack(data, kind, meta):
    if kind == 'sfbc':
        return sfb_encode(data)
    if kind == 'gssp':
        return gssp_encode(data, meta)
    if kind == 'cmlz':
        return cm_encode(data)
    if kind == 'cmgolf':
        data = bytes(data)
        if not data:
            raise ValueError('Порожні дані.')
        return mg_encode(data)
    return gsun_compress(data, kind, meta)


BEHAVIORS = {'gslh': CamelotArcFmt, 'gscn': CamelotArcFmt, 'cmlz': CamelotGBFmt, 'cmgolf': MGFmt, 'gssp': GSSpriteFmt, 'sfbc': SFBFmt}
