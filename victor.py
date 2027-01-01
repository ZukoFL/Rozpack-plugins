# -*- coding: utf-8 -*-
"""Плагін Rozpack. Victor Interactive Software: LZSS на Game Boy / Game Boy Color (Harvest Moon GB, Harvest Moon 3 GBC);
Pack-In-Video: LZSS Harvest Moon (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Victor Interactive / Pack-In-Video (LZSS: Harvest Moon GB, Harvest Moon 3 GBC, Harvest Moon SNES)'
PLATFORMS = ('gb', 'snes')
ORDER = 80
FORMATS = {'vilz': 'Victor LZSS (GBC)', 'vihm': 'Pack-In-Video LZSS (Harvest Moon, SNES)'}


# =====================================================================
#  Блок: u16 розмір розпакованих даних, далі LZSS: байт прапорців (молодший біт першим, 1 = байт як є),
#  копія — 2 байти b1 b2: довжина (b1 & 15) + 3, відстань назад (b2 << 4) | (b1 >> 4).
#  Копія «до початку» даних дає нулі (до межі 256 байтів у пам'яті) і далі читає з початку виводу —
#  тому розпаковування враховує адресу, куди гра пише блок (якщо вона відома).
#  Адреси блоків: у коді (ld hl / ld c,банк / ld de,ціль / call), у таблицях трійок (lo, hi, банк)
#  і в сценаріях екранів (команда, ціль у VRAM, адреса, банк). Потік не переходить у наступний банк.
# =====================================================================
_VI_SIG = _re.compile(rb'\xe6\x0f\x3c\x3c\x3c\xe0.\x2a\x47\xe5\xcb\x38\xcb\x19', _re.S)


def vi_decode(r, o, dest=None, maxn=0x8000):
    dlo = (dest or 0) & 0xFF
    try:
        n = r[o] | r[o + 1] << 8
        if n == 0 or n > maxn:
            return None
        lim = (o // 0x4000 + 1) * 0x4000 if o >= 0x4000 else 0x4000
        q = o + 2
        out = bytearray()
        while len(out) < n:
            f = r[q]
            q += 1
            for i in range(8):
                if len(out) >= n:
                    break
                if f >> i & 1:
                    out.append(r[q])
                    q += 1
                else:
                    b1 = r[q]
                    b2 = r[q + 1]
                    q += 2
                    L = (b1 & 15) + 3
                    d = (b2 << 4) | (b1 >> 4)
                    if d == 0:
                        return None
                    s = len(out) - d
                    if s < 0:
                        z = (-((dlo + s) & 0xFF)) & 0xFF or 256
                        k = min(z, L)
                        out += bytes(k)
                        L -= k
                        s = 0
                    for j in range(L):
                        out.append(out[s + j])
        if len(out) != n or q > lim:
            return None
        return bytes(out), q - o
    except IndexError:
        return None


def vi_encode(data, dest=None):
    d = bytes(data)
    dlo = (dest or 0) & 0xFF
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65535 байтів.')
    # варіанти копій для кожної позиції (лише всередині вже виведених даних)
    heads = {}
    cands = [None] * n
    for i in range(n):
        key = d[i:i + 3]
        lst = heads.get(key)
        best = []
        if lst and len(key) == 3:
            kmax = 2
            lim = min(18, n - i)
            for j in reversed(lst[-4096:]):
                if i - j > 4095:
                    break
                k = 3
                while k < lim and d[j + k] == d[i + k]:
                    k += 1
                if k > kmax:
                    best.append((k, i - j))
                    kmax = k
                    if k == lim:
                        break
        cands[i] = best
        if len(key) == 3:
            heads.setdefault(key, []).append(i)
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = (1, 0)
        lo = 3
        for k, dist in cands[i]:
            for L in range(lo, k + 1):
                cc = 17 + cost[i + L]
                if cc < c:
                    c, h = cc, (L, dist)
            lo = k + 1
        # копія «з-перед початку» дає нулі — як у кодувальнику гри (вікно, заповнене нулями)
        zr = 0
        while zr < 18 and i + zr < n and d[i + zr] == 0:
            zr += 1
        if zr:
            for k in range(1, zr + 1):
                D = i + k
                if D > 4095:
                    break
                z = (-((dlo - k) & 0xFF)) & 0xFF or 256
                for L in range(3, min(18, n - i) + 1):
                    kk = min(z, L)
                    if kk > zr or d[i + kk:i + L] != d[0:L - kk]:
                        continue
                    cc = 17 + cost[i + L]
                    if cc < c:
                        c, h = cc, (L, D)
        cost[i], how[i] = c, h
    out = bytearray(n.to_bytes(2, 'little'))
    i = 0
    fpos = None
    bit = 8
    while i < n:
        if bit == 8:
            fpos = len(out)
            out.append(0)
            bit = 0
        L, dist = how[i]
        if dist == 0:
            out[fpos] |= 1 << bit
            out.append(d[i])
            i += 1
        else:
            v = dist << 4 | (L - 3)
            out += bytes((v & 0xFF, v >> 8))
            i += L
        bit += 1
    return bytes(out)


_IMM = _re.compile(rb'\x21(..)[\x0e\x3e](.)\x11(..)\xcd', _re.S)
_LOAD = b'\x1a\x6f\x13\x1a\x67\x13\x1a\x4f'
_DE = _re.compile(rb'\x11(..)', _re.S)
_SCR = _re.compile(rb'(?=[\x2f\x30]\x00([\x80-\x9f])(.)([\x40-\x7f])(.))', _re.S)


def _boff(r, a, bk):
    if 0x4000 <= a < 0x8000 and 0 < bk < len(r) // 0x4000:
        return bk * 0x4000 + a - 0x4000
    return None


def vi_scan(rom):
    r = bytes(rom)
    m = _VI_SIG.search(r, 0, 0x4000)
    if not m:
        return []
    em = None
    for em in _re.finditer(rb'\xfa\x00\x40\xf5\x79\xea\x00[\x20\x21]', r[max(0, m.start() - 0x60):m.start()]):
        pass
    if em is None:
        return []
    ent = max(0, m.start() - 0x60) + em.start()
    call = bytes((ent & 0xFF, ent >> 8))
    C = {}

    def add(o, kind, p, dest, need_ratio):
        if o is None:
            return
        x = vi_decode(r, o, dest)
        if not x or len(x[0]) < 16 or (need_ratio and (len(x[0]) < 64 or x[1] >= len(x[0]))):
            return
        e = C.setdefault(o, {'refs': [], 'dst': None})
        e['refs'].append((kind, p))
        if dest is not None and e['dst'] is None:
            e['dst'] = dest
    for t in _IMM.finditer(r):
        if r[t.end():t.end() + 2] != call:
            continue
        a = int.from_bytes(t[1], 'little')
        add(_boff(r, a, t[2][0]), 'imm', t.start(), int.from_bytes(t[3], 'little'), False)
    # таблиці трійок: ld de,таблиця … ld a,(de) / ld l,a / … / ld c,a; ціль — наступний ld de
    q = r.find(_LOAD)
    while q >= 0:
        dm = _DE.search(r, q + 8, q + 20)
        dest = int.from_bytes(dm[1], 'little') if dm else None
        cb = q // 0x4000
        for bm in _re.finditer(rb'(?=\x11(..))', r[max(0, q - 20):q], _re.S):
            a = int.from_bytes(bm[1], 'little')
            if a < 0x4000:
                p = a
            elif a < 0x8000 and cb:
                p = cb * 0x4000 + a - 0x4000
            else:
                continue
            while p + 3 <= len(r):
                o = _boff(r, r[p] | r[p + 1] << 8, r[p + 2])
                if o is None or not vi_decode(r, o, dest):
                    break
                add(o, 'tab', p, dest, False)
                p += 3
        q = r.find(_LOAD, q + 1)
    for t in _SCR.finditer(r):
        add(_boff(r, t[2][0] | t[3][0] << 8, t[4][0]), 'scr', t.start(), t[1][0] << 8, True)
    res = []
    for o in sorted(C):
        v = C[o]
        x = vi_decode(r, o, v['dst'])
        if not x:
            continue
        m = {'refs': tuple(sorted(set(v['refs']))), 'dst': v['dst']}
        # та сама трійка (адреса, банк) деінде в ROM — можливо, ще одне посилання, якого Rozpack не знає:
        # такий блок лише на місці
        a = (o & 0x3FFF) | 0x4000
        tri = bytes((a & 0xFF, a >> 8, o >> 14))
        known = {p + (3 if k == 'scr' else 0) for k, p in m['refs'] if k != 'imm'}
        f = r.find(tri)
        while f >= 0:
            if f not in known:
                m['fixed'] = True
                break
            f = r.find(tri, f + 1)
        res.append([o, len(x[0]), x[1], 'vilz', m])
    out = []
    last = 0
    for e in res:
        if e[0] >= last:
            out.append(e)
            last = e[0] + e[2]
    return out


_VI_POS = {'imm': ((1, 2), 4), 'tab': ((0, 1), 2), 'scr': ((3, 4), 5)}


class VIFmt(Fmt):
    """Блок можна перенести в будь-який банк, 1 і далі: Rozpack перепише адресу й банк у коді, таблицях і сценаріях."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return [] if m.get('fixed') else list(m.get('refs', ()))

    def pointers(self, app, e):
        return [p for k, p in self._refs(e)]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        m = dlg.entry[4] if len(dlg.entry) > 4 and isinstance(dlg.entry[4], dict) else {}
        if m.get('fixed'):
            return 'його адреса трапляється в ROM ще в місці, яке Rozpack не впізнає як посилання'
        return 'адреса блока невідома'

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
        t = dlg.app.rom[0x147]
        if t in (1, 2, 3):
            return 0x80000, '512 КБ (MBC1: гра перемикає лише 32 банки)'
        if 0x0F <= t <= 0x13:
            return 0x200000, '2 МБ (MBC3)'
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
        # у кожному банку гри перший байт — його номер (обробники переривань за ним відновлюють банк);
        # новим банкам, заповненим $FF, ставимо номер так само
        nb = len(rom) // 0x4000
        own = sum(1 for b in range(1, nb) if rom[b * 0x4000] == (b & 0xFF))
        if own * 2 >= nb:
            for b in range(1, nb):
                if rom[b * 0x4000] == 0xFF and rom[b * 0x4000 + 1:b * 0x4000 + 16] == b'\xFF' * 15:
                    rom[b * 0x4000] = b & 0xFF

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
        if tgt % 0x4000 == 0:
            return 'Перший байт банку — його номер (гра за ним відновлює банк): почніть блок хоча б з другого байта.'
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
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал. Вставте блок у вільне місце.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        kinds = dict((p, k) for k, p in self._refs(entry))
        for p in ptrs:
            (pl, ph), pb = _VI_POS[kinds.get(p, 'tab')]
            app.rom[p + pl] = a & 0xFF
            app.rom[p + ph] = a >> 8
            app.rom[p + pb] = target >> 14
        return len(ptrs)

    def reprobe(self, app, e):
        x = vi_decode(app.rom, e[0], (e[4] or {}).get('dst'))
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(entry[4] or {})
        x = vi_decode(app.rom, target, m.get('dst'))
        if not x:
            return []
        return [[target, len(x[0]), x[1], 'vilz', m]]



