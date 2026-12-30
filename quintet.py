# -*- coding: utf-8 -*-
"""Плагін Rozpack. Quintet: LZ з кільцем 256 байт (ActRaiser, ActRaiser 2, Illusion of Gaia, SNES); LZ Terranigma.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import bisect as _bisect

API = 1
NAME = 'Quintet (ActRaiser, ActRaiser 2, Illusion of Gaia, Terranigma)'
PLATFORMS = ('snes',)
ORDER = 76
FORMATS = {'qnlz': 'Quintet LZ (кільце 256 байт)', 'qtlz': 'Quintet LZ (кільце 8 КБ, Terranigma)'}


# =====================================================================
#  Блок: [u16 розмір] + потік бітів (старший біт першим):
#    1 + 8 біт      — байт як є;
#    0 + 8 + 4 біти — копія (n+2) байтів з кільця 256 байт, починаючи з позиції o.
#  Кільце спочатку заповнене $20, запис з позиції $EF. Розпаковувач ($80:C178, у VRAM — $80:C1FD)
#  читає блок через [$5A] і не міняє банк — потік не переходить межу банку 64 КБ.
#  Таблиці з адресами блоків немає: адреси — у коді (LDX #адреса / STX $5A / LDA #банк / STA $5C)
#  і в скриптах гри; блоки здебільшого лежать ланцюжками один за одним (інколи з 2 байтами розмірів
#  картинки перед блоком). Rozpack знаходить їх так само.
#  ActRaiser: частину блоків (графіка босів тощо) згадують лише скрипти рівнів — 3-байтовою адресою
#  з банком без $C0; плагін дозбирає їх окремо.
#  Блоки з адресою в коді можна переносити (Rozpack перепише код), решту — лише на місце оригіналу.
# =====================================================================
_SIG_RE = _re.compile(rb'\xa9\x20\x92(.)\xe6\1\xd0\xfa\xa9\xef\x85\1\xa9\x80\x85', _re.S)   # заповнення кільця $20, запис з $EF
_FFRUN = b'\xff' * 24
_IMM = _re.compile(rb'\xa2(..)\x86\x5a\xa9(.)\x00?\x85\x5c', _re.S)


def _bank_end(n, p, hdr=0):
    return min(n, ((p - hdr) // 0x10000 + 1) * 0x10000 + hdr)


def qn_decode(r, p, lim_unw=None, hdr=None):
    """(дані, кінець) або None. lim_unw — скільки разів у перших 4 КБ можна читати ще не записане
    кільце (заповнювач $20): у справжніх потоках це майже не трапляється, у випадкових байтах — постійно."""
    n = len(r)
    if p + 2 > n:
        return None
    size = r[p] | r[p + 1] << 8
    if lim_unw is not None and (size < 16 or size == 0xFFFF):
        return None
    if not size:
        size = 0x10000
    if hdr is None:
        hdr = snes_copier_header(r)
    be = _bank_end(n, p, hdr)
    ring = bytearray(b'\x20') * 256
    wr = bytearray(256)
    rp = 0xEF
    q = p + 2
    out = bytearray()
    unw = 0
    acc = 0
    nb = 0
    while len(out) < size:
        if nb < 13:
            while nb <= 24 and q < be:
                acc = (acc << 8) | r[q]
                q += 1
                nb += 8
            if nb < 1:
                return None
        nb -= 1
        if (acc >> nb) & 1:
            if nb < 8:
                return None
            nb -= 8
            v = (acc >> nb) & 255
            out.append(v)
            ring[rp] = v
            wr[rp] = 1
            rp = (rp + 1) & 255
        else:
            if nb < 12:
                return None
            nb -= 12
            v = (acc >> nb) & 0xFFF
            o = v >> 4
            L = (v & 15) + 2
            for i in range(L):
                if len(out) >= size:
                    break
                j = (o + i) & 255
                if not wr[j]:
                    unw += 1
                    if lim_unw is not None and unw > lim_unw and len(out) < 4096:
                        return None
                c = ring[j]
                out.append(c)
                ring[rp] = c
                wr[rp] = 1
                rp = (rp + 1) & 255
        acc &= (1 << nb) - 1
    end = q - nb // 8
    return bytes(out), end


def _quick(r, p, toks=48):
    n = len(r)
    size = r[p] | r[p + 1] << 8
    if size < 16 or size == 0xFFFF:
        return False
    wr = bytearray(256)
    rp = 0xEF
    q = p + 2
    acc = 0
    nb = 0
    out = 0
    unw = 0
    for _ in range(toks):
        if out >= size:
            return True
        if nb < 13:
            while nb <= 24 and q < n:
                acc = (acc << 8) | r[q]
                q += 1
                nb += 8
            if nb < 13:
                return False
        nb -= 1
        if (acc >> nb) & 1:
            nb -= 8
            wr[rp] = 1
            rp = (rp + 1) & 255
            out += 1
        else:
            nb -= 12
            v = (acc >> nb) & 0xFFF
            o = v >> 4
            for i in range((v & 15) + 2):
                if not wr[(o + i) & 255]:
                    unw += 1
                    if unw > 2:
                        return False
                wr[rp] = 1
                rp = (rp + 1) & 255
                out += 1
        acc &= (1 << nb) - 1
    return True


def qn_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0x10000:
        raise ValueError('Розмір даних — від 1 до 65 536 байт.')
    V = b'\x20' * 256 + d          # кільце як потік: перед даними — 256 байт заповнювача
    heads = {}
    ml = [0] * n
    mo = [0] * n
    for t in range(256 + n - 1):
        k = t - 256
        if k >= 0 and k + 2 <= n:
            key = V[t:t + 2]
            lst = heads.get(key)
            if lst:
                lim = min(17, n - k)
                bl = 0
                bs = 0
                for s in reversed(lst):
                    if t - s > 256:
                        break
                    if bl and (bl >= lim or V[s + bl] != V[t + bl]):
                        continue
                    L = 2
                    while L < lim and V[s + L] == V[t + L]:
                        L += 1
                    if L > bl:
                        bl, bs = L, s
                        if L == lim:
                            break
                if bl >= 2:
                    ml[k] = bl
                    mo[k] = (0xEF + k - (t - bs)) & 255
        heads.setdefault(V[t:t + 2], []).append(t)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(2, ml[i] + 1):
            v = 13 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    bits = []
    i = 0
    while i < n:
        L = how[i]
        if L == 1:
            bits.append((1, 1))
            bits.append((d[i], 8))
            i += 1
        else:
            bits.append((0, 1))
            bits.append(((mo[i] << 4) | (L - 2), 12))
            i += L
    out = bytearray((n & 0xFF, (n >> 8) & 0xFF))
    acc = 0
    nb = 0
    for v, k in bits:
        acc = (acc << k) | v
        nb += k
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    if nb:
        out.append((acc << (8 - nb)) & 0xFF)
    return bytes(out)


def _imm_refs(r):
    """{зсув блоку: [позиції LDX #адреса у коді]}"""
    res = {}
    for m in _IMM.finditer(r):
        a = m.group(1)[0] | m.group(1)[1] << 8
        b = m.group(2)[0]
        if b < 0x40 and a < 0x8000:
            continue
        res.setdefault(((b & 0x3F) << 16) | a, []).append(m.start())
    return res


def qn_scan(rom):
    r = bytes(rom)
    if not _SIG_RE.search(r):
        return []
    hdr = snes_copier_header(r)
    n = len(r)
    imm = {k + hdr: v for k, v in _imm_refs(r).items()}
    D = {}

    def dec(p):
        if p not in D:
            x = qn_decode(r, p, 2, hdr) if (p + 2 < n and _quick(r, p)) else None
            # 24+ байтів $FF підряд у потоці — це заповнювач, а не стиснені дані (справжній потік
            # закодував би такий повтор копією)
            if x and _FFRUN in r[p:x[1]]:
                x = None
            D[p] = x
        return D[p]

    cand = set(imm)
    nbk = (n + 0xFFFF) >> 16
    low = set()              # 3-байтові адреси з банком без $C0 (так блоки згадують скрипти рівнів ActRaiser)
    for o in range(n - 2):
        b = r[o + 2]
        if 0xC0 <= b < 0xC0 + nbk:
            cand.add((((b & 0x3F) << 16) | r[o + 1] << 8 | r[o]) + hdr)
        elif b < nbk and r[o + 1] >= 0x10:
            low.add(((b << 16) | r[o + 1] << 8 | r[o]) + hdr)
    cand |= set(range(hdr, n, 0x8000))
    blocks = {}

    def follow(p):
        while p not in blocks:
            x = dec(p)
            if not x or x[1] - p >= len(x[0]):
                return p
            blocks[p] = (len(x[0]), x[1] - p)
            e = x[1]
            if dec(e):
                p = e
            elif e + 4 < n and r[e] * r[e + 1] * 256 == (r[e + 2] | r[e + 3] << 8) and dec(e + 2):
                p = e + 2
            else:
                return e
        return None

    for s in sorted(cand):
        if s < n:
            follow(s)
    sel = []
    for it in range(3):
        iv = sorted((p, p + blocks[p][1]) for p in blocks)
        prev = 0
        gaps = []
        for s, e in iv:
            if s > prev:
                gaps.append((prev, s))
            prev = max(prev, e)
        gaps.append((prev, n))
        for gs, ge in gaps:
            p = gs
            while p < ge - 2:
                if r[p] == r[p + 1] and r[p] in (0, 0xFF):
                    p += 1
                    continue
                if dec(p):
                    e = follow(p)
                    p = max(p + 1, e or p + 1)
                else:
                    p += 1
        # вибір блоків, що не перетинаються: перевага — адреса в коді, ланцюжок, «круглий» розмір
        C = [(p,) + blocks[p] for p in blocks]
        S = set(blocks)
        E = {p + c for p, _s, c in C}

        def weight(x):
            a, s, c = x
            m = 1.0
            if a in imm:
                m *= 20
            if a in cand:
                m *= 1.5
            if a in E or (a - 2 in E and r[a - 2] * r[a - 1] * 256 == s):
                m *= 2
            if (a + c) in S or (a + c + 2) in S:
                m *= 2
            m *= 4 if s % 256 == 0 else 3 if s % 32 == 0 else 1.5 if s % 2 == 0 else 1
            return c * m
        ends = [a + c for a, _s, c in C]
        idx = sorted(range(len(C)), key=lambda i: ends[i])
        E2 = [ends[i] for i in idx]
        best = [0.0] * (len(idx) + 1)
        take = [None] * (len(idx) + 1)
        for k, i in enumerate(idx, 1):
            j = _bisect.bisect_right(E2, C[i][0], 0, k - 1)
            v = best[j] + weight(C[i])
            if v > best[k - 1]:
                best[k] = v
                take[k] = (j, i)
            else:
                best[k] = best[k - 1]
        sel = []
        k = len(idx)
        while k > 0:
            if take[k]:
                j, i = take[k]
                sel.append(C[i])
                k = j
            else:
                k -= 1
        keep = {x[0] for x in sel}
        if it < 2:
            for p in list(blocks):
                if p not in keep:
                    del blocks[p]
    res = []
    S = {x[0] for x in sel}
    E = {x[0] + x[2] for x in sel}
    for p, s, c in sorted(sel):
        chain = p in E or p - 2 in E or p + c in S or p + c + 2 in S
        # без адреси в коді й без сусідів-блоків приймаються лише «круглі» розміри (тайли, карти)
        if p not in imm and (s < 64 or not chain and s % 32):
            continue
        res.append([p, s, c, 'qnlz', {'imm': tuple(imm.get(p, ()))}])
    # дозбір: блоки, на які вказують лише скрипти (3-байтова адреса з банком без $C0). У них трохи
    # частіше трапляються читання ще не записаного кільця, тож перевірка м'якша, але розпакований
    # розмір — «тайловий» (≥ 256, кратний 32), і блок не перетинає вже знайдені
    iv = sorted((e[0], e[0] + e[2]) for e in res)
    st = [a for a, _b in iv]
    for p in sorted(low):
        if p + 2 >= n:
            continue
        k = _bisect.bisect_right(st, p) - 1
        if k >= 0 and iv[k][1] > p:
            continue
        sz = r[p] | r[p + 1] << 8
        if sz < 256 or sz % 32:
            continue
        x = qn_decode(r, p, 4, hdr)
        if x and _FFRUN in r[p:x[1]]:
            continue
        if not x or len(x[0]) < 256 or len(x[0]) % 32 or x[1] - p >= len(x[0]):
            continue
        k2 = _bisect.bisect_left(st, p)
        if k2 < len(st) and st[k2] < x[1]:
            continue
        res.append([p, len(x[0]), x[1] - p, 'qnlz', {'imm': ()}])
        _bisect.insort(iv, (p, x[1]))
        st = [a for a, _b in iv]
    res.sort()
    return res


class QNFmt(Fmt):
    """Quintet: адреса блоку — у коді (LDX #адреса / LDA #банк) — тоді блок можна переносити,
    Rozpack перепише код; інакше адреса записана в скриптах гри — лише на місце оригіналу."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('imm', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._meta(dlg.entry).get('imm')

    def in_place_why(self, dlg):
        return 'адреса блоку записана в скриптах гри, а не в коді'

    def bank_size(self, dlg):
        return 0x10000

    def pack_for(self, rom, e, data):
        return qn_encode(data)

    def target_problem(self, dlg, tgt):
        n = len(qn_encode(dlg.cur_data()))
        tgt -= snes_copier_header(dlg.app.rom)
        if tgt // 0x10000 != (tgt + n - 1) // 0x10000:
            return ('Блок не може переходити межу банку SNES (64 КБ): розпаковувач гри не міняє банк.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        target -= snes_copier_header(app.rom)
        for p in ptrs:
            app.rom[p + 1] = target & 0xFF
            app.rom[p + 2] = (target >> 8) & 0xFF
            app.rom[p + 6] = (app.rom[p + 6] & 0xC0) | ((target >> 16) & 0x3F)
            k += 1
        return k

    def reprobe(self, app, e):
        x = qn_decode(app.rom, e[0])
        if not x:
            return None
        return [e[0], len(x[0]), x[1] - e[0], 'qnlz', e[4]]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = qn_decode(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1] - target, 'qnlz', dict(self._meta(entry))]]



# =====================================================================
#  Terranigma (SNES, HiROM): блок [кількість частин][u16 розмір][перший байт як є] + команди з бітами
#  прапорців (старший біт першим, байт прапорців береться, коли потрібен): 1 — байт як є;
#  01 + слово (старший байт першим) w — копія з відстані $2000 − (w >> 3), довжина (w & 7) + 2,
#  а якщо w & 7 = 0 — ще байт L: L + 1 (L = 0 — кінець); 00 + 2 біти n + байт b — копія n + 2 байтів
#  з відстані $100 − b. Вивід іде через кільце 8 КБ у $7E:5000 просто у VRAM ($86:84E1).
#  Адреси — у коді (LDX/LDA #адреса / STA $66 / LDA #банк / STA $68) і в таблицях рівнів, тож блоки
#  шукаємо за заголовком (розпакований розмір має збігтися з записаним); лише заміна на місці.
# =====================================================================
_TG_SIG = bytes.fromhex('c22064b9a766e66685afa766e666e66685b7')


def tg_dec(r, o, maxn=0x10000):
    N = len(r)
    if o + 5 > N or r[o] > 1:
        return None
    size = r[o + 1] | r[o + 2] << 8
    q = o + 3
    out = bytearray((r[q],))
    q += 1
    bits = nb = 0
    try:
        while True:
            if not nb:
                bits = r[q]
                q += 1
                nb = 8
            nb -= 1
            b = bits & 0x80
            bits = (bits << 1) & 0xFF
            if b:
                out.append(r[q])
                q += 1
            else:
                if not nb:
                    bits = r[q]
                    q += 1
                    nb = 8
                nb -= 1
                b = bits & 0x80
                bits = (bits << 1) & 0xFF
                if b:
                    w = r[q] << 8 | r[q + 1]
                    q += 2
                    d = 0x2000 - (w >> 3)
                    n = w & 7
                    if n:
                        L = n + 2
                    else:
                        L = r[q]
                        q += 1
                        if not L:
                            break
                        L += 1
                else:
                    n = 0
                    for _ in range(2):
                        if not nb:
                            bits = r[q]
                            q += 1
                            nb = 8
                        nb -= 1
                        n = n << 1 | (bits >> 7)
                        bits = (bits << 1) & 0xFF
                    d = 0x100 - r[q]
                    q += 1
                    L = n + 2
                s = len(out) - d
                if s >= 0 and L <= d:
                    out += out[s:s + L]
                else:
                    for k in range(L):
                        out.append(out[s + k] if s + k >= 0 else 0)   # до початку — те, що лишилося в кільці
            if len(out) > maxn:
                return None
    except IndexError:
        return None
    return bytes(out), q - o, size


def tg_enc(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65535 байтів.')
    heads = {}
    near = [None] * n          # найкраща копія з відстані ≤ 256: (довжина ≤ 5, відстань)
    far = [None] * n           # найкраща копія взагалі (відстань ≤ $1FFF)
    for i in range(n - 1):
        key = d[i:i + 2]
        lst = heads.get(key)
        if lst is None:
            heads[key] = [i]
            continue
        lim = min(256, n - i)
        bn = bf = 1
        for j in range(len(lst) - 1, max(-1, len(lst) - 600), -1):
            p = lst[j]
            dist = i - p
            if dist > 0x1FFF:
                break
            if bf >= lim or d[p + bf] != d[i + bf]:
                if dist > 256 or bn >= min(5, lim) or d[p + bn] != d[i + bn]:
                    continue
            L = 2
            while L < lim and d[p + L] == d[i + L]:
                L += 1
            if dist <= 256 and L > bn:
                bn = L
                near[i] = (min(L, 5), dist)
            if L > bf:
                bf = L
                far[i] = (L, dist)
                if L == lim:
                    break
        lst.append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 26
    for i in range(n - 1, 0, -1):
        c = 9 + cost[i + 1]
        h = None
        if near[i]:
            L, dist = near[i]
            for m in range(2, L + 1):
                v = 12 + cost[i + m]
                if v < c:
                    c, h = v, (0, m, dist)
        if far[i]:
            L, dist = far[i]
            for m in range(2, L + 1):
                v = (18 if 3 <= m <= 9 else 26) + cost[i + m]
                if v < c:
                    c, h = v, (1, m, dist)
        cost[i] = c
        how[i] = h
    out = bytearray((0, n & 255, n >> 8, d[0]))
    st = [None, 0]

    def bit(b):
        if st[1] == 0:
            st[0] = len(out)
            out.append(0)
            st[1] = 8
        st[1] -= 1
        if b:
            out[st[0]] |= 1 << st[1]
    i = 1
    while i < n:
        h = how[i]
        if h is None:
            bit(1)
            out.append(d[i])
            i += 1
        elif h[0] == 0:
            _, m, dist = h
            bit(0)
            bit(0)
            bit((m - 2) >> 1)
            bit((m - 2) & 1)
            out.append(0x100 - dist)
            i += m
        else:
            _, m, dist = h
            bit(0)
            bit(1)
            w = (0x2000 - dist) << 3
            if 3 <= m <= 9:
                w |= m - 2
                out += bytes((w >> 8, w & 255))
            else:
                out += bytes((w >> 8, w & 255, m - 1))
            i += m
    bit(0)
    bit(1)
    out += b'\xff\xf8\x00'
    return bytes(out)


def tg_scan(rom):
    r = bytes(rom)
    if r.find(_TG_SIG) < 0:
        return []
    res = []
    o = 0
    N = len(r)
    while o < N - 5:
        if r[o] <= 1:
            s = r[o + 1] | r[o + 2] << 8
            if s >= 64 and not s % 32:
                x = tg_dec(r, o, s + 0x100)
                if x and len(x[0]) == s:
                    res.append([o, s, x[1], 'qtlz', {'n': s}])
                    o += x[1]
                    continue
        o += 1
    return res


class TGFmt(Fmt):
    """Terranigma: адреси блоків — у коді й таблицях рівнів, тож лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків записані в коді й таблицях рівнів'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в коді й таблицях рівнів, тож блок можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Блок можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = tg_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'qtlz', e[4])

    def reprobe(self, app, e):
        x = tg_dec(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], e[1], x[1], 'qtlz', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'snes' and (_SIG_RE.search(r) is not None or r.find(_TG_SIG) >= 0)


def scan_tables(rom, platform):
    if platform != 'snes':
        return []
    return qn_scan(rom) if _SIG_RE.search(bytes(rom)) else tg_scan(rom)


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'qtlz':
        x = tg_dec(bytes(rom), e[0])
        return (x[0], x[1]) if x else None
    x = qn_decode(rom, e[0])
    if not x:
        return None
    return x[0], x[1] - e[0]


def pack(data, kind, meta):
    if kind == 'qtlz':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів.' % n)
        return tg_enc(data)
    return qn_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'qtlz':
        return None
    x = qn_decode(rom, off)
    if not x:
        return None
    return x[0], x[1] - off


BEHAVIORS = {'qnlz': QNFmt, 'qtlz': TGFmt}
