# -*- coding: utf-8 -*-
"""Плагін Rozpack. Taito: LZ з однобайтовими копіями (The Flintstones, Mega Drive);
LZ The Flintstones: The Treasure of Sierra Madrock (SNES);
тайли з XOR-різницею площин The Flintstones: King Rock Treasure Island (GB); LZSS Cadash (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Taito'
PLATFORMS = ('md', 'snes', 'gb')
ORDER = 71
FORMATS = {'taitolz': 'Taito LZ', 'tsnz': 'Taito LZ (SNES)', 'tfxr': 'Taito XOR-площини (GB)',
           'tchq': 'Taito: нулі + XOR рядків (Chase H.Q. II)', 'tcad': 'Taito LZSS (Cadash)'}


# =====================================================================
#  [слово: kk nnnnnnnnnnnnnn] — режим k (0–3) і кількість груп − 1; далі групи: байт прапорців (старший
#  біт першим) і 8 елементів: 0 — байт як є; 1 — байт копії: старші 4+k біт — відстань − 1,
#  молодші 4−k біт — довжина − 2. Розмір розпакованого не записано — він випливає з кількості груп.
#  Блоки знаходимо за кодом гри: lea блок,a0 перед викликом розпаковувача (чи його обгорток),
#  таблиці списків завантаження і блоки, що йдуть одразу за знайденими.
# =====================================================================
_TAITO_SIG = bytes.fromhex('3e183407ce7c3fffbf42e55a72049242740 1e36a53421a187c07'.replace(' ', ''))
TAITO_MAX_OUT = 0x8000


def taito_decompress(rom, off, max_out=TAITO_MAX_OUT, data=True):
    """(дані, довжина_стисненого) або None (data=False — лише розміри, швидше)."""
    n = len(rom)
    if off + 3 > n:
        return None
    h = (rom[off] << 8) | rom[off + 1]
    k = h >> 14
    cnt = (h & 0x3FFF) + 1
    if cnt * 8 > max_out:
        return None
    d1 = 4 - k
    mask = (1 << d1) - 1
    p = off + 2
    out = bytearray() if data else None
    olen = 0
    try:
        for _g in range(cnt):
            f = rom[p]
            p += 1
            for _b in range(8):
                if f & 0x80:
                    c = rom[p]
                    p += 1
                    d = (c >> d1) + 1
                    if d > olen:
                        return None
                    L = (c & mask) + 2
                    if data:
                        q = olen - d
                        for _ in range(L):
                            out.append(out[q])
                            q += 1
                    olen += L
                else:
                    if data:
                        out.append(rom[p])
                    p += 1
                    olen += 1
                f = (f << 1) & 0xFF
            if olen > max_out:
                return None
    except IndexError:
        return None
    return (bytes(out) if data else olen), p - off


def _taito_dp(data, k, lb):
    """Мінімальна кількість елементів, кратна 8. Повертає (елементи, [(довжина, відстань)…]) або None."""
    n = len(data)
    maxL = (1 << (4 - k)) + 1
    INF = 1 << 30
    # best[i][m] — найменше елементів для data[i:], щоб загальна кількість ≡ m (mod 8)
    best = [[INF] * 8 for _ in range(n + 1)]
    choice = [[0] * 8 for _ in range(n + 1)]
    best[n][0] = 0
    for i in range(n - 1, -1, -1):
        bi = best[i]
        ci = choice[i]
        nxt = best[i + 1]
        for m in range(8):
            v = nxt[(m - 1) & 7]
            if v + 1 < bi[m]:
                bi[m] = v + 1
                ci[m] = 1
        top = min(lb[i][k], maxL, n - i)
        for L in range(2, top + 1):
            nx = best[i + L]
            for m in range(8):
                v = nx[(m - 1) & 7]
                if v + 1 < bi[m]:
                    bi[m] = v + 1
                    ci[m] = L
    if best[0][0] >= INF:
        return None
    toks = []
    i, m = 0, 0
    while i < n:
        L = choice[i][m]
        toks.append(L)
        i += L
        m = (m - 1) & 7
    return toks


def taito_compress(data):
    """Кількість елементів має бути кратною 8 (гра розпаковує цілі групи). Якщо дані так не розбити,
    в кінець дописуємо до 7 копій останнього байта (розпаковане стане на стільки ж довшим)."""
    data = bytes(data)
    if not data or len(data) > TAITO_MAX_OUT:
        raise ValueError('Розмір даних — від 1 до %d байт.' % TAITO_MAX_OUT)
    for pad in range(8):
        r = _taito_pack(data + data[-1:] * pad)
        if r is not None:
            return r
    raise ValueError('Дані не вдається розбити на цілі групи по 8 елементів.')


def _taito_pack(data):
    n = len(data)
    # найдовший збіг для вікон 16/32/64/128 і найближча відстань до нього
    lb = [[0, 0, 0, 0] for _ in range(n)]
    ld = [[0, 0, 0, 0] for _ in range(n)]
    for i in range(1, n):
        lim = min(17, n - i)
        bestL = 0
        c0 = data[i]
        for d in range(1, min(128, i) + 1):
            if data[i - d] != c0:
                continue
            L = 1
            while L < lim and data[i - d + L] == data[i + L]:
                L += 1
            if L > bestL:
                bestL = L
                for k in range(4):
                    if d <= (16 << k) and L > lb[i][k]:
                        lb[i][k] = L
                        ld[i][k] = d
            elif L > 1:
                for k in range(4):
                    if d <= (16 << k) and L > lb[i][k]:
                        lb[i][k] = L
                        ld[i][k] = d
    best = None
    for k in range(4):
        toks = _taito_dp(data, k, lb)
        if toks is not None and (best is None or len(toks) < len(best[1])):
            best = (k, toks)
    if best is None:
        return None
    k, toks = best
    d1 = 4 - k
    cnt = len(toks) // 8
    out = bytearray(((k << 14) | (cnt - 1)).to_bytes(2, 'big'))
    i = 0
    for g in range(cnt):
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            L = toks[g * 8 + b]
            if L == 1:
                out.append(data[i])
            else:
                f |= 0x80 >> b
                out.append(((ld[i][k] - 1) << d1) | (L - 2))
            i += L
        out[fpos] = f
    return bytes(out)               # заголовок читається словом — блок має починатися з парної адреси


# ---------------------------------------------------------------------
#  Пошук
# ---------------------------------------------------------------------
_RD4 = {0x201C | (r << 9) for r in range(8)} | {0x205C | (r << 9) for r in range(8)}
_RD2 = {0x301C | (r << 9) for r in range(8)} | {0x305C | (r << 9) for r in range(8)}


def _u32(rom, q):
    return int.from_bytes(rom[q:q + 4], 'big')


def taito_scan(rom):
    rom = bytes(rom)
    n = len(rom)
    sp = rom.find(_TAITO_SIG, 0, min(n, 0x40000))
    if sp < 4:
        return []
    entry = sp - 4
    code_end = min(n, 0x40000)
    # обгортки: lea xxx,a1 + bsr розпаковувач
    targets = {entry}
    for i in range(0, code_end - 8, 2):
        if rom[i:i + 2] == b'\x43\xf9' and rom[i + 6:i + 8] == b'\x61\x00':
            if i + 8 + int.from_bytes(rom[i + 8:i + 10], 'big', signed=True) == entry:
                targets.add(i)
    calls = []
    for i in range(0, code_end - 6, 2):
        w = rom[i:i + 2]
        if w in (b'\x4e\xb9', b'\x4e\xf9') and _u32(rom, i + 2) in targets:
            calls.append(i)
        elif w in (b'\x61\x00', b'\x4e\xba') and i + 2 + int.from_bytes(rom[i + 2:i + 4], 'big', signed=True) in targets:
            calls.append(i)
    ok = {}

    def good(s):
        if s not in ok:
            r = taito_decompress(rom, s, data=False) if 0x200 <= s < n and not s & 1 else None
            ok[s] = r if r and r[0] >= 32 else None
        return ok[s]
    seeds = set()
    for c in calls:
        for j in range(c - 2, max(0, c - 40), -2):
            if rom[j:j + 2] == b'\x41\xf9':
                s = _u32(rom, j + 2)
                if good(s):
                    seeds.add(s)
                break
            if rom[j:j + 2] in (b'\x4e\x75', b'\x4e\xb9', b'\x60\x00'):
                break
        # таблиця списків: lea таб,a0 / movea.l (a0,d0),a4 / move.l (a4)+,d0 / beq / movea.l d0,a0 …
        for j in range(c - 4, max(0, c - 40), -2):
            if rom[j:j + 2] == b'\x41\xf9' and rom[j + 6:j + 14] == b'\x28\x70\x00\x00\x20\x1c\x67' + rom[j + 13:j + 14] \
                    and rom[j + 14:j + 16] == b'\x20\x40':
                stride = 4
                q = j + 16
                while q < c + 60:
                    op = int.from_bytes(rom[q:q + 2], 'big')
                    if op in _RD4:
                        stride += 4
                    elif op in _RD2:
                        stride += 2
                    elif rom[q] == 0x60 or op in (0x4E75, 0x4EF9):
                        break
                    q += 2
                tb = _u32(rom, j + 2)
                for t in range(64):
                    L = _u32(rom, tb + 4 * t)
                    if not (0x200 <= L < n):
                        break
                    q = L
                    got = 0
                    for _ in range(256):
                        s = _u32(rom, q)
                        if s == 0 or not (0x200 <= s < n):
                            break
                        if good(s):
                            seeds.add(s)
                            got += 1
                        q += stride
                    if not got or _u32(rom, q):
                        break
                break
    # блоки одразу за знайденими (на них теж мають бути вказівники)
    tgt = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(rom[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        tgt.update(w for w in a if 0x200 <= w < n and not w & 1)
    found = {s: good(s) for s in seeds}
    todo = list(found)
    while todo:
        s = todo.pop()
        c = (s + found[s][1] + 1) & ~1
        if c not in found and c in tgt and good(c):
            found[c] = good(c)
            todo.append(c)
    res = []
    for s in sorted(found, key=lambda x: (x not in seeds, x)):
        L, cl = found[s]
        if any(s < e[0] + e[2] and e[0] < s + cl for e in res):
            continue
        res.append([s, L, cl, 'taitolz', None])
    res.sort()
    return res


# =====================================================================
#  SNES: The Flintstones — The Treasure of Sierra Madrock. Блок: [90][u16 розмір] + потік:
#  прапорці старшим бітом уперед (0 — байт як є), посилання за першим байтом b:
#    b < C0          — (b>>5)+2 байтів з відстані (b&1F)+1;
#    C0–F7 n         — ((b>>2)&F)+3 байтів з відстані ((b&3)<<8|n)+1;
#    F8–FF n m       — (((b&7)<<2)|(n>>6))+4 байтів з відстані ((n&3F)<<8|m)+1  (FF n<80);
#    FF n (n ≥ 80)   — серія ((n&7F)>>1)+17 байтів з відстані (n&1)+1;  FF FF — кінець.
#  Блоки знаходимо перебором: заголовок 90, кінець FF FF і розмір, що збігається з записаним.
# =====================================================================
_TSN_SIG = _re.compile(rb'\xc9\xc0\xb0\x14\x48\x2a\x2a\x2a\x29\x03\x2a\x69\x02', _re.S)


def tsn_decompress(r, o, maxo=0x10000):
    try:
        if r[o] != 0x90:
            return None
        size = r[o + 1] | r[o + 2] << 8
        q = o + 3
        out = bytearray()
        nb = fl = 0
        while True:
            if not nb:
                fl = r[q]
                q += 1
                nb = 8
            bit = fl & 0x80
            fl = (fl << 1) & 0xFF
            nb -= 1
            b = r[q]
            q += 1
            if not bit:
                out.append(b)
            else:
                if b < 0xC0:
                    L = (b >> 5) + 2
                    d = (b & 0x1F) + 1
                elif b < 0xF8:
                    L = ((b >> 2) & 15) + 3
                    d = ((b & 3) << 8 | r[q]) + 1
                    q += 1
                else:
                    n = r[q]
                    q += 1
                    if b == 0xFF and n >= 0x80:
                        if n == 0xFF:
                            if len(out) != size:
                                return None
                            return bytes(out), q - o
                        L = ((n & 0x7F) >> 1) + 0x11
                        d = (n & 1) + 1
                    else:
                        L = (((b & 7) << 2) | (n >> 6)) + 4
                        d = ((n & 0x3F) << 8 | r[q]) + 1
                        q += 1
                if d > len(out):
                    return None
                for _ in range(L):
                    out.append(out[-d])
            if len(out) > min(maxo, size):
                return None
    except IndexError:
        return None


def tsn_compress(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    # серії (відстань 1 або 2)
    run1 = [0] * (n + 1)
    run2 = [0] * (n + 2)
    for i in range(n - 1, 0, -1):
        run1[i] = run1[i + 1] + 1 if d[i] == d[i - 1] else 0
    for i in range(n - 1, 1, -1):
        run2[i] = run2[i + 1] + 1 if d[i] == d[i - 2] else 0
    heads = {}
    best = [None] * n
    for i in range(n):
        bl = bd = 0
        key = d[i:i + 3]
        if len(key) == 3:
            tries = 0
            for s0 in reversed(heads.get(key, ())):
                if i - s0 > 16384 or tries > 400:
                    break
                tries += 1
                L = 0
                while L < 33 and i + L < n and d[s0 + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s0
                    if L == 33:
                        break
        # короткі відстані для 2-байтових збігів
        sh = []
        for dd in range(1, min(32, i) + 1):
            L = 0
            while L < 7 and i + L < n and d[i - dd + L] == d[i + L]:
                L += 1
            if L >= 2:
                sh.append((L, dd))
        best[i] = (bl, bd, sh)
        heads.setdefault(d[i:i + 3], []).append(i)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd, sh = best[i]
        for L, dd in sh:
            for k in range(2, L + 1):
                v = cost[i + k] + 9
                if v < c:
                    c, h = v, ('A', k, dd)
        if bl >= 3:
            for k in range(3, bl + 1):
                if bd <= 1024 and k <= 16:
                    v = cost[i + k] + 17
                    if v < c:
                        c, h = v, ('B', k, bd)
                if k >= 4:
                    v = cost[i + k] + 25
                    if v < c:
                        c, h = v, ('C', k, bd)
        for dd, rr in ((1, run1), (2, run2)):
            if i >= dd:
                m = min(rr[i] if dd == 1 else rr[i], 80)
                for k in range(17, m + 1):
                    if k == 80 and dd == 2:
                        continue
                    v = cost[i + k] + 17
                    if v < c:
                        c, h = v, ('D', k, dd)
        cost[i] = c
        how[i] = h
    out = bytearray((0x90, n & 0xFF, n >> 8))
    toks = []
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            toks.append((0, bytes((d[i],))))
            i += 1
        else:
            t, L, dd = h
            if t == 'A':
                toks.append((1, bytes((((L - 2) << 5) | (dd - 1),))))
            elif t == 'B':
                toks.append((1, bytes((0xC0 | ((L - 3) << 2) | ((dd - 1) >> 8), (dd - 1) & 0xFF))))
            elif t == 'C':
                toks.append((1, bytes((0xF8 | ((L - 4) >> 2), (((L - 4) & 3) << 6) | ((dd - 1) >> 8), (dd - 1) & 0xFF))))
            else:
                toks.append((1, bytes((0xFF, 0x80 | ((L - 17) << 1) | (dd - 1)))))
            i += L
    toks.append((1, b'\xff\xff'))
    for k in range(0, len(toks), 8):
        grp = toks[k:k + 8]
        f = 0
        for j, (bit, _) in enumerate(grp):
            if bit:
                f |= 0x80 >> j
        out.append(f)
        for _, b in grp:
            out += b
    return bytes(out)


def tsn_scan(rom):
    r = bytes(rom)
    if not _TSN_SIG.search(r):
        return []
    res = []
    end = -1
    i = r.find(b'\x90')
    while i >= 0:
        if i >= end:
            x = tsn_decompress(r, i)
            if x and len(x[0]) >= 16:
                res.append([i, len(x[0]), x[1], 'tsnz', None])
                end = i + x[1]
        i = r.find(b'\x90', i + 1)
    return res


class TaitoSnesFmt(Fmt):
    """The Flintstones (SNES): адреси блоків у даних рівнів, тож лише на місце."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'його адресу записано в даних рівнів гри.'

    def reprobe(self, app, e):
        x = tsn_decompress(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'tsnz', None] if x else None

