# -*- coding: utf-8 -*-
"""Плагін Rozpack. Бітовий LZ 2n Productions (007: The World Is Not Enough, GBC) — той самий формат
у Bionic Commando: Elite Forces (GBC), там же RLE карт рівнів, і в Asterix: Search for Dogmatix (GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import bisect as _bisect

API = 1
NAME = '2n LZ (007: The World Is Not Enough, Bionic Commando: Elite Forces, Asterix: Search for Dogmatix)'
PLATFORMS = ('gb',)
ORDER = 78
FORMATS = {'twlz': '2n LZ (бітовий)', 'bcrle': 'RLE карт (Bionic Commando)'}


# =====================================================================
#  Потік бітів (старший біт першим, запас бітів — у тому ж байті, що й маркер), байти між ними:
#    0 + байт                      — байт як є
#    1 1 0 + байт                  — копія 2 байтів, відстань 1–256
#    1 1 1 0 + зсув                — копія 3 байтів
#    1 0 x 0 + зсув                — 4–5 байтів
#    1 0 x 1 y: (x,y)≠(1,1) + зсув — 6–8 байтів; 1 0 1 1 1 + 4 біти — 12–72 байти як є
#    1 1 1 1 + n: n=0 — кінець, інакше n+8 байтів + зсув
#    зсув: 0 | 1 B 0 (старший 1 або 2–3) | 1 B 1 E F [G] (4–15) — старша частина, потім молодший байт.
#  У першому байті два старші біти не використовуються. Розпаковувач — $0516 у банку 0.
#  Блоки описують 8-байтові записи екранів: [1 = стиснено][банк][адреса][ширина][висота][…][тип].
# =====================================================================
_TW_SIG = _re.compile(rb'\x37\x2a\x8f\x87\xc3..', _re.S)
_TW_SIG2 = bytes.fromhex('01020087')

class _TwBad(Exception):
    pass
def tw_decode(rom, off, max_out=0x10000):
    n=len(rom); st={'p':off,'a':0}
    def rd():
        p=st['p']
        if p>=n: raise _TwBad
        st['p']=p+1; return rom[p]
    def getbit():
        a=st['a']; c=a>>7; a=(a<<1)&0xFF
        if a==0:
            b=rd(); a=((b<<1)|1)&0xFF; c=b>>7
        st['a']=a; return c
    out=bytearray()
    try:
        b=rd(); st['a']=((b<<1)|1)&0xFF
        st['a']=(st['a']<<1)&0xFF            # 0522: перший біт відкидається
        while True:
            if not getbit():
                out.append(rd()); 
                if len(out)>max_out: return None
                continue
            c=2; b=0
            if not getbit():                  # 0574
                c=c*2+getbit()
                if getbit():
                    c=(c-1)*2+getbit()
                    if c==9:                  # серія байтів як є
                        for k in range(4): b=(b<<1)|getbit()
                        for k in range(4*(b+3)): out.append(rd())
                        continue
                short=False
            else:                             # 05F6
                if not getbit():
                    short=True                # довжина 2, зсув 1 байт
                else:
                    c=3
                    if getbit():
                        c=rd()
                        if c==0:
                            if getbit(): continue
                            break
                        c+=8
                        if c>255: return None   # 8-бітний лічильник у грі
                    short=False
            if not short:                     # 058D: старший байт зсуву
                if getbit():
                    b=getbit()
                    if getbit():              # 0614
                        b=((b<<1)|getbit())|4
                        if not getbit():
                            b=(b<<1)|getbit()
                    else:
                        if not b:
                            b=2|getbit()
            o=((b<<8)|rd())+1
            if o>len(out): return None
            for k in range(c): out.append(out[-o])
            if len(out)>max_out: return None
    except _TwBad:
        return None
    return bytes(out), st['p']-off


def _offbits(b):
    return 1 if b == 0 else 3 if b == 1 else 4 if b < 4 else 5 if b < 8 else 6
def _lenbits(L):
    return 4 if L <= 5 else 5 if L <= 8 else 3 if L == 3 else 12
def tw_encode(data):
    d = bytes(data); n = len(d)
    INF = 1 << 40
    pos = {}
    for i in range(n - 1):
        pos.setdefault(d[i:i + 2], []).append(i)
    cost = [INF] * (n + 1); how = [None] * (n + 1)
    cost[n] = 4 + 8 + 1
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]; h = ('l',)
        # серія байтів як є: 12..72, кратно 4
        for L in range(12, min(72, n - i) + 1, 4):
            v = 9 + 8 * L + cost[i + L]
            if v < best: best, h = v, ('r', L)
        lst = pos.get(d[i:i + 2]) if i + 1 < n else None
        if lst:
            k = _bisect.bisect_left(lst, i) - 1
            cls = {}
            steps = 0
            lim = min(255, n - i)      # лічильник у декодері 8-бітний: rd()+8 ≤ 255
            while k >= 0 and steps < 256:
                s = lst[k]; o = i - s
                if o > 4096: break
                k -= 1; steps += 1
                L = 2
                while L < lim and d[s + L] == d[i + L]: L += 1
                b = (o - 1) >> 8
                c = _offbits(b)
                if L > cls.get(c, (0, 0))[0]: cls[c] = (L, o)
                if o <= 256 and L >= 2:
                    v = 11 + cost[i + 2]
                    if v < best: best, h = v, ('m', 2, o)
                if L == lim and c == 1:
                    break                      # найдовший збіг із найкоротшим зсувом — далі не краще
            for c, (L, o) in cls.items():
                for m in range(3, L + 1):
                    lb = 4 if m == 3 else 4 if m <= 5 else 5 if m <= 8 else 12
                    v = lb + c + 8 + cost[i + m]
                    if v < best: best, h = v, ('m', m, o)
        cost[i] = best; how[i] = h
    # видача
    out = bytearray([0]); st = {'fp': 0, 'nb': 6}
    def bit(x):
        if st['nb'] == 0:
            st['fp'] = len(out); out.append(0); st['nb'] = 8
        st['nb'] -= 1
        if x: out[st['fp']] |= 1 << st['nb']
    def bits(v, k):
        for j in range(k - 1, -1, -1): bit((v >> j) & 1)
    def offs(o):
        v = o - 1; b = v >> 8
        if b == 0: bit(0)
        elif b == 1: bits(0b110, 3)
        elif b < 4: bits(0b100, 3); bit(b & 1)
        elif b < 8: bit(1); bit((b >> 1) & 1); bit(1); bit(b & 1); bit(1)
        else:
            bb = b >> 1
            bit(1); bit((bb >> 1) & 1); bit(1); bit(bb & 1); bit(0); bit(b & 1)
        out.append(v & 0xFF)
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'l':
            bit(0); out.append(d[i]); i += 1
        elif h[0] == 'r':
            L = h[1]; bits(0b10111, 5); bits(L // 4 - 3, 4); out.extend(d[i:i + L]); i += L
        else:
            _, L, o = h
            bit(1)
            if L == 2:
                bit(1); bit(0); out.append((o - 1) & 0xFF)
            elif L == 3:
                bits(0b110, 3); offs(o)
            elif L <= 5:
                bit(0); bit(L - 4); bit(0); offs(o)
            elif L <= 8:
                x = (L - 6) >> 1; y = (L - 6) & 1
                bit(0); bit(x); bit(1); bit(y); offs(o)
            else:
                bits(0b111, 3); out.append(L - 8); offs(o)
            i += L
    bits(0b1111, 4); out.append(0); bit(0)
    return bytes(out)


def tw_tables(rom):
    """[(початок, кінець)] таблиць записів екранів."""
    if not _TW_SIG.search(rom, 0, min(len(rom), 0x4000)) or rom.find(_TW_SIG2, 0, 0x4000) < 0:
        return []
    n = len(rom)
    nb = n // 0x4000

    def rec(p):
        return p + 8 <= n and rom[p] in (0, 1) and 0 < rom[p + 1] < nb and 0x40 <= rom[p + 3] < 0x80
    cache = {}

    def dec(o):
        if o not in cache:
            cache[o] = tw_decode(rom, o)
        return cache[o]
    res = []
    p = 0x4000
    while p < n - 24:
        if rec(p) and rec(p + 8) and rec(p + 16):
            q = p
            while rec(q + 8):
                q += 8
            comp = [x for x in range(p, q + 8, 8) if rom[x] == 1]
            if q + 8 - p >= 32 * 8 and len(comp) >= 2 and all(dec(tw_off(rom, x)) for x in comp):
                res.append((p, q + 8))
                p = q + 8
                continue
        p += 1
    return res


def tw_off(rom, p):
    return rom[p + 1] * 0x4000 + (rom[p + 2] | (rom[p + 3] << 8)) - 0x4000


def tw_scan(rom):
    refs = {}
    for a, b in tw_tables(rom):
        for p in range(a, b, 8):
            if rom[p] == 1:
                refs.setdefault(tw_off(rom, p), []).append(p + 1)
    res = []
    for o in sorted(refs):
        r = tw_decode(rom, o)
        if r:
            res.append([o, len(r[0]), r[1], 'twlz', tuple(refs[o])])
    return res


# =====================================================================
#  Bionic Commando: Elite Forces (GBC). Той самий бітовий LZ (розпаковувач у банку 0 — вбудований
#  варіант), таблиці записів [банк][lo][hi] у банку 0 — LDHL таблиця / ADD HL,BC / LD A,[HL+] / LD [$2000],A.
#  Карти рівнів — RLE: байт n: біт 7 = 1 — повтор наступного байта (n & $7F) разів, інакше (n & $7F)
#  байтів як є (0 означає 256). Довжини в потоці немає: гра розпаковує скільки треба ($100 або $400).
#  Карта ділянки — один потік на 128·n байтів; таблиця з n слів указує на його початок і на кожні
#  наступні 128 байтів (4 рядки по 32 тайли) — звідти гра починає розпаковувати при прокручуванні.
#  Записи ділянок [банк][таблиця тайлів][таблиця атрибутів] шукає код $422E банку $7F:
#  рівень → список ділянок → записи (до байта 0).
# =====================================================================
_BC_LZTAB = _re.compile(rb'\x21(..)\x09\x2a\xea\x00\x20', _re.S)
_BC_LEVELS = _re.compile(rb'\xfa..\x3d\x26\x00\x6f\x29\x44\x4d\x29\x29\x09\x01(..)\x09\x2a\x66\x6f\xc9', _re.S)


def bc_lz_scan(rom):
    n = len(rom)
    m = _TW_SIG.search(rom, 0, min(n, 0x4000))
    if not m:
        return []
    e = m.start()
    tabs = []
    for c in _re.finditer(_re.escape(bytes([0xCD, e & 0xFF, e >> 8])), rom[:0x4000]):
        h = c.start()
        t = None
        for mm in _BC_LZTAB.finditer(rom, max(0, h - 48), h):
            t = mm.group(1)[0] | mm.group(1)[1] << 8
        if t is not None and t < 0x4000:
            tabs.append(t)
    tabs = sorted(set(tabs))
    refs = {}
    for k, t in enumerate(tabs):
        lim = tabs[k + 1] if k + 1 < len(tabs) else t + 3 * 64
        for p in range(t, lim - 2, 3):
            a = rom[p + 1] | rom[p + 2] << 8
            if not (0 < rom[p] < n // 0x4000 and 0x4000 <= a < 0x8000):
                break
            o = rom[p] * 0x4000 + a - 0x4000
            if not tw_decode(rom, o):
                break
            refs.setdefault(o, []).append(p)
    res = []
    for o in sorted(refs):
        r = tw_decode(rom, o)
        res.append([o, len(r[0]), r[1], 'twlz', tuple(refs[o])])
    return res


def bc_rle_stream(rom, off, n):
    """Потік карти на 128·n байтів: (дані, довжина, адреси входів кожні 128 байтів) або None."""
    L = n * 128
    out = bytearray()
    p = off
    ent = [off]
    N = len(rom)
    while len(out) < L:
        if p >= N:
            return None
        b = rom[p]
        c = (b & 0x7F) or 256
        p += 1
        if b & 0x80:
            if p >= N:
                return None
            out += bytes((rom[p],)) * c
            p += 1
        else:
            if p + c > N:
                return None
            out += rom[p:p + c]
            p += c
        if len(out) % 128 == 0 and len(out) < L:
            ent.append(p)
    if len(out) != L or len(ent) != n:
        return None
    return bytes(out), p - off, ent


def bc_rle_encode(data):
    """RLE так, щоб кожні 128 байтів починалися з нової команди (точки входу таблиці)."""
    d = bytes(data)
    if not d or len(d) % 128:
        raise ValueError('Розмір карти має бути кратним 128 байтам (4 рядки по 32 тайли).')
    out = bytearray()
    for s in range(0, len(d), 128):
        seg = d[s:s + 128]
        m = len(seg)
        cost = [0] * (m + 1)
        how = [None] * (m + 1)
        for i in range(m - 1, -1, -1):
            best = None
            k = 1
            while i + k < m and k < 127 and seg[i + k] == seg[i]:
                k += 1
            for L in range(2, k + 1):
                v = 2 + cost[i + L]
                if best is None or v < best[0]:
                    best = (v, 'r', L)
            for L in range(1, min(127, m - i) + 1):
                v = 1 + L + cost[i + L]
                if best is None or v < best[0]:
                    best = (v, 'l', L)
            cost[i], how[i] = best[0], best[1:]
        i = 0
        while i < m:
            t, L = how[i]
            if t == 'r':
                out += bytes((0x80 | L, seg[i]))
            else:
                out.append(L)
                out += seg[i:i + L]
            i += L
    return bytes(out)


def bc_rle_scan(rom):
    n = len(rom)
    m = _BC_LEVELS.search(rom)
    if not m or not _TW_SIG.search(rom, 0, min(n, 0x4000)):
        return []
    bk = m.start() // 0x4000
    base = bk * 0x4000 - 0x4000

    def w(p):
        return rom[p] | rom[p + 1] << 8
    lv = base + (m.group(1)[0] | m.group(1)[1] << 8)
    l0 = w(lv)
    if not 0x4000 <= l0 < 0x8000:
        return []
    # списки ділянок ідуть від списку першого рівня до першого запису
    end = 0x8000
    q = l0
    recs = set()
    while q < end and base + q + 1 < n:
        x = w(base + q)
        if x:
            if not 0x4000 <= x < 0x8000:
                break
            recs.add(x)
            end = min(end, x)
        q += 2
    streams = {}
    for a in sorted(recs):
        p = base + a
        k = 0
        while p + 5 <= n and rom[p] and k < 64:
            b2 = rom[p]
            t, at = w(p + 1), w(p + 3)
            p += 5
            k += 1
            nn = (at - t) // 2
            if not (0 < b2 < n // 0x4000 and 0x4000 <= t < at < 0x8000 and 0 < nn <= 64 and not (at - t) % 2):
                continue
            for tab in (t, at):
                tp = b2 * 0x4000 + tab - 0x4000
                es = [b2 * 0x4000 + w(tp + 2 * i) - 0x4000 for i in range(nn)]
                st = bc_rle_stream(rom, es[0], nn)
                if st and st[2] == es and (es[0] + st[1] - 1) // 0x4000 == es[0] // 0x4000:
                    streams.setdefault(es[0], set()).add((tp, nn))
    res = []
    last = -1
    for o in sorted(streams):
        nn = max(x[1] for x in streams[o])
        st = bc_rle_stream(rom, o, nn)
        if o < last or not st:
            continue
        res.append([o, len(st[0]), st[1], 'bcrle', (tuple(sorted(streams[o])), nn)])
        last = o + st[1]
    return res


class BcRleFmt(Fmt):
    """Карти рівнів Bionic Commando: Elite Forces. Таблиця входів має n слів (кожні 128 байтів),
    банк записаний у записі ділянки разом з іншою таблицею — переносимо лише в межах банку."""
    WARN_BIGGER = True

    def _meta(self, e):
        m = e[4] if len(e) > 4 else None
        return m if isinstance(m, tuple) and len(m) == 2 else ((), 0)

    def pointers(self, app, e):
        return [tp for tp, _n in self._meta(e)[0]]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._meta(dlg.entry)[0]

    def bank_size(self, dlg):
        return 0x4000

    def _bank_free(self, app, off, size):
        bk = off // 0x4000
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        z = hi
        fill = app.rom[hi - 1]
        if fill in (0, 0xFF):                  # порожній хвіст банку
            while z > lo and app.rom[z - 1] == fill:
                z -= 1
        for e in app.entries:
            if lo <= e[0] < hi:
                z = max(z, e[0] + e[2])
        t = z + 2
        return t if t + size <= hi else None

    def free_target(self, dlg):
        return self._bank_free(dlg.app, dlg.entry[0], len(dlg.blob()))

    def end_target(self, dlg):
        t = self.free_target(dlg)
        return t if t is not None else dlg.entry[0]

    def target_problem(self, dlg, tgt):
        off = dlg.entry[0]
        if tgt != off and tgt // 0x4000 != off // 0x4000:
            return ('Адреса в іншому банку ROM: банк записаний у записі ділянки спільно з іншою картою. '
                    'Потрібне місце в банку %02X (%s–%s).' % (off // 0x4000, hx(off // 0x4000 * 0x4000),
                                                             hx(off // 0x4000 * 0x4000 + 0x3FFF)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        if p:
            return ('Інший банк', p[0])
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснена карта довша за оригінал і перезаписала б сусідні дані, а вільного '
                    'місця в банку %02X немає. Спростіть карту (довші ряди однакових тайлів стискаються краще).'
                    % (tgt // 0x4000))
        return None

    def place_lines(self, dlg, tgt, blob, lines):
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            fr = self.free_target(dlg)
            lines.append('Не поміщається: на %s байт довше за оригінал. %s' % (
                fmt(len(blob) - dlg.entry[2]),
                'Виберіть «У вільне місце» — у банку %02X воно є.' % (tgt // 0x4000) if fr is not None else
                'Вільного місця в банку %02X немає, а в інший банк карту перенести не можна.' % (tgt // 0x4000)))
            return True
        return None

    def _write_entries(self, app, entry, target, tabs):
        n = self._meta(entry)[1]
        st = bc_rle_stream(app.rom, target, n)
        if not st:
            return 0
        k = 0
        for tp, nn in tabs:
            for i in range(nn):
                a = 0x4000 | (st[2][i] & 0x3FFF)
                app.rom[tp + 2 * i], app.rom[tp + 2 * i + 1] = a & 0xFF, a >> 8
            k += 1
        return k

    def post_write(self, app, entry, target, state):
        if target == entry[0]:                 # на місці: точки входу всередині потоку могли зсунутися
            self._write_entries(app, entry, target, self._meta(entry)[0])

    def repoint(self, app, entry, target, ptrs):
        return self._write_entries(app, entry, target, [x for x in self._meta(entry)[0] if x[0] in ptrs])

    def reprobe(self, app, e):
        st = bc_rle_stream(app.rom, e[0], self._meta(e)[1] or 1)
        return [e[0], len(st[0]), st[1], 'bcrle', e[4]] if st else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        st = bc_rle_stream(app.rom, target, self._meta(entry)[1] or 1)
        return [[target, len(st[0]), st[1], 'bcrle', entry[4]]] if st else []


# =====================================================================
#  Asterix: Search for Dogmatix (GBC). Той самий бітовий LZ (розпаковувач $2103 у банку 0).
#  Адреси блоків розкидані: заголовки екранів [тайли VRAM 0][тайли VRAM 1] перед першим блоком,
#  карта екрана — одразу за другим; записи [+0B, +0D, +0F, +15 — блоки; +19 — банк]; записи
#  [блок][блок][банк][01]; LD HL,блок … LD A,банк / RST 28 / CALL $2103 у коді.
#  Банк записаний у коді й записах окремо від адреси — блоки замінюються лише на місці.
# =====================================================================
_AX_SIG = _re.compile(rb'\xef\x2a\xe5\x66\x6f\x11\x00\x88\xcd(..)\x3e\x01\xe0\x4f', _re.S)


def ax_scan(rom):
    r = bytes(rom)
    m = _AX_SIG.search(r, 0, min(len(r), 0x4000))
    if not m:
        return []
    ent = m.group(1)
    n = len(r)
    nb = n // 0x4000
    mv = memoryview(r)
    cache = {}
    res = {}

    def dec(bk, a):
        if not (0x4000 <= a < 0x8000 and 0 < bk < nb):
            return None
        o = bk * 0x4000 + a - 0x4000
        if o not in cache:
            x = tw_decode(mv[:(bk + 1) * 0x4000], o)   # потік не виходить за банк
            cache[o] = (o, x) if x and x[1] < len(x[0]) else None
        return cache[o]

    def add(t):
        if t:
            res.setdefault(t[0], [t[0], len(t[1][0]), t[1][1], 'twlz', None])

    def w(p):
        return r[p] | r[p + 1] << 8
    for bk in range(1, nb):
        base = bk * 0x4000
        for h in range(base, base + 0x4000 - 4):
            if w(h) != h - base + 0x4004:
                continue
            t0 = dec(bk, w(h))
            t1 = t0 and dec(bk, w(h + 2))
            if t1:
                add(t0)
                add(t1)
                add(dec(bk, w(h + 2) + t1[1][1]))
    for p in range(0, n - 0x1A):
        bk = r[p + 0x19]
        if not 0 < bk < nb:
            continue
        ws = [w(p + k) for k in (0x0B, 0x0D, 0x0F, 0x15)]
        if all(0x4000 <= x < 0x8000 for x in ws):
            ts = [dec(bk, x) for x in ws]
            if all(ts):
                for t in ts:
                    add(t)
    for p in range(0, n - 6):
        if r[p + 5] != 1 or not 0 < r[p + 4] < nb:
            continue
        w0, w1 = w(p), w(p + 2)
        if w0 != w1 and 0x4000 <= w0 < 0x8000 and 0x4000 <= w1 < 0x8000:
            t0 = dec(r[p + 4], w0)
            t1 = t0 and dec(r[p + 4], w1)
            if t1:
                add(t0)
                add(t1)
    for mm in _re.finditer(rb'\x3e(.)\xef[\xcd\xc3]' + _re.escape(ent), r[:0x4000], _re.S):
        bk = mm.group(1)[0]
        for k in range(mm.start() - 3, max(0, mm.start() - 24), -1):
            if r[k] == 0xC9:
                break
            if r[k] == 0x21:
                add(dec(bk, w(k + 1)))
    def kind(t, d=0):
        """Підпрограма банку 0: 'de' — розпаковує з DE (карта екрана), 'hl' — з HL, None."""
        if not t < 0x3FF0 or d > 2:
            return None
        if r[t] == 0xC5 and r[t + 1] == 0xCD:
            return kind(w(t + 2), d + 1)
        if r[t:t + 6] == b'\xf5\xd5\xef\x11\x00\x88' and r[t + 7:t + 9] == ent:
            return 'hl'
        if r.find(b'\x62\x6b\x11\x00\xd0', t, t + 20) >= 0 and r.find(b'\xcd' + ent, t, t + 24) >= 0:
            return 'de'
        return None
    for mm in _re.finditer(rb'\x3e(.)\x21(..)\x11(..)(?:\x06.)?[\xd7\xcd](..)', r, _re.S):
        k = kind(w(mm.start(4)))
        if k:
            add(dec(mm.group(1)[0], w(mm.start(2) if k == 'hl' else mm.start(3))))
    out = []
    end = 0
    for o in sorted(res):
        if o >= end:
            out.append(res[o])
            end = o + res[o][2]
    return out


# =====================================================================
#  Той самий LZ у заставках Digital Eclipse (Pooh and Tigger's Hunny Safari, GBC): копії розпаковувача
#  лежать у банках заставок ($37 2A 8F 87 C3; з INC HL перед ними — блок має ще 1 байт спереду).
#  Адреси — LD HL,адреса / LD DE,куди / CALL розпаковувача в тому ж банку. Лише заміна на місці.
# =====================================================================
def _tw_pre(e):
    m = e[4] if len(e) > 4 else None
    return m.get('pre', b'') if isinstance(m, dict) else b''


def tw_unpack(rom, e):
    pre = _tw_pre(e)
    x = tw_decode(rom, e[0] + len(pre))
    return (x[0], x[1] + len(pre)) if x else None


def tw_bank_scan(rom):
    r = bytes(rom)
    n = len(r)
    res = []
    for m in _re.finditer(rb'\x37\x2a\x8f\x87\xc3', r[0x4000:]):
        p = 0x4000 + m.start()
        bk = p // 0x4000
        skip = 1 if r[p - 1] == 0x23 else 0
        ent = (p - skip) % 0x4000 + 0x4000
        lo, hi = bk * 0x4000, min(n, (bk + 1) * 0x4000)
        for c in _re.finditer(rb'\x21(..)\x11(..)[\xcd\xc3]' + bytes((ent & 0xFF, ent >> 8)), r[lo:hi], _re.S):
            a = c.group(1)[0] | c.group(1)[1] << 8
            if not 0x4000 <= a < 0x8000:
                continue
            o = lo + a - 0x4000
            x = tw_decode(memoryview(r)[:hi], o + skip)
            if x:
                res.append([o, len(x[0]), x[1] + skip, 'twlz', {'pre': r[o:o + skip]} if skip else None])
    res.sort()
    out = []
    end = 0
    for e in res:
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


class TwFmt(Fmt):
    """007 TWINE: вказівники — у записах екранів [банк][адреса]."""
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(self._refs(e))

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def dialog_pointers(self, dlg):
        return sorted(self._refs(dlg.entry))

    def rom_limit(self, dlg):
        return 0x400000, '4 МБ (8-бітний номер банку в записах)'

    def post_write(self, app, entry, target, state):
        # ROM збільшився: MBC5 потребує розміру 2^n і правильного байта $0148
        n = len(app.rom)
        if n > (0x8000 << app.rom[0x148]) if app.rom[0x148] < 9 else False:
            size, code = 0x8000, 0
            while size < n:
                size <<= 1; code += 1
            app.rom.extend(b'\xFF' * (size - n))
            app.rom[0x148] = code
            x = 0
            for b in app.rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            app.rom[0x14D] = x                # контрольна сума заголовка (її перевіряє boot ROM)

    def bank_size(self, dlg):
        return 0x4000                  # розпаковувач читає через вікно $4000–$7FFF одного банку

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and tgt >= 0x400000:
            return ('Розпаковувач перемикає банки 8-бітним номером: блок має лежати в перших 4 МБ.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for p in self._refs(entry):
            if p in ptrs:
                a = 0x4000 | (target & 0x3FFF)
                app.rom[p], app.rom[p + 1], app.rom[p + 2] = target >> 14, a & 0xFF, a >> 8
                n += 1
        return n

    def reprobe(self, app, e):
        r = tw_unpack(app.rom, e)
        return [e[0], len(r[0]), r[1], 'twlz', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if _tw_pre(entry):
            return []
        r = tw_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'twlz', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'gb' and bool(_TW_SIG.search(rom, 0, min(len(rom), 0x4000))
                                     or _re.search(rb'\x37\x2a\x8f\x87\xc3', bytes(rom)[0x4000:]))


def scan_tables(rom, platform):
    if platform != 'gb':
        return []
    res = tw_bank_scan(rom)
    if _TW_SIG.search(rom, 0, min(len(rom), 0x4000)):
        have = {e[0] for e in res}
        res += [e for e in tw_scan(rom) + bc_lz_scan(rom) + bc_rle_scan(rom) + ax_scan(rom) if e[0] not in have]
    return res


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'bcrle':
        m = e[4] if len(e) > 4 and isinstance(e[4], tuple) else ((), e[1] // 128)
        st = bc_rle_stream(rom, e[0], m[1])
        return (st[0], st[1]) if st else None
    return tw_unpack(rom, e)


def pack(data, kind, meta):
    if not data:
        raise ValueError('Порожні дані.')
    if kind == 'bcrle':
        n = meta[1] if isinstance(meta, tuple) and len(meta) == 2 else 0
        if n and len(data) != n * 128:
            raise ValueError('Карта ділянки має бути рівно %d байтів (%d × 128).' % (n * 128, n))
        return bc_rle_encode(data)
    pre = meta.get('pre', b'') if isinstance(meta, dict) else b''
    return bytes(pre) + tw_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'bcrle':
        return None
    r = tw_decode(rom, off, max(max_size, 0x10000))
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'twlz': TwFmt, 'bcrle': BcRleFmt}
