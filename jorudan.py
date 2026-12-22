# -*- coding: utf-8 -*-
"""Плагін Rozpack. Jorudan: LZSS графіки Alien vs. Predator (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Jorudan (Alien vs. Predator)'
PLATFORMS = ('snes',)
ORDER = 76
FORMATS = {'jdlz': 'Jorudan LZSS (Alien vs. Predator)'}


# =====================================================================
#  На початку банку з ресурсами — таблиця u16-зсувів від початку банку (перший зсув = розмір таблиці).
#  Ресурс: [u16 розмір] + потік; якщо в першого байта потоку біт 7 — далі дані без стиснення.
#  Інакше байт-прапорці (старший біт першим): 0 — байт як є, 1 — два байти b0 b1:
#  копія (b0 & 0F) + 3 байтів з відстані ((b0 >> 4) << 8 | b1) + 1 (до 4 КБ назад).
#  Розпаковувач ($80:BCD3) пише в $7E:7000 і перевіряє кінець лише після кожних 8 команд.
#  Блок можна перенести у вільне місце в кінці того самого банку — Rozpack перепише таблицю банку.
# =====================================================================
_SIG = bytes.fromhex('a20070a00000b7006900708d00f1')
_MAXSIZE = 0x8F00


def jd_decode(r, p):
    """(дані, кінець) або None; лише стиснені ресурси."""
    n = len(r)
    if p + 3 > n:
        return None
    size = r[p] | r[p + 1] << 8
    if not 16 <= size <= 0x9000 or r[p + 2] & 0x80:
        return None
    q = p + 2
    out = bytearray()
    try:
        while len(out) < size:
            f = r[q]
            q += 1
            for k in range(8):
                if len(out) >= size:
                    break
                if (f << k) & 0x80:
                    b0 = r[q]
                    b1 = r[q + 1]
                    q += 2
                    L = (b0 & 15) + 3
                    d = (((b0 >> 4) << 8) | b1) + 1
                    s = len(out) - d
                    if s < 0:
                        return None
                    for i in range(L):
                        out.append(out[s + i])
                else:
                    out.append(r[q])
                    q += 1
    except IndexError:
        return None
    return bytes(out[:size]), q


def jd_encode(data):
    d = bytes(data)
    n = len(d)
    if not 16 <= n <= _MAXSIZE:
        raise ValueError('Розмір даних — від 16 до %d байт (буфер гри в пам\'яті).' % _MAXSIZE)
    heads = {}
    ml = [0] * n
    md = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                bl = 0
                cnt = 0
                for s in reversed(lst):
                    if i - s > 4096:
                        break
                    cnt += 1
                    if cnt > 4096:
                        break
                    if bl and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl = L
                        ml[i] = L
                        md[i] = i - s
                        if L == lim:
                            break
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    out = bytearray((n & 0xFF, n >> 8))
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                out.append(d[i])
                i += 1
            else:
                f |= 0x80 >> k
                x = md[i] - 1
                out += bytes((((x >> 8) << 4) | (L - 3), x & 0xFF))
                i += L
        out[fp] = f
    return bytes(out)


def _tables(r, hdr):
    """[(початок банку у файлі, [зсуви])] — банки з таблицею ресурсів."""
    res = []
    for b in range(hdr, len(r) - 2, 0x8000):
        L = r[b] | r[b + 1] << 8
        if not (2 <= L <= 0x100 and not L & 1):
            continue
        offs = [r[b + i] | r[b + i + 1] << 8 for i in range(0, L, 2)]
        if offs[0] != L or any(offs[i] >= offs[i + 1] for i in range(len(offs) - 1)) or offs[-1] >= 0x8000:
            continue
        res.append((b, offs))
    return res


def jd_scan(rom):
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    hdr = snes_copier_header(r)
    res = []
    for b, offs in _tables(r, hdr):
        for i, o in enumerate(offs):
            nx = b + offs[i + 1] if i + 1 < len(offs) else min(len(r), b + 0x8000)
            x = jd_decode(r, b + o)
            if not x:
                continue
            last = i + 1 == len(offs)
            if x[1] == nx or (last and x[1] <= nx and len(x[0]) >= 64):
                res.append([b + o, len(x[0]), x[1] - b - o, 'jdlz', {'tab': b + 2 * i, 'bank': b, 'last': last}])
    return res


class JDFmt(Fmt):
    """Alien vs. Predator: адреса ресурсу — у таблиці на початку банку; блок можна перенести лише в
    межах свого банку (у вільне місце після останнього ресурсу)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        m = self._meta(e)
        return [m['tab']] if 'tab' in m else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x8000

    def in_place(self, dlg):
        return self._tail(dlg.app.rom, dlg.entry) is None

    def in_place_why(self, dlg):
        return 'ресурс можна перенести лише в межах свого банку, а вільного місця там немає'

    def pack_for(self, rom, e, data):
        return jd_encode(data)

    def _tail(self, rom, e):
        """Початок вільного місця в кінці банку блоку (після останнього ресурсу) або None."""
        m = self._meta(e)
        b = m.get('bank')
        if b is None:
            return None
        L = rom[b] | rom[b + 1] << 8
        last = b + (rom[b + L - 2] | rom[b + L - 1] << 8)
        x = jd_decode(rom, last)
        if not x:
            return None
        t = x[1]
        end = min(len(rom), b + 0x8000)
        fill = rom[end - 1]
        if fill not in (0, 0xFF) or any(v != fill for v in rom[t:end]):
            return None
        return t

    def free_target(self, dlg):
        rom = dlg.app.rom
        e = dlg.entry
        t = self._tail(rom, e)
        if t is None:
            return None
        need = len(self.pack_for(rom, e, dlg.cur_data()))
        b = self._meta(e)['bank']
        return t if t + need <= b + 0x8000 else None

    def target_problem(self, dlg, tgt):
        rom = dlg.app.rom
        e = dlg.entry
        b = self._meta(e).get('bank')
        n = len(self.pack_for(rom, e, dlg.cur_data()))
        if tgt == e[0]:
            return None
        if b is None or not b <= tgt or tgt + n > b + 0x8000:
            return ('Ресурс можна перенести лише в межах свого банку (зсув у таблиці банку — 16 біт).', True)
        t = self._tail(rom, e)
        if t is None or tgt < t:
            return ('Тут лежать інші дані гри: переносити можна лише у вільне місце після останнього ресурсу банку.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        b = self._meta(entry).get('bank')
        if b is None:
            return 0
        k = 0
        for p in ptrs:
            struct.pack_into('<H', app.rom, p, target - b)
            k += 1
        return k

    def reprobe(self, app, e):
        x = jd_decode(app.rom, e[0])
        if not x:
            return None
        return [e[0], len(x[0]), x[1] - e[0], 'jdlz', e[4]]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = jd_decode(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1] - target, 'jdlz', dict(self._meta(entry))]]


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return jd_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = jd_decode(rom, e[0])
    if not x:
        return None
    return x[0], x[1] - e[0]


def pack(data, kind, meta):
    return jd_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = jd_decode(rom, off)
    if not x:
        return None
    return x[0], x[1] - off


BEHAVIORS = {'jdlz': JDFmt}