# =====================================================================
#  Game Boy (The Flintstones: King Rock Treasure Island): тайли по площинах із XOR-різницею.
#  На кожен тайл — дві площини; площина = байт прапорців (старший біт першим) + байти для бітів 1:
#  біт 1 — значення ^= наступний байт, 0 — рядок повторює попереднє значення (на початку площини 0).
#  Кількість тайлів записано не в блоці, а в коді / таблиці (або першим байтом блоку — таблиця рівнів).
#  Адреси: код (LD HL,блок … LD B,тайлів … CALL), таблиця [адреса][тайлів] і таблиця рівнів [адреса]→[тайлів]+дані.
#  Сусідні блоки інколи ділять кілька байтів (кінець одного = початок наступного) — такі блоки
#  об'єднано в один запис із частинами; при пакуванні спільні байти знову накладаються.
#  Лише заміна на місці; адреси частин усередині запису Rozpack переписує сам.
# =====================================================================
_TFX_SIG = _re.compile(rb'\x11..\x3e\x02\xea..\x3e\x00\xea..\x2a\x47\x0e\x08\xcb\x10\x38\x0c\xfa..\xee\x00', _re.S)


def tfx_decode(r, o, n):
    out = bytearray()
    q = o
    try:
        for _t in range(n):
            pl = []
            for _p in range(2):
                run = 0
                f = r[q]
                q += 1
                rows = []
                for b in range(8):
                    if f & (0x80 >> b):
                        run ^= r[q]
                        q += 1
                    rows.append(run)
                pl.append(rows)
            for i in range(8):
                out.append(pl[0][i])
                out.append(pl[1][i])
    except IndexError:
        return None
    return bytes(out), q - o


