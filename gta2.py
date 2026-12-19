# -*- coding: utf-8 -*-
"""Плагін Rozpack. Grand Theft Auto 2 (GBC): LZ + Хаффман.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GTA 2 (GBC)'
PLATFORMS = ('gb',)
ORDER = 70
FORMATS = {'gt2': 'LZ + Хаффман (GBC)'}


# =====================================================================
#  Game Boy Color: LZ + Хаффман (Grand Theft Auto 2). Запис: [довжина запису LE][розмір LE][тип][...].
#  Тип 4 — стиснено: три таблиці кодів (0 — гамма-код Еліаса, інакше довжини кодів по 4 біти,
#  канонічний Хаффман на «кошики» 0, 1, 2^(s-1)…2^s-1), далі бітовий потік від старшого біта:
#  кількість літералів (по 8 біт), довжина збігу - 2, відстань - 1 — і знову, доки не набрано розмір.
#  Адреси записів зашиті в код гри, тож вставка лише на місце; довжину запису не змінюємо.
# =====================================================================
_GT2_SIG = bytes.fromhex('7ea1cb093001d7c6ffcb1030f3')

def _gt2_canon(lens):
    d = {}
    code = 0
    for L in range(1, 16):
        for s, l in enumerate(lens):
            if l == L:
                d[(L, code)] = s
                code += 1
        code <<= 1
    return d

def _gt2_lens(b0, rom, p):
    n = (b0 & 15) + 2
    lens = [b0 >> 4]
    while len(lens) < n:
        c = rom[p]
        p += 1
        lens.append(c & 15)
        if len(lens) < n:
            lens.append(c >> 4)
    return lens, p

def gt2_stream(rom, p, max_out=0x10000):
    """(дані, кінець потоку) для запису з типом 4 за адресою поля розміру, або None."""
    try:
        size = rom[p] | rom[p + 1] << 8
        if rom[p + 2] != 4 or not size or size > max_out:
            return None
        p += 3
        tabs = []
        for _ in range(3):
            b0 = rom[p]
            p += 1
            if b0 == 0:
                tabs.append(None)
                continue
            if not b0 & 15:
                return None
            lens, p = _gt2_lens(b0, rom, p)
            tabs.append(_gt2_canon(lens))
        st = [p, 0x80]

        def bit():
            b = 1 if rom[st[0]] & st[1] else 0
            st[1] >>= 1
            if not st[1]:
                st[1] = 0x80
                st[0] += 1
            return b

        def val(t):
            if t is None:
                k = 0
                while bit():
                    k += 1
                    if k > 16:
                        raise ValueError
                v = 1
                for _ in range(k):
                    v = v * 2 + bit()
                return v - 1
            L = c = 0
            while (L, c) not in t:
                c = c * 2 + bit()
                L += 1
                if L > 15:
                    raise ValueError
            s = t[(L, c)]
            if s < 2:
                return s
            v = 1
            for _ in range(s - 1):
                v = v * 2 + bit()
            return v

        out = bytearray()
        while True:
            k = val(tabs[0])
            if len(out) + k > size + 8:
                return None
            for _ in range(k):
                b = 0
                for _ in range(8):
                    b = b * 2 + bit()
                out.append(b)
            if len(out) >= size:
                break
            L = val(tabs[1]) + 2
            d = val(tabs[2]) + 1
            if d > len(out) or len(out) + L > size + 0x200:
                return None
            for _ in range(L):
                out.append(out[-d])
            if len(out) >= size:
                break
        return bytes(out[:size]), st[0] + (st[1] != 0x80)
    except (IndexError, ValueError):
        return None

def _gt2_padded(rom, a, b):
    """Решта запису після потоку — точний кінець або заповнення FF (так Rozpack вставляє коротші дані)."""
    return a == b or (b <= len(rom) and b - a <= 0x8000 and rom[a:b] == b'\xff' * (b - a))

def gt2_decompress(rom, off, max_out=0x10000):
    """(дані, місце в записі). Місце — довжина запису мінус 2, якщо перед блоком вона є."""
    r = gt2_stream(rom, off, max_out)
    if not r:
        return None
    room = r[1] - off
    if off >= 2:
        rl = rom[off - 2] | rom[off - 1] << 8
        if room <= rl - 2 <= room + 0x8000 and _gt2_padded(rom, r[1], off - 2 + rl):
            room = rl - 2
    return r[0], room

def gt2_scan(rom):
    """Записи [поле розміру, розмір, місце, 'gt2', None] — лише ті, довжина яких точно збігається."""
    if bytes(rom).find(_GT2_SIG) < 0:
        return []
    res = []
    n = len(rom)
    rom = bytes(rom)
    p = rom.find(b'\x04', 6)
    while 0 <= p < n:
        o = p - 2
        rl = rom[o - 2] | rom[o - 1] << 8
        sz = rom[o] | rom[o + 1] << 8
        if 8 <= rl <= 0x8000 and 16 <= sz <= 0x8000 and sz * 8 >= rl:
            r = gt2_stream(rom, o)
            if r and r[1] <= o - 2 + rl and _gt2_padded(rom, r[1], o - 2 + rl):
                res.append([o, sz, rl - 2, 'gt2', None])
        p = rom.find(b'\x04', p + 1)
    return res

def _gt2_bucket(v):
    return v if v < 2 else v.bit_length()

def _gt2_huff(freq, maxlen=15):
    syms = [s for s in range(len(freq)) if freq[s]]
    f = list(freq)
    while True:
        lens = [0] * len(freq)
        h = [(f[s] or 1, i, [s]) for i, s in enumerate(syms)]
        _heapq.heapify(h)
        k = len(h)
        while len(h) > 1:
            a = _heapq.heappop(h)
            b = _heapq.heappop(h)
            for s in a[2] + b[2]:
                lens[s] += 1
            _heapq.heappush(h, (a[0] + b[0], k, a[2] + b[2]))
            k += 1
        if max(lens) <= maxlen:
            return lens
        f = [(x + 1) // 2 if x else 0 for x in f]

def _gt2_cost(v, lens):
    if lens is None:
        return 2 * ((v + 1).bit_length() - 1) + 1
    s = _gt2_bucket(v)
    return lens[s] + max(s - 1, 0)

def _gt2_matches(d, maxc=64):
    n = len(d)
    h3 = {}
    h2 = {}
    res = [None] * n
    for i in range(n):
        m = []
        if i + 1 < n:
            k2 = d[i:i + 2]
            l2 = h2.get(k2)
            if l2:
                m.append((2, i - l2[-1]))
            best = 2
            if i + 2 < n:
                k3 = d[i:i + 3]
                lst = h3.get(k3)
                if lst:
                    for c, j in enumerate(reversed(lst[-maxc:])):
                        L = 3
                        while i + L < n and d[j + L] == d[i + L]:
                            L += 1
                        if L > best:
                            best = L
                            m.append((L, i - j))
                        elif c < 4:
                            m.append((L, i - j))
                h3.setdefault(k3, []).append(i)
            h2.setdefault(k2, []).append(i)
        res[i] = m
    return res

def _gt2_parse(d, M, lens):
    """Оптимальне розбиття за поточними цінами кодів (межі — після збігу)."""
    l1, l2, l3 = lens
    n = len(d)
    INF = 1 << 60
    B = [INF] * (n + 1)
    B[0] = 0
    back = [None] * (n + 1)
    end_cost, end_back = INF, None
    if l1 is None:
        slack = 0
    else:
        cs = [l1[b] + max(b - 1, 0) for b in range(min(17, n.bit_length() + 1))]
        slack = max(cs) - min(cs)
    for j in range(n + 1):
        if B[j] >= INF:
            continue
        for k in range(j, n + 1):
            run = k - j
            if run and B[k] < INF and B[k] - 8 * k + slack <= B[j] - 8 * j:
                break
            c = B[j] + _gt2_cost(run, l1) + 8 * run
            if k == n:
                if c < end_cost:
                    end_cost, end_back = c, (j, run, None, None)
                break
            for L, dist in M[k]:
                cc = c + _gt2_cost(dist - 1, l3)
                Ls = {L, 2}
                v = 2
                while v + 2 < L:
                    Ls.add(v + 2)
                    Ls.add(v + 1)
                    v <<= 1
                for LL in Ls:
                    if LL > L:
                        continue
                    t = k + LL
                    c2 = cc + _gt2_cost(LL - 2, l2)
                    if t == n:
                        if c2 < end_cost:
                            end_cost, end_back = c2, (j, run, LL, dist)
                    elif c2 < B[t]:
                        B[t] = c2
                        back[t] = (j, run, LL, dist)
    toks = [end_back[1:]]
    pos = end_back[0]
    while pos:
        j, run, LL, dist = back[pos]
        toks.append((run, LL, dist))
        pos = j
    toks.reverse()
    return toks

def _gt2_table(lens):
    n = max(3, max(i for i, l in enumerate(lens) if l) + 1)
    L = list(lens[:n]) + [0] * max(0, n - len(lens))
    out = bytearray([(L[0] << 4) | (n - 2)])
    for i in range(1, n, 2):
        out.append((L[i + 1] if i + 1 < n else 0) << 4 | L[i])
    return bytes(out)

def _gt2_choose(toks, force=None):
    V = [[], [], []]
    for run, LL, dist in toks:
        V[0].append(run)
        if LL:
            V[1].append(LL - 2)
            V[2].append(dist - 1)
    out = []
    for t in range(3):
        f = [0] * 17
        for v in V[t]:
            f[_gt2_bucket(v)] += 1
        for k in range(17):
            if sum(1 for x in f if x) >= 2:
                break
            if not f[k]:
                f[k] = 1
        L = _gt2_huff(f)
        ch = sum(_gt2_cost(v, L) for v in V[t]) + 8 * len(_gt2_table(L))
        cg = sum(_gt2_cost(v, None) for v in V[t]) + 8
        use = ch < cg if force is None else bool(force >> t & 1)
        out.append(L if use else None)
    return out

def _gt2_emit(d, toks, lens):
    hdr = bytearray([len(d) & 255, len(d) >> 8, 4])
    for L in lens:
        hdr += b'\0' if L is None else _gt2_table(L)
    codes = []
    for L in lens:
        if L is None:
            codes.append(None)
            continue
        c = {}
        code = 0
        for ln in range(1, 16):
            for s, l in enumerate(L):
                if l == ln:
                    c[s] = (code, ln)
                    code += 1
            code <<= 1
        codes.append(c)
    bits = []

    def put(v, k):
        for i in range(k - 1, -1, -1):
            bits.append(v >> i & 1)

    def pv(v, c):
        if c is None:
            k = (v + 1).bit_length() - 1
            put((1 << k) - 1, k)
            put(0, 1)
            if k:
                put(v + 1 - (1 << k), k)
            return
        s = _gt2_bucket(v)
        put(*c[s])
        if s >= 2:
            put(v - (1 << (s - 1)), s - 1)

    pos = 0
    for run, LL, dist in toks:
        pv(run, codes[0])
        for b in d[pos:pos + run]:
            put(b, 8)
        pos += run
        if LL:
            pv(LL - 2, codes[1])
            pv(dist - 1, codes[2])
            pos += LL
    bits += [0] * (-len(bits) % 8)
    body = bytes(int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))
    return bytes(hdr) + body

def gt2_compress(data):
    d = bytes(data)
    if not d or len(d) > 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байт.')
    M = _gt2_matches(d)
    fl = _gt2_huff([1] * 17)
    best = None
    for m in range(8):
        lens = [fl if m >> t & 1 else None for t in range(3)]
        for it in range(4):
            pl = [None if L is None else [l if l else 15 for l in L] for L in lens]
            toks = _gt2_parse(d, M, pl)
            lens = _gt2_choose(toks, m if it < 3 else None)
            out = _gt2_emit(d, toks, lens)
            if best is None or len(out) < len(best):
                best = out
    return best


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_tables(rom, platform):
    return gt2_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    return gt2_decompress(rom, e[0])


def pack(data, kind, meta):
    return gt2_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    r = gt2_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'gt2': BigBufFmt}
