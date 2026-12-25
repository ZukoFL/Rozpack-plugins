# -*- coding: utf-8 -*-
"""Плагін Rozpack. Sega: Comix Zone (LZSS тайлів і карт, словниковий формат), Sonic the Hedgehog 2
(Kosinski з таблиці 16-бітних зсувів і з коду гри), Streets of Rage (Kosinski і Enigma з таблиць рівнів),
Golden Axe II (RLE клітинок рівня), Shinobi III (LZ групами по 8 елементів), Batman Returns (LZ бітовим потоком),
Ghouls'n Ghosts (Nemesis з таблиці 16-бітних зсувів).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Sega (Comix Zone, Sonic the Hedgehog 2, Sonic Compilation, Sonic Crackers, Streets of Rage, Golden Axe II, Shinobi III, Batman Returns, Ghouls\'n Ghosts)'
PLATFORMS = ('md',)
ORDER = 62
FORMATS = {'czl': 'Sega LZSS (тайли)', 'czm': 'Sega LZSS (карта)', 'czb': 'Sega, словник',
           'kosw': 'Kosinski (16-бітна таблиця)', 'garl': 'Sega RLE клітинок рівня (Golden Axe II)',
           'shr': 'Shinobi III LZ (запис із заголовком)', 'sht': 'Shinobi III LZ (таблиця)', 'shl': 'Shinobi III LZ',
           'brlz': 'Batman Returns LZ (бітовий)', 'nemw': 'Nemesis (16-бітна таблиця)',
           'shp': 'Shinobi III LZ (Sonic Crackers, блок)', 'shc': 'Shinobi III LZ (Sonic Crackers, запис списку)'}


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


def scan_tables(rom, platform):
    return cz_scan(rom) + s2_scan(rom) + ga_scan(rom) + sh_scan(rom) + br_scan(rom) + nemw_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    f = e[3]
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
    return None


def pack(data, kind, meta):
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
    if kind not in ('czl', 'czm'):
        return None
    r = (czl_decompress if kind == 'czl' else czm_decompress)(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'czl': ComixChainFmt, 'czm': ComixChainFmt, 'czb': ComixDictFmt,
             'kosw': KosTabFmt, 'nemw': KosTabFmt, 'garl': GaRleFmt, 'shr': ShinobiFmt, 'sht': ShinobiFmt, 'shl': ShinobiFmt,
             'brlz': BatmanReturnsFmt, 'shp': CrackersFmt, 'shc': CrackersFmt}
