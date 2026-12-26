# -*- coding: utf-8 -*-
"""Плагін Rozpack. Technos Japan: словник + повтори (Super Double Dragon, SNES); LZ77 (Kunio-tachi no Banka, SNES);
тайли з масками (Nekketsu Koukou Dodgeball-bu: Soccer Hen MD).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Technos Japan (Super Double Dragon, Kunio-tachi no Banka, Soccer Hen MD)'
PLATFORMS = ('snes', 'md')
ORDER = 75
FORMATS = {'tcdd': 'Technos dictionary + repeats (SNES)', 'tckn': 'Technos LZ77 (Kunio-tachi no Banka)',
           'tcsc': 'Technos тайли з масками (Soccer Hen MD)'}


# =====================================================================
#  Super Double Dragon (SNES, LoROM). Таблиця ресурсів у коді: записи [банк][адреса (2)][словник (2)].
#  Потік команд (кінець — байт 00):
#    0rrrcccc        c байтів як є, повторених r разів (обидва числа ненульові);
#    11rrrccc        префікс: додає старші біти до r і c наступної команди (можна кілька);
#    10LLoooo oooooooo  L+3 байти (3…6) зі словника: адреса словника + o (словник — дані в тому ж банку).
#  Словник — незмінні байти в кінці банку; копії беруться лише з нього. Лише заміна на місці.
# =====================================================================
_TC_SIG = _re.compile(rb'\xbd\x00\x00\xd0\x03\x4c..\x3c\x00\x00\x10.\x50\x03\x4c', _re.S)
_TC_TAB = _re.compile(rb'\xb9(..)\xaa\xb9(..)\x85\x31\xe2\x20\xb9(..)\x48\xab', _re.S)


def _lo(r, bk, a):
    return snes_copier_header(r) + (bk & 0x7F) * 0x8000 + (a & 0x7FFF)


def tc_decode(r, bk, src, base):
    """(дані, довжина блоку) або None."""
    hdr = snes_copier_header(r)
    end = len(r)

    def at(a):
        o = hdr + (bk & 0x7F) * 0x8000 + (a & 0x7FFF)
        if a < 0x8000 or o >= end:
            raise IndexError
        return r[o]
    x = src
    out = bytearray()
    e35 = e37 = 0
    try:
        while True:
            b = at(x)
            if b == 0:
                return bytes(out), x + 1 - src
            if b & 0xC0 == 0x80:
                n = ((b >> 4) & 3) + 3
                a = (((b & 15) << 8 | at(x + 1)) + base) & 0xFFFF
                x += 2
                for k in range(n):
                    out.append(at(a + k))
                e35 = e37 = 0
            elif b & 0x80:
                e35 = (e35 << 3 | (b & 0x38)) & 0xFFFF
                e37 = (e37 << 3 | (b & 7) << 4) & 0xFFFF
                x += 1
            else:
                c = (b & 15) | e37
                rp = ((b >> 4) & 7) | e35
                if not c or not rp:
                    return None
                x += 1
                seg = bytes(at(x + k) for k in range(c))
                out += seg * rp
                x += c
                e35 = e37 = 0
            if len(out) > 0x20000 or x > 0xFFFF:
                return None
    except IndexError:
        return None


def _hdr(c, r):
    if c % 16 == 0 and r % 8 == 0:
        return None                                # байт команди став би 00 (кінець)
    for k in range(4):
        if c < (16 << (3 * k)) and r < (8 << (3 * k)):
            return k + 1
    return None


def _emit(c, r):
    k = _hdr(c, r) - 1
    out = bytearray()
    for j in range(k, 0, -1):
        out.append(0xC0 | ((r >> (3 + 3 * (j - 1))) & 7) << 3 | ((c >> (4 + 3 * (j - 1))) & 7))
    out.append((r & 7) << 4 | (c & 15))
    return out


def tc_encode(data, D):
    """Найкоротший запис (динамічне програмування). D — байти словника (зсув 0…$FFF)."""
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    INF = 1 << 30
    idx = {}
    for o in range(min(len(D), 0x1000)):
        for L in range(3, 7):
            if o + L <= len(D):
                idx.setdefault(D[o:o + L], o)
    CMAX = 64
    run = {}
    for c in range(1, CMAX + 1):
        a = [0] * (n + 1)
        for k in range(n - 1 - c, -1, -1):
            if data[k] == data[k + c]:
                a[k] = a[k + 1] + 1
        run[c] = a
    br = ((1, 15, 1), (16, 127, 2), (128, 1023, 3), (1024, 8191, 4))
    dqs = [_deque() for _ in br]
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        bh = None
        for L in range(6, 2, -1):
            if i + L <= n:
                o = idx.get(data[i:i + L])
                if o is not None and 2 + cost[i + L] < best:
                    best, bh = 2 + cost[i + L], ('C', L, o)
        for bi, (lo, hi, h) in enumerate(br):
            j = i + lo
            if j > n:
                continue
            dq = dqs[bi]
            v = cost[j] + j
            while dq and dq[-1][0] >= v:
                dq.pop()
            dq.append((v, j))
            while dq[0][1] > i + hi:
                dq.popleft()
            m, mj = dq[0]
            if m - i + h < best:
                best, bh = m - i + h, ('L', mj - i, 1)
        for c in range(1, CMAX + 1):
            if i + 2 * c > n:
                break
            R = 1 + run[c][i] // c
            if R < 2:
                continue
            rs = set(range(2, min(R, 40) + 1))
            rs.add(min(R, 4095))
            for rp in rs:
                h = _hdr(c, rp)
                if h is None:
                    continue
                v = h + c + cost[i + c * rp]
                if v < best:
                    best, bh = v, ('R', c, rp)
        cost[i] = best
        how[i] = bh
    out = bytearray()
    i = 0
    while i < n:
        t = how[i]
        if t[0] == 'C':
            L, o = t[1], t[2]
            out += bytes((0x80 | (L - 3) << 4 | o >> 8, o & 255))
            i += L
        else:
            c, rp = t[1], t[2]
            out += _emit(c, rp) + data[i:i + c]
            i += c * rp
    out.append(0)
    return bytes(out)


def tc_scan(rom):
    r = bytes(rom)
    if not _TC_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    ents = []
    for t in _TC_TAB.finditer(r):
        s1, s2, s3 = (int.from_bytes(t.group(k), 'little') for k in (1, 2, 3))
        if not (s1 == s3 + 1 and s2 == s3 + 3):
            continue
        tb = hdr + ((t.start() - hdr) // 0x8000) * 0x8000 + (s3 & 0x7FFF)
        for i in range(256):
            p = tb + 5 * i
            if p + 5 > len(r):
                break
            e = r[p:p + 5]
            if not any(e):
                continue
            bk = e[0]
            src = e[1] | e[2] << 8
            base = e[3] | e[4] << 8
            if src < 0x8000 or base < 0x8000 or hdr + (bk & 0x7F) * 0x8000 >= len(r):
                break
            x = tc_decode(r, bk, src, base)
            if not x or not x[0]:
                break
            ents.append((_lo(r, bk, src), bk, src, base, p, x))
    if not ents:
        return []
    starts = sorted({e[0] for e in ents})
    res = {}
    for o, bk, src, base, p, x in ents:
        if o in res:
            res[o][4]['refs'] = res[o][4]['refs'] + (p,)
            continue
        a = _lo(r, bk, base)
        bend = hdr + (bk & 0x7F) * 0x8000 + 0x8000
        nx = [s for s in starts if a <= s < bend]
        dl = min(min(nx) if nx else bend, bend, a + 0x1006) - a
        res[o] = [o, len(x[0]), x[1], 'tcdd', {'bank': bk, 'base': base, 'dict': bytes(r[a:a + dl]), 'refs': (p,)}]
    return [res[o] for o in sorted(res)]


class TechnosFmt(Fmt):
    """Блок посилається на словник у своєму банку: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'блок читає байти словника у своєму банку ROM.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок читає байти словника у своєму банку ROM: '
                    'його можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        m = e[4]
        x = tc_decode(app.rom, m['bank'], (e[0] - snes_copier_header(app.rom)) & 0x7FFF | 0x8000, m['base'])
        return [e[0], len(x[0]), x[1], 'tcdd', m] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Shin Nekketsu Kouha: Kunio-tachi no Banka (SNES, LoROM): 'tckn'. Блок: [$80 | мін. довжина копії (3)]
