# -*- coding: utf-8 -*-
"""Плагін Rozpack. Viacom New Media: RLE з двома проходами (Bugs Bunny: Rabbit Rampage, SNES);
коди Хаффмана за класами (Beavis and Butt-Head, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Viacom New Media (Bugs Bunny: Rabbit Rampage, Beavis and Butt-Head)'
PLATFORMS = ('snes', 'md')
ORDER = 73
FORMATS = {'vcrl': 'Viacom RLE (SNES)', 'vchf': 'Viacom Huffman (Mega Drive)'}


# =====================================================================
#  Bugs Bunny: Rabbit Rampage (SNES). Два проходи: спершу молодші байти слів (VRAM $2118 / парні
#  байти в RAM), потім старші; кожен прохід закінчується байтом C0. Команди (n = молодші 5 біт + 1):
#  00–1F n байтів як є; 20–3F n нулів; 40–5F байт ×n; 60–7F пара байтів ×n; 80–9F n байтів від
#  значення +1; A0–BF n байтів від значення −1; C1–FF — один байт (команда & 3F).
#  Довжини проходів можуть трохи відрізнятися — Rozpack показує слова (молодший, старший байт)
#  і пам'ятає обидві довжини. Вказівник 16-бітний: блок не перетинає межу банку.
#  Адреси: код (LDA #адреса / STA $00 / LDA #банк / STA $02 / JSL) і таблиці рівнів [адреса][банк, 0]
#  (LDA таблиця,X / STA $00 / LDA таблиця+2,X / STA $02 / JSL). Лише заміна на місці.
# =====================================================================
_VC_SIG = _re.compile(rb'\xa7\x00\xc9\xc0\xf0.\x29\xe0\xf0.\xc9\x60\xf0.', _re.S)


def _vc_pass(r, q, lim):
    out = bytearray()
    while True:
        if q >= lim:
            return None
        c = r[q]
        if c == 0xC0:
            return out, q + 1
        t = c & 0xE0
        n = (c & 0x1F) + 1
        if t == 0:
            if q + 1 + n > lim:
                return None
            out += r[q + 1:q + 1 + n]
            q += 1 + n
        elif t == 0x20:
            out += bytes(n)
            q += 1
        elif t == 0x40:
            if q + 2 > lim:
                return None
            out += bytes((r[q + 1],)) * n
            q += 2
        elif t == 0x60:
            if q + 3 > lim:
                return None
            out += bytes((r[q + 1], r[q + 2])) * n
            q += 3
        elif t == 0x80:
            if q + 2 > lim:
                return None
            v = r[q + 1]
            out += bytes((v + k) & 255 for k in range(n))
            q += 2
        elif t == 0xA0:
            if q + 2 > lim:
                return None
            v = r[q + 1]
            out += bytes((v - k) & 255 for k in range(n))
            q += 2
        else:
            out.append(c & 0x3F)
            q += 1
        if len(out) > 0x10000:
            return None


def vc_decode(r, o):
    """(молодші, старші, довжина блоку) або None."""
    hdr = snes_copier_header(r)
    lim = hdr + ((o - hdr) // 0x8000 + 1) * 0x8000
    a = _vc_pass(r, o, lim)
    if not a:
        return None
    b = _vc_pass(r, a[1], lim)
    if not b:
        return None
    return bytes(a[0]), bytes(b[0]), b[1] - o


def vc_unpack(r, o):
    x = vc_decode(r, o)
    if not x:
        return None
    a, b, c = x
    n = max(len(a), len(b))
    a += bytes(n - len(a))
    b += bytes(n - len(b))
    out = bytearray(2 * n)
    out[0::2] = a
    out[1::2] = b
    return bytes(out), c


def _vc_enc(d):
    """Найкоротший запис проходу (динамічне програмування)."""
    n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        v = d[i]
        best = INF
        bh = None
        # байти як є
        for L in range(1, min(32, n - i) + 1):
            c = 1 + L + cost[i + L]
            if c < best:
                best, bh = c, ('L', L)
        # один байт 1…3F
        if 1 <= v <= 0x3F and 1 + cost[i + 1] < best:
            best, bh = 1 + cost[i + 1], ('S', 1)
        # нулі / повтор / зростання / спадання
        rz = rr = ri = rd = 1
        while i + rr < n and rr < 32 and d[i + rr] == v:
            rr += 1
        while i + ri < n and ri < 32 and d[i + ri] == (v + ri) & 255:
            ri += 1
        while i + rd < n and rd < 32 and d[i + rd] == (v - rd) & 255:
            rd += 1
        for L in range(1, rr + 1):
            c = (1 if v == 0 else 2) + cost[i + L]
            if c < best:
                best, bh = c, ('Z' if v == 0 else 'R', L)
        for L in range(2, ri + 1):
            c = 2 + cost[i + L]
            if c < best:
                best, bh = c, ('I', L)
        for L in range(2, rd + 1):
            c = 2 + cost[i + L]
            if c < best:
                best, bh = c, ('D', L)
        # пари
        if i + 1 < n:
            k = 1
            while k < 32 and i + 2 * k + 1 < n and d[i + 2 * k] == v and d[i + 2 * k + 1] == d[i + 1]:
                k += 1
            for K in range(1, k + 1):
                c = 3 + cost[i + 2 * K]
                if c < best:
                    best, bh = c, ('P', K)
        cost[i], how[i] = best, bh
    out = bytearray()
    i = 0
    while i < n:
        t, L = how[i]
        if t == 'L':
            out.append(L - 1)
            out += d[i:i + L]
        elif t == 'S':
            out.append(0xC0 | d[i])
        elif t == 'Z':
            out.append(0x20 | (L - 1))
        elif t == 'R':
            out += bytes((0x40 | (L - 1), d[i]))
        elif t == 'I':
            out += bytes((0x80 | (L - 1), d[i]))
        elif t == 'D':
            out += bytes((0xA0 | (L - 1), d[i]))
        else:
            out += bytes((0x60 | (L - 1), d[i], d[i + 1]))
            L *= 2
        i += L
    return bytes(out)


def vc_pack(data, meta):
    data = bytes(data)
    meta = meta or {}
    if len(data) % 2:
        raise ValueError('Розмір даних має бути парним (слова: молодший і старший байти).')
    n = len(data) // 2
    n1 = meta.get('n1', n)
    n2 = meta.get('n2', n)
    if max(n1, n2) != n:
        raise ValueError('Розмір даних має лишитися %d байтів.' % (2 * max(n1, n2)))
    return _vc_enc(data[0::2][:n1]) + b'\xc0' + _vc_enc(data[1::2][:n2]) + b'\xc0'


def vc_scan(rom):
    r = bytes(rom)
    m = _VC_SIG.search(r)
    if not m:
        return []
    hdr = snes_copier_header(r)

    def off(a):
        if a & 0xFFFF < 0x8000 or (a >> 16) & 0x7F >= 0x7E:
            return None
        o = hdr + ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)
        return o if o < len(r) else None

    # розпаковувачі: PHP / REP #$30 / PHX / PHY перед циклом
    jsl = []
    for q in _VC_SIG.finditer(r):
        k = r.rfind(b'\x08\xc2\x30\xda\x5a', max(0, q.start() - 0x30), q.start())
        if k >= 0:
            k -= hdr
            a = ((k >> 15) | 0x80) << 16 | 0x8000 | (k & 0x7FFF)
            jsl.append(b'\x22' + struct.pack('<I', a)[:3])
    if not jsl:
        return []

    def near(p, w):
        t = r[p:p + w]
        return any(j in t for j in jsl)

    found = {}

    def ok(x):
        n1, n2 = len(x[0]), len(x[1])
        return max(n1, n2) >= 8 and abs(n1 - n2) <= max(32, max(n1, n2) // 8)

    def add(a, strict):
        o = off(a)
        if o is None or o in found:
            return
        x = vc_decode(r, o)
        if x and (ok(x) or not strict and x[0] and x[1]):
            found[o] = x
    for q in _re.finditer(rb'\xa9(..)(?:\x8d..)?\x85\x00\xa9(.)\x00(?:\x8d..)?\x85\x02', r, _re.S):
        if near(q.end(), 28):
            add(q.group(2)[0] << 16 | int.from_bytes(q.group(1), 'little'), False)
    bases = {}
    for q in _re.finditer(rb'\xbf(..)(.)', r, _re.S):
        a = int.from_bytes(q.group(1), 'little')
        if a >= 0x8000:
            bases.setdefault(q.group(2)[0], set()).add(a)
    for q in _re.finditer(rb'\xbf(..)(.)(?:\x8d..)?\x85\x00\xbf(..)(.)(?:\x8d..)?\x85\x02', r, _re.S):
        if not near(q.end(), 32):
            continue
        t1 = int.from_bytes(q.group(1), 'little')
        bk = q.group(2)[0]
        if q.group(4)[0] != bk or int.from_bytes(q.group(3), 'little') != t1 + 2 or t1 < 0x8000:
            continue
        nx = [b for b in bases.get(bk, ()) if b > t1 + 3]
        cnt = min(64, (min(nx) - t1) // 4) if nx else 64
        T = off(bk << 16 | t1)
        if T is None:
            continue
        for i in range(cnt):
            p = T + 4 * i
            if p + 4 > len(r):
                break
            if r[p:p + 4] == b'\xff\xff\xff\xff' or r[p + 3]:
                continue
            add(r[p + 2] << 16 | r[p] | r[p + 1] << 8, True)
    res = []
    end = 0
    for o in sorted(found):
        if o < end:
            continue
        a, b, c = found[o]
        res.append([o, 2 * max(len(a), len(b)), c, 'vcrl', {'n1': len(a), 'n2': len(b)}])
        end = o + c
    return res


class ViacomFmt(Fmt):
    """Адреси блоків — у коді й таблицях рівнів: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу блоку записано в коді та таблицях гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в коді та таблицях гри: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = vc_decode(app.rom, e[0])
        if not x:
            return None
        return [e[0], 2 * max(len(x[0]), len(x[1])), x[2], 'vcrl', {'n1': len(x[0]), 'n2': len(x[1])}]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Beavis and Butt-Head (Mega Drive): заголовок 115h байтів — [розмір (u32, молодший байт першим)]
