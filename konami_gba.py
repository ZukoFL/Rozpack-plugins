"""Плагін Rozpack. Konami (GBA): LZ77 із вкладеним заголовком (Castlevania: Aria of Sorrow).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Konami GBA: Castlevania (Aria of Sorrow, Circle of the Moon)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'kglz': 'Konami GBA: LZ77 із вкладеним заголовком'}

# =====================================================================
#  Звичайний LZ77 BIOS (тип $10), але розпаковані дані починаються з чотирьох байтів
#  [00][повний розмір, 24 біти] — далі графіка, карти тощо. Через ці 4 байти розмір не кратний 32,
#  і стандартний фільтр сканування такі блоки відкидає; плагін показує дані без заголовка
#  (тайли стають рівно) і при вставці додає його назад. Вказівники — звичайні 32-бітні.
# =====================================================================


def _lz10(r, o, maxout=0x40000):
    if o + 4 > len(r) or r[o] != 0x10:
        return None
    n = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
    if n < 8 or n > maxout:
        return None
    p = o + 4
    out = bytearray()
    try:
        while len(out) < n:
            f = r[p]
            p += 1
            for _ in range(8):
                if len(out) >= n:
                    break
                if f & 0x80:
                    b1, b2 = r[p], r[p + 1]
                    p += 2
                    d = ((b1 & 15) << 8 | b2) + 1
                    if d > len(out):
                        return None
                    for _k in range((b1 >> 4) + 3):
                        out.append(out[-d])
                else:
                    out.append(r[p])
                    p += 1
                f = (f << 1) & 0xFF
    except IndexError:
        return None
    return bytes(out[:n]), (p - o + 3) & ~3     # потік вирівняно на 4 байти (як пише й пакувальник)


_CV_TITLES = (b'DRACULA AGB1', b'DRACULA AGB2', b'CASTLEVANIA1', b'CASTLEVANIA2')


def _inner_ok(d):
    return len(d) > 4 and d[0] == 0 and (d[1] | d[2] << 8 | d[3] << 16) == len(d)


# Mega Man Battle Network 2–6: ці блоки бере capcom.py (вказівники зі старшим бітом)
_BN_CODES = (b'AE2', b'A6B', b'A3X', b'B4W', b'B4B', b'BRB', b'BRK', b'BR5', b'BR6')


def kg_scan(rom):
    r = bytes(rom)
    n = len(r)
    if bytes(r[0xAC:0xAF]) in _BN_CODES:
        return []
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    base = 0x08000000
    offs = sorted({w - base for w in a if base <= w < base + n and not w & 3})
    out = []
    for o in offs:
        if r[o] != 0x10:
            continue
        sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
        if sz % 32 == 0 or sz < 8:
            continue
        x = _lz10(r, o)
        if not x or not _inner_ok(x[0]):
            continue
        out.append([o, len(x[0]) - 4, x[1], 'kglz', None])
    if len(out) < 4:
        out = []
    if r[0xA0:0xAC] in _CV_TITLES:
        # Castlevania: карти екранів — звичайний LZ77, розмір парний, але не кратний 32,
        # тож стандартний фільтр їх відкидає; додаємо ті, на які є вказівник
        have = {e[0] for e in out}
        for o in offs:
            if o in have or r[o] != 0x10:
                continue
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if sz % 32 == 0 or sz % 2 or sz < 64:
                continue
            x = _lz10(r, o)
            if not x or _inner_ok(x[0]):
                continue
            b = bios_probe(r, o, 0x40000, strict=True)
            if not b or b[2] != 'lz77':
                continue
            out.append([o, b[0], b[1], 'lz77', None])
        out.sort(key=lambda e: e[0])
    return out


class KGFmt(Fmt):
    pass


def detect(rom, platform):
    return platform == 'gba'


def scan_tables(rom, platform):
    return kg_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = _lz10(rom, e[0])
    if not x or not _inner_ok(x[0]):
        return None
    return x[0][4:], x[1]


def pack(data, kind, meta):
    data = bytes(data)
    n = len(data) + 4
    if n > 0xFFFFFF:
        raise ValueError('Блок задовгий.')
    return compress(bytes((0, n & 0xFF, n >> 8 & 0xFF, n >> 16)) + data, True)


def probe_block(rom, off, kind, max_size, strict):
    x = _lz10(rom, off)
    if not x or not _inner_ok(x[0]):
        return None
    return len(x[0]) - 4, x[1]


BEHAVIORS = {'kglz': KGFmt}
