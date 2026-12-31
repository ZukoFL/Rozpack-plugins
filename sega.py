# -*- coding: utf-8 -*-
"""Плагін Rozpack. Sega: Comix Zone (LZSS тайлів і карт, словниковий формат), Sonic the Hedgehog 2
(Kosinski з таблиці 16-бітних зсувів і з коду гри), Streets of Rage (Kosinski і Enigma з таблиць рівнів),
Golden Axe II (RLE клітинок рівня), Shinobi III (LZ групами по 8 елементів), Batman Returns (LZ бітовим потоком),
Ghouls'n Ghosts (Nemesis з таблиці 16-бітних зсувів), Home Alone 2 (рядки тайлів і кадри спрайтів), Ristar (Kosinski з байтами-описувачами),
Phantasy Star II (тайли з масками), Evander Holyfield's 'Real Deal' Boxing (набори спрайтів зі словником половинок тайлів).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Sega (Comix Zone, Sonic the Hedgehog 2, Sonic Compilation, Sonic Crackers, Streets of Rage, Golden Axe II, Shinobi III, Batman Returns, Ghouls\'n Ghosts, Home Alone 2, Ristar, Phantasy Star II, Evander Holyfield\'s Boxing, TaleSpin, Garfield: Caught in the Act)'
PLATFORMS = ('md',)
ORDER = 62
FORMATS = {'czl': 'Sega LZSS (тайли)', 'czm': 'Sega LZSS (карта)', 'czb': 'Sega, словник',
           'kosw': 'Kosinski (16-бітна таблиця)', 'garl': 'Sega RLE клітинок рівня (Golden Axe II)',
           'shr': 'Shinobi III LZ (запис із заголовком)', 'sht': 'Shinobi III LZ (таблиця)', 'shl': 'Shinobi III LZ',
           'brlz': 'Batman Returns LZ (бітовий)', 'nemw': 'Nemesis (16-бітна таблиця)',
           'kosp': 'Kosinski з байтами-описувачами (Ristar)', 'h2rw': 'Home Alone 2: рядки тайлів', 'h2sp': 'Home Alone 2: кадри спрайтів',
           'shp': 'Shinobi III LZ (Sonic Crackers, блок)', 'shc': 'Shinobi III LZ (Sonic Crackers, запис списку)',
           'ps2t': 'Phantasy Star II: тайли з масками',
           'ehsp': "Evander Holyfield: набір спрайтів (словник половинок тайлів)",
           'tssp': 'TaleSpin: splay-дерево Джонса',
           'gfsp': 'Garfield: бітовий потік довгих слів', 'gfdw': 'Garfield: словник слів'}


# =====================================================================
#  Mega Drive: Comix Zone (Sega). Два формати.
#  1) LZSS бітовим потоком (слова, старший біт першим): 1 + 8 біт — байт як є;
#     0 + 10 біт позиції в кільці 1 КБ (0 — кінець) + 4 біти (довжина − 2).
#     Тайли: [розмір (слово)][потік]; карти: [ширина][висота][потік], розмір = ш×в×2.
#     Карта може йти одразу за кінцем потоку попереднього блоку (гра читає їх поспіль).
#  2) Пакети слів зі словником: таблиця [зсув бази][записи по 6 байт: пакет, індекс A4,
#     зсув літералів, зсув команд]; база — довгі зсуви пакетів. На початку пакета —
#     словник (до 256 слів), далі слова-літерали записів і потоки команд.
# =====================================================================
_CZL_SIG = bytes.fromhex('3403524016f1200052420242' '03ff')

_CZB_SIG = bytes.fromhex('2448d4d874007600d0403200d040d041d0c070001018d040d040d5f2')

CZ_FORMATS = ('czl', 'czm', 'czb')

def czl_stream(rom, p, max_out=0x10000):
    """Потік Comix Zone LZSS із позиції p. Повертає (дані, кінець потоку) або None."""
    n = len(rom)
    v = k = 0
    if p & 1:
        if p >= n:
            return None
        v, k, p = rom[p], 8, p + 1
    out = bytearray()

    def bits(c):
        nonlocal v, k, p
        r = 0
        for _ in range(c):
            if k == 0:
                if p + 2 > n:
                    raise IndexError
                v, k, p = (rom[p] << 8) | rom[p + 1], 16, p + 2
            k -= 1
            r = (r << 1) | ((v >> k) & 1)
        return r
    try:
        while True:
            if bits(1):
                out.append(bits(8))
            else:
                pos = bits(10)
                if pos == 0:
                    break
                ln = bits(4) + 2
                d = (len(out) & 0x3FF) - pos
                if d <= 0:
                    d += 0x400
                s = len(out) - d
                if s < 0:
                    return None
                for i in range(ln):
                    out.append(out[s + i])
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), p

def czl_decompress(rom, off, max_out=0x10000):
    """Тайли: [розмір][потік]. Повертає (дані, стиснений_розмір) або None."""
    if off & 1 or off + 4 > len(rom):
        return None
    s = (rom[off] << 8) | rom[off + 1]
    if s < 2 or s & 1 or s > max_out:
        return None
    r = czl_stream(rom, off + 2, s)
    if not r or len(r[0]) != s:
        return None
    return r[0], r[1] - off

def czm_decompress(rom, off, max_out=0x10000):
    """Карта: [ширина][висота][потік], розмір = ширина × висота × 2."""
    if off & 1 or off + 6 > len(rom):
        return None
    w = (rom[off] << 8) | rom[off + 1]
    h = (rom[off + 2] << 8) | rom[off + 3]
    if not (1 <= w <= 128 and 1 <= h <= 128) or w * h * 2 > max_out:
        return None
    s = w * h * 2
    r = czl_stream(rom, off + 4, s)
    if not r or len(r[0]) != s:
        return None
    return r[0], r[1] - off

def czl_pack(data):
    """Пакувальник потоку Comix Zone LZSS (оптимальний розбір). Позиція 0 у кільці не
    використовується (це ознака кінця), відстань — 1…1023."""
    data = bytes(data)
    n = len(data)
    best_len = [0] * n
    best_pos = [0] * n
    heads = {}
    for i in range(n - 1):
        key = data[i:i + 2]
        lst = heads.get(key)
        if lst:
            lim = min(17, n - i)
            bl = bp = 0
            for s in reversed(lst[-256:]):
                if i - s > 1023:
                    break
                if not s & 0x3FF:
                    continue
                L = 2
                while L < lim and data[s + L] == data[i + L]:
                    L += 1
                if L > bl:
                    bl, bp = L, s & 0x3FF
                    if L == lim:
                        break
            best_len[i], best_pos[i] = bl, bp
        else:
            lst = heads[key] = []
        lst.append(i)
        if len(lst) > 2048:
            del lst[:1024]
    cost = [0] * (n + 1)
    choice = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, ch = 9 + cost[i + 1], 1
        for L in range(2, best_len[i] + 1):
            v = 15 + cost[i + L]
            if v < c:
                c, ch = v, L
        cost[i], choice[i] = c, ch
    out = bytearray()
    acc = k = 0

    def put(v, c):
        nonlocal acc, k
        acc = (acc << c) | v
        k += c
        while k >= 16:
            k -= 16
            out.extend(((acc >> k) & 0xFFFF).to_bytes(2, 'big'))
        acc &= (1 << k) - 1
    i = 0
    while i < n:
        L = choice[i]
        if L == 1:
            put(0x100 | data[i], 9)
        else:
            put((best_pos[i] << 4) | (L - 2), 15)
        i += L
    put(0, 11)              # ознаку кінця гра читає завжди (навіть коли розмір кратний 1 КБ)
    if k:
        out.extend(((acc << (16 - k)) & 0xFFFF).to_bytes(2, 'big'))
    return bytes(out)

def czl_compress(data):
    if len(data) & 1 or not data or len(data) > 0xFFFE:
        raise ValueError('Розмір тайлів Comix Zone має бути парним і не більшим за 65 534 байти.')
    return len(data).to_bytes(2, 'big') + czl_pack(data)

def czm_compress(data, hdr):
    """hdr — 4 байти заголовка оригіналу (ширина, висота)."""
    w = (hdr[0] << 8) | hdr[1]
    h = (hdr[2] << 8) | hdr[3]
    if len(data) != w * h * 2:
        raise ValueError('Карта Comix Zone має розмір %d×%d слів = %d байт, а нові дані — %d байт.' % (w, h, w * h * 2, len(data)))
    return bytes(hdr[:4]) + czl_pack(data)

def czl_scan(rom):
    """Блоки формату 1: за 32-бітними вказівниками і ланцюжками «блок одразу після блоку».
    Записи: [зсув, розмір, стиснено, 'czl'|'czm', None|'chain']."""
    n = len(rom)
    if n < 8 or rom.find(_CZL_SIG) < 0:
        return []
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w for w in a if 0x200 <= w < n - 6 and not w & 1)
    res = {}

    def probe(o):
        r = czl_decompress(rom, o)
        if r and len(r[0]) >= 32:
            return [o, len(r[0]), r[1], 'czl', None]
        r = czm_decompress(rom, o)
        if r:
            return [o, len(r[0]), r[1], 'czm', None]
        return None
    for o in sorted(cand):
        e = probe(o)
        if e:
            res[o] = e
    todo = list(res)
    while todo:
        o = todo.pop()
        q = o + res[o][2]
        if q in res:
            continue
        e = probe(q)
        if e and e[1] >= 64:
            e[4] = 'chain'
            res[q] = e
            todo.append(q)
    return sorted(res.values(), key=lambda e: e[0])

def czl_chain_tail(entries, off, clen):
    """Блоки-ланцюжок одразу за блоком: (кінець, кількість) — їх треба тримати впритул до нього."""
    by = {e[0]: e for e in entries if entry_fmt(e) in ('czl', 'czm')}
    q, k = off + clen, 0
    while q in by and len(by[q]) > 4 and by[q][4] == 'chain':
        q += by[q][2]
        k += 1
    return q, k

def _s16(v):
    return v - 0x10000 if v & 0x8000 else v

def czb_locate(rom, tab, idx):
    """Запис idx таблиці tab: (база пакета, A4, літерали A3, команди A0)."""
    base = tab + _s16((rom[tab] << 8) | rom[tab + 1])
    rec = tab + 2 + 6 * idx
    pk, a4i = rom[rec], rom[rec + 1]
    a2 = base + struct.unpack_from('>i', rom, base + 4 * pk)[0]
    return (a2, a2 + 2 * a4i, a2 + _s16((rom[rec + 2] << 8) | rom[rec + 3]),
            a2 + _s16((rom[rec + 4] << 8) | rom[rec + 5]))

def czb_decode(rom, a2, a4, a3, a0, max_out=0x10000):
    """Повертає (дані, (кінець команд, кінець літералів, кінець A4)) або None."""
    out = bytearray()
    n = len(rom)
    if not (0 <= a2 and a0 < n and a3 <= n and a4 <= n):
        return None

    def dw(b):
        return rom[a2 + 2 * b:a2 + 2 * b + 2]
    try:
        while True:
            c = rom[a0]
            a0 += 1
            if c <= 0x1D:
                out += bytes(2 * (c + 1))
            elif c <= 0x49:
                for _ in range(c - 0x1D):
                    out += dw(rom[a0])
                    a0 += 1
            elif c <= 0x53:
                k = 2 * (c - 0x49)
                out += rom[a3:a3 + k]
                a3 += k
            elif c <= 0x67:
                for _ in range(c - 0x53):
                    out += b'\x00\x00' + dw(rom[a0])
                    a0 += 1
            elif c <= 0x6F:
                for _ in range(c - 0x67):
                    out += b'\x00\x00' + rom[a3:a3 + 2]
                    a3 += 2
            elif c <= 0x75:
                out += (b'\x00\x00' + dw(rom[a0])) * (c - 0x6D)
                a0 += 1
            elif c <= 0x7B:
                out += dw(rom[a0]) * (c - 0x73)
                a0 += 1
            elif c <= 0xA7:
                out += rom[a3:a3 + 2]
                a3 += 2
                for _ in range(c - 0x7B):
                    out += dw(rom[a0])
                    a0 += 1
            elif c <= 0xD1:
                out += rom[a3:a3 + 2] + dw(rom[a0]) + rom[a3 + 2:a3 + 4]
                a3 += 4
                a0 += 1
                j = c - 0x8B                # далі — команда j основної таблиці
                if j <= 0x1D:
                    out += bytes(2 * (j + 1))
                else:
                    for _ in range(j - 0x1D):
                        out += dw(rom[a0])
                        a0 += 1
            elif c <= 0xE7:
                k = 2 * (3 + c - 0xD2)
                out += rom[a4:a4 + k]
                a4 += k
            elif c <= 0xF3:
                for _ in range(c - 0xE5):
                    out += b'\x00\x00' + rom[a4:a4 + 2]
                    a4 += 2
            elif c >= 0xF8:
                break
            else:
                return None
            if len(out) > max_out or a0 > n or a3 > n or a4 > n:
                return None
    except IndexError:
        return None
    return bytes(out), (a0, a3, a4)

def czb_decompress(rom, tab, idx):
    loc = czb_locate(rom, tab, idx)
    r = czb_decode(rom, *loc)
    return (r[0], r[1][0] - loc[3]) if r else None

def czb_table_info(rom, tab):
    """(база, кількість записів, кількість пакетів, зсуви пакетів) або None."""
    n = len(rom)
    if tab + 8 > n:
        return None
    w = (rom[tab] << 8) | rom[tab + 1]
    if w < 8 or w & 0x8000 or (w - 2) % 6 or tab + w + 4 > n:
        return None
    nrec = (w - 2) // 6
    npk = max(rom[tab + 2:tab + w:6]) + 1
    base = tab + w
    if base + 4 * npk > n:
        return None
    offs = struct.unpack_from('>%di' % npk, rom, base)
    if any(o & 1 or not 0 <= base + o < n for o in offs):
        return None
    return base, nrec, npk, offs

def czb_tables(rom):
    """Таблиці формату 2: {зсув таблиці: [(дані, кінці потоків), …]}. Усі записи таблиці
    розпаковуються в однаковий розмір (кадр спрайта чи шматок рівня)."""
    n = len(rom)
    if n < 8 or rom.find(_CZB_SIG) < 0:
        return {}
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w for w in a if 0x200 <= w < n - 8 and not w & 1)
    tabs = {}
    for t in sorted(cand):
        w = (rom[t] << 8) | rom[t + 1]
        if w < 14 or w & 0x8000 or (w - 2) % 6 or t + w + 4 > n:
            continue
        # швидка перевірка перших двох записів, потім — усієї таблиці
        try:
            r0 = czb_decode(rom, *czb_locate(rom, t, 0))
            r1 = czb_decode(rom, *czb_locate(rom, t, 1))
        except (IndexError, struct.error):
            continue
        if not r0 or not r1 or len(r0[0]) < 64 or len(r0[0]) & 31 or len(r0[0]) != len(r1[0]):
            continue
        info = czb_table_info(rom, t)
        if not info:
            continue
        recs = []
        for i in range(info[1]):
            loc = czb_locate(rom, t, i)
            if loc[0] & 1 or loc[1] & 1 or loc[2] & 1:       # слова на 68000 — лише за парними адресами
                break
            r = czb_decode(rom, *loc)
            if not r or len(r[0]) != len(r0[0]):
                break
            recs.append(r)
        else:
            tabs[t] = recs
    return tabs

def czb_scan(rom):
    """Записи: [зсув команд, розмір, довжина команд, 'czb', (таблиця, індекс)]."""
    res = []
    for t, recs in czb_tables(rom).items():
        for i, (d, ends) in enumerate(recs):
            a0 = czb_locate(rom, t, i)[3]
            res.append([a0, len(d), ends[0] - a0, 'czb', (t, i)])
    return res

def cz_scan(rom):
    return czl_scan(rom) + czb_scan(rom)

def czb_encode(data, D, b=0, wc=1, wl=1):
    """Оптимальне кодування слів data командами формату 2. D — слова словника пакета
    (індекс — байт; A4 читає їх поспіль від b). wc/wl — вага байтів команд і літералів.
    Повертає (команди, літерали)."""
    W = [(data[i] << 8) | data[i + 1] for i in range(0, len(data) & ~1, 2)]
    n = len(W)
    nd = len(D)
    di = {}
    for k, w in enumerate(D[:256]):
        di.setdefault(w, k)
    zr = [0] * (n + 1)
    dr = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        zr[i] = zr[i + 1] + 1 if W[i] == 0 else 0
        dr[i] = dr[i + 1] + 1 if W[i] in di else 0
    pz = [0] * (n + 2)
    pl = [0] * (n + 2)
    prr = [0] * (n + 2)
    for i in range(n - 2, -1, -1):
        if W[i] == 0:
            pl[i] = pl[i + 2] + 1
            pz[i] = pz[i + 2] + 1 if W[i + 1] in di else 0
            prr[i] = prr[i + 2] + 1 if i + 3 < n and W[i + 2] == 0 and W[i + 3] == W[i + 1] else 1
    rr = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        rr[i] = rr[i + 1] + 1 if W[i + 1] == W[i] else 1
    T = []
    for i in range(n):
        L = {}

        def add(cc, cl, step, op, k):
            v = cc * wc + cl * wl
            if step not in L or v < L[step][0]:
                L[step] = (v, step, op, k)
        for k in range(1, min(30, zr[i]) + 1):
            add(1, 0, k, 'z', k)
        for k in range(1, min(44, dr[i]) + 1):
            add(1 + k, 0, k, 'd', k)
        for k in range(1, min(10, n - i) + 1):
            add(1, 2 * k, k, 'l', k)
        for k in range(1, min(20, pz[i]) + 1):
            add(1 + k, 0, 2 * k, 'pd', k)
        for k in range(1, min(8, pl[i]) + 1):
            add(1, 2 * k, 2 * k, 'pl', k)
        if W[i] == 0 and i + 1 < n and W[i + 1] in di:
            for k in range(3, min(8, prr[i]) + 1):
                add(2, 0, 2 * k, 'pr', k)
        if W[i] in di:
            for k in range(3, min(8, rr[i]) + 1):
                add(2, 0, k, 'r', k)
        if i + 1 < n:
            for k in range(1, min(44, dr[i + 1]) + 1):
                add(1 + k, 2, 1 + k, 'ld', k)
        if i + 3 <= n and W[i + 1] in di:
            j = i + 3
            if zr[j] >= 30:
                add(2, 4, 33, 'ldlz', 0)
            for k in range(1, min(41, dr[j]) + 1):
                add(2 + k, 4, 3 + k, 'ldld', k)
        T.append(list(L.values()))
    memo = {}

    def runs(i, p):
        out = []
        k = 0
        while k < 24 and i + k < n and p + k < nd and W[i + k] == D[p + k]:
            k += 1
        for m in range(3, k + 1):
            out.append((wc, m, p + m, 'a', m))
        k = 0
        while k < 14 and i + 2 * k + 1 < n and p + k < nd and W[i + 2 * k] == 0 and W[i + 2 * k + 1] == D[p + k]:
            k += 1
        for m in range(3, k + 1):
            out.append((wc, 2 * m, p + m, 'ap', m))
        return out

    def f(i, p):
        if i >= n:
            return wc
        key = (i, p)
        got = memo.get(key)
        if got is not None:
            return got[0]
        bv = 1 << 40
        h = None
        for v, step, op, k in T[i]:
            c = v + (wc if i + step >= n else f(i + step, p))
            if c < bv:
                bv, h = c, (op, k, step, p)
        for v, step, np_, op, k in runs(i, p):
            c = v + (wc if i + step >= n else f(i + step, np_))
            if c < bv:
                bv, h = c, (op, k, step, np_)
        memo[key] = (bv, h)
        return bv
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 4 * n + 200))
    try:
        for i in range(n - 1, -1, -1):      # знизу вгору, щоб рекурсія була неглибокою
            f(i, b)
        cmd = bytearray()
        lit = bytearray()
        i, p = 0, b
        while i < n:
            op, k, step, np_ = memo[(i, p)][1]
            if op == 'z':
                cmd.append(k - 1)
            elif op == 'd':
                cmd.append(0x1D + k)
                cmd += bytes(di[W[i + q]] for q in range(k))
            elif op == 'l':
                cmd.append(0x49 + k)
                for q in range(k):
                    lit += W[i + q].to_bytes(2, 'big')
            elif op == 'pd':
                cmd.append(0x53 + k)
                cmd += bytes(di[W[i + 2 * q + 1]] for q in range(k))
            elif op == 'pl':
                cmd.append(0x67 + k)
                for q in range(k):
                    lit += W[i + 2 * q + 1].to_bytes(2, 'big')
            elif op == 'pr':
                cmd += bytes((0x6D + k, di[W[i + 1]]))
            elif op == 'r':
                cmd += bytes((0x73 + k, di[W[i]]))
            elif op == 'ld':
                cmd.append(0x7B + k)
                lit += W[i].to_bytes(2, 'big')
                cmd += bytes(di[W[i + 1 + q]] for q in range(k))
            elif op in ('ldlz', 'ldld'):
                cmd += bytes((0xA8 + k, di[W[i + 1]]))
                lit += W[i].to_bytes(2, 'big') + W[i + 2].to_bytes(2, 'big')
                cmd += bytes(di[W[i + 3 + q]] for q in range(k))
            elif op == 'a':
                cmd.append(0xD2 + k - 3)
            else:
                cmd.append(0xE5 + k)
            i += step
            p = np_
    finally:
        sys.setrecursionlimit(old)
    cmd.append(0xFF)
    return bytes(cmd), bytes(lit)

def czb_table_pointers(rom, tab):
    """Вказівники на таблицю записів: повні 32-бітні адреси на парних позиціях (LEA у коді гри
    чи довге слово в даних рівня). 24-бітний збіг для таких адрес дає забагато випадкових."""
    pat = tab.to_bytes(4, 'big')
    res = []
    i = rom.find(pat)
    while i >= 0:
        if not i & 1:
            res.append(i)
        i = rom.find(pat, i + 1)
    return res

def czb_relocate(rom, tab, idx, data, T):
    """Копія таблиці за адресою T (парна) з новим пакетом для запису idx: власний словник,
    літерали й команди. Старі пакети лишаються на місці (зсуви — 32-бітні, від нової бази).
    Повертає (байти, адреса потоку команд нового запису) або рядок-причину."""
    info = czb_table_info(rom, tab)
    if not info:
        return 'Таблицю записів не прочитано.'
    if T & 1:
        return 'Адреса має бути парною.'
    base, nrec, npk, offs = info
    w = 2 + 6 * nrec
    size = len(czb_decompress(rom, tab, idx)[0])
    if len(data) != size:
        return 'Гра розпаковує сюди рівно %d байт — нові дані мають бути того самого розміру (зараз %d).' % (size, len(data))
    recs = bytearray(rom[tab + 2:tab + w])
    # пакети, додані Rozpack раніше: таблиця вже перенесена (перший пакет — перед базою), вони — після неї
    private = {k for k in range(npk) if offs[0] < 0 < offs[k]}
    ends = {}
    for i in range(nrec):
        pk = recs[6 * i]
        if pk in private:
            loc = czb_locate(rom, tab, i)
            r = czb_decode(rom, *loc)
            if r:
                ends[pk] = max(ends.get(pk, 0), r[1][0], r[1][1], r[1][2])
    pk_old = recs[6 * idx]
    if pk_old in private and sum(1 for i in range(nrec) if recs[6 * i] == pk_old) == 1:
        pk_new = pk_old                  # власний пакет цього запису — замінюємо
    else:
        pk_new = npk
    npk2 = max(npk, pk_new + 1)
    if npk2 > 256:
        return 'У таблиці вже 256 пакетів — більше додати не можна.'
    # словник нового пакета: найчастіші ненульові слова
    cnt = {}
    for j in range(0, len(data), 2):
        v = (data[j] << 8) | data[j + 1]
        if v:
            cnt[v] = cnt.get(v, 0) + 1
    D = [v for v, c in sorted(cnt.items(), key=lambda x: -x[1]) if c > 1][:256]
    cmd, lit = czb_encode(data, D, 0)
    pack = b''.join(v.to_bytes(2, 'big') for v in D) + lit + cmd
    nbase = T + w
    p = nbase + 4 * npk2
    body = bytearray()
    newoffs = [base + o - nbase for o in offs] + [0] * (npk2 - npk)
    for k in sorted(private):
        if k == pk_new:
            continue
        a2 = base + offs[k]
        chunk = bytes(rom[a2:ends.get(k, a2)])
        newoffs[k] = p + len(body) - nbase
        body += chunk + (b'\x00' if len(chunk) & 1 else b'')
    newoffs[pk_new] = p + len(body) - nbase
    a2n = p + len(body)
    body += pack
    recs[6 * idx:6 * idx + 6] = bytes((pk_new, 0)) + struct.pack('>hh', 2 * len(D), 2 * len(D) + len(lit))
    if any(not -0x80000000 <= o < 0x80000000 for o in newoffs):
        return 'Зсув пакета не вміщується в 32 біти.'
    out = w.to_bytes(2, 'big') + bytes(recs) + struct.pack('>%di' % npk2, *newoffs) + bytes(body)
    return out, a2n + 2 * len(D) + len(lit)

def czb_plan(rom, tab, idx, data):
    """Як записати нові дані запису на місце старого. Повертає (записи [(зсув, байти)], новий
    запис таблиці (6 байт), стиснений розмір) або рядок із причиною, чому не вміщується."""
    if len(data) & 1:
        return 'Дані цього формату складаються зі слів — розмір має бути парним.'
    a2, a4, a3, a0 = czb_locate(rom, tab, idx)
    r = czb_decode(rom, a2, a4, a3, a0)
    if not r:
        return 'Запис таблиці не читається.'
    e0, e3, _ = r[1]
    if len(data) != len(r[0]):
        return 'Гра розпаковує сюди рівно %d байт — нові дані мають бути того самого розміру (зараз %d).' % (len(r[0]), len(data))
    # межа словника: початок найпершого потоку літералів чи команд у цьому пакеті
    lo = None
    w = (rom[tab] << 8) | rom[tab + 1]
    for i in range((w - 2) // 6):
        b2, _b4, b3, b0 = czb_locate(rom, tab, i)
        if b2 != a2:
            continue
        rr = czb_decode(rom, b2, _b4, b3, b0)
        if not rr:
            continue
        for s, e in ((b3, rr[1][1]), (b0, rr[1][0])):
            if e > s and (lo is None or s < lo):
                lo = s
    nd = max(0, min(512, ((lo if lo is not None else a2 + 0x200) - a2) // 2))
    D = list(struct.unpack_from('>%dH' % nd, rom, a2)) if nd else []
    b = (a4 - a2) // 2
    if b >= nd:
        b = 0
    rec = tab + 2 + 6 * idx
    for wc, wl in ((1, 1), (1, 2), (2, 1), (1, 4), (4, 1), (1, 16), (16, 1)):
        cmd, lit = czb_encode(data, D, b, wc, wl)
        opts = [(a3, a0)] if len(lit) <= e3 - a3 and len(cmd) <= e0 - a0 else []
        for s, e in ((a0, e0), (a3, e3)):
            p = (s + 1) & ~1
            if p + len(lit) + len(cmd) <= e:
                opts.append((p, p + len(lit)))
        p = (a0 + 1) & ~1
        if p + len(lit) <= e0 and len(cmd) <= e3 - a3:
            opts.append((p, a3))
        if opts:
            n3, n0 = opts[0]
            if not lit:
                n3 = a3
            if not (-0x8000 <= n3 - a2 < 0x8000 and -0x8000 <= n0 - a2 < 0x8000):
                continue
            newrec = bytes((rom[rec], b)) + struct.pack('>hh', n3 - a2, n0 - a2)
            return [(n3, lit), (n0, cmd)], newrec, len(cmd) + len(lit)
    return ('Не поміщається на місце оригіналу: потрібно %d байт, а є %d. Нові слова, яких немає у словнику '
            'пакета, займають по 2 байти — спростіть графіку або використайте кольори оригіналу.'
            % (len(cmd) + len(lit), (e0 - a0) + (e3 - a3)))

class ComixChainFmt(MDGameFmt):
    """Comix Zone LZSS: блоки-ланцюжок, що йдуть одразу за цим, переносяться разом із ним."""

    def meta_lines(self, app, e):
        if len(e) > 4 and e[4] == 'chain':
            return ['читається одразу після попереднього блоку']
        return None

    def dialog_init(self, dlg):
        q, _k = czl_chain_tail(dlg.app.entries, dlg.entry[0], dlg.entry[2])
        dlg.tail = bytes(dlg.app.rom[dlg.entry[0] + dlg.entry[2]:q])

    def in_place(self, dlg):
        return dlg.meta == 'chain' or Fmt.in_place(self, dlg)

    def in_place_why(self, dlg):
        return 'гра читає його одразу після попереднього блоку'

    def avail(self, dlg):
        return dlg.entry[2] + len(dlg.tail)

    def blob(self, dlg, d, comp):
        key = (comp, len(d), None)
        if key not in dlg.cache:
            try:
                st = czl_compress(d) if self.kind == 'czl' else czm_compress(d, bytes(dlg.app.rom[dlg.entry[0]:dlg.entry[0] + 4]))
                dlg.cache[key] = (st + dlg.tail, None)
            except ValueError as ex:
                dlg.cache[key] = (bytes(d), str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def room(self, app, entry):
        return czl_chain_tail(app.entries, entry[0], entry[2])[0] - entry[0]

    def pack_for(self, rom, e, data):
        return czl_compress(data) if self.kind == 'czl' else czm_compress(data, bytes(rom[e[0]:e[0] + 4]))

class ComixDictFmt(MDGameFmt):
    """Comix Zone, словниковий формат: команди й літерали — на місце старих; якщо не вміщується,
    таблиця записів переноситься з окремим пакетом для цього запису."""

    def meta_lines(self, app, e):
        if len(e) > 4 and isinstance(e[4], tuple):
            tab, idx = e[4]
            return ['табл. %s #%d  ·  вказівників на таблицю: %d' % (hx(tab), idx, len(czb_table_pointers(app.rom, tab)))]
        return None

    def dialog_pointers(self, dlg):
        return czb_table_pointers(dlg.app.rom, dlg.meta[0])

    def in_place(self, dlg):
        return not dlg.ptrs

    def in_place_why(self, dlg):
        return 'вказівника на таблицю записів не знайдено'

    def rep_text(self, dlg):
        return 'Переписати вказівники на таблицю записів (%d)' % len(dlg.ptrs)

    def initial_target(self, dlg):
        dlg.blob()
        if dlg.err and not dlg.in_place:
            return dlg.end_target()
        return None

    def end_target(self, dlg):
        rom = dlg.app.rom
        n = len(rom)
        tab = dlg.meta[0]
        info = czb_table_info(rom, tab)
        if info and info[3][0] < 0:
            # таблицю вже переносив Rozpack: якщо за нею лише порожнє місце — перебудовуємо там само
            base, nrec, npk, offs = info
            end_ = base + 4 * npk
            for i in range(nrec):
                if offs[rom[tab + 2 + 6 * i]] > 0:
                    r = czb_decode(rom, *czb_locate(rom, tab, i))
                    if r:
                        end_ = max(end_, *r[1])
            if not bytes(rom[end_:]).strip(b'\xff'):
                return tab
        return unique_ptr_target(rom, ((n + 1) & ~1) + 0x20)

    def free_target(self, dlg):
        rom = dlg.app.rom
        need = len(self.blob_at(dlg, len(rom) & ~1))
        fs = free_space_start(rom, need + dlg.slack() + 0x40)
        if fs is None:
            return None
        fs = unique_ptr_target(rom, fs)
        return fs if fs + need <= len(rom) else None

    def avail(self, dlg):
        return getattr(dlg, 'czb_room', dlg.entry[2])

    def blob_at(self, dlg, t):
        """Нова таблиця записів для адреси t; помилку кладе в dlg.err."""
        d = dlg.cur_data()
        key = ('czbmv', t, bytes(d))
        if key not in dlg.cache:
            r = czb_relocate(dlg.app.rom, dlg.meta[0], dlg.meta[1], d, t)
            dlg.cache[key] = (b'', r, None) if isinstance(r, str) else (r[0], None, r[1])
        blob, dlg.err, dlg.czb_new_a0 = dlg.cache[key]
        return blob

    def blob(self, dlg, d, comp):
        tgt = parse_hex(dlg.v_target.get()) if hasattr(dlg, 'v_target') else dlg.entry[0]
        if tgt is not None and tgt != dlg.entry[0]:
            dlg.czb_plan_ = None
            return self.blob_at(dlg, tgt)
        key = ('czb', bytes(d))
        if key not in dlg.cache:
            try:
                tab, idx = dlg.meta
                a2, a4, a3, a0 = czb_locate(dlg.app.rom, tab, idx)
                r0 = czb_decode(dlg.app.rom, a2, a4, a3, a0)
                dlg.czb_room = (r0[1][0] - a0) + (r0[1][1] - a3) if r0 else 0
                plan = czb_plan(dlg.app.rom, tab, idx, d)
                if isinstance(plan, str):
                    if dlg.ptrs and plan.startswith('Не поміщається'):
                        plan += ' Або виберіть «У кінець ROM»: таблицю записів буде скопійовано з окремим пакетом для цього запису.'
                    dlg.cache[key] = (b'', plan)
                else:
                    dlg.cache[key] = (b''.join(x[1] for x in plan[0]), None)
                    dlg.cache[key + ('plan',)] = plan
            except ValueError as ex:
                dlg.cache[key] = (bytes(d), str(ex))
        blob, dlg.err = dlg.cache[key]
        dlg.czb_plan_ = dlg.cache.get(key + ('plan',))
        return blob

    def place_lines(self, dlg, tgt, blob, lines):
        if tgt == dlg.entry[0]:
            if not dlg.err:
                lines.append('Дані поміщаються на місце оригіналу (команди й слова-літерали запису; словник пакета не змінюється).')
            return False
        lines.append('Таблицю записів %s буде скопійовано сюди з окремим пакетом (словник, літерали, команди) для цього запису; '
                     'решта записів читатиме старі пакети.' % hx(dlg.meta[0]))
        if tgt != dlg.meta[0] and dlg.app.rom.find(tgt.to_bytes(4, 'big')) >= 0:
            lines.append('Ці 4 байти адреси вже трапляються в ROM — пізніше Rozpack може сплутати їх із вказівником. '
                         'Краще «У кінець ROM».')
            return True
        return False

    def before_apply(self, dlg, moved):
        dlg.app.czb_pending = ('in', dlg.czb_plan_) if not moved else ('mv', dlg.czb_new_a0)

    def pack_for(self, rom, e, data):
        return NotImplemented      # вставка змінює запис таблиці і пакет словника

    def apply(self, app, entry, blob, target, ptrs, compressed, data_len, mode2):
        # команди й літерали — на місце старих, запис таблиці оновлюється
        pend = getattr(app, 'czb_pending', None)
        app.czb_pending = None
        if not pend or not pend[1]:
            return True
        tab, idx = entry[4]
        if pend[0] == 'in':
            writes, newrec, total = pend[1]
            for p, bts in writes:
                app.rom[p:p + len(bts)] = bts
            app.rom[tab + 2 + 6 * idx:tab + 8 + 6 * idx] = newrec
            na0 = writes[1][0]
            msg = 'Вставлено %s байт на місце запису #%d таблиці %s' % (fmt(total), idx, hx(tab))
        else:
            # нова таблиця записів з окремим пакетом для цього запису
            na0 = pend[1]
            end = target + len(blob)
            if end > len(app.rom):
                app.rom.extend(b'\xFF' * (app.grown_size(end) - len(app.rom)))
            app.rom[target:end] = blob
            for p in ptrs:
                app.rom[p:p + 4] = target.to_bytes(4, 'big')
            msg = ('Таблицю записів перенесено: %s → %s (%s байт), переписано вказівників: %d'
                   % (hx(tab), hx(target), fmt(len(blob)), len(ptrs)))
        app.modified = True
        ents = merge_entries(app.rom, [e for e in app.entries if entry_fmt(e) not in CZ_FORMATS], app.platform)
        app.new_offs.add(na0)
        app.fill_list(ents, select_off=na0)
        app.update_fileinfo()
        app.set_status(msg + '. Збережіть ROM (Ctrl+S).')
        return True


# =====================================================================
#  Mega Drive: Sonic the Hedgehog 2 (Sonic Team / Sega). Kosinski (формат ядра), але адреси — 16-бітні
#  зсуви від початку таблиці (розкладки рівнів), або блок вказано в коді: lea блок,a0 / … / bsr KosDec.
#  (Saxman — стиснення музики й звукового драйвера — не підтримується: Rozpack лише для графіки.)
# =====================================================================
_KOSDEC_SIG = bytes.fromhex('558f1f5800011e983a17780f')


def _segments(rom):
    """Початки ігор у збірці (Sonic Compilation: кожна гра — своя частина по 1 МБ із власним
    заголовком SEGA); для звичайного рому — лише 0."""
    seg = [0]
    for s in range(0x100000, len(rom) - 0x200, 0x100000):
        if rom[s + 0x100:s + 0x104] == b'SEGA':
            seg.append(s)
    return seg


def _kosdec_targets(rom):
    """Адреси розпаковувача Kosinski і переходів на нього (jmp/bra) — у кожній грі збірки."""
    t = set()
    for s in _segments(rom):
        lim = min(len(rom), s + 0x80000)
        k = rom.find(_KOSDEC_SIG, s, lim)
        if k < 0:
            continue
        t.add(k)
        for i in range(s, lim - 6, 2):
            w = rom[i:i + 2]
            if w == b'\x4e\xf9' and int.from_bytes(rom[i + 2:i + 6], 'big') == k:
                t.add(i)
            elif w == b'\x60\x00' and i + 2 + int.from_bytes(rom[i + 2:i + 4], 'big', signed=True) == k:
                t.add(i)
    return t


def _calls_to(rom, targets, lim=0x80000):
    res = []
    for s in _segments(rom):
        for i in range(s, min(len(rom), s + lim) - 6, 2):
            w = rom[i:i + 2]
            if w in (b'\x4e\xb9', b'\x4e\xf9') and int.from_bytes(rom[i + 2:i + 6], 'big') in targets:
                res.append(i)
            elif (w in (b'\x61\x00', b'\x60\x00', b'\x4e\xba') and
                  i + 2 + int.from_bytes(rom[i + 2:i + 4], 'big', signed=True) in targets):
                res.append(i)
            elif rom[i] in (0x61, 0x60) and rom[i + 1] not in (0, 0xFF) and i + 2 + ((rom[i + 1] ^ 0x80) - 0x80) in targets:
                res.append(i)
    return res


def kos_code_refs(rom, targets=None):
    """Блоки Kosinski, вказані в коді: lea блок,a0 перед викликом розпаковувача."""
    targets = _kosdec_targets(rom) if targets is None else targets
    res = set()
    for c in _calls_to(rom, targets):
        for j in range(c - 4, max(0, c - 24), -2):
            if rom[j:j + 2] == b'\x41\xf9':
                res.add(int.from_bytes(rom[j + 2:j + 6], 'big'))
                break
            if rom[j:j + 2] in (b'\x4e\x75', b'\x4e\xb9', b'\x60\x00'):
                break
    return res


def kosw_tables(rom, targets=None):
    """Таблиці 16-бітних зсувів на блоки Kosinski: lea табл,a0 / move.w (a0,d0.w),d0 / lea (a0,d0.l),a0 / … виклик."""
    targets = _kosdec_targets(rom) if targets is None else targets
    if not targets:
        return []
    calls = set(_calls_to(rom, targets))
    res = []
    pat = bytes.fromhex('3030000041f00800')
    i = rom.find(pat, 0, min(len(rom), 0x80000))
    while i >= 0:
        j = i - 6
        if j >= 0 and rom[j:j + 2] == b'\x41\xf9' and any(i + 8 <= c <= i + 24 for c in calls):
            res.append(int.from_bytes(rom[j + 2:j + 6], 'big'))
        i = rom.find(pat, i + 1, min(len(rom), 0x80000))
    return res


def kosw_entries(rom, tab):
    """[(позиція слова, адреса блоку)] таблиці: записи до першого блоку."""
    n = len(rom)
    out = []
    lo = 0x10000
    k = 0
    while tab + 2 * k + 2 <= n and 2 * k < lo:
        w = int.from_bytes(rom[tab + 2 * k:tab + 2 * k + 2], 'big')
        if not w or w & 1:
            break
        out.append((tab + 2 * k, tab + w))
        lo = min(lo, w)
        k += 1
    return out


def s2_scan(rom):
    res = []
    targets = _kosdec_targets(rom)
    if targets:
        seen = set()
        for tab in kosw_tables(rom, targets):
            for _p, a in kosw_entries(rom, tab):
                if a in seen:
                    continue
                r = kos_decompress(rom, a)
                if r and len(r[0]) >= 16:
                    seen.add(a)
                    res.append([a, len(r[0]), r[1], 'kosw', tab])
        refs = [(a, 'kos') for a in sorted(kos_code_refs(rom, targets))] + sor_tables(rom, targets)
        for a, f in refs:
            if a in seen or a & 1 or not 0x200 <= a < len(rom):
                continue
            r = (kos_decompress if f == 'kos' else eni_decompress)(rom, a)
            if r and len(r[0]) >= 16 and r[1] < len(r[0]):
                seen.add(a)
                res.append([a, len(r[0]), r[1], f, None])
    return res


# ---------------------------------------------------------------------
#  Streets of Rage: блоки, що їх гра бере з таблиць (фільтр «кратні 32» їх відсіює — це карти й дані,
#  а не тайли). 1) lea табл,a0 / movea.l 4(a0,dN),a1 / movea.l 0(a0,dN),a0 / jsr KosDec — пари
#  [джерело][адреса в ОЗП]. 2) Рівні: lea табл,a2 / … / adda.w (a2,d0.w),a2 — 16-бітні зсуви на записи
#  [VDP][Kosinski][VDP][Kosinski][Enigma][Enigma][Kosinski].
# ---------------------------------------------------------------------
_SOR_LEVEL_SIG = bytes.fromhex('d04043fa')
_SOR_LEVEL_TAIL = bytes.fromhex('33f1000000c00004d4f20000')


def sor_tables(rom, targets):
    """Записи [адреса, формат] з таблиць Streets of Rage."""
    n = len(rom)
    lim = min(n, 0x80000)
    out = []
    calls = set(_calls_to(rom, targets))
    i = rom.find(b'\x22\x70', 0, lim)
    while i >= 0:
        j = next((x for x in (i - 6, i - 8, i - 10) if x >= 0 and rom[x:x + 2] == b'\x41\xf9'), -1)
        if (j >= 0 and rom[i + 4:i + 6] == b'\x20\x70' and rom[i + 6] == rom[i + 2]
                and rom[i + 3] == 4 and rom[i + 7] == 0 and (i + 8) in calls):
            t = int.from_bytes(rom[j + 2:j + 6], 'big')
            for k in range(64):
                q = t + 8 * k
                if q + 8 > n:
                    break
                src = int.from_bytes(rom[q:q + 4], 'big')
                dst = int.from_bytes(rom[q + 4:q + 8], 'big')
                if not (0x200 <= src < n and not src & 1 and dst & 0xFF0000 == 0xFF0000):
                    break
                out.append((src, 'kos'))
        i = rom.find(b'\x22\x70', i + 1, lim)
    i = rom.find(_SOR_LEVEL_TAIL, 0, lim)
    while i >= 0:
        j = i - 16
        if j >= 0 and rom[j:j + 2] == b'\x45\xf9' and rom[j + 10:j + 14] == _SOR_LEVEL_SIG:
            t = int.from_bytes(rom[j + 2:j + 6], 'big')
            first = int.from_bytes(rom[t:t + 2], 'big')
            for k in range(min(first // 2, 64)):
                a = t + int.from_bytes(rom[t + 2 * k:t + 2 * k + 2], 'big')
                if a + 28 > n:
                    break
                for fo, f in ((4, 'kos'), (12, 'kos'), (16, 'eni'), (20, 'eni'), (24, 'kos')):
                    v = int.from_bytes(rom[a + fo:a + fo + 4], 'big')
                    if 0x200 <= v < n and not v & 1:
                        out.append((v, f))
        i = rom.find(_SOR_LEVEL_TAIL, i + 1, lim)
    return out


def free_in_range(rom, lo, hi, need):
    """Парна адреса в [lo, hi), де є need байт поспіль 00 або FF (з запасом 2 байти перед), або None."""
    lo = max(lo, 0)
    hi = min(hi, len(rom))
    for fill in (b'\xff', b'\x00'):
        pat = fill * (need + 2)
        i = rom.find(pat, lo, hi)
        if i >= 0:
            t = (i + 2 + 1) & ~1
            if t + need <= hi:
                return t
    return None



# ---------------------------------------------------------------------
#  Nemesis з таблиці 16-бітних зсувів (Ghouls'n Ghosts: заставки рівнів):
#  lea табл.l,a0 / adda.w (a0,d0.w),a0 / … / виклик розпаковувача Nemesis.
# ---------------------------------------------------------------------
_NEM_SIG = bytes.fromhex('3418e34a6404d6fc000ae54a3a427608')


def _call_target(rom, q):
    if rom[q:q + 2] in (b'\x61\x00', b'\x4e\xba'):
        return q + 2 + int.from_bytes(rom[q + 2:q + 4], 'big', signed=True)
    if rom[q:q + 2] == b'\x4e\xb9':
        return int.from_bytes(rom[q + 2:q + 6], 'big')
    if rom[q:q + 2] == b'\x4e\xb8':
        return int.from_bytes(rom[q + 2:q + 4], 'big', signed=True) & 0xFFFFFF
    if rom[q] == 0x61 and rom[q + 1] not in (0, 0xFF):
        return q + 2 + int.from_bytes(rom[q + 1:q + 2], 'big', signed=True)
    return None


def nemw_tables(rom):
    r = bytes(rom)
    lim = min(len(r), 0x80000)
    if r.find(_NEM_SIG, 0, lim) < 0:
        return []
    res = []
    i = r.find(b'\xd0\xf0\x00\x00', 0, lim)
    while i >= 0:
        j = i - 6
        if j >= 0 and r[j:j + 2] == b'\x41\xf9':
            for q in range(i + 4, i + 20, 2):
                t = _call_target(r, q)
                if t is not None and 0 <= t < lim and r.find(_NEM_SIG, t, t + 0x30) >= 0:
                    res.append(int.from_bytes(r[j + 2:j + 6], 'big'))
                    break
        i = r.find(b'\xd0\xf0\x00\x00', i + 1, lim)
    return res


def nemw_scan(rom):
    res = []
    seen = set()
    for tab in nemw_tables(rom):
        for _p, a in kosw_entries(rom, tab):
            if a in seen:
                continue
            try:
                x = nem_decompress(rom, a)
            except Exception:
                x = None
            if x and x[0] and len(x[0]) >= 32:
                seen.add(a)
                res.append([a, len(x[0]), x[1], 'nemw', tab])
    return res

class KosTabFmt(MDGameFmt):
    """Kosinski з таблиці 16-бітних зсувів: нове місце — у межах 64 КБ після таблиці."""

    def pointers(self, app, e):
        tab = e[4] if len(e) > 4 else None
        if not isinstance(tab, int):
            return []
        return [p for p, a in kosw_entries(app.rom, tab) if a == e[0]]

    def _range(self, dlg):
        tab = dlg.entry[4]
        return tab, tab + 0x10000

    def free_target(self, dlg):
        lo, hi = self._range(dlg)
        return free_in_range(dlg.app.rom, lo, hi, len(dlg.blob()))

    def target_problem(self, dlg, tgt):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi - len(dlg.blob()):
            return ('На блок вказує 16-бітний зсув від таблиці %s: нове місце має бути в межах %s–%s.'
                    % (hx(lo), hx(lo), hx(hi - 1)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi - len(blob):
            return ('Задалеко', 'Блок можна перенести лише в межах %s–%s (16-бітний зсув від таблиці).' % (hx(lo), hx(hi - 1)))
        return None

    def repoint(self, app, entry, target, ptrs):
        tab = entry[4]
        for p in ptrs:
            app.rom[p:p + 2] = (target - tab).to_bytes(2, 'big')
        return len(ptrs)


# =====================================================================
#  Підключення до Rozpack
# =====================================================================

# =====================================================================
#  Golden Axe II: розкладка рівня. Таблиця рівнів (LEA #таблиця,A4 перед BSR вибору) —
#  16-бітні зсуви на записи [ширина−1][висота−1][база 4 байти][слово]; від бази — сітка
#  16-бітних зсувів (від бази) на клітинки. Клітинка — RLE: пари [к-сть][байт], 0 — кінець;
#  гра бере 560 байтів (20 × 28).
# =====================================================================
_GA_RLE = bytes.fromhex('7e001e1e6700000e1c1e53471ac651cffffc60ec4e75')
_GA_LVL = _re.compile(rb'\x49\xf9(....)\x61\x00..\x42\x40\x42\x41\x10\x1c\x12\x1c\x2a\x5c\x2c\x0d', _re.S)


def ga_rle_decode(r, o, maxo=0x4000):
    try:
        out = bytearray()
        q = o
        while True:
            c = r[q]
            q += 1
            if not c:
                return bytes(out), q - o
            out += bytes((r[q],)) * c
            q += 1
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def ga_rle_encode(data):
    d = bytes(data)
    out = bytearray()
    i = 0
    while i < len(d):
        j = i
        while j < len(d) and d[j] == d[i] and j - i < 255:
            j += 1
        out += bytes((j - i, d[i]))
        i = j
    return bytes(out) + b'\x00'


def ga_scan(rom):
    r = bytes(rom)
    if r.find(_GA_RLE, 0, 0x80000) < 0:
        return []
    m = _GA_LVL.search(r, 0, 0x80000)
    if not m:
        return []
    T = struct.unpack('>I', m.group(1))[0]
    n = len(r)
    cells = {}           # абсолютна адреса клітинки → [(позиція слова, база)]
    recs = set()
    for i in range(64):
        if T + 2 * i + 2 > n:
            break
        a = T + struct.unpack('>H', r[T + 2 * i:T + 2 * i + 2])[0]
        if a + 8 > n:
            break
        w, h = r[a] + 1, r[a + 1] + 1
        base = struct.unpack('>I', r[a + 2:a + 6])[0]
        if base + 2 * w * h > n or w * h > 0x400:
            break
        if a in recs:
            continue
        good = True
        loc = []
        for k in range(w * h):
            p = base + 2 * k
            c = base + struct.unpack('>H', r[p:p + 2])[0]
            x = ga_rle_decode(r, c)
            if not x or len(x[0]) != 560:
                good = False
                break
            loc.append((c, p, base))
        if not good:
            if i >= 2:
                break
            continue
        recs.add(a)
        for c, p, b in loc:
            lst = cells.setdefault(c, [])
            if (p, b) not in lst:
                lst.append((p, b))
    res = []
    for c in sorted(cells):
        x = ga_rle_decode(r, c)
        res.append([c, len(x[0]), x[1], 'garl', {'refs': tuple(cells[c])}])
    return res


class GaRleFmt(MDGameFmt):
    """Golden Axe II: адреса клітинки — 16-бітний зсув від бази рівня."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [p for p, b in e[4]['refs']]

    def target_problem(self, dlg, tgt):
        for p, b in dlg.entry[4]['refs']:
            if not 0 <= tgt - b <= 0xFFFF:
                return ('Клітинка має лежати не далі ніж 64 КБ після початку свого рівня (%s), '
                        'а вільного місця там немає: нові дані мають уміститися на місці оригіналу '
                        '(не більше %d байтів після стиснення).' % (hx(b), dlg.entry[2]), True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p, b in entry[4]['refs']:
            if p in ptrs and 0 <= target - b <= 0xFFFF:
                struct.pack_into('>H', app.rom, p, target - b)
                k += 1
        return k

    def reprobe(self, app, e):
        x = ga_rle_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'garl', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ga_rle_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'garl', entry[4]]] if x else []


