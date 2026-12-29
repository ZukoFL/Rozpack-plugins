# -*- coding: utf-8 -*-
"""Плагін Rozpack. ICOM Simulations (SNES): Daffy Duck: The Marvin Missions — RLE у два проходи (парні й непарні байти).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'ICOM Simulations (SNES): Daffy Duck: The Marvin Missions'
PLATFORMS = ('snes',)
ORDER = 66
FORMATS = {'icrl': 'ICOM: RLE у два проходи (парні, потім непарні байти)'}

# =====================================================================
#  Таблиця ресурсів (банк $82, $8000): записи по 8 байтів [тип][адреса 24 біти][куди u16 або 24 біти][розмір].
#  Тип 0 — у VRAM, 1 — палітра, 2 — у RAM (за адресою з запису). Усі стиснені однаково:
#  спершу парні байти виводу, потім непарні; кожен прохід — команди, байт b, n = (b&$1F)+1:
#   $00/$20 — n байтів як є;  $40 — кінець проходу;  $60 — пара (P,Q) n разів;  $80 — байт ×n;
#   $A0 — v, v+1, …;  $C0 — n нулів;  $E0 — v, v−1, …
#  Плагін додає блоки типів 0 і 2 (графіка й карти); палітри пропускає.
# =====================================================================
_LOADER = _re.compile(rb'\xa9(.)\x48\xab\xb9\x01(.)\x85\x16\xb9\x02.\x85\x17\xb9\x03.\x85\x18\xb9\x00.', _re.S)
_DEC_SIG = bytes.fromhex('a71629e0c940f0')


def _lo2off(a):
    if (a & 0xFFFF) < 0x8000:
        return None
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def _off2lo(o):
    return 0x800000 | (o // 0x8000) << 16 | 0x8000 | (o & 0x7FFF)


def ic_dec(r, o, maxn=0x10000):
    N = len(r)
    q = o
    passes = [bytearray(), bytearray()]
    par = 0
    while True:
        if q >= N:
            return None
        b = r[q]
        q += 1
        c = b & 0xE0
        n = (b & 0x1F) + 1
        out = passes[par]
        if c == 0x40:
            par += 1
            if par == 2:
                break
            continue
        if c in (0x00, 0x20):
            if q + n > N:
                return None
            out += r[q:q + n]
            q += n
        elif c == 0x60:
            if q + 2 > N:
                return None
            out += bytes((r[q], r[q + 1])) * n
            q += 2
        elif c == 0xC0:
            out += bytes(n)
        else:
            if q >= N:
                return None
            v = r[q]
            q += 1
            if c == 0x80:
                out += bytes([v]) * n
            elif c == 0xA0:
                out += bytes((v + k) & 255 for k in range(n))
            else:
                out += bytes((v - k) & 255 for k in range(n))
        if len(out) > maxn:
            return None
    a, b2 = passes
    if len(b2) > len(a) or len(a) - len(b2) > 1:
        return None
    d = bytearray(len(a) + len(b2))
    d[0::2] = a
    d[1::2] = b2
    return bytes(d), q - o


def _enc_pass(s):
    n = len(s)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        h = None
        for k in range(1, min(32, n - i) + 1):
            c = 1 + k + cost[i + k]
            if c < best:
                best, h = c, ('L', k)
        v = s[i]
        k = 1
        while i + k < n and s[i + k] == v and k < 32:
            k += 1
        for m in range(1, k + 1):
            c = (1 if v == 0 else 2) + cost[i + m]
            if c < best:
                best, h = c, ('Z', m) if v == 0 else ('R', m)
        for op, st in ((0xA0, 1), (0xE0, -1)):
            k = 1
            while i + k < n and s[i + k] == (v + st * k) & 255 and k < 32:
                k += 1
            for m in range(2, k + 1):
                c = 2 + cost[i + m]
                if c < best:
                    best, h = c, ('I' if st == 1 else 'D', m)
        if i + 3 < n:
            P, Q = s[i], s[i + 1]
            k = 1
            while i + 2 * k + 1 < n and s[i + 2 * k] == P and s[i + 2 * k + 1] == Q and k < 32:
                k += 1
            for m in range(2, k + 1):
                c = 3 + cost[i + 2 * m]
                if c < best:
                    best, h = c, ('P', m)
        cost[i] = best
        how[i] = h
    out = bytearray()
    i = 0
    while i < n:
        t, m = how[i]
        if t == 'L':
            out.append(m - 1)
            out += s[i:i + m]
            i += m
        elif t == 'Z':
            out.append(0xC0 | (m - 1))
            i += m
        elif t == 'R':
            out += bytes((0x80 | (m - 1), s[i]))
            i += m
        elif t == 'I':
            out += bytes((0xA0 | (m - 1), s[i]))
            i += m
        elif t == 'D':
            out += bytes((0xE0 | (m - 1), s[i]))
            i += m
        else:
            out += bytes((0x60 | (m - 1), s[i], s[i + 1]))
            i += 2 * m
    out.append(0x40)
    return out


def ic_enc(data):
    d = bytes(data)
    return bytes(_enc_pass(d[0::2]) + _enc_pass(d[1::2]))


def _table(r):
    if r.find(_DEC_SIG) < 0:
        return None
    m = _LOADER.search(r)
    if not m:
        return None
    bank = m.group(1)[0]
    hi = m.group(2)[0]
    return _lo2off(bank << 16 | hi << 8)


def ic_scan(rom):
    r = bytes(rom)
    T = _table(r)
    if T is None:
        return []
    out = {}
    i = 0
    while T + 8 * i + 8 <= len(r) and i < 1024:
        e = r[T + 8 * i:T + 8 * i + 8]
        t = e[0]
        a = e[1] | e[2] << 8 | e[3] << 16
        o = _lo2off(a)
        if t > 2 or o is None or o >= len(r):
            break
        x = ic_dec(r, o)
        if not x:
            break
        if t != 1 and len(x[0]) >= 32:
            ent = out.get(o)
            if ent is None:
                out[o] = [o, len(x[0]), x[1], 'icrl', {'n': len(x[0]), 'refs': [T + 8 * i + 1]}]
            else:
                ent[4]['refs'].append(T + 8 * i + 1)
        i += 1
    res = []
    for o in sorted(out):
        e = out[o]
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class IcFmt(Fmt):
    """Блок із таблиці ресурсів: можна переносити (адреса в записі таблиці переписується)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def repoint(self, app, entry, target, ptrs):
        a = _off2lo(target)
        k = 0
        for p in ptrs:
            app.rom[p:p + 3] = bytes((a & 255, a >> 8 & 255, a >> 16))
            k += 1
        return k

    def reprobe(self, app, e):
        x = ic_dec(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), x[1], 'icrl', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ic_dec(app.rom, target)
        if not x:
            return []
        m = dict(entry[4])
        m.pop('room', None)
        m['refs'] = list(ptrs) if ptrs else (list(m['refs']) if target == entry[0] else [])
        return [[target, len(x[0]), x[1], 'icrl', m]]


def detect(rom, platform):
    return platform == 'snes' and _table(bytes(rom)) is not None


def scan_tables(rom, platform):
    return ic_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = ic_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return ic_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'icrl': IcFmt}
