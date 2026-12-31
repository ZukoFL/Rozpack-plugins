# -*- coding: utf-8 -*-
"""Плагін Rozpack. Rare: Donkey Kong Country 1–3 і Battletoads & Double Dragon (SNES), Battletoads і карти DKC (GB/GBC),
тайли рівнів Perfect Dark (GBC).

Також The Amazing Spider-Man (GB) — колишній spiderman_gb.py.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Rare'
PLATFORMS = ('snes', 'gb')
ORDER = 30
FORMATS = {'rare': 'Rare 1 (SNES)', 'rare2': 'Rare 2 (SNES)', 'btdd': 'Rare 3 (SNES)', 'btgb': 'Rare (GB)', 'btlv': 'Rare: карти рівнів (GB)', 'dkcm': 'Rare RLE/LZ карт (GBC)', 'dkl2': 'Rare Хаффман (Donkey Kong Land 2)', 'rki': 'Rare KI (тетради)', 'pdlv': 'Rare: тайли рівнів Perfect Dark (GBC)', 'kigb': 'Rare: Killer Instinct (GB)'}


# =====================================================================
#  SNES: Rare (Donkey Kong Country, HiROM). На початку блоку — словник із 64 пар
#  байтів (128 байт), далі команди: 00 — кінець; 01–3F — стільки байтів як є;
#  40|n — байт × n; 80|n + 16-біт адреса — копія n байтів з уже розпакованого;
#  C0|i — пара байтів №i зі словника. Розпаковується в $7E:79FC (не більше 34 КБ).
# =====================================================================
_RARE_SIG = _re.compile(rb'\x29\xc0\xf0.\xc9\x80\xf0.\xc9\xc0\xf0.\xc9\x40\xf0', _re.S)

_RARE_ENTRY = _re.compile(rb'\x20(..)\x6b\xc2\x30\x8b\xe2\x20\x48\xab\xa2\x00\x00\x86.\x84.', _re.S)

RARE_MAX_OUT = 0x10000 - 0x79FC

def rare_decompress(rom, src, max_out=0x10000):
    """Повертає (дані, стиснений_розмір) або None."""
    n = len(rom)
    if src + 0x81 > n:
        return None
    dic = rom[src:src + 0x80]
    p = src + 0x80
    out = bytearray()
    try:
        while True:
            c = rom[p]
            p += 1
            if c == 0:
                break
            k = c & 0x3F
            t = c & 0xC0
            if t == 0:
                if p + c > n:
                    return None
                out += rom[p:p + c]
                p += c
            elif t == 0x40:
                if not k:
                    return None
                out += bytes((rom[p],)) * k
                p += 1
            elif t == 0x80:
                a = rom[p] | (rom[p + 1] << 8)
                p += 2
                if not k or a >= len(out):
                    return None
                for i in range(k):
                    out.append(out[a + i])
            else:
                out += dic[2 * k:2 * k + 2]
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), p - src

def rare_compress(data):
    data = bytes(data)
    n = len(data)
    if n > RARE_MAX_OUT:
        raise ValueError('Розпаковані дані довші за %d байт — у буфер гри вони не помістяться.' % RARE_MAX_OUT)
    # словник: 64 найчастіші пари байтів
    cnt = _Counter(data[i:i + 2] for i in range(n - 1))
    dic = [w for w, _c in cnt.most_common(64)]
    dic += [b'\0\0'] * (64 - len(dic))
    dix = {w: i for i, w in enumerate(dic)}
    # збіги: найдовший попередній збіг (адреса абсолютна)
    heads = {}
    best = [(0, 0)] * n
    for i in range(n - 2):
        key = data[i:i + 3]
        lst = heads.setdefault(key, [])
        bl, bs = 0, 0
        lim = min(63, n - i)
        for j in reversed(lst[-32:]):
            k = 3
            while k < lim and data[j + k] == data[i + k]:
                k += 1
            if k > bl:
                bl, bs = k, j
                if k == lim:
                    break
        best[i] = (bl, bs)
        lst.append(i)
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if data[i + 1] == data[i]:
            run[i] = run[i + 1] + 1
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    for i in range(n):
        c0 = cost[i]
        if c0 >= INF:
            continue
        if i + 2 <= n and data[i:i + 2] in dix and c0 + 1 < cost[i + 2]:
            cost[i + 2] = c0 + 1
            how[i + 2] = ('d', i, 2)
        for k in range(2, min(63, run[i]) + 1):
            if c0 + 2 < cost[i + k]:
                cost[i + k] = c0 + 2
                how[i + k] = ('f', i, k)
        bl, bs = best[i]
        for k in range(3, bl + 1):
            if c0 + 3 < cost[i + k]:
                cost[i + k] = c0 + 3
                how[i + k] = ('c', i, k)
        for k in range(1, min(63, n - i) + 1):
            if c0 + 1 + k < cost[i + k]:
                cost[i + k] = c0 + 1 + k
                how[i + k] = ('l', i, k)
    ops = []
    i = n
    while i > 0:
        h = how[i]
        ops.append(h)
        i = h[1]
    out = bytearray(b''.join(dic))
    for t, i, k in reversed(ops):
        if t == 'd':
            out.append(0xC0 | dix[data[i:i + 2]])
        elif t == 'f':
            out += bytes((0x40 | k, data[i]))
        elif t == 'c':
            a = best[i][1]
            out += bytes((0x80 | k, a & 0xFF, a >> 8))
        else:
            out.append(k)
            out += data[i:i + k]
    out.append(0)
    return bytes(out)

def rare_refs(rom):
    """Посилання гри на блоки: (позиція молодшого байта адреси, позиція байта банку, зсув блоку)."""
    if not snes_is_hirom(rom) or not _RARE_SIG.search(rom):
        return []
    hdr = snes_copier_header(rom)
    n = len(rom)
    refs = []
    for me in _RARE_ENTRY.finditer(rom):
        wrap = me.start()
        cb = ((wrap - hdr) >> 16) & 0x3F
        lohi = bytes(((wrap - hdr) & 0xFF, ((wrap - hdr) >> 8) & 0xFF))
        for mj in _re.finditer(b'\x22' + _re.escape(lohi) + b'[' + bytes((cb,)) + bytes((cb | 0x40,)) + bytes((cb | 0x80,)) + bytes((cb | 0xC0,)) + b']', rom):
            j = mj.start()
            # LDY #адреса / LDA #банк / JSL
            if j >= 6 and rom[j - 6] == 0xA0 and rom[j - 3] == 0xA9 and rom[j - 1] == 0:
                o = hdr + ((rom[j - 2] & 0x3F) << 16) + (rom[j - 5] | (rom[j - 4] << 8))
                refs.append((j - 5, j - 2, o))
            # LDY табл+1,X / LDA табл,X / AND #$FF / PHX / JSL — списки записів по 7 байт
            if j >= 10 and rom[j - 10] == 0xBC and rom[j - 7] == 0xBD and rom[j - 4:j] == b'\x29\xff\x00\xda':
                t_addr = rom[j - 6] | (rom[j - 5] << 8)
                tab = hdr + (((j - hdr) >> 16) << 16) + t_addr
                first = None
                k = 0
                while k < 256 and tab + 2 * k + 2 <= n:
                    w = rom[tab + 2 * k] | (rom[tab + 2 * k + 1] << 8)
                    if first is None or w < first:
                        first = w
                    if 2 * k + 2 >= first:
                        break
                    k += 1
                lists = sorted({rom[tab + 2 * i] | (rom[tab + 2 * i + 1] << 8) for i in range(first // 2)})
                for lst in lists:
                    x = tab + lst
                    for _ in range(64):
                        if x + 7 > n or rom[x] == 0:
                            break
                        if rom[x + 4] & 0x80:
                            o = hdr + ((rom[x] & 0x3F) << 16) + (rom[x + 1] | (rom[x + 2] << 8))
                            refs.append((x + 1, x, o))
                        x += 7
    return refs

def rare_scan(rom):
    res = {}
    for _lo, _bk, o in rare_refs(rom):
        if o in res:
            continue
        r = rare_decompress(rom, o, RARE_MAX_OUT)
        if r and len(r[0]) >= 32:
            res[o] = [o, len(r[0]), r[1], 'rare', None]
    return sorted(res.values(), key=lambda e: e[0])

# =====================================================================
#  SNES: Rare (Donkey Kong Country 2). Заголовок 0x27 байт: [0], байти заповнення ×2,
#  окремі байти ×2, слово, таблиця 16 слів; далі потік півбайтів (команда + аргументи):
#  літерали, заповнення, слова із заголовка, копії (4 види відстаней), повтор байта/слова.
#  Посилання: списки записів по 7 байт (банк, адреса, VRAM|$8000, розмір),
#  LDX #адреса / LDY #банк у коді, таблиці 24-бітних вказівників.
# =====================================================================
_RARE2_SIG = _re.compile(rb'\x9f\x00\x21\x7e\x18\x69\x10\x29\xf0')

RARE2_MAX_OUT = 0x10000

def rare2_decompress(rom, off, max_out=RARE2_MAX_OUT):
    """Rare (DKC2): заголовок 0x27 байт, далі потік півбайтів. Повертає (дані, стиснений_розмір) або None."""
    n = len(rom)
    if off + 0x28 > n:
        return None
    b52, b53, b56, b57 = rom[off + 1], rom[off + 2], rom[off + 3], rom[off + 4]
    w54 = rom[off + 5:off + 7]
    tab = rom[off + 7:off + 0x27]
    pos = (off + 0x27) * 2          # позиція в півбайтах
    lim = n * 2
    out = bytearray()

    def nib():
        nonlocal pos
        if pos >= lim:
            raise IndexError
        b = rom[pos >> 1]
        v = (b >> 4) if not pos & 1 else (b & 15)
        pos += 1
        return v

    def byte():
        return (nib() << 4) | nib()
    try:
        while True:
            c = nib()
            if c == 0:
                k = nib()
                if k == 0:
                    break
                for _ in range(k):
                    out.append(byte())
            elif c == 1:
                out.append(byte())
            elif c == 2:
                out.append(byte()); out.append(byte())
            elif c == 3:
                k = nib() + 3
                out += bytes((byte(),)) * k
            elif c == 4:
                out += bytes((b52,)) * (nib() + 3)
            elif c == 5:
                out += bytes((b53,)) * (nib() + 3)
            elif c == 6:
                out += w54
            elif c == 7:
                out.append(b56)
            elif c == 8:
                out.append(b57)
            elif c in (9, 10, 11, 12):
                if c == 9:
                    k = 2
                    d = nib() + 2
                elif c == 10:
                    k = nib() + 3
                    d = k + byte()
                elif c == 11:
                    k = nib() + 3
                    d = ((nib() << 8) | byte()) + 0x103
                else:
                    k = nib() + 3
                    d = (byte() << 8) | byte()
                if d == 0 or d > len(out):
                    return None
                s = len(out) - d
                for i in range(k):
                    out.append(out[s + i])
            elif c == 13:
                if not out:
                    return None
                out.append(out[-1])
            elif c == 14:
                if len(out) < 2:
                    return None
                out += out[-2:]
            else:
                i = nib()
                out += tab[i * 2:i * 2 + 2]
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), (pos + 1) // 2 - off

def _rare2_header(data):
    n = len(data)
    runs = _Counter()
    i = 0
    while i < n:
        j = i
        while j < n and data[j] == data[i]:
            j += 1
        if j - i >= 3:
            runs[data[i]] += j - i
        i = j
    fills = [b for b, _ in runs.most_common(2)] + [0, 0xFF]
    b52, b53 = fills[0], next(b for b in fills[1:] if b != fills[0])
    singles = _Counter(data)
    sg = [b for b, _ in singles.most_common(2)] + [0, 1]
    b56, b57 = sg[0], next(b for b in sg[1:] if b != sg[0])
    words = _Counter(bytes(data[k:k + 2]) for k in range(0, n - 1))
    top = [w for w, _ in words.most_common(17)]
    while len(top) < 17:
        top.append(bytes((len(top), 0)))
    w54 = top[0]
    tab = b''.join(top[1:17])
    return bytes((0, b52, b53, b56, b57)) + w54 + tab

def rare2_compress(data):
    data = bytes(data)
    n = len(data)
    hdr = _rare2_header(data)
    b52, b53, b56, b57 = hdr[1], hdr[2], hdr[3], hdr[4]
    w54 = hdr[5:7]
    tabw = {hdr[7 + 2 * i:9 + 2 * i]: i for i in range(15, -1, -1)}
    INF = 1 << 60
    cost = [INF] * (n + 1)
    choice = [None] * (n + 1)
    cost[0] = 0
    head = {}
    prev = [-1] * n
    # пошук збігів (по 3 байти)
    def cands(i):
        res = []
        if i + 3 > n:
            return res
        j = head.get(data[i:i + 3], -1)
        tries = 0
        lim = min(18, n - i)
        while j >= 0 and tries < 48:
            d = i - j
            if d > 0xFFFF:
                break
            l = 3
            while l < lim and data[j + l] == data[i + l]:
                l += 1
            res.append((d, l))
            j = prev[j]
            tries += 1
        return res
    for i in range(n):
        c0 = cost[i]
        if c0 < INF:
            def relax(k, c, ch):
                if cost[i + k] > c0 + c:
                    cost[i + k] = c0 + c
                    choice[i + k] = (k, ch)
            b = data[i]
            # літерали
            relax(1, 3, ('L', 1))
            if i + 2 <= n:
                relax(2, 5, ('L', 2))
            for k in range(3, min(15, n - i) + 1):
                relax(k, 2 + 2 * k, ('L', k))
            # однобайтові/двобайтові скорочення
            if b == b56:
                relax(1, 1, ('7',))
            elif b == b57:
                relax(1, 1, ('8',))
            if i >= 1 and data[i - 1] == b:
                relax(1, 1, ('13',))
            if i + 2 <= n:
                w = data[i:i + 2]
                if w == w54:
                    relax(2, 1, ('6',))
                if i >= 2 and data[i - 2:i] == w:
                    relax(2, 1, ('14',))
                t = tabw.get(w)
                if t is not None:
                    relax(2, 2, ('15', t))
                for d in range(2, min(17, i) + 1):
                    if data[i - d:i - d + 2] == w:
                        relax(2, 2, ('9', d))
                        break
            # заповнення
            r = 1
            while r < 18 and i + r < n and data[i + r] == b:
                r += 1
            if r >= 3:
                fc = 2 if b in (b52, b53) else 4
                tag = '4' if b == b52 else '5' if b == b53 else '3'
                for k in range(3, r + 1):
                    relax(k, fc, (tag, b))
            # копії
            for d, l in cands(i):
                for k in range(3, l + 1):
                    if 0 <= d - k <= 255:
                        c = 4
                    elif 0x103 <= d <= 0x103 + 0xFFF:
                        c = 5
                    else:
                        c = 6
                    relax(k, c, ('C', d))
        if i + 3 <= n:
            key = data[i:i + 3]
            prev[i] = head.get(key, -1)
            head[key] = i
    # відновлення
    ops = []
    i = n
    while i > 0:
        k, ch = choice[i]
        ops.append((i, ch))
        i -= k
    ops.reverse()
    nib = []
    pos = 0
    for end, ch in ops:
        k = end - pos
        t = ch[0]
        if t == 'L':
            if k == 1:
                nib += [1] + _bn(data[pos])
            elif k == 2:
                nib += [2] + _bn(data[pos]) + _bn(data[pos + 1])
            else:
                nib += [0, k]
                for x in data[pos:end]:
                    nib += _bn(x)
        elif t in ('7', '8', '13', '6', '14'):
            nib.append(int(t))
        elif t == '15':
            nib += [15, ch[1]]
        elif t == '9':
            nib += [9, ch[1] - 2]
        elif t in ('3', '4', '5'):
            nib += [int(t), k - 3]
            if t == '3':
                nib += _bn(ch[1])
        else:
            d = ch[1]
            if 0 <= d - k <= 255:
                nib += [10, k - 3] + _bn(d - k)
            elif 0x103 <= d <= 0x103 + 0xFFF:
                v = d - 0x103
                nib += [11, k - 3, v >> 8] + _bn(v & 0xFF)
            else:
                nib += [12, k - 3] + _bn(d >> 8) + _bn(d & 0xFF)
        pos = end
    nib += [0, 0]
    if len(nib) & 1:
        nib.append(0)
    body = bytes((nib[k] << 4) | nib[k + 1] for k in range(0, len(nib), 2))
    return hdr + body

def _bn(x):
    return [x >> 4, x & 15]

_RARE2_CACHE = [None, None]

def _rare2_refs4(rom):
    """[(позиція молодшого байта, позиція байта банку, зсув блоку, вид)];
    вид: L — список за індексом, R — запис із 7 байт, B — таблиця DKC3, C — код, T — таблиця вказівників."""
    if not snes_is_hirom(rom) or not _RARE2_SIG.search(rom):
        return []
    key = (len(rom), zlib.crc32(rom))
    if _RARE2_CACHE[0] == key:
        return list(_RARE2_CACHE[1])
    out = _rare2_refs4_(rom)
    _RARE2_CACHE[:] = [key, out]
    return list(out)

def _rare2_refs4_(rom):
    hdr = snes_copier_header(rom)
    n = len(rom)
    out = []

    def tgt(bk, lo, hi):
        if (bk & 0x7F) < 0x40 or bk in (0x7E, 0x7F):
            return None
        o = hdr + ((bk & 0x3F) << 16) + (lo | (hi << 8))
        return o if o + 0x28 <= n and rom[o] == 0 else None
    memo = {}

    def ok(o, m16=False):
        if o not in memo:
            r = rare2_decompress(rom, o)
            memo[o] = len(r[0]) if r else -1
        u = memo[o]
        return u >= 128 and u % 16 == 0 if m16 else u >= 32
    # PEA банк / LDX табл,Y / LDA табл,X — індекс списків
    for m in _re.finditer(rb'\xf4.(.)\xab\xab\x0a\xa8\xbe(..)\xe2\x20\xbd\2\xf0', rom, _re.S):
        db = m.group(1)[0]
        tab = hdr + ((db & 0x3F) << 16) + (m.group(2)[0] | (m.group(2)[1] << 8))
        first = None
        k = 0
        while k < 1024 and tab + 2 * k + 2 <= n:
            w = rom[tab + 2 * k] | (rom[tab + 2 * k + 1] << 8)
            if first is None or w < first:
                first = w
            if 2 * k + 2 >= first:
                break
            k += 1
        for lst in sorted({rom[tab + 2 * i] | (rom[tab + 2 * i + 1] << 8) for i in range((first or 0) // 2)}):
            x = tab + lst
            for _ in range(64):
                if x + 7 > n or rom[x] == 0:
                    break
                if rom[x + 4] & 0x80:
                    o = tgt(rom[x], rom[x + 1], rom[x + 2])
                    if o is not None and ok(o):
                        out.append((x + 1, x, o, 'L'))
                x += 7
    # записи по 7 байт: банк (00–3F, 40–7D або C0–FF), адреса, VRAM | $8000, розмір
    # (DKC3 тримає їх без індексу) — розмір має збігатися з розпакованим або сусідній запис теж такий
    def rec(q):
        if q < hdr or q + 7 > n or not rom[q + 4] & 0x80:
            return None
        bk = rom[q]
        if bk >= 0x40 and (bk & 0x7F) < 0x40:
            return None
        o = tgt(bk if bk >= 0x40 else bk | 0xC0, rom[q + 1], rom[q + 2])
        if o is None:
            return None
        sz = rom[q + 5] | (rom[q + 6] << 8)
        if sz < 128:
            return None
        ok(o)
        u = memo[o]
        if 128 <= u <= sz <= u + 0x800:
            return o, sz == u
        return None
    seen_l = {x[0] for x in out}
    for q in range(hdr, n - 7):
        if rom[q + 4] & 0x80:
            x = rec(q)
            if x and (x[1] or rec(q - 7) or rec(q + 7)) and q + 1 not in seen_l:
                out.append((q + 1, q, x[0], 'R'))
    # вказівник + 2 байти посилання; наступний запис — [номер, 00, 00, те саме посилання] (DKC3, банк $BC)
    for m in _re.finditer(rb'(?=..[\x40-\x7d\xc0-\xff]..[\x00-\x3f]\x00\x00)', rom, _re.S):
        q = m.start()
        if q + 10 > n or rom[q + 8:q + 10] != rom[q + 3:q + 5] or rom[q + 5] != 1:
            continue
        o = tgt(rom[q + 2], rom[q], rom[q + 1])
        if o is not None and ok(o) and memo[o] >= 128:
            out.append((q, q + 2, o, 'B'))
    # LDX #адреса / LDY #банк
    for m in _re.finditer(rb'\xa2(..)\xa0(.)\x00', rom, _re.S):
        o = tgt(m.group(2)[0], m.group(1)[0], m.group(1)[1])
        if o is not None and ok(o):
            out.append((m.start() + 1, m.start() + 4, o, 'C'))
    # таблиці 24-бітних вказівників (сусідній запис теж вказує на блок)
    def t3(p):
        if p < 0 or p + 3 > n or (rom[p + 2] & 0x7F) < 0x40:
            return None
        return tgt(rom[p + 2], rom[p], rom[p + 1])
    for p in range(hdr, n - 3):
        if (rom[p + 2] & 0x7F) >= 0x40:
            o = t3(p)
            if o is None:
                continue
            # сусідній запис (крок 3 або 6 — у DKC3 між ними трапляються вказівники на інші дані)
            if any(q is not None and ok(q, True) for q in (t3(p - 3), t3(p + 3), t3(p - 6), t3(p + 6))) and ok(o, True):
                out.append((p, p + 2, o, 'T'))
    return out

def rare2_refs(rom):
    return [(lo, bk, o) for lo, bk, o, _k in _rare2_refs4(rom)]

def rare2_scan(rom):
    res = {}
    for _lo, _bk, o, _k in _rare2_refs4(rom):
        if o in res:
            continue
        r = rare2_decompress(rom, o)
        if r:
            res[o] = [o, len(r[0]), r[1], 'rare2', None]
    if not res:
        return []
    hdr = snes_copier_header(rom)
    n = len(rom)

    def good(o, m):
        if o in res or o + 0x28 > n or rom[o]:
            return None
        r = rare2_decompress(rom, o)
        if r and len(r[0]) >= 128 and len(r[0]) % m == 0:
            return [o, len(r[0]), r[1], 'rare2', None]
        return None
    # початки банків
    for o in range(hdr, n, 0x10000):
        e = good(o, 8)
        if e:
            res[o] = e
    # блоки впритул до знайдених (без власних посилань); у DKC3 між ними буває запис із 3 вказівників
    for _ in range(64):
        add = {}
        ends = {e[0] + e[2] for e in res.values()}
        for o in ends:
            e = good(o, 8)
            if not e and o + 9 <= n and all((rom[o + k] & 0x7F) >= 0x40 for k in (2, 5, 8)):
                e = good(o + 9, 8)
            if e:
                add[e[0]] = e
        if not add:
            break
        res.update(add)
    # перекриття: лишаємо блок, на який є посилання (або довший)
    refd = {o for _lo, _bk, o, _k in _rare2_refs4(rom)}
    out = []
    for e in sorted(res.values(), key=lambda e: e[0]):
        if out and e[0] < out[-1][0] + out[-1][2]:
            a = out[-1]
            if (e[0] in refd, e[1]) > (a[0] in refd, a[1]):
                out[-1] = e
            continue
        out.append(e)
    return out

# =====================================================================
#  SNES: Rare (Battletoads & Double Dragon). Перший байт — службовий (E). Байт ≠ E
#  виводиться як є; після E — команда: 00–3F нулі ×n, 40–7F FF ×n, 80–BF пари 00 FF ×n,
#  Dn a b — пара ab ×n, C8+k — k+3 пар «00, байт», C4 x — новий службовий байт,
#  C0 — кінець, Ec/Fc — 7…22 байти з однаковою молодшою/старшою тетрадою, решта тетрад
#  упаковано по дві в байт. Адреси — у записах по 5 байт (адреса VRAM, вказівник).
# =====================================================================
_BT_SIG = _re.compile(rb'\xbd\x00\x00\xe8\xc5(.)\xf0\x05\x97(.)\xc8\x80\xf3', _re.S)

def bt_decompress(rom, off, max_out=0xE000):
    """Повертає (дані, стиснений_розмір) або None."""
    try:
        return _bt_dec(rom, off, max_out)
    except IndexError:
        return None

def _bt_dec(rom, off, max_out):
    p=off; esc=rom[p]; p+=1; out=bytearray(); n_=len(rom)
    while True:
        if p>=n_ or len(out)>max_out: return None
        b=rom[p]; p+=1
        if b!=esc: out.append(b); continue
        c=rom[p]
        if c<0x80:
            n=(c&0x3F) or 256; out+=bytes((0xFF if c&0x40 else 0,))*n; p+=1
        elif c<0xC0:
            n=(c&0x3F) or 256; out+=b'\x00\xff'*n; p+=1
        elif c&0xF0==0xD0:
            n=(c&0xF) or 256; out+=bytes((rom[p+1],rom[p+2]))*n; p+=3
        elif c&0xF0==0xC0:
            if c&0xF8==0xC8:
                n=(c&7)+3; p+=1
                for _ in range(n): out.append(0); out.append(rom[p]); p+=1
            elif c&0xFC==0xC4:
                esc=rom[p+1]; p+=2
            else:
                p+=1; break
        else:
            const=c&0xF; p+=1; n=(rom[p]>>4)+7
            nibs=[rom[p]&0xF]; q=p+1
            while len(nibs)<n:
                nibs.append(rom[q]>>4)
                if len(nibs)<n: nibs.append(rom[q]&0xF)
                q+=1
            p=q if n>1 else p+1
            if c&0xF0==0xE0: out+=bytes(((x<<4)|const)&0xFF for x in nibs)
            else: out+=bytes(((const<<4)|x)&0xFF for x in nibs)
    return bytes(out),p-off

def bt_compress(data):
    data=bytes(data); n=len(data)
    cnt=[0]*256
    for b in data: cnt[b]+=1
    order=sorted(range(256),key=lambda b:(cnt[b],b))
    esc=order[0]; alt=order[1]
    INF=1<<30
    z=[0]*(n+1); f=[0]*(n+1); lo=[0]*(n+1); hi=[0]*(n+1)
    for i in range(n-1,-1,-1):
        z[i]=z[i+1]+1 if data[i]==0 else 0
        f[i]=f[i+1]+1 if data[i]==0xFF else 0
        lo[i]=lo[i+1]+1 if i+1<n and data[i+1]&15==data[i]&15 else 1
        hi[i]=hi[i+1]+1 if i+1<n and data[i+1]>>4==data[i]>>4 else 1
    p0f=[0]*(n+2); pz=[0]*(n+2); pp=[0]*(n+2)
    for i in range(n-2,-1,-1):
        p0f[i]=p0f[i+2]+1 if data[i]==0 and data[i+1]==0xFF else 0
        pz[i]=pz[i+2]+1 if data[i]==0 else 0
        pp[i]=pp[i+2]+1 if (i+3<n and data[i]==data[i+2] and data[i+1]==data[i+3]) else 1
    cost=[INF]*(n+1); how=[None]*(n+1); cost[0]=3  # esc byte + end (2)
    for i in range(n):
        c0=cost[i]
        if c0>=INF: continue
        b=data[i]
        if b!=esc:
            if c0+1<cost[i+1]: cost[i+1]=c0+1; how[i+1]=('l',i,1)
        elif c0+7<cost[i+1]: cost[i+1]=c0+7; how[i+1]=('x',i,1)
        for k in range(1,min(63,z[i])+1):
            if c0+2<cost[i+k]: cost[i+k]=c0+2; how[i+k]=('z',i,k)
        for k in range(1,min(63,f[i])+1):
            if c0+2<cost[i+k]: cost[i+k]=c0+2; how[i+k]=('f',i,k)
        for k in range(1,min(63,p0f[i])+1):
            if c0+2<cost[i+2*k]: cost[i+2*k]=c0+2; how[i+2*k]=('p',i,k)
        if i+1<n:
            for k in range(1,min(15,pp[i])+1):
                if c0+4<cost[i+2*k]: cost[i+2*k]=c0+4; how[i+2*k]=('d',i,k)
        for k in range(3,min(10,pz[i])+1):
            if i+2*k<=n and c0+2+k<cost[i+2*k]: cost[i+2*k]=c0+2+k; how[i+2*k]=('c',i,k)
        for typ,run in (('e',lo),('F',hi)):
            for k in range(7,min(22,run[i])+1):
                c=c0+3+(k-1+1)//2
                if c<cost[i+k]: cost[i+k]=c; how[i+k]=(typ,i,k)
    ops=[]; i=n
    while i>0:
        h=how[i]; ops.append(h); i=h[1]
    out=bytearray((esc,))
    for t,i,k in reversed(ops):
        if t=='l': out.append(data[i])
        elif t=='x': out+=bytes((esc,0xC4,alt,data[i],alt,0xC4,esc))
        elif t=='z': out+=bytes((esc,k))
        elif t=='f': out+=bytes((esc,0x40|k))
        elif t=='p': out+=bytes((esc,0x80|k))
        elif t=='d': out+=bytes((esc,0xD0|k,data[i],data[i+1]))
        elif t=='c': out+=bytes((esc,0xC8|(k-3)))+bytes(data[i+1:i+2*k:2])
        else:
            if t=='e': const=data[i]&15; nib=[x>>4 for x in data[i:i+k]]; out+=bytes((esc,0xE0|const))
            else: const=data[i]>>4; nib=[x&15 for x in data[i:i+k]]; out+=bytes((esc,0xF0|const))
            out.append(((k-7)<<4)|nib[0])
            rest=nib[1:]
            for j in range(0,len(rest),2):
                out.append((rest[j]<<4)|(rest[j+1] if j+1<len(rest) else 0))
    out+=bytes((esc,0xC0))
    return bytes(out)

def bt_probe(rom, off, max_out=0x8000):
    """Швидка перевірка потоку без розпаковування: розпакований розмір або None."""
    try:
        return _bt_probe(rom, off, max_out)
    except IndexError:
        return None

def _bt_probe(rom, off, max_out):
    n = len(rom)
    if off + 2 > n:
        return None
    p = off
    esc = rom[p]
    p += 1
    out = 0
    while out <= max_out:
        q = rom.find(bytes((esc,)), p, min(n, p + max_out - out + 1))    # байти як є — до службового
        if q < 0 or q + 1 >= n:
            return None
        out += q - p
        p = q + 1
        if out > max_out:
            return None
        c = rom[p]
        if c < 0x80:
            out += (c & 0x3F) or 256
            p += 1
        elif c < 0xC0:
            out += 2 * ((c & 0x3F) or 256)
            p += 1
        elif c & 0xF0 == 0xD0:
            out += 2 * ((c & 0xF) or 256)
            p += 3
        elif c & 0xF0 == 0xC0:
            if c & 0xF8 == 0xC8:
                k = (c & 7) + 3
                out += 2 * k
                p += 1 + k
            elif c & 0xFC == 0xC4:
                esc = rom[p + 1]
                p += 2
            else:
                return out
        else:
            k = (rom[p + 1] >> 4) + 7
            out += k
            p += 1 + 1 + k // 2
    return None

def bt_refs(rom):
    """Записи гри (позиція вказівника, зсув блоку) у списках по 5 байт."""
    if snes_is_hirom(rom) or not _BT_SIG.search(rom):
        return []
    n = len(rom)
    hdr = snes_copier_header(rom)
    nb = (n - hdr) // 0x8000
    cache = {}

    def blk(i):
        if i < 0 or i + 3 > n or rom[i + 1] < 0x80 or (rom[i + 2] & 0x7F) >= nb:
            return None
        o = lorom_to_off(rom[i] | (rom[i + 1] << 8) | (rom[i + 2] << 16), hdr)
        if o not in cache:
            ln = bt_probe(rom, o) if o is not None else None
            cache[o] = o if ln and ln >= 32 and not ln & 31 else None
        return cache[o]

    shaped = [m.start() for m in _re.finditer(rb'(?=.[\x80-\xff].)', rom, _re.S)]
    sh = set(shaped)
    refs = []
    for i in shaped:
        if not ((i - 5) in sh or (i + 5) in sh):
            continue
        o = blk(i)
        if o is None:
            continue
        # список: щонайменше три записи підряд із правильними блоками
        k0 = i
        while blk(k0 - 5) is not None:
            k0 -= 5
        k1 = i
        while blk(k1 + 5) is not None:
            k1 += 5
        if (k1 - k0) // 5 + 1 >= 3:
            refs.append((i, o))
    return refs

def bt_scan(rom):
    res = {}
    for _p, o in bt_refs(rom):
        if o not in res:
            r = bt_decompress(rom, o)
            if r:
                res[o] = [o, len(r[0]), r[1], 'btdd', None]
    return sorted(res.values(), key=lambda e: e[0])

# =====================================================================
#  Game Boy Color: RLE/LZ карт рівнів (Donkey Kong Country). Команди до байта 00: 01–7F n v — n разів байт v;
#  80–BF — (c & 3F) байтів як є; C0–FF — копія (c & 3F) байтів з відстані (наступний байт, до 255).
#  Блоки вказані в записах рівнів (банк і три або шість адрес); кожен розпаковується в банк WRAM (4 КБ).
# =====================================================================
_DKCM_SIG = bytes.fromhex('1ab7c813cb7f200b4f1a13220d20fc18ef')

def dkcm_stream(rom, p, lim=0x1000):
    o = bytearray()
    q = p
    try:
        while True:
            a = rom[q]
            q += 1
            if a == 0:
                return bytes(o), q
            if not a & 0x80:
                o += bytes((rom[q],)) * a
                q += 1
            elif not a & 0x40:
                k = a & 0x3F
                if not k:
                    return None
                o += rom[q:q + k]
                q += k
            else:
                k = a & 0x3F
                b = rom[q]
                q += 1
                if not k or not 0 < b <= len(o):
                    return None
                for _ in range(k):
                    o.append(o[-b])
            if len(o) > lim:
                return None
    except IndexError:
        return None

def dkcm_decompress(rom, off):
    r = dkcm_stream(rom, off, 0x2000)
    return (r[0], r[1] - off) if r else None

def dkcm_scan(rom):
    """Записи [адреса, розмір, стиснено, 'dkcm', None] з таблиці рівнів."""
    rom = bytes(rom)
    i = rom.find(_DKCM_SIG)
    if i < 0 or i >= 0x4000:
        return []
    m = _re.search(rb'\x3e(.)\xea\x00\x20\x2a\x47\x2a\x5f\x2a\x57', rom[:0x4000], _re.S)
    if not m:
        return []
    tb = m.group(1)[0]
    lo, hi = tb * 0x4000, (tb + 1) * 0x4000
    if hi > len(rom):
        return []
    memo = {}

    def st(c, a):
        if not 0x4000 <= a < 0x8000:
            return None
        p = c * 0x4000 + a - 0x4000
        if p not in memo:
            r = dkcm_stream(rom, p) if p < len(rom) else None
            memo[p] = (p, r[1] - p) if r and len(r[0]) == 0x1000 and (r[1] - 1) // 0x4000 == p // 0x4000 else None
        return memo[p]

    found = {}
    for i in range(lo, hi - 21):
        c = rom[i + 8]
        if not 0 < c < len(rom) // 0x4000 or not 0x40 <= rom[i + 7] < 0x80:
            continue
        ps = [st(c, rom[i + 9 + 2 * k] | rom[i + 10 + 2 * k] << 8) for k in range(3)]
        if not all(ps):
            continue
        if rom[i + 2] & 2:
            ps2 = [st(c, rom[i + 15 + 2 * k] | rom[i + 16 + 2 * k] << 8) for k in range(3)]
            if not all(ps2):
                continue
            ps += ps2
        for p, cl in ps:
            found[p] = cl
    res = []
    last = 0
    for p in sorted(found):
        if p >= last:
            res.append([p, 0x1000, found[p], 'dkcm', None])
            last = p + found[p]
    return res

def dkcm_compress(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0x1000:
        raise ValueError('Гра розпаковує карту в банк пам\'яті 4 КБ — потрібно від 1 до 4096 байт.')
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    for i in range(n):
        c = cost[i]
        for k in range(1, min(63, n - i) + 1):
            if c + 1 + k < cost[i + k]:
                cost[i + k] = c + 1 + k
                back[i + k] = ('l', k)
        k = 1
        while i + k < n and k < 127 and d[i + k] == d[i]:
            k += 1
        for kk in range(1, k + 1):
            if c + 2 < cost[i + kk]:
                cost[i + kk] = c + 2
                back[i + kk] = ('r', kk)
        best = 0
        for b in range(1, min(255, i) + 1):
            L = 0
            while i + L < n and L < 63 and d[i + L - b] == d[i + L]:
                L += 1
            if L > best:
                for LL in range(best + 1, L + 1):
                    if c + 2 < cost[i + LL]:
                        cost[i + LL] = c + 2
                        back[i + LL] = ('m', LL, b)
                best = L
                if L == 63:
                    break
    toks = []
    i = n
    while i:
        t = back[i]
        toks.append((i - t[1],) + t)
        i -= t[1]
    toks.reverse()
    out = bytearray()
    for t in toks:
        i, kind, L = t[:3]
        if kind == 'l':
            out.append(0x80 | L)
            out += d[i:i + L]
        elif kind == 'r':
            out += bytes((L, d[i]))
        else:
            out += bytes((0xC0 | L, t[3]))
    out.append(0)
    return bytes(out)

# =====================================================================
#  Game Boy: Rare (Battletoads & Double Dragon). Таблиця ресурсів по 5 байтів: [тайлів][адреса][банк | куди lo][куди hi].
#  Тайлів ≠ 0 — Хаффман із фіксованим деревом у банку 0 ($3D00–$3FFF; біти від старшого), тайли по 16 байтів;
#  тайлів = 0 — RLE: [маркер][довжина/16], далі байти, «маркер n» — n нулів. Вставка — лише на місце оригіналу,
#  спосіб (Хаффман чи RLE) Rozpack вибирає сам і записує в таблицю.
# =====================================================================
_BTGB_SIG = bytes.fromhex('5d2efec13b06081804')

_BTGB_MODE = {}

def _btgb_tree(rom):
    t = rom.find(_BTGB_SIG)
    base = 0x3D00 if t >= 0 else 0x3D00
    return bytes(rom[base:base + 0x100]), bytes(rom[base + 0x100:base + 0x200]), bytes(rom[base + 0x200:base + 0x300])

def _btgb_huff(rom, src, cnt, tree):
    t0, t1, fl = tree
    o = bytearray()
    q = src
    c = nb = 0
    n = cnt * 16
    while len(o) < n:
        node = 0xFE
        for _ in range(64):
            if not nb:
                c = rom[q]
                q += 1
                nb = 8
            bit = (c >> 7) & 1
            c = (c << 1) & 0xFF
            nb -= 1
            f = fl[node] if bit else ((fl[node] << 4) | (fl[node] >> 4)) & 0xFF
            v = (t1 if bit else t0)[node]
            if f & 0x80:
                node = v
            else:
                o.append(v)
                break
        else:
            raise ValueError
    return bytes(o), q

def _btgb_rle(rom, src):
    esc = rom[src]
    n = (rom[src + 1] or 256) * 16
    q = src + 2
    o = bytearray()
    while len(o) < n:
        e = rom[q]
        q += 1
        if e == esc:
            o += bytes(rom[q] or 256)
            q += 1
        else:
            o.append(e)
    return bytes(o[:n]), q

def _btgb_table(rom):
    """Адреса таблиці з коду розпаковувача: … LD DE,таблиця / ADD HL,DE / CALL банк (Battletoads)
    або … ADD HL,DE / LD A,банк / LD ($2000),A (Donkey Kong Land)."""
    m = _re.search(rb'\xf3\x16\x00\x5f\x62\x6b\x29\x29\x19\x11(..)\x19\xcd(..)\x2a\xe0', rom[:0x4000], _re.S)
    if m:
        tab = int.from_bytes(m.group(1), 'little')
        fn = int.from_bytes(m.group(2), 'little')
        if rom[fn] != 0x3E or not 0x4000 <= tab < 0x8000:
            return None
        return rom[fn + 1] * 0x4000 + tab - 0x4000
    m = _re.search(rb'\xf3\x16\x00\x5f\x62\x6b\x29\x29\x19\x11(..)\x19\x3e(.)\xea\x00\x20\x2a\xe0', rom[:0x4000], _re.S)
    if m:
        tab = int.from_bytes(m.group(1), 'little')
        if 0x4000 <= tab < 0x8000:
            return m.group(2)[0] * 0x4000 + tab - 0x4000
    return None

def _btgb_bank(rom, e, mask):
    """Банк блоку з байта «банк | куди lo». Donkey Kong Land: 4 біти, 0 означає банк із коду (LD A,$12)."""
    b = e & mask
    if not b:
        m = _re.search(rb'\xe6\x0f\x20\x02\x3e(.)\xea\x00\x20', bytes(rom[:0x4000]), _re.S)
        if m:
            return m.group(1)[0]
    return b

def btgb_entries(rom):
    rom = bytes(rom)
    if rom.find(_BTGB_SIG) < 0:
        return []
    base = _btgb_table(rom)
    if base is None:
        return []
    tree = _btgb_tree(rom)
    # номер банку — молодші біти байта «банк | куди lo»: 3 біти в ROM до 128 КБ (Battletoads), 4 — більших
    mask = 7 if len(rom) <= 0x20000 else 15
    res = []
    miss = 0
    for i in range(256):
        p = base + 5 * i
        if p + 5 > len(rom):
            break
        cnt, a, e, d = rom[p], rom[p + 1] | rom[p + 2] << 8, rom[p + 3], rom[p + 4]
        r = None
        if 0x4000 <= a < 0x8000 and 0x80 <= d < 0xE0:
            src = _btgb_bank(rom, e, mask) * 0x4000 + a - 0x4000
            try:
                r = _btgb_huff(rom, src, cnt, tree) if cnt else _btgb_rle(rom, src)
            except (IndexError, ValueError):
                r = None
        if r is None:
            # у таблиці трапляються записи не з ROM (напр. з відеопам'яті) — пропускаємо; довга серія — кінець таблиці
            miss += 1
            if miss >= 8:
                break
            continue
        miss = 0
        res.append((p, src, r))
    return res

def btgb_scan(rom):
    by = {}
    tree = b''.join(_btgb_tree(bytes(rom)))
    for p, src, (d, q) in btgb_entries(rom):
        if src in by:
            by[src][4]['pos'] += (p,)
        else:
            by[src] = [src, len(d), q - src, 'btgb', {'pos': (p,), 'tree': tree}]
    res = [by[k] for k in sorted(by)]
    # у таблиці буває більше тайлів, ніж у самого блоку: останні гра читає з початку наступного блоку —
    # блок обрізається до наступного, щоб вставка на місце не затерла сусіда
    for a, b in zip(res, res[1:]):
        if a[0] + a[2] > b[0]:
            a[2] = b[0] - a[0]
    return res

def btgb_decompress(rom, e):
    if len(e) > 4 and isinstance(e[4], dict):
        p = e[4]['pos'][0]
        cnt = rom[p]
    else:
        cnt = 0
    try:
        tree = _btgb_tree(rom)
        d, q = _btgb_huff(rom, e[0], cnt, tree) if cnt else _btgb_rle(rom, e[0])
    except (IndexError, ValueError):
        return None
    return d, q - e[0]

def btgb_compress(data, meta):
    d = bytes(data)
    if not d or len(d) % 16 or len(d) > 255 * 16:
        raise ValueError('Потрібно ціле число тайлів (по 16 байтів), не більше 255 тайлів.')
    tr = meta['tree']
    t0, t1, fl = tr[:0x100], tr[0x100:0x200], tr[0x200:0x300]
    codes = {}
    stack = [(0xFE, '')]
    seen = set()
    while stack:
        node, pre = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        for bit in (0, 1):
            f = fl[node] if bit else ((fl[node] << 4) | (fl[node] >> 4)) & 0xFF
            v = (t1 if bit else t0)[node]
            if f & 0x80:
                stack.append((v, pre + str(bit)))
            else:
                codes.setdefault(v, pre + str(bit))
    cands = []
    if all(b in codes for b in d):
        bits = ''.join(codes[b] for b in d)
        bits += '0' * (-len(bits) % 8)
        cands.append((len(d) // 16, bytes(int(bits[k:k + 8], 2) for k in range(0, len(bits), 8))))
    free = [v for v in range(1, 256) if v not in d]
    if free:
        esc = free[0]
        out = bytearray((esc, (len(d) // 16) & 0xFF))
        i = 0
        while i < len(d):
            k = 0
            while i + k < len(d) and k < 256 and d[i + k] == 0:
                k += 1
            if k >= 3:
                out += bytes((esc, k & 0xFF))
                i += k
            else:
                out.append(d[i])
                i += 1
        cands.append((0, bytes(out)))
    if not cands:
        raise ValueError('Ці дані не вдається стиснути форматом гри.')
    cnt, blob = min(cands, key=lambda c: len(c[1]))
    _BTGB_MODE[blob] = cnt
    return blob


# =====================================================================
#  Game Boy: Rare (Battletoads in Ragnarok's World) — карти рівнів (номери метатайлів). Потік нібблів
#  (старший першим), два проходи: спершу старші половини байтів карти, потім молодші. Команди:
#    0–7 m   — значення 0–7 × (m+1);
#    8|v3 x y — значення (v3<<3 | x>>1) × (((x&1)<<4 | y) + 1);
#    A|h hi lo — ((h<<8 | hi<<4 | lo) + 1) нібблів як є;
#    C–E     — нулі × (n&3)+2;  F — кінець проходу.
#  На блоки вказує таблиця 16-бітних адрес у банку розпаковувача (за номером рівня). Вставка — на місце.
# =====================================================================
_BTLV_SIG = bytes.fromhex('01f0f0cd')
_BTLV_LOAD = _re.compile(rb'\xcd(..)\xfa..\x87\xc6(.)\x6f\x26(.)\x2a\x56\x5f\xb2\xc4(..)', _re.S)


def btlv_decode(rom, p, maxo=0x2000):
    """(дані, кінець) або None."""
    try:
        st = [p, True]

        def nib():
            q = st[0]
            if st[1]:
                st[1] = False
                return rom[q] >> 4
            st[1] = True
            st[0] = q + 1
            return rom[q] & 15

        planes = []
        for _ in range(2):
            out = []
            while True:
                n = nib()
                if n == 15:
                    break
                if n < 8:
                    out += [n] * (nib() + 1)
                elif n < 10:
                    x = nib()
                    y = nib()
                    out += [(n & 1) << 3 | x >> 1] * (((x & 1) << 4 | y) + 1)
                elif n < 12:
                    h = nib()
                    lo = nib()
                    for _ in range((n & 1) * 256 + (h << 4 | lo) + 1):
                        out.append(nib())
                else:
                    out += [0] * ((n & 3) + 2)
                if len(out) > maxo:
                    return None
            planes.append(out)
        a, b = planes
        _BTLV_LEN[p] = (len(a), len(b))
        n = max(len(a), len(b))
        a += [0] * (n - len(a))
        b += [0] * (n - len(b))
        return bytes(x << 4 | y for x, y in zip(a, b)), st[0] + (0 if st[1] else 1)
    except IndexError:
        return None


_BTLV_LEN = {}


def _btlv_plane(v):
    n = len(v)
    INF = 1 << 30
    best = [INF] * (n + 1)
    how = [None] * (n + 1)
    best[n] = 0
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if v[i] == v[i + 1]:
            run[i] = run[i + 1] + 1
    # мінімум (j + best[j]) на вікні j ∈ (i, i+512] — для серій «як є»
    from collections import deque
    dq = deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        while dq and dq[-1][0] >= j + best[j]:
            dq.pop()
        dq.append((j + best[j], j))
        while dq[0][1] > i + 512:
            dq.popleft()
        c = dq[0][0] - i + 3
        h = ('lit', dq[0][1] - i)
        R = run[i]
        x = v[i]
        if x == 0:
            for L in range(2, min(R, 4) + 1):
                if best[i + L] + 1 < c:
                    c, h = best[i + L] + 1, ('z', L)
        if x < 8:
            for L in range(1, min(R, 16) + 1):
                if best[i + L] + 2 < c:
                    c, h = best[i + L] + 2, ('r', L)
        for L in range(1, min(R, 32) + 1):
            if best[i + L] + 3 < c:
                c, h = best[i + L] + 3, ('R', L)
        best[i] = c
        how[i] = h
    out = []
    i = 0
    while i < n:
        k, L = how[i]
        x = v[i]
        if k == 'lit':
            m = L - 1
            out += [10 | m >> 8, m >> 4 & 15, m & 15] + list(v[i:i + L])
        elif k == 'z':
            out.append(12 | (L - 2))
        elif k == 'r':
            out += [x, L - 1]
        else:
            m = L - 1
            out += [8 | x >> 3, (x & 7) << 1 | m >> 4, m & 15]
        i += L
    out.append(15)
    return out


def btlv_encode(data, trim=(0, 0)):
    """trim — скільки кінцевих нулів старшого / молодшого проходу оригінал не записував (гра лишає там
    те, що було в буфері, тож пропускаємо не більше, ніж оригінал, і лише нулі)."""
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    hi = [b >> 4 for b in d]
    lo = [b & 15 for b in d]
    for pl, k in ((hi, trim[0]), (lo, trim[1])):
        while k and pl and pl[-1] == 0:
            pl.pop()
            k -= 1
    nibs = _btlv_plane(hi) + _btlv_plane(lo)
    if len(nibs) % 2:
        nibs.append(0)
    return bytes(nibs[k] << 4 | nibs[k + 1] for k in range(0, len(nibs), 2))


def btlv_scan(rom):
    r = bytes(rom)
    if r.find(_BTLV_SIG) < 0:
        return []
    res = {}
    for m in _BTLV_LOAD.finditer(r, 0, 0x4000):
        fb = m.group(1)[0] | m.group(1)[1] << 8
        dec = m.group(4)[0] | m.group(4)[1] << 8
        if fb >= 0x4000 or r[fb] != 0x3E or dec >= 0x4000 or r[dec:dec + 3] != bytes((0xCD, r[m.start() + 1], r[m.start() + 2])):
            continue
        bk = r[fb + 1]
        t = bk * 0x4000 + (m.group(2)[0] | m.group(3)[0] << 8) - 0x4000
        lo = bk * 0x4000 + 0x4000
        for i in range(64):
            if t + 2 * i + 2 > lo:                 # таблиця закінчується там, де починаються дані
                break
            v = r[t + 2 * i] | r[t + 2 * i + 1] << 8
            if not 0x4000 <= v < 0x8000:
                break
            o = bk * 0x4000 + v - 0x4000
            lo = min(lo, o)
            x = btlv_decode(r, o)
            if not x or (x[1] - 1) // 0x4000 != bk:
                break
            l1, l2 = _BTLV_LEN.get(o, (len(x[0]), len(x[0])))
            res[o] = [o, len(x[0]), x[1] - o, 'btlv', {'n': len(x[0]), 'trim': (len(x[0]) - l1, len(x[0]) - l2)}]
    return [res[k] for k in sorted(res)]


class RareBTLVFmt(Fmt):
    """Rare (GB): карти рівнів; розмір карти фіксований (гра знає ширину рівня)."""
    WARN_BIGGER = True

class RareDKCFmt(Fmt):
    """Rare (Donkey Kong Country, SNES)."""
    SNES_POINTERS = True

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        return [lo for lo, _bk, o in rare_refs(app.rom) if o == e[0]]

    def repoint(self, app, entry, target, ptrs):
        return snes_repoint_banked(app, target, ptrs, {lo: bk for lo, bk, _o in rare_refs(app.rom)})

    def reprobe(self, app, e):
        r = rare_decompress(app.rom, e[0], RARE_MAX_OUT)
        return [e[0], len(r[0]), r[1], 'rare', None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        def one(o_):
            r = rare_decompress(app.rom, o_, RARE_MAX_OUT)
            return [o_, len(r[0]), r[1], 'rare', None] if r else None
        return reprobe_olds(entry, target, end, one)

class RareDKC2Fmt(Fmt):
    """Rare (DKC2/DKC3): у списках завантаження — розмір, який гра перешле у VRAM."""
    SNES_POINTERS = True

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        return sorted({lo for lo, _bk, o in rare2_refs(app.rom) if o == e[0]})

    def pre_write(self, app, entry, compressed):
        # записи з розміром шукаємо до змін, поки старий блок ще розпізнається
        return [lo for lo, _bk, o, k in _rare2_refs4(app.rom) if o == entry[0] and k in ('L', 'R')]

    def repoint(self, app, entry, target, ptrs):
        return snes_repoint_banked(app, target, ptrs, {lo: bk for lo, bk, _o in rare2_refs(app.rom)})

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        off, size = entry[0], entry[1]
        if data_len is not None and data_len != size:
            ns = 0
            for lo in state or ():
                if target == off or (ptrs and lo in ptrs):
                    q = lo + 4
                    old = app.rom[q] | (app.rom[q + 1] << 8)
                    if old == size or data_len > old:
                        struct.pack_into('<H', app.rom, q, data_len)
                        ns += 1
            if ns:
                return ', оновлено розмір у списках: %d' % ns
        return ''

    def reprobe(self, app, e):
        r = rare2_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'rare2', None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        def one(o_):
            r = rare2_decompress(app.rom, o_)
            return [o_, len(r[0]), r[1], 'rare2', None] if r else None
        return reprobe_olds(entry, target, end, one)

class RareBTFmt(Fmt):
    """Rare (Battletoads & Double Dragon, SNES)."""
    SNES_POINTERS = True

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        return [p for p, o in bt_refs(app.rom) if o == e[0]]

    def reprobe(self, app, e):
        r = bt_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'btdd', None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        def one(o_):
            r = bt_decompress(app.rom, o_)
            return [o_, len(r[0]), r[1], 'btdd', None] if r else None
        return reprobe_olds(entry, target, end, one)

class RareBTGBFmt(Fmt):
    """Rare (Battletoads GB): у таблиці — кількість тайлів (Хаффман) або 0 (RLE)."""

    def update_tables(self, app, entry, blob, data_len):
        if len(entry) > 4 and isinstance(entry[4], dict):
            cnt = _BTGB_MODE.get(bytes(blob))
            if cnt is not None:
                for p in entry[4]['pos']:
                    app.rom[p] = cnt

# =====================================================================
#  Game Boy: Rare (Donkey Kong Land 2). Той самий Хаффман, що в Battletoads, але кількість тайлів —
#  перший байт блоку: [тайлів] + біти. Розпаковувач: A = банк, HL = блок, DE = куди.
#  Адреси: код (LD HL,блок / LD A,банк [/ LD DE] / CALL, також через JR), таблиця записів по 6 байтів
#  [банк][адреса BE]… і таблиця тайлсетів рівнів [банк][адреса BE] (адресу таблиці дає заголовок банку
#  рівнів, $4005). Лише заміна на місці.
# =====================================================================
_DKL2_SIG = _re.compile(rb'\x4f\xfa\x00\x40\xf5\x79\xf3\xea\x00\x20\x2a\xea(..)\x08', _re.S)


def dkl2_decode(rom, o, tree=None):
    cnt = rom[o]
    if not cnt:
        return None
    try:
        d, q = _btgb_huff(rom, o + 1, cnt, tree or _btgb_tree(rom))
    except (IndexError, ValueError):
        return None
    return d, q - o


def dkl2_scan(rom):
    r = bytes(rom)
    m0 = _DKL2_SIG.search(r, 0, 0x4000)
    if not m0 or r.find(_BTGB_SIG, 0, 0x4000) < 0:
        return []
    ent = m0.start()
    call = b'\xcd' + ent.to_bytes(2, 'little')
    jp = b'\xc3' + ent.to_bytes(2, 'little')
    nb = len(r) // 0x4000
    tree = _btgb_tree(r)
    found = {}

    def add(o, p):
        if 0 <= o < len(r) and r[o]:
            found.setdefault(o, set()).add(p)

    for m in _re.finditer(rb'\x21(..)\x3e(.)', r, _re.S):
        a = m.group(1)[0] | m.group(1)[1] << 8
        bk = m.group(2)[0]
        i = m.end()
        w = r[i:i + 8]
        ok = w[:3] in (call, jp) or (w[:1] == b'\x11' and w[3:6] in (call, jp))
        if not ok and w[:1] == b'\x18':
            t = i + 2 + ((w[1] ^ 0x80) - 0x80)
            ok = r[t:t + 3] in (call, jp) or (r[t] == 0x11 and r[t + 3:t + 6] in (call, jp))
        if ok and 0 < bk < nb and 0x4000 <= a < 0x8000:
            add(bk * 0x4000 + a - 0x4000, m.start() + 1)

    def triples(T, step):
        k = 0
        while T + step * k + 3 <= len(r):
            b, hi, lo = r[T + step * k:T + step * k + 3]
            if not (0 < b < nb and 0x40 <= hi < 0x80):
                break
            add(b * 0x4000 + (hi << 8 | lo) - 0x4000, T + step * k)
            k += 1
    for m in _re.finditer(rb'\x21(..)\x09\xe5\x2a\x5f\x2a\x6e\x67(?:\x7b)?\x11..' + _re.escape(call), r, _re.S):
        T = m.group(1)[0] | m.group(1)[1] << 8
        bk = m.start() // 0x4000
        triples(bk * 0x4000 + T - 0x4000 if T >= 0x4000 else T, 6)
    for m in _re.finditer(rb'\x21(..)\x2a\x6e\x67\x16(.)\xf1\xcd..\x11..' + _re.escape(jp), r, _re.S):
        h = m.group(1)[0] | m.group(1)[1] << 8
        bk = m.group(2)[0]
        p = bk * 0x4000 + h - 0x4000
        triples(bk * 0x4000 + (r[p] << 8 | r[p + 1]) - 0x4000, 3)
    res = []
    end = 0
    for o in sorted(found):
        if o < end:
            continue
        x = dkl2_decode(r, o, tree)
        if not x or (o & 0x3FFF) + x[1] > 0x4000:
            continue
        res.append([o, len(x[0]), x[1], 'dkl2', {'tree': b''.join(tree)}])
        end = o + x[1]
    return res


def dkl2_compress(data, meta):
    d = bytes(data)
    if not d or len(d) % 16 or len(d) > 255 * 16:
        raise ValueError('Потрібно ціле число тайлів (по 16 байтів), не більше 255 тайлів.')
    tr = meta['tree']
    t0, t1, fl = tr[:0x100], tr[0x100:0x200], tr[0x200:0x300]
    codes = {}
    stack = [(0xFE, '')]
    seen = set()
    while stack:
        node, pre = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        for bit in (0, 1):
            f = fl[node] if bit else ((fl[node] << 4) | (fl[node] >> 4)) & 0xFF
            v = (t1 if bit else t0)[node]
            if f & 0x80:
                stack.append((v, pre + str(bit)))
            elif v not in codes or len(pre) + 1 < len(codes[v]):
                codes[v] = pre + str(bit)
    miss = sorted({b for b in d if b not in codes})
    if miss:
        raise ValueError('У дереві Хаффмана гри немає кодів для байтів: %s.' % ', '.join('$%02X' % b for b in miss[:8]))
    bits = ''.join(codes[b] for b in d)
    bits += '0' * (-len(bits) % 8)
    return bytes((len(d) // 16,)) + bytes(int(bits[k:k + 8], 2) for k in range(0, len(bits), 8))


class RareDKL2Fmt(Fmt):
    """Donkey Kong Land 2: адреси в коді й таблицях — лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреси блоків записані в коді й таблицях гри, які Rozpack не переписує: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = dkl2_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


