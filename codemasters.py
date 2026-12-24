# -*- coding: utf-8 -*-
"""Плагін Rozpack. Codemasters: стиснення Imploder («IMP!») у Micro Machines 2: Turbo Tournament (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import deque

API = 1
NAME = 'Codemasters (Micro Machines 2, Mega Drive)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'imp': 'Imploder «IMP!» (Codemasters)'}


# =====================================================================
#  Блок: ['IMP!'][u32 розмір розпакованого][u32 E] + потік (E − 12 байтів) + хвіст 46 байтів:
#  [3 × u32 — справжні перші 12 байтів потоку, які затерто заголовком][u32 к-сть перших літер]
#  [u16 бітовий буфер; біт 15 = 0 — пропустити байт вирівнювання][28 байтів таблиці відстаней].
#  E завжди парне (хвіст читається довгими словами). Гра копіює блок ((E + $32) >> 2 довгих слів)
#  у RAM і розпаковує на місці: потік читається від
#  кінця назад, вивід пишеться від кінця назад. Біти — старшим уперед, по байту.
#  Цикл: літери (байти потоку) → довжина копії (0 → 2 | 10 → 3 | 110 → 4 | 1110 → 5 |
#  11110 + 3 біти → 6..13 | 11111 + байт → 1..255) → к-сть літер після неї (3 варіанти бітів,
#  залежно від класу довжини) → відстань (0 + n біт | 10 + n біт + база | 11 + n біт + база).
#  Адреси блоків — 32-бітні вказівники (таблиці ресурсів, код) — блок можна переносити.
# =====================================================================
_SIG = bytes.fromhex('0c90494d50216634')
_TBL1 = (6, 10, 10, 18)
_TBL2 = (1, 1, 1, 1, 2, 3, 3, 4, 4, 5, 7, 14)
_PRESETS = (
    '004000800080010000c0018002800300060707080708090908090a0a',
    '004000800080010000c0028002800500060707080709090a080a0b0b',
    '002000400080010000a000c001800200050607080707080808080909',
    '0080010001000200018003000300060007080809080a0a0a090b0c0c',
)


def imp_clen(eoff):
    return ((eoff + 0x32) >> 2) * 4


def imp_decode(r, p, maxo=0x20000):
    """(дані, довжина блоку) або None; перевіряє, що потік прочитано рівно до початку."""
    n = len(r)
    if p + 12 > n or r[p:p + 4] != b'IMP!':
        return None
    esize = int.from_bytes(r[p + 4:p + 8], 'big')
    eoff = int.from_bytes(r[p + 8:p + 12], 'big')
    if not esize or esize > maxo or eoff < 12 or eoff & 1 or p + eoff + 46 > n:
        return None
    clen = min(imp_clen(eoff), n - p)
    buf = bytearray(max(esize, clen) + 4)
    buf[:clen] = r[p:p + clen]
    a3 = eoff
    t = bytes(buf[a3:a3 + 46])
    buf[8:12] = t[0:4]
    buf[4:8] = t[4:8]
    buf[0:4] = t[8:12]
    d2 = int.from_bytes(t[12:16], 'big')
    w = t[16] << 8 | t[17]
    d3 = w & 0xFF
    if not w & 0x8000:
        a3 -= 1
    T = t[18:46]
    tw = [T[2 * i] << 8 | T[2 * i + 1] for i in range(8)]
    a4 = esize
    st = [d3, a3]

    def bit():
        d = st[0] << 1
        if not d & 0xFF:
            st[1] -= 1
            if st[1] < 0:
                raise IndexError
            d = buf[st[1]] << 1 | (d >> 8 & 1)
        st[0] = d & 0xFF
        return d >> 8 & 1

    def bits(k):
        v = 0
        for _ in range(k):
            v = v << 1 | bit()
        return v
    try:
        while True:
            if d2:
                a3 = st[1]
                if d2 > a4 or a3 - d2 < 0:
                    return None
                for _ in range(d2):
                    a3 -= 1
                    a4 -= 1
                    buf[a4] = buf[a3]
                st[1] = a3
                d2 = 0
            if a4 <= 0:
                break
            if not bit():
                d4, c = 1, 0
            elif not bit():
                d4, c = 2, 1
            elif not bit():
                d4, c = 3, 2
            elif not bit():
                d4, c = 4, 3
            elif bit():
                st[1] -= 1
                if st[1] < 0:
                    return None
                b = buf[st[1]]
                if not b:
                    return None
                d4, c = b - 1, 3
            else:
                d4, c = bits(3) + 5, 3
            d5 = 0
            k = c
            if bit():
                if bit():
                    d5 = _TBL1[c]
                    k = c + 8
                else:
                    d5 = 2
                    k = c + 4
            d2 = bits(_TBL2[k]) + d5
            base = 0
            k = c
            if bit():
                if bit():
                    base = tw[4 + c]
                    k = c + 8
                else:
                    base = tw[c]
                    k = c + 4
            src = a4 + base + 1 + bits(T[0x10 + k])
            L = d4 + 1
            if L > a4 or src > len(buf):
                return None
            for _ in range(L):
                src -= 1
                a4 -= 1
                buf[a4] = buf[src]
    except IndexError:
        return None
    if st[1] != 0:
        return None
    return bytes(buf[:esize]), clen


# ---------------------------------------------------------------------
#  Пакувальник: оптимальний розбір даних, узятих задом наперед.
# ---------------------------------------------------------------------
def _lcost(l):
    return 1 if l == 2 else 2 if l == 3 else 3 if l == 4 else 4 if l == 5 else 8 if l <= 13 else 13


def _lit_ranges(c):
    """[(від, до, біти)] для к-сті літер після копії класу c."""
    return ((0, 1, 1 + _TBL2[c]), (2, 2 + (1 << _TBL2[4 + c]) - 1, 2 + _TBL2[4 + c]),
            (_TBL1[c], _TBL1[c] + (1 << _TBL2[8 + c]) - 1, 2 + _TBL2[8 + c]))


def _tiers(T):
    tw = [T[2 * i] << 8 | T[2 * i + 1] for i in range(8)]
    res = []
    for c in range(4):
        res.append(((1, 1 << T[0x10 + c], 1 + T[0x10 + c], 0),
                    (tw[c] + 1, tw[c] + (1 << T[0x14 + c]), 2 + T[0x14 + c], 1),
                    (tw[4 + c] + 1, tw[4 + c] + (1 << T[0x18 + c]), 2 + T[0x18 + c], 2)))
    return res


def _encode_with(d, T, maxcand=48):
    n = len(d)
    tiers = _tiers(T)
    maxd = max(t[1] for c in tiers for t in c)
    # кандидати копій: для кожного класу й рівня відстані — найдовша копія
    heads = {}
    best = [None] * n
    for i in range(n):
        if i + 2 <= n:
            key = d[i:i + 2]
            lst = heads.get(key)
            if lst:
                res = {}
                bl = 1
                lim = min(255, n - i)
                cnt = 0
                for s in reversed(lst):
                    dist = i - s
                    if dist > maxd:
                        break
                    cnt += 1
                    if cnt > maxcand:
                        break
                    if d[s + bl] != d[i + bl] if bl < lim else False:
                        if bl >= 5:
                            continue
                    L = 2
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl = L
                    for c in range(4 if L >= 5 else L - 1):
                        tc = tiers[c]
                        if dist <= tc[0][1]:
                            ti = 0
                        elif tc[1][0] <= dist <= tc[1][1]:
                            ti = 1
                        elif tc[2][0] <= dist <= tc[2][1]:
                            ti = 2
                        else:
                            continue
                        k = (c, ti)
                        o = res.get(k)
                        if o is None or o[0] < L:
                            res[k] = (L, dist)
                best[i] = res
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    A = [INF] * (n + 1)      # перед копією
    A[n] = 0                 # кінець (лише після літер)
    hm = [None] * (n + 1)
    Bc = [[INF] * (n + 1) for _ in range(4)]
    Bh = [[None] * (n + 1) for _ in range(4)]
    lits = [_lit_ranges(c) for c in range(4)]
    val = [0] * (n + 1)      # 8*m + A(m)

    # мінімум val на вікні [k+lo, k+hi]: коротке вікно — напряму, довге — ковзною чергою (_rmq)
    for k in range(n, -1, -1):
        # A(k) для k < n
        if k < n:
            res = best[k]
            a = INF
            h = None
            if res:
                for (c, ti), (L, dist) in res.items():
                    cb = tiers[c][ti][2]
                    if c < 3:
                        ls = (c + 2,)
                    else:
                        ls = list(range(5, min(L, 16) + 1)) + ([L] if L > 16 else [])
                    for l in ls:
                        v = _lcost(l) + cb + Bc[c][k + l] if k + l <= n else INF
                        if v < a:
                            a, h = v, (l, dist, c, ti)
            A[k] = a
            hm[k] = h
        val[k] = 8 * k + A[k]
        # Bc(k) = min_r litbits + 8r + A(k+r)
        for c in range(4):
            b = INF
            bh = None
            for j, (lo, hi, lb) in enumerate(lits[c]):
                hi2 = min(hi, n - k)
                if lo > hi2:
                    continue
                # мінімум val[m] на [k+lo, k+hi2]
                m_best = None
                vb = INF
                for m in range(k + lo, k + hi2 + 1) if hi2 - lo < 64 else ():
                    if val[m] < vb:
                        vb, m_best = val[m], m
                if hi2 - lo >= 64:
                    m_best, vb = _rmq(val, k + lo, k + hi2, c, j, k)
                if m_best is None or vb >= INF // 2:
                    continue
                v = lb + vb - 8 * k
                if v < b:
                    b, bh = v, m_best - k
            Bc[c][k] = b
            Bh[c][k] = bh
    # початкові літери
    tot = INF
    L0 = 0
    for m in range(n + 1):
        v = val[m]
        if v < tot:
            tot, L0 = v, m
    _rmq_reset()
    return tot, L0, hm, Bh


_RMQ = {}


def _rmq_reset():
    _RMQ.clear()


def _rmq(val, lo, hi, c, j, k):
    """Мінімум val на [lo, hi] для ковзного вікна, що зсувається вліво (k спадає)."""
    key = (c, j)
    st = _RMQ.get(key)
    if st is None or st[1] != k + 1:
        q = deque()
        for m in range(hi, lo - 1, -1):
            while q and val[q[-1]] >= val[m]:
                q.pop()
            q.append(m)
        _RMQ[key] = [q, k, lo, hi]
    else:
        q, _, plo, phi = st
        for m in range(plo - 1, lo - 1, -1):
            while q and val[q[-1]] >= val[m]:
                q.pop()
            q.append(m)
        while q and q[0] > hi:
            q.popleft()
        st[1] = k
        st[2] = lo
        st[3] = hi
    q = _RMQ[key][0]
    return q[0], val[q[0]]


def _emit_ordered(d, T, L0, hm, Bh):
    """Те саме, що _emit, але з точним порядком читання: байт бітів займає місце в потоці
    в момент, коли розпаковувачу знадобився перший його біт."""
    n = len(d)
    tiers = _tiers(T)
    tw = [T[2 * i] << 8 | T[2 * i + 1] for i in range(8)]
    reads = []
    cur = [None, 8]

    def put(v, k):
        for b in range(k - 1, -1, -1):
            if cur[1] == 8:
                reads.append(0)
                cur[0] = len(reads) - 1
                cur[1] = 0
            if v >> b & 1:
                reads[cur[0]] |= 0x80 >> cur[1]
            cur[1] += 1
    for i in range(L0):
        reads.append(d[i])
    k = L0
    while k < n:
        l, dist, c, ti = hm[k]
        if l == 2:
            put(0, 1)
        elif l == 3:
            put(0b10, 2)
        elif l == 4:
            put(0b110, 3)
        elif l == 5:
            put(0b1110, 4)
        elif l <= 13:
            put(0b11110, 5)
            put(l - 6, 3)
        else:
            put(0b11111, 5)
            reads.append(l)
        k2 = k + l
        r = Bh[c][k2]
        lr = _lit_ranges(c)
        j = 0
        for j, (lo, hi, lb) in enumerate(lr):
            if lo <= r <= hi:
                break
        if j == 0:
            put(0, 1)
            put(r, _TBL2[c])
        elif j == 1:
            put(0b10, 2)
            put(r - 2, _TBL2[4 + c])
        else:
            put(0b11, 2)
            put(r - _TBL1[c], _TBL2[8 + c])
        lo, hi, cb, kind = tiers[c][ti]
        if kind == 0:
            put(0, 1)
            put(dist - 1, T[0x10 + c])
        elif kind == 1:
            put(0b10, 2)
            put(dist - 1 - tw[c], T[0x14 + c])
        else:
            put(0b11, 2)
            put(dist - 1 - tw[4 + c], T[0x18 + c])
        reads.extend(d[k2:k2 + r])
        k = k2 + r
    return reads


def _build(data, T, maxcand=48):
    d = bytes(data)[::-1]
    n = len(d)
    tot, L0, hm, Bh = _encode_with(d, T, maxcand)
    reads = _emit_ordered(d, T, L0, hm, Bh)
    eoff = len(reads)
    if eoff < 12:
        reads = reads + [0] * (12 - eoff)
        eoff = 12
    # хвіст читається довгими словами — адреса E має бути парною; інакше байт вирівнювання
    # (біт 15 слова буфера = 0 — розпаковувач пропускає байт перед хвостом)
    pad = eoff & 1
    eoff += pad
    clen = imp_clen(eoff)
    buf = bytearray(max(clen, eoff + 46))
    for i, b in enumerate(reads):
        buf[eoff - 1 - pad - i] = b
    first12 = bytes(buf[0:12])
    tail = (first12[8:12] + first12[4:8] + first12[0:4] +
            struct.pack('>IH', L0, 0x0080 if pad else 0xFF80) + bytes(T))
    buf[eoff:eoff + 46] = tail
    buf[0:12] = b'IMP!' + struct.pack('>II', len(data), eoff)
    return bytes(buf[:clen])


def imp_encode(data, tables=None, target=None):
    """Стискає; спершу з таблицею оригіналу, а якщо не влазить у target — пробує інші таблиці
    й ретельніший пошук."""
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    cands = []
    for t in ([tables] if tables else []) + [bytes.fromhex(x) for x in _PRESETS]:
        if t not in cands:
            cands.append(t)
    best = None
    tries = [(cands[0], 48)]
    tries += [(t, 256) for t in cands]
    for T, mc in tries:
        if best is not None and (target is None or len(best) <= target):
            break
        blob = _build(d, T, mc)
        x = imp_decode(blob + bytes(64), 0)
        if not x or x[0] != d:
            continue
        if best is None or len(blob) < len(best):
            best = blob
    if best is None:
        raise ValueError('Не вдалося стиснути так, щоб гра розпакувала дані на місці.')
    return best


def imp_scan(rom):
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    n = len(r)
    blocks = {}
    i = r.find(b'IMP!')
    while i >= 0:
        if not i & 1:
            x = imp_decode(r, i)
            if x:
                blocks[i] = x
        i = r.find(b'IMP!', i + 1)
    refs = {o: [] for o in blocks}
    for i in range(0, n - 4, 2):
        v = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
        if v in refs:
            refs[v].append(i)
    res = []
    end = -1
    for o in sorted(blocks):
        x = blocks[o]
        if o < end:
            continue
        eoff = int.from_bytes(r[o + 8:o + 12], 'big')
        T = r[o + eoff + 18:o + eoff + 46].hex()
        res.append([o, len(x[0]), x[1], 'imp', {'refs': tuple(refs[o]), 't': T}])
        end = o + x[1]
    return res


class ImpFmt(Fmt):
    """Micro Machines 2: адреси блоків — 32-бітні вказівники, блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        return imp_encode(data, bytes.fromhex(e[4].get('t', _PRESETS[0])), e[2])

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0] and not e[4]['refs']:
            return ('Не можна перенести', 'Вказівника на цей блок не знайдено: блок можна замінити лише на тому ж місці.')
        if tgt == e[0] and not e[4]['refs'] and len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси (гра копіює його довгими словами).', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = imp_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'imp', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = imp_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'imp', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return imp_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return imp_decode(rom, e[0])


def pack(data, kind, meta):
    t = (meta or {}).get('t')
    return imp_encode(data, bytes.fromhex(t) if t else None)


def probe_block(rom, off, kind, max_size, strict):
    x = imp_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'imp': ImpFmt}
