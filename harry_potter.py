# -*- coding: utf-8 -*-
"""Плагін Rozpack. Harry Potter (GBC): Chamber of Secrets; LZSS Philosopher's Stone і Heroes of Might and Magic I–II.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Harry Potter / Heroes of Might and Magic (GBC)'
PLATFORMS = ('gb',)
ORDER = 72
FORMATS = {'hplz': 'RLE/LZ з методами (GBC)', 'h2lz': 'LZSS з лічильником (GBC)'}


# =====================================================================
#  Game Boy Color: Harry Potter (Chamber of Secrets). Байт заголовка: біти 0–1 — метод, біт 3 — далі ще одна
#  частина (з власним заголовком), біт 4 — банк VRAM. Методи: 0 — [довжина][байти]; 1 — RLE
#  (кількість площин, далі n<80 — n разів байт, n≥80 — n&7F байтів як є, 0 — кінець);
#  2 — 00xxxxxx байти як є, 01xxxxxx повтор байта, 1ooooooo ooolllll — копія (зсув до 1023, довжина до 31), 0 — кінець;
#  3 — прапорці MSB-first, 1 — копія [зсув lo][довжина-3 << 4 | зсув hi] (00 00 — кінець).
#  Адреси — у таблицях [банк][lo hi] (ресурси, банк 9) і в таблицях кадрів спрайтів на початку банків
#  ([банк][lo hi] → запис [n][n байтів][блок][другий блок]). Вставка — лише на місце оригіналу.
# =====================================================================
_HPLZ_SIG = bytes.fromhex('2ab7c887381f87380b1f1f472a121305')

def _hplz_part(rom, q, m, lim):
    o = bytearray()
    if m == 0:
        k = rom[q] | rom[q + 1] << 8
        q += 2
        if k > lim or q + k > len(rom):
            raise ValueError
        return bytes(rom[q:q + k]), q + k
    if m == 1:
        c = rom[q]
        q += 1
        if c == 1:
            while True:
                k = rom[q]
                q += 1
                if k == 0:
                    return bytes(o), q
                if k & 0x80:
                    k &= 0x7F
                    if q + k > len(rom):
                        raise ValueError
                    o += rom[q:q + k]
                    q += k
                else:
                    o += bytes((rom[q],)) * k
                    q += 1
                if len(o) > lim:
                    raise ValueError
        if c == 0 or c > 4:
            raise ValueError
        o = bytearray(2 * lim + 0x400)
        d = st = 0
        while True:
            k = rom[q]
            q += 1
            if k == 0:
                c -= 1
                if c == 0:
                    return bytes(o[:d - 1]), q
                st += 1
                d = st
                continue
            if k & 0x80:
                for _ in range(k & 0x7F):
                    o[d] = rom[q]
                    q += 1
                    d += 2
            else:
                v = rom[q]
                q += 1
                for _ in range(k):
                    o[d] = v
                    d += 2
            if d > 2 * lim:
                raise ValueError
    if m == 2:
        while True:
            a = rom[q]
            q += 1
            if a == 0:
                return bytes(o), q
            if a & 0x80:
                b = rom[q]
                q += 1
                off = (a & 0x7F) << 3 | b >> 5
                L = (b & 0x1F) or 256
                if not 0 < off <= len(o):
                    raise ValueError
                for _ in range(L):
                    o.append(o[-off])
            elif a & 0x40:
                o += bytes((rom[q],)) * ((a & 0x3F) or 256)
                q += 1
            else:
                k = a & 0x3F
                if q + k > len(rom):
                    raise ValueError
                o += rom[q:q + k]
                q += k
            if len(o) > lim:
                raise ValueError
    while True:
        f = rom[q]
        q += 1
        for _ in range(8):
            if f & 0x80:
                lo, hi = rom[q], rom[q + 1]
                q += 2
                if lo == 0 and hi == 0:
                    return bytes(o), q
                off = (hi & 15) << 8 | lo
                if not 0 < off <= len(o):
                    raise ValueError
                for _ in range((hi >> 4) + 3):
                    o.append(o[-off])
            else:
                o.append(rom[q])
                q += 1
            f = (f << 1) & 0xFF
            if len(o) > lim:
                raise ValueError

def hplz_stream(rom, p, lim=0x2000):
    """([(заголовок, дані), …], кінець) для одного виклику розпаковувача або None."""
    try:
        if rom[p] & 0xE4:
            return None
        parts = []
        q = p
        for _ in range(2 if rom[p] & 8 else 1):
            h = rom[q]
            if h & 0xE4:
                return None
            o, q = _hplz_part(rom, q + 1, h & 3, lim)
            parts.append((h, o))
        if sum(len(x[1]) for x in parts) < 16 or (q - 1) // 0x4000 != p // 0x4000:
            return None
        return parts, q
    except (IndexError, ValueError):
        return None

def hplz_scan(rom):
    """Записи [адреса, розмір, стиснено, 'hplz', {'parts': ((заголовок, розмір), …)}]."""
    rom = bytes(rom)
    if rom.find(_HPLZ_SIG) < 0:
        return []
    n = len(rom)
    nb = n // 0x4000
    memo = {}

    def hit(t):
        if t not in memo:
            memo[t] = hplz_stream(rom, t) if 0 < t < n else None
        return memo[t]

    def tgt(i):
        b = rom[i]
        a = rom[i + 1] | rom[i + 2] << 8
        if not 0 < b < nb or not 0x4000 <= a < 0x8000:
            return None
        return b * 0x4000 + a - 0x4000

    def tiles(t):
        r = hit(t)
        return r and all(len(x[1]) % 16 == 0 for x in r[0])

    prio = {}
    # таблиці ресурсів: банк, який перемикає код читання таблиці (LD A,банк / LD (2000),A / LD A,(HL+) …)
    m = _re.search(rb'\x3e(.)\xea\x00\x20\x2a\x4e\x23\x66\x69\xea\x00\x20', rom, _re.S)
    if m:
        tb = m.group(1)[0]
        lo, hi = tb * 0x4000, (tb + 1) * 0x4000
        for st in range(3):
            run = []
            for i in range(lo + st, hi - 2, 3):
                t = tgt(i)
                if t is not None and hit(t):
                    run.append(t)
                    continue
                if len(run) >= 3:
                    for x in run:
                        prio.setdefault(x, 1)
                run = []
            if len(run) >= 3:
                for x in run:
                    prio.setdefault(x, 1)
    # таблиці кадрів спрайтів на початку банку: [банк][lo hi] → [n][n байтів][блок][другий блок]
    recs = set()
    for b in range(1, nb):
        i = b * 0x4000 + 1
        got = []
        while i + 3 <= (b + 1) * 0x4000:
            t = tgt(i)
            if t is None:
                break
            u = t + 1 + rom[t]
            if u // 0x4000 != t // 0x4000 or not tiles(u):
                break
            got.append((t, u))
            i += 3
        if len(got) >= 16:
            for t, u in got:
                recs.add(t)
                prio[u] = 0
    out = {}
    for u, pr in prio.items():
        r = hit(u)
        streams = [r]
        if pr == 0:
            e2 = r[1]
            if tiles(e2) and e2 not in recs and not any(e2 < x < memo[e2][1] for x in recs if abs(x - e2) < 0x2000):
                streams.append(memo[e2])
        out[u] = (pr, streams)
    # перекриття: спершу блоки спрайтів, далі таблиці ресурсів
    res = []
    taken = []
    for u in sorted(out, key=lambda x: (out[x][0], x)):
        streams = out[u][1]
        while True:
            end = streams[-1][1]
            k = bisect.bisect_left(taken, (u,))
            if any(0 <= j < len(taken) and taken[j][0] < end and u < taken[j][1] for j in (k - 1, k)):
                if len(streams) > 1:
                    streams = streams[:1]
                    continue
                end = None
            break
        if end is None:
            continue
        bisect.insort(taken, (u, end))
        parts = tuple((h, len(d)) for s in streams for h, d in s[0])
        cuts = tuple(len(s[0]) for s in streams)
        res.append([u, sum(z for _h, z in parts), end - u, 'hplz', {'parts': parts, 'calls': cuts}])
    res.sort(key=lambda e: e[0])
    return res

def hplz_decompress(rom, e):
    meta = e[4] if len(e) > 4 and isinstance(e[4], dict) else {'calls': (1,)}
    q = e[0]
    out = bytearray()
    for _ in meta.get('calls', (1,)):
        r = hplz_stream(rom, q)
        if not r:
            return None
        out += b''.join(d for _h, d in r[0])
        q = r[1]
    return bytes(out), q - e[0]

def _hplz_m1(d, planes=1):
    if planes == 2:
        a = _hplz_m1(d[0::2])
        b = _hplz_m1(d[1::2])
        return bytes((2,)) + a[1:] + b[1:]
    out = bytearray((1,))
    i, n = 0, len(d)
    lit = bytearray()
    while i < n:
        k = 1
        while i + k < n and k < 127 and d[i + k] == d[i]:
            k += 1
        if k >= 3 or (k == 2 and not lit):
            while lit:
                out.append(0x80 | min(127, len(lit)))
                out += lit[:127]
                lit = lit[127:]
            out += bytes((k, d[i]))
            i += k
        else:
            lit.append(d[i])
            i += 1
    while lit:
        out.append(0x80 | min(127, len(lit)))
        out += lit[:127]
        lit = lit[127:]
    out.append(0)
    return bytes(out)

def _hplz_lz(d, m):
    """Оптимальний розбір для методів 2 і 3."""
    n = len(d)
    maxoff, maxlen, minlen = (1023, 31, 2) if m == 2 else (4095, 18, 3)
    pos = {}
    M = [None] * n
    for i in range(n):
        cand = []
        if i + 1 < n:
            k = d[i:i + 2]
            best = minlen - 1
            for j in reversed(pos.get(k, [])[-256:]):
                if i - j > maxoff:
                    break
                L = 0
                while i + L < n and L < maxlen and d[j + L] == d[i + L]:
                    L += 1
                if L > best:
                    best = L
                    cand.append((L, i - j))
                    if L == maxlen:
                        break
            pos.setdefault(k, []).append(i)
        M[i] = cand
    INF = 1 << 60
    if m == 3:
        cost = [INF] * (n + 1)
        back = [None] * (n + 1)
        cost[0] = 0
        for i in range(n):
            c = cost[i]
            if c + 9 < cost[i + 1]:
                cost[i + 1] = c + 9
                back[i + 1] = (1, 0)
            for L, off in M[i]:
                for LL in range(minlen, L + 1):
                    if c + 17 < cost[i + LL]:
                        cost[i + LL] = c + 17
                        back[i + LL] = (LL, off)
        toks = []
        i = n
        while i:
            L, off = back[i]
            toks.append((i - L, L, off))
            i -= L
        toks.reverse()
        out = bytearray()
        items = [('l', d[i]) if off == 0 else ('m', off, L) for i, L, off in toks] + [('e',)]
        for g in range(0, len(items), 8):
            grp = items[g:g + 8]
            f = 0
            body = bytearray()
            for k, it in enumerate(grp):
                if it[0] == 'l':
                    body.append(it[1])
                else:
                    f |= 0x80 >> k
                    if it[0] == 'm':
                        body += bytes((it[1] & 255, (it[2] - 3) << 4 | it[1] >> 8))
                    else:
                        body += b'\0\0'
            out.append(f)
            out += body
        return bytes(out)
    # метод 2: стани — ціни в байтах; літерали пачками до 63
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    for i in range(n):
        c = cost[i]
        if c >= INF:
            continue
        for k in range(1, min(63, n - i) + 1):
            if c + 1 + k < cost[i + k]:
                cost[i + k] = c + 1 + k
                back[i + k] = ('l', k)
        k = 1
        while i + k < n and k < 63 and d[i + k] == d[i]:
            k += 1
        for kk in range(2, k + 1):
            if c + 2 < cost[i + kk]:
                cost[i + kk] = c + 2
                back[i + kk] = ('r', kk)
        for L, off in M[i]:
            for LL in range(2, L + 1):
                if c + 2 < cost[i + LL]:
                    cost[i + LL] = c + 2
                    back[i + LL] = ('m', LL, off)
    toks = []
    i = n
    while i:
        t = back[i]
        L = t[1]
        toks.append((i - L,) + t)
        i -= L
    toks.reverse()
    out = bytearray()
    for t in toks:
        i, kind, L = t[:3]
        if kind == 'l':
            out.append(L)
            out += d[i:i + L]
        elif kind == 'r':
            out += bytes((0x40 | L, d[i]))
        else:
            off = t[3]
            out += bytes((0x80 | off >> 3, (off & 7) << 5 | L))
    out.append(0)
    return bytes(out)

def _hplz_best(d):
    c = [(0, len(d).to_bytes(2, 'little') + bytes(d)), (1, _hplz_m1(d))]
    if len(d) >= 2 and len(d) % 2 == 0:
        c.append((1, _hplz_m1(d, 2)))
    if d:
        c += [(2, _hplz_lz(d, 2)), (3, _hplz_lz(d, 3))]
    return min(c, key=lambda x: len(x[1]))

def hplz_compress(data, meta):
    """Стискає за розкладом частин з оригіналу (кожна частина — найкращим із чотирьох методів)."""
    parts = list(meta['parts'])
    calls = list(meta.get('calls', (len(parts),)))
    data = bytes(data)
    total = sum(z for _h, z in parts)
    if len(data) != total:
        # інший розмір — міняємо лише останню частину
        last = len(data) - (total - parts[-1][1])
        if last < 1:
            raise ValueError('Даних замало: блок складається з %d частин (%s байт).' %
                             (len(parts), ' + '.join(str(z) for _h, z in parts)))
        parts[-1] = (parts[-1][0], last)
    if any(z > 0xFFFF for _h, z in parts):
        raise ValueError('Частина більша за 65535 байт.')
    out = bytearray()
    p = 0
    k = 0
    for nc in calls:
        for j in range(nc):
            h, z = parts[k]
            m, body = _hplz_best(data[p:p + z])
            out.append((h & 0x18) | m)
            out += body
            p += z
            k += 1
    return bytes(out)

# =====================================================================
#  Game Boy Color: LZSS (Heroes of Might and Magic I–II). Запис: [розмір LE][кількість елементів LE][потік];
#  прапорці MSB-first на кожні 8 елементів, 1 — копія [зсув lo][(довжина-3) << 3 | зсув hi]
#  (зсув до 2047 назад у кільці 2 КБ, довжина 3–34), 0 — байт як є.
#  На кожен запис вказує таблиця [банк][lo hi] (на поле розміру): блок можна перенести в будь-який банк
#  (вказівники таблиці переписуються, старий запис затирається FF).
# =====================================================================
_H2LZ_SIG = bytes.fromhex('4e234623e578e6f8f5a847f1cb3fcb3fcb3fc603')

def h2lz_stream(rom, p, size=None, strict=True):
    """(дані, кінець) для потоку з полем кількості за адресою p або None."""
    try:
        cnt = rom[p] | rom[p + 1] << 8
        if not cnt:
            return None
        lim = size if size is not None else 0x8000
        q = p + 2
        o = bytearray()
        mask = 0x80
        fl = 0
        for _ in range(cnt):
            if mask == 0x80:
                fl = rom[q]
                q += 1
            if fl & mask:
                c, b = rom[q], rom[q + 1]
                q += 2
                off = (b & 7) << 8 | c
                if strict and not 0 < off <= len(o):
                    return None
                for _ in range((b >> 3) + 3):
                    o.append(o[-off] if 0 < off <= len(o) else 0)
            else:
                o.append(rom[q])
                q += 1
            mask >>= 1
            if not mask:
                mask = 0x80
            if len(o) > lim:
                return None
        return bytes(o), q
    except IndexError:
        return None

def h2lz_scan(rom):
    """Записи [адреса потоку, розмір, стиснено, 'h2lz', мітка]. Два види записів:
    [розмір][потік] — поле розміру збігається з розпакованим (мітка None);
    [ширина 2 байти][висота 2 байти][потік] за вказівником [банк][lo hi] — карти Harry Potter,
    розпаковується ширина × висота × 2 байтів (мітка 'dims')."""
    rom = bytes(rom)
    if rom.find(_H2LZ_SIG) < 0:
        return []
    n = len(rom)
    found = {}
    for p in range(2, n - 2):
        s = rom[p - 2] | rom[p - 1] << 8
        if s < 16 or s > 0x4000:
            continue
        c = rom[p] | rom[p + 1] << 8
        if not 0 < c <= s:
            continue
        r = h2lz_stream(rom, p, s)
        if r and len(r[0]) == s and (r[1] - 1) // 0x4000 == p // 0x4000:
            if c == s:
                # Лише літерали (без жодної копії) — так виглядають і нулі всередині карт (Heroes:
                # 0xabdf9 тощо). Такий запис беремо, лише якщо на поле розміру є вказівник [банк][lo hi].
                a = (p - 2) % 0x4000 + 0x4000
                if rom.find(bytes(((p - 2) // 0x4000, a & 0xFF, a >> 8))) < 0:
                    continue
            found[p] = (s, r[1] - p, None)
    nb = n // 0x4000
    for i in range(n - 2):
        b = rom[i]
        if not 0 < b < nb or not 0x40 <= rom[i + 2] < 0x80:
            continue
        q = b * 0x4000 + (rom[i + 1] | rom[i + 2] << 8) - 0x4000
        if q + 8 > n or q + 4 in found:
            continue
        w, h = rom[q], rom[q + 2]
        if rom[q + 1] or rom[q + 3] or not w or not h:
            continue
        r = h2lz_stream(rom, q + 4, w * h * 2)
        if r and len(r[0]) == w * h * 2 and (r[1] - 1) // 0x4000 == q // 0x4000:
            found[q + 4] = (w * h * 2, r[1] - q - 4, 'dims')
    res = []
    last = 0
    for p in sorted(found):
        s, cl, tag = found[p]
        if p - (4 if tag else 2) < last:
            continue
        res.append([p, s, cl, 'h2lz', tag])
        last = p + cl
    return res

def h2lz_decompress(rom, off):
    r = h2lz_stream(rom, off, None, False)
    return (r[0], r[1] - off) if r else None

def h2lz_compress(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0x4000:
        raise ValueError('Розмір даних має бути від 1 до 16384 байт.')
    pos = {}
    M = [None] * n
    for i in range(n):
        cand = []
        if i + 2 < n:
            k = d[i:i + 3]
            best = 2
            for j in reversed(pos.get(k, [])[-256:]):
                if i - j > 2047:
                    break
                L = 3
                while i + L < n and L < 34 and d[j + L] == d[i + L]:
                    L += 1
                if L > best:
                    best = L
                    cand.append((L, i - j))
                    if L == 34:
                        break
            pos.setdefault(k, []).append(i)
        M[i] = cand
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    for i in range(n):
        c = cost[i]
        if c + 9 < cost[i + 1]:
            cost[i + 1] = c + 9
            back[i + 1] = (1, 0)
        for L, off in M[i]:
            for LL in range(3, L + 1):
                if c + 17 < cost[i + LL]:
                    cost[i + LL] = c + 17
                    back[i + LL] = (LL, off)
    toks = []
    i = n
    while i:
        L, off = back[i]
        toks.append((i - L, L, off))
        i -= L
    toks.reverse()
    if len(toks) > 0xFFFF:
        raise ValueError('Забагато елементів потоку.')
    out = bytearray(len(toks).to_bytes(2, 'little'))
    for g in range(0, len(toks), 8):
        grp = toks[g:g + 8]
        f = 0
        body = bytearray()
        for k, (i, L, off) in enumerate(grp):
            if off:
                f |= 0x80 >> k
                body += bytes((off & 255, (L - 3) << 3 | off >> 8))
            else:
                body.append(d[i])
        out.append(f)
        out += body
    return bytes(out)

class HPFmt(Fmt):
    """Harry Potter GBC (Chamber of Secrets)."""
    WARN_BIGGER = True

    def meta_lines(self, app, e):
        lines = app.default_meta_lines(e)
        if len(e) > 4 and isinstance(e[4], dict) and len(e[4]['parts']) > 1:
            lines.append('частини: ' + ' + '.join(fmt(z) for _h, z in e[4]['parts']))
        return lines

class H2Fmt(Fmt):
    """LZSS (Heroes II / Harry Potter 1): розмір записано перед потоком (у картах — ширина й висота)."""
    WARN_BIGGER = True

    def update_tables(self, app, entry, blob, data_len):
        off = entry[0]
        if off >= 2 and not (len(entry) > 4 and entry[4] == 'dims'):
            struct.pack_into('<H', app.rom, off - 2, data_len or entry[1])

    # --- перенесення: на поле розміру вказує таблиця [банк][lo hi] (Heroes: банк $0F). Вказівник
    #     зараховуємо, лише якщо сусідній запис таблиці (±3 байти) теж указує на блок цього формату. ---
    def _refs(self, app, e):
        if len(e) > 4 and e[4] == 'dims' or e[0] < 0x4002:
            return []
        rom = app.rom
        nb = len(rom) // 0x4000
        heads = {x[0] - 2 for x in app.entries if x[3] == 'h2lz' and not (len(x) > 4 and x[4] == 'dims')}

        def tgt(i):
            if i < 0 or i + 3 > len(rom):
                return -1
            b, h = rom[i], rom[i + 2]
            return b * 0x4000 + (rom[i + 1] | h << 8) - 0x4000 if 0 < b < nb and 0x40 <= h < 0x80 else -1

        t = e[0] - 2
        a = t % 0x4000 + 0x4000
        s = bytes((t // 0x4000, a & 0xFF, a >> 8))
        res = []
        i = rom.find(s)
        while i >= 0:
            if tgt(i - 3) in heads or tgt(i + 3) in heads:
                res.append(i)
            i = rom.find(s, i + 1)
        return res

    def pointers(self, app, e):
        return self._refs(app, e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.app, dlg.entry)

    def in_place_err(self, dlg):
        return 'на нього не вказує таблиця гри, яку плагін знає.'

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x400000, '4 МБ (номер банку в таблиці гри — один байт)'

    def _bank_free(self, app, bk, size):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        while z > lo + 1 and app.rom[z - 1] == 0xFF:
            z -= 1
        for e in app.entries:
            if lo <= e[0] < hi:
                z = max(z, e[0] + e[2])
        t = z + 3                       # байт проміжку, потім поле розміру
        return t if t + size <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._refs(app, e):
            return None
        need = len(dlg.blob())
        t = self._bank_free(app, e[0] // 0x4000, need)
        if t is None:
            for b in range(1, min(len(app.rom) // 0x4000, 0x100)):
                t = self._bank_free(app, b, need)
                if t is not None:
                    break
        return t

    def end_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._refs(app, e):
            return e[0]
        t = self.free_target(dlg)
        return t if t is not None else len(app.rom) + 3     # новий банк: номер банку, поле розміру, потік

    def _problem(self, dlg, tgt):
        e = dlg.entry
        if tgt == e[0]:
            return None
        n = len(dlg.blob())
        bk = tgt // 0x4000
        if bk == 0 or tgt % 0x4000 < 3:
            return ('Перед потоком має поміститися поле розміру (2 байти), а перший байт кожного банку — '
                    'його номер: адреса не раніше %s.' % hx(max(bk, 1) * 0x4000 + 3))
        if (tgt + n - 1) // 0x4000 != bk:
            return 'Блок має лежати в одному банку: не далі %s.' % hx(bk * 0x4000 + 0x3FFF)
        if bk >= 0x100:
            return 'Номер банку в таблиці гри — один байт: блок має лежати в перших 4 МБ.'
        if tgt - 2 < e[0] + e[2] and e[0] - 2 < tgt + n:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.avail():
            return ('Не поміщається', 'Стиснені дані довші за оригінальний блок і перезаписали б сусідні дані. '
                    + ('Вставте блок у вільне місце або в кінець ROM.' if self._refs(dlg.app, dlg.entry)
                       else 'Перенести його не можна: ' + self.in_place_err(dlg)))
        return None

    def post_write(self, app, entry, target, state):
        rom = app.rom
        n = len(rom)
        code = rom[0x148]
        if code < 9 and n > (0x8000 << code):
            old = 0x8000 << code
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            rom.extend(b'\xFF' * (size - n))
            n = size
            rom[0x148] = c
            x = 0
            for b in rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            rom[0x14D] = x
            for b in range(old // 0x4000, n // 0x4000):
                rom[b * 0x4000] = b & 0xFF               # перший байт банку — його номер (як у грі)
        if target != entry[0]:
            r = h2lz_stream(rom, target, None, False)
            if r:
                struct.pack_into('<H', rom, target - 2, len(r[0]))

    def repoint(self, app, entry, target, ptrs):
        rom = app.rom
        t = target - 2
        a = t % 0x4000 + 0x4000
        refs = self._refs(app, entry)
        n = 0
        for p in ptrs:
            rom[p:p + 3] = bytes((t // 0x4000, a & 0xFF, a >> 8))
            n += 1
        if set(refs) <= set(ptrs):
            # старий запис більше нікому не потрібен — затираємо, щоб він не знаходився знову
            o = entry[0]
            rom[o - 2:o + entry[2]] = b'\xFF' * (entry[2] + 2)
            self._wiped = True
        return n

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        w = getattr(self, '_wiped', False)
        self._wiped = False
        return ', старий запис затерто байтами FF' if w else ''


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_tables(rom, platform):
    return hplz_scan(rom) + h2lz_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    return hplz_decompress(rom, e) if e[3] == 'hplz' else h2lz_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'hplz':
        if not isinstance(meta, dict):
            raise ValueError('Немає розкладу частин блоку — відкрийте ROM заново.')
        return hplz_compress(data, meta)
    return h2lz_compress(data)


BEHAVIORS = {'hplz': HPFmt, 'h2lz': H2Fmt}
