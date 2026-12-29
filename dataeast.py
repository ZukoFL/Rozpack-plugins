# -*- coding: utf-8 -*-
"""Плагін Rozpack. Data East: LZSS з кільцем 1 КБ Side Pocket (Mega Drive); LZ Joe & Mac 2 (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Data East (Side Pocket, Joe & Mac 2)'
PLATFORMS = ('md', 'snes')
ORDER = 80
FORMATS = {'delz': 'Data East LZSS (кільце 1 КБ)', 'dejm': 'Data East LZ (Joe & Mac 2, SNES)'}


# =====================================================================
#  LZSS: кільце 1 КБ (нулі, запис з $3BE), байт прапорців молодшим бітом уперед (1 — байт як є),
#  повтор — слово: старші 6 бітів = довжина − 3, молодші 10 — позиція в кільці. Розпаковувач зупиняється,
#  коли вивід досяг потрібного розміру. Довгий повтор гра копіює спершу в кільці, тож джерело не має
#  перекривати місце запису (відстань ≤ 1024 − довжина). Три види блоків:
#   'res' — ресурс [тип 4][адреса у відеопам'яті][слово w][потік], розмір = (w >> 4) * 32 байтів;
#           на нього вказують 32-бітні адреси в описах екранів;
#   'hdr' — [слово w = розмір у байтах][потік], адреса — у LEA в коді;
#   'raw' — лише потік, розмір — сталий у коді (MOVE.W #n,D7), адреса — у LEA.
#  Розмір розпакованих даних не змінюється (від нього залежать передача у відеопам'ять і буфер).
# =====================================================================
_DE_SIG = bytes.fromhex('363c03be72071' '81ae20c6400001a')
_DE_LEA = _re.compile(rb'\x41\xf9(....)', _re.S)


def de_stream(r, q, n):
    """Розпакувати n байтів із потоку від q. (дані, кінець потоку) або None."""
    ring = bytearray(0x400)
    w = 0x3BE
    out = bytearray()
    left = n
    try:
        while True:
            f = r[q]
            q += 1
            for b in range(8):
                if f >> b & 1:
                    c = r[q]
                    q += 1
                    out.append(c)
                    ring[w] = c
                    w = (w + 1) & 0x3FF
                    left -= 1
                else:
                    x = r[q] << 8 | r[q + 1]
                    q += 2
                    p = x & 0x3FF
                    L = (x >> 10) + 3
                    if L >= 9 and p + L <= 0x400 and w + L <= 0x400:
                        # швидкий шлях гри: спершу копія в кільці, потім вивід з кільця
                        for k in range(L):
                            ring[w + k] = ring[p + k]
                        out += ring[p:p + L]
                        w = (w + L) & 0x3FF
                    else:
                        for k in range(L):
                            c = ring[(p + k) & 0x3FF]
                            ring[w] = c
                            w = (w + 1) & 0x3FF
                            out.append(c)
                    left -= L
                if left <= 0:
                    return (bytes(out), q) if left == 0 else None
    except IndexError:
        return None


def de_encode(data):
    d = bytes(data)
    n = len(d)
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = heads.get(key)
            if lst:
                for s in reversed(lst):
                    if i - s > 1021:
                        break
                    # копія з кільця йде через кільце: джерело не має заходити на місце запису
                    lim = min(66, n - i, 1024 - (i - s))
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, i - s
                        if L == 66 or L == n - i:
                            break
            else:
                lst = heads[key] = []
            lst.append(i)
            if len(lst) > 512:
                del lst[:256]
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                f |= 1 << b
                out.append(d[i])
            else:
                pos = (0x3BE + i - bd[i]) & 0x3FF
                x = ((L - 3) << 10) | pos
                out += bytes((x >> 8, x & 0xFF))
            i += L
        out[fpos] = f
    x = de_stream(bytes(out), 0, n)
    if not x or x[0] != d:
        raise ValueError('Помилка стискання.')
    return bytes(out)


def _de_res(r, o):
    """Ресурс типу 4: (дані, довжина блоку) або None."""
    if o + 8 > len(r) or r[o:o + 2] != b'\x00\x04':
        return None
    vr = r[o + 2] << 8 | r[o + 3]
    w = r[o + 4] << 8 | r[o + 5]
    n = (w >> 4) << 5
    if n < 32 or vr & 0x1F or vr + n > 0x10000:
        return None
    x = de_stream(r, o + 6, n)
    return (x[0], x[1] - o) if x else None


def _de_hdr(r, o):
    if o + 3 > len(r):
        return None
    w = r[o] << 8 | r[o + 1]
    n = (w >> 5) << 5
    if n < 32:
        return None
    x = de_stream(r, o + 2, n)
    return (x[0], x[1] - o) if x else None


def de_unpack(rom, e):
    m = e[4]
    r = bytes(rom)
    if m['t'] == 'res':
        return _de_res(r, e[0])
    if m['t'] == 'hdr':
        return _de_hdr(r, e[0])
    x = de_stream(r, e[0], m['n'])
    return (x[0], x[1] - e[0]) if x else None


def de_scan(rom):
    r = bytes(rom)
    if r.find(_DE_SIG, 0, min(len(r), 0x100000)) < 0:
        return []
    n = len(r)
    found = {}
    # описи екранів: 32-бітні адреси ресурсів типу 4
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x200 <= v < n - 8 and not v & 1 and r[v] == 0 and r[v + 1] == 4:
                p = st + 4 * k
                if v in found:
                    if found[v][4]['t'] == 'res':
                        found[v][4]['refs'].append(p)
                    continue
                x = _de_res(r, v)
                if x:
                    found[v] = [v, len(x[0]), x[1], 'delz', {'t': 'res', 'refs': [p], 'n': len(x[0]), 'vr': r[v + 2] << 8 | r[v + 3]}]
    # код: LEA блок,A0 … MOVE.W (A0)+,D7 / BSR — 'hdr'; LEA … MOVE.W #n,D7 / BSR — 'raw'
    for m in _DE_LEA.finditer(r):
        i = m.start()
        if i & 1:
            continue
        v = int.from_bytes(m.group(1), 'big')
        if not 0x200 <= v < n - 4 or v & 1:
            continue
        seg = r[i + 6:i + 40]
        k = seg.find(b'\x3e\x18\x61\x00')
        k2 = seg.find(b'\x3e\x3c')
        if k >= 0 and not k & 1:
            if v in found:
                if found[v][4]['t'] == 'hdr':
                    found[v][4]['refs'].append(i + 2)
                continue
            x = _de_hdr(r, v)
            if x:
                found[v] = [v, len(x[0]), x[1], 'delz', {'t': 'hdr', 'refs': [i + 2], 'n': len(x[0]),
                                                        'w': r[v] << 8 | r[v + 1]}]
        elif k2 >= 0 and not k2 & 1 and seg[k2 + 4:k2 + 6] == b'\x61\x00':
            nn = ((seg[k2 + 2] << 8 | seg[k2 + 3]) >> 5) << 5
            if v in found or nn < 32:
                continue
            x = de_stream(r, v, nn)
            if x:
                found[v] = [v, nn, x[1] - v, 'delz', {'t': 'raw', 'refs': [i + 2], 'n': nn}]
    res = []
    end = 0
    for v in sorted(found):
        e = found[v]
        if v < end:
            continue
        e[4]['refs'] = tuple(e[4]['refs'])
        res.append(e)
        end = v + e[2]
    return res


def de_pack(data, meta):
    d = bytes(data)
    if len(d) != meta['n']:
        raise ValueError('Розмір даних має лишитися %d байтів.' % meta['n'])
    s = de_encode(d)
    if meta['t'] == 'res':
        return b'\x00\x04' + struct.pack('>HH', meta.get('vr', 0), len(d) // 2) + s
    if meta['t'] == 'hdr':
        return struct.pack('>H', meta.get('w', len(d))) + s
    return s


class DEFmt(MDGameFmt):
    """Блоки за 32-бітними адресами (описи екранів, LEA в коді) — можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = de_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = de_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  Joe & Mac 2: Lost in the Tropics (SNES). Байт прапорців старшим бітом уперед (1 — повтор):
