"""Плагін Rozpack. Konami (GBA): LZ77 із вкладеним заголовком (Castlevania: Aria of Sorrow);
арти карт Yu-Gi-Oh! Ultimate Masters: WCT 2006 (6 біт на піксель).

Також TMNT (GBA) — колишній tmnt_gba.py.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Konami GBA: Castlevania (Aria of Sorrow, Circle of the Moon), Yu-Gi-Oh! WCT 2006, TMNT'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'kglz': 'Konami GBA: LZ77 із вкладеним заголовком',
           'kyg6': 'Konami GBA: арт карти Yu-Gi-Oh! (6 біт на піксель → 8bpp)'}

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


# =====================================================================
#  Yu-Gi-Oh! Ultimate Masters: World Championship Tournament 2006 (BY6E). Арти карт (80×80, 100 тайлів
#  8bpp) лежать щільно: 6 біт на піксель (бітовий потік, молодші біти першими; 6 байтів = 8 пікселів),
#  4800 байтів на арт, поспіль з 0x510640 (арт № = halfword таблиці карт 0x15B5C00, 2331 арт).
#  Гра ($0801D37C) розпаковує арт прямо у VRAM як тайли 8bpp і додає зсув палітри (64 кольори на арт,
#  по 128 байтів з 0x4C76C0). Rozpack показує тайли 8bpp (значення 0–63, режим GBA 8bpp, ширина 10 тайлів);
#  вставка — лише на місце, розмір завжди той самий.
# =====================================================================
_YG6_SIG = bytes.fromhex('32887388b4880194111c60460140101c44462040800001432980120b0321181c084000010243fc201840800102436a80')
_YG6_TAB = 0x15b5c00
_YG6_BASE = 0x510640
_YG6_PAL = 0x4c76c0


def yg6_count(r):
    n = 0
    for i in range(0, 0x4000):
        if _YG6_TAB + 2 * i + 2 > len(r):
            break
        v = r[_YG6_TAB + 2 * i] | r[_YG6_TAB + 2 * i + 1] << 8
        if v == 0xffff:
            break
        n = max(n, v + 1)
    return n


def yg6_scan(rom):
    r = bytes(rom)
    if r[0xac:0xb0] != b'BY6E' or r.find(_YG6_SIG) < 0:
        return []
    n = yg6_count(r)
    res = []
    for i in range(n):
        o = _YG6_BASE + 4800 * i
        if o + 4800 > len(r):
            break
        res.append([o, 6400, 4800, 'kyg6', {'i': i, 'pal': _YG6_PAL + 128 * i}])
    return res


def yg6_unpack(r, o):
    if o + 4800 > len(r):
        return None
    out = bytearray(6400)
    k = 0
    for q in range(o, o + 4800, 6):
        v = int.from_bytes(r[q:q + 6], 'little')
        for j in range(8):
            out[k] = (v >> (6 * j)) & 63
            k += 1
    return bytes(out), 4800


def yg6_pack(data):
    if len(data) != 6400:
        raise ValueError('арт карти — рівно 6400 байтів (100 тайлів 8bpp, 80×80)')
    if max(data) > 63:
        raise ValueError('у арті карти лише 64 кольори: значення пікселів мають бути 0–63 '
                         '(знайдено %d)' % max(data))
    out = bytearray()
    for k in range(0, 6400, 8):
        v = 0
        for j in range(8):
            v |= data[k + j] << (6 * j)
        out += v.to_bytes(6, 'little')
    return bytes(out)


class YG6Fmt(Fmt):
    """Арт карти Yu-Gi-Oh!: лише на місці, завжди 4800 байтів."""

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'арти лежать поспіль за номером, тож арт замінюється лише на місці (розмір не змінюється)'

    def in_place_err(self, dlg):
        return 'арти лежать поспіль за номером карти, тож арт можна лише замінити на місці.'

    def meta_lines(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        if 'i' in m:
            return ['арт № %d: 80×80 (10×10 тайлів 8bpp, кольори 0–63); палітра — 128 байтів за %s'
                    % (m['i'], hx(m['pal']))]
        return None

    def pack_for(self, rom, e, data):
        return yg6_pack(data)


def _kon_detect(rom, platform):
    return platform == 'gba'


def _kon_scan_tables(rom, platform):
    return kg_scan(rom) + yg6_scan(rom) if platform == 'gba' else []


def _kon_scan_full(rom, platform, opt):
    return []


def _kon_unpack(rom, e):
    if entry_fmt(e) == 'kyg6':
        return yg6_unpack(bytes(rom), e[0])
    x = _lz10(rom, e[0])
    if not x or not _inner_ok(x[0]):
        return None
    return x[0][4:], x[1]


def _kon_pack(data, kind, meta):
    if kind == 'kyg6':
        return yg6_pack(bytes(data))
    data = bytes(data)
    n = len(data) + 4
    if n > 0xFFFFFF:
        raise ValueError('Блок задовгий.')
    return compress(bytes((0, n & 0xFF, n >> 8 & 0xFF, n >> 16)) + data, True)


def _kon_probe_block(rom, off, kind, max_size, strict):
    if kind == 'kyg6':
        return (6400, 4800) if off + 4800 <= len(rom) else None
    x = _lz10(rom, off)
    if not x or not _inner_ok(x[0]):
        return None
    return len(x[0]) - 4, x[1]


BEHAVIORS = {'kglz': KGFmt, 'kyg6': YG6Fmt}


# =====================================================================
#  TMNT (GBA) (колишній tmnt_gba.py)
# =====================================================================
# =====================================================================
#  Тайли — звичайний LZ77 BIOS, Rozpack їх знаходить сам. Карти екранів (фони рівнів, меню)
#  теж LZ77, але розпаковані дані мають заголовок [ширина 16][висота 16] і далі ширина×висота
#  клітинок по 2 байти: 4 + 30×20×2 = 1204, 4 + 32×32×2 = 2052 тощо — розмір не кратний 32,
#  і стандартний фільтр сканування їх відкидає. Плагін додає такі блоки, якщо на них є вказівник,
#  вони чисто розпаковуються і розмір збігається із заголовком. Формат — звичайний 'lz77',
#  тож вставка й перенесення працюють як для решти LZ77 (заголовок карти лишається в даних).
# =====================================================================
_TM_TITLES = (b'TMNT GBA    ',)


def _tmnt_lz10(r, o, maxout=0x40000):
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
        x = _tmnt_lz10(r, o)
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


def _tmnt_detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xAC]) in _TM_TITLES


def _tmnt_scan_tables(rom, platform):
    return tm_scan(rom) if _tmnt_detect(rom, platform) else []


def _tmnt_scan_full(rom, platform, opt):
    return []


def _tmnt_unpack(rom, e):
    return None


def _tmnt_pack(data, kind, meta):
    raise ValueError('Цей плагін не має власних форматів.')


# ---- спільний вхід плагіна (TMNT (GBA) (колишній tmnt_gba.py) додано сюди) ----
_TMNT_PLATFORMS = ('gba',)
_TMNT_KINDS = set({})

_TMNT_T_PLATFORMS = PLATFORMS
PLATFORMS = tuple(dict.fromkeys(tuple(PLATFORMS) + tuple(_TMNT_PLATFORMS)))

def detect(rom, platform):
    return (platform in _TMNT_T_PLATFORMS and _kon_detect(rom, platform)) or (platform in _TMNT_PLATFORMS and _tmnt_detect(rom, platform))


def scan_tables(rom, platform):
    out = []
    if platform in _TMNT_T_PLATFORMS and _kon_detect(rom, platform):
        r = _kon_scan_tables(rom, platform)
        out += r or []
    if platform in _TMNT_PLATFORMS and _tmnt_detect(rom, platform):
        r = _tmnt_scan_tables(rom, platform)
        out += r or []
    return out


def scan_full(rom, platform, opt):
    out = []
    if platform in _TMNT_T_PLATFORMS and _kon_detect(rom, platform):
        r = _kon_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    if platform in _TMNT_PLATFORMS and _tmnt_detect(rom, platform):
        r = _tmnt_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    return out


def unpack(rom, e):
    if entry_fmt(e) in _TMNT_KINDS:
        return _tmnt_unpack(rom, e)
    return _kon_unpack(rom, e)


def pack(data, kind, meta):
    if kind in _TMNT_KINDS:
        return _tmnt_pack(data, kind, meta)
    return _kon_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    return _kon_probe_block(rom, off, kind, max_size, strict)


FORMATS = dict(FORMATS, **{})
BEHAVIORS = dict(BEHAVIORS, **{})
