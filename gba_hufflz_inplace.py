"""Плагін Rozpack. GBA: LZ77 і Huffman поверх LZ77 без вказівників, лише заміна на місці
(Tactics Ogre: The Knight of Lodis, Star Wars Episode III: Revenge of the Sith,
Splinter Cell, Splinter Cell: Pandora Tomorrow).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: LZ77 і Huffman+LZ77 без вказівників, заміна на місці (Tactics Ogre, Star Wars Ep. III, Splinter Cell 1–2)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'tolz': 'LZ77 без вказівника (лише заміна на місці)',
           'tohl': 'Huffman поверх LZ77 (лише заміна на місці)'}

# =====================================================================
#  Графіка — LZ77 BIOS і Huffman BIOS (4 або 8 біт), усередині якого ще LZ77: гра спершу
#  розпаковує Huffman у буфер, а потім LZ77 з буфера (тайли й карти полів бою, фони, заставки).
#  Прямих вказівників на початок блоку немає: гра бере їх із записів карт (зсув від бази банку,
#  невирівняний) та з таблиць, де вказівник стоїть на 4 байти раніше (на мітку FFFF).
#  Стандартний пошук не знаходить жодного блоку. Плагін шукає їх перебором (суворо перевірений
#  LZ77; Huffman — лише якщо всередині чисто розпаковується LZ77 рівно на всю довжину) і дає
#  заміну на місці: новий стиснений блок має вміститися в місце старого.
#  Розпаковані дані 'tohl' — уже після обох кроків (готова графіка); пакування — LZ77, потім
#  Huffman з тією самою розрядністю, що й в оригіналі.
#  Star Wars Episode III: Revenge of the Sith — те саме: Huffman (4 біт) поверх LZ77 — тайли й карти
#  рівнів, фони (685 блоків, на них указують лише зсуви в ресурсах рівнів), і окремі LZ77 — спрайти й
#  повноекранні картинки (розмір кратний 32). Розміри всередині Huffman тут бувають не кратні 32.
#  Splinter Cell: Pandora Tomorrow (той самий рушій Ubisoft) — 844 Huffman+LZ77 і 44 LZ77.
#  Splinter Cell (перша частина) — лише LZ77 без Huffman, будь-якого розміру (тайли й карти рівнів, спрайти);
#  випадкові збіги відсіює вирівнювання: після кожного справжнього потоку до межі 4 байтів — нулі.
# =====================================================================

# код гри → (внутрішній LZ77 у Huffman суворий, фільтр окремих LZ77)
_GAMES = {}
for _c in (b'ATOE', b'ATOP', b'ATOJ'):
    _GAMES[_c] = (True, 'to')
for _c in (b'BE3E', b'BE3P', b'BE3J', b'BE3D', b'BE3F', b'BE3S', b'BE3I',     # Star Wars Ep. III
           b'BSLE', b'BSLP', b'BSLJ', b'BSLD', b'BSLF', b'BSLS', b'BSLI'):    # Splinter Cell: Pandora Tomorrow
    _GAMES[_c] = (False, 'sw')
for _c in (b'AO4E', b'AO4P', b'AO4J', b'AO4D', b'AO4F', b'AO4S', b'AO4I'):    # Splinter Cell
    _GAMES[_c] = (False, 'sc')


def _cfg(rom):
    return _GAMES.get(bytes(rom[0xAC:0xB0]), (True, 'to'))


def _lzdec(b, o=0):
    d = decompress(b, o)
    return bytes(d[0] if isinstance(d, tuple) else d)


def _hl(r, o, strict=True):
    """Huffman+LZ77 → (готові дані, стиснений розмір Huffman) або None."""
    if r[o] not in (0x24, 0x28):
        return None
    sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
    if not 32 <= sz <= 0x40000:
        return None
    x = huff_decompress(r, o, 0x40000, False)
    if not x or x[1] is None or len(x[0]) < sz:
        return None
    h = bytes(x[0][:sz])
    if h[0] != 0x10:
        return None
    q = bios_probe(h + b'\0' * 16, 0, 0x80000, strict)
    if not q or q[2] != 'lz77' or not q[1] <= sz <= q[1] + 3:
        return None
    return _lzdec(h + b'\0' * 16)[:q[0]], x[1]


def _lz_ok(p, flt, r=None, o=0):
    if flt == 'sc':
        # будь-який розмір, але вирівнювання після потоку — лише нулі (у грі так усюди)
        e = (p[1] + 3) & ~3
        return 16 <= p[1] <= p[0] and 64 <= p[0] <= 0xC000 and not any(r[o + p[1]:o + e])
    if flt == 'sw':
        return p[1] >= 16 and not p[0] % 32 and 64 <= p[0] <= 0xC000 and p[1] <= p[0]
    # відсіюємо випадкові збіги (звук тощо): розмір кратний 4, не більше 32 КБ,
    # і стиснене не довше за розпаковане
    return p[1] >= 16 and not p[0] % 4 and 128 <= p[0] <= 0x8000 and p[1] <= p[0]


def to_scan(rom):
    strict, flt = _cfg(rom)
    r = bytes(rom)
    n = len(r)
    ptr = set()
    if flt in ('sw', 'sc'):             # блоки з прямим вказівником знаходить ядро (їх можна переносити)
        a = array('I')
        a.frombytes(r[:n & ~3])
        if sys.byteorder == 'big':
            a.byteswap()
        ptr = {w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n}
    out = []
    o = 0
    while o < n - 8:
        b = r[o]
        if b in (0x10, 0x24, 0x28):
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if 32 <= sz <= 0x40000:
                if b == 0x10:
                    p = bios_probe(r, o, 0x40000, strict=flt != 'sc')
                    if p and p[2] == 'lz77' and _lz_ok(p, flt, r, o) and o not in ptr:
                        cl = (p[1] + 3) & ~3
                        if o + cl > n or any(x not in (0, 0xFF) for x in r[o + p[1]:o + cl]):
                            cl = p[1]
                        out.append([o, p[0], cl, 'tolz', {'vs': not _has_d1(r, o)}])
                        o += (cl + 3) & ~3          # далі — лише вирівняні адреси
                        continue
                else:
                    x = _hl(r, o, strict)
                    if x:
                        h = bytes(huff_decompress(r, o, 0x40000, False)[0][:sz])
                        out.append([o, len(x[0]), x[1], 'tohl', {'bits': 8 if b == 0x28 else 4,
                                                                  'vs': not _has_d1(h, 0)}])
                        o += (x[1] + 3) & ~3
                        continue
        o += 4
    return out


def _has_d1(r, a):
    n = r[a + 1] | r[a + 2] << 8 | r[a + 3] << 16
    p = a + 4
    o = 0
    while o < n and p + 1 < len(r):
        f = r[p]
        p += 1
        for k in range(8):
            if o >= n:
                break
            if f & (0x80 >> k):
                x = r[p] << 8 | r[p + 1]
                p += 2
                if not x & 0xFFF:
                    return True
                o += (x >> 12) + 3
            else:
                p += 1
                o += 1
    return False


class TOFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'на блок указують лише зсуви в записах і таблицях гри, а не вказівники'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _GAMES


def scan_tables(rom, platform):
    return to_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = bytes(rom[e[0]:e[0] + 0x48000])
    if e[3] == 'tohl':
        x = _hl(r, 0, _cfg(rom)[0])
        return (x[0], max(x[1], e[2])) if x else None
    p = bios_probe(r, 0, 0x40000, strict=False)
    if not p or p[2] != 'lz77':
        return None
    return _lzdec(r)[:p[0]], max(p[1], e[2])


def pack(data, kind, meta):
    data = bytes(data)
    m = meta or {}
    vs = m.get('vs', True)
    if kind == 'tohl':
        bits = m.get('bits', 8)
        best = None
        for v in ((True,) if vs else (False, True)):
            z = huff_compress(compress(data, v), bits)
            if best is None or len(z) < len(best):
                best = z
        return best
    return compress(data, vs)


def probe_block(rom, off, kind, max_size, strict):
    e = [off, 0, 0, kind, None]
    x = unpack(rom, e)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'tolz': TOFmt, 'tohl': TOFmt}
