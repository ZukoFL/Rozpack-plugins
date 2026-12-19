"""Плагін Rozpack. Treasure: Advance Guardian Heroes (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import deque as _deque

API = 1
NAME = 'Advance Guardian Heroes (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'aghz': 'Advance Guardian Heroes: LZ Treasure шматками до 2 КБ (спрайти, фони)'}

# =====================================================================
#  Тайли спрайтів персонажів і фонів стиснені власним LZ (розпаковувач гри 0x080D6C30).
#  Потік — послідовність шматків; кожен розпаковується в буфер на 2 КБ і закінчується байтом 0.
#  Команда c:  1ccccc ll — повтор: відстань c+1 (1…32), довжина l+1 (1…4);
#              01 + 14 біт — відстань (біти 4–13)+1 (1…1024), довжина (біти 0–3)+2 (2…17);
#              001 + 13 біт — відстань (біти 9–12)+1 (1…16), довжина (біти 0–8)+2 (2…513);
#              000ccccc — c байтів як є (c = 0 — кінець шматка).
#  На потік указує вказівник в описі набору графіки, а за 12 чи 16 байтів перед вказівником лежить
#  довжина стисненого потоку — гра розпаковує, поки її не вичерпає. Плагін переписує і вказівник,
#  і довжину, тож блок можна переносити. Межі шматків зберігаються як в оригіналі.
#  Фони (шматки різного розміру, на один потік указують кілька описів) гра бере ще й за таблицею
#  зсувів шматків, тож для них плагін зберігає стиснений розмір кожного шматка точно (дозаповнює
#  менш вигідним кодуванням) — лише заміна на місці.
# =====================================================================
_AGH_CODES = (b'BGCE', b'BGCP', b'BGCJ')


def ag_chunk(r, p, lim=0x800):
    """Один шматок: (дані, нова позиція) або None."""
    out = bytearray()
    try:
        while True:
            c = r[p]
            p += 1
            if c & 0x80:
                d = ((c >> 2) & 31) + 1
                l = (c & 3) + 1
            elif c & 0x40:
                v = (c << 8) | r[p]
                p += 1
                d = ((v >> 4) & 0x3FF) + 1
                l = (v & 15) + 2
            elif c & 0x20:
                v = (c << 8) | r[p]
                p += 1
                d = ((v >> 9) & 15) + 1
                l = (v & 0x1FF) + 2
            elif c:
                out += r[p:p + c]
                p += c
                if len(out) > lim:
                    return None
                continue
            else:
                return bytes(out), p
            if d > len(out):
                return None
            for _ in range(l):
                out.append(out[-d])
            if len(out) > lim:
                return None
    except IndexError:
        return None


def ag_stream(r, t, L, zs=None):
    """Шматки потоку довжиною рівно L байтів: список даних або None (zs — сюди стиснені розміри)."""
    p = t
    cs = []
    while p - t < L:
        x = ag_chunk(r, p)
        if not x:
            return None
        cs.append(x[0])
        if zs is not None:
            zs.append(x[1] - p)
        p = x[1]
    return cs if p - t == L else None


def ag_len(r, t, k):
    """Довжина потоку з k шматків."""
    p = t
    for _ in range(k):
        x = ag_chunk(r, p)
        if not x:
            return None
        p = x[1]
    return p - t


def _enc_chunk(d):
    n = len(d)
    S = [0] * n
    SD = [0] * n
    M = [0] * n
    MD = [0] * n
    G = [0] * n
    GD = [0] * n
    head = {}
    prev = [-1] * n
    for i in range(n):
        lim = min(513, n - i)
        for dd in range(1, min(32, i) + 1):
            j = i - dd
            if d[j] != d[i]:
                continue
            l = 1
            while l < lim and d[j + l] == d[i + l]:
                l += 1
            if dd <= 16 and l > G[i]:
                G[i], GD[i] = l, dd
            if l > S[i]:
                S[i], SD[i] = l, dd
            if l >= 2 and l > M[i]:
                M[i], MD[i] = min(l, 17), dd
        if i + 1 < n:
            k = d[i:i + 2]
            j = head.get(k, -1)
            cnt = 0
            while j >= 0 and i - j <= 1024 and cnt < 256:
                if i - j > 32:
                    l = 2
                    lm = min(17, n - i)
                    while l < lm and d[j + l] == d[i + l]:
                        l += 1
                    if l > M[i]:
                        M[i], MD[i] = l, i - j
                    if l == lm:
                        break
                j = prev[j]
                cnt += 1
            prev[i] = head.get(k, -1)
            head[k] = i
    cost = [0] * (n + 1)
    ch = [None] * n
    dq = _deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        v = cost[j] + j
        while dq and dq[-1][0] >= v:
            dq.pop()
        dq.append((v, j))
        while dq[0][1] > i + 31:
            dq.popleft()
        best = 1 - i + dq[0][0]
        b = ('l', dq[0][1] - i)
        for l in range(1, min(S[i], 4) + 1):
            v = 1 + cost[i + l]
            if v < best:
                best, b = v, ('s', l, SD[i])
        for l in range(2, min(M[i], 17) + 1):
            v = 2 + cost[i + l]
            if v < best:
                best, b = v, ('m', l, MD[i])
        for l in range(18, G[i] + 1):
            v = 2 + cost[i + l]
            if v < best:
                best, b = v, ('g', l, GD[i])
        cost[i] = best
        ch[i] = b
    toks = []
    i = 0
    while i < n:
        c = ch[i]
        toks.append(c)
        i += c[1]
    return toks


def _tsize(t):
    return 1 + t[1] if t[0] == 'l' else (1 if t[0] == 's' else 2)


def _ser(d, toks):
    out = bytearray()
    i = 0
    for c in toks:
        if c[0] == 'l':
            k = c[1]
            out.append(k)
            out += d[i:i + k]
        elif c[0] == 's':
            out.append(0x80 | ((c[2] - 1) << 2) | (c[1] - 1))
        elif c[0] == 'm':
            v = 0x4000 | ((c[2] - 1) << 4) | (c[1] - 2)
            out += bytes((v >> 8, v & 255))
        else:
            v = 0x2000 | ((c[2] - 1) << 9) | (c[1] - 2)
            out += bytes((v >> 8, v & 255))
        i += c[1]
    out.append(0)
    return bytes(out)


def _lits(k):
    out = []
    while k:
        q = min(k, 31)
        out.append(('l', q))
        k -= q
    return out


def _grow(toks, need):
    """Збільшити закодований шматок рівно на need байтів (не змінюючи даних) або None."""
    toks = list(toks)
    while need > 0:
        done = False
        for j, t in enumerate(toks):                       # +1: розділити літерали або короткий повтор
            if t[0] == 'l' and t[1] >= 2:
                toks[j:j + 1] = [('l', 1), ('l', t[1] - 1)]
                done = True
                break
            if t[0] == 's' and t[1] >= 2:
                toks[j:j + 1] = [('s', 1, t[2]), ('s', t[1] - 1, t[2])]
                done = True
                break
        if done:
            need -= 1
            continue
        best = None                                        # повтор → літерали (приріст ≤ need)
        for j, t in enumerate(toks):
            if t[0] in 'smg':
                dlt = sum(_tsize(x) for x in _lits(t[1])) - _tsize(t)
                if 0 < dlt <= need and (best is None or dlt > best[1]):
                    best = (j, dlt)
        if best is None:
            return None
        j, dlt = best
        toks[j:j + 1] = _lits(toks[j][1])
        need -= dlt
    return toks


def _enc_chunk_exact(d, size):
    toks = _enc_chunk(d)
    cur = sum(_tsize(t) for t in toks) + 1
    if cur > size:
        return None
    if cur < size:
        toks = _grow(toks, size - cur)
        if toks is None:
            return None
    return _ser(d, toks)


def ag_compress(data, sizes=None, exact=None):
    """exact — стиснені розміри шматків, які треба зберегти точно (потоки з таблицею зсувів шматків)."""
    d = bytes(data)
    if not sizes or sum(sizes) != len(d):
        sizes = [0x800] * (len(d) // 0x800) + ([len(d) % 0x800] if len(d) % 0x800 else [])
        exact = None
    out = bytearray()
    p = 0
    for k, s in enumerate(sizes):
        c = d[p:p + s]
        if exact:
            z = _enc_chunk_exact(c, exact[k])
            if z is None:
                raise ValueError('Шматок %d (байти 0x%X–0x%X) стискається гірше за оригінал (%d байтів), а його '
                                 'зсув записано в таблиці гри: змініть менше даних у цьому шматку.'
                                 % (k + 1, p, p + s - 1, exact[k]))
            out += z
        else:
            out += _ser(c, _enc_chunk(c))
        p += s
    return bytes(out)


def ag_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    found = {}
    for i, w in enumerate(a):
        if not 0x08000000 <= w < 0x08000000 + n or i < 4:
            continue
        t = w - 0x08000000
        for back in (4, 3):
            L = a[i - back]
            if not 16 <= L < 0x80000:
                continue
            if t in found and found[t][0] == L:
                found[t][2].append((i * 4, back))
                break
            zs = []
            cs = ag_stream(r, t, L, zs)
            if cs and sum(len(c) for c in cs):
                found[t] = [L, cs, [(i * 4, back)], zs]
                break
    out = []
    for t in sorted(found):
        L, cs, sl, zs = found[t]
        tot = sum(len(c) for c in cs)
        m = {'n': tot, 'cs': [len(c) for c in cs], 'slots': [q for q, _b in sl], 'lens': [q - 4 * b for q, b in sl]}
        # фони: шматки різного розміру, а гра бере їх і за таблицею зсувів — зберігаємо розміри точно
        if len(sl) > 1 or any(len(c) != 0x800 for c in cs[:-1]):
            m['fix'] = zs
        out.append([t, tot, L, 'aghz', m])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class AGFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return bool((dlg.entry[4] or {}).get('fix'))

    def in_place_why(self, dlg):
        return 'на шматки цього фону вказує ще й таблиця зсувів гри, тож розміри шматків мають лишитися точно тими самими'

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'slots' not in m:
            return None
        if m.get('fix'):
            return ''
        L = ag_len(app.rom, target, len(m.get('cs', [])))
        if L is None:
            return None
        for q, lq in zip(m['slots'], m['lens']):
            struct.pack_into('<I', app.rom, q, 0x08000000 + target)
            struct.pack_into('<I', app.rom, lq, L)
        if target == entry[0]:
            return ', оновлено довжину в описі'
        return ', переписано вказівників і довжин: %d' % len(m['slots'])


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _AGH_CODES


def scan_tables(rom, platform):
    return ag_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def _len_of(rom, e):
    m = e[4] or {}
    lens = m.get('lens')
    if lens:
        return struct.unpack_from('<I', rom, lens[0])[0]
    return e[2]


def unpack(rom, e):
    L = _len_of(rom, e)
    cs = ag_stream(rom, e[0], L)
    if not cs:
        return None
    return b''.join(cs), max(L, e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    m = meta or {}
    n = m.get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return ag_compress(data, m.get('cs'), m.get('fix'))


def probe_block(rom, off, kind, max_size, strict):
    p = off
    tot = 0
    while True:
        x = ag_chunk(rom, p)
        if not x:
            break
        tot += len(x[0])
        p = x[1]
        if len(x[0]) < 0x800 or p - off >= max_size:
            break
    return (tot, p - off) if tot else None


BEHAVIORS = {'aghz': AGFmt}
