# -*- coding: utf-8 -*-
"""Плагін Rozpack. Natsume LZSS (Action Man: Search for Base X, Croc 2, GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import bisect as _bisect

API = 1
NAME = 'Natsume (Action Man: Search for Base X, Croc 2, Gundam W Endless Duel, Ninja Gaiden Shadow, The Ninja Warriors, Wild Guns, Power Rangers: The Movie)'
PLATFORMS = ('gb', 'snes')
ORDER = 79
FORMATS = {'natlz': 'Natsume LZSS', 'ngsc': 'Natsume: повтори з 7 відстаней (Ninja Gaiden Shadow)',
           'nwlz': 'Natsume LZSS (The Ninja Warriors, SNES)', 'natc': 'Natsume LZSS (за заголовком, Croc 2)',
           'natw': 'Natsume RLE слів (Gundam W Endless Duel, SNES)'}


# =====================================================================
#  Блок: [режим][u16 розмір]. Режим 0 — далі байти як є; інакше LZSS:
#    u16 прапорці (молодший біт першим, 1 = копія), за ними 16 елементів;
#    байт як є або копія [lo][hi]: зсув = ((hi & 7) << 8 | lo) + 1 (1–2048), довжина = (hi >> 3) + 3 (3–34).
#  Кінця потоку немає: розпаковувач рахує байти до розміру. Копія, що виходить за розмір,
#  у грі зациклює лічильник, тому такі потоки відкидаються.
#  Розпаковувачі — у банку 0 (у VRAM і в RAM). Обгортки беруть банк в A, адресу блока в DE.
# =====================================================================
_NAT_CORE = _re.compile(rb'\xb7\xca..\x7c\xea..\x7d\xea..\x1a\x4f\x13\x1a\x47\x13', _re.S)
_NAT_LZ = bytes.fromhex('e6 07 67 1a cb 3f cb 3f cb 3f e6 1f c6 03')


def nat_decode(rom, off, maxo=0x10000):
    n = len(rom)
    if off + 3 > n:
        return None
    mode = rom[off]
    L = rom[off + 1] | rom[off + 2] << 8
    p = off + 3
    if L == 0 or L > maxo:
        return None
    if mode == 0:
        return (bytes(rom[p:p + L]), 3 + L) if p + L <= n else None
    out = bytearray()
    while len(out) < L:
        if p + 2 > n:
            return None
        f = rom[p] | rom[p + 1] << 8
        p += 2
        for k in range(16):
            if len(out) >= L:
                break
            if not f >> k & 1:
                if p >= n:
                    return None
                out.append(rom[p])
                p += 1
            else:
                if p + 2 > n:
                    return None
                lo, hi = rom[p], rom[p + 1]
                p += 2
                d = ((hi & 7) << 8 | lo) + 1
                c = (hi >> 3) + 3
                if d > len(out) or len(out) + c > L:
                    return None
                for _j in range(c):
                    out.append(out[-d])
    return bytes(out), p - off


def nat_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір блока має бути від 1 до 65 535 байт.')
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    heads = {}
    for i in range(n - 2):
        heads.setdefault(d[i:i + 3], []).append(i)
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]
        h = None
        lst = heads.get(d[i:i + 3]) if i + 2 < n else None
        if lst:
            k = _bisect.bisect_left(lst, i) - 1
            lim = min(34, n - i)
            bl = 2
            steps = 0
            while k >= 0 and steps < 1024:
                s = lst[k]
                o = i - s
                if o > 2048:
                    break
                k -= 1
                steps += 1
                L = 3
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    for m in range(bl + 1, L + 1):
                        v = 17 + cost[i + m]
                        if v < best:
                            best, h = v, (m, o)
                    bl = L
                if bl == lim:
                    break
        cost[i] = best
        how[i] = h
    out = bytearray([1, n & 255, n >> 8])
    i = 0
    fp = 0
    k = 16
    while i < n:
        if k == 16:
            fp = len(out)
            out += b'\0\0'
            k = 0
        h = how[i]
        if h is None:
            out.append(d[i])
            i += 1
        else:
            m, o = h
            v = o - 1
            out[fp + (k >> 3)] |= 1 << (k & 7)
            out.append(v & 255)
            out.append(((m - 3) << 3) | (v >> 8))
            i += m
        k += 1
    return bytes(out)


# =====================================================================
#  Пошук блоків: виклики обгорток у коді (ld de,адреса … ld a,банк … call), таблиці слів
#  (з банком у коді або в паралельній таблиці банків), таблиці записів [lo][hi][банк],
#  таблиця спрайтів. Деякі завантажувачі читають кілька блоків поспіль (DE не перезаписується) —
#  такі ланцюжки не можна розривати, тож їхні блоки вставляються лише на своє місце.
# =====================================================================
def _off(bk, a):
    return bk * 0x4000 + (a - 0x4000) if a >= 0x4000 else a


def _w(r, p):
    return r[p] | r[p + 1] << 8


def nat_loaders(r):
    """(ядра, обгортки) розпаковувача в банку 0."""
    core = [m.start() for m in _NAT_CORE.finditer(r, 0, min(len(r), 0x4000))]
    if not core:
        return [], set()
    tg = set()
    for m in _re.finditer(rb'[\xcd\xc3](..)', r, _re.S):
        a = m.group(1)[0] | m.group(1)[1] << 8
        if a < 0x4000:
            tg.add(a)
    mem = set(core)
    ch = True
    while ch:
        ch = False
        for x in tg - mem:
            for mm in _re.finditer(rb'[\xcd\xc3](..)', r[x:x + 14], _re.S):
                if (mm.group(1)[0] | mm.group(1)[1] << 8) in mem:
                    mem.add(x)
                    ch = True
                    break
    return core, mem - set(core)


def nat_detect(r):
    return len(r) >= 0x8000 and bool(_NAT_CORE.search(r, 0, 0x4000)) and r.find(_NAT_LZ, 0, 0x4000) >= 0


def nat_scan(r):
    if not nat_detect(r):
        return []
    N = len(r)
    core, wr = nat_loaders(r)
    if not wr:
        return []
    cache = {}

    def ok(o):
        if o in cache:
            return cache[o]
        res = None
        if 0x4000 <= o < N and r[o] in (0, 1):
            d = nat_decode(r, o)
            if d and len(d[0]) >= 16 and (o + d[1] - 1) // 0x4000 == o // 0x4000:
                res = d
        cache[o] = res
        return res

    calls = []
    for m in _re.finditer(rb'[\xcd\xc3](..)', r, _re.S):
        a = m.group(1)[0] | m.group(1)[1] << 8
        if a in wr:
            calls.append(m.start())
    callset = set(calls)

    def ncalls(x):
        """Скільки блоків поспіль читає обгортка x (виклики інших обгорток до ret)."""
        n = 0
        for p in range(x, min(x + 48, N)):
            if r[p] == 0xC9:
                break
            if r[p] in (0xCD, 0xC3) and p + 2 < N and _w(r, p + 1) in wr | set(core):
                n += 1
            if r[p] == 0xC3:
                break
        return max(n, 1)

    def cont(h):
        """Скільки ще блоків поспіль читає код після виклику на h (без нового DE)."""
        n = ncalls(_w(r, h + 1)) - 1
        i = calls.index(h) if h in callset else -1
        while 0 <= i < len(calls) - 1:
            a, b = calls[i], calls[i + 1]
            if b - a > 20:
                break
            w = r[a + 3:b]
            if 0xC9 in w or 0xC3 in w:
                break
            if _re.search(rb'\x11..', w, _re.S) or b'\x54\x5d' in w or b'\x57' in w:
                break
            n += ncalls(_w(r, b + 1))
            i += 1
        return n

    refs = {}
    chain = {}

    def add(o, pos, c, bpos=-1):
        refs.setdefault(o, set()).add((pos, bpos))
        chain[o] = max(chain.get(o, 0), c)

    def first_call(p, lim=16):
        for q in range(p, min(p + lim, N - 2)):
            if q in callset:
                return q
        return None

    # 1. ld de,адреса … ld a,банк … call обгортка
    prev = -100
    for h in calls:
        w0 = max(0, h - 12, prev + 3)
        prev = h
        w = r[w0:h]
        bi = w.rfind(b'\x3e')
        di = w.rfind(b'\x11')
        if bi < 0 or di < 0 or bi + 2 > len(w) or di + 3 > len(w):
            continue
        a = w[di + 1] | w[di + 2] << 8
        if not 0x4000 <= a < 0x8000:
            continue
        o = _off(w[bi + 1], a)
        if ok(o):
            add(o, w0 + di + 1, cont(h), w0 + bi + 1)
    # 2. таблиця слів: ld hl,таблиця (ld a,[індекс]) rst $30 ld d,h ld e,l
    for m in _re.finditer(rb'\x21(..)(?:\xfa..)?\xf7\x54\x5d', r, _re.S):
        h = m.start()
        cb = h // 0x4000
        t = m.group(1)[0] | m.group(1)[1] << 8
        if not 0x4000 <= t < 0x8000 or cb == 0:
            continue
        tp = _off(cb, t)
        c = first_call(m.end())
        if c is None:
            continue
        w = r[m.end():c]
        bi = w.rfind(b'\x3e')
        bt = None
        bk = None
        if 0 <= bi and bi + 1 < len(w):
            bk = w[bi + 1]
        elif b'\xfa' in w:
            mm = _re.search(rb'\x21(..)\xfa..\xef\x7e\xea', r[h - 14:h], _re.S)
            if not mm:
                continue
            bt = _off(cb, mm.group(1)[0] | mm.group(1)[1] << 8)
        else:
            continue
        cc = cont(c)
        for i in range(64):
            p = tp + 2 * i
            if p + 2 > N or (bt is not None and bt + i >= N):
                break
            a = _w(r, p)
            if not 0x4000 <= a < 0x8000:
                break
            o = _off(r[bt + i] if bt is not None else bk, a)
            if not ok(o):
                break
            add(o, p, cc, bt + i if bt is not None else -1)
    # 3. таблиця слів → записи [lo][hi][банк]: ld hl,таблиця rst $30 ld a,[hl+] ld e,a ld a,[hl+] ld d,a ld a,[hl]
    found3 = []
    for m in _re.finditer(rb'\x21(..)\xf7\x2a\x5f\x2a\x57\x7e', r, _re.S):
        h = m.start()
        if h < 0x4000:
            continue
        c = first_call(m.end(), 24)
        if c is None:
            continue
        found3.append((h // 0x4000, m.group(1)[0] | m.group(1)[1] << 8, cont(c)))
    # 4. ld hl,таблиця ld a,банк call (читання запису) call завантажувач — те саме в іншому банку
    for m in _re.finditer(rb'\x21(..)\x3e(.)\xcd..\xcd(..)', r, _re.S):
        x = m.group(3)[0] | m.group(3)[1] << 8
        if x in wr:
            found3.append((m.group(2)[0], m.group(1)[0] | m.group(1)[1] << 8, ncalls(x) - 1))
    for tb, t, cc in found3:
        if not 0x4000 <= t < 0x8000:
            continue
        tp = _off(tb, t)
        for i in range(64):
            if tp + 2 * i + 2 > N:
                break
            a = _w(r, tp + 2 * i)
            if not 0x4000 <= a < 0x8000:
                break
            q = _off(tb, a)
            if q + 3 > N:
                break
            x = _w(r, q)
            if not 0x4000 <= x < 0x8000:
                break
            o = _off(r[q + 2], x)
            if not ok(o):
                break
            add(o, q, cc, q + 2)
    # 5. спрайти: ld a,банк rst $10 … ld hl,слова add hl,de … ld hl,банки rst $28 ld a,[hl] rst $10
    for m in _re.finditer(rb'\x21(..)\x19\x2a\x56\x5f\x78\x21(..)\xef\x7e\xd7', r, _re.S):
        h = m.start()
        pre = r[max(0, h - 24):h]
        bi = pre.rfind(b'\x3e')
        if bi < 0 or bi + 2 >= len(pre) or pre[bi + 2] != 0xD7:
            continue
        tb = pre[bi + 1]
        t = m.group(1)[0] | m.group(1)[1] << 8
        t2 = m.group(2)[0] | m.group(2)[1] << 8
        if not (0x4000 <= t < 0x8000 and 0 < t2 - t <= 512):
            continue
        tp, bt = _off(tb, t), _off(tb, t2)
        for i in range((t2 - t) // 2):
            a = _w(r, tp + 2 * i)
            if bt + i >= N or not 0x4000 <= a < 0x8000:
                continue
            o = _off(r[bt + i], a)
            if ok(o):
                add(o, tp + 2 * i, 0, bt + i)
    # ланцюжки: блоки, які гра читає одразу за попереднім; зв'язані ланцюжки — одна група
    alls = set(refs)
    link = {}

    def find(x):
        while link.get(x, x) != x:
            x = link[x]
        return x
    for o in sorted(refs):
        c = chain.get(o, 0)
        q = o
        for _k in range(c):
            d = ok(q)
            if not d:
                break
            n2 = q + d[1]
            if not ok(n2) or r[n2] != 1:
                break
            alls.add(n2)
            ra, rb_ = find(q), find(n2)
            if ra != rb_:
                link[rb_] = ra
            link.setdefault(q, q)
            link.setdefault(n2, n2)
            q = n2
    groups = {}
    for x in link:
        groups.setdefault(find(x), []).append(x)
    grp = {}
    for g in groups.values():
        t = tuple(sorted(g))
        for x in t:
            grp[x] = t
    res = []
    last = -1
    for o in sorted(alls):
        if o < last:
            continue
        d = ok(o)
        res.append([o, len(d[0]), d[1], 'natlz', (tuple(sorted(refs.get(o, ()))), grp.get(o, ()))])
        last = o + d[1]
    return res


class NatsumeFmt(Fmt):
    """Natsume LZSS. Вказівник — 16-бітна адреса в коді чи таблиці; банк — окремим байтом
    (у коді «ld a,банк», у таблиці банків або в записі [lo][hi][банк]).
    Ланцюжки блоків, які гра читає поспіль, переносяться й перебудовуються цілою групою."""
    WARN_BIGGER = True

    # --- метадані ---
    def _meta(self, e):
        m = e[4] if len(e) > 4 else None
        return m if isinstance(m, tuple) and len(m) == 2 else ((), ())

    def _group(self, app, e):
        """Записи групи (за порядком) — або [e], якщо блок самостійний."""
        g = self._meta(e)[1]
        if not g:
            return [e]
        by = {x[0]: x for x in app.entries}
        out = [by[o] for o in g if o in by]
        return out if len(out) == len(g) and e[0] in g else [e]

    def _refs(self, app, e):
        res = []
        for x in self._group(app, e):
            res.extend(self._meta(x)[0])
        return res

    def _xbank(self, app, e):
        rs = self._refs(app, e)
        return bool(rs) and all(bp >= 0 for _p, bp in rs)

    def _sizes(self, dlg):
        """(початок групи, старий розмір групи, розмір решти групи без цього блока)."""
        g = self._group(dlg.app, dlg.entry)
        old = sum(x[2] for x in g)
        return g[0][0], old, old - dlg.entry[2]

    # --- діалог ---
    def pointers(self, app, e):
        return [p for p, _b in self._meta(e)[0]]

    def dialog_pointers(self, dlg):
        return [p for p, _b in self._refs(dlg.app, dlg.entry)]

    def in_place(self, dlg):
        return not self._refs(dlg.app, dlg.entry)

    def in_place_why(self, dlg):
        return 'адреса зашита в код гри'

    def in_place_err(self, dlg):
        return 'його адреса зашита в код гри.'

    def avail(self, dlg):
        if len(self._group(dlg.app, dlg.entry)) > 1:
            st, old, rest = self._sizes(dlg)
            return old - rest
        return None

    def bank_size(self, dlg):
        return 0x4000

    def _need(self, dlg):
        st, old, rest = self._sizes(dlg)
        return rest + len(dlg.blob())

    def _bank_free(self, app, bk, size):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        while z > lo and app.rom[z - 1] == 0:
            z -= 1
        for e in app.entries:
            if lo <= e[0] < hi:
                z = max(z, e[0] + e[2])
        t = (z + 16 + 3) & ~3
        return t if t + size + 16 <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        need = self._need(dlg)
        bk = e[0] // 0x4000
        t = self._bank_free(app, bk, need)
        if t is None and self._xbank(app, e):
            banks = sorted({x[0] // 0x4000 for x in app.entries if entry_fmt(x) == 'natlz'})
            for b in banks:
                t = self._bank_free(app, b, need)
                if t is not None:
                    break
        if t is None:
            return None
        return t + (e[0] - self._sizes(dlg)[0])      # адреса цього блока всередині перенесеної групи

    def end_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if self._xbank(app, e):
            n = len(app.rom)
            z = n
            while z > 0x4000 and app.rom[z - 1] == 0xFF:
                z -= 1
            if z < n:                                       # вільне місце FF у кінці (після розширення)
                z = max([z] + [x[0] + x[2] for x in app.entries])
                z = n if z >= n else (z + 16 + 3) & ~3
            need = self._need(dlg)
            if z // 0x4000 != (z + need - 1) // 0x4000:
                z = (z + 0x3FFF) & ~0x3FFF
            return z + (e[0] - self._sizes(dlg)[0])
        t = self.free_target(dlg)
        return t if t is not None else e[0]

    def rom_limit(self, dlg):
        return 0x400000, '4 МБ (8-бітний номер банку)'

    def _problem(self, dlg, tgt):
        app, e = dlg.app, dlg.entry
        if tgt == e[0]:
            return None
        st, old, rest = self._sizes(dlg)
        gs = tgt - (e[0] - st)
        need = self._need(dlg)
        if gs < 0x4000:
            return 'Адреса в банку 0: туди блок переносити не можна.'
        if gs // 0x4000 != (gs + need - 1) // 0x4000:
            return ('Блок%s (%s байт) має лежати в межах одного банку ROM (16 КБ).'
                    % (' разом із ланцюжком' if old != e[2] else '', fmt(need)))
        if gs // 0x4000 != st // 0x4000 and not self._xbank(app, e):
            return ('Банк блока записаний у коді гри спільно з іншими блоками: перенести можна лише в межах '
                    'банку %02X (%s–%s).' % (st // 0x4000, hx(st // 0x4000 * 0x4000), hx(st // 0x4000 * 0x4000 + 0x3FFF)))
        if gs + need > 0x400000:
            return 'Гра перемикає банки 8-бітним номером: блок має лежати в перших 4 МБ.'
        if old != e[2] and gs < st + old and st < gs + need:
            return 'Нове місце перекриває ланцюжок блоків, до якого належить цей блок.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        if tgt == dlg.entry[0] and len(self._group(dlg.app, dlg.entry)) > 1:
            st, old, rest = self._sizes(dlg)
            if rest + len(blob) > old:
                return ('Не поміщається', 'Ланцюжок блоків став довшим і на старе місце не вміщується. '
                        'Виберіть «У вільне місце» або «У кінець ROM».')
        p = self._problem(dlg, tgt)
        return ('Не можна вставити', p) if p else None

    def place_lines(self, dlg, tgt, blob, lines):
        g = self._group(dlg.app, dlg.entry)
        if len(g) > 1:
            lines.append('Блок входить до ланцюжка з %d блоків, які гра читає поспіль: ланцюжок буде '
                         'перебудовано цілим (%s байт).' % (len(g), fmt(self._need(dlg))))
        return None

    # --- вставка ---
    def apply(self, app, entry, blob, target, ptrs, compressed, data_len, mode2):
        g = self._group(app, entry)
        if len(g) == 1 and target == entry[0]:
            return False                               # звичайна вставка на місце
        st = g[0][0]
        old = sum(x[2] for x in g)
        parts = []
        for x in g:
            parts.append(bytes(blob) if x[0] == entry[0] else bytes(app.rom[x[0]:x[0] + x[2]]))
        gs = target - (entry[0] - st) if target != entry[0] else st
        new = b''.join(parts)
        if gs == st and len(new) > old:
            app.set_status('Ланцюжок блоків став довшим і на старе місце не вміщується.')
            return True
        end = gs + len(new)
        if end > len(app.rom):
            size = 0x8000
            while size < end:
                size <<= 1
            app.rom.extend(b'\xFF' * (size - len(app.rom)))
            code = 0
            while (0x8000 << code) < size:
                code += 1
            app.rom[0x148] = code
            x = 0
            for b in app.rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            app.rom[0x14D] = x
        if gs == st:
            app.rom[st:st + old] = b'\xFF' * old
        app.rom[gs:end] = new
        rp = 0
        q = gs
        sel = None
        want = set(ptrs)
        for x, part in zip(g, parts):
            if x[0] == entry[0]:
                sel = q
            if q != x[0]:
                a = 0x4000 | (q & 0x3FFF)
                for p, bp in self._meta(x)[0]:
                    if p not in want:
                        continue
                    app.rom[p], app.rom[p + 1] = a & 0xFF, a >> 8
                    if bp >= 0:
                        app.rom[bp] = q // 0x4000
                    rp += 1
            q += len(part)
        app.modified = True
        ents = merge_entries(app.rom, [e for e in app.entries if entry_fmt(e) != 'natlz'], app.platform)
        app.new_offs.add(sel)
        app.fill_list(ents, select_off=sel)
        app.update_fileinfo()
        app.set_status('Вставлено %s байт за адресою %s%s%s. Збережіть ROM (Ctrl+S).'
                       % (fmt(len(blob)), hx(sel),
                          ' (ланцюжок із %d блоків перебудовано)' % len(g) if len(g) > 1 else '',
                          ', переписано вказівників: %d' % rp if rp else ''))
        return True

    def reprobe(self, app, e):
        r = nat_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'natlz', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = nat_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'natlz', entry[4] if len(entry) > 4 else None]] if r else []



# =====================================================================
#  Ninja Gaiden Shadow (GB): «байт як є або повтор з однієї з 7 відстаней».
#  Блок: 7 байтів (відстань − 1), u16 розмір (старший першим), u16 кількість байтів «як є»
#  (старший першим), байти «як є», далі бітовий потік (старший біт першим): k одиничок і нуль —
#  k = 0: наступний байт «як є», k = 1..7: байт, що стоїть на відстані k-ї відстані назад.
# =====================================================================
_NGS_SIG = bytes.fromhex('16070190ff2a2f02031520f9')


def ngs_decode(r, p, maxo=0x4000):
    try:
        dist = [r[p + i] + 1 for i in range(7)]
        size = r[p + 7] << 8 | r[p + 8]
        ll = r[p + 9] << 8 | r[p + 10]
        if not size or size > maxo or ll > size:
            return None
        lit = p + 11
        bq = lit + ll
        li = bits = d = 0
        out = bytearray()
        while len(out) < size:
            c = 0
            while True:
                if not bits % 8:
                    d = r[bq]
                    bq += 1
                bits += 1
                b = d & 0x80
                d = d << 1 & 0xFF
                if not b:
                    break
                c += 1
                if c > 7:
                    return None
            if not c:
                if li >= ll:
                    return None
                out.append(r[lit + li])
                li += 1
            else:
                s_ = len(out) - dist[c - 1]
                if s_ < 0:
                    return None
                out.append(out[s_])
        if li != ll:
            return None
        return bytes(out), bq
    except IndexError:
        return None


def ngs_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних: 1–65535 байтів.')
    # які відстані найчастіше дають збіг
    cnt = [0] * 257
    for i in range(n):
        for k in range(1, min(i, 256) + 1):
            if d[i] == d[i - k]:
                cnt[k] += 1
    chosen = []
    covered = [False] * n
    for _ in range(7):
        best, bk = -1, 0
        for k in range(1, 257):
            if k in chosen:
                continue
            g = sum(1 for i in range(k, n) if not covered[i] and d[i] == d[i - k]) if cnt[k] else 0
            if g > best:
                best, bk = g, k
        if best <= 0:
            break
        chosen.append(bk)
        for i in range(bk, n):
            if d[i] == d[i - bk]:
                covered[i] = True
    while len(chosen) < 7:
        chosen.append(next(k for k in range(1, 257) if k not in chosen))

    def code_of(order):
        use = [0] * 7
        codes = []
        for i in range(n):
            c = 0
            for j, k in enumerate(order):
                if k <= i and d[i] == d[i - k]:
                    c = j + 1
                    break
            codes.append(c)
            if c:
                use[c - 1] += 1
        return codes, use

    codes, use = code_of(chosen)
    order = [k for _u, k in sorted(zip(use, chosen), key=lambda t: -t[0])]
    codes, _ = code_of(order)
    lits = bytes(d[i] for i in range(n) if not codes[i])
    bitsl = []
    for c in codes:
        bitsl += [1] * c + [0]
    while len(bitsl) % 8:
        bitsl.append(0)
    bs = bytes(int(''.join(map(str, bitsl[k:k + 8])), 2) for k in range(0, len(bitsl), 8))
    return bytes(k - 1 for k in order) + bytes((n >> 8, n & 0xFF, len(lits) >> 8, len(lits) & 0xFF)) + lits + bs


def ngs_scan(rom):
    r = bytes(rom)
    if r.find(_NGS_SIG) < 0:
        return []
    res = []
    p = 0
    while p < len(r) - 11:
        sz = r[p + 7] << 8 | r[p + 8]
        ll = r[p + 9] << 8 | r[p + 10]
        if 16 <= sz <= 0x2000 and ll <= sz:
            x = ngs_decode(r, p)
            if x and (x[1] - 1) // 0x4000 == p // 0x4000:
                res.append([p, len(x[0]), x[1] - p, 'ngsc', {'n': len(x[0])}])
                p = x[1]
                continue
        p += 1
    return res


class NgsFmt(Fmt):
    """Ninja Gaiden Shadow: адреси блоків — у коді гри, тож вставка лише на місце; розмір даних той самий."""
    WARN_BIGGER = True

    def in_place_err(self, dlg):
        return 'його адреса записана в коді гри.'


# =====================================================================
#  The Ninja Warriors (SNES, LoROM). Блок: [01][u16 розмір] + групи: 16-бітне слово прапорців
#  (молодшим бітом уперед, 0 — байт як є), посилання — слово w: відстань (w & $7FF) + 1,
#  довжина (w >> 11) + 3. Блок [00][u16 розмір] — без стиснення (у списку його немає).
#  Блок не може переходити межу банку. Адреси — у таблиці 3-байтних вказівників
#  (PEA банк / LDA $8000,x), у коді (LDA #lo / STA $E0 / LDA #банк / STA $E2) і в записах рівнів.
# =====================================================================
_NW_DEC = _re.compile(rb'\xa6\xe0\xbd\x00\x00\x29\xff\x00\xd0.\xe8\xbd\x00\x00\x48\xa8', _re.S)
_NW_TAB = _re.compile(rb'\xf4(.)(\1)\xab\xab\xbd(..)\x85\xe0\xbd(..)\x29\xff\x00\x85\xe2', _re.S)
_NW_CODE = _re.compile(rb'\xa9(..)\x85\xe0\xa9(.)\x00\x85\xe2', _re.S)


def _nw_f2s(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def _nw_s(off):
    return (off >> 15) << 16 | 0x8000 | (off & 0x7FFF)


def nw_decode(r, o, maxo=0x10000):
    try:
        if r[o] != 1:
            return None
        n = r[o + 1] | r[o + 2] << 8
        if not n:
            return None
        q = o + 3
        out = bytearray()
        while len(out) < n:
            fl = r[q] | r[q + 1] << 8
            q += 2
            for k in range(16):
                if fl >> k & 1:
                    w = r[q] | r[q + 1] << 8
                    q += 2
                    s0 = len(out) - (w & 0x7FF) - 1
                    if s0 < 0:
                        return None
                    for i in range((w >> 11) + 3):
                        out.append(out[s0 + i])
                else:
                    out.append(r[q])
                    q += 1
                if len(out) >= n:
                    break
        if len(out) != n or (o & 0x7FFF) + (q - o) > 0x8000:
            return None
        return bytes(out), q - o
    except IndexError:
        return None


def nw_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    heads = {}
    best = [(0, 0)] * n
    for i in range(n):
        key = d[i:i + 3]
        bl = bd = 0
        if len(key) == 3:
            c = 0
            lim = min(34, n - i)
            for s0 in reversed(heads.get(key, ())):
                if i - s0 > 2048 or c > 1024:
                    break
                c += 1
                L = 3
                while L < lim and d[s0 + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s0
                    if L == lim:
                        break
            heads.setdefault(key, []).append(i)
        best[i] = (bl, bd)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd = best[i]
        for L in range(3, bl + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, (L, bd)
        cost[i] = c
        how[i] = h
    out = bytearray((1,)) + struct.pack('<H', n)
    i = t = 0
    fpos = 0
    while i < n:
        if not t & 15:
            fpos = len(out)
            out += b'\0\0'
        h = how[i]
        if h is None:
            out.append(d[i])
            i += 1
        else:
            L, dist = h
            out[fpos + (t & 15 >= 8)] |= 1 << (t & 7)
            out += struct.pack('<H', (dist - 1) | (L - 3) << 11)
            i += L
        t += 1
    return bytes(out)


def nw_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if not _NW_DEC.search(b):
        return []
    blocks = {}

    def add(o, ref):
        if o not in blocks:
            x = nw_decode(b, o)
            if not x:
                return False
            blocks[o] = [x, []]
        if ref:
            blocks[o][1].append(ref)
        return True
    for m in _NW_TAB.finditer(b):
        bank = m.group(1)[0]
        lo = m.group(3)[0] | m.group(3)[1] << 8
        if lo < 0x8000:
            continue
        t = _nw_f2s(bank << 16 | lo)
        for k in range(1024):
            p = t + 3 * k
            if p + 3 > len(b):
                break
            a = b[p] | b[p + 1] << 8 | b[p + 2] << 16
            if not a & 0x8000 or _nw_f2s(a) >= len(b):
                break
            o = _nw_f2s(a)
            if b[o] == 0:
                continue
            if not add(o, ('t', hdr + p)):
                break
    for m in _NW_CODE.finditer(b):
        a = m.group(2)[0] << 16 | m.group(1)[0] | m.group(1)[1] << 8
        if a & 0x8000 and m.group(2)[0] < 0x80:
            o = _nw_f2s(a)
            if o < len(b) and b[o] == 1:
                add(o, ('c', hdr + m.start() + 1, hdr + m.start() + 6))
    if not blocks:
        return []
    # блоки, на які вказують записи рівнів (лише на місці): перебір поза знайденими
    spans = sorted((o, o + x[1]) for o, (x, _) in blocks.items())
    import bisect
    starts = [a for a, _ in spans]

    def inside(o):
        k = bisect.bisect_right(starts, o) - 1
        return k >= 0 and o < spans[k][1]
    o = b.find(b'\x01')
    while o >= 0 and o < len(b) - 3:
        if o not in blocks and (b[o + 1] | b[o + 2] << 8) >= 64 and not inside(o):
            x = nw_decode(b, o)
            if x:
                a = _nw_s(o)
                if b.count(bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16))) >= 2:
                    blocks[o] = [x, []]
        o = b.find(b'\x01', o + 1)
    res = []
    end = -1
    for o in sorted(blocks):
        x, rf = blocks[o]
        if o < end:
            continue
        res.append([hdr + o, len(x[0]), x[1], 'nwlz', {'refs': tuple(rf)}])
        end = o + x[1]
    return res


class NinjaWarriorsFmt(Fmt):
    """The Ninja Warriors: блоки з таблиці й коду можна переносити (у межах одного банку)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4].get('refs', ()) if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def bank_size(self, dlg):
        return 0x8000           # розпаковувач читає блок у межах одного банку

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено (адреса в записах рівня): замінити можна лише на тому ж місці.', True)
        if tgt != dlg.entry[0] and self._lo2m(dlg.entry):
            n = len(dlg.blob) if getattr(dlg, 'blob', None) else dlg.entry[2]
            if tgt + n > 0x200000:
                return (self._LO2M, False)
        return None

    _LO2M = ('Блок має лежати в перших 2 МБ рому: частину блоків гра підвантажує частинами між кадрами, '
             'і з адрес далі 2 МБ вони не працюють.')

    def _lo2m(self, e):
        return len(e) > 4 and isinstance(e[4], dict) and e[4].get('lo2m')

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0] and self._lo2m(dlg.entry) and tgt + len(blob) > 0x200000:
            return ('Не можна вставити', self._LO2M + ' Обери вільне місце в перших 2 МБ або заміни блок на місці.')
        return None

    def repoint(self, app, entry, target, ptrs):
        a = _nw_s(target - snes_copier_header(app.rom))
        n = 0
        for x in self._refs(entry):
            if x[1] not in ptrs:
                continue
            if x[0] == 't':
                app.rom[x[1]:x[1] + 3] = bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16))
            elif x[0] == 'r':                     # запис Power Rangers: банк без старшого біта
                app.rom[x[1]:x[1] + 2] = bytes((a & 0xFF, a >> 8 & 0xFF))
                app.rom[x[2]] = a >> 16 & 0x7F
            else:
                app.rom[x[1]:x[1] + 2] = bytes((a & 0xFF, a >> 8 & 0xFF))
                app.rom[x[2]] = a >> 16
            n += 1
        if target != entry[0] and n == len(self._refs(entry)) and not entry[4].get('keep'):
            # старий блок більше ніхто не читає — затираємо, щоб сканер не показував його вдруге
            app.rom[entry[0]:entry[0] + entry[2]] = b'\xff' * entry[2]
        return n

    def reprobe(self, app, e):
        x = nw_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'nwlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = nw_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'nwlz', entry[4]]] if x else []