#  [розмір u16] + LZ77: прапорці молодшим бітом першим, 1 — байт як є; 0 — слово w (молодший байт першим):
#  відстань (w & $FFF) + 1, довжина (w >> 12) + мін.; якщо старший півбайт = 15 — ще байт довжини.
#  Копіює з уже розпакованого (вікно 4 КБ). Розпаковувач $80FC75 читає блок через X у банку DB —
#  блок не перетинає межу 32-КБ банку. Адреси — 3-байтові вказівники в таблицях гри.
# =====================================================================
_KN_DEC = bytes.fromhex('640ac220bd0000297f00850ebd01008506e8e8e8')


def kn_decode(r, p, maxout=0x10000):
    try:
        base = r[p] & 0x7F
        size = r[p + 1] | r[p + 2] << 8
        if not size or size > maxout or not base:
            return None
        q = p + 3
        out = bytearray()
        fc = fl = 0
        while len(out) < size:
            if not fc:
                fl = r[q]
                q += 1
                fc = 8
            fc -= 1
            b = fl & 1
            fl >>= 1
            if b:
                out.append(r[q])
                q += 1
            else:
                w = r[q] | r[q + 1] << 8
                q += 2
                L = (w >> 12) + base
                if w >> 12 == 15:
                    L += r[q]
                    q += 1
                s = len(out) - (w & 0xFFF) - 1
                if s < 0:
                    return None
                for i in range(min(L, size - len(out))):
                    out.append(out[s + i])
        return bytes(out), q - p
    except IndexError:
        return None