class RareDKCGBFmt(Fmt):
    WARN_BIGGER = True


# =====================================================================
#  Rare: Perfect Dark (GBC) — тайли рівнів словником рядків. Потік байтів, кожен дає рядок тайла (2 байти):
#    0 — 00 00;  1 — FF FF;  2 — два рядки 00 00;  3 — два рядки FF FF;  FE — 2 байти як є;  FF — кінець;
#    4…FD — рядок №(n−4) зі словника (пари байтів).  Гра пише у WRAM $D000 і HDMA-копіює у VRAM.
#  Ресурс рівня (адреси в межах банку): [слово словник1][слово потік2][слово словник2][потік1][байт]
#  [словник1][байт][потік2][байт][словник2]. Потік1 — тайли банку VRAM 0, потік2 — банку VRAM 1.
#  Таблиця рівнів (16 байтів на рівень, банк + адреса ресурсу) — у банку з коду завантаження рівня.
# =====================================================================
_PDK_TAB = _re.compile(rb'\x3e(.)\xea\x01\xc0\xea\x00\x20\x21(..)\x09\x01..\x1e\x00\x2a\x02\x1c\x03\x7b\xfe\x10', _re.S)
_PDK_DEC = bytes.fromhex('1a13feff2849a728ac fe0128bc fe0228ae fe0328bf fefe288f'.replace(' ', ''))