def tfx_encode(d):
    if len(d) % 16:
        raise ValueError('Розмір даних має бути кратним 16 байтам (тайли 2bpp).')
    out = bytearray()
    for t in range(0, len(d), 16):
        for p in range(2):
            run = f = 0
            body = bytearray()
            for i in range(8):
                v = d[t + 2 * i + p]
                if v != run:
                    f |= 0x80 >> i
                    body.append(v ^ run)
                    run = v
            out.append(f)
            out += body
    return bytes(out)


def _tfx_join(chunks):
    """Склеїти частини, накладаючи спільні байти; повертає (блок, зсуви частин)."""
    out = bytearray()
    offs = []
    for c in chunks:
        k = min(len(out), len(c))
        while k and out[len(out) - k:] != c[:k]:
            k -= 1
        offs.append(len(out) - k)
        out += c[k:]
    return bytes(out), offs


def _tfx_part(r, o, n, cnt):
    if cnt:
        n = r[o]
        if not n:
            return None
        x = tfx_decode(r, o + 1, n)
        return (x[0], x[1] + 1) if x else None
    return tfx_decode(r, o, n)


def tfx_scan(rom):
    r = bytes(rom)
    m = _TFX_SIG.search(r, 0, 0x4000)
    if not m:
        return []
    nb = len(r) // 0x4000
    dec = m.start() - 1                          # PUSH DE
    ents = set()
    for q in _re.finditer(_re.escape(b'\xcd' + bytes((dec & 255, dec >> 8))), r[:0x4000]):
        p = q.start()
        if p >= 7 and r[p - 4] == 0x78 and r[p - 3] == 0xEA:       # LD A,B / LD (лічильник),A / CALL
            ents.add(p - 4)
            if r[p - 7] == 0x11:
                ents.add(p - 7)
    for w in list(ents):
        for q in _re.finditer(rb'\xd5\xc5\x11..\xcd' + _re.escape(bytes((w & 255, w >> 8))), r[:0x4000], _re.S):
            ents.add(q.start())
    if not ents:
        return []
    parts = {}

    def add(o, n, ref, cnt=False):
        if not (0x4000 <= o < len(r)) or not n:
            return False
        x = _tfx_part(r, o, n, cnt)
        if not x or (o & 0x3FFF) + x[1] > 0x4000:
            return False
        p = parts.setdefault(o, {'n': 0, 'refs': set(), 'cnt': cnt})
        p['n'] = max(p['n'], r[o] if cnt else n)
        if ref is not None:
            p['refs'].add(ref)
        return True

    tg = b'|'.join(_re.escape(b'\xcd' + bytes((e & 255, e >> 8))) for e in sorted(ents))
    # код: LD HL,блок [LD DE] LD B,тайлів [LD DE] CALL розпаковувач
    for q in _re.finditer(rb'\x21(..)(?:\x11..)?\x06(.)(?:\x11..)?(?:' + tg + rb')', r, _re.S):
        p = q.start()
        a = r[p + 1] | r[p + 2] << 8
        if not 0x4000 <= a < 0x8000:
            continue
        bk = p // 0x4000
        if not bk:
            b = _re.search(rb'\x3e(.)\xea\x00[\x20-\x3f]', r[max(0, p - 12):p], _re.S)
            if not b:
                continue
            bk = b.group(1)[0]
        if 0 < bk < nb:
            add(bk * 0x4000 + a - 0x4000, q.group(2)[0], p + 1)
    # таблиця записів [адреса][тайлів] (банк — LD A,банк / LD (2100),A у тому ж коді)
    for q in _re.finditer(rb'\x21(..)\x85\x6f\x30\x01\x24\x2a\x56\x5f\x23\x46', r[:0x4000], _re.S):
        p = q.start()
        t = r[p + 1] | r[p + 2] << 8
        b = _re.search(rb'\x3e(.)\xea\x00[\x20-\x3f]', r[p:p + 40], _re.S)
        if t >= 0x4000 or not b:
            continue
        bk = b.group(1)[0]
        c = _re.search(rb'\xfe(.)\xd0', r[max(0, p - 10):p], _re.S)
        cnt = c.group(1)[0] if c else 16
        if not 0 < bk < nb:
            continue
        for i in range(cnt):
            e = t + 3 * i
            a = r[e] | r[e + 1] << 8
            if not (0x4000 <= a < 0x8000 and add(bk * 0x4000 + a - 0x4000, r[e + 2], e)):
                break
    # таблиця рівнів: LD HL,таблиця / LD A,(…) / RST 20 / LD A,(HL+) / LD B,A / LD DE / CALL
    for q in _re.finditer(rb'\x21(..)\xfa..\xe7\x2a\x47\x11..(?:' + tg + rb')', r[:0x4000], _re.S):
        p = q.start()
        t = r[p + 1] | r[p + 2] << 8
        if not 0x4000 <= t < 0x8000:
            continue
        for c in _re.finditer(rb'\xcd' + _re.escape(bytes((p & 255, p >> 8))), r):
            bk = c.start() // 0x4000
            if not 0 < bk < nb:
                continue
            base = bk * 0x4000 - 0x4000
            lo = 0x8000
            i = t
            while i + 2 <= lo and i < 0x8000:
                a = r[base + i] | r[base + i + 1] << 8
                if not (t < a < 0x8000 and add(base + a, 1, base + i, True)):
                    break
                lo = min(lo, a)
                i += 2
    res = []
    keys = sorted(parts)
    i = 0
    while i < len(keys):
        o = keys[i]
        grp = [o]
        end = o + _tfx_part(r, o, parts[o]['n'], parts[o]['cnt'])[1]
        while i + 1 < len(keys) and keys[i + 1] < end:
            i += 1
            k = keys[i]
            grp.append(k)
            end = max(end, k + _tfx_part(r, k, parts[k]['n'], parts[k]['cnt'])[1])
        i += 1
        if any(not parts[k]['refs'] for k in grp):
            continue
        meta = {'parts': tuple((parts[k]['n'], parts[k]['cnt']) for k in grp),
                'refs': tuple(tuple(sorted(parts[k]['refs'])) for k in grp), 'c0': end - o}
        res.append([o, sum(parts[k]['n'] for k in grp) * 16, end - o, 'tfxr', meta])
    return res


