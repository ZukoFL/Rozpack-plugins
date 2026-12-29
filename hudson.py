# -*- coding: utf-8 -*-
"""Плагін Rozpack. Hudson Soft: LZ з кільцем 256 байт (Pokémon Trading Card Game, GBC) та інші формати Hudson
(Felix the Cat, Bomberman, Super Adventure Island II, Bonk's Adventure, Fievel Goes West, Mega Bomberman).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Hudson Soft (Pokémon Trading Card Game 1–2, Felix the Cat, Bomberman GB 3, Super Bomberman, Super Bomberman 3, Super Bomberman 5, Super Adventure Island II, Bonk\'s Adventure, Bonk\'s Revenge, DoReMi Fantasy, An American Tail: Fievel Goes West, Super Adventure Island, Mega Bomberman)'
PLATFORMS = ('gb', 'snes', 'md')
ORDER = 82
FORMATS = {'mbz': 'Hudson LZSS бітовий (Mega Bomberman)', 'mbm': 'Hudson: маски повторів (Mega Bomberman)',
           'tcgmap': 'Hudson LZ: карта тайлів',
           'tcgprm': 'Hudson LZ: прохідність карти',
           'tcgsgb': 'Hudson LZ: рамка й палітри SGB',
           'fxtl': 'Hudson: тайли з масками рядків (Felix the Cat, Bomberman GB 3)',
           'bkrl': 'Hudson: RLE площин тайлів (Bonk\'s Adventure)',
           'bkmk': 'Hudson: тайли з масками рядків (Bonk\'s Revenge)',
           'sbrl': 'Hudson: повтори з кільця 256 байт (Super Bomberman 5)',
           'hslz': 'Hudson LZSS (Super Adventure Island II, Bonk\'s Adventure)',
           'sbtu': 'Hudson: тайли групами з масками (Super Bomberman)',
           'sbtm': 'Hudson: тайли групами з масками, з маркером (Super Bomberman)',
           'sbch': 'Hudson: карти екранів (Super Bomberman 3)',
           'hdrm': 'Hudson LZSS, кільце 256 байт (DoReMi Fantasy)',
           'hprl': 'Hudson: RLE тайлів по площинах (An American Tail: Fievel Goes West)',
           'saiu': 'Hudson: тайли групами з масками (Super Adventure Island)',
           'saim': 'Hudson: тайли групами з масками, з маркером (Super Adventure Island)'}


# =====================================================================
#  Потік: командний байт (біти від старшого), за ним 8 елементів. Біт 1 — байт як є; біт 0 — копія:
#  [позиція в кільці 256 байт] і, для першої копії пари, байт довжин: старший ніббл — довжина цієї
#  копії − 2, молодший — наступної (друга копія пари байта довжин не має). Кільце спершу нульове,
#  запис у нього починається з $EF. Кінця потоку немає — розмір знає код гри.
#  Карти тайлів: таблиця гри [lo hi][банк − $20][тайлсет] (адресу таблиці бере LD BC перед
#  ADD HL,BC / LD C,[HL] …), на запис указує заголовок [ширина][висота][прохідність lo hi][CGB],
#  розмір = ширина × висота (× 2 для CGB: тайли й атрибути). Прохідність — у тому ж банку, розмір
#  ((ширина + 1) / 2) × ((висота + 1) / 2). Дані SGB: [u16 розмір][потік] поспіль в одному банку.
# =====================================================================
_RING0 = 0xEF
_TABLE_SIG = _re.compile(rb'\xc5\xf5\x01(..)\x26\x00\x09\x4e\x23\x46\xf1', _re.S)
_SGB_SIG = bytes.fromhex('2a4f2a47b1c8d5c55d5406c0cd')
_TABLE2_SIG = _re.compile(rb'\x21(..)\x09\x2a\xc6(.)\x47\x2a\x66\x6f', _re.S)


def tcg_decode(r, p, n):
    """(дані, кінець потоку) або None."""
    try:
        ring = bytearray(256)
        wp = _RING0
        out = bytearray()
        bits = cmd = tog = lens = 0
        q = p
        while len(out) < n:
            if not bits:
                cmd = r[q]
                q += 1
                bits = 8
            bit = cmd & 0x80
            cmd = (cmd << 1) & 0xFF
            bits -= 1
            a = r[q]
            q += 1
            if bit:
                ring[wp] = a
                wp = (wp + 1) & 0xFF
                out.append(a)
                continue
            s = a
            if not tog:
                lens = r[q]
                q += 1
                cnt = (lens >> 4) + 2
            else:
                cnt = (lens & 15) + 2
            tog ^= 1
            for _ in range(cnt):
                if len(out) >= n:
                    break
                v = ring[s]
                s = (s + 1) & 0xFF
                ring[wp] = v
                wp = (wp + 1) & 0xFF
                out.append(v)
        return bytes(out), q
    except IndexError:
        return None


def tcg_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        return b''
    buf = bytes(256) + d                # кільце до початку — нулі
    # найдовший збіг для кожної позиції (довжина 2–17, відстань 1–256)
    best = [(0, 0)] * n
    pos = {}
    for j in range(len(buf) - 1):
        if j >= 256:
            i = j - 256
            key = buf[j:j + 2]
            bl, bd = 0, 0
            lim = min(17, n - i)
            if lim >= 2:
                for c in reversed(pos.get(key, ())):
                    D = j - c
                    if D > 256:
                        break
                    L = 2
                    while L < lim and buf[c + L] == buf[j + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, D
                        if L == lim:
                            break
            best[i] = (bl, bd)
        pos.setdefault(buf[j:j + 2], []).append(j)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = (1, 0)
        bl, bd = best[i]
        for L in range(2, bl + 1):
            v = cost[i + L] + 13
            if v < c:
                c, h = v, (L, bd)
        cost[i] = c
        how[i] = h
    out = bytearray()
    ci = -1
    nb = 8
    tog = 0
    lpos = -1
    i = 0
    while i < n:
        if nb == 8:
            ci = len(out)
            out.append(0)
            nb = 0
        L, D = how[i]
        if D == 0:
            out[ci] |= 0x80 >> nb
            out.append(d[i])
            i += 1
        else:
            out.append((i + _RING0 - D) & 0xFF)
            if not tog:
                lpos = len(out)
                out.append((L - 2) << 4)
            else:
                out[lpos] |= L - 2
            tog ^= 1
            i += L
        nb += 1
    return bytes(out)


# ---------------------------------------------------------------------
#  Пошук
# ---------------------------------------------------------------------
def _map_table(r):
    """(адреса таблиці карт, кількість записів, база банку, формат запису) або None.
    Формат 1 (TCG): [lo hi][банк − база][тайлсет]; формат 2 (TCG2): [банк − база][lo hi][0]."""
    for m in _TABLE_SIG.finditer(r):
        a = m.start()
        bk = a // 0x4000
        if bk == 0:
            continue
        g = m.group(1)[0] | m.group(1)[1] << 8
        if not 0x4000 <= g < 0x8000:
            continue
        t = bk * 0x4000 + g - 0x4000
        p0 = r[t] | r[t + 1] << 8
        p1 = r[t + 2] | r[t + 3] << 8
        if not 0x4000 <= p0 < p1 < 0x8000 or (p1 - p0) % 4:
            continue
        return bk * 0x4000 + p0 - 0x4000, (p1 - p0) // 4, bk, 1
    # TCG2: LD HL,таблиця / ADD HL,BC / LD A,[HL+] / ADD A,база / LD B,A / LD A,[HL+] / LD H,[HL] / LD L,A
    best = None
    nb = len(r) // 0x4000
    for m in _TABLE2_SIG.finditer(r):
        a = m.start()
        bk = a // 0x4000
        g = m.group(1)[0] | m.group(1)[1] << 8
        base = m.group(2)[0]
        if bk == 0 or not 0x4000 <= g < 0x8000:
            continue
        T = bk * 0x4000 + g - 0x4000
        k = good = 0
        while T + 4 * k + 4 <= len(r):
            b, lo, hi, z = r[T + 4 * k:T + 4 * k + 4]
            ad = lo | hi << 8
            bb = (b + base) & 0xFF
            if z or not 0x4000 <= ad < 0x8000 or not 0 < bb < nb:
                break
            h = bb * 0x4000 + ad - 0x4000
            w, hh, pl, ph, c = r[h:h + 5]
            perm = pl | ph << 8
            if not (0 < w <= 64 and 0 < hh <= 64 and c <= 1 and (perm == 0 or 0x4000 <= perm < 0x8000)):
                break
            if k < 32:
                x = tcg_decode(r, h + 5, w * hh * (2 if c else 1))
                if x and (x[1] == bb * 0x4000 + perm - 0x4000 or x[1] + 5 < len(r) and r[x[1]] == w):
                    good += 1
            k += 1
        if k >= 8 and good >= min(k, 32) * 3 // 4 and (best is None or k > best[1]):
            best = (T, k, base, 2)
    return best


def _maps(r):
    """[(адреса заголовка, банк, w, h, perm, cgb, [позиції записів таблиці])]."""
    t = _map_table(r)
    if not t:
        return []
    T, cnt, tb, fm = t
    nb = len(r) // 0x4000
    seen = {}
    for i in range(cnt):
        e = T + 4 * i
        if fm == 1:
            a = r[e] | r[e + 1] << 8
            b = (r[e + 2] + tb) & 0xFF
        else:
            a = r[e + 1] | r[e + 2] << 8
            b = (r[e] + tb) & 0xFF
        if not 0x4000 <= a < 0x8000 or not 0 < b < nb:
            continue
        h = b * 0x4000 + a - 0x4000
        if h in seen:
            seen[h][6].append(e)
            continue
        w, hh, pl, ph, cgb = r[h:h + 5]
        if not w or not hh or cgb > 1:
            continue
        seen[h] = [h, b, w, hh, pl | ph << 8, cgb, [e]]
    return [tuple(v) for v in seen.values()]


def _sgb_blk(r, q, end):
    if q + 2 > end:
        return None
    n = r[q] | r[q + 1] << 8
    if not n or n % 0x20 or n > 0x1000:
        return None
    x = tcg_decode(r, q + 2, n)
    return (n, x[1]) if x and x[1] <= end else None


def _sgb(r):
    """Ланцюжок [розмір][потік] у банку DecompressSGBData: [(адреса потоку, розмір, довжина)]."""
    i = r.find(_SGB_SIG)
    if i < 0x4000:
        return []
    base = i // 0x4000 * 0x4000
    end = base + 0x4000

    def walk(p):
        res = []
        q = p
        while q < end - 2:
            b = _sgb_blk(r, q, end)
            if b:
                res.append((q + 2, b[0], b[1] - q - 2))
                q = b[1]
                continue
            # список вказівників [dw A][dw B], де A — одразу за списком
            if (r[q] | r[q + 1] << 8) - 0x4000 + base == q + 4:
                q += 4
                continue
            # вирівнювання (00) або залишок після коротшого блоку (FF)
            k = 1
            while q + k < end - 2 and r[q + k - 1] in (0, 0xFF):
                if _sgb_blk(r, q + k, end) or (r[q + k] | r[q + k + 1] << 8) - 0x4000 + base == q + k + 4:
                    break
                k += 1
            if r[q + k - 1] in (0, 0xFF) and q + k < end - 2:
                q += k
                continue
            break
        return res

    best = []
    p = base
    while p < end - 2:
        if _sgb_blk(r, p, end):
            w = walk(p)
            if len(w) > len(best):
                best = w
            if len(w) >= 8:
                p = w[-1][0] + w[-1][2]
                continue
        p += 1
    return best if len(best) >= 4 else []


def tcg_scan(rom):
    r = bytes(rom)
    res = []
    used = set()
    perms = {}
    for h, b, w, hh, perm, cgb, refs in _maps(r):
        n = w * hh * (2 if cgb else 1)
        x = tcg_decode(r, h + 5, n)
        if not x or (x[1] - 1) // 0x4000 != h // 0x4000:
            continue
        res.append([h + 5, n, x[1] - h - 5, 'tcgmap', {'n': n, 'refs': tuple(refs)}])
        used.add(h + 5)
        if perm and 0x4000 <= perm < 0x8000:
            po = b * 0x4000 + perm - 0x4000
            pn = ((w + 1) // 2) * ((hh + 1) // 2)
            perms.setdefault(po, [pn, []])[1].append(h + 2)
    for po, (pn, prefs) in perms.items():
        if po in used:
            continue
        x = tcg_decode(r, po, pn)
        if not x or (x[1] - 1) // 0x4000 != po // 0x4000:
            continue
        res.append([po, pn, x[1] - po, 'tcgprm', {'n': pn, 'refs': tuple(prefs)}])
        used.add(po)
    for p, n, cl in _sgb(r):
        if p not in used:
            res.append([p, n, cl, 'tcgsgb', {'n': n}])
    res.sort(key=lambda e: e[0])
    return res


# ---------------------------------------------------------------------
#  Вставка
# ---------------------------------------------------------------------
class TcgFmt(Fmt):
    """Hudson LZ. Розмір даних фіксований (його задає заголовок карти чи поле перед потоком)."""
    WARN_BIGGER = True

    def _meta(self, e):
        m = e[4] if len(e) > 4 else None
        return m if isinstance(m, dict) else {}

    def _refs(self, e):
        return self._meta(e).get('refs', ())

    def pointers(self, app, e):
        return list(self._refs(e))

    def dialog_pointers(self, dlg):
        return list(self._refs(dlg.entry))

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_err(self, dlg):
        return 'на нього вказує код гри, не таблиця.'

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x400000, '4 МБ (номер банку — один байт)'

    def _hdr(self, e):
        return 5 if e[3] == 'tcgmap' else 0

    def _perm(self, app, e):
        """(адреса, довжина) потоку прохідності карти e або None."""
        if e[3] != 'tcgmap':
            return None
        h = e[0] - 5
        rom = app.rom
        w, hh, pl, ph = rom[h:h + 4]
        a = pl | ph << 8
        if not 0x4000 <= a < 0x8000:
            return None
        po = h // 0x4000 * 0x4000 + a - 0x4000
        x = tcg_decode(rom, po, ((w + 1) // 2) * ((hh + 1) // 2))
        return (po, x[1] - po) if x else None

    def _need(self, app, e, n, bank):
        extra = self._hdr(e)
        if e[3] == 'tcgmap' and bank != e[0] // 0x4000:
            pm = self._perm(app, e)
            if pm:
                extra += pm[1]
        return n + extra

    def _bank_free(self, app, bk, e, n):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        while z > lo and app.rom[z - 1] == 0xFF:
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = (z + 1 if z > lo else lo) + self._hdr(e)
        return t if t - self._hdr(e) + self._need(app, e, n, bk) <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._refs(e):
            return None
        n = len(dlg.blob())
        t = self._bank_free(app, e[0] // 0x4000, e, n)
        if t is None and e[3] == 'tcgmap':
            for b in range(1, min(len(app.rom) // 0x4000, 0x100)):
                t = self._bank_free(app, b, e, n)
                if t is not None:
                    break
        return t

    def end_target(self, dlg):
        app, e = dlg.app, dlg.entry
        t = self.free_target(dlg)
        if t is not None or e[3] != 'tcgmap':
            return t if t is not None else e[0]
        return len(app.rom) + 5            # новий банк: заголовок, потік, копія прохідності

    def _problem(self, dlg, tgt):
        app, e = dlg.app, dlg.entry
        if tgt == e[0]:
            return None
        n = len(dlg.blob())
        bk = tgt // 0x4000
        hd = self._hdr(e)
        if bk == 0 or tgt - hd < bk * 0x4000:
            return 'Блок разом із заголовком (%d байт) має лежати в банку 1 і далі, не раніше %s.' % (
                hd, hx(max(bk, 1) * 0x4000 + hd))
        if bk != e[0] // 0x4000 and e[3] != 'tcgmap':
            return ('Гра шукає цей блок у тому самому банку, що й %s: перенести можна лише в межах банку '
                    '%02X.' % ('карту' if e[3] == 'tcgprm' else 'код SGB', e[0] // 0x4000))
        need = self._need(app, e, n, bk)
        if (tgt - hd + need - 1) // 0x4000 != bk:
            return 'Блок %sмає лежати в одному банку: не далі %s.' % (
                'з копією прохідності карти ' if need > n + hd else '', hx(bk * 0x4000 + 0x3FFF))
        if bk >= 0x100:
            return 'Номер банку — один байт: блок має лежати в перших 4 МБ.'
        if tgt - hd < e[0] + e[2] and e[0] - hd < tgt - hd + need:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.avail():
            return ('Не поміщається', 'Стиснені дані довші за оригінальний блок і перезаписали б сусідні дані. '
                    + ('Вставте блок у вільне місце або в кінець ROM.' if self._refs(dlg.entry)
                       else 'Перенести його не можна: ' + self.in_place_err(dlg)))
        return None

    def pre_write(self, app, entry, compressed):
        # заголовок і прохідність карти читаємо до запису (нове місце могло їх перекрити — тоді
        # _problem уже відмовив би, але копія надійніша)
        if entry[3] != 'tcgmap':
            return None
        h = entry[0] - 5
        pm = self._perm(app, entry)
        return {'hdr': bytes(app.rom[h:h + 5]),
                'perm': bytes(app.rom[pm[0]:pm[0] + pm[1]]) if pm else None}

    def post_write(self, app, entry, target, state):
        rom = app.rom
        if entry[3] == 'tcgmap' and target != entry[0] and state:
            n = self._meta(entry).get('n', entry[1])
            x = tcg_decode(rom, target, n)
            hdr = bytearray(state['hdr'])
            if target // 0x4000 != entry[0] // 0x4000 and state['perm'] and x:
                po = x[1]
                if po + len(state['perm']) > len(rom):
                    rom.extend(b'\xFF' * (po + len(state['perm']) - len(rom)))
                rom[po:po + len(state['perm'])] = state['perm']
                a = po % 0x4000 + 0x4000
                hdr[2], hdr[3] = a & 0xFF, a >> 8
            rom[target - 5:target] = hdr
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

    def repoint(self, app, entry, target, ptrs):
        rom = app.rom
        k = 0
        if entry[3] == 'tcgmap':
            h = target - 5
            a = h % 0x4000 + 0x4000
            tb = _map_table(bytes(rom))
            base = tb[2] if tb else 0x20
            fm = tb[3] if tb else 1
            for p in ptrs:
                if fm == 1:
                    rom[p], rom[p + 1] = a & 0xFF, a >> 8
                    rom[p + 2] = (h // 0x4000 - base) & 0xFF
                else:
                    rom[p] = (h // 0x4000 - base) & 0xFF
                    rom[p + 1], rom[p + 2] = a & 0xFF, a >> 8
                k += 1
        else:
            a = target % 0x4000 + 0x4000
            for p in ptrs:
                rom[p], rom[p + 1] = a & 0xFF, a >> 8
                k += 1
        if set(self._refs(entry)) <= set(ptrs):
            # старий запис більше нікому не потрібен — затираємо (разом із заголовком карти),
            # щоб він не знаходився знову
            hd = self._hdr(entry)
            o = entry[0] - hd
            rom[o:entry[0] + entry[2]] = b'\xFF' * (entry[2] + hd)
            self._wiped = True
        return k

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        w = getattr(self, '_wiped', False)
        self._wiped = False
        return ', старий запис затерто байтами FF' if w else ''



# =====================================================================
#  Felix the Cat (GB): тайли з масками рядків. Тайл: [маска площини 0][маска площини 1], далі байти
#  площини 0, потім площини 1: біт k маски (молодший першим) = 1 — новий байт рядка k, 0 — повторити
#  попередній (перед першим рядком «попередній» — сама маска). Списки завантаження: записи
#  [банк][джерело lo hi][куди lo hi][кількість тайлів], кінець — FF; на списки вказують таблиці
#  (номер рівня → список). Деякі блоки мають спільні тайли (кінець одного — початок іншого): такі блоки
#  переносяться у вільне місце, а не перезаписуються на місці.
# =====================================================================
_FX_SIG = bytes.fromhex('1ae0d0131ae0d1130e08f0d047e5cb0830021a13772323')
_FX_LISTS = _re.compile(rb'\x87\x5f\x16\x00\xfa..\xf5\xcd..\x19\x2a\x66\x6f\x2a\xfe\xff', _re.S)


def fx_decode(r, p, cnt):
    try:
        out = bytearray()
        q = p
        for _ in range(cnt or 256):
            m = (r[q], r[q + 1])
            q += 2
            tile = [0] * 16
            for pl in (0, 1):
                a = m[pl]
                for k in range(8):
                    if m[pl] >> k & 1:
                        a = r[q]
                        q += 1
                    tile[2 * k + pl] = a
            out += bytes(tile)
        return bytes(out), q
    except IndexError:
        return None


def fx_encode(data):
    d = bytes(data)
    if len(d) % 16:
        d += bytes(16 - len(d) % 16)
    out = bytearray()
    for t in range(0, len(d), 16):
        tile = d[t:t + 16]
        masks, bodies = [], []
        for pl in (0, 1):
            rows = tile[pl::2]
            best = None
            for first_new in (True, False):
                m = 0
                prev = None
                body = bytearray()
                for k in range(8):
                    if k == 0 and first_new:
                        m |= 1
                        body.append(rows[0])
                    elif k > 0 and rows[k] != rows[k - 1]:
                        m |= 1 << k
                        body.append(rows[k])
                if not first_new and rows[0] != m:
                    continue                    # без першого байта рядок 0 = сама маска
                if best is None or len(body) < len(best[1]):
                    best = (m, body)
            masks.append(best[0])
            bodies.append(best[1])
        out += bytes(masks) + bodies[0] + bodies[1]
    return bytes(out)


def _fx_records(r):
    """[(позиція запису, банк, джерело, кількість)] з усіх списків."""
    res = []
    for m in _FX_LISTS.finditer(r, 0, 0x4000):
        fn = m.start()
        sig = bytes((0xCD, fn & 0xFF, fn >> 8))
        a = r.find(sig, 0, 0x4000)
        while a >= 0:
            if a >= 3 and r[a - 3] == 0x21:
                tab = r[a - 2] | r[a - 1] << 8
                lim = r[tab] | r[tab + 1] << 8 if tab + 2 <= 0x4000 else 0
                ptrs = []
                if tab < lim < 0x4000:
                    i = 0
                    while tab + 2 * i + 1 < lim:
                        q = r[tab + 2 * i] | r[tab + 2 * i + 1] << 8
                        if not tab < q < 0x4000:
                            break
                        lim = min(lim, q)
                        ptrs.append(q)
                        i += 1
                    for q in ptrs:
                        while q < 0x3FFA and r[q] != 0xFF:
                            bk, sl, sh, _dl, _dh, c = r[q:q + 6]
                            res.append((q, bk, sl | sh << 8, c))
                            q += 6
            a = r.find(sig, a + 1, 0x4000)
    if res:
        return list(dict.fromkeys(res))
    # інші ігри (Bomberman GB 3): списки шукаємо напряму — слово в банку 0 указує на список, у якому
    # всі записи коректні (банк, джерело в $4000–$7FFF, куди у VRAM, тайли розпаковуються в межах банку)
    nb = len(r) // 0x4000

    def plist(q):
        out = []
        while q + 6 <= 0x4000 and r[q] != 0xFF:
            bk, sl, sh, dl, dh, c = r[q:q + 6]
            src, dst = sl | sh << 8, dl | dh << 8
            if not (0 < bk < nb and 0x4000 <= src < 0x8000 and 0x8000 <= dst < 0xA000 and c):
                return None
            x = fx_decode(r, bk * 0x4000 + src - 0x4000, c)
            if not x or (x[1] - 1) // 0x4000 != bk:
                return None
            out.append((q, bk, src, c))
            q += 6
            if len(out) > 64:
                return None
        return out if out and q < 0x4000 else None

    seen = set()
    for p in range(0x150, 0x3FFF):
        w = r[p] | r[p + 1] << 8
        if 0x150 <= w < 0x4000 and w not in seen:
            seen.add(w)
            lst = plist(w)
            if lst:
                res += lst
    return list(dict.fromkeys(res))


_FX_LISTS5 = _re.compile(rb'\x87\x5f\x16\x00\xfa..\xf5\x3e(.)\xcd..\xcd..\x19\x2a\x66\x6f\x7e\xfe\xff', _re.S)


def _fx_records5(r):
    """Wario Blast: списки в одному банку (його задає код), записи по 5 байтів [джерело][куди][кількість].
    [(позиція запису, банк, джерело, кількість)]"""
    res = []
    nb = len(r) // 0x4000
    for m in _FX_LISTS5.finditer(r, 0, 0x4000):
        bk = r[m.start(1)]
        if not 0 < bk < nb:
            continue
        fn = m.start()
        sig = bytes((0xCD, fn & 0xFF, fn >> 8))
        a = r.find(sig, 0, 0x4000)
        while a >= 0:
            if a >= 3 and r[a - 3] == 0x21:
                tab = r[a - 2] | r[a - 1] << 8
                for i in range(64):
                    if tab + 2 * i + 2 > 0x4000:
                        break
                    p = r[tab + 2 * i] | r[tab + 2 * i + 1] << 8
                    if not 0x4000 <= p < 0x8000:
                        break
                    q = bk * 0x4000 + p - 0x4000
                    lst = []
                    while q + 5 <= (bk + 1) * 0x4000 and r[q] != 0xFF and len(lst) <= 64:
                        sl, sh, dl, dh, c = r[q:q + 5]
                        src, dst = sl | sh << 8, dl | dh << 8
                        if not (0x4000 <= src < 0x8000 and 0x8000 <= dst < 0xA000 and c):
                            lst = None
                            break
                        x = fx_decode(r, bk * 0x4000 + src - 0x4000, c)
                        if not x or (x[1] - 1) // 0x4000 != bk:
                            lst = None
                            break
                        lst.append((q, bk, src, c))
                        q += 5
                    if not lst or len(lst) > 64 or r[q] != 0xFF:
                        break
                    res += lst
            a = r.find(sig, a + 1, 0x4000)
    return list(dict.fromkeys(res))


def fx_scan(rom):
    r = bytes(rom)
    if r.find(_FX_SIG) < 0:
        return []
    nb = len(r) // 0x4000
    blocks = {}
    trunc = {}
    for q, bk, src, c in _fx_records5(r):
        o = bk * 0x4000 + src - 0x4000
        b = blocks.setdefault(o, [0, set(), set()])
        b[0] = max(b[0], c or 256)
        b[2].add(q)
    for q, bk, src, c in _fx_records(r):
        if not (0 < bk < nb and 0x4000 <= src < 0x8000):
            continue
        o = bk * 0x4000 + src - 0x4000
        x = fx_decode(r, o, c)
        if not x:
            continue
        if (x[1] - 1) // 0x4000 != bk:
            # гра дочитує блок уже за межею банку (з $8000…): беремо лише тайли, що лежать у банку,
            # і лише заміну на місці
            dst = r[q + 3] | r[q + 4] << 8
            k = 0
            while k < (c or 256) and fx_decode(r, o, k + 1)[1] <= (bk + 1) * 0x4000:
                k += 1
            if 0x8000 <= dst < 0xA000 and k >= 16:
                trunc[o] = max(trunc.get(o, 0), k)
            continue
        b = blocks.setdefault(o, [0, set(), set()])
        b[0] = max(b[0], c or 256)
        b[1].add(q)
    for o, k in trunc.items():
        if o not in blocks:
            blocks[o] = [k, set(), set()]
    res = []
    for o in sorted(blocks):
        c, refs, refs5 = blocks[o]
        x = fx_decode(r, o, c)
        m = {'n': c * 16, 'refs': tuple(sorted(refs))}
        if refs5:
            m['refs5'] = tuple(sorted(refs5))
        res.append([o, c * 16, x[1] - o, 'fxtl', m])
    return res


class FxFmt(Fmt):
    """Felix the Cat: на блок указують записи списків [банк][адреса] — блок можна перенести в будь-який
    банк. Блок, що ділить тайли з сусіднім, лише переноситься (інакше зіпсувався б і сусід)."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return list(m.get('refs', ())) + list(m.get('refs5', ()))

    def _refs5(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return set(m.get('refs5', ()))

    def _shared(self, app, e):
        return any(x[0] != e[0] and x[3] == 'fxtl' and x[0] < e[0] + e[2] and e[0] < x[0] + x[2]
                   for x in app.entries)

    def pointers(self, app, e):
        return self._refs(e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x80000, '512 КБ (MBC1, номер банку в записі — один байт)'

    def _bank_free(self, app, bk, n):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        while z > lo and app.rom[z - 1] == 0xFF:
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = z + 1
        return t if t + n <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._refs(e):
            return None
        n = len(dlg.blob())
        banks = [e[0] // 0x4000] + ([] if self._refs5(e) else list(range(1, len(app.rom) // 0x4000)))
        for b in banks:
            t = self._bank_free(app, b, n)
            if t is not None:
                return t
        return None

    def end_target(self, dlg):
        t = self.free_target(dlg)
        if t is not None or not self._refs(dlg.entry) or self._refs5(dlg.entry):
            return t if t is not None else dlg.entry[0]
        return len(dlg.app.rom)

    def _problem(self, dlg, tgt):
        app, e = dlg.app, dlg.entry
        n = len(dlg.blob())
        if tgt == e[0]:
            if self._shared(app, e) and self._refs(e):
                return ('Цей блок ділить тайли з сусіднім блоком, тож запис на місці зіпсував би й сусіда. '
                        'Вставте його у вільне місце або в кінець ROM.')
            return None
        bk = tgt // 0x4000
        if bk == 0 or (tgt + n - 1) // 0x4000 != bk:
            return 'Блок має лежати в одному банку 1 і далі (не в банку 0).'
        if self._refs5(e) and bk != e[0] // 0x4000:
            return 'Банк цього блоку задає код гри — переносити його можна лише в межах банку $%02X.' % (e[0] // 0x4000)
        if bk > 0x1F:
            return 'MBC1: номер банку не більше $1F (512 КБ).'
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
        if tgt == dlg.entry[0] and len(blob) > dlg.avail():
            return ('Не поміщається', 'Стиснені дані довші за оригінальний блок і перезаписали б сусідні дані. '
                    + ('Вставте блок у вільне місце або в кінець ROM.' if self._refs(dlg.entry)
                       else 'Перенести його не можна.'))
        return None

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

    def repoint(self, app, entry, target, ptrs):
        a = target % 0x4000 + 0x4000
        r5 = self._refs5(entry)
        for p in ptrs:
            if p in r5:
                app.rom[p:p + 2] = bytes((a & 0xFF, a >> 8))
            else:
                app.rom[p:p + 3] = bytes((target // 0x4000, a & 0xFF, a >> 8))
        return len(ptrs)


# =====================================================================
#  Super Bomberman 5 (SNES, HiROM). Потік із груп: байт [режим·32 + довжина − 1] і далі
#  довжина байтів: режим 0 — байти з потоку; 1 — попередній + 1; 2 — попередній; 3–7 — байт
#  на 2, 4, 16, 32, 64 позиції раніше (кільце 256 байтів, спершу нулі). Розмір задає запис:
#  таблиці записів [VRAM][розмір][адреса 3 байти][прапорці] (біт 7 прапорців — без стиснення).
# =====================================================================
_SB_GET = _re.compile(rb'\xda\xa6(.)\xfc..\xa6(.)\x9d\x00\x02\xe6.\xc6.\xd0\x03\x20..\xbd\x00\x02\xfa\x6b', _re.S)
_SB_TAB = _re.compile(rb'\xa9(.)\x85\xc8\xc2\x20\xbf(...)\x85\xc6', _re.S)
_SB_D = (0, 0, 1, 2, 4, 16, 32, 64)


def sb_decode(r, o, n):
    try:
        ring = bytearray(256)
        pos = 0
        q = o
        h = r[q]
        q += 1
        m, c = h >> 5, (h & 0x1F) + 1
        out = bytearray()
        while len(out) < n:
            if m == 0:
                b = r[q]
                q += 1
            elif m == 1:
                b = (ring[(pos - 1) & 255] + 1) & 255
            else:
                b = ring[(pos - _SB_D[m]) & 255]
            ring[pos] = b
            pos = (pos + 1) & 255
            out.append(b)
            c -= 1
            if not c and len(out) < n:
                h = r[q]
                q += 1
                m, c = h >> 5, (h & 0x1F) + 1
        return bytes(out), q - o
    except IndexError:
        return None


def sb_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')

    def at(i):
        return d[i] if i >= 0 else 0
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = cost[i + 1] + 2
        h = (0, 1)
        # байти як є: 1 + L
        for L in range(1, min(32, n - i) + 1):
            v = cost[i + L] + 1 + L
            if v < best:
                best, h = v, (0, L)
        for m in range(1, 8):
            L = 0
            while L < 32 and i + L < n:
                k = i + L
                if m == 1:
                    ok = d[k] == (at(k - 1) + 1) & 255
                else:
                    ok = d[k] == at(k - _SB_D[m])
                if not ok:
                    break
                L += 1
                v = cost[k + 1] + 1
                if v < best:
                    best, h = v, (m, L)
        cost[i] = best
        how[i] = h
    out = bytearray()
    i = 0
    while i < n:
        m, L = how[i]
        out.append(m << 5 | (L - 1))
        if m == 0:
            out += d[i:i + L]
        i += L
    return bytes(out)


def sb_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r) or not _SB_GET.search(r, 0, 0x10000):
        return []
    res = {}
    for mt in _SB_TAB.finditer(r, 0, 0x40000):
        bank = mt.group(1)[0]
        a = mt.group(2)[0] | mt.group(2)[1] << 8 | (mt.group(2)[2] & 0x3F) << 16
        for t in range(8):
            w = r[a + 2 * t] | r[a + 2 * t + 1] << 8
            if w < 0x8000:
                continue
            o = (bank & 0x3F) << 16 | w
            recs = []
            for k in range(1024):
                p = o + 8 * k
                if p + 8 > len(r):
                    break
                sz = r[p + 2] | r[p + 3] << 8
                bk = r[p + 6]
                if bk < 0xC0 or not sz:
                    break
                src = (bk & 0x3F) << 16 | r[p + 4] | r[p + 5] << 8
                if src >= len(r):
                    break
                if r[p + 7] < 0x80:
                    recs.append((p, src, sz))
            for p, src, sz in recs:
                x = res.setdefault(src, [0, []])
                x[0] = max(x[0], sz)
                x[1].append(p)
    if not res:
        return []
    starts = sorted(res)
    out = []
    for k, src in enumerate(starts):
        n, ps = res[src]
        x = sb_decode(r, src, n)
        if not x:
            continue
        nx = starts[k + 1] if k + 1 < len(starts) else None
        if nx is not None and src + x[1] > nx:
            continue
        out.append([src, n, x[1], 'sbrl', {'refs': tuple(ps), 'n': n}])
    return out


class SbFmt(Fmt):
    """Super Bomberman 5: адреса й розмір — у записах, тож блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [p + 4 for p in e[4]['refs']]

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for p in entry[4]['refs']:
            if p + 4 not in ptrs:
                continue
            app.rom[p + 4] = target & 0xFF
            app.rom[p + 5] = target >> 8 & 0xFF
            app.rom[p + 6] = 0xC0 | (target >> 16)
            n += 1
        return n

    def target_problem(self, dlg, tgt):
        if tgt >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def reprobe(self, app, e):
        x = sb_decode(app.rom, e[0], e[1])
        return [e[0], e[1], x[1], 'sbrl', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sb_decode(app.rom, target, entry[1])
        return [[target, entry[1], x[1], 'sbrl', entry[4]]] if x else []


# =====================================================================
#  Super Bomberman 3 (SNES): той самий потік, що й у Super Bomberman 5. Записи по 8 байтів
#  [VRAM][розмір][адреса 3 байти][тип] — один масив; на нього вказує таблиця списків у коді.
#  Карти екранів (sbch): таблиця 16-бітних адрес у банку; на кожній — ланцюжок шматків
#  [ширина в байтах][висота][x][y][прапорець] + потік ширина·висота байтів (прапорець 0 — два потоки,
#  два шари), ланцюжок закінчує байт 0. Розпаковане — потоки підряд; заголовки лишаються як були.
# =====================================================================
_SB3_LIST = _re.compile(rb'\xa9(.)\x85\x25\xc2\x20\xbf(..)(.)\x85\x23\x98\xc2\x10\x29\xff\x00\x0a\x0a\x0a\xa8\xb7\x23', _re.S)
_SB3_CH = _re.compile(rb'\xbf(..)(.)\x85\x06\xe2\x20\xbf..\2\x85\x08\x68\xc2\x30\x29\xff\x00\x0a\xa8\xb7\x06\x85\x06', _re.S)


def sb3_records(r):
    m = _SB3_LIST.search(r, 0, 0x40000)
    if not m:
        return []
    lb = m.group(1)[0]
    tab = (m.group(3)[0] & 0x3F) << 16 | m.group(2)[0] | m.group(2)[1] << 8
    starts = []
    for k in range(64):
        w = r[tab + 2 * k] | r[tab + 2 * k + 1] << 8
        if w >= 0x8000:
            starts.append((lb & 0x3F) << 16 | w)
        elif w:
            break
    if not starts:
        return []
    o = min(starts)
    recs = []
    while o + 8 <= len(r):
        sz = r[o + 2] | r[o + 3] << 8
        bk = r[o + 6]
        if bk < 0xC0 or not sz:
            break
        src = (bk & 0x3F) << 16 | r[o + 4] | r[o + 5] << 8
        if src >= len(r):
            break
        if r[o + 7] < 0x80:
            recs.append((o, src, sz))
        o += 8
    return recs


def sb3_chain(r, p):
    parts = []
    q = p
    for _ in range(64):
        if q >= len(r):
            return None
        w = r[q]
        if w == 0:
            return parts, q + 1 - p
        h = r[q + 1]
        if not h or w & 1 or w > 0x80 or h > 0x40:
            return None
        hdr = bytes(r[q:q + 5])
        q += 5
        segs = []
        for _k in range(2 if hdr[4] == 0 else 1):
            x = sb_decode(r, q, w * h)
            if not x:
                return None
            segs.append(x[0])
            q += x[1]
        parts.append((hdr, segs))
    return None


def sbch_decode(r, p):
    x = sb3_chain(r, p)
    if not x:
        return None
    return b''.join(b''.join(sg) for _h, sg in x[0]), x[1]


def sbch_encode(data, meta):
    d = bytes(data)
    out = bytearray()
    q = 0
    for hdr in meta['hdrs']:
        hdr = bytes(hdr)
        out += hdr
        n = hdr[0] * hdr[1]
        for _k in range(2 if hdr[4] == 0 else 1):
            seg = d[q:q + n]
            if len(seg) != n:
                raise ValueError('Розмір карти має лишитися %d байтів.' % meta['n'])
            out += sb_encode(seg)
            q += n
    if q != len(d):
        raise ValueError('Розмір карти має лишитися %d байтів.' % meta['n'])
    out.append(0)
    return bytes(out)


def sb3_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r) or not _SB_GET.search(r, 0, 0x10000):
        return []
    recs = sb3_records(r)
    if not recs:
        return []
    res = {}
    for p, src, sz in recs:
        x = res.setdefault(src, [0, []])
        x[0] = max(x[0], sz)
        x[1].append(p)
    out = []
    starts = sorted(res)
    for k, src in enumerate(starts):
        n, ps = res[src]
        x = sb_decode(r, src, n)
        if not x:
            continue
        nx = starts[k + 1] if k + 1 < len(starts) else None
        if nx is not None and src + x[1] > nx:
            continue
        out.append([src, n, x[1], 'sbrl', {'refs': tuple(ps), 'n': n}])
    m = _SB3_CH.search(r, 0, 0x40000)
    if m:
        tb = (m.group(2)[0] & 0x3F) << 16 | m.group(1)[0] | m.group(1)[1] << 8
        ch = {}
        for k in range(32):
            q = tb + 3 * k
            if q + 3 > len(r):
                break
            if r[q + 2] < 0xC0 or r[q + 2] - 0xC0 >= len(r) >> 16:
                continue
            lst = (r[q + 2] & 0x3F) << 16 | r[q] | r[q + 1] << 8
            w0 = r[lst] | r[lst + 1] << 8
            if not w0 or w0 & 1 or w0 > 0x800:
                continue
            for i in range(w0 // 2):
                pa = lst + 2 * i
                o = (lst & 0xFF0000) | r[pa] | r[pa + 1] << 8
                ch.setdefault(o, []).append(pa)
        have = set(e[0] for e in out)
        for o, ps in sorted(ch.items()):
            if o in have:
                continue
            x = sb3_chain(r, o)
            if not x or not x[0]:
                continue
            data = b''.join(b''.join(sg) for _h, sg in x[0])
            out.append([o, len(data), x[1], 'sbch', {'refs': tuple(ps), 'hdrs': tuple(h for h, _s in x[0]),
                                                      'n': len(data)}])
    return sorted(out)


class SbchFmt(Fmt):
    """Super Bomberman 3: карти екранів; адреса — 16-бітна в банку списку, переносити можна в межах банку."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def bank_size(self, dlg):
        return 0x10000

    def target_problem(self, dlg, tgt):
        if tgt >> 16 != dlg.entry[0] >> 16:
            return ('Гра зберігає лише 16-бітну адресу: блок має лишитися в банку 0x%02X (зсуви 0x%X–0x%X).'
                    % (0xC0 | dlg.entry[0] >> 16, dlg.entry[0] & 0xFF0000, (dlg.entry[0] & 0xFF0000) + 0xFFFF), True)
        return None

    def pack_for(self, rom, e, data):
        return sbch_encode(data, e[4])

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for p in entry[4]['refs']:
            if p not in ptrs:
                continue
            app.rom[p] = target & 0xFF
            app.rom[p + 1] = target >> 8 & 0xFF
            n += 1
        return n

    def reprobe(self, app, e):
        x = sbch_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'sbch', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sbch_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'sbch', entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
# =====================================================================
#  Super Adventure Island II (SNES, HiROM): 'hslz'. [розмір (u16)][2 байти, не читаються] + LZSS Окумури:
#  прапорці молодшим бітом уперед (1 — байт як є), посилання — позиція в кільці 4 КБ (молодший байт +
#  старші 4 біти другого) і довжина (молодші 4 біти) + 3. Кільце $7E:6000: $FEE нулів, запис з $FEE
#  (останні 18 байтів кільця не очищаються — на них не посилаємось). Виклики: LDX #адреса / STX $56 /
#  LDX #банк / STX $58 … JSL на розпаковувач. Блок має лежати в одному банку (адреса зростає без переносу).
# =====================================================================
_HS_DEC = _re.compile(rb'\x8b\x08\xe2\x20\xa9\x7e\x48\xab\xc2\x20\xa0\x00\x00\xa7\x56\x85\x0a\x85\x0c', _re.S)
_HS_REF = _re.compile(rb'\xa2(..)\x86\x56\xa2(.)\x00\x86\x58', _re.S)


def hs_decode(r, o):
    try:
        n = r[o] | r[o + 1] << 8
        if not n:
            return None
        q = o + 4
        ring = bytearray(0x1000)
        known = bytearray(b'\x01' * 0xFEE + b'\x00' * 0x12)
        rp = 0xFEE
        out = bytearray()
        f = 0
        while len(out) < n:
            f >>= 1
            if not f & 0x100:
                f = r[q] | 0xFF00
                q += 1
            if f & 1:
                b = r[q]
                q += 1
                out.append(b)
                ring[rp] = b
                known[rp] = 1
                rp = (rp + 1) & 0xFFF
            else:
                b0, b1 = r[q], r[q + 1]
                q += 2
                p = ((b1 & 0xF0) << 4) | b0
                for k in range((b1 & 15) + 3):
                    s_ = (p + k) & 0xFFF
                    if not known[s_]:
                        return None
                    b = ring[s_]
                    out.append(b)
                    ring[rp] = b
                    known[rp] = 1
                    rp = (rp + 1) & 0xFFF
                    if len(out) >= n:
                        break
        return bytes(out), q - o
    except IndexError:
        return None


def _hs_body(data, tie):
    data = bytes(data)
    n = len(data)
    N = 0x1000
    K = 0xFEE
    Z = bytes(K) + data
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for j in range(K + n):
        if j + 3 > K + n:
            break
        key = Z[j:j + 3]
        lst = heads.get(key)
        if lst is None:
            lst = heads[key] = []
        i = j - K
        if i >= 0 and lst:
            lim = min(18, n - i)
            for s_ in reversed(lst):
                if j - s_ > N - 18:
                    break
                L = 3
                while L < lim and Z[s_ + L] == Z[j + L]:
                    L += 1
                if L > bl[i]:
                    bl[i], bd[i] = L, j - s_
                    if L == lim:
                        break
        lst.append(j)
        if len(lst) > 4096:
            del lst[:2048]
    cost = [[0] * 8 for _ in range(n + 1)]
    how = [[1] * 8 for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        ci = cost[i]
        hi_ = how[i]
        b = bl[i]
        for k in range(8):
            k1 = (k + 1) & 7
            base = 1 if k == 0 else 0
            c = base + 1 + cost[i + 1][k1]
            h = 1
            for L in range(3, b + 1):
                v = base + 2 + cost[i + L][k1]
                if v < c or (tie and v == c):
                    c, h = v, L
            ci[k] = c
            hi_[k] = h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i][b]
            if L == 1:
                f |= 1 << b
                out.append(data[i])
            else:
                pos = (0xFEE + i - bd[i]) & (N - 1)
                out += bytes((pos & 0xFF, ((pos >> 4) & 0xF0) | (L - 3)))
            i += L
        out[fpos] = f
    return bytes(out)


def hs_encode(data):
    if not 0 < len(data) <= 0xFFFF:
        raise ValueError('Розмір розпакованих даних має бути від 1 до 65535 байтів.')
    body = min((_hs_body(data, t) for t in (False, True)), key=len)
    return struct.pack('<H', len(data)) + b'\0\0' + body


def hs_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    m = _HS_DEC.search(b)
    if not m:
        return []
    ent = m.start() & 0xFFFF
    # входи: сам розпаковувач і переходи JMP на нього в тому ж банку
    tg = {ent}
    base = m.start() & ~0xFFFF
    j = b.find(b'\x4c' + bytes((ent & 0xFF, ent >> 8)), base, base + 0x10000)
    while j >= 0:
        tg.add(j & 0xFFFF)
        j = b.find(b'\x4c' + bytes((ent & 0xFF, ent >> 8)), j + 1, base + 0x10000)
    bk0 = (m.start() >> 16) & 0x3F
    calls = [b'\x22' + bytes((t & 0xFF, t >> 8, bb | bk0)) for t in tg for bb in (0xC0, 0x80, 0x40, 0x00)]
    found = {}
    for mm in _HS_REF.finditer(b):
        tail = b[mm.end():mm.end() + 24]
        if not any(c in tail for c in calls):
            continue
        bk = mm.group(2)[0]
        o = ((bk & 0x3F) << 16) | mm.group(1)[0] | mm.group(1)[1] << 8
        if o >= len(b):
            continue
        x = hs_decode(b, o)
        if not x:
            continue
        found.setdefault(o, [x, []])[1].append(hdr + mm.start())
    res = []
    end = -1
    for o in sorted(found):
        x, refs = found[o]
        if o < end:
            continue
        res.append([hdr + o, len(x[0]), x[1], 'hslz', {'refs': refs}])
        end = o + x[1]
    return res


class HsFmt(Fmt):
    """Адреси — у коді (LDX #адреса / LDX #банк): блок можна переносити в межах одного банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def bank_size(self, dlg):
        return 0x10000

    def target_problem(self, dlg, tgt):
        if tgt - snes_copier_header(dlg.app.rom) >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        n = 0
        for p in (entry[4] or {}).get('refs', ()):
            if p in ptrs:
                app.rom[p + 1] = o & 0xFF
                app.rom[p + 2] = o >> 8 & 0xFF
                app.rom[p + 6] = 0xC0 | (o >> 16)
                n += 1
        return n

    def reprobe(self, app, e):
        x = hs_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'hslz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = hs_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'hslz', entry[4]]] if x else []


# =====================================================================
#  Super Bomberman (SNES, HiROM). Групи по 8 байтів: [маска, старшим бітом уперед] — біт 1: новий байт
#  із потоку, 0: повтор попереднього (на початку групи «попередній» = 0). Байти пишуться через один.
#  'sbtu' — блок тайлів: 128 груп; спершу парні байти, потім непарні, по 4 відрізки × 16 груп
#  (256 байтів = 8 тайлів 4bpp кожен); розпаковане показуємо як 4 відрізки поспіль (1 КБ).
#  Блоки йдуть поспіль, на кожен — 3-байтовий вказівник у списку (сусідній вказівник = кінець блоку).
#  'sbtm' — потік з маркером: парні байти групами до маркера 81 AA 00, потім так само непарні;
#  вказівники — в описах сцен. Розмір розпакованого не змінюється (межу задає код гри).
# =====================================================================
_SBT_DEC = _re.compile(rb'\xa9\x08\x85\x44\x64\x42\xb9\x00\x00\x85\x43\xc8\xc9\x81\xd0\x0b\xb9\x00\x00\xc9\xaa', _re.S)


def _sbt_groups(r, q, ng):
    out = []
    for _ in range(ng):
        m = r[q]
        q += 1
        prev = 0
        for _k in range(8):
            if m & 0x80:
                prev = r[q]
                q += 1
            out.append(prev)
            m = (m << 1) & 0xFF
    return out, q


def sbt_unit_decode(r, o):
    try:
        buf = bytearray(0x400)
        q = o
        for half in (0, 1):
            for seg in range(4):
                vals, q = _sbt_groups(r, q, 16)
                for i, v in enumerate(vals):
                    buf[seg * 0x100 + 2 * i + half] = v
        return bytes(buf), q - o
    except IndexError:
        return None


def _sbt_pass(r, q, lim=0x2000):
    out = []
    while True:
        m = r[q]
        q += 1
        if m == 0x81 and r[q] == 0xAA:
            return out, q + 2
        prev = 0
        for _k in range(8):
            if m & 0x80:
                prev = r[q]
                q += 1
            out.append(prev)
            m = (m << 1) & 0xFF
        if len(out) > lim:
            return None


def sbt_mark_decode(r, o):
    try:
        x = _sbt_pass(r, o)
        if not x:
            return None
        y = _sbt_pass(r, x[1])
        if not y or len(y[0]) != len(x[0]) or not x[0]:
            return None
        buf = bytearray(2 * len(x[0]))
        buf[0::2] = bytes(x[0])
        buf[1::2] = bytes(y[0])
        return bytes(buf), y[1] - o
    except IndexError:
        return None


def _sbt_enc_groups(vals, marker_safe):
    out = bytearray()
    for g in range(0, len(vals), 8):
        grp = vals[g:g + 8]
        m = 0
        lit = bytearray()
        prev = 0
        for k, v in enumerate(grp):
            if v != prev:
                m |= 0x80 >> k
                lit.append(v)
                prev = v
        if marker_safe and m == 0x81 and lit[0] == 0xAA:
            # маска 81 з першим байтом AA — це маркер кінця: додаємо зайвий біт (повтор байта)
            m |= 0x40
            lit.insert(1, grp[1])
        out.append(m)
        out += lit
    return out


def sbt_unit_encode(data):
    d = bytes(data)
    if len(d) != 0x400:
        raise ValueError('Блок тайлів має бути рівно 1024 байти.')
    out = bytearray()
    for half in (0, 1):
        for seg in range(4):
            out += _sbt_enc_groups(list(d[seg * 0x100 + half:(seg + 1) * 0x100:2]), False)
    return bytes(out)


def sbt_mark_encode(data, meta):
    d = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(d) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (межу задає код гри).' % n)
    if not d or len(d) % 16:
        raise ValueError('Розмір даних має бути кратний 16 байтам.')
    out = bytearray()
    for half in (0, 1):
        out += _sbt_enc_groups(list(d[half::2]), True)
        out += b'\x81\xaa\x00'
    return bytes(out)


def sbt_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if not _SBT_DEC.search(b):
        return []
    n = len(b)
    nb = (n + 0xFFFF) >> 16
    ptr = {}
    for p in range(n - 2):
        bk = b[p + 2]
        if 0xC0 <= bk < 0xC0 + nb:
            o = ((bk & 0x3F) << 16) | b[p] | b[p + 1] << 8
            if o < n:
                ptr.setdefault(o, []).append(p)

    def at(pp):
        if 0 <= pp < n - 2 and 0xC0 <= b[pp + 2] < 0xC0 + nb:
            return ((b[pp + 2] & 0x3F) << 16) | b[pp] | b[pp + 1] << 8
        return None
    units = {}
    ends = {}
    for o in ptr:
        x = sbt_unit_decode(b, o)
        if x:
            ends[o] = o + x[1]
    for o, q in ends.items():
        for p in ptr[o]:
            if at(p + 3) == q and q in ends:
                units.setdefault(o, set()).add(p)
                units.setdefault(q, set()).add(p + 3)
    # сусідні записи тих самих списків (у т. ч. блоки, перенесені вставкою, — ланцюжок уже розірвано)
    slots = {p for v in units.values() for p in v}
    todo = list(slots)
    while todo:
        p0 = todo.pop()
        for pp in (p0 - 3, p0 + 3):
            if pp in slots:
                continue
            o = at(pp)
            if o is not None and o in ends:
                units.setdefault(o, set()).add(pp)
                slots.add(pp)
                todo.append(pp)
    res = {}
    cov = []
    marks = []
    for o, ps in ptr.items():
        x = sbt_mark_decode(b, o)
        if x and len(x[0]) >= 128:
            marks.append((o, x, ps))
    marks.sort(key=lambda t: (-len(t[2]), t[0]))
    for o, x, ps in marks:
        if any(s < o + x[1] and o < e for s, e in cov):
            continue
        res[o] = [hdr + o, len(x[0]), x[1], 'sbtm', {'refs': sorted(hdr + p for p in ps), 'n': len(x[0])}]
        cov.append((o, o + x[1]))
    for o in sorted(units):
        if any(s < ends[o] and o < e for s, e in cov):
            continue
        x = sbt_unit_decode(b, o)
        res[o] = [hdr + o, len(x[0]), x[1], 'sbtu', {'refs': sorted(hdr + p for p in units[o])}]
        cov.append((o, o + x[1]))
    return [res[o] for o in sorted(res)]


class SbtFmt(Fmt):
    """Super Bomberman: адреси — у списках і описах сцен; блок можна переносити в межах банку 64 КБ."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def bank_size(self, dlg):
        return 0x10000

    def target_problem(self, dlg, tgt):
        if tgt - snes_copier_header(dlg.app.rom) >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        k = 0
        for p in (entry[4] or {}).get('refs', ()):
            if p in ptrs:
                app.rom[p:p + 3] = bytes((o & 0xFF, o >> 8 & 0xFF, 0xC0 | (o >> 16)))
                k += 1
        return k

    def reprobe(self, app, e):
        x = (sbt_unit_decode if e[3] == 'sbtu' else sbt_mark_decode)(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = (sbt_unit_decode if entry[3] == 'sbtu' else sbt_mark_decode)(app.rom, target)
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  Super Adventure Island (SNES, LoROM): той самий формат, що 'sbtu' Super Bomberman (групи по 8 байтів
#  з маскою, блок = 1 КБ тайлів), інший розпаковувач. Списки по 3 байти [адреса lo hi][банк] (LoROM),
#  блоки йдуть поспіль (сусідній вказівник = кінець блоку). Блок читається в межах банку 32 КБ.
#  'saim' — як 'sbtm' (парні байти до маркера 81 AA 00, потім непарні), але прохід закінчується й на
#  4096 байтах без маркера; розмір розпакованого не змінюється.
# =====================================================================
_SAI_DEC = bytes.fromhex('a9108546a90885446442b900008543c80643b004a542')


def sai_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r) or r.find(_SAI_DEC) < 0:
        return []
    n = len(r)

    def at(p):
        if 0 <= p < n - 2:
            a = r[p] | r[p + 1] << 8
            b = r[p + 2]
            if a >= 0x8000 and (b & 0x7F) < 0x7E:
                o = ((b & 0x7F) << 15) | (a & 0x7FFF)
                if o < n:
                    return o
        return None
    ptr = {}
    for p in range(n - 2):
        o = at(p)
        if o is not None:
            ptr.setdefault(o, []).append(p)
    ends = {}
    for o in ptr:
        x = sbt_unit_decode(r, o)
        if x and (o & 0x7FFF) + x[1] <= 0x8000:
            ends[o] = o + x[1]
    units = {}
    for o, q in ends.items():
        for p in ptr[o]:
            if at(p + 3) == q and q in ends:
                units.setdefault(o, set()).add(p)
                units.setdefault(q, set()).add(p + 3)
    # (сусідні записи списків без щільного ланцюжка не беремо: серед них трапляються код і таблиці)
    res = {}
    cov = []
    # описи рівнів: записи по $6A байтів, у кожному 7 вказівників підряд на блоки 'saim' (повні блоки
    # по 8 КБ маркера не мають, тож беремо лише вказівники з таких серій записів)
    def mdec(o):
        try:
            a, q, ma = _sai_pass(r, o)
            b, q, mb = _sai_pass(r, q)
        except IndexError:
            return None
        return (len(a), q - o) if a and len(a) == len(b) and (o & 0x7FFF) + q - o <= 0x8000 else None

    def rec_ok(t):
        return all(at(t + 3 * j) is not None for j in range(7))
    lvl = {}
    p = 0
    while p < n - 0x6A * 4:
        if rec_ok(p) and rec_ok(p + 0x6A) and rec_ok(p + 0xD4) and rec_ok(p + 0x13E):
            t = p
            sl = []
            while t + 21 <= n and rec_ok(t) and all(mdec(at(t + 3 * j)) for j in range(7)):
                sl.append(t)
                t += 0x6A
            if len(sl) >= 4:
                for t in sl:
                    for j in range(7):
                        lvl.setdefault(at(t + 3 * j), []).append(t + 3 * j)
                p = t
                continue
        p += 1
    for o in sorted(lvl):
        x = sai_mark_decode(r, o, False)
        if x and not any(s_ < o + x[1] and o < e_ for s_, e_ in cov):
            res[o] = [o, len(x[0]), x[1], 'saim', {'refs': sorted(lvl[o]), 'n': len(x[0])}]
            cov.append((o, o + x[1]))
    marks = []
    import bisect
    mk = [m.start() for m in _re.finditer(rb'\x81\xaa', r)]
    for o, ps in ptr.items():
        k = bisect.bisect_left(mk, o)
        if k >= len(mk) or mk[k] - o > 0x1300:
            continue                       # маркер має бути не далі, ніж займає один прохід
        x = sai_mark_decode(r, o)
        if x and len(x[0]) >= 128 and (o & 0x7FFF) + x[1] <= 0x8000:
            marks.append((o, x, ps))
    marks.sort(key=lambda t: (-len(t[2]), t[0]))
    for o, x, ps in marks:
        if any(s_ < o + x[1] and o < e_ for s_, e_ in cov):
            continue
        res[o] = [o, len(x[0]), x[1], 'saim', {'refs': sorted(ps), 'n': len(x[0])}]
        cov.append((o, o + x[1]))
    for o in sorted(units):
        if any(s_ < ends[o] and o < e_ for s_, e_ in cov):
            continue
        x = sbt_unit_decode(r, o)
        res[o] = [o, len(x[0]), x[1], 'saiu', {'refs': sorted(units[o])}]
        cov.append((o, o + x[1]))
    # інші вказівники на ті самі блоки в списках (поруч із вказівником на інший знайдений блок)
    import bisect as _bs
    spans = sorted((o, o + e[2]) for o, e in res.items())
    starts = [a for a, _b in spans]

    def inside(p):
        k = _bs.bisect_right(starts, p + 2) - 1
        return k >= 0 and spans[k][0] <= p + 2 and p < spans[k][1]
    for o, e in res.items():
        refs = set(e[4]['refs'])
        for p in ptr.get(o, ()):
            if p not in refs and (at(p - 3) in res or at(p + 3) in res) and not inside(p):
                refs.add(p)
        e[4]['refs'] = sorted(refs)
    return [res[o] for o in sorted(res)]


def _sai_pass(r, q):
    out = []
    while len(out) < 0x1000:
        m = r[q]
        q += 1
        if m == 0x81 and r[q] == 0xAA:
            return out, q + 2, True
        prev = 0
        for _k in range(8):
            if m & 0x80:
                prev = r[q]
                q += 1
            out.append(prev)
            m = (m << 1) & 0xFF
    return out, q, False


def sai_mark_decode(r, o, need_mark=True):
    """'saim': як 'sbtm', але прохід закінчується й без маркера на 4096 байтах."""
    try:
        a, q, ma = _sai_pass(r, o)
        b, q, mb = _sai_pass(r, q)
        if len(a) != len(b) or not a or (need_mark and not (ma or mb)):
            return None
        buf = bytearray(2 * len(a))
        buf[0::2] = bytes(a)
        buf[1::2] = bytes(b)
        return bytes(buf), q - o
    except IndexError:
        return None


def sai_mark_encode(data, meta):
    d = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(d) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (межу задає код гри).' % n)
    if not d or len(d) % 16:
        raise ValueError('Розмір даних має бути кратний 16 байтам.')
    out = bytearray()
    for half in (0, 1):
        out += _sbt_enc_groups(list(d[half::2]), True)
        if len(d) // 2 < 0x1000:
            out += b'\x81\xaa\x00'           # маркер: гра пропускає ще один байт після AA
    return bytes(out)


class SaiFmt(SbtFmt):
    """Super Adventure Island: адреси — у списках (LoROM); блок можна переносити в межах банку 32 КБ."""

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return pack(data, e[3], e[4])

    def target_problem(self, dlg, tgt):
        if tgt >= len(dlg.app.rom) or tgt >= 0x3F0000:
            return ('Адреса за межами ROM.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if (tgt & 0x7FFF) + len(blob) > 0x8000:
            return ('Не поміщається в банк', 'Блок має вміститися в один банк 32 КБ (до зсуву 0x%X).'
                    % ((tgt | 0x7FFF) + 1))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = 0x8000 | (target & 0x7FFF)
        k = 0
        for p in (entry[4] or {}).get('refs', ()):
            if p in ptrs:
                b = (app.rom[p + 2] & 0x80) | (target >> 15)
                app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8, b))
                k += 1
        return k

    def reprobe(self, app, e):
        x = sbt_unit_decode(app.rom, e[0]) if e[3] == 'saiu' else sai_mark_decode(app.rom, e[0], False)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sbt_unit_decode(app.rom, target) if entry[3] == 'saiu' else sai_mark_decode(app.rom, target, False)
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []



# =====================================================================
#  Bonk's Adventure (GB): тайли блоками по 256 байтів; у кожному блоці дві площини по 128 байтів
#  (гра пише через байт). Площина — команди c: 0 — кінець площини; c & $3F — кількість n,
#  c & $C0: 00 — n байтів як є, 40 — n нулів, 80 — n байтів $FF, C0 — наступний байт n разів.
#  Таблиця наборів: по 6 байтів [банк][к-сть блоків][ціль у VRAM][адреса]; Rozpack переписує банк і адресу.
# =====================================================================
_BK_TAB = _re.compile(rb'\x21(..)\x19\x19\x19\x2a\xdf\x46\x23\x5e\x23\x56\x23\x2a\x66\x6f\xcd', _re.S)


def _bk_plane(r, q):
    out = bytearray()
    while True:
        c = r[q]
        q += 1
        if c == 0:
            return out, q
        n, t = c & 0x3F, c & 0xC0
        if not n:
            return None
        if t == 0:
            out += r[q:q + n]
            q += n
        elif t == 0x40:
            out += bytes(n)
        elif t == 0x80:
            out += b'\xff' * n
        else:
            out += bytes((r[q],)) * n
            q += 1
        if len(out) > 128:
            return None


def bk_decode(r, o, nb):
    q = o
    out = bytearray()
    try:
        for _ in range(nb):
            blk = bytearray(256)
            for p in (0, 1):
                x = _bk_plane(r, q)
                if not x or len(x[0]) != 128:
                    return None
                blk[p::2] = bytes(x[0])
                q = x[1]
            out += blk
    except IndexError:
        return None
    return bytes(out), q - o


def _bk_plane_enc(v):
    n = len(v)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best, h = INF, None
        L = 1
        while L <= 63 and i + L <= n:
            c = 1 + L + cost[i + L]
            if c < best:
                best, h = c, ('l', L)
            L += 1
        L = 1
        while L <= 63 and i + L <= n and v[i + L - 1] == v[i]:
            c = (1 if v[i] in (0, 0xFF) else 2) + cost[i + L]
            if c < best:
                best, h = c, ('r', L)
            L += 1
        cost[i], how[i] = best, h
    out = bytearray()
    i = 0
    while i < n:
        k, L = how[i]
        if k == 'l':
            out.append(L)
            out += v[i:i + L]
        elif v[i] == 0:
            out.append(0x40 | L)
        elif v[i] == 0xFF:
            out.append(0x80 | L)
        else:
            out += bytes((0xC0 | L, v[i]))
        i += L
    out.append(0)
    return out


def bk_encode(data):
    d = bytes(data)
    if not d or len(d) % 256:
        raise ValueError('Розмір тайлів має бути кратний 256 байтам (по 16 тайлів).')
    out = bytearray()
    for k in range(0, len(d), 256):
        blk = d[k:k + 256]
        out += _bk_plane_enc(blk[0::2]) + _bk_plane_enc(blk[1::2])
    return bytes(out)


def bk_scan(rom):
    r = bytes(rom)
    nb = len(r) // 0x4000
    res = {}
    for m in _BK_TAB.finditer(r, 0, 0x4000):
        t = int.from_bytes(m[1], 'little')
        if t >= 0x4000:
            continue
        while t + 6 <= 0x4000:
            bk, cnt, dl, dh, sl, sh = r[t:t + 6]
            a = sl | sh << 8
            if not (0 < bk < nb and 0x4000 <= a < 0x8000 and 0 < cnt <= 0x20 and 0x80 <= dh < 0xA0):
                break
            o = bk * 0x4000 + a - 0x4000
            x = bk_decode(r, o, cnt)
            if not x or (o + x[1] - 1) // 0x4000 != bk:
                break
            e = res.setdefault(o, [o, len(x[0]), x[1], 'bkrl', {'n': len(x[0]), 'refs': ()}])
            e[4]['refs'] += (t,)
            t += 6
    out = []
    last = 0
    for o in sorted(res):
        if o >= last:
            out.append(res[o])
            last = o + res[o][2]
    return out


class BkFmt(Fmt):
    """Набір тайлів можна перенести в будь-який банк — Rozpack перепише банк і адресу в таблиці наборів.
    Кількість тайлів задає таблиця: дані мають бути тієї самої довжини."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x200000, '2 МБ (MBC1)'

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

    def _problem(self, dlg, tgt, n):
        e = dlg.entry
        if tgt == e[0]:
            return None
        bk = tgt // 0x4000
        if bk == 0 or (tgt + n - 1) // 0x4000 != bk:
            return 'Набір має лежати в одному банку, 1 і далі.'
        if bk in (0x20, 0x40, 0x60):
            return 'MBC1 не вмикає банки $20, $40 і $60.'
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий набір: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt, len(dlg.blob()))
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt, len(blob))
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал. Вставте набір у вільне місце.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p] = target >> 14
            app.rom[p + 4] = a & 0xFF
            app.rom[p + 5] = a >> 8
        return len(ptrs)

    def reprobe(self, app, e):
        x = bk_decode(app.rom, e[0], e[1] // 256)
        return [e[0], len(x[0]), x[1], 'bkrl', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = bk_decode(app.rom, target, entry[1] // 256)
        if not x:
            return []
        m = dict(entry[4] or {})
        if ptrs:
            m['refs'] = tuple(ptrs)
        return [[target, len(x[0]), x[1], 'bkrl', m]]


# =====================================================================
#  Bonk's Revenge (GB): тайли з масками рядків. На тайл — 2 байти масок (площина 0 і 1); біт k маски
#  (молодший першим) = 1 — новий байт рядка, 0 — повтор попереднього (до першого — сама маска).
#  Списки завантаження: записи [банк][адреса][ціль у VRAM][к-сть тайлів], $FF — кінець списку.
# =====================================================================
_BM_DEC = bytes.fromhex('1ae0d0131ae0d1130e08f0d047e5cb0830021a13772323')


def bm_decode(r, o, n):
    q = o
    out = bytearray()
    try:
        for _ in range(n):
            m0, m1 = r[q], r[q + 1]
            q += 2
            t = bytearray(16)
            for p, m in ((0, m0), (1, m1)):
                a = m
                for k in range(8):
                    if m >> k & 1:
                        a = r[q]
                        q += 1
                    t[2 * k + p] = a
            out += t
    except IndexError:
        return None
    return bytes(out), q - o


def bm_encode(data):
    d = bytes(data)
    if not d or len(d) % 16:
        raise ValueError('Розмір тайлів має бути кратний 16 байтам.')
    out = bytearray()
    for k in range(0, len(d), 16):
        t = d[k:k + 16]
        best = None
        rows = []
        masks = []
        for p in (0, 1):
            v = t[p::2]
            # маска впливає і на перший «попередній» байт: шукаємо маску з найменшою кількістю нових байтів
            cand = None
            for m in range(256):
                a = m
                ok = True
                cnt = 0
                for kk in range(8):
                    if m >> kk & 1:
                        a = v[kk]
                        cnt += 1
                    elif v[kk] != a:
                        ok = False
                        break
                if ok and (cand is None or cnt < cand[1]):
                    cand = (m, cnt)
            m = cand[0]
            masks.append(m)
            rows.append(bytes(v[kk] for kk in range(8) if m >> kk & 1))
        out += bytes(masks) + rows[0] + rows[1]
    return bytes(out)


def bm_scan(rom):
    r = bytes(rom)
    if r.find(_BM_DEC, 0, 0x4000) < 0:
        return []
    nb = len(r) // 0x4000

    def rec(p):
        if p < 0 or p + 6 > len(r):
            return None
        bk, sl, sh, dl, dh, c = r[p:p + 6]
        a, dd = sl | sh << 8, dl | dh << 8
        return (bk, a, c) if 0 < bk < nb and 0x4000 <= a < 0x8000 and 0x8000 <= dd < 0xA000 and c else None
    S = {}
    for p in range(1, len(r) - 7):
        if r[p - 1] != 0xFF and rec(p - 6):
            continue
        q, k = p, 0
        while rec(q) and k < 32:
            q += 6
            k += 1
        if not k or r[q] != 0xFF:
            continue
        rs = [(p + 6 * i, rec(p + 6 * i)) for i in range(k)]
        xs = [bm_decode(r, bk * 0x4000 + a - 0x4000, c) for _, (bk, a, c) in rs]
        if not all(xs):
            continue
        for (pp, (bk, a, c)), x in zip(rs, xs):
            o = bk * 0x4000 + a - 0x4000
            if (o + x[1] - 1) // 0x4000 != bk:
                continue
            e = S.setdefault(o, {'n': c, 'refs': []})
            if c != e['n']:
                e['bad'] = True
            e['refs'].append(pp)
    res = []
    for o in sorted(S):
        v = S[o]
        if v.get('bad'):
            continue
        x = bm_decode(r, o, v['n'])
        res.append([o, len(x[0]), x[1], 'bkmk', {'n': len(x[0]), 'refs': tuple(sorted(set(v['refs'])))}])
    out = []
    last = 0
    for e in res:
        if e[0] >= last:
            out.append(e)
            last = e[0] + e[2]
    return out


class BmFmt(BkFmt):
    """Тайли можна перенести в будь-який банк — Rozpack перепише банк і адресу в списках завантаження.
    Кількість тайлів задає список: дані мають бути тієї самої довжини."""

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p] = target >> 14
            app.rom[p + 1] = a & 0xFF
            app.rom[p + 2] = a >> 8
        return len(ptrs)

    def reprobe(self, app, e):
        x = bm_decode(app.rom, e[0], e[1] // 16)
        return [e[0], len(x[0]), x[1], 'bkmk', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = bm_decode(app.rom, target, entry[1] // 16)
        if not x:
            return []
        m = dict(entry[4] or {})
        if ptrs:
            m['refs'] = tuple(ptrs)
        return [[target, len(x[0]), x[1], 'bkmk', m]]


# =====================================================================
#  DoReMi Fantasy (SNES, HiROM): 'hdrm'. [кількість слів (u16)] + LZSS з кільцем 256 байт (спершу нулі,
#  запис з $EF). Прапорці — старший біт першим, 1 — байт як є; 0 — копія: [позиція в кільці] і півбайта
#  довжини (2–17): дві копії поспіль ділять один байт (молодший півбайт — перша, старший — друга),
#  байт стоїть одразу після позиції першої. Розпаковувач $808F8C/$808FB5. Будь-які байти розпаковуються
#  «успішно», тож блоки шукаємо лише за посиланнями: LDA #/STA $C3–$C5 перед викликом розпаковувача,
#  блоки впритул за знайденими і таблиці 3-байтових адрес поруч зі знайденими.
# =====================================================================
_DM_GET = bytes.fromhex('a52df00bc62db227e6279225e6256bc62a1012a7228529a907852ae622d006e623d002e6240629a722e622d006e623d002e624b0d5')
_DM_CALL = (b'\x22\xfb\xa8\x80', b'\x22\x62\xa9\x80', b'\x22\xa3\xa4\x85')
_DM_INL = bytes.fromhex('a7c385c9e6c3d006e6c4d002e6c5a7c385cae6c3d006e6c4d002e6c5228c8f80')


def dm_decode(r, p, maxout=0x10000):
    n = len(r)
    if p + 2 > n:
        return None
    size = (r[p] | r[p + 1] << 8) * 2
    if not size or size > maxout:
        return None
    q = p + 2
    ring = bytearray(256)
    wp = 0xEF
    out = bytearray()
    fl = fc = half = nb = 0
    try:
        while len(out) < size:
            if not fc:
                fl = r[q]
                q += 1
                fc = 8
            fc -= 1
            bit = fl & 0x80
            fl = (fl << 1) & 0xFF
            b = r[q]
            q += 1
            if bit:
                out.append(b)
                ring[wp] = b
                wp = (wp + 1) & 255
                continue
            pos = b
            if not half:
                nb = r[q]
                q += 1
                c = (nb & 15) + 2
                half = 1
            else:
                c = (nb >> 4) + 2
                half = 0
            for _ in range(c):
                if len(out) >= size:
                    break
                v = ring[pos]
                pos = (pos + 1) & 255
                out.append(v)
                ring[wp] = v
                wp = (wp + 1) & 255
    except IndexError:
        return None
    return bytes(out), q - p


def dm_encode(data):
    d = bytes(data)
    if len(d) & 1:
        d += b'\0'
    n = len(d)
    if not 2 <= n <= 0x1FFFE:
        raise ValueError('Розмір має бути від 2 до 131070 байтів.')
    h = bytes(256) + d                 # історія: кільце спершу заповнене нулями
    B = 256
    # найдовша копія для кожної позиції (відстань 1…256, довжина 2…17); копія може перекриватися
    best = [None] * n
    pos2 = {}
    for k in range(0, B):
        pos2.setdefault(h[k:k + 2], []).append(k)
    for i in range(n):
        a = B + i
        if i:                                         # пара на a−1 (для відстані 1) — до пошуку
            lst2 = pos2.setdefault(h[a - 1:a + 1], [])
            lst2.append(a - 1)
            if len(lst2) > 64 and a - 1 - lst2[0] > 256:
                k = 0
                while a - 1 - lst2[k] > 256:
                    k += 1
                del lst2[:k]
        lst = pos2.get(h[a:a + 2])
        res = None
        if lst and i + 1 < n:
            maxl = min(17, n - i)
            bl = 1
            for j in reversed(lst):
                if a - j > 256:
                    break
                l = 2
                while l < maxl and h[j + l] == h[a + l]:
                    l += 1
                if l > bl:
                    bl = l
                    res = (l, a - j)
                    if l == maxl:
                        break
        best[i] = res
    # оптимальний розбір: байт як є — 9 біт, копія — 13 біт
    cost = [0] * (n + 1)
    ch = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        k = 0
        if best[i]:
            for l in range(2, best[i][0] + 1):
                v = cost[i + l] + 13
                if v < c:
                    c = v
                    k = l
        cost[i] = c
        ch[i] = k
    out = bytearray((n // 2) & 0xFF for _ in range(1))
    out.append((n // 2) >> 8)
    toks = []
    i = 0
    while i < n:
        l = ch[i]
        if l:
            toks.append((l, best[i][1], i))
            i += l
        else:
            toks.append((0, d[i], i))
            i += 1
    flpos = -1
    fc = 0
    nbpos = -1
    wp0 = 0xEF
    for l, v, i in toks:
        if not fc:
            flpos = len(out)
            out.append(0)
            fc = 8
        fc -= 1
        if not l:
            out[flpos] |= 1 << fc
            out.append(v)
            continue
        out.append((wp0 + i - v) & 0xFF)
        if nbpos < 0:
            nbpos = len(out)
            out.append(l - 2)
        else:
            out[nbpos] |= (l - 2) << 4
            nbpos = -1
    return bytes(out)


def dm_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_DM_GET, 0, min(len(b), 0x20000)) < 0:
        return []
    n = len(b)
    cache = {}

    def D(o):
        if o not in cache:
            cache[o] = dm_decode(b, o) if 0 <= o < n - 2 else None
        return cache[o]

    def P(q):
        return (b[q + 2] & 0x3F) << 16 | b[q + 1] << 8 | b[q]

    refs = {}
    for m in _re.finditer(rb'\xa9(.)\x85\xc3\xa9(.)\x85\xc4\xa9([\xc0-\xff])\x85\xc5', b, _re.S):
        o = (m.group(3)[0] & 0x3F) << 16 | m.group(2)[0] << 8 | m.group(1)[0]
        w = b[m.end():m.end() + 48]
        cut = w.find(b'\x85\xc3')
        if cut >= 0:
            w = w[:cut]
        if (any(w.find(c) >= 0 for c in _DM_CALL) or w.find(_DM_INL) >= 0) and D(o):
            refs.setdefault(o, set()).add(('imm', m.start() + 1))

    def good(x):
        return x and 64 <= len(x[0]) <= 0x2000 and not len(x[0]) % 32 and x[1] < len(x[0])
    blocks = set(refs)
    for _round in range(3):
        todo = sorted(blocks)
        while todo:                                    # блоки впритул
            o = todo.pop()
            e = o + D(o)[1]
            if e not in blocks and good(D(e)):
                blocks.add(e)
                todo.append(e)
        # таблиці 3-байтових адрес: щонайменше половина вказує на відомі блоки
        added = False
        for st in range(3):
            j = st
            run = []
            while j < n - 3:
                ok = b[j + 2] >= 0xC0 and P(j) < n
                if ok:
                    run.append(j)
                if not ok or j + 3 >= n - 3:
                    if len(run) >= 3:
                        kn = [q for q in run if P(q) in blocks]
                        if len(kn) * 2 >= len(run):
                            for q in run:
                                o = P(q)
                                if o not in blocks and good(D(o)):
                                    blocks.add(o)
                                    added = True
                    run = []
                j += 3
        if not added:
            break
    # перекриття: лишаємо блоки з LDA #-посиланнями
    res = []
    for o in sorted(blocks):
        x = D(o)
        if res and res[-1][0] + res[-1][2] > o:
            if o in refs and res[-1][0] not in refs:
                res[-1] = [o, len(x[0]), x[1]]
            continue
        res.append([o, len(x[0]), x[1]])
    starts = {e[0] for e in res}
    spans = [(e[0], e[0] + e[2]) for e in res]
    # адреси блоків: LDA # і точні 3-байтові вказівники поза стиснутими даними
    lo3 = {}
    for o in starts:
        lo3[bytes((o & 0xFF, o >> 8 & 0xFF, 0xC0 | o >> 16))] = o
    ptrs = {}
    import bisect
    sp0 = [a for a, _ in spans]
    for i in range(n - 2):
        o = lo3.get(b[i:i + 3])
        if o is None:
            continue
        k = bisect.bisect_right(sp0, i) - 1
        if k >= 0 and spans[k][0] <= i < spans[k][1]:
            continue
        ptrs.setdefault(o, set()).add(hdr + i)
    out = []
    for o, ln, cl in res:
        imm = sorted(hdr + q for _k, q in refs.get(o, ()))
        p3 = sorted(q for q in ptrs.get(o, ()) if not any(q - 1 <= t <= q + 8 for t in imm))
        out.append([hdr + o, ln, cl, 'hdrm', {'n': ln, 'imm': tuple(imm), 'refs': tuple(p3)}])
    return out


class DmFmt(Fmt):
    """DoReMi Fantasy: блок з відомою адресою (LDA # або таблиця) можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        m = self._m(e)
        return list(m.get('imm', ())) + list(m.get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        m = self._m(entry)
        cnt = 0
        for q in m.get('imm', ()):             # LDA #lo / STA $C3 / LDA #hi / STA $C4 / LDA #банк / STA $C5
            if q in ptrs:
                app.rom[q] = o & 0xFF
                app.rom[q + 4] = o >> 8 & 0xFF
                app.rom[q + 8] = 0xC0 | o >> 16
                cnt += 1
        for q in m.get('refs', ()):
            if q in ptrs:
                app.rom[q:q + 3] = bytes((o & 0xFF, o >> 8 & 0xFF, 0xC0 | o >> 16))
                cnt += 1
        return cnt

    def reprobe(self, app, e):
        x = dm_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'hdrm', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = dm_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._m(entry))
        if target != entry[0]:
            m['imm'] = tuple(q for q in m.get('imm', ()) if q in ptrs)
            m['refs'] = tuple(q for q in m.get('refs', ()) if q in ptrs)
        return [[target, len(x[0]), x[1], 'hdrm', m]]


# =====================================================================
#  An American Tail: Fievel Goes West (SNES, HiROM). Тайли — по площинах: для 4bpp чотири проходи
#  (площина 0 усіх тайлів, площина 1, 2, 3), для 2bpp — два. Кожен прохід — RLE: байт c; 0 — кінець
#  проходу, c < $80 — байт повторити c разів, c ≥ $80 — (256 − c) байтів як є. Довжини проходів
#  однакові (8 байтів на тайл). Розпаковувачі пишуть одразу у VRAM ($2118/$2119): 4bpp і 2bpp —
#  дві підпрограми банку 0 (php / rep #$10 / sep #$20 / ldy #0 / lda $02 / sta $2116).
#  Адреси: таблиця рівнів (записи з 3-байтових [lo hi банк], поля читає код bd tt tt 85 00 bd … 48 ab
#  перед jsl на розпаковувач) і безпосередні значення в коді (lda #lo / sta $00, lda #hi / sta $01,
#  lda #банк / pha / plb перед jsl). Обидва види вказівників переписуються, тож блок можна переносити.
# =====================================================================
_FV_ENT = _re.compile(rb'\x08\xc2\x10\xe2\x20\xa0\x00\x00\xa5\x02\x8f\x16\x21\x00')
_FV_LOOP = b'\xb1\x00\xc8\x09\x00\xf0\x07'
_FV_SUB = bytes.fromhex('302cb100c88508c609304d8f182100060a90f4260a')
_FV_TAB = _re.compile(rb'\xbd(..)\x85\x00\xbd(..)\x85\x01\xbd(..)\x48\xab(?:\x05\x00\x05\x01\xf0.)?$', _re.S)


def fv_pass(r, q, lim=0x8000):
    out = bytearray()
    n = len(r)
    while True:
        if q >= n:
            return None
        c = r[q]
        q += 1
        if c == 0:
            return out, q
        if c & 0x80:
            k = 256 - c
            if q + k > n:
                return None
            out += r[q:q + k]
            q += k
        else:
            if q >= n:
                return None
            out += bytes((r[q],)) * c
            q += 1
        if len(out) > lim:
            return None


def fv_decode(r, p, npl):
    """(тайли SNES, кінець потоку) або None: npl проходів однакової довжини, кратної 8."""
    ps = []
    q = p
    for _ in range(npl):
        x = fv_pass(r, q)
        if x is None:
            return None
        ps.append(x[0])
        q = x[1]
    m = len(ps[0])
    if not m or m % 8 or any(len(x) != m for x in ps):
        return None
    out = bytearray()
    for t in range(0, m, 8):
        for k in range(0, npl, 2):
            a, b = ps[k], ps[k + 1]
            for y in range(t, t + 8):
                out.append(a[y])
                out.append(b[y])
    return bytes(out), q


def _fv_rle(d):
    n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]:
            run[i] = run[i + 1] + 1
    for i in range(n - 1, -1, -1):
        best, bh = INF, None
        for kk in range(2, min(run[i], 127) + 1):
            c = 2 + cost[i + kk]
            if c < best:
                best, bh = c, (0, kk)
        for k in range(1, min(128, n - i) + 1):
            c = 1 + k + cost[i + k]
            if c < best:
                best, bh = c, (1, k)
        cost[i], how[i] = best, bh
    out = bytearray()
    i = 0
    while i < n:
        t, k = how[i]
        if t == 0:
            out += bytes((k, d[i]))
        else:
            out.append(256 - k)
            out += d[i:i + k]
        i += k
    out.append(0)
    return out


def fv_encode(data, npl):
    d = bytes(data)
    tb = 8 * npl
    if not d or len(d) % tb:
        raise ValueError('Розмір має бути кратним %d байтам (тайли %dbpp).' % (tb, npl))
    nt = len(d) // tb
    ps = [bytearray() for _ in range(npl)]
    for t in range(nt):
        b = t * tb
        for k in range(0, npl, 2):
            for y in range(8):
                ps[k].append(d[b + k * 8 + 2 * y])
                ps[k + 1].append(d[b + k * 8 + 2 * y + 1])
    out = bytearray()
    for x in ps:
        out += _fv_rle(bytes(x))
    return bytes(out)


def _fv_off(a, b):
    return ((b & 0x3F) << 16) | a


def fv_scan(rom):
    r = bytes(rom)
    if r.find(_FV_SUB) < 0:
        return []
    ents = {}
    for m in _FV_ENT.finditer(r, 0, 0x10000):
        p = m.start()
        e = r.find(b'\x6b', p, p + 0x400)
        k = r.count(_FV_LOOP, p, e) if e > 0 else 0
        if k in (2, 4):
            ents[p] = k
    if not ents:
        return []
    calls = [bytes((0x22, ep & 0xFF, ep >> 8)) for ep in ents]
    blocks = {}

    def add(off, npl, ref):
        b = blocks.setdefault(off, [npl, []])
        b[0] = max(b[0], npl)
        if ref not in b[1]:
            b[1].append(ref)

    slots = []
    for ep, npl in ents.items():
        for m in _re.finditer(_re.escape(bytes((0x22, ep & 0xFF, ep >> 8))) + rb'[\x00\x80\xc0]', r):
            c = m.start()
            w = r[max(0, c - 40):c]
            k = max(w.rfind(x) for x in calls)
            if k >= 0:
                w = w[k + 4:]
            base = c - len(w)
            t = _FV_TAB.search(w)
            if t:
                slots.append(((c & 0xFF0000) | (w[t.start() + 1] | w[t.start() + 2] << 8), npl))
                continue
            lo = hi = bk = None
            for mm in _re.finditer(rb'\xa9.\x85\x00', w, _re.S):
                lo = base + mm.start() + 1
            for mm in _re.finditer(rb'\xa9.\x85\x01', w, _re.S):
                hi = base + mm.start() + 1
            for mm in _re.finditer(rb'\xa9.\x48\xab', w, _re.S):
                bk = base + mm.start() + 1
            if lo is None or hi is None:
                continue
            a = r[lo] | r[hi] << 8
            if a < 0x8000 and (bk is None or r[bk] < 0x40):
                continue
            off = _fv_off(a, r[bk] if bk is not None else c >> 16)
            if fv_decode(r, off, npl):
                add(off, npl, ('imm', lo, hi, bk))
    if slots:
        slots = sorted(set(slots))
        b0 = slots[0][0]

        def rec_ok(rb):
            ok = 0
            for a, npl in slots:
                p = rb + a - b0
                if p + 3 > len(r):
                    return False
                if r[p:p + 3] == b'\0\0\0':
                    continue
                if not fv_decode(r, _fv_off(r[p] | r[p + 1] << 8, r[p + 2]), npl):
                    return False
                ok += 1
            return ok > 0

        span = slots[-1][0] - b0 + 3
        stride = next((s for s in range(span, 0x400) if rec_ok(b0 + s) and rec_ok(b0 + 2 * s)), None)
        k = 0
        while rec_ok(b0 + k * (stride or 0)):
            for a, npl in slots:
                p = b0 + k * (stride or 0) + a - b0
                if r[p:p + 3] != b'\0\0\0':
                    add(_fv_off(r[p] | r[p + 1] << 8, r[p + 2]), npl, ('tab', p))
            k += 1
            if not stride:
                break
    out = []
    for off in sorted(blocks):
        npl, refs = blocks[off]
        x = fv_decode(r, off, npl)
        out.append([off, len(x[0]), x[1] - off, 'hprl', {'np': npl, 'refs': tuple(refs)}])
    return out


class FvFmt(Fmt):
    """Fievel Goes West: тайли по площинах; адреси — у таблиці рівнів і в коді, блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [x[1] for x in e[4]['refs']]

    def dialog_pointers(self, dlg):
        return [x[1] for x in dlg.entry[4]['refs']]

    def pack_for(self, rom, e, data):
        return fv_encode(data, e[4]['np'])

    @staticmethod
    def _low(rom, e):
        """Чи котрийсь вказівник задає банк $00–$3F (або банк бере з коду): тоді блок має лежати в
        $8000–$FFFF одного банку — у нижній половині там не ROM, а банк даних гра лишає й для свого коду."""
        return any(x[0] == 'imm' and x[3] is None or rom[x[1] + 2 if x[0] == 'tab' else x[3]] < 0x40
                   for x in e[4]['refs'])

    def bank_size(self, dlg):
        return 0x8000 if self._low(dlg.app.rom, dlg.entry) else 0

    def target_problem(self, dlg, tgt):
        e = dlg.entry
        if any(x[0] == 'imm' and x[3] is None for x in e[4]['refs']) and tgt >> 16 != e[0] >> 16:
            return ('Банк цього блоку задано кодом гри: блок має лишитися в банку 0x%02X.' % (0xC0 | e[0] >> 16), True)
        if self._low(dlg.app.rom, e):
            if tgt & 0xFFFF < 0x8000:
                return ('Блок має лежати в другій половині банку (зсуви 0x..8000–0x..FFFF).', True)
            if tgt >= 0x400000:
                return ('Блок має лежати в перших 4 МБ ROM.', True)
        if tgt >= len(dlg.app.rom):
            return ('Адреса за межами ROM.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if self._low(dlg.app.rom, dlg.entry) and (tgt & 0xFFFF) + len(blob) > 0x10000:
            return ('Не поміщається в банк', 'Блок має вміститися в межах одного банку (до зсуву 0x%X).'
                    % ((tgt | 0xFFFF) + 1))
        return None

    def repoint(self, app, entry, target, ptrs):
        rom = app.rom
        a = target & 0xFFFF
        n = 0
        for x in entry[4]['refs']:
            if x[1] not in ptrs:
                continue
            bp = x[1] + 2 if x[0] == 'tab' else x[3]
            if x[0] == 'tab':
                rom[x[1]] = a & 0xFF
                rom[x[1] + 1] = a >> 8
            else:
                rom[x[1]] = a & 0xFF
                rom[x[2]] = a >> 8
            if bp is not None:
                ob = rom[bp]
                rom[bp] = (target >> 16) if ob < 0x40 else (ob & 0xC0) | (target >> 16)
            n += 1
        return n

    def reprobe(self, app, e):
        x = fv_decode(app.rom, e[0], e[4]['np'])
        return [e[0], len(x[0]), x[1] - e[0], 'hprl', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = fv_decode(app.rom, target, entry[4]['np'])
        return [[target, len(x[0]), x[1] - target, 'hprl', entry[4]]] if x else []




# =====================================================================
#  Mega Drive: Mega Bomberman. Ресурси в 4 таблицях записів по 6 байтів: [адреса (u32, біт 31 — формат)]
#  [кількість слів]; список таблиць іде за кодом move.l tab(pc,d0.w),$9302. Розпаковані слова гра
#  бере по одному, тож кінця в потоці немає — розмір із запису.
#  Біт 31 = 0: LZSS бітовим потоком (старший біт першим): 1 + 8 біт — байт як є; 0 + 8 біт позиції в кільці
#  256 байт (спочатку нулі, запис з $EF) + 4 біти (довжина − 2).
#  Біт 31 = 1: групи по 16 байтів: байт-маска для парних байтів (старший біт першим: 1 — повторити
#  попередній парний байт, 0 — новий байт із потоку), за ним нові байти; так само для непарних.
# =====================================================================
from bisect import bisect_right as _bisect_right
_MB_TABS = _re.compile(rb'\x42\x40\x10\x1c\xd0\x40\xd0\x40\x21\xfb\x00\x06..\x60.', _re.S)
_MB_BITS = bytes.fromhex('424010389318d04053389319')


def mbz_decode(r, p, n):
    ring = bytearray(256)
    w = 0xEF
    out = bytearray()
    q = p
    b = k = 0
    try:
        def bits(c):
            nonlocal q, b, k
            v = 0
            for _ in range(c):
                if not k:
                    b = r[q]
                    q += 1
                    k = 8
                v = (v << 1) | (b >> 7)
                b = (b << 1) & 255
                k -= 1
            return v
        while len(out) < n:
            if bits(1):
                c = bits(8)
                ring[w] = c
                w = (w + 1) & 255
                out.append(c)
            else:
                pos = bits(8)
                L = bits(4) + 2
                for _ in range(L):
                    if len(out) >= n:
                        break
                    c = ring[pos]
                    pos = (pos + 1) & 255
                    ring[w] = c
                    w = (w + 1) & 255
                    out.append(c)
    except IndexError:
        return None
    return bytes(out), q - p


def mbz_encode(data):
    """Оптимальний розбір: історія — 256 нулів кільця перед даними, відстань 1–256 (позиція = запис − відстань)."""
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    H = bytes(256) + d
    N = len(H)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 0
    # кандидати збігів: для кожної позиції — найдовший збіг для кожної відстані (перебір вікна через словник пар)
    pos2 = {}
    best = [None] * n
    for i in range(N):
        if i >= 256:
            j = i - 256
            bl, bd = 0, 0
            mxl = min(17, n - j)
            if mxl >= 2:
                for s in pos2.get(H[i:i + 2], ()):
                    D = i - s
                    if D > 256:
                        continue
                    L = 2
                    while L < mxl and H[s + L] == H[i + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, D
                        if L == mxl:
                            break
            best[j] = (bl, bd)
        if i + 1 < N:
            lst = pos2.setdefault(H[i:i + 2], [])
            lst.insert(0, i)
            while lst and i - lst[-1] >= 256:
                lst.pop()
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        bc = None
        bl, bd = best[i]
        for L in range(2, bl + 1):
            cc = 13 + cost[i + L]
            if cc < c:
                c, bc = cc, (L, bd)
        cost[i] = c
        ch[i] = bc
    out = bytearray()
    acc = nb = 0

    def put(v, k):
        nonlocal acc, nb
        acc = (acc << k) | v
        nb += k
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 255)
        acc &= (1 << nb) - 1
    i = 0
    w = 0xEF
    while i < n:
        t = ch[i]
        if t is None:
            put(1, 1)
            put(d[i], 8)
            i += 1
            w = (w + 1) & 255
        else:
            L, D = t
            put(0, 1)
            put((w - D) & 255, 8)
            put(L - 2, 4)
            i += L
            w = (w + L) & 255
    if nb:
        put(0, 8 - nb)
    return bytes(out)


def mbm_decode(r, p, n):
    out = bytearray()
    q = p
    pe = po = 0
    try:
        while len(out) < n:
            g = bytearray(16)
            m = r[q]
            q += 1
            for k in range(0, 16, 2):
                if not m & 0x80:
                    pe = r[q]
                    q += 1
                m = (m << 1) & 255
                g[k] = pe
            m = r[q]
            q += 1
            for k in range(1, 16, 2):
                if not m & 0x80:
                    po = r[q]
                    q += 1
                m = (m << 1) & 255
                g[k] = po
            out += g
    except IndexError:
        return None
    return bytes(out[:n]), q - p


def mbm_encode(data):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    d = bytearray(d)
    while len(d) % 16:                      # останню групу добиваємо повторами (гра їх не бере)
        d.append(d[-2] if len(d) >= 2 else 0)
    out = bytearray()
    pe = po = 0
    for g in range(0, len(d), 16):
        for par in (0, 1):
            prev = pe if par == 0 else po
            m = 0
            nb = bytearray()
            for k in range(8):
                v = d[g + 2 * k + par]
                m <<= 1
                if v == prev:
                    m |= 1
                else:
                    nb.append(v)
                    prev = v
            out.append(m)
            out += nb
            if par == 0:
                pe = prev
            else:
                po = prev
    return bytes(out)


def mb_tables(rom):
    r = bytes(rom)
    if r.find(_MB_BITS) < 0:
        return []
    m = _MB_TABS.search(r)
    if not m:
        return []
    tabs = []
    q = m.end()
    while q + 4 <= len(r):
        t = int.from_bytes(r[q:q + 4], 'big')
        if not 0x200 <= t < len(r) - 6 or t & 1:
            break
        tabs.append(t)
        q += 4
    return tabs


def mb_scan(rom):
    r = bytes(rom)
    tabs = mb_tables(r)
    if not tabs:
        return []
    found = {}
    for t in tabs:
        i = t
        while i + 6 <= len(r):
            a = int.from_bytes(r[i:i + 4], 'big')
            w = int.from_bytes(r[i + 4:i + 6], 'big')
            md = a >> 31
            if a & 0x7F000000:
                break
            a &= 0xFFFFFF
            if a < 0x200 or a >= len(r) or not 0 < w <= 0x8000:
                break
            key = (a, md)
            if key in found:
                found[key][1].append(i)
                found[key][2] = max(found[key][2], w)
            else:
                found[key] = [a, [i], w]
            i += 6
    res = []
    starts = sorted(a for a, md in found) + [len(r)]
    for (a, md), (_, refs, w) in sorted(found.items()):
        nxt = starts[_bisect_right(starts, a)]
        dec = mbm_decode if md else mbz_decode
        # кількість слів — для тайлів; для карт тайлів у ній ширина й висота (байти). Стиснений потік
        # закінчується рівно перед наступним ресурсом (або далі лише $FF — місце після вставки);
        # інакше це дані, які гра читає як є (блоки 2×2, палітри), або спільні з іншим ресурсом
        best = None
        for n in (2 * w, 2 * (w >> 8) * (w & 255)):
            x = dec(r, a, n) if n else None
            if not x:
                continue
            end = a + x[1]
            if end > nxt or (nxt - end > 1 and r[end:nxt - 1].count(0xFF) != nxt - 1 - end):
                continue
            if best is None or end < best[0]:
                best = (end, n, x)
        if best is None:
            continue
        _, n, x = best
        res.append([a, len(x[0]), x[1], 'mbm' if md else 'mbz', {'refs': refs, 'n': n, 'room': nxt - a}])
    return res


class MbFmt(Fmt):
    """Mega Bomberman: адреса — у таблиці ресурсів (біт формату зберігається), розмір — рівно як був."""
    MD_LIMIT = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0) if entry[4].get('room', 0) < entry[2] + 64 else 0)

    def pack_for(self, rom, e, data):
        n = e[4]['n']
        if len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів (стільки слів записано в таблиці гри).' % n)
        return mbm_encode(data) if e[3] == 'mbm' else mbz_encode(data)

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                v = int.from_bytes(app.rom[p:p + 4], 'big')
                struct.pack_into('>I', app.rom, p, (v & 0x80000000) | target)
                k += 1
        if k == len(entry[4]['refs']) and target != entry[0]:
            self._wipe_old(app, entry)
        return k

    def _wipe_old(self, app, entry):
        """Старе місце перенесеного блоку заповнюємо $FF (так сусідній блок і далі видно як стиснений),
        якщо жоден інший запис таблиць не читає звідти (у грі є ресурси зі спільними даними)."""
        r = app.rom
        a0, a1 = entry[0], entry[0] + entry[2]
        for t in mb_tables(r):
            i = t
            while i + 6 <= len(r):
                a = int.from_bytes(r[i:i + 4], 'big')
                w = int.from_bytes(r[i + 4:i + 6], 'big')
                if a & 0x7F000000 or (a & 0xFFFFFF) >= len(r) or not 0 < w <= 0x8000:
                    break
                md = a >> 31
                a &= 0xFFFFFF
                if a < a1 and a != a0:
                    x = (mbm_decode if md else mbz_decode)(bytes(r[a:min(len(r), a + 0x20000)]), 0, 2 * w)
                    if x is None or a + x[1] > a0:
                        return
                i += 6
        r[a0:a1] = b'\xff' * (a1 - a0)

    def reprobe(self, app, e):
        x = (mbm_decode if e[3] == 'mbm' else mbz_decode)(bytes(app.rom), e[0], e[4]['n'])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = (mbm_decode if entry[3] == 'mbm' else mbz_decode)(bytes(app.rom), target, entry[4]['n'])
        if not x:
            return []
        m = dict(entry[4])
        m.pop('room', None)
        return [[target, len(x[0]), x[1], entry[3], m]]


def detect(rom, platform):
    r = bytes(rom)
    if platform == 'md':
        return r.find(_MB_BITS) >= 0
    if platform == 'snes':
        return (_SB_GET.search(r, 0, 0x10000) is not None or _HS_DEC.search(r) is not None or _SBT_DEC.search(r) is not None
                or r.find(_DM_GET, 0, 0x20200) >= 0 or r.find(_FV_SUB) >= 0
                or r.find(_SAI_DEC) >= 0)
    return platform == 'gb' and (_map_table(r) is not None or r.find(_SGB_SIG) >= 0 or r.find(_FX_SIG) >= 0
                                 or _BK_TAB.search(r, 0, 0x4000) is not None or r.find(_BM_DEC, 0, 0x4000) >= 0)


def scan_tables(rom, platform):
    if platform == 'md':
        return mb_scan(rom)
    if platform == 'snes':
        return (sb_scan(rom) or sb3_scan(rom)) + hs_scan(rom) + sbt_scan(rom) + dm_scan(rom) + fv_scan(rom) + sai_scan(rom)
    if platform != 'gb':
        return []
    fx = fx_scan(rom)
    # той самий формат масок рядків, що й 'fxtl' (Felix, Bomberman GB 3): списки Bonk's Revenge — лише якщо 'fxtl' не знайшлося
    return tcg_scan(rom) + fx + bk_scan(rom) + ([] if fx else bm_scan(rom))


def scan_full(rom, platform, opt):
    return []


def _size_of(rom, e):
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
    return m.get('n', e[1])


def unpack(rom, e):
    if e[3] in ('mbz', 'mbm'):
        return (mbm_decode if e[3] == 'mbm' else mbz_decode)(bytes(rom), e[0], e[4]['n'])
    if e[3] == 'saiu':
        return sbt_unit_decode(rom, e[0])
    if e[3] == 'saim':
        return sai_mark_decode(rom, e[0], False)
    if e[3] == 'hprl':
        x = fv_decode(bytes(rom), e[0], e[4]['np'])
        return (x[0], x[1] - e[0]) if x else None
    if e[3] == 'hdrm':
        return dm_decode(rom, e[0])
    if e[3] == 'bkrl':
        return bk_decode(rom, e[0], e[1] // 256)
    if e[3] == 'bkmk':
        return bm_decode(rom, e[0], e[1] // 16)
    if e[3] == 'sbtu':
        return sbt_unit_decode(rom, e[0])
    if e[3] == 'sbtm':
        return sbt_mark_decode(rom, e[0])
    if e[3] == 'hslz':
        return hs_decode(rom, e[0])
    if e[3] == 'sbrl':
        return sb_decode(rom, e[0], e[1])
    if e[3] == 'sbch':
        return sbch_decode(rom, e[0])
    if e[3] == 'fxtl':
        r = fx_decode(rom, e[0], _size_of(rom, e) // 16)
        return (r[0], r[1] - e[0]) if r else None
    r = tcg_decode(rom, e[0], _size_of(rom, e))
    return (r[0], r[1] - e[0]) if r else None


def pack(data, kind, meta):
    if kind == 'mbz':
        return mbz_encode(data)
    if kind == 'mbm':
        return mbm_encode(data)
    if kind == 'saiu':
        return sbt_unit_encode(data)
    if kind == 'saim':
        return sai_mark_encode(data, meta)
    if kind == 'hprl':
        return fv_encode(data, (meta or {}).get('np', 4))
    if kind == 'hdrm':
        nn = (meta or {}).get('n')
        if nn is not None and len(data) != nn:
            raise ValueError('Розмір має бути рівно %d байтів (стільки чекає гра).' % nn)
        return dm_encode(data)
    if kind == 'hslz':
        return hs_encode(data)
    if kind == 'sbtu':
        return sbt_unit_encode(data)
    if kind == 'sbtm':
        return sbt_mark_encode(data, meta)
    if kind == 'sbch':
        return sbch_encode(data, meta)
    d = bytes(data)
    n = meta.get('n') if isinstance(meta, dict) else None
    if n:
        d = d[:n] + bytes(max(0, n - len(d)))   # розмір задає гра: доповнюємо нулями або обрізаємо
    if not d:
        raise ValueError('Порожні дані.')
    if kind == 'bkrl':
        return bk_encode(d)
    if kind == 'bkmk':
        return bm_encode(d)
    if kind == 'sbrl':
        return sb_encode(d)
    return fx_encode(d) if kind == 'fxtl' else tcg_encode(d)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('saiu', 'saim'):
        return None
    if kind == 'hprl':
        return None
    if kind == 'hdrm':
        return None
    if kind in ('sbtu', 'sbtm'):
        x = (sbt_unit_decode if kind == 'sbtu' else sbt_mark_decode)(rom, off)
        return (len(x[0]), x[1]) if x else None
    if kind == 'hslz':
        x = hs_decode(rom, off)
        return (len(x[0]), x[1]) if x else None
    if kind == 'sbrl':
        return None
    if kind == 'tcgmap' and off >= 5:
        w, h, _l, _h, cgb = rom[off - 5:off]
        n = w * h * (2 if cgb else 1)
    elif kind == 'tcgsgb' and off >= 2:
        n = rom[off - 2] | rom[off - 1] << 8
    else:
        return None
    if not n or n > max_size:
        return None
    r = tcg_decode(rom, off, n)
    return (n, r[1] - off) if r else None


BEHAVIORS = {'tcgmap': TcgFmt, 'tcgprm': TcgFmt, 'tcgsgb': TcgFmt, 'fxtl': FxFmt, 'sbrl': SbFmt, 'hslz': HsFmt, 'sbtu': SbtFmt, 'sbtm': SbtFmt, 'sbch': SbchFmt, 'bkrl': BkFmt, 'bkmk': BmFmt, 'hdrm': DmFmt, 'hprl': FvFmt, 'saiu': SaiFmt, 'saim': SaiFmt, 'mbz': MbFmt, 'mbm': MbFmt}
