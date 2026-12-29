# -*- coding: utf-8 -*-
"""Плагін Rozpack. Argonaut Games (SNES): Scooby-Doo Mystery — LZ з 9-бітними кодами.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Argonaut Games (SNES): Scooby-Doo Mystery'
PLATFORMS = ('snes',)
ORDER = 66
FORMATS = {'aglz': 'Argonaut LZ, 9-бітні коди (Scooby-Doo Mystery)'}

# =====================================================================
#  Блок: [розмір, 2 байти][перший байт як є][потік бітів, молодший біт першим].
#  Код 9 біт: < $100 — байт; $100 + 3 біти n — відстань стає довшою на n біт (спершу 8);
#  $101/$102 — кінець; $103…$1FF — (код & $FF) байтів, скопійованих з відстані (поле відстані) + 1.
#  Розпаковувач — $82:F9DD (до нього $82:FA9C). Адреси записані в коді по-різному (числа в командах,
#  таблиці), тож блоки шукаємо перебором: потік має дати рівно стільки байтів, скільки в заголовку.
#  Заміна лише на місці; розмір даних лишається тим самим.
# =====================================================================
_SIG = bytes.fromhex('8b8538863aa738a8b73248' '5aa53248e220a9548d3e00a96b8d4100')


def ag_dec(r, o, maxn=0xC000):
    N = len(r)
    if o + 4 > N:
        return None
    size = r[o] | r[o + 1] << 8
    if size == 0 or size > maxn:
        return None
    out = bytearray((r[o + 2],))
    y = o + 3
    bp = 0
    w = 8
    lim = size
    try:
        while True:
            # 9 біт
            v = (r[y] | r[y + 1] << 8 | (r[y + 2] << 16 if y + 2 < N else 0)) >> bp
            c = v & 0x1FF
            bp += 9
            y += bp >> 3
            bp &= 7
            if c < 0x100:
                out.append(c)
            elif c == 0x100:
                v = (r[y] | (r[y + 1] << 8 if y + 1 < N else 0)) >> bp
                w += v & 7
                bp += 3
                y += bp >> 3
                bp &= 7
                if w > 20:
                    return None
            elif c < 0x103:
                break
            else:
                L = c & 0xFF
                v = (r[y] | r[y + 1] << 8 | (r[y + 2] << 16 if y + 2 < N else 0)
                     | (r[y + 3] << 24 if y + 3 < N else 0)) >> bp
                off = v & ((1 << w) - 1)
                bp += w
                y += bp >> 3
                bp &= 7
                s = len(out) - off - 1
                if s < 0:
                    return None
                for k in range(L):
                    out.append(out[s + k])
            if len(out) > lim:
                return None
    except IndexError:
        return None
    return bytes(out), y - o + (1 if bp else 0), size


def _wat(i, cap):
    return min(cap, max(8, (i - 1).bit_length()))


def _plan(d, cap):
    """Оптимальний розбір: ширина відстані росте з довжиною виводу до cap. (ціна в бітах, кроки)."""
    n = len(d)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 9
    ms = _MATCH.get(id(d))
    for i in range(n - 1, 0, -1):
        c = 9 + cost[i + 1]
        h = 0
        W = min(cap, max(8, (i - 1).bit_length()))
        win = 1 << W
        mc = 9 + W
        lo = 3
        for dist, L in ms[i]:
            if dist > win:
                break
            for m in range(L, max(lo, L - 24) - 1, -1):
                cc = mc + cost[i + m]
                if cc < c:
                    c, h = cc, m << 20 | (dist - 1)
            lo = L + 1
        cost[i] = c
        how[i] = h
    # перемикання ширини: приблизно по одному на кожен біт
    return cost[1] + 12 * (_wat(n, cap) - 8), how


_MATCH = {}


def _matches(d):
    """Для кожної позиції: [(відстань, довжина)] з довжиною, що зростає зі збільшенням відстані."""
    n = len(d)
    heads = {}
    res = [()] * n
    for i in range(n - 2):
        k = d[i:i + 3]
        lst = heads.get(k)
        if lst is None:
            heads[k] = [i]
            continue
        lim = min(255, n - i)
        out = []
        bl = 2
        for j in range(len(lst) - 1, max(-1, len(lst) - 400), -1):
            p = lst[j]
            if i - p > 0x10000:
                break
            if bl >= lim or d[p + bl] != d[i + bl] or d[p:p + 3] != k:
                continue
            lo_, hi_ = bl + 1, lim      # спільний початок: двійковий пошук порівнянням шматків
            while lo_ < hi_:
                mid = (lo_ + hi_ + 1) >> 1
                if d[p:p + mid] == d[i:i + mid]:
                    lo_ = mid
                else:
                    hi_ = mid - 1
            L = lo_
            if d[p:p + L] != d[i:i + L]:
                continue
            if L > bl:
                bl = L
                out.append((i - p, L))
                if L == lim:
                    break
        res[i] = out
        lst.append(i)
    return res


def ag_enc(data):
    d = bytes(data)
    n = len(d)
    if n == 0:
        raise ValueError('Порожні дані.')
    _MATCH[id(d)] = _matches(d)
    try:
        need = 8
        for ms in _MATCH[id(d)]:
            for dist, L in ms:
                need = max(need, (dist - 1).bit_length())
        best = None
        for cap in range(8, max(8, min(16, need)) + 1):
            c, how = _plan(d, cap)
            if best is None or c < best[0]:
                best = (c, cap, how)
    finally:
        _MATCH.pop(id(d), None)
    _, cap, how = best
    bits = []          # (значення, кількість біт)
    w = 8
    i = 1
    while i < n:
        W = _wat(i, cap)
        while w < W:
            st = min(7, W - w)
            bits.append((0x100, 9))
            bits.append((st, 3))
            w += st
        h = how[i]
        if h:
            m = h >> 20
            bits.append((0x100 | m, 9))
            bits.append((h & 0xFFFFF, w))
            i += m
        else:
            bits.append((d[i], 9))
            i += 1
    bits.append((0x101, 9))
    out = bytearray((n & 255, n >> 8 & 255, d[0]))
    acc = nb = 0
    for v, c in bits:
        acc |= v << nb
        nb += c
        while nb >= 8:
            out.append(acc & 255)
            acc >>= 8
            nb -= 8
    if nb:
        out.append(acc & 255)
    return bytes(out)


def _walk(r, a, b):
    out = []
    o = a
    N = len(r)
    while o < b and o < N - 4:
        s = r[o] | r[o + 1] << 8
        if 32 <= s <= 0xC000:
            x = ag_dec(r, o)
            if x and len(x[0]) == x[2]:
                out.append([o, x[2], x[1], 'aglz', {'n': x[2]}])
                o += x[1]
                continue
        o += 1
    return out


_SCAN = {}


def ag_scan(rom):
    """Перебір усього рому повільний (кілька секунд), тож після вставки перевіряємо лише змінені шматки."""
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    old = _SCAN.get('rom')
    res = None
    if old is not None and len(old) == len(r):
        res = [list(e[:4]) + [dict(e[4])] for e in _SCAN['res']]
        C = 0x1000
        for a in range(0, len(r), C):
            if r[a:a + C] == old[a:a + C]:
                continue
            lo, hi = a, a + C
            for e in res:                   # блоки, що зачіпають змінений шматок, перевіряємо заново
                if e[0] < hi and lo < e[0] + e[2]:
                    lo, hi = min(lo, e[0]), max(hi, e[0] + e[2])
            new = _walk(r, lo, hi)
            end = max([hi] + [e[0] + e[2] for e in new])
            res = [e for e in res if not (e[0] < end and lo < e[0] + e[2])] + new
        res.sort(key=lambda e: e[0])
    if res is None:
        res = _walk(r, 0, len(r))
    _SCAN['rom'] = r
    _SCAN['res'] = [list(e[:4]) + [dict(e[4])] for e in res]
    return res


_OK = {}


class AgFmt(Fmt):
    """Блок LZ: адреси записані в коді гри по-різному, тож лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків записані в коді гри по-різному'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в коді гри по-різному, тож блок можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Блок можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = ag_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'aglz', e[4])

    def reprobe(self, app, e):
        o = e[0]
        c = _OK.get(o)
        if c is None or bytes(app.rom[o:o + c[1]]) != c[0]:
            x = ag_dec(app.rom, o)          # потік змінився (або ще не перевірений) — розпаковуємо
            if not x or len(x[0]) != e[4]['n']:
                return None
            c = _OK[o] = (bytes(app.rom[o:o + x[1]]), x[1])
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [o, e[1], c[1], 'aglz', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return ag_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = ag_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return ag_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'aglz': AgFmt}