def pdk_stream(r, q, dic, maxo=0x2000):
    out = bytearray()
    mx = 0
    try:
        while True:
            b = r[q]
            q += 1
            if b == 0xFF:
                break
            if b == 0:
                out += b'\0\0'
            elif b == 1:
                out += b'\xff\xff'
            elif b == 2:
                out += bytes(4)
            elif b == 3:
                out += b'\xff' * 4
            elif b == 0xFE:
                out += r[q:q + 2]
                q += 2
            else:
                k = dic + 2 * (b - 4)
                out += r[k:k + 2]
                mx = max(mx, b - 3)
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    return bytes(out), q, mx


def pdk_parse(r, R):
    """Розбір ресурсу: (дані, довжина ресурсу, meta) або None."""
    bk = R // 0x4000
    if bk == 0 or R % 0x4000 > 0x3FF0:
        return None
    w = lambda k: r[R + k] | r[R + k + 1] << 8
    ab = lambda a: bk * 0x4000 + a - 0x4000 if 0x4000 <= a < 0x8000 else None
    d1, s2, d2 = ab(w(0)), ab(w(2)), ab(w(4))
    if None in (d1, s2, d2):
        return None
    x1 = pdk_stream(r, R + 6, d1)
    if not x1 or d1 != x1[1] + 1 or not d1 < s2 or (s2 - 1 - d1) % 2 or s2 - 1 - d1 < 2 * x1[2]:
        return None
    x2 = pdk_stream(r, s2, d2)
    if not x2 or d2 != x2[1] + 1 or not x1[0] or not x2[0]:
        return None
    end = d2 + 2 * x2[2]
    if end // 0x4000 != bk and end != (bk + 1) * 0x4000:
        return None
    meta = {'n1': len(x1[0]), 'g1': r[x1[1]], 'g2': r[s2 - 1], 'g3': r[x2[1]]}
    return x1[0] + x2[0], end - R, meta