# =====================================================================
#  Shinobi III: LZ групами по 8 елементів. [слово: біти 15–14 — m, решта — к-сть груп − 1]; група — байт
#  прапорців (старшим бітом уперед: 0 — байт як є, 1 — повтор одним байтом b: відстань (b >> (4 − m)) + 1,
#  довжина (b & (2^(4 − m) − 1)) + 2). Розпаковується рівно 8 × к-сть груп елементів (кінець може
#  виходити за корисні дані). Посилання: записи [тайл VRAM][к-сть тайлів] + блок (адреса запису — у LEA
#  перед викликом або в списках записів), таблиці [к-сть тайлів][адреса блоку] і LEA адреса,A0 + виклик.
# =====================================================================
_SH_SIG = bytes.fromhex('3e18340702473fffbf42e55a72049242')
#  Sonic Crackers (прототип): той самий розпаковувач; обробник списку записів (move.w (a0)+,d7 / … /
#  lea $FF0200,a1 / … / jsr розпаковувач). Записи у списку й окремі блоки (LEA (d16,PC)) — лише на
#  місці й рівно тієї самої довжини: дописуються групи порожніх елементів (зайве розпаковане гра не бере).
_SHC_LIST = bytes.fromhex('3e183f0746fc270043f900ff0200200932183418e94a4eb9')


