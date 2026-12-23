# -*- coding: utf-8 -*-
"""Плагін Rozpack. Disney Interactive: бітовий LZ (Gargoyles, Mega Drive); LZSS бітами (Maui Mallard, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Disney Interactive (Gargoyles, Maui Mallard)'
PLATFORMS = ('md',)
ORDER = 79
FORMATS = {'dglz': 'Disney bit LZ (Gargoyles)', 'dmlz': 'Disney LZSS бітами (Maui Mallard)'}


# =====================================================================
#  Gargoyles (Mega Drive): потік бітів зі слів (старший біт першим), без заголовка.
#    0 + 8 біт — байт як є;
#    1 + довжина: 0 → 2; 1 + 2 біти x≠0 → 2+x; 1 00 + 4 біти x≠0 → 5+x; 1 00 0000 + 8 біт x≠0 → 20+x;
#      x = 0 у 8 бітах — кінець;
#    далі відстань: 2 біти класу + 5/7/9/10 біт (1…32, 33…160, 161…672, 673…1696).
#  Блоки: описи рівнів (таблиця вказівників, поля, що їх гра копіює в змінні джерел), LEA адреса,A0 перед
#  викликом розпаковувача і MOVE.L #адреса у ті самі змінні. Блок можна переносити — Rozpack перепише ці вказівники.
# =====================================================================
_DG_SIG = _re.compile(rb'\x7e\x00\x76\x00\x60\x0a\x7c\x08\x61\x00\x00\x92\x12\xc1\x52\x83\x51\xcf\x00\x08'
                      rb'\x32\x18\x48\x41\x7e\x0f', _re.S)


def dg_decode(r, o, maxo=0x10000):
    """(дані, довжина блоку) або None."""
    if o & 1 or o < 0 or o + 2 > len(r):
        return None
    L_ = len(r)
    st = [o, 0, 0]                       # позиція, поточне слово, бітів лишилося

    def bits(k):
        v = 0
        q, cur, nb = st
        for _ in range(k):
            if not nb:
                if q + 2 > L_:
                    raise IndexError
                cur = r[q] << 8 | r[q + 1]
                q += 2
                nb = 16
            nb -= 1
            v = v << 1 | (cur >> nb) & 1
        st[0], st[1], st[2] = q, cur, nb
        return v
    out = bytearray()
    try:
        while True:
            if not bits(1):
                out.append(bits(8))
            else:
                if not bits(1):
                    n = 2
                else:
                    x = bits(2)
                    if x:
                        n = 2 + x
                    else:
                        x = bits(4)
                        if x:
                            n = 5 + x
                        else:
                            x = bits(8)
                            if not x:
                                break
                            n = 0x14 + x
                c = bits(2)
                d = bits((5, 7, 9, 10)[c]) + (1, 0x21, 0xA1, 0x2A1)[c]
                if d > len(out):
                    return None
                for _ in range(n):
                    out.append(out[-d])
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    return bytes(out), st[0] - o


_DB = (7, 9, 11, 12)


def _dcls(d):
    return 0 if d <= 32 else 1 if d <= 160 else 2 if d <= 672 else 3


def _lbits(L):
    return 1 if L == 2 else 3 if L <= 5 else 7 if L <= 20 else 15


def dg_encode(data):
    data = bytes(data)
    n = len(data)
    if not 1 <= n <= 0x10000:
        raise ValueError('Розмір даних має бути від 1 до 65 536 байтів.')
    heads = {}
    best = [None] * n
    for i in range(n):
        if i + 2 > n:
            continue
        key = data[i:i + 2]
        lst = heads.get(key)
        if lst:
            lim = min(275, n - i)
            per = [0, 0, 0, 0]
            pd = [0, 0, 0, 0]
            cnt = 0
            for s0 in reversed(lst):
                d = i - s0
                if d > 1696:
                    break
                c = _dcls(d)
                cnt += 1
                if per[c] < lim:
                    L = 2
                    while L < lim and data[s0 + L] == data[i + L]:
                        L += 1
                    if L > per[c]:
                        per[c], pd[c] = L, d
                if cnt > 1024 or per[0] == lim:
                    break
            best[i] = [(c, per[c], pd[c]) for c in range(4) if per[c] >= 2]
            lst.append(i)
        else:
            heads[key] = [i]
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 16
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = None
        for cl, Lm, d in best[i] or ():
            db = 1 + _DB[cl]
            for L in range(2, Lm + 1):
                v = db + _lbits(L) + cost[i + L]
                if v < c:
                    c, h = v, (L, d, cl)
        cost[i] = c
        how[i] = h
    bits = []

    def put(v, k):
        for t in range(k - 1, -1, -1):
            bits.append((v >> t) & 1)
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            put(data[i], 9)               # 0 + байт
            i += 1
            continue
        L, d, cl = h
        put(1, 1)
        if L == 2:
            put(0, 1)
        elif L <= 5:
            put(1, 1)
            put(L - 2, 2)
        elif L <= 20:
            put(1 << 6 | L - 5, 7)        # 1 00 xxxx
        else:
            put(1 << 14 | L - 0x14, 15)   # 1 00 0000 xxxxxxxx
        put(cl, 2)
        put(d - (1, 0x21, 0xA1, 0x2A1)[cl], (5, 7, 9, 10)[cl])
        i += L
    put(0b11 << 14, 16)                  # кінець: 1 1 00 0000 00000000
    while len(bits) % 16:
        bits.append(0)
    out = bytearray()
    for k in range(0, len(bits), 8):
        b = 0
        for t in bits[k:k + 8]:
            b = b << 1 | t
        out.append(b)
    return bytes(out)


def _calltarget(r, i):
    if i + 6 > len(r):
        return None
    w = r[i] << 8 | r[i + 1]
    if w in (0x4EBA, 0x6100, 0x6000, 0x4EFA):
        return i + 2 + struct.unpack('>h', r[i + 2:i + 4])[0]
    if w in (0x4EB9, 0x4EF9):
        return int.from_bytes(r[i + 2:i + 6], 'big')
    if r[i] in (0x61, 0x60) and r[i + 1]:
        return i + 2 + struct.unpack('b', r[i + 1:i + 2])[0]
    return None


def dg_scan(rom):
    r = bytes(rom)
    m = _DG_SIG.search(r)
    if not m:
        return []
    dec_at = m.start()
    # обгортки: LEA буфер,A1 / JSR розпаковувач
    targets = {dec_at}
    for q in _re.finditer(rb'\x43\xf9(?:\x00\xff|\xff\xff)..', r, _re.S):
        j = q.end() + (4 if r[q.end():q.end() + 2] == b'\x2f\x06' else 0)
        if _calltarget(r, j) == dec_at:
            targets.add(q.start())
    found = {}

    def add(a, p):
        if not 0x200 <= a < len(r):
            return
        if a in found:
            found[a][1].add(p)
            return
        x = dg_decode(r, a)
        if x and len(x[0]) >= 16:
            found[a] = (x, {p})
    for q in _re.finditer(rb'\x41\xf9(....)', r, _re.S):
        if q.start() & 1:
            continue
        j = q.end()
        for _ in range(3):
            t = _calltarget(r, j)
            if t in targets:
                add(int.from_bytes(q.group(1), 'big'), q.start() + 2)
                break
            if r[j:j + 2] == b'\x43\xf9':
                j += 6
                continue
            break
    srcs = set(_re.findall(rb'\x20\x79(\xff\xff..)', r[max(0, dec_at - 0x400):dec_at + 0x8000], _re.S))
    for q in _re.finditer(rb'\x23\xfc(....)(\xff\xff..)', r, _re.S):
        if not q.start() & 1 and q.group(2) in srcs:
            add(int.from_bytes(q.group(1), 'big'), q.start() + 2)
    # описи рівнів: таблиця вказівників, поля, які гра копіює в ті самі змінні джерел
    fields = set()
    for q in _re.finditer(rb'\x23\xe8(..)(\xff\xff..)', r, _re.S):
        if q.group(2) in srcs:
            fields.add(int.from_bytes(q.group(1), 'big'))
    for q in _re.finditer(rb'\x23\xd0(\xff\xff..)', r, _re.S):
        if q.group(1) in srcs:
            fields.add(0)
    for q in _re.finditer(rb'\xe5\x40\x41\xf9(....)\x20\x70\x00\x00', r, _re.S):
        t = int.from_bytes(q.group(1), 'big')
        for i in range(128):
            p = int.from_bytes(r[t + 4 * i:t + 4 * i + 4], 'big')
            if not 0x200 <= p < len(r) - 0x60 or p & 1:
                break
            for f in fields:
                add(int.from_bytes(r[p + f:p + f + 4], 'big'), p + f)
    res = []
    end = 0
    for a in sorted(found):
        x, refs = found[a]
        if a < end:
            continue
        res.append([a, len(x[0]), x[1], 'dglz', {'refs': tuple(sorted(refs))}])
        end = a + x[1]
    return res


class DisneyFmt(MDGameBigFmt):
    """Gargoyles: вказівники — у коді й описах рівнів; Rozpack переписує їх при перенесенні."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = dg_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'dglz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = dg_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'dglz', m]]