def _pdk_dict(rows):
    from collections import Counter
    c = Counter(x for x in rows if x not in (b'\0\0', b'\xff\xff'))
    return [k for k, v in c.most_common(250) if v >= 2]


def _pdk_enc(d):
    rows = [d[i:i + 2] for i in range(0, len(d), 2)]
    dic = _pdk_dict(rows)
    ix = {k: i for i, k in enumerate(dic)}
    out = bytearray()
    i = 0
    while i < len(rows):
        x = rows[i]
        if x in (b'\0\0', b'\xff\xff'):
            z = 0 if x == b'\0\0' else 1
            if i + 1 < len(rows) and rows[i + 1] == x:
                out.append(z + 2)
                i += 2
                continue
            out.append(z)
        elif x in ix:
            out.append(ix[x] + 4)
        else:
            out.append(0xFE)
            out += x
        i += 1
    out.append(0xFF)
    return bytes(out), b''.join(dic)


def pdk_build(data, meta, base):
    """Новий ресурс для адреси base (зсув у ROM)."""
    d = bytes(data)
    n1 = meta['n1']
    if len(d) % 2 or not 0 < n1 < len(d) or n1 % 2:
        raise ValueError('Дані мають бути тієї самої довжини, що й оригінал (тайли обох банків VRAM).')
    s1, k1 = _pdk_enc(d[:n1])
    s2, k2 = _pdk_enc(d[n1:])
    a = (base & 0x3FFF) | 0x4000
    p_s1 = a + 6
    p_d1 = p_s1 + len(s1) + 1
    p_s2 = p_d1 + len(k1) + 1
    p_d2 = p_s2 + len(s2) + 1
    if p_d2 + len(k2) > 0x8000:
        raise ValueError('Ресурс не вміщається в банк.')
    return (struct.pack('<HHH', p_d1, p_s2, p_d2) + s1 + bytes((meta.get('g1', 0),)) + k1
            + bytes((meta.get('g2', 0),)) + s2 + bytes((meta.get('g3', 0),)) + k2)


