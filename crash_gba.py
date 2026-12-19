"""Плагін Rozpack. Vicarious Visions: Crash Bandicoot: The Huge Adventure, Crash Bandicoot 2: N-Tranced,
Crash Bandicoot Purple: Ripto's Rampage (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Crash Bandicoot: The Huge Adventure, 2: N-Tranced, Purple (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'crpl': 'Crash GBA: палітра 512 байт + LZ77 (повноекранні зображення)'}

# =====================================================================
#  Графіка — LZ77 BIOS. Стандартний пошук пропускає два види блоків:
#  1) повноекранні зображення (240×160, 8 біт): вказівник веде не на LZ77, а на палітру з 256 кольорів,
#     за якою одразу йде LZ77. Плагін показує їх як 'crpl' (дані LZ77; палітра зберігається
#     й пишеться перед блоком), тож вставка й перенесення переписують вказівник на палітру;
#  2) карти й палітри з розміром, не кратним 32 (напр. 48, 1200) — звичайні 'lz77' з вказівником.
#  У Crash 2 так само стиснені й рівні, екрани та меню (розмір буває й непарним: 8923, 20933…);
#  гра розпаковує їх власним кодом потоком (формат той самий, що в BIOS). Crash Purple — так само.
# =====================================================================
_CR_CODES = (b'ACQE', b'ACQP', b'ACQJ', b'AC8E', b'AC8P', b'AC8J', b'BD4E', b'BD4P', b'BD4J')
_CR_ODD = (b'AC8E', b'AC8P', b'AC8J', b'BD4E', b'BD4P', b'BD4J')   # Crash 2, Purple: розміри бувають непарні


def cr_scan(rom):
    r = bytes(rom)
    odd = r[0xAC:0xB0] in _CR_ODD
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    offs = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3})
    ptrs = set(offs)
    out = []
    for o in offs:
        if r[o] == 0x10:
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if sz % 32 and (odd or not sz % 2) and sz >= 16:
                b = bios_probe(r, o, 0x40000, strict=True)
                if b and b[2] == 'lz77':
                    out.append([o, b[0], b[1], 'lz77', None])
        q = o + 512
        if q + 4 < n and r[q] == 0x10 and q not in ptrs and r[o] != 0x10:
            sz = r[q + 1] | r[q + 2] << 8 | r[q + 3] << 16
            if sz == 240 * 160 or (sz >= 0x1000 and sz % 32 == 0):
                b = bios_probe(r, q, 0x40000, strict=True)
                if b and b[2] == 'lz77':
                    cl = 512 + b[1]
                    e = (cl + 3) & ~3
                    if o + e <= n and not any(r[o + cl:o + e]):
                        cl = e
                    out.append([o, b[0], cl, 'crpl', {'pal': r[o:o + 512].hex(), 'n': b[0]}])
    return out


class CRFmt(Fmt):
    WARN_BIGGER = True


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CR_CODES


def scan_tables(rom, platform):
    return cr_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    q = e[0] + 512
    b = bios_probe(bytes(rom[q:q + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, q)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(512 + b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    pal = bytes.fromhex((meta or {}).get('pal', '00' * 512))
    return pal + compress(bytes(data), True)


def probe_block(rom, off, kind, max_size, strict):
    q = off + 512
    b = bios_probe(bytes(rom[q:q + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], 512 + b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'crpl': CRFmt}
