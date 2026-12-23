# -*- coding: utf-8 -*-
"""Плагін Rozpack. Intelligent Systems: LZ на Game Boy Color (Pokémon Puzzle Challenge).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Intelligent Systems (LZ на GBC: Pokémon Puzzle Challenge)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'islz': 'Intelligent Systems LZ (GBC)'}


# =====================================================================
#  Команда — байт b:
#    00–7F — b+1 байтів як є;
#    80–BF — копія: довжина ((b >> 2) & 15) + 2, відстань ((b & 3) << 8 | байт) (1–1023);
#    C0–DF — копія: b2, b3; довжина ((b << 1 | b2 >> 7) & 63) + 2, відстань ((b2 & 7F) << 8 | b3);
#    E0–EF — байт v × (((b & 15) << 8 | байт) + 3);   F0–F7 — байт v × ((b & 7) + 3);   F8–FF — кінець.
#  Обгортка гри: A = банк, HL = адреса, DE = ціль, C = банк цілі.
#  Адреси: у коді (ld de / ld c / ld hl / ld a,банк / call) і в таблицях трійок (адреса, банк).
# =====================================================================
_IS_SIG = _re.compile(rb'\x2a\xcb\x7f\x20\x0a\x4f\x06\x00\x03\xcd(..)\xc3(..)\xcb\x77\x20\x22', _re.S)
_IS_TA = _re.compile(rb'\x6f\x26\x00\x4d\x44\x29\x09\x29\x29\x29\x29\x01(..)\x09\x3e(.)\xcd..\x23\x4f\x3e\2\xcd..\x23\x47', _re.S)
_IS_TB_FN = bytes.fromhex('4f87814f0600092a4f2a477e6069c9')


def is_decode(r, o, maxo=0x8000):
    out = bytearray()
    q = o
    try:
        while True:
            b = r[q]
            q += 1
            if b < 0x80:
                n = b + 1
                if q + n > len(r):
                    return None
                out += r[q:q + n]
                q += n
            elif b < 0xE0:
                if b < 0xC0:
                    d = (b & 3) << 8 | r[q]
                    q += 1
                    L = ((b >> 2) & 15) + 2
                else:
                    b2, b3 = r[q], r[q + 1]
                    q += 2
                    L = ((b << 1 | b2 >> 7) & 63) + 2
                    d = (b2 & 0x7F) << 8 | b3
                s = len(out) - d
                if d == 0 or s < 0:
                    return None
                for j in range(L):
                    out.append(out[s + j])
            elif b < 0xF0:
                n = ((b & 15) << 8 | r[q]) + 3
                out += bytes((r[q + 1],)) * n
                q += 2
            elif b < 0xF8:
                out += bytes((r[q],)) * ((b & 7) + 3)
                q += 1
            else:
                break
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    return bytes(out), q - o


def is_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i + 1] == d[i]:
            run[i] = run[i + 1] + 1
    heads = {}
    cands = [()] * n
    for i in range(n):
        key = d[i:i + 2]
        lst = heads.get(key)
        if lst and len(key) == 2:
            best = []
            kmax = 1
            lim = min(65, n - i)
            for j in reversed(lst[-512:]):
                if i - j > 0x7FFF:
                    break
                k = 2
                while k < lim and d[j + k] == d[i + k]:
                    k += 1
                if k > kmax:
                    best.append((k, i - j))
                    kmax = k
                    if k == lim:
                        break
            cands[i] = best
        if len(key) == 2:
            heads.setdefault(key, []).append(i)
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 1
    for i in range(n - 1, -1, -1):
        best, h = INF, None
        for L in range(1, min(128, n - i) + 1):
            c = 1 + L + cost[i + L]
            if c < best:
                best, h = c, ('l', L)
        R = run[i]
        if R >= 3:
            for L in (min(R, 10), min(R, 4098)):
                c = (2 if L <= 10 else 3) + cost[i + L]
                if c < best:
                    best, h = c, ('r', L)
            if R > 10:
                for L in range(3, min(R, 10) + 1):
                    c = 2 + cost[i + L]
                    if c < best:
                        best, h = c, ('r', L)
        lo = 2
        for k, dist in cands[i]:
            for L in range(lo, k + 1):
                c = (2 if L <= 17 and dist <= 1023 else 3) + cost[i + L]
                if c < best:
                    best, h = c, ('m', L, dist)
            lo = k + 1
        cost[i], how[i] = best, h
    out = bytearray()
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'l':
            L = h[1]
            out.append(L - 1)
            out += d[i:i + L]
        elif h[0] == 'r':
            L = h[1]
            if L <= 10:
                out += bytes((0xF0 | (L - 3), d[i]))
            else:
                v = L - 3
                out += bytes((0xE0 | v >> 8, v & 0xFF, d[i]))
        else:
            L, dist = h[1], h[2]
            if L <= 17 and dist <= 1023:
                out += bytes((0x80 | (L - 2) << 2 | dist >> 8, dist & 0xFF))
            else:
                v = L - 2
                out += bytes((0xC0 | v >> 1, (v & 1) << 7 | dist >> 8, dist & 0xFF))
        i += L
    out.append(0xFF)
    return bytes(out)


def _off(r, a, bk):
    if a < 0x4000:
        return a
    if a < 0x8000 and bk < len(r) // 0x4000:
        return bk * 0x4000 + a - 0x4000
    return None


def is_scan(rom):
    r = bytes(rom)
    m = _IS_SIG.search(r, 0, 0x4000)
    if not m:
        return []
    C = {}

    def add(o, kind, p):
        if o is None:
            return False
        x = is_decode(r, o)
        if not x or len(x[0]) < 16:
            return False
        C.setdefault(o, []).append((kind, p))
        return True
    # обгортка: ld a,банк / call …; шукаємо ld de / ld c / ld hl / ld a / call обгортки
    for w in _re.finditer(rb'\x11..\x0e.\x21(..)\x3e(.)\xcd(..)', r, _re.S):
        tgt = int.from_bytes(w[3], 'little')
        if tgt >= 0x4000 or r[tgt:tgt + 3] != b'\x47\xf0\xa6':
            continue
        add(_off(r, int.from_bytes(w[1], 'little'), w[2][0]), 'imm', w.start() + 5)
    # таблиці трійок: записи по 48 байтів (трійка на початку) і щільні таблиці трійок
    for t in _IS_TA.finditer(r):
        a, bk = int.from_bytes(t[1], 'little'), t[2][0]
        p = _off(r, a, bk)
        while p is not None and p + 3 <= len(r):
            o = _off(r, r[p] | r[p + 1] << 8, r[p + 2])
            if o is None or not r[p + 1] >= 0x40:
                break
            x = is_decode(r, o)
            if not x or len(x[0]) % 16 or len(x[0]) < 32:
                break
            add(o, 'tab', p)
            p += 48
    f = r.find(_IS_TB_FN)
    while f >= 0:
        fa = f % 0x4000 + (0x4000 if f >= 0x4000 else 0)
        call = b'\xcd' + bytes((fa & 0xFF, fa >> 8))
        cb = f // 0x4000
        for w in _re.finditer(rb'\x21(..)\xfa..' + _re.escape(call), r[cb * 0x4000:(cb + 1) * 0x4000], _re.S):
            p = _off(r, int.from_bytes(w[1], 'little'), cb)
            while p is not None and p + 3 <= len(r):
                o = _off(r, r[p] | r[p + 1] << 8, r[p + 2])
                if o is None or not r[p + 1] >= 0x40:
                    break
                x = is_decode(r, o)
                if not x or len(x[0]) % 16 or len(x[0]) < 32:
                    break
                add(o, 'tab', p)
                p += 3
        f = r.find(_IS_TB_FN, f + 1)
    res = []
    for o in sorted(C):
        x = is_decode(r, o)
        refs = tuple(sorted(set(C[o])))
        meta = {'refs': refs}
        if any(k == 'tab' for k, p in refs) or o < 0x4000:
            meta['fixed'] = True       # межі таблиць гри відомі не точно — лише на місці
        res.append([o, len(x[0]), x[1], 'islz', meta])
    out = []
    last = 0
    for e in res:
        if e[0] >= last:
            out.append(e)
            last = e[0] + e[2]
    return out


class ISFmt(Fmt):
    """Блок з адресою лише в коді можна перенести в будь-який банк; блоки з таблиць — лише на місці."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return [] if m.get('fixed') else [p for k, p in m.get('refs', ())]

    def pointers(self, app, e):
        return self._refs(e)

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        return 'на блок указує таблиця гри, межі якої Rozpack знає не точно'

    def bank_size(self, dlg):
        return 0x4000

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._refs(e):
            return None
        n = len(dlg.blob())
        for b in range(1, len(app.rom) // 0x4000):
            lo, hi = b * 0x4000, (b + 1) * 0x4000
            z = hi
            while z > lo and app.rom[z - 1] == 0xFF:
                z -= 1
            for x in app.entries:
                if lo <= x[0] < hi:
                    z = max(z, x[0] + x[2])
            t = z + 16
            if t + n <= hi:
                return t
        return None

    def end_target(self, dlg):
        t = self.free_target(dlg)
        if t is not None or not self._refs(dlg.entry):
            return t if t is not None else dlg.entry[0]
        return len(dlg.app.rom)

    def rom_limit(self, dlg):
        return 0x400000, '4 МБ (MBC5)'

    def post_write(self, app, entry, target, state):
        rom = app.rom
        n = len(rom)
        code = rom[0x148]
        if code < 9 and n > (0x8000 << code):
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            rom.extend(b'\xFF' * (size - n))
            rom[0x148] = c
            x = 0
            for b in rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            rom[0x14D] = x

    def _problem(self, dlg, tgt):
        e = dlg.entry
        n = len(dlg.blob())
        if tgt == e[0]:
            return None
        if not self._refs(e):
            return 'Цей блок можна замінити лише на тому ж місці: ' + self.in_place_why(dlg) + '.'
        bk = tgt // 0x4000
        if bk == 0 or (tgt + n - 1) // 0x4000 != bk:
            return 'Блок має лежати в одному банку, 1 і далі.'
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал. ' % (len(blob) - dlg.entry[2])
                    + ('Вставте блок у вільне місце.' if self._refs(dlg.entry) else 'Перенести його не можна.'))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p + 1] = a & 0xFF
            app.rom[p + 2] = a >> 8
            app.rom[p + 4] = target >> 14
        return len(ptrs)

    def reprobe(self, app, e):
        x = is_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = is_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(('imm', p) for p in (ptrs or [p for k, p in m.get('refs', ())]))
        return [[target, len(x[0]), x[1], 'islz', m]]


def detect(rom, platform):
    return platform == 'gb' and _IS_SIG.search(bytes(rom), 0, 0x4000) is not None


def scan_tables(rom, platform):
    return is_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return is_decode(rom, e[0])


def pack(data, kind, meta):
    return is_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = is_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'islz': ISFmt}
