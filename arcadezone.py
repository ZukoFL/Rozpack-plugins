# -*- coding: utf-8 -*-
"""Плагін Rozpack. Arcade Zone: LZ Legend і Iron Commando, спрайти Iron Commando (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Arcade Zone (Legend, Iron Commando)'
PLATFORMS = ('snes',)
ORDER = 79
FORMATS = {'azlz': 'Arcade Zone LZ (Legend)', 'azlz2': 'Arcade Zone LZ (Iron Commando)',
           'azsp': 'Arcade Zone спрайти (Iron Commando)'}


# =====================================================================
#  Блок: [00 00][розмір BE][00 00][к-сть байтів-літер BE] + байти-літери + бітовий потік
#  (16-бітні слова, старший байт першим, біти від старшого). Біт 0 — байт із потоку літер;
#  біт 1 — повтор: 1 → 2 байти; 01 vvv → 3–10; 001 vvv → 11–18; 000 + байт літер → 19–274.
#  Відстань: байт літер ·16 + 4 біти, плюс 1 (до 4096). Останнє слово потоку може бути
#  обрізане до одного байта, якщо з нього потрібні лише старші 8 бітів.
#  Адреси: у коді (LDA #lo / STA $78 / LDA #банк / STA $7A) і в таблицях [lo][hi][банк][00].
# =====================================================================
_SIG = _re.compile(rb'\xa5\x78\x18\x69\x08\x00\x85\x7c\xe6\x78\xe6\x78\xb2\x78', _re.S)
_CODE = _re.compile(rb'\xa9(..)\x85\x78\xa9(.)\x00\x85\x7a', _re.S)


def _f2s(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def _s(off):
    return 0x8000 | (off & 0x7FFF), 0x80 | (off >> 15)


def az_decode(r, o, maxo=0x10000, v2=False):
    try:
        if r[o] or r[o + 1] or r[o + 4] or r[o + 5]:
            return None
        size = r[o + 2] << 8 | r[o + 3]
        lit = r[o + 6] << 8 | r[o + 7]
        if not size or size > maxo or lit > size:
            return None
        lp = o + 8
        bp = o + 8 + lit
        st = [r[bp] << 8 | r[bp + 1], 16, bp + 2]

        def bit():
            w, nb, p = st
            b = (w >> 15) & 1
            w = (w << 1) & 0xFFFF
            nb -= 1
            if not nb:
                w = r[p] << 8 | r[p + 1]
                p += 2
                nb = 16
            st[0], st[1], st[2] = w, nb, p
            return b
        out = bytearray()
        while len(out) < size:
            if not bit():
                out.append(r[lp])
                lp += 1
                continue
            if bit():
                L = 2
            elif bit():
                v = 0
                for _ in range(3):
                    v = v << 1 | bit()
                L = v + 3
            elif bit():
                v = 0
                for _ in range(3):
                    v = v << 1 | bit()
                L = v + 11
            else:
                L = r[lp] + 19
                lp += 1
            if v2 and bit():
                d = r[lp]
                lp += 1
            else:
                d = r[lp]
                lp += 1
                for _ in range(4):
                    d = d << 1 | bit()
            d += 1
            if d > len(out):
                return None
            for _ in range(L):
                out.append(out[-d])
        if lp != o + 8 + lit:
            return None
        w, nb, p = st
        end = (p - 2 + (1 if 16 - nb <= 8 else 2)) if nb < 16 else p - 2
        return bytes(out[:size]), end - o
    except IndexError:
        return None


def az_encode(data, v2=False):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    heads = {}
    last2 = {}
    best = [None] * n
    near = [None] * n
    pbl = pbd = 0
    for i in range(n):
        bl = bd = 0
        nl = nd = 0
        if True:
            key = d[i:i + 3]
            if len(key) == 3:
                tries = 0
                for s0 in reversed(heads.get(key, ())):
                    if i - s0 > 4096 or tries > 512:
                        break
                    tries += 1
                    lim = min(274, n - i)
                    if bl >= 3 and (bl >= lim or d[s0 + bl] != d[i + bl]):
                        continue
                    L = 3
                    while L < lim and d[s0 + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, i - s0
                        if i - s0 <= 256:
                            nl, nd = L, i - s0
                        if L == lim:
                            break
            if bl < 2:
                s0 = last2.get(d[i:i + 2])
                if s0 is not None and i - s0 <= 4096 and i + 1 < n:
                    bl, bd = 2, i - s0
                    if i - s0 <= 256:
                        nl, nd = 2, i - s0
        best[i] = (bl, bd)
        near[i] = (nl, nd)
        pbl, pbd = bl, bd
        if i + 3 <= n:
            heads.setdefault(d[i:i + 3], []).append(i)
        if i + 2 <= n:
            last2[d[i:i + 2]] = i
    def mcost(L, dist=4096):
        c = 14 if L == 2 else 18 if L <= 10 else 19 if L <= 18 else 24
        if v2:
            c += -3 if dist <= 256 else 1
        return c
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd = best[i]
        cand = range(2, bl + 1) if bl <= 40 else list(range(2, 41)) + [bl]
        for L in cand:
            v = cost[i + L] + mcost(L, bd)
            if v < c:
                c, h = v, (L, bd)
        if v2 and near[i][0] >= 2 and near[i][1] != bd:
            nl, nd = near[i]
            for L in (range(2, nl + 1) if nl <= 40 else list(range(2, 41)) + [nl]):
                v = cost[i + L] + mcost(L, nd)
                if v < c:
                    c, h = v, (L, nd)
        cost[i] = c
        how[i] = h
    lits = bytearray()
    bits = []
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            bits.append(0)
            lits.append(d[i])
            i += 1
            continue
        L, dist = h
        bits.append(1)
        if L == 2:
            bits.append(1)
        elif L <= 10:
            bits += [0, 1] + [(L - 3) >> k & 1 for k in (2, 1, 0)]
        elif L <= 18:
            bits += [0, 0, 1] + [(L - 11) >> k & 1 for k in (2, 1, 0)]
        else:
            bits += [0, 0, 0]
            lits.append(L - 19)
        dm = dist - 1
        if v2 and dm < 256:
            bits.append(1)
            lits.append(dm)
        else:
            if v2:
                bits.append(0)
            lits.append(dm >> 4)
            bits += [dm >> k & 1 for k in (3, 2, 1, 0)]
        i += L
    words = bytearray()
    for k in range(0, len(bits), 16):
        chunk = bits[k:k + 16]
        v = 0
        for b in chunk:
            v = v << 1 | b
        v <<= 16 - len(chunk)
        if len(chunk) <= 8 and k + 16 >= len(bits):
            words.append(v >> 8)
        else:
            words += bytes((v >> 8, v & 0xFF))
    if not words:
        words = bytearray(1)
    return bytes((0, 0, n >> 8, n & 0xFF, 0, 0, len(lits) >> 8, len(lits) & 0xFF)) + bytes(lits) + bytes(words)


def az_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    body = r[hdr:] if hdr else r
    if not _SIG.search(body):
        return []
    found = {}
    for o in range(len(body) - 8):
        if body[o] == 0 and body[o + 1] == 0 and body[o + 4] == 0 and body[o + 5] == 0 and (body[o + 2] or body[o + 3]):
            x = az_decode(body, o)
            if x:
                found[o] = x
    refs = {}
    for m in _CODE.finditer(body):
        o = _f2s(m.group(2)[0] << 16 | m.group(1)[0] | m.group(1)[1] << 8)
        if o in found:
            refs.setdefault(o, []).append(('c', hdr + m.start() + 1, hdr + m.start() + 6))
    for o in found:
        a, b = _s(o)
        pat = bytes((a & 0xFF, a >> 8, b, 0))
        i = body.find(pat)
        while i >= 0:
            refs.setdefault(o, []).append(('t', hdr + i, 0))
            i = body.find(pat, i + 1)
    res = []
    end = -1
    # спершу блоки з вказівниками, потім решта, без перекриттів
    order = sorted(found, key=lambda o: (o not in refs, o))
    taken = []
    for o in order:
        x = found[o]
        if any(a < o + x[1] and o < b for a, b in taken):
            continue
        if o not in refs and x[1] < 16:
            continue
        taken.append((o, o + x[1]))
        res.append([hdr + o, len(x[0]), x[1], 'azlz', {'refs': tuple(refs.get(o, ()))}])
    res.sort()
    return res


# =====================================================================
#  Iron Commando (SNES)
#  · LZ ($81:867F) — як у Legend, але перед відстанню ще біт: 1 — відстань = байт літер + 1 (до 256),
#    0 — як у Legend (байт літер ·16 + 4 біти, плюс 1).
#    Адреси в коді: LDA #lo / STA $62 (або $1D00, $1CFC) / LDA #банк / STA $64 ($1D02, $1CFE).
#  · Спрайти ($81:8868): таблиця банків $83:8C34 ([адреса][банк][00]), у кожного банку 128 u16-зсувів
#    на шматки по 128 байтів (4 тайли 4bpp). Шматок стиснено пословно: слово прапорців (молодший біт
#    першим), 1 — слово як є; 0 — команда-півбайт (0 — попереднє слово, 1 — слово перед ним,
#    2/3/4/14 — 0000/FF00/00FF/FFFF, 5 — байт двічі, 6/7 — замінити молодший/старший байт,
#    8/9 — замінити молодші/старші півбайти, 10–13 — байт із 00/FF, 15 — кінець); далі біт 1 — повторити
#    ту саму команду. У Rozpack один запис — увесь банк спрайтів (128 шматків поспіль).
# =====================================================================
_IC_SIG = _re.compile(rb'\xa5\x62\x18\x69\x08\x00\x85\x66\xe6\x62\xe6\x62\xb2\x62', _re.S)
_IC_CODE = _re.compile(rb'\xa9(..)(?:\x85\x62|\x8d\x00\x1d|\x8d\xfc\x1c)\xa9(.)\x00(?:\x85\x64|\x8d\x02\x1d|\x8d\xfe\x1c)', _re.S)
_IC_SPR = _re.compile(rb'\x0a\xeb\x29\xff\x00\x0a\x0a\xaa\xbf(..)(.)\x85\x00\xe2\x20\xbf..\2\x48\xab', _re.S)


def ic_scan_lz(r, hdr):
    body = r[hdr:] if hdr else r
    found = {}
    for o in range(len(body) - 8):
        if body[o] == 0 and body[o + 1] == 0 and body[o + 4] == 0 and body[o + 5] == 0 and (body[o + 2] or body[o + 3]):
            x = az_decode(body, o, v2=True)
            if x:
                found[o] = x
    refs = {}
    for m in _IC_CODE.finditer(body):
        o = _f2s(m.group(2)[0] << 16 | m.group(1)[0] | m.group(1)[1] << 8)
        if o in found:
            refs.setdefault(o, []).append(('c', hdr + m.start() + 1, hdr + m.start() + 6))
    for o in found:
        a, b = _s(o)
        pat = bytes((a & 0xFF, a >> 8, b, 0))
        i = body.find(pat)
        while i >= 0:
            refs.setdefault(o, []).append(('t', hdr + i, 0))
            i = body.find(pat, i + 1)
    res = []
    taken = []
    for o in sorted(found, key=lambda o: (o not in refs, o)):
        x = found[o]
        if any(a < o + x[1] and o < b for a, b in taken):
            continue
        if o not in refs and (x[1] < 16 or len(x[0]) < 64):
            continue
        taken.append((o, o + x[1]))
        res.append([hdr + o, len(x[0]), x[1], 'azlz2', {'refs': tuple(refs.get(o, ()))}])
    return res


def ic_spr_table(r, hdr):
    """(файловий зсув таблиці банків, [(зсув запису, початок банку спрайтів)])."""
    m = _IC_SPR.search(r)
    if not m:
        return None
    t = _f2s(m.group(2)[0] << 16 | m.group(1)[0] | m.group(1)[1] << 8) + hdr
    res = []
    for i in range(256):
        p = t + 4 * i
        if p + 4 > len(r):
            break
        a = r[p] | r[p + 1] << 8
        b = r[p + 2]
        if r[p + 3] or a < 0x8000 or not 0x80 <= b < 0xC0:
            break
        o = _f2s(b << 16 | a) + hdr
        if o + 256 > len(r):
            break
        res.append((p, o))
    return t, res


def ic_spr_parse(r, bs):
    """[(зсув, дані)] дійсних шматків банку спрайтів (ланцюжок без розривів), кінець або None."""
    offs = [bs + (r[bs + 2 * k] | r[bs + 2 * k + 1] << 8) for k in range(128)]
    if offs[0] != bs + 256:
        return None
    ch = []
    end = bs + 256
    for k, o in enumerate(offs):
        if o != end:
            break
        x = wlz_decode(r, o)
        if not x or len(x[0]) != 128 and k + 1 < 128 and offs[k + 1] != x[1]:
            break
        ch.append(x[0])
        end = x[1]
        if k + 1 < 128 and offs[k + 1] != x[1]:
            break
    return (ch, end) if ch else None


def ic_spr_decode(r, bs):
    x = ic_spr_parse(r, bs)
    if not x:
        return None
    return b''.join(x[0]), x[1] - bs


def ic_spr_encode(data, sizes):
    parts = []
    p = 0
    for n in sizes:
        parts.append(wlz_encode(data[p:p + n]))
        p += n
    if p != len(data):
        raise ValueError('Розмір даних не збігається з банком спрайтів.')
    offs = []
    q = 256
    for c in parts:
        offs.append(q)
        q += len(c)
    while len(offs) < 128:
        offs.append(offs[-1])
    return b''.join(struct.pack('<H', v) for v in offs) + b''.join(parts)


def ic_scan_spr(r, hdr):
    tb = ic_spr_table(r, hdr)
    if not tb:
        return []
    res = []
    seen = {}
    for p, o in tb[1]:
        if o in seen:
            seen[o][4]['refs'] = seen[o][4]['refs'] + (('t', p, 0),)
            continue
        x = ic_spr_parse(r, o)
        if not x:
            continue
        e = [o, sum(len(c) for c in x[0]), x[1] - o, 'azsp',
             {'refs': (('t', p, 0),), 'sizes': tuple(len(c) for c in x[0])}]
        seen[o] = e
        res.append(e)
    return res


def wlz_decode(r, p, maxw=0x4000):
    """(дані, кінець) або None."""
    try:
        q = p
        ue = [p, p, p]                     # кінець використаних байтів; позиції наперед прочитаних
        def w(pre=False):
            nonlocal q
            v = r[q] | r[q + 1] << 8; q += 2
            if pre: ue[1] = q
            else: ue[0] = max(ue[0], q)
            return v
        def b(pre=False):
            nonlocal q
            v = r[q]; q += 1
            if pre: ue[2] = q
            else: ue[0] = max(ue[0], q)
            return v
        F = w(); cnt = 16
        cmdb = b(); half = 1
        out = []
        def flag():
            nonlocal F, cnt
            used = 17 - cnt                 # скільки бітів поточного слова прапорців використано
            ue[0] = max(ue[0], ue[1] - (1 if used <= 8 else 0))
            c = F & 1; F >>= 1; cnt -= 1
            if cnt == 0:
                F = w(True); cnt = 16
            return c
        def nib():
            nonlocal half, cmdb
            if half:
                half = 0; return (cmdb >> 4) & 15
            v = cmdb & 15; cmdb = b(True); half = 1
            return v
        st = 'S'
        while True:
            if st in ('S', 'A'):
                st = 'L' if flag() else 'C'
                continue
            if st == 'L':
                while True:
                    out.append(w())
                    if len(out) > maxw: return None
                    if not flag(): break
                st = 'C'; continue
            c = nib()
            if c == 15:
                break
            while True:
                prev = out[-1] if out else None
                if c == 0:
                    if prev is None: return None
                    v = prev
                elif c == 1:
                    if len(out) < 2: return None
                    v = out[-2]
                elif c == 2: v = 0
                elif c == 3: v = 0xff00
                elif c == 4: v = 0x00ff
                elif c == 14: v = 0xffff
                elif c == 5:
                    x = b(); v = x << 8 | x
                elif c == 10: v = b()
                elif c == 11: v = b() << 8
                elif c == 12: v = b() | 0xff00
                elif c == 13: v = b() << 8 | 0xff
                else:
                    if prev is None: return None
                    x = b()
                    if c == 6: v = (prev & 0xff00) | x
                    elif c == 7: v = (x << 8) | (prev & 0xff)
                    elif c == 8: v = (prev & 0xf0f0) | ((x >> 4) << 8) | (x & 15)
                    else: v = (prev & 0x0f0f) | ((x & 0xf0) << 8) | ((x & 15) << 4)
                out.append(v)
                if len(out) > maxw: return None
                if not flag(): break
            st = 'A'
        return b''.join(v.to_bytes(2, 'little') for v in out), max(ue[0], ue[2])
    except IndexError:
        return None


def _wlz_opts(ws, i):
    """[(команда, параметр або None)] для слова i."""
    w = ws[i]; lo = w & 255; hi = w >> 8
    p = ws[i - 1] if i else None
    o = []
    if p is not None and p == w: o.append((0, None))
    if i >= 2 and ws[i - 2] == w: o.append((1, None))
    if w == 0: o.append((2, None))
    if w == 0xff00: o.append((3, None))
    if w == 0x00ff: o.append((4, None))
    if w == 0xffff: o.append((14, None))
    if lo == hi: o.append((5, lo))
    if hi == 0: o.append((10, lo))
    if lo == 0: o.append((11, hi))
    if hi == 0xff: o.append((12, lo))
    if lo == 0xff: o.append((13, hi))
    if p is not None:
        if (p & 0xff00) == (w & 0xff00): o.append((6, lo))
        if (p & 0xff) == lo: o.append((7, hi))
        if (p & 0xf0f0) == (w & 0xf0f0): o.append((8, ((w >> 8) & 15) << 4 | (w & 15)))
        if (p & 0x0f0f) == (w & 0x0f0f): o.append((9, (w >> 8) & 0xf0 | (w >> 4) & 15))
    return o


def wlz_encode(data):
    d = bytes(data)
    if len(d) & 1 or not d:
        raise ValueError('Розмір даних має бути парним (слова по 2 байти).')
    ws = [d[k] | d[k + 1] << 8 for k in range(0, len(d), 2)]
    n = len(ws)
    INF = 1 << 30
    # стани: 16 — літерал, 0..14 — команда c (можна повторити), 17 — початок
    cost = [[INF] * 18 for _ in range(n + 1)]
    back = [[None] * 18 for _ in range(n + 1)]
    cost[0][17] = 0
    for i in range(n):
        opts = _wlz_opts(ws, i)
        for s in range(18):
            c0 = cost[i][s]
            if c0 >= INF: continue
            # літерал
            if s == 16: add = 1
            elif s == 17: add = 1
            else: add = 2
            v = c0 + add + 16
            if v < cost[i + 1][16]: cost[i + 1][16] = v; back[i + 1][16] = (s, None)
            for c, prm in opts:
                pc = 8 if prm is not None else 0
                if s == c: add = 1
                elif s == 16: add = 1 + 4
                elif s == 17: add = 1 + 4
                else: add = 2 + 4
                v = c0 + add + pc
                if v < cost[i + 1][c]: cost[i + 1][c] = v; back[i + 1][c] = (s, prm)
    best = None
    for s in range(17):
        e = cost[n][s] + (1 + 4 if s == 16 else 2 + 4)
        if best is None or e < best[0]: best = (e, s)
    s = best[1]
    toks = []
    for i in range(n, 0, -1):
        ps, prm = back[i][s]
        toks.append((s, prm, ws[i - 1]))
        s = ps
    toks.reverse()
    # емуляція порядку читання розпаковувача
    out = bytearray()
    st = {'fp': 0, 'cnt': 16, 'bit': 0, 'cb': 2, 'half': 1}
    out += b'\0\0\0'
    def flag(v):
        if v: out[st['fp'] + (st['bit'] >> 3)] |= 1 << (st['bit'] & 7)
        st['bit'] += 1; st['cnt'] -= 1
        if st['cnt'] == 0:
            st['fp'] = len(out); out.extend(b'\0\0'); st['cnt'] = 16; st['bit'] = 0
    def nib(c):
        if st['half']:
            out[st['cb']] |= c << 4; st['half'] = 0
        else:
            out[st['cb']] |= c; st['cb'] = len(out); out.append(0); st['half'] = 1
    state = 'S'; cur = None
    for k, (s, prm, w) in enumerate(toks):
        if s == 16:
            if state == 'L': flag(1)
            elif state == 'S' or state == 'A': flag(1)
            else: flag(0); flag(1)
            out += bytes((w & 255, w >> 8)); state = 'L'
        else:
            if state == 'C' and cur == s:
                flag(1)
            else:
                if state == 'L': flag(0)
                elif state in ('S', 'A'): flag(0)
                else: flag(0); flag(0)
                nib(s)
            if prm is not None: out.append(prm)
            state = 'C'; cur = s
    if state == 'L': flag(0)
    elif state in ('S', 'A'): flag(0)
    else: flag(0); flag(0)
    nib(15)
    x = wlz_decode(bytes(out) + b'\0\0\0', 0)
    if not x or x[0] != d:
        raise ValueError('wlz: самоперевірка не пройшла')
    return bytes(out[:x[1]])


def _dec(rom, off, kind):
    if kind == 'azsp':
        return ic_spr_decode(rom, off)
    return az_decode(rom, off, v2=(kind == 'azlz2'))


def _enc(data, kind, meta):
    if kind == 'azsp':
        sizes = (meta or {}).get('sizes')
        if not sizes:
            raise ValueError('Немає розмірів шматків банку спрайтів.')
        return ic_spr_encode(data, sizes)
    return az_encode(data, v2=(kind == 'azlz2'))


class AZFmt(Fmt):
    """Arcade Zone: адреси блоків у коді й таблицях — блок можна переносити (якщо вказівник знайдено),
    у межах одного 32-КБ банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return _enc(data, self.kind, e[4] if len(e) > 4 else None)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        a, b = _s(target - snes_copier_header(app.rom))
        n = 0
        for k, p, q in self._refs(entry):
            if p not in ptrs:
                continue
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = a >> 8
            if k == 't':
                app.rom[p + 2] = b
            else:
                app.rom[q] = b
            n += 1
        if target != entry[0] and n == len(self._refs(entry)):
            # старий блок більше ніхто не читає — затираємо, щоб сканер не показував його вдруге
            app.rom[entry[0]:entry[0] + entry[2]] = b'\xff' * entry[2]
        return n

    def reprobe(self, app, e):
        x = _dec(app.rom, e[0], self.kind)
        return [e[0], len(x[0]), x[1], self.kind, e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = _dec(app.rom, target, self.kind)
        return [[target, len(x[0]), x[1], self.kind, entry[4]]] if x else []


def detect(rom, platform):
    if platform != 'snes':
        return False
    r = bytes(rom)
    return _SIG.search(r) is not None or _IC_SIG.search(r) is not None


def scan_tables(rom, platform):
    if platform != 'snes':
        return []
    r = bytes(rom)
    if _IC_SIG.search(r):
        hdr = snes_copier_header(r)
        sp = ic_scan_spr(r, hdr)
        lz = ic_scan_lz(r, hdr)
        taken = [(e[0], e[0] + e[2]) for e in sp]
        lz = [e for e in lz if not any(a < e[0] + e[2] and e[0] < b for a, b in taken)]
        return sorted(sp + lz)
    return az_scan(rom)


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return _dec(rom, e[0], entry_fmt(e))


def pack(data, kind, meta):
    return _enc(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = _dec(rom, off, kind)
    return x if x else None


BEHAVIORS = {'azlz': AZFmt, 'azlz2': AZFmt, 'azsp': AZFmt}