# =====================================================================
#  Harvest Moon (SNES, Amccus / Pack-In-Video). Блок: [u32 розмір розпакованого] + LZSS: байт прапорців
#  (молодший біт першим, 1 — байт як є), копія — 2 байти: позиція в кільці 2 КБ b1 | (b2 & $E0) << 3,
#  довжина (b2 & $1F) + 3. Кільце заповнене нулями, запис з $7DE. Розпаковувач $83:81F8.
#  Адреси: записи [адреса у VRAM (слово)][адреса блоку lo hi][банк] у сценаріях завантаження; блоки
#  лежать ланцюжками. Блок читається в межах банку 32 КБ — його можна переносити в межах банку.
# =====================================================================
_HM_SIG = bytes.fromhex('08c230a90000aa9f00007fe8e8e0000890f5c220a772857ee672e672e672e672')


def hm_decode(r, p, maxn=0x10000):
    try:
        n = r[p] | r[p + 1] << 8
        if not n or n > maxn or r[p + 2] or r[p + 3]:
            return None
        ring = bytearray(0x800)
        rp = 0x7DE
        q = p + 4
        out = bytearray()
        while len(out) < n:
            f = r[q]
            q += 1
            for i in range(8):
                if len(out) >= n:
                    break
                if f >> i & 1:
                    v = r[q]
                    q += 1
                    out.append(v)
                    ring[rp] = v
                    rp = (rp + 1) & 0x7FF
                else:
                    b1, b2 = r[q], r[q + 1]
                    q += 2
                    s = b1 | (b2 & 0xE0) << 3
                    for k in range((b2 & 0x1F) + 3):
                        if len(out) >= n:
                            break
                        v = ring[(s + k) & 0x7FF]
                        out.append(v)
                        ring[rp] = v
                        rp = (rp + 1) & 0x7FF
        return bytes(out), q - p
    except IndexError:
        return None