#  [останній клас m][початки класів у таблиці, 8 байтів][біти класів, 8 байтів][таблиця символів, 256].
#  Код символу: клас i < m — i одиниць, нуль і ще (біти[i] − 1) бітів; клас m — m одиниць і біти[m] бітів
#  (старший біт першим). Символ = таблиця[початок класу + значення]. Розпаковується в RAM $FF0000.
#  Блоки: LEA адреса,A0 / JSR розпаковувач у коді і перебір заголовків (канонічна будова класів).
# =====================================================================
_VH_SIG = _re.compile(rb'\x22\x7c\x00\xff\x00\x00\x42\xb9\x00\xff..\x70\x00\x72\x00\x74\x00\x26\x08'
                      rb'\x06\x83\x00\x00\x01\x15\x24\x43', _re.S)


def vh_decode(r, o, maxn=0x10000):
    """(дані, довжина блоку) або None."""
    if o < 0 or o + 0x115 > len(r):
        return None
    n = struct.unpack_from('<I', r, o)[0]
    mc = r[o + 4]
    if not 0 < n <= maxn or not 1 <= mc <= 7:
        return None
    base = r[o + 5:o + 13]
    nb = r[o + 13:o + 21]
    if base[0] or any(not nb[i] or base[i + 1] != base[i] + (1 << (nb[i] - 1)) for i in range(mc)) or nb[mc] > 12:
        return None
    sym = r[o + 0x15:o + 0x115]
    q = o + 0x115
    L = len(r)
    out = bytearray()
    cur = 0
    left = 0
    while len(out) < n:
        cls = 0
        while True:                     # префікс класу: одиниці до нуля або до класу m
            if not left:
                if q >= L:
                    return None
                cur = r[q]
                q += 1
                left = 8
            left -= 1
            b = cur >> left & 1
            if not b:
                k = nb[cls] - 1
                break
            cls += 1
            if cls == mc:
                k = nb[cls]
                break
        v = 0
        for _ in range(k):
            if not left:
                if q >= L:
                    return None
                cur = r[q]
                q += 1
                left = 8
            left -= 1
            v = v << 1 | (cur >> left & 1)
        i = base[cls] + v
        if i > 255:
            return None
        out.append(sym[i])
    return bytes(out), q - o


