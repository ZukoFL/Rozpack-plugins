# -*- coding: utf-8 -*-
"""Плагін Rozpack. Gray Matter: LZSS графіки B.O.B. (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Gray Matter (SNES): B.O.B.'
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'gmbb': 'Gray Matter LZSS (B.O.B.)'}

# =====================================================================
#  LZSS: байт прапорців (старший біт першим), 1 — посилання з двох байтів b1 b2: довжина (b2 >> 3) + 3,
#  відстань назад ((b1 | b2 << 8) & $7FF, 0 означає 2048); 0 — байт як є. Кінця в потоці немає: гра
#  передає адресу кінця блоку (розпаковувач $80:D1EA, джерело $B2/$B3/$B8, кінець $B4, ціль — WRAM).
#  Адреси: таблиці [адреса][банк][00] з паралельними таблицями кінців (слова) біля викликів і записи
#  рівнів по 8 байтів (на початку — 3-байтова адреса) з таблицею кінців. Блок можна переносити в межах
#  32-КБ банку: Rozpack перепише адресу й кінець в усіх таблицях.
# =====================================================================
_SIG = bytes.fromhex('a90885aeb1b2c82a904e48c8b1b28885ab4a4a4a18690385ac64ad')


def gm_decode(r, p, n):
    out = bytearray()
    y = p
    end = p + n
    if end > len(r):
        return None
    while y < end:
        f = r[y]
        y += 1
        for _ in range(8):
            if y >= end:
                break
            if f & 0x80:
                if y + 2 > end:
                    return None
                b1, b2 = r[y], r[y + 1]
                y += 2
                ln = (b2 >> 3) + 3
                t = (((b1 | b2 << 8) & 0x7FF) - 1 & 0x7FF) + 1
                s = len(out) - t
                if s < 0:
                    return None
                for i in range(ln):
                    out.append(out[s + i])
            else:
                out.append(r[y])
                y += 1
            f = (f << 1) & 0xFF
    return bytes(out)


def gm_encode(data):
    data = bytes(data)
    n = len(data)
    if not n:
        return b''
    # пошук збігів (вікно 2048, довжина 3..34)
    head = {}
    prev = [-1] * n
    best = [None] * n
    for x in range(n):
        if x + 3 <= n:
            k = data[x:x + 3]
            y = head.get(k, -1)
            bl, bd, c = 2, 0, 0
            top = min(34, n - x)
            while y >= 0 and x - y <= 2048 and c < 256:
                if data[y + bl] == data[x + bl] if bl < top else False:
                    l = 3
                    while l < top and data[y + l] == data[x + l]:
                        l += 1
                    if l > bl:
                        bl, bd = l, x - y
                        if l == top:
                            break
                y = prev[y]
                c += 1
            prev[x] = head.get(k, -1)
            head[k] = x
            if bl >= 3:
                best[x] = (bl, bd)
    # оптимальний розбір у бітах (літерал 9, посилання 17)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 0
    for x in range(n - 1, -1, -1):
        c = 9 + cost[x + 1]
        b = None
        if best[x]:
            L, d = best[x]
            for l in range(3, L + 1):
                v = 17 + cost[x + l]
                if v < c:
                    c, b = v, (l, d)
        cost[x], ch[x] = c, b
    out = bytearray()
    x = 0
    while x < n:
        fp = len(out)
        out.append(0)
        for i in range(8):
            if x >= n:
                break
            m = ch[x]
            if m:
                l, d = m
                w = d & 0x7FF
                out[fp] |= 0x80 >> i
                out += bytes((w & 0xFF, ((l - 3) << 3) | (w >> 8)))
                x += l
            else:
                out.append(data[x])
                x += 1
    return bytes(out)


def _off(b, a):
    return ((b & 0x7F) << 15) | (a & 0x7FFF) if a >= 0x8000 else None


def _lo(p, bank_of):
    return (bank_of & ~0x7FFF) | (p & 0x7FFF)


def gm_scan(rom):
    r = bytes(rom)
    n = len(r)
    if snes_copier_header(r) or snes_is_hirom(r) or r.find(_SIG) < 0:
        return []
    refs = {}

    def add(pp, ep):
        a = r[pp] | r[pp + 1] << 8
        o = _off(r[pp + 2], a)
        if o is None:
            return
        ln = ((r[ep] | r[ep + 1] << 8) - a) & 0xFFFF
        if not 0 < ln < 0x8000 or o + ln > n or (o & 0x7FFF) + ln > 0x8000:
            return
        d = gm_decode(r, o, ln)
        if not d or len(d) < 32:
            return
        x = refs.setdefault(o, [ln, len(d), []])
        if x[0] == ln and (pp, ep) not in x[2]:
            x[2].append((pp, ep))
    # таблиці біля викликів розпаковувача: LDA табл,Y → $B2, $B3, $B8 (по 4 байти); LDA табл_кінців,Y → $B4
    for m in _re.finditer(rb'\x22\xea\xd1\x00', r):
        c = m.start()
        w = r[max(0, c - 64):c]
        t = _re.search(rb'\xb9(..)\x85\xb2', w, _re.S)
        e = _re.search(rb'\xb9(..)\x85\xb4', w, _re.S)
        if not t or not e:
            continue
        T = _lo(int.from_bytes(t.group(1), 'little'), c)
        E = _lo(int.from_bytes(e.group(1), 'little'), c)
        if not T < E <= T + 0x400:
            continue
        for i in range((E - T) // 4):
            add(T + 4 * i, E + 2 * i)
    # записи рівнів (по 8 байтів, адреса на початку) і таблиця їхніх кінців
    ts = [_lo(int.from_bytes(m.group(1), 'little'), m.start())
          for m in _re.finditer(rb'\xb9(..)\x48\xb9..\x48\xb9..\x85\x10', r, _re.S)]
    e = _re.search(rb'\xad\x8d\x0c\x0a\xa8\xb9(..)\x85\xb4', r, _re.S)
    if ts and e:
        T = min(ts)                              # таблиць записів дві — друга є частиною першої
        E = _lo(int.from_bytes(e.group(1), 'little'), e.start())
        if T < E <= T + 0x800:
            for i in range((E - T) // 8):
                add(T + 8 * i, E + 2 * i)
    res = []
    last = -1
    for o in sorted(refs):
        ln, u, rf = refs[o]
        if o < last:
            continue
        res.append([o, u, ln, 'gmbb', {'refs': tuple(rf), 'n': u}])
        last = o + ln
    return res


class GMFmt(Fmt):
    """B.O.B.: адреса й кінець блоку — у таблицях гри; переноситься в межах банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return sorted(p for p, _e in self._m(e).get('refs', ()))

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return pack(data, 'gmbb', self._m(e))

    def update_tables(self, app, entry, blob, data_len):
        self._blen = len(blob)

    def update_table_entry(self, app, entry, target, data_len, mode2):
        ln = getattr(self, '_blen', entry[2])
        a = 0x8000 | (target & 0x7FFF)
        b = 0x80 | (target >> 15)
        e = (a + ln) & 0xFFFF
        k = 0
        for p, q in self._m(entry).get('refs', ()):
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = a >> 8
            app.rom[p + 2] = (app.rom[p + 2] & 0x80) | (b & 0x7F)
            app.rom[q] = e & 0xFF
            app.rom[q + 1] = e >> 8
            k += 1
        return ', оновлено записів у таблицях гри: %d' % k

    def reprobe(self, app, e):
        d = gm_decode(app.rom, e[0], e[2])
        return [e[0], len(d), e[2], 'gmbb', e[4]] if d else None


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return gm_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    d = gm_decode(bytes(rom), e[0], e[2])
    return (d, e[2]) if d else None


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) > n:
        raise ValueError('Даних має бути не більше %d байтів: більше не вміститься в буфер гри.' % n)
    return gm_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'gmbb': GMFmt}