def kn_encode(data, base=3):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    MAXL = base + 14 + 255
    head = {}
    prev = [-1] * n
    best = [None] * n
    for i in range(n):
        bl = 0
        bd = 0
        maxl = min(MAXL, n - i)
        if maxl >= base and i + 2 < n:
            j = head.get(d[i:i + 3], -1)
            tries = 1024
            while j >= 0 and i - j <= 4096 and tries:
                tries -= 1
                if bl < maxl and d[j + bl] == d[i + bl]:
                    l = 0
                    while l < maxl and d[j + l] == d[i + l]:
                        l += 1
                    if l > bl:
                        bl, bd = l, i - j
                        if l == maxl:
                            break
                j = prev[j]
        best[i] = (bl, bd) if bl >= base else None
        if i + 2 < n:
            k = d[i:i + 3]
            prev[i] = head.get(k, -1)
            head[k] = i
    cost = [0] * (n + 1)
    ch = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        k = 0
        if best[i]:
            for l in range(base, best[i][0] + 1):
                v = cost[i + l] + (17 if l - base < 15 else 25)
                if v < c:
                    c = v
                    k = l
        cost[i] = c
        ch[i] = k
    body = bytearray()
    i = 0
    fpos = -1
    fc = 8
    while i < n:
        if fc == 8:
            fpos = len(body)
            body.append(0)
            fc = 0
        l = ch[i]
        if l:
            dd = best[i][1] - 1
            nib = min(l - base, 15)
            w = nib << 12 | dd
            body.append(w & 0xFF)
            body.append(w >> 8)
            if nib == 15:
                body.append(l - base - 15)
            i += l
        else:
            body[fpos] |= 1 << fc
            body.append(d[i])
            i += 1
        fc += 1
    return bytes((0x80 | base, n & 0xFF, n >> 8)) + bytes(body)


