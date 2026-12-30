# -*- coding: utf-8 -*-
"""Плагін Rozpack. Radical Entertainment (SNES): Mario Is Missing! — LZSS з кільцем 4 КБ.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Radical Entertainment (SNES): Mario Is Missing!, The Terminator'
PLATFORMS = ('snes',)
ORDER = 66
FORMATS = {'rdlz': 'Radical LZSS (кільце 4 КБ, Mario Is Missing!)', 'rdtm': 'Radical LZ (The Terminator)'}

# =====================================================================
#  Ресурс: [тип 3][байт прапорців][дані…]. Прапорці старшим бітом уперед: 1 — байт як є;
#  0 — слово (старший байт першим) v: v = 0 — кінець, інакше позиція в кільці v >> 4, довжина (v & 15) + 2.
#  Кільце 4 КБ, запис з позиції 1; після 8 команд наступний байт прапорців іде просто в потоці.
#  Розпаковувач — $80:8E12 (тип 1 — RLE, тип 2 — RLE слів для карт). Адреси ресурсів записані дуже по-різному
#  (у коді, списках, структурах рівнів), тож плагін шукає потоки самі: копії лише з уже записаної частини
#  кільця, розмір кратний 32. Заміна лише на місці.
# =====================================================================
_SIG = bytes.fromhex('a9088564a45dc88460c8845da20100a00000b2600a48')


def rd_dec(r, o, maxn=0x10000, strict=False):
    N = len(r)
    if o + 3 > N or r[o] != 3:
        return None
    ring = bytearray(0x1000)
    x = 1
    out = bytearray()
    fp = o + 1
    q = o + 2
    try:
        while True:
            fl = r[fp]
            for _ in range(8):
                if fl & 0x80:
                    b = r[q]
                    q += 1
                    out.append(b)
                    ring[x] = b
                    x = (x + 1) & 0xFFF
                else:
                    v = r[q] << 8 | r[q + 1]
                    q += 2
                    if v == 0:
                        return bytes(out), q - o
                    p = v >> 4
                    L = (v & 15) + 2
                    if strict and len(out) < 0xFFF and (p < 1 or p - 1 >= len(out)):
                        return None
                    for k in range(L):
                        b = ring[(p + k) & 0xFFF]
                        out.append(b)
                        ring[x] = b
                        x = (x + 1) & 0xFFF
                fl = (fl << 1) & 0xFF
                if len(out) > maxn:
                    return None
            fp = q
            q += 1
    except IndexError:
        return None


def rd_enc(data):
    d = bytes(data)
    n = len(d)
    heads = {}
    cand = [None] * n
    for i in range(n - 1):
        k = d[i:i + 2]
        lst = heads.get(k)
        if lst is None:
            lst = heads[k] = []
        cand[i] = (lst, len(lst))
        lst.append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]
        h = None
        lst, ln = cand[i] if cand[i] else ([], 0)
        lim = min(17, n - i)
        bl = bs = 0
        for k in range(ln - 1, max(-1, ln - 513), -1):
            p = lst[k]
            if i - p > 0xFFF:
                break
            L = 2
            while L < lim and d[p + L] == d[i + L]:
                L += 1
            if L > bl:
                bl, bs = L, p
                if L == lim:
                    break
        if bl:
            pos = (bs + 1) & 0xFFF          # позиція в кільці байта виводу bs
            for m in range(2, bl + 1):
                if pos == 0 and m == 2:
                    continue                # слово 0 — кінець потоку
                c = 17 + cost[i + m]
                if c < best:
                    best, h = c, (m, pos)
        cost[i] = best
        how[i] = h
    out = bytearray(b'\x03')
    fp = len(out)
    out.append(0)
    nb = 0
    i = 0

    def item():
        nonlocal fp, nb
        if nb == 8:
            fp = len(out)
            out.append(0)
            nb = 0
    while i < n:
        item()
        h = how[i]
        if h is None:
            out[fp] |= 0x80 >> nb
            out.append(d[i])
            i += 1
        else:
            m, pos = h
            v = pos << 4 | (m - 2)
            out += bytes((v >> 8, v & 255))
            i += m
        nb += 1
    item()
    out += b'\x00\x00'
    return bytes(out)


def rd_scan(rom):
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    out = []
    o = 0
    n = len(r)
    end = 0
    for o in range(n - 4):
        if o < end or r[o] != 3:
            continue
        x = rd_dec(r, o, strict=True)
        if not x or len(x[0]) < 64 or len(x[0]) % 32:
            continue
        out.append([o, len(x[0]), x[1], 'rdlz', {'n': len(x[0])}])
        end = o + x[1]
    return out


class RdFmt(Fmt):
    """Ресурс LZSS: адреси записані в різних структурах гри, тож лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси ресурсів записані в різних структурах гри'

    def in_place_err(self, dlg):
        return 'адреси ресурсів записані в різних структурах гри, тож ресурс можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Ресурс можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = rd_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'rdlz', e[4])

    def reprobe(self, app, e):
        x = rd_dec(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), x[1], 'rdlz', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))



