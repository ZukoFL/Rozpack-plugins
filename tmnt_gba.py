"""Плагін Rozpack. Konami: Teenage Mutant Ninja Turtles (GBA, 2003).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Konami: TMNT (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {}

# =====================================================================
#  Тайли — звичайний LZ77 BIOS, Rozpack їх знаходить сам. Карти екранів (фони рівнів, меню)
#  теж LZ77, але розпаковані дані мають заголовок [ширина 16][висота 16] і далі ширина×висота
#  клітинок по 2 байти: 4 + 30×20×2 = 1204, 4 + 32×32×2 = 2052 тощо — розмір не кратний 32,
#  і стандартний фільтр сканування їх відкидає. Плагін додає такі блоки, якщо на них є вказівник,
#  вони чисто розпаковуються і розмір збігається із заголовком. Формат — звичайний 'lz77',
#  тож вставка й перенесення працюють як для решти LZ77 (заголовок карти лишається в даних).
# =====================================================================
_TM_TITLES = (b'TMNT GBA    ',)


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
    return bytes(out[:n]), p - o


def tm_scan(rom):
    r = bytes(rom)
    n = len(r)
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
        if sz % 32 == 0 or sz % 2 or sz < 68:
            continue
        x = _lz10(r, o)
        if not x:
            continue
        d = x[0]
        w = d[0] | d[1] << 8
        h = d[2] | d[3] << 8
        if not (1 <= w <= 128 and 1 <= h <= 128 and 4 + w * h * 2 == len(d)):
            continue
        b = bios_probe(r, o, 0x40000, strict=False)
        if not b or b[2] != 'lz77':
            continue
        out.append([o, b[0], b[1], 'lz77', None])
    return out


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xAC]) in _TM_TITLES


def scan_tables(rom, platform):
    return tm_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return None


def pack(data, kind, meta):
    raise ValueError('Цей плагін не має власних форматів.')