def vh_encode(data):
    data = bytes(data)
    n = len(data)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    cnt = _Counter(data)
    syms = sorted(cnt, key=lambda s: (-cnt[s], s))
    S = len(syms)
    pre = [0]
    for s in syms:
        pre.append(pre[-1] + cnt[s])
    INF = 1 << 60
    best = None
    # класи: i < m — 2^(b−1) символів за (i + b) бітів; клас m — 2^b символів за (m + b) бітів
    for m in range(1, 8):
        # dp[i][k] — мінімум бітів, коли класи 0…i−1 покрили k перших символів
        dp = [[INF] * (S + 1) for _ in range(m + 1)]
        how = [[None] * (S + 1) for _ in range(m + 1)]
        dp[0][0] = 0
        for i in range(m):
            for k in range(S + 1):
                if dp[i][k] >= INF:
                    continue
                for b in range(1, 9):
                    c = 1 << (b - 1)
                    k2 = min(S, k + c)
                    if k + c > 256:
                        break
                    v = dp[i][k] + (pre[k2] - pre[k]) * (i + b)
                    if v < dp[i + 1][k2]:
                        dp[i + 1][k2] = v
                        how[i + 1][k2] = (k, b)
        for k in range(S + 1):
            if dp[m][k] >= INF:
                continue
            rest = S - k
            b = 0
            while (1 << b) < rest:
                b += 1
            if k > 255 and rest:
                continue
            v = dp[m][k] + (pre[S] - pre[k]) * (m + b)
            if best is None or v < best[0]:
                nbs = [0] * 8
                bases = [0] * 8
                kk = k
                for i in range(m, 0, -1):
                    pk, bb = how[i][kk]
                    nbs[i - 1] = bb
                    kk = pk
                nbs[m] = b
                acc = 0
                for i in range(m + 1):
                    bases[i] = acc
                    acc += 1 << (nbs[i] - 1) if i < m else 0
                best = (v, m, bases, nbs)
    v, m, bases, nbs = best
    code = {}
    for i in range(m + 1):
        c = 1 << (nbs[i] - 1) if i < m else 1 << nbs[i]
        for j in range(c):
            idx = bases[i] + j
            if idx < S:
                code[syms[idx]] = (i, j)
    table = bytearray(256)
    for idx, s in enumerate(syms):
        table[idx] = s
    bits = []
    for x in data:
        i, j = code[x]
        if i < m:
            bits += [1] * i + [0]
            k = nbs[i] - 1
        else:
            bits += [1] * m
            k = nbs[i]
        bits += [(j >> t) & 1 for t in range(k - 1, -1, -1)]
    body = bytearray()
    for i in range(0, len(bits), 8):
        g = bits[i:i + 8] + [0] * (8 - len(bits[i:i + 8]))
        body.append(sum(b << (7 - t) for t, b in enumerate(g)))
    return struct.pack('<IB', n, m) + bytes(bases) + bytes(nbs) + bytes(table) + bytes(body)