# =====================================================================
#  The Terminator (SNES): простий LZ, розпаковувач $80:D8A3 (вивід у $7E:2800). Байт c < $80 — c + 1 байтів
#  як є; c ≥ $80 — копія з відстані $100 − c (1–128), далі байт довжини (0 — кінець потоку).
#  Адреси: «екрани» — запис [адреса карти][адреса тайлів]… у тому ж банку (LDX #запис / LDA #банк перед
#  JSL $80:D6A4, $80:D7EF, $80:DF2B; або LDA довге / TAX), окремі блоки — LDX #адреса / LDA #банк / JSL $80:D8A3.
#  Блоки лежать впритул, тож лише заміна на місці.
# =====================================================================
_TM_SIG = bytes.fromhex('a9ff8529a00000bbb72430111a8527c8b7249d0028e8c627d0f5c880eb')
_TM_CALL = _re.compile(rb'\x22(\xa3\xd8|\xa4\xd6|\xef\xd7|\x2b\xdf)[\x00\x80]')


def tm_dec(r, o, maxn=0x10000):
    N = len(r)
    out = bytearray()
    q = o
    try:
        while True:
            c = r[q]
            q += 1
            if c < 0x80:
                if q + c + 1 > N:
                    return None
                out += r[q:q + c + 1]
                q += c + 1
            else:
                L = r[q]
                q += 1
                if L == 0:
                    return bytes(out), q - o
                s = len(out) - (0x100 - c)
                if s < 0:
                    return None
                for k in range(L):
                    out.append(out[s + k])
            if len(out) > maxn:
                return None
    except IndexError:
        return None


def tm_enc(data):
    d = bytes(data)
    n = len(d)
    INF = 1 << 60
    best = [None] * n                 # найдовша копія для кожної позиції: (довжина, відстань)
    for i in range(1, n):
        bl = bd = 0
        lim = min(255, n - i)
        for dist in range(1, min(128, i) + 1):
            if d[i - dist] != d[i] or (bl and (bl >= lim or d[i - dist + bl] != d[i + bl])):
                continue
            L = 1
            while L < lim and d[i - dist + L] == d[i + L]:
                L += 1
            if L > bl:
                bl, bd = L, dist
                if L == lim:
                    break
        if bl >= 3:
            best[i] = (bl, bd)
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = INF
        h = None
        for k in range(1, min(128, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < c:
                c, h = v, (0, k)
        if best[i]:
            L, dist = best[i]
            for m in range(L, 2, -1):
                v = 2 + cost[i + m]
                if v < c:
                    c, h = v, (dist, m)
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = 0
    while i < n:
        dist, k = how[i]
        if dist == 0:
            out.append(k - 1)
            out += d[i:i + k]
        else:
            out += bytes((0x100 - dist, k))
        i += k
    out += b'\xff\x00'
    return bytes(out)


def _lo(b, a):
    return (b & 0x7F) * 0x8000 + (a & 0x7FFF)


def tm_scan(rom):
    r = bytes(rom)
    if r.find(_TM_SIG) < 0:
        return []
    refs = {}
    for m in _TM_CALL.finditer(r):
        p = m.start()
        w = r[max(0, p - 16):p]
        mx = list(_re.finditer(rb'\xa2(..)', w, _re.S))
        mxl = list(_re.finditer(rb'\xaf(..)(.)\xaa', w, _re.S))
        ma = list(_re.finditer(rb'\xa9(.)', w, _re.S))
        if not ma:
            continue
        X = None
        if mx:
            X = mx[-1].group(1)[0] | mx[-1].group(1)[1] << 8
        if mxl and (not mx or mxl[-1].start() > mx[-1].start()):
            o = _lo(mxl[-1].group(2)[0], mxl[-1].group(1)[0] | mxl[-1].group(1)[1] << 8)
            X = r[o] | r[o + 1] << 8 if o + 1 < len(r) else None
        if X is None or X < 0x8000:
            continue
        bk = ma[-1].group(1)[0]
        o = _lo(bk, X)
        if o + 4 > len(r):
            continue
        if m.group(1) == b'\xa3\xd8':
            refs.setdefault(o, set())
        else:
            for k in range(2):
                a = r[o + 2 * k] | r[o + 2 * k + 1] << 8
                if a >= 0x8000:
                    refs.setdefault(_lo(bk, a), set())
    res = []
    for o in sorted(refs):
        x = tm_dec(r, o)
        if not x or len(x[0]) < 32:
            continue
        res.append([o, len(x[0]), x[1], 'rdtm', {'n': len(x[0])}])
    out = []
    end = -1
    for e in res:
        if e[0] < end:
            continue
        out.append(e)
        end = e[0] + e[2]
    return out


class TmFmt(RdFmt):
    """The Terminator: блоки лежать впритул, тож лише заміна на місці."""

    def in_place_why(self, dlg):
        return 'блоки лежать впритул один до одного'

    def in_place_err(self, dlg):
        return 'блоки лежать впритул один до одного, тож блок можна замінити лише на місці.'

    def pack_for(self, rom, e, data):
        x = tm_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'rdtm', e[4])

    def reprobe(self, app, e):
        x = tm_dec(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), x[1], 'rdtm', m]

def detect(rom, platform):
    r = bytes(rom)
    return platform == 'snes' and (r.find(_SIG) >= 0 or r.find(_TM_SIG) >= 0)


def scan_tables(rom, platform):
    return rd_scan(rom) + tm_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'rdtm':
        x = tm_dec(bytes(rom), e[0])
        return (x[0], x[1]) if x else None
    x = rd_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return tm_enc(data) if kind == 'rdtm' else rd_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'rdlz': RdFmt, 'rdtm': TmFmt}
