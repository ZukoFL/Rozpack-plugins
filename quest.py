# -*- coding: utf-8 -*-
"""Плагін Rozpack. Quest: Tactics Ogre — Let Us Cling Together (SFC): два кодеки графіки.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Quest (Tactics Ogre SFC)'
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'toqa': 'Tactics Ogre: LZ ($81:F9B8)', 'toqb': 'Tactics Ogre: словник ($81:F79F), група'}

# =====================================================================
#  Кодек A ($81:F9B8): [u16 розмір] команди: 00 — продовжити з початку наступного банку; 80–FF — копія
#  з виходу, довжина ((c>>3)&15)+3, відстань (((c&7)<<8)|b1)+1; 40–7F — (c&3F)+1 байтів як є;
#  20–3F — (c&1F)+2 нулі; 01–1F — довжина ((c&0F)|(b1&C0)>>2)+4, відстань (((b1&3F)<<8)|b2)+1.
#  Потоки лежать впритул один до одного (банки $2D–$2F та інші) — знаходимо ланцюжком.
#  Кодек B ($81:F79F): спільний «словник» D ([тип][k][розмір]…), потік — літерали й посилання на байти
#  словника (не виходу!). Тип 0/3 — біт 7: літерали (c&7F)+1, інакше копія; 1/4 — байт прапорців;
#  2/5 — команда [к-сть літералів<<3 | к-сть копій]. Довжина копії — старші k бітів +3, решта — зсув.
#  Таблиці 3-байтних вказівників: $A5:8000 (спрайти юнітів, словник $A4:DFF5), $BF:8003 (словник
#  $C1:8002), $A3:C1B5 (словник $A4:EFED). Кожен потік лишається на своєму місці.
# =====================================================================


def _lo2off(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF) if a & 0x8000 else None


def qa_dec(r, o):
    n = len(r)
    if o + 2 > n:
        return None
    size = r[o] | r[o + 1] << 8
    p = o + 2
    out = bytearray()
    if size == 0:
        return None
    while len(out) < size:
        if p >= n:
            return None
        c = r[p]
        if c == 0:
            p = (p // 0x8000 + 1) * 0x8000
            continue
        if c & 0x80:
            if p + 2 > n:
                return None
            off = (((c & 7) << 8) | r[p + 1]) + 1
            L = ((c >> 3) & 15) + 3
            p += 2
            s = len(out) - off
            if s < 0:
                return None
            for k in range(L):
                out.append(out[s + k])
        elif c & 0x40:
            L = (c & 0x3F) + 1
            out += r[p + 1:p + 1 + L]
            p += 1 + L
        elif c & 0x20:
            out += bytes((c & 0x1F) + 2)
            p += 1
        else:
            if p + 3 > n:
                return None
            L = ((c & 0x0F) | ((r[p + 1] & 0xC0) >> 2)) + 4
            off = (((r[p + 1] & 0x3F) << 8) | r[p + 2]) + 1
            p += 3
            s = len(out) - off
            if s < 0:
                return None
            for k in range(L):
                out.append(out[s + k])
        if len(out) > size:
            return None
    return bytes(out), p - o


def qa_tokens(d):
    """Оптимальний розбір: список (байти команди)."""
    n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    cost[n] = 0
    how = [None] * (n + 1)
    head = {}
    prev = [-1] * n
    cands = [None] * n
    for i in range(n):
        res = []
        if i + 3 <= n:
            key = d[i:i + 3]
            j = head.get(key, -1)
            k = 0
            while j >= 0 and i - j <= 16384 and k < 64:
                L = 3
                m = min(n - i, 67)
                while L < m and d[j + L] == d[i + L]:
                    L += 1
                res.append((i - j, L))
                j = prev[j]
                k += 1
            prev[i] = head.get(key, -1)
            head[key] = i
        cands[i] = res
    zr = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        zr[i] = zr[i + 1] + 1 if d[i] == 0 else 0
    for i in range(n - 1, -1, -1):
        best = INF
        bh = None
        for L in range(1, min(64, n - i) + 1):
            v = 1 + L + cost[i + L]
            if v < best:
                best = v
                bh = ('l', L)
        z = min(zr[i], 33)
        for L in range(2, z + 1):
            v = 1 + cost[i + L]
            if v < best:
                best = v
                bh = ('z', L)
        for dist, ml in cands[i]:
            if dist <= 2048:
                for L in range(3, min(ml, 18) + 1):
                    v = 2 + cost[i + L]
                    if v < best:
                        best = v
                        bh = ('s', L, dist)
            for L in range(4, min(ml, 67) + 1):
                v = 3 + cost[i + L]
                if v < best:
                    best = v
                    bh = ('g', L, dist)
        cost[i] = best
        how[i] = bh
    toks = []
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'l':
            toks.append(bytes([0x40 | (h[1] - 1)]) + d[i:i + h[1]])
        elif h[0] == 'z':
            toks.append(bytes([0x20 | (h[1] - 2)]))
        elif h[0] == 's':
            L, dist = h[1], h[2] - 1
            toks.append(bytes([0x80 | ((L - 3) << 3) | (dist >> 8), dist & 0xFF]))
        else:
            L, dist = h[1] - 4, h[2] - 1
            c = L & 0x0F
            toks.append(bytes([c if c else 0x10, ((L >> 4) << 6) | (dist >> 8), dist & 0xFF]))
        i += h[1]
    return toks


def qa_segments(r, o):
    """Відрізки, які займає потік (команда 00 перестрибує на початок наступного банку)."""
    size = r[o] | r[o + 1] << 8
    p = o + 2
    segs = []
    s0 = o
    n = 0
    while n < size:
        c = r[p]
        if c == 0:
            segs.append((s0, p + 1))
            p = (p // 0x8000 + 1) * 0x8000
            s0 = p
            continue
        if c & 0x80:
            n += ((c >> 3) & 15) + 3
            p += 2
        elif c & 0x40:
            L = (c & 0x3F) + 1
            n += L
            p += 1 + L
        elif c & 0x20:
            n += (c & 0x1F) + 2
            p += 1
        else:
            n += ((c & 0x0F) | ((r[p + 1] & 0xC0) >> 2)) + 4
            p += 3
    segs.append((s0, p))
    return segs


def qa_layout(data, r, start, end):
    """Розкладає потік у ті самі відрізки, що й старий (між ними — чужі дані); повертає байти [start, end)."""
    segs = qa_segments(r, start)
    # останній відрізок можна продовжити до кінця слота, якщо він у тому ж банку
    out = bytearray(r[start:end])
    toks = qa_tokens(bytes(data))
    si = 0
    s0, s1 = segs[0]
    last = len(segs) - 1
    lim = lambda k, a, b: (end if k == last else b) if k == last else b
    pos = s0
    out[0:2] = struct.pack('<H', len(data))
    pos += 2
    for t in toks:
        while True:
            hard = end if si == last else segs[si][1]
            be = (pos // 0x8000 + 1) * 0x8000
            room_end = min(hard, be - 1) if si < last else min(hard, be)
            if pos + len(t) <= room_end:
                break
            if si == last:
                raise ValueError('стиснені дані більші за старе місце на %d байтів' % (pos + len(t) - room_end))
            # закриваємо відрізок командою 00 і переходимо до наступного
            out[pos - start] = 0
            si += 1
            pos = segs[si][0]
        out[pos - start:pos - start + len(t)] = t
        pos += len(t)
    # невикористані відрізки: ставимо 00 на початку, щоб декодер не читав сміття (він туди не дійде)
    return bytes(out), pos - start


# ---------------- кодек B ----------------
def qb_params(r, D):
    t = r[D]
    k = r[D + 1]
    if t in (0, 3):
        mode, y = 'A', k + 1
    elif t in (1, 4):
        mode, y = 'F', k
    else:
        mode, y = 'C', k
    base = D + 4 if t in (0, 1, 2) else D + 2
    size = (r[D + 2] | r[D + 3] << 8) if t in (0, 1, 2) else None
    return t, k, mode, y, base, size


def qb_dec(r, D, s):
    try:
        return _qb_dec(r, D, s)
    except IndexError:
        return None


def _qb_dec(r, D, s):
    t, k, mode, y, base, size = qb_params(r, D)
    if not 1 <= k <= 8:
        return None
    mask = 0xFF >> y
    sh = 8 - k
    st = s
    p = s
    if t in (3, 4):
        size = r[p] | r[p + 1] << 8
        p += 2
    out = bytearray()
    if mode == 'A':
        while len(out) < size:
            c = r[p]
            if c & 0x80:
                L = (c & 0x7F) + 1
                out += r[p + 1:p + 1 + L]
                p += 1 + L
            else:
                L = (((c << 1) & 0xFF) >> sh) + 3
                off = ((c & mask) << 8) | r[p + 1]
                p += 2
                out += r[base + off:base + off + L]
    elif mode == 'F':
        while len(out) < size:
            fl = r[p]
            p += 1
            for b in range(8):
                if len(out) >= size:
                    break
                if fl & (0x80 >> b):
                    out.append(r[p])
                    p += 1
                else:
                    c = r[p]
                    L = (c >> sh) + 3
                    off = ((c & mask) << 8) | r[p + 1]
                    p += 2
                    out += r[base + off:base + off + L]
    else:
        while True:
            c = r[p]
            p += 1
            if c == 0:
                break
            if size is not None and len(out) >= size:
                break
            nl, nc = c >> 3, c & 7
            out += r[p:p + nl]
            p += nl
            for _ in range(nc):
                c2 = r[p]
                L = (c2 >> sh) + 3
                off = ((c2 & mask) << 8) | r[p + 1]
                p += 2
                out += r[base + off:base + off + L]
    if size is not None and len(out) != size:
        return None
    return bytes(out), p - st


def qb_enc(r, D, data):
    t, k, mode, y, base, size = qb_params(r, D)
    mask = 0xFF >> y
    maxoff = (mask << 8) | 0xFF
    maxL = (1 << k) + 2 if mode != 'A' else (1 << k) + 2
    if mode == 'A':
        maxL = ((0x7F >> (7 - k)) if k <= 7 else 0x7F) + 3
    data = bytes(data)
    if size is not None and len(data) != size:
        raise ValueError('розмір даних має бути %d байтів' % size)
    win = bytes(r[base:base + maxoff + maxL])
    idx = {}
    for i in range(len(win) - 2):
        idx.setdefault(win[i:i + 3], []).append(i)
    n = len(data)
    best_m = [None] * n
    for i in range(n - 2):
        bl = 0
        bo = 0
        for j in idx.get(data[i:i + 3], ()):
            if j > maxoff:
                break
            L = 3
            while L < maxL and i + L < n and j + L < len(win) and win[j + L] == data[i + L]:
                L += 1
            if L > bl:
                bl, bo = L, j
        if bl >= 3:
            best_m[i] = (bl, bo)
    INF = 1 << 30
    # стоимость в 1/8 байта
    lit = 9 if mode == 'F' else 8
    cp = 17 if mode == 'F' else 16
    cost = [INF] * (n + 1)
    cost[n] = 0
    how = [None] * (n + 1)
    for i in range(n - 1, -1, -1):
        cost[i] = lit + cost[i + 1] + (8 if mode == 'A' else 0)
        how[i] = ('l', 1)
        if mode == 'A':
            for L in range(2, min(128, n - i) + 1):
                v = 8 + 8 * L + cost[i + L]
                if v < cost[i]:
                    cost[i] = v
                    how[i] = ('l', L)
        m = best_m[i]
        if m:
            for L in range(3, m[0] + 1):
                v = cp + cost[i + L]
                if v < cost[i]:
                    cost[i] = v
                    how[i] = ('c', L, m[1])
    toks = []
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'l':
            toks.append(('l', data[i:i + h[1]]))
            i += h[1]
        else:
            toks.append(('c', h[1], h[2]))
            i += h[1]
    out = bytearray()
    if t in (3, 4):
        out += struct.pack('<H', n)

    def cbytes(L, off):
        if mode == 'A':
            c = (((L - 3) << (8 - k)) >> 1) | (off >> 8)
        else:
            c = ((L - 3) << (8 - k)) | (off >> 8)
        return bytes([c & 0xFF, off & 0xFF])
    if mode == 'A':
        for tk in toks:
            if tk[0] == 'l':
                d = tk[1]
                for q in range(0, len(d), 128):
                    ch = d[q:q + 128]
                    out.append(0x80 | (len(ch) - 1))
                    out += ch
            else:
                out += cbytes(tk[1], tk[2])
    elif mode == 'F':
        flat = []
        for tk in toks:
            if tk[0] == 'l':
                flat += [('l', bytes([b])) for b in tk[1]]
            else:
                flat.append(tk)
        for q in range(0, len(flat), 8):
            grp = flat[q:q + 8]
            fl = 0
            body = bytearray()
            for b, tk in enumerate(grp):
                if tk[0] == 'l':
                    fl |= 0x80 >> b
                    body += tk[1]
                else:
                    body += cbytes(tk[1], tk[2])
            out.append(fl)
            out += body
    else:
        q = 0
        while q < len(toks):
            lits = bytearray()
            while q < len(toks) and toks[q][0] == 'l' and len(lits) + len(toks[q][1]) <= 31:
                lits += toks[q][1]
                q += 1
            if q < len(toks) and toks[q][0] == 'l' and len(lits) < 31:
                ch = toks[q][1]
                take = 31 - len(lits)
                lits += ch[:take]
                toks[q] = ('l', ch[take:])
            cps = []
            while q < len(toks) and toks[q][0] == 'c' and len(cps) < 7:
                cps.append(toks[q])
                q += 1
            out.append((len(lits) << 3) | len(cps))
            out += lits
            for tk in cps:
                out += cbytes(tk[1], tk[2])
        out.append(0)
    return bytes(out)


_TO_TABS = ((0x128000, 0x125FF5), (0x1F8003, 0x208002), (0x11C1B5, 0x126FED))
_TO_ACHAIN = (0x2D00DB, 0x1120DF)
_TO_ASINGLE = (0xEB929, 0xED834, 0x20AACD)


def to_detect(r):
    return len(r) == 0x300000 and bytes(r[0x7FC0:0x7FCC]) == b'Tactics Ogre' and \
        all(r[D] == t for D, t in ((0x125FF5, 1), (0x208002, 1), (0x126FED, 1)))


def to_scan(rom):
    r = bytes(rom)
    if not to_detect(r):
        return []
    out = []
    used = []
    # кодек A
    seen = set()
    todo = list(_TO_ACHAIN)
    while todo:
        p = todo.pop()
        while p < len(r) and p not in seen:
            x = qa_dec(r, p)
            if not x or x[1] < 3 or len(x[0]) < 16:
                break
            seen.add(p)
            out.append([p, len(x[0]), x[1], 'toqa', {}])
            sg = qa_segments(r, p)
            for a, b in sg[:-1]:
                todo.append(b)          # у проміжку до наступного банку можуть бути інші потоки
            p += x[1]
    for p in _TO_ASINGLE:
        x = qa_dec(r, p)
        if x and p not in seen:
            out.append([p, len(x[0]), x[1], 'toqa', {}])
    used = sorted((e[0], e[0] + e[2]) for e in out)
    # кодек B: таблиці
    for st, D in _TO_TABS:
        items = {}
        i = 0
        while True:
            p = st + 3 * i
            a = int.from_bytes(r[p:p + 3], 'little')
            o = _lo2off(a) if a >> 16 >= 0x80 else None
            if o is None or o >= len(r):
                break
            x = qb_dec(r, D, o)
            if not x or not 16 <= len(x[0]) <= 0x8000:
                break
            items.setdefault(o, (len(x[0]), x[1]))
            i += 1
        offs = sorted(items)
        grp = []
        for o in offs:
            if grp and (o > grp[-1][0] + grp[-1][2] + 1 or len(grp) >= 64):
                out.append(_qb_group(D, grp))
                grp = []
            grp.append((o, items[o][0], items[o][1]))
        if grp:
            out.append(_qb_group(D, grp))
    out.sort(key=lambda e: e[0])
    res = []
    last = -1
    for e in out:
        if e[0] < last:
            continue
        res.append(e)
        last = e[0] + e[2]
    return res


def _qb_group(D, grp):
    o0 = grp[0][0]
    end = grp[-1][0] + grp[-1][2]
    return [o0, sum(g[1] for g in grp), end - o0, 'toqb',
            {'D': D, 'items': tuple((g[0], g[1]) for g in grp)}]


def qb_group_dec(r, e):
    m = e[4]
    out = bytearray()
    for o, n in m['items']:
        x = qb_dec(r, m['D'], o)
        if not x or len(x[0]) != n:
            return None
        out += x[0]
    return bytes(out), e[2]


def qb_group_pack(rom, e, data):
    r = bytes(rom)
    m = e[4]
    D = m['D']
    items = m['items']
    if len(data) != sum(n for o, n in items):
        raise ValueError('розмір даних має лишитися %d байтів' % sum(n for o, n in items))
    o0 = e[0]
    blob = bytearray(r[o0:o0 + e[2]])
    pos = 0
    for k, (o, n) in enumerate(items):
        part = bytes(data[pos:pos + n])
        pos += n
        x = qb_dec(r, D, o)
        if x and x[0] == part:
            continue
        slot = (items[k + 1][0] if k + 1 < len(items) else o0 + e[2]) - o
        enc = qb_enc(r, D, part)
        y = qb_dec(enc + bytes(8), 0, 0) if False else None
        if len(enc) > slot:
            raise ValueError('кадр за адресою 0x%X після змін займає %d байтів, а місця лише %d — спростіть малюнок'
                             % (o, len(enc), slot))
        blob[o - o0:o - o0 + len(enc)] = enc
    return bytes(blob)


class TOAFmt(Fmt):
    """Кодек A: лише на місці."""

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'потоки лежать впритул один до одного, а посилання на них — у різних таблицях і коді'

    def in_place_err(self, dlg):
        return 'цей блок можна лише замінити на місці.'

    def pack_for(self, rom, e, data):
        x = qa_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return qa_layout(bytes(data), bytes(rom), e[0], e[0] + e[2])[0]

    def reprobe(self, app, e):
        x = qa_dec(bytes(app.rom), e[0])
        return [e[0], len(x[0]), e[2], 'toqa', {}] if x else None


class TOBFmt(Fmt):
    """Кодек B: група кадрів, кожен кадр лишається на своєму місці."""

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'кадри посилаються на спільний словник і лишаються на своїх місцях'

    def in_place_err(self, dlg):
        return 'групу кадрів можна лише замінити на місці.'

    def meta_lines(self, app, e):
        return ['група з %d кадрів, словник 0x%X' % (len(e[4]['items']), e[4]['D'])]

    def pack_for(self, rom, e, data):
        x = qb_group_dec(bytes(rom), e)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return qb_group_pack(rom, e, data)

    def reprobe(self, app, e):
        x = qb_group_dec(bytes(app.rom), e)
        return [e[0], len(x[0]), e[2], 'toqb', e[4]] if x else None


def detect(rom, platform):
    return platform == 'snes' and to_detect(bytes(rom))


def scan_tables(rom, platform):
    return to_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'toqa':
        return qa_dec(bytes(rom), e[0])
    return qb_group_dec(bytes(rom), e)


def pack(data, kind, meta):
    raise ValueError('блоки Tactics Ogre пакуються лише на місці')


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'toqa': TOAFmt, 'toqb': TOBFmt}
