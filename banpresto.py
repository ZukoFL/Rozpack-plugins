# -*- coding: utf-8 -*-
"""Плагін Rozpack. Banpresto (SNES): The Great Battle IV — LZSS з кільцевим буфером 2 КБ.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Banpresto (SNES): The Great Battle IV'
PLATFORMS = ('snes',)
ORDER = 66
FORMATS = {'bplz': 'Banpresto LZSS (кільце 2 КБ, Great Battle IV)'}

# =====================================================================
#  Блок: [$20][u16 довжина потоку без заголовка], далі байт-прапорці (молодший біт першим):
#  1 — байт як є; 0 — 2 байти: позиція в кільці = слово & $7FF, довжина = (другий байт >> 3) + 3.
#  Кільце 2 КБ спершу заповнене нулями, запис починається з $7DE. Розпаковувач — $AF:84B0.
#  Посилання на блоки — у сценаріях гри (24-бітні адреси серед команд), тому блоки замінюються
#  лише на місці. Плагін бере блоки, на які є адреса в ромі, з розміром, кратним 32 (графіка).
# =====================================================================
_SIG = bytes.fromhex('a9008f00287ea00128a907eba9fe547e7e')


def bp_dec(r, o, maxout=0x10000):
    if o + 4 > len(r) or r[o] != 0x20:
        return None
    end = o + 3 + (r[o + 1] | r[o + 2] << 8)
    if end > len(r):
        return None
    ring = bytearray(0x800)
    rp = 0x7DE
    out = bytearray()
    q = o + 3
    fl = nb = 0
    while q < end:
        if nb == 0:
            fl = r[q]
            q += 1
            nb = 8
            if q >= end:
                break
        bit = fl & 1
        fl >>= 1
        nb -= 1
        if bit:
            b = r[q]
            q += 1
            ring[rp] = b
            out.append(b)
            rp = (rp + 1) & 0x7FF
        else:
            if q + 2 > end:
                return None
            ofs = (r[q] | r[q + 1] << 8) & 0x7FF
            L = (r[q + 1] >> 3) + 3
            q += 2
            for k in range(L):
                b = ring[(ofs + k) & 0x7FF]
                ring[rp] = b
                out.append(b)
                rp = (rp + 1) & 0x7FF
        if len(out) > maxout:
            return None
    return bytes(out), end - o


def bp_enc(data):
    d = bytes(data)
    n = len(d)
    Z = 0x800
    v = bytes(Z) + d                    # кільце на початку — нулі
    heads = {}
    cand = [None] * n
    for i in range(0, Z + n - 2):
        k = v[i:i + 3]
        lst = heads.get(k)
        if lst is None:
            lst = heads[k] = []
        if i >= Z:
            cand[i - Z] = (lst, len(lst))
        lst.append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]
        h = None
        c = cand[i]
        if c and i + 2 < n:
            lst, ln = c
            iv = Z + i
            lim = min(34, n - i)
            bl = 0
            bs = 0
            for k in range(ln - 1, max(-1, ln - 1025), -1):
                s = lst[k]
                if iv - s > 0x800:
                    break
                L = 3
                while L < lim and v[s + L] == v[iv + L]:
                    L += 1
                if L > bl:
                    bl, bs = L, s
                    if L == lim:
                        break
            for m in range(3, bl + 1):
                cc = 17 + cost[i + m]
                if cc < best:
                    best, h = cc, (m, bs)
        cost[i] = best
        how[i] = h
    out = bytearray()
    i = 0
    flags_pos = -1
    nb = 8
    while i < n:
        if nb == 8:
            flags_pos = len(out)
            out.append(0)
            nb = 0
        h = how[i]
        if h is None:
            out[flags_pos] |= 1 << nb
            out.append(d[i])
            i += 1
        else:
            m, s = h
            pos = (s - Z + 0x7DE) & 0x7FF
            out += bytes((pos & 255, (pos >> 8) | (m - 3) << 3))
            i += m
        nb += 1
    if len(out) > 0xFFFF:
        raise ValueError('Блок завеликий для формату.')
    return bytes((0x20, len(out) & 255, len(out) >> 8)) + bytes(out)


def bp_scan(rom):
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    want = {}
    for o in range(len(r) - 4):
        if r[o] == 0x20:
            want[0x800000 | (o // 0x8000) << 16 | 0x8000 | (o & 0x7FFF)] = o
    found = set()
    for i in range(len(r) - 2):
        if r[i + 2] >= 0x80 and r[i + 1] >= 0x80:
            a = r[i] | r[i + 1] << 8 | r[i + 2] << 16
            if a in want:
                found.add(want[a])
    out = []
    for o in sorted(found):
        x = bp_dec(r, o)
        if not x or len(x[0]) < 32 or len(x[0]) % 32:
            continue
        out.append([o, len(x[0]), x[1], 'bplz', {'n': len(x[0])}])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class BpFmt(Fmt):
    """Блок LZSS: посилання — у сценаріях гри, тож лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків записані в сценаріях гри'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в сценаріях гри, тож блок можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Блок можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = bp_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])      # дані не змінено — лишаємо оригінальний потік
        return pack(data, 'bplz', e[4])

    def reprobe(self, app, e):
        x = bp_dec(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), x[1], 'bplz', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return bp_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = bp_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return bp_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'bplz': BpFmt}
