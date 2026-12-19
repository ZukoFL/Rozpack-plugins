# -*- coding: utf-8 -*-
"""Плагін Rozpack. Game Freak: спрайти Pokémon Red/Blue/Yellow і LZ Pokémon Gold/Silver/Crystal.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Game Freak (Pokémon)'
PLATFORMS = ('gb',)
ORDER = 74
FORMATS = {'pkmn': 'Game Freak, спрайти (GB)', 'g2lz': 'Game Freak LZ (GBC)'}


# розпізнавання HAL (той самий початок розпаковувача, що й у Pokémon Gold/Silver) — щоб не плутати формати
_HAL_SIG = bytes.fromhex('7efeffc8e6e0fee02010')


def _hal_is(rom):
    i = rom.find(_HAL_SIG)
    return i >= 0 and rom.find(bytes.fromhex('2acb7f280be67f2f83'), i, i + 0x100) < 0


# =====================================================================
#  Game Boy: спрайти Pokémon Red/Blue (бітове стиснення Game Freak). Байт розмірів (ширина × висота в тайлах),
#  біт «який буфер першим», дві бітові площини: пари бітів по стовпцях (4 проходи по 2 біти),
#  пакети RLE (нулі: одиниці, 0, число) і пакети даних (пари до 00); режим 0/1/2 між площинами —
#  диференційне декодування рядків і XOR площин. Дані в Rozpack — тайли 2bpp рядками (ширина = ширина спрайта).
#  Адреси — таблиця характеристик покемонів, таблиця тренерів і код гри. Вставка — лише на місце оригіналу.
# =====================================================================
_PKMN_SIG = rb'\xfa..\x3d\x20.\xcd..\xea..\x3e\x08\xea..\xfa..\x07\xea..\xe6\x01\xc9'

_PKMN_OFFS = [(1 << (c + 1)) - 1 for c in range(17)]

class _PkBits:
    def __init__(self, rom, p):
        self.rom, self.p, self.k, self.cur = rom, p, 0, 0

    def bit(self):
        if not self.k:
            self.cur = self.rom[self.p]
            self.p += 1
            self.k = 8
        self.k -= 1
        return (self.cur >> self.k) & 1

def _pkmn_chunk(br, W, H, buf):
    n = W * 4 * H
    i = 0
    rle = br.bit() == 0
    while True:
        if rle:
            c = 0
            while br.bit():
                c += 1
                if c > 15:
                    raise ValueError
            v = 0
            for _ in range(c + 1):
                v = v * 2 + br.bit()
            i += _PKMN_OFFS[c] + v          # нулі — буфер і так порожній
            if i >= n:
                return
        else:
            while True:
                v = br.bit() * 2 + br.bit()
                if not v:
                    break
                col, rest = divmod(i, 4 * H)
                off, row = divmod(rest, H)
                buf[col * H + row] |= v << (2 * (3 - off))
                i += 1
                if i == n:
                    return
        rle = not rle

def _pkmn_diff(buf, W, H, enc=False):
    out = bytearray(len(buf))
    for row in range(H):
        last = 0
        for col in range(W):
            b = buf[col * H + row]
            v = 0
            for k in range(7, -1, -1):
                bit = (b >> k) & 1
                if enc:
                    v |= (bit ^ last) << k
                    last = bit
                else:
                    last ^= bit
                    v |= last << k
            out[col * H + row] = v
    return out

def pkmn_stream(rom, p):
    """(ширина, висота в тайлах, площина 1, площина 2, кінець) або None."""
    try:
        h = rom[p]
        W, Hn = h >> 4, h & 15
        if not (1 <= W <= 15 and 1 <= Hn <= 15):
            return None
        H = Hn * 8
        br = _PkBits(rom, p + 1)
        b = [bytearray(W * H), bytearray(W * H)]
        first = br.bit()
        _pkmn_chunk(br, W, H, b[first])
        m = 0
        if br.bit():
            m = 1 + br.bit()
        _pkmn_chunk(br, W, H, b[first ^ 1])
        F, S = b[first], b[first ^ 1]
        if m == 0:
            F, S = _pkmn_diff(F, W, H), _pkmn_diff(S, W, H)
        elif m == 1:
            F = _pkmn_diff(F, W, H)
            S = bytearray(x ^ y for x, y in zip(S, F))
        else:
            S = _pkmn_diff(S, W, H)
            F = _pkmn_diff(F, W, H)
            S = bytearray(x ^ y for x, y in zip(S, F))
        b1, b2 = (F, S) if first == 0 else (S, F)
        return W, Hn, bytes(b1), bytes(b2), br.p
    except (IndexError, ValueError):
        return None

def _pkmn_tiles(W, Hn, b1, b2):
    H = Hn * 8
    out = bytearray()
    for ty in range(Hn):
        for tx in range(W):
            for y in range(8):
                i = tx * H + ty * 8 + y
                out += bytes((b1[i], b2[i]))
    return bytes(out)

def pkmn_decompress(rom, off):
    r = pkmn_stream(rom, off)
    return (_pkmn_tiles(*r[:4]), r[4] - off) if r else None

def pkmn_scan(rom):
    """Записи [адреса, розмір, стиснено, 'pkmn', {'w': ширина, 'h': висота}]."""
    rom = bytes(rom)
    if not _re.search(_PKMN_SIG, rom[:0x4000], _re.S) or rom.find(bytes.fromhex('0100030007000f001f00')) < 0:
        return []
    n = len(rom)
    nb = n // 0x4000
    memo = {}

    def hit(p):
        if p not in memo:
            r = pkmn_stream(rom, p) if 0 < p < n else None
            memo[p] = r if r and (r[4] - 1) // 0x4000 == p // 0x4000 else None
        return memo[p]

    def at(b, a):
        return b * 0x4000 + a - 0x4000 if 0x4000 <= a < 0x8000 and 0 < b < nb else -1

    found = set()

    def mon(k):
        dims = rom[k + 10]
        fp = rom[k + 11] | rom[k + 12] << 8
        bp = rom[k + 13] | rom[k + 14] << 8
        for b in range(1, min(nb, 0x40)):
            f, g = at(b, fp), at(b, bp)
            if f > 0 and g > 0 and rom[f] == dims and rom[g] == 0x44 and hit(f) and hit(g):
                found.update((f, g))
                return True
        return False

    # таблиця характеристик: записи по 28 байтів з номерами 1, 2, 3…
    for k in range(n - 28 * 150):
        if rom[k] == 1 and rom[k + 28] == 2 and rom[k + 56] == 3 and all(rom[k + 28 * i] == i + 1 for i in range(150)):
            for i in range(151):
                if rom[k + 28 * i] == i + 1:
                    mon(k + 28 * i)
            break
    # окремий запис Mew (у Red/Blue він поза таблицею)
    for m in _re.finditer(rb'\x97(?=.{9}[\x11-\x77])', rom, _re.S):
        if m.start() + 15 <= n:
            mon(m.start())
    # таблиця тренерів: записи по 5 байтів (вказівник на спрайт і гроші), спрайти 7×7 в одному банку
    hi = bytes(1 if 0x40 <= x < 0x80 else 0 for x in rom)
    i = 0
    while i < n - 60:
        if all(hi[i + 1 + 5 * j] for j in range(10)):
            for b in range(1, min(nb, 0x40)):
                run = []
                j = i
                while j + 2 <= n:
                    t = at(b, rom[j] | rom[j + 1] << 8)
                    if t < 0 or rom[t] != 0x77 or not hit(t):
                        break
                    run.append(t)
                    j += 5
                if len(run) >= 10:
                    found.update(run)
                    i = j
                    break
        i += 1
    # код: LD DE,спрайт з LD BC,(банк, …) поруч або спрайт одразу після відомого (через FF після вставки);
    # спрайти з коду — від 4×4 до 7×7 тайлів (менші LD DE/LD BC — це копіювання тайлів без стиснення)
    ends = {}
    for p in found:
        ends.setdefault(p // 0x4000, []).append(hit(p)[4])
    for m in _re.finditer(rb'\x11(..)', rom, _re.S):
        a = int.from_bytes(m.group(1), 'little')
        if not 0x4000 <= a < 0x8000:
            continue
        nxt = rom[m.end():m.end() + 3]
        banks = [nxt[2]] if len(nxt) == 3 and nxt[0] == 0x01 else []
        for b in banks + [None]:
            for bb in ([b] if b is not None else list(ends)):
                t = at(bb, a)
                if t <= 0 or t in found or rom[t] >> 4 not in range(4, 8) or rom[t] & 15 not in range(4, 8) or not hit(t):
                    continue
                if b is not None or any(e <= t and all(x == 0xFF for x in rom[e:t]) and t - e < 0x400 for e in ends.get(bb, ())):
                    found.add(t)
    res = []
    last = 0
    for p in sorted(found):
        if p < last:
            continue
        W, Hn, _b1, _b2, end = hit(p)
        res.append([p, W * Hn * 16, end - p, 'pkmn', {'w': W, 'h': Hn}])
        last = end
    return res

def _pkmn_put_chunk(bits, buf, W, H):
    P = [(buf[col * H + row] >> (2 * off)) & 3 for col in range(W) for off in (3, 2, 1, 0) for row in range(H)]
    n = len(P)
    i = 0

    def put(v, k):
        for j in range(k - 1, -1, -1):
            bits.append((v >> j) & 1)

    rle = P[0] == 0
    put(0 if rle else 1, 1)
    while i < n:
        if rle:
            j = i
            while j < n and P[j] == 0:
                j += 1
            cnt = j - i
            c = 0
            while _PKMN_OFFS[c + 1] <= cnt:
                c += 1
            put((1 << c) - 1, c)
            put(0, 1)
            put(cnt - _PKMN_OFFS[c], c + 1)
            i = j
        else:
            while i < n and P[i]:
                put(P[i], 2)
                i += 1
            if i < n:
                put(0, 2)
        rle = not rle

def pkmn_compress(data, meta):
    W, Hn = meta['w'], meta['h']
    if len(data) != W * Hn * 16:
        raise ValueError('Спрайт має бути %d×%d тайлів (%d байт) — гра бере розмір з таблиці.' % (W, Hn, W * Hn * 16))
    H = Hn * 8
    b1 = bytearray(W * H)
    b2 = bytearray(W * H)
    for ty in range(Hn):
        for tx in range(W):
            for y in range(8):
                i = tx * H + ty * 8 + y
                s = ((ty * W + tx) * 8 + y) * 2
                b1[i], b2[i] = data[s], data[s + 1]
    best = None
    for first in (0, 1):
        F, S = (b1, b2) if first == 0 else (b2, b1)
        for m in (0, 1, 2):
            cf = _pkmn_diff(F, W, H, True)
            if m == 0:
                cs = _pkmn_diff(S, W, H, True)
            elif m == 1:
                cs = bytearray(x ^ y for x, y in zip(S, F))
            else:
                cs = _pkmn_diff(bytearray(x ^ y for x, y in zip(S, F)), W, H, True)
            bits = [first]
            _pkmn_put_chunk(bits, cf, W, H)
            bits += [0] if m == 0 else [1, m - 1]
            _pkmn_put_chunk(bits, cs, W, H)
            bits += [0] * (-len(bits) % 8)
            out = bytes((W << 4 | Hn,)) + bytes(int(''.join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits), 8))
            if best is None or len(out) < len(best):
                best = out
    return best

# =====================================================================
#  Game Boy Color: LZ Pokémon Gold/Silver/Crystal. Команда: 3 біти коду + довжина-1 (5 біт; код 7 — довга
#  форма: ще 3 біти коду і 10 біт довжини), FF — кінець. 0 — байти як є, 1 — повтор байта, 2 — два байти
#  по черзі, 3 — нулі, 4 — копія, 5 — копія з віддзеркаленими бітами, 6 — копія задом наперед
#  (зсув: 1ooooooo — назад від поточної позиції, інакше 16-бітна адреса від початку).
#  Адреси — таблиці [банк][lo hi] (спрайти покемонів, тренерів) і код (LD HL / LD DE / LD A,банк / CALL).
# =====================================================================
_G2LZ_SIG = bytes.fromhex('7efeffc8e6e0fee02010')

_G2_REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))

def g2lz_stream(rom, p, lim=0x8000, strict=True):
    o = bytearray()
    q = p
    try:
        while True:
            b = rom[q]
            if b == 0xFF:
                return bytes(o), q + 1
            if b & 0xE0 == 0xE0:
                cmd = (b << 3) & 0xE0
                L = ((b & 3) << 8 | rom[q + 1]) + 1
                q += 2
            else:
                cmd = b & 0xE0
                L = (b & 0x1F) + 1
                q += 1
            if cmd == 0x00:
                if q + L > len(rom):
                    return None
                o += rom[q:q + L]
                q += L
            elif cmd == 0x20:
                o += bytes((rom[q],)) * L
                q += 1
            elif cmd == 0x40:
                a, c = rom[q], rom[q + 1]
                q += 2
                o += bytes((a, c)) * (L // 2) + (bytes((a,)) if L & 1 else b'')
            elif cmd == 0x60:
                o += bytes(L)
            elif cmd in (0x80, 0xA0, 0xC0):
                x = rom[q]
                if x & 0x80:
                    s = len(o) - (x & 0x7F) - 1
                    q += 1
                else:
                    s = x << 8 | rom[q + 1]
                    q += 2
                if cmd == 0xC0:
                    if strict and (s >= len(o) or s - L + 1 < 0):
                        return None
                    for i in range(L):
                        o.append(o[s - i] if 0 <= s - i < len(o) else 0)
                else:
                    if strict and (s < 0 or s >= len(o)):
                        return None
                    for i in range(L):
                        v = o[s + i] if 0 <= s + i < len(o) else 0
                        o.append(_G2_REV[v] if cmd == 0xA0 else v)
            else:
                return None
            if len(o) > lim:
                return None
    except IndexError:
        return None

def g2lz_decompress(rom, off):
    r = g2lz_stream(rom, off, 0x10000, False)
    return (r[0], r[1] - off) if r else None

def g2lz_scan(rom):
    """Записи [адреса, розмір, стиснено, 'g2lz', None]."""
    rom = bytes(rom)
    if rom.find(_G2LZ_SIG) < 0 or _hal_is(rom):
        return []
    n = len(rom)
    nb = n // 0x4000
    memo = {}

    def hit(t, tiles=True):
        if t not in memo:
            r = g2lz_stream(rom, t, 0x1800) if 0 < t < n else None
            memo[t] = (len(r[0]), r[1] - t) if r and len(r[0]) >= 16 and (r[1] - 1) // 0x4000 == t // 0x4000 else None
        v = memo[t]
        return v if v and (not tiles or v[0] % 16 == 0) else None

    def tgt(i, b=None):
        b = rom[i] if b is None else b
        a = rom[i + 1] | rom[i + 2] << 8
        return b * 0x4000 + a - 0x4000 if 0 < b < nb and 0x4000 <= a < 0x8000 else None

    found = set()
    # таблиці [банк][lo hi]: серії записів, що розпаковуються в тайли; банки, які гра переносить
    # (FixPicBank у Gold/Silver), визначаємо за більшістю записів таблиці
    # Crystal зберігає банк спрайтів мінус $36 (FixPicBank додає його назад)
    for shift in (0, 0x36):
        if shift and len(found) >= 100:
            break
        cheap = bytes(1 if 0 < rom[i] + shift < nb and 0x40 <= rom[i + 2] < 0x80 else 0 for i in range(n - 2)) + b'\0\0'
        runs = []
        for st in range(3):
            cur = []
            for i in range(st, n - 2, 3):
                if cheap[i] and cheap[i + 3:i + 4] != b'\0' and cheap[i + 6:i + 7] != b'\0' or (cur and cheap[i]):
                    t = tgt(i, rom[i] + shift)
                    if t is not None and hit(t):
                        cur.append(i)
                        continue
                if len(cur) >= 3:
                    runs.append((cur[0], cur[-1] + 3))
                cur = []
            if len(cur) >= 3:
                runs.append((cur[0], cur[-1] + 3))
        runs.sort()
        clusters = []
        for a, b in runs:
            if clusters and a % 3 == clusters[-1][0] % 3 and a - clusters[-1][1] <= 30:
                clusters[-1][1] = b
            else:
                clusters.append([a, b])
        for a, b in clusters:
            ent = range(a, b, 3)
            alt = {}
            if (b - a) // 3 >= 10:
                for raw in {rom[i] for i in ent}:
                    cnt = {}
                    for i in ent:
                        t = tgt(i, rom[i] + shift)
                        if rom[i] != raw or (t is not None and hit(t)):
                            continue
                        for c in range(1, nb):
                            t = tgt(i, c)
                            if t is not None and hit(t):
                                cnt[c] = cnt.get(c, 0) + 1
                    if cnt:
                        c = max(cnt, key=cnt.get)
                        if cnt[c] >= 2:
                            alt[raw] = c
            for i in ent:
                t = tgt(i, rom[i] + shift)
                if t is not None and hit(t):
                    found.add(t)
                elif rom[i] in alt:
                    t = tgt(i, alt[rom[i]])
                    if t is not None and hit(t):
                        found.add(t)
    # код: LD HL,дані / LD DE,куди / LD A,банк / CALL FarDecompress, або CALL Decompress у тому ж банку
    dec = rom.find(_G2LZ_SIG) - 8
    for m in _re.finditer(rb'\x21(..)\x11..(?:\x3e(.))?\xcd(..)', rom, _re.S):
        a = int.from_bytes(m.group(1), 'little')
        call = int.from_bytes(m.group(3), 'little')
        if not 0x4000 <= a < 0x8000:
            continue
        if m.group(2) is not None and dec - 0x20 <= call < dec:
            b = m.group(2)[0]
        elif m.group(2) is None and call == dec and m.start() >= 0x4000:
            b = m.start() // 0x4000
        else:
            continue
        t = b * 0x4000 + a - 0x4000 if 0 < b < nb else None
        if t is not None and hit(t, False):
            found.add(t)
    res = []
    last = 0
    for p in sorted(found):
        if p < last:
            continue
        sz, cl = memo[p]
        res.append([p, sz, cl, 'g2lz', None])
        last = p + cl
    return res

def g2lz_compress(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байт.')

    def hdr(cmd, L):
        L -= 1
        if L < 32:
            return bytes((cmd << 5 | L,))
        return bytes((0xE0 | cmd << 2 | L >> 8, L & 0xFF))

    def ocost(s, i):
        return 1 if 0 < i - s <= 128 else 2

    def oenc(s, i):
        return bytes((0x80 | (i - s - 1),)) if 0 < i - s <= 128 else bytes((s >> 8, s & 0xFF))

    pos = {}
    M = [None] * n
    for i in range(n):
        cand = []
        if i + 2 < n:
            k = d[i:i + 3]
            best = 2
            for j in reversed(pos.get(k, [])[-64:]):
                if j > 0x7FFF:
                    continue
                L = 0
                while i + L < n and L < 1024 and d[j + L] == d[i + L]:
                    L += 1
                if L > best:
                    best = L
                    cand.append((4, L, j))
            pos.setdefault(k, []).append(i)
        M[i] = cand
    rv = {}
    for j in range(n):
        rv.setdefault(_G2_REV[d[j]], []).append(j)
    rpos = {}
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    for i in range(n):
        c = cost[i]
        if c >= INF:
            if i >= 3:
                rpos.setdefault(bytes((d[i - 1], d[i - 2], d[i - 3])), []).append(i - 1)
            continue
        # байти як є (до 1024)
        for L in range(1, min(1024, n - i) + 1):
            cc = c + (1 if L <= 32 else 2) + L
            if cc < cost[i + L]:
                cost[i + L] = cc
                back[i + L] = (0, L)
            if L > 64 and cc > cost[i + L] + 40:
                break
        k = 1
        while i + k < n and k < 1024 and d[i + k] == d[i]:
            k += 1
        for L in range(2, k + 1):
            cmd = 3 if d[i] == 0 else 1
            cc = c + (1 if L <= 32 else 2) + (0 if cmd == 3 else 1)
            if cc < cost[i + L]:
                cost[i + L] = cc
                back[i + L] = (cmd, L)
        if i + 1 < n:
            k = 2
            while i + k < n and k < 1024 and d[i + k] == d[i + k - 2]:
                k += 1
            for L in range(3, k + 1):
                cc = c + (1 if L <= 32 else 2) + 2
                if cc < cost[i + L]:
                    cost[i + L] = cc
                    back[i + L] = (2, L)
        for cmd, L, j in M[i]:
            for LL in {L, min(L, 32), 3, 4}:
                if 3 <= LL <= L:
                    cc = c + (1 if LL <= 32 else 2) + ocost(j, i)
                    if cc < cost[i + LL]:
                        cost[i + LL] = cc
                        back[i + LL] = (4, LL, j)
        # віддзеркалені біти (джерело може заходити в щойно записане)
        if i + 2 < n:
            for j in rv.get(d[i], [])[-48:]:
                if j >= i or j > 0x7FFF:
                    continue
                L = 0
                while i + L < n and L < 1024 and _G2_REV[d[j + L]] == d[i + L]:
                    L += 1
                for LL in {L, min(L, 32)}:
                    if LL >= 3:
                        cc = c + (1 if LL <= 32 else 2) + ocost(j, i)
                        if cc < cost[i + LL]:
                            cost[i + LL] = cc
                            back[i + LL] = (5, LL, j)
        # копія задом наперед
        if i + 2 < n:
            for j in rpos.get(d[i:i + 3], [])[-48:]:
                L = 0
                while i + L < n and j - L >= 0 and L < 1024 and d[j - L] == d[i + L]:
                    L += 1
                for LL in {L, min(L, 32)}:
                    if LL >= 3:
                        cc = c + (1 if LL <= 32 else 2) + ocost(j, i)
                        if cc < cost[i + LL]:
                            cost[i + LL] = cc
                            back[i + LL] = (6, LL, j)
        if i >= 2 and i - 1 <= 0x7FFF:
            rpos.setdefault(bytes((d[i - 1], d[i - 2], d[i - 3])) if i >= 3 else b'', []).append(i - 1)
    toks = []
    i = n
    while i:
        t = back[i]
        toks.append((i - t[1],) + t)
        i -= t[1]
    toks.reverse()
    out = bytearray()
    for t in toks:
        i, cmd, L = t[:3]
        out += hdr(cmd, L)
        if cmd == 0:
            out += d[i:i + L]
        elif cmd == 1:
            out.append(d[i])
        elif cmd == 2:
            out += d[i:i + 2]
        elif cmd in (4, 5, 6):
            out += oenc(t[3], i)
    out.append(0xFF)
    return bytes(out)

class PkmnFmt(Fmt):
    def meta_lines(self, app, e):
        lines = app.default_meta_lines(e)
        if len(e) > 4 and isinstance(e[4], dict):
            lines.append('спрайт %d×%d тайлів (тайли рядками — ширина %d)' % (e[4]['w'], e[4]['h'], e[4]['w']))
        return lines


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_tables(rom, platform):
    return pkmn_scan(rom) + g2lz_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    return pkmn_decompress(rom, e[0]) if e[3] == 'pkmn' else g2lz_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'pkmn':
        if not isinstance(meta, dict):
            raise ValueError('Невідомий розмір спрайта — відкрийте ROM заново.')
        return pkmn_compress(data, meta)
    return g2lz_compress(data)


BEHAVIORS = {'pkmn': PkmnFmt, 'g2lz': BigBufFmt}
