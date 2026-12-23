# -*- coding: utf-8 -*-
"""Плагін Rozpack. Pipe Dream Interactive: RLE-стиснення графіки на Game Boy Color
(Galaga: Destination Earth).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Pipe Dream Interactive (RLE на GBC)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'pdgt': 'Pipe Dream RLE: тайли', 'pdgm': 'Pipe Dream RLE: карта екрана'}


# =====================================================================
#  Розпаковувач гри: керувальний байт b, кількість c = b & $3F (0 означає 256):
#    $C0|c — зростаюча послідовність від наступного байта;  $80|c — c байтів як є;
#    $40|c — c нулів;  $00|c — наступний байт c разів;  байт 0 — кінець.
#  Якщо ціль у VRAM нижча за $9800, гра пише тайли по площинах: 8 байтів площини 0, потім 8 байтів
#  площини 1 (через байт), тож у Rozpack тайли показано у звичайному 2bpp.
#  Потік, що доходить до кінця банку, продовжується з $4000 наступного банку — тобто лінійно в ROM.
#  Адреса блока — у коді: ld a,lo / ldh (X),a / ld a,hi / ldh (X+1),a / ld a,bank / ldh (X+2),a.
# =====================================================================
_PD_SIG = _re.compile(rb'\x2a\xcb\x7c\xc4..\xb7\xca..\x47\xe6\x3f\x4f\xcb\x78', _re.S)
_PD_TRI = _re.compile(rb'(?=(?:\x3e(.)|\xaf)\xe0(.)\x3e(.)\xe0(.)\x3e(.)\xe0(.))', _re.S)
_PD_DST = _re.compile(rb'(?:\xaf|\x3e.)\xe0\x9c\x3e(.)\xe0\x9d', _re.S)


def pd_decode(r, o, tile, maxo=0x8000):
    out = bytearray()
    q = o
    try:
        while True:
            b = r[q]
            q += 1
            if b == 0:
                break
            c = (b & 0x3F) or 256
            if b & 0x80:
                if b & 0x40:
                    v = r[q]
                    q += 1
                    out += bytes((v + k) & 255 for k in range(c))
                else:
                    if q + c > len(r):
                        return None
                    out += r[q:q + c]
                    q += c
            elif b & 0x40:
                out += bytes(c)
            else:
                out += bytes((r[q],)) * c
                q += 1
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    if tile:
        if len(out) % 16:
            return None
        t = bytearray(len(out))
        for k in range(0, len(out), 16):
            t[k:k + 16:2] = out[k:k + 8]
            t[k + 1:k + 16:2] = out[k + 8:k + 16]
        out = t
    return bytes(out), q - o


def pd_encode(data, tile):
    d = bytes(data)
    if tile:
        if len(d) % 16:
            raise ValueError('Розмір тайлів має бути кратним 16 байтам.')
        s = bytearray()
        for k in range(0, len(d), 16):
            s += d[k:k + 16:2]
            s += d[k + 1:k + 16:2]
        d = bytes(s)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 1
    run = [1] * (n + 1)
    seq = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i + 1] == d[i]:
            run[i] = run[i + 1] + 1
        if d[i + 1] == (d[i] + 1) & 255:
            seq[i] = seq[i + 1] + 1
    for i in range(n - 1, -1, -1):
        best, h = INF, None
        z = 1 if d[i] == 0 else 2
        for L in range(1, min(63, run[i]) + 1):
            c = z + cost[i + L]
            if c < best:
                best, h = c, ('z' if z == 1 else 'r', L)
        for L in range(2, min(63, seq[i]) + 1):
            c = 2 + cost[i + L]
            if c < best:
                best, h = c, ('s', L)
        for L in range(1, min(63, n - i) + 1):
            c = 1 + L + cost[i + L]
            if c < best:
                best, h = c, ('l', L)
        cost[i], how[i] = best, h
    out = bytearray()
    i = 0
    while i < n:
        k, L = how[i]
        if k == 'z':
            out.append(0x40 | L)
        elif k == 'r':
            out += bytes((L, d[i]))
        elif k == 's':
            out += bytes((0xC0 | L, d[i]))
        else:
            out.append(0x80 | L)
            out += d[i:i + L]
        i += L
    out.append(0)
    return bytes(out)


def _pd_slots(r, dec):
    """Регістри X, з яких підпрограми гри беруть адресу для розпаковувача: {X: (адреса читання, тайли?)}."""
    lo, hi = dec & 0xFF, dec >> 8
    pat = _re.compile(rb'\xf0(.)\xe0\x99\xf0(.)\xe0\x9a\xf0(.)\xe0\x9b(?:\xaf|\x3e.)\xe0\x9c\x3e(.)\xe0\x9d[\xcd\xc3]'
                      + _re.escape(bytes((lo, hi))), _re.S)
    res = {}
    for m in pat.finditer(r, 0, 0x8000):
        x = m[1][0]
        if m[2][0] == x + 1 and m[3][0] == x + 2:
            res.setdefault(x, []).append((m.start(), m[4][0] < 0x98))
    return res


def pd_scan(rom):
    r = bytes(rom)
    m = _PD_SIG.search(r, 0, 0x4000)
    if not m:
        return []
    # початок розпаковувача: ldh a,($9b) … перед сигнатурою
    st = r.rfind(b'\xf0\x9b\xe0', max(0, m.start() - 0x40), m.start())
    if st < 0:
        return []
    slots = _pd_slots(r, st)
    C = {}
    for t in _PD_TRI.finditer(r, 0, 0x8000):
        x = t[2][0]
        if t[4][0] != x + 1 or t[6][0] != x + 2:
            continue
        p = t.start()
        end = p + (12 if t[1] is not None else 11)
        addr = t[3][0] << 8 | (t[1][0] if t[1] is not None else 0)
        bk = t[5][0]
        if not 0x4000 <= addr < 0x8000 or not bk or bk * 0x4000 >= len(r):
            continue
        o = bk * 0x4000 + addr - 0x4000
        tile = None
        if x == 0x99:
            d = _PD_DST.match(r, end)
            if d:
                tile = d[1][0] < 0x98
            elif r.find(bytes((0xCD, st & 0xFF, st >> 8)), end, end + 24) < 0:
                continue
        elif x in slots:
            # перший виклик/перехід після трійки має вести до підпрограми, що передає X розпаковувачу
            q = end
            tgt = None
            while q < min(len(r), end + 80):
                if r[q] in (0xCD, 0xC3) and q + 2 < len(r):
                    tgt = r[q + 1] | r[q + 2] << 8
                    break
                q += 1
            ok = [md for la, md in slots[x] if tgt is not None and 0 <= la - tgt < 0x100]
            if not ok:
                continue
            tile = ok[0]
        else:
            continue
        e = C.setdefault(o, {'tile': None, 'refs': []})
        e['refs'].append(p)
        if tile is not None:
            e['tile'] = tile
    res = []
    for o in sorted(C):
        v = C[o]
        t = v['tile']
        if t is None:
            a = pd_decode(r, o, False)
            if not a:
                continue
            t = len(a[0]) % 16 == 0 and len(a[0]) != 1024
        x = pd_decode(r, o, t)
        # блок із відомою ціллю беремо й тоді, коли він короткий і стиснення не виграє
        if x and (len(x[0]) >= 16 if v['tile'] is not None else len(x[0]) >= 32 and x[1] < len(x[0])):
            res.append([o, len(x[0]), x[1], 'pdgt' if t else 'pdgm', {'refs': tuple(v['refs'])}])
    out = []
    last = 0
    for e in res:
        if e[0] >= last:
            out.append(e)
            last = e[0] + e[2]
    return out


class PDFmt(Fmt):
    """Блок, усі посилання на який — трійки ld a,lo/hi/bank, можна перенести в банки 1 і далі."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return list(m.get('refs', ()))

    def _movable(self, app, e):
        rs = self._refs(e)
        return bool(rs) and all(app.rom[p] == 0x3E for p in rs)

    def pointers(self, app, e):
        return self._refs(e) if self._movable(app, e) else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._movable(dlg.app, dlg.entry)

    def in_place_why(self, dlg):
        return 'молодший байт адреси гра ставить командою xor a, тож іншу адресу туди не записати'

    def bank_size(self, dlg):
        return 0x4000

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._movable(app, e):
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
        if t is not None or not self._movable(dlg.app, dlg.entry):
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
        if not self._movable(dlg.app, e):
            return 'Цей блок можна замінити лише на тому ж місці: ' + self.in_place_why(dlg) + '.'
        if tgt < 0x4000:
            return 'Блок має лежати в банку 1 і далі.'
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
                    + ('Вставте блок у вільне місце.' if self._movable(dlg.app, dlg.entry) else 'Перенести його не можна.'))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p + 1] = a & 0xFF
            app.rom[p + 5] = a >> 8
            app.rom[p + 9] = target >> 14
        return len(ptrs)

    def reprobe(self, app, e):
        x = pd_decode(app.rom, e[0], e[3] == 'pdgt')
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = pd_decode(app.rom, target, entry[3] == 'pdgt')
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], entry[3], m]]


def detect(rom, platform):
    return platform == 'gb' and _PD_SIG.search(bytes(rom), 0, 0x4000) is not None


def scan_tables(rom, platform):
    return pd_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return pd_decode(rom, e[0], e[3] == 'pdgt')


def pack(data, kind, meta):
    return pd_encode(data, kind == 'pdgt')


def probe_block(rom, off, kind, max_size, strict):
    x = pd_decode(rom, off, kind == 'pdgt')
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'pdgt': PDFmt, 'pdgm': PDFmt}
