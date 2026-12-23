# -*- coding: utf-8 -*-
"""Плагін Rozpack. Бітовий LZ на Game Boy: Twilight (Alfred Chicken), Ocean (Jurassic Park).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Twilight / Ocean (бітовий LZ на GB: Alfred Chicken, Jurassic Park)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'tclz': 'Twilight LZ (GB)'}


# =====================================================================
#  Біти — від старшого; у першому байті старший біт пропускається (7 бітів), далі по 8.
#  Перший байт виводу — 8 бітів як є, далі: 0 + 8 бітів — байт; 1 0 — копія 2 байтів;
#  1 1 nnn — копія n+2 байтів (n = 1–7); 1 1 000 mmmmmmmm — копія m+9 байтів (m = 0 — кінець).
#  Після довжини копії — 2 + 8 бітів X, відстань назад X+1 (1–1024).
#  Адреси: у коді (ld a,банк / ld hl / ld de / call; або ld b,банк / ld hl / ld de / call) —
#  такі блоки можна переносити; у таблиці світів (банк + адреса ресурсу: [слово][потік карти]…
#  [$78 байтів][потік тайлів]) — лише на місці.
# =====================================================================
_TW_SIG = bytes.fromhex('2a37174fcd')       # ld a,(hl+) / scf / rla / ld c,a / call getbyte


def tw_decode(r, o, maxo=0x8000):
    try:
        v = r[o]
        st = [((v << 1) | 1) & 0xFF, o + 1]

        def bit():
            c = st[0]
            b = c >> 7
            c = (c << 1) & 0xFF
            if c == 0:
                v = r[st[1]]
                st[1] += 1
                b = v >> 7
                c = ((v << 1) | 1) & 0xFF
            st[0] = c
            return b

        def bits(n):
            a = 0
            for _ in range(n):
                a = a << 1 | bit()
            return a
        out = bytearray((bits(8),))
        while True:
            if not bit():
                out.append(bits(8))
            else:
                if not bit():
                    L = 2
                else:
                    n = bits(3)
                    if n:
                        L = n + 2
                    else:
                        m = bits(8)
                        if m == 0:
                            break
                        L = m + 9
                d = bits(10) + 1
                s = len(out) - d
                if s < 0:
                    return None
                for j in range(L):
                    out.append(out[s + j])
            if len(out) > maxo:
                return None
        return bytes(out), st[1] - o
    except IndexError:
        return None


def tw_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    heads = {}
    cands = [()] * n
    for i in range(1, n):
        key = d[i - 1:i + 1]
        heads.setdefault(key, []).append(i - 1)
        k2 = d[i:i + 2]
        lst = heads.get(k2) if len(k2) == 2 else None
        if lst:
            best = []
            kmax = 1
            lim = min(264, n - i)
            for j in reversed(lst):
                if j >= i:
                    continue
                if i - j > 1024:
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
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 13
    for i in range(n - 1, 0, -1):
        best, h = 9 + cost[i + 1], None
        lo = 2
        for k, dist in cands[i]:
            for L in range(lo, k + 1):
                c = (12 if L == 2 else 15 if L <= 9 else 23) + cost[i + L]
                if c < best:
                    best, h = c, (L, dist)
            lo = k + 1
        cost[i], how[i] = best, h
    bitsl = [0]                      # старший біт першого байта гра пропускає
    def put(v, k):
        for s in range(k - 1, -1, -1):
            bitsl.append(v >> s & 1)
    put(d[0], 8)
    i = 1
    while i < n:
        h = how[i]
        if h is None:
            put(0, 1)
            put(d[i], 8)
            i += 1
            continue
        L, dist = h
        put(1, 1)
        if L == 2:
            put(0, 1)
        elif L <= 9:
            put(1, 1)
            put(L - 2, 3)
        else:
            put(1, 1)
            put(0, 3)
            put(L - 9, 8)
        put(dist - 1, 10)
        i += L
    put(0b11000, 5)
    put(0, 8)
    while len(bitsl) % 8:
        bitsl.append(0)
    out = bytearray()
    for k in range(0, len(bitsl), 8):
        v = 0
        for b in bitsl[k:k + 8]:
            v = v << 1 | b
        out.append(v)
    return bytes(out)


def _off(r, a, bk):
    if a < 0x4000:
        return a
    if a < 0x8000 and 0 < bk < len(r) // 0x4000:
        return bk * 0x4000 + a - 0x4000
    return None


def tw_scan(rom):
    r = bytes(rom)
    C = {}
    decs = []
    for m in _re.finditer(rb'\x2a\x37\x17\x4f\xcd(..)', r[:0x4000], _re.S):
        decs.append(m.start())
    if not decs:
        return []

    def add(o, kind, p, fixed):
        if o is None:
            return False
        x = tw_decode(r, o)
        if not x or len(x[0]) < 32:
            return False
        e = C.setdefault(o, {'refs': [], 'fixed': False})
        e['refs'].append((kind, p))
        e['fixed'] |= fixed
        return True
    calls = set()
    for dp in decs:
        calls.add(bytes((0xCD, dp & 0xFF, dp >> 8)))
        # обгортка: ld a,(ff91)/push af/ld a,b/ldh (ff91)/ld (2000),a/call
        w = r.rfind(b'\xf0\x91\xf5\x78\xe0\x91\xea\x00\x20' + bytes((0xCD, dp & 0xFF, dp >> 8)), 0, 0x4000)
        if w >= 0:
            calls.add(bytes((0xCD, w & 0xFF, w >> 8)))
        # обгортка: call <банк з A> / call розпаковувач (Jurassic Park)
        for w in _re.finditer(rb'\xcd..\xcd' + _re.escape(bytes((dp & 0xFF, dp >> 8))), r[:0x4000], _re.S):
            wa = w.start()
            for m in _re.finditer(rb'\x21(..)\x11..(?:(?!\x21).){0,6}?\x3e(.)[\xcd\xc3]' + _re.escape(bytes((wa & 0xFF, wa >> 8))),
                                  r, _re.S):
                add(_off(r, int.from_bytes(m[1], 'little'), m[2][0]), 'c%d' % (m.start(2) - m.start()), m.start(), False)
            # ld hl,адреса / ld a,банк / call (ціль DE задано раніше)
            for m in _re.finditer(rb'\x21(..)\x3e(.)[\xcd\xc3]' + _re.escape(bytes((wa & 0xFF, wa >> 8))), r, _re.S):
                add(_off(r, int.from_bytes(m[1], 'little'), m[2][0]), 'c3', m.start(), False)
            # таблиці рівнів (Jurassic Park): банки — байти таблиці BT[рівень] → HRAM X; адреси — слова WT[рівень]
            hram = {}
            for m in _re.finditer(rb'\x21(..)\x09\x3e(.)\xcd..\x7e\xe0(.)', r[:0x4000], _re.S):
                tb = m[2][0]
                hram[m[3][0]] = (int.from_bytes(m[1], 'little'), tb)
                q = m.end()
                for m2 in _re.finditer(rb'\x21(..)\x09\x7e\xe0(.)', r[q:q + 0x40], _re.S):
                    hram.setdefault(m2[2][0], (int.from_bytes(m2[1], 'little'), tb))
            for m in _re.finditer(rb'\x21(..)\xcd..\x11..\xf0(.)\xcd' + _re.escape(bytes((wa & 0xFF, wa >> 8))), r, _re.S):
                x = hram.get(m[2][0])
                if not x:
                    continue
                bt, tb = x
                wt = int.from_bytes(m[1], 'little')
                if not (0x4000 <= wt < 0x8000 and 0x4000 <= bt < 0x8000) or not 0 < tb < len(r) // 0x4000:
                    continue
                cnt = (bt - wt) // 2 if 0 < bt - wt <= 0x80 else 32
                for i in range(cnt):
                    pw = tb * 0x4000 + wt - 0x4000 + 2 * i
                    pb = tb * 0x4000 + bt - 0x4000 + i
                    w = r[pw] | r[pw + 1] << 8
                    if w:
                        add(_off(r, w, r[pb]), 'tab', pw, True)
    for c in calls:
        for m in _re.finditer(rb'\x21(..)\x11..' + _re.escape(c), r, _re.S):
            p = m.start()
            a = int.from_bytes(m[1], 'little')
            mb = _re.search(rb'\x3e(.)\xe0\x91\xea\x00\x20$', r[max(0, p - 7):p], _re.S)
            if mb:
                add(_off(r, a, mb[1][0]), 'a', p - 7, False)
                continue
            mb = _re.search(rb'\x06(.)$', r[max(0, p - 2):p], _re.S)
            if mb:
                add(_off(r, a, mb[1][0]), 'b', p - 2, False)
                continue
            if a < 0x4000:
                add(a, 'z', p, True)
    # таблиця світів: ld bc,таблиця / add hl,bc / ld a,(hl+) / ldh (ff91),a / … ресурс: [слово X][потік]; X+$78 — потік
    for m in _re.finditer(rb'\x01(..)\x09\x2a\xe0\x91\xea\x00\x20\x2a\x66\x6f', r[:0x4000], _re.S):
        t = int.from_bytes(m[1], 'little')
        while t + 3 <= 0x4000:
            bk, a = r[t], r[t + 1] | r[t + 2] << 8
            R = _off(r, a, bk)
            if R is None or a < 0x4000 or R + 2 > len(r):
                break
            X = _off(r, r[R] | r[R + 1] << 8, bk)
            if not add(R + 2, 'tab', t, True) or X is None or not add(X + 0x78, 'tab', R, True):
                break
            t += 3
    res = []
    for o in sorted(C):
        x = tw_decode(r, o)
        v = C[o]
        meta = {'refs': tuple(sorted(set(v['refs'])))}
        a = (o & 0x3FFF) | (0x4000 if o >= 0x4000 else 0)
        if v['fixed'] or o < 0x4000:
            meta['fixed'] = True
        res.append([o, len(x[0]), x[1], 'tclz', meta])
    out = []
    last = 0
    for e in res:
        if e[0] >= last:
            out.append(e)
            last = e[0] + e[2]
    return out


_TW_POS = {'a': (8, 9, 1), 'b': (3, 4, 1)}


class TWFmt(Fmt):
    """Блок з адресою лише в коді можна перенести в будь-який банк; блоки з таблиці світів — лише на місці."""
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
        return 'на блок указує таблиця світів або адреса без номера банку'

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
        return 0x80000, '512 КБ (MBC1: гра перемикає лише 32 банки)'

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
        if bk in (0x20, 0x40, 0x60):
            return 'MBC1 не вмикає банки $20, $40 і $60.'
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
        kinds = dict((p, k) for k, p in (entry[4] or {}).get('refs', ()))
        for p in ptrs:
            k = kinds.get(p, 'a')
            pl, ph, pb = (1, 2, int(k[1:])) if k.startswith('c') else _TW_POS[k]
            app.rom[p + pl] = a & 0xFF
            app.rom[p + ph] = a >> 8
            app.rom[p + pb] = target >> 14
        return len(ptrs)

    def reprobe(self, app, e):
        x = tw_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = tw_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        if ptrs:
            kinds = dict((p, k) for k, p in m.get('refs', ()))
            m['refs'] = tuple((kinds.get(p, 'a'), p) for p in ptrs)
        return [[target, len(x[0]), x[1], 'tclz', m]]


def detect(rom, platform):
    return platform == 'gb' and bool(tw_scan(rom))


def scan_tables(rom, platform):
    return tw_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return tw_decode(rom, e[0])


def pack(data, kind, meta):
    return tw_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = tw_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'tclz': TWFmt}
