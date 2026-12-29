# -*- coding: utf-8 -*-
"""Плагін Rozpack. Pack-Ice 2.x (заголовок «Ice!», пакувальник з Atari ST): James Bond 007: The Duel (MD).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Pack-Ice 2.x (James Bond 007: The Duel)'
PLATFORMS = ('md',)
ORDER = 64
FORMATS = {'ice2': 'Pack-Ice 2.x («Ice!»)'}

# =====================================================================
#  Блок: «Ice!», стиснений розмір (u32, разом із заголовком), розпакований розмір (u32), далі дані.
#  Розпаковка йде з кінця в обидва боки: з кінця блоку читаються довгі слова бітового потоку (старший біт
#  першим, у слові-«маркері» за останнім бітом стоїть одиниця) і байти як є, вихід пишеться з кінця.
#  Цикл: біт 1 — байти як є (0 — один; 1 — довжина за таблицею 2/2/3/8/15 біт), потім (якщо вихід не
#  заповнено) копія: довжина 2, 3, 4–5, 6–9, 10–1033 (префікс 0/10/110/1110/1111); зсув для довжини 2 —
#  1+9 або 0+6 біт, для інших — 0+8 (+32), 10+5, 11+12 (+288); джерело = позиція + довжина + зсув.
# =====================================================================
_ICE_LIT = ((1, 3, 1), (1, 3, 4), (2, 7, 7), (7, 255, 0xE), (14, 0x7FFF, 0x10D))


def ice_decode(rom, o, max_out=0x100000):
    """(дані, стиснений_розмір) або None."""
    r = rom
    if bytes(r[o:o + 4]) != b'Ice!':
        return None
    pl, ul = struct.unpack_from('>II', r, o + 4)
    if pl < 16 or not 0 < ul <= max_out or o + pl > len(r):
        return None
    lo = o + 12
    out = bytearray(ul)
    q = ul
    st = [int.from_bytes(r[o + pl - 4:o + pl], 'big'), o + pl - 4]

    def bit():
        d7 = st[0]
        c = d7 >> 31
        d7 = (d7 << 1) & 0xFFFFFFFF
        if not d7:
            a = st[1] - 4
            if a < lo:
                raise IndexError
            st[1] = a
            v = int.from_bytes(r[a:a + 4], 'big')
            c = v >> 31
            d7 = ((v << 1) & 0xFFFFFFFF) | 1
        st[0] = d7
        return c

    def bits(n):
        v = 0
        for _ in range(n):
            v = (v << 1) | bit()
        return v

    try:
        while True:
            if bit():
                if not bit():
                    n = 1
                else:
                    for nb, mx, base in _ICE_LIT:
                        v = bits(nb + 1)
                        if v != mx:
                            break
                    n = v + base + 1
                a = st[1] - n
                if a < lo or n > q:
                    return None
                out[q - n:q] = r[a:a + n]
                st[1] = a
                q -= n
            if q <= 0:
                break
            k = 0
            while k < 4 and bit():
                k += 1
            d4 = (0, 1, 2 + bits(1) if k == 2 else 0, 4 + bits(2) if k == 3 else 0, 8 + bits(10) if k == 4 else 0)[k]
            if d4 == 0:
                off = bits(9) + 0x40 if bit() else bits(6)
            elif not bit():
                off = bits(8) + 0x20
            elif not bit():
                off = bits(5)
            else:
                off = bits(12) + 0x120
            L = d4 + 2
            s = q + L + off
            if s > ul or L > q:
                return None
            for _ in range(L):
                q -= 1
                s -= 1
                out[q] = out[s]
            if q <= 0:
                break
    except IndexError:
        return None
    return bytes(out), pl


def ice_encode(data):
    """Пакуємо перевернуті дані звичайним LZ (копія не перекриває себе), потім розкладаємо потік:
    довгі слова бітів і байти як є — у тому порядку, в якому їх читатиме розпаковувач, з кінця блоку."""
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    R = data[::-1]
    # пошук збігів у R: джерело раніше на відстань D >= L, зсув = D - L
    head = {}
    prev = [-1] * n

    def ins(i):
        if i + 2 <= n:
            k = R[i:i + 2]
            prev[i] = head.get(k, -1)
            head[k] = i

    def ok(L, off):
        if L == 2:
            return off < 0x240
        return off < 0x1120

    def best(i):
        bl = bo = 0
        j = head.get(R[i:i + 2], -1) if i + 2 <= n else -1
        tries = 128
        while j >= 0 and tries:
            D = i - j
            if D - 2 >= 0x1120:
                break
            mx = min(1033, n - i, D)
            L = 0
            while L < mx and R[j + L] == R[i + L]:
                L += 1
            if L >= 2 and L > bl and ok(L, D - L):
                bl, bo = L, D - L
                if L == 1033:
                    break
            j = prev[j]
            tries -= 1
        return bl, bo

    def cost(L, off):
        if L == 2:
            return 1 + 1 + (9 if off >= 0x40 else 6)
        lb = 2 if L == 3 else 4 if L <= 5 else 6 if L <= 9 else 14
        ob = 9 if 0x20 <= off < 0x120 else 7 if off < 0x20 else 14
        return lb + ob

    # оптимальний розбір (динамічне програмування з кінця)
    head.clear()
    cands = [None] * n
    for i in range(n):
        lst = []
        if i + 2 <= n:
            j = head.get(R[i:i + 2], -1)
            tries = 256
            seenL = 0
            while j >= 0 and tries:
                D = i - j
                if D - 2 >= 0x1120:
                    break
                mx = min(1033, n - i, D)
                if mx < 2:
                    j = prev[j]
                    tries -= 1
                    continue
                if seenL >= 2 and (seenL >= mx or R[j + seenL] != R[i + seenL]):
                    j = prev[j]
                    tries -= 1
                    continue
                L = 2
                while L < mx and R[j + L] == R[i + L]:
                    L += 1
                if L > seenL:
                    lst.append((D, L, seenL))
                    if L >= 256 and tries > 32:
                        tries = 32              # довгий збіг уже є: далі шукаємо недовго
                    seenL = max(seenL, L)
                    if L == 1033:
                        break
                j = prev[j]
                tries -= 1
        cands[i] = lst
        ins(i)
    INF = 1 << 40
    g = [INF] * (n + 1)            # почати з копії в позиції j
    gc = [None] * (n + 1)
    f = [INF] * (n + 1)            # почати з фази «байти як є»
    fn = [0] * (n + 1)
    g[n] = 0
    f[n] = 1

    def lh(m):
        if m == 0:
            return 1
        if m == 1:
            return 2
        return 4 if m <= 4 else 6 if m <= 7 else 9 if m <= 14 else 17 if m <= 269 else 33
    import collections as _co
    h = [INF] * (n + 1)
    h[n] = 8 * n
    wins = [(_co.deque(), 15, 269), (_co.deque(), 270, 0x10E + 0x7FFE)]
    for dq, lo_, hi_ in wins:
        pass
    for i in range(n - 1, -1, -1):
        # g[i]: копія в позиції i
        best = INF
        bc = None
        for D, M, pl in cands[i]:
            Ls = set(range(max(2, pl + 1), min(M, 11) + 1))
            Ls.add(M)
            for t in (5, 9, 10):
                if pl < t < M:
                    Ls.add(t)
            for L in Ls:
                off = D - L
                if not ok(L, off):
                    continue
                c = cost(L, off) + f[i + L]
                if c < best:
                    best, bc = c, (L, off)
        g[i] = best
        gc[i] = bc
        # f[i]: m байтів як є, потім копія (або кінець); h[j] = g[j] + 8j, вікна мінімумів
        h[i] = g[i] + 8 * i
        for dq, lo_, hi_ in wins:
            jn = i + lo_
            if jn <= n:
                while dq and h[dq[-1]] >= h[jn]:
                    dq.pop()
                dq.append(jn)
            while dq and dq[0] > i + hi_:
                dq.popleft()
        bf = INF
        bm = 0
        for m in range(0, min(14, n - i) + 1):
            c = lh(m) + h[i + m] - 8 * i
            if c < bf:
                bf, bm = c, m
        for (dq, lo_, hi_), hd in zip(wins, (17, 33)):
            if dq:
                j = dq[0]
                c = hd + h[j] - 8 * i
                if c < bf:
                    bf, bm = c, j - i
        f[i] = bf
        fn[i] = bm
    toks = []
    i = 0
    while True:
        m = fn[i]
        toks.append(('L', R[i:i + m]))
        i += m
        if i >= n:
            break
        L, off = gc[i]
        toks.append(('M', L, off))
        i += L
        if i >= n:
            toks.append(('L', b''))
            break
    # бітова послідовність і байти в порядку читання
    seq = []                       # ('b', біт) | ('y', байт)

    def put(v, k):
        for s in range(k - 1, -1, -1):
            seq.append(('b', (v >> s) & 1))

    def put_lit(b):
        m = len(b)
        while m:
            c = min(m, 0x10E + 0x7FFE)
            if c == 1:
                put(1, 1)
                put(0, 1)
            else:
                put(1, 1)
                put(1, 1)
                d1 = c - 1
                for nb, mx, base in _ICE_LIT:
                    v = d1 - base
                    if v < mx or nb == 14:
                        put(v, nb + 1)
                        break
                    put(mx, nb + 1)
            seq.extend(('y', x) for x in b[len(b) - m:len(b) - m + c])
            m -= c
            if m:
                # між шматками байтів має бути копія; щоб цього уникнути, ділимо так, щоб вистачало одного
                raise ValueError('Задовгий шматок байтів як є.')

    for t in toks:
        if t[0] == 'L':
            if t[1]:
                put_lit(t[1])
            else:
                put(0, 1)
            continue
        _, L, off = t
        d4 = L - 2
        if d4 == 0:
            put(0, 1)
        elif d4 == 1:
            put(0b10, 2)
        elif d4 <= 3:
            put(0b110, 3)
            put(d4 - 2, 1)
        elif d4 <= 7:
            put(0b1110, 4)
            put(d4 - 4, 2)
        else:
            put(0b1111, 4)
            put(d4 - 8, 10)
        if d4 == 0:
            if off >= 0x40:
                put(1, 1)
                put(off - 0x40, 9)
            else:
                put(0, 1)
                put(off, 6)
        elif 0x20 <= off < 0x120:
            put(0, 1)
            put(off - 0x20, 8)
        elif off < 0x20:
            put(0b10, 2)
            put(off, 5)
        else:
            put(0b11, 2)
            put(off - 0x120, 12)
    # токени чергуються L, M, L, M, …, L — останній L закінчує вихід (перевірка після байтів як є)
    bitsall = [v for k, v in seq if k == 'b']
    B = len(bitsall)
    k0 = B % 32
    first = 0
    for v in bitsall[:k0]:
        first = (first << 1) | v
    first = ((first << 1) | 1) << (31 - k0)
    chunks = [first.to_bytes(4, 'big')]
    bi = 0
    for k, v in seq:
        if k == 'b':
            if bi >= k0 and (bi - k0) % 32 == 0:
                w = 0
                for x in bitsall[bi:bi + 32]:
                    w = (w << 1) | x
                chunks.append(w.to_bytes(4, 'big'))
            bi += 1
        else:
            chunks.append(bytes((v,)))
    body = b''.join(c[::-1] if len(c) == 4 else c for c in chunks)[::-1]
    pl = 12 + len(body)
    return b'Ice!' + struct.pack('>II', pl, n) + body


def ice_scan(rom):
    r = bytes(rom)
    res = []
    for m in _re.finditer(b'Ice!', r):
        o = m.start()
        x = ice_decode(r, o)
        if x:
            res.append([o, len(x[0]), x[1], 'ice2', None])
    return res


class IceFmt(MDGameBigFmt):
    """Адреса блоку — у звичайних 32-бітних вказівниках: блок можна переносити."""
    pass


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(b'Ice!') >= 0


def scan_tables(rom, platform):
    return ice_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ice_decode(rom, e[0])


def pack(data, kind, meta):
    return ice_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ice_decode(rom, off, max(max_size, 0x100000))
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'ice2': IceFmt}
