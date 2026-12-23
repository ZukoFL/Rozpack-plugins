# -*- coding: utf-8 -*-
"""Плагін Rozpack. Delphine Software: RLE-графіка Flashback (SNES); ByteKiller і шматки фону Flashback (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Delphine Software (Flashback SNES і MD)'
PLATFORMS = ('snes', 'md')
ORDER = 82
FORMATS = {'fbrle': 'Delphine RLE (Flashback)', 'fbbk': 'Delphine ByteKiller (Flashback MD)',
           'fbpk': 'Delphine: шматки фону (Flashback MD)'}


# =====================================================================
#  Набори тайлів у контейнерах: [N записів × (u32 зсув від початку контейнера, u16 кількість тайлів)],
#  далі потоки. Потік: [u16 кількість пакетів], пакет: b < 80h — b+1 повторів наступного байта;
#  b ≥ 80h — 256−b байтів як є. Розпаковувач ($C2:CEAA) пише в буфер WRAM, звідти DMA у VRAM.
#  Записи контейнера Rozpack не переписує: лише заміна на місці, кількість тайлів незмінна.
# =====================================================================
_FB_SIG = _re.compile(rb'\xb7\x20\x10\x1e\xa9\x00\x38\xf7\x20\x85\x04\xc8\xb7\x20\xc8\x9f..\x7e\xe8\xc6\x04\xd0\xf4', _re.S)


def fb_decode(r, o):
    try:
        n = r[o] | r[o + 1] << 8
        p = o + 2
        out = bytearray()
        for _ in range(n or 0x10000):
            b = r[p]
            if b < 0x80:
                out += bytes((r[p + 1],)) * (b + 1)
                p += 2
            else:
                k = 256 - b
                if p + 1 + k > len(r):
                    return None
                out += r[p + 1:p + 1 + k]
                p += 1 + k
        return bytes(out), p - o
    except IndexError:
        return None


def fb_encode(data):
    d = bytes(data)
    n = len(d)
    INF = 1 << 40
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        run[i] = run[i + 1] + 1 if d[i] == d[i + 1] else 1
    C = [INF] * (n + 1)
    H = [None] * (n + 1)
    C[n] = 0
    for i in range(n - 1, -1, -1):
        best, h = INF, None
        for L in range(2, min(run[i], 128) + 1):
            v = 2 + C[i + L]
            if v < best:
                best, h = v, ('r', L)
        for L in range(1, min(128, n - i) + 1):
            v = 1 + L + C[i + L]
            if v < best:
                best, h = v, ('l', L)
        C[i] = best
        H[i] = h
    out = bytearray()
    i = cnt = 0
    while i < n:
        t, L = H[i]
        if t == 'r':
            out += bytes((L - 1, d[i]))
        else:
            out += bytes((256 - L,)) + d[i:i + L]
        i += L
        cnt += 1
    if cnt > 0xFFFF:
        raise ValueError('Забагато пакетів.')
    return bytes((cnt & 0xFF, cnt >> 8)) + bytes(out)


def _fb_cont(r, b):
    if b + 6 > len(r):
        return None
    o0 = struct.unpack_from('<I', r, b)[0]
    if o0 % 6 or not 6 <= o0 <= 6 * 512:
        return None
    N = o0 // 6
    ents = []
    for k in range(N):
        o, w = struct.unpack_from('<IH', r, b + 6 * k)
        if b + o >= len(r) or not 0 < w <= 0x400:
            return None
        ents.append((o, w))
    if any(ents[k + 1][0] <= ents[k][0] for k in range(N - 1)):
        return None
    res = []
    for k, (o, w) in enumerate(ents):
        x = fb_decode(r, b + o)
        if not x or len(x[0]) != w * 32:
            return None
        if k + 1 < N:
            gap = ents[k + 1][0] - o - x[1]
            if gap < 0 or (gap and any(r[b + o + x[1]:b + ents[k + 1][0]])):   # після перепакування — нулі
                return None
        res.append([b + o, len(x[0]), x[1], 'fbrle', {'n': w * 32}])
    return res


def fb_scan(rom):
    r = bytes(rom)
    if not _FB_SIG.search(r):
        return []
    res = []
    i = 0
    while i < len(r) - 6:
        x = _fb_cont(r, i)
        if x:
            res += x
            i = x[-1][0] + x[-1][2]
            continue
        i += 1
    return res


class FBFmt(Fmt):
    """Зсуви в записах контейнера Rozpack не переписує: лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить блок за зсувом у контейнері: замінити можна лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок.' % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = fb_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Flashback (Mega Drive). Два формати.