#  повтор — 2 байти b1 b2: довжина (b1 & 15) + 2, відстань $1000 − ((b1 >> 4) << 8 | b2) (1…4096 назад).
#  Розпаковувач $80:A71A — лише це; $80:A24E — ще й байт $FF: далі c, $FF — пропустити $400 байтів
#  (нічого не писати), інакше c·16 нулів (тому байт $FF буквально не записати — лише повтором).
#  Розмір — з коду (адреса кінця буфера). Блоки: виклики в коді (ldx #кінець / lda #банк / ldx #адреса /
#  ldx #куди / jsr) і таблиця 3-байтових адрес рівнів (по $1000 байтів).
# =====================================================================
_JM_SIG = bytes.fromhex('8b a9 7e 48 ab a0 00 00 a9 07 85 00 b7 1d c8 85 01'.replace(' ', ''))
_JM_CALL = _re.compile(rb'\xa2(..)\x86\x1b\xa9(.)\x85\x1f\xa2(..)\x86\x1d\xa2(..)\x20(\x1a\xa7|\x4e\xa2)', _re.S)
_JM_TAB = _re.compile(rb'\xbe(..)\x86\x1d\xb9(..)\x85\x1f\xa2\x00\xe0\x20\x1a\xa7', _re.S)


def _jm_lo(a):
    if (a & 0xFFFF) < 0x8000 or a >> 16 < 0x80:
        return None
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def jm_dec(r, o, n, var):
    """(дані, довжина потоку, позиції пропусків) або None."""
    out = bytearray()
    q = o
    skips = []
    N = len(r)
    if o is None or o >= N:
        return None
    try:
        while True:
            fl = r[q]
            q += 1
            for _ in range(8):
                bit = fl & 0x80
                fl = (fl << 1) & 0xFF
                b = r[q]
                q += 1
                if bit:
                    L = (b & 15) + 2
                    d = 0x1000 - ((b >> 4) << 8 | r[q])
                    q += 1
                    s0 = len(out) - d
                    if s0 < 0:
                        return None
                    for k in range(L):
                        out.append(out[s0 + k])
                elif var and b == 0xFF:
                    c = r[q]
                    q += 1
                    if c == 0xFF:
                        skips.append(len(out))
                        out += bytes(0x400)
                    else:
                        out += bytes(c * 16)
                else:
                    out.append(b)
                if len(out) >= n:
                    return bytes(out[:n]), q - o, skips    # останній пропуск чи нулі можуть вийти за кінець
    except IndexError:
        return None