# =====================================================================
#  Maui Mallard (Mega Drive): потік бітів із 32-бітних слів (старший біт першим), без заголовка.
#    1 + 8 біт — байт як є; 0 + 10 біт відстані (0 — кінець) + 4 біти: копія (x+2) байтів.
#  Розпаковувач читає цілими словами, тож наступний блок часто починається за 2 байти до кінця
#  останнього слова — пакувальник вирівнює потік лише до 16 біт.
#  Адреси — 32-бітні вказівники в описах рівнів: блок можна переносити.
# =====================================================================
_DM_SIG = _re.compile(rb'\x20\x0a\x48\xe7\x7f\xf8\x49\xf9....\x7a\x00\x61\x00..\x65\x20\x7c\x0a', _re.S)


def dm_decode(r, p, maxo=0x20000):
    n = len(r)
    q = p
    buf = 0
    nb = 0
    out = bytearray()

    def get(k):
        nonlocal q, buf, nb
        while nb < k:
            if q + 4 > n:
                raise IndexError
            buf = (buf << 32) | int.from_bytes(r[q:q + 4], 'big')
            q += 4
            nb += 32
        nb -= k
        v = (buf >> nb) & ((1 << k) - 1)
        buf &= (1 << nb) - 1
        return v
    try:
        while True:
            if get(1):
                out.append(get(8))
            else:
                d = get(10)
                if d == 0:
                    used = q - p - (nb // 16) * 2      # невикористані 16-бітні половинки останнього слова
                    return bytes(out), used
                L = get(4) + 2
                if d > len(out):
                    return None
                for _ in range(L):
                    out.append(out[-d])
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def dm_encode(data):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    n = len(d)
    # найдовший збіг (і його відстань) для кожної позиції — у вікні 1023 байти
    ml = [0] * n
    md = [0] * n
    head = {}
    for i in range(n):
        if i + 2 <= n:
            key = d[i:i + 2]
            best = 0
            bd = 0
            for j in reversed(head.get(key, ())):
                if i - j > 1023:
                    break
                L = 2
                while L < 17 and i + L < n and d[j + L] == d[i + L]:
                    L += 1
                if L > best:
                    best, bd = L, i - j
                    if L == 17:
                        break
            ml[i], md[i] = best, bd
            lst = head.setdefault(key, [])
            lst.append(i)
            if len(lst) > 1200:
                del lst[:200]
    # оптимальний розбір: байт — 9 біт, копія — 15 біт
    cost = [0] * (n + 1)
    ch = [0] * n
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        b = 1
        for L in range(2, ml[i] + 1):
            v = cost[i + L] + 15
            if v < c:
                c, b = v, L
        cost[i] = c
        ch[i] = b
    acc = 0
    nb = 0
    out = bytearray()

    def put(v, k):
        nonlocal acc, nb
        acc = (acc << k) | v
        nb += k
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    i = 0
    while i < n:
        L = ch[i]
        if L >= 2:
            put(0, 1)
            put(md[i], 10)
            put(L - 2, 4)
        else:
            put(1, 1)
            put(d[i], 8)
        i += L
    put(0, 11)
    if nb:
        put(0, 8 - nb)
    if len(out) & 1:
        out.append(0)
    return bytes(out)


def dm_scan(rom):
    r = bytes(rom)
    n = len(r)
    if not _DM_SIG.search(r):
        return []
    refs = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, w in enumerate(a):
            if 0x200 <= w < n and not w & 1:
                refs.setdefault(w, []).append(st + 4 * k)
    found = {}
    for p in sorted(refs):
        x = dm_decode(r, p)
        if x and len(x[0]) >= 64 and x[1] < len(x[0]):
            found[p] = [p, len(x[0]), x[1], 'dmlz', {'refs': tuple(refs[p])}]
    res = []
    last = 0
    for p in sorted(found):
        if p < last:
            continue
        res.append(found[p])
        last = p + found[p][2]
    return res


class DMFmt(DisneyFmt):
    """Maui Mallard: вказівники — в описах рівнів; Rozpack переписує їх при перенесенні."""

    def reprobe(self, app, e):
        x = dm_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'dmlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = dm_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'dmlz', m]]



def detect(rom, platform):
    return platform == 'md' and (_DG_SIG.search(bytes(rom)) is not None or _DM_SIG.search(bytes(rom)) is not None)


def scan_tables(rom, platform):
    return dg_scan(rom) + dm_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'dmlz':
        return dm_decode(rom, e[0])
    return dg_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'dmlz':
        return dm_encode(data)
    return dg_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = dm_decode(rom, off) if kind == 'dmlz' else dg_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'dglz': DisneyFmt, 'dmlz': DMFmt}