def hm_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    Z = 0x800
    D = bytes(Z) + d                      # кільце спершу заповнене нулями
    head = {}
    prev = [-1] * len(D)
    for x in range(Z - 2):
        k = D[x:x + 3]
        prev[x] = head.get(k, -1)
        head[k] = x
    best = [None] * n
    for i in range(n):
        x = Z + i
        top = min(34, n - i)
        if top >= 3:
            k = D[x:x + 3]
            y = head.get(k, -1)
            bl, bd, c = 2, 0, 0
            while y >= 0 and x - y <= 0x7FF and c < 1024:
                if D[y + bl] == D[x + bl] if bl < top else False:
                    l = 0
                    while l < top and D[y + l] == D[x + l]:
                        l += 1
                    if l > bl:
                        bl, bd = l, x - y
                        if l == top:
                            break
                y = prev[y]
                c += 1
            if bl >= 3:
                best[i] = (bl, bd)
            prev[x] = head.get(k, -1)
            head[k] = x
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, b = 9 + cost[i + 1], None
        if best[i]:
            L, dd = best[i]
            for l in range(3, L + 1):
                v = 17 + cost[i + l]
                if v < c:
                    c, b = v, (l, dd)
        cost[i], ch[i] = c, b
    out = bytearray((n & 255, n >> 8, 0, 0))
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        for k in range(8):
            if i >= n:
                break
            m = ch[i]
            if m:
                l, dd = m
                s = (0x7DE + i - dd) & 0x7FF
                out += bytes((s & 0xFF, ((s >> 3) & 0xE0) | (l - 3)))
                i += l
            else:
                out[fp] |= 1 << k
                out.append(d[i])
                i += 1
    return bytes(out)