def _tfx_offs(rom, e):
    """Поточні адреси частин запису (за посиланнями)."""
    o = e[0]
    bk = o // 0x4000
    res = []
    for refs in e[4]['refs']:
        p = refs[0]
        res.append(bk * 0x4000 + (rom[p] | rom[p + 1] << 8) - 0x4000)
    return res


def tfx_unpack(rom, e):
    meta = e[4] if len(e) > 4 and isinstance(e[4], dict) else None
    if not meta:
        return None
    out = bytearray()
    end = e[0]
    for (n, cnt), o in zip(meta['parts'], _tfx_offs(rom, e)):
        if cnt and rom[o] != n:
            return None
        x = _tfx_part(rom, o, n, cnt)
        if not x:
            return None
        out += x[0]
        end = max(end, o + x[1])
    return bytes(out), end - e[0]


def _tfx_chunks(data, meta):
    parts = meta['parts']
    tot = sum(n for n, _c in parts) * 16
    if len(data) != tot:
        if len(parts) > 1:
            raise ValueError('Блок складається з %d частин (%s тайлів): розмір даних має лишитися %d байтів.'
                             % (len(parts), ' + '.join(str(n) for n, _c in parts), tot))
        raise ValueError('Розмір даних має лишитися %d байтів (%d тайлів: кількість записано в коді гри).'
                         % (tot, parts[0][0]))
    ch = []
    p = 0
    for n, cnt in parts:
        c = tfx_encode(data[p:p + n * 16])
        ch.append((bytes((n,)) + c) if cnt else c)
        p += n * 16
    return ch


