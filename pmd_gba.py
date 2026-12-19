"""Плагін Rozpack. Chunsoft: Pokémon Mystery Dungeon: Red Rescue Team (GBA) — стиснення AT4PX.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Pokémon Mystery Dungeon: Red Rescue Team (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'at4px': 'Chunsoft AT4PX: LZ + двобайтові шаблони напівбайтів'}

# =====================================================================
#  Блок: [«AT4PX»][довжина блоку 16][9 керівних напівбайтів][розмір даних 16] + потік.
#  Байт прапорців (від старшого біта): 1 — літерал; 0 — команда-байт c:
#    старший напівбайт h дорівнює i-му керівному → два байти за шаблоном i з молодшого напівбайта L
#      (i=0: LLLL; 1: L,L+1,L+1,L+1; 2: L,L−1,L,L; 3: L,L,L−1,L; 4: L,L,L,L−1; 5: L,L−1,L−1,L−1;
#       6: L,L+1,L,L; 7: L,L,L+1,L; 8: L,L,L,L+1 — напівбайти по порядку старший/молодший);
#    інакше — повтор довжиною h+3 з відстані 0x1000 − (молодший напівбайт c × 256 + наступний байт).
#  Розпаковувач гри (0x0800AAB4) зупиняється за довжиною блоку. На блоки є звичайні вказівники,
#  тож блок можна переносити. ROM уже має 32 МБ, тому «вільне місце» й «у кінець» — це прогалини
#  з FF усередині ROM.
# =====================================================================
_PAT = ((0, 0, 0, 0), (0, 1, 1, 1), (0, -1, 0, 0), (0, 0, -1, 0), (0, 0, 0, -1),
        (0, -1, -1, -1), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))


def px_dec(r, o):
    """(дані, довжина блоку) або None."""
    if bytes(r[o:o + 5]) != b'AT4PX' or o + 18 > len(r):
        return None
    clen = r[o + 5] | r[o + 6] << 8
    flags = list(r[o + 7:o + 16])
    dlen = r[o + 16] | r[o + 17] << 8
    if clen < 18 or o + clen > len(r):
        return None
    p = o + 18
    end = o + clen
    out = bytearray()
    while p < end:
        f = r[p]
        p += 1
        for b in range(8):
            if p >= end:
                break
            if f & (0x80 >> b):
                out.append(r[p])
                p += 1
                continue
            c = r[p]
            p += 1
            h, L = c >> 4, c & 15
            i = None
            for k in range(9):              # як у грі: за збігу кількох перемагає останній
                if flags[k] == h:
                    i = k
            if i is not None:
                ns = [(L + x) & 15 for x in _PAT[i]]
                out.append(ns[0] << 4 | ns[1])
                out.append(ns[2] << 4 | ns[3])
            else:
                if p >= end:
                    return None
                d = 0x1000 - ((L << 8) | r[p])
                p += 1
                if d > len(out):
                    return None
                for _ in range(h + 3):
                    out.append(out[-d])
        if len(out) > 0x10000:
            return None
    if len(out) != dlen:
        return None
    return bytes(out), clen


def _pattern(b1, b2):
    ns = (b1 >> 4, b1 & 15, b2 >> 4, b2 & 15)
    L = ns[0]
    for i, pt in enumerate(_PAT):
        if all(((L + pt[k]) & 15) == ns[k] for k in range(4)):
            return i, L
    return None


def _matches(d, depth=256):
    n = len(d)
    head = {}
    prev = [-1] * n
    M = [None] * n
    for i in range(n):
        if i + 3 <= n:
            k = d[i:i + 3]
            j = head.get(k, -1)
            bl, c, lst = 2, 0, None
            lim = min(18, n - i)
            while j >= 0 and i - j <= 0x1000 and c < depth:
                if bl < lim and d[j + bl] == d[i + bl]:
                    l = 3
                    while l < lim and d[j + l] == d[i + l]:
                        l += 1
                    if l > bl:
                        bl = l
                        if lst is None:
                            lst = []
                        lst.append((l, i - j))
                        if l == lim:
                            break
                j = prev[j]
                c += 1
            M[i] = lst
            prev[i] = head.get(k, -1)
            head[k] = i
    return M


def _encode(d, M, flags):
    n = len(d)
    fl = set(flags)
    allowed = [h for h in range(16) if h not in fl]
    pat = [None] * n
    for i in range(n - 1):
        pat[i] = _pattern(d[i], d[i + 1])
    cost = [0] * (n + 1)
    ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]
        b = None
        if pat[i] is not None:
            v = 9 + cost[i + 2]
            if v < best:
                best, b = v, ('p',)
        if M[i]:
            lo = 3
            for L, dd in M[i]:
                for h in allowed:
                    l = h + 3
                    if lo <= l <= L:
                        v = 17 + cost[i + l]
                        if v < best:
                            best, b = v, ('m', l, dd)
                lo = L + 1
        cost[i] = best
        ch[i] = b
    body = bytearray()
    i = 0
    while i < n:
        fp = len(body)
        body.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            c = ch[i]
            if c is None:
                f |= 0x80 >> k
                body.append(d[i])
                i += 1
            elif c[0] == 'p':
                pi, L = pat[i]
                body.append(flags[pi] << 4 | L)
                i += 2
            else:
                l, dd = c[1], c[2]
                v = 0x1000 - dd
                body.append((l - 3) << 4 | v >> 8)
                body.append(v & 0xFF)
                i += l
        body[fp] = f
    clen = 18 + len(body)
    if clen > 0xFFFF:
        raise ValueError('Стиснений блок задовгий (понад 64 КБ).')
    return b'AT4PX' + struct.pack('<H', clen) + bytes(flags) + struct.pack('<H', n) + bytes(body)


def px_compress(data, hint=None):
    d = bytes(data)
    if len(d) > 0xFFFF:
        raise ValueError('Дані задовгі (понад 64 КБ).')
    M = _matches(d)
    # гістограма корисних довжин збігів (довжина − 3): залишаємо 7 найкорисніших
    hist = [0] * 16
    for lst in M:
        if lst:
            hist[min(lst[-1][0], 18) - 3] += lst[-1][0]
    order = sorted(range(16), key=lambda h: -hist[h])
    cands = []
    for keep in (order[:7], [0, 1, 2, 3, 4, 5, 15], [0, 1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 6, 15]):
        flags = [h for h in range(16) if h not in keep][:9]
        if flags not in cands:
            cands.append(flags)
    if hint and len(hint) == 9 and len(set(hint)) == 9 and list(hint) not in cands:
        cands.insert(0, list(hint))
    best = None
    bf = None
    for flags in cands:
        z = _encode(d, M, flags)
        if best is None or len(z) < len(best):
            best, bf = z, flags
    # місцевий пошук: міняємо один керівний напівбайт на одну з довжин
    for _round in range(2):
        improved = False
        keep = [h for h in range(16) if h not in bf]
        for hin in list(bf):
            for hout in keep:
                fl = [hout if x == hin else x for x in bf]
                z = _encode(d, M, fl)
                if len(z) < len(best):
                    best, bf, improved = z, fl, True
                    break
            if improved:
                break
        if not improved:
            break
    return best


def px_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    offs = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n})
    out = []
    for o in offs:
        if r[o] != 0x41 or r[o:o + 5] != b'AT4PX':
            continue
        x = px_dec(r, o)
        if x:
            out.append([o, len(x[0]), x[1], 'at4px', {'n': len(x[0]), 'flags': list(r[o + 7:o + 16])}])
    return out


class PXFmt(Fmt):
    def free_target(self, dlg):
        """ROM гри вже 32 МБ (більше GBA не вміє), тож «вільне місце» — це прогалини з байтів FF
        усередині ROM (у цій версії ~0x272B3C, понад 560 КБ). Шукаємо першу, що вміщує блок."""
        need = len(dlg.blob()) + 0x20
        rom = dlg.app.rom
        i = bytes(rom).find(b'\xff' * (need + 0x10), 0x100000)
        if i < 0:
            return None
        return (i + 0x10 + 3) & ~3

    def end_target(self, dlg):
        n = len(dlg.app.rom)
        if n >= 0x2000000:
            t = self.free_target(dlg)
            if t is not None:
                return t
        return None


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(b'AT4PX') >= 0


def scan_tables(rom, platform):
    return px_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return px_dec(rom, e[0])


def pack(data, kind, meta):
    return px_compress(data, (meta or {}).get('flags'))


def probe_block(rom, off, kind, max_size, strict):
    x = px_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'at4px': PXFmt}