def hm_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_HM_SIG) < 0 or snes_copier_header(r) or snes_is_hirom(r):
        return []
    cache = {}

    def ok(p):
        if p not in cache:
            x = hm_decode(r, p, 0x8000) if 0 <= p < n - 4 else None
            cache[p] = (len(x[0]), x[1]) if x and len(x[0]) >= 32 and x[1] < len(x[0]) and \
                (p & 0x7FFF) + x[1] <= 0x8000 else None
        return cache[p]
    pos = {}
    for m in _re.finditer(rb'(?=[\x00-\xff][\x80-\xff][\x80-\xbf])', r):
        p = m.start()
        o = ((r[p + 2] & 0x7F) << 15) | (r[p] | r[p + 1] << 8) & 0x7FFF
        if r[o + 2:o + 4] == b'\0\0' and ok(o):
            pos[p] = o
    refs = {}
    for p, o in pos.items():
        if p >= 2 and r[p - 2] == 0 and r[p - 1] < 0x80:        # перед адресою — слово адреси у VRAM
            refs.setdefault(o, []).append(p)
    acc = set(refs)
    todo = list(acc)
    while todo:                                  # ланцюжки: наступний блок одразу за попереднім
        o = todo.pop()
        e = o + cache[o][1]
        if e not in acc and ok(e):
            acc.add(e)
            todo.append(e)
    res = []
    last = -1
    for o in sorted(acc):
        if o < last:
            continue
        u, c = cache[o]
        res.append([o, u, c, 'vihm', {'refs': tuple(refs.get(o, ())), 'n': u}])
        last = o + c
    return res


class HMFmt(Fmt):
    """Harvest Moon (SNES): адреса й банк — у записах сценаріїв; переноситься в межах банку 32 КБ."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._m(e).get('refs', ()))

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return pack(data, 'vihm', self._m(e))

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._m(dlg.entry).get('refs'):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        a = 0x8000 | (target & 0x7FFF)
        k = 0
        for p in self._m(entry).get('refs', ()):
            if p in ptrs:
                app.rom[p] = a & 0xFF
                app.rom[p + 1] = a >> 8
                app.rom[p + 2] = 0x80 | (target >> 15)
                k += 1
        return k

    def reprobe(self, app, e):
        x = hm_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'vihm', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = hm_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'vihm', entry[4]]] if x else []


def detect(rom, platform):
    # той самий розпаковувач — у Game & Watch Gallery; їх уже відкриває nintendo.py ('gwlz')
    r = bytes(rom)
    if platform == 'snes':
        return r.find(_HM_SIG) >= 0
    return platform == 'gb' and not r[0x134:0x137] == b'G&W' and _VI_SIG.search(r, 0, 0x4000) is not None


def scan_tables(rom, platform):
    if platform == 'snes':
        return hm_scan(rom)
    return vi_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'vihm':
        return hm_decode(bytes(rom), e[0])
    return vi_decode(rom, e[0], (e[4] or {}).get('dst') if len(e) > 4 and isinstance(e[4], dict) else None)


def pack(data, kind, meta):
    if kind == 'vihm':
        n = (meta or {}).get('n')
        if n is not None and len(data) > n:
            raise ValueError('Даних має бути не більше %d байтів: більше не вміститься в пам\'ять гри.' % n)
        return hm_encode(data)
    return vi_encode(data, (meta or {}).get('dst') if isinstance(meta, dict) else None)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'vihm':
        return None
    x = vi_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'vilz': VIFmt, 'vihm': HMFmt}