# =====================================================================
#  Wild Guns (SNES, LoROM): той самий формат блоків, що й у The Ninja Warriors ([01][u16 розмір] + LZSS),
#  але інший розпаковувач (тип блоку — індекс у таблиці переходів: 0 — без стиснення, 1 — LZSS, 2 — RLE слів
#  для карт). Адреси — 3-байтні вказівники в таблицях і в коді (LDA #lo / STA $E0 / LDA #банк / STA $E2).
#  Вказівники беремо лише з таблиць (кілька вказівників на блоки поспіль) поза стисненими даними й з коду;
#  блоки без вказівника (щільно поруч зі знайденими) — лише заміна на місці.
#  Gundam W Endless Duel: той самий розпаковувач (із PHY/PLY), таблиця вказівників $1F:8000; блоки типу 2
#  (RLE слів) там теж графіка — беремо їх за тими ж таблицями. Частину блоків гра розпаковує частинами між
#  кадрами ($80:9972), і з банків $40+ (далі 2 МБ) вони не працюють — переносити лише в перші 2 МБ.
# =====================================================================
_WG_DEC = _re.compile(rb'\x8b\x4b\xab\x5a?\xa7\xe0\x29\xff\x00\x0a\xaa\xfc..\x7a?\xab\x6b', _re.S)


