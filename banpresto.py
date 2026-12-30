# -*- coding: utf-8 -*-
"""Плагін Rozpack. Banpresto (SNES): The Great Battle IV — LZSS з кільцевим буфером 2 КБ і тайловий кодек.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Banpresto (SNES): The Great Battle IV'
PLATFORMS = ('snes',)
ORDER = 66
FORMATS = {'bplz': 'Banpresto LZSS (кільце 2 КБ, Great Battle IV)',
           'bpbt': 'Banpresto: тайли з маскою й XOR-різницями (Great Battle IV)'}

# =====================================================================
#  Блок: [$20][u16 довжина потоку без заголовка], далі байт-прапорці (молодший біт першим):
#  1 — байт як є; 0 — 2 байти: позиція в кільці = слово & $7FF, довжина = (другий байт >> 3) + 3.
#  Кільце 2 КБ спершу заповнене нулями, запис починається з $7DE. Розпаковувач — $AF:84B0.
#  Посилання на блоки — у сценаріях гри (24-бітні адреси серед команд), тому блоки замінюються
#  лише на місці. Плагін бере блоки, на які є адреса в ромі, з розміром, кратним 32 (графіка).
# =====================================================================
_SIG = bytes.fromhex('a9008f00287ea00128a907eba9fe547e7e')


def bp_dec(r, o, maxout=0x10000):
    if o + 4 > len(r) or r[o] != 0x20:
        return None
    end = o + 3 + (r[o + 1] | r[o + 2] << 8)
    if end > len(r):
        return None
    ring = bytearray(0x800)
    rp = 0x7DE
    out = bytearray()
    q = o + 3
    fl = nb = 0
    while q < end:
        if nb == 0:
            fl = r[q]
            q += 1
            nb = 8
            if q >= end:
                break
        bit = fl & 1
        fl >>= 1
        nb -= 1
        if bit:
            b = r[q]
            q += 1
            ring[rp] = b
            out.append(b)
            rp = (rp + 1) & 0x7FF
        else:
            if q + 2 > end:
                return None
            ofs = (r[q] | r[q + 1] << 8) & 0x7FF
            L = (r[q + 1] >> 3) + 3
            q += 2
            for k in range(L):
                b = ring[(ofs + k) & 0x7FF]
                ring[rp] = b
                out.append(b)
                rp = (rp + 1) & 0x7FF
        if len(out) > maxout:
            return None
    return bytes(out), end - o


def bp_enc(data):
    d = bytes(data)
    n = len(d)
    Z = 0x800
    v = bytes(Z) + d                    # кільце на початку — нулі
    heads = {}
    cand = [None] * n
    for i in range(0, Z + n - 2):
        k = v[i:i + 3]
        lst = heads.get(k)
        if lst is None:
            lst = heads[k] = []
        if i >= Z:
            cand[i - Z] = (lst, len(lst))
        lst.append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]
        h = None
        c = cand[i]
        if c and i + 2 < n:
            lst, ln = c
            iv = Z + i
            lim = min(34, n - i)
            bl = 0
            bs = 0
            for k in range(ln - 1, max(-1, ln - 1025), -1):
                s = lst[k]
                if iv - s > 0x800:
                    break
                L = 3
                while L < lim and v[s + L] == v[iv + L]:
                    L += 1
                if L > bl:
                    bl, bs = L, s
                    if L == lim:
                        break
            for m in range(3, bl + 1):
                cc = 17 + cost[i + m]
                if cc < best:
                    best, h = cc, (m, bs)
        cost[i] = best
        how[i] = h
    out = bytearray()
    i = 0
    flags_pos = -1
    nb = 8
    while i < n:
        if nb == 8:
            flags_pos = len(out)
            out.append(0)
            nb = 0
        h = how[i]
        if h is None:
            out[flags_pos] |= 1 << nb
            out.append(d[i])
            i += 1
        else:
            m, s = h
            pos = (s - Z + 0x7DE) & 0x7FF
            out += bytes((pos & 255, (pos >> 8) | (m - 3) << 3))
            i += m
        nb += 1
    if len(out) > 0xFFFF:
        raise ValueError('Блок завеликий для формату.')
    return bytes((0x20, len(out) & 255, len(out) >> 8)) + bytes(out)


def _bp_len_ok(r, o):
    """Швидка перевірка без розпакування: довжина виводу кратна 32 і не більша за 64 КБ."""
    end = o + 3 + (r[o + 1] | r[o + 2] << 8)
    if end > len(r):
        return False
    q = o + 3
    tot = 0
    while q < end:
        fl = r[q]
        q += 1
        for _ in range(8):
            if q >= end:
                break
            if fl & 1:
                q += 1
                tot += 1
            else:
                if q + 2 > end:
                    return False
                tot += (r[q + 1] >> 3) + 3
                q += 2
            fl >>= 1
        if tot > 0x10000:
            return False
    return tot >= 32 and tot % 32 == 0


def bp_scan(rom):
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    found = set()
    n = len(r)
    for m in _re.finditer(rb'(?=[\x00-\xff][\x80-\xff][\x80-\xff])', r):
        i = m.start()
        o = (r[i + 2] & 0x7f) * 0x8000 + ((r[i] | r[i + 1] << 8) & 0x7fff)
        if o + 4 < n and r[o] == 0x20:
            found.add(o)
    out = []
    for o in sorted(found):
        if not _bp_len_ok(r, o):
            continue
        x = bp_dec(r, o)
        if not x or len(x[0]) < 32 or len(x[0]) % 32:
            continue
        out.append([o, len(x[0]), x[1], 'bplz', {'n': len(x[0])}])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class BpFmt(Fmt):
    """Блок LZSS: посилання — у сценаріях гри, тож лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків записані в сценаріях гри'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в сценаріях гри, тож блок можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Блок можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = bp_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])      # дані не змінено — лишаємо оригінальний потік
        return pack(data, 'bplz', e[4])

    def reprobe(self, app, e):
        x = bp_dec(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), x[1], 'bplz', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))