def jm_enc(data, var, skips=()):
    d = bytes(data)
    n = len(d)
    INF = 1 << 60
    heads = {}
    cand = [None] * n
    for i in range(n - 1):
        k = d[i:i + 2]
        lst = heads.get(k)
        if lst is None:
            lst = heads[k] = []
        cand[i] = (lst, len(lst))
        lst.append(i)
    zr = [0] * (n + 1)                  # довжина серії нулів від позиції
    for i in range(n - 1, -1, -1):
        zr[i] = zr[i + 1] + 1 if d[i] == 0 else 0
    sk = set(skips)
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        h = None
        if not (var and d[i] == 0xFF):
            best, h = 9 + cost[i + 1], None
        if var:
            if i in sk and zr[i] >= 0x400:
                c = 17 + cost[i + 0x400]
                if c < best:
                    best, h = c, ('K',)
            z = min(zr[i] // 16, 254)
            for c0 in (z, z - 1, 1) if z else ():
                if c0 >= 1:
                    c = 17 + cost[i + 16 * c0]
                    if c < best:
                        best, h = c, ('Z', c0)
        cd = cand[i]
        if cd and cd[1]:
            lst, ln = cd
            lim = min(17, n - i)
            bl = bs = 0
            for k in range(ln - 1, max(-1, ln - 257), -1):
                p = lst[k]
                if i - p > 0x1000:
                    break
                L = 2
                while L < lim and d[p + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bs = L, p
                    if L == lim:
                        break
            for m in range(2, bl + 1):
                c = 17 + cost[i + m]
                if c < best:
                    best, h = c, ('M', m, i - bs)
        cost[i] = best
        how[i] = h
    if cost[0] >= INF:
        raise ValueError('Ці дані не закодувати форматом гри: байт $FF можна записати лише повтором уже '
                         'виведених байтів, а тут його немає з чого повторити.')
    out = bytearray()
    i = 0
    fp = -1
    nb = 8
    while i < n:
        if nb == 8:
            fp = len(out)
            out.append(0)
            nb = 0
        h = how[i]
        if h is None:
            out.append(d[i])
            i += 1
        elif h[0] == 'M':
            m, dist = h[1], h[2]
            v = 0x1000 - dist
            out[fp] |= 0x80 >> nb
            out += bytes(((v >> 8) << 4 | (m - 2), v & 255))
            i += m
        elif h[0] == 'Z':
            out += bytes((0xFF, h[1]))
            i += 16 * h[1]
        else:
            out += b'\xff\xff'
            i += 0x400
        nb += 1
    return bytes(out)


def jm_scan(rom):
    r = bytes(rom)
    if r.find(_JM_SIG) < 0:
        return []
    found = {}
    for m in _JM_CALL.finditer(r):
        end = int.from_bytes(m.group(1), 'little')
        bank = m.group(2)[0]
        a = int.from_bytes(m.group(3), 'little')
        dst = int.from_bytes(m.group(4), 'little')
        var = 0 if m.group(5) == b'\x1a\xa7' else 1
        n = end - dst + 1
        o = _jm_lo(bank << 16 | a)
        if o is None or n <= 0:
            continue
        found.setdefault((o, n, var), []).append(('c', m.start() + 6, m.start() + 10))
    for m in _JM_TAB.finditer(r):
        lo16 = int.from_bytes(m.group(1), 'little')
        best = None
        for db in range(0x80, 0x80 + len(r) // 0x8000):
            T = _jm_lo(db << 16 | lo16)
            if T is None or T + 3 > len(r):
                continue
            cs = []
            i = 0
            while T + 3 * i + 3 <= len(r) and i < 256:
                p = T + 3 * i
                o = _jm_lo(r[p] | r[p + 1] << 8 | r[p + 2] << 16)
                x = jm_dec(r, o, 0x1000, 0) if o is not None else None
                if not x:
                    break
                cs.append((o, p))
                i += 1
            if len(cs) >= 4 and (best is None or len(cs) > len(best)):
                best = cs
        for o, p in best or []:
            found.setdefault((o, 0x1000, 0), []).append(('t', p))
    # один потік гра може розпаковувати різною довжиною — беремо найбільшу (менші — її початок)
    byo = {}
    for (o, n, var), refs in found.items():
        cur = byo.get(o)
        if cur is None:
            byo[o] = [n, var, list(refs)]
        else:
            if n > cur[0]:
                cur[0], cur[1] = n, var
            cur[2] += refs
    res = []
    for o in sorted(byo):
        n, var, refs = byo[o]
        x = jm_dec(r, o, n, var)
        if not x or n < 32:
            continue
        res.append([o, n, x[1], 'dejm', {'n': n, 'var': var, 'refs': refs, 'skips': x[2]}])
    # потік може зачіпати початок наступного блоку — місце для вставки обмежуємо ним
    for a, b in zip(res, res[1:]):
        if a[0] + a[2] > b[0]:
            a[2] = b[0] - a[0]
            a[4]['cut'] = 1
    return res


class JMFmt(Fmt):
    """Блок Joe & Mac 2: можна переносити (адреса у виклику в коді або в таблиці рівнів переписується)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [x[1] for x in e[4]['refs']]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        n = len(dlg.blob) if getattr(dlg, 'blob', None) else dlg.entry[2]
        if tgt // 0x8000 != (tgt + n - 1) // 0x8000:
            return ('Блок не може перетинати межу банку (32 КБ): гра читає його в межах одного банку.', False)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt // 0x8000 != (tgt + len(blob) - 1) // 0x8000:
            return ('Не можна вставити', 'Блок не може перетинати межу банку (32 КБ): гра читає його в межах '
                    'одного банку. Обери адресу, з якої блок уміститься до кінця банку.')
        return None

    def pack_for(self, rom, e, data):
        x = jm_dec(bytes(rom), e[0], e[4]['n'], e[4]['var'])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'dejm', e[4])

    def repoint(self, app, entry, target, ptrs):
        a = 0x800000 | (target // 0x8000) << 16 | 0x8000 | (target & 0x7FFF)
        k = 0
        for ref in entry[4]['refs']:
            if ref[1] not in ptrs:
                continue
            if ref[0] == 'c':
                app.rom[ref[1]] = a >> 16
                app.rom[ref[2]:ref[2] + 2] = bytes((a & 255, a >> 8 & 255))
            else:
                app.rom[ref[1]:ref[1] + 3] = bytes((a & 255, a >> 8 & 255, a >> 16))
            k += 1
        return k

    def reprobe(self, app, e):
        x = jm_dec(app.rom, e[0], e[4]['n'], e[4]['var'])
        if not x:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], e[1], min(x[1], e[2]) if m.get('cut') else x[1], 'dejm', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = jm_dec(app.rom, target, entry[4]['n'], entry[4]['var'])
        if not x:
            return []
        m = dict(entry[4])
        m.pop('room', None)
        m['skips'] = x[2]
        return [[target, entry[1], x[1], 'dejm', m]]



# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'snes':
        return bytes(rom).find(_JM_SIG) >= 0
    return platform == 'md' and bytes(rom[:min(len(rom), 0x100000)]).find(_DE_SIG) >= 0


def scan_tables(rom, platform):
    if platform == 'snes':
        return jm_scan(rom)
    return de_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'dejm':
        x = jm_dec(bytes(rom), e[0], e[4]['n'], e[4]['var'])
        if x and e[4].get('cut'):
            return x[0], e[2]
        return (x[0], max(x[1], e[2])) if x else None
    return de_unpack(rom, e)


def pack(data, kind, meta):
    if kind == 'dejm':
        if len(data) != meta['n']:
            raise ValueError('Розмір має бути рівно %d байтів (його задає код гри).' % meta['n'])
        return jm_enc(data, meta['var'], meta.get('skips', ()))
    return de_pack(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'delz': DEFmt, 'dejm': JMFmt}