#  fbbk — стиснення Delphine («ByteKiller»): потік читається ВІД КІНЦЯ — останні два слова
#  (32 біти) — [контрольна сума][розмір розпакованого], далі назад — слова бітів (молодший біт першим;
#  у першому слові старший 1 — обмежувач). 0 0 + 3 біти — 1–8 байтів як є; 0 1 + 8 біт — повтор 2 байтів;
#  1 + 2 біти: 0 — 3 байти (9 біт відстані), 1 — 4 (10 біт), 2 — 1–256 (8 біт довжини, 12 біт відстані),
#  3 — 9–264 байти як є. Вивід теж заповнюється від кінця. Контрольна сума — XOR усіх слів: дає
#  надійну перевірку. Гра знає КІНЕЦЬ блоку (таблиці зсувів кімнат, контейнери [зсув][к-сть тайлів]),
#  тож новий потік ставиться впритул до того самого кінця — лише на місці, не довший за старий.
#  fbpk — шматки фону: таблиця 32-бітних зсувів (від’ємний — без стиснення), шматок:
#  [розмір (слово)] + пакети: c < 80h — c+1 байтів як є; інакше — 257−c повторів наступного байта.
# =====================================================================
_FBM_SIG = bytes.fromhex('2c64ddcd2e242424b587e28a660a2424b58744fc0010e292')


def _u32(r, p):
    return int.from_bytes(r[p:p + 4], 'big')


def fbk_decode(r, E):
    if E < 12 or E > len(r):
        return None
    size = _u32(r, E - 4)
    if not 1 <= size <= 0x40000:
        return None
    crc = _u32(r, E - 8)
    bits = _u32(r, E - 12)
    src = E - 16
    crc ^= bits
    out = bytearray(size)
    d = size
    st = [src, bits, crc]

    def nb():
        c = st[1] & 1
        st[1] >>= 1
        if st[1] == 0:
            if st[0] < 0:
                raise IndexError
            b = _u32(r, st[0])
            st[0] -= 4
            st[2] ^= b
            c = b & 1
            st[1] = 0x80000000 | (b >> 1)
        return c

    def gb(k):
        v = 0
        for _ in range(k):
            v = (v << 1) | nb()
        return v
    try:
        while d > 0:
            if not nb():
                if not nb():
                    cnt = gb(3) + 1
                    if cnt > d:
                        return None
                    for _ in range(cnt):
                        d -= 1
                        out[d] = gb(8)
                    continue
                off, cnt = gb(8), 2
            else:
                code = gb(2)
                if code == 3:
                    cnt = gb(8) + 9
                    if cnt > d:
                        return None
                    for _ in range(cnt):
                        d -= 1
                        out[d] = gb(8)
                    continue
                if code == 2:
                    cnt = gb(8) + 1
                    off = gb(12)
                elif code == 1:
                    cnt, off = 4, gb(10)
                else:
                    cnt, off = 3, gb(9)
            if cnt > d or d + off - 1 >= size + 0:
                if cnt > d:
                    return None
            for _ in range(cnt):
                d -= 1
                if d + off >= size:
                    return None
                out[d] = out[d + off]
    except IndexError:
        return None
    if st[2] != 0:
        return None
    return bytes(out), st[0] + 4


