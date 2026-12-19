# -*- coding: utf-8 -*-
"""Плагін Rozpack. Torus Games: бітовий LZ (Duke Nukem, Spider-Man 2: The Sinister Six,
The Lion King: Simba's Mighty Adventure, GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Torus Games (Duke Nukem, Spider-Man 2, Simba's Mighty Adventure)"
PLATFORMS = ('gb',)
ORDER = 81
FORMATS = {'toruslz': 'Torus LZ'}


# =====================================================================
#  Блок: [u16 розмір][u16 зсув бітового потоку від цього слова], далі байти-літерали, за ними біти
#  (старший біт першим). Команди:
#    0 + γ(n)              — n байтів із потоку літералів;
#    1 + позиція + γ(n−1)  — копія n байтів із розпакованих даних; позиція — номер байта від початку,
#                            записаний стількома бітами, скільки займає поточна довжина виводу.
#  γ(v): після старшої одиниці кожен біт v іде як «0, біт», кінець — «1». Лічильники 8-бітні.
#  Кінця потоку немає: гра зупиняється, коли вивід досяг розміру.
#  Розпаковувач у банку 0: HL = блок, DE = куди. Поточний банк гра перевіряє за останнім байтом банку
#  ($7FFF = номер банку), тож у нових банках він теж має бути.
# =====================================================================
def tlz_decode(r, off, maxo=0x10000):
    n = len(r)
    if off + 4 > n:
        return None
    size = r[off] | r[off + 1] << 8
    if size == 0 or size > maxo:
        return None
    bs = off + 2 + (r[off + 2] | r[off + 3] << 8)
    lit = off + 4
    if bs >= n or bs < lit:
        return None
    st = [bs - 1, 1, bs]          # байт, маска, найдальший байт

    def bit():
        m = st[1]
        m = (m >> 1) | ((m & 1) << 7)
        st[1] = m
        if m == 0x80:
            st[0] += 1
        p = st[0]
        if p >= n:
            raise IndexError
        if p > st[2]:
            st[2] = p
        return 1 if r[p] & m else 0

    def gamma():
        b = 1
        while True:
            if bit():
                return b
            b = ((b << 1) | bit()) & 0xFF
    out = bytearray()
    lp = lit
    try:
        while len(out) < size:
            if not bit():
                c = gamma() or 256
                if lp + c > n:
                    return None
                out += r[lp:lp + c]
                lp += c
            else:
                pos = len(out)
                hi = pos >> 8
                nb = (8 + hi.bit_length()) if hi else pos.bit_length()
                v = 0
                for _k in range(nb):
                    v = (v << 1) | bit()
                L = (gamma() + 1) & 0xFF or 256
                if v >= pos:
                    return None
                for k in range(L):
                    out.append(out[v + k])
            if len(out) > size:
                return None
    except IndexError:
        return None
    end = max(lp, st[2] + 1)
    return bytes(out), end - off, lp, bs


def _gbits(v):
    return 2 * (v.bit_length() - 1) + 1


def tlz_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір блока має бути від 1 до 65 535 байт.')

    def nbits(pos):
        hi = pos >> 8
        return (8 + hi.bit_length()) if hi else pos.bit_length()
    # найдовша копія з кожної позиції
    heads = {}
    best = [0] * n
    bsrc = [0] * n
    for i in range(n):
        if i + 1 < n:
            key = d[i:i + 2]
            lst = heads.get(key)
            if lst:
                lim = min(255, n - i)
                bl = 0
                bs_ = 0
                for s in reversed(lst[-512:]):
                    L = 2
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bs_ = L, s
                        if L == lim:
                            break
                best[i], bsrc[i] = bl, bs_
            heads.setdefault(key, []).append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = INF
        h = None
        # серія літералів
        for L in range(1, min(255, n - i) + 1):
            v = 1 + _gbits(L) + 8 * L + cost[i + L]
            if v < c:
                c, h = v, ('l', L)
        bl = best[i]
        if bl >= 2 and i > 0:
            nb = nbits(i)
            for L in range(2, bl + 1):
                v = 1 + nb + _gbits(L - 1) + cost[i + L]
                if v < c:
                    c, h = v, ('m', L, bsrc[i])
        cost[i] = c
        how[i] = h
    lits = bytearray()
    bits = []

    def put(v, k):
        for j in range(k - 1, -1, -1):
            bits.append((v >> j) & 1)

    def pgamma(v):
        k = v.bit_length()
        for j in range(k - 2, -1, -1):
            bits.append(0)
            bits.append((v >> j) & 1)
        bits.append(1)
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'l':
            bits.append(0)
            pgamma(h[1])
            lits += d[i:i + h[1]]
            i += h[1]
        else:
            _t, L, s = h
            bits.append(1)
            put(s, nbits(i))
            pgamma(L - 1)
            i += L
    bb = bytearray()
    for j in range(0, len(bits), 8):
        v = 0
        for k in range(8):
            v = (v << 1) | (bits[j + k] if j + k < len(bits) else 0)
        bb.append(v)
    bo = 2 + len(lits)
    return bytes((n & 255, n >> 8, bo & 255, bo >> 8)) + bytes(lits) + bytes(bb)


_TORUS_SIG = _re.compile(rb'\xf0(.)\x0f\xe0\1\x30\x01\x23\xa6\xc6\xff', _re.S)   # HRAM-байт маски різний у різних іграх
_TORUS_TAB = bytes.fromhex('2100c00101c0af223c772cc8')


_TORUS_BITLEN = bytes(i.bit_length() for i in range(256))   # таблиця довжин у ROM (The Lion King: Simba's Mighty Adventure)


def torus_detect(r):
    return (len(r) >= 0x8000 and _TORUS_SIG.search(r, 0, 0x4000) is not None
            and (r.find(_TORUS_TAB, 0, 0x4000) >= 0 or r.find(_TORUS_BITLEN, 0, 0x4000) >= 0))


def torus_scan(r):
    if not torus_detect(r):
        return []
    import re
    N = len(r)
    NB = N // 0x4000
    cache = {}

    def ok(o):
        """Справжній блок: літерали закінчуються рівно там, де починається бітовий потік."""
        if o in cache:
            return cache[o]
        res = None
        if 0x4000 <= o < N - 4:
            sz = r[o] | r[o + 1] << 8
            bo = r[o + 2] | r[o + 3] << 8
            if 16 <= sz <= 0x2000 and 2 <= bo < 0x2000 and (o + 2 + bo) // 0x4000 == o // 0x4000:
                d = tlz_decode(r, o)
                if d and d[2] == d[3] and d[1] <= sz + 8 and (o + d[1] - 1) // 0x4000 == o // 0x4000 and (o + d[1] - 1) % 0x4000 != 0x3FFF:
                    res = d
        cache[o] = res
        return res

    def off(b, a):
        return b * 0x4000 + a - 0x4000

    def w(p):
        return r[p] | r[p + 1] << 8
    refs = {}

    def add(o, pos, bpos=-1):
        if 0 < o // 0x4000 < NB and ok(o):
            refs.setdefault(o, set()).add((pos, bpos))
    # блоки всього ROM (умова «літерали → біти» дуже сувора)
    blocks = []
    o = 0x4000
    while o < N - 4:
        d = ok(o)
        if d:
            blocks.append(o)
            o += d[1]
        else:
            o += 1
    # --- таблиці (усі в коді знаходимо за командами, що їх читають)
    tabs = []          # (банк, адреса, крок, тип)
    for m in re.finditer(rb'\x3e(.)\xcf\xf0\xb5\x87\x87\x6f\x26\x00\x11(..)\x19\xc9', r, re.S):
        tabs.append((m.group(1)[0], m.group(2)[0] | m.group(2)[1] << 8, 4, 'lvl'))
    for m in re.finditer(rb'\x3e(.)\xcf\xfa\xb5\xff\x6f\x26\x00\x29\x29\x11(..)\x19\x4e', r, re.S):
        tabs.append((m.group(1)[0], m.group(2)[0] | m.group(2)[1] << 8, 4, 'rec4'))
    # записи по 10 байтів (дані рівня в $D000): банк коду тут не задається — вона в тому ж банку, що й таблиця рівнів
    lvlb = [t[0] for t in tabs if t[3] == 'lvl']
    for m in re.finditer(rb'\xfa\xb5\xff\x6f\x26\x00\x29\x4d\x44\x29\x29\x09\x11(..)\x19\x2a', r, re.S):
        if lvlb:
            tabs.append((lvlb[0], m.group(1)[0] | m.group(1)[1] << 8, 10, 'rec10'))
    starts = sorted(off(b, a) for b, a, _s, _t in tabs)
    for b, a, stp, kind in tabs:
        tp = off(b, a)
        nxt = [x for x in starts if x > tp]
        cnt = min(64, (nxt[0] - tp) // stp) if nxt else 64
        for i in range(cnt):
            p = tp + stp * i
            if kind == 'lvl':
                bk, a2 = r[p], w(p + 2)
                if not (0 < bk < NB and 0x4000 <= a2 < 0x8000):
                    break
                rec = off(bk, a2)
                # [D8..DB] — банки; DF, E3, E5, E7 — адреси. Банк для E3 спільний з іншими даними.
                for k, bkp, own in ((9, 2, True), (13, 3, False), (15, 4, True), (17, 5, True)):
                    if 0 < r[rec + bkp] < NB:
                        add(off(r[rec + bkp], w(rec + k)), rec + k, rec + bkp if own else -1)
            elif kind == 'rec4':
                bk, a2 = r[p], w(p + 2)
                if not (0 < bk < NB and 0x4000 <= a2 < 0x8000):
                    break
                add(off(bk, a2), p + 2, p)
            else:
                bk, a2 = r[p + 6], w(p + 8)
                if not (0 < bk < NB and 0x4000 <= a2 < 0x8000):
                    break
                add(off(bk, a2), p + 8, p + 6)
    # екрани: таблиця [банк][lo][hi] → [розмір запису][записи: банк, …, карта, атрибути, тайли, тайли VRAM1]
    for m in re.finditer(rb'\x11(..)\x06\x01\xcd(..)', r, re.S):
        x = m.group(2)[0] | m.group(2)[1] << 8
        if x >= 0x4000 or r.find(b'\xe6\xe0\xcb\x37\x47\x0f\x80\x6f\x26\x00\x19', x, x + 24) < 0:
            continue
        T = m.group(1)[0] | m.group(1)[1] << 8
        if T >= 0x4000:
            continue
        for i in range(8):
            b, a = r[T + 3 * i], w(T + 3 * i + 1)
            if not (0 < b < NB and 0x4000 <= a < 0x8000):
                break
            lp = off(b, a)
            e = r[lp]
            if not 6 <= e <= 32:
                break
            for j in range(32):
                rec = lp + 1 + e * j
                if not 0 < r[rec] < NB:
                    break
                for k in (5, 7, 9, 11):
                    a2 = w(rec + k)
                    if 0x4000 <= a2 < 0x8000:
                        add(off(r[rec], a2), rec + k, -1)
    # списки екранів: LD DE,список / LD B,n / LD C,банк … CALL — карта, атрибути, тайли, тайли VRAM1
    for m in re.finditer(rb'\x11(..)\x06.\x0e(.)(?:\x21..)?(?:\xcd..)?\xcd(..)', r, re.S):
        x = m.group(3)[0] | m.group(3)[1] << 8
        if x >= 0x4000 or r[x:x + 4] != b'\x78\xea\xa4\xff':
            continue
        b = m.group(2)[0]
        lp = off(b, m.group(1)[0] | m.group(1)[1] << 8)
        for k in range(4):
            add(off(b, w(lp + 2 * k)), lp + 2 * k, -1)
    res = []
    for o in blocks:
        d = ok(o)
        if d[1] > len(d[0]) > 128 and o not in refs:
            continue        # «стиснений» блок, більший за дані, без посилань — це сирі дані, що випадково розпаковуються
        res.append([o, len(d[0]), d[1], 'toruslz', tuple(sorted(refs.get(o, ())))])
    return res


class TorusFmt(Fmt):
    """Torus LZ: адреса — 16-бітна в записі; банк — окремим байтом, якщо він належить лише цьому блоку,
    інакше блок переносимо лише в межах банку."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 else None
        return m if isinstance(m, tuple) else ()

    def _xbank(self, e):
        rs = self._refs(e)
        return bool(rs) and all(bp >= 0 for _p, bp in rs)

    def pointers(self, app, e):
        return sorted(p for p, _b in self._refs(e))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_err(self, dlg):
        return 'гра бере його адресу не з таблиці, яку плагін знає'

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x3FC000, '4 МБ без останнього банку (8-бітний номер банку, $FF гра не приймає)'

    def _bank_free(self, app, bk, size):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000) - 1      # останній байт — номер банку
        if hi - lo < 0x3FFF:
            return None
        z = hi
        while z > lo and app.rom[z - 1] == 0xFF:
            z -= 1
        for e in app.entries:
            if lo <= e[0] < hi:
                z = max(z, e[0] + e[2])
        t = z + 2 if z > lo else lo
        return t if t + size <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        need = len(dlg.blob())
        t = self._bank_free(app, e[0] // 0x4000, need)
        if t is None and self._xbank(e):
            for b in range(1, len(app.rom) // 0x4000):
                t = self._bank_free(app, b, need)
                if t is not None:
                    break
        return t

    def end_target(self, dlg):
        app, e = dlg.app, dlg.entry
        t = self.free_target(dlg)
        if t is not None or not self._xbank(e):
            return t if t is not None else e[0]
        return len(app.rom)                    # новий банк (його останній байт — номер)

    def _problem(self, dlg, tgt):
        e = dlg.entry
        if tgt == e[0]:
            return None
        n = len(dlg.blob())
        if tgt < 0x4000:
            return 'Адреса в банку 0: туди блок переносити не можна.'
        if tgt // 0x4000 != (tgt + n) // 0x4000:
            return ('Останній байт кожного банку — його номер (за ним гра перевіряє перемикання банку), '
                    'тож блок має закінчитися раніше: не далі %s.' % hx(tgt // 0x4000 * 0x4000 + 0x3FFE))
        if tgt // 0x4000 != e[0] // 0x4000 and not self._xbank(e):
            return ('Банк блока записаний у грі спільно з іншими блоками: перенести можна лише в межах '
                    'банку %02X (%s–%s).' % (e[0] // 0x4000, hx(e[0] // 0x4000 * 0x4000), hx(e[0] // 0x4000 * 0x4000 + 0x3FFE)))
        if tgt // 0x4000 >= 0xFF:
            return 'Банк $FF гра не приймає: блок має лежати в перших 255 банках.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.avail():
            return ('Не поміщається', 'Стиснені дані довші за оригінальний блок і перезаписали б сусідні дані, '
                    'а перенести його %s.' % ('нікуди: вільного місця в банку %02X немає' % (tgt // 0x4000)
                                               if self._refs(dlg.entry) else 'не можна: ' + self.in_place_err(dlg)))
        return None

    def repoint(self, app, entry, target, ptrs):
        n = 0
        a = 0x4000 | (target & 0x3FFF)
        want = set(ptrs)
        for p, bp in self._refs(entry):
            if p not in want:
                continue
            app.rom[p], app.rom[p + 1] = a & 0xFF, a >> 8
            if bp >= 0:
                app.rom[bp] = target // 0x4000
            n += 1
        return n

    def post_write(self, app, entry, target, state):
        n = len(app.rom)
        code = app.rom[0x148]
        if code < 9 and n > (0x8000 << code):
            old = 0x8000 << code
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            app.rom.extend(b'\xFF' * (size - n))
            for b in range(old // 0x4000, size // 0x4000):
                app.rom[b * 0x4000 + 0x3FFF] = b & 0xFF      # гра перевіряє банк за $7FFF
            app.rom[0x148] = c
            x = 0
            for b in app.rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            app.rom[0x14D] = x

    def reprobe(self, app, e):
        r = tlz_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'toruslz', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = tlz_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'toruslz', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'gb' and torus_detect(rom)


def scan_tables(rom, platform):
    return torus_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = tlz_decode(rom, e[0])
    return (r[0], r[1]) if r else None


def pack(data, kind, meta):
    if not data:
        raise ValueError('Порожні дані.')
    return tlz_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    r = tlz_decode(rom, off)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'toruslz': TorusFmt}
