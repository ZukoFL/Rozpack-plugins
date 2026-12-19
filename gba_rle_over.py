"""Плагін Rozpack. GBA: RLE BIOS, де остання серія виходить за вказаний розмір (F-Zero: Maximum Velocity).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: RLE із «зайвим» хвостом (F-Zero: Maximum Velocity)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'rlex': 'GBA: RLE BIOS, остання серія довша за розмір у заголовку'}

# =====================================================================
#  Звичайний RLE BIOS (тип $30), але пакувальник гри записав останню серію довшою, ніж треба:
#  потік розпаковується на кілька байтів більше, ніж розмір у заголовку. BIOS просто зупиняється на
#  розмірі, а ядро Rozpack такий блок відкидає як неточний. Плагін приймає блоки з прямим вказівником,
#  у яких «хвіст» від 0 до 4 байтів (0 — щоб після вставки блок знаходився знову), а розмір кратний 32, і показує рівно стільки, скільки в заголовку
#  (суворіші умови відсіюють нестиснені дані, що випадково схожі на RLE).
#  При вставці пакує оптимальним RLE (як і гра, закінчує серією з «хвостом», якщо так коротше);
#  блок можна переносити — вказівники звичайні.
#  F-Zero: Maximum Velocity — кадри машин (обертання) та інші спрайти по 2 КБ (~640 блоків).
# =====================================================================

_CODES = (b'AFZE', b'AFZP', b'AFZJ')


def _rle(r, o, maxout=0x40000):
    """→ (дані рівно за заголовком, стиснений розмір, на скільки потік довший) або None."""
    n = len(r)
    if o + 4 > n or r[o] != 0x30:
        return None
    size = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
    if not 16 <= size <= maxout:
        return None
    p = o + 4
    out = bytearray()
    while len(out) < size:
        if p >= n:
            return None
        f = r[p]
        p += 1
        if f & 0x80:
            if p >= n:
                return None
            out += bytes((r[p],)) * ((f & 0x7F) + 3)
            p += 1
        else:
            k = (f & 0x7F) + 1
            if p + k > n:
                return None
            out += r[p:p + k]
            p += k
    return bytes(out[:size]), p - o, len(out) - size


def ro_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    for o in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if r[o] != 0x30:
            continue
        x = _rle(r, o)
        if x and 0 <= x[2] <= 4 and not len(x[0]) % 32:   # «хвіст» 0–4 байти, розмір кратний 32
            out.append([o, len(x[0]), x[1], 'rlex', None])
    return out


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return ro_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = _rle(bytes(rom[e[0]:e[0] + 0x48000]), 0)
    return (x[0], max(x[1], e[2])) if x else None


def _rle_opt(data):
    """Оптимальний RLE BIOS: серія 3–130 однакових байтів — 2 байти, літерали 1–128 — 1 + k."""
    n = len(data)
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if data[i] == data[i + 1]:
            run[i] = run[i + 1] + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * n
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best, how = INF, None
        R = min(run[i], 130)
        for l in range(3, R + 1):
            v = 2 + cost[i + l]
            if v < best:
                best, how = v, ('R', l)
        if i + run[i] == n and run[i] < 3:
            # кінець: 1–2 однакові байти — серією з «хвостом» (так робить і пакувальник гри)
            if 2 < best:
                best, how = 2, ('R', 3)
        for k in range(1, min(128, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < best:
                best, how = v, ('L', k)
        cost[i] = best
        ch[i] = how
    out = bytearray((0x30, n & 255, n >> 8 & 255, n >> 16 & 255))
    i = 0
    while i < n:
        t, l = ch[i]
        if t == 'R':
            out += bytes((0x80 | (l - 3), data[i]))
            l = min(l, n - i)
        else:
            out.append(l - 1)
            out += data[i:i + l]
        i += l
    return bytes(out)


def pack(data, kind, meta):
    a = _rle_opt(bytes(data))
    b = rle_compress(bytes(data))
    return a if len(a) <= len(b) else b


def probe_block(rom, off, kind, max_size, strict):
    x = _rle(bytes(rom[off:off + 0x48000]), 0)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {}