def nww_decode(r, o):
    """Тип 2 (RLE слів): [02][розмір u16][останній байт, якщо розмір непарний] + команди:
    c & $C0 = 0 — (c & $3F) + 1 слів як є; $40 — слово (c & $3F) + 2 рази; $80 — те саме з +1 щоразу; $C0 — з −1."""
    N = len(r)
    if o + 4 > N or r[o] != 2:
        return None
    S = r[o + 1] | r[o + 2] << 8
    x = o + 3
    E = None
    if S & 1:
        E = r[x]
        x += 1
    end = S & ~1
    out = bytearray()
    try:
        while len(out) < end:
            c = r[x]
            x += 1
            t = c & 0xC0
            k = c & 0x3F
            if t == 0:
                if x + 2 * (k + 1) > N:
                    return None
                out += r[x:x + 2 * (k + 1)]
                x += 2 * (k + 1)
            else:
                v = r[x] | r[x + 1] << 8
                x += 2
                st = 0 if t == 0x40 else (1 if t == 0x80 else -1)
                for _ in range(k + 2):
                    out += bytes((v & 255, v >> 8))
                    v = (v + st) & 0xFFFF
    except IndexError:
        return None
    if len(out) != end:
        return None
    if E is not None:
        out.append(E)
    return bytes(out), x - o


