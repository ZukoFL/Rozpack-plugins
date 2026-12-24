# -*- coding: utf-8 -*-
"""Плагін Rozpack. Vicarious Visions (колишні spiderman_gba.py і crash_gba.py):
GBC — LZ/RLE з байтом-маркером (Spider-Man, SpongeBob: Legend of the Lost Spatula);
GBA — LZ77 із заголовком перед потоком (Spider-Man, Spider-Man: Mysterio's Menace); повноекранні
зображення з палітрою і LZ77 з довільним розміром (Crash Bandicoot: The Huge Adventure, 2: N-Tranced,
Purple: Ripto's Rampage); анімації FLC у LZ77 (Crash Nitro Kart, Ultimate Spider-Man).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Vicarious Visions (GBC: Spider-Man, SpongeBob; GBA: Spider-Man 1–MM, Crash 1–2, Purple, Nitro Kart, Ultimate Spider-Man)'
PLATFORMS = ('gb', 'gba')
ORDER = 84
FORMATS = {'vvlz': 'Vicarious LZ',
           'smhdr': 'Spider-Man: нестиснений заголовок (палітра або розміри карти) + LZ77',
           'crpl': 'Crash GBA: палітра 512 байт + LZ77 (повноекранні зображення)',
           'cnflc': 'Vicarious Visions: анімація FLC у LZ77 (заставки, меню, фони)'}

# ============================== GBC ==============================
# =====================================================================
#  Блок: $50, мітка, маска. Байт, у якого біти маски не дорівнюють мітці, — як є. Інакше це команда,
#  p = біти поза маскою: біт 0 і біт 1 — вид, p >> 2 = n.
#    p=0          — наступний байт b: вивести (b & ~маска) | мітка, нова мітка = b & маска;
#    p=2          — кінець;
#    біт0=0, n≥1  — копія n+1 байтів з відстані 256·(біт1+1) − [байт];
#    біт0=1, біт1=0 — n≥1: [значення] × (n+1); n=0: нулі × ([байт]+1);
#    біт0=1, біт1=1 — [x]: x<$80 — копія (x>>1)+1 байтів з відстані 256·(2n+(x&1)+1) − [байт]
#                     (x>>1 = 0 — як p=0/p=2); x≥$80 — [значення] × (A2+1+256·(n>>1)),
#                     A2 = (n&1)<<7 | x&$7F.
#  Розмір у блоці не записаний: кінець — команда. Розпаковувач у банку 0 (HL = блок, DE = куди).
#  Адреси блоків — у коді й записах сцен; вільного місця в банках майже немає, тож вставка — на місце.
# =====================================================================
def vv_decode(r, p, maxo=0x10000):
    try:
        if r[p] != 0x50:
            return None
        q = p + 1
        mark, mask = r[q], r[q + 1]
        nm = ~mask & 0xFF
        q += 2
        out = bytearray()

        def back(c, lowb, n):
            src = len(out) + lowb - 256 * (c + 1)
            if src < 0:
                raise IndexError
            for k in range(n):
                out.append(out[src + k])

        while True:
            a = r[q]
            q += 1
            if a & mask != mark:
                out.append(a)
            else:
                pp = a & nm
                b0, b1, hi = pp & 1, pp >> 1 & 1, pp >> 2
                if not b0:
                    if not hi:
                        if b1:
                            return bytes(out), q
                        b = r[q]
                        q += 1
                        out.append(b & nm | mark)
                        mark = b & mask
                    else:
                        back(b1, r[q], hi + 1)
                        q += 1
                elif not b1:
                    v = r[q]
                    q += 1
                    out += bytes((v,)) * (hi + 1) if hi else bytes(v + 1)
                else:
                    x = r[q]
                    q += 1
                    if not x & 0x80:
                        cb, L = x & 1, x >> 1
                        if not L:
                            if cb:
                                return bytes(out), q
                            b = r[q]
                            q += 1
                            out.append(b & nm | mark)
                            mark = b & mask
                        else:
                            back((hi << 1 | cb) & 0xFF, r[q], L + 1)
                            q += 1
                    else:
                        a2 = (hi & 1) << 7 | x & 0x7F
                        v = r[q]
                        q += 1
                        out += bytes((v,)) * (a2 + 1 + 256 * (hi >> 1))
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def _encode_mask(d, mask, best=None):
    """Найкоротший потік для маски (мітку перебираємо)."""
    n = len(d)
    nm = ~mask & 0xFF
    hmax = nm >> 2
    sh_max = hmax + 1                                   # коротка копія: 3..hmax+1, відстань ≤ 512
    lg_cmax = min(2 * hmax + 1, 255)
    lg_dmax = min(256 * (lg_cmax + 1), 0xFFFF)
    rl_max = 256 + 256 * (hmax >> 1)
    run = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        run[i] = run[i + 1] + 1 if i + 1 < n and d[i + 1] == d[i] else 1
    if best is None:
        best = _matches(d, lg_dmax)
    return _parse(d, mask, hmax, sh_max, rl_max, run, best)


def _matches(d, dmax):
    """Для кожної позиції: (найдовший збіг на відстані ≤ 512, відстань, найдовший до dmax, відстань)."""
    n = len(d)
    chains = {}
    best = [None] * n
    depth = 4096
    last2 = {}
    for i in range(n):
        d2 = 0
        if i + 2 <= n:
            k2 = d[i:i + 2]
            j2 = last2.get(k2)
            if j2 is not None and i - j2 <= dmax:
                d2 = i - j2
            last2[k2] = i
        if i + 3 > n:
            if d2:
                best[i] = (0, 0, 0, 0, d2)
            continue
        if True:
            key = d[i:i + 3]
            lst = chains.get(key)
            bl_s = bd_s = bl_l = bd_l = 0
            if lst:
                for j in reversed(lst[-depth:]):
                    dist = i - j
                    if dist > dmax:
                        break
                    L = 3
                    lim = min(64, n - i)
                    while L < lim and d[j + L] == d[i + L]:
                        L += 1
                    if dist <= 512 and L > bl_s:
                        bl_s, bd_s = L, dist
                    if L > bl_l:
                        bl_l, bd_l = L, dist
                    if bl_l >= 64:
                        break
            best[i] = (bl_s, bd_s, bl_l, bd_l, d2)
            chains.setdefault(key, []).append(i)
    return best


def _parse(d, mask, hmax, sh_max, rl_max, run, best):
    """Розбір із перемиканням мітки: байт, що збігається з міткою, іде через p=0 і заодно задає нову."""
    n = len(d)
    nm = ~mask & 0xFF
    marks = list(range(0, 256, nm + 1))
    INF = 1 << 30
    cost = {m: [INF] * (n + 1) for m in marks}
    how = {m: [None] * (n + 1) for m in marks}
    for m in marks:
        cost[m][n] = 0
    for i in range(n - 1, -1, -1):
        v = d[i]
        opts = []                       # (вартість без хвоста, довжина, дія) — однакові для всіх міток
        R = run[i]
        if v == 0:
            opts.append((2, min(R, 256), ('z',)))
        if R >= 2:
            for L in range(2, min(R, hmax + 1) + 1):
                opts.append((2, L, ('rs',)))
            if R > hmax + 1 and hmax >= 1:
                opts.append((3, min(R, rl_max), ('rl',)))
        bm = best[i]
        if bm:
            bl_s, bd_s, bl_l, bd_l, d2 = bm
            if d2:                      # копія 2 байтів (найближчий збіг)
                opts.append((2, 2, ('cs', d2)) if d2 <= 512 else (3, 2, ('cl', d2)))
            for L in range(3, min(bl_s, sh_max) + 1):
                opts.append((2, L, ('cs', bd_s)))
            for L in range(3, bl_l + 1):
                if L > sh_max or bd_l > 512 or L > bl_s:
                    opts.append((3, L, ('cl', bd_l)))
        esc_m = min(marks, key=lambda m: cost[m][i + 1])
        esc_c = cost[esc_m][i + 1] + 2
        for m in marks:
            cm = cost[m]
            if v & mask != m:
                c, h = cm[i + 1] + 1, ('lit',)
            else:
                c, h = esc_c, ('esc', esc_m)
            for oc, L, act in opts:
                t = cm[i + L] + oc
                if t < c:
                    c, h = t, act + (L,)
            cm[i] = c
            how[m][i] = h
    mark = min(marks, key=lambda m: cost[m][0])
    out = bytearray((0x50, mark, mask))
    i = 0
    while i < n:
        h = how[mark][i]
        k = h[0]
        if k == 'lit':
            out.append(d[i])
            i += 1
        elif k == 'esc':
            out += bytes((mark, d[i] & nm | h[1]))
            mark = h[1]
            i += 1
        elif k == 'z':
            out += bytes((mark | 1, h[1] - 1))
            i += h[1]
        elif k == 'rs':
            out += bytes((mark | (h[1] - 1) << 2 | 1, d[i]))
            i += h[1]
        elif k == 'rl':
            m = h[1] - 1
            kk, a2 = m >> 8, m & 0xFF
            a3 = kk << 1 | a2 >> 7
            out += bytes((mark | a3 << 2 | 3, 0x80 | a2 & 0x7F, d[i]))
            i += h[1]
        elif k == 'cs':
            dist, L = h[1], h[2]
            c = (dist - 1) // 256
            out += bytes((mark | (L - 1) << 2 | c << 1, 256 * (c + 1) - dist))
            i += L
        else:
            dist, L = h[1], h[2]
            c = (dist - 1) // 256
            out += bytes((mark | (c >> 1) << 2 | 3, (L - 1) << 1 | c & 1, 256 * (c + 1) - dist))
            i += L
    out.append(mark | 2)
    return bytes(out)


def vv_encode(data):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    best = None
    m = _matches(d, 0xFFFF)
    for mask in (0x80, 0xC0, 0xE0, 0x00):
        nm = ~mask & 0xFF
        dmax = min(256 * (min(2 * (nm >> 2) + 1, 255) + 1), 0xFFFF)
        bm = [x if x is None or x[3] <= dmax and x[4] <= dmax else
              (x[0], x[1], x[0] if x[3] > dmax else x[2], x[1] if x[3] > dmax else x[3], x[4] if x[4] <= dmax else 0)
              for x in m]
        e = _encode_mask(d, mask, bm)
        if best is None or len(e) < len(best):
            best = e
    return best


# ---------------------------------------------------------------------
#  Пошук: перебір ROM (блок починається з $50, маска — старші біти, мітка лише в бітах маски).
#  Беремо блоки, що йдуть ланцюжком (один закінчується там, де починається інший), і ті, на які
#  вказує код (LD HL,блок перед CALL розпаковувача).
# ---------------------------------------------------------------------
_DEC_SIG = bytes.fromhex('7be0a07ae0a1232ae09d2ae09e2fe09f')
_TOP = (0x00, 0x80, 0xC0, 0xE0, 0xF0, 0xF8, 0xFC, 0xFE)


def vv_scan(rom):
    r = bytes(rom)
    dec = r.find(_DEC_SIG)
    if dec < 0 or dec >= 0x4000:
        return []
    cand = {}
    p = r.find(b'\x50')
    while p >= 0:
        mark, mask = r[p + 1:p + 3] if p + 3 <= len(r) else (1, 0)
        if mask in _TOP and not mark & ~mask & 0xFF:
            x = vv_decode(r, p)
            if x and len(x[0]) >= 16 and (x[1] - 1) // 0x4000 == p // 0x4000:
                cand[p] = (len(x[0]), x[1] - p)
        p = r.find(b'\x50', p + 1)
    def skip_ff(e):                     # після вставки коротшого блоку лишається хвіст FF
        while e < len(r) and r[e] == 0xFF and e % 0x4000:
            e += 1
        return e

    ends = {skip_ff(o + c) for o, (n, c) in cand.items()}
    refd = set()
    call = bytes((0xCD, dec & 0xFF, dec >> 8))
    jp = bytes((0xC3, dec & 0xFF, dec >> 8))
    for sig in (call, jp):
        i = r.find(sig)
        while i >= 0:
            for k in range(max(0, i - 12), i):
                if r[k] == 0x21:
                    v = r[k + 1] | r[k + 2] << 8
                    if v < 0x4000 and v in cand:
                        refd.add(v)
                    elif 0x4000 <= v < 0x8000:
                        # банк: LD A,n перед LD [$2000],A вище за кодом
                        z = r.rfind(b'\xea\x00\x20', max(0, i - 40), k)
                        if z > 0:
                            for kk in range(z - 1, max(0, z - 12), -1):
                                if r[kk] == 0x3E:
                                    o = r[kk + 1] * 0x4000 + v - 0x4000
                                    if o in cand:
                                        refd.add(o)
                                    break
            i = r.find(sig, i + 1)
    keep = []
    for o, (n, c) in cand.items():
        chained = o in ends or skip_ff(o + c) in cand
        if chained or o in refd:
            keep.append((0 if o in refd else 1, o))
    res = []
    taken = []
    for _pri, o in sorted(keep):
        n, c = cand[o]
        if any(o < y and x < o + c for x, y in taken):
            continue
        taken.append((o, o + c))
        res.append([o, n, c, 'vvlz', {'n': n}])
    res.sort(key=lambda e: e[0])
    return res


class VvFmt(Fmt):
    WARN_BIGGER = True

    def in_place_err(self, dlg):
        return 'його адреса записана в коді та в записах сцен гри, а вільного місця в банках немає.'


def vv_detect(rom, platform):
    return platform == 'gb' and 0 <= bytes(rom).find(_DEC_SIG) < 0x4000


def vv_scan_tables(rom, platform):
    return vv_scan(rom) if platform == 'gb' else []


def vv_scan_full(rom, platform, opt):
    return []


def vv_unpack(rom, e):
    r = vv_decode(rom, e[0])
    return (r[0], r[1] - e[0]) if r else None


def vv_pack(data, kind, meta):
    d = bytes(data)
    n = meta.get('n') if isinstance(meta, dict) else None
    if n:
        d = d[:n] + bytes(max(0, n - len(d)))    # розмір такий самий, як був: гра копіює стільки ж
    return vv_encode(d)


def vv_probe_block(rom, off, kind, max_size, strict):
    r = vv_decode(rom, off, max_size)
    return (len(r[0]), r[1] - off) if r else None


# ============================== GBA: Spider-Man, Mysterio's Menace ==============================
# =====================================================================
#  В обох іграх (Vicarious Visions / Activision) вказівник веде не на потік LZ77 BIOS, а на
#  нестиснений заголовок перед ним, тому ядро таких блоків не бачить.
#  Spider-Man: Mysterio's Menace — повноекранні картинки 240×160 8bpp (заставки, комікс-вставки, меню):
#    [палітра 256 кольорів, 512 байтів][LZ77 на 38 400 байтів]; гра розпаковує прямо у VRAM.
#  Spider-Man (2002) — карти рівнів: [u16 ширина][u16 висота][LZ77]; розпаковано ширина×висота×2
#    (карта тайлів) або ширина×висота (карта зіткнень); гра розпаковує у WRAM.
#  Плагін показує розпаковані дані. При вставці заголовок береться з ROM як є (палітру чи розміри можна
#  правити окремо як нестиснені дані) і ставиться перед новим потоком; блок можна переносити —
#  вказівник на заголовок переписується.
# =====================================================================

_MM = (b'ASEE', b'ASEP', b'ASEJ')       # Mysterio's Menace
_SM = (b'AKXE', b'AKXP', b'AKXJ', b'AKXD', b'AKXF', b'AKXS', b'AKXI')   # Spider-Man (2002)


def _game(rom):
    c = bytes(rom[0xAC:0xB0])
    return 'mm' if c in _MM else 'sm' if c in _SM else None


def sm_scan(rom):
    g = _game(rom)
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    hl = 0x200 if g == 'mm' else 4
    out = []
    for t in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if t + hl + 4 > n or r[t + hl] != 0x10:
            continue
        p = bios_probe(r, t + hl, 0x40000, g == 'mm')
        if not p or p[2] != 'lz77':
            continue
        if g == 'mm':
            if p[0] != 240 * 160:
                continue
        else:
            w, h = struct.unpack_from('<HH', r, t)
            if not w or not h or p[0] not in (w * h, w * h * 2):
                continue
        cl = hl + p[1]
        e = (cl + 3) & ~3
        if t + e <= n and not any(r[t + cl:t + e]):
            cl = e
        out.append([t, p[0], cl, 'smhdr', {'hl': hl, 'vs': g == 'mm', 'hdr': r[t:t + hl].hex()}])
    return out


def _blob(hdr, data, meta):
    return bytes(hdr) + compress(bytes(data), (meta or {}).get('vs', True))


class SMFmt(Fmt):

    def _hdr(self, rom, e):
        return bytes(rom[e[0]:e[0] + (e[4] or {}).get('hl', 4)])

    def blob(self, dlg, d, comp):
        return _blob(self._hdr(dlg.app.rom, dlg.entry), d, dlg.entry[4])

    def pack_for(self, rom, e, data):
        return _blob(self._hdr(rom, e), data, e[4])


def sm_detect(rom, platform):
    return platform == 'gba' and _game(rom) is not None


def sm_scan_tables(rom, platform):
    return sm_scan(rom) if sm_detect(rom, platform) else []


def sm_scan_full(rom, platform, opt):
    return []


def sm_unpack(rom, e):
    hl = (e[4] or {}).get('hl', 0x200 if _game(rom) == 'mm' else 4)
    r = bytes(rom[e[0]:e[0] + hl + 0x48000])
    p = bios_probe(r, hl, 0x40000, False)
    if not p or p[2] != 'lz77':
        return None
    d = decompress(r, hl)
    d = d[0] if isinstance(d, tuple) else d
    return bytes(d[:p[0]]), max(hl + p[1], e[2])


def sm_pack(data, kind, meta):
    # у вікні вставки заголовок бере SMFmt.blob із поточного ROM; тут — збережений під час пошуку
    return _blob(bytes.fromhex((meta or {}).get('hdr', '')), data, meta)


def sm_probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


# ============================== GBA: Crash, Ultimate Spider-Man ==============================
# =====================================================================
#  Графіка — LZ77 BIOS. Стандартний пошук пропускає два види блоків:
#  1) повноекранні зображення (240×160, 8 біт): вказівник веде не на LZ77, а на палітру з 256 кольорів,
#     за якою одразу йде LZ77. Плагін показує їх як 'crpl' (дані LZ77; палітра зберігається
#     й пишеться перед блоком), тож вставка й перенесення переписують вказівник на палітру;
#  2) карти й палітри з розміром, не кратним 32 (напр. 48, 1200) — звичайні 'lz77' з вказівником.
#  У Crash 2 так само стиснені й рівні, екрани та меню (розмір буває й непарним: 8923, 20933…);
#  гра розпаковує їх власним кодом потоком (формат той самий, що в BIOS). Crash Purple — так само.
#  Crash Nitro Kart: повноекранні заставки, меню й портрети — анімації Autodesk FLC (підпис $AF12 на +4;
#  перший кадр — рядки PackBits, далі — зміни щодо попереднього кадру), стиснені LZ77 у форматі BIOS
#  і розпаковувані власним потоковим кодом гри у WRAM. Тож стискаємо без обмеження «VRAM» (відстань 1
#  дозволена) — так блок не довший за оригінальний. Розміри довільні, тому ядро їх пропускає ('cnflc').
#  Тайли й текстури гри — звичайні блоки, їх знаходить ядро.
#  Ultimate Spider-Man — так само: фони рівнів і екранів, заставки (кадри 240×160) — FLC у LZ77.
# =====================================================================
_CR_CODES = (b'ACQE', b'ACQP', b'ACQJ', b'AC8E', b'AC8P', b'AC8J', b'BD4E', b'BD4P', b'BD4J')
_CN_CODES = (b'BCNE', b'BCNP', b'BCNJ',                         # Crash Nitro Kart
             b'BULE', b'BULP')                                  # Ultimate Spider-Man
_CR_ODD = (b'AC8E', b'AC8P', b'AC8J', b'BD4E', b'BD4P', b'BD4J')   # Crash 2, Purple: розміри бувають непарні


def cr_scan(rom):
    r = bytes(rom)
    odd = r[0xAC:0xB0] in _CR_ODD
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    offs = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3})
    ptrs = set(offs)
    out = []
    for o in offs:
        if r[o] == 0x10:
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if sz % 32 and (odd or not sz % 2) and sz >= 16:
                b = bios_probe(r, o, 0x40000, strict=True)
                if b and b[2] == 'lz77':
                    out.append([o, b[0], b[1], 'lz77', None])
        q = o + 512
        if q + 4 < n and r[q] == 0x10 and q not in ptrs and r[o] != 0x10:
            sz = r[q + 1] | r[q + 2] << 8 | r[q + 3] << 16
            if sz == 240 * 160 or (sz >= 0x1000 and sz % 32 == 0):
                b = bios_probe(r, q, 0x40000, strict=True)
                if b and b[2] == 'lz77':
                    cl = 512 + b[1]
                    e = (cl + 3) & ~3
                    if o + e <= n and not any(r[o + cl:o + e]):
                        cl = e
                    out.append([o, b[0], cl, 'crpl', {'pal': r[o:o + 512].hex(), 'n': b[0]}])
    return out


def cn_scan(rom):
    """Crash Nitro Kart: LZ77 з вказівником, розпаковані дані — файл FLC."""
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    offs = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3})
    out = []
    for o in offs:
        if o + 16 > n or r[o] != 0x10:
            continue
        sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
        if sz < 128:
            continue
        b = bios_probe(r, o, 0x80000, strict=True)
        if not b or b[2] != 'lz77' or b[0] != sz:
            continue
        d = decompress(r, o)
        if isinstance(d, tuple):
            d = d[0]
        if d[4:6] != b'\x12\xaf' or int.from_bytes(d[:4], 'little') != sz:
            continue
        cl = b[1]
        e = (cl + 3) & ~3
        if o + e <= n and not any(r[o + cl:o + e]):
            cl = e
        out.append([o, sz, cl, 'cnflc', None])
    return out


class CRFmt(Fmt):
    WARN_BIGGER = True


def cr_detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CR_CODES + _CN_CODES


def cr_scan_tables(rom, platform):
    if not cr_detect(rom, platform):
        return []
    return cn_scan(rom) if bytes(rom[0xAC:0xB0]) in _CN_CODES else cr_scan(rom)


def cr_scan_full(rom, platform, opt):
    return []


def cr_unpack(rom, e):
    if e[3] == 'cnflc':
        b = bios_probe(bytes(rom[e[0]:e[0] + 0x80010]), 0, 0x80000, strict=False)
        if not b or b[2] != 'lz77':
            return None
        d = decompress(rom, e[0])
        if isinstance(d, tuple):
            d = d[0]
        return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)
    q = e[0] + 512
    b = bios_probe(bytes(rom[q:q + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, q)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(512 + b[1], e[2] if len(e) > 2 and e[2] else 0)


def cr_pack(data, kind, meta):
    if kind == 'cnflc':
        if len(data) >= 1 << 24:
            raise ValueError('Забагато даних для заголовка LZ77 (максимум 16 МБ).')
        z = compress(bytes(data), False)
        return z + b'\0' * (-len(z) & 3)
    pal = bytes.fromhex((meta or {}).get('pal', '00' * 512))
    return pal + compress(bytes(data), True)


def cr_probe_block(rom, off, kind, max_size, strict):
    if kind == 'cnflc':
        b = bios_probe(bytes(rom[off:off + 0x80010]), 0, 0x80000, strict=False)
        return (b[0], b[1]) if b and b[2] == 'lz77' else None
    q = off + 512
    b = bios_probe(bytes(rom[q:q + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], 512 + b[1]) if b and b[2] == 'lz77' else None


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
_PARTS = (('vv', vv_detect, vv_scan_tables), ('sm', sm_detect, sm_scan_tables), ('cr', cr_detect, cr_scan_tables))
_KIND = {'vvlz': 'vv', 'smhdr': 'sm', 'crpl': 'cr', 'cnflc': 'cr'}


def detect(rom, platform):
    return any(d(rom, platform) for _p, d, _s in _PARTS)


def scan_tables(rom, platform):
    out = []
    for _p, d, s in _PARTS:
        if d(rom, platform):
            out += s(rom, platform)
    return out


def scan_full(rom, platform, opt):
    return vv_scan_full(rom, platform, opt) if platform == 'gb' else []


def unpack(rom, e):
    k = _KIND.get(e[3])
    if k == 'vv':
        return vv_unpack(rom, e)
    if k == 'sm':
        return sm_unpack(rom, e)
    return cr_unpack(rom, e)


def pack(data, kind, meta):
    k = _KIND.get(kind)
    if k == 'vv':
        return vv_pack(data, kind, meta)
    if k == 'sm':
        return sm_pack(data, kind, meta)
    return cr_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    k = _KIND.get(kind)
    if k == 'vv':
        return vv_probe_block(rom, off, kind, max_size, strict)
    if k == 'sm':
        return sm_probe_block(rom, off, kind, max_size, strict)
    return cr_probe_block(rom, off, kind, max_size, strict)


BEHAVIORS = {'vvlz': VvFmt, 'smhdr': SMFmt, 'crpl': CRFmt, 'cnflc': CRFmt}
