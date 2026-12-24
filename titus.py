# -*- coding: utf-8 -*-
"""Плагін Rozpack. Titus: стиснення DIET у Prince of Persia 2 (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Titus (Prince of Persia 2)'
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'tdie': 'DIET (Titus, Prince of Persia 2)'}

# =====================================================================
#  Блоки у форматі DIET (DOS-пакувальник): заголовок 17 байтів — підпис B4 4C CD 21 9D 89 64 6C 7A,
#  байт, [стиснутий розмір u16], [контрольна сума u16], байт, [розпакований розмір u16]; далі потік.
#  Біти — 16-бітні слова (молодший біт першим), нове слово читається одразу після 16-го біта; байти
#  й слова йдуть упереміш у порядку читання. 1 — байт як є; 0 — копія з відстані до 8 КБ: байт
#  молодшої частини відстані, старша частина й довжина (2–272) — коротким кодом. Кінець — 0 0 [$FF] 0.
#  Розпаковувач $B1CC48 (SNES) не перевіряє контрольну суму. Адреси — LDA #банк·адреса / STA $11 /
#  LDA #адреса / STA $10 у коді (такі блоки можна переносити); решту — лише на місці.
# =====================================================================
_TD_MAGIC = bytes.fromhex('b44ccd219d89646c7a')


def td_decode(r, p, maxout=0x20000):
    try:
        if r[p:p + 9] != _TD_MAGIC:
            return None
        st = [p + 0x13, r[p + 0x11] | r[p + 0x12] << 8, 16]

        def bit():
            b = st[1] & 1
            st[1] >>= 1
            st[2] -= 1
            if not st[2]:
                y = st[0]
                st[1] = r[y] | r[y + 1] << 8
                st[0] = y + 2
                st[2] = 16
            return b

        def byte():
            v = r[st[0]]
            st[0] += 1
            return v
        out = bytearray()
        while True:
            if bit():
                out.append(byte())
            else:
                b = bit()
                lo = byte()
                hi = 0xFF
                if b:
                    hi = ((hi << 1) | bit()) & 0xFF
                    if not bit():
                        k = 2
                        for _ in range(3):
                            if bit():
                                break
                            hi = ((hi << 1) | bit()) & 0xFF
                            k <<= 1
                        hi = (hi - k) & 0xFF
                    L = 2
                    for _ in range(4):
                        L += 1
                        if bit():
                            break
                    else:
                        if bit():
                            L = 7 + bit()
                        elif bit():
                            L = byte() + 0x11
                        else:
                            v = 0
                            for _ in range(3):
                                v = (v << 1) | bit()
                            L = v + 9
                else:
                    if bit():
                        for _ in range(3):
                            hi = ((hi << 1) | bit()) & 0xFF
                        hi = (hi - 1) & 0xFF
                    elif lo == 0xFF:
                        break
                    L = 2
                s = len(out) + (lo | hi << 8) - 0x10000
                if s < 0:
                    return None
                for i in range(L):
                    out.append(out[s + i])
            if len(out) > maxout:
                return None
        return bytes(out), st[0] - p
    except IndexError:
        return None


def _td_hibits(hi):
    """Біти старшої частини відстані для довгої копії (після байта молодшої)."""
    if hi >= 0xFE:
        return [hi & 1, 1]
    if hi >= 0xFC:
        v = hi + 2
        return [v & 1, 0, 1]
    if hi >= 0xF8:
        v = hi + 4                      # ((0xFE|b1)<<1 | b2) & 0xFF
        return [(v >> 1) & 1, 0, 0, v & 1, 1]
    if hi >= 0xF0:
        v = hi + 8
        return [(v >> 2) & 1, 0, 0, (v >> 1) & 1, 0, v & 1, 1]
    v = hi + 16
    return [(v >> 3) & 1, 0, 0, (v >> 2) & 1, 0, (v >> 1) & 1, 0, v & 1]


def _td_lenbits(L):
    if L <= 6:
        return [0] * (L - 3) + [1], None
    if L <= 8:
        return [0, 0, 0, 0, 1, L - 7], None
    if L <= 16:
        v = L - 9
        return [0, 0, 0, 0, 0, 0, (v >> 2) & 1, (v >> 1) & 1, v & 1], None
    return [0, 0, 0, 0, 0, 1], L - 0x11


def _td_cost(L, d):
    """Біти копії довжини L з відстані d (1…8192) або None."""
    lo_hi = 0x10000 - d
    hi = lo_hi >> 8
    if L == 2:
        if d == 1:
            return None                 # $FF з короткою відстанню — це кінець потоку
        if d <= 255:
            return 2 + 8 + 1
        if hi >= 0xF7:
            return 2 + 8 + 4
        return None
    if hi < 0xE0:
        return None
    hb = len(_td_hibits(hi))
    lb, extra = _td_lenbits(L)
    return 2 + 8 + hb + len(lb) + (8 if extra is not None else 0)


def td_encode(data, head=None):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    W = 8192
    MAXL = 272
    h3 = {}
    prev = [-1] * n
    cands = [None] * n
    last2 = {}
    for i in range(n):
        res = []
        maxl = min(MAXL, n - i)
        if maxl >= 2:
            j = last2.get(d[i:i + 2], -1)
            if j >= 0 and i - j <= 2304:
                l = 2
                while l < maxl and d[j + l] == d[i + l]:
                    l += 1
                res.append((l, i - j))
            if maxl >= 3:
                j = h3.get(d[i:i + 3], -1)
                bl = res[0][0] if res else 0
                tries = 1024
                while j >= 0 and i - j <= W and tries:
                    tries -= 1
                    if bl < maxl and d[j + bl] == d[i + bl]:
                        l = 0
                        while l < maxl and d[j + l] == d[i + l]:
                            l += 1
                        if l > bl:
                            bl = l
                            res.append((l, i - j))
                            if l == maxl:
                                break
                    j = prev[j]
        cands[i] = res
        if i + 2 < n:
            k = d[i:i + 3]
            prev[i] = h3.get(k, -1)
            h3[k] = i
        if i + 1 < n:
            last2[d[i:i + 2]] = i
    INF = 1 << 60
    cost = [INF] * (n + 1)
    cost[n] = 0
    ch = [None] * (n + 1)
    for i in range(n - 1, -1, -1):
        best = cost[i + 1] + 9
        c = None
        lo = 2
        for l, dist in cands[i]:
            for L in range(lo, l + 1):
                cc = _td_cost(L, dist)
                if cc is None:
                    continue
                v = cc + cost[i + L]
                if v < best:
                    best = v
                    c = (L, dist)
            lo = l + 1
        cost[i] = best
        ch[i] = c
    # події в порядку читання розпаковувачем
    ev = []
    i = 0
    while i < n:
        c = ch[i]
        if not c:
            ev.append(('b', 1))
            ev.append(('B', d[i]))
            i += 1
            continue
        L, dist = c
        v = 0x10000 - dist
        lo, hi = v & 0xFF, v >> 8
        ev.append(('b', 0))
        if L == 2:
            ev.append(('b', 0))
            ev.append(('B', lo))
            if hi == 0xFF:
                ev.append(('b', 0))
            else:
                h = hi + 1                      # ((0xFF<<3)|bbb) & 0xFF = 0xF8|bbb
                ev.append(('b', 1))
                for k in (2, 1, 0):
                    ev.append(('b', (h >> k) & 1))
        else:
            ev.append(('b', 1))
            ev.append(('B', lo))
            for b in _td_hibits(hi):
                ev.append(('b', b))
            lb, extra = _td_lenbits(L)
            for b in lb:
                ev.append(('b', b))
            if extra is not None:
                ev.append(('B', extra))
        i += L
    ev += [('b', 0), ('b', 0), ('B', 0xFF), ('b', 0)]
    out = bytearray(2)
    slot = 0
    nb = 0
    for k, v in ev:
        if k == 'B':
            out.append(v)
            continue
        if v:
            out[slot + (nb >> 3)] |= 1 << (nb & 7)
        nb += 1
        if nb == 16:
            slot = len(out)
            out += b'\0\0'
            nb = 0
    hd = bytearray(head[:17]) if head and len(head) >= 17 else bytearray(_TD_MAGIC + bytes(8))
    hd[0:9] = _TD_MAGIC
    hd[10] = len(out) & 0xFF
    hd[11] = len(out) >> 8
    hd[15] = n & 0xFF
    hd[16] = n >> 8
    return bytes(hd) + bytes(out)


def td_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    imm = {}
    for m in _re.finditer(rb'\xa9(.)(.)\x85\x11\xa9(.)(.)\x85\x10', b, _re.S):
        if m.group(1) != m.group(4):
            continue
        a = m.group(3)[0] | m.group(4)[0] << 8
        bk = m.group(2)[0]
        if a < 0x8000 or (bk & 0x7F) >= 0x7E:
            continue
        o = (bk & 0x7F) << 15 | (a & 0x7FFF)
        imm.setdefault(o, []).append(hdr + m.start())
    res = []
    for m in _re.finditer(_re.escape(_TD_MAGIC), b):
        o = m.start()
        cl = (b[o + 10] | b[o + 11] << 8) + 0x11
        x = td_decode(b, o)
        if not x or x[1] not in (cl, cl - 2) or (o >> 15) != ((o + cl - 1) >> 15):
            continue
        if res and res[-1][0] + res[-1][2] > hdr + o:
            continue
        res.append([hdr + o, len(x[0]), cl, 'tdie', {'n': len(x[0]), 'imm': tuple(imm.get(o, ()))}])
    return res


class TitusFmt(Fmt):
    """Блок з адресою в коді можна переносити в межах 32-КБ банку LoROM."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._m(e).get('imm', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x8000

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Адреса блоку записана не в коді: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x3F8000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x8000 | (o & 0x7FFF)
        bk = o >> 15
        k = 0
        for q in self._m(entry).get('imm', ()):
            if q in ptrs:
                app.rom[q + 1] = a >> 8
                app.rom[q + 2] = (app.rom[q + 2] & 0x80) | bk
                app.rom[q + 6] = a & 0xFF
                app.rom[q + 7] = a >> 8
                k += 1
        return k

    def blob(self, dlg, d, comp):
        e = dlg.entry
        return td_encode(d, bytes(dlg.app.rom[e[0]:e[0] + 17]))

    def pack_for(self, rom, e, data):
        return td_encode(data, bytes(rom[e[0]:e[0] + 17]))

    def reprobe(self, app, e):
        x = td_decode(app.rom, e[0])
        if not x:
            return None
        cl = (app.rom[e[0] + 10] | app.rom[e[0] + 11] << 8) + 0x11
        return [e[0], len(x[0]), cl, 'tdie', e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = td_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._m(entry))
        if target != entry[0]:
            m['imm'] = tuple(q for q in m.get('imm', ()) if q in ptrs)
        cl = (app.rom[target + 10] | app.rom[target + 11] << 8) + 0x11
        return [[target, len(x[0]), cl, 'tdie', m]]


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_TD_MAGIC) >= 0 and not snes_is_hirom(bytes(rom))


def scan_tables(rom, platform):
    return td_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = td_decode(rom, e[0])
    return (x[0], e[2]) if x else None


def pack(data, kind, meta):
    nn = (meta or {}).get('n')
    if nn is not None and len(data) != nn:
        raise ValueError('Розмір має бути рівно %d байтів (стільки чекає гра).' % nn)
    return td_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = td_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'tdie': TitusFmt}