_TFX_OFFS = {}


def tfx_pack(data, meta):
    blob, offs = _tfx_join(_tfx_chunks(bytes(data), meta))
    if len(_TFX_OFFS) > 64:
        _TFX_OFFS.clear()
    _TFX_OFFS[blob] = offs
    return blob


class TFXFmt(Fmt):
    """Адреси — у коді й таблицях гри: лише заміна на місці (адреси частин запису оновлюються)."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Кількість тайлів і банк задано в коді гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def update_tables(self, app, entry, blob, data_len):
        offs = _TFX_OFFS.get(bytes(blob))
        meta = entry[4]
        if offs is None or len(offs) != len(meta['refs']):
            return
        o = entry[0]
        for refs, d in zip(meta['refs'], offs):
            a = ((o + d) & 0x3FFF) | 0x4000
            for p in refs:
                app.rom[p] = a & 255
                app.rom[p + 1] = a >> 8

    def reprobe(self, app, e):
        x = tfx_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Chase H.Q. II (Mega Drive): тайли по одному прямо у VDP. Тайл — 4 групи [прапорці, старший біт
#  першим] + байти: біт 1 — байт з потоку, 0 — нуль; потім кожен рядок (4 байти) XOR із попереднім
#  уже розпакованим. Кінця в потоці немає: кількість тайлів задає код (LEA адреса,A6 / MOVE.W #n−1,D7 /
#  JSR розпаковувач). Деякі виклики просять більше тайлів, ніж є до наступного блоку, — беремо до нього.
# =====================================================================
_TCHQ_SIG = bytes.fromhex('48e778607803')
_TCHQ_SIG2 = bytes.fromhex('141e7607e30a6400000612de600412fc0000')


def tchq_decode(r, p, tiles):
    out = bytearray()
    st = p
    try:
        for _ in range(tiles):
            t = bytearray()
            for g in range(4):
                fl = r[p]
                p += 1
                for k in range(8):
                    if fl & (0x80 >> k):
                        t.append(r[p])
                        p += 1
                    else:
                        t.append(0)
            prev = 0
            for y in range(8):
                v = int.from_bytes(t[4 * y:4 * y + 4], 'big') ^ prev
                t[4 * y:4 * y + 4] = v.to_bytes(4, 'big')
                prev = v
            out += t
    except IndexError:
        return None
    return bytes(out), p - st


def tchq_encode(data):
    d = bytes(data)
    if not d or len(d) % 32:
        raise ValueError('Розмір даних має бути кратним 32 байтам (цілі тайли).')
    out = bytearray()
    for i in range(0, len(d), 32):
        prev = 0
        sd = bytearray()
        for y in range(8):
            v = int.from_bytes(d[i + 4 * y:i + 4 * y + 4], 'big')
            sd += (v ^ prev).to_bytes(4, 'big')
            prev = v
        for g in range(4):
            fl = 0
            lit = bytearray()
            for k in range(8):
                b = sd[g * 8 + k]
                if b:
                    fl |= 0x80 >> k
                    lit.append(b)
            out.append(fl)
            out += lit
    return bytes(out)


def tchq_scan(rom):
    r = bytes(rom)
    n = len(r)
    ents = []
    i = r.find(_TCHQ_SIG2, 0, min(n, 0x40000))
    while i >= 0:
        e = r.rfind(_TCHQ_SIG, max(0, i - 16), i)
        if e >= 0:
            ents.append(e)
        i = r.find(_TCHQ_SIG2, i + 1, min(n, 0x40000))
    calls = []
    for ent in ents:
        jsr = b'\x4e\xb9' + ent.to_bytes(4, 'big')
        calls += [m.start() for m in _re.finditer(_re.escape(jsr), r)]
    blocks = {}
    for c in sorted(calls):
        w = r[max(0, c - 40):c]
        cm = list(_re.finditer(rb'\x3e\x3c(..)', w, _re.S))
        lm = list(_re.finditer(rb'\x4d\xf9(....)', w, _re.S))
        if not cm or not lm or lm[-1].start() > cm[-1].start():
            continue
        p = int.from_bytes(lm[-1].group(1), 'big')
        cnt = int.from_bytes(cm[-1].group(1), 'big') + 1
        if not 0x200 <= p < n or cnt > 0x800:
            continue
        ref = c - len(w) + lm[-1].start() + 2
        b = blocks.setdefault(p, [0, []])
        b[0] = max(b[0], cnt)
        b[1].append(ref)
    st = sorted(blocks)
    res = []
    chain = set()
    for k, p in enumerate(st):
        nxt = st[k + 1] if k + 1 < len(st) else n
        cnt, refs = blocks[p]
        x = tchq_decode(r, p, cnt)
        if x and p + x[1] > nxt:
            # гра читає далі, у наступні блоки: усі вони мають лишитися на місці й тих самих розмірів
            end = p + x[1]
            chain.add(p)
            for q in st[k + 1:]:
                if q >= end:
                    break
                chain.add(q)
            lo = 0
            while lo < cnt:
                y = tchq_decode(r, p, lo + 1)
                if not y or p + y[1] > nxt:
                    break
                lo += 1
            x = tchq_decode(r, p, lo) if lo else None
            cnt = lo
        if not x:
            continue
        res.append([p, len(x[0]), x[1], 'tchq', {'refs': tuple(sorted(set(refs))), 'tiles': cnt}])
    for e in res:
        if e[0] in chain:
            e[4]['fixed'] = True
            # байт вирівнювання після блоку теж належить місцю
            if e[0] + e[2] < n and (e[0] + e[2]) & 1 and (e[0] + e[2] + 1) in blocks:
                e[4]['pad'] = 1
    return res


def tchq_pad(blob, size):
    """Доводить стиснений блок рівно до size байтів: нулі, закодовані нулем-бітом, стають байтами 00."""
    b = bytearray(blob)
    extra = size - len(b)
    if extra < 0:
        raise ValueError('Стиснений блок на %d байтів довший за місце (%d): цей блок має лишитися '
                         'на місці й того самого розміру, бо гра читає з нього далі, у наступні блоки.'
                         % (-extra, size))
    out = bytearray()
    p = 0
    while p < len(b):
        fl = b[p]
        p += 1
        lit = bytearray()
        nfl = fl
        for k in range(8):
            if fl & (0x80 >> k):
                lit.append(b[p])
                p += 1
            elif extra > 0:
                nfl |= 0x80 >> k
                lit.append(0)
                extra -= 1
        # літери в порядку бітів
        lit2 = bytearray()
        q = 0
        src = iter(lit)
        for k in range(8):
            if nfl & (0x80 >> k):
                lit2.append(next(src))
        out.append(nfl)
        out += lit2
    return bytes(out)


class TCHQFmt(Fmt):
    """Адреси блоків — у коді (LEA адреса,A6): блок можна переносити, кількість тайлів має лишитися.
    Блоки, з яких гра читає далі (у наступні), — лише на місці й того самого розміру."""
    WARN_BIGGER = True

    def pack_for(self, rom, e, data):
        b = tchq_encode(data)
        if e[4].get('fixed'):
            b = tchq_pad(b, e[2])
        return b

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if e[4].get('fixed') and (tgt != e[0] or len(blob) != e[2]):
            return ('Лише на місці', 'Гра читає з цього блоку далі, у наступні блоки, тож він має лишитися '
                    'на своєму місці й рівно того самого розміру.')
        return None

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if dlg.entry[4].get('fixed') and tgt != dlg.entry[0]:
            return ('Гра читає з цього блоку далі, у наступні: замінити можна лише на тому ж місці.', True)
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', False)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = tchq_decode(app.rom, e[0], e[4]['tiles'])
        return [e[0], len(x[0]), x[1], 'tchq', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = tchq_decode(app.rom, target, entry[4]['tiles'])
        return [[target, len(x[0]), x[1], 'tchq', entry[4]]] if x else []


# =====================================================================
#  Cadash (Mega Drive): LZSS — байт прапорців (молодший біт першим, 1 — байт як є), посилання — 2 байти
#  b0 b1: відстань ((b1 & $F0) << 4 | b0) + 1, довжина (b1 & 15) + 3. Кінця в потоці немає: довжину
#  стисненого потоку гра передає в D0 (LEA потік,A1 / LEA куди,A2 / MOVE.W #довжина,D0 / JSR розпаковувач)
#  або бере із записів списків завантаження [адреса 4][довжина 2][параметри 10]. Rozpack переписує і
#  адресу, і довжину, тож блок можна переносити і робити коротшим. Графіку кімнат розпаковує друга копія
#  декодера з таблиць за номером кімнати (LEA таблиця,A0 / MULU #крок,D1 / MOVEA.L x(A0,D1),A1 /
#  MOVE.W y(A0,D1),D0). Останнє посилання потоку може зачепити байт за кінцем — це сміття, його відкидаємо.
# =====================================================================
_TCD_SIG = bytes.fromhex('263c20202020243c000003fa24c3')


def tcd_decode(r, p, n):
    out = bytearray()
    q = p
    end = p + n
    if end > len(r):
        return None
    while q < end:
        f = r[q] | 0x100
        q += 1
        while f > 1 and q < end:
            if f & 1:
                out.append(r[q])
                q += 1
            else:
                if q + 2 > end:
                    # останнє «посилання» зачіпає байт за кінцем блоку — гра копіює
                    # туди сміття; корисні дані вже закінчились
                    if q + 1 == end:
                        return bytes(out)
                    return None
                b0, b1 = r[q], r[q + 1]
                q += 2
                d = ((b1 & 0xF0) << 4 | b0) + 1
                if d > len(out):
                    return None
                s = len(out) - d
                for i in range((b1 & 15) + 3):
                    out.append(out[s + i])
            f >>= 1
    return bytes(out) if q == end else None


def tcd_encode(data):
    d = bytes(data)
    n = len(d)
    ML = [0] * n
    MD = [0] * n
    head = {}
    for i in range(n - 2):
        k = d[i:i + 3]
        lst = head.get(k)
        if lst is None:
            head[k] = [i]
            continue
        lim = min(18, n - i)
        best = bd = 0
        for x in range(len(lst) - 1, max(-1, len(lst) - 2049), -1):
            j = lst[x]
            if i - j > 4096:
                break
            ln = 3
            while ln < lim and d[j + ln] == d[i + ln]:
                ln += 1
            if ln > best:
                best, bd = ln, i - j
                if ln == lim:
                    break
        ML[i], MD[i] = best, bd
        lst.append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, b = 9 + cost[i + 1], 1
        for ln in range(3, ML[i] + 1):
            v = 17 + cost[i + ln]
            if v < c:
                c, b = v, ln
        cost[i], ch[i] = c, b
    out = bytearray()
    fpos, nb, i = -1, 8, 0
    while i < n:
        if nb == 8:
            fpos = len(out)
            out.append(0)
            nb = 0
        ln = ch[i]
        if ln == 1:
            out[fpos] |= 1 << nb
            out.append(d[i])
        else:
            v = MD[i] - 1
            out += bytes((v & 0xFF, (v >> 4) & 0xF0 | (ln - 3)))
        nb += 1
        i += ln
    return bytes(out)


def tcd_scan(rom):
    r = bytes(rom)
    k = r.find(_TCD_SIG)
    if k < 0:
        return []
    ent = (k - 8).to_bytes(4, 'big')
    blocks = {}

    def add(o, n, pp, pl):
        if o + n > len(r) or not n:
            return
        if o not in blocks:
            if tcd_decode(r, o, n) is None:
                return
            blocks[o] = [n, []]
        if blocks[o][0] == n:
            blocks[o][1].append((pp, pl))
    for m in _re.finditer(rb'\x43\xf9(....)\x45\xf9....\x30\x3c(..)\x4e\xb9' + _re.escape(ent), r, _re.S):
        add(int.from_bytes(m.group(1), 'big'), int.from_bytes(m.group(2), 'big'), m.start() + 2, m.start() + 14)
    for m in _re.finditer(rb'\x41\xf9(....)\x20\x70\x00\x00\x3e\x18\x53\x47\x22\x58\x30\x18', r, _re.S):
        t = int.from_bytes(m.group(1), 'big')
        while t + 4 <= len(r):
            lp = int.from_bytes(r[t:t + 4], 'big')
            if not (0x200 <= lp < len(r) - 2):
                break
            cnt = int.from_bytes(r[lp:lp + 2], 'big')
            if not 0 < cnt < 64:
                break
            for j in range(cnt):
                q = lp + 2 + 16 * j
                add(int.from_bytes(r[q:q + 4], 'big'), int.from_bytes(r[q + 4:q + 6], 'big'), q, q + 4)
            t += 4
    # індексовані таблиці кімнат: lea T,a0 / mulu #крок,d1 / movea.l x(a0,d1),a1 / move.w y(a0,d1),d0
    # (розпаковує друга копія декодера, 0x10a16)
    for m in _re.finditer(rb'\x41\xf9(....)\xc2\xfc(..)', r, _re.S):
        t = int.from_bytes(m.group(1), 'big')
        st = int.from_bytes(m.group(2), 'big')
        if not (4 <= st <= 0x40) or t >= len(r):
            continue
        w = r[m.end():m.end() + 0x40]
        pairs = []
        for mm in _re.finditer(rb'\x22\x70\x10(.)\x30\x30\x10(.)', w, _re.S):
            pa, la = mm.group(1)[0], mm.group(2)[0]
            if pa + 4 <= st and la + 2 <= st:
                pairs.append((pa, la))
        if not pairs:
            continue
        for kk in range(256):
            base = t + kk * st
            if base + st > len(r):
                break
            ok = True
            for pa, la in pairs:
                o = int.from_bytes(r[base + pa:base + pa + 4], 'big')
                n = int.from_bytes(r[base + la:base + la + 2], 'big')
                if not (0x200 <= o < len(r)) or not n or (o not in blocks and tcd_decode(r, o, n) is None):
                    ok = False
                    break
            if not ok:
                break
            for pa, la in pairs:
                add(int.from_bytes(r[base + pa:base + pa + 4], 'big'),
                    int.from_bytes(r[base + la:base + la + 2], 'big'), base + pa, base + la)
    out = []
    for o in sorted(blocks):
        n, refs = blocks[o]
        out.append([o, len(tcd_decode(r, o, n)), n, 'tcad', {'refs': tuple(refs), 'n': n}])
    return out


# Перевірка цілісності Cadash рахує суму слів від $20A, а не від $200 (як Rozpack при збереженні) —
# з новою контрольною сумою гра показала б чорний екран. Після запису виправляємо в коді гри
# початок підрахунку на $200 (слова $200–$209 — лише «вічні цикли» обробників помилок).
_TCD_SUM = bytes.fromhex('41f801a4201052804' + '1f90000020a9088e280')


def tcd_fix_sum(rom):
    k = bytes(rom[:0x2000]).find(_TCD_SUM)
    if k < 0:
        return False
    rom[k + 13] = 0x00
    return True


class TCDFmt(Fmt):
    """Cadash: адреса й довжина потоку — у коді та списках; блок можна переносити."""
    WARN_BIGGER = True
    MD_LIMIT = True

    def pointers(self, app, e):
        return [x[0] for x in e[4]['refs']]

    def pack_for(self, rom, e, data):
        return tcd_encode(data)

    def extra_warnings(self, dlg, d):
        if len(d) != dlg.entry[1]:
            return [('Розмір розпакованих даних (%d) не такий, як в оригіналу (%d): гра чекає стільки ж.'
                     % (len(d), dlg.entry[1]), True)]
        return []

    def go_check(self, dlg, tgt, blob):
        if len(blob) > 0xFFFF:
            return ('Задовгий потік', 'Довжина стисненого потоку має вміститися в 16 біт.')
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for pp, _pl in entry[4]['refs']:
            if pp in ptrs:
                app.rom[pp:pp + 4] = target.to_bytes(4, 'big')
                k += 1
        return k

    def update_tables(self, app, entry, blob, data_len):
        for _pp, pl in entry[4]['refs']:
            app.rom[pl:pl + 2] = len(blob).to_bytes(2, 'big')
        tcd_fix_sum(app.rom)

    @staticmethod
    def _cur_n(rom, e):
        pl = e[4]['refs'][0][1]
        return rom[pl] << 8 | rom[pl + 1]

    def _probe(self, rom, e, off):
        n = self._cur_n(rom, e)
        x = tcd_decode(rom, off, n)
        return [off, len(x), n, 'tcad', dict(e[4], n=n)] if x is not None else None

    def reprobe(self, app, e):
        return self._probe(app.rom, e, e[0])

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._probe(app.rom, entry, target)
        return [x] if x else []



# =====================================================================
#  Підключення до Rozpack
# =====================================================================


def detect(rom, platform):
    if platform == 'gb':
        return _TFX_SIG.search(bytes(rom), 0, 0x4000) is not None
    if platform == 'snes':
        return _TSN_SIG.search(bytes(rom)) is not None
    return platform == 'md' and (rom.find(_TAITO_SIG, 0, min(len(rom), 0x40000)) >= 0 or
                                 bytes(rom).find(_TCHQ_SIG2, 0, min(len(rom), 0x40000)) >= 0 or
                                 bytes(rom).find(_TCD_SIG, 0, min(len(rom), 0x40000)) >= 0)


def scan_tables(rom, platform):
    if platform == 'gb':
        return tfx_scan(rom)
    if platform == 'snes':
        return tsn_scan(rom)
    return taito_scan(rom) + tchq_scan(rom) + tcd_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'tcad':
        x = tcd_decode(bytes(rom), e[0], e[2])
        return (x, e[2]) if x is not None else None
    if e[3] == 'tchq':
        return tchq_decode(rom, e[0], e[4]['tiles'])
    if e[3] == 'tfxr':
        return tfx_unpack(rom, e)
    if e[3] == 'tsnz':
        return tsn_decompress(rom, e[0])
    return taito_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'tcad':
        return tcd_encode(data)
    if kind == 'tchq':
        if meta and len(data) != meta['tiles'] * 32:
            raise ValueError('Розмір даних має лишитися %d байтів (%d тайлів): кількість задає код гри.'
                             % (meta['tiles'] * 32, meta['tiles']))
        return tchq_encode(data)
    if kind == 'tfxr':
        return tfx_pack(data, meta or {})
    if kind == 'tsnz':
        return tsn_compress(data)
    return taito_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('tfxr', 'tchq', 'tcad'):
        return None
    if kind == 'tsnz':
        x = tsn_decompress(rom, off)
        return (len(x[0]), x[1]) if x else None
    r = taito_decompress(rom, off, max(max_size, TAITO_MAX_OUT), data=False)
    return r if r else None


BEHAVIORS = {'taitolz': MDGameBigFmt, 'tsnz': TaitoSnesFmt, 'tfxr': TFXFmt, 'tchq': TCHQFmt, 'tcad': TCDFmt}
