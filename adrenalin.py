# -*- coding: utf-8 -*-
"""Плагін Rozpack. Adrenalin Entertainment: LZSS у бітовому потоці (Doom Troopers, Mega Drive) і LZSS
з байтом прапорців (Doom Troopers, SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Adrenalin Entertainment'
PLATFORMS = ('md', 'snes')
ORDER = 70
FORMATS = {'adrlz': 'Adrenalin LZSS',
           'adslz': 'Adrenalin LZSS з байтом прапорців (Doom Troopers, SNES; лише на місці)'}


# =====================================================================
#  Неперервний бітовий потік, біти від старшого, без заголовка:
#    1 + 8 біт — байт як є;
#    0 + 12 біт v + 4 біти L — копія L+2 байт (2–17) з позиції v-1 кільця 4 КБ (запис з 0);
#    0 + 12 нульових біт — кінець (4 біти довжини гра лише «підглядає» з наступного байта).
#  Розпаковувач у ROM — 0x566F4; блоки вказано 32-бітними адресами в таблицях рівнів.
#  Кільце перед розпаковкою не очищується — справжні блоки читають лише вже записане.
# =====================================================================
_ADR_SIG = bytes.fromhex('70002200260 02a00383c1000740710180500 6722'.replace(' ', ''))


def adr_decompress(rom, off, max_out=0x10000, strict=True):
    """(дані, довжина_стисненого) або None."""
    n = len(rom) * 8
    p = off * 8
    ring = bytearray(0x1000)
    wr = bytearray(0x1000)
    w = 0
    out = bytearray()

    def bits(k):
        nonlocal p
        if p + k > n:
            raise IndexError
        v = 0
        for _ in range(k):
            v = (v << 1) | ((rom[p >> 3] >> (7 - (p & 7))) & 1)
            p += 1
        return v
    try:
        while True:
            if bits(1):
                c = bits(8)
                out.append(c)
                ring[w] = c
                wr[w] = 1
                w = (w + 1) & 0xFFF
            else:
                v = bits(12)
                if v == 0:
                    break
                q = v - 1
                for _ in range(bits(4) + 2):
                    if strict and not wr[q]:
                        return None
                    c = ring[q]
                    q = (q + 1) & 0xFFF
                    out.append(c)
                    ring[w] = c
                    wr[w] = 1
                    w = (w + 1) & 0xFFF
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    if not out:
        return None
    return bytes(out), (p + 7) // 8 - off


def adr_compress(data):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    bl = [0] * n
    bd = [0] * n
    heads = {}
    prev = [-1] * n
    for i in range(n):
        if i + 2 <= n:
            key = data[i:i + 2]
            s = heads.get(key, -1)
            prev[i] = s
            heads[key] = i
            lim = min(17, n - i)
            tries = 0
            while s >= 0 and i - s <= 0xFFF and tries < 1024:
                if (s & 0xFFF) != 0xFFF:              # позицію $FFF закодувати не можна (v = 0 — кінець)
                    top = bl[i]
                    if top < lim and (top < 2 or data[s + top] == data[i + top]):
                        L = 0
                        while L < lim and data[s + L] == data[i + L]:
                            L += 1
                        if L > top:
                            bl[i], bd[i] = L, i - s
                            if L == lim:
                                break
                s = prev[s]
                tries += 1
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(2, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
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
        L = how[i]
        if L == 1:
            put(1, 1)
            put(data[i], 8)
        else:
            pos = (i - bd[i]) & 0xFFF
            put(0, 1)
            put(pos + 1, 12)
            put(L - 2, 4)
        i += L
    put(0, 13)                       # кінець; 4 біти довжини гра лише підглядає з наступного байта
    if nb:
        put(0, 8 - nb)
    return bytes(out)               # розпаковувач читає побайтно — вирівнювання не потрібне


def adr_scan(rom):
    n = len(rom)
    if rom.find(_ADR_SIG) < 0:
        return []
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w for w in a if 0x200 <= w < n and not w & 1)
    res = []
    for o in sorted(cand):
        r = adr_decompress(rom, o)
        if r and len(r[0]) >= 64 and r[1] <= len(r[0]) * 9 // 8 + 16:
            res.append([o, len(r[0]), r[1], 'adrlz', None])
    out = []
    end = -1
    for e in res:
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


# =====================================================================
#  Doom Troopers (SNES, LoROM): інший формат — LZSS з байтом прапорців (молодший біт першим):
#    1 — байт як є; 0 — два байти b0 b1: відстань назад b0 | (b1 >> 4) << 8 (1–4095),
#        довжина (b1 & 15) + 3; відстань 0 — кінець.
#  Розпаковувач у банку $80 (вказівник лише 16-бітний, тож блок не перетинає банк 32 КБ).
#  Адреси — у коді (ldx #адр / stx $52 / lda #банк / sta $54) і в таблицях рівнів (3 байти), але
#  ті таблиці мають різну будову, тож вставка — лише на місці.
# =====================================================================
_ADS_SIG = bytes.fromhex('b7528567e652d002e653a2080046679012b752')
_ADS_IMM = _re.compile(rb'\xa2(..)\x86\x52\xa9(.)\x85\x54', _re.S)


def ads_decode(r, p, maxo=0x10000):
    q = p
    out = bytearray()
    try:
        while True:
            f = r[q]
            q += 1
            for _ in range(8):
                if f & 1:
                    out.append(r[q])
                    q += 1
                else:
                    b0, b1 = r[q], r[q + 1]
                    q += 2
                    d = b0 | (b1 >> 4) << 8
                    if not d:
                        return bytes(out), q - p
                    if d > len(out):
                        return None
                    s = len(out) - d
                    for i in range((b1 & 15) + 3):
                        out.append(out[s + i])
                if len(out) > maxo:
                    return None
                f >>= 1
    except IndexError:
        return None


def ads_encode(data):
    d = bytes(data)
    n = len(d)
    ML = [0] * n
    MD = [0] * n
    head = {}
    for i in range(n - 2):
        k = d[i:i + 3]
        lst = head.get(k)
        if lst:
            best = 0
            bd = 0
            lim = min(18, n - i)
            for t in range(len(lst) - 1, max(-1, len(lst) - 2049), -1):
                j = lst[t]
                if i - j > 4095:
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
        else:
            head[k] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        b = 1
        for ln in range(3, ML[i] + 1):
            v = 17 + cost[i + ln]
            if v < c:
                c, b = v, ln
        cost[i], ch[i] = c, b
    out = bytearray()
    fpos = -1
    nb = 8

    def item(bit, payload):
        nonlocal fpos, nb
        if nb == 8:
            fpos = len(out)
            out.append(0)
            nb = 0
        if bit:
            out[fpos] |= 1 << nb
        nb += 1
        out.extend(payload)

    i = 0
    while i < n:
        ln = ch[i]
        if ln == 1:
            item(1, d[i:i + 1])
        else:
            dist = MD[i]
            item(0, bytes((dist & 0xFF, (dist >> 8) << 4 | (ln - 3))))
        i += ln
    item(0, b'\x00\x00')
    return bytes(out)


def ads_scan(rom):
    r = bytes(rom)
    if r.find(_ADS_SIG) < 0:
        return []
    n = len(r)
    cand = set()
    for i in range(min(n, 0x18000) - 3):         # таблиці й код — у банках $80–$82
        b = r[i + 2]
        a = r[i] | r[i + 1] << 8
        if 0x80 <= b < 0xC0 and a >= 0x8000:
            cand.add(((b & 0x7F) << 15) | (a & 0x7FFF))
    for m in _ADS_IMM.finditer(r):
        a = m.group(1)[0] | m.group(1)[1] << 8
        b = m.group(2)[0]
        if a >= 0x8000 and b >= 0x80:
            cand.add(((b & 0x7F) << 15) | (a & 0x7FFF))
    ok = []
    for p in cand:
        if p >= n:
            continue
        x = ads_decode(r, p)
        if x and len(x[0]) >= 128 and (p & 0x7FFF) + x[1] <= 0x8000:
            ok.append((p, len(x[0]), x[1]))
    ok.sort(key=lambda t: -t[2])
    keep = []
    for p, ln, cl in ok:
        if any(not (p + cl <= a or p >= a + c) for a, _l, c in keep):
            continue
        keep.append((p, ln, cl))
    return [[p, ln, cl, 'adslz', {'cl': cl}] for p, ln, cl in sorted(keep)]


class AdsFmt(Fmt):
    """Doom Troopers (SNES): лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def pack_for(self, rom, e, data):
        return ads_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Адреси цих блоків лежать у таблицях різної будови, тож блок можна замінити лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Цей блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за місце оригінального блоку, а '
                    'перенести його не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'snes':
        return bytes(rom).find(_ADS_SIG) >= 0
    return platform == 'md' and rom.find(_ADR_SIG) >= 0


def scan_tables(rom, platform):
    if platform == 'snes':
        return ads_scan(rom)
    return adr_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'adslz':
        return ads_decode(bytes(rom), e[0])
    return adr_decompress(rom, e[0], strict=False)


def pack(data, kind, meta):
    if kind == 'adslz':
        return ads_encode(data)
    return adr_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'adslz':
        r = ads_decode(bytes(rom), off, max_size)
        return (len(r[0]), r[1]) if r else None
    r = adr_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'adrlz': MDGameBigFmt, 'adslz': AdsFmt}