def kn_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_KN_DEC, 0, min(len(b), 0x20000)) < 0:
        return []
    n = len(b)
    hits = []
    p = 0
    while p < n - 3:
        if b[p] == 0x83:
            sz = b[p + 1] | b[p + 2] << 8
            if sz >= 32:
                x = kn_decode(b, p)
                if x and x[1] < len(x[0]) and (p >> 15) == ((p + x[1] - 1) >> 15):
                    hits.append([p, len(x[0]), x[1]])
                    p += x[1]
                    continue
        p += 1
    keys = {}
    for o, _s, _c in hits:
        a = 0x8000 | (o & 0x7FFF)
        keys[bytes((a & 0xFF, a >> 8, o >> 15))] = o
        keys[bytes((a & 0xFF, a >> 8, 0x80 | o >> 15))] = o
    spans = sorted((o, o + c) for o, _s, c in hits)
    import bisect
    s0 = [a for a, _ in spans]
    refs = {}
    for i in range(n - 2):
        if b[i + 1] < 0x80:
            continue
        o = keys.get(b[i:i + 3])
        if o is None:
            continue
        k = bisect.bisect_right(s0, i) - 1
        if k >= 0 and spans[k][0] <= i < spans[k][1]:
            continue
        refs.setdefault(o, []).append(hdr + i)
    return [[hdr + o, s, c, 'tckn', {'n': s, 'base': b[o] & 0x7F, 'refs': tuple(refs.get(o, ()))}] for o, s, c in hits]