def vh_scan(rom):
    r = bytes(rom)
    if not _VH_SIG.search(r):
        return []
    res = []
    end = 0
    for o in range(0, len(r) - 0x115, 2):
        if o < end or r[o + 3] or r[o + 2] or not 1 <= r[o + 4] <= 7 or r[o + 5]:
            continue
        x = vh_decode(r, o)
        if x and len(x[0]) >= 32:
            res.append([o, len(x[0]), x[1], 'vchf', None])
            end = o + x[1]
    return res


class ViacomMDFmt(MDGameBigFmt):
    """Beavis and Butt-Head: блок можна переносити — Rozpack перепише вказівники
    (LEA адреса,A0 у коді та команди 0015h у сценаріях гри)."""

    def pointers(self, app, e):
        r = bytes(app.rom)
        a = e[0].to_bytes(4, 'big')
        res = []
        for pre in (b'\x41\xf9', b'\x00\x15'):
            i = r.find(pre + a)
            while i >= 0:
                if not i & 1:
                    res.append(i + 2)
                i = r.find(pre + a, i + 1)
        return sorted(res)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        return None

    def reprobe(self, app, e):
        x = vh_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'vchf', None] if x else None


def detect(rom, platform):
    if platform == 'md':
        return _VH_SIG.search(bytes(rom)) is not None
    return platform == 'snes' and _VC_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    if platform == 'md':
        return vh_scan(rom)
    return vc_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'vchf':
        return vh_decode(rom, e[0])
    return vc_unpack(rom, e[0])


def pack(data, kind, meta):
    if kind == 'vchf':
        return vh_encode(data)
    return vc_pack(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = vh_decode(rom, off) if kind == 'vchf' else vc_unpack(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'vcrl': ViacomFmt, 'vchf': ViacomMDFmt}
