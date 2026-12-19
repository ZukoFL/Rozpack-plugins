"""Плагін Rozpack. Capcom: Street Fighter Alpha 3 (GBA) — стиснення LZNP.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Capcom: Street Fighter Alpha 3 (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'lznp': 'Capcom LZNP: LZ з короткими парами'}

# =====================================================================
#  Блок: [«LZNP»][розмір даних 32, від старшого байта] + потік. Прапорці — байт, біти від молодшого;
#  0 — літерал, 1 — команда c:
#    c < 0x50: повтор (c>>4)+3 байтів з відстані ((c&15)<<8 | наступний байт); відстань 0 — кінець;
#    0x50…0x5F: те саме, але довжина 8 + ще один байт (до 263);
#    c ≥ 0x60: два байти з відстані 0x100 − c (1…160).
#  Розпаковувач гри — ARM-код в IWRAM (копія з ROM 0x5A8). Спрайти бійців, фони, інтерфейс.
#  На блоки вказують звичайні вказівники (на кілька блоків вказівників немає — ті лише на місці).
# =====================================================================

_LZ_SIG = bytes.fromhex('0120d0e4a22096e10400002a0130d0e4')   # розпаковувач (ARM)

def lznp_dec(r, o, maxout=0x40000):
    """(дані, довжина стисненого, розмір із заголовка) або None."""
    if bytes(r[o:o + 4]) != b'LZNP':
        return None
    n = int.from_bytes(r[o+4:o+8], 'big')
    if not 0 < n <= maxout: return None
    p = o + 8; out = bytearray()
    try:
        while True:
            f = r[p]; p += 1
            for b in range(8):
                if not (f >> b) & 1:
                    out.append(r[p]); p += 1
                else:
                    c = r[p]; p += 1
                    if c < 0x60:
                        d = ((c & 15) << 8) | r[p]; p += 1
                        if d == 0:
                            return bytes(out), p - o, n
                        L = 3 + (c >> 4)
                        if c >= 0x50:
                            L = 3 + ((c + (r[p] << 4)) >> 4); p += 1
                        if d > len(out): return None
                        for _ in range(L): out.append(out[-d])
                    else:
                        d = 0x100 - c
                        if d > len(out): return None
                        out.append(out[-d]); out.append(out[-d])
                if len(out) > maxout: return None
    except IndexError:
        return None


def _cands(d, depth=128):
    n = len(d); head = {}; prev = [-1] * n; M = [None] * n
    for i in range(n):
        if i + 3 <= n:
            k = d[i:i + 3]; j = head.get(k, -1); bl = 2; c = 0; lst = None
            lim = min(263, n - i)
            while j >= 0 and i - j <= 0xFFF and c < depth:
                if bl < lim and d[j + bl] == d[i + bl]:
                    l = 3
                    while l < lim and d[j + l] == d[i + l]: l += 1
                    if l > bl:
                        bl = l
                        if lst is None: lst = []
                        lst.append((l, i - j))
                        if l == lim: break
                j = prev[j]; c += 1
            M[i] = lst
            prev[i] = head.get(k, -1); head[k] = i
    P2 = [0] * n
    last = {}
    for i in range(n - 1):
        k = d[i:i + 2]
        # найближча попередня пара з відстанню ≤ 160 (може перекриватися)
        j = last.get(k)
        if j is not None and i - j <= 160: P2[i] = i - j
        elif i >= 1 and d[i] == d[i - 1] and d[i + 1] == d[i]: P2[i] = 1
        last[k] = i
    return M, P2

def lznp_enc(data):
    d = bytes(data); n = len(d)
    M, P2 = _cands(d)
    cost = [0] * (n + 1); ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]; b = None
        if P2[i] and i + 2 <= n:
            v = 9 + cost[i + 2]
            if v < best: best, b = v, ('p', P2[i])
        if M[i]:
            lo = 3
            for L, dd in M[i]:
                rng = range(lo, L + 1) if L - lo < 48 else list(range(lo, lo + 40)) + [L]
                for l in rng:
                    v = (17 if l <= 7 else 25) + cost[i + l]
                    if v < best: best, b = v, ('m', l, dd)
                lo = L + 1
        cost[i] = best; ch[i] = b
    out = bytearray(b'LZNP' + n.to_bytes(4, 'big'))
    toks = []
    i = 0
    while i < n:
        c = ch[i]
        if c is None: toks.append((0, bytes((d[i],)))); i += 1
        elif c[0] == 'p': toks.append((1, bytes((0x100 - c[1],)))); i += 2
        else:
            l, dd = c[1], c[2]
            if l <= 7: toks.append((1, bytes(((l - 3) << 4 | dd >> 8, dd & 0xFF))))
            else: toks.append((1, bytes((0x50 | dd >> 8, dd & 0xFF, l - 8))))
            i += l
    toks.append((1, b'\x00\x00'))
    for k in range(0, len(toks), 8):
        grp = toks[k:k + 8]
        f = 0
        for j, (bit, _) in enumerate(grp):
            f |= bit << j
        out.append(f)
        for _, bs in grp: out += bs
    return bytes(out)


def lz_scan(rom):
    r = bytes(rom)
    n = len(r)
    out = []
    p = r.find(b'LZNP')
    while p >= 0:
        if not p & 3:
            x = lznp_dec(r, p)
            if x and len(x[0]) == x[2]:
                cl = x[1]
                e = (cl + 3) & ~3
                if p + e <= n and not any(r[p + cl:p + e]):
                    cl = e
                out.append([p, len(x[0]), cl, 'lznp', None])
        p = r.find(b'LZNP', p + 1)
    return out


class LZNPFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return not dlg.app.block_pointers(dlg.entry[0])

    def in_place_why(self, dlg):
        return 'на цей блок немає прямого вказівника'


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(b'LZNP') >= 0 and bytes(rom).find(_LZ_SIG) >= 0


def scan_tables(rom, platform):
    return lz_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = lznp_dec(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    return lznp_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    x = lznp_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'lznp': LZNPFmt}
