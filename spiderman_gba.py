"""Плагін Rozpack. GBA: Spider-Man (2002) і Spider-Man: Mysterio's Menace — LZ77 із заголовком перед потоком.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "GBA: Spider-Man, Spider-Man: Mysterio's Menace (LZ77 із заголовком)"
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'smhdr': 'Spider-Man: нестиснений заголовок (палітра або розміри карти) + LZ77'}

# =====================================================================
#  В обох іграх (Vicarious Visions / Activision) вказівник веде не на потік LZ77 BIOS, а на
#  нестиснений заголовок перед ним, тому ядро таких блоків не бачить.
#  Spider-Man: Mysterio's Menace — повноекранні картинки 240×160 8bpp (заставки, комікс-вставки, меню):
#    [палітра 256 кольорів, 512 байтів][LZ77 на 38 400 байтів]; гра розпаковує прямо у VRAM.
#  Spider-Man (2002) — карти рівнів: [u16 ширина][u16 висота][LZ77]; розпаковано ширина×висота×2
#    (карта тайлів) або ширина×висота (карта зіткнень); гра розпаковує у WRAM.
#  Плагін показує розпаковані дані. При вставці заголовок береться з ROM як є (палітру чи розміри можна
#  правити окремо як нестиснені дані) і ставиться перед новим потоком; блок можна переносити —
#  вказівник на заголовок переписується.
# =====================================================================

_MM = (b'ASEE', b'ASEP', b'ASEJ')       # Mysterio's Menace
_SM = (b'AKXE', b'AKXP', b'AKXJ', b'AKXD', b'AKXF', b'AKXS', b'AKXI')   # Spider-Man (2002)


def _game(rom):
    c = bytes(rom[0xAC:0xB0])
    return 'mm' if c in _MM else 'sm' if c in _SM else None


def sm_scan(rom):
    g = _game(rom)
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    hl = 0x200 if g == 'mm' else 4
    out = []
    for t in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if t + hl + 4 > n or r[t + hl] != 0x10:
            continue
        p = bios_probe(r, t + hl, 0x40000, g == 'mm')
        if not p or p[2] != 'lz77':
            continue
        if g == 'mm':
            if p[0] != 240 * 160:
                continue
        else:
            w, h = struct.unpack_from('<HH', r, t)
            if not w or not h or p[0] not in (w * h, w * h * 2):
                continue
        cl = hl + p[1]
        e = (cl + 3) & ~3
        if t + e <= n and not any(r[t + cl:t + e]):
            cl = e
        out.append([t, p[0], cl, 'smhdr', {'hl': hl, 'vs': g == 'mm', 'hdr': r[t:t + hl].hex()}])
    return out


def _blob(hdr, data, meta):
    return bytes(hdr) + compress(bytes(data), (meta or {}).get('vs', True))


class SMFmt(Fmt):

    def _hdr(self, rom, e):
        return bytes(rom[e[0]:e[0] + (e[4] or {}).get('hl', 4)])

    def blob(self, dlg, d, comp):
        return _blob(self._hdr(dlg.app.rom, dlg.entry), d, dlg.entry[4])

    def pack_for(self, rom, e, data):
        return _blob(self._hdr(rom, e), data, e[4])


def detect(rom, platform):
    return platform == 'gba' and _game(rom) is not None


def scan_tables(rom, platform):
    return sm_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    hl = (e[4] or {}).get('hl', 0x200 if _game(rom) == 'mm' else 4)
    r = bytes(rom[e[0]:e[0] + hl + 0x48000])
    p = bios_probe(r, hl, 0x40000, False)
    if not p or p[2] != 'lz77':
        return None
    d = decompress(r, hl)
    d = d[0] if isinstance(d, tuple) else d
    return bytes(d[:p[0]]), max(hl + p[1], e[2])


def pack(data, kind, meta):
    # у вікні вставки заголовок бере SMFmt.blob із поточного ROM; тут — збережений під час пошуку
    return _blob(bytes.fromhex((meta or {}).get('hdr', '')), data, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'smhdr': SMFmt}