def fbk_encode(data):
    d = bytes(data)[::-1]
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    m2 = [0] * n
    m3 = [0] * n
    m4 = [0] * n
    ML = [0] * n
    MO = [0] * n
    head = {}
    for i in range(n):
        if i + 2 <= n:
            key = d[i:i + 2]
            lst = head.get(key)
            if lst:
                cnt = 0
                for j in reversed(lst):
                    off = i - j
                    if off > 4095 or cnt > 96:
                        break
                    cnt += 1
                    L = 2
                    while L < 256 and i + L < n and d[j + L] == d[i + L]:
                        L += 1
                    if off <= 255 and not m2[i]:
                        m2[i] = off
                    if L >= 3 and off <= 511 and not m3[i]:
                        m3[i] = off
                    if L >= 4 and off <= 1023 and not m4[i]:
                        m4[i] = off
                    if L > ML[i]:
                        ML[i], MO[i] = L, off
            head.setdefault(key, []).append(i)
    INF = 1 << 60
    dp = [INF] * (n + 1)
    ch = [None] * (n + 1)
    dp[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        c = None
        for m in range(1, min(264, n - i) + 1):
            v = dp[i + m] + (5 if m <= 8 else 11) + 8 * m
            if v < best:
                best, c = v, ('l', m)
        if m2[i] and dp[i + 2] + 10 < best:
            best, c = dp[i + 2] + 10, ('r2', 2)
        if m3[i] and dp[i + 3] + 12 < best:
            best, c = dp[i + 3] + 12, ('r3', 3)
        if m4[i] and dp[i + 4] + 13 < best:
            best, c = dp[i + 4] + 13, ('r4', 4)
        for L in range(2, ML[i] + 1):
            if dp[i + L] + 23 < best:
                best, c = dp[i + L] + 23, ('rl', L)
        dp[i] = best
        ch[i] = c
    bits = []

    def put(v, k):
        for b in range(k - 1, -1, -1):
            bits.append((v >> b) & 1)
    i = 0
    while i < n:
        t, L = ch[i]
        if t == 'l':
            if L <= 8:
                put(0, 2)
                put(L - 1, 3)
            else:
                put(1, 1)
                put(3, 2)
                put(L - 9, 8)
            for b in d[i:i + L]:
                put(b, 8)
        elif t == 'r2':
            put(1, 2)
            put(m2[i], 8)
        elif t == 'r3':
            put(1, 1)
            put(0, 2)
            put(m3[i], 9)
        elif t == 'r4':
            put(1, 1)
            put(1, 2)
            put(m4[i], 10)
        else:
            put(1, 1)
            put(2, 2)
            put(L - 1, 8)
            put(MO[i], 12)
        i += L
    T = len(bits)
    k0 = T % 32
    longs = []
    v = 0
    for b in range(k0):
        v |= bits[b] << b
    longs.append(v | (1 << k0))
    p = k0
    while p < T:
        v = 0
        for b in range(32):
            v |= bits[p + b] << b
        longs.append(v)
        p += 32
    crc = 0
    for x in longs:
        crc ^= x
    out = bytearray()
    for x in reversed(longs):
        out += x.to_bytes(4, 'big')
    out += crc.to_bytes(4, 'big') + len(data).to_bytes(4, 'big')
    return bytes(out)


def fpk_decode(r, p):
    if p + 2 > len(r):
        return None
    sz = int.from_bytes(r[p:p + 2], 'big')
    q = p + 2
    end = q + sz
    if end > len(r) or sz < 2:
        return None
    out = bytearray()
    while q < end:
        c = r[q]
        q += 1
        if c < 0x80:
            out += r[q:q + c + 1]
            q += c + 1
        else:
            out += bytes((r[q],)) * (257 - c)
            q += 1
    return (bytes(out), sz + 2) if q == end else None


def fpk_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        run[i] = run[i + 1] + 1 if d[i] == d[i + 1] else 1
    INF = 1 << 60
    dp = [INF] * (n + 1)
    ch = [None] * (n + 1)
    dp[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        c = None
        for L in range(2, min(run[i], 129) + 1):
            if dp[i + L] + 2 < best:
                best, c = dp[i + L] + 2, (1, L)
        for m in range(1, min(128, n - i) + 1):
            if dp[i + m] + 1 + m < best:
                best, c = dp[i + m] + 1 + m, (0, m)
        dp[i] = best
        ch[i] = c
    out = bytearray()
    i = 0
    while i < n:
        t, L = ch[i]
        if t:
            out.append(257 - L)
            out.append(d[i])
        else:
            out.append(L - 1)
            out += d[i:i + L]
        i += L
    if len(out) > 0xFFFF:
        raise ValueError('Шматок завеликий: стиснений має бути до 65 535 байтів.')
    return len(out).to_bytes(2, 'big') + bytes(out)


def fbm_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_FBM_SIG, 0, min(n, 0x20000)) < 0:
        return []
    cache = {}

    def valid(E):
        if E not in cache:
            cache[E] = fbk_decode(r, E) if 12 <= E <= n and 16 <= _u32(r, E - 4) <= 0x40000 else None
        return cache[E]
    ends = set()
    # таблиці зсувів кімнат: 64 записи, дані одразу після таблиці (або перший запис = розмір таблиці)
    for b in range(0, n - 260, 2):
        v0 = _u32(r, b)
        cands = []
        if 16 <= v0 <= 0x1000 and not v0 & 3 and b + v0 <= n:
            cands.append(v0 // 4)
        if 0x100 < v0 < 0x40000 and b + v0 <= n:
            x = valid(b + v0)
            if x and x[1] == b + 256:
                cands.append(64)
        for k in cands:
            vals = [_u32(r, b + 4 * i) for i in range(k)]
            if any(vals[i + 1] < vals[i] for i in range(len(vals) - 1)) or b + vals[-1] > n or len(set(vals)) < 2:
                continue
            hit = False
            for v in sorted(set(vals)):
                if valid(b + v):
                    ends.add(b + v)
                    hit = True
            if hit and valid(b):
                ends.add(b)
            break
    # контейнери [зсув до кінця блоку (32 біти)][к-сть тайлів (16 біт, FFFF — без стиснення)]
    for b in range(0, n - 24, 2):
        o0 = _u32(r, b)
        if not 6 <= o0 <= 0x4000:
            continue
        o1 = _u32(r, b + 6)
        o2 = _u32(r, b + 12)
        if not o0 <= o1 <= o2 < 0x80000:
            continue
        c0 = int.from_bytes(r[b + 4:b + 6], 'big')
        if not 1 <= c0 <= 0x800 or not valid(b + o0):
            continue
        k = 0
        while b + 6 * k + 6 <= n and 6 * k < o0:
            o = _u32(r, b + 6 * k)
            c = int.from_bytes(r[b + 6 * k + 4:b + 6 * k + 6], 'big')
            if c != 0xFFFF and c and valid(b + o):
                ends.add(b + o)
            k += 1
    res = []
    for E in sorted(ends):
        x = cache[E]
        res.append([x[1], len(x[0]), E - x[1], 'fbbk', {'end': E}])
    res.sort()
    out = []
    last = 0
    for e in res:
        if e[0] >= last:
            out.append(e)
            last = e[0] + e[2]
    # шматки фону: таблиця 32-бітних зсувів
    S = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        S.update(w for w in a if 0x200 <= w < n - 8 and not w & 1)
    taken = [(e[0], e[0] + e[2]) for e in out]
    for b in sorted(S):
        f = int.from_bytes(r[b:b + 4], 'big', signed=True)
        if f < 32 or f > 0x2000 or f & 3:
            continue
        k = f // 4
        good = 0
        ents = []
        for i in range(k):
            o = int.from_bytes(r[b + 4 * i:b + 4 * i + 4], 'big', signed=True)
            if o > 0 and b + o < n:
                x = fpk_decode(r, b + o)
                if x:
                    good += 1
                    ents.append([b + o, len(x[0]), x[1], 'fbpk', {'tab': b, 'slot': b + 4 * i}])
            elif o < 0 and b - o < n:
                good += 1
        if good * 10 >= k * 9 and len(ents) >= 4:
            for e in ents:
                if not any(a <= e[0] < z for a, z in taken):
                    out.append(e)
    return sorted(out)


class FBBKFmt(Fmt):
    """Гра знає кінець блоку: новий потік ставиться впритул до нього — лише на місці, не довший."""
    WARN_BIGGER = True

    def pack_for(self, rom, e, data):
        b = fbk_encode(data)
        if len(b) > e[2]:
            raise ValueError('Стиснений блок на %d байтів довший за місце (%d): гра знаходить його за кінцем, '
                             'тож перенести не можна. Спростіть графіку.' % (len(b) - e[2], e[2]))
        return bytes(e[2] - len(b)) + b

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0] or len(blob) != dlg.entry[2]:
            return ('Лише на місці', 'Гра знаходить цей блок за його кінцем: замінити можна лише на тому ж місці.')
        return None

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Гра знаходить блок за його кінцем: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = fbk_decode(app.rom, e[4]['end'])
        return [x[1], len(x[0]), e[4]['end'] - x[1], 'fbbk', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


class FBPKFmt(Fmt):
    """Зсув шматка — у таблиці: шматок можна переносити (Rozpack перепише зсув)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [e[4]['slot']]

    def target_problem(self, dlg, tgt):
        if tgt <= dlg.entry[4]['tab']:
            return ('Зсув у таблиці додатний: шматок має лежати після таблиці (0x%X).' % dlg.entry[4]['tab'], True)
        return None

    def repoint(self, app, entry, target, ptrs):
        struct.pack_into('>i', app.rom, entry[4]['slot'], target - entry[4]['tab'])
        return 1

    def reprobe(self, app, e):
        x = fpk_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'fbpk', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = fpk_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'fbpk', entry[4]]] if x else []



def detect(rom, platform):
    if platform == 'md':
        return bytes(rom).find(_FBM_SIG, 0, 0x20000) >= 0
    return platform == 'snes' and _FB_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    if platform == 'md':
        return fbm_scan(rom)
    return fb_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'fbbk':
        x = fbk_decode(rom, e[4]['end'])
        return (x[0], e[4]['end'] - x[1]) if x else None
    if e[3] == 'fbpk':
        return fpk_decode(rom, e[0])
    return fb_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'fbbk':
        return fbk_encode(data)
    if kind == 'fbpk':
        return fpk_encode(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (кількість тайлів записана в контейнері).' % n)
    return fb_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'fbrle': FBFmt, 'fbbk': FBBKFmt, 'fbpk': FBPKFmt}
