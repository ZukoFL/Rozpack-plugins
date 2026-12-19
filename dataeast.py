# -*- coding: utf-8 -*-
"""Плагін Rozpack. Data East: LZSS з кільцем 1 КБ Side Pocket (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Data East (Side Pocket)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'delz': 'Data East LZSS (кільце 1 КБ)'}


# =====================================================================
#  LZSS: кільце 1 КБ (нулі, запис з $3BE), байт прапорців молодшим бітом уперед (1 — байт як є),
#  повтор — слово: старші 6 бітів = довжина − 3, молодші 10 — позиція в кільці. Розпаковувач зупиняється,
#  коли вивід досяг потрібного розміру. Довгий повтор гра копіює спершу в кільці, тож джерело не має
#  перекривати місце запису (відстань ≤ 1024 − довжина). Три види блоків:
#   'res' — ресурс [тип 4][адреса у відеопам'яті][слово w][потік], розмір = (w >> 4) * 32 байтів;
#           на нього вказують 32-бітні адреси в описах екранів;
#   'hdr' — [слово w = розмір у байтах][потік], адреса — у LEA в коді;
#   'raw' — лише потік, розмір — сталий у коді (MOVE.W #n,D7), адреса — у LEA.
#  Розмір розпакованих даних не змінюється (від нього залежать передача у відеопам'ять і буфер).
# =====================================================================
_DE_SIG = bytes.fromhex('363c03be72071' '81ae20c6400001a')
_DE_LEA = _re.compile(rb'\x41\xf9(....)', _re.S)


def de_stream(r, q, n):
    """Розпакувати n байтів із потоку від q. (дані, кінець потоку) або None."""
    ring = bytearray(0x400)
    w = 0x3BE
    out = bytearray()
    left = n
    try:
        while True:
            f = r[q]
            q += 1
            for b in range(8):
                if f >> b & 1:
                    c = r[q]
                    q += 1
                    out.append(c)
                    ring[w] = c
                    w = (w + 1) & 0x3FF
                    left -= 1
                else:
                    x = r[q] << 8 | r[q + 1]
                    q += 2
                    p = x & 0x3FF
                    L = (x >> 10) + 3
                    if L >= 9 and p + L <= 0x400 and w + L <= 0x400:
                        # швидкий шлях гри: спершу копія в кільці, потім вивід з кільця
                        for k in range(L):
                            ring[w + k] = ring[p + k]
                        out += ring[p:p + L]
                        w = (w + L) & 0x3FF
                    else:
                        for k in range(L):
                            c = ring[(p + k) & 0x3FF]
                            ring[w] = c
                            w = (w + 1) & 0x3FF
                            out.append(c)
                    left -= L
                if left <= 0:
                    return (bytes(out), q) if left == 0 else None
    except IndexError:
        return None


def de_encode(data):
    d = bytes(data)
    n = len(d)
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = heads.get(key)
            if lst:
                for s in reversed(lst):
                    if i - s > 1021:
                        break
                    # копія з кільця йде через кільце: джерело не має заходити на місце запису
                    lim = min(66, n - i, 1024 - (i - s))
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, i - s
                        if L == 66 or L == n - i:
                            break
            else:
                lst = heads[key] = []
            lst.append(i)
            if len(lst) > 512:
                del lst[:256]
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                f |= 1 << b
                out.append(d[i])
            else:
                pos = (0x3BE + i - bd[i]) & 0x3FF
                x = ((L - 3) << 10) | pos
                out += bytes((x >> 8, x & 0xFF))
            i += L
        out[fpos] = f
    x = de_stream(bytes(out), 0, n)
    if not x or x[0] != d:
        raise ValueError('Помилка стискання.')
    return bytes(out)


def _de_res(r, o):
    """Ресурс типу 4: (дані, довжина блоку) або None."""
    if o + 8 > len(r) or r[o:o + 2] != b'\x00\x04':
        return None
    vr = r[o + 2] << 8 | r[o + 3]
    w = r[o + 4] << 8 | r[o + 5]
    n = (w >> 4) << 5
    if n < 32 or vr & 0x1F or vr + n > 0x10000:
        return None
    x = de_stream(r, o + 6, n)
    return (x[0], x[1] - o) if x else None


def _de_hdr(r, o):
    if o + 3 > len(r):
        return None
    w = r[o] << 8 | r[o + 1]
    n = (w >> 5) << 5
    if n < 32:
        return None
    x = de_stream(r, o + 2, n)
    return (x[0], x[1] - o) if x else None


def de_unpack(rom, e):
    m = e[4]
    r = bytes(rom)
    if m['t'] == 'res':
        return _de_res(r, e[0])
    if m['t'] == 'hdr':
        return _de_hdr(r, e[0])
    x = de_stream(r, e[0], m['n'])
    return (x[0], x[1] - e[0]) if x else None


def de_scan(rom):
    r = bytes(rom)
    if r.find(_DE_SIG, 0, min(len(r), 0x100000)) < 0:
        return []
    n = len(r)
    found = {}
    # описи екранів: 32-бітні адреси ресурсів типу 4
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x200 <= v < n - 8 and not v & 1 and r[v] == 0 and r[v + 1] == 4:
                p = st + 4 * k
                if v in found:
                    if found[v][4]['t'] == 'res':
                        found[v][4]['refs'].append(p)
                    continue
                x = _de_res(r, v)
                if x:
                    found[v] = [v, len(x[0]), x[1], 'delz', {'t': 'res', 'refs': [p], 'n': len(x[0]), 'vr': r[v + 2] << 8 | r[v + 3]}]
    # код: LEA блок,A0 … MOVE.W (A0)+,D7 / BSR — 'hdr'; LEA … MOVE.W #n,D7 / BSR — 'raw'
    for m in _DE_LEA.finditer(r):
        i = m.start()
        if i & 1:
            continue
        v = int.from_bytes(m.group(1), 'big')
        if not 0x200 <= v < n - 4 or v & 1:
            continue
        seg = r[i + 6:i + 40]
        k = seg.find(b'\x3e\x18\x61\x00')
        k2 = seg.find(b'\x3e\x3c')
        if k >= 0 and not k & 1:
            if v in found:
                if found[v][4]['t'] == 'hdr':
                    found[v][4]['refs'].append(i + 2)
                continue
            x = _de_hdr(r, v)
            if x:
                found[v] = [v, len(x[0]), x[1], 'delz', {'t': 'hdr', 'refs': [i + 2], 'n': len(x[0]),
                                                        'w': r[v] << 8 | r[v + 1]}]
        elif k2 >= 0 and not k2 & 1 and seg[k2 + 4:k2 + 6] == b'\x61\x00':
            nn = ((seg[k2 + 2] << 8 | seg[k2 + 3]) >> 5) << 5
            if v in found or nn < 32:
                continue
            x = de_stream(r, v, nn)
            if x:
                found[v] = [v, nn, x[1] - v, 'delz', {'t': 'raw', 'refs': [i + 2], 'n': nn}]
    res = []
    end = 0
    for v in sorted(found):
        e = found[v]
        if v < end:
            continue
        e[4]['refs'] = tuple(e[4]['refs'])
        res.append(e)
        end = v + e[2]
    return res


def de_pack(data, meta):
    d = bytes(data)
    if len(d) != meta['n']:
        raise ValueError('Розмір даних має лишитися %d байтів.' % meta['n'])
    s = de_encode(d)
    if meta['t'] == 'res':
        return b'\x00\x04' + struct.pack('>HH', meta.get('vr', 0), len(d) // 2) + s
    if meta['t'] == 'hdr':
        return struct.pack('>H', meta.get('w', len(d))) + s
    return s


class DEFmt(MDGameFmt):
    """Блоки за 32-бітними адресами (описи екранів, LEA в коді) — можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = de_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = de_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and bytes(rom[:min(len(rom), 0x100000)]).find(_DE_SIG) >= 0


def scan_tables(rom, platform):
    return de_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return de_unpack(rom, e)


def pack(data, kind, meta):
    return de_pack(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'delz': DEFmt}
