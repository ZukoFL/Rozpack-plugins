# -*- coding: utf-8 -*-
"""Плагін Rozpack. Radical Entertainment (SNES): Mario Is Missing! — LZSS з кільцем 4 КБ.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Radical Entertainment (SNES): Mario Is Missing!'
PLATFORMS = ('snes',)
ORDER = 66
FORMATS = {'rdlz': 'Radical LZSS (кільце 4 КБ, Mario Is Missing!)'}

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


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return rd_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = rd_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return rd_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'rdlz': RdFmt}
