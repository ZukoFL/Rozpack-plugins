"""Плагін Rozpack. Reflections: Driv3r (GBA) — стиснення «VC».

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Driv3r (GBA): стиснення VC'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'vcmp': 'Driv3r VC: LZ з гамма-кодами'}

# =====================================================================
#  Блок: [«VC»][розмір 32, від молодшого байта][режим][байт-ескейп, якщо режим 1–8] + бітовий потік
#  (від старшого біта). Режим 9: біт 0 — літерал (8 біт), біт 1 — команда. Режим n = 1…8: перші n біт
#  байта; якщо вони дорівнюють ескейпу — команда, інакше ще 8−n біт літерала. Команда: гамма-код
#  (одиниці + 0, потім стільки ж біт) довжини−1; довжина 2 — далі біт 0: відстань−2 (8 біт),
#  біт 1: серія одного байта (гамма-довжина−1 + байт) або, у режимах 1–8, (біт 0) зміна ескейпу
#  з літералом; довжина ≥ 3 — гамма старшої частини відстані−2 (+1) і молодший байт.
#  Блоки — карти міст (64 КБ), екрани (240×160, 8 біт), спрайти; на них указують 32-бітні вказівники,
#  тож блок можна переносити.
# =====================================================================
_VC_SIG = bytes.fromhex('012000212d4011d1524620ca9246')

def vc_dec(r, o, maxout=0x40000):
    """(дані, довжина стисненого) або None."""
    if r[o:o+2] != b'VC': return None
    n = int.from_bytes(r[o+2:o+6], 'little')
    mode = r[o+6]
    if n == 0 or n > maxout: return None
    p = o + 7; esc = None
    if mode not in (0, 9):
        if mode > 8: return None
        esc = r[p]; p += 1
    st = [p * 8]
    end = len(r) * 8
    def gb(k):
        v = 0
        for _ in range(k):
            b = st[0]
            if b >= end: raise IndexError
            v = (v << 1) | (r[b >> 3] >> (7 - (b & 7)) & 1)
            st[0] = b + 1
        return v
    def gam():
        k = 0
        while gb(1): k += 1
        return (1 << k) | gb(k)
    out = bytearray()
    try:
        if mode == 0:
            while len(out) < n: out.append(gb(8))
        else:
            while len(out) < n:
                if mode == 9:
                    if not gb(1):
                        out.append(gb(8)); continue
                else:
                    v = gb(mode)
                    if v != esc:
                        out.append(((v << (8 - mode)) | gb(8 - mode)) & 0xFF); continue
                L = gam() + 1
                if L == 2:
                    if not gb(1):
                        d = gb(8) + 2
                    else:
                        if mode != 9 and not gb(1):
                            new = gb(mode)
                            out.append(((esc << (8 - mode)) | gb(8 - mode)) & 0xFF)
                            esc = new; continue
                        L = gam() + 1
                        b = gb(8)
                        out += bytes((b,)) * L
                        continue
                else:
                    d = (((gam() - 1) << 8) | gb(8)) + 2
                if d > len(out): return None
                for _ in range(L): out.append(out[-d])
    except IndexError:
        return None
    if len(out) < n: return None
    return bytes(out[:n]), (st[0] + 7) // 8 - o


def _gbits(g):
    return 2 * (g.bit_length() - 1) + 1

class _BW:
    def __init__(s): s.out = bytearray(); s.acc = 0; s.n = 0
    def put(s, v, k):
        for i in range(k - 1, -1, -1):
            s.acc = (s.acc << 1) | ((v >> i) & 1); s.n += 1
            if s.n == 8: s.out.append(s.acc); s.acc = 0; s.n = 0
    def gam(s, g):
        k = g.bit_length() - 1
        s.put((1 << k) - 1, k) if k else None
        s.put(0, 1)
        if k: s.put(g & ((1 << k) - 1), k)
    def done(s):
        if s.n: s.out.append(s.acc << (8 - s.n)); s.acc = 0; s.n = 0
        return bytes(s.out)

def _matches(d, maxd=0x4000, depth=48):
    n = len(d); head = {}; prev = [-1] * n; M = [None] * n
    for i in range(n - 1):
        k = d[i:i+3] if i + 3 <= n else d[i:i+2]
        j = head.get(k, -1); bl = 1; c = 0; lst = None
        while j >= 0 and i - j <= maxd and c < depth:
            if i - j >= 2 and i + bl < n and d[j + bl] == d[i + bl]:
                l = 0
                while i + l < n and d[j + l] == d[i + l] and l < 0xFFFF: l += 1
                if l > bl:
                    bl = l
                    if lst is None: lst = []
                    lst.append((l, i - j))
            j = prev[j]; c += 1
        M[i] = lst
        prev[i] = head.get(k, -1); head[k] = i
    # пари довжиною 2 (ближня відстань ≤ 257) — окремо
    last = {}
    M2 = [0] * n
    for i in range(n - 1):
        k = d[i:i+2]
        j = last.get(k)
        if j is not None and 2 <= i - j <= 257: M2[i] = i - j
        # найближча з відстанню ≥ 2
        last[k] = i
    return M, M2

def _runs(d):
    n = len(d); R = [1] * n
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]: R[i] = min(R[i + 1] + 1, 0xFFFF)
    return R

def vc_encode(data, mode, esc, M, M2, R):
    d = bytes(data); n = len(d)
    P = 1 if mode == 9 else mode
    def litc(b):
        if mode == 9: return 9
        return n_lit_esc if (b >> (8 - mode)) == esc else 8
    n_lit_esc = P + 1 + 1 + 1 + mode + (8 - mode) if mode != 9 else 0
    runx = 0 if mode == 9 else 1
    INF = 1 << 60
    cost = [0] * (n + 1); ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = litc(d[i]) + cost[i + 1]; b = None
        if M2[i]:
            v = P + 10 + cost[i + 2]
            if v < best: best = v; b = ('m', 2, M2[i])
        if R[i] >= 2:
            L = R[i]
            for l in (range(2, L + 1) if L <= 40 else list(range(2, 34)) + [L]):
                v = P + 2 + runx + _gbits(l - 1) + 8 + cost[i + l]
                if v < best: best = v; b = ('r', l)
        lst = M[i]
        if lst:
            lo = 3
            for L, dd in lst:
                if L < 3: continue
                dc = P + _gbits(((dd - 2) >> 8) + 1) + 8
                for l in (range(lo, L + 1) if L - lo < 40 else list(range(lo, lo + 32)) + [L]):
                    v = dc + _gbits(l - 1) + cost[i + l]
                    if v < best: best = v; b = ('m', l, dd)
                lo = max(lo, L + 1)
        cost[i] = best; ch[i] = b
    bw = _BW(); i = 0
    def pre():
        if mode == 9: bw.put(1, 1)
        else: bw.put(esc, mode)
    while i < n:
        c = ch[i]
        if c is None:
            b = d[i]
            if mode == 9: bw.put(0, 1); bw.put(b, 8)
            elif (b >> (8 - mode)) != esc: bw.put(b, 8)
            else:
                pre(); bw.gam(1); bw.put(1, 1); bw.put(0, 1); bw.put(esc, mode); bw.put(b & ((1 << (8 - mode)) - 1), 8 - mode)
            i += 1
        elif c[0] == 'r':
            pre(); bw.gam(1); bw.put(1, 1)
            if mode != 9: bw.put(1, 1)
            bw.gam(c[1] - 1); bw.put(d[i], 8); i += c[1]
        else:
            l, dd = c[1], c[2]
            pre(); bw.gam(l - 1)
            if l == 2: bw.put(0, 1); bw.put(dd - 2, 8)
            else:
                bw.gam(((dd - 2) >> 8) + 1); bw.put((dd - 2) & 0xFF, 8)
            i += l
    hdr = b'VC' + n.to_bytes(4, 'little') + bytes((mode,)) + (bytes((esc,)) if mode != 9 else b'')
    return hdr + bw.done()

def vc_compress(data):
    d = bytes(data)
    if not d: raise ValueError('Порожні дані.')
    M, M2 = _matches(d); R = _runs(d)
    best = None
    for mode in (9, 1, 2, 3, 4):
        if mode == 9: escs = [None]
        else:
            cnt = [0] * (1 << mode)
            for b in d: cnt[b >> (8 - mode)] += 1
            escs = [min(range(1 << mode), key=lambda k: cnt[k])]
        for esc in escs:
            z = vc_encode(d, mode, esc, M, M2, R)
            if best is None or len(z) < len(best): best = z
    return best


def vc_scan(rom):
    r = bytes(rom)
    if r.find(_VC_SIG) < 0:
        return []
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    offs = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n})
    found = []
    for o in offs:
        if r[o:o + 2] != b'VC' or r[o + 6] > 9:
            continue
        x = vc_dec(r, o)
        if not x or x[1] < 9:
            continue
        found.append([o, len(x[0]), x[1], 'vcmp', None])
    # місце до наступного блоку, якщо між ними лише заповнення 00/FF
    for k in range(len(found) - 1):
        e = found[k]
        end = e[0] + e[2]
        nxt = found[k + 1][0]
        g = end
        while g < nxt and g - end < 0x400 and r[g] in (0, 0xFF) and r[g] == r[end]:
            g += 1
        if g == nxt:
            e[2] = g - e[0]
    return found


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_VC_SIG) >= 0


def scan_tables(rom, platform):
    return vc_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = vc_dec(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    return vc_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    x = vc_dec(rom, off)
    return (len(x[0]), x[1]) if x else None
