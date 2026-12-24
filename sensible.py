# -*- coding: utf-8 -*-
"""Плагін Rozpack. Sensible Software: Cannon Fodder (SNES) — стиснені набори тайлів місцевості.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Sensible Software (Cannon Fodder, SNES)'
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'cfzt': 'Sensible LZ, тайли місцевості (Cannon Fodder)'}

# =====================================================================
#  Cannon Fodder (SNES, LoROM). Розпаковувач $8190CD. Потік бітів: 16-бітні слова (старший байт першим),
#  біти від старшого. [16 біт: 0][16 біт: розмір], далі команди:
#    0 + 8 біт — байт як є;
#    1 + L біт (довжина-1) + O біт (відстань-1) — копія з уже розпакованого.
#  O росте з 1 до 14 у міру розпаковування (не більше ніж на 1 біт за команду), L (4…14) підлаштовується
#  під довжини копій. Набори тайлів місцевості (6 шт., таблиця з 3-байтових адрес) зберігаються пікселями
#  по 4 біти (лівий — старший нібл, 32 байти на тайл); гра перетворює їх у тайли SNES уже в пам'яті.
#  Тут блок показано одразу як тайли SNES 4bpp. Потік має починатися з парної адреси.
# =====================================================================
_CF_DEC = bytes.fromhex('088be230a53e48abc230a4396439640064 1aa90400850ea90100850c'.replace(' ', ''))
_CF_TAB = _re.compile(rb'\xbf(..)\x81\x85\x39\xbf..\x81\x85\x3a\xbf..\x81\x85\x3b\xe2\x20\xa9\x7f\x85\x3e'
                      rb'\xc2\x20\xa9\x80\x0c\x85\x3c\x22\xcd\x90\x81', _re.S)


def cf_decode(r, p, maxout=0x10000):
    n = len(r)
    st = [p, 0, 0]

    def bits(k):
        v = 0
        for _ in range(k):
            if not st[2]:
                q = st[0]
                if q + 2 > n:
                    raise IndexError
                st[1] = r[q] << 8 | r[q + 1]
                st[0] = q + 2
                st[2] = 16
            st[2] -= 1
            v = v << 1 | (st[1] >> st[2] & 1)
        return v
    try:
        bits(16)
        size = bits(16)
        if not size or size > maxout:
            return None
        out = bytearray()
        L, O, m10, m12 = 4, 1, 1, 0xC
        left = size
        while True:
            k = len(out)
            if O != 14 and k and (k >> 1) & m10:
                m10 <<= 1
                O += 1
            if not bits(1):
                out.append(bits(8))
                left -= 1
                if not left:
                    break
                continue
            ln = bits(L)
            off = bits(O) + 1
            if off > k or ln + 1 > left:
                return None
            s = k - off
            for i in range(ln + 1):
                out.append(out[s + i])
            left -= ln + 1
            if not left:
                break
            t = ln & m12
            if not t:
                if L != 4:
                    L -= 1
                    m12 >>= 1
            elif t == m12 and L != 14:
                L += 1
                m12 <<= 1
        return bytes(out), st[0] - p
    except IndexError:
        return None


def cf_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    words = bytearray()
    acc = [0, 0]                       # біти, кількість

    def put(v, k):
        a, c = acc
        a = a << k | (v & ((1 << k) - 1))
        c += k
        while c >= 16:
            c -= 16
            w = a >> c
            words.append(w >> 8 & 0xFF)
            words.append(w & 0xFF)
            a &= (1 << c) - 1
        acc[0], acc[1] = a, c
    put(0, 16)
    put(n, 16)
    head = {}
    prev = [-1] * n                    # попереднє входження тих самих 3 байтів
    for i in range(n - 2):
        key = d[i:i + 3]
        prev[i] = head.get(key, -1)
        head[key] = i
    L, O, m10, m12 = 4, 1, 1, 0xC
    i = 0
    chain_head = {}
    while i < n:
        if O != 14 and i and (i >> 1) & m10:
            m10 <<= 1
            O += 1
        maxd = 1 << O
        maxl = min(1 << L, n - i)
        best_l, best_d = 0, 0
        if maxl >= 2 and i + 2 < n:
            j = chain_head.get(d[i:i + 3], -1)
            tries = 512
            while j >= 0 and i - j <= maxd and tries:
                tries -= 1
                if d[j + best_l] == d[i + best_l] if best_l < maxl else False:
                    l = 0
                    while l < maxl and d[j + l] == d[i + l]:
                        l += 1
                    if l > best_l:
                        best_l, best_d = l, i - j
                        if l == maxl:
                            break
                j = prev[j]
        if best_l < 2 and i:
            # короткі копії (1–2 байти) з найближчої позиції
            for l in (2, 1):
                if l > maxl:
                    continue
                for dd in range(1, min(maxd, i, 256) + 1):
                    if d[i - dd:i - dd + l] == d[i:i + l]:
                        if 1 + L + O < 9 * l:
                            best_l, best_d = l, dd
                        break
                if best_l:
                    break
        if best_l and 1 + L + O < 9 * best_l:
            put(1, 1)
            put(best_l - 1, L)
            put(best_d - 1, O)
            for q in range(i, i + best_l):
                if q + 2 < n:
                    chain_head[d[q:q + 3]] = q
            i += best_l
            if i >= n:
                break
            t = (best_l - 1) & m12
            if not t:
                if L != 4:
                    L -= 1
                    m12 >>= 1
            elif t == m12 and L != 14:
                L += 1
                m12 <<= 1
        else:
            put(0, 1)
            put(d[i], 8)
            if i + 2 < n:
                chain_head[d[i:i + 3]] = i
            i += 1
    if acc[1]:
        put(0, 16 - acc[1])
    return bytes(words)


def _c2p(d):
    """Пікселі по 4 біти (лівий — старший нібл) -> тайли SNES 4bpp."""
    out = bytearray(len(d) & ~31)
    for t in range(0, len(out), 32):
        for y in range(8):
            row = d[t + 4 * y:t + 4 * y + 4]
            p = [0, 0, 0, 0]
            for x in range(8):
                v = row[x >> 1] >> (0 if x & 1 else 4) & 15
                for k in range(4):
                    if v >> k & 1:
                        p[k] |= 0x80 >> x
            out[t + 2 * y] = p[0]
            out[t + 2 * y + 1] = p[1]
            out[t + 16 + 2 * y] = p[2]
            out[t + 17 + 2 * y] = p[3]
    return bytes(out)


def _p2c(d):
    out = bytearray(len(d) & ~31)
    for t in range(0, len(out), 32):
        for y in range(8):
            p = (d[t + 2 * y], d[t + 2 * y + 1], d[t + 16 + 2 * y], d[t + 17 + 2 * y])
            for x in range(0, 8, 2):
                a = b = 0
                for k in range(4):
                    a |= (p[k] >> (7 - x) & 1) << k
                    b |= (p[k] >> (6 - x) & 1) << k
                out[t + 4 * y + (x >> 1)] = a << 4 | b
    return bytes(out)


def _lo2off(lo, hi, bk):
    if hi < 0x80 or (bk & 0x7F) >= 0x7E:
        return -1
    return (bk & 0x7F) << 15 | (hi & 0x7F) << 8 | lo


def cf_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_CF_DEC, 0, min(len(b), 0x20000)) < 0:
        return []
    res = []
    for m in _CF_TAB.finditer(b, 0, min(len(b), 0x20000)):
        a = m.group(1)[0] | m.group(1)[1] << 8
        if a < 0x8000:
            continue
        t = 0x8000 + (a & 0x7FFF)             # таблиця в банку $81
        for i in range(64):
            q = t + 3 * i
            if q + 3 > len(b):
                break
            o = _lo2off(b[q], b[q + 1], b[q + 2])
            if o < 0 or o >= len(b) or o & 1:
                break
            x = cf_decode(b, o)
            if not x or len(x[0]) % 32:
                break
            res.append([hdr + o, len(x[0]), x[1], 'cfzt', {'n': len(x[0]), 'slots': (hdr + q,)}])
    res.sort()
    out = []
    for e in res:
        if out and out[-1][0] == e[0]:
            out[-1][4]['slots'] = tuple(sorted(set(out[-1][4]['slots'] + e[4]['slots'])))
            continue
        if out and out[-1][0] + out[-1][2] > e[0]:
            continue
        out.append(e)
    return out


class SensibleCFFmt(Fmt):
    """Cannon Fodder: адреса блоку — у таблиці гри, тож блок можна переносити (на парну адресу)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        if (tgt - snes_copier_header(dlg.app.rom)) & 1:
            return ('Гра читає потік словами по 2 байти: адреса має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x3F0000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        n = 0
        for p in ptrs:
            app.rom[p] = o & 0xFF
            app.rom[p + 1] = 0x80 | (o >> 8 & 0x7F)
            app.rom[p + 2] = (o >> 15 & 0x7F) | (app.rom[p + 2] & 0x80)
            n += 1
        return n

    def reprobe(self, app, e):
        x = cf_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'cfzt', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = cf_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['slots'] = tuple(ptrs) if ptrs else (m.get('slots', ()) if target == entry[0] else ())
        return [[target, len(x[0]), x[1], 'cfzt', m]]


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_CF_DEC, 0, min(len(rom), 0x20200)) >= 0


def scan_tables(rom, platform):
    return cf_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = cf_decode(rom, e[0])
    return (_c2p(x[0]), x[1]) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів (стільки тайлів чекає гра).' % n)
    if len(data) % 32:
        raise ValueError('Розмір має бути кратний 32 байтам (розмір тайла).')
    return cf_encode(_p2c(bytes(data)))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'cfzt': SensibleCFFmt}
