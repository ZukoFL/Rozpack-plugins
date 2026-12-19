# -*- coding: utf-8 -*-
"""Плагін Rozpack. Vicarious Visions: LZ/RLE з байтом-маркером (Spider-Man, SpongeBob: Legend of the Lost Spatula, GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Vicarious Visions (Spider-Man, SpongeBob)'
PLATFORMS = ('gb',)
ORDER = 84
FORMATS = {'vvlz': 'Vicarious LZ'}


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


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'gb' and 0 <= bytes(rom).find(_DEC_SIG) < 0x4000


def scan_tables(rom, platform):
    return vv_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = vv_decode(rom, e[0])
    return (r[0], r[1] - e[0]) if r else None


def pack(data, kind, meta):
    d = bytes(data)
    n = meta.get('n') if isinstance(meta, dict) else None
    if n:
        d = d[:n] + bytes(max(0, n - len(d)))    # розмір такий самий, як був: гра копіює стільки ж
    return vv_encode(d)


def probe_block(rom, off, kind, max_size, strict):
    r = vv_decode(rom, off, max_size)
    return (len(r[0]), r[1] - off) if r else None


BEHAVIORS = {'vvlz': VvFmt}