def nww_encode(data):
    d = bytes(data)
    S = len(d)
    if not 1 <= S <= 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65535 байтів.')
    end = S & ~1
    w = [d[i] | d[i + 1] << 8 for i in range(0, end, 2)]
    n = len(w)
    run = [[0] * (n + 1) for _ in range(3)]    # найдовші серії: однакові, +1, −1
    for i in range(n - 1, -1, -1):
        for t, st in enumerate((0, 1, -1)):
            run[t][i] = 1 + run[t][i + 1] if i + 1 < n and w[i + 1] == (w[i] + st) & 0xFFFF else 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = INF
        h = None
        for k in range(1, min(64, n - i) + 1):
            v = 1 + 2 * k + cost[i + k]
            if v < c:
                c, h = v, (0, k)
        for t in range(3):
            m = min(65, run[t][i])
            if m >= 2:
                for mm in (m, 2) if m > 2 else (2,):
                    v = 3 + cost[i + mm]
                    if v < c:
                        c, h = v, (t + 1, mm)
                if m > 2:
                    for mm in range(3, m):
                        v = 3 + cost[i + mm]
                        if v < c:
                            c, h = v, (t + 1, mm)
        cost[i] = c
        how[i] = h
    out = bytearray((2, S & 255, S >> 8))
    if S & 1:
        out.append(d[-1])
    i = 0
    while i < n:
        t, k = how[i]
        if t == 0:
            out.append(k - 1)
            for j in range(i, i + k):
                out += bytes((w[j] & 255, w[j] >> 8))
        else:
            out.append((0x40, 0x80, 0xC0)[t - 1] | (k - 2))
            out += bytes((w[i] & 255, w[i] >> 8))
        i += k
    return bytes(out)


