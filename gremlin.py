# -*- coding: utf-8 -*-
"""Плагін Rozpack. Gremlin Graphics: LZ графіки Top Gear (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Gremlin Graphics (Top Gear SNES)'
PLATFORMS = ('snes',)
ORDER = 78
FORMATS = {'grtg': 'Gremlin LZ (Top Gear SNES)'}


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


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_GR_SIG) >= 0


def scan_tables(rom, platform):
    return gr_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return gr_dec(bytes(rom), e[0])


def pack(data, kind, meta):
    return gr_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    x = gr_dec(bytes(rom), off)
    return [off, len(x[0]), x[1], 'grtg', {}] if x else None


BEHAVIORS = {'grtg': GremlinFmt}
