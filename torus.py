# -*- coding: utf-8 -*-
"""Плагін Rozpack. Torus Games: бітовий LZ (Duke Nukem, Spider-Man 2: The Sinister Six,
The Lion King: Simba's Mighty Adventure, GBC); ZW/ZB (Doom II, Duke Nukem Advance, GBA); «LZW.» (Jackie Chan Adventures, GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Torus Games (Duke Nukem, Spider-Man 2, Simba's Mighty Adventure, GBC; Doom II, Duke Nukem Advance, Jackie Chan Adventures, GBA)"
PLATFORMS = ('gb', 'gba')
ORDER = 81
FORMATS = {'toruslz': 'Torus LZ',
           'dzw': 'Doom II: ZW — LZW як у GIF, коди 9–12 біт (лише заміна на місці)',
           'dzb': 'Doom II: ZB — LZ з гамма-кодами довжин (лише заміна на місці)',
           'tlzw': 'Torus: «LZW.» — LZW як у GIF (Jackie Chan Adventures, лише заміна на місці)'}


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
#  GBA (Torus Games)
# =====================================================================
# =====================================================================
#  Doom II (GBA): Torus Games пакує ресурси кількома способами; тип визначають перші два байти:
#   'ZW' + розмір (24 біти) + потік LZW: коди від молодшого біта, ширина 9…12 біт, 256 — скидання
#     словника, 257 — кінець, нові коди з 258 (як у GIF). Так стиснені повноекранні картинки
#     240×160 (заставки, меню, проміжні екрани між рівнями) — 42 блоки;
#   'ZB' + розмір (24 біти) + зсув бітового потоку (24 біти) + байти-літерали + біти (від старшого):
#     0 — серія літералів (довжина — гамма-код), 1 — повтор: адреса в уже розпакованому
#     (стільки бітів, скільки потрібно для поточної позиції) і довжина (гамма-код + 1) — 23 блоки
#     (палітри, шрифти, дрібна графіка меню);
#   'TD' — дельта-кодовані 16-бітні значення (звук), без мітки — нестиснено. Їх плагін не чіпає.
#  На блоки вказують зсуви від початку різних таблиць і файлів гри, тож плагін знаходить їх за міткою
#  й перевіркою (потік має розпакуватися рівно у вказаний розмір) і дає лише заміну на місці.
# =====================================================================

_CODES = (b'A9DE', b'A9DP', b'A9DJ')
# таблиця міток розпаковувача ('ZW' → 1, 'ZB' → 0, 'DT' → 2): та сама бібліотека в Duke Nukem Advance
_D2_TAB = bytes.fromhex('5a5701005a4200004454020000000300')


def _d2_game(r):
    return bytes(r[0xAC:0xB0]) in _CODES or bytes(r).find(_D2_TAB) >= 0


# ---------- ZW (LZW) ----------
def zw_dec(r, o, maxout=0x80000):
    if r[o:o + 2] != b'ZW':
        return None
    size = r[o + 2] | r[o + 3] << 8 | r[o + 4] << 16
    if not 16 <= size <= maxout:
        return None
    n = len(r)
    base = o + 5
    bp = 0
    w, lim, nxt = 9, 512, 258
    pre = {}
    out = bytearray()
    prev = None

    def entry(c):
        s = bytearray()
        while c >= 258:
            p, ch = pre[c]
            s.append(ch)
            c = p
        s.append(c)
        s.reverse()
        return s
    while True:
        q = base + (bp >> 3)
        if q >= n:
            return None
        v = r[q] | (r[q + 1] << 8 if q + 1 < n else 0) | (r[q + 2] << 16 if q + 2 < n else 0)
        c = (v >> (bp & 7)) & ((1 << w) - 1)
        bp += w
        if c == 257:
            break
        if c == 256:
            w, lim, nxt = 9, 512, 258
            pre = {}
            prev = None
            continue
        if prev is None:
            if c >= 256:
                return None
            s = bytearray((c,))
        elif c < 256 or c in pre:
            s = entry(c)
        elif c == nxt:
            s = entry(prev)
            s.append(s[0])
        else:
            return None
        if prev is not None:
            if nxt < 4096:
                pre[nxt] = (prev, s[0])
            nxt += 1
            if nxt == lim and w < 12:
                w += 1
                lim <<= 1
        out += s
        prev = c
        if len(out) > size + 4096:
            return None
    if len(out) < size:
        return None
    return bytes(out[:size]), 5 + (bp + 7) // 8


def zw_enc(data):
    data = bytes(data)
    bits = []          # (код, ширина)
    w, lim, dnxt = 9, 512, 258        # стан декодера
    first = [True]

    def emit(c):
        bits.append((c, w_[0]))
    w_ = [9]
    # Повторюємо логіку декодера, щоб ширина коду завжди збігалася.
    dic = {}
    enxt = 258
    st = {'w': 9, 'lim': 512, 'dnxt': 258, 'first': True}

    def put(c):
        bits.append((c, st['w']))
        if c == 256:
            st['w'], st['lim'], st['dnxt'], st['first'] = 9, 512, 258, True
            return
        if st['first']:
            st['first'] = False
            return
        st['dnxt'] += 1
        if st['dnxt'] == st['lim'] and st['w'] < 12:
            st['w'] += 1
            st['lim'] <<= 1
    put(256)
    i = 0
    n = len(data)
    if n:
        cur = data[0]
        i = 1
        while i < n:
            k = data[i]
            nk = dic.get((cur, k))
            if nk is not None:
                cur = nk
                i += 1
                continue
            put(cur)
            if enxt < 4096:
                dic[(cur, k)] = enxt
                enxt += 1
                cur = k
                i += 1
            else:
                # словник повний: скидаємо (код уже виведено, рядок починаємо з k)
                put(256)
                dic = {}
                enxt = 258
                cur = k
                i += 1
        put(cur)
    put(257)
    out = bytearray(b'ZW')
    out += bytes((n & 255, n >> 8 & 255, n >> 16 & 255))
    acc = 0
    nb = 0
    for c, w in bits:
        acc |= c << nb
        nb += w
        while nb >= 8:
            out.append(acc & 255)
            acc >>= 8
            nb -= 8
    if nb:
        out.append(acc & 255)
    return bytes(out)


# ---------- ZB ----------
def zb_dec(r, o, maxout=0x80000):
    if r[o:o + 2] != b'ZB':
        return None
    size = r[o + 2] | r[o + 3] << 8 | r[o + 4] << 16
    if not 16 <= size <= maxout:
        return None
    bo = r[o + 5] | r[o + 6] << 8 | r[o + 7] << 16
    n = len(r)
    if bo < 7 or o + bo >= n:
        return None
    st = [o + bo, 1]
    lit = o + 8
    out = bytearray()

    def gb():
        st[1] -= 1
        if st[1] == 0:
            st[0] += 1
            st[1] = 8
        return (r[st[0]] >> (st[1] - 1)) & 1

    def gamma():
        v = 1
        while True:
            if gb():
                return v
            v = 2 * v + gb()
            if v > 0x100000:
                raise IndexError
    try:
        while len(out) < size:
            if not gb():
                k = gamma()
                if lit + k > o + bo + 1:
                    return None
                out += r[lit:lit + k]
                lit += k
            else:
                d = len(out)
                v = 0
                for _ in range(d.bit_length()):
                    v = 2 * v + gb()
                k = gamma() + 1
                if v >= d:
                    return None
                for t in range(k):
                    out.append(out[v + t])
    except IndexError:
        return None
    if len(out) != size:
        return None
    return bytes(out), st[0] + 1 - o


def _zb_gbits(v):
    """Гамма-код v ≥ 1 як список бітів: після першої (неявної) одиниці — пари (0, біт), кінець — 1."""
    b = bin(v)[3:]
    out = []
    for ch in b:
        out += [0, int(ch)]
    out.append(1)
    return out


def zb_enc(data):
    data = bytes(data)
    n = len(data)
    # пошук повторів (адреса абсолютна, тож дальність не обмежена; беремо найдовший серед недавніх)
    head = {}
    prev = [-1] * n
    best = [None] * n
    for i in range(n):
        if i + 2 <= n:
            key = data[i:i + 2]
            j = head.get(key, -1)
            bl, bp_ = 1, -1
            cnt = 0
            while j >= 0 and cnt < 256:
                l = 2
                while i + l < n and data[j + l] == data[i + l] and l < 0xFFFF:
                    l += 1
                if l > bl:
                    bl, bp_ = l, j
                j = prev[j]
                cnt += 1
            if bp_ >= 0:
                best[i] = (bl, bp_)
            prev[i] = head.get(key, -1)
            head[key] = i
    # оптимальний розбір (ціна в бітах): серія з k літералів — 1 + гамма(k) + 8k;
    # повтор довжини l — 1 + біти адреси (залежать лише від позиції) + гамма(l − 1)
    def gl(v):
        return 2 * (v.bit_length() - 1) + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * n
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        bc, bo_ = INF, None
        for k in range(1, min(64, n - i) + 1):
            v = 1 + gl(k) + 8 * k + cost[i + k]
            if v < bc:
                bc, bo_ = v, ('L', k)
        b = best[i] if i else None
        if b:
            L, p = b
            base = 1 + i.bit_length()
            ls = list(range(2, min(L, 64) + 1))
            if L > 64:
                ls.append(L)
            for l in ls:
                v = base + gl(l - 1) + cost[i + l]
                if v < bc:
                    bc, bo_ = v, ('M', l, p)
        cost[i] = bc
        ch[i] = bo_
    ops = []
    i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'L':
            if ops and ops[-1][0] == 'L':              # сусідні серії зливаємо
                ops[-1] = ('L', ops[-1][1], ops[-1][2] + c[1])
            else:
                ops.append(('L', i, c[1]))
            i += c[1]
        else:
            ops.append(('M', c[2], c[1], i))
            i += c[1]
    lits = bytearray()
    bits = []
    for op in ops:
        if op[0] == 'L':
            bits.append(0)
            bits += _zb_gbits(op[2])
            lits += data[op[1]:op[1] + op[2]]
        else:
            _, p, l, pos = op
            bits.append(1)
            nb = pos.bit_length()
            bits += [(p >> (nb - 1 - t)) & 1 for t in range(nb)]
            bits += _zb_gbits(l - 1)
    bb = bytearray()
    for k in range(0, len(bits), 8):
        v = 0
        for t, x in enumerate(bits[k:k + 8]):
            v |= x << (7 - t)
        bb.append(v)
    bo = 8 + len(lits) - 1
    out = bytearray(b'ZB') + bytes((n & 255, n >> 8 & 255, n >> 16 & 255, bo & 255, bo >> 8 & 255, bo >> 16 & 255))
    return bytes(out + lits + bb)


def d2_scan(rom):
    r = bytes(rom)
    out = []
    for m in _re.finditer(b'Z[WB]', r):
        o = m.start()
        try:
            x = zw_dec(r, o) if r[o + 1] == 0x57 else zb_dec(r, o)
        except (IndexError, KeyError):
            x = None
        if x:
            out.append([o, len(x[0]), x[1], 'dzw' if r[o + 1] == 0x57 else 'dzb', {'n': len(x[0])}])
    return out


class D2Fmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'на блок указують зсуви від початку різних таблиць і файлів гри, а не вказівники'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []



# ---------- «LZW.» (Jackie Chan Adventures: Legend of the Dark Hand) ----------
#  [«LZW.»][розмір даних, 32 біти] + той самий потік LZW, що й у ZW (коди 9…12 біт від молодшого біта,
#  256 — скидання словника, 257 — кінець). Розпаковувач гри 0x0801DBAC пише просто у VRAM.
#  Блоки лежать впритул (вирівняні на 4) у файлах гри без прямих вказівників — лише заміна на місці.
def tl_dec(r, o, maxout=0x80000):
    if bytes(r[o:o + 4]) != b'LZW.':
        return None
    size = struct.unpack_from('<I', r, o + 4)[0]
    if not 16 <= size <= maxout:
        return None
    buf = b'ZW' + struct.pack('<I', size)[:3] + bytes(r[o + 8:o + 8 + 0x60000])
    try:
        x = zw_dec(buf, 0, maxout)
    except (IndexError, KeyError):
        return None
    return (x[0], x[1] + 3) if x else None


def tl_enc(data):
    z = zw_enc(data)
    return b'LZW.' + struct.pack('<I', len(data)) + z[5:]


def tl_scan(rom):
    r = bytes(rom)
    out = []
    p = r.find(b'LZW.')
    while p >= 0:
        if not p & 3:
            x = tl_dec(r, p)
            if x:
                out.append([p, len(x[0]), x[1], 'tlzw', {'n': len(x[0])}])
        p = r.find(b'LZW.', p + 4)
    return out



# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'gb':
        return torus_detect(rom)
    if platform == 'gba':
        r = bytes(rom)
        return _d2_game(r) or r.find(b'LZW.') >= 0
    return False


def scan_tables(rom, platform):
    if platform == 'gb':
        return torus_scan(rom)
    if platform == 'gba':
        return (d2_scan(rom) if _d2_game(rom) else []) + tl_scan(rom)
    return []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'tlzw':
        x = tl_dec(rom, e[0])
        return (x[0], max(x[1], e[2])) if x else None
    if e[3] in ('dzw', 'dzb'):
        r = bytes(rom[e[0]:e[0] + 0x60000])
        x = zw_dec(r, 0) if e[3] == 'dzw' else zb_dec(r, 0)
        return (x[0], max(x[1], e[2])) if x else None
    r = tlz_decode(rom, e[0])
    return (r[0], r[1]) if r else None


def pack(data, kind, meta):
    if kind in ('dzw', 'dzb', 'tlzw'):
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів: його задає гра.' % n)
        if kind == 'tlzw':
            return tl_enc(data)
        return zw_enc(data) if kind == 'dzw' else zb_enc(data)
    if not data:
        raise ValueError('Порожні дані.')
    return tlz_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'tlzw':
        x = tl_dec(rom, off)
        return (len(x[0]), x[1]) if x else None
    if kind in ('dzw', 'dzb'):
        x = unpack(rom, [off, 0, 0, kind, None])
        return (len(x[0]), x[1]) if x else None
    r = tlz_decode(rom, off)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'toruslz': TorusFmt, 'dzw': D2Fmt, 'dzb': D2Fmt, 'tlzw': D2Fmt}
