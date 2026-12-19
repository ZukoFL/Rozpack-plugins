"""Плагін Rozpack. LZSS графіки Croc 2 (Game Boy Color).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Croc 2 (GBC)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'c2lz': 'Croc 2 LZSS (тайли, карти)'}

# =====================================================================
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
        out.append([o, sz, cl, 'c2lz', {}])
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
    return platform == 'gb' and bytes(rom).find(_C2_SIG) >= 0


def scan_tables(rom, platform):
    return c2_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = rom
    sz = r[e[0] + 1] | r[e[0] + 2] << 8
    x = c2_lz(r, e[0] + 3, sz)
    return (x[0], x[1] - e[0]) if x else None


def pack(data, kind, meta):
    data = bytes(data)
    if not 1 <= len(data) <= 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65535 байтів.')
    return bytes((1, len(data) & 0xFF, len(data) >> 8)) + c2_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'c2lz': C2Fmt}