class NatsumeWordRleFmt(NinjaWarriorsFmt):
    """Тип 2 (RLE слів) з тих самих таблиць: переносити можна в межах одного банку."""

    def reprobe(self, app, e):
        x = nww_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'natw', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = nww_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'natw', entry[4]]] if x else []


def wg_scan(rom):
    r = bytes(rom)
    if snes_copier_header(r) or not _WG_DEC.search(r):
        return []
    n = len(r)
    nb = n >> 15
    cache = {}

    def dec(o):
        if o not in cache:
            x = nw_decode(r, o) if r[o] == 1 else None
            cache[o] = x if x and len(x[0]) >= 16 else None
        return cache[o]
    ptr = {}
    for i in range(n - 3):
        a = r[i] | r[i + 1] << 8
        b = r[i + 2]
        if a < 0x8000 or (b & 0x7F) >= nb:
            continue
        o = _nw_f2s(b << 16 | a)
        if r[o] == 1 and dec(o):
            ptr[i] = o
    code = {}
    for m in _NW_CODE.finditer(r):
        a = m.group(1)[0] | m.group(1)[1] << 8
        b = m.group(2)[0]
        if a < 0x8000 or (b & 0x7F) >= nb:
            continue
        o = _nw_f2s(b << 16 | a)
        if r[o] == 1 and dec(o):
            code.setdefault(o, []).append(('c', m.start() + 1, m.start() + 6))
    # Power Rangers: The Movie — записи по 8 байтів [00 00][банк][00][адреса lo hi][куди у VRAM], кілька поспіль
    rec = {}
    for m in _re.finditer(rb'(?=\x00\x00([\x00-\x3f])\x00(.)([\x80-\xff]))', r, _re.S):
        i = m.start()
        b = m.group(1)[0]
        if b >= nb:
            continue
        o = _nw_f2s(b << 16 | m.group(2)[0] | m.group(3)[0] << 8)
        if r[o] == 1 and dec(o):
            rec[i] = o
    for i, o in rec.items():
        if i - 8 in rec or i + 8 in rec:
            code.setdefault(o, []).append(('r', i + 4, i + 2))
    blocks = set(ptr.values()) | set(code)
    spans = sorted((o, o + dec(o)[1]) for o in blocks)
    starts = [a for a, _b in spans]
    import bisect

    def inside(i):
        k = bisect.bisect_right(starts, i) - 1
        return k >= 0 and i < spans[k][1]
    refs = {o: list(code.get(o, ())) for o in blocks}
    for i, o in ptr.items():
        if (i - 3 in ptr or i + 3 in ptr) and not inside(i) and not inside(i + 2):
            refs[o].append(('t', i))
    # блоки без знайдених вказівників, що лежать щільно поруч зі знайденими (лише заміна на місці)
    cand = {}
    o = r.find(b'\x01')
    while 0 <= o < n - 3:
        if o not in blocks and (r[o + 1] | r[o + 2] << 8) >= 64 and not inside(o):
            x = dec(o)
            if x and x[1] < len(x[0]):
                cand[o] = o + x[1]
        o = r.find(b'\x01', o + 1)
    known = {a: b for a, b in spans}

    def pad(e):            # після заміни на місці залишок старого блоку заповнено $FF
        while e < n and r[e] == 0xFF:
            e += 1
        return e
    # ланцюжки суміжних потоків: беремо ті, що торкаються знайденого блоку або мають ≥3 ланки
    allb = dict(cand)
    allb.update(known)
    nxt = {}
    for c, ce in allb.items():
        for e2 in (ce, pad(ce)):
            if e2 in allb and e2 != c:
                nxt[c] = e2
                break
    prv = {v: k for k, v in nxt.items()}
    seen = set()
    for c in sorted(allb):
        if c in seen or c in prv:
            continue
        chain = [c]
        while chain[-1] in nxt and nxt[chain[-1]] not in seen and len(chain) < 4096:
            chain.append(nxt[chain[-1]])
        seen.update(chain)
        if len(chain) >= 3 or any(x in known for x in chain):
            for x in chain:
                if x in cand:
                    blocks.add(x)
                    refs[x] = []
    # тип 2 (RLE слів) — лише за таблицями вказівників (поруч інші вказівники на блоки) і кодом
    p2 = {}
    c2 = {}
    for i in range(n - 3):
        a = r[i] | r[i + 1] << 8
        b = r[i + 2]
        if a < 0x8000 or (b & 0x7F) >= nb:
            continue
        o = _nw_f2s(b << 16 | a)
        if o in blocks or r[o] != 2 or inside(i) or inside(i + 2):
            continue
        if o not in c2:
            x = nww_decode(r, o)
            c2[o] = x if x and len(x[0]) >= 32 and o // 0x8000 == (o + x[1] - 1) // 0x8000 else None
        if c2[o]:
            p2[i] = (o, c2[o])
    w2 = {}
    for i, (o, x) in p2.items():
        if i - 3 in ptr or i + 3 in ptr or i - 3 in p2 or i + 3 in p2:
            w2.setdefault(o, [x, []])[1].append(('t', i))
    res = []
    for o in blocks:
        res.append([o, len(dec(o)[0]), dec(o)[1], 'nwlz', {'refs': tuple(refs[o]), 'keep': 1, 'lo2m': 1}])
    for o, (x, rf) in w2.items():
        res.append([o, len(x[0]), x[1], 'natw', {'refs': tuple(rf), 'keep': 1, 'lo2m': 1}])
    res.sort(key=lambda e: e[0])
    out = []
    end = -1
    for e in res:
        if e[0] < end:
            continue
        out.append(e)
        end = e[0] + e[2]
    return out


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
# =====================================================================
#  Croc 2 (GBC, теж Natsume): той самий LZSS, але інший розпаковувач, без таблиць завантажувачів.
#  Запис: [режим][розмір lo hi] + дані; режим 0 — без стиснення, 1 — LZSS (розпакування прямо у VRAM).
#  LZSS: слово прапорців (16 біт, молодший біт першим): 0 — літерал,
#  1 — пара lo, hi: довжина (hi >> 3) + 3, відстань ((hi & 7) << 8 | lo) + 1.
#  Записи йдуть ланцюжками (гра читає наступний одразу за попереднім) або за адресами з коду й таблиць,
#  тому — лише заміна на місці.
# =====================================================================
_C2_SIG = bytes.fromhex('d1d51a6f131ae607671acb3fcb3fcb3fe61fc603')