class KunioFmt(Fmt):
    """Kunio: блок з вказівником у таблицях гри можна переносити в межах 32-КБ банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._m(e).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x8000

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x200000:
            return ('Гра читає блоки лише з перших 2 МБ ROM (банки $80–$BF): у розширену частину переносити не можна.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x8000 | (o & 0x7FFF)
        k = 0
        for q in self._m(entry).get('refs', ()):
            if q in ptrs:
                app.rom[q] = a & 0xFF
                app.rom[q + 1] = a >> 8
                app.rom[q + 2] = (app.rom[q + 2] & 0x80) | (o >> 15)
                k += 1
        return k

    def reprobe(self, app, e):
        x = kn_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'tckn', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = kn_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._m(entry))
        if target != entry[0]:
            m['refs'] = tuple(q for q in m.get('refs', ()) if q in ptrs)
        return [[target, len(x[0]), x[1], 'tckn', m]]



# =====================================================================
#  Nekketsu Koukou Dodgeball-bu: Soccer Hen MD. Набір із 256 тайлів: [01 00 00 01][зсув режимів (слово,
#  молодший байт першим)][дані тайлів][режими: 2 біти на тайл, молодші першими]. Режим 0 — порожній тайл;
#  1 — 32 байти як є; 2 — маска (4 байти, молодший біт першим): 1 — байт з потоку, 0 — нуль; 3 — те саме,
#  а потім у кожній половині тайла байт[i] ^= байт[i-2] (рядки зберігаються як різниця з попереднім).
#  Вказівники — LEA у коді й таблиці довгих адрес; Rozpack переписує всі, тож набір можна переносити.
# =====================================================================
_SC_SIG = bytes.fromhex('47f8fc803a3c00061013122b0002b101')


def sc_decode(r, p, nt=256):
    if r[p:p + 4] != b'\x01\x00\x00\x01' or p + 6 > len(r):
        return None
    off = r[p + 4] | r[p + 5] << 8
    a5 = p + 6
    a6 = p + off
    if off < 6 or a6 + (nt + 3) // 4 > len(r):
        return None
    out = bytearray()
    for t in range(nt):
        m = r[a6 + (t >> 2)] >> (2 * (t & 3)) & 3
        if m == 0:
            out += bytes(32)
        elif m == 1:
            out += r[a5:a5 + 32]
            a5 += 32
        else:
            mask = int.from_bytes(r[a5:a5 + 4], 'little')
            a5 += 4
            tb = bytearray(32)
            for i in range(32):
                if mask >> i & 1:
                    tb[i] = r[a5]
                    a5 += 1
            if m == 3:
                for h in (0, 16):
                    for i in range(2, 16):
                        tb[h + i] ^= tb[h + i - 2]
            out += tb
        if a5 > a6:
            return None
    if a5 != a6:
        return None
    return bytes(out), off + (nt + 3) // 4


def sc_encode(data):
    d = bytes(data)
    if len(d) != 256 * 32:
        raise ValueError('Набір має бути рівно 256 тайлів (8192 байти).')
    body = bytearray()
    modes = bytearray(64)
    for t in range(256):
        tb = d[32 * t:32 * t + 32]
        if not any(tb):
            m, enc = 0, b''
        else:
            def masked(x):
                mk = 0
                bs = bytearray()
                for i, c in enumerate(x):
                    if c:
                        mk |= 1 << i
                        bs.append(c)
                return mk.to_bytes(4, 'little') + bytes(bs)
            dx = bytearray(tb)
            for h in (0, 16):
                for i in range(15, 1, -1):
                    dx[h + i] ^= dx[h + i - 2]
            cands = [(1, tb), (2, masked(tb)), (3, masked(dx))]
            m, enc = min(cands, key=lambda c: len(c[1]))
        modes[t >> 2] |= m << (2 * (t & 3))
        body += enc
    off = 6 + len(body)
    if off > 0xFFFF:
        raise ValueError('Набір завеликий.')
    return b'\x01\x00\x00\x01' + off.to_bytes(2, 'little') + bytes(body) + bytes(modes)


def sc_scan(rom):
    r = bytes(rom)
    if r.find(_SC_SIG) < 0:
        return []
    res = []
    i = r.find(b'\x01\x00\x00\x01')
    end = 0
    while i >= 0:
        if i >= end and not i & 1:
            x = sc_decode(r, i)
            if x:
                refs = []
                pat = i.to_bytes(4, 'big')
                j = r.find(pat)
                while j >= 0:
                    if not j & 1:
                        refs.append(j)
                    j = r.find(pat, j + 1)
                res.append([i, len(x[0]), x[1], 'tcsc', {'refs': tuple(refs)}])
                end = i + x[1]
        i = r.find(b'\x01\x00\x00\x01', i + 1)
    return res


class SoccerFmt(Fmt):
    """Soccer Hen MD: набір тайлів за вказівниками — можна переносити."""
    MD_LIMIT = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4].get('refs', ()))

    def pack_for(self, rom, e, data):
        return sc_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not dlg.entry[4].get('refs'):
            return ('На цей набір не знайдено вказівників — замінити можна лише на місці.', True)
        if tgt & 1:
            return ('Набір має лежати за парною адресою.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        for q in ptrs:
            app.rom[q:q + 4] = target.to_bytes(4, 'big')
        return len(ptrs)

    def reprobe(self, app, e):
        x = sc_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'tcsc', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sc_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'tcsc', entry[4]]] if x else []

def detect(rom, platform):
    if platform == 'md':
        return bytes(rom).find(_SC_SIG, 0, min(len(rom), 0x40000)) >= 0
    return platform == 'snes' and (_TC_SIG.search(bytes(rom)) is not None or bytes(rom).find(_KN_DEC, 0, 0x20200) >= 0)


def scan_tables(rom, platform):
    if platform == 'md':
        return sc_scan(rom)
    if platform != 'snes':
        return []
    return tc_scan(rom) + kn_scan(rom)


def unpack(rom, e):
    if e[3] == 'tcsc':
        return sc_decode(rom, e[0])
    if e[3] == 'tckn':
        return kn_decode(rom, e[0])
    m = e[4]
    return tc_decode(rom, m['bank'], (e[0] - snes_copier_header(rom)) & 0x7FFF | 0x8000, m['base'])


def pack(data, kind, meta):
    if kind == 'tcsc':
        return sc_encode(data)
    if kind == 'tckn':
        nn = (meta or {}).get('n')
        if nn is not None and len(data) != nn:
            raise ValueError('Розмір має бути рівно %d байтів (стільки чекає гра).' % nn)
        return kn_encode(data, (meta or {}).get('base', 3))
    return tc_encode(data, (meta or {}).get('dict', b''))


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'tcsc':
        x = sc_decode(rom, off)
        return (len(x[0]), x[1]) if x else None
    return None


BEHAVIORS = {'tcdd': TechnosFmt, 'tckn': KunioFmt, 'tcsc': SoccerFmt}
