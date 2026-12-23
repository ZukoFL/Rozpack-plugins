# -*- coding: utf-8 -*-
"""Плагін Rozpack. Interactive Imagination: RLE на Game Boy Color (Magi Nation) —
набори тайлів локацій і тайли картинок-заставок.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Interactive Imagination (RLE на GBC: Magi Nation)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'iirl': 'Interactive Imagination RLE (GBC)'}


# =====================================================================
#  Розпаковувач гри: керувальний байт b, два старші біти — вид:
#    00 — (b & $3F) байтів як є (0 — кінець);   01 — ((b & $3F) << 8 | наступний) байтів як є;
#    10 — наступний байт (b & $3F) разів (0 — кінець);   11 — наступний байт ((b & $3F) << 8 | наступний) разів.
#  Адреси — трійки (lo, hi, банк):
#    • записи локацій по 15 байтів (5 трійок; третя — набір тайлів, 2 КБ);
#    • записи картинок по 19 байтів (трійки 0 і 6 — тайли), до них веде таблиця слів у коді.
#  Потік не переходить у наступний банк.
# =====================================================================
_II_SIG = _re.compile(rb'\x7e\xcb\x77\x20\x0a\xcb\x7f\x20\x03\xc3..\xc3..\xcb\x7f\x20\x03\xc3..\xc3..'
                      rb'\x2a\xe6\x3f\xa7\xc8\x4f\x2a\x12\x13\x0d\x20\xfa', _re.S)
_II_SCN = _re.compile(rb'\x21(..)\xfa..\x16\x00\x5f\xcb\x23\xcb\x12\x19\x2a\x66\x6f', _re.S)


def ii_decode(r, o, maxo=0x10000):
    out = bytearray()
    q = o
    lim = (o // 0x4000 + 1) * 0x4000
    try:
        while True:
            b = r[q]
            q += 1
            t, c = b >> 6, b & 0x3F
            if t == 0:
                if c == 0:
                    break
                out += r[q:q + c]
                q += c
            elif t == 1:
                n = c << 8 | r[q]
                q += 1
                out += r[q:q + n]
                q += n
            elif t == 2:
                if c == 0:
                    break
                out += bytes((r[q],)) * c
                q += 1
            else:
                n = c << 8 | r[q]
                q += 1
                out += bytes((r[q],)) * n
                q += 1
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    if q > len(r) or q > lim:
        return None
    return bytes(out), q - o


def ii_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i + 1] == d[i]:
            run[i] = run[i + 1] + 1
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 1
    mv = [INF] * (n + 2)          # min(j + cost[j]) для j ≥ індексу — для довгих «байтів як є»
    mj = [n] * (n + 2)
    mv[n] = n + cost[n]
    for i in range(n - 1, -1, -1):
        best, h = INF, None
        # повтор
        for L in (min(run[i], 63), min(run[i], 0x3FFF)):
            if L >= 1:
                c = (2 if L <= 63 else 3) + cost[i + L]
                if c < best:
                    best, h = c, ('r', L)
        if run[i] > 63:
            for L in range(2, 64):
                c = 2 + cost[i + L]
                if c < best:
                    best, h = c, ('r', L)
        # байти як є (короткі; довгі — коли вигідно)
        for L in range(1, min(63, n - i) + 1):
            c = 1 + L + cost[i + L]
            if c < best:
                best, h = c, ('l', L)
        if i + 64 <= n and i + 64 <= n:
            j = mj[i + 64]
            if j - i <= 0x3FFF:
                c = 2 - i + mv[i + 64]
                if c < best:
                    best, h = c, ('l', j - i)
        cost[i], how[i] = best, h
        v = i + best
        if v <= mv[i + 1]:
            mv[i], mj[i] = v, i
        else:
            mv[i], mj[i] = mv[i + 1], mj[i + 1]
    out = bytearray()
    i = 0
    while i < n:
        k, L = how[i]
        if k == 'r':
            if L <= 63:
                out += bytes((0x80 | L, d[i]))
            else:
                out += bytes((0xC0 | L >> 8, L & 0xFF, d[i]))
        elif L <= 63:
            out.append(L)
            out += d[i:i + L]
        else:
            out += bytes((0x40 | L >> 8, L & 0xFF))
            out += d[i:i + L]
        i += L
    out.append(0)
    return bytes(out)


def _tri(r, p):
    a = r[p] | r[p + 1] << 8
    bk = r[p + 2]
    if 0x4000 <= a < 0x8000 and 0 < bk < len(r) // 0x4000:
        return bk * 0x4000 + a - 0x4000
    return None


def ii_scan(rom):
    r = bytes(rom)
    if not _II_SIG.search(r, 0, 0x4000):
        return []
    C = {}

    def add(o, p):
        if o is None:
            return False
        x = ii_decode(r, o)
        if not x or len(x[0]) < 64 or len(x[0]) % 16:
            return False
        C.setdefault(o, []).append(p)
        return True
    # записи локацій: щонайменше 16 записів поспіль по 15 байтів, третя трійка — тайли 2 КБ
    seen = set()
    p = 0
    n = len(r)
    while p + 15 <= n:
        p0 = p
        k = 0
        while p + 15 <= n:
            o = _tri(r, p + 6)
            x = ii_decode(r, o, 0x900) if o is not None else None
            if not x or len(x[0]) != 0x800:
                break
            k += 1
            p += 15
        if k >= 16 and p0 not in seen:
            for j in range(k):
                add(_tri(r, p0 + 15 * j + 6), p0 + 15 * j + 6)
            seen.add(p0)
            continue
        p = p0 + 1
    # записи картинок: ld hl,таблиця / ld a,(індекс) / … / ld a,(hl+) / ld h,(hl) / ld l,a
    for m in _II_SCN.finditer(r):
        cb = m.start() // 0x4000
        a = int.from_bytes(m[1], 'little')
        if not cb or not 0x4000 <= a < 0x8000:
            continue
        t = cb * 0x4000 + a - 0x4000
        while t + 2 <= n:
            w = r[t] | r[t + 1] << 8
            if not 0x4000 <= w < 0x8000:
                break
            rec = cb * 0x4000 + w - 0x4000
            if rec + 19 > n or not add(_tri(r, rec), rec):
                break
            add(_tri(r, rec + 6), rec + 6)
            t += 2
    res = []
    for o in sorted(C):
        x = ii_decode(r, o)
        refs = tuple(sorted(set(C[o])))
        a = (o & 0x3FFF) | 0x4000
        tri = bytes((a & 0xFF, a >> 8, o >> 14))
        meta = {'refs': refs}
        f = r.find(tri)
        while f >= 0:
            if f not in refs:
                meta['fixed'] = True       # ще одна така трійка — можливо, посилання, якого Rozpack не знає
                break
            f = r.find(tri, f + 1)
        res.append([o, len(x[0]), x[1], 'iirl', meta])
    out = []
    last = 0
    for e in res:
        if e[0] >= last:
            out.append(e)
            last = e[0] + e[2]
    return out


class IIFmt(Fmt):
    """Блок можна перенести в будь-який банк, 1 і далі: Rozpack перепише трійки (адреса, банк) у записах."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return [] if m.get('fixed') else list(m.get('refs', ()))

    def pointers(self, app, e):
        return self._refs(e)

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        return 'його адреса трапляється в ROM ще в місці, яке Rozpack не впізнає як посилання'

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
            return 'Блок має лежати в одному банку, 1 і далі: розпаковувач гри не переходить у наступний банк.'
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
            app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8, target >> 14))
        return len(ptrs)

    def reprobe(self, app, e):
        x = ii_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ii_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'iirl', m]]


def detect(rom, platform):
    return platform == 'gb' and _II_SIG.search(bytes(rom), 0, 0x4000) is not None


def scan_tables(rom, platform):
    return ii_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ii_decode(rom, e[0])


def pack(data, kind, meta):
    return ii_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ii_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'iirl': IIFmt}
