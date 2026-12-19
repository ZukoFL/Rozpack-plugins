"""Плагін Rozpack. AlphaDream: Mario & Luigi: Superstar Saga (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Mario & Luigi: Superstar Saga (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'adlz': 'AlphaDream: LZ із серіями та парами (0, x)'}

# =====================================================================
#  Потік: заголовок — розмір−1 (молодші 6 біт у першому байті, старші 2 біти = кількість ще байтів
#  розміру); далі команди c:
#    c < 0x80: повтор 2 + (c>>2) байтів з відстані 0x400 − ((c&3)<<8 | наступний байт); 7F FF — кінець;
#    0x80–0x9F: (c&31)+1 літералів; 0xA0–0xBF: (c&31)+1 пар «0, літерал»;
#    0xC0–0xDF: байт, повторений (c&31)+2 разів; 0xE0–0xFE: (c&31)+1 нулів; FF n: n+32 нулі.
#  Розпаковувач — ARM-код в IWRAM (копія з ROM 0x580). Блоки лежать в архівах: [зсуви файлів від
#  початку архіву 32 × k][файли] — такі лише замінюються на місці; на кілька блоків є прямі
#  вказівники — ті можна й переносити.
# =====================================================================
_AD_CODES = (b'A88E', b'A88P', b'A88J')

def ad_dec(r, o, maxout=0x40000):
    """AlphaDream: (дані, довжина стисненого) або None."""
    p = o
    b = r[p]; p += 1
    p += b >> 6
    out = bytearray()
    try:
        while True:
            c = r[p]; p += 1
            if not c & 0x80:
                n = r[p]; p += 1
                if c == 0x7F and n == 0xFF:
                    return bytes(out), p - o
                d = 0x400 - (((c & 3) << 8) | n)
                L = 2 + (c >> 2)
                if d > len(out): return None
                for _ in range(L): out.append(out[-d])
            else:
                k = c & 0x60; m = (c & 0x1F) + 1
                if k == 0:
                    out += r[p:p + m]; p += m
                elif k == 0x20:
                    for _ in range(m): out.append(0); out.append(r[p]); p += 1
                elif k == 0x40:
                    out += bytes((r[p],)) * (m + 1); p += 1
                else:
                    if c == 0xFF:
                        m = r[p] + 0x20; p += 1
                    out += bytes(m)
            if len(out) > maxout: return None
    except IndexError:
        return None


def _cands(d, depth=64):
    n = len(d); head = {}; prev = [-1] * n; M = [None] * n
    for i in range(n - 1):
        k = d[i:i + 2]; j = head.get(k, -1); bl = 1; c = 0; lst = None
        lim = min(33, n - i)
        while j >= 0 and i - j <= 1024 and c < depth:
            if bl < lim and d[j + bl] == d[i + bl]:
                l = 2
                while l < lim and d[j + l] == d[i + l]: l += 1
                if l > bl:
                    bl = l
                    if lst is None: lst = []
                    lst.append((l, i - j))
                    if l == lim: break
            j = prev[j]; c += 1
        M[i] = lst
        prev[i] = head.get(k, -1); head[k] = i
    return M

def ad_enc(data):
    d = bytes(data); n = len(d)
    if n == 0: raise ValueError('Порожні дані.')
    M = _cands(d)
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]: run[i] = run[i + 1] + 1
    zil = [0] * (n + 2)     # кількість пар (0, x) поспіль від i
    for i in range(n - 2, -1, -1):
        if d[i] == 0: zil[i] = zil[i + 2] + 1
    INF = 1 << 60
    cost = [INF] * (n + 1); cost[n] = 0; ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = INF; b = None
        for m in range(1, min(32, n - i) + 1):
            v = 1 + m + cost[i + m]
            if v < best: best, b = v, ('L', m)
        zp = min(zil[i], 32, (n - i) // 2)
        for m in range(1, zp + 1):
            v = 1 + m + cost[i + 2 * m]
            if v < best: best, b = v, ('I', m)
        R = run[i]
        if d[i] == 0:
            for m in range(1, min(R, 31) + 1):
                v = 1 + cost[i + m]
                if v < best: best, b = v, ('Z', m)
            for m in (list(range(32, min(R, 287) + 1)) if R >= 32 else []):
                v = 2 + cost[i + m]
                if v < best: best, b = v, ('Z', m)
        if R >= 2:
            for m in range(2, min(R, 33) + 1):
                v = 2 + cost[i + m]
                if v < best: best, b = v, ('R', m)
        if M[i]:
            lo = 2
            for L, dd in M[i]:
                for l in range(lo, L + 1):
                    if l == 33 and dd == 1: continue
                    v = 2 + cost[i + l]
                    if v < best: best, b = v, ('M', l, dd)
                lo = L + 1
        cost[i] = best; ch[i] = b
    v = n - 1; k = 0
    while v >> (6 + 8 * k): k += 1
    out = bytearray((k << 6 | (v & 0x3F),))
    for j in range(k): out.append(v >> (6 + 8 * j) & 0xFF)
    i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'L':
            m = c[1]; out.append(0x80 | (m - 1)); out += d[i:i + m]; i += m
        elif c[0] == 'I':
            m = c[1]; out.append(0xA0 | (m - 1))
            for j in range(m): out.append(d[i + 2 * j + 1])
            i += 2 * m
        elif c[0] == 'Z':
            m = c[1]
            if m <= 31: out.append(0xE0 | (m - 1))
            else: out.append(0xFF); out.append(m - 0x20)
            i += m
        elif c[0] == 'R':
            m = c[1]; out.append(0xC0 | (m - 2)); out.append(d[i]); i += m
        else:
            l, dd = c[1], c[2]
            x = 0x400 - dd
            out.append(((l - 2) << 2) | (x >> 8)); out.append(x & 0xFF); i += l
    out += b'\x7f\xff'
    return bytes(out)


def _adsize(r, s):
    b = r[s]
    v = b & 0x3F
    for i in range(b >> 6):
        v |= r[s + 1 + i] << (6 + 8 * i)
    return v + 1


def _ok(r, s):
    if s + 3 > len(r):
        return None
    x = ad_dec(r, s, 0x20000)
    return x if x and len(x[0]) == _adsize(r, s) else None


def ad_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    P = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n})
    found = {}
    for B in P:
        if B & 3 or B + 8 > n:
            continue
        w0 = struct.unpack_from('<I', r, B)[0]
        if w0 < 8 or w0 % 4 or w0 > 0x4000 or B + w0 > n:
            continue
        k = w0 // 4
        offs = struct.unpack_from('<%dI' % k, r, B)
        if any(offs[i] > offs[i + 1] for i in range(k - 1)) or offs[-1] > 0x400000:
            continue
        st = []
        for i, o in enumerate(offs):
            x = _ok(r, B + o)
            if x:
                nxt = B + offs[i + 1] if i + 1 < k and offs[i + 1] > o else None
                st.append((B + o, x, nxt))
        if len(st) >= max(1, k // 2):
            for s, x, nxt in st:
                room = x[1]
                if nxt is not None and nxt - s >= room and nxt - s - room < 4:
                    room = nxt - s
                found.setdefault(s, [s, len(x[0]), room, 'adlz', {'rel': False, 'n': len(x[0])}])
    for s in P:
        if s in found:
            continue
        x = _ok(r, s)
        if x and x[1] > 8:
            found[s] = [s, len(x[0]), x[1], 'adlz', {'rel': True, 'n': len(x[0])}]
    return [found[s] for s in sorted(found)]


class ADFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return not (dlg.entry[4] or {}).get('rel')

    def in_place_why(self, dlg):
        return 'файл лежить в архіві, а його зсув записаний у таблиці архіву'


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _AD_CODES


def scan_tables(rom, platform):
    return ad_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = ad_dec(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    return ad_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ad_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'adlz': ADFmt}