# =====================================================================
#  Другий кодек Great Battle IV ($AF:85D8): заголовок [режим][u16 кількість тайлів][u16 зсув бітового
#  потоку]; режим & F — 0/1/2 = 2/4/8 біт на піксель. Далі дані тайлів, за ними бітовий потік кодів
#  (для 2bpp — 1 біт на тайл: 0 → код 2, 1 → код 1; інакше 2 біти, молодші першими). Код 0 — порожній
#  тайл; 1 — маска (2/4/8 байтів, молодший біт першим: 1 — байт є, 0 — нуль) і байти тайла; 2 — те саме,
#  потім кожен рядок площин XOR попередній; 3 — для режиму < $10 тайл як є, інакше маска + кожен байт
#  XOR попередній. Дані тайлів закінчуються рівно там, де починається бітовий потік (сувора перевірка).
#  Адреси — 24-бітні в сценаріях гри; блоки поспіль теж беремо. Лише заміна на місці.
# =====================================================================
_BT_SIG = bytes.fromhex('a50248aba400b900008509c221b90100850ab9030065008506e220640fa505d004a6038618')


def bt_dec(r, o, maxtiles=4096):
    """-> (дані, довжина стисненого, кінець даних тайлів від o) або None."""
    n = len(r)
    if o + 5 > n:
        return None
    m = r[o]
    cnt = r[o + 1] | r[o + 2] << 8
    off = r[o + 3] | r[o + 4] << 8
    md = m & 0x0f
    if md > 2 or m & 0xe0 or cnt == 0 or cnt > maxtiles or off < 5 or o + off >= n:
        return None
    size = (0x10, 0x20, 0x40)[md]
    mlen = (2, 4, 8)[md]
    y = o + 5
    bs = o + off
    ymax = bs
    fld = 0
    out = bytearray()
    for _t in range(cnt):
        if md == 0:
            if fld == 8:
                bs += 1
                fld = 0
            if bs >= n:
                return None
            code = (2, 1)[(r[bs] >> fld) & 1]
        else:
            if fld == 4:
                bs += 1
                fld = 0
            if bs >= n:
                return None
            code = (r[bs] >> (2 * fld)) & 3
        fld += 1
        if code == 0:
            out += bytes(size)
            continue
        if code == 3 and m < 0x10:
            if y + size > ymax:
                return None
            out += r[y:y + size]
            y += size
            continue
        if y + mlen > ymax:
            return None
        mask = int.from_bytes(r[y:y + mlen], 'little')
        y += mlen
        buf = bytearray(size)
        for i in range(size):
            if mask >> i & 1:
                if y >= ymax:
                    return None
                buf[i] = r[y]
                y += 1
        if code == 2:
            for g in range((1, 2, 4)[md]):
                b0 = g * 0x10
                for row in range(7):
                    buf[b0 + 2 * row + 2] ^= buf[b0 + 2 * row]
                    buf[b0 + 2 * row + 3] ^= buf[b0 + 2 * row + 1]
        elif code == 3:
            k = 63 if m & 2 else 31
            for i in range(min(k, size - 1)):
                buf[i + 1] ^= buf[i]
        out += buf
    return bytes(out), bs + 1 - o, y - o


def _bt_ok(r, o):
    x = bt_dec(r, o)
    if x and x[2] == (r[o + 3] | r[o + 4] << 8):
        return x
    return None


