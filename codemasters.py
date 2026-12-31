# -*- coding: utf-8 -*-
"""Плагін Rozpack. Codemasters: стиснення Imploder («IMP!») у Micro Machines 2: Turbo Tournament (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import deque

API = 1
NAME = 'Codemasters (Micro Machines 2, Fantastic Dizzy, Mega Drive)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'imp': 'Imploder «IMP!» (Codemasters)', 'fdzt': 'Fantastic Dizzy: контекстний кодек тайлів'}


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


# =====================================================================
#  Fantastic Dizzy (MD): власний контекстний кодек тайлів (розпаковувач $C500, таблиці $C5BE).
#  Потік бітів словами (старший біт першим): [8+2 біти к-сть тайлів][к-сть наборів кольорів — «усічене
#  двійкове»][набори: 16-бітна маска або попередній набір з одним зміненим бітом]; на тайл — вибір набору
#  (0 = наступний новий), біт режиму: 0 — копія одного з попередніх тайлів зі зміненими рядками/пікселями
#  (нові кольори ≠ старого), 1 — новий тайл: прапорці повторів рядків і стовпців, колір кожного пікселя
#  передбачається з лівого й верхнього сусіда (з перемиканням «основного» передбачувача).
#  Потоки: тайли кімнат (таблиця кімнат по $34 байти, зсув на +0) і потоки, дописані одразу після
#  блоків IMP! (зсув +8 від кінця заголовка $32) — тайли предметів, персонажів, заставок. Лише на місці.
# =====================================================================
def FDZ_bits(n):   # floor(log2 n), n>=1 ; n=256 -> 8
    return n.bit_length()-1
class FDZ_BR:
    def __init__(s,r,p): s.r=r; s.p=p; s.buf=0; s.n=0
    def bit(s):
        if s.n==0:
            s.buf=s.r[s.p]<<8|s.r[s.p+1]; s.p+=2; s.n=16
        s.n-=1
        return (s.buf>>s.n)&1
    def get(s,k):
        v=0
        for _ in range(k): v=v<<1|s.bit()
        return v
    def tb(s,N):
        if N<=1: return 0
        k=FDZ_bits(N); T=(1<<(k+1))-1-N
        v=s.get(k)
        if v>T: v=(v<<1|s.bit())-T-1
        return v
    def tbr(s,N):
        if N<=0x100: return s.tb(N)
        M=N-1; lo=(M&0xff)+1; hn=(M>>8)+1
        h=s.tb(hn)
        if h==0: return s.tb(lo)
        return lo+(h-1)*256+s.get(8)
class FDZ_Bad(Exception): pass
def FDZ_pick(br,mask):
    cols=[c for c in range(16) if mask>>c&1]
    if not cols: raise FDZ_Bad('empty')
    v=br.tb(len(cols))
    if v>=len(cols): raise FDZ_Bad('v')
    return cols[v]
def FDZ_fd_decode(r,o):
    br=FDZ_BR(r,o)
    cnt=br.get(8); cnt|=br.get(2)<<8
    if cnt==0: raise FDZ_Bad('cnt')
    nsets=br.tbr(min(cnt,0x200))+1
    sets=[br.get(16)]
    for i in range(1,nsets):
        if br.bit(): sets.append(br.get(16))
        else:
            idx=br.tb(len(sets)); d2=sets[len(sets)-1-idx]
            sets.append(d2^(1<<br.get(4)))
    out=bytearray(); c=1
    for t in range(cnt):
        v=br.tbr(c)
        if v==0: si=c-1; c+=1
        else: si=c-1-v
        if not 0<=si<len(sets): raise FDZ_Bad('set')
        S=sets[si]
        if br.bit()==0: FDZ_copytile(br,out,t,S)
        else: FDZ_newtile(br,out,S)
    return bytes(out), br.p-o
def FDZ_nib4(br):
    # 4-bit part: bit? (15 - tb15) : 0   for C1A0
    if br.bit(): return ((~br.tb(15))&0xff)<<4 &0xff
    return 0
def FDZ_copytile(br,out,t,S):
    if t==0: raise FDZ_Bad('copy0')
    v=br.tbr(t)
    src=len(out)-(v+1)*32
    if src<0: raise FDZ_Bad('src')
    def mk():
        d=0
        if br.bit(): d=(((~br.tb(15))&0xff)<<4)&0xff
        if br.bit(): d|=15; d^=br.tb(15)
        return d
    colmask=mk(); rowmask=mk()
    rows=rowmask; rot=rowmask
    for row in range(8):
        flag=(rot>>7)&1; rot=(rot<<1)&0xff
        a=src+row*4
        if flag:
            rot|=1
            out+=out[a:a+4]; continue
        d2=colmask
        if rot!=0xfe:
            for j in range(8):
                cy=(d2>>7)&1; d2=((d2<<1)|cy)&0xff
                if cy: continue
                if d2==0xfe: continue
                if br.bit(): d2|=1
        # now pixels
        for b in range(4):
            sb=out[a+b]
            hi_copy=(d2>>7)&1; d2=(d2<<1)&0xff
            if not hi_copy:
                ph=FDZ_pick(br, S & ~(1<<(sb>>4)) &0xffff)
                lo_copy=(d2>>7)&1; d2=(d2<<1)&0xff
                if lo_copy: pl=sb&15
                else: pl=FDZ_pick(br, S & ~(1<<(sb&15)) &0xffff)
            else:
                lo_copy=(d2>>7)&1; d2=(d2<<1)&0xff
                ph=sb>>4
                if lo_copy: pl=sb&15
                else: pl=FDZ_pick(br, S & ~(1<<(sb&15)) &0xffff)
            out.append(ph<<4|pl)
def FDZ_flagbyte(br):
    d=0
    if br.bit(): d=(15^br.tb(15))<<3
    if br.bit(): d|=7; d^=br.tb(7)
    if d&8: d^=7
    return d&0xff
def FDZ_newtile(br,out,S):
    rowf=FDZ_flagbyte(br); pixf=FDZ_flagbyte(br)
    base=len(out)
    # row 0
    f=pixf<<1
    px=[FDZ_pick(br,S)]
    for j in range(1,8):
        forced=(f>>7)&1; f=(f<<1)&0xff
        left=px[-1]
        if forced or not br.bit(): px.append(left)
        else: px.append(FDZ_pick(br,S & ~(1<<left) &0xffff))
    for k in range(0,8,2): out.append(px[k]<<4|px[k+1])
    mode=0
    rf=rowf<<1
    for row in range(1,8):
        rcopy=(rf>>7)&1; rf=(rf<<1)&0xff
        if rcopy:
            out+=out[-4:]; continue
        up=[(out[-4+k//2]>>(4 if k%2==0 else 0))&15 for k in range(8)]
        f=pixf<<1
        px=[]
        p0=up[0]
        if br.bit(): p0=FDZ_pick(br,S & ~(1<<up[0]) &0xffff)
        px.append(p0)
        for j in range(1,8):
            forced=(f>>7)&1; f=(f<<1)&0xff
            left=px[-1]; u=up[j]
            if forced: px.append(left); continue
            if mode==0:
                if not br.bit(): px.append(left); continue
                if u==left: px.append(FDZ_pick(br,S & ~(1<<left)&0xffff)); continue
                if not br.bit(): mode=0xff; px.append(u); continue
                px.append(FDZ_pick(br,S & ~(1<<u) & ~(1<<left) &0xffff))
            else:
                if not br.bit(): px.append(u); continue
                if u==left: px.append(FDZ_pick(br,S & ~(1<<u)&0xffff)); continue
                if not br.bit(): mode=0; px.append(left); continue
                px.append(FDZ_pick(br,S & ~(1<<u) & ~(1<<left) &0xffff))
        for k in range(0,8,2): out.append(px[k]<<4|px[k+1])

# ================= encoder =================
class FDZ_BW:
    def __init__(s): s.bits=[]
    def bit(s,b): s.bits.append(b&1)
    def put(s,v,k):
        for i in range(k-1,-1,-1): s.bits.append((v>>i)&1)
    def tb(s,N,v):
        if N<=1: return
        k=FDZ_bits(N); T=(1<<(k+1))-1-N
        if v<=T: s.put(v,k)
        else:
            w=v+T+1      # w = 2*x + b, x>T
            s.put(w>>1,k); s.bit(w&1)
    def tbr(s,N,v):
        if N<=0x100: return s.tb(N,v)
        M=N-1; lo=(M&0xff)+1; hn=(M>>8)+1
        if v<lo: s.tb(hn,0); s.tb(lo,v)
        else:
            q=v-lo; s.tb(hn,q//256+1); s.put(q%256,8)
    def bytes(s):
        b=s.bits+[0]*((-len(s.bits))%16)
        out=bytearray()
        for i in range(0,len(b),8):
            v=0
            for x in b[i:i+8]: v=v<<1|x
            out.append(v)
        return bytes(out)
def FDZ_tbcost(N,v):
    if N<=1: return 0
    k=FDZ_bits(N); T=(1<<(k+1))-1-N
    return k if v<=T else k+1
def FDZ_wpick(bw,mask,c):
    cols=[x for x in range(16) if mask>>x&1]
    bw.tb(len(cols),cols.index(c))
def FDZ_px(t):
    return [[(t[r*4+k//2]>>(4 if k%2==0 else 0))&15 for k in range(8)] for r in range(8)]
def FDZ_w_flagbyte(bw,d):
    a=d>>3; b=d&7
    if d&8: b^=7
    if a==0: bw.bit(0)
    else: bw.bit(1); bw.tb(15,15^a)
    if b==0: bw.bit(0)
    else: bw.bit(1); bw.tb(7,7^b)
def FDZ_enc_new(bw,t,S,use_flags=True):
    P=FDZ_px(t)
    rowf=0
    if use_flags:
        for r in range(1,8):
            if P[r]==P[r-1]: rowf|=1<<(7-r)
    nonc=[0]+[r for r in range(1,8) if not rowf>>(7-r)&1]
    pixf=0
    if use_flags:
        for j in range(1,8):
            if all(P[r][j]==P[r][j-1] for r in nonc): pixf|=1<<(7-j)
    FDZ_w_flagbyte(bw,rowf); FDZ_w_flagbyte(bw,pixf)
    row=P[0]
    FDZ_wpick(bw,S,row[0])
    for j in range(1,8):
        if pixf>>(7-j)&1: continue
        if row[j]==row[j-1]: bw.bit(0)
        else: bw.bit(1); FDZ_wpick(bw,S&~(1<<row[j-1]),row[j])
    mode=0
    for r in range(1,8):
        if rowf>>(7-r)&1: continue
        up=P[r-1]; row=P[r]
        if row[0]==up[0]: bw.bit(0)
        else: bw.bit(1); FDZ_wpick(bw,S&~(1<<up[0]),row[0])
        for j in range(1,8):
            if pixf>>(7-j)&1: continue
            px=row[j]; left=row[j-1]; u=up[j]
            if mode==0:
                if px==left: bw.bit(0); continue
                bw.bit(1)
                if u==left: FDZ_wpick(bw,S&~(1<<left),px); continue
                if px==u: bw.bit(0); mode=0xff; continue
                bw.bit(1); FDZ_wpick(bw,S&~(1<<u)&~(1<<left),px)
            else:
                if px==u: bw.bit(0); continue
                bw.bit(1)
                if u==left: FDZ_wpick(bw,S&~(1<<u),px); continue
                if px==left: bw.bit(0); mode=0; continue
                bw.bit(1); FDZ_wpick(bw,S&~(1<<u)&~(1<<left),px)
def FDZ_w_nib(bw,hi,lo):
    if hi==0: bw.bit(0)
    else: bw.bit(1); bw.tb(15,15-hi)
    if lo==0: bw.bit(0)
    else: bw.bit(1); bw.tb(15,15^lo)
def FDZ_enc_copy(bw,t,src,v,tidx,S):
    P=FDZ_px(t); Q=FDZ_px(src)
    bw.tbr(tidx,v)
    eq=[[P[r][j]==Q[r][j] for j in range(8)] for r in range(8)]
    rowmask=0
    for r in range(8):
        if all(eq[r]): rowmask|=0x80>>r
    mod=[r for r in range(8) if not rowmask&(0x80>>r)]
    colmask=0
    if mod:
        for j in range(8):
            if all(eq[r][j] for r in mod): colmask|=0x80>>j
    FDZ_w_nib(bw,colmask>>4,colmask&15)
    FDZ_w_nib(bw,rowmask>>4,rowmask&15)
    rot=rowmask
    for r in range(8):
        flag=(rot>>7)&1; rot=(rot<<1)&0xff
        if flag: rot|=1; continue
        d2=colmask
        if rot!=0xfe:
            for j in range(8):
                cy=(d2>>7)&1; d2=((d2<<1)|cy)&0xff
                if cy: continue
                if d2==0xfe:
                    if eq[r][j]: return False
                    continue
                b=1 if eq[r][j] else 0
                bw.bit(b)
                if b: d2|=1
        flags=d2
        for j in range(8):
            if not (flags>>(7-j))&1:
                if eq[r][j]: return False   # cannot express
                FDZ_wpick(bw,S&~(1<<Q[r][j]),P[r][j])
    return True

def FDZ_mask(t):
    m=0
    for b in t: m|=1<<(b>>4)|1<<(b&15)
    return m
def FDZ_chg(t,src):
    m=0
    for a,b in zip(t,src):
        if (a>>4)!=(b>>4): m|=1<<(a>>4)
        if (a&15)!=(b&15): m|=1<<(a&15)
    return m
def FDZ_newcost(t,S):
    best=None
    for rf in (True,False):
        bw=FDZ_BW(); FDZ_enc_new(bw,t,S,rf)
        c=len(bw.bits)
        if best is None or c<best[0]: best=(c,'n' if rf else 'n0')
    return best
def FDZ_fd_encode(data, window=8):
    tiles=[bytes(data[k:k+32]) for k in range(0,len(data),32)]
    n=len(tiles)
    if n==0 or n>1023: raise ValueError('кількість тайлів має бути 1..1023')
    sets=[]
    plan=[]
    c=1
    ints=[int.from_bytes(t,'big') for t in tiles]
    M1=int('1'*64,16)//15
    for t_i,t in enumerate(tiles):
        need=FDZ_mask(t)
        sc=[]
        x0=ints[t_i]
        for j in range(t_i):
            x=x0^ints[j]
            x=(x|x>>1|x>>2|x>>3)&M1
            sc.append((bin(x).count('1'),t_i-1-j))
        sc.sort()
        cands=[b for d,b in sc[:window]]
        def setcost(S):
            for si,T in enumerate(sets):
                if T==S: return si,(FDZ_tbcost(c,c-1-si) if c<=256 else 9)
            extra=17
            for j2,T in enumerate(sets):
                x=T^S
                if x and not x&(x-1): extra=min(extra,1+FDZ_tbcost(len(sets),len(sets)-1-j2)+4)
            return None,(FDZ_tbcost(c,0) if c<=256 else 9)+extra
        best=None
        # новий тайл
        opts=[]
        for si,T in enumerate(sets):
            if T&need==need: opts.append(T)
        opts.append(need)
        for S in opts:
            si,sc_=setcost(S)
            nc,kind=FDZ_newcost(t,S)
            cost=sc_+1+nc
            if best is None or cost<best[0]: best=(cost,S,(kind,))
        for back in cands:
            src=tiles[t_i-1-back]
            chg=FDZ_chg(t,src)
            Ss=[T for T in sets if T&chg==chg]
            if chg: Ss.append(chg)
            else: Ss.append(sets[-1] if sets else need)
            for S in Ss:
                bw=FDZ_BW()
                if not FDZ_enc_copy(bw,t,src,back,t_i,S): continue
                si,sc_=setcost(S)
                cost=sc_+1+len(bw.bits)
                if cost<best[0]: best=(cost,S,('c',back))
        cost,S,opt=best
        si=sets.index(S) if S in sets else None
        if si is None:
            sets.append(S); si=len(sets)-1
        plan.append((si,opt))
        if si==c-1: c+=1
    if len(sets)>min(n,0x200): raise ValueError('забагато наборів кольорів')
    bw=FDZ_BW()
    bw.put(n&0xff,8); bw.put(n>>8,2)
    bw.tbr(min(n,0x200),len(sets)-1)
    bw.put(sets[0],16)
    for i in range(1,len(sets)):
        best=None
        for j in range(i):
            x=sets[j]^sets[i]
            if x and not x&(x-1): best=(j,x.bit_length()-1); break
        if best:
            bw.bit(0); bw.tb(i,i-1-best[0]); bw.put(best[1],4)
        else:
            bw.bit(1); bw.put(sets[i],16)
    c=1
    for t_i,(t,(si,opt)) in enumerate(zip(tiles,plan)):
        v=0 if si==c-1 else c-1-si
        bw.tbr(c,v)
        if v==0: c+=1
        S=sets[si]
        if opt[0]=='c':
            bw.bit(0); assert FDZ_enc_copy(bw,t,tiles[t_i-1-opt[1]],opt[1],t_i,S)
        else:
            bw.bit(1); FDZ_enc_new(bw,t,S,opt[0]=='n')
    return bw.bytes()


_FDZ_SIG = bytes.fromhex('2a48284945f8d4ca')


def fdz_scan(rom):
    r = bytes(rom)
    e0 = r.find(_FDZ_SIG)
    if e0 < 0:
        return []
    S = set()
    m = _re.search(rb'\x41\xf9(....)\x30\x38..\xc0\xfc\x00\x34', r, _re.S)
    if m:
        B = int.from_bytes(m.group(1), 'big')
        for i in range(512):
            a = B + 0x34 * i
            if a + 4 > len(r):
                break
            off = struct.unpack_from('>I', r, a)[0]
            if not 0 < off < len(r) - B:
                break
            S.add(B + off)
    # потоки після блоків IMP!
    for mm in _re.finditer(b'IMP!', r):
        a = mm.start()
        if a & 1 or a + 0x32 > len(r):
            continue
        S.add(a + 0x32 + struct.unpack_from('>I', r, a + 8)[0])
    # адреси в коді перед викликом розпаковувача
    call = b'\x4e\xb9' + e0.to_bytes(4, 'big')
    for mm in _re.finditer(_re.escape(call), r):
        w = r[max(0, mm.start() - 24):mm.start()]
        for k in _re.finditer(rb'\x41\xf9(....)', w, _re.S):
            S.add(int.from_bytes(k.group(1), 'big'))
        k = _re.search(rb'\x41\xfa(..)', w, _re.S)
    out = []
    for a in sorted(S):
        if a & 1 or a >= len(r):
            continue
        try:
            x = FDZ_fd_decode(r, a)
        except (FDZ_Bad, IndexError):
            continue
        if len(x[0]) < 32 * 8 or x[1] >= len(x[0]):
            continue
        out.append([a, len(x[0]), x[1], 'fdzt', {}])
    res = []
    last = -1
    for e in out:
        if e[0] >= last:
            res.append(e)
            last = e[0] + e[2]
    return res


def fdz_unpack(rom, e):
    try:
        return FDZ_fd_decode(bytes(rom), e[0])
    except (FDZ_Bad, IndexError):
        return None


class FDZFmt(Fmt):
    """Тайли Fantastic Dizzy: лише на місці."""

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'потоки тайлів дописані впритул до інших даних (блоків IMP!) і замінюються лише на місці'

    def in_place_err(self, dlg):
        return 'тайли можна лише замінити на місці.'

    def pack_for(self, rom, e, data):
        x = fdz_unpack(rom, e)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        if len(data) % 32:
            raise ValueError('розмір має бути кратний 32 байтам')
        return FDZ_fd_encode(bytes(data))

    def reprobe(self, app, e):
        x = fdz_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], 'fdzt', {}] if x else None


def detect(rom, platform):
    return platform == 'md' and (bytes(rom).find(_SIG) >= 0 or bytes(rom).find(_FDZ_SIG) >= 0)


def scan_tables(rom, platform):
    return (imp_scan(rom) + fdz_scan(rom)) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'fdzt':
        return fdz_unpack(rom, e)
    return imp_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'fdzt':
        return FDZ_fd_encode(bytes(data))
    t = (meta or {}).get('t')
    return imp_encode(data, bytes.fromhex(t) if t else None)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'fdzt':
        return None
    x = imp_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'imp': ImpFmt, 'fdzt': FDZFmt}
