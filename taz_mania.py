# -*- coding: utf-8 -*-
"""Плагін Rozpack. Зворотний RLE/LZ (Taz-Mania, GB).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Зворотний LZ (Taz-Mania, GB)'
PLATFORMS = ('gb',)
ORDER = 79
FORMATS = {'tzbk': 'Зворотний RLE/LZ (Taz-Mania)'}


# =====================================================================
#  Розпаковувач ($390E у банку 0): HL — ОСТАННІЙ байт стиснених даних, DE — останній байт виводу,
#  BC — розмір виводу. І потік, і вивід ідуть від кінця до початку. Команда c (читається з кінця):
#    0ccccccc       c байтів як є (кожен наступний — на байт нижче)
#    10cccccc v     c разів байт v
#    11cccccc o     копія c байтів з адреси «поточний вивід + o» (уже записане вище)
#  (c = 0 означає 256). Розмір виводу є лише в коді або таблицях рівнів, тож блок задається
#  кінцем і розміром; початок знаходимо розпакуванням. Заміна — лише на місці: нові дані
#  вирівнюються по кінцю старого блоку (перед ними лишається невикористаний хвіст).
# =====================================================================
_TZ_SIG = _re.compile(rb'\x7d\xea..\x7c\xea..\x7b\xea..\x7a\xea..\x59\x50\x7a\xb3\xc8', _re.S)


def tz_decode(rom, end, n):
    """(дані, початок блоку) або None. Вивід має заповнитися точно, потік — у межах банку."""
    if not 0 < n <= 0x8000 or end >= len(rom):
        return None
    lo = end // 0x4000 * 0x4000
    out = bytearray(n)
    s = end
    d = n - 1
    try:
        while d >= 0:
            if s < lo:
                return None
            c = rom[s]
            s -= 1
            if not c & 0x80:
                cnt = c or 256
                if cnt > d + 1 or s - cnt + 1 < lo:
                    return None
                for _ in range(cnt):
                    out[d] = rom[s]
                    s -= 1
                    d -= 1
                continue
            cnt = (c & 0x3F) or 256
            if cnt > d + 1 or s < lo:
                return None
            v = rom[s]
            s -= 1
            if c & 0x40:
                p = d + v
                if v == 0 or p >= n:
                    return None
                for _ in range(cnt):
                    out[d] = out[p]
                    d -= 1
                    p -= 1
            else:
                for _ in range(cnt):
                    out[d] = v
                    d -= 1
    except IndexError:
        return None
    return bytes(out), s + 1


def tz_encode(data):
    """Повертає потік у порядку ROM (останній байт — перша команда)."""
    R = bytes(data)[::-1]
    n = len(R)
    if not n:
        raise ValueError('Порожні дані.')
    INF = 1 << 40
    # найдовші збіги для зсувів 1..255 (джерело — вже записане, тобто менший індекс у R)
    heads = {}
    best = [(0, 0)] * n
    for i in range(n):
        if i + 2 <= n:
            k = R[i:i + 2]
            lst = heads.get(k)
            if lst:
                bl, bo = 0, 0
                lim = min(63, n - i)
                for s0 in reversed(lst):
                    o = i - s0
                    if o > 255:
                        break
                    L = 0
                    while L < lim and R[s0 + L] == R[i + L]:
                        L += 1
                    if L > bl:
                        bl, bo = L, o
                        if L == lim:
                            break
                best[i] = (bl, bo)
                lst.append(i)
                if len(lst) > 300:
                    del lst[:150]
            else:
                heads[k] = [i]
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if R[i] == R[i + 1]:
            run[i] = min(63, run[i + 1] + 1)
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        b, h = INF, None
        for L in range(1, min(127, n - i) + 1):
            v = 1 + L + cost[i + L]
            if v < b:
                b, h = v, ('l', L)
        for L in range(2, run[i] + 1):
            v = 2 + cost[i + L]
            if v < b:
                b, h = v, ('f', L)
        bl, bo = best[i]
        for L in range(2, bl + 1):
            v = 2 + cost[i + L]
            if v < b:
                b, h = v, ('c', L, bo)
        cost[i], how[i] = b, h
    toks = []
    i = 0
    while i < n:
        t = how[i]
        toks.append((i,) + t)
        i += t[1]
    return _tz_emit(R, toks)


def _tz_size(t):
    return 1 + t[2] if t[1] == 'l' else 2


def _tz_emit(R, toks):
    S = bytearray()          # потік у порядку читання (з кінця ROM-блоку)
    for t in toks:
        i, k, L = t[0], t[1], t[2]
        if k == 'l':
            S.append(L)
            S += R[i:i + L]
        elif k == 'f':
            S += bytes((0x80 | L, R[i]))
        else:
            S += bytes((0xC0 | L, t[3]))
    return bytes(S[::-1])


def tz_encode_exact(data, size):
    """Потік рівно заданої довжини (щоб початок блоку лишився там само), або None."""
    R = bytes(data)[::-1]
    c = tz_encode(data)
    if len(c) == size:
        return c
    if len(c) > size:
        return None
    # відновлюємо токени з потоку
    S = c[::-1]
    toks = []
    i = j = 0
    while j < len(S):
        b = S[j]
        if not b & 0x80:
            toks.append((i, 'l', b))
            i += b
            j += 1 + b
        else:
            L = b & 0x3F
            toks.append((i, 'f' if not b & 0x40 else 'c', L, S[j + 1]))
            i += L
            j += 2
    cur = sum(_tz_size(t) for t in toks)
    out = []
    for t in toks:
        if t[1] != 'l' and cur < size:
            # повтор/копію → байти як є (+L-1)
            if cur + t[2] - 1 <= size:
                cur += t[2] - 1
                out.append((t[0], 'l', t[2]))
                continue
        out.append(t)
    # ділимо послідовності байтів як є (+1 за кожен поділ)
    res = []
    for t in out:
        if t[1] == 'l':
            st, L = t[0], t[2]
            while L > 1 and cur < size:
                res.append((st, 'l', 1))
                st += 1
                L -= 1
                cur += 1
            res.append((st, 'l', L))
        else:
            res.append(t)
    if cur != size:
        return None
    return _tz_emit(R, res)


# ---------------------------------------------------------------------
#  Пошук: виклики LD HL,кінець / LD DE,вивід / LD BC,розмір / CALL розпаковувач (банк — LD A,банк /
#  CALL перемикання перед цим) або LD A,банк / CALL обгортка (перемикання + розпаковувач);
#  таблиці рівнів [банк][кінець тайлів ($1400 байтів)][кінець карти][розмір карти].
# ---------------------------------------------------------------------
def tz_scan(rom):
    r = bytes(rom)
    m = _TZ_SIG.search(r, 0, min(len(r), 0x4000))
    if not m:
        return []
    dec = m.start()
    nb = len(r) // 0x4000
    found = {}

    def add(bk, a, n):
        if not (0 < bk < nb and 0x4000 <= a < 0x8000 and 16 <= n <= 0x4000):
            return False
        e = bk * 0x4000 + a - 0x4000
        x = tz_decode(r, e, n)
        if not x or e - x[1] + 1 < 4:
            return False
        found.setdefault(x[1], [x[1], n, e - x[1] + 1, 'tzbk', {'end': e, 'n': n, 'c': e - x[1] + 1}])
        return True
    d16 = _re.escape(dec.to_bytes(2, 'little'))
    # обгортки: CALL перемикання / CALL розпаковувач (банк в A)
    wraps = set()
    for w in _re.finditer(rb'\xcd..\xcd' + d16, r[:0x4000], _re.S):
        wraps.add(w.start())
    sws = {w.start() and int.from_bytes(r[w.start() + 1:w.start() + 3], 'little') for w in
           _re.finditer(rb'\xcd..\xcd' + d16, r[:0x4000], _re.S)}
    tgt = [dec] + sorted(wraps)
    for t in tgt:
        call = rb'[\xcd\xc3]' + _re.escape(t.to_bytes(2, 'little'))
        for c in _re.finditer(rb'(?:\x21(..)|\x11(..)|\x01(..)|\x3e(.))+' + call, r, _re.S):
            seg = r[c.start():c.end() - 3]
            hl = de = bc = bk = None
            i = 0
            while i < len(seg):
                op = seg[i]
                if op == 0x3E:
                    bk = seg[i + 1]
                    i += 2
                    continue
                v = seg[i + 1] | seg[i + 2] << 8
                if op == 0x21:
                    hl = v
                elif op == 0x11:
                    de = v
                else:
                    bc = v
                i += 3
            if hl is None or bc is None:
                continue
            if t == dec and bk is None:
                # LD A,банк / CALL перемикання трохи раніше
                w = r[max(0, c.start() - 24):c.start()]
                bks = [x for x in _re.finditer(rb'\x3e(.)\xcd(..)', w, _re.S)
                       if int.from_bytes(x.group(2), 'little') in sws]
                if bks:
                    bk = bks[-1].group(1)[0]
            if bk is not None:
                add(bk, hl, bc)
            else:
                ok = [b for b in range(1, nb) if tz_decode(r, b * 0x4000 + hl - 0x4000, bc)]
                if len(ok) == 1:
                    add(ok[0], hl, bc)
    # таблиці рівнів
    for i in range(0, min(len(r), 0x8000) - 7):
        bk = r[i]
        if not 0 < bk < nb:
            continue
        e1 = r[i + 1] | r[i + 2] << 8
        e2 = r[i + 3] | r[i + 4] << 8
        n2 = r[i + 5] | r[i + 6] << 8
        if not (0x4000 <= e1 < 0x8000 and 0x4000 <= e2 < 0x8000 and 0x100 <= n2 <= 0x2000):
            continue
        x1 = tz_decode(r, bk * 0x4000 + e1 - 0x4000, 0x1400)
        x2 = tz_decode(r, bk * 0x4000 + e2 - 0x4000, n2)
        if x1 and x2:
            add(bk, e1, 0x1400)
            add(bk, e2, n2)
    res = []
    last = 0
    for o in sorted(found):
        if o >= last:
            res.append(found[o])
            last = o + found[o][2]
    return res


class TzFmt(Fmt):
    """Блок задано кінцем у коді чи таблицях: лише заміна на місці з вирівнюванням по кінцю."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'гра знаходить блок за його кінцем, записаним у коді чи таблицях рівнів.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреса кінця блоку записана в коді гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else None
        if not m:
            return None
        x = tz_decode(app.rom, m['end'], m['n'])
        return [x[1], m['n'], m['end'] - x[1] + 1, 'tzbk', dict(m, c=m['end'] - x[1] + 1)] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _TZ_SIG.search(bytes(rom), 0, min(len(rom), 0x4000)) is not None


def scan_tables(rom, platform):
    return tz_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    m = e[4]
    x = tz_decode(rom, m['end'], m['n'])
    return (x[0], m['end'] - x[1] + 1) if x else None


def pack(data, kind, meta):
    c = tz_encode(data)
    # кінець потоку має стояти там само, де кінець старого блоку: робимо потік рівно тієї ж довжини
    # (або, якщо не вдається, доповнюємо спереду невикористаними нулями)
    if meta and isinstance(meta, dict) and meta.get('c', 0) > len(c):
        x = tz_encode_exact(data, meta['c'])
        c = x if x else bytes(meta['c'] - len(c)) + c
    return c


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'tzbk': TzFmt}