def pdk_scan(rom):
    r = bytes(rom)
    if r.find(_PDK_DEC, 0, 0x4000) < 0:
        return []
    nb = len(r) // 0x4000
    res = {}
    for m in _PDK_TAB.finditer(r, 0, 0x4000):
        tb = m[1][0]
        a = int.from_bytes(m[2], 'little')
        if not 0 < tb < nb or not 0x4000 <= a < 0x8000:
            continue
        t = tb * 0x4000 + a - 0x4000
        while t + 16 <= len(r):
            bk = r[t]
            pa = r[t + 1] | r[t + 2] << 8
            if not 0 < bk < nb or not 0x4000 <= pa < 0x8000:
                break
            R = bk * 0x4000 + pa - 0x4000
            x = res.get(R) or pdk_parse(r, R)
            if not x:
                break
            if R not in res:
                res[R] = [R, len(x[0]), x[1], 'pdlv', dict(x[2], refs=())]
            res[R][4]['refs'] += (t,)
            t += 16
    out = []
    last = 0
    for R in sorted(res):
        if R >= last:
            out.append(res[R])
            last = R + res[R][2]
    return out


class RarePDFmt(Fmt):
    """Ресурс рівня вставляється цілком (обидва потоки зі словниками будуються заново); його можна
    перенести в будь-який банк — Rozpack перепише банк і адресу в таблиці рівнів."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def blob(self, dlg, d, comp):
        key = ('pdk', bytes(d))
        if key not in dlg.cache:
            try:
                dlg.cache[key] = (pdk_build(d, dlg.entry[4], dlg.entry[0]), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def pack_for(self, rom, e, data):
        return pdk_build(data, e[4], e[0])

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x400000, '4 МБ (банк у таблиці рівнів — один байт)'

    def post_write(self, app, entry, target, state):
        rom = app.rom
        # адреси в заголовку ресурсу зібрано для старого місця — зсуваємо на нове
        dl = (target & 0x3FFF) - (entry[0] & 0x3FFF)
        if dl:
            for k in (0, 2, 4):
                v = rom[target + k] | rom[target + k + 1] << 8
                v += dl
                rom[target + k:target + k + 2] = bytes((v & 0xFF, v >> 8))
        n = len(rom)
        code = rom[0x148]
        if code < 9 and n > (0x8000 << code):
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            rom.extend(b'\xFF' * (size - n))
            rom[0x148] = c
            x = 0
            for b in rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            rom[0x14D] = x

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt, len(dlg.blob()))
        return (p, True) if p else None

    def _problem(self, dlg, tgt, n):
        e = dlg.entry
        if tgt // 0x4000 == 0 or (tgt + n - 1) // 0x4000 != tgt // 0x4000:
            return 'Ресурс має лежати в одному банку, 1 і далі: адреси всередині нього — у межах банку.'
        if tgt // 0x4000 > 0xFF:
            return 'Номер банку в таблиці рівнів — один байт: ресурс має лежати в перших 4 МБ ROM.'
        if tgt != e[0] and tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий ресурс: оберіть адресу поза ним.'
        return None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt, len(blob))
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Ресурс на %d байт довший за оригінал. Вставте його у вільне місце.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p:p + 3] = bytes((target >> 14, a & 0xFF, a >> 8))
        return len(ptrs)

    def reprobe(self, app, e):
        x = pdk_parse(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'pdlv', dict(x[2], refs=(e[4] or {}).get('refs', ()))] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = pdk_parse(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1], 'pdlv', dict(x[2], refs=tuple(ptrs or (entry[4] or {}).get('refs', ())))]]


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
# =====================================================================
#  Rare KI (Killer Instinct, SNES). Заголовок 39 байт: [0][CC][CD][D0][D1][CE слово][16 слів словника],
#  далі потік тетрад (старша тетрада байта — перша). Команда — тетрада:
#   0 n   — n байтів як є (n=0 — кінець)      1 / 2 — 1 / 2 байти як є
#   3 n b — байт b × (n+3)                   4 n / 5 n — CC / CD × (n+3)
#   6 — слово CE, 7 — D0, 8 — D1              15 i — слово словника i
#   9 n — 2 байти з відстані n+2              10 n o — n+3 байти з відстані n+3+o
#   11 n ooo — n+3 байти з відстані o+0x103   12 n oooo — n+3 байти з відстані o
#   13 — повтор останнього байта              14 — повтор останніх двох байтів
#  Байт даних — дві тетради. Буфер у грі починається після 4080 нульових байтів, копії туди дають нулі.
#  Вказівники: записи списку команд [02][VRAM][адреса 3], таблиці [адреса 3][00], код LDA #/LDX #банк/JSL.
# =====================================================================
_RKI_SIG = _re.compile(rb'\xa5(.)\x29\x0f\x0a\x0a\x69\x3f\x85(.)\xd4\2\x60', _re.S)
_RKI_ZERO = 0xFF0


def rki_decompress(rom, off, max_out=0x10000):
    n = len(rom)
    if off + 40 > n or rom[off]:
        return None
    h = rom[off:off + 39]
    p = (off + 39) * 2
    lim = n * 2
    out = bytearray()
    try:
        def nib():
            nonlocal p
            if p >= lim:
                raise IndexError
            v = rom[p >> 1] & 15 if p & 1 else rom[p >> 1] >> 4
            p += 1
            return v

        def byte():
            return (nib() << 4) | nib()

        def copy(d, k):
            if d <= 0 or d > len(out) + _RKI_ZERO:
                raise ValueError
            s_ = len(out) - d
            for q in range(k):
                out.append(out[s_ + q] if s_ + q >= 0 else 0)
        while len(out) <= max_out:
            c = nib()
            if c == 0:
                k = nib()
                if not k:
                    return bytes(out), (p + 1) // 2 - off
                for _ in range(k):
                    out.append(byte())
            elif c == 1:
                out.append(byte())
            elif c == 2:
                out.append(byte())
                out.append(byte())
            elif c == 3:
                k = nib() + 3
                out += bytes((byte(),)) * k
            elif c == 4:
                out += bytes((h[1],)) * (nib() + 3)
            elif c == 5:
                out += bytes((h[2],)) * (nib() + 3)
            elif c == 6:
                out += h[5:7]
            elif c == 7:
                out.append(h[3])
            elif c == 8:
                out.append(h[4])
            elif c == 9:
                copy(nib() + 2, 2)
            elif c == 10:
                k = nib() + 3
                copy(k + byte(), k)
            elif c == 11:
                k = nib() + 3
                copy(((nib() << 8) | (nib() << 4) | nib()) + 0x103, k)
            elif c == 12:
                k = nib() + 3
                copy((byte() << 8) | byte(), k)
            elif c == 13:
                if not out:
                    raise ValueError
                out.append(out[-1])
            elif c == 14:
                if len(out) < 2:
                    raise ValueError
                out += out[-2:]
            else:
                i = nib()
                out += h[7 + 2 * i:9 + 2 * i]
    except (IndexError, ValueError):
        return None
    return None


def rki_compress(data):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    from collections import Counter
    # заголовок за частотами: заливки — найчастіші байти в серіях, слова — найчастіші пари
    runs = Counter()
    i = 0
    while i < n:
        j = i
        while j < n and data[j] == data[i]:
            j += 1
        if j - i >= 3:
            runs[data[i]] += j - i
        i = j
    fill = [b for b, _c in runs.most_common(2)] + [0, 0xFF]
    cc = fill[0]
    cd = next(b for b in fill[1:] if b != cc)
    singles = [b for b, _c in Counter(data).most_common(4)] + [0, 1]
    d0 = singles[0]
    d1 = next(b for b in singles[1:] if b != d0)
    words = Counter(data[k:k + 2] for k in range(0, n - 1))
    top = [w for w, _c in words.most_common(17)]
    k = 0
    while len(top) < 17:
        w = bytes((k, 0xA5))
        if w not in top:
            top.append(w)
        k += 1
    ce = top[0]
    dic = top[1:17]
    hdr = bytes((0, cc, cd, d0, d1)) + ce + b''.join(dic)
    dicx = {w: q for q, w in enumerate(dic)}
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    heads = {}
    prev = [-1] * n

    def relax(i, L, c, tok):
        if c < cost[i + L]:
            cost[i + L] = c
            how[i + L] = (L, tok)
    for i in range(n):
        c0 = cost[i]
        if c0 < INF:
            b = data[i]
            relax(i, 1, c0 + 3, ('l',))
            for L in range(2, min(15, n - i) + 1):
                relax(i, L, c0 + 2 + 2 * L, ('L',))
            if i + 2 <= n:
                relax(i, 2, c0 + 5, ('l',))
            if b == d0:
                relax(i, 1, c0 + 1, (7,))
            elif b == d1:
                relax(i, 1, c0 + 1, (8,))
            if i and b == data[i - 1]:
                relax(i, 1, c0 + 1, (13,))
            w = data[i:i + 2]
            if len(w) == 2:
                if w == ce:
                    relax(i, 2, c0 + 1, (6,))
                if i >= 2 and w == data[i - 2:i]:
                    relax(i, 2, c0 + 1, (14,))
                if w in dicx:
                    relax(i, 2, c0 + 2, (15, dicx[w]))
                for d in range(2, min(17, i) + 1):
                    if data[i - d:i - d + 2] == w:
                        relax(i, 2, c0 + 2, (9, d))
                        break
            k = 1
            while i + k < n and k < 18 and data[i + k] == b:
                k += 1
            for L in range(3, k + 1):
                relax(i, L, c0 + (2 if b in (cc, cd) else 4), ('r', b))
            if i + 3 <= n:
                j = heads.get(data[i:i + 3], -1)
                steps = 0
                best = {}
                lim = min(18, n - i)
                while j >= 0 and i - j <= 0xFFFF and steps < 40:
                    m = 3
                    while m < lim and data[j + m] == data[i + m]:
                        m += 1
                    d = i - j
                    for L in range(3, m + 1):
                        if L <= d <= L + 255:
                            cst = 4
                        elif 0x103 <= d <= 0x1102:
                            cst = 5
                        else:
                            cst = 6
                        if L not in best or cst < best[L][0]:
                            best[L] = (cst, d)
                    j = prev[j]
                    steps += 1
                for L, (cst, d) in best.items():
                    relax(i, L, c0 + cst, ('c', d))
        if i + 3 <= n:
            key = data[i:i + 3]
            prev[i] = heads.get(key, -1)
            heads[key] = i
    toks = []
    i = n
    while i > 0:
        L, t = how[i]
        toks.append((i - L, L, t))
        i -= L
    nibs = []

    def pb(v):
        nibs.append(v >> 4)
        nibs.append(v & 15)
    for at, L, t in reversed(toks):
        k = t[0]
        if k == 'l':
            nibs.append(L)              # 1 або 2
            for q in range(L):
                pb(data[at + q])
        elif k == 'L':
            nibs += [0, L]
            for q in range(L):
                pb(data[at + q])
        elif k == 'r':
            if t[1] == cc:
                nibs += [4, L - 3]
            elif t[1] == cd:
                nibs += [5, L - 3]
            else:
                nibs += [3, L - 3]
                pb(t[1])
        elif k == 'c':
            d = t[1]
            if L <= d <= L + 255:
                nibs += [10, L - 3]
                pb(d - L)
            elif 0x103 <= d <= 0x1102:
                o = d - 0x103
                nibs += [11, L - 3, o >> 8, (o >> 4) & 15, o & 15]
            else:
                nibs += [12, L - 3]
                pb(d >> 8)
                pb(d & 0xFF)
        elif k == 9:
            nibs += [9, t[1] - 2]
        elif k == 15:
            nibs += [15, t[1]]
        else:
            nibs.append(k)              # 6, 7, 8, 13, 14
    nibs += [0, 0]
    if len(nibs) & 1:
        nibs.append(0)
    return hdr + bytes((nibs[q] << 4) | nibs[q + 1] for q in range(0, len(nibs), 2))


def rki_refs(body):
    """{блок: [(позиція lo, позиція банку, вид)]} — кандидати з посилань."""
    refs = {}
    for m in _re.finditer(rb'\x02(?=..(..)([\xc0-\xff]))', body, _re.S):
        o = ((m.group(2)[0] & 0x3F) << 16) | m.group(1)[0] | (m.group(1)[1] << 8)
        refs.setdefault(o, []).append((m.start() + 3, m.start() + 5, 'cmd'))
    for m in _re.finditer(rb'(?=(..)([\xc0-\xff])\x00)', body, _re.S):
        o = ((m.group(2)[0] & 0x3F) << 16) | m.group(1)[0] | (m.group(1)[1] << 8)
        refs.setdefault(o, []).append((m.start(), m.start() + 2, 't4'))
    for m in _re.finditer(rb'\xa9(..)\xa2([\xc0-\xff])\x00\x22', body, _re.S):
        o = ((m.group(2)[0] & 0x3F) << 16) | m.group(1)[0] | (m.group(1)[1] << 8)
        refs.setdefault(o, []).append((m.start() + 1, m.start() + 4, 'code'))
    return refs


def rki_scan(rom):
    if not snes_is_hirom(rom):
        return []
    hdr = snes_copier_header(rom)
    body = rom[hdr:]
    if not _RKI_SIG.search(body, 0, min(len(body), 0x80000)):
        return []
    refs = rki_refs(body)
    blk = {}

    def dec(o):
        if o not in blk:
            r = rki_decompress(body, o) if 0 <= o < len(body) and not body[o] else None
            # справжні блоки — тайли (кратні 32) або великі екрани/фони; дрібне — випадкові збіги
            blk[o] = (len(r[0]), r[1]) if r and len(r[0]) >= 256 and (not len(r[0]) & 31 or len(r[0]) >= 1024) else None
        return blk[o]
    for o in list(refs):
        dec(o)
    good = {o for o in refs if blk.get(o)}
    strong = {o for o in good if any(k != 't4' for _a, _b, k in refs[o])}
    # таблиці [адреса][00]: запис поруч (±4) теж веде на блок
    for o in good - strong:
        for pl, _pb, k in refs[o]:
            if k == 't4' and any(body[q + 2:q + 3] and body[q + 2] >= 0xC0 and body[q + 3:q + 4] == b'\x00'
                                 and dec(((body[q + 2] & 0x3F) << 16) | body[q] | (body[q + 1] << 8))
                                 for q in (pl - 4, pl + 4) if 0 <= q < len(body) - 4):
                strong.add(o)
                break
    acc = set(strong)
    ends = {o + blk[o][1] for o in good}
    acc |= {o for o in good if o in ends or o + blk[o][1] in good}
    # блоки впритул (без вказівника) за прийнятими
    frontier = list(acc)
    while frontier:
        o = frontier.pop()
        e = o + blk[o][1]
        if e not in acc and dec(e) and not dec(e)[0] & 31:
            acc.add(e)
            frontier.append(e)
    # без перекриттів: найважчий набір
    import bisect
    iv = sorted((o + blk[o][1], o) for o in acc)
    ends_ = [x for x, _o in iv]
    best = [0] * (len(iv) + 1)
    take = [False] * (len(iv) + 1)
    for q, (e, o) in enumerate(iv, 1):
        w = 1 + 2 * (o in strong) + len(refs.get(o, ())) + (0 if blk[o][0] & 31 else 1)
        k = bisect.bisect_right(ends_, o, 0, q - 1)
        if best[k] + w > best[q - 1]:
            best[q], take[q] = best[k] + w, True
        else:
            best[q] = best[q - 1]
    res = []
    q = len(iv)
    while q > 0:
        if take[q]:
            e, o = iv[q - 1]
            rs = tuple((hdr + a, hdr + b2, k) for a, b2, k in refs.get(o, ()) if k != 't4' or o in strong)
            res.append([hdr + o, blk[o][0], blk[o][1], 'rki', rs])
            q = bisect.bisect_right(ends_, o, 0, q - 1)
        else:
            q -= 1
    return sorted(res)


class RareKIFmt(Fmt):
    """Killer Instinct: вказівники — 16-бітна адреса + банк HiROM (з мета-даних сканування)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(r[0] for r in self._refs(e))

    def bank_size(self, dlg):
        return 0x10000                 # розпаковувач читає [dp],Y у межах банку

    def repoint(self, app, entry, target, ptrs):
        t = target - snes_copier_header(app.rom)
        n = 0
        for lo, bk, _k in self._refs(entry):
            if lo in ptrs:
                app.rom[lo], app.rom[lo + 1] = t & 0xFF, (t >> 8) & 0xFF
                app.rom[bk] = 0xC0 | (t >> 16)
                n += 1
        return n

    def reprobe(self, app, e):
        r = rki_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'rki', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = rki_decompress(app.rom, target)
        return [[target, len(r[0]), r[1], 'rki', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Rare (Killer Instinct, GB). Блок: [розмір BE = байтів+2][84 байти таблиць: 4 + 16 + 64], далі біти
#  (молодший перший). На кожен байт два біти b1,b2: 1,1 — 8 біт як є; 1,0 — 4 біти, індекс у 16;
#  0,1 — 6 біт, індекс у 64; 0,0 — 2 біти, індекс у 4. Ресурси з таблиць [банк][адреса BE] (банки 3/4/5,
#  код LD HL,$4001 / ADD HL,DE ×3 / LD A,банк…) часто мають перед тайлами тайлмап з дельта-кодом
#  ([ширина][висота][біти]) — він переноситься разом із блоком без змін. Рамка SGB — за кодом
#  LD A,банк / LD HL,адреса (лише заміна на місці).
# =====================================================================
_KIGB_SIG = bytes.fromhex('60692a572a5f1b1bd50190c61e15')
_KIGB_TAB = _re.compile(rb'\x21(..)\x19\x19\x19\x3e(.)\xea\x00\x20\x2a\x57\x2a\x47\x2a\x4f', _re.S)
_KIGB_SGB = _re.compile(rb'\x3e(.)\xea\x00\x20\x21(..)\x11..\xcd(..)', _re.S)


def kigb_decode(r, o):
    try:
        size = (r[o] << 8) | r[o + 1]
        cnt = size - 2
        if cnt <= 0 or cnt > 0x4000:
            return None
        T = r[o + 2:o + 86]
        st = [0, 1, o + 86]

        def bits(n):
            v = 0
            for k in range(n):
                st[1] -= 1
                if st[1] == 0:
                    st[0] = r[st[2]]
                    st[2] += 1
                    st[1] = 8
                v |= (st[0] & 1) << k
                st[0] >>= 1
            return v
        out = bytearray()
        for _ in range(cnt):
            b1 = bits(1)
            b2 = bits(1)
            if b1:
                out.append(bits(8) if b2 else T[4 + bits(4)])
            else:
                out.append(T[20 + bits(6)] if b2 else T[bits(2)])
        return bytes(out), st[2] - o
    except IndexError:
        return None


def kigb_tmap_len(r, o):
    """Довжина тайлмапа з дельта-кодом або None."""
    try:
        w, h = r[o], r[o + 1]
        if not (1 <= w <= 32 and 1 <= h <= 32):
            return None
        st = [0, 1, o + 2]

        def bit():
            st[1] -= 1
            if st[1] == 0:
                st[0] = r[st[2]]
                st[2] += 1
                st[1] = 8
            b = st[0] & 1
            st[0] >>= 1
            return b
        for _ in range(w * h):
            if bit():
                if bit():
                    for _k in range(8):
                        bit()
            else:
                bit()
        return st[2] - o
    except IndexError:
        return None


def kigb_encode(data):
    from collections import Counter
    c = Counter(data)
    order = [b for b, _n in sorted(c.items(), key=lambda x: (-x[1], x[0]))][:84]
    pos = {b: i for i, b in enumerate(order)}
    acc = nb = 0
    out = bytearray()

    def put(v, n):
        nonlocal acc, nb
        acc |= v << nb
        nb += n
        while nb >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            nb -= 8
    for b in data:
        i = pos.get(b)
        if i is None:
            put(3 | (b << 2), 10)
        elif i < 4:
            put(i << 2, 4)
        elif i < 20:
            put(1 | ((i - 4) << 2), 6)
        else:
            put(2 | ((i - 20) << 2), 8)
    if nb:
        out.append(acc & 0xFF)
    n = len(data) + 2
    if n > 0xFFFF:
        raise ValueError('Забагато даних.')
    return bytes((n >> 8, n & 0xFF)) + bytes((order + [0] * 84)[:84]) + bytes(out)


def kigb_unpack(rom, e):
    tl = (e[4] or {}).get('tm', 0) if len(e) > 4 and isinstance(e[4], dict) else 0
    x = kigb_decode(rom, e[0] + tl)
    return (x[0], tl + x[1]) if x else None


def kigb_pack(data, meta):
    pre = bytes.fromhex((meta or {}).get('pre', '')) if isinstance(meta, dict) else b''
    return pre + kigb_encode(bytes(data))


def kigb_scan(rom):
    r = bytes(rom)
    if len(r) < 0x8000 or r.find(_KIGB_SIG, 0, 0x4000) < 0:
        return []
    nb = len(r) // 0x4000
    ents = []
    for m in _KIGB_TAB.finditer(r, 0, 0x4000):
        bk0 = r[m.start(2)]
        t0 = int.from_bytes(m.group(1), 'little')
        if not (0 < bk0 < nb and 0x4000 <= t0 < 0x8000):
            continue
        T = bk0 * 0x4000 + t0 - 0x4000
        k = 0
        while k < 64 and T + 3 * k + 3 <= len(r):
            bk, hi, lo = r[T + 3 * k:T + 3 * k + 3]
            a = hi << 8 | lo
            if not (0 < bk < nb and 0x4000 <= a < 0x8000):
                break
            ents.append((T + 3 * k, bk * 0x4000 + a - 0x4000))
            k += 1
    starts = sorted({o for _p, o in ents})
    found = {}
    for p, o in ents:
        nxt = min([q for q in starts if q > o] + [(o // 0x4000 + 1) * 0x4000])
        tl = kigb_tmap_len(r, o)
        x = kigb_decode(r, o + tl) if tl else None
        if not (x and o + tl + x[1] <= nxt and len(x[0]) >= 16):
            tl = 0
            x = kigb_decode(r, o)
            if not (x and o + x[1] <= nxt and len(x[0]) >= 16):
                continue
        if o in found:
            found[o][4]['refs'] += (p,)
            continue
        found[o] = [o, len(x[0]), tl + x[1], 'kigb', {'tm': tl, 'pre': r[o:o + tl].hex(), 'refs': (p,)}]
    # рамка SGB: LD A,банк / LD (2000),A / LD HL,адреса / LD DE,… / CALL f, далі ще LD HL… / CALL f
    for m in _KIGB_SGB.finditer(r, 0, 0x4000):
        bk = r[m.start(1)]
        f = m.group(3)
        if not 0 < bk < nb:
            continue
        seg = r[m.start(2) - 1:m.start(2) + 40]
        for m2 in _re.finditer(rb'\x21(..)(?:\x11..)?\xcd' + _re.escape(f), seg, _re.S):
            a = int.from_bytes(m2.group(1), 'little')
            if not 0x4000 <= a < 0x8000:
                continue
            o = bk * 0x4000 + a - 0x4000
            x = kigb_decode(r, o)
            if o in found or not x or len(x[0]) < 0x100 or (o + x[1] - 1) // 0x4000 != o // 0x4000:
                continue
            found[o] = [o, len(x[0]), x[1], 'kigb', {'tm': 0, 'pre': '', 'refs': ()}]
        for m2 in _re.finditer(rb'\x11..\x21(..)\xcd' + _re.escape(f), seg, _re.S):
            a = int.from_bytes(m2.group(1), 'little')
            o = bk * 0x4000 + a - 0x4000
            if not 0x4000 <= a < 0x8000 or o in found:
                continue
            x = kigb_decode(r, o)
            if x and len(x[0]) >= 0x100 and (o + x[1] - 1) // 0x4000 == o // 0x4000:
                found[o] = [o, len(x[0]), x[1], 'kigb', {'tm': 0, 'pre': '', 'refs': ()}]
    return [found[o] for o in sorted(found)]


class RareKIGBFmt(Fmt):
    """Killer Instinct (GB): ресурс (тайлмап + блок тайлів) можна перенести в будь-який банк до 512 КБ —
    Rozpack перепише банк і адресу в таблиці."""
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x80000, '512 КБ (MBC1: гра перемикає лише 32 банки)'

    def target_problem(self, dlg, tgt):
        n = len(dlg.blob())
        if tgt // 0x4000 == 0 or (tgt + n - 1) // 0x4000 != tgt // 0x4000:
            return ('Блок має лежати в одному банку, 1 і далі: розпаковувач читає його без перемикання банків.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Адресу цього блоку задає код разом з іншими блоками того ж банку — лише заміна на місці.', True)
        return None

    def post_write(self, app, entry, target, state):
        rom = app.rom
        n = len(rom)
        code = rom[0x148]
        if code < 9 and n > (0x8000 << code):
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            rom.extend(b'\xFF' * (size - n))
            rom[0x148] = c
            x = 0
            for b in rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            rom[0x14D] = x

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p:p + 3] = bytes((target >> 14, a >> 8, a & 0xFF))
        return len(ptrs)

    def reprobe(self, app, e):
        x = kigb_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], 'kigb', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(self._meta(entry))
        m['refs'] = tuple(ptrs) if ptrs else (m.get('refs', ()) if target == entry[0] else ())
        x = kigb_unpack(app.rom, [target, 0, 0, 'kigb', m])
        return [[target, len(x[0]), x[1], 'kigb', m]] if x else []


def _rare_scan_full(rom, platform, opt):
    if platform == 'snes':
        ki = rki_scan(rom)
        if ki:
            return ki
        return rare_scan(rom) + rare2_scan(rom) + bt_scan(rom)
    return []


def _rare_scan_tables(rom, platform):
    if platform == 'gb':
        return dkcm_scan(rom) + btgb_scan(rom) + btlv_scan(rom) + dkl2_scan(rom) + pdk_scan(rom) + kigb_scan(rom)
    return []


def _rare_unpack(rom, e):
    f = e[3]
    if f == 'rare':
        return rare_decompress(rom, e[0])
    if f == 'rare2':
        return rare2_decompress(rom, e[0])
    if f == 'btdd':
        return bt_decompress(rom, e[0])
    if f == 'btgb':
        return btgb_decompress(rom, e)
    if f == 'dkl2':
        return dkl2_decode(rom, e[0])
    if f == 'dkcm':
        return dkcm_decompress(rom, e[0])
    if f == 'btlv':
        r = btlv_decode(rom, e[0])
        return (r[0], r[1] - e[0]) if r else None
    if f == 'rki':
        return rki_decompress(rom, e[0])
    if f == 'kigb':
        return kigb_unpack(rom, e)
    if f == 'pdlv':
        x = pdk_parse(rom, e[0])
        return (x[0], x[1]) if x else None
    return None


def _rare_pack(data, kind, meta):
    if kind == 'rare':
        return rare_compress(data)
    if kind == 'rare2':
        return rare2_compress(data)
    if kind == 'btdd':
        return bt_compress(data)
    if kind == 'dkl2':
        if not isinstance(meta, dict):
            raise ValueError('Немає даних дерева — відкрийте ROM заново.')
        return dkl2_compress(data, meta)
    if kind == 'btgb':
        if not isinstance(meta, dict):
            raise ValueError('Немає даних таблиці — відкрийте ROM заново.')
        return btgb_compress(data, meta)
    if kind == 'dkcm':
        return dkcm_compress(data)
    if kind == 'btlv':
        d = bytes(data)
        n = meta.get('n') if isinstance(meta, dict) else None
        if n:
            d = d[:n] + bytes(max(0, n - len(d)))
        return btlv_encode(d, tuple(meta.get('trim', (0, 0))) if isinstance(meta, dict) else (0, 0))
    if kind == 'rki':
        return rki_compress(data)
    if kind == 'kigb':
        return kigb_pack(data, meta)
    if kind == 'pdlv':
        if not isinstance(meta, dict) or 'n1' not in meta:
            raise ValueError('Немає даних ресурсу — відкрийте ROM заново.')
        return pdk_build(data, meta, meta.get('_at', 0x4000))
    raise ValueError(kind)


BEHAVIORS = {'rare': RareDKCFmt, 'rare2': RareDKC2Fmt, 'btdd': RareBTFmt, 'btgb': RareBTGBFmt, 'btlv': RareBTLVFmt, 'dkcm': RareDKCGBFmt, 'dkl2': RareDKL2Fmt, 'rki': RareKIFmt, 'pdlv': RarePDFmt, 'kigb': RareKIGBFmt}


# =====================================================================
#  The Amazing Spider-Man (GB) — тайли з палітрою на пів тайла (колишній spiderman_gb.py)
# =====================================================================
# =====================================================================
#  Таблиця записів по 8 байтів [потік 2-бітних кодів][потік бітів][куди у VRAM][к-сть тайлів]
#  (знаходимо за кодом LD HL,таблиця / ADD HL,DE / LD DE,$C2B2 / LD B,8 / копіювання / JP розпаковувач).
#  Кожні пів тайла (4 рядки): 2-бітний режим. 0 — один колір (ще 2 біти);
#  1 — два кольори (2×2 біти), далі на кожен піксель біт вибору; 2 — три кольори, піксель: 0 — перший,
#  10 — другий, 11 — третій; 3 — 16 бітів на рядок без стиснення (старша площина, потім молодша).
#  Обидва потоки читаються старшим бітом уперед. Під час вставки потоки пишемо підряд
#  (2-бітний, потім бітовий) і виправляємо адреси й кількість тайлів у таблиці.
# =====================================================================
_SM_PAT = _re.compile(rb'\x87\x87\x87\x5f\x16\x00\x21(..)\x19\x11(..)\x06\x08\x2a\x12\x13\x05\x20\xfa\xc3(..)', _re.S)


def sm_decode(r, o2, o1, tiles):
    """o2, o1 — зсуви в ROM потоків 2-бітних кодів і бітів. Повертає (дані, кінець2, кінець1)."""
    st = [o2, 0x80, o1, 0x80]   # q2, a2, q1, a1
    def two():
        v = 0
        for _ in range(2):
            a = st[1]
            if a == 0x80:
                b = r[st[0]]; st[0] += 1
                a = (b << 1 | 1) & 0x1FF
            else:
                a <<= 1
            v = v << 1 | (a >> 8) & 1
            a &= 0xFF
            st[1] = a
        return v
    def one():
        a = st[3]
        if a == 0x80:
            b = r[st[2]]; st[2] += 1
            a = (b << 1 | 1) & 0x1FF
        else:
            a <<= 1
        c = (a >> 8) & 1
        st[3] = a & 0xFF
        return c
    out = bytearray()
    try:
        for _ in range(tiles * 2):
            m = two()
            if m == 0:
                v = two()
                lo = 0xFF if v & 1 else 0; hi = 0xFF if v & 2 else 0
                out += bytes((lo, hi)) * 4
            elif m in (1, 2):
                cs = [two() for _ in range(m + 1)]
                for _ in range(4):
                    lo = hi = 0
                    for _ in range(8):
                        if not one(): c = cs[0]
                        elif m == 1: c = cs[1]
                        else: c = cs[2] if one() else cs[1]
                        hi = hi << 1 | c >> 1; lo = lo << 1 | c & 1
                    out += bytes((lo, hi))
            else:
                for _ in range(4):
                    v = 0
                    for _ in range(16): v = v << 1 | one()
                    out += bytes((v & 0xFF, v >> 8))
    except IndexError:
        return None
    return bytes(out), st[0], st[2]


class _BW:
    def __init__(self, w):
        self.w = w
        self.out = bytearray()
        self.cur = 0
        self.n = 0

    def put(self, v):
        for k in range(self.w - 1, -1, -1):
            self.cur = self.cur << 1 | (v >> k & 1)
            self.n += 1
            if self.n == 8:
                self.out.append(self.cur)
                self.cur = 0
                self.n = 0

    def bytes(self):
        if self.n:
            return bytes(self.out) + bytes((self.cur << (8 - self.n),))
        return bytes(self.out)


def sm_encode(data):
    """→ (2-бітний потік, бітовий потік)."""
    d = bytes(data)
    b2 = _BW(2)
    b1 = _BW(1)
    for h in range(0, len(d), 8):
        rows = d[h:h + 8]
        px = []
        for y in range(4):
            lo, hi = rows[2 * y], rows[2 * y + 1]
            for x in range(7, -1, -1):
                px.append((hi >> x & 1) << 1 | (lo >> x & 1))
        cnt = {}
        for c in px:
            cnt[c] = cnt.get(c, 0) + 1
        cols = sorted(cnt, key=lambda c: (-cnt[c], c))
        if len(cols) == 1:
            b2.put(0)
            b2.put(cols[0])
        elif len(cols) == 2:
            b2.put(1)
            b2.put(cols[0])
            b2.put(cols[1])
            for c in px:
                b1.put(0 if c == cols[0] else 1)
        elif len(cols) == 3:
            b2.put(2)
            for c in cols:
                b2.put(c)
            for c in px:
                if c == cols[0]:
                    b1.put(0)
                else:
                    b1.put(1)
                    b1.put(0 if c == cols[1] else 1)
        else:
            b2.put(3)
            for y in range(4):
                lo, hi = rows[2 * y], rows[2 * y + 1]
                for x in range(7, -1, -1):
                    b1.put(hi >> x & 1)
                for x in range(7, -1, -1):
                    b1.put(lo >> x & 1)
    return b2.bytes(), b1.bytes()


def _sm_len2(r, q, halves):
    """Довжина 2-бітного потоку (у байтах) для заданої кількості половин тайлів."""
    nbits = 0
    for _ in range(halves):
        pos = q + nbits // 8
        m = r[pos] >> (6 - nbits % 8) & 3
        nbits += 2 + (2 if m == 0 else 2 * (m + 1) if m in (1, 2) else 0)
    return (nbits + 7) // 8


def _sm_table(r):
    for m in _SM_PAT.finditer(r):
        bk = m.start() // 0x4000
        if not bk:
            continue
        t = m.group(1)[0] | m.group(1)[1] << 8
        ent = m.group(3)[0] | m.group(3)[1] << 8
        if not (0x4000 <= t < ent < 0x8000):
            continue
        return bk, bk * 0x4000 + t - 0x4000, bk * 0x4000 + ent - 0x4000
    return None


def sm_scan(rom):
    r = bytes(rom)
    tb = _sm_table(r)
    if not tb:
        return []
    bk, t0, lim = tb
    base = bk * 0x4000
    recs = []
    for i in range((lim - t0) // 8):
        p = t0 + 8 * i
        p2, p1, dst, n = struct.unpack_from('<HHHH', r, p)
        if not (0x4000 <= p1 < 0x8000 and 0x4000 <= p2 < 0x8000 and 1 <= n <= 512):
            continue
        o2, o1 = base + p2 - 0x4000, base + p1 - 0x4000
        x = sm_decode(r, o2, o1, n)
        if not x or (x[1] - 1) // 0x4000 != bk or (x[2] - 1) // 0x4000 != bk:
            continue
        a1, e1, a2, e2 = o1, x[2], o2, x[1]
        if a1 < e2 and a2 < e1:
            continue           # потоки перекриваються — так переписати не вийде
        st, en = min(a1, a2), max(e1, e2)
        if en - st > (e1 - a1) + (e2 - a2) + 4:
            continue           # між потоками щось інше
        recs.append([st, len(x[0]), en - st, 'smhp', {'tab': p}])
    # блоки, що перекриваються, лишаємо лише перший
    out = []
    for e in sorted(recs):
        if out and e[0] < out[-1][0] + out[-1][2]:
            continue
        out.append(e)
    return out


class SMFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'таблиця гри зберігає адреси лише в межах банку з розпаковувачем'

    def update_tables(self, app, entry, blob, data_len):
        p = (entry[4] or {}).get('tab')
        if p is None:
            return
        n = data_len // 16
        l2 = _sm_len2(app.rom, entry[0], n * 2)
        a = (entry[0] & 0x3FFF) | 0x4000
        struct.pack_into('<HH', app.rom, p, a, a + l2)
        struct.pack_into('<H', app.rom, p + 6, n)

    def reprobe(self, app, e):
        p = (e[4] or {}).get('tab')
        if p is None:
            return None
        p2, p1, dst, n = struct.unpack_from('<HHHH', app.rom, p)
        base = (p // 0x4000) * 0x4000
        x = sm_decode(app.rom, base + p2 - 0x4000, base + p1 - 0x4000, n)
        if not x:
            return None
        en = max(x[1], x[2])
        return [e[0], len(x[0]), max(en - e[0], 1), e[3], e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def _smgb_detect(rom, platform):
    return platform == 'gb' and _sm_table(bytes(rom)) is not None


def _smgb_scan_tables(rom, platform):
    return sm_scan(rom) if platform == 'gb' else []


def _smgb_scan_full(rom, platform, opt):
    return []


def _smgb_unpack(rom, e):
    p = (e[4] or {}).get('tab')
    p2, p1, dst, n = struct.unpack_from('<HHHH', rom, p)
    base = (p // 0x4000) * 0x4000
    x = sm_decode(rom, base + p2 - 0x4000, base + p1 - 0x4000, n)
    return (x[0], e[2]) if x else None


def _smgb_pack(data, kind, meta):
    data = bytes(data)
    if not data or len(data) % 16 or len(data) > 512 * 16:
        raise ValueError('Розмір має бути кратним 16 байтам (цілі тайли), не більше 512 тайлів.')
    s2, s1 = sm_encode(data)
    return s2 + s1


def _smgb_probe_block(rom, off, kind, max_size, strict):
    return None


# ---- спільний вхід плагіна (The Amazing Spider-Man (GB) додано сюди) ----
_SMGB_PLATFORMS = ('gb',)
_SMGB_KINDS = set({'smhp': 'Spider-Man: тайли з палітрою на пів тайла'})

_SMGB_T_PLATFORMS = PLATFORMS
PLATFORMS = tuple(dict.fromkeys(tuple(PLATFORMS) + tuple(_SMGB_PLATFORMS)))

def detect(rom, platform):
    return (platform in _SMGB_T_PLATFORMS and True) or (platform in _SMGB_PLATFORMS and _smgb_detect(rom, platform))


def scan_tables(rom, platform):
    out = []
    if platform in _SMGB_T_PLATFORMS and True:
        r = _rare_scan_tables(rom, platform)
        out += r or []
    if platform in _SMGB_PLATFORMS and _smgb_detect(rom, platform):
        r = _smgb_scan_tables(rom, platform)
        out += r or []
    return out


def scan_full(rom, platform, opt):
    out = []
    if platform in _SMGB_T_PLATFORMS and True:
        r = _rare_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    if platform in _SMGB_PLATFORMS and _smgb_detect(rom, platform):
        r = _smgb_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    return out


def unpack(rom, e):
    if entry_fmt(e) in _SMGB_KINDS:
        return _smgb_unpack(rom, e)
    return _rare_unpack(rom, e)


def pack(data, kind, meta):
    if kind in _SMGB_KINDS:
        return _smgb_pack(data, kind, meta)
    return _rare_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    if kind in _SMGB_KINDS:
        return _smgb_probe_block(rom, off, kind, max_size, strict)
    return None


FORMATS = dict(FORMATS, **{'smhp': 'Spider-Man: тайли з палітрою на пів тайла'})
BEHAVIORS = dict(BEHAVIORS, **{'smhp': SMFmt})