def c2_lz(r, q, size):
    """(дані, кінець, перебіг): перебіг — скільки байтів остання копія записала понад розмір."""
    out = bytearray()
    try:
        while len(out) < size:
            fl = r[q] | r[q + 1] << 8
            q += 2
            for k in range(16):
                if len(out) >= size:
                    break
                if not fl >> k & 1:
                    out.append(r[q])
                    q += 1
                else:
                    lo, hi = r[q], r[q + 1]
                    q += 2
                    n = (hi >> 3) + 3
                    s = len(out) - ((hi & 7) << 8 | lo) - 1
                    if s < 0:
                        return None
                    for i in range(n):
                        out.append(out[s + i])
    except IndexError:
        return None
    return bytes(out[:size]), q, len(out) - size


def c2_enc(data):
    d = bytes(data)
    N = len(d)
    chains = {}
    ml = [0] * N
    md = [0] * N
    for i in range(N):
        if i + 3 <= N:
            key = d[i:i + 3]
            ch = chains.get(key)
            if ch:
                lim = min(34, N - i)
                bl = 0
                cnt = 0
                for s in reversed(ch):
                    if i - s > 2048:
                        break
                    cnt += 1
                    if cnt > 1024:
                        break
                    if bl >= 3 and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, ml[i], md[i] = L, L, i - s
                        if L == lim:
                            break
                ch.append(i)
            else:
                chains[key] = [i]
    INF = 1 << 60
    cost = [INF] * (N + 1)
    how = [1] * (N + 1)
    cost[N] = 0
    for i in range(N - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = 0
    while i < N:
        fp = len(out)
        out += b'\0\0'
        f = 0
        for k in range(16):
            if i >= N:
                break
            L = how[i]
            if L == 1:
                out.append(d[i])
                i += 1
            else:
                f |= 1 << k
                x = md[i] - 1
                out += bytes((x & 0xFF, (L - 3) << 3 | x >> 8))
                i += L
        out[fp] = f & 0xFF
        out[fp + 1] = f >> 8
    return bytes(out)


def c2_scan(rom):
    r = bytes(rom)
    if r.find(_C2_SIG) < 0:
        return []
    cand = {}
    loose = {}
    for o in range(len(r) - 4):
        if r[o] != 1 or r[o + 3] & 1:
            continue
        sz = r[o + 1] | r[o + 2] << 8
        if not 2 <= sz <= 0x4000:
            continue
        x = c2_lz(r, o + 3, sz)
        if not x or x[2]:
            continue
        cl = x[1] - o
        if cl >= sz or (x[1] - 1) // 0x4000 != o // 0x4000:
            continue
        if sz % 16 == 0 and sz >= 16:
            cand[o] = (sz, cl)
        else:
            loose[o] = (sz, cl)
    # записи нестандартного розміру — лише в ланцюжку з іншими
    ends = {o + v[1] for o, v in cand.items()}
    for o, v in loose.items():
        if o in ends or o + v[1] in cand:
            cand[o] = v
    out = []
    last = -1
    for o in sorted(cand):
        sz, cl = cand[o]
        if o < last:
            continue
        out.append([o, sz, cl, 'natc', {}])
        last = o + cl
    return out


class C2Fmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'гра читає записи ланцюжком і за адресами в коді'

    def reprobe(self, app, e):
        r = app.rom
        if r[e[0]] != 1:
            return None
        sz = r[e[0] + 1] | r[e[0] + 2] << 8
        x = c2_lz(r, e[0] + 3, sz)
        return [e[0], sz, x[1] - e[0], e[3], e[4]] if x and not x[2] else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    if platform == 'snes':
        return _NW_DEC.search(bytes(rom)) is not None or _WG_DEC.search(bytes(rom)) is not None
    r = bytes(rom)
    return platform == 'gb' and (nat_detect(rom) or r.find(_NGS_SIG) >= 0 or r.find(_C2_SIG) >= 0)


def scan_tables(rom, platform):
    if platform == 'snes':
        return nw_scan(rom) or wg_scan(rom)
    if platform != 'gb':
        return []
    nat = nat_scan(rom)
    # той самий формат: записи, знайдені за завантажувачами, головніші; пошук за заголовком додає
    # лише ті, що з ними не перетинаються (ланцюжки, адреси в коді)
    ext = c2_scan(rom)
    if nat and ext:
        sp = sorted((e[0], e[0] + e[2]) for e in nat)
        st = [a for a, _b in sp]
        keep = []
        for e in ext:
            i = _bisect.bisect_right(st, e[0])
            if not any(a < e[0] + e[2] and e[0] < b for a, b in sp[max(0, i - 1):i + 1]):
                keep.append(e)
        ext = keep
    return nat + ngs_scan(rom) + ext


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'natc':
        sz = rom[e[0] + 1] | rom[e[0] + 2] << 8
        x = c2_lz(rom, e[0] + 3, sz)
        return (x[0], x[1] - e[0]) if x else None
    if e[3] == 'nwlz':
        return nw_decode(rom, e[0])
    if e[3] == 'natw':
        return nww_decode(rom, e[0])
    if e[3] == 'ngsc':
        r = ngs_decode(rom, e[0])
        return (r[0], r[1] - e[0]) if r else None
    return nat_decode(rom, e[0])


def pack(data, kind, meta):
    if not data:
        raise ValueError('Порожні дані.')
    if kind == 'natc':
        data = bytes(data)
        if len(data) > 0xFFFF:
            raise ValueError('Розмір даних — від 1 до 65535 байтів.')
        return bytes((1, len(data) & 0xFF, len(data) >> 8)) + c2_enc(data)
    if kind == 'nwlz':
        return nw_encode(data)
    if kind == 'natw':
        return nww_encode(data)
    if kind == 'ngsc':
        d = bytes(data)
        n = meta.get('n') if isinstance(meta, dict) else None
        if n:
            d = d[:n] + bytes(max(0, n - len(d)))
        return ngs_encode(d)
    return nat_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('nwlz', 'natc', 'natw'):
        return None
    if kind == 'ngsc':
        r = ngs_decode(rom, off, max(max_size, 0x4000))
        return (len(r[0]), r[1] - off) if r else None
    r = nat_decode(rom, off, max(max_size, 0x10000))
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'natlz': NatsumeFmt, 'ngsc': NgsFmt, 'nwlz': NinjaWarriorsFmt, 'natc': C2Fmt, 'natw': NatsumeWordRleFmt}