def sh_decode(r, o, maxo=0x10000):
    """(дані, стиснений_розмір) або None."""
    try:
        w = r[o] << 8 | r[o + 1]
        sh = 4 - (w >> 14)
        mask = (1 << sh) - 1
        q = o + 2
        out = bytearray()
        for _g in range((w & 0x3FFF) + 1):
            f = r[q]
            q += 1
            for i in range(8):
                if f & (0x80 >> i):
                    b = r[q]
                    q += 1
                    d = (b >> sh) + 1
                    if d > len(out):
                        return None
                    for _ in range((b & mask) + 2):
                        out.append(out[-d])
                else:
                    out.append(r[q])
                    q += 1
            if len(out) > maxo:
                return None
        return bytes(out), q - o
    except IndexError:
        return None


def sh_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0x10000:
        raise ValueError('Розмір даних — від 1 до 65 536 байт.')
    INF = 1 << 30
    best = None
    for m in range(4):
        sh = 4 - m
        lmx, dmx = (1 << sh) + 1, 1 << (8 - sh)
        ml = [0] * n
        md = [0] * n
        heads = {}
        for i in range(n - 1):
            key = d[i:i + 2]
            lst = heads.get(key)
            if lst:
                bl = bd = 0
                lim = min(lmx, n - i)
                for s_ in reversed(lst):
                    dist = i - s_
                    if dist > dmx:
                        break
                    L = 2
                    while L < lim and d[s_ + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, dist
                        if L == lim:
                            break
                ml[i], md[i] = bl, bd
                lst.append(i)
                if len(lst) > 600:
                    del lst[:300]
            else:
                heads[key] = [i]
        # к-сть елементів має бути кратна 8: найменша к-сть із залишком 0
        dp = [[INF] * 8 for _ in range(n + 1)]
        dp[n][0] = 0
        ch = [[0] * 8 for _ in range(n + 1)]
        for i in range(n - 1, -1, -1):
            row, c = dp[i], ch[i]
            for L in range(1, max(1, ml[i]) + 1):
                if L == 1 or L >= 2:
                    nx = dp[i + L]
                    for k in range(8):
                        v = nx[(k - 1) & 7] + 1
                        if v < row[k]:
                            row[k] = v
                            c[k] = L
        if dp[0][0] < INF and (best is None or dp[0][0] < best[0]):
            best = (dp[0][0], m, md, ch)
    if best is None or best[0] // 8 > 0x4000:
        raise ValueError('Ці дані не можна закодувати цілою кількістю груп по 8 елементів — змініть розмір.')
    items, m, md, ch = best
    sh = 4 - m
    ops = []
    i = k = 0
    while i < n:
        L = ch[i][k]
        ops.append((L, i))
        i += L
        k = (k - 1) & 7
    out = bytearray(((items // 8 - 1) | (m << 14)).to_bytes(2, 'big'))
    for g in range(0, len(ops), 8):
        fpos = len(out)
        out.append(0)
        f = 0
        for j, (L, i) in enumerate(ops[g:g + 8]):
            if L == 1:
                out.append(d[i])
            else:
                f |= 0x80 >> j
                out.append(((md[i] - 1) << sh) | (L - 2))
        out[fpos] = f
    return bytes(out)


def sh_scan(rom):
    r = bytes(rom)
    sig = r.find(_SH_SIG)
    if sig < 4:
        return []
    dec = sig - 4
    n = len(r)
    ptr = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x200 <= v < n - 8 and not v & 1:
                ptr.setdefault(v, []).append(st + 4 * k)
    cache = {}

    def dcd(o):
        if o not in cache:
            cache[o] = sh_decode(r, o)
        return cache[o]

    def w(i):
        return r[i] << 8 | r[i + 1] if 0 <= i < n - 1 else 0

    def lw(i):
        return int.from_bytes(r[i:i + 4], 'big') if 0 <= i <= n - 4 else 0

    def fits(x, c):
        return bool(x) and 0 < c <= 0x800 and 0 <= len(x[0]) - c * 32 < 200

    def rec1(q):
        if not (0x200 <= q < n - 8) or q & 1 or w(q) + w(q + 2) > 0x800:
            return False
        return fits(dcd(q + 4), w(q + 2))

    res = {}
    # 1) записи [тайл VRAM][к-сть тайлів] + блок; адреса запису — у LEA (,A0) або в списку записів
    seen = set()

    def rec_refs(q):
        return tuple(i for i in ptr.get(q, ()) if r[i - 2:i] == b'\x41\xf9' or rec1(lw(i - 4)) or rec1(lw(i + 4)))
    for p in sorted(ptr):
        if not rec_refs(p):
            continue
        q = p
        while q not in seen and q + 8 < n:
            if w(q) + w(q + 2) > 0x800:
                break
            x = dcd(q + 4)
            if not fits(x, w(q + 2)):
                break
            seen.add(q)
            res.setdefault(q, ['shr', x, rec_refs(q)])
            q = (q + 4 + x[1] + 1) & ~1
    # 2) таблиці [к-сть тайлів][адреса блоку] (крок 6 байтів; потрібен дійсний сусідній запис)
    ok = {}
    for p, locs in ptr.items():
        for i in locs:
            if fits(dcd(p), w(i - 2)):
                ok[i] = p
    for i, p in ok.items():
        if (i + 6) in ok or (i - 6) in ok:
            e = res.get(p)
            if e is None:
                res[p] = ['sht', dcd(p), (i,)]
            elif e[0] == 'sht' and i not in e[2]:
                e[2] = e[2] + (i,)
    # 3) LEA адреса,A0 [+ LEA …,A1] + виклик розпаковувача
    J = (b'\x4e\xb9' + dec.to_bytes(4, 'big'), b'\x4e\xb8' + dec.to_bytes(2, 'big') if dec < 0x8000 else b'\x00')
    for m_ in _re.finditer(rb'\x41\xf9\x00', r):
        i = m_.start()
        if i & 1 or i + 6 > n:
            continue
        a = lw(i + 2)
        if a >= n or a & 1 or a < 0x200:
            continue
        k = i + 6
        if r[k:k + 2] == b'\x43\xf9':
            k += 6
        if any(r[k:k + len(j)] == j for j in J):
            x = dcd(a)
            if x and a not in res:
                res[a] = ['shl', x, (i + 2,)]
    # 3б) LEA (d16,PC),A0 [+ LEA …,A1] + виклик (Sonic Crackers)
    for m_ in _re.finditer(rb'\x41\xfa', r):
        i = m_.start()
        if i & 1 or i + 4 > n:
            continue
        a = i + 2 + int.from_bytes(r[i + 2:i + 4], 'big', signed=True)
        if a >= n or a & 1 or a < 0x200:
            continue
        k = i + 4
        if r[k:k + 2] == b'\x43\xf9':
            k += 6
        if any(r[k:k + len(j)] == j for j in J):
            x = dcd(a)
            if x and a not in res:
                res[a] = ['shp', x, ()]
    # 4) Sonic Crackers: списки [к-сть − 1] + записи [тайл VRAM][к-сть тайлів] + блок, записи йдуть
    #    одразу один за одним (LEA список,A0 + виклик обробника списку)
    lr = r.find(_SHC_LIST)
    if lr >= 0 and r[lr + len(_SHC_LIST):lr + len(_SHC_LIST) + 4] == dec.to_bytes(4, 'big'):
        tgt = {lr}
        for i in range(0, min(n, 0x80000) - 6, 2):
            if r[i:i + 2] == b'\x60\x00' and i + 2 + int.from_bytes(r[i + 2:i + 4], 'big', signed=True) == lr:
                tgt.add(i)
        for c in _calls_to(r, tgt):
            j = c - 6
            if j < 0 or r[j:j + 2] != b'\x41\xf9':
                continue
            L = lw(j + 2)
            if not 0x200 <= L < n - 8:
                continue
            q = L + 2
            for _k in range(w(L) + 1):
                x = dcd(q + 4)
                if not x or w(q + 2) > 0x800:
                    break
                res.setdefault(q, ['shc', x, ()])
                q += 4 + x[1]
    out = []
    end = 0
    for o in sorted(res):
        kind, x, refs = res[o]
        hdr = 4 if kind in ('shr', 'shc') else 0
        if o < end:
            continue
        meta = {'refs': tuple(refs), 'n0': len(x[0])}
        if kind in ('shp', 'shc'):
            meta['room'] = x[1] + hdr
        if kind in ('shr', 'shc'):
            meta['vram'] = w(o)
            meta['cnt'] = w(o + 2)
        elif kind == 'sht':
            meta['cnt'] = w(refs[0] - 2)
        out.append([o, len(x[0]), x[1] + hdr, kind, meta])
        end = o + x[1] + hdr
    return out


def _sh_pad(st, room):
    """Доповнює потік групами по 8 порожніх байтів-літер до рівно room байтів."""
    if room <= 0 or len(st) == room:
        return st
    if len(st) > room:
        raise ValueError('Стиснені дані на %d байт довші за оригінальний блок, а блок можна замінити лише '
                         'на тому ж місці й тієї самої довжини. Спростіть графіку.' % (len(st) - room))
    extra = room - len(st)
    if extra % 9:
        raise ValueError('Не вдається доповнити стиснений потік точно до розміру оригіналу.')
    w = st[0] << 8 | st[1]
    g = (w & 0x3FFF) + extra // 9
    if g > 0x3FFF:
        raise ValueError('Забагато груп.')
    return bytes((((w & 0xC000) | g) >> 8, g & 0xFF)) + st[2:] + bytes(extra)


def sh_unpack(rom, e):
    hdr = 4 if e[3] in ('shr', 'shc') else 0
    x = sh_decode(rom, e[0] + hdr)
    return (x[0], x[1] + hdr) if x else None


def _sh_count(meta, n):
    """К-сть тайлів для заголовка: та сама, якщо розмір не змінився; інакше — повних тайлів у даних."""
    if n == meta.get('n0'):
        return meta['cnt']
    return max(1, n // 32)


class ShinobiFmt(MDGameFmt):
    """Shinobi III: адреси записів і блоків — 32-бітні (LEA, таблиці), блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt & 1:
            return ('Непарна адреса', 'Блок має починатися з парної адреси (гра читає заголовок словами).')
        if tgt != e[0] and not e[4]['refs']:
            return ('Не можна перенести', 'Вказівника на цей блок не знайдено: блок можна замінити лише на тому ж місці.')
        if tgt == e[0] and not e[4]['refs'] and len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна '
                    '(вказівника не знайдено).' % (len(blob) - e[2]))
        return None

    def update_tables(self, app, entry, blob, data_len):
        if entry[3] == 'sht' and data_len:
            c = _sh_count(entry[4], data_len)
            for p in entry[4]['refs']:
                struct.pack_into('>H', app.rom, p - 2, c)

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                app.rom[p + 1:p + 4] = target.to_bytes(3, 'big')
                k += 1
        return k

    def reprobe(self, app, e):
        x = sh_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sh_unpack(app.rom, [target] + list(entry[1:]))
        if not x:
            return []
        meta = dict(entry[4])
        meta['n0'] = len(x[0])
        if entry[3] in ('shr', 'sht'):
            meta['cnt'] = _sh_count(entry[4], len(x[0]))
        return [[target, len(x[0]), x[1], entry[3], meta]]


# =====================================================================
#  Batman Returns (MD). Розпаковувач $1E56A (a0 — потік, a1 — куди). Біти — 16-бітними словами,
#  старшим уперед. 0 + 8 бітів — байт як є. 1 — копія: довжина [0 → 2 | 1 + 2 біти v≠0 → 2+v |
#  1 00 + 4 біти v≠0 → 5+v | 1 00 0000 + 8 бітів v≠0 → 20+v | усе нулі — кінець]; далі 2 біти класу
#  відстані: 5 бітів +1, 7 бітів +$21, 9 бітів +$A1, 10 бітів +$2A1 (до 1696 байтів назад).
#  Розміру в блоці немає. Адреси — 32-бітні вказівники (таблиці рівнів, LEA перед викликом).
# =====================================================================
_BR_SIG = bytes.fromhex('7e0060087c086100008e12c151cf0008321848417e0f4241e3994a4167e67402')
_BR_DC = ((5, 1), (7, 0x21), (9, 0xA1), (10, 0x2A1))


def br_decode(r, p, cap=0x10000):
    """(дані, довжина потоку, к-сть невикористаних бітів, їх значення) або None."""
    n = len(r)
    st = [p, 0, 0]

    def bits(k):
        v = 0
        for _ in range(k):
            if not st[2]:
                if st[0] + 2 > n:
                    raise IndexError
                st[1] = r[st[0]] << 8 | r[st[0] + 1]
                st[0] += 2
                st[2] = 16
            st[2] -= 1
            v = v << 1 | (st[1] >> st[2] & 1)
        return v
    out = bytearray()
    try:
        while True:
            if not bits(1):
                out.append(bits(8))
                if len(out) > cap:
                    return None
                continue
            L = 2
            if bits(1):
                v = bits(2)
                if v:
                    L = 2 + v
                else:
                    v = bits(4)
                    if v:
                        L = 5 + v
                    else:
                        v = bits(8)
                        if not v:
                            break
                        L = 20 + v
            b, base = _BR_DC[bits(2)]
            d = bits(b) + base
            o = len(out)
            if d > o or o + L > cap:
                return None
            for k in range(L):
                out.append(out[o - d + k])
    except IndexError:
        return None
    return bytes(out), st[0] - p, st[2], st[1] & ((1 << st[2]) - 1)


def _br_lbits(L):
    return 1 if L == 2 else 3 if L <= 5 else 7 if L <= 20 else 15


def br_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    lims = (32, 0xA0, 0x2A0, 0x6A0)
    heads = {}
    best = [None] * n          # для кожного класу відстані: (найбільша довжина, відстань)
    for i in range(n):
        if i + 2 <= n:
            key = d[i:i + 2]
            lst = heads.get(key)
            if lst:
                lim = min(275, n - i)
                res = [(0, 0)] * 4
                bl = 0
                cnt = 0
                for s in reversed(lst):
                    dist = i - s
                    if dist > 0x6A0:
                        break
                    cnt += 1
                    if cnt > 2048:
                        break
                    c = 0 if dist <= 32 else 1 if dist <= 0xA0 else 2 if dist <= 0x2A0 else 3
                    if bl >= lim:
                        break
                    if bl and d[s + bl] != d[i + bl]:
                        continue
                    L = 2
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl = L
                        res[c] = (L, dist)
                best[i] = res
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = None
        res = best[i]
        if res:
            prev = 1
            for k in range(4):
                L, dist = res[k]
                if L > prev:
                    db = 3 + _BR_DC[k][0]
                    for l in range(prev + 1, L + 1):
                        v = db + _br_lbits(l) + cost[i + l]
                        if v < c:
                            c, h = v, (l, dist)
                    prev = L
        cost[i] = c
        how[i] = h
    bits = []

    def put(v, k):
        for b in range(k - 1, -1, -1):
            bits.append(v >> b & 1)
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            put(0, 1)
            put(d[i], 8)
            i += 1
            continue
        L, dist = h
        put(1, 1)
        if L == 2:
            put(0, 1)
        elif L <= 5:
            put(1, 1)
            put(L - 2, 2)
        elif L <= 20:
            put(1, 1)
            put(0, 2)
            put(L - 5, 4)
        else:
            put(1, 1)
            put(0, 2)
            put(0, 4)
            put(L - 20, 8)
        k = 0 if dist <= 32 else 1 if dist <= 0xA0 else 2 if dist <= 0x2A0 else 3
        put(k, 2)
        put(dist - _BR_DC[k][1], _BR_DC[k][0])
        i += L
    put(1, 1)
    put(1, 1)
    put(0, 2 + 4 + 8)
    while len(bits) % 16:
        bits.append(0)
    out = bytearray()
    for k in range(0, len(bits), 8):
        v = 0
        for b in bits[k:k + 8]:
            v = v << 1 | b
        out.append(v)
    return bytes(out)


def br_scan(rom):
    r = bytes(rom)
    if r.find(_BR_SIG, 0, 0x80000) < 0:
        return []
    n = len(r)
    refs = {}
    cache = {}
    for i in range(0, n - 4, 2):
        a = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
        if a < 0x200 or a >= n - 2 or a & 1:
            continue
        if a not in cache:
            x = br_decode(r, a)
            # справжні блоки: щонайменше 256 байтів, добре стиснені, вирівнювальні біти в кінці — нулі
            cache[a] = x if (x and len(x[0]) >= 0x100 and x[1] * 10 < len(x[0]) * 9 and
                             (x[3] == 0 or x[2] >= 13)) else None
        if cache[a]:
            refs.setdefault(a, []).append(i)
    out = []
    end = 0
    for a in sorted(refs):
        if a < end:
            continue
        x = cache[a]
        out.append([a, len(x[0]), x[1], 'brlz', {'refs': tuple(refs[a])}])
        end = a + x[1]
    return out


class BatmanReturnsFmt(ShinobiFmt):
    """Batman Returns: адреси блоків — 32-бітні вказівники, блок можна переносити."""

    def update_tables(self, app, entry, blob, data_len):
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = br_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'brlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = br_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'brlz', entry[4]]] if x else []


class CrackersFmt(MDGameFmt):
    """Sonic Crackers: блоки лежать поспіль у списках (або адреса задана відносно коду), тож лише на місці
    й рівно тієї самої довжини — пакувальник доповнює потік порожніми групами."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'записи списку йдуть одразу один за одним, тож місце й довжина мають лишитися ті самі.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок можна замінити лише на тому ж місці.')
        if len(blob) != e[2]:
            return ('Не та довжина', 'Стиснені дані мають бути рівно %d байтів (зараз %d).' % (e[2], len(blob)))
        return None

    def reprobe(self, app, e):
        x = sh_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []



# =====================================================================
#  Mega Drive: Home Alone 2: Lost in New York (Sega). Ресурси — у списку записів по 8 байтів:
#  [тип (слово)][адреса (u32)][розмір (слово)]; список знаходимо за кодом lea T,a0 / cmpi.w #$14,(a0,d0.w).
#  Тип $1C — рядки тайлів (довгі слова), бітовий потік MSB-first з довгих слів; 4-бітна команда на рядок:
#  0 n — n+1 нульових рядків; 1 — рядок перед попереднім; 2 — попередній; 3/4 — попередній, зсунутий на
#  піксель ліворуч/праворуч (крайній піксель повторюється); 5 n — рядок кольору n; 6/7 n — зсув і новий
#  піксель n справа/зліва; 8 n — рядок n+3 назад; 9 b — зсув ліворуч і новий молодший байт; 10 b — рядок
#  b+19 назад; 11 b — байт b чотири рази; 12 b — новий молодший байт; 13 b — новий старший байт;
#  14 n — n+1 рядків по 8 пікселів кодом «перенести наперед» (унарний номер у списку 16 кольорів);
#  15 n m — рядок n+3 назад, зсунутий ліворуч, і піксель m. Розмір — із запису (кількість рядків × 4).
#  Тип $14 — набір кадрів спрайта: [кількість][для кожного кадру — зсуви: команди, слова, слова-2]
#  [4 байти][словник слів]; байт-команди пишуть слова: нулі, слова зі словника (дві половини),
#  слова як є з окремого потоку, пари «0, слово»; $FF — кінець кадру. Кожен кадр розпаковується окремо.
# =====================================================================
_H2_TAB = _re.compile(rb'\x41\xf9(\x00[\x00-\x3f]..)\x0c\x70\x00\x14\x00\x00', _re.S)
_H2_ROWSIG = bytes.fromhex('d040d0404efb0002')
_H2_SPRSIG = bytes.fromhex('7200122030411d40')
_M32 = 0xFFFFFFFF


def h2rw_decode(rom, p, size):
    """(дані, стиснений_розмір) або None; посилання до початку потоку — помилка."""
    if size <= 0 or size & 3 or p & 1:
        return None
    rows = size >> 2
    r = rom
    n = len(r)
    out = []
    ap = out.append
    acc = nb = 0
    q = p
    d5 = d6 = 0
    mtf = list(range(16))

    def need(k):
        nonlocal acc, nb, q
        while nb < k:
            if q + 4 > n:
                raise IndexError
            acc = (acc << 32) | int.from_bytes(r[q:q + 4], 'big')
            q += 4
            nb += 32

    try:
        while len(out) < rows:
            if nb < 4:
                need(4)
            nb -= 4
            op = (acc >> nb) & 15
            if op == 14:
                need(4)
                nb -= 4
                k = ((acc >> nb) & 15) + 1
                for _ in range(k):
                    v = 0
                    for _ in range(8):
                        z = 0
                        while True:
                            if not nb:
                                need(1)
                            nb -= 1
                            if (acc >> nb) & 1:
                                break
                            z += 1
                            if z > 15:
                                return None
                        x = mtf.pop(z)
                        mtf.insert(0, x)
                        v = (v << 4) | x
                    d6, d5 = d5, v
                    ap(v)
                acc &= (1 << nb) - 1
                continue
            if op in (5, 6, 7, 8, 0, 15):
                need(4)
                nb -= 4
                a = (acc >> nb) & 15
            elif op in (9, 10, 11, 12, 13):
                need(8)
                nb -= 8
                a = (acc >> nb) & 255
            acc &= (1 << nb) - 1
            if op == 0:
                for _ in range(a + 1):
                    d6, d5 = d5, 0
                    ap(0)
                continue
            if op == 1:
                v = d6
            elif op == 2:
                v = d5
            elif op == 3:
                v = ((d5 << 4) & _M32) | (d5 & 15)
            elif op == 4:
                v = (d5 >> 4) | (d5 & 0xF0000000)
            elif op == 5:
                v = a * 0x11111111
            elif op == 6:
                v = ((d5 << 4) & _M32) | a
            elif op == 7:
                v = (d5 >> 4) | (a << 28)
            elif op == 8 or op == 10 or op == 15:
                dist = a + (19 if op == 10 else 3)
                if dist > len(out):
                    return None
                v = out[-dist]
                if op == 15:
                    need(4)
                    nb -= 4
                    v = ((v << 4) & _M32) | ((acc >> nb) & 15)
                    acc &= (1 << nb) - 1
            elif op == 9:
                v = ((d5 << 4) & 0xFFFFFF00) | a
            elif op == 11:
                v = a * 0x01010101
            elif op == 12:
                v = (d5 & 0xFFFFFF00) | a
            else:
                v = (a << 24) | (d5 & 0xFFFFFF)
            d6, d5 = d5, v
            ap(v)
    except IndexError:
        return None
    return struct.pack('>%dI' % rows, *out[:rows]), q - p


def _h2_mtf_cost(mtf, v):
    m = list(mtf)
    c = 0
    for sh in range(28, -4, -4):
        x = (v >> sh) & 15
        k = m.index(x)
        c += k + 1
        del m[k]
        m.insert(0, x)
    return c, m


def h2rw_encode(data):
    data = bytes(data)
    if not data or len(data) & 3:
        raise ValueError('Розмір даних має бути кратним 4 байтам (рядки тайлів).')
    rows = list(struct.unpack('>%dI' % (len(data) // 4), data))
    N = len(rows)
    out = bytearray()
    st = [0, 0]                               # бітовий акумулятор і кількість бітів

    def put(v, k):
        st[0] = (st[0] << k) | (v & ((1 << k) - 1))
        st[1] += k
        while st[1] >= 8:
            st[1] -= 8
            out.append((st[0] >> st[1]) & 255)
        st[0] &= (1 << st[1]) - 1

    last = {}                                 # значення → останній індекс (для копій здалеку)

    def opts(v, i, d5, d6):
        o = []
        if v == d5:
            return [(4, (2,))]
        if v == d6:
            return [(4, (1,))]
        if v == ((d5 << 4) & _M32) | (d5 & 15):
            return [(4, (3,))]
        if v == (d5 >> 4) | (d5 & 0xF0000000):
            return [(4, (4,))]
        if v == (v & 15) * 0x11111111:
            o.append((8, (5, v & 15)))
        if v >> 4 == d5 & 0x0FFFFFFF:
            o.append((8, (6, v & 15)))
        if v & 0x0FFFFFFF == d5 >> 4:
            o.append((8, (7, v >> 28)))
        j = last.get(v)
        if j is not None:
            dd = i - j
            if 3 <= dd <= 18:
                o.append((8, (8, dd - 3)))
            elif 19 <= dd <= 274:
                o.append((12, (10, dd - 19)))
            elif dd > 18:
                for dd in range(3, 19):
                    if rows[i - dd] == v:
                        o.append((8, (8, dd - 3)))
                        break
        if o and o[0][0] == 8:
            return o
        if v & 0xFFFFFF00 == (d5 << 4) & 0xFFFFFF00:
            o.append((12, (9, v & 255)))
        if v == (v & 255) * 0x01010101:
            o.append((12, (11, v & 255)))
        if v & 0xFFFFFF00 == d5 & 0xFFFFFF00:
            o.append((12, (12, v & 255)))
        if v & 0xFFFFFF == d5 & 0xFFFFFF:
            o.append((12, (13, v >> 24)))
        for dd in range(3, min(18, i) + 1):
            if ((rows[i - dd] << 4) & _M32) | (v & 15) == v:
                o.append((12, (15, dd - 3, v & 15)))
                break
        return o

    d5 = d6 = 0
    mtf = list(range(16))
    i = 0
    while i < N:
        v = rows[i]
        if v == 0:
            j = i
            while j < N and rows[j] == 0 and j - i < 16:
                j += 1
            if j - i >= 2 or d5 != 0 and d6 != 0:
                put(0, 4)
                put(j - i - 1, 4)
                for q in range(i, j):
                    last[0] = q
                d6, d5 = (0, 0) if j - i >= 2 else (d5, 0)
                i = j
                continue
        o = opts(v, i, d5, d6)
        mc = _h2_mtf_cost(mtf, v)[0]
        best = min(o) if o else None
        if best and best[0] <= mc + 8:
            b = best[1]
            put(b[0], 4)
            if b[0] in (5, 6, 7, 8):
                put(b[1], 4)
            elif b[0] in (9, 10, 11, 12, 13):
                put(b[1], 8)
            elif b[0] == 15:
                put(b[1], 4)
                put(b[2], 4)
            d6, d5 = d5, v
            last[v] = i
            i += 1
            continue
        grp = [i]
        m2 = _h2_mtf_cost(mtf, v)[1]
        x5, x6 = v, d5
        j = i + 1
        while j < N and len(grp) < 16:
            vv = rows[j]
            if vv == 0 and j + 1 < N and rows[j + 1] == 0:
                break
            oo = opts(vv, j, x5, x6)
            c2, mm = _h2_mtf_cost(m2, vv)
            if oo and min(oo)[0] <= c2:
                break
            grp.append(j)
            m2 = mm
            x6, x5 = x5, vv
            last[vv] = j
            j += 1
        last[v] = i
        put(14, 4)
        put(len(grp) - 1, 4)
        for k in grp:
            vv = rows[k]
            for sh in range(28, -4, -4):
                x = (vv >> sh) & 15
                idx = mtf.index(x)
                put(1, idx + 1)
                del mtf[idx]
                mtf.insert(0, x)
            d6, d5 = d5, vv
        i = j
    if st[1]:
        put(0, 8 - st[1])
    while len(out) & 3:
        out.append(0)
    return bytes(out)


# --- набори кадрів спрайтів (тип $14) ---
def _h2_ops():
    o = [None] * 256
    for k in range(31):
        o[k] = ('z', k + 1)
    for k in range(48):
        o[31 + k] = ('lo', k + 1)
    for k in range(8):
        o[79 + k] = ('a3', k + 1)
    for k in range(4):
        o[87 + k] = ('hi', k + 1)
    for k in range(24):
        o[91 + k] = ('lol', k + 1)
    for k in range(8):
        o[115 + k] = ('a3l', k + 1)
    for k in range(3):
        o[123 + k] = ('hil', k + 1)
    for op in range(126, 158):
        o[op] = ('c1', op - 95)
    for op in range(158, 188):
        o[op] = ('c2', op - 127)
    for op in range(188, 218):
        o[op] = ('c3', op - 157)
    for k in range(16):
        o[218 + k] = ('a4', k + 1)
        o[234 + k] = ('a4l', k + 1)
    for op in range(250, 255):
        o[op] = ('lolx', op - 248)
    o[255] = ('end', 0)
    return o


_H2_OPS = _h2_ops()


def h2sp_frame(r, base, i, maxw=0x4000):
    """Слова кадру i (bytes) і кінець потоку команд або None."""
    n = int.from_bytes(r[base:base + 2], 'big')
    if i >= n:
        return None
    e = base + 2 + 6 * i
    p = base + int.from_bytes(r[e:e + 2], 'big')
    st = [base + int.from_bytes(r[e + 2:e + 4], 'big'), base + int.from_bytes(r[e + 4:e + 6], 'big')]
    a2 = base + 6 * n + 6
    out = []
    W = lambda q: (r[q] << 8) | r[q + 1]

    def do(op):
        nonlocal p
        k, c = _H2_OPS[op]
        if k == 'z':
            out.extend([0] * c)
        elif k in ('lo', 'hi', 'lol', 'hil', 'lolx'):
            h = 0x200 if k[0] == 'h' else 0
            pair = k not in ('lo', 'hi')
            for _ in range(c):
                if pair:
                    out.append(0)
                out.append(W(a2 + h + 2 * r[p]))
                p += 1
        elif k in ('a3', 'a4', 'a3l', 'a4l'):
            j = 0 if k[1] == '3' else 1
            for _ in range(c):
                if len(k) == 3:
                    out.append(0)
                out.append(W(st[j]))
                st[j] += 2
        elif k == 'c1':
            out.append(W(st[0]))
            st[0] += 2
            do(c)
        elif k == 'c2':
            out.append(W(a2 + 0x200 + 2 * r[p]))
            p += 1
            do(c)
        elif k == 'c3':
            out.append(W(st[0]))
            out.append(W(a2 + 2 * r[p + 0]))
            out.append(W(st[0] + 2))
            st[0] += 4
            p += 1
            do(c)
        else:
            raise ValueError

    try:
        while True:
            op = r[p]
            p += 1
            if op == 255:
                break
            do(op)
            if len(out) > maxw:
                return None
    except (IndexError, ValueError):
        return None
    return struct.pack('>%dH' % len(out), *out), max(p, st[0], st[1])


def h2sp_decode(rom, base):
    """(дані — кадри, кожен доповнений нулями до цілих тайлів; розміри кадрів; кінець даних) або None."""
    r = bytes(rom)
    if base + 8 > len(r):
        return None
    n = int.from_bytes(r[base:base + 2], 'big')
    if not 0 < n <= 64:
        return None
    out = bytearray()
    fs = []
    end = base + 6 * n + 6
    for i in range(n):
        x = h2sp_frame(r, base, i)
        if not x or not x[0]:
            return None
        fs.append(len(x[0]))
        out += x[0] + bytes(-len(x[0]) & 31)
        end = max(end, x[1])
    return bytes(out), fs, end


def _h2sp_frame_ops(fr, li, hix, st4, st3, mt=None, cuts=()):
    """Найкоротші команди для кадру (динамічне програмування). Нові слова дописуються в st4/st3.
    mt — позначки слів, які курсор a4 читає підряд із уже записаних (тоді a4 лише для них).
    Повертає (команди, довжина з урахуванням нових слів)."""
    N = len(fr)
    if mt is None:
        MT = None
    else:
        MT = [0] * (N + 1)
        for i in range(N - 1, -1, -1):
            MT[i] = MT[i + 1] + 1 if mt[i] else 0
    Z = [0] * (N + 1)
    L = [0] * (N + 1)
    NZ = [0] * (N + 1)
    for i in range(N - 1, -1, -1):
        w = fr[i]
        Z[i] = Z[i + 1] + 1 if w == 0 else 0
        NZ[i] = NZ[i + 1] + 1 if w else 0
        L[i] = L[i + 1] + 1 if w in li else 0
    isH = [w in hix for w in fr] + [False]
    INF = 1 << 30
    cutset = sorted(set(c for c in cuts if 0 < c < N))
    CUT = [N] * (N + 1)                          # найближча межа після позиції i
    nxtc = N
    ci = len(cutset) - 1
    for i in range(N, -1, -1):
        while ci >= 0 and cutset[ci] > i:
            nxtc = cutset[ci]
            ci -= 1
        CUT[i] = nxtc
    cost = [INF] * (N + 1)
    ch = [None] * (N + 1)
    cost[N] = 0
    for i in range(N - 1, -1, -1):
        best = INF
        bc = None
        cc = CUT[i]
        if cc < N:
            # не переходити межу: тимчасово «обрізаємо» кадр
            ce = min(N + 1, cc + 72)
            sv = cost[cc + 1:ce]
            for j in range(cc + 1, ce):
                cost[j] = INF
        if Z[i]:
            for k in range(1, min(31, Z[i]) + 1):
                c = 1 + cost[i + k]
                if c < best:
                    best, bc = c, ('z', k)
            # пари «0, слово»
            k = 0
            jl = jh = j4 = j3 = True
            if MT is None:
                j3 = False
            while i + 2 * k + 1 < N and fr[i + 2 * k] == 0 and fr[i + 2 * k + 1]:
                w = fr[i + 2 * k + 1]
                k += 1
                nxt = cost[i + 2 * k]
                m = MT is not None and MT[i + 2 * k - 1] > 0
                if MT is not None:
                    if not m:
                        j4 = False
                    else:
                        jl = jh = j3 = False
                if jl and w in li and k <= 24:
                    c = 1 + k + nxt
                    if c < best:
                        best, bc = c, ('pL', k)
                else:
                    jl = False
                if jh and isH[i + 2 * k - 1] and k <= 3:
                    c = 1 + k + nxt
                    if c < best:
                        best, bc = c, ('pH', k)
                else:
                    jh = False
                if j4 and k <= 16:
                    c = 1 + (0 if MT is not None else 2 * k) + nxt
                    if c < best:
                        best, bc = c, ('p4', k)
                else:
                    j4 = False
                if j3 and k <= 8:
                    c = 1 + 2 * k + nxt
                    if c < best:
                        best, bc = c, ('p3', k)
                else:
                    j3 = False
                if not (jl or jh or j4 or j3):
                    break
        elif MT is not None and MT[i]:
            for k in range(1, min(16, MT[i]) + 1):
                c = 1 + cost[i + k]
                if c < best:
                    best, bc = c, ('4', k)
        else:
            lim = N if MT is None else i + (NZ[i] if MT is None else 0)
            if MT is not None:
                j = i
                while j < N and fr[j] and not MT[j]:
                    j += 1
                lim = j
                for k in range(1, min(8, j - i) + 1):
                    c = 1 + 2 * k + cost[i + k]
                    if c < best:
                        best, bc = c, ('3', k)
            for k in range(1, min(48, L[i], lim - i) + 1):
                c = 1 + k + cost[i + k]
                if c < best:
                    best, bc = c, ('L', k)
            k = 0
            while k < 4 and i + k < lim and isH[i + k]:
                k += 1
                c = 1 + k + cost[i + k]
                if c < best:
                    best, bc = c, ('H', k)
            if MT is None:
                for k in range(1, min(16, NZ[i]) + 1):
                    c = 1 + 2 * k + cost[i + k]
                    if c < best:
                        best, bc = c, ('4', k)
            for m in range(1, min(32, L[i + 1], lim - i - 1) + 1):
                c = 3 + m + cost[i + 1 + m]
                if c < best:
                    best, bc = c, ('c1', m)
            if isH[i]:
                for m in range(1, min(30, L[i + 1], lim - i - 1) + 1):
                    c = 2 + m + cost[i + 1 + m]
                    if c < best:
                        best, bc = c, ('c2', m)
            if i + 3 < lim and fr[i + 1] in li and fr[i + 2]:
                for m in range(1, min(30, L[i + 3], lim - i - 3) + 1):
                    c = 6 + m + cost[i + 3 + m]
                    if c < best:
                        best, bc = c, ('c3', m)
        if cc < N:
            cost[cc + 1:ce] = sv
        cost[i] = best
        ch[i] = bc
    ops = bytearray()
    states = {}
    n4 = 0
    i = 0
    while i < N:
        if i in cutset or i == 0:
            states[i] = (len(ops), len(st3), len(st4) if MT is None else n4)
        t, k = ch[i]
        if t in ('4', 'p4') and MT is not None:
            n4 += k
        if t == 'z':
            ops.append(k - 1)
            i += k
        elif t[0] == 'p':
            ws = [fr[i + 2 * q + 1] for q in range(k)]
            if t == 'pL':
                ops.append(90 + k)
                ops.extend(li[w] for w in ws)
            elif t == 'pH':
                ops.append(122 + k)
                ops.extend(hix[w] for w in ws)
            elif t == 'p3':
                ops.append(114 + k)
                st3.extend(ws)
            else:
                ops.append(233 + k)
                if MT is None:
                    st4.extend(ws)
            i += 2 * k
        elif t == '3':
            ops.append(78 + k)
            st3.extend(fr[i:i + k])
            i += k
        elif t == 'L':
            ops.append(30 + k)
            ops.extend(li[w] for w in fr[i:i + k])
            i += k
        elif t == 'H':
            ops.append(86 + k)
            ops.extend(hix[w] for w in fr[i:i + k])
            i += k
        elif t == '4':
            ops.append(217 + k)
            if MT is None:
                st4.extend(fr[i:i + k])
            i += k
        elif t == 'c1':
            ops.append(95 + 30 + k)
            st3.append(fr[i])
            ops.extend(li[w] for w in fr[i + 1:i + 1 + k])
            i += 1 + k
        elif t == 'c2':
            ops.append(127 + 30 + k)
            ops.append(hix[fr[i]])
            ops.extend(li[w] for w in fr[i + 1:i + 1 + k])
            i += 1 + k
        else:
            ops.append(157 + 30 + k)
            st3.append(fr[i])
            ops.append(li[fr[i + 1]])
            st3.append(fr[i + 2])
            ops.extend(li[w] for w in fr[i + 3:i + 3 + k])
            i += 3 + k
    ops.append(255)
    return bytes(ops), cost[0] + 1, states


def h2sp_encode(data, fs, x4):
    """Словник (256 + 256 слів за байтом) від a2, далі слова для курсора a4, слова для курсора a3, команди."""
    data = bytes(data)
    n = len(fs)
    if len(data) != sum(f + (-f & 31) for f in fs):
        raise ValueError('Розмір даних не збігається з набором кадрів (%d байт).' % sum(f + (-f & 31) for f in fs))
    frames = []
    q = 0
    for f in fs:
        frames.append(list(struct.unpack('>%dH' % (f // 2), data[q:q + f])))
        q += f + (-f & 31)
    cnt = {}
    for fr in frames:
        for w in fr:
            if w:
                cnt[w] = cnt.get(w, 0) + 1
    words = [w for w in sorted(cnt, key=lambda w: (-cnt[w], w)) if cnt[w] >= 3]
    lo = words[:256]
    hi = words[256:512] if len(lo) == 256 else []
    li = {w: k for k, w in enumerate(lo)}
    hix = {w: k for k, w in enumerate(hi)}
    st4 = []
    st3 = []
    streams = []
    curs = []
    dic = lo + hi
    # кадр, що є кінцем довшого кадру, читає ту саму послідовність команд із середини
    host = {}
    for f, fr in enumerate(frames):
        bh = None
        for g, gr in enumerate(frames):
            if g != f and len(gr) > len(fr) and tuple(gr[len(gr) - len(fr):]) == tuple(fr):
                if bh is None or len(frames[bh]) < len(gr):
                    bh = g
        if bh is not None:
            host[f] = bh
    while True:                                   # ланцюжки: господар господаря
        ch_ = False
        for f in list(host):
            if host[f] in host:
                host[f] = host[host[f]]
                ch_ = True
        if not ch_:
            break
    cutsof = {}
    for f, g in host.items():
        cutsof.setdefault(g, set()).add(len(frames[g]) - len(frames[f]))
    fstate = {}
    for fi, fr in enumerate(frames):
        if fi in host:
            streams.append(b'')
            curs.append(None)
            continue
        cuts = cutsof.get(fi, ())
        c4, c3 = len(st4), len(st3)
        a4, a3 = [], []
        ops, cA, stA = _h2sp_frame_ops(fr, li, hix, a4, a3, None, cuts)
        # другий варіант: курсор a4 читає підряд уже записані слова (словник і попередні кадри)
        store = dic + st4
        nz = [(i, w) for i, w in enumerate(fr) if w]
        bestB = None
        if store and nz:
            pos = {}
            for j, w in enumerate(store):
                pos.setdefault(w, []).append(j)
            cand = set()
            for _, w in nz[:32]:
                cand.update(pos.get(w, ())[:32])
            sc = []
            for s0 in cand:
                j = s0
                g = 0
                for _, w in nz:
                    if j < len(store) and store[j] == w:
                        j += 1
                        g += 1
                sc.append((g, s0))
            sc.sort(reverse=True)
            for g, s0 in sc[:3]:
                if g < 8:
                    break
                mt = [False] * len(fr)
                j = s0
                for i, w in nz:
                    if j < len(store) and store[j] == w:
                        mt[i] = True
                        j += 1
                b4, b3 = [], []
                opsB, cB, stB = _h2sp_frame_ops(fr, li, hix, b4, b3, mt, cuts)
                if bestB is None or cB < bestB[1]:
                    bestB = (opsB, cB, s0, b3, stB)
        if bestB and bestB[1] < cA:
            streams.append(bestB[0])
            st3.extend(bestB[3])
            curs.append((c3, ('abs', bestB[2])))
            fstate[fi] = (bestB[4], c3, ('abs', bestB[2]))
        else:
            streams.append(ops)
            st4.extend(a4)
            st3.extend(a3)
            curs.append((c3, c4))
            fstate[fi] = (stA, c3, c4)
    a2 = 6 * n + 6
    body = bytearray()
    for w in lo + hi:
        body += w.to_bytes(2, 'big')
    o4 = a2 + len(body)
    for w in st4:
        body += w.to_bytes(2, 'big')
    o3 = a2 + len(body)
    for w in st3:
        body += w.to_bytes(2, 'big')
    offs = [None] * n
    sbase = {}
    for k, st in enumerate(streams):
        if curs[k] is None:
            continue
        c4 = curs[k][1]
        p4 = a2 + 2 * c4[1] if isinstance(c4, tuple) else o4 + 2 * c4
        sbase[k] = a2 + len(body)
        offs[k] = (a2 + len(body), o3 + 2 * curs[k][0], p4)
        body += st
    for f, g in host.items():
        stt, c3, c4 = fstate[g]
        ob, n3, n4 = stt[len(frames[g]) - len(frames[f])]
        p4 = a2 + 2 * (c4[1] + n4) if isinstance(c4, tuple) else o4 + 2 * (c4 + n4)
        offs[f] = (sbase[g] + ob, o3 + 2 * (c3 + n3), p4)
    if a2 + len(body) >= 0x8000:
        raise ValueError('Набір кадрів завеликий (зсуви понад 32 КБ).')
    out = bytearray(n.to_bytes(2, 'big'))
    for o in offs:
        out += struct.pack('>3H', *o)
    out += bytes(x4[:4]).ljust(4, b'\0')
    out += body
    if len(out) & 1:
        out.append(0)
    return bytes(out)


def h2_records(rom):
    r = bytes(rom)
    if r.find(_H2_ROWSIG) < 0:
        return None
    m = _H2_TAB.search(r)
    if not m:
        return None
    T = int.from_bytes(m.group(1), 'big')
    recs = []
    i = T
    while i + 8 <= len(r):
        t, a, sz = struct.unpack_from('>HIH', r, i)
        if t > 0x1C or t & 3 or a >= len(r):
            break
        recs.append((i, t, a, sz))
        i += 8
    return recs if len(recs) >= 4 else None


def h2_scan(rom):
    recs = h2_records(rom)
    if not recs:
        return []
    r = bytes(rom)
    starts = sorted(set(a for _, t, a, _ in recs if a))
    nxt = lambda a: next((b for b in starts if b > a), len(r))
    res = {}
    for pos, t, a, sz in recs:
        if not a:
            continue
        if a in res:
            if t == res[a][4].get('t'):
                res[a][4]['refs'].append(pos)
            continue
        if t == 0x1C:
            x = h2rw_decode(r, a, sz)
            if not x:
                continue
            room = nxt(a) - a
            m = {'t': t, 'refs': [pos], 'size': sz}
            if x[1] <= room < x[1] + 64:
                m['room'] = room
            res[a] = [a, len(x[0]), x[1], 'h2rw', m]
        elif t == 0x14:
            x = h2sp_decode(r, a)
            if not x:
                continue
            cl = x[2] - a
            room = nxt(a) - a
            if cl > room:
                cl = room                 # кадр-«хвіст» читає далі, ніж межа запису (дані наступних ресурсів)
            m = {'t': t, 'refs': [pos], 'fs': x[1], 'x4': list(r[a + 2 + 6 * len(x[1]):a + 6 + 6 * len(x[1])])}
            if cl <= room < cl + 64:
                m['room'] = room
            res[a] = [a, len(x[0]), cl, 'h2sp', m]
    return [res[a] for a in sorted(res)]


def h2_unpack(rom, e):
    if e[3] == 'h2rw':
        return h2rw_decode(bytes(rom), e[0], e[4]['size'])
    x = h2sp_decode(rom, e[0])
    return (x[0], x[2] - e[0]) if x else None


class H2Fmt(MDGameFmt):
    """Home Alone 2: адреса — у списку ресурсів, тож блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs']) if len(e) > 4 and isinstance(e[4], dict) else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def room(self, app, entry):
        m = entry[4] if len(entry) > 4 and isinstance(entry[4], dict) else {}
        return max(entry[2], m.get('room', 0))

    def pack_for(self, rom, e, data):
        m = e[4]
        if e[3] == 'h2rw':
            if len(data) != m['size']:
                raise ValueError('Розмір має лишитися %d байт (гра відводить під блок місце у відеопам\'яті).'
                                 % m['size'])
            return h2rw_encode(data)
        return h2sp_encode(data, m['fs'], m['x4'])

    def bank_size(self, dlg):
        return 0

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p + 2, target)
                k += 1
        return k

    def _re(self, rom, off, e, keep_room):
        m = dict(e[4])
        if not keep_room:
            m.pop('room', None)
        if e[3] == 'h2rw':
            x = h2rw_decode(bytes(rom), off, m['size'])
            return [off, len(x[0]), x[1], 'h2rw', m] if x else None
        x = h2sp_decode(rom, off)
        if not x or x[1] != m['fs']:
            return None
        if x[2] - off > m.get('room', 0):
            m.pop('room', None)
        return [off, len(x[0]), x[2] - off, 'h2sp', m]

    def reprobe(self, app, e):
        return self._re(app.rom, e[0], e, True)

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._re(app.rom, target, entry, False)
        return [x] if x else []


# =====================================================================
#  Mega Drive: Ristar (Sega). Kosinski з байтами-описувачами (старший біт першим, читаються, коли
#  потрібен наступний біт — між байтами даних): 1 — байт як є; 00 + 2 біти + байт — копія 2–5 байтів
#  з відстані до 256; 01 + 2 байти (L, H): відстань = $2000 − (HL >> 3), довжина = (L & 7) + 2, а якщо
#  L & 7 = 0 — ще байт n, довжина n + 1; HL = 0 — кінець. Адреси — у звичайних 32-бітних вказівниках.
# =====================================================================
_KOSP_DEC = bytes.fromhex('10187208600212d851c9000610187207d00065f274ff')


def kosp_decode(r, p, max_out=0x10000):
    n = len(r)
    out = bytearray()
    st = [p, 0, 0]                    # позиція, описувач, бітів лишилось

    def bit():
        if not st[2]:
            st[1] = r[st[0]]
            st[0] += 1
            st[2] = 8
        st[2] -= 1
        b = st[1] >> 7
        st[1] = (st[1] << 1) & 255
        return b
    try:
        while True:
            if bit():
                out.append(r[st[0]])
                st[0] += 1
            elif bit():
                b1, b2 = r[st[0]], r[st[0] + 1]
                st[0] += 2
                w = (b2 << 8) | b1
                if not w:
                    break
                d = 0x2000 - (w >> 3)
                c = b1 & 7
                if c:
                    L = c + 2
                else:
                    L = r[st[0]] + 1
                    st[0] += 1
                s0 = len(out) - d
                if s0 < 0:
                    return None
                for i in range(L):
                    out.append(out[s0 + i])
            else:
                c = (bit() << 1) | bit()
                d = 256 - r[st[0]]
                st[0] += 1
                s0 = len(out) - d
                if s0 < 0:
                    return None
                for i in range(c + 2):
                    out.append(out[s0 + i])
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), st[0] - p


def kosp_encode(data):
    d = bytes(data)
    n = len(d)
    INF = 1 << 30
    head = {}
    prev = [-1] * n
    cands = [()] * n
    for i in range(n):
        lst = []
        if i + 2 <= n:
            j = head.get(d[i:i + 2], -1)
            tries = 1024
            bl = 1
            while j >= 0 and tries:
                D = i - j
                if D > 8192:
                    break
                mx = min(256, n - i)
                if bl < mx and d[j + bl] == d[i + bl] or bl == 1:
                    L = 0
                    while L < mx and d[j + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        lst.append((D, L, bl))
                        bl = L
                        if L == mx:
                            break
                j = prev[j]
                tries -= 1
            k = d[i:i + 2]
            prev[i] = head.get(k, -1)
            head[k] = i
        cands[i] = lst
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 18
    for i in range(n - 1, -1, -1):
        b = 9 + cost[i + 1]
        bc = None
        for D, M, pl in cands[i]:
            for L in range(max(2, pl + 1), M + 1):
                if L <= 5 and D <= 256:
                    c = 12
                elif 3 <= L <= 9:
                    c = 18
                elif L >= 3 and D < 8192:
                    c = 26
                else:
                    continue
                c += cost[i + L]
                if c < b:
                    b, bc = c, (L, D)
        cost[i] = b
        ch[i] = bc
    out = bytearray()
    st = [None, 0]                    # позиція описувача, кількість бітів у ньому

    def bit(v):
        if st[0] is None or st[1] == 8:
            st[0] = len(out)
            out.append(0)
            st[1] = 0
        if v:
            out[st[0]] |= 0x80 >> st[1]
        st[1] += 1
    i = 0
    while i < n:
        t = ch[i]
        if t is None:
            bit(1)
            out.append(d[i])
            i += 1
            continue
        L, D = t
        if L <= 5 and D <= 256:
            bit(0)
            bit(0)
            bit((L - 2) >> 1)
            bit((L - 2) & 1)
            out.append(256 - D)
        else:
            bit(0)
            bit(1)
            w = (0x2000 - D) << 3
            if 3 <= L <= 9:
                w |= L - 2
                out += bytes((w & 255, w >> 8))
            else:
                out += bytes((w & 255, w >> 8, L - 1))
        i += L
    bit(0)
    bit(1)
    out += b'\0\0'
    return bytes(out)


def kosp_scan(rom):
    r = bytes(rom)
    if r.find(_KOSP_DEC) < 0:
        return []
    n = len(r)
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(v for v in a if 0x200 <= v < n - 4 and not v & 1)
    res = []
    end = -1
    for o in sorted(cand):
        if o < end or r[o] == 0xFF and r[o + 1] == 0xFF:
            continue
        x = kosp_decode(r, o)
        if x and len(x[0]) >= 64 and not len(x[0]) & 1:
            res.append([o, len(x[0]), x[1], 'kosp', None])
            end = o + x[1]
    return res


# =====================================================================
#  Phantasy Star II (Mega Drive): тайли по одному. Тайл: [n] + n × ([байт][маска 32 біти BE]) — байт
#  стоїть на позиціях, де біт маски 1 (біт 31 — перший байт); решта байтів тайла йде далі як є.
#  Байт n ≥ $80 — кінець. Розпаковувач $005E8E (у VRAM) / $005F04 (у пам'ять). Адреси — у коді (LEA)
#  і в таблицях подій, тож блоки шукаємо за самим потоком: маски тайла не перетинаються, байти різні,
#  щонайменше 8 тайлів. Лише заміна на місці; кількість тайлів лишається тією самою.
# =====================================================================
_PS2_SIG = bytes.fromhex('47f8f7a07000740014186700003c6b0000645342')


def ps2_decode(r, o, strict=False, maxt=0x400):
    q = o
    out = bytearray()
    try:
        while True:
            n = r[q]
            q += 1
            if n & 0x80:
                return bytes(out), q - o
            tile = bytearray(32)
            acc = 0
            vals = set()
            for _ in range(n):
                v = r[q]
                m = int.from_bytes(r[q + 1:q + 5], 'big')
                q += 5
                if strict and (m & acc or v in vals or not m):
                    return None
                acc |= m
                vals.add(v)
                for i in range(32):
                    if m >> (31 - i) & 1:
                        tile[i] = v
            for i in range(32):
                if not acc >> (31 - i) & 1:
                    tile[i] = r[q]
                    q += 1
            out += tile
            if len(out) > maxt * 32 or q > len(r):
                return None
    except IndexError:
        return None


def ps2_encode(data):
    d = bytes(data)
    if not d or len(d) % 32:
        raise ValueError('Розмір має бути кратним 32 (цілі тайли).')
    out = bytearray()
    for k in range(0, len(d), 32):
        t = d[k:k + 32]
        cnt = {}
        for b in t:
            cnt[b] = cnt.get(b, 0) + 1
        groups = [b for b, c in sorted(cnt.items(), key=lambda x: -x[1]) if c >= 6][:0x7F]
        out.append(len(groups))
        acc = 0
        for b in groups:
            m = 0
            for i in range(32):
                if t[i] == b:
                    m |= 1 << (31 - i)
            acc |= m
            out.append(b)
            out += m.to_bytes(4, 'big')
        out += bytes(t[i] for i in range(32) if not acc >> (31 - i) & 1)
    out.append(0xFF)
    return bytes(out)


def ps2_scan(rom):
    r = bytes(rom)
    if r.find(_PS2_SIG) < 0:
        return []
    res = []
    o = 0
    N = len(r)
    while o < N - 4:
        if 0 < r[o] < 0x20:
            x = ps2_decode(r, o, True)
            if x and len(x[0]) >= 8 * 32:
                res.append([o, len(x[0]), x[1], 'ps2t', {'n': len(x[0])}])
                o += x[1]
                continue
        o += 1
    return res


class PS2Fmt(Fmt):
    """Phantasy Star II: адреси блоків — у коді й таблицях подій, тож лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків записані в коді й таблицях подій'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в коді й таблицях подій, тож блок можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Блок можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = ps2_decode(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'ps2t', e[4])

    def reprobe(self, app, e):
        x = ps2_decode(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], e[1], x[1], 'ps2t', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))


# =====================================================================
#  Evander Holyfield's 'Real Deal' Boxing: набори спрайтів зі словником половинок тайлів.
#  Набір: [u32 зсув словника][u32 зсув списків][u32 розмір словника або вказівник][u32 к-сть груп кадрів]
#  [u32 к-сть записів][u32 к-сть слів у списках], далі групи [слово к-сть][слово зсув], записи по 8 байтів
#  [dx][dy][розмір спрайта][к-сть тайлів][s32 зсув списку від кінця запису], списки слів (по 2 на тайл:
#  номер половинки = зсув у словнику / 4) і сам словник — шматки по 16 байтів (4 рядки тайла), що
#  можуть перекриватися з кроком 4 байти. Набори лежать у ROM як є або всередині блоків brlz.
#  Розпаковане — усі тайли всіх списків поспіль (у порядку списків). Пакування заново будує словник
#  (жадібно, з перекриттями) і переписує номери в списках; розмір набору не змінюється.
# =====================================================================
def eh_parse(u, b=0, pool_len=None, absolute=False, dl=None):
    """Повертає (заголовок, зсув словника, довжина словника, [(зсув списку, к-сть тайлів)…] за адресою) або None."""
    n = len(u)
    if b + 24 > n:
        return None
    h = struct.unpack_from('>6I', u, b)
    if not (0 < h[4] < 0x1000 and 0 < h[5] < 0x10000 and h[1] < 0x40000):
        return None
    ne = h[1] - 0x18 - 8 * h[4]
    if ne < 0 or ne & 3 or ne // 4 > 0x400:
        return None
    po = h[0]
    if absolute and po >= b and po - b == h[1] + 2 * h[5]:
        po -= b
    if po != h[1] + 2 * h[5] or b + po > n:
        return None
    rs = b + 0x18 + ne
    lists = []
    for i in range(h[4]):
        r = rs + 8 * i
        c = u[r + 3]
        o = struct.unpack_from('>i', u, r + 4)[0]
        lists.append((r + 8 + o - b, c))
    s = sorted(set(lists))
    if len(s) != len(lists) or s[0][0] != h[1]:
        return None
    q = h[1]
    for l, c in s:
        if l != q or c == 0:
            return None
        q += 4 * c
    if q != po:
        return None
    w = struct.unpack_from('>%dH' % h[5], u, b + h[1])
    avail = n - b - po
    if pool_len is not None:
        avail = min(avail, pool_len)
    cand = []
    if not dl:
        cand.append((4 * max(w) + 16, False, w))
    if dl is None or dl:
        # номери записано різницями (гра додає їх при завантаженні набору в RAM)
        t = 0
        ix = []
        for x in w:
            t = (t + x) & 0xFFFF
            if t & 0x8000:
                break
            ix.append(t)
        else:
            cand.append((4 * max(ix) + 16, True, ix))
    cand = [c for c in cand if c[0] <= avail]
    if not cand:
        return None
    need, isdl, ix = min(cand, key=lambda c: c[0])
    if pool_len is None:
        pool_len = h[2] if not isdl and need <= h[2] <= min(need + 0x100, avail) else need
    return h, po, pool_len, s, isdl, ix


def eh_tiles(u, b, info):
    h, po, pl, s, dl, ix = info
    p = b + po
    out = bytearray()
    for i in ix:
        out += u[p + 4 * i:p + 4 * i + 16]
    return bytes(out)


def eh_pool(halves):
    pool = bytearray()
    win = {}
    idx = []
    for hv in halves:
        a = win.get(hv)
        if a is not None:
            idx.append(a >> 2)
            continue
        k = 0
        for kk in (12, 8, 4):
            if len(pool) >= kk and pool[-kk:] == hv[:kk]:
                k = kk
                break
        st = len(pool) - k
        pool += hv[k:]
        for a in range(max(0, st - 12) & ~3, len(pool) - 15, 4):
            win.setdefault(bytes(pool[a:a + 16]), a)
        idx.append(st >> 2)
    return pool, idx


def eh_build(data, meta):
    """Новий набір: незмінна голова + списки з новими номерами + словник (доповнений нулями)."""
    pre = meta['pre']
    s = meta['lists']
    pl = meta['pool']
    nt = sum(c for l, c in s)
    if len(data) != nt * 32:
        raise ValueError('розмір даних має бути рівно %d байтів (%d тайлів)' % (nt * 32, nt))
    halves = [bytes(data[i:i + 16]) for i in range(0, len(data), 16)]
    pool, idx = eh_pool(halves)
    room = pl
    if meta.get('grow'):
        room = max(pl, meta['grow'] - len(pre) - 2 * len(idx))
    if len(pool) > room:
        raise ValueError('після змін різних шматків тайлів забагато: словник займає %d байтів, а місця лише %d — '
                         'повторюйте однакові рядки або спростіть малюнок' % (len(pool), room))
    if len(pool) > pl:
        pl = (len(pool) + 3) & ~3
    if max(idx) > (0x7FFF if meta.get('dl') else 0xFFFF):
        raise ValueError('словник завеликий')
    if meta.get('dl'):
        dd = []
        t = 0
        for i in idx:
            dd.append((i - t) & 0xFFFF)
            t = i
        idx = dd
    lst = struct.pack('>%dH' % len(idx), *idx)
    return bytes(pre) + lst + bytes(pool) + bytes(pl - len(pool))


def eh_scan(rom, brl):
    r = bytes(rom)
    out = []
    cnt = 0
    grow = r[0x3180:0x3186] == bytes.fromhex('43f9ffff0000') and r[0x31a6:0x31b4] == bytes.fromhex('2c290010e58e06460018dc892346')
    for e in brl:
        x = br_decode(r, e[0])
        if not x:
            continue
        u = x[0]
        info = eh_parse(u, 0)
        if not info:
            continue
        h, po, pl, s, dl, ix = info
        cnt += 1
        nt = sum(c for l, c in s)
        m = {'z': 1, 'refs': e[4]['refs'], 'pre': u[:h[1]], 'lists': tuple(s), 'pool': len(u) - po, 'dl': dl}
        if grow and any(0x31FC <= p < 0x322C for p in e[4]['refs']):
            m['grow'] = 0x4400     # набір боксера: гра розпаковує його в $FF0000 або $FF4400
        out.append([e[0], nt * 32, e[2], 'ehsp', m])
    if not cnt:
        return out
    # набори без стискання прямо в ROM
    n = len(r)
    for b in range(0, n - 24, 2):
        if r[b + 16] or r[b + 17] or r[b + 20] or r[b + 21] or r[b] or r[b + 4] or r[b + 5]:
            continue
        info = eh_parse(r, b, None, True)
        if not info:
            continue
        h, po, pl, s, dl, ix = info
        nt = sum(c for l, c in s)
        out.append([b, nt * 32, po + pl, 'ehsp', {'z': 0, 'refs': (), 'pre': r[b:b + h[1]], 'lists': tuple(s),
                                                   'pool': pl, 'dl': dl}])
    out.sort(key=lambda e: e[0])
    for a, c in zip(out, out[1:]):
        if a[0] + a[2] > c[0]:
            a[2] = c[0] - a[0]       # потік brlz «позичає» перше слово наступного блоку
    return out


def eh_unpack(rom, e):
    m = e[4]
    if m['z']:
        x = br_decode(rom, e[0])
        if not x:
            return None
        u, b = x[0], 0
    else:
        u, b = bytes(rom), e[0]
    info = eh_parse(u, b, m['pool'], True, m.get('dl', False))
    if not info:
        return None
    return eh_tiles(u, b, info), e[2]


def eh_pack(data, meta):
    st = eh_build(data, meta)
    return br_encode(st) if meta['z'] else st


class EHFmt(BatmanReturnsFmt):
    """Набори спрайтів Evander Holyfield: у ROM — лише на місці, у блоках brlz — як brlz."""

    def in_place(self, dlg):
        return not dlg.entry[4]['z'] or not dlg.entry[4]['refs']

    def in_place_why(self, dlg):
        return 'набір лежить у ROM поруч з іншими, і гра знаходить його за місцем, тож він замінюється лише на місці'

    def in_place_err(self, dlg):
        return 'набір лежить у ROM поруч з іншими, тож його можна лише замінити на місці.'

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def meta_lines(self, app, e):
        m = e[4]
        return ['набір спрайтів: %d кадрів-шматків, %d тайлів; словник половинок тайлів %d байтів%s'
                % (len(m['lists']), sum(c for l, c in m['lists']), m['pool'], ' (у блоці brlz)' if m['z'] else '')]

    def pack_for(self, rom, e, data):
        x = eh_unpack(rom, e)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return eh_pack(data, e[4])

    def reprobe(self, app, e):
        x = eh_unpack(app.rom, e)
        if not x:
            return None
        if e[4]['z']:
            y = br_decode(app.rom, e[0])
            return [e[0], len(x[0]), y[1], 'ehsp', e[4]]
        return [e[0], len(x[0]), e[2], 'ehsp', e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found) or not entry[4]['z']:
            return []
        y = br_decode(app.rom, target)
        x = eh_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), y[1], 'ehsp', entry[4]]] if x and y else []


def _br_extra(rom, br):
    """Блоки brlz, які br_scan пропустив через перекриття (останнє слово попереднього блоку — перше слово
    наступного): вказівники на них — 32-бітні в тих самих таблицях."""
    r = bytes(rom)
    have = {e[0] for e in br}
    out = []
    for e in br:
        for p in e[4]['refs']:
            for q in (p - 4, p + 4):
                if q < 0 or q + 4 > len(r):
                    continue
                a = struct.unpack_from('>I', r, q)[0]
                if a in have or a & 1 or not (e[0] < a < e[0] + e[2] + 4) or a + 0x100 > len(r):
                    continue
                x = br_decode(r, a)
                if x and len(x[0]) >= 0x100 and x[1] * 10 < len(x[0]) * 9:
                    have.add(a)
                    pk = struct.pack('>I', a)
                    refs = []
                    i = r.find(pk)
                    while i >= 0:
                        if not i & 1:
                            refs.append(i)
                        i = r.find(pk, i + 1)
                    refs = tuple(refs)
                    out.append([a, len(x[0]), x[1], 'brlz', {'refs': refs}])
    return out


# =====================================================================
#  TaleSpin (MD): «splay-дерево» Джонса (розпаковувач $2AE4; дерево на 257 символів, 256 = кінець;
#  біти від старшого; після кожного символу дерево напів-розвертається). Записи [слово $0010][u32 потік]
#  [слово адреса VRAM] (таблиця завантажень $354C2…); метод $10 = цей кодек. Однакові дані кодуються
#  однаково (кодек без вибору), тож незмінені блоки дають ті самі байти. Блоки можна переносити.
# =====================================================================
def _ts_init():
    left=[0]*256; right=[0]*256; up=[0]*513
    for n in range(256): left[n]=2*n+1; right[n]=2*n+2
    for j in range(1,513): up[j]=(j-1)//2
    return left,right,up
def _ts_splay(left,right,up,a):
    while True:
        c=up[a]
        if c!=0:
            d=up[c]; b=left[d]
            if c==b: b=right[d]; right[d]=a
            else: left[d]=a
            if a==left[c]: left[c]=b
            else: right[c]=b
            up[a]=d; up[b]=c; a=d
        else: a=c
        if a==0: break
def ts_sp_dec(r,o,maxout=0x20000):
    left,right,up=_ts_init()
    p=o; bit=8; cur=0; out=bytearray()
    while True:
        a=0
        while a<256:
            if bit==8:
                if p>=len(r): return None
                cur=r[p]; p+=1; bit=0
            b=(cur>>(7-bit))&1; bit+=1
            a=right[a] if b else left[a]
        s=a-256
        if s==256: break
        out.append(s)
        if len(out)>maxout: return None
        _ts_splay(left,right,up,a)
    return bytes(out), p-o
def ts_sp_enc(data):
    left,right,up=_ts_init()
    bits=[]
    def code(s):
        a=s+256; st=[]
        while a!=0:
            c=up[a]; st.append(1 if right[c]==a else 0); a=c
        bits.extend(reversed(st))
        _ts_splay(left,right,up,s+256)
    for s in data: code(s)
    a=512; st=[]
    while a!=0:
        c=up[a]; st.append(1 if right[c]==a else 0); a=c
    bits.extend(reversed(st))
    bits+=[0]*((-len(bits))%8)
    return bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,len(bits),8))


_TS_SIG = bytes.fromhex('207cfffff700227cfffff900303cfe02')


def ts_scan(rom):
    r = bytes(rom)
    if r.find(_TS_SIG) < 0:
        return []
    recs = {}
    for i in range(0, len(r) - 8, 2):
        if r[i] != 0 or r[i + 1] != 0x10:
            continue
        a = struct.unpack_from('>I', r, i + 2)[0]
        if not 0x200 <= a < len(r) or struct.unpack_from('>H', r, i + 6)[0] & 0x1F:
            continue
        if a in recs:
            recs[a].append(i + 2)
            continue
        x = ts_sp_dec(r, a, 0x10000)
        if x and len(x[0]) >= 32 and len(x[0]) % 32 == 0 and x[1] < len(x[0]):
            recs[a] = [i + 2]
    out = []
    last = -1
    for a in sorted(recs):
        x = ts_sp_dec(r, a, 0x10000)
        if a < last:
            continue
        out.append([a, len(x[0]), x[1], 'tssp', {'refs': tuple(recs[a])}])
        last = a + x[1]
    return out


class TSSpFmt(BatmanReturnsFmt):
    """TaleSpin: потоки можна переносити (u32 у записах завантаження)."""

    def in_place(self, dlg):
        return False

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        x = ts_sp_dec(bytes(rom), e[0], 0x10000)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return ts_sp_enc(bytes(data))

    def reprobe(self, app, e):
        x = ts_sp_dec(bytes(app.rom), e[0], 0x10000)
        return [e[0], len(x[0]), x[1], 'tssp', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ts_sp_dec(bytes(app.rom), target, 0x10000)
        return [[target, len(x[0]), x[1], 'tssp', entry[4]]] if x else []



# =====================================================================
#  Garfield: Caught in the Act (MD). Таблиця ресурсів [слово метод][u32 потік][слово розмір] (знаходиться
#  за кодом movea.l #таблиця,a2 / asl.w #3,d0 / lea (a2,d0.w),a2 …). Два кодеки графіки:
#   метод $1C — бітовий потік довгих слів (розпаковувач $7C40): 4 набори кодів, повтори попередніх слів,
#     зсуви на піксель, копії з VRAM, рядки через «перенеси наперед» (MTF) — пише одразу у VDP;
#   метод $14 — словник слів (розпаковувач $7242, у фоні по шматках): [n словника][n літералів][словник]
#     [літерали][байти-команди; $FF — кінець]; команди — розгорнуті послідовності «нуль / слово словника /
#     літерал / наступне слово словника».
#  Обидва — лише графіка у VRAM; карти рівнів (метод $20 у RAM) сюди не входять. Блоки можна переносити.
# =====================================================================
_GF_M = 0xFFFFFFFF
_GF_OPT=(bytes(range(16)),bytes([0,1,2,3,4,5,6,7,8,16,17,11,12,13,14,15]),
      bytes([0,1,2,3,19,5,6,7,8,9,10,11,12,21,14,20]),bytes([18,1,2,3,4,5,6,7,8,9,10,11,19,13,14,15]))
class _GfBr:
    def __init__(s,r,o): s.r=r; s.p=o; s.cur=0; s.n=0; s.used=0
    def bits(s,k):
        v=0
        for _ in range(k):
            if s.n==0:
                if s.p+4>len(s.r): raise ValueError('eof')
                s.cur=int.from_bytes(s.r[s.p:s.p+4],'big'); s.p+=4; s.n=32
            s.n-=1; s.used+=1; v=(v<<1)|((s.cur>>s.n)&1)
        return v
def _gf_sub(br,op,w5,w6,vr,low):
    if op==0: return w6
    if op==1: return w5
    if op==2: return ((w5<<4)|(w5&15))&0xffff
    if op==3: return (w5>>4)|(w5&0xf000)
    if op==4: return br.bits(4)*0x1111
    if op==5:
        v=vr(br.bits(4)+3); return v&0xffff if low else v>>16
    if op==6: return (w5&0xfff0)|br.bits(4)
    if op==7: return (w5&0x0fff)|(br.bits(4)<<12)
    if op==8: return ((w5<<4)|br.bits(4))&0xffff
    if op==9: return (w5&0xff00)|br.bits(8)
    if op==10: return (w5&0xff)|(br.bits(8)<<8)
    if op==11: return ((w5<<4)&0xff00)|br.bits(8)
    if op==12: return ((w5>>4)&0xff)|(br.bits(8)<<8)
    if op==13:
        n=br.bits(4); return (w5&0xf000)|(n<<8)|br.bits(8)
    if op==14:
        b=br.bits(8); return (b<<8)|(w5&15)|(br.bits(4)<<4)
    b=br.bits(8); return (b<<8)|br.bits(8)
def gf_dec(r,o,nbytes,limit=None):
    """-> (bytes, stream length) or None"""
    n=nbytes>>2
    if n<=0: return None
    try:
        br=_GfBr(r,o); out=[]; d5=d6=0
        mtf=list(range(16))
        def put(v):
            nonlocal d5,d6
            d6=d5; d5=v&_GF_M; out.append(d5)
        def vr(dist):
            i=len(out)-dist
            if i<0: raise ValueError('back')
            return out[i]
        tab=_GF_OPT[br.bits(4) & 3] if True else None
        while len(out)<n:
            h=tab[br.bits(4)]
            if h==0:
                for _ in range(br.bits(4)+1): put(0)
            elif h==1: put(d5)
            elif h==2: put(d6)
            elif h==3: put(br.bits(4)*0x11111111)
            elif h==4: put(br.bits(8)*0x01010101)
            elif h==5: put((d5<<4)|br.bits(4))
            elif h==6: put((d5>>4)|(br.bits(4)<<28))
            elif h==7: put(vr(br.bits(4)+3))
            elif h==8: put(vr(br.bits(8)+0x13))
            elif h==11: put((d5>>4)|(d5&0xf0000000))
            elif h==12: put(((d5<<4)&0xffffff00)|br.bits(8))
            elif h in (13,21):
                a,b=(5,2) if h==13 else (7,5)
                if br.bits(1): dist=(1<<a)+1+br.bits(12)
                else: dist=1+br.bits(a)
                L=br.bits(b)+4
                for _ in range(L): put(vr(dist))
            elif h==14: put((br.bits(8)<<24)|(d5&0xffffff))
            elif h==15:
                v=vr(br.bits(4)+3); put((v<<4)|br.bits(4))
            elif h==18:
                if br.bits(1)==0:
                    for _ in range(br.bits(3)+1): put(0)
                else:
                    k=br.bits(3)+1; v=br.bits(4)*0x11111111
                    for _ in range(k): put(v)
            elif h==19: put((d5<<4)|(d5&15))
            elif h==20: put((d5&0xffffff00)|br.bits(8))
            elif h in (9,10,16,17):
                if h in (9,16): cnt=1
                elif br.bits(1): cnt=br.bits(4)+6
                else: cnt=br.bits(2)+2
                for _ in range(cnt):
                    if len(out)>=n: break
                    if h in (9,10) and br.bits(1)==0:
                        v=0
                        for _ in range(8):
                            k=0
                            while br.bits(1)==0: k+=1
                            if k>15: raise ValueError('mtf')
                            x=mtf.pop(k); mtf.insert(0,x); v=(v<<4)|x
                    else:
                        hi=_gf_sub(br,br.bits(4),d5>>16,d6>>16,vr,False)
                        lo=_gf_sub(br,br.bits(4),d5&0xffff,d6&0xffff,vr,True)
                        v=(hi<<16)|lo
                        if h in (9,10):
                            for s in range(28,-1,-4):
                                x=(v>>s)&15; mtf.remove(x); mtf.insert(0,x)
                    put(v)
            if limit and br.p-o>limit: return None
        if len(out)>n: out=out[:n]  # decoder overruns too (VRAM)
        return b''.join(x.to_bytes(4,'big') for x in out), (br.used+15)//16*2
    except (ValueError,IndexError):
        return None

class _GfBw:
    def __init__(s): s.v=0; s.n=0
    def put(s,val,k): s.v=(s.v<<k)|(val&((1<<k)-1)); s.n+=k
    def bytes(s):
        k=(-s.n)%16; v=s.v<<k; n=s.n+k
        return v.to_bytes(n//8,'big') if n else b''

def _gf_subcost(t,w5,w6,dv):
    """cheapest sub-op producing word t; dv(dist)->word or None. -> (bits, op, args)"""
    if t==w6: return (4,0,())
    if t==w5: return (4,1,())
    if t==((w5<<4)|(w5&15))&0xffff: return (4,2,())
    if t==(w5>>4)|(w5&0xf000): return (4,3,())
    if t==(t&15)*0x1111: return (8,4,(t&15,))
    for d in range(3,19):
        if dv(d)==t: return (8,5,(d-3,))
    if t&0xfff0==w5&0xfff0: return (8,6,(t&15,))
    if t&0x0fff==w5&0x0fff: return (8,7,(t>>12,))
    if t>>4==(w5&0xfff): return (8,8,(t&15,))
    if t&0xff00==w5&0xff00: return (12,9,(t&255,))
    if t&0xff==w5&0xff: return (12,10,(t>>8,))
    if t&0xff00==(w5<<4)&0xff00: return (12,11,(t&255,))
    if t&0xff==(w5>>4)&0xff: return (12,12,(t>>8,))
    if t&0xf000==w5&0xf000: return (16,13,((t>>8)&15,t&255))
    if t&0xf==w5&0xf: return (16,14,(t>>8,(t>>4)&15))
    return (20,15,(t>>8,t&255))

def _gf_subput(bw,op,args):
    bw.put(op,4)
    if op==5 or op in (4,6,7,8): bw.put(args[0],4)
    elif op in (9,10,11,12): bw.put(args[0],8)
    elif op==13: bw.put(args[0],4); bw.put(args[1],8)
    elif op==14: bw.put(args[0],8); bw.put(args[1],4)
    elif op==15: bw.put(args[0],8); bw.put(args[1],8)

def _gf_enc_mode(data,mode):
    n=len(data)//4
    D=[int.from_bytes(data[i*4:i*4+4],'big') for i in range(n)]
    tab=_GF_OPT[mode]; code={}
    for nib,h in enumerate(tab): code.setdefault(h,nib)
    hasm=9 in code
    ops=[]; mtf=list(range(16)); heads={}; reg=0
    i=0
    while i<n:
        while reg+4<=i:
            heads.setdefault(tuple(D[reg:reg+4]),[]).append(reg); reg+=1
        t=D[i]; d5=D[i-1] if i>=1 else 0; d6=D[i-2] if i>=2 else 0
        best=[None]
        def cand(cost,nl,tok):
            b=best[0]
            if b is None or cost*b[1]<b[0]*nl or (cost*b[1]==b[0]*nl and nl>b[1]): best[0]=(cost,nl,tok)
        if t==0:
            k=1
            while i+k<n and D[i+k]==0 and k<16: k+=1
            if 0 in code: cand(8,k,(0,[(k-1,4)]))
            if 18 in code: cand(8,min(k,8),(18,[(0,1),(min(k,8)-1,3)]))
        if 18 in code and t==(t&15)*0x11111111:
            k=1
            while i+k<n and D[i+k]==t and k<8: k+=1
            cand(12,k,(18,[(1,1),(k-1,3),(t&15,4)]))
        if i>=1 and t==d5 and 1 in code: cand(4,1,(1,[]))
        if i>=2 and t==d6 and 2 in code: cand(4,1,(2,[]))
        if t==(t&15)*0x11111111 and 3 in code: cand(8,1,(3,[(t&15,4)]))
        if t==(t&255)*0x01010101 and 4 in code: cand(12,1,(4,[(t&255,8)]))
        if (t>>4)==(d5&0x0fffffff) and 5 in code: cand(8,1,(5,[(t&15,4)]))
        if (t&0x0fffffff)==(d5>>4) and 6 in code: cand(8,1,(6,[(t>>28,4)]))
        if t==((d5>>4)|(d5&0xf0000000)) and 11 in code: cand(4,1,(11,[]))
        if t==(((d5<<4)|(d5&15))&_GF_M) and 19 in code: cand(4,1,(19,[]))
        if (t&0xffffff00)==((d5<<4)&0xffffff00) and 12 in code: cand(12,1,(12,[(t&255,8)]))
        if (t&0xffffff)==(d5&0xffffff) and 14 in code: cand(12,1,(14,[(t>>24,8)]))
        if (t&0xffffff00)==(d5&0xffffff00) and 20 in code: cand(12,1,(20,[(t&255,8)]))
        if 7 in code:
            for d in range(3,min(i,18)+1):
                if D[i-d]==t: cand(8,1,(7,[(d-3,4)])); break
        if 8 in code:
            for d in range(19,min(i,274)+1):
                if D[i-d]==t: cand(12,1,(8,[(d-19,8)])); break
        if 15 in code:
            for d in range(3,min(i,18)+1):
                if (((D[i-d]<<4)&_GF_M)|(t&15))==t: cand(12,1,(15,[(d-3,4),(t&15,4)])); break
        if i+4<=n and (13 in code or 21 in code):
            bl=0; bd=0
            for j in reversed(heads.get(tuple(D[i:i+4]),())):
                d=i-j
                if d>4224: break
                L=4
                while i+L<n and L<35 and D[i+L]==D[i+L-d]: L+=1
                if L>bl: bl,bd=L,d
                if L==35: break
            for d in (1,2,3):
                if i-d>=0:
                    L=0
                    while i+L<n and L<35 and D[i+L]==D[i+L-d]: L+=1
                    if L>=4 and L>bl: bl,bd=L,d
            if bl>=4:
                for h,a,b in ((13,5,2),(21,7,5)):
                    if h not in code: continue
                    L=min(bl,(1<<b)+3); d=bd
                    if d<=(1<<a): f=[(0,1),(d-1,a)]; c=5+a+b
                    elif d<=(1<<a)+4096: f=[(1,1),(d-(1<<a)-1,12)]; c=17+b
                    else: continue
                    cand(c,L,(h,f+[(L-4,b)]))
        def dvh(d): return (D[i-d]>>16) if i-d>=0 else None
        def dvl(d): return (D[i-d]&0xffff) if i-d>=0 else None
        hi=_gf_subcost(t>>16,d5>>16,d6>>16,dvh); lo=_gf_subcost(t&0xffff,d5&0xffff,d6&0xffff,dvl)
        if hasm:
            m=mtf[:]; c=0
            for s in range(28,-1,-4):
                x=(t>>s)&15; k=m.index(x); c+=k+1; m.pop(k); m.insert(0,x)
            lit=('m',None,c+1) if c<=hi[0]+lo[0] else ('s',(hi,lo),hi[0]+lo[0]+1)
        else:
            lit=('s',(hi,lo),hi[0]+lo[0])
        cand(4+lit[2]-(1 if hasm else 0)+ (1 if hasm else 0),1,('L',lit))
        cost,nl,tok=best[0]
        if tok[0]=='L' and hasm:
            for s in range(28,-1,-4):
                x=(t>>s)&15; mtf.remove(x); mtf.insert(0,x)
        ops.append((tok,i,nl)); i+=nl
    bw=_GfBw(); bw.put(mode,4)
    blk=10 if hasm else 17; sng=9 if hasm else 16
    mtf=list(range(16)); k=0
    while k<len(ops):
        tok,i,nl=ops[k]
        if tok[0]!='L':
            bw.put(code[tok[0]],4)
            for v,b in tok[1]: bw.put(v,b)
            k+=1; continue
        j=k
        while j<len(ops) and ops[j][0][0]=='L' and j-k<21: j+=1
        cnt=j-k
        if cnt>=2:
            bw.put(code[blk],4)
            if cnt>=6: bw.put(1,1); bw.put(cnt-6,4)
            else: bw.put(0,1); bw.put(cnt-2,2)
        else: bw.put(code[sng],4)
        for q in range(k,j):
            (_,lit),i,_=ops[q]; t=D[i]
            if hasm: bw.put(0 if lit[0]=='m' else 1,1)
            if lit[0]=='m':
                for s in range(28,-1,-4):
                    x=(t>>s)&15; kk=mtf.index(x); bw.put(1,kk+1); mtf.pop(kk); mtf.insert(0,x)
            else:
                (hc,ho,ha),(lc,lo_,la)=lit[1]
                _gf_subput(bw,ho,ha); _gf_subput(bw,lo_,la)
                if hasm:
                    for s in range(28,-1,-4):
                        x=(t>>s)&15; mtf.remove(x); mtf.insert(0,x)
        k=j
    return bw.bytes()

def gf_enc(data):
    best=None
    for mode in range(4):
        b=_gf_enc_mode(data,mode)
        if best is None or len(b)<len(best): best=b
    return best

_DW_OPS = tuple(['Z' * k for k in range(1, 32)] + ['D' * k for k in range(1, 49)] + ['L' * k for k in range(1, 9)]
                + ['d' * k for k in range(1, 5)] + ['ZD' * k for k in range(1, 25)] + ['ZL' * k for k in range(1, 9)]
                + ['Zd' * k for k in range(1, 4)] + ['L' + 'D' * k for k in range(1, 33)]
                + ['d' + 'D' * k for k in range(1, 31)] + ['LDL' + 'D' * k for k in range(1, 31)]
                + ['S' * k for k in range(1, 17)] + ['ZS' * k for k in range(1, 17)]
                + [('RUN', k) for k in range(2, 7)] + [None])
def dw_dec(r,o):
    try:
        n0,n1=struct.unpack_from('>HH',r,o)
        dic=o+4; lit=dic+2*n0; p=lit+2*n1
        if p>len(r): return None
        def W(a): return r[a]<<8|r[a+1]
        out=bytearray(); li=0; si=1
        while True:
            op=r[p]; p+=1
            pr=_DW_OPS[op]
            if pr is None: break
            if isinstance(pr,tuple):
                b=r[p]; p+=1
                if b>=n0: return None
                w=W(dic+2*b)
                for _ in range(pr[1]): out+=b'\0\0'+bytes([w>>8,w&255])
                continue
            for c in pr:
                if c=='Z': out+=b'\0\0'
                elif c=='L':
                    if li>=n1: return None
                    out+=r[lit+2*li:lit+2*li+2]; li+=1
                elif c=='S':
                    out+=r[dic+2*si:dic+2*si+2]; si+=1
                else:
                    b=r[p]+(256 if c=='d' else 0); p+=1
                    if b>=n0: return None
                    out+=r[dic+2*b:dic+2*b+2]
            if len(out)>0x10000: return None
        return bytes(out), (p-o+1)&~1, (n0,n1,li,si)
    except IndexError:
        return None

def _dw_pats():
    pats=[]
    for op,p in enumerate(_DW_OPS):
        if p is None or isinstance(p,tuple) or 'S' in p: continue
        pats.append((op,p))
    return pats
_DW_PATS=None
def dw_enc(data):
    global _DW_PATS
    if _DW_PATS is None: _DW_PATS=_dw_pats()
    if len(data)%2: return None
    W=[(data[i]<<8)|data[i+1] for i in range(0,len(data),2)]
    n=len(W)
    import collections
    fr=collections.Counter(w for w in W if w)
    order=[w for w,f in sorted(fr.items(),key=lambda x:(-x[1],x[0])) if f>=2]
    best=_dw_enc2(W)
    b3=_dw_enc3(W)
    if b3 and len(b3)<len(best): best=b3
    for nd1 in (0,64,128,256):
        d0=order[:256]; d1=order[256:256+nd1]
        res=_dw_enc1(W,d0,d1)
        if best is None or len(res)<len(best): best=res
        if len(order)<=256: break
    return best

def _dw_enc1(W,d0,d1):
    n=len(W)
    i0={w:i for i,w in enumerate(d0)}; i1={w:i for i,w in enumerate(d1)}
    INF=1<<30
    cost=[INF]*(n+1); back=[None]*(n+1); cost[0]=0
    # pattern matching by class
    for i in range(n):
        c0=cost[i]
        if c0==INF: continue
        for op,p in _DW_PATS:
            L=len(p)
            if i+L>n: continue
            c=1; ok=True
            for k,ch in enumerate(p):
                w=W[i+k]
                if ch=='Z':
                    if w: ok=False; break
                elif ch=='D':
                    if w not in i0: ok=False; break
                    c+=1
                elif ch=='d':
                    if w not in i1: ok=False; break
                    c+=1
                else: c+=2
            if ok and c0+c<cost[i+L]: cost[i+L]=c0+c; back[i+L]=(i,op,None)
        # RUN: (Z, D0[b]) * k, k=2..6
        if i+1<n and W[i]==0 and W[i+1] in i0:
            w=W[i+1]
            for k in range(2,7):
                if i+2*k>n or W[i+2*k-2]!=0 or W[i+2*k-1]!=w: break
                if c0+2<cost[i+2*k]: cost[i+2*k]=c0+2; back[i+2*k]=(i,0xf8+k,None)
    # backtrack
    ops=[]; j=n
    while j>0:
        i,op,_=back[j]; ops.append((i,op)); j=i
    ops.reverse()
    cmd=bytearray(); lit=bytearray()
    for i,op in ops:
        cmd.append(op)
        if op>=0xfa:
            cmd.append(i0[W[i+1]]); continue
        for k,ch in enumerate(_DW_OPS[op]):
            w=W[i+k]
            if ch=='D': cmd.append(i0[w])
            elif ch=='d': cmd.append(i1[w])
            elif ch=='L': lit+=bytes([w>>8,w&255])
    cmd.append(0xff)
    dic=d0+[0]*(256-len(d0))+d1 if d1 else d0
    if not d0: dic=[0]
    out=struct.pack('>HH',len(dic),len(lit)//2)+b''.join(struct.pack('>H',w) for w in dic)+bytes(lit)+bytes(cmd)
    if len(out)%2: out+=b'\0'
    return out

_DW_PATS_S=None
def _dw_enc2(W):
    global _DW_PATS_S
    if _DW_PATS_S is None:
        _DW_PATS_S=[(op,p) for op,p in enumerate(_DW_OPS) if p is not None and not isinstance(p,tuple)]
    n=len(W)
    dic=[0]; idx={}
    cls=[]
    for w in W:
        if w==0: cls.append('Z'); continue
        if w not in idx:
            idx[w]=len(dic); dic.append(w); cls.append('S')
        else:
            k=idx[w]; cls.append('D' if k<256 else 'd' if k<512 else 'L')
    INF=1<<30
    cost=[INF]*(n+1); back=[None]*(n+1); cost[0]=0
    for i in range(n):
        c0=cost[i]
        if c0==INF: continue
        for op,p in _DW_PATS_S:
            L=len(p)
            if i+L>n: continue
            c=1; ok=True
            for k,ch in enumerate(p):
                q=cls[i+k]
                if ch!=q: ok=False; break
                if ch in 'Dd': c+=1
                elif ch=='L': c+=2
            if ok and c0+c<cost[i+L]: cost[i+L]=c0+c; back[i+L]=(i,op)
        if i+1<n and cls[i]=='Z' and cls[i+1]=='D':
            w=W[i+1]
            for k in range(2,7):
                if i+2*k>n or W[i+2*k-2]!=0 or W[i+2*k-1]!=w or cls[i+2*k-1]!='D': break
                if c0+2<cost[i+2*k]: cost[i+2*k]=c0+2; back[i+2*k]=(i,0xf8+k)
    if cost[n]==INF: return None
    ops=[]; j=n
    while j>0:
        i,op=back[j]; ops.append((i,op)); j=i
    ops.reverse()
    cmd=bytearray(); lit=bytearray()
    for i,op in ops:
        cmd.append(op)
        if op>=0xfa: cmd.append(idx[W[i+1]]); continue
        for k,ch in enumerate(_DW_OPS[op]):
            w=W[i+k]
            if ch=='D': cmd.append(idx[w])
            elif ch=='d': cmd.append(idx[w]-256)
            elif ch=='L': lit+=bytes([w>>8,w&255])
    cmd.append(0xff)
    out=struct.pack('>HH',len(dic),len(lit)//2)+b''.join(struct.pack('>H',w) for w in dic)+bytes(lit)+bytes(cmd)
    if len(out)%2: out+=b'\0'
    return out

def _dw_dp(W,cls,flex):
    """cls per pos: Z/F/R or fixed S/D/d/L. flex=True: F matches S(0) or D(1); R matches D(1); L any nonzero (2)."""
    global _DW_PATS_S
    if _DW_PATS_S is None:
        _DW_PATS_S=[(op,p) for op,p in enumerate(_DW_OPS) if p is not None and not isinstance(p,tuple)]
    n=len(W); INF=1<<30
    cost=[INF]*(n+1); back=[None]*(n+1); cost[0]=0
    for i in range(n):
        c0=cost[i]
        if c0==INF: continue
        for op,p in _DW_PATS_S:
            L=len(p)
            if i+L>n: continue
            c=1; ok=True
            for k,ch in enumerate(p):
                q=cls[i+k]
                if flex:
                    if ch=='Z':
                        if q!='Z': ok=False; break
                    elif ch=='S':
                        if q!='F': ok=False; break
                    elif ch=='D':
                        if q=='Z': ok=False; break
                        c+=1
                    elif ch=='L':
                        if q=='Z': ok=False; break
                        c+=2
                    else: ok=False; break
                else:
                    if ch!=q: ok=False; break
                    if ch in 'Dd': c+=1
                    elif ch=='L': c+=2
            if ok and c0+c<cost[i+L]: cost[i+L]=c0+c; back[i+L]=(i,op)
        if i+1<n and cls[i]=='Z' and cls[i+1] in ('D','F','R'):
            w=W[i+1]
            for k in range(2,7):
                if i+2*k>n or W[i+2*k-2]!=0 or W[i+2*k-1]!=w: break
                if not flex and cls[i+2*k-1]!='D': break
                if c0+2<cost[i+2*k]: cost[i+2*k]=c0+2; back[i+2*k]=(i,0xf8+k)
    if cost[n]==INF: return None
    ops=[]; j=n
    while j>0:
        i,op=back[j]; ops.append((i,op)); j=i
    ops.reverse()
    return ops

def _dw_enc3(W):
    n=len(W); seen=set(); cls=[]
    for w in W:
        if w==0: cls.append('Z')
        elif w in seen: cls.append('R')
        else: seen.add(w); cls.append('F')
    ops=_dw_dp(W,cls,True)
    # which positions were emitted with S
    sw=[]; usedS=set()
    for i,op in ops:
        if op>=0xfa: continue
        for k,ch in enumerate(_DW_OPS[op]):
            if ch=='S': sw.append(W[i+k]); usedS.add(i+k)
    import collections
    fr=collections.Counter(w for w in W if w)
    rest=[w for w,f in sorted(fr.items(),key=lambda x:-x[1]) if w not in set(sw)]
    dic=[rest[0] if rest else 0]+sw+rest[1:]
    idx={}
    for k,w in enumerate(dic):
        if k==0 or w not in idx: idx.setdefault(w,k)
    cls2=[]
    for p,w in enumerate(W):
        if w==0: cls2.append('Z')
        elif p in usedS: cls2.append('S')
        else:
            k=idx[w]; cls2.append('D' if k<256 else 'd' if k<512 else 'L')
    ops=_dw_dp(W,cls2,False)
    if ops is None: return None
    cmd=bytearray(); lit=bytearray()
    for i,op in ops:
        cmd.append(op)
        if op>=0xfa: cmd.append(idx[W[i+1]]); continue
        for k,ch in enumerate(_DW_OPS[op]):
            w=W[i+k]
            if ch=='D': cmd.append(idx[w])
            elif ch=='d': cmd.append(idx[w]-256)
            elif ch=='L': lit+=bytes([w>>8,w&255])
    cmd.append(0xff)
    # trim dict entries never referenced (tail)
    out=struct.pack('>HH',len(dic),len(lit)//2)+b''.join(struct.pack('>H',w) for w in dic)+bytes(lit)+bytes(cmd)
    if len(out)%2: out+=b'\0'
    return out


_GF_TAB_RE = _re.compile(rb'\x24\x7c(....)\xe7\x40\x45\xf2\x00\x00\x20\x6a\x00\x02\x32\x2a\x00\x06\x30\x12\x4e\xb9', _re.S)
_GF_SIG1 = bytes.fromhex('47f8effc70001780000052400c400010')
_GF_SIG2 = bytes.fromhex('ba7900c0000865e072001218d241303b105a4efb0056')


def gf_scan(rom):
    r = bytes(rom)
    if r.find(_GF_SIG1) < 0 or r.find(_GF_SIG2) < 0:
        return []
    out = {}
    for m in _GF_TAB_RE.finditer(r):
        t = struct.unpack('>I', m.group(1))[0]
        i = t
        while i + 8 <= len(r):
            meth, a, n = struct.unpack_from('>HIH', r, i)
            if meth not in (0, 4, 0x14, 0x1C) or (meth and not 0 < a < len(r)):
                break
            if meth in (0x14, 0x1C) and a % 2 == 0 and a not in out:
                if meth == 0x1C:
                    x = gf_dec(r, a, n) if n and n % 4 == 0 else None
                    if x:
                        out[a] = [a, n, x[1], 'gfsp', {'refs': (i + 2,), 'n': n}]
                else:
                    x = dw_dec(r, a)
                    if x:
                        out[a] = [a, len(x[0]), x[1], 'gfdw', {'refs': (i + 2,)}]
            i += 8
    return [out[a] for a in sorted(out)]


def _gf_unpack(rom, e):
    if e[3] == 'gfsp':
        return gf_dec(bytes(rom), e[0], e[4]['n'])
    x = dw_dec(bytes(rom), e[0])
    return (x[0], x[1]) if x else None


class GFFmt(BatmanReturnsFmt):
    """Garfield: блоки можна переносити (u32 у таблиці ресурсів)."""

    def in_place(self, dlg):
        return False

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        x = _gf_unpack(rom, e)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        if e[3] == 'gfsp':
            if len(data) != e[4]['n']:
                raise ValueError('розмір даних має лишитися %d байт' % e[4]['n'])
            return gf_enc(bytes(data))
        return dw_enc(bytes(data))

    def reprobe(self, app, e):
        x = _gf_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        e = [target, entry[1], 0, entry[3], entry[4]]
        x = _gf_unpack(app.rom, e)
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


def scan_tables(rom, platform):
    if platform != 'md':
        return []
    br = br_scan(rom)
    eh = eh_scan(rom, br + _br_extra(rom, br)) if br else []
    if eh:
        eo = {e[0] for e in eh}
        br = [e for e in br if e[0] not in eo]
        al = sorted(br + eh, key=lambda e: e[0])
        for a, c in zip(al, al[1:]):
            if 0 < a[0] + a[2] - c[0] <= 2:
                a[2] = c[0] - a[0]       # останнє слово потоку brlz — перше слово наступного блоку
    return (cz_scan(rom) + s2_scan(rom) + ga_scan(rom) + sh_scan(rom) + br + eh + nemw_scan(rom) + h2_scan(rom)
            + ts_scan(rom) + gf_scan(rom)
            + kosp_scan(rom) + ps2_scan(rom))


def unpack(rom, e):
    f = e[3]
    if f == 'tssp':
        return ts_sp_dec(bytes(rom), e[0], 0x10000)
    if f in ('gfsp', 'gfdw'):
        return _gf_unpack(rom, e)
    if f == 'czl':
        return czl_decompress(rom, e[0])
    if f == 'czm':
        return czm_decompress(rom, e[0])
    if f == 'czb':
        return czb_decompress(rom, e[4][0], e[4][1]) if len(e) > 4 and isinstance(e[4], tuple) else None
    if f == 'kosw':
        return kos_decompress(rom, e[0])
    if f == 'nemw':
        return nem_decompress(rom, e[0])
    if f == 'garl':
        return ga_rle_decode(rom, e[0])
    if f in ('shr', 'sht', 'shl', 'shp', 'shc'):
        return sh_unpack(rom, e)
    if f == 'brlz':
        x = br_decode(rom, e[0])
        return (x[0], x[1]) if x else None
    if f == 'ehsp':
        return eh_unpack(rom, e)
    if f in ('h2rw', 'h2sp'):
        return h2_unpack(rom, e)
    if f == 'kosp':
        return kosp_decode(rom, e[0])
    if f == 'ps2t':
        x = ps2_decode(bytes(rom), e[0])
        return (x[0], x[1]) if x else None
    return None


def pack(data, kind, meta):
    if kind == 'tssp':
        return ts_sp_enc(bytes(data))
    if kind == 'gfsp':
        return gf_enc(bytes(data))
    if kind == 'gfdw':
        return dw_enc(bytes(data))
    if kind == 'czl':
        return czl_compress(data)
    if kind == 'czm' and isinstance(meta, (bytes, bytearray)):
        return czm_compress(data, meta)
    if kind == 'kosw':
        return kos_compress(data)
    if kind == 'nemw':
        return nem_compress(data)
    if kind == 'garl':
        if len(data) != 560:
            raise ValueError('Гра бере з клітинки рівно 560 байтів (20 × 28).')
        return ga_rle_encode(data)
    if kind == 'brlz':
        return br_encode(data)
    if kind == 'ehsp':
        return eh_pack(data, meta)
    if kind == 'kosp':
        return kosp_encode(data)
    if kind == 'ps2t':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів.' % n)
        return ps2_encode(data)
    if kind == 'h2rw':
        return h2rw_encode(data)
    if kind == 'h2sp':
        if not isinstance(meta, dict) or 'fs' not in meta:
            raise ValueError('Невідомі розміри кадрів.')
        return h2sp_encode(data, meta['fs'], meta.get('x4', [0, 0, 0, 0]))
    if kind in ('shp', 'shc'):
        meta = meta or {}
        st = _sh_pad(sh_encode(data), meta.get('room', 0) - (4 if kind == 'shc' else 0))
        if kind == 'shc':
            return struct.pack('>HH', meta.get('vram', 0), meta.get('cnt', 0)) + st
        return st
    if kind in ('shr', 'sht', 'shl'):
        st = sh_encode(data)
        if kind == 'shr':
            meta = meta or {}
            return struct.pack('>HH', meta.get('vram', 0), _sh_count(meta, len(data))) + st
        return st
    raise ValueError(kind)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'kosw':
        r = kos_decompress(rom, off, max(max_size, 0x10000))
        return (len(r[0]), r[1]) if r else None
    if kind == 'nemw':
        r = nem_decompress(rom, off)
        return (len(r[0]), r[1]) if r else None
    if kind == 'kosp':
        r = kosp_decode(rom, off, max(max_size, 0x10000))
        return (len(r[0]), r[1]) if r else None
    if kind not in ('czl', 'czm'):
        return None
    r = (czl_decompress if kind == 'czl' else czm_decompress)(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'czl': ComixChainFmt, 'czm': ComixChainFmt, 'czb': ComixDictFmt,
             'kosw': KosTabFmt, 'nemw': KosTabFmt, 'garl': GaRleFmt, 'shr': ShinobiFmt, 'sht': ShinobiFmt, 'shl': ShinobiFmt,
             'brlz': BatmanReturnsFmt, 'shp': CrackersFmt, 'shc': CrackersFmt, 'h2rw': H2Fmt, 'h2sp': H2Fmt, 'kosp': MDGameBigFmt,
             'ps2t': PS2Fmt, 'ehsp': EHFmt, 'tssp': TSSpFmt, 'gfsp': GFFmt, 'gfdw': GFFmt}