def bt_scan(rom, taken=()):
    r = bytes(rom)
    if r.find(_BT_SIG) < 0:
        return []
    n = len(r)
    good = {}
    for m in _re.finditer(rb'(?=[\x00-\xff][\x80-\xff][\x80-\xbf])', r):
        q = m.start()
        o = (r[q + 2] & 0x7f) * 0x8000 + ((r[q] | r[q + 1] << 8) & 0x7fff)
        if o in good or o + 5 > n:
            continue
        if r[o] not in (0, 1, 2, 0x10, 0x11, 0x12):
            continue
        x = _bt_ok(r, o)
        if x and len(x[0]) >= 32:
            good[o] = x
    # блоки поспіль за знайденими
    todo = list(good)
    while todo:
        o = todo.pop()
        e = o + good[o][1]
        if e not in good and e + 5 <= n and r[e] in (0, 1, 2, 0x10, 0x11, 0x12):
            x = _bt_ok(r, e)
            if x and len(x[0]) >= 32:
                good[e] = x
                todo.append(e)
    tk = sorted(taken)
    res = []
    end = -1
    for o in sorted(good):
        x = good[o]
        if o < end or any(a < o + x[1] and o < b for a, b in tk):
            continue
        res.append([o, len(x[0]), x[1], 'bpbt', {'m': r[o]}])
        end = o + x[1]
    return res


def bt_enc(data, m):
    md = m & 0x0f
    size = (0x10, 0x20, 0x40)[md]
    if len(data) % size:
        raise ValueError('розмір даних має бути кратним %d (тайл %d bpp)' % (size, (2, 4, 8)[md]))
    tiles = bytearray()
    codes = []
    for t in range(0, len(data), size):
        tile = bytes(data[t:t + size])
        if not any(tile):
            if md == 0:
                cand = []
            else:
                codes.append(0)
                continue
        cand = []

        def masked(b):
            mask = 0
            body = bytearray()
            for i, v in enumerate(b):
                if v:
                    mask |= 1 << i
                    body.append(v)
            return mask.to_bytes((2, 4, 8)[md], 'little') + bytes(body)
        cand.append((masked(tile), 1))
        rx = bytearray(tile)
        for g in range((1, 2, 4)[md]):
            b0 = g * 0x10
            for row in range(6, -1, -1):
                rx[b0 + 2 * row + 2] ^= tile[b0 + 2 * row]
                rx[b0 + 2 * row + 3] ^= tile[b0 + 2 * row + 1]
        cand.append((masked(bytes(rx)), 2))
        if md:
            if m < 0x10:
                cand.append((tile, 3))
            else:
                bx = bytearray(tile)
                for i in range(size - 1, 0, -1):
                    bx[i] ^= tile[i - 1]
                cand.append((masked(bytes(bx)), 3))
        b, c = min(cand, key=lambda z: len(z[0]))
        tiles += b
        codes.append(c)
    bits = bytearray()
    if md == 0:
        for i in range(0, len(codes), 8):
            v = 0
            for j, c in enumerate(codes[i:i + 8]):
                if c == 1:
                    v |= 1 << j
            bits.append(v)
    else:
        for i in range(0, len(codes), 4):
            v = 0
            for j, c in enumerate(codes[i:i + 4]):
                v |= c << (2 * j)
            bits.append(v)
    off = 5 + len(tiles)
    if off > 0xffff or len(codes) > 0xffff:
        raise ValueError('забагато даних')
    return bytes((m, len(codes) & 0xff, len(codes) >> 8, off & 0xff, off >> 8)) + bytes(tiles) + bytes(bits)


class BtFmt(BpFmt):
    """Тайловий кодек: лише заміна на місці."""

    def pack_for(self, rom, e, data):
        x = _bt_ok(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return bt_enc(data, e[4].get('m', rom[e[0]]))

    def reprobe(self, app, e):
        x = _bt_ok(bytes(app.rom), e[0])
        if not x:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), x[1], 'bpbt', m]


def detect(rom, platform):
    return platform == 'snes' and (bytes(rom).find(_SIG) >= 0 or bytes(rom).find(_BT_SIG) >= 0)


def scan_tables(rom, platform):
    if platform != 'snes':
        return []
    a = bp_scan(rom)
    return a + bt_scan(rom, [(e[0], e[0] + e[2]) for e in a])


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if entry_fmt(e) == 'bpbt':
        x = _bt_ok(bytes(rom), e[0])
        return (x[0], max(x[1], e[2])) if x else None
    x = bp_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    if kind == 'bpbt':
        return bt_enc(data, (meta or {}).get('m', 0x11))
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return bp_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'bplz': BpFmt, 'bpbt': BtFmt}
