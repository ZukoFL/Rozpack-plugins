# -*- coding: utf-8 -*-
"""Плагін Rozpack. Gremlin Graphics: LZ графіки Top Gear (SNES), байт-коди графіки Top Gear 2 (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Gremlin Graphics (Top Gear, Top Gear 2 SNES)'
PLATFORMS = ('snes',)
ORDER = 78
FORMATS = {'grtg': 'Gremlin LZ (Top Gear SNES)', 'tg2s': 'Байт-коди Top Gear 2 (SNES)'}


# =====================================================================
#  Розпаковувач $0F:B35A (кільце 2 КБ). Потік байт-кодів до 00:
#    01–1F  стільки байтів як є;  20–3F xx — ((c<<8|xx)&1FFF)+20h байтів як є;
#    40–5F v — байт v (c&1F)+3 разів;  60–7F xx v — v ((c<<8|xx)&1FFF)+24h разів;
#    80–BF  2 (біт 5 = 0) або 3 байти з відстані (c&1F)+1+(n−1);
#    C0–FF xx — w=c<<8|xx: ((w>>10)&F)+4 байтів з відстані (w&3FF)+довжина.
#  Адреси — у коді: LDA #$80bb / LDX #адреса / LDY #VRAM / JSR розпаковувач. Блок можна переносити в
#  межах 32-КБ банку (гра читає потік через [dp],Y). Один блок у грі закінчується іншим (спільний
#  «хвіст»); такий блок лише переносять, щоб не зіпсувати другий.
# =====================================================================
_GR_SIG = bytes.fromhex('c2206434a9ff078532e2206436e220c210a536d061a434b737d0023860')
_GR_ENTRY = (-0x64, -0x65, -0x54, -0x52, -0x26)    # точки входу відносно підпису


def _s2f(b, a):
    return (b & 0x7F) * 0x8000 + (a & 0x7FFF)


def _f2s(o):
    return ((o // 0x8000) << 16) | 0x8000 | (o & 0x7FFF)


def gr_dec(r, o, maxout=0x20000):
    """(дані, довжина потоку) або None."""
    out = bytearray()
    q = o
    L = len(r)
    lim = (o // 0x8000 + 1) * 0x8000
    try:
        while True:
            if q >= lim or q >= L:
                return None
            c = r[q]
            q += 1
            if c == 0:
                return bytes(out), q - o
            if c < 0x20:
                out += r[q:q + c]
                q += c
            elif c < 0x40:
                n = ((c << 8 | r[q]) & 0x1FFF) + 0x20
                q += 1
                out += r[q:q + n]
                q += n
            elif c < 0x60:
                out += bytes((r[q],)) * ((c & 0x1F) + 3)
                q += 1
            elif c < 0x80:
                n = ((c << 8 | r[q]) & 0x1FFF) + 0x24
                q += 1
                out += bytes((r[q],)) * n
                q += 1
            else:
                if c < 0xC0:
                    n = 2 if c & 0x20 else 1
                    d = (c & 0x1F) + 1 + n
                else:
                    w = c << 8 | r[q]
                    q += 1
                    n = ((w >> 10) & 0xF) + 3
                    d = (w & 0x3FF) + 1 + n
                if d > len(out):
                    return None
                for _ in range(n + 1):
                    out.append(out[-d])
            if q > L or len(out) > maxout:
                return None
    except IndexError:
        return None


def gr_enc(data):
    """Оптимальний (за байтами) розбір."""
    data = bytes(data)
    n = len(data)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    pos = {}
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if data[i] == data[i + 1]:
            run[i] = min(run[i + 1] + 1, 0x2023)
    best_lit = []      # (cost-j, j) кандидати для довгого літерала, монотонна черга
    head = 0
    for i in range(n):
        c0 = cost[i]
        r = run[i]
        if r >= 3:
            for L in range(3, min(r, 0x22) + 1):
                if c0 + 2 < cost[i + L]:
                    cost[i + L] = c0 + 2
                    how[i + L] = ('r', L)
            if r >= 0x24:
                for L in list(range(0x24, r, max(1, (r - 0x24) // 8))) + [r]:
                    if c0 + 3 < cost[i + L]:
                        cost[i + L] = c0 + 3
                        how[i + L] = ('R', L)
        for ln, dmax in ((2, 33), (3, 34)):
            if i + ln > n:
                break
            seg = data[i:i + ln]
            for d in range(ln, min(dmax, i) + 1):
                if data[i - d:i - d + ln] == seg:
                    if c0 + 1 < cost[i + ln]:
                        cost[i + ln] = c0 + 1
                        how[i + ln] = ('s', ln, d)
                    break
        if i + 4 <= n:
            best = {}
            for p in reversed(pos.get(data[i:i + 3], ())):
                d = i - p
                if d > 0x3FF + 19:
                    break
                m = 3
                while m < 19 and i + m < n and data[p + m] == data[i + m]:
                    m += 1
                for ln in range(4, min(m, d) + 1):
                    if d <= ln + 0x3FF and ln not in best:
                        best[ln] = d
                if len(best) == 16:
                    break
            for ln, d in best.items():
                if c0 + 2 < cost[i + ln]:
                    cost[i + ln] = c0 + 2
                    how[i + ln] = ('l', ln, d)
        if i + 3 <= n:
            pos.setdefault(data[i:i + 3], []).append(i)
        for L in range(1, min(0x1F, n - i) + 1):
            if c0 + 1 + L < cost[i + L]:
                cost[i + L] = c0 + 1 + L
                how[i + L] = ('t', L)
        # довгий літерал, що закінчується в t = i + 1
        while len(best_lit) > head and best_lit[-1][0] >= c0 - i:
            best_lit.pop()
        best_lit.append((c0 - i, i))
        t = i + 1
        while head < len(best_lit) and t - best_lit[head][1] > 0x201F:
            head += 1
        for k in range(head, len(best_lit)):
            s = best_lit[k][1]
            if t - s >= 0x20:
                if cost[s] + 2 + (t - s) < cost[t]:
                    cost[t] = cost[s] + 2 + (t - s)
                    how[t] = ('T', t - s)
                break
    seq = []
    i = n
    while i > 0:
        h = how[i]
        seq.append(h)
        i -= h[1]
    seq.reverse()
    b = bytearray()
    i = 0
    for h in seq:
        t = h[0]
        if t == 't':
            b.append(h[1])
            b += data[i:i + h[1]]
        elif t == 'T':
            L = h[1] - 0x20
            b += bytes((0x20 | L >> 8, L & 255))
            b += data[i:i + h[1]]
        elif t == 'r':
            b += bytes((0x40 | (h[1] - 3), data[i]))
        elif t == 'R':
            L = h[1] - 0x24
            b += bytes((0x60 | L >> 8, L & 255, data[i]))
        elif t == 's':
            nn = h[1] - 1
            b.append(0x80 | (0x20 if nn == 2 else 0) | (h[2] - 1 - nn))
        else:
            nn = h[1] - 1
            w = 0xC000 | ((nn - 3) << 10) | (h[2] - 1 - nn)
            b += bytes((w >> 8, w & 255))
        i += h[1]
    b.append(0)
    return bytes(b)


def gr_scan(rom):
    r = bytes(rom)
    s = r.find(_GR_SIG)
    if s < 0 or snes_copier_header(rom):
        return []
    bank = s // 0x8000
    sa = _f2s(s) & 0xFFFF
    entries = {(sa + k) & 0xFFFF for k in _GR_ENTRY}
    lo, hi = bank * 0x8000, bank * 0x8000 + 0x8000
    refs = {}
    for m in _re.finditer(rb'\x20(..)', r[lo:hi], _re.S):
        t = m.group(1)[0] | m.group(1)[1] << 8
        if t not in entries:
            continue
        i = lo + m.start()
        w0 = max(lo, i - 24)
        w = r[w0:i]
        # початок вікна — після попереднього JSR/JSL/RTS у ньому
        start = 0
        for k in range(len(w) - 2):
            if w[k] == 0x20 and k + 3 <= len(w) and (w[k + 2] >= 0x80):
                start = k + 3
        bpos = [k for k in range(start, len(w) - 2) if w[k] == 0xA9 and w[k + 2] == 0x80]
        if not bpos:
            continue
        bk = bpos[-1]
        b = w[bk + 1]
        for k in range(start, len(w) - 2):
            if w[k] != 0xA2 or k == bk + 2:
                continue
            a = w[k + 1] | w[k + 2] << 8
            if a < 0x8000:
                continue
            off = _s2f(b, a)
            x = gr_dec(r, off)
            if not x or len(x[0]) < 32:
                continue
            refs.setdefault(off, [x, []])
            pr = [w0 + k + 1, w0 + bk + 1]
            if pr not in refs[off][1]:
                refs[off][1].append(pr)
    out = []
    for off in sorted(refs):
        x, pr = refs[off]
        out.append([off, len(x[0]), x[1], 'grtg', {'refs': pr}])
    # блоки зі спільним хвостом: потік A закінчується потоком B
    for a in out:
        for b in out:
            if a is not b and a[0] < b[0] < a[0] + a[2] and a[0] + a[2] == b[0] + b[2]:
                a[4]['tail'] = b[0]
    return out


class GremlinFmt(Fmt):
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return [p[0] for p in self._meta(e).get('refs', ())]

    def bank_size(self, dlg):
        return 0x8000

    def room(self, app, entry):
        return 0 if 'tail' in self._meta(entry) else entry[2]

    def pack_for(self, rom, e, data):
        return gr_enc(data)

    def _tail_msg(self, e):
        return ('Кінець цього потоку — це водночас блок 0x%X (спільні тайли), тому на місці його не '
                'замінити: виберіть іншу адресу (Rozpack перепише вказівники).' % self._meta(e)['tail'])

    def target_problem(self, dlg, tgt):
        e = dlg.entry
        if 'tail' in self._meta(e) and e[0] <= tgt < e[0] + e[2]:
            return (self._tail_msg(e), True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if 'tail' in self._meta(e) and tgt < e[0] + e[2] and tgt + len(blob) > e[0]:
            return ('Спільний хвіст', self._tail_msg(e))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = _f2s(target)
        n = 0
        for lp, bp in self._meta(entry).get('refs', ()):
            if lp not in ptrs:
                continue
            app.rom[lp] = a & 0xFF
            app.rom[lp + 1] = a >> 8 & 0xFF
            app.rom[bp] = (a >> 16) | (app.rom[bp] & 0x80)
            n += 1
        return n

    def _probe(self, rom, off, e):
        x = gr_dec(bytes(rom), off)
        if not x:
            return None
        m = dict(self._meta(e))
        m.pop('tail', None)
        return [off, len(x[0]), x[1], 'grtg', m]

    def reprobe(self, app, e):
        x = gr_dec(bytes(app.rom), e[0])
        if not x:
            return None
        return [e[0], len(x[0]), x[1], 'grtg', dict(self._meta(e))]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = self._probe(app.rom, target, entry)
        return [x] if x else []


# =====================================================================
#  Top Gear 2 (SNES): байт-коди Activision/Top Gear 2 MD зі словами в порядку SNES (молодший байт перший) —
#  розпаковувачі $9F:BF14 і $81:DE85. Адреси блоків розкидані по різних місцях (імедіати в коді, записи трас
#  $87:8000, таблиця машин $8B:F350 з 16-байтними записами…), тож перелік 171 блоку графіки зібрано заздалегідь
#  (за кодом, таблицями й трасою розпаковувачів в емуляторі) і перевіряється при скануванні. Лише на місці.
# =====================================================================
def _tg2_dec(r, o, maxo=0x10000, be=False):
    """(дані, довжина потоку) або None."""
    out = bytearray(); q = o; L = len(r)
    try:
        while True:
            c = r[q]; q += 1
            if c == 0: break
            if c < 0x40:
                out += r[q:q + c]; q += c
                if q > L: return None
            elif c < 0x50:
                if len(out) < 2: return None
                d = (out[-1] - out[-2]) & 255; v = out[-1]
                for _ in range(c - 0x40 + 3): v = (v + d) & 255; out.append(v)
            elif c < 0x60:
                if len(out) < 4: return None
                if be:
                    w = out[-2] << 8 | out[-1]; p = out[-4] << 8 | out[-3]
                else:
                    w = out[-2] | out[-1] << 8; p = out[-4] | out[-3] << 8
                d = (w - p) & 0xFFFF
                for _ in range(c - 0x50 + 2):
                    w = (w + d) & 0xFFFF
                    out += bytes((w >> 8, w & 255)) if be else bytes((w & 255, w >> 8))
            elif c < 0x70:
                if len(out) < 1: return None
                out += bytes((out[-1],)) * (c - 0x60 + 3)
            elif c < 0x80:
                if len(out) < 2: return None
                out += bytes(out[-2:]) * (c - 0x70 + 2)
            else:
                if c < 0xC0: dist = c - 0x80 + 3; n = 3
                elif c < 0xE0:
                    b = r[q]; q += 1; dist = ((c & 3) << 8 | b) + 3; n = ((c - 0xC0) >> 2) + 4
                else:
                    b = r[q]; n = r[q + 1] + 5; q += 2; dist = ((c - 0xE0) << 8 | b) + 3
                if dist > len(out): return None
                for _ in range(n): out.append(out[-dist])
            if len(out) > maxo: return None
    except IndexError:
        return None
    return bytes(out), q - o


def _tg2_enc(data, be=False):
    data = bytes(data); n = len(data)
    INF = 1 << 30
    # match finder
    heads = {}
    m3 = [0] * n; m11 = [0] * n; d11 = [0] * n; mL = [0] * n; dL = [0] * n; d3 = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                cnt = 0
                for s in reversed(lst):
                    d = i - s
                    if d > 8194: break
                    if d < 3: continue
                    lim = min(260, n - i)
                    L = 3
                    while L < lim and data[s + L] == data[i + L]: L += 1
                    if d <= 66 and not m3[i]: m3[i] = 1; d3[i] = d
                    if d <= 1026 and L > m11[i]: m11[i] = min(L, 11); d11[i] = d
                    if L > mL[i]: mL[i] = L; dL[i] = d
                    cnt += 1
                    if cnt > 512 or mL[i] == lim: break
                lst.append(i)
            else:
                heads[key] = [i]
    cost = [INF] * (n + 1); how = [None] * (n + 1); cost[n] = 1   # 00 в кінці
    for i in range(n - 1, -1, -1):
        best = INF; bh = None
        for L in range(1, min(63, n - i) + 1):
            v = 1 + L + cost[i + L]
            if v < best: best, bh = v, ('L', L)
        # повтори й арифметика
        if i >= 1:
            v0 = data[i - 1]; k = 0
            while k < 18 and i + k < n and data[i + k] == v0: k += 1
            for L in range(3, k + 1):
                if 1 + cost[i + L] < best: best, bh = 1 + cost[i + L], ('R', L)
        if i >= 2:
            dd = (data[i - 1] - data[i - 2]) & 255; v = data[i - 1]; k = 0
            while k < 18 and i + k < n:
                v = (v + dd) & 255
                if data[i + k] != v: break
                k += 1
            for L in range(3, k + 1):
                if 1 + cost[i + L] < best: best, bh = 1 + cost[i + L], ('A', L)
            k = 0
            while k < 17 and i + 2 * k + 1 < n and data[i + 2 * k] == data[i - 2] and data[i + 2 * k + 1] == data[i - 1]: k += 1
            for W in range(2, k + 1):
                if 1 + cost[i + 2 * W] < best: best, bh = 1 + cost[i + 2 * W], ('W', W)
        if i >= 4:
            if be:
                w = data[i - 2] << 8 | data[i - 1]; p = data[i - 4] << 8 | data[i - 3]
            else:
                w = data[i - 2] | data[i - 1] << 8; p = data[i - 4] | data[i - 3] << 8
            dd = (w - p) & 0xFFFF; k = 0
            while k < 17 and i + 2 * k + 1 < n:
                w = (w + dd) & 0xFFFF
                lo, hi = (w >> 8, w & 255) if be else (w & 255, w >> 8)
                if data[i + 2 * k] != lo or data[i + 2 * k + 1] != hi: break
                k += 1
            for W in range(2, k + 1):
                if 1 + cost[i + 2 * W] < best: best, bh = 1 + cost[i + 2 * W], ('V', W)
        if m3[i] and 1 + cost[i + 3] < best: best, bh = 1 + cost[i + 3], ('C3', 3)
        for L in range(4, m11[i] + 1):
            if 2 + cost[i + L] < best: best, bh = 2 + cost[i + L], ('C11', L)
        for L in range(5, mL[i] + 1):
            if 3 + cost[i + L] < best: best, bh = 3 + cost[i + L], ('CL', L)
        cost[i], how[i] = best, bh
    out = bytearray(); i = 0
    while i < n:
        k, L = how[i]
        if k == 'L': out.append(L); out += data[i:i + L]; i += L
        elif k == 'R': out.append(0x60 + L - 3); i += L
        elif k == 'A': out.append(0x40 + L - 3); i += L
        elif k == 'W': out.append(0x70 + L - 2); i += 2 * L
        elif k == 'V': out.append(0x50 + L - 2); i += 2 * L
        elif k == 'C3': out.append(0x80 + d3[i] - 3); i += 3
        elif k == 'C11':
            d = d11[i] - 3; out += bytes((0xC0 | (L - 4) << 2 | d >> 8, d & 255)); i += L
        else:
            d = dL[i] - 3; out += bytes((0xE0 | d >> 8, d & 255, L - 5)); i += L
    out.append(0)
    return bytes(out)



_TG2_OFFS = (
    '800 15e30 940 4c6 140 3ea 6a0 4838 37c8 4134 393c 590 451e 3ae2 3a20 41fe 3e8 1d26 1fca 5a4 21c 26a 75a '
    '2aa 8ae 8aa 6cc 6b4 6a6 7e 72 7e 72 7e 12 71d9 4ac0 6469 15d73 3dd9 2e8 534 2e8 50e 85c 944 8e2 946 a44 '
    '4015 1028 1054 fc8 a84 ace 182f7 3e0 112 4e2 430 4e0 49c 3b0 4d0 304 3b0 486 4c8 4f6 3f6 634 88c 308 716 '
    '38e 4b6 3ee 428 de f4 822 2fc 2dc 1aee 8e0 8a4 8b8 60a 656 55a 5a4 56a 4d4 5a2 48a 6e4 4da 5c4 498 55a '
    'de 40a 538 446 722 118a 1b40 114e 260 504 6e0 8c2 2ae2 f04 10b0 82e b56 456 70a 316 bb2 b22 1279a 124e '
    '2c5 1526 392 3bb 109 2a09 234c 7560 aa0 69fa 17aa 3a0 7c14 8a 133 bd 2f 1e8 e8f a5 279 81 26 8c 8e7 820 '
    '48fd d33 56b 4c2 145 832 253 12b5 18 237 385 4c3 512 2f0a 730 7a 6220 1966 272 bf 5027 '
)


def _tg2_list():
    o = 0
    out = []
    for x in ''.join(_TG2_OFFS).split():
        o += int(x, 16)
        out.append(o)
    return out


def tg2_detect(rom):
    return len(rom) == 0x100000 and bytes(rom[0x7FC0:0x7FCA]) == b'TOP GEAR 2'


def tg2_scan(rom):
    if not tg2_detect(rom):
        return []
    r = bytes(rom)
    out = []
    for o in _tg2_list():
        x = _tg2_dec(r, o, 0x10000, False)
        if not x or len(x[0]) < 32:
            continue
        out.append([o, len(x[0]), x[1], 'tg2s', {}])
    if len(out) < 160:      # інша версія гри: перелік не підходить
        return []
    return out


class TopGear2Fmt(Fmt):
    """Top Gear 2 (SNES): лише на місці (посилання на блоки дуже різнорідні)."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків записані в коді й таблицях гри у різних форматах, тож блок замінюється лише на місці'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в коді й таблицях гри у різних форматах — блок можна лише замінити на місці.'

    def pack_for(self, rom, e, data):
        x = _tg2_dec(bytes(rom), e[0], 0x10000, False)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return _tg2_enc(data, False)

    def reprobe(self, app, e):
        x = _tg2_dec(bytes(app.rom), e[0], 0x10000, False)
        return [e[0], len(x[0]), x[1], 'tg2s', {}] if x else None


def detect(rom, platform):
    return platform == 'snes' and (bytes(rom).find(_GR_SIG) >= 0 or tg2_detect(rom))


def scan_tables(rom, platform):
    if platform != 'snes':
        return []
    return tg2_scan(rom) or gr_scan(rom)


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'tg2s':
        return _tg2_dec(bytes(rom), e[0], 0x10000, False)
    return gr_dec(bytes(rom), e[0])


def pack(data, kind, meta):
    if kind == 'tg2s':
        return _tg2_enc(data, False)
    return gr_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'tg2s':
        x = _tg2_dec(bytes(rom), off, 0x10000, False)
        return (len(x[0]), x[1]) if x else None
    x = gr_dec(bytes(rom), off)
    return [off, len(x[0]), x[1], 'grtg', {}] if x else None


BEHAVIORS = {'grtg': GremlinFmt, 'tg2s': TopGear2Fmt}
