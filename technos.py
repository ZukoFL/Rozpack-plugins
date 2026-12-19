# -*- coding: utf-8 -*-
"""Плагін Rozpack. Technos Japan: словник + повтори (Super Double Dragon, SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Technos Japan (Super Double Dragon)'
PLATFORMS = ('snes',)
ORDER = 75
FORMATS = {'tcdd': 'Technos dictionary + repeats (SNES)'}


# =====================================================================
#  Super Double Dragon (SNES, LoROM). Таблиця ресурсів у коді: записи [банк][адреса (2)][словник (2)].
#  Потік команд (кінець — байт 00):
#    0rrrcccc        c байтів як є, повторених r разів (обидва числа ненульові);
#    11rrrccc        префікс: додає старші біти до r і c наступної команди (можна кілька);
#    10LLoooo oooooooo  L+3 байти (3…6) зі словника: адреса словника + o (словник — дані в тому ж банку).
#  Словник — незмінні байти в кінці банку; копії беруться лише з нього. Лише заміна на місці.
# =====================================================================
_TC_SIG = _re.compile(rb'\xbd\x00\x00\xd0\x03\x4c..\x3c\x00\x00\x10.\x50\x03\x4c', _re.S)
_TC_TAB = _re.compile(rb'\xb9(..)\xaa\xb9(..)\x85\x31\xe2\x20\xb9(..)\x48\xab', _re.S)


def _lo(r, bk, a):
    return snes_copier_header(r) + (bk & 0x7F) * 0x8000 + (a & 0x7FFF)


def tc_decode(r, bk, src, base):
    """(дані, довжина блоку) або None."""
    hdr = snes_copier_header(r)
    end = len(r)

    def at(a):
        o = hdr + (bk & 0x7F) * 0x8000 + (a & 0x7FFF)
        if a < 0x8000 or o >= end:
            raise IndexError
        return r[o]
    x = src
    out = bytearray()
    e35 = e37 = 0
    try:
        while True:
            b = at(x)
            if b == 0:
                return bytes(out), x + 1 - src
            if b & 0xC0 == 0x80:
                n = ((b >> 4) & 3) + 3
                a = (((b & 15) << 8 | at(x + 1)) + base) & 0xFFFF
                x += 2
                for k in range(n):
                    out.append(at(a + k))
                e35 = e37 = 0
            elif b & 0x80:
                e35 = (e35 << 3 | (b & 0x38)) & 0xFFFF
                e37 = (e37 << 3 | (b & 7) << 4) & 0xFFFF
                x += 1
            else:
                c = (b & 15) | e37
                rp = ((b >> 4) & 7) | e35
                if not c or not rp:
                    return None
                x += 1
                seg = bytes(at(x + k) for k in range(c))
                out += seg * rp
                x += c
                e35 = e37 = 0
            if len(out) > 0x20000 or x > 0xFFFF:
                return None
    except IndexError:
        return None


def _hdr(c, r):
    if c % 16 == 0 and r % 8 == 0:
        return None                                # байт команди став би 00 (кінець)
    for k in range(4):
        if c < (16 << (3 * k)) and r < (8 << (3 * k)):
            return k + 1
    return None


def _emit(c, r):
    k = _hdr(c, r) - 1
    out = bytearray()
    for j in range(k, 0, -1):
        out.append(0xC0 | ((r >> (3 + 3 * (j - 1))) & 7) << 3 | ((c >> (4 + 3 * (j - 1))) & 7))
    out.append((r & 7) << 4 | (c & 15))
    return out


def tc_encode(data, D):
    """Найкоротший запис (динамічне програмування). D — байти словника (зсув 0…$FFF)."""
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    INF = 1 << 30
    idx = {}
    for o in range(min(len(D), 0x1000)):
        for L in range(3, 7):
            if o + L <= len(D):
                idx.setdefault(D[o:o + L], o)
    CMAX = 64
    run = {}
    for c in range(1, CMAX + 1):
        a = [0] * (n + 1)
        for k in range(n - 1 - c, -1, -1):
            if data[k] == data[k + c]:
                a[k] = a[k + 1] + 1
        run[c] = a
    br = ((1, 15, 1), (16, 127, 2), (128, 1023, 3), (1024, 8191, 4))
    dqs = [_deque() for _ in br]
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        bh = None
        for L in range(6, 2, -1):
            if i + L <= n:
                o = idx.get(data[i:i + L])
                if o is not None and 2 + cost[i + L] < best:
                    best, bh = 2 + cost[i + L], ('C', L, o)
        for bi, (lo, hi, h) in enumerate(br):
            j = i + lo
            if j > n:
                continue
            dq = dqs[bi]
            v = cost[j] + j
            while dq and dq[-1][0] >= v:
                dq.pop()
            dq.append((v, j))
            while dq[0][1] > i + hi:
                dq.popleft()
            m, mj = dq[0]
            if m - i + h < best:
                best, bh = m - i + h, ('L', mj - i, 1)
        for c in range(1, CMAX + 1):
            if i + 2 * c > n:
                break
            R = 1 + run[c][i] // c
            if R < 2:
                continue
            rs = set(range(2, min(R, 40) + 1))
            rs.add(min(R, 4095))
            for rp in rs:
                h = _hdr(c, rp)
                if h is None:
                    continue
                v = h + c + cost[i + c * rp]
                if v < best:
                    best, bh = v, ('R', c, rp)
        cost[i] = best
        how[i] = bh
    out = bytearray()
    i = 0
    while i < n:
        t = how[i]
        if t[0] == 'C':
            L, o = t[1], t[2]
            out += bytes((0x80 | (L - 3) << 4 | o >> 8, o & 255))
            i += L
        else:
            c, rp = t[1], t[2]
            out += _emit(c, rp) + data[i:i + c]
            i += c * rp
    out.append(0)
    return bytes(out)


def tc_scan(rom):
    r = bytes(rom)
    if not _TC_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    ents = []
    for t in _TC_TAB.finditer(r):
        s1, s2, s3 = (int.from_bytes(t.group(k), 'little') for k in (1, 2, 3))
        if not (s1 == s3 + 1 and s2 == s3 + 3):
            continue
        tb = hdr + ((t.start() - hdr) // 0x8000) * 0x8000 + (s3 & 0x7FFF)
        for i in range(256):
            p = tb + 5 * i
            if p + 5 > len(r):
                break
            e = r[p:p + 5]
            if not any(e):
                continue
            bk = e[0]
            src = e[1] | e[2] << 8
            base = e[3] | e[4] << 8
            if src < 0x8000 or base < 0x8000 or hdr + (bk & 0x7F) * 0x8000 >= len(r):
                break
            x = tc_decode(r, bk, src, base)
            if not x or not x[0]:
                break
            ents.append((_lo(r, bk, src), bk, src, base, p, x))
    if not ents:
        return []
    starts = sorted({e[0] for e in ents})
    res = {}
    for o, bk, src, base, p, x in ents:
        if o in res:
            res[o][4]['refs'] = res[o][4]['refs'] + (p,)
            continue
        a = _lo(r, bk, base)
        bend = hdr + (bk & 0x7F) * 0x8000 + 0x8000
        nx = [s for s in starts if a <= s < bend]
        dl = min(min(nx) if nx else bend, bend, a + 0x1006) - a
        res[o] = [o, len(x[0]), x[1], 'tcdd', {'bank': bk, 'base': base, 'dict': bytes(r[a:a + dl]), 'refs': (p,)}]
    return [res[o] for o in sorted(res)]


class TechnosFmt(Fmt):
    """Блок посилається на словник у своєму банку: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'блок читає байти словника у своєму банку ROM.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок читає байти словника у своєму банку ROM: '
                    'його можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        m = e[4]
        x = tc_decode(app.rom, m['bank'], (e[0] - snes_copier_header(app.rom)) & 0x7FFF | 0x8000, m['base'])
        return [e[0], len(x[0]), x[1], 'tcdd', m] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and _TC_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    if platform != 'snes':
        return []
    return tc_scan(rom)


def unpack(rom, e):
    m = e[4]
    return tc_decode(rom, m['bank'], (e[0] - snes_copier_header(rom)) & 0x7FFF | 0x8000, m['base'])


def pack(data, kind, meta):
    return tc_encode(data, (meta or {}).get('dict', b''))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'tcdd': TechnosFmt}
