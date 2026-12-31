# -*- coding: utf-8 -*-
"""Плагін Rozpack. Capcom: Capcom LZ (Mega Man & Bass, Rockman & Forte), Capcom MMX (Mega Man X), Breath of Fire I/II,
Capcom 8 (Aladdin SNES), Capcom FF3 (Final Fight 3), Final Fight 2, Demon's Crest, Super Street Fighter II і Knights of the Round (SNES), Capcom GB (Mega Man Xtreme), Zelda: Oracle of Seasons/Ages, Darkwing Duck (GB), Mega Man: The Wily Wars (MD),
The Little Mermaid і TaleSpin (GB; колишні little_mermaid.py і talespin.py).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Capcom'
PLATFORMS = ('gba', 'nds', 'snes', 'gb', 'md')
ORDER = 10
FORMATS = {'capcom': 'Capcom LZ', 'mmx': 'Capcom MMX', 'bofm': 'Capcom BoF', 'bof2': 'Capcom BoF2', 'cap8': 'Capcom 8', 'gbcap': 'Capcom GB', 'oosz': 'Capcom GBC', 'dwrl': 'Capcom RLE з маркером', 'cff3': 'Capcom LZ (Final Fight 3)', 'dcbg': "Capcom, тайли фонів (Demon's Crest)", 'dcsp': "Capcom, спрайти (Demon's Crest)", 'cff2': 'Capcom LZ (Final Fight 2)', 'wglz': 'Capcom LZ (War of the Gems)', 'wgtl': 'Capcom, тайли з масками (War of the Gems, Bonkers)', 'wgsz': 'Capcom LZSS 2 КБ (War of the Gems)', 'ssf2': 'Capcom, групи з масками (Super Street Fighter II)', 'krlz': 'Capcom LZSS (Knights of the Round)', 'sgng': "Capcom LZ (Super Ghouls'n Ghosts, GBA)", 'mqgm': 'Capcom, групи по 8 байтів (Magical Quest 2, GBA)', 'gtgm': 'Capcom, групи по 8 байтів (Goof Troop, SNES)', 'kdpl': 'Capcom, тайли по площинах (The King of Dragons)',
           'mmww': 'Capcom LZSS (Mega Man: The Wily Wars, MD)',
           'bnlz': 'LZ77 BIOS (Mega Man Battle Network, вказівники зі старшим бітом)'}


_CAPCOM_SIG = _re.compile(
    rb'\x04\x78\xe4\x00.\x48\x24\x18(?:.\x48\x05\x60){3}\x22\x68.\x48\x12\x18', _re.S)

def _thumb_ldr_literal(rom, addr):
    h = rom[addr] | (rom[addr + 1] << 8)
    lit = ((addr + 4) & ~3) + (h & 255) * 4
    return struct.unpack_from('<I', rom, lit)[0] if lit + 4 <= len(rom) else None

def capcom_decompress(rom, src, size):
    """Повертає (дані, стиснений_розмір) або None, якщо потік некоректний."""
    out = bytearray()
    p = src
    n = len(rom)
    try:
        while len(out) < size:
            flags = rom[p]
            p += 1
            mask = 0x80
            while mask and len(out) < size:
                if flags & mask:
                    b0 = rom[p]
                    d = ((b0 & 3) << 8) | rom[p + 1]
                    p += 2
                    ln = b0 >> 2
                    if d == 0 or d > len(out):
                        return None
                    st = len(out) - d
                    if d >= ln:
                        out += out[st:st + ln]
                    else:
                        for k in range(ln):
                            out.append(out[st + k])
                else:
                    out.append(rom[p])
                    p += 1
                mask >>= 1
    except IndexError:
        return None
    if p > n:
        return None
    return bytes(out[:size]), p - src

def capcom_compress(src):
    """Стиснення Capcom LZ з оптимальним розбиттям (найменший результат, сумісний з грою)."""
    src = bytes(src)
    n = len(src)
    rfind = src.rfind
    # найдовший збіг (довжина, зсув) для кожної позиції
    mlen = [0] * n
    mdist = [0] * n
    for i in range(1, n - 1):
        lo = max(0, i - 1023)
        ln = 2
        maxlen = min(63, n - i)
        best_j = -1
        while ln <= maxlen:
            j = rfind(src[i:i + ln], lo, i - 1 + ln)
            if j < 0:
                break
            best_j = j
            ln += 1
        if best_j >= 0:
            mlen[i] = ln - 1
            mdist[i] = i - best_j
    # динамічне програмування з кінця: літерал = 9 біт, збіг = 17 біт
    cost = [0] * (n + 1)
    step = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        st = 1
        L = mlen[i]
        for ln in range(2, L + 1):
            v = cost[i + ln] + 17
            if v < c:
                c, st = v, ln
        cost[i] = c
        step[i] = st
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        flags = 0
        for b in range(8):
            if i >= n:
                break
            st = step[i]
            if st >= 2:
                flags |= 0x80 >> b
                d = mdist[i]
                out.append((st << 2) | (d >> 8))
                out.append(d & 255)
                i += st
            else:
                out.append(src[i])
                i += 1
        out[fpos] = flags
    return bytes(out)

def capcom_find_tables(rom):
    """Шукає розпаковувач Capcom у коді й повертає [(база, адреса_таблиці)]."""
    res = []
    for m in _CAPCOM_SIG.finditer(rom, 0, min(len(rom), 0x400000)):
        if m.start() & 1:
            continue
        tab = _thumb_ldr_literal(rom, m.start() + 4)
        base = _thumb_ldr_literal(rom, m.start() + 22)
        if tab is None or base is None:
            continue
        tab -= 0x08000000
        base -= 0x08000000
        if 0 <= tab < len(rom) and 0 <= base < len(rom) and (base, tab) not in res:
            res.append((base, tab))
    return res

def capcom_scan(rom, progress=None):
    """Повертає записи [off, size, clen, 'capcom', (таблиця, індекс, база)]."""
    found = capcom_find_tables(rom)
    tabs = sorted(t for _b, t in found)
    res = []
    seen = set()
    for base, tab in found:
        limit = min([t for t in tabs if t > tab] + [len(rom)])
        i = 0
        while tab + i * 8 + 8 <= limit and i < 4096:
            off, size, x = struct.unpack_from('<IHH', rom, tab + i * 8)
            src = base + off
            if size == 0 or src >= len(rom):
                break
            r = capcom_decompress(rom, src, size)
            if r is None:
                break
            if src not in seen:
                seen.add(src)
                res.append([src, size, r[1], 'capcom', (tab, i, base)])
            i += 1
    res.sort(key=lambda e: e[0])
    return res

# =====================================================================
#  Capcom MMX (Mega Man X, SNES): групи по 8 байт — [прапорці][заповнювач]
#  + байти для біт 1 (старший біт першим). Розмір і адреса — у таблиці гри
#  (записи по 5 байт: u16 розмір, u24 адреса LoROM).
# =====================================================================
_MMX_SIG = _re.compile(rb'\xb9(..)\x69\x07\x00\x4a\x4a\x4a\x85.\x64.\xe2\x20\xb9..\x85.\xbe..\x9b\xa6.\xb7.\x85\x00\xc8', _re.S)

def mmx_decompress(rom, off, size):
    out = bytearray()
    p = off
    try:
        for _g in range((size + 7) >> 3):
            flags = rom[p]
            fill = rom[p + 1]
            p += 2
            for b in range(8):
                if flags & (0x80 >> b):
                    out.append(rom[p])
                    p += 1
                else:
                    out.append(fill)
    except IndexError:
        return None
    return bytes(out[:size]), p - off

def mmx_compress(data):
    data = bytes(data)
    out = bytearray()
    for g in range(0, len(data), 8):
        ch = data[g:g + 8]
        fill = max(set(ch), key=ch.count)
        ch = ch + bytes((fill,)) * (8 - len(ch))
        flags = 0
        lits = bytearray()
        for b, v in enumerate(ch):
            if v != fill:
                flags |= 0x80 >> b
                lits.append(v)
        out += bytes((flags, fill)) + lits
    return bytes(out)

def _mmx_rec(rom, a, hdr, hi=False):
    if a + 5 > len(rom):
        return None
    size = rom[a] | (rom[a + 1] << 8)
    ptr = rom[a + 2] | (rom[a + 3] << 8) | (rom[a + 4] << 16)
    off = lorom_to_off(ptr, hdr, hi)
    if size == 0 or off is None or off >= len(rom):
        return None
    return size, ptr, off

def mmx_scan(rom):
    """Знаходить таблицю графіки Capcom MMX через код гри. Записи: [зсув, розмір, стиснено, 'mmx', (таблиця, №, hdr, адреса_таблиці)]."""
    hdr = snes_copier_header(rom)
    hi = snes_is_hirom(rom)
    res = []
    seen = set()
    for m in _MMX_SIG.finditer(rom, 0, min(len(rom), 0x80000)):
        low = m.group(1)[0] | (m.group(1)[1] << 8)
        if low < 0x8000 or low in seen:
            continue
        seen.add(low)
        best = None
        for bank in range(0x80, 0x100):          # банк даних невідомий — шукаємо, де таблиця коректна
            tab = lorom_to_off((bank << 16) | low, hdr, hi)
            if tab is None or tab + 5 > len(rom):
                continue
            n = 0
            while n < 256:
                r = _mmx_rec(rom, tab + n * 5, hdr, hi)
                if not r or not mmx_decompress(rom, r[2], r[0]):
                    break
                n += 1
            if n >= 4 and (best is None or n > best[1]):
                best = (tab, n, bank)
        if not best:
            continue
        tab, n, bank = best
        for i in range(n):
            size, ptr, off = _mmx_rec(rom, tab + i * 5, hdr, hi)
            clen = mmx_decompress(rom, off, size)[1]
            res.append([off, size, clen, 'mmx', (tab, i, hdr, (bank << 16) | low, hi)])
    res.sort(key=lambda e: e[0])
    return res

# Mega Man X2/X3, Mega Man 7 (SNES): той самий Capcom LZ, що й у GBA-іграх, але таблиця інша —
# записи по 5 байт: u24 адреса SNES, u16 розмір. Розпаковувач читає їх так:
#   X2/X3: LDA tab,X / TAY / LDA tab+1,X / STA / STZ / LDA tab+3,X / STA / PHB / LDX
#   MM7:   LDA tab,X / STA / LDA tab+2,X / STA / LDA tab+3,X / STA / PHB
_CAPSNES_SIGS = [_re.compile(rb'\xbd(..)\xa8\xbd..\x85.\x64.\xbd..\x85.\x8b\xa6.', _re.S),
                 _re.compile(rb'\xbd(..)\x85.\xbd..\x85.\xbd..\x85.\x8b', _re.S),
                 # Rockman & Forte: та сама таблиця, але з повною адресою (LDA long,X)
                 _re.compile(rb'\xbf(...)\x85.\xbf...\x85.\xbf...\x85.\x8b', _re.S)]

def _capsnes_rec(rom, a, hdr, hi=False):
    if a + 5 > len(rom):
        return None
    ptr = rom[a] | (rom[a + 1] << 8) | (rom[a + 2] << 16)
    size = rom[a + 3] | (rom[a + 4] << 8)
    off = lorom_to_off(ptr, hdr, hi)
    if size == 0 or off is None or off >= len(rom):
        return None
    return size, ptr, off

def capsnes_scan(rom):
    """Таблиця графіки Capcom LZ у SNES-іграх (Mega Man X2/X3, Mega Man 7).
    Записи: [зсув, розмір, стиснено, 'capcom', (таблиця, №, hdr, адреса_таблиці, hirom)]."""
    hdr = snes_copier_header(rom)
    hi = snes_is_hirom(rom)
    res = []
    seen = set()
    matches = [m for sig in _CAPSNES_SIGS for m in sig.finditer(rom, 0, min(len(rom), 0x80000))]
    for m in matches:
        g = m.group(1)
        low = g[0] | (g[1] << 8)
        if len(g) == 3:
            banks = [g[2]]                       # повна адреса: банк відомий з коду
            if (g[2] << 16 | low) in seen:
                continue
        else:
            banks = range(0x80, 0x100)           # банк даних невідомий — шукаємо, де таблиця коректна
            if low < 0x8000 or low in seen:
                continue
        best = None
        for bank in banks:
            tab = lorom_to_off((bank << 16) | low, hdr, hi)
            if tab is None or tab + 5 > len(rom):
                continue
            n = 0
            while n < 512:
                r = _capsnes_rec(rom, tab + n * 5, hdr, hi)
                if not r or not capcom_decompress(rom, r[2], r[0]):
                    break
                n += 1
            if n >= 4 and (best is None or n > best[1]):
                best = (tab, n, bank)
        if not best:
            continue
        seen.add(low if len(g) == 2 else (g[2] << 16 | low))
        tab, n, bank = best
        for i in range(n):
            size, ptr, off = _capsnes_rec(rom, tab + i * 5, hdr, hi)
            clen = capcom_decompress(rom, off, size)[1]
            res.append([off, size, clen, 'capcom', (tab, i, hdr, (bank << 16) | low, hi)])
    res.sort(key=lambda e: e[0])
    return res

# =====================================================================
#  SNES: Capcom BoF (Breath of Fire). Дані йдуть групами по 16 байт:
#  15 + 16 байт як є, або: байт-заповнювач F, 16-бітна маска (старший біт —
#  перший байт): 1 — наступний байт із потоку, 0 — F. Розмір і адреса — у
#  5-байтових записах таблиці (адреса, банк, розмір); біт 7 банку = без стиснення.
# =====================================================================
# розпаковувач у коді гри: LDA [dp],Y / CMP #$15 / BEQ / STA dp / INY / LDA [dp],Y
_BOFM_SIG = _re.compile(rb'\xb7(.)\xc9\x15\xf0.\x85.\xc8\xb7\1', _re.S)

def bofm_decompress(rom, src, size):
    """Повертає (дані, стиснений_розмір) або None."""
    out = bytearray()
    p = src
    n = len(rom)
    for _ in range((size + 15) >> 4):
        if p >= n:
            return None
        f = rom[p]
        p += 1
        if f == 0x15:
            if p + 16 > n:
                return None
            out += rom[p:p + 16]
            p += 16
        else:
            if p + 2 > n:
                return None
            m = (rom[p] << 8) | rom[p + 1]
            p += 2
            for i in range(16):
                if m & (0x8000 >> i):
                    if p >= n:
                        return None
                    out.append(rom[p])
                    p += 1
                else:
                    out.append(f)
    return bytes(out[:size]), p - src

def bofm_compress(data, pos=0):
    """pos — зсув початку блоку всередині банку LoROM (0…7FFF). Розпаковувач гри переходить
    у наступний банк лише всередині групи «15 + 16 байт», тому група з маскою не може
    перетинати межу банку — біля межі пишемо групу як є."""
    data = bytes(data) + b'\0' * (-len(data) & 15)
    out = bytearray()
    for i in range(0, len(data), 16):
        ch = data[i:i + 16]
        cnt = sorted(((ch.count(b), b) for b in set(ch) if b != 0x15), reverse=True)
        cur = (pos + len(out)) & 0x7FFF
        if cnt and cnt[0][0] >= 3 and cur + 19 - cnt[0][0] < 0x8000:
            f = cnt[0][1]
            m = 0
            lit = bytearray()
            for j, b in enumerate(ch):
                if b != f:
                    m |= 0x8000 >> j
                    lit.append(b)
            out += bytes((f, m >> 8, m & 0xFF)) + lit
        else:
            out += b'\x15' + ch
    return bytes(out)

def _bofm_table(rom, tab, hdr, hi):
    """Записи таблиці від tab, поки вони схожі на правильні: [(№, розмір, адреса, зсув, без_стиснення)]."""
    recs = []
    n = len(rom)
    while tab + len(recs) * 5 + 5 <= n and len(recs) < 1024:
        a = tab + len(recs) * 5
        if rom[a + 1] < 0x80 or rom[a + 3] & 15:
            break
        r = _capsnes_rec(rom, a, hdr, hi)
        if not r or r[0] > 0x8000:
            break
        recs.append((len(recs), r[0], r[1], r[2], bool(rom[a + 2] & 0x80)))
    return recs

def bofm_scan(rom):
    """Таблиці графіки Capcom BoF. Записи як у capsnes_scan, формат 'bofm'."""
    if not _BOFM_SIG.search(rom, 0, min(len(rom), 0x200000)):
        return []
    hdr = snes_copier_header(rom)
    hi = snes_is_hirom(rom)
    res = []
    covered = set()
    rec = rb'.[\x80-\xff].(?:[\x10\x20\x30\x40\x50\x60\x70\x80\x90\xa0\xb0\xc0\xd0\xe0\xf0][\x00-\x7f]|\x00[\x01-\x80])'
    for m in _re.finditer(b'(?=(?:' + rec + b'){4})', rom, _re.S):
        t = m.start()
        if t in covered:
            continue
        recs = _bofm_table(rom, t, hdr, hi)
        comp = [x for x in recs if not x[4]]
        if len(comp) < 4:
            continue
        starts = {x[3] for x in recs}
        good = []
        chained = 0
        for x in comp:
            d = bofm_decompress(rom, x[3], x[1])
            if not d:
                continue
            good.append((x, d[1]))
            if x[3] + d[1] in starts:
                chained += 1
        if chained * 10 < len(comp) * 6:          # стиснені блоки мають іти впритул один за одним
            continue
        covered.update(range(t, t + len(recs) * 5, 5))
        taddr = off_to_lorom(t, hdr, True, hi)
        for x, clen in good:
            res.append([x[3], x[1], clen, 'bofm', (t, x[0], hdr, taddr, hi)])
    res.sort(key=lambda e: e[0])
    return res

# =====================================================================
#  SNES: Capcom BoF2 (Breath of Fire II, HiROM). Групи по 16 байт, два режими
#  (біт 6 банку в записі таблиці):
#   0 — на початку один байт-заповнювач F; далі в кожній групі 16-бітна маска
#       (1 — байт із потоку, 0 — F);
#   1 — на початку два службові байти E1, E2; група: E1 + 16 байт як є, або
#       F + маска + байти; E2 — перехід на початок наступного банку.
#  Розпаковувач не переходить межу банку сам, тому біля межі пишемо E2.
# =====================================================================
_BOF2_SIG = _re.compile(rb'\xb7(.)\xc5(.)\xf0.\xc5.\xf0.\x85', _re.S)

def bof2_decompress(rom, src, size, mode2=True):
    """Повертає (дані, стиснений_розмір) або None."""
    out = bytearray()
    p = src
    n = len(rom)
    try:
        if mode2:
            e1, e2 = rom[p], rom[p + 1]
            p += 2
        else:
            fill = rom[p]
            p += 1
        left = (size + 15) >> 4
        while left:
            if mode2:
                b = rom[p]
                if b == e1:
                    if p + 17 > n:
                        return None
                    out += rom[p + 1:p + 17]
                    p += 17
                    left -= 1
                    continue
                if b == e2:
                    p = (p & ~0xFFFF) + 0x10000
                    continue
                f = b
                p += 1
            else:
                f = fill
            m = (rom[p] << 8) | rom[p + 1]
            p += 2
            for i in range(16):
                if m & (0x8000 >> i):
                    out.append(rom[p])
                    p += 1
                else:
                    out.append(f)
            left -= 1
    except IndexError:
        return None
    if p > n:
        return None
    return bytes(out[:size]), p - src

def _bof2_clen(rom, p, size, mode2):
    """Лише довжина стисненого потоку (швидко, без розпаковування) або None."""
    src = p
    n = len(rom)
    if p + 2 > n:
        return None
    if mode2:
        e1, e2 = rom[p], rom[p + 1]
        p += 2
    else:
        p += 1
    left = (size + 15) >> 4
    while left:
        if p + 2 >= n:
            return None
        if mode2:
            b = rom[p]
            if b == e1:
                p += 17
                left -= 1
                continue
            if b == e2:
                p = (p & ~0xFFFF) + 0x10000
                continue
            p += 1
        p += 2 + bin((rom[p] << 8) | rom[p + 1]).count('1')
        left -= 1
    return p - src if p <= n else None

def _bof2_mode1(data, pos):
    best = None
    for f in set(data):
        cost = 1 + sum(18 - data[i:i + 16].count(f) for i in range(0, len(data), 16))
        if best is None or cost < best[0]:
            best = (cost, f)
    if best is None or pos + best[0] + 32 > 0x10000:     # режим 0 не переходить межу банку
        return None
    f = best[1]
    out = bytearray((f,))
    for i in range(0, len(data), 16):
        m = 0
        lit = bytearray()
        for j, b in enumerate(data[i:i + 16]):
            if b != f:
                m |= 0x8000 >> j
                lit.append(b)
        out += bytes((m >> 8, m & 0xFF)) + lit
    return bytes(out)

def _bof2_mode2(data, pos):
    chunks = [data[i:i + 16] for i in range(0, len(data), 16)]
    used = _Counter()
    for ch in chunks:
        used.update(set(ch))
    e1, e2 = sorted(range(256), key=lambda b: (used[b], b))[:2]
    if pos + 3 > 0x10000:
        raise ValueError('Адреса надто близько до кінця банку SNES — виберіть іншу.')
    out = bytearray((e1, e2))
    for ch in chunks:
        cnt = sorted(((ch.count(b), b) for b in set(ch) if b not in (e1, e2)), reverse=True)
        piece = None
        if cnt and cnt[0][0] >= 2:
            f = cnt[0][1]
            m = 0
            lit = bytearray()
            for j, b in enumerate(ch):
                if b != f:
                    m |= 0x8000 >> j
                    lit.append(b)
            piece = bytes((f, m >> 8, m & 0xFF)) + lit
        if piece is None or len(piece) > 17:
            piece = bytes((e1,)) + ch
        cur = (pos + len(out)) & 0xFFFF
        if cur + len(piece) + 1 > 0x10000:
            out.append(e2)
            out += b'\xFF' * (0x10000 - cur - 1)
        out += piece
    return bytes(out)

def bof2_compress(data, pos=0):
    """pos — зсув початку блоку всередині 64-КБ банку. Повертає (дані, режим_1)."""
    data = bytes(data) + b'\0' * (-len(data) & 15)
    b2 = _bof2_mode2(data, pos)
    b1 = _bof2_mode1(data, pos)
    if b1 is not None and len(b1) <= len(b2):
        return b1, False
    return b2, True

def bof2_scan(rom):
    """Таблиці графіки Capcom BoF2: записи (адреса 16 біт, банк|прапорці, розмір)."""
    if not snes_is_hirom(rom) or not _BOF2_SIG.search(rom, 0, min(len(rom), 0x40000)):
        return []
    hdr = snes_copier_header(rom)
    n = len(rom)
    res = []
    covered = set()
    rec = rb'...(?:[\x10\x20\x30\x40\x50\x60\x70\x80\x90\xa0\xb0\xc0\xd0\xe0\xf0][\x00-\x7f]|\x00[\x01-\x80])'

    def parse(a):
        lo, hi_, b, s0, s1 = rom[a:a + 5]
        size = s0 | (s1 << 8)
        off = hdr + ((b & 0x3F) << 16) + (lo | (hi_ << 8))
        if size == 0 or size > 0x8000 or off >= n:
            return None
        return off, size, bool(b & 0x80), bool(b & 0x40)

    for m in _re.finditer(b'(?=(?:' + rec + b'){4})', rom, _re.S):
        t = m.start()
        if t in covered:
            continue
        recs = []
        while len(recs) < 1024 and t + len(recs) * 5 + 5 <= n:
            x = parse(t + len(recs) * 5)
            if not x:
                break
            recs.append(x)
        comp = [(i, x) for i, x in enumerate(recs) if not x[2]]
        if len(comp) < 4:
            continue
        starts = {x[0] for x in recs}
        good = []
        chained = 0
        for k, (i, x) in enumerate(comp):
            c = _bof2_clen(rom, x[0], x[1], x[3])
            if c is None:
                continue
            good.append((i, x, c))
            if x[0] + c in starts:
                chained += 1
            if k == 7 and chained < 4:          # перші записи не йдуть впритул — це не таблиця
                break
        if chained * 10 < len(comp) * 6:
            continue
        covered.update(range(t, t + len(recs) * 5, 5))
        taddr = off_to_lorom(t, hdr, True, True)
        for i, x, clen in good:
            res.append([x[0], x[1], clen, 'bof2', (t, i, hdr, taddr, True)])
    res.sort(key=lambda e: e[0])
    return res

# =====================================================================
#  SNES: Capcom 8 (Aladdin). Групи по 8 байт: байт-маска M, байт-заповнювач F,
#  далі для кожного біта M (старший — перший байт): 1 — байт із потоку, 0 — F.
#  Розмір не записано в даних: він стоїть поруч із вказівником у записах гри
#  (розмір + адреса або адреса + розмір). Межу банку LoROM гра переходить сама.
# =====================================================================
_CAP8_SIG = _re.compile(rb'\xb7(.)\x85(.)\xc8\xd0\x05\xa0\x00\x80\xe6.\xb7\1\x85.\xc8\xd0\x05\xa0\x00\x80\xe6.\x06\2\xb0', _re.S)

def cap8_decompress(rom, src, size):
    """Повертає (дані, стиснений_розмір) або None."""
    out = bytearray()
    p = src
    n = len(rom)
    try:
        for _ in range((size + 7) >> 3):
            m = rom[p]
            f = rom[p + 1]
            p += 2
            for i in range(8):
                if m & (0x80 >> i):
                    out.append(rom[p])
                    p += 1
                else:
                    out.append(f)
    except IndexError:
        return None
    if p > n:
        return None
    return bytes(out[:size]), p - src

def _cap8_clen(rom, p, size):
    src = p
    n = len(rom)
    for _ in range((size + 7) >> 3):
        if p >= n:
            return None
        p += 2 + _POPC[rom[p]]
    return p - src if p <= n else None

_POPC = bytes(bin(i).count('1') for i in range(256))

def cap8_compress(data):
    data = bytes(data)
    out = bytearray()
    for i in range(0, len(data), 8):
        g = data[i:i + 8]
        f = max(set(g), key=lambda b: (g.count(b), -b))
        m = 0
        lit = bytearray()
        for j, b in enumerate(g):
            if b != f:
                m |= 0x80 >> j
                lit.append(b)
        out += bytes((m, f)) + lit
    return bytes(out)

def cap8_scan(rom):
    """Блоки Capcom 8: шукаємо записи (розмір + вказівник) у списках гри і перевіряємо,
    що стиснені блоки йдуть у ROM впритул один за одним."""
    if snes_is_hirom(rom) or not _CAP8_SIG.search(rom, 0, min(len(rom), 0x80000)):
        return []
    n = len(rom)
    hdr = snes_copier_header(rom)
    nb = (n - hdr + 0x7FFF) // 0x8000

    def ptr(i):
        if i < 0 or i + 3 > n or rom[i + 1] < 0x80 or (rom[i + 2] & 0x7F) >= nb:
            return None
        o = hdr + (rom[i + 2] & 0x7F) * 0x8000 + ((rom[i] | (rom[i + 1] << 8)) - 0x8000)
        return o if o < n else None

    def sz(i):
        v = rom[i] | (rom[i + 1] << 8) if 0 <= i and i + 2 <= n else 0
        return v if v and not v & 31 and v <= 0x8000 else 0

    # записи: (позиція вказівника, розташування розміру: -2 до / 3 після, зсув, розмір)
    recs = []
    for m in _re.finditer(rb'(?=.[\x80-\xff].)', rom, _re.S):
        i = m.start()
        o = ptr(i)
        if o is None:
            continue
        for where, stride in ((-2, 6), (3, 7)):
            s_ = sz(i + where)
            if s_ and any(ptr(j) is not None and sz(j + where) for j in (i - stride, i + stride)):
                recs.append((i, where, o, s_))
    cand = {}
    for i, where, o, s_ in recs:
        cand.setdefault(o, set()).add(s_)
    ivs = {}
    for o, ss in cand.items():
        for s_ in ss:
            c = _cap8_clen(rom, o, s_)
            if c:
                ivs[(o, s_)] = o + c
    # найдовші ланцюжки блоків, що йдуть впритул (без перекриттів)
    occupied = []
    verified = set()
    live = dict(ivs)
    while live:
        by_start = {}
        for (o, s_), e in live.items():
            by_start.setdefault(o, []).append(s_)
        best = {}
        for k in sorted(live, key=lambda k: -k[0]):
            e = live[k]
            b = (1, None)
            for s2 in by_start.get(e, ()):
                k2 = (e, s2)
                if k2 in best and best[k2][0] + 1 > b[0]:
                    b = (best[k2][0] + 1, k2)
            best[k] = b
        k = max(best, key=lambda k: (best[k][0], -k[0]))
        if best[k][0] < 3:
            break
        while k:
            bisect.insort(occupied, (k[0], live[k]))
            verified.add(k[0])
            verified.add(live[k])
            k = best[k][1]

        def free(o, e):
            j = bisect.bisect_left(occupied, (o,))
            return not any(0 <= t < len(occupied) and occupied[t][0] < e and o < occupied[t][1] for t in (j - 1, j))
        live = {k: e for k, e in live.items() if free(k[0], e)}
    # списки записів, більшість яких вказує на перевірені блоки, приймаємо повністю
    accepted = {}
    # записи, що вказують на перевірені блоки; «записи», які зачіпають їхні байти, — випадкові
    vpos = sorted({r_[0] for r_ in recs if r_[2] in verified})
    def clash(i):
        j = bisect.bisect_left(vpos, i - 4)
        return any(i != q and abs(i - q) < 5 for q in vpos[j:j + 3])
    recs = sorted(r_ for r_ in recs if r_[2] in verified or not clash(r_[0]))
    groups = []
    for r_ in recs:
        stride = 6 if r_[1] == -2 else 7
        for g in groups[-4:]:
            # записи йдуть підряд; між списками буває кілька байтів-роздільників
            if g[-1][1] == r_[1] and 0 < r_[0] - g[-1][0] <= stride + 4:
                g.append(r_)
                break
        else:
            groups.append([r_])
    groups = [g for g in groups if len(g) >= 2]
    while True:                                 # прийняті блоки підтверджують сусідні списки
        grew = False
        for g in groups:
            good = sum(1 for r_ in g if r_[2] in verified)
            if good >= 2 and good * 2 >= len(g):
                for r_ in g:
                    if (r_[2], r_[3]) in ivs:
                        accepted.setdefault(r_[2], set()).add(r_[3])
                        if r_[2] not in verified:
                            verified.add(r_[2])
                            grew = True
        if not grew:
            break
    for o in verified:
        if o in cand and o not in accepted:
            accepted[o] = {s_ for s_ in cand[o] if (o, s_) in ivs}
    res = []
    for o, ss in accepted.items():
        if not ss:
            continue
        elem = [s_ for s_ in ss if ivs[(o, s_)] in verified]
        s_ = min(elem) if elem else max(ss)
        res.append([o, s_, ivs[(o, s_)] - o, 'cap8', None])
    res.sort(key=lambda e: e[0])
    # блоки, що налазять один на одного: лишаємо той, що закінчується рівно на початку
    # іншого блоку (так лежать справжні дані), інакше — перший
    starts = {e[0] for e in res}
    out = []
    for e in res:
        if out and e[0] < out[-1][0] + out[-1][2]:
            p = out[-1]
            if p[0] + p[2] not in starts and e[0] + e[2] in starts:
                out[-1] = e
            continue
        out.append(e)
    return out

def cap8_record_size_pos(rom, p, size):
    """Де біля вказівника p стоїть розмір блоку (зсув поля) або None."""
    le = struct.pack('<H', size & 0xFFFF)
    if p >= 2 and rom[p - 2:p] == le:
        return p - 2
    if rom[p + 3:p + 5] == le:
        return p + 3
    return None

def snes_table(e):
    """Запис із таблиці SNES-гри (адреса LoROM у таблиці)?"""
    return is_table_entry(e) and len(e[4]) >= 4

def snes_meta(e):
    """(таблиця, №, hdr, адреса_таблиці, hirom) для запису SNES-таблиці."""
    m = e[4]
    return m[0], m[1], m[2], m[3], (m[4] if len(m) > 4 else False)

def gbcap_decompress(rom, off, max_out=0x4000):
    """(дані, стиснений_розмір) або None."""
    out = bytearray()
    p = off
    n = len(rom)
    try:
        while True:
            a = rom[p]
            p += 1
            if a == 0:
                break
            if a & 0x80:
                c = (a & 0x7F) or 0x100
                d = 256 - rom[p]
                p += 1
                st = len(out) - d
                if st < 0:
                    return None
                for k in range(c):
                    out.append(out[st + k])
            else:
                if p + a > n:
                    return None
                out += rom[p:p + a]
                p += a
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), p - off

def gbcap_probe(rom, off, limit=0x4000):
    """Сувора перевірка для автосканування: так стискає лише справжній пакувальник гри
    (повтори від 3 байт, без двох коротких серій літералів поспіль, без посилань до початку)."""
    n = len(rom)
    out = 0
    p = off
    prevlit = False
    while True:
        if p >= n:
            return None
        a = rom[p]
        p += 1
        if a == 0:
            break
        if a & 0x80:
            c = a & 0x7F
            if c < 3 or p >= n:
                return None
            d = 256 - rom[p]
            p += 1
            if d > out:
                return None
            out += c
            prevlit = False
        else:
            if prevlit:
                return None
            p += a
            out += a
            prevlit = a < 127
        if out > limit:
            return None
    if out < 32 or out % 16 or p - off >= out:
        return None
    return out, p - off

def gbcap_compress(src):
    """Оптимальне стиснення Capcom GB (найкоротший результат, сумісний із розпаковувачем гри)."""
    src = bytes(src)
    n = len(src)
    rfind = src.rfind
    mlen = [0] * n
    mdist = [0] * n
    prev = 0
    for i in range(1, n):
        maxlen = min(127, n - i)
        if maxlen < 3:
            break
        lo = max(0, i - 256)
        ln = max(3, prev - 1)
        if ln > maxlen:
            ln = maxlen
        j = rfind(src[i:i + ln], lo, i - 1 + ln)
        if j < 0 and ln > 3:
            ln = 3
            j = rfind(src[i:i + ln], lo, i - 1 + ln)
        bj = -1
        while j >= 0:
            bj = j
            if ln >= maxlen:
                ln += 1
                break
            ln += 1
            j = rfind(src[i:i + ln], lo, i - 1 + ln)
        if bj >= 0:
            mlen[i] = ln - 1
            mdist[i] = i - bj
            prev = ln - 1
        else:
            prev = 0
    INF = 1 << 60
    f = [INF] * (n + 1)      # найменший розмір від позиції i
    g = [INF] * (n + 1)      # те саме, якщо наступна команда — не літерали
    fch = [0] * (n + 1)
    gch = [0] * (n + 1)
    f[n] = g[n] = 1
    for i in range(n - 1, -1, -1):
        best, bc = INF, 0
        for l in range(3, mlen[i] + 1):
            v = 2 + f[i + l]
            if v < best:
                best, bc = v, l
        g[i] = best
        gch[i] = bc
        fb, fc = best, -bc
        for k in range(1, min(127, n - i) + 1):
            v = 1 + k + (g[i + k] if k < 127 else f[i + k])
            if v < fb:
                fb, fc = v, k
        f[i] = fb
        fch[i] = fc
    out = bytearray()
    i = 0
    need_ref = False
    while i < n:
        c = -gch[i] if need_ref else fch[i]
        if c < 0:
            l = -c
            out += bytes((0x80 | l, (256 - mdist[i]) & 0xFF))
            i += l
            need_ref = False
        else:
            out.append(c)
            out += src[i:i + c]
            i += c
            need_ref = c < 127 and i < n
    out.append(0)
    return bytes(out)

# =====================================================================
#  Game Boy Color: Capcom (Zelda: Oracle of Seasons / Ages). Заголовки графіки — групи записів по 6 байт:
#  [режим<<6 | банк][адреса джерела (BE)][адреса призначення (BE, молодша тетрада — банк VRAM/WRAM)]
#  [біт 7 — далі ще запис | кількість 16-байтних рядків − 1]. Режими: 0 — без стиснення;
#  2 — на кожні 16 байт маска з 2 байт (1 — «частий» байт, 0 — байт як є), маска 0 — 16 байт як є;
#  1 і 3 — LZ (прапорці MSB-first, 1 — копія): 1 — відстань до 32, 3 — до 2048.
#  Розпаковка йде до заданого розміру, дані можуть переходити межу банку.
# =====================================================================
_OOSZ_RE = _re.compile(rb'\x3e(.)\xe0.\xea..(?:\x7b|\xfa..\xe6\x7f\xc8)\x21(..)\xdf\x2a\x66\x6f(?:\x2a\x4f\x2a\x57\x2a\x5f\xd5|\xcd)', _re.S)

_OOSZ_MODE = {}

def oosz_lz(rom, p, total, long):
    out = bytearray()
    fl = k = 0
    try:
        while len(out) < total:
            if k == 0:
                fl = rom[p]
                p += 1
                k = 8
            bit = fl & 0x80
            fl = (fl << 1) & 0xFF
            k -= 1
            if not bit:
                out.append(rom[p])
                p += 1
                continue
            if long:
                off = rom[p] | ((rom[p + 1] & 7) << 8)
                if rom[p + 1] & 0xF8:
                    L = (rom[p + 1] >> 3) + 2
                    p += 2
                else:
                    L = rom[p + 2] or 256
                    p += 3
            else:
                x = rom[p]
                off = x & 0x1F
                if x & 0xE0:
                    L = (x >> 5) + 1
                    p += 1
                else:
                    L = rom[p + 1] or 256
                    p += 2
            d = off + 1
            if d > len(out):
                return None
            for _ in range(L):
                out.append(out[-d])
                if len(out) == total:
                    break
    except IndexError:
        return None
    return bytes(out), p

def oosz_rle(rom, p, rows):
    out = bytearray()
    try:
        for _ in range(rows):
            m = (rom[p] << 8) | rom[p + 1]
            p += 2
            if not m:
                out += rom[p:p + 16]
                p += 16
                continue
            key = rom[p]
            p += 1
            for b in range(16):
                if m & (0x8000 >> b):
                    out.append(key)
                else:
                    out.append(rom[p])
                    p += 1
    except IndexError:
        return None
    return (bytes(out), p) if len(out) == rows * 16 else None

def oosz_decode(rom, mode, src, rows):
    if mode == 0:
        return bytes(rom[src:src + rows * 16]), src + rows * 16
    if mode == 2:
        return oosz_rle(rom, src, rows)
    return oosz_lz(rom, src, rows * 16, mode == 3)

def oosz_groups(rom):
    """[(позиція запису, режим, джерело у файлі, призначення, рядків)] по групах таблиці заголовків."""
    n = len(rom)
    res = []
    for m in _OOSZ_RE.finditer(bytes(rom[:min(n, 0x4000)])):
        bank = m.group(1)[0]
        tab = int.from_bytes(m.group(2), 'little')
        if 0x4000 <= tab < 0x8000:
            res += _oosz_table(rom, bank * 0x4000 - 0x4000, tab)
    return res

def _oosz_table(rom, base, tab):
    n = len(rom)
    res = []
    for i in range(1024):
        q = base + tab + 2 * i
        if q + 2 > n:
            break
        a = rom[q] | (rom[q + 1] << 8)
        if not 0x4000 <= a < 0x8000:
            break
        p = base + a
        grp = []
        ok = True
        while p + 6 <= n:
            c, sh, sl, dh, dl, sz = rom[p:p + 6]
            if c == 0 and grp:
                break                    # нуль замість запису — кінець групи (заголовки тайлсетів)
            sa = (sh << 8) | sl
            src = (c & 0x3F) * 0x4000 + sa - 0x4000
            if not (0x4000 <= sa < 0x8000 and src < n and (0x80 <= dh < 0xA0 or 0xC0 <= dh < 0xE0)):
                ok = False
                break
            grp.append((p, c >> 6, src, (dh << 8) | dl, (sz & 0x7F) + 1))
            p += 6
            if not sz & 0x80:
                break
        if not ok or not grp or any(g[1] and not oosz_decode(rom, g[1], g[2], g[4]) for g in grp):
            break
        res.append(grp)
    return res

def oosz_scan(rom):
    """Стиснені записи (режими 1–3). Записи: [джерело, розмір, стиснено, 'oosz', (позиції заголовків…)]."""
    by = {}
    for grp in oosz_groups(rom):
        for p, mode, src, dst, rows in grp:
            if not mode:
                continue
            e = by.get(src)
            if e is None:
                r = oosz_decode(rom, mode, src, rows)
                by[src] = [src, rows * 16, r[1] - src, 'oosz', (p,)]
            elif e[1] == rows * 16:
                e[4] = e[4] + (p,)
    res = sorted(by.values(), key=lambda e: e[0])
    # Oracle of Seasons: гра читає кінець одного потоку з початку наступного (у заголовку завелика
    # кількість рядків) — блок обрізається до наступного, щоб вставка не затерла сусіда
    for a, b in zip(res, res[1:]):
        if a[0] + a[2] > b[0]:
            a[2] = b[0] - a[0]
    return res

def oosz_decompress(rom, e):
    p = e[4][0]
    c, sz = rom[p], rom[p + 5]
    sa = (rom[p + 1] << 8) | rom[p + 2]
    src = (c & 0x3F) * 0x4000 + sa - 0x4000
    return oosz_decode(rom, c >> 6, src, (sz & 0x7F) + 1)

def oosz_rle_pack(data):
    out = bytearray()
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        key = max(set(blk), key=blk.count)
        if blk.count(key) < 2:
            out += b'\x00\x00' + blk
            continue
        m = 0
        for b in range(16):
            if blk[b] == key:
                m |= 0x8000 >> b
        out += bytes((m >> 8, m & 0xFF, key)) + bytes(x for x in blk if x != key)
    return bytes(out)

def oosz_lz_pack(data, long):
    n = len(data)
    maxd = 2048 if long else 32
    heads = {}
    cands = [()] * n
    for i in range(n - 1):
        key = data[i:i + 2]
        lst = heads.get(key)
        if lst:
            got = []
            bl = 0
            for s in reversed(lst[-200:]):
                d = i - s
                if d > maxd:
                    break
                L = 2
                while L < 256 and i + L < n and data[s + L] == data[i + L]:
                    L += 1
                if L > bl:
                    bl = L
                    got.append((L, d))
                    if L == 256:
                        break
            cands[i] = got
        else:
            lst = heads[key] = []
        lst.append(i)
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        b, h = 9 + cost[i + 1], None
        lo = 2
        for L, d in cands[i]:
            for l in range(lo, L + 1):
                c = (17 if l <= 33 else 25) if long else (9 if l <= 8 else 17)
                if long and l < 3:
                    c = 25
                v = c + cost[i + l]
                if v < b:
                    b, h = v, (l, d)
            lo = L + 1
        cost[i], how[i] = b, h
    items = []
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            items.append((0, bytes((data[i],))))
            i += 1
            continue
        l, d = h
        off = d - 1
        if long:
            items.append((1, bytes((off & 0xFF, ((l - 2) << 3) | (off >> 8))) if 3 <= l <= 33 else
                          bytes((off & 0xFF, off >> 8, l & 0xFF))))
        else:
            items.append((1, bytes((((l - 1) << 5) | off,)) if l <= 8 else bytes((off, l & 0xFF))))
        i += l
    out = bytearray()
    for j in range(0, len(items), 8):
        g = items[j:j + 8]
        out.append(sum(0x80 >> q for q, (t, _b) in enumerate(g) if t))
        for _t, b in g:
            out += b
    return bytes(out)

def oosz_compress(data):
    if not data or len(data) % 16 or len(data) > 2048:
        raise ValueError('Розмір має бути кратним 16 байтам і не більшим за 2048 (128 рядків по 16 байт).')
    data = bytes(data)
    best = None
    for mode, b in ((3, oosz_lz_pack(data, True)), (1, oosz_lz_pack(data, False)), (2, oosz_rle_pack(data))):
        if best is None or len(b) < len(best[1]):
            best = (mode, b)
    _OOSZ_MODE[best[1]] = best[0]
    return best[1]

# ---------------------------------------------------------------------------
#  Game Boy: RLE з маркером (Darkwing Duck; той самий код у Adventure Island). Перший байт — маркер E. Далі байт ≠ E — як є;
#  E n v — n разів байт v; E 00 — кінець. Розпакування в буфер 1 КБ (64 тайли).
#  У кожному банку графіки на $4000 — таблиця адрес блоків; номер блоку: банк*32 + індекс.
# ---------------------------------------------------------------------------
_DWRL_SIG = bytes.fromhex('2a4f2ab92804121318f82aa7c8472a12130520fb18ec')

def dwrl_stream(rom, p, lim=0x400):
    try:
        esc = rom[p]
        q = p + 1
        o = bytearray()
        while True:
            a = rom[q]
            q += 1
            if a != esc:
                o.append(a)
            else:
                n = rom[q]
                q += 1
                if n == 0:
                    return bytes(o), q
                o += bytes((rom[q],)) * n
                q += 1
            if len(o) > lim:
                return None
    except IndexError:
        return None

def dwrl_decompress(rom, off):
    r = dwrl_stream(rom, off)
    return (r[0], r[1] - off) if r else None

def dwrl_compress(data):
    d = bytes(data)
    if not 1 <= len(d) <= 0x400:
        raise ValueError('Розмір даних має бути від 1 до 1024 байт (буфер гри — 64 тайли).')
    cnt = [0] * 256
    for b in d:
        cnt[b] += 1
    esc = min(range(256), key=lambda v: (cnt[v], v != 0xFF))
    o = bytearray((esc,))
    i = 0
    n = len(d)
    while i < n:
        v = d[i]
        j = i
        while j < n and d[j] == v and j - i < 255:
            j += 1
        L = j - i
        if L >= 4 or v == esc:
            o += bytes((esc, L, v))
        else:
            o += bytes((v,)) * L
        i = j
    o += bytes((esc, 0))
    return bytes(o)

def dwrl_scan(rom):
    rom = bytes(rom)
    if _DWRL_SIG not in rom[:0x4000]:
        return []
    nb = len(rom) // 0x4000
    res = []
    for b in range(1, nb):
        base = b * 0x4000
        ents = []
        lo = 0x8000
        i = 0
        while i < 32 and 0x4000 + 2 * i < lo:
            a = rom[base + 2 * i] | rom[base + 2 * i + 1] << 8
            if not 0x4000 + 2 * i + 2 <= a < 0x8000:
                break
            lo = min(lo, a)
            ents.append(base + a - 0x4000)
            i += 1
        # таблиця має стояти перед даними; записи після графіки можуть бути іншими ресурсами
        # (Adventure Island: у банку 7 за вісьмома блоками графіки йдуть інші дані)
        if len(ents) < 2 or 0x4000 + 2 * len(ents) > lo:
            continue
        # у таблиці бувають і інші ресурси; графіка — рівно 1 КБ і не заходить на наступний запис
        tg = sorted(set(ents)) + [base + 0x4000]
        got = []
        for t, nx in zip(tg, tg[1:]):
            r = dwrl_stream(rom, t)
            if r and len(r[0]) == 0x400 and r[1] <= nx:
                got.append([t, 0x400, r[1] - t, 'dwrl', None])
        if len(got) < 2:
            continue
        res += got
    seen = {e[0] for e in res}
    # таблиці карт рівнів усередині банку (Duck Tales: банк 1): перший запис указує одразу за таблицю,
    # усі записи розпаковуються в однаковий розмір (±1 байт)
    for b in range(1, nb):
        base = b * 0x4000
        t = base
        while t < base + 0x3FF0:
            a0 = rom[t] | rom[t + 1] << 8
            k = a0 - (t - base + 0x4000)
            if not (8 <= k <= 64 and not k % 2):
                t += 1
                continue
            k //= 2
            got = []
            for i in range(k):
                a = rom[t + 2 * i] | rom[t + 2 * i + 1] << 8
                if not 0x4000 <= a < 0x8000:
                    break
                o = base + a - 0x4000
                r = dwrl_stream(rom, o)
                if not r or (r[1] - 1) // 0x4000 != b:
                    break
                got.append((o, len(r[0]), r[1] - o))
            if len(got) == k and got[0][1] >= 0x100 and max(g[1] for g in got) - min(g[1] for g in got) <= 1:
                for o, n, c in got:
                    if o not in seen:
                        seen.add(o)
                        res.append([o, n, c, 'dwrl', None])
                t = max(o + c for o, n, c in got)
                continue
            t += 1
    # код: LD A,банк / LD [$2000],A … LD HL,блок / LD DE,… / CALL розпаковувача
    dec = rom.find(_DWRL_SIG)
    for m in _re.finditer(rb'\x3e(.)\xea\x00\x20(?:\xe0.)?\x21(..)\x11..\xcd(..)', rom[:0x4000], _re.S):
        if (m.group(3)[0] | m.group(3)[1] << 8) != dec:
            continue
        bk = m.group(1)[0]
        a = m.group(2)[0] | m.group(2)[1] << 8
        if 0 < bk < nb and 0x4000 <= a < 0x8000:
            o = bk * 0x4000 + a - 0x4000
            r = dwrl_stream(rom, o)
            if r and o not in seen and len(r[0]) >= 0x100:
                seen.add(o)
                res.append([o, len(r[0]), r[1] - o, 'dwrl', None])
    res.sort(key=lambda e: e[0])
    return res

_GBCAP_SIG = bytes.fromhex('a7c8cb7f2812e67f4f2ae56f26ff19')

class CapcomTableFmt(Fmt):
    """Capcom LZ (GBA/SNES), Capcom MMX, Capcom BoF/BoF2: блоки з таблиць гри."""

    def is_table(self, e):
        return len(e) > 4 and isinstance(e[4], tuple)

    def meta_lines(self, app, e):
        if snes_table(e):
            tab, idx, hdr, taddr, hi = snes_meta(e)
            fast = bool(app.rom[tab + idx * 5 + (4 if entry_fmt(e) == 'mmx' else 2)] & 0x80)
            return ['табл. $%06X #%d  ·  $%06X' % (taddr, idx, off_to_lorom(e[0], hdr, fast or entry_fmt(e) == 'bof2', hi))]
        if self.is_table(e):
            tab, idx, base = e[4]
            return ['табл. %s #%d' % (hx(tab), idx)]
        return None

    def update_table_entry(self, app, entry, target, data_len, mode2):
        kind = entry_fmt(entry)
        if self.is_table(entry) and kind == 'mmx':
            tab, idx, hdr, taddr, hi = snes_meta(entry)
            fast = bool(app.rom[tab + idx * 5 + 4] & 0x80)
            addr = off_to_lorom(target, hdr, fast, hi)
            struct.pack_into('<H', app.rom, tab + idx * 5, data_len)
            app.rom[tab + idx * 5 + 2:tab + idx * 5 + 5] = addr.to_bytes(3, 'little')
            return ', оновлено запис #%d у таблиці $%06X' % (idx, taddr)
        if kind == 'bof2':
            tab, idx, hdr, taddr, hi = snes_meta(entry)
            o = target - hdr
            app.rom[tab + idx * 5:tab + idx * 5 + 3] = bytes((o & 0xFF, (o >> 8) & 0xFF, ((o >> 16) & 0x3F) | (0x40 if mode2 else 0)))
            struct.pack_into('<H', app.rom, tab + idx * 5 + 3, data_len)
            return ', оновлено запис #%d у таблиці $%06X' % (idx, taddr)
        if snes_table(entry):
            tab, idx, hdr, taddr, hi = snes_meta(entry)
            fast = bool(app.rom[tab + idx * 5 + 2] & 0x80)
            addr = off_to_lorom(target, hdr, fast, hi)
            app.rom[tab + idx * 5:tab + idx * 5 + 3] = addr.to_bytes(3, 'little')
            struct.pack_into('<H', app.rom, tab + idx * 5 + 3, data_len)
            return ', оновлено запис #%d у таблиці $%06X' % (idx, taddr)
        if self.is_table(entry):
            tab, idx, base = entry[4]
            struct.pack_into('<IH', app.rom, tab + idx * 8, target - base, data_len)
            return ', оновлено запис #%d у таблиці %s' % (idx, hx(tab))
        return None

    def _base_bad(self, dlg, tgt):
        return dlg.table and self.kind == 'capcom' and len(dlg.entry[4]) == 3 and tgt < dlg.entry[4][2]

    def target_problem(self, dlg, tgt):
        if self._base_bad(dlg, tgt):
            return ('Адреса має бути не меншою за базу архіву %s: гра рахує зсув від неї.' % hx(dlg.entry[4][2]), True)
        return None

    def go_check(self, dlg, tgt, blob):
        if self._base_bad(dlg, tgt):
            return ('Не можна вставити', 'Таблиця гри не дозволяє такої вставки — подробиці в рамці внизу вікна.')
        return None

class CapcomBoFFmt(CapcomTableFmt):
    """Capcom BoF / BoF2: довжина стиснених даних трохи залежить від адреси (межі банків)."""

    @property
    def SLACK(self):
        return {'bofm': 32, 'bof2': 64}[self.kind]

    def pack_for(self, rom, e, data):
        if self.kind != 'bof2':
            return Fmt.pack_for(self, rom, e, data)
        # перевірка блоків записує в таблицю режим 2 (як і вставка без діалогу) — тож і стискаємо режимом 2
        d = bytes(data) + b'\0' * (-len(data) & 15)
        hdr = snes_copier_header(rom)
        b = _bof2_mode2(d, (e[0] - hdr) & 0xFFFF)
        if len(b) > e[2]:                       # не поміститься — піде в кінець ROM
            b = _bof2_mode2(d, (((len(rom) + 3) & ~3) - hdr) & 0xFFFF)
        return b

    def blob(self, dlg, d, comp):
        tgt = parse_hex(dlg.v_target.get())
        pos = ((tgt or 0) - snes_copier_header(dlg.app.rom)) & (0x7FFF if self.kind == 'bofm' else 0xFFFF)
        key = (comp, len(d), pos)
        if key not in dlg.cache:
            try:
                if self.kind == 'bof2':
                    b2, modes = bof2_compress(d, pos)
                    dlg.cache[key] = (b2, None)
                    dlg.cache[key + ('mode',)] = modes
                else:
                    dlg.cache[key] = (bofm_compress(d, pos), None)
            except ValueError as ex:
                dlg.cache[key] = (bytes(d), str(ex))
        blob, dlg.err = dlg.cache[key]
        dlg.mode2 = dlg.cache.get(key + ('mode',), True)
        return blob

class Capcom8Fmt(Fmt):
    """Capcom 8 (Aladdin, SNES)."""
    SNES_POINTERS = True

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        # записи з іншим розміром читають кілька блоків поспіль — їх не чіпаємо
        off = e[0]
        res = []
        for p in find_pointers_snes(app.rom, off):
            ok = cap8_record_size_pos(app.rom, p, e[1]) is not None
            other = any(0 <= q and q + 2 <= len(app.rom) and (app.rom[q] | (app.rom[q + 1] << 8)) and
                        not (app.rom[q] | (app.rom[q + 1] << 8)) & 31 for q in (p - 2, p + 3))
            if ok or not other:
                res.append(p)
        return res

    def extra_warnings(self, dlg, d):
        out = []
        off, size, clen = dlg.entry[:3]
        if len(d) % 32:
            out.append(('Розмір не кратний 32 байтам. Гра його прийме, але Rozpack після повторного '
                        'відкриття ROM може не знайти цей блок — краще вставляти цілі тайли.', True))
        if any(e[0] != off and e[0] < off + clen and off < e[0] + e[2] for e in dlg.app.entries):
            out.append(('Цей блок перекривається з іншими (гра читає кілька блоків поспіль). '
                        'Після зміни перевірте сусідні блоки в грі.', True))
        return out

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        size = entry[1]
        if data_len is not None and data_len != size:
            ps = find_pointers_snes(app.rom, target)
            ns = 0
            for p in ps:
                q = cap8_record_size_pos(app.rom, p, size)
                if q is not None:
                    struct.pack_into('<H', app.rom, q, data_len)
                    ns += 1
            if ns:
                return ', оновлено розмір у записах: %d' % ns
        return ''

    def reprobe(self, app, e):
        r = cap8_decompress(app.rom, e[0], e[1])
        return [e[0], e[1], r[1], 'cap8', None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        off, size, clen = entry[:3]
        out = []
        keep = target != off and any(e[0] == off for e in found)
        r = cap8_decompress(app.rom, target, data_len if data_len is not None else size)
        if r:
            out.append([target, len(r[0]), r[1], 'cap8', None])
        if target != off and not keep and not (off < end and target < off + clen):
            r = cap8_decompress(app.rom, off, size)     # старий блок лишився на місці
            if r:
                out.append([off, size, r[1], 'cap8', None])
        return out

class CapcomGBFmt(Fmt):
    pass

class CapcomOraFmt(Fmt):
    """Capcom (Zelda: Oracle): режим і кількість рядків записано в заголовках гри."""
    WARN_BIGGER = True

    def in_place_err(self, dlg):
        return 'ROM заповнений повністю, а банк у заголовках гри — лише 6 біт.'

    def update_tables(self, app, entry, blob, data_len):
        if len(entry) > 4 and isinstance(entry[4], tuple):
            mode = _OOSZ_MODE.get(bytes(blob), 3)
            rows = (data_len or entry[1]) // 16
            for p in entry[4]:
                app.rom[p] = (mode << 6) | (app.rom[p] & 0x3F)
                app.rom[p + 5] = (app.rom[p + 5] & 0x80) | ((rows - 1) & 0x7F)

class CapcomDWFmt(Fmt):
    """RLE з маркером: на блок указує таблиця 16-бітних адрес на початку його банку, тож блок можна
    перенести у вільне місце (FF) того самого банку."""
    WARN_BIGGER = True

    def _refs(self, app, e):
        rom = app.rom
        base = e[0] // 0x4000 * 0x4000
        if not base:
            return []
        a = e[0] - base + 0x4000
        res = []
        lo = 0x8000
        i = 0
        while i < 32 and 0x4000 + 2 * i < lo:
            v = rom[base + 2 * i] | rom[base + 2 * i + 1] << 8
            if not 0x4000 + 2 * i + 2 <= v < 0x8000:
                break
            lo = min(lo, v)
            if v == a:
                res.append(base + 2 * i)
            i += 1
        return res

    def pointers(self, app, e):
        return self._refs(app, e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x4000

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._refs(app, e):
            return None
        lo = e[0] // 0x4000 * 0x4000
        hi = min(lo + 0x4000, len(app.rom))
        z = hi
        while z > lo and app.rom[z - 1] == 0xFF:
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = z + 1
        return t if t + len(dlg.blob()) <= hi else None

    def end_target(self, dlg):
        t = self.free_target(dlg)
        return t if t is not None else dlg.entry[0]

    def _problem(self, dlg, tgt):
        e = dlg.entry
        if tgt == e[0]:
            return None
        n = len(dlg.blob())
        bk = e[0] // 0x4000
        if tgt // 0x4000 != bk or (tgt + n - 1) // 0x4000 != bk:
            return ('Таблиця адрес гри лежить на початку банку й зберігає лише 16-бітні адреси: блок можна '
                    'перенести тільки в межах банку %02X (%s–%s).' % (bk, hx(bk * 0x4000), hx(bk * 0x4000 + 0x3FFF)))
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.avail():
            if not self._refs(dlg.app, dlg.entry):
                return ('Не поміщається', 'Стиснені дані довші за оригінальний блок і перезаписали б сусідні '
                        'дані, а перенести блок не можна: його адреса записана в коді чи таблиці всередині банку.')
            return ('Не поміщається', 'Стиснені дані довші за оригінальний блок і перезаписали б сусідні дані, '
                    'а вільного місця в банку %02X для перенесення не вистачає.' % (tgt // 0x4000))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = target % 0x4000 + 0x4000
        for p in ptrs:
            app.rom[p], app.rom[p + 1] = a & 0xFF, a >> 8
        if set(self._refs(app, entry)) <= set(ptrs):
            app.rom[entry[0]:entry[0] + entry[2]] = b'\xFF' * entry[2]     # старий блок більше не потрібен
        return len(ptrs)


# =====================================================================
#  SNES: Demon's Crest — тайли поблоково по 16 байтів: [маски][маски][байт заповнення] +
#  байти як є. Дві маски дають 4 півбайти — по одному на 4 байти виводу (біт 3 — 1-й байт …
#  біт 0 — 4-й); біт 1 — байт береться з потоку, 0 — байт заповнення.
#  Тайли фонів — шматки по 32 блоки (512 байт) з таблиці 3-байтових адрес (вони лежать поспіль);
#  спрайти — записи [адреса][банк][к-сть] (к-сть × 8 блоків). Адреси — LoROM.
# =====================================================================
_DC_UNIT = _re.compile(rb'\xa9\x00\xeb\x20(..)\x85\x00\x20\1\x85\x01\x20\1\x85\x02', _re.S)
_DC_SPR = _re.compile(rb'\xbf(..)(.)\x85\x10\xbf(..)\2\x29\xff\x00\x85\x12\xbf(..)\2\x29\xff\x00\x85\x18', _re.S)
_DC_BG = _re.compile(rb'\xbf(..)(.)\x85\x10\xbf(..)\2\x29\xff\x00\x85\x12\xb9\x02\x00\x29\xff\x00\x85\x18', _re.S)


def _dc_f2s(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def dc_units(r, q, n):
    out = bytearray()
    try:
        for _ in range(n):
            h0, h1, fill = r[q], r[q + 1], r[q + 2]
            q += 3
            for nib in (h0 >> 4, h0 & 15, h1 >> 4, h1 & 15):
                for k in range(4):
                    if nib & (8 >> k):
                        out.append(r[q])
                        q += 1
                    else:
                        out.append(fill)
    except IndexError:
        return None
    return bytes(out), q


def dc_encode(data):
    d = bytes(data)
    if len(d) % 16:
        raise ValueError('Розмір даних має бути кратним 16 байтам.')
    out = bytearray()
    for b in range(0, len(d), 16):
        u = d[b:b + 16]
        cnt = {}
        for x in u:
            cnt[x] = cnt.get(x, 0) + 1
        fill = max(sorted(cnt), key=lambda x: cnt[x])
        masks = []
        lits = bytearray()
        for g in range(4):
            m = 0
            for k in range(4):
                x = u[4 * g + k]
                if x != fill:
                    m |= 8 >> k
                    lits.append(x)
            masks.append(m)
        out += bytes((masks[0] << 4 | masks[1], masks[2] << 4 | masks[3], fill)) + lits
    return bytes(out)


def _dc_ptr(off):
    return 0x8000 | (off & 0x7FFF), 0x80 | (off >> 15)


def dc_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    if not _DC_UNIT.search(r, hdr, hdr + 0x10000):
        return []
    res = []
    taken = set()
    m = _DC_BG.search(r)
    if m:
        t = hdr + _dc_f2s(m.group(2)[0] << 16 | m.group(1)[0] | m.group(1)[1] << 8)
        ch = []
        for i in range(8192):
            p = t + 3 * i
            lo = r[p] | r[p + 1] << 8
            bk = r[p + 2]
            if bk < 0x80 or lo < 0x8000:
                break
            ch.append((hdr + _dc_f2s(bk << 16 | lo), p))
        info = []
        for o, p in ch:
            x = dc_units(r, o, 32)
            if not x:
                break
            info.append((o, p, x))
        # серії шматків, що йдуть поспіль, по 32 шматки (16 КБ)
        run = []

        def flush():
            if run:
                o0 = run[0][0]
                end = run[-1][2][1]
                data = b''.join(x[0] for _, _, x in run)
                res.append([o0, len(data), end - o0, 'dcbg', {'p': tuple(p for _, p, _ in run)}])
                for o, _, _ in run:
                    taken.add(o)
                run.clear()
        for it in info:
            if run and (it[0] != run[-1][2][1] or len(run) >= 32):
                flush()
            run.append(it)
        flush()
    m = _DC_SPR.search(r)
    if m:
        t = hdr + _dc_f2s(m.group(2)[0] << 16 | m.group(1)[0] | m.group(1)[1] << 8)
        for i in range(1024):
            p = t + 4 * i
            lo = r[p] | r[p + 1] << 8
            bk = r[p + 2]
            c = r[p + 3]
            if bk < 0x80 or lo < 0x8000 or not c:
                break
            o = hdr + _dc_f2s(bk << 16 | lo)
            if o in taken:
                continue
            x = dc_units(r, o, c * 8)
            if x:
                taken.add(o)
                res.append([o, len(x[0]), x[1] - o, 'dcsp', {'p': (p,), 'n': c * 8}])
    res.sort()
    return res


def dc_unpack(rom, e):
    if e[3] == 'dcsp':
        x = dc_units(rom, e[0], e[4]['n'])
        return (x[0], x[1] - e[0]) if x else None
    out = bytearray()
    q = e[0]
    for p in e[4]['p']:
        o = snes_copier_header(rom) + _dc_f2s(rom[p + 2] << 16 | rom[p] | rom[p + 1] << 8)
        x = dc_units(rom, o, 32)
        if not x:
            return None
        out += x[0]
        q = x[1]
    return bytes(out), q - e[0]


class CapcomDCFmt(Fmt):
    """Demon's Crest: тайли фонів — лише на місце (адреси шматків у таблиці переписуються);
    спрайти можна переносити (адреса в записі таблиці спрайтів)."""

    SNES_POINTERS = True

    def in_place(self, dlg):
        return dlg.entry[3] == 'dcbg'

    def in_place_err(self, dlg):
        return 'адреси його шматків записано в таблиці фонів гри.'

    def pointers(self, app, e):
        return list(e[4]['p']) if e[3] == 'dcsp' else []

    def repoint(self, app, entry, target, ptrs):
        a, b = _dc_ptr(target - snes_copier_header(app.rom))
        n = 0
        for p in ptrs:
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = a >> 8
            app.rom[p + 2] = b
            n += 1
        return n

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if entry[3] != 'dcsp' or any(f[0] == target for f in found):
            return []
        x = dc_units(app.rom, target, entry[4]['n'])
        return [[target, len(x[0]), x[1] - target, 'dcsp', entry[4]]] if x else []

    def blob(self, dlg, d, comp):
        e = dlg.entry
        key = ('dc', bytes(d))
        if key not in dlg.cache:
            if len(d) != e[1]:
                dlg.cache[key] = (b'', 'Розмір цього блоку задає гра: потрібно рівно %d байт.' % e[1])
            else:
                dlg.cache[key] = (dc_encode(d), None)
        blob, dlg.err = dlg.cache[key]
        return blob

    def update_tables(self, app, entry, blob, data_len):
        if entry[3] != 'dcbg':
            return
        hdr = snes_copier_header(app.rom)
        pos = entry[0]
        for p in entry[4]['p']:
            a, b = _dc_ptr(pos - hdr)
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = a >> 8
            app.rom[p + 2] = b
            pos = dc_units(app.rom, pos, 32)[1]

    def reprobe(self, app, e):
        x = dc_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def _gbcap_scan(rom, opt):
    """Capcom GB: формат без заголовка — шукаємо, лише якщо в коді є розпаковувач. Кандидати, що перекриваються,
    розв'язуються так: спершу ті, перед якими стоїть байт кількості тайлів (так гра зберігає графіку), далі — раніші."""
    n = len(rom)
    if rom.find(_GBCAP_SIG) < 0:
        return []
    max_size = min(opt['max_size'] if opt['size_limit'] else 0x4000, 0x4000)
    min_size = opt['min_size'] if opt['size_limit'] else 1
    div = opt['divisor'] if opt['divisible'] else 0
    progress, cancel = opt.get('progress'), opt.get('cancel')
    cands = []
    for o in range(0x150, n):
        if o & 0x3FFF == 0:
            if progress:
                progress(o / n * 0.9)
            if cancel and cancel():
                return None
        r = gbcap_probe(rom, o, max_size)
        if r:
            size, clen = r
            if size < min_size or (div and size % div):
                continue
            cands.append((o, size, clen))
    cands.sort(key=lambda c: (1 if rom[c[0] - 1] * 16 == c[1] else 0, -c[0]), reverse=True)
    taken = []
    res = []
    for o, size, clen in cands:
        e = o + clen
        k = bisect.bisect_left(taken, (o,))
        if any(0 <= j < len(taken) and taken[j][0] < e and o < taken[j][1] for j in (k - 1, k)):
            continue
        bisect.insort(taken, (o, e))
        res.append([o, size, clen, 'gbcap', None])
    return res


# =====================================================================
#  Capcom LZ (Final Fight 3, SNES): [FE][u16 кількість токенів] + групи: байт прапорців (молодший біт
#  першим, 1 — байт як є); посилання — 2 байти: біти 0–11 — відстань − 1, біти 12–15 — довжина − 2
#  (3–17); якщо там 0 — ще байт: довжина − 18 (18–273). Копіювання — MVN, у межах 64 КБ.
#  Вказівники: команда скрипта 4D [адреса][куди], код LDA #/STA $1E04…$1E06 і таблиці 16-бітних
#  зсувів на початку банку.
# =====================================================================
_CFF3_SIG = _re.compile(rb'\xc2\x20\xb7.\xc8\x29\xff\x0f\x1a\x85.\x8a\x38\xe5.\x85.\xb7.\xc8\x29\xf0\x00\xd0', _re.S)


def cff3_decompress(rom, off, max_out=0x10000):
    n = len(rom)
    if off + 4 > n or rom[off] != 0xFE:
        return None
    cnt = rom[off + 1] | (rom[off + 2] << 8)
    if not cnt:
        return None
    p = off + 3
    out = bytearray()
    t = 0
    try:
        while t < cnt:
            f = rom[p]
            p += 1
            for _ in range(8):
                if t >= cnt:
                    break
                t += 1
                if f & 1:
                    out.append(rom[p])
                    p += 1
                else:
                    d = ((rom[p] | (rom[p + 1] << 8)) & 0xFFF) + 1
                    h = rom[p + 1] >> 4
                    p += 2
                    if h:
                        ln = h + 2
                    else:
                        ln = rom[p] + 18
                        p += 1
                    if d > len(out):
                        return None
                    for _ in range(ln):
                        out.append(out[-d])
                f >>= 1
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), p - off


def cff3_compress(data):
    data = bytes(data)
    n = len(data)
    if not n or n > 0x10000:
        raise ValueError('Розмір даних має бути від 1 до 65536 байтів.')
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    heads = {}
    prev = [-1] * n
    for i in range(n):
        c0 = cost[i]
        if c0 + 9 < cost[i + 1]:
            cost[i + 1] = c0 + 9
            how[i + 1] = (0, 0)
        if i + 3 <= n:
            key = data[i:i + 3]
            j = heads.get(key, -1)
            best = bd = steps = 0
            lim = min(273, n - i)
            while j >= 0 and i - j <= 4096 and steps < 64:
                m = 3
                while m < lim and data[j + m] == data[i + m]:
                    m += 1
                if m > best:
                    best, bd = m, i - j
                    if m == lim:
                        break
                j = prev[j]
                steps += 1
            Ls = list(range(3, min(best, 17) + 1))
            if best > 17:
                Ls += list(range(max(18, best - 16), best + 1))
            for L in Ls:
                c = c0 + (17 if L <= 17 else 25)
                if c < cost[i + L]:
                    cost[i + L] = c
                    how[i + L] = (L, bd)
            prev[i] = heads.get(key, -1)
            heads[key] = i
    toks = []
    i = n
    while i > 0:
        L, d = how[i]
        if L:
            toks.append((L, d))
            i -= L
        else:
            toks.append((0, data[i - 1]))
            i -= 1
    toks.reverse()
    if len(toks) > 0xFFFF:
        raise ValueError('Забагато токенів для Capcom FF3.')
    out = bytearray((0xFE, len(toks) & 0xFF, len(toks) >> 8))
    for g in range(0, len(toks), 8):
        f = 0
        body = bytearray()
        for b, (L, v) in enumerate(toks[g:g + 8]):
            if not L:
                f |= 1 << b
                body.append(v)
            elif L <= 17:
                w = (v - 1) | ((L - 2) << 12)
                body += bytes((w & 0xFF, w >> 8))
            else:
                w = v - 1
                body += bytes((w & 0xFF, w >> 8, L - 18))
        out.append(f)
        out += body
    return bytes(out)


def _cff3_addr(a):
    """24-бітна адреса HiROM → зсув (без заголовка) або None."""
    b = a >> 16
    if 0xC0 <= b or 0x40 <= b < 0x7E:
        return a & 0x3FFFFF
    return None


def cff3_refs(body, cand):
    """{блок: [(позиція, вид, дод.)]}: 's' — команда 4D, 'c' — код (позиції lo, hi, bank), 't' — таблиця банку."""
    refs = {}
    for m in _re.finditer(rb'\x4d(?=(...)(...))', body, _re.S):
        a = int.from_bytes(m.group(1), 'little')
        o = _cff3_addr(a)
        dst = int.from_bytes(m.group(2), 'little')
        if o in cand and 0x7E <= dst >> 16 <= 0x7F:
            refs.setdefault(o, []).append((m.start() + 1, 's', 0))
    for m in _re.finditer(rb'\xa9(.)\x8d\x04\x1e\xa9(.)\x8d\x05\x1e\xa9(.)\x8d\x06\x1e', body, _re.S):
        o = _cff3_addr(m.group(1)[0] | (m.group(2)[0] << 8) | (m.group(3)[0] << 16))
        if o in cand:
            refs.setdefault(o, []).append((m.start() + 1, 'c', 0))
    for bk in range(0, len(body), 0x10000):
        k = 0
        offs = []
        while bk + 2 * k + 2 <= len(body) and k < 256:
            w = body[bk + 2 * k] | (body[bk + 2 * k + 1] << 8)
            if bk + w not in cand:
                break
            offs.append(w)
            k += 1
        if k >= 3 and offs[0] == 2 * k:          # таблиця одразу перед першим блоком
            for q, w in enumerate(offs):
                refs.setdefault(bk + w, []).append((bk + 2 * q, 't', bk))
    return refs


def cff3_scan(rom):
    if not snes_is_hirom(rom):
        return []
    hdr = snes_copier_header(rom)
    body = rom[hdr:]
    if not _CFF3_SIG.search(body, 0, min(len(body), 0x40000)):
        return []
    cand = {}
    for m in _re.finditer(rb'\xfe', body):
        o = m.start()
        r = cff3_decompress(body, o)
        if r and len(r[0]) >= 64 and r[1] <= len(r[0]) + len(r[0]) // 8 + 4:
            cand[o] = (len(r[0]), r[1])
    refs = cff3_refs(body, cand)
    ok = set(refs)
    ends = {o + cand[o][1]: o for o in cand}
    grew = True
    while grew:                                    # блоки впритул до прийнятих
        grew = False
        for o, (u, c) in cand.items():
            if o not in ok and (o in ends and ends[o] in ok or o + c in ok):
                ok.add(o)
                grew = True
    # ланцюжки без вказівників (≥ 3 блоки поспіль)
    for o in sorted(cand):
        if o in ok or o in ends:
            continue
        chain = [o]
        while chain[-1] + cand[chain[-1]][1] in cand:
            chain.append(chain[-1] + cand[chain[-1]][1])
        if len(chain) >= 3:
            ok.update(chain)
    res = []
    last = -1
    for o in sorted(ok):
        if o < last:
            continue
        u, c = cand[o]
        res.append([hdr + o, u, c, 'cff3', tuple((hdr + p, k, (hdr + x) if k == 't' else 0) for p, k, x in refs.get(o, ()))])
        last = o + c
    return res


class CapcomFF3Fmt(Fmt):
    """Final Fight 3: вказівники знайдено під час сканування (мета-дані блока)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(r[0] for r in self._refs(e))

    def _range(self, dlg):
        lo, hi = 0, len(dlg.app.rom) + 0x400000
        for p, k, x in self._refs(dlg.entry):
            if k == 't':                           # 16-бітна таблиця: лише в межах свого банку
                lo, hi = max(lo, x), min(hi, x + 0x10000)
        return lo, hi

    def free_target(self, dlg):
        lo, hi = self._range(dlg)
        if hi - lo > 0x10000:
            return NotImplemented
        need = len(dlg.blob())
        i = dlg.app.rom.find(b'\xff' * need, lo, min(hi, len(dlg.app.rom)))
        return i if i >= 0 else None

    def target_problem(self, dlg, tgt):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi:
            return ('На блок вказує таблиця зсувів банку: нове місце має бути в межах %s–%s.' % (hx(lo), hx(hi - 1)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi:
            return ('Задалеко', 'Таблиця гри дозволяє перенести блок лише в межах %s–%s.' % (hx(lo), hx(hi - 1)))
        return None

    def repoint(self, app, entry, target, ptrs):
        t = target - snes_copier_header(app.rom)
        n = 0
        for p, k, x in self._refs(entry):
            if p not in ptrs:
                continue
            if k == 's':
                hi_ = app.rom[p + 2] & 0xC0
                app.rom[p:p + 3] = ((t & 0x3FFFFF) | (hi_ << 16)).to_bytes(3, 'little')
            elif k == 'c':
                hi_ = app.rom[p + 10] & 0xC0
                app.rom[p] = t & 0xFF
                app.rom[p + 5] = (t >> 8) & 0xFF
                app.rom[p + 10] = hi_ | (t >> 16)
            else:
                if not x <= target < x + 0x10000:
                    continue
                app.rom[p:p + 2] = ((target - x) & 0xFFFF).to_bytes(2, 'little')
            n += 1
        return n

    def reprobe(self, app, e):
        r = cff3_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'cff3', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = cff3_decompress(app.rom, target)
        return [[target, len(r[0]), r[1], 'cff3', entry[4] if len(entry) > 4 else None]] if r else []



# =====================================================================
#  SNES: Final Fight 2 — Capcom LZ: [u16 N — скільки байтів потоку далі] + потік: прапорці
#  старшим бітом уперед (1 — байт як є), посилання b1 b2: відстань ((b1>>4)<<8)|b2,
#  довжина (b1 & 15) + 3. Розпаковка триває, доки не прочитано N байтів (останній токен
#  буває «сміттям» за межами — його пропускаємо). Адреси — 3-байтові LoROM у таблицях
#  (крок 3) і безпосередні значення в коді перед JSR на розпаковувач.
# =====================================================================
_FF2_DEC = _re.compile(rb'\x8b\xe2\x20\xa5\x05\x48\xab\xc2\x10\xa6\x03\xa9\x54\x85\x0d\xa5\x08\x85\x0e\x85\x0f\xa9\x6b\x85\x10', _re.S)


def ff2_junk(r, o):
    """Останній токен-«сміття» (посилання за межі виводу), який гра все одно виконує, або None."""
    try:
        n = r[o] | r[o + 1] << 8
        q = o + 2
        end = q + n
        ln = nb = fl = 0
        while q < end:
            if not nb:
                fl = r[q]
                q += 1
                nb = 8
                if q >= end:
                    return None
            bit = fl & 0x80
            fl = (fl << 1) & 0xFF
            nb -= 1
            if bit:
                q += 1
                ln += 1
            else:
                if q + 2 > end:
                    return None
                b1, b2 = r[q], r[q + 1]
                q += 2
                d = ((b1 >> 4) << 8) | b2
                if not d or d > ln:
                    return bytes((b1, b2)) if q >= end else None
                ln += (b1 & 15) + 3
    except IndexError:
        return None
    return None


def ff2_decompress(r, o, maxo=0x10000):
    try:
        n = r[o] | r[o + 1] << 8
        if not n:
            return None
        q = o + 2
        end = q + n
        out = bytearray()
        nb = fl = 0
        while q < end:
            if not nb:
                fl = r[q]
                q += 1
                nb = 8
                if q >= end:
                    break
            bit = fl & 0x80
            fl = (fl << 1) & 0xFF
            nb -= 1
            if bit:
                out.append(r[q])
                q += 1
            else:
                b1 = r[q]
                q += 1
                if q >= end:
                    break
                b2 = r[q]
                q += 1
                d = ((b1 >> 4) << 8) | b2
                if not d or d > len(out):
                    if q >= end:
                        break
                    return None
                for _ in range((b1 & 15) + 3):
                    out.append(out[-d])
            if len(out) > maxo:
                return None
        if not out:
            return None
        return bytes(out), q - o
    except IndexError:
        return None


def ff2_compress(data, junk=None):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0x10000:
        raise ValueError('Розмір даних має бути від 1 до 65536 байтів.')
    heads = {}
    best = [None] * n
    for i in range(n):
        if i >= 1:
            pass
        bl = bd = 0
        key = d[i:i + 3]
        if len(key) == 3:
            tries = 0
            for s in reversed(heads.get(key, ())):
                if i - s > 4095 or tries > 4096:
                    break
                tries += 1
                L = 0
                while L < 18 and i + L < n and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s
                    if L == 18:
                        break
        best[i] = (bl, bd)
        heads.setdefault(d[i:i + 3], []).append(i)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd = best[i]
        for L in range(3, bl + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, (L, bd)
        cost[i] = c
        how[i] = h
    body = bytearray()
    i = 0
    nb = 8
    fpos = 0
    while i < n:
        if nb == 8:
            fpos = len(body)
            body.append(0)
            nb = 0
        h = how[i]
        if h is None:
            body[fpos] |= 0x80 >> nb
            body.append(d[i])
            i += 1
        else:
            L, dist = h
            body += bytes((((dist >> 8) << 4) | (L - 3), dist & 0xFF))
            i += L
        nb += 1
    if junk:
        # гра виконує ще й цей останній токен (він дописує байти за кінцем даних) — зберігаємо його
        if nb == 8:
            body.append(0)
        body += bytes(junk)
    if len(body) > 0xFFFF:
        raise ValueError('Стиснені дані задовгі.')
    return struct.pack('<H', len(body)) + bytes(body)


def _ff2_s(off):
    return 0x8000 | (off & 0x7FFF), 0x80 | (off >> 15)


def ff2_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    m = _FF2_DEC.search(r, hdr, hdr + 0x10000)
    if not m:
        return []
    ent = (m.start() - hdr) & 0x7FFF | 0x8000
    call = b'\x20' + struct.pack('<H', ent)
    refs = {}

    def add(o, ref):
        if o not in refs:
            x = ff2_decompress(r, o)
            if not x:
                return
            refs[o] = [x, []]
        refs[o][1].append(ref)
    f = lambda b, a: hdr + _dc_f2s(b << 16 | a)
    i = r.find(call, hdr)
    while i >= 0:
        seg = r[max(hdr, i - 40):i]
        b0 = max(hdr, i - 40)
        mt = _re.search(rb'\xbf(..)(.)\x85\x05\xc2\x20\xbf(..)\2\x85\x03', seg, _re.S) or \
            _re.search(rb'\xbf(..)(.)\x85\x03\xe2\x20\xbf(..)\2\x85\x05', seg, _re.S)
        mc = _re.search(rb'[\xa2\xa9](.)[\x86\x85]\x05\xc2\x20\xa9(..)\x85\x03', seg, _re.S)
        if mt:
            a1 = mt.group(1)[0] | mt.group(1)[1] << 8
            a2 = mt.group(3)[0] | mt.group(3)[1] << 8
            tlo = min(a1, a2)
            t = f(mt.group(2)[0], tlo)
            for k in range(85):
                p = t + 3 * k
                lo = r[p] | r[p + 1] << 8
                bk = r[p + 2]
                if bk < 0x80 or lo < 0x8000:
                    break
                o = f(bk, lo)
                if o >= len(r) or not ff2_decompress(r, o):
                    break
                add(o, ('t', p))
        elif mc:
            lo = mc.group(2)[0] | mc.group(2)[1] << 8
            bk = mc.group(1)[0]
            if bk >= 0x80 and lo >= 0x8000:
                add(f(bk, lo), ('c', b0 + mc.start(2), b0 + mc.start(1)))
        i = r.find(call, i + 1)
    res = []
    end = -1
    for o in sorted(refs):
        x, rf = refs[o]
        if o < end:
            continue
        meta = {'refs': tuple(rf)}
        j = ff2_junk(r, o)
        if j:
            meta['junk'] = j
        res.append([o, len(x[0]), x[1], 'cff2', meta])
        end = o + x[1]
    return res


class CapcomFF2Fmt(Fmt):
    """Final Fight 2: адреси в таблицях і коді — блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [x[1] for x in e[4]['refs']]

    def repoint(self, app, entry, target, ptrs):
        a, b = _ff2_s(target - snes_copier_header(app.rom))
        n = 0
        for x in entry[4]['refs']:
            if x[1] not in ptrs:
                continue
            if x[0] == 't':
                app.rom[x[1]:x[1] + 3] = bytes((a & 0xFF, a >> 8, b))
            else:
                app.rom[x[1]:x[1] + 2] = bytes((a & 0xFF, a >> 8))
                app.rom[x[2]] = b
            n += 1
        return n

    def reprobe(self, app, e):
        x = ff2_decompress(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'cff2', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ff2_decompress(app.rom, target)
        return [[target, len(x[0]), x[1], 'cff2', entry[4]]] if x else []


# =====================================================================
#  Marvel Super Heroes: War of the Gems (SNES, HiROM).
#  1) 'wglz' — LZ: [u16 кількість кроків] + прапорці (байт на 8 кроків, молодшим бітом уперед,
#     1 — байт як є); повтор — слово w: відстань (w & $FFF) + 1, довжина (w >> 12) + 2, а якщо
#     w >> 12 = 0 — наступний байт + $12. Таблиця записів [розмір][адреса 3 байти] у банку $80.
#  2) Виклики JSL розпаковувача з 6 байтами параметрів після нього: [адреса 3][куди 3].
#     Блок із першим байтом $20 — LZSS: [$20][u16 довжина потоку] + прапорці (молодшим бітом
#     уперед, 1 — байт як є), посилання — 2 байти: позиція в кільці (11 бітів), довжина
#     (старші 5 бітів) + 3; кільце 2 КБ із нулів, запис з $7DE.
#     Інакше — тайли з масками: [режим][u16 к-сть тайлів][u16 зсув кодів] + дані + коди тайлів
#     (2 біти на тайл, для 2bpp — 1 біт): 0 — порожній тайл, 1 — маска + ненульові байти,
#     2 — те саме з XOR рядків бітплощини, 3 — тайл як є (режим < $10) або маска з XOR сусідніх
#     байтів. Розмір тайла: режим & $F: 0 — 16, 1 — 32, 2 — 64 байти.
# =====================================================================
_WG_DEC = _re.compile(rb'\xb7\x66\xc8\x4a\x85\x6a\x90\x0f\xb7\x66\xc8\x8d\x80\x21', _re.S)
_WG_TAB = _re.compile(rb'\xb4\x0b\xb9\x02\x00\x85\x66\xb9\x04\x00\x85\x68\xb9\x00\x00\x85\xb2', _re.S)
_WG_SPR = _re.compile(rb'\x8b\x68\xaa\x7a\xab\x8b\xc2\x21\xb9\x01\x00\x85\x00\xb9\x03\x00\x85\x02\xb9\x05\x00\x85\x04', _re.S)
_WG_SCR = _re.compile(rb'\xbe\x01\x00\x86\x38\xbe\x03\x00\x86\x3a\xbe\x05\x00\x86\x3c\x8b\x22', _re.S)
_WG_TS = {0: 16, 1: 32, 2: 64}


def wg_lz_decode(r, o, maxo=0x10000):
    try:
        h = r[o] | r[o + 1] << 8
        if not h:
            return None
        q = o + 2
        out = bytearray()
        fl = 0
        for t in range(h):
            if not t & 7:
                fl = r[q]
                q += 1
            if fl & 1:
                out.append(r[q])
                q += 1
            else:
                w = r[q] | r[q + 1] << 8
                q += 2
                n = w >> 12
                if n:
                    L = n + 2
                else:
                    L = r[q] + 0x12
                    q += 1
                s = len(out) - (w & 0xFFF) - 1
                if s < 0:
                    return None
                for k in range(L):
                    out.append(out[s + k])
                if len(out) > maxo:
                    return None
            fl >>= 1
        return bytes(out), q - o
    except IndexError:
        return None


def _wg_matches(d, maxd, maxl, minl=3, tries=256):
    n = len(d)
    heads = {}
    best = [(0, 0)] * n
    for i in range(n):
        key = d[i:i + 3]
        bl = bd = 0
        if len(key) == 3:
            c = 0
            lim = min(maxl, n - i)
            for s in reversed(heads.get(key, ())):
                if i - s > maxd or c > tries:
                    break
                c += 1
                if bl and (bl >= lim or d[s + bl] != d[i + bl]):
                    continue
                L = 3
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s
                    if L == lim:
                        break
            heads.setdefault(key, []).append(i)
        best[i] = (bl, bd) if bl >= minl else (0, 0)
    return best


def wg_lz_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    best = _wg_matches(d, 4096, 273, tries=4096)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd = best[i]
        for L in range(3, bl + 1):
            v = cost[i + L] + (17 if L <= 17 else 25)
            if v < c:
                c, h = v, (L, bd)
        cost[i] = c
        how[i] = h
    body = bytearray()
    i = t = 0
    fpos = 0
    while i < n:
        if not t & 7:
            fpos = len(body)
            body.append(0)
        h = how[i]
        if h is None:
            body[fpos] |= 1 << (t & 7)
            body.append(d[i])
            i += 1
        else:
            L, dist = h
            if L <= 17:
                body += struct.pack('<H', (dist - 1) | (L - 2) << 12)
            else:
                body += struct.pack('<H', dist - 1)
                body.append(L - 0x12)
            i += L
        t += 1
    if t > 0xFFFF:
        raise ValueError('Забагато кроків стиснення (понад 65535).')
    return struct.pack('<H', t) + bytes(body)


def wg_sz_decode(r, o, maxo=0x10000):
    try:
        if r[o] != 0x20:
            return None
        end = o + 3 + (r[o + 1] | r[o + 2] << 8)
        q = o + 3
        if end <= q:
            return None
        ring = bytearray(2048)
        x = 0x7DE
        out = bytearray()
        fl = nb = 0
        while True:
            if not nb:
                fl = r[q]
                q += 1
                nb = 8
                if q >= end:
                    break
            nb -= 1
            b = fl & 1
            fl >>= 1
            if b:
                c = r[q]
                q += 1
                ring[x] = c
                out.append(c)
                x = (x + 1) & 0x7FF
            else:
                p = (r[q] | r[q + 1] << 8) & 0x7FF
                L = (r[q + 1] >> 3) + 3
                q += 2
                for _ in range(L):
                    c = ring[p]
                    ring[x] = c
                    out.append(c)
                    x = (x + 1) & 0x7FF
                    p = (p + 1) & 0x7FF
            if len(out) > maxo:
                return None
            if q >= end:
                break
        if q != end:
            return None
        return bytes(out), q - o
    except IndexError:
        return None


def wg_sz_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    # кільце 2 КБ із нулів, запис з $7DE: «попередні» $7DE байтів — нулі
    pre = 0x7DE
    S = bytes(pre) + d
    best = _wg_matches(S, 2048 - 34, 34, tries=512)[pre:]
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd = best[i]
        for L in range(3, bl + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, (L, bd)
        cost[i] = c
        how[i] = h
    body = bytearray()
    i = t = 0
    fpos = 0
    while i < n:
        if not t & 7:
            fpos = len(body)
            body.append(0)
        h = how[i]
        if h is None:
            body[fpos] |= 1 << (t & 7)
            body.append(d[i])
            i += 1
        else:
            L, dist = h
            p = (0x7DE + i - dist) & 0x7FF
            body += bytes((p & 0xFF, p >> 8 | (L - 3) << 3))
            i += L
        t += 1
    if len(body) > 0xFFFF:
        raise ValueError('Стиснені дані задовгі.')
    return bytes((0x20,)) + struct.pack('<H', len(body)) + bytes(body)


def wg_tl_decode(r, o, maxo=0x40000):
    try:
        m = r[o]
        t = m & 0x0F
        if m & 0xEC or t not in _WG_TS:
            return None
        n = r[o + 1] | r[o + 2] << 8 or 0x10000
        cp = o + (r[o + 3] | r[o + 4] << 8)
        ts = _WG_TS[t]
        if n * ts > maxo:
            return None
        mb = ts // 8
        q = o + 5
        out = bytearray()
        for k in range(n):
            if t == 0:
                c = (2, 1)[r[cp + (k >> 3)] >> (k & 7) & 1]
            else:
                c = r[cp + (k >> 2)] >> 2 * (k & 3) & 3
            if c == 0:
                out += bytes(ts)
                continue
            if c == 3 and m < 0x10:
                out += r[q:q + ts]
                q += ts
                continue
            mask = int.from_bytes(r[q:q + mb], 'little')
            q += mb
            buf = bytearray(ts)
            for i in range(ts):
                if mask >> i & 1:
                    buf[i] = r[q]
                    q += 1
            if c == 2:
                for g in range(0, ts, 16):
                    for i in range(g + 2, g + 16):
                        buf[i] ^= buf[i - 2]
            elif c == 3:
                for i in range(1, ts):
                    buf[i] ^= buf[i - 1]
            out += buf
        if q > len(r) or q != cp:
            return None
        cend = cp + ((n + 7) >> 3 if t == 0 else (n + 3) >> 2)
        return bytes(out), cend - o
    except IndexError:
        return None


def wg_tl_encode(data, mode):
    d = bytes(data)
    t = mode & 0x0F
    ts = _WG_TS[t]
    if not d or len(d) % ts:
        raise ValueError('Розмір даних має бути кратний %d байтам (розмір тайла).' % ts)
    n = len(d) // ts
    if n > 0x10000:
        raise ValueError('Забагато тайлів.')
    mb = ts // 8

    def masked(buf):
        mask = 0
        lit = bytearray()
        for i, b in enumerate(buf):
            if b:
                mask |= 1 << i
                lit.append(b)
        return mask.to_bytes(mb, 'little') + bytes(lit)
    body = bytearray()
    codes = []
    for k in range(n):
        tile = d[k * ts:(k + 1) * ts]
        cand = []
        if t != 0 and not any(tile):
            cand.append((0, b''))
        cand.append((1, masked(tile)))
        e2 = bytearray(tile)
        for g in range(0, ts, 16):
            for i in range(g + 2, g + 16):
                e2[i] = tile[i] ^ tile[i - 2]
        cand.append((2, masked(e2)))
        if t != 0:
            if mode < 0x10:
                cand.append((3, tile))
            else:
                e3 = bytes([tile[0]] + [tile[i] ^ tile[i - 1] for i in range(1, ts)])
                cand.append((3, masked(e3)))
        c, b = min(cand, key=lambda x: len(x[1]))
        codes.append(c)
        body += b
    cb = bytearray()
    if t == 0:
        for k in range(0, n, 8):
            v = 0
            for j, c in enumerate(codes[k:k + 8]):
                if c == 1:
                    v |= 1 << j
            cb.append(v)
    else:
        for k in range(0, n, 4):
            v = 0
            for j, c in enumerate(codes[k:k + 4]):
                v |= c << 2 * j
            cb.append(v)
    off = 5 + len(body)
    if off > 0xFFFF:
        raise ValueError('Стиснені дані задовгі (понад 64 КБ).')
    return bytes((mode,)) + struct.pack('<HH', n & 0xFFFF, off) + bytes(body) + bytes(cb)


def _wg_hi(off):
    return 0xC00000 | off


def wg_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    res = []
    m = _WG_DEC.search(b)
    t = _WG_TAB.search(b) if m else None
    if t:
        base = t.start() & ~0xFFFF
        lo, hi = base + 0x8000, min(len(b), base + 0x10000) - 5
        best = []
        i = lo
        while i < hi:
            run = []
            j = i
            while j < hi:
                sz = b[j] | b[j + 1] << 8
                bk = b[j + 4]
                if bk < 0xC0 or not sz:
                    break
                o = (b[j + 2] | b[j + 3] << 8 | bk << 16) & 0x3FFFFF
                if o >= len(b):
                    break
                x = wg_lz_decode(b, o)
                if not x or len(x[0]) != sz:
                    break
                run.append((j, o, x))
                j += 5
            if len(run) > len(best):
                best = run
            i = j + 5 if run else i + 1
        if len(best) >= 4:
            seen = {}
            for j, o, x in best:
                seen.setdefault(o, [x, []])[1].append(hdr + j)
            for o in sorted(seen):
                x, ps = seen[o]
                res.append([hdr + o, len(x[0]), x[1], 'wglz', {'tab': tuple(ps)}])
    sp = _WG_SPR.search(b)
    if sp:
        refs = {}
        hits = []
        ents = [sp.start()]
        if sp.start() < 0x10000:
            # переходи-«трампліни» JML на розпаковувач (Magical Quest 3: JSL $80FE54 → JML $80A8FA)
            for bb in (0xC0, 0x80):
                j = b'\x5c' + bytes((sp.start() & 0xFF, sp.start() >> 8, bb))
                i = b.find(j, 0, 0x10000)
                while i >= 0:
                    ents.append(i)
                    i = b.find(j, i + 1, 0x10000)
        for ent in ents:
            for bb in (0xC0, 0x80) if ent < 0x10000 else (0xC0,):
                a = bb << 16 | ent
                call = b'\x22' + bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16))
                i = b.find(call)
                while i >= 0:
                    hits.append(i)
                    i = b.find(call, i + 1)
        for i in sorted(hits):
            p = i + 4
            bk = b[p + 2]
            if bk >= 0xC0:
                o = (b[p] | b[p + 1] << 8 | bk << 16) & 0x3FFFFF
                if o < len(b):
                    refs.setdefault(o, []).append(hdr + p)
        if _WG_SCR.search(b):
            # Magical Quest 3: команди скриптів $2A/$2B [адреса 3][куди 3 (банк $7E/$7F)] —
            # розпакування в буфер WRAM
            for m in _re.finditer(rb'[\x2a\x2b](...)(..[\x7e\x7f])', b, _re.S):
                s3 = m.group(1)
                if s3[2] < 0x80 or (s3[2] < 0xC0 and s3[1] < 0x80):
                    continue
                o = (s3[2] & 0x3F) << 16 | s3[0] | s3[1] << 8
                if o >= len(b) or hdr + m.start() + 1 in refs.get(o, ()):
                    continue
                x = wg_sz_decode(b, o) if b[o] == 0x20 else wg_tl_decode(b, o)
                if x and len(x[0]) >= 32:
                    refs.setdefault(o, []).append(hdr + m.start() + 1)
        blocks = {}
        for o, ps in refs.items():
            x = wg_sz_decode(b, o) if b[o] == 0x20 else wg_tl_decode(b, o)
            if x and x[0]:
                blocks[o] = (x, 'wgsz' if b[o] == 0x20 else 'wgtl', ps)
        if blocks:
            # тайли без знайденого виклику в проміжках між відомими блоками (лише на місці)
            ks = sorted(blocks)
            ends = sorted((o, o + blocks[o][0][1]) for o in ks)
            for (a0, e0), (a1, _) in zip(ends, ends[1:]):
                if a1 - e0 > 0x4000:
                    continue
                o = e0
                while o < a1 - 5:
                    if b[o] in (0x01, 0x02, 0x11, 0x12):
                        x = wg_tl_decode(b, o)
                        if x and o + x[1] <= a1 and len(x[0]) >= 1024:
                            blocks[o] = (x, 'wgtl', [])
                            o += x[1]
                            continue
                    o += 1
            for o in sorted(blocks):
                x, k, ps = blocks[o]
                meta = {'refs': tuple(ps)}
                if k == 'wgtl':
                    meta['mode'] = b[o]
                res.append([hdr + o, len(x[0]), x[1], k, meta])
    res.sort()
    out = []
    end = -1
    for e in res:
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


# =====================================================================
#  Bonkers (SNES, LoROM): той самий формат тайлів із масками, що й 'wgtl' (War of the Gems).
#  Розпаковувач $86F862 (виклик через JSL $80FF14). Адреси блоків: списки завантаження
#  [кількість][адреса (3)][куди (3): банк $00 — VRAM, $7E/$7F — WRAM]… та безпосередні
#  значення LDA #lo / STA $00 / LDA #hi / STA $01 / LDA #банк / STA $02. Блок не може
#  перетинати межу 32-КБ банку LoROM.
# =====================================================================
_BK_SIG = bytes.fromhex('a50248aba400b900008509c220b90100850ab903001865008506')


def _bk_lo(off):
    return 0x800000 | (off >> 15) << 16 | 0x8000 | (off & 0x7FFF)


def bk_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_BK_SIG, 0, min(len(b), 0x100000)) < 0:
        return []
    cache = {}

    def blk(o):
        if o not in cache:
            x = None
            if 0 <= o < len(b) - 5 and b[o] in (0x00, 0x01, 0x02, 0x10, 0x11, 0x12):
                x = wg_tl_decode(b, o)
                if x and (not x[0] or (o + x[1] - 1) >> 15 != o >> 15):
                    x = None
            cache[o] = x
        return cache[o]

    def lo2off(lo, hi, bk):
        if hi < 0x80 or (bk & 0x7F) >= 0x7E:
            return -1
        return (bk & 0x7F) << 15 | (hi & 0x7F) << 8 | lo

    refs = {}
    imm = set()
    for m in _re.finditer(rb'(?=..[\x80-\xff]...)', b, _re.S):
        i = m.start()
        bk = b[i + 2]
        if bk & 0x7F >= 0x7E or b[i + 5] not in (0x00, 0x7E, 0x7F):
            continue
        if b[i + 5] == 0 and b[i + 4] >= 0x80:
            continue                              # VRAM: лише слова $0000–$7FFF
        o = lo2off(b[i], b[i + 1], bk)
        if o >= 0 and blk(o):
            refs.setdefault(o, []).append(hdr + i)
    for m in _re.finditer(rb'\xa9(.)\x85\x00\xa9([\x80-\xff])\x85\x01\xa9(.)\x85\x02', b, _re.S):
        o = lo2off(m.group(1)[0], m.group(2)[0], m.group(3)[0])
        if o >= 0 and blk(o):
            refs.setdefault(o, []).append(hdr + m.start() + 1)
            imm.add(hdr + m.start() + 1)
    blocks = {o: ps for o, ps in refs.items()}
    if not blocks:
        return []
    # блоки без знайденого посилання: щільно за відомими блоками й між ними (лише на місці)
    todo = sorted(blocks)
    seen = set(todo)
    for g in range(0, len(b) - 5, 0x8000):          # банк, що починається з блоку
        if g not in seen:
            x = blk(g)
            if x and len(x[0]) >= 1024 and sum(1 for v in x[0] if v) * 8 > len(x[0]):
                blocks[g] = []
                seen.add(g)
                todo.append(g)
    while todo:
        o = todo.pop()
        e = o + blk(o)[1]
        for g in range(e, min(e + 0x40, len(b) - 5)):
            if g in seen:
                break
            x = blk(g)
            if x and len(x[0]) >= 256 and sum(1 for v in x[0] if v) * 8 > len(x[0]):
                blocks[g] = []
                seen.add(g)
                todo.append(g)
                break
    res = []
    end = -1
    for o in sorted(blocks):
        if o < end:
            continue
        x = blk(o)
        res.append([hdr + o, len(x[0]), x[1], 'wgtl', {'refs': tuple(sorted(set(blocks[o]))), 'mode': b[o], 'lorom': 1,
                    'imm': tuple(p for p in sorted(set(blocks[o])) if p in imm)}])
        end = o + x[1]
    return res


def wg_unpack(rom, e):
    f = {'wglz': wg_lz_decode, 'wgsz': wg_sz_decode, 'wgtl': wg_tl_decode}[e[3]]
    return f(rom, e[0])


class CapcomWGFmt(Fmt):
    """War of the Gems: адреси блоків — у таблиці або в параметрах виклику, тож блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        m = self._m(e)
        return list(m.get('tab', ())) + list(m.get('refs', ()))

    def bank_size(self, dlg):
        return 0x8000 if self._m(dlg.entry).get('lorom') else 0

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(None, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def update_tables(self, app, entry, blob, data_len):
        if entry[3] == 'wglz' and data_len:
            for p in self._m(entry).get('tab', ()):
                struct.pack_into('<H', app.rom, p, data_len & 0xFFFF)

    def repoint(self, app, entry, target, ptrs):
        m = self._m(entry)
        if m.get('lorom'):
            a = _bk_lo(target - snes_copier_header(app.rom))
        else:
            a = _wg_hi(target - snes_copier_header(app.rom))
        n = 0
        for p in m.get('tab', ()):
            if p in ptrs:
                app.rom[p + 2:p + 5] = bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16))
                n += 1
        for p in m.get('refs', ()):
            if p in ptrs:
                if m.get('lorom'):
                    if p in m.get('imm', ()):          # LDA #lo / STA $00 / LDA #hi / STA $01 / LDA #банк
                        app.rom[p] = a & 0xFF
                        app.rom[p + 4] = a >> 8 & 0xFF
                        app.rom[p + 8] = (a >> 16 & 0x7F) | (app.rom[p + 8] & 0x80)
                    else:
                        app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8 & 0xFF, (a >> 16 & 0x7F) | (app.rom[p + 2] & 0x80)))
                else:
                    app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16))
                n += 1
        if target != entry[0] and n == len(self.pointers(app, entry)):
            # старий блок більше ніхто не читає — затираємо, щоб сканер не показував його вдруге
            app.rom[entry[0]:entry[0] + entry[2]] = b'\xff' * entry[2]
        return n

    def reprobe(self, app, e):
        x = wg_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = wg_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  Super Street Fighter II (SNES, HiROM): групи по 16 байтів. Байт 15h — 16 байтів як є; інакше
#  [байт заповнення][маска 16 біт, старший біт першим]: біт 1 — наступний байт як є, 0 — заповнення.
#  Розмір (u16) задає гра; розпаковується ціла кількість груп. Банк із бітами 6–7 = 0 — стиснено.
#  Джерела: списки завантаження (таблиця вказівників на записи [розмір][VRAM][адреса (3)]), пари
#  таблиць [розмір] / [адреса (3)] у коді та безпосередні значення (LDA #розмір / STA $00 / …).
#  Лише заміна на місці (розмір і адреса записані в таблицях гри).
# =====================================================================
_SF_SIG = _re.compile(rb'\xb7\x18\xc9\x15\xf0.\x85\x04\xc8\xb7\x18\x85\x06\xc8\xb7\x18\x85\x07', _re.S)


def sf_decode(r, o, n):
    """(дані, довжина блоку) або None."""
    if not 0 < n <= 0x10000:
        return None
    out = bytearray()
    q = o
    L = len(r)
    while n > 0:
        if q >= L:
            return None
        c = r[q]
        if c == 0x15:
            if q + 17 > L:
                return None
            out += r[q + 1:q + 17]
            q += 17
        else:
            if q + 3 > L:
                return None
            m = r[q + 1] << 8 | r[q + 2]
            q += 3
            k = bin(m).count('1')
            if q + k > L:
                return None
            for b in range(15, -1, -1):
                if m >> b & 1:
                    out.append(r[q])
                    q += 1
                else:
                    out.append(c)
        n -= 16
    return bytes(out), q - o


def sf_encode(data, meta=None):
    data = bytes(data)
    n = (meta or {}).get('n', len(data))
    g = (n + 15) // 16
    if len(data) != g * 16:
        raise ValueError('Розмір даних має лишитися %d байтів.' % (g * 16))
    out = bytearray()
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        cnt = _Counter(b for b in blk if b != 0x15)
        k = 0
        for b in blk:                          # як в оригіналі: найчастіший, з рівних — перший
            if b != 0x15 and cnt[b] > k:
                f, k = b, cnt[b]
        if k >= 3:
            m = 0
            lit = bytearray()
            for j, b in enumerate(blk):
                if b != f:
                    m |= 1 << (15 - j)
                    lit.append(b)
            out += bytes((f, m >> 8, m & 255)) + lit
        else:
            out += b'\x15' + blk
    return bytes(out)


def sf_scan(rom):
    r = bytes(rom)
    if not _SF_SIG.search(r) or not snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    nb = (len(r) - hdr) >> 16
    found = {}

    def off(bk, a):
        if bk & 0xC0:
            return None
        o = hdr + ((bk & 0x3F) << 16 | a)
        return o if o < len(r) else None

    def add(bk, a, n, ref, w=1):
        o = off(bk, a)
        if o is None or n & 1 or not 16 <= n <= 0x10000:
            return False
        x = sf_decode(r, o, n)
        if not x:
            return False
        f = found.setdefault(o, [0, 0, set(), 0])
        f[0] = max(f[0], n)
        f[1] = max(f[1], x[1])
        f[2].add(ref)
        f[3] += w
        return True

    def tables(B, ta, sa, marks=()):
        """Пари таблиць у банку B: адреси (по 3 байти) і розміри (слова); справжні блоки йдуть ланцюжком."""
        lim = [x for x in marks if x > ta]
        es = _sf_tab_entries(r, hdr, nb, B, ta, sa, (min(lim) - ta) // 3 if lim else 256)
        if _sf_chain_ok(es):
            for bk, a, n, pa, o, c in es:
                add(bk, a, n, pa, 2)

    # пари таблиць у коді (банк даних — невідомий для коротких адрес: пробуємо всі)
    longt = []
    for m in _re.finditer(rb'\xbf(..)(.)\x85\x00', r, _re.S):
        t = r[m.end():m.end() + 48]
        q = _re.search(rb'\xbf(..)(.)\x85\x18', t, _re.S)
        if not q:
            continue
        a1 = int.from_bytes(q.group(1), 'little')
        t2 = t[q.end():q.end() + 24]
        q2 = any((b'\xbf' + struct.pack('<H', a1 + k) + q.group(2) + b'\x85\x1a') in t2 for k in (0, 2))
        if not q2 or q.group(2)[0] & 0xC0 != 0xC0 or m.group(2) != q.group(2):
            continue
        longt.append((q.group(2)[0] & 0x3F, a1, int.from_bytes(m.group(1), 'little')))
    for B, ta, sa in longt:          # таблиця адрес закінчується там, де починається інша таблиця
        tables(B, ta, sa, [x for b2, t2, s2 in longt if b2 == B for x in (t2, s2)])
    for m in _re.finditer(rb'\xb9(..)\x85\x00\xbd(..)\x85\x18', r, _re.S):
        sa = int.from_bytes(m.group(1), 'little')
        ta = int.from_bytes(m.group(2), 'little')
        if (b'\xbd' + struct.pack('<H', ta + 2) + b'\x85\x1a') not in r[m.end():m.end() + 16]:
            continue
        for B in range(nb):
            tables(B, ta, sa)
    # списки завантаження: таблиця вказівників на записи [розмір][VRAM][адреса (3)], кінець — непарне слово
    for m in _re.finditer(rb'\xb9(..)\x85\x10\xb9(..)\x85\x11', r, _re.S):
        t = int.from_bytes(m.group(1), 'little')
        if int.from_bytes(m.group(2), 'little') != t + 1:
            continue
        best = None
        for B in range(nb):
            v = _sf_probe_lists(r, hdr, B, t)
            if v and (best is None or v[0] > best[0]):
                best = v + (B,)
        if best and best[0] >= 2:
            for bk, a, n, pr in best[1]:
                add(bk, a, n, pr, 3)
    # безпосередні значення: LDA #розмір / STA $00 … LDA #адреса / STA $18 … LDA/LDX #банк / STA/STX $1A
    for m in _re.finditer(rb'\xa9(..)\x85\x00', r, _re.S):
        t = r[m.end():m.end() + 24]
        q = _re.match(rb'(?:[^\x22\x60\x6b]{0,6}?)\xa9(..)\x85\x18[^\x22]{0,4}?(?:\xa9(.)\x00\x85\x1a|\xa2(.)\x86\x1a)', t, _re.S)
        if not q:
            continue
        bk = (q.group(2) or q.group(3))[0]
        if bk & 0xC0 or (bk & 0x3F) >= nb:
            continue
        tl = r[m.end() + q.end():m.end() + q.end() + 16]
        if b'\x22\x67\x08\xc0' not in tl and not _re.search(rb'\x22..[\xc0\x80]', tl, _re.S):
            continue
        add(bk, int.from_bytes(q.group(1), 'little'), int.from_bytes(m.group(1), 'little'), m.start())
    # блоки не перекриваються: лишаємо ті, на які вказує більше надійних джерел
    keep = []
    for o in sorted(found, key=lambda o: -found[o][3]):
        e = o + found[o][1]
        if all(e <= a or b <= o for a, b in keep):
            keep.append((o, e))
    res = []
    for o, e in sorted(keep):
        n, c, refs, w = found[o]
        res.append([o, (n + 15) // 16 * 16, c, 'ssf2', {'n': n}])
    return res


def _sf_tab_entries(r, hdr, nb, B, ta, sa, cnt=256):
    base = hdr + (B << 16)
    es = []
    if ta < sa:
        cnt = min(cnt, (sa - ta) // 3)          # таблиця розмірів одразу після адрес
    for i in range(cnt):
        pa = base + ta + 3 * i
        ps = base + sa + 2 * i
        if pa + 3 > len(r) or ps + 2 > len(r):
            break
        bk = r[pa + 2]
        n = r[ps] | r[ps + 1] << 8
        if bk & 0xC0:
            if (bk & 0x3F) >= nb:
                break
            continue
        a = r[pa] | r[pa + 1] << 8
        if (bk & 0x3F) >= nb or n & 1 or not 16 <= n <= 0x10000:
            break
        o = hdr + ((bk & 0x3F) << 16 | a)
        x = sf_decode(r, o, n)
        if not x:
            break
        es.append((bk, a, n, pa, o, x[1]))
    return es


def _sf_chain_ok(es):
    """Блоки з таблиці лежать ланцюжком (кінець одного — початок іншого) і не перекриваються."""
    if len(es) < 2:
        return False
    st = {e[4] for e in es}
    sp = sorted({(e[4], e[4] + e[5]) for e in es})
    if any(a2 < b1 for (a1, b1), (a2, b2) in zip(sp, sp[1:])):
        return False
    ch = sum(1 for e in es if e[4] + e[5] in st)
    return ch >= max(1, len(st) // 2)


def _sf_probe_lists(r, hdr, B, t):
    base = hdr + (B << 16)
    if base + t + 2 > len(r):
        return None
    p0 = r[base + t] | r[base + t + 1] << 8
    if p0 <= t or (p0 - t) & 1 or (p0 - t) // 2 > 512:
        return None
    ents = []
    bad = 0
    for i in range((p0 - t) // 2):
        p = r[base + t + 2 * i] | r[base + t + 2 * i + 1] << 8
        if p < 0x8000:
            continue
        q = base + p
        for j in range(64):
            if q + 7 > len(r):
                break
            n = r[q] | r[q + 1] << 8
            if n & 1:
                break
            bk = r[q + 6]
            if not bk & 0xC0:
                o = hdr + ((bk & 0x3F) << 16 | r[q + 4] | r[q + 5] << 8)
                x = sf_decode(r, o, n) if 16 <= n <= 0x10000 and not n & 15 and o < len(r) else None
                if x:
                    ents.append((bk, r[q + 4] | r[q + 5] << 8, n, q + 4, o, x[1]))
                else:
                    bad += 1
            q += 7
    if bad > len(ents) // 8:
        return None
    sp = sorted({(e[4], e[4] + e[5]) for e in ents})
    if any(a2 < b1 for (a1, b1), (a2, b2) in zip(sp, sp[1:])):
        return None                            # справжні блоки не перекриваються
    return (len(ents), [e[:4] for e in ents])


class CapcomSFFmt(Fmt):
    """Super Street Fighter II: адреса й розмір блоку — у таблицях гри, лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу й розмір блоку записано в таблицях гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу й розмір блоку записано в таблицях гри: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = sf_decode(app.rom, e[0], e[4]['n'])
        return [e[0], len(x[0]), x[1], 'ssf2', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sf_decode(app.rom, target, entry[4]['n'])
        return [[target, len(x[0]), x[1], 'ssf2', entry[4]]] if x else []



# =====================================================================
#  Knights of the Round (SNES): LZSS з кільцем 4 КБ (заповнене 20h, запис з FEEh) і окремим потоком прапорців.
#  Блок: [u16 довжина потоку прапорців][прапорці, молодший біт першим][u16 розмір][4 «часті» байти][дані].
#  Коди: 1 — байт із даних; 01 — копія з кільця: 2 байти (адреса 12 біт, довжина 3–18); 001/00001/000001/0000001 —
#  один із чотирьох частих байтів; 0001 vvv — коротка копія v+2 байтів з відстані до 256 (1 байт);
#  0000000 — n+16 байтів даних як є. Адреси — у списках завантаження [адреса][банк][00][розмір].
# =====================================================================
_KR_SIG = _re.compile(rb'\xa0\xee\x0f\x84.\x88\x88\xa9\x20\x20\x97', _re.S)

def kr_decode(r, p, maxo=0x10000):
    try:
        fl = r[p] | r[p + 1] << 8
        fp = p + 2
        dp = fp + fl
        n = r[dp] | r[dp + 1] << 8
        if n == 0 or n > maxo: return None
        sp = r[dp + 2:dp + 6]
        dp += 6
        ring = bytearray(b'\x20' * 4096); rp = 0xFEE
        out = bytearray()
        st = [0, 0, fp]
        def bit():
            if st[1] == 0:
                st[0] = r[st[2]]; st[2] += 1; st[1] = 8
            st[1] -= 1
            b = st[0] & 1; st[0] >>= 1
            return b
        def put(v):
            nonlocal rp
            out.append(v); ring[rp] = v; rp = (rp + 1) & 0xFFF
        while len(out) < n:
            if bit():
                put(r[dp]); dp += 1; continue
            if bit():
                b0 = r[dp]; b1 = r[dp + 1]; dp += 2
                s = b0 | (b1 >> 4) << 8; L = (b1 & 15) + 3
                for k in range(L): put(ring[(s + k) & 0xFFF])
                continue
            if bit(): put(sp[0]); continue
            if bit():
                v = bit() << 2; v |= bit() << 1; v |= bit()
                L = v + 2
                d = r[dp]; dp += 1
                s = ((d | 0xF00) + rp) & 0xFFF
                for k in range(L): put(ring[(s + k) & 0xFFF])
                continue
            if bit(): put(sp[1]); continue
            if bit(): put(sp[2]); continue
            if bit(): put(sp[3]); continue
            L = r[dp] + 0x10; dp += 1
            for k in range(L): put(r[dp]); dp += 1
        if len(out) != n: return None
        if not 0 <= fp + fl - st[2] <= 1: return None
        return bytes(out), dp
    except IndexError:
        return None


def kr_encode(data):
    d = bytes(data); n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    import collections
    sp = [b for b, _ in collections.Counter(d).most_common(4)]
    while len(sp) < 4: sp.append((sp[-1] + 1) & 255 if sp else 0)
    # пошук збігів: найдовший (до 18) на відстані до 4078 і найдовший (до 9) на відстані до 256
    head = {}
    lm = [None] * n; sm = [None] * n
    for i in range(n):
        if i + 2 <= n:
            key = d[i:i + 2]
            lst = head.get(key)
            if lst:
                bl = 0; bj = 0; nl = 0; nj = 0
                lim = min(18, n - i)
                for j in reversed(lst):
                    if i - j > 4078: break
                    L = 2
                    while L < lim and d[j + L] == d[i + L]: L += 1
                    if L > bl: bl, bj = L, j
                    if i - j <= 256 and L > nl: nl, nj = min(L, 9), j
                    if bl == lim and nl >= min(9, lim): break
                if bl >= 3: lm[i] = (bl, bj)
                if nl >= 2: sm[i] = (nl, nj)
                lst.append(i)
                if len(lst) > 300: del lst[:100]
            else:
                head[key] = [i]
    INF = 1 << 60
    for _pass in range(2):
      spc = {sp[0]: 3, sp[1]: 5, sp[2]: 6, sp[3]: 7}
      cost = [INF] * (n + 1); how = [None] * (n + 1); cost[n] = 0
      for i in range(n - 1, -1, -1):
          c = spc.get(d[i], 9) + cost[i + 1]; h = ('l',)
          if lm[i]:
              L0, j = lm[i]
              for L in range(3, L0 + 1):
                  v = 18 + cost[i + L]
                  if v < c: c, h = v, ('m', L, j)
          if sm[i]:
              L0, j = sm[i]
              for L in range(2, L0 + 1):
                  v = 15 + cost[i + L]
                  if v < c: c, h = v, ('s', L, j)
          for L in (range(16, min(271, n - i) + 1) if not lm[i] and not sm[i] else ()):
              v = 15 + 8 * L + cost[i + L]
              if v < c: c, h = v, ('r', L)
          cost[i] = c; how[i] = h
      if _pass == 0:
          cnt = collections.Counter(); i = 0
          while i < n:
              h = how[i]
              if h[0] == 'l': cnt[d[i]] += 1; i += 1
              else: i += h[1]
          top = [b for b, _ in cnt.most_common(4)]
          for b in sp:
              if len(top) < 4 and b not in top: top.append(b)
          sp = top

    # ще раз — довжини серій «як є» точно (16..271) там, де вони вигідні
    flags = []; data_out = bytearray()
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'l':
            b = d[i]
            if b in spc:
                k = spc[b]
                flags += [0] * (k - 1) + [1]
            else:
                flags.append(1); data_out.append(b)
            i += 1
        elif h[0] == 'm':
            L, j = h[1], h[2]
            s = (0xFEE + j) & 0xFFF
            flags += [0, 1]
            data_out += bytes((s & 255, ((s >> 8) << 4) | (L - 3)))
            i += L
        elif h[0] == 's':
            L, j = h[1], h[2]
            dist = i - j
            v = L - 2
            flags += [0, 0, 0, 1, (v >> 2) & 1, (v >> 1) & 1, v & 1]
            data_out.append(0x100 - dist)
            i += L
        else:
            L = h[1]
            flags += [0] * 7
            data_out.append(L - 0x10); data_out += d[i:i + L]
            i += L
    fb = bytearray()
    for k in range(0, len(flags), 8):
        v = 0
        for t, b in enumerate(flags[k:k + 8]):
            v |= b << t
        fb.append(v)
    return bytes((len(fb) & 255, len(fb) >> 8)) + bytes(fb) + bytes((n & 255, n >> 8)) + bytes(sp) + bytes(data_out)



def kr_scan(rom):
    r = bytes(rom)
    if not _KR_SIG.search(r, 0, min(len(r), 0x80000)):
        return []
    hdr = snes_copier_header(r)
    found = {}
    refs = {}
    for m in _re.finditer(rb'(?=.[\x80-\xff][\x80-\xbf]\x00..)', r, _re.S):
        p = m.start()
        o = ((r[p + 2] & 0x7F) << 15 | (r[p] | r[p + 1] << 8) & 0x7FFF) + hdr
        if o + 8 >= len(r):
            continue
        sz = r[p + 4] | r[p + 5] << 8
        dq = o + 2 + (r[o] | r[o + 1] << 8)    # розмір у заголовку блоку має збігтися з розміром у списку
        if dq + 2 > len(r) or (r[dq] | r[dq + 1] << 8) != sz:
            continue
        if o not in found:
            found[o] = kr_decode(r, o)
        x = found[o]
        if x and len(x[0]) == (r[p + 4] | r[p + 5] << 8) and (x[1] - 1 - hdr) >> 15 == (o - hdr) >> 15:
            refs.setdefault(o, []).append(p)
    acc = set(refs)
    todo = list(acc)
    while todo:                                  # блоки щільно один за одним — перевіряємо наступний
        o = todo.pop()
        e = found[o][1]
        if e in acc or e >= len(r):
            continue
        x = found.get(e) or kr_decode(r, e)
        found[e] = x
        if x and len(x[0]) >= 32 and not len(x[0]) & 31 and (x[1] - 1 - hdr) >> 15 == (e - hdr) >> 15:
            acc.add(e)
            todo.append(e)
    res = []
    last = -1
    for o in sorted(acc):
        if o < last:
            continue
        x = found[o]
        res.append([o, len(x[0]), x[1] - o, 'krlz', {'refs': tuple(refs.get(o, ()))}])
        last = x[1]
    return res


class CapcomKRFmt(Fmt):
    """Knights of the Round: адреса блоку — у списках завантаження; блок можна перенести в межах 32-КБ банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return list(self._refs(e))

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return kr_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x8000 | (o & 0x7FFF)
        n = 0
        for p in self._refs(entry):
            if p in ptrs:
                app.rom[p] = a & 0xFF
                app.rom[p + 1] = a >> 8
                app.rom[p + 2] = 0x80 | (o >> 15)
                n += 1
        return n

    def reprobe(self, app, e):
        x = kr_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1] - e[0], 'krlz', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = kr_decode(app.rom, target)
        return [[target, len(x[0]), x[1] - target, 'krlz', entry[4]]] if x else []



# =====================================================================
#  Super Ghouls'n Ghosts (GBA). Блок: [розмір даних, 24 біти від старшого байта], далі команди:
#    0nnnnnnn — n+1 байтів як є; 1lllllDD dd — l+3 байтів з відстані (DDdd)+1 (до 1024).
#  Розпаковувач гри 0x08001D6C (Thumb). На блоки вказують звичайні вказівники (таблиці рівнів, екранів),
#  тож блок можна переносити. Карти рівнів гра складає сама з метатайлів — їх тут немає.
# =====================================================================
_SG_DEC = bytes.fromhex('f0b5041c0d1c00270021')     # початок розпаковувача
_SG_CODES = (b'AG5E', b'AG5P', b'AG5J')


def sg_decode(r, o, maxn=0x40000):
    if o + 3 > len(r):
        return None
    n = (r[o] << 16) | (r[o + 1] << 8) | r[o + 2]
    if not 16 <= n <= maxn:
        return None
    p = o + 3
    out = bytearray()
    try:
        while len(out) < n:
            b = r[p]
            p += 1
            if not b & 0x80:
                k = b + 1
                if p + k > len(r):
                    return None
                out += r[p:p + k]
                p += k
            else:
                L = ((b >> 2) & 0x1F) + 3
                d = (((b & 3) << 8) | r[p]) + 1
                p += 1
                if d > len(out):
                    return None
                for _ in range(L):
                    out.append(out[-d])
    except IndexError:
        return None
    return (bytes(out), p - o) if len(out) == n else None


def sg_encode(data, tries=1024):
    data = bytes(data)
    n = len(data)
    INF = 1 << 60
    head = {}
    prev = [-1] * n
    M = [None] * n
    for i in range(n):
        best = []
        if i + 3 <= n:
            key = data[i:i + 3]
            j = head.get(key, -1)
            t = tries
            bl = 2
            lim = min(34, n - i)
            while j >= 0 and t:
                d = i - j
                if d > 1024:
                    break
                l = 3
                while l < lim and data[j + l] == data[i + l]:
                    l += 1
                if l > bl:
                    best.append((l, d))
                    bl = l
                if l == lim:
                    break
                j = prev[j]
                t -= 1
            prev[i] = head.get(key, -1)
            head[key] = i
        M[i] = best
    cost = [INF] * (n + 1)
    cost[n] = 0
    how = [None] * (n + 1)
    for i in range(n - 1, -1, -1):
        c = INF
        h = None
        for k in range(1, min(128, n - i) + 1):
            cc = 1 + k + cost[i + k]
            if cc < c:
                c = cc
                h = (0, k, 0)
        lo = 3
        for l, d in M[i]:
            for L in range(lo, l + 1):
                cc = 2 + cost[i + L]
                if cc < c:
                    c = cc
                    h = (1, L, d)
            lo = l + 1
        cost[i] = c
        how[i] = h
    out = bytearray(((n >> 16) & 255, (n >> 8) & 255, n & 255))
    i = 0
    while i < n:
        kind, L, d = how[i]
        if kind == 0:
            out.append(L - 1)
            out += data[i:i + L]
        else:
            d1 = d - 1
            out.append(0x80 | ((L - 3) << 2) | (d1 >> 8))
            out.append(d1 & 255)
        i += L
    return bytes(out)


def sg_scan(rom):
    r = bytes(rom)
    if bytes(r[0xAC:0xB0]) not in _SG_CODES or r.find(_SG_DEC, 0, 0x10000) < 0:
        return []
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    refs = {}
    for i, w in enumerate(a):
        t = w - 0x08000000
        if 0 <= t < n - 3:
            refs.setdefault(t, []).append(i * 4)
    out = []
    for t in sorted(refs):
        x = sg_decode(r, t)
        if not x:
            continue
        dn, cl = len(x[0]), x[1]
        if cl >= dn or dn % 32 or t & 3:
            continue
        out.append([t, dn, cl, 'sgng', {'n': dn, 'slots': refs[t]}])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class CapcomSGFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def repoint(self, app, entry, target, ptrs):
        for p in ptrs:
            struct.pack_into('<I', app.rom, p, 0x08000000 + target)
        return len(ptrs)

    def reprobe(self, app, e):
        x = sg_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'sgng', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sg_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['slots'] = tuple(ptrs) if ptrs else (m.get('slots', ()) if target == entry[0] else ())
        return [[target, len(x[0]), x[1], 'sgng', m]]


# =====================================================================
#  Magical Quest 2 Starring Mickey & Minnie (GBA, порт із SNES): групи по 8 байтів.
#  Байт m: $7F — далі 8 байтів як є; інакше далі байт заповнення f, і кожна тетрада m (старша — перші 4 байти)
#  — маска з 4 бітів (від старшого): 1 — новий байт із потоку, 0 — f. Кінець — за розміром із таблиці.
#  Таблиці записів по 5 байтів: [адреса SNES 24 біти][розмір u16]; адреса в ромі = SNES + K − $8000000
#  (K — константа поруч із адресою таблиці в коді гри).
# =====================================================================
_MQ_DEC = _re.compile(rb'\x0a\x78..\x3a\x80\x48\x1c\x18\x60\x7f\x2a.\xd0\x4a\x78\x01\x30\x18\x60', _re.S)


def mq_decode(r, o, n):
    """(дані, довжина потоку) або None."""
    out = bytearray()
    q = o
    L = len(r)
    while len(out) < n:
        if q >= L:
            return None
        m = r[q]
        if m == 0x7F:
            if q + 9 > L:
                return None
            out += r[q + 1:q + 9]
            q += 9
            continue
        if q + 2 > L:
            return None
        f = r[q + 1]
        q += 2
        for b in range(7, -1, -1):
            if m >> b & 1:
                if q >= L:
                    return None
                out.append(r[q])
                q += 1
            else:
                out.append(f)
    return bytes(out[:n]), q - o


def mq_encode(data):
    data = bytes(data) + bytes(-len(data) % 8)
    out = bytearray()
    for g in range(0, len(data), 8):
        c = data[g:g + 8]
        f = max(set(c), key=lambda x: (c.count(x), -c.index(x)))
        m = 0
        for b in range(8):
            if c[b] != f:
                m |= 0x80 >> b
        if m == 0x7F or 10 - c.count(f) >= 9:
            out.append(0x7F)
            out += c
            continue
        out.append(m)
        out.append(f)
        out += bytes(x for x in c if x != f)
    return bytes(out)


def _mq_table(r, T, K):
    res = []
    i = 0
    lo = len(r)
    while T + 5 * i + 5 <= min(len(r), lo) and i < 4096:     # таблиця не заходить на свої ж дані
        e = r[T + 5 * i:T + 5 * i + 5]
        src = (e[2] << 16 | e[1] << 8 | e[0]) + K - 0x08000000
        n = e[3] | e[4] << 8
        if not 0 <= src < len(r) or not n or n & 7:
            break
        x = mq_decode(r, src, n)
        if not x:
            break
        res.append((T + 5 * i, src, n, x[1]))
        if src > T:
            lo = min(lo, src)
        i += 1
    if len(res) < 4:
        return []
    srt = sorted(res, key=lambda t: t[1])
    # дані записів ідуть одне за одним (після перенесень — з невеликими проміжками вирівнювання)
    cont = sum(1 for a, b in zip(srt, srt[1:]) if 0 <= b[1] - a[1] - a[3] < 16)
    return res if cont * 2 >= len(res) else []


def mq_scan(rom):
    r = bytes(rom)
    if not _MQ_DEC.search(r, 0, 0x100000):
        return []
    n = len(r)
    a = array('I')
    a.frombytes(r[:min(n, 0x100000) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = {}
    for i, K in enumerate(a):
        if not 0x07000000 <= K < 0x08000000:
            continue
        for j in range(max(0, i - 8), min(len(a), i + 8)):
            T = a[j] - 0x08000000
            if not 0 <= T < n - 5 or any(v[4]['T'] == T for v in out.values()):
                continue
            for p, src, dn, cl in _mq_table(r, T, K):
                if src not in out:
                    out[src] = [src, dn, cl, 'mqgm', {'T': T, 'K': K, 'refs': [p], 'n': dn}]
                elif p not in out[src][4]['refs']:
                    out[src][4]['refs'].append(p)
    return [out[k] for k in sorted(out)]


class CapcomMQFmt(Fmt):
    """Блок із таблиці записів [адреса SNES][розмір]: можна переносити (адреса в записі переписується)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        v = tgt + 0x08000000 - dlg.entry[4]['K']
        if not 0 <= v <= 0xFFFFFF:
            return ('Ця адреса недосяжна для 24-бітної адреси в таблиці гри.', False)
        return None

    def go_check(self, dlg, tgt, blob):
        v = tgt + 0x08000000 - dlg.entry[4]['K']
        if not 0 <= v <= 0xFFFFFF:
            return ('Не можна вставити', 'Адреса в таблиці гри 24-бітна: блок можна перенести лише нижче $%X.'
                    % (0xFFFFFF - 0x08000000 + dlg.entry[4]['K'] + 1))
        return None

    def repoint(self, app, entry, target, ptrs):
        v = target + 0x08000000 - entry[4]['K']
        if not 0 <= v <= 0xFFFFFF:
            raise ValueError('Адреса $%X недосяжна для 24-бітної адреси в таблиці гри.' % target)
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                app.rom[p:p + 3] = bytes((v & 255, v >> 8 & 255, v >> 16))
                k += 1
        return k

    def reprobe(self, app, e):
        x = mq_decode(app.rom, e[0], e[4]['n'])
        if not x:
            return None
        m = dict(e[4])
        if x[1] >= m.get('room', 0):
            m.pop('room', None)
        return [e[0], len(x[0]), x[1], 'mqgm', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = mq_decode(app.rom, target, entry[4]['n'])
        if not x:
            return []
        m = dict(entry[4])
        m.pop('room', None)
        m['refs'] = list(ptrs) if ptrs else (list(m['refs']) if target == entry[0] else [])
        return [[target, len(x[0]), x[1], 'mqgm', m]]


# =====================================================================
#  Goof Troop, The Great Circus Mystery (SNES): той самий формат «групи по 8 байтів із байтом заповнення й маскою», що й у
#  Magical Quest 2 (GBA, вище). Таблиці записів: по 5 байтів [адреса LoROM 24 біти][розмір u16]
#  (дві таблиці, адреси — у коді завантажувача: lda $таблиця,x / tay / … / adc $34) і таблиця по 6 байтів
#  [?][сторінка призначення][адреса 24 біти][розмір u16]. Беруться записи з розміром, кратним 32 (до 64 КБ).
# =====================================================================
_GT_DEC = _re.compile(rb'\xb7\x30\x85\x3c\xb0.\xc8\xc9\x7f\xf0.\xb7\x30\xc8\x85\x38', _re.S)
_GT_T5 = _re.compile(rb'\xbf(..)([\x80-\xff])\xa8\xbf..\2\x85\x32\xbf..\2\x18\x65\x34', _re.S)
_GT_T6 = _re.compile(rb'\xbd(..)\x29\x00\xff\x85\x34\xbd..\xa8\xbd..\x85\x32\xbd..\x18\x65\x34', _re.S)


def _gt_lo(a, n=0, hi=False):
    b = a >> 16
    if hi:                              # HiROM: банки по 64 КБ
        if 0x7E <= b < 0x80 or (b & 0x40 == 0 and (a & 0xFFFF) < 0x8000):
            return None
        o = (b & 0x3F) << 16 | (a & 0xFFFF)
    elif (a & 0xFFFF) < 0x8000 or b < 0x80:
        return None
    else:
        o = (b & 0x7F) * 0x8000 + (a & 0x7FFF)
    return None if n and o >= n else o


def _gt_hirom(r):
    """Заголовок HiROM ($FFC0): назва з друкованих символів і режим $21/$31."""
    if len(r) < 0x10000:
        return False
    t = r[0xFFC0:0xFFD5]
    return all(0x20 <= c < 0x7F for c in t) and r[0xFFD5] & 0xEF == 0x21


def _gt_cands(r, T, st, lim, hi=False):
    """Записи таблиці. Спершу — суцільна серія правильних записів (розмір кратний 32); далі за таблицею
    може бути текст і сміття, тож пізніші записи беруться лише з банків тієї ж серії."""
    out = []
    i = 0
    banks = None
    while T + st * i + st <= lim and i < 256:
        p = T + st * i
        i += 1
        so = 0 if st == 5 else 2
        a = r[p + so] | r[p + so + 1] << 8 | r[p + so + 2] << 16
        n = r[p + so + 3] | r[p + so + 4] << 8
        o = _gt_lo(a, len(r), hi)
        ok = o is not None and n and not n % 32
        if ok and banks is not None and not banks[0] - 1 <= a >> 16 <= banks[1] + 1:
            ok = False
        x = mq_decode(r, o, n) if ok else None
        if not x:
            if st == 6:
                break
            if banks is None and out:
                bs = [c[4] for c in out]
                banks = (min(bs), max(bs))
            continue
        out.append((o, n, x[1], p + so, a >> 16))
    return [c[:4] for c in out]


def gt_scan(rom):
    r = bytes(rom)
    if not _GT_DEC.search(r):
        return []
    cand = {}
    hi = _gt_hirom(r)
    for m in _GT_T5.finditer(r):
        a = int.from_bytes(m.group(1) + m.group(2), 'little')
        T = _gt_lo(a, len(r), hi)
        if T is None:
            continue
        for c in _gt_cands(r, T, 5, min(len(r), (T | (0xFFFF if hi else 0x7FFF)) + 1), hi):
            cand.setdefault(c[0], []).append(c)
    for m in _GT_T6.finditer(r):
        lo16 = int.from_bytes(m.group(1), 'little')
        best = None
        for bank in range(0x80, 0x80 + len(r) // 0x8000):
            T = _gt_lo(bank << 16 | lo16, 0, hi)
            if T is None or T + 7 > len(r):
                continue
            cs = _gt_cands(r, T, 6, len(r), hi)
            cs = [c for c in cs if not c[1] % 32]
            if len(cs) >= 2 and (best is None or len(cs) > len(best)):
                best = cs
        for c in best or []:
            cand.setdefault(c[0], []).append(c)
    out = []
    for o in sorted(cand):
        v = cand[o]
        n, cl = v[0][1], v[0][2]
        if n % 32 or n > 0x10000:          # графіка: розмір кратний 32
            continue
        refs = sorted({c[3] for c in v})
        out.append([o, n, cl, 'gtgm', {'n': n, 'refs': refs, 'hi': hi}])
    # потік може заходити на початок наступного блоку — місце для вставки обмежуємо ним
    for a, b in zip(out, out[1:]):
        if a[0] + a[2] > b[0]:
            a[2] = b[0] - a[0]
            a[4]['cut'] = 1
    return out


class CapcomGTFmt(Fmt):
    """Блок із таблиці записів [адреса LoROM][розмір]: можна переносити (адреса в записі переписується)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def repoint(self, app, entry, target, ptrs):
        if entry[4].get('hi'):
            a = 0xC00000 | target
        else:
            a = 0x800000 | (target // 0x8000) << 16 | 0x8000 | (target & 0x7FFF)
        k = 0
        for p in ptrs:
            app.rom[p:p + 3] = bytes((a & 255, a >> 8 & 255, a >> 16))
            k += 1
        return k

    def reprobe(self, app, e):
        x = mq_decode(app.rom, e[0], e[4]['n'])
        if not x:
            return None
        m = dict(e[4])
        cl = x[1]
        if m.get('cut'):
            cl = min(cl, e[2])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], len(x[0]), cl, 'gtgm', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = mq_decode(app.rom, target, entry[4]['n'])
        if not x:
            return []
        m = dict(entry[4])
        m.pop('room', None)
        m['refs'] = list(ptrs) if ptrs else (list(m['refs']) if target == entry[0] else [])
        return [[target, len(x[0]), x[1], 'gtgm', m]]


def _cap_scan_full(rom, platform, opt):
    if platform == 'snes':
        return cap8_scan(rom) + cff3_scan(rom)
    if platform == 'gb':
        return _gbcap_scan(rom, opt)
    return []


# =====================================================================
#  The King of Dragons (SNES, HiROM): 'kdpl' — тайли, закодовані по площинах. Блок: [режим: старший
#  півбайт 0 / $10 (байт прапорців на кожні 8 тайлів, молодший біт першим) / $80 (завжди); молодший
#  півбайт 0 — 2bpp, інакше 4bpp], далі тайли, кінець — $FF.
#  Тайл 4bpp: 2 байти b1 b2 — коди площин p0 = b2>>5, p1 = (b2>>1)&15, p2 = ((b1|b2<<8)>>5)&15, p3 = b1&31
#  ($1E/$1D замість b1 — увесь тайл 0/$FF, 1 байт). Тайл 2bpp: 1 байт, p0 = b>>5, p1 = (b>>1)&15.
#  Коди площин — нулі, $FF, копія/інверсія/OR/AND/XOR уже розкодованих площин, «одна точка»,
#  повтори рядків чи стовпців, маска 0/$FF + байти, 8 байтів як є. Після площин (режим $80 або прапорець)
#  p2 ^= p3, p1 ^= p2, p0 ^= p1. Розпаковувач $C40E15; адреси блоків — у таблиці ресурсів ($C50000).
# =====================================================================
_KD_DEC = bytes.fromhex('c230e220a428b724852fc8842829ffc91ef010c91df020c9fff033')
_KD_TAB = _re.compile(rb'\xa5\x00\x30\x15\x0a\x18\x65\x00\xaa\xbf(...)\x85\x20\xbf..(.)\x29\xff\x00\x85\x22', _re.S)
_KD_T = (('z', 'f', 'pix', 'npix', 'rep', 'm0', 'mf', 'raw'),
         ('z', 'f', 'c0', 'n0', 'pix', 'npix', 'rep', 'm0', 'mf', 'raw'),
         ('z', 'f', 'c0', 'c1', 'n0', 'n1', 'o01', 'a01', 'x01', 'pix', 'npix', 'rep', 'm0', 'mf', 'raw'),
         ('z', 'f', 'c0', 'c1', 'c2', 'n0', 'n1', 'n2', 'o01', 'o12', 'o02', 'o012', 'a01', 'a12', 'a02', 'a012',
          'x01', 'x12', 'x02', 'x012', 'pix', 'npix', 'rep', 'm0', 'mf', 'raw'))


def _kd_logic(o, P):
    if o == 'z':
        return bytes(8)
    if o == 'f':
        return b'\xff' * 8
    k = o[0]
    idx = [int(c) for c in o[1:]]
    v = bytearray(P[idx[0] * 8:idx[0] * 8 + 8])
    if k == 'c':
        return bytes(v)
    if k == 'n':
        return bytes(255 - x for x in v)
    for j in idx[1:]:
        w = P[j * 8:j * 8 + 8]
        for y in range(8):
            if k == 'o':
                v[y] |= w[y]
            elif k == 'a':
                v[y] &= w[y]
            else:
                v[y] ^= w[y]
    return bytes(v)


def _kd_op(o, P, pl, r, q):
    if o == 'pix' or o == 'npix':
        c = r[q]
        q += 1
        if c >> 3 >= 8:
            return None
        v = bytearray(8) if o == 'pix' else bytearray(b'\xff' * 8)
        v[c >> 3] = (1 << (c & 7)) if o == 'pix' else 255 - (1 << (c & 7))
    elif o == 'rep':
        c = r[q]
        prev = r[q + 1]
        q += 2
        vals = [prev]
        for k in range(7):
            if (c << (k + 1)) & 0x80:
                prev = r[q]
                q += 1
            vals.append(prev)
        if c & 0x80:
            v = bytearray(8)
            for k, cb in enumerate(vals):
                for y in range(8):
                    if cb & (0x80 >> y):
                        v[y] |= 0x80 >> k
        else:
            v = vals
    elif o == 'm0' or o == 'mf':
        c = r[q]
        q += 1
        v = bytearray()
        for k in range(8):
            if (c << k) & 0x80:
                v.append(r[q])
                q += 1
            else:
                v.append(0 if o == 'm0' else 0xFF)
    elif o == 'raw':
        v = r[q:q + 8]
        if len(v) < 8:
            raise IndexError
        q += 8
    else:
        v = _kd_logic(o, P)
    P[pl * 8:pl * 8 + 8] = bytes(v)
    return q


def kd_decode(r, p, maxtiles=4096):
    """(дані, довжина) або None."""
    try:
        b0 = r[p]
        mode = b0 & 0xF0
        b4 = (b0 & 0x0F) != 0
        if mode not in (0, 0x10, 0x80):
            return None
        q = p + 1
        out = bytearray()
        fc = 8
        fl = 0
        tiles = 0
        while True:
            xor = mode == 0x80
            if mode == 0x10:
                if fc == 8:
                    fl = r[q]
                    q += 1
                    fc = 0
                fc += 1
                xor = bool(fl & 1)
                fl >>= 1
            P = bytearray(32)
            if b4:
                b1 = r[q]
                if b1 == 0xFF:
                    q += 1
                    break
                if b1 in (0x1E, 0x1D):
                    q += 1
                    P = bytearray((0 if b1 == 0x1E else 0xFF,) * 32)
                    xor = False
                else:
                    b2 = r[q + 1]
                    q += 2
                    codes = ((b2 >> 5) & 7, (b2 >> 1) & 15, ((b1 | b2 << 8) >> 5) & 15, b1 & 31)
                    for pl in range(4):
                        if codes[pl] >= len(_KD_T[pl]):
                            return None
                        q = _kd_op(_KD_T[pl][codes[pl]], P, pl, r, q)
                        if q is None:
                            return None
                    if xor:
                        for x in range(8):
                            P[16 + x] ^= P[24 + x]
                            P[8 + x] ^= P[16 + x]
                            P[x] ^= P[8 + x]
                for y in range(8):
                    out.append(P[y])
                    out.append(P[8 + y])
                for y in range(8):
                    out.append(P[16 + y])
                    out.append(P[24 + y])
            else:
                b = r[q]
                q += 1
                if b == 0xFF:
                    break
                if b in (0x1E, 0x1D):
                    P = bytearray((0 if b == 0x1E else 0xFF,) * 32)
                else:
                    codes = ((b >> 5) & 7, (b >> 1) & 15)
                    for pl in range(2):
                        if codes[pl] >= len(_KD_T[pl]):
                            return None
                        q = _kd_op(_KD_T[pl][codes[pl]], P, pl, r, q)
                        if q is None:
                            return None
                for y in range(8):
                    out.append(P[y])
                    out.append(P[8 + y])
            tiles += 1
            if tiles > maxtiles:
                return None
        if not tiles:
            return None
        return bytes(out), q - p
    except IndexError:
        return None


def _kd_plane_best(pl, T, S):
    """Найкоротший код площини pl (значення T[pl]) при вже записаних площинах S[0..pl-1]: (код, байти)."""
    v = T[pl]
    best = None
    names = _KD_T[pl]
    for code, o in enumerate(names):
        if o in ('pix', 'npix', 'rep', 'm0', 'mf', 'raw'):
            continue
        if _kd_logic(o, S) == v:
            return code, b''
    cands = []
    nz = [y for y in range(8) if v[y]]
    if len(nz) == 1 and bin(v[nz[0]]).count('1') == 1:
        cands.append(('pix', bytes((nz[0] << 3 | (v[nz[0]].bit_length() - 1),))))
    nf = [y for y in range(8) if v[y] != 0xFF]
    if len(nf) == 1 and bin(255 - v[nf[0]]).count('1') == 1:
        cands.append(('npix', bytes((nf[0] << 3 | ((255 - v[nf[0]]).bit_length() - 1),))))
    # повтори рядків / стовпців
    for colm in (False, True):
        if colm:
            vals = [sum(((v[y] >> (7 - k)) & 1) << (7 - y) for y in range(8)) for k in range(8)]
        else:
            vals = list(v)
        c = 0x80 if colm else 0
        data = bytearray((vals[0],))
        for k in range(1, 8):
            if vals[k] != vals[k - 1]:
                c |= 0x80 >> k
                data.append(vals[k])
        if colm or True:
            cands.append(('rep', bytes((c,)) + bytes(data)))
    for o, fill in (('m0', 0), ('mf', 0xFF)):
        c = 0
        data = bytearray()
        for k in range(8):
            if v[k] != fill:
                c |= 0x80 >> k
                data.append(v[k])
        cands.append((o, bytes((c,)) + bytes(data)))
    cands.append(('raw', bytes(v)))
    o, b = min(cands, key=lambda x: len(x[1]))
    return names.index(o), b


def _kd_tile(T, b4):
    """T — площини (4×8 або 2×8 байтів). → (байти заголовка+даних)."""
    S = bytearray(32)
    codes = []
    body = b''
    for pl in range(4 if b4 else 2):
        code, b = _kd_plane_best(pl, [bytes(T[i * 8:i * 8 + 8]) for i in range(4)], S)
        codes.append(code)
        body += b
        S[pl * 8:pl * 8 + 8] = T[pl * 8:pl * 8 + 8]
    if b4:
        b1 = (codes[3] & 31) | (codes[2] & 7) << 5
        b2 = (codes[2] >> 3) | codes[1] << 1 | codes[0] << 5
        return bytes((b1, b2)) + body
    return bytes((codes[0] << 5 | codes[1] << 1,)) + body


def kd_encode(data, mode_byte):
    d = bytes(data)
    b4 = (mode_byte & 0x0F) != 0
    mode = mode_byte & 0xF0
    ts = 32 if b4 else 16
    if not d or len(d) % ts:
        raise ValueError('Розмір має бути кратний %d байтам.' % ts)
    out = bytearray((mode_byte,))
    nt = len(d) // ts
    flpos = -1
    for t in range(nt + 1):
        if mode == 0x10 and t % 8 == 0:
            flpos = len(out)
            out.append(0)
        if t == nt:
            out.append(0xFF)
            break
        tile = d[t * ts:(t + 1) * ts]
        if b4:
            T = bytearray(32)
            for y in range(8):
                T[y], T[8 + y] = tile[2 * y], tile[2 * y + 1]
                T[16 + y], T[24 + y] = tile[16 + 2 * y], tile[17 + 2 * y]
        else:
            T = bytearray(32)
            for y in range(8):
                T[y], T[8 + y] = tile[2 * y], tile[2 * y + 1]
        if all(x == 0 for x in tile) or all(x == 0xFF for x in tile):
            out.append(0x1E if tile[0] == 0 else 0x1D)
            continue
        plain = _kd_tile(T, b4)
        enc = plain
        use_x = False
        if b4 and mode in (0x10, 0x80):
            F = bytearray(T)
            for x in range(8):                        # обернене до p2^=p3, p1^=p2, p0^=p1
                F[x] = T[x] ^ T[8 + x]
                F[8 + x] = T[8 + x] ^ T[16 + x]
                F[16 + x] = T[16 + x] ^ T[24 + x]
            xe = _kd_tile(F, True)
            if mode == 0x80 or len(xe) < len(plain):
                enc = xe
                use_x = True
        if use_x and mode == 0x10:
            out[flpos] |= 1 << (t % 8)
        out += enc
    return bytes(out)


def kd_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_KD_DEC, 0, min(len(b), 0x80000)) < 0:
        return []
    m = _KD_TAB.search(b, 0, min(len(b), 0x80000))
    if not m:
        return []
    a = m.group(1)
    t = (a[2] & 0x3F) << 16 | a[1] << 8 | a[0]
    n = len(b)
    blocks = {}
    i = 0
    while t + 3 * i + 3 <= n:
        q = t + 3 * i
        bk = b[q + 2]
        if bk < 0xC0 or ((bk & 0x3F) << 16) >= n:
            break
        o = (bk & 0x3F) << 16 | b[q + 1] << 8 | b[q]
        if o < n:
            if o not in blocks:
                blocks[o] = [kd_decode(b, o), []]
            blocks[o][1].append(hdr + q)
        i += 1
    res = []
    for o in sorted(blocks):
        x, refs = blocks[o]
        if not x:
            continue
        if res and res[-1][0] + res[-1][2] > hdr + o:
            continue
        res.append([hdr + o, len(x[0]), x[1], 'kdpl', {'n': len(x[0]), 'mode': b[o], 'refs': tuple(refs)}])
    return res


class CapcomKDFmt(Fmt):
    """King of Dragons: адреса блоку — у таблиці ресурсів, тож блок можна переносити куди завгодно."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._m(e).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        k = 0
        for q in self._m(entry).get('refs', ()):
            if q in ptrs:
                app.rom[q:q + 3] = bytes((o & 0xFF, o >> 8 & 0xFF, 0xC0 | o >> 16))
                k += 1
        return k

    def reprobe(self, app, e):
        x = kd_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'kdpl', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = kd_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._m(entry))
        if target != entry[0]:
            m['refs'] = tuple(q for q in m.get('refs', ()) if q in ptrs)
        return [[target, len(x[0]), x[1], 'kdpl', m]]



# =====================================================================
#  Mega Man: The Wily Wars (Mega Drive): тайли рівнів. Блок: [довжина бітів (слово, молодший байт першим)]
#  [біти команд, молодший першим][розмір (слово LE)][4 «часті» байти][дані]. Кільце 4 КБ з нулями,
#  запис з $FEE. Команди: 1 — байт як є; 01 — 2 байти: позиція в кільці (12 біт) і довжина 3–18;
#  001 / 00001 / 000001 / 0000001 — частий байт 0/1/2/3; 0001 + 3 біти довжини (2–9) + байт b —
#  повтор з відстані $100 - b; 0000000 + байт n — n+16 байтів як є.
#  Таблиця рівнів гри ($100000, записи по 32 байти): +$14 — адреса блоку, +$18 — довжина в ROM
#  (для стиснених гра її не бере, але Rozpack оновлює). Блок можна переносити.
# =====================================================================
_WW_SIG = bytes.fromhex('243c00000fee426efffa204c4218')


def ww_decode(r, p, maxn=0x10000):
    if p + 8 > len(r):
        return None
    off = r[p] | r[p + 1] << 8
    fp = p + 2
    fend = p + 2 + off
    dp = fend
    if dp + 6 > len(r):
        return None
    size = r[dp] | r[dp + 1] << 8
    dp += 2
    if not size or size > maxn:
        return None
    com = r[dp:dp + 4]
    dp += 4
    win = bytearray(0x1000)
    pos = 0xFEE
    out = bytearray()
    fb = fn = 0
    n = len(r)

    def bit():
        nonlocal fp, fb, fn
        if not fn:
            if fp >= fend:
                raise IndexError
            fb = r[fp]
            fp += 1
            fn = 8
        b = fb & 1
        fb >>= 1
        fn -= 1
        return b
    try:
        while len(out) < size:
            if bit():
                c = r[dp]
                dp += 1
                out.append(c)
                win[pos] = c
                pos = (pos + 1) & 0xFFF
                continue
            if bit():
                b1 = r[dp]
                b2 = r[dp + 1]
                dp += 2
                o = b1 | (b2 & 0xF0) << 4
                for i in range((b2 & 15) + 3):
                    c = win[(o + i) & 0xFFF]
                    out.append(c)
                    win[pos] = c
                    pos = (pos + 1) & 0xFFF
                continue
            k = -1
            if bit():
                k = 0
            elif bit():
                L = (bit() << 2 | bit() << 1 | bit()) + 2
                o = (0xF00 | r[dp]) + pos
                dp += 1
                for i in range(L):
                    c = win[(o + i) & 0xFFF]
                    out.append(c)
                    win[(pos + i) & 0xFFF] = c
                pos = (pos + L) & 0xFFF
                continue
            elif bit():
                k = 1
            elif bit():
                k = 2
            elif bit():
                k = 3
            if k >= 0:
                c = com[k]
                out.append(c)
                win[pos] = c
                pos = (pos + 1) & 0xFFF
                continue
            m = r[dp] + 16
            dp += 1
            if dp + m > n:
                return None
            for c in r[dp:dp + m]:
                out.append(c)
                win[pos] = c
                pos = (pos + 1) & 0xFFF
            dp += m
    except IndexError:
        return None
    if len(out) != size or fp < fend - 1:
        return None
    return bytes(out), dp - p


def ww_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    freq = [0] * 256
    for c in d:
        freq[c] += 1
    com = sorted(range(256), key=lambda c: -freq[c])[:4]
    ccost = {com[0]: 3, com[1]: 5, com[2]: 6, com[3]: 7}
    Z = 0xFEE
    ext = bytes(Z) + d
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    head = {}
    prev = [-1] * len(ext)
    # хеш-ланцюжки по парах байтів (з нулями попереду)
    for k in range(Z - 1):
        key = ext[k:k + 2]
        prev[k] = head.get(key, -1)
        head[key] = k
    from collections import deque
    dq = deque()                     # мінімум (cost[i] - 8i) для серій «як є»
    for i in range(n + 1):
        # серія n+16..n+271 байтів, що закінчується в i
        j = i - 16
        if j >= 0 and cost[j] < INF:
            v = cost[j] - 8 * j
            while dq and dq[-1][0] >= v:
                dq.pop()
            dq.append((v, j))
        while dq and dq[0][1] < i - 271:
            dq.popleft()
        if dq and i >= 16:
            v, j0 = dq[0]
            c = v + 15 + 8 * i
            if c < cost[i]:
                cost[i] = c
                back[i] = ('run', i - j0)
        if i == n:
            break
        ci = cost[i]
        e = Z + i
        # байт як є / частий
        c = ci + ccost.get(d[i], 9)
        if c < cost[i + 1]:
            cost[i + 1] = c
            back[i + 1] = ('c', 1) if d[i] in ccost else ('l', 1)
        # повтори
        if i + 2 <= n:
            key = ext[e:e + 2]
            j = head.get(key, -1)
            best_s = 0      # найдовший короткий (відстань ≤ 256)
            best_sd = 0
            best_l = 0
            best_ld = 0
            tries = 0
            while j >= 0 and e - j <= 0x1000 and tries < 96:
                tries += 1
                L = 0
                lim = min(18, n - i)
                while L < lim and ext[j + L] == ext[e + L]:
                    L += 1
                dist = e - j
                if dist <= 256 and min(L, 9) > best_s:
                    best_s, best_sd = min(L, 9), dist
                if L > best_l:
                    best_l, best_ld = L, dist
                if best_l == 18 and best_s == 9:
                    break
                j = prev[j]
            for L in range(2, best_s + 1):
                c = ci + 15
                if c < cost[i + L]:
                    cost[i + L] = c
                    back[i + L] = ('s', L, best_sd)
            for L in range(3, best_l + 1):
                c = ci + 18
                if c < cost[i + L]:
                    cost[i + L] = c
                    back[i + L] = ('m', L, best_ld)
        if e + 1 < len(ext):
            key = ext[e:e + 2]
            prev[e] = head.get(key, -1)
            head[key] = e
    toks = []
    i = n
    while i > 0:
        t = back[i]
        toks.append(t)
        i -= t[1]
    toks.reverse()
    bits = []
    data_out = bytearray()
    i = 0
    for t in toks:
        kind = t[0]
        if kind == 'l':
            bits.append(1)
            data_out.append(d[i])
        elif kind == 'c':
            k = com.index(d[i])
            bits += [[0, 0, 1], [0, 0, 0, 0, 1], [0, 0, 0, 0, 0, 1], [0, 0, 0, 0, 0, 0, 1]][k]
        elif kind == 'm':
            L, dist = t[1], t[2]
            o = (Z + i - dist) & 0xFFF
            bits += [0, 1]
            data_out += bytes((o & 0xFF, (o >> 4) & 0xF0 | (L - 3)))
        elif kind == 's':
            L, dist = t[1], t[2]
            v = L - 2
            bits += [0, 0, 0, 1, v >> 2 & 1, v >> 1 & 1, v & 1]
            data_out.append(0x100 - dist)
        else:
            L = t[1]
            bits += [0] * 7
            data_out.append(L - 16)
            data_out += d[i:i + L]
        i += t[1]
    fl = bytearray((len(bits) + 7) // 8)
    for k, b in enumerate(bits):
        if b:
            fl[k >> 3] |= 1 << (k & 7)
    return (len(fl).to_bytes(2, 'little') + bytes(fl) + n.to_bytes(2, 'little') + bytes(com)
            + bytes(data_out))


def ww_scan(rom):
    r = bytes(rom)
    if r.find(_WW_SIG, 0, min(len(r), 0x80000)) < 0:
        return []
    res = []
    seen = set()
    T = 0x100000
    for k in range(256):
        q = T + 0x20 * k
        if q + 0x20 > len(r):
            break
        p = int.from_bytes(r[q + 0x14:q + 0x18], 'big')
        if p == 0xFFFFFFFF or not 0x200 <= p < len(r) - 8 or p in seen:
            continue
        x = ww_decode(r, p)
        if not x or len(x[0]) < 32:
            continue
        seen.add(p)
        refs = []
        lens = []
        for kk in range(256):
            qq = T + 0x20 * kk
            if qq + 0x20 > len(r):
                break
            if int.from_bytes(r[qq + 0x14:qq + 0x18], 'big') == p:
                refs.append(qq + 0x14)
                lens.append(qq + 0x18)
        res.append([p, len(x[0]), x[1], 'mmww', {'refs': tuple(refs), 'lens': tuple(lens)}])
    return res


# Wily Wars при старті звіряє 16 сум слів ROM (по 128 КБ) з таблицею за адресою $200
# (інакше — червоний екран). Тож після запису повертаємо кожну змінену частину до її суми,
# підправляючи одне слово у вільному місці цієї ж частини, а суму всього ROM (її Rozpack пише в
# заголовок) — словом за межами перевірених 1,875 МБ.
_WW_CHUNKS = [(k * 0x20000, (k + 1) * 0x20000) for k in range(16)]


def _ww_wsum(rom, lo, hi):
    data = bytes(rom[lo:min(hi, len(rom))])
    if len(data) & 1:
        data += b'\0'
    if not data:
        return 0
    a = array('H')
    a.frombytes(data)
    if sys.byteorder == 'little':
        a.byteswap()
    return sum(a) & 0xFFFF


def _ww_free_word(rom, lo, hi, avoid, prefer=None):
    """Парне слово у вільному місці [lo, hi) поза avoid: спершу в prefer, далі в серії FF/00 ≥ 16 байтів."""
    if prefer:
        a, b = max(prefer[0], lo), min(prefer[1], hi)
        q = (b - 2) & ~1
        if q >= a and q >= lo:
            return q
    for fill in (b'\xff' * 16, b'\x00' * 16):
        i = bytes(rom).find(fill, lo, hi)
        while i >= 0:
            q = (i + 8) & ~1
            if not (avoid[0] - 2 < q < avoid[1]):
                return q
            i = bytes(rom).find(fill, i + 16, hi)
    return None


def ww_fix_sums(rom, avoid=(0, 0), prefer=None):
    """Повертає список проблем (порожній — усе гаразд)."""
    bad = []
    # Rozpack при збереженні запише в заголовок нову адресу кінця ROM — враховуємо це заздалегідь
    if int.from_bytes(rom[0x1A4:0x1A8], 'big') < len(rom) - 1:
        rom[0x1A4:0x1A8] = (len(rom) - 1).to_bytes(4, 'big')
    # частина 0 — код без вільного місця: її зміну (адреса кінця ROM) переносимо в таблицю сум —
    # змінюємо суму однієї з частин 1–15 з вільним місцем, а саму частину підганяємо нижче
    d0 = (int.from_bytes(rom[0x200:0x202], 'big') - _ww_wsum(rom, 0, 0x20000)) & 0xFFFF
    if d0:
        for k in range(15, 0, -1):
            lo, hi = _WW_CHUNKS[k]
            if _ww_free_word(rom, lo, hi, avoid, prefer) is not None:
                q = 0x200 + 2 * k
                v = int.from_bytes(rom[q:q + 2], 'big')
                rom[q:q + 2] = ((v + d0) & 0xFFFF).to_bytes(2, 'big')
                break
        else:
            bad.append(0)
    for k in range(1, 16):
        lo, hi = _WW_CHUNKS[k]
        if lo >= len(rom):
            break
        want = int.from_bytes(rom[0x200 + 2 * k:0x202 + 2 * k], 'big')
        cur = _ww_wsum(rom, lo, hi)
        if cur == want:
            continue
        q = _ww_free_word(rom, lo, hi, avoid, prefer)
        if q is None:
            bad.append(k)
            continue
        v = int.from_bytes(rom[q:q + 2], 'big')
        rom[q:q + 2] = ((v + want - cur) & 0xFFFF).to_bytes(2, 'big')
    # сума всього ROM від $200 (Rozpack запише її в заголовок) має лишитися як була
    want = int.from_bytes(rom[0x18E:0x190], 'big')
    cur = _ww_wsum(rom, 0x200, len(rom))
    if cur != want:
        q = _ww_free_word(rom, _WW_CHUNKS[15][1], len(rom), avoid, prefer)
        if q is None:
            bad.append(16)
        else:
            v = int.from_bytes(rom[q:q + 2], 'big')
            rom[q:q + 2] = ((v + want - cur) & 0xFFFF).to_bytes(2, 'big')
    return bad


def _ww_table_ok(rom):
    return all(_ww_wsum(rom, lo, hi) == int.from_bytes(rom[0x200 + 2 * k:0x202 + 2 * k], 'big')
               for k, (lo, hi) in enumerate(_WW_CHUNKS))


class CapcomWWFmt(Fmt):
    """Wily Wars: блок за адресою з таблиці рівнів — можна переносити."""
    MD_LIMIT = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4].get('refs', ()))

    def pack_for(self, rom, e, data):
        return ww_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має лежати за парною адресою.', True)
        if tgt + len(dlg.blob()) > 0x200000:
            return ('Вище 2 МБ у Wily Wars — збереження (EEPROM): блок має закінчуватися до $200000.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        for q in ptrs:
            app.rom[q:q + 4] = target.to_bytes(4, 'big')
        return len(ptrs)

    def update_tables(self, app, entry, blob, data_len):
        for q in entry[4].get('lens', ()):
            app.rom[q:q + 4] = ((len(blob) + 1) & ~1).to_bytes(4, 'big')
        app._ww_blob = len(blob)

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        n = getattr(app, '_ww_blob', 0)
        prefer = None
        if target == entry[0]:
            prefer = (target + n, entry[0] + entry[2])      # хвіст старого місця (Rozpack залив FF)
        bad = ww_fix_sums(app.rom, (target, target + n), prefer)
        if bad:
            return ', УВАГА: не знайшлося вільного слова, щоб виправити контрольні суми гри (частини %s) — ' \
                   'гра покаже червоний екран' % ', '.join(map(str, bad))
        return ', контрольні суми гри виправлено'

    def extra_warnings(self, dlg, d):
        return [('Гра звіряє контрольні суми ROM: Rozpack виправить їх сам після запису цього блоку. Інші зміни '
                 '(наприклад, блоки Enigma) без цього дадуть червоний екран.', False)]

    def reprobe(self, app, e):
        x = ww_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'mmww', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ww_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'mmww', entry[4]]] if x else []

# =====================================================================
#  Mega Man Battle Network (GBA): звичайний LZ77 BIOS, але вказівники на стиснені дані
#  позначені старшим бітом (88xxxxxxh), а частина блоків лежить в описах карт за 32-бітовими
#  зсувами від початку опису. Стандартне сканування таких блоків не бачить (вказівник не
#  схожий на адресу, розмір не кратний 32). Блоки з вказівником можна переносити (Rozpack
#  перепише вказівник, зберігши старший біт), блоки за зсувами — лише заміна на місці.
# =====================================================================
def _bn_lz_opt(d, mind=2, depth=4096):
    """Оптимальний LZ77 BIOS, безпечний для VRAM (відстань ≥ 2), без вирівнювання в кінці."""
    n=len(d);head={};prev=[-1]*n;M=[None]*n
    for i in range(n):
        if i+3<=n:
            k=d[i:i+3];j=head.get(k,-1);bl=2;cnt=0;lim=min(18,n-i);lst=[]
            while j>=0 and i-j<=4096 and cnt<depth:
                if i-j>=mind and bl<lim and d[j+bl]==d[i+bl]:
                    l=3
                    while l<lim and d[j+l]==d[i+l]: l+=1
                    if l>bl:
                        bl=l;lst.append((l,i-j))
                        if l==lim: break
                j=prev[j];cnt+=1
            M[i]=lst;prev[i]=head.get(k,-1);head[k]=i
    cost=[0]*(n+1);ch=[None]*n
    for i in range(n-1,-1,-1):
        best=9+cost[i+1];b=None;lo=3
        for L,dd in (M[i] or ()):
            for l in range(lo,L+1):
                v=17+cost[i+l]
                if v<best: best,b=v,(l,dd)
            lo=L+1
        cost[i]=best;ch[i]=b
    out=bytearray((0x10,n&255,n>>8&255,n>>16&255));i=0
    while i<n:
        fp=len(out);out.append(0);f=0
        for k in range(8):
            if i>=n: break
            c=ch[i]
            if c is None: out.append(d[i]);i+=1
            else:
                l,dd=c;x=dd-1;f|=0x80>>k;out.append(((l-3)<<4)|(x>>8));out.append(x&255);i+=l
        out[fp]=f
    return bytes(out)


_BN_CODES = (b'AE2', b'A6B', b'A3X', b'B4W', b'B4B', b'BRB', b'BRK', b'BR5', b'BR6')


def bn_scan(rom):
    r = bytes(rom)
    n = len(r)
    if bytes(r[0xAC:0xAF]) not in _BN_CODES:
        return []
    refs = {}
    hi = 0
    for i, w in enumerate(struct.unpack('<%dI' % (n >> 2), r[:n & ~3])):
        a = w & 0x7FFFFFFF
        if 0x08000000 <= a < 0x08000000 + n:
            refs.setdefault(a - 0x08000000, []).append((4 * i, w >> 31))
            if w >> 31 and r[a - 0x08000000] == 0x10:
                hi += 1
    found = {}

    def lz(t, mn=32):
        if t + 8 > n or r[t] != 0x10 or t & 3:
            return None
        p = probe(r, t)
        if not p or p[0] < mn:
            return None
        cl = p[1]
        e = (cl + 3) & ~3
        if t + e <= n and not any(r[t + cl:t + e]):
            cl = e
        return p[0], cl

    for t, rl in refs.items():
        if not any(h for _q, h in rl) and t in found:
            continue
        x = lz(t, 8)           # на блок указує вказівник — беремо й дрібні (карти, дані)
        if x:
            found[t] = [t, x[0], x[1], 'bnlz', {'refs': [q for q, _h in rl], 'hi': [h for _q, h in rl]}]
    for B in list(refs):
        if B & 3:
            continue
        for k in range(64):
            q = B + 4 * k
            if q + 4 > n:
                break
            w = struct.unpack_from('<I', r, q)[0] & 0x7FFFFFFF
            if not 4 <= w < 0x100000:
                continue
            t = B + w
            if t in found:
                continue
            x = lz(t)
            if x:
                found[t] = [t, x[0], x[1], 'bnlz', {'arc': B}]
    out = []
    last = 0
    for t in sorted(found):
        if t < last:
            continue
        out.append(found[t])
        last = t + found[t][2]
    return out


class CapcomBNFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return 'arc' in (dlg.entry[4] or {})

    def in_place_why(self, dlg):
        return 'на блок указує зсув усередині опису карти, а не вказівник'

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return bn_pack(data)

    def target_problem(self, dlg, tgt):
        if tgt & 3:
            return ('BIOS читає ці дані словами: адреса має бути кратна 4.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        k = 0
        for q, h in zip(m.get('refs', ()), m.get('hi', ())):
            if q in ptrs:
                struct.pack_into('<I', app.rom, q, (0x08000000 + target) | (h << 31))
                k += 1
        return k


def bn_pack(data):
    z = _bn_lz_opt(bytes(data), mind=2)
    return z + bytes(-len(z) % 4)


def _cap_scan_tables(rom, platform):
    if platform == 'snes':
        return mmx_scan(rom) + capsnes_scan(rom) + bofm_scan(rom) + bof2_scan(rom) + dc_scan(rom) + ff2_scan(rom) + wg_scan(rom) + sf_scan(rom) + kr_scan(rom) + bk_scan(rom) + kd_scan(rom) + gt_scan(rom)
    if platform == 'gb':
        return oosz_scan(rom) + dwrl_scan(rom)
    if platform in ('gba', 'nds'):
        return capcom_scan(rom) + (sg_scan(rom) + bn_scan(rom) + mq_scan(rom) if platform == 'gba' else [])
    if platform == 'md':
        return ww_scan(rom)
    return []


def _cap_unpack(rom, e):
    f = e[3]
    if f == 'bnlz':
        p = probe(rom, e[0])
        return (decompress(rom, e[0]), max(p[1], e[2])) if p else None
    if f == 'mmww':
        return ww_decode(rom, e[0])
    if f in ('dcbg', 'dcsp'):
        return dc_unpack(rom, e)
    if f == 'cff2':
        return ff2_decompress(rom, e[0])
    if f in ('wglz', 'wgsz', 'wgtl'):
        return wg_unpack(rom, e)
    if f == 'capcom':
        return capcom_decompress(rom, e[0], e[1])
    if f == 'mmx':
        return mmx_decompress(rom, e[0], e[1])
    if f == 'bofm':
        return bofm_decompress(rom, e[0], e[1])
    if f == 'bof2':
        tab, idx = e[4][0], e[4][1]
        return bof2_decompress(rom, e[0], e[1], bool(rom[tab + idx * 5 + 2] & 0x40))
    if f == 'cap8':
        return cap8_decompress(rom, e[0], e[1])
    if f == 'gbcap':
        return gbcap_decompress(rom, e[0])
    if f == 'oosz':
        return oosz_decompress(rom, e) if len(e) > 4 and isinstance(e[4], tuple) else None
    if f == 'dwrl':
        return dwrl_decompress(rom, e[0])
    if f == 'cff3':
        return cff3_decompress(rom, e[0])
    if f == 'ssf2':
        return sf_decode(rom, e[0], e[4]['n'])
    if f == 'krlz':
        x = kr_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if f == 'kdpl':
        return kd_decode(rom, e[0])
    if f in ('mqgm', 'gtgm'):
        x = mq_decode(rom, e[0], e[4]['n'])
        if x and e[4].get('cut'):
            return x[0], e[2]
        return (x[0], max(x[1], e[2])) if x else None
    if f == 'sgng':
        x = sg_decode(rom, e[0])
        return (x[0], max(x[1], e[2])) if x else None
    return None


def _cap_pack(data, kind, meta):
    if kind == 'bnlz':
        return bn_pack(data)
    if kind == 'mmww':
        return ww_encode(data)
    if kind in ('dcbg', 'dcsp'):
        return dc_encode(data)
    if kind == 'cff2':
        return ff2_compress(data, (meta or {}).get('junk'))
    if kind == 'wglz':
        return wg_lz_encode(data)
    if kind == 'wgsz':
        return wg_sz_encode(data)
    if kind == 'wgtl':
        return wg_tl_encode(data, (meta or {}).get('mode', 0x11))
    if kind == 'capcom':
        return capcom_compress(data)
    if kind == 'mmx':
        return mmx_compress(data)
    if kind == 'bofm':
        return bofm_compress(data)
    if kind == 'bof2':
        return bof2_compress(data)[0]
    if kind == 'cap8':
        return cap8_compress(data)
    if kind == 'gbcap':
        return gbcap_compress(data)
    if kind == 'oosz':
        return oosz_compress(data)
    if kind == 'dwrl':
        return dwrl_compress(data)
    if kind == 'cff3':
        return cff3_compress(data)
    if kind == 'ssf2':
        return sf_encode(data, meta)
    if kind == 'krlz':
        return kr_encode(data)
    if kind == 'kdpl':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів (стільки тайлів чекає гра).' % n)
        return kd_encode(data, (meta or {}).get('mode', 0x11))
    if kind in ('mqgm', 'gtgm'):
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів (стільки записано в таблиці гри).' % n)
        return mq_encode(data)
    if kind == 'sgng':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів.' % n)
        return sg_encode(data)
    raise ValueError(kind)


def _cap_probe_block(rom, off, kind, max_size, strict):
    if kind == 'bnlz':
        p = probe(rom, off)
        return (p[0], p[1]) if p else None
    if kind == 'mmww':
        r = ww_decode(rom, off)
        return (len(r[0]), r[1]) if r else None
    if kind == 'gbcap':
        r = gbcap_decompress(rom, off, max_size)
        return (len(r[0]), r[1]) if r else None
    if kind == 'cff3':
        r = cff3_decompress(rom, off)
        return (len(r[0]), r[1]) if r else None
    return None


BEHAVIORS = {'capcom': CapcomTableFmt, 'mmx': CapcomTableFmt, 'bofm': CapcomBoFFmt, 'bof2': CapcomBoFFmt,
             'cap8': Capcom8Fmt, 'gbcap': CapcomGBFmt, 'oosz': CapcomOraFmt, 'dwrl': CapcomDWFmt,
             'cff3': CapcomFF3Fmt, 'dcbg': CapcomDCFmt, 'dcsp': CapcomDCFmt, 'cff2': CapcomFF2Fmt,
             'wglz': CapcomWGFmt, 'wgsz': CapcomWGFmt, 'wgtl': CapcomWGFmt, 'ssf2': CapcomSFFmt, 'krlz': CapcomKRFmt, 'sgng': CapcomSGFmt, 'mqgm': CapcomMQFmt, 'gtgm': CapcomGTFmt, 'kdpl': CapcomKDFmt, 'mmww': CapcomWWFmt, 'bnlz': CapcomBNFmt}


# =====================================================================
#  The Little Mermaid (GB) — RLE тайлів і карт (колишній little_mermaid.py)
# =====================================================================
# =====================================================================
#  Потік: байт c; c < $80 — c байтів як є; c ≥ $80 — (c & $7F) повторів наступного байта (0 означає 256).
#  Кінця немає: скільки байтів розпакувати, задає код (LD BC перед викликом розпаковувача).
#  Адреса потоку — LD HL у коді або слово в таблиці рівнів; банк — LD A,bb / CALL перемикача банку
#  перед викликом. Ті самі адреси трапляються в різних банках, тому — лише заміна на місці.
# =====================================================================
_LM_DEC = _re.compile(rb'\x7e\xcb\x7f\x28\x09\xcb\xbf\xcd..\x18\xf4\xc1\xc9\xc5\x47\x23\xf3\x7e\xcd', _re.S)
_LM_BANK = bytes.fromhex('f3ea0021ea00c1fbc9')


def lm_dec(r, p, n):
    """(дані, кінець, перебіг) або None — потік має лежати в одному банку."""
    out = bytearray()
    lim = min(len(r), (p // 0x4000 + 1) * 0x4000)
    while len(out) < n:
        if p >= lim:
            return None
        c = r[p]
        p += 1
        k = (c & 0x7F) or 256
        if c & 0x80:
            if p >= lim:
                return None
            out += bytes((r[p],)) * k
            p += 1
        else:
            if p + k > lim:
                return None
            out += r[p:p + k]
            p += k
    return bytes(out[:n]), p, len(out) - n


def lm_enc(data):
    d = bytes(data)
    N = len(d)
    INF = 1 << 60
    run = [1] * (N + 1)
    for i in range(N - 2, -1, -1):
        run[i] = run[i + 1] + 1 if d[i] == d[i + 1] else 1
    cost = [INF] * (N + 1)
    how = [None] * (N + 1)
    cost[N] = 0
    for i in range(N - 1, -1, -1):
        best, h = INF, None
        rl = min(run[i], 127)
        if rl >= 2:
            for L in range(2, rl + 1):
                v = 2 + cost[i + L]
                if v < best:
                    best, h = v, ('r', L)
        for L in range(1, min(127, N - i) + 1):
            v = 1 + L + cost[i + L]
            if v < best:
                best, h = v, ('l', L)
        cost[i], how[i] = best, h
    out = bytearray()
    i = 0
    while i < N:
        t, L = how[i]
        if t == 'r':
            out += bytes((0x80 | L, d[i]))
        else:
            out.append(L)
            out += d[i:i + L]
        i += L
    return bytes(out)


def lm_scan(rom):
    r = bytes(rom)
    m = _LM_DEC.search(r, 0, 0x4000)
    bsw = r.find(_LM_BANK, 0, 0x4000)
    if not m or bsw < 0:
        return []
    dec = m.start()
    nb = len(r) // 0x4000
    call = _re.compile(rb'[\xcd\xc3]' + _re.escape(bytes((dec & 0xFF, dec >> 8))))
    bset = _re.compile(rb'\x3e(.)[\xcd\xc3]' + _re.escape(bytes((bsw & 0xFF, bsw >> 8))), _re.S)
    found = {}
    for mc in call.finditer(r):
        s = mc.start()
        w0 = max(0, s - 48)
        w = r[w0:s]
        hl = None
        for mm in _re.finditer(rb'\x21(..)', w, _re.S):
            hl = (mm.start(), mm.group(1)[0] | mm.group(1)[1] << 8, w0 + mm.start() + 1)
        for mm in _re.finditer(rb'\xfa(..)\x6f\xfa(..)\x67', w, _re.S):
            a = mm.group(1)[0] | mm.group(1)[1] << 8
            a2 = mm.group(2)[0] | mm.group(2)[1] << 8
            if a2 == a + 1 and a < 0x4000 and (hl is None or mm.start() > hl[0]):
                hl = (mm.start(), r[a] | r[a + 1] << 8, a)
        bc = None
        for mm in _re.finditer(rb'\x01(..)', w, _re.S):
            if hl is None or mm.start() > hl[0] - 6:
                bc = mm.group(1)[0] | mm.group(1)[1] << 8
        if hl is None or bc is None or not 0x4000 <= hl[1] < 0x8000 or not 0 < bc <= 0x2000:
            continue
        a = hl[1]
        if s >= 0x4000:
            bk = s // 0x4000
        else:
            bk = None
            for mm in bset.finditer(r, max(0, s - 600), s):
                bk = mm.group(1)[0]
        cand = []
        if bk is not None and 0 < bk < nb:
            o = bk * 0x4000 + (a & 0x3FFF)
            x = lm_dec(r, o, bc)
            if x and x[2] <= 2:
                cand = [(o, x)]
        if not cand:
            for b in range(1, nb):
                o = b * 0x4000 + (a & 0x3FFF)
                x = lm_dec(r, o, bc)
                if x and x[2] == 0:
                    cand.append((o, x))
            if len(cand) != 1:
                continue
        o, x = cand[0]
        old = found.get(o)
        if old and old[0] != bc:
            if bc < old[0]:
                continue
        found[o] = (bc, x[1] - o)
    out = []
    last = -1
    for o in sorted(found):
        n, cl = found[o]
        if o < last:
            continue
        out.append([o, n, cl, 'lmrl', {'n': n}])
        last = o + cl
    return out


class LMFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреса записана в коді без номера банку (та сама адреса — в різних банках)'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        x = lm_dec(app.rom, e[0], e[1])
        return [e[0], e[1], x[1] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def _lm_detect(rom, platform):
    r = bytes(rom)
    return platform == 'gb' and bool(_LM_DEC.search(r, 0, 0x4000)) and r.find(_LM_BANK, 0, 0x4000) >= 0


def _lm_scan_tables(rom, platform):
    return lm_scan(rom) if platform == 'gb' else []


def _lm_scan_full(rom, platform, opt):
    return []


def _lm_unpack(rom, e):
    n = (e[4] or {}).get('n', e[1])
    x = lm_dec(rom, e[0], n)
    return (x[0], x[1] - e[0]) if x else None


def _lm_pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає код гри.' % n)
    return lm_enc(data)


def _lm_probe_block(rom, off, kind, max_size, strict):
    return None


# ---- спільний вхід плагіна (The Little Mermaid (GB) додано сюди) ----
_LM_PLATFORMS = ('gb',)
_LM_KINDS = set({'lmrl': 'Capcom RLE (The Little Mermaid, GB)'})

_LM_T_PLATFORMS = PLATFORMS
PLATFORMS = tuple(dict.fromkeys(tuple(PLATFORMS) + tuple(_LM_PLATFORMS)))

def _cap2_detect(rom, platform):
    return (platform in _LM_T_PLATFORMS and True) or (platform in _LM_PLATFORMS and _lm_detect(rom, platform))


def _cap2_scan_tables(rom, platform):
    out = []
    if platform in _LM_T_PLATFORMS and True:
        r = _cap_scan_tables(rom, platform)
        out += r or []
    if platform in _LM_PLATFORMS and _lm_detect(rom, platform):
        r = _lm_scan_tables(rom, platform)
        out += r or []
    return out


def _cap2_scan_full(rom, platform, opt):
    out = []
    if platform in _LM_T_PLATFORMS and True:
        r = _cap_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    if platform in _LM_PLATFORMS and _lm_detect(rom, platform):
        r = _lm_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    return out


def _cap2_unpack(rom, e):
    if entry_fmt(e) in _LM_KINDS:
        return _lm_unpack(rom, e)
    return _cap_unpack(rom, e)


def _cap2_pack(data, kind, meta):
    if kind in _LM_KINDS:
        return _lm_pack(data, kind, meta)
    return _cap_pack(data, kind, meta)


def _cap2_probe_block(rom, off, kind, max_size, strict):
    if kind in _LM_KINDS:
        return _lm_probe_block(rom, off, kind, max_size, strict)
    return _cap_probe_block(rom, off, kind, max_size, strict)


FORMATS = dict(FORMATS, **{'lmrl': 'Capcom RLE (The Little Mermaid, GB)'})
BEHAVIORS = dict(BEHAVIORS, **{'lmrl': LMFmt})


# =====================================================================
#  TaleSpin (GB) — повтор байта через один (колишній talespin.py)
# =====================================================================
# =====================================================================
#  Блок: [розмір lo hi] + групи: байт прапорців (від старшого біта) і до 8 байтів;
#  біт 1 — байт із потоку, 0 — той самий байт, що два байти тому (на початку — нулі).
#  Блоки лежать у банках ланцюжками один за одним; адреси — у коді (LD HL / LD A,банк / CALL)
#  і в описах світів. Тому — лише заміна на місці.
# =====================================================================
_TS_DEC = bytes.fromhex('afeaffc0ea00c1cb38cb19cb38cb19cb38cb19c52a4f0608cb1130032a1803faffc012')


def ts_dec(r, o):
    """(дані, кінець) або None."""
    if o + 2 > len(r):
        return None
    n = r[o] | r[o + 1] << 8
    if n == 0 or n % 8:
        return None
    p = o + 2
    lim = min(len(r), (o // 0x4000 + 1) * 0x4000)
    out = bytearray(2)
    for _ in range(n // 8):
        if p >= lim:
            return None
        f = r[p]
        p += 1
        for _k in range(8):
            if f & 0x80:
                if p >= lim:
                    return None
                out.append(r[p])
                p += 1
            else:
                out.append(out[-2])
            f = (f << 1) & 0xFF
    return bytes(out[2:]), p


def ts_enc(data):
    d = bytes(data)
    if not d or len(d) % 8 or len(d) > 0xFFF8:
        raise ValueError('Розмір даних має бути кратним 8 байтам.')
    out = bytearray((len(d) & 0xFF, len(d) >> 8))
    prev = bytearray(2) + d
    for g in range(0, len(d), 8):
        f = 0
        lit = bytearray()
        for k in range(8):
            i = g + k
            f <<= 1
            if d[i] != prev[i]:
                f |= 1
                lit.append(d[i])
        out.append(f)
        out += lit
    return bytes(out)


def _ok(r, o):
    if o + 2 > len(r):
        return None
    n = r[o] | r[o + 1] << 8
    if n % 16 or not 16 <= n <= 0x2000:
        return None
    return ts_dec(r, o)


def ts_scan(rom):
    r = bytes(rom)
    dp = r.find(_TS_DEC, 0, 0x4000)
    if dp < 0:
        return []
    # точка входу: LD A,(банк) / PUSH AF / ... — шукаємо CALL на «вхід з банком у A»
    ent = None
    for m in _re.finditer(rb'\x4f\xfa(..)\xf5\x79\xea\1\xcd..\xf1\xea\1\xc9', r[:0x4000], _re.S):
        ent = m.start()
    if ent is None:
        return []
    nb = len(r) // 0x4000
    seeds = set()
    call = _re.compile(rb'\x3e(.)\xcd' + _re.escape(bytes((ent & 0xFF, ent >> 8))), _re.S)
    var_banks = []
    for m in call.finditer(r):
        s = m.start()
        bk = m.group(1)[0]
        w = r[max(0, s - 10):s]
        for mm in _re.finditer(rb'\x21(..)', w, _re.S):
            a = mm.group(1)[0] | mm.group(1)[1] << 8
            if 0x4000 <= a < 0x8000 and 0 < bk < nb:
                seeds.add(bk * 0x4000 + (a & 0x3FFF))
        if _re.search(rb'\x2a\x66\x6f\x11..$', w, _re.S):
            var_banks.append(bk)
    # описи світів: таблиця адрес (LD HL,таблиця / ADD HL,DE / LD A,(HL+) / LD H,(HL) / LD L,A),
    # у кожному описі за зсувом 5 — адреса тайлів світу
    for m in _re.finditer(rb'\x21(..)\x19\x2a\x66\x6f', r, _re.S):
        t = m.group(1)[0] | m.group(1)[1] << 8
        if t >= 0x4000:
            continue
        for i in range(16):
            w = r[t + 2 * i] | r[t + 2 * i + 1] << 8
            if not 0x150 <= w < 0x3FF0:
                break
            a = r[w + 5] | r[w + 6] << 8
            if 0x4000 <= a < 0x8000:
                for bk in var_banks:
                    o = bk * 0x4000 + (a & 0x3FFF)
                    if _ok(r, o):
                        seeds.add(o)
    blocks = {}

    def chain(o):
        c = []
        while True:
            x = _ok(r, o)
            if not x:
                break
            c.append((o, x))
            o = x[1]
        return c

    for s in seeds:
        for o, x in chain(s):
            blocks[o] = x
    for b in range(1, nb):
        c = chain(b * 0x4000)
        if any(o in seeds for o, _ in c):
            for o, x in c:
                blocks[o] = x
    out = []
    last = -1
    for o in sorted(blocks):
        x = blocks[o]
        if o < last:
            continue
        out.append([o, len(x[0]), x[1] - o, 'tsp2', {'n': len(x[0])}])
        last = x[1]
    return out


class TSFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'блоки лежать ланцюжком, а адреси записані в коді й описах світів'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        x = ts_dec(app.rom, e[0])
        return [e[0], len(x[0]), x[1] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def _tsg_detect(rom, platform):
    return platform == 'gb' and bytes(rom).find(_TS_DEC, 0, 0x4000) >= 0


def _tsg_scan_tables(rom, platform):
    return ts_scan(rom) if platform == 'gb' else []


def _tsg_scan_full(rom, platform, opt):
    return []


def _tsg_unpack(rom, e):
    return ts_dec(rom, e[0])


def _tsg_pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає гра.' % n)
    return ts_enc(data)


def _tsg_probe_block(rom, off, kind, max_size, strict):
    return None


# ---- спільний вхід плагіна (TaleSpin (GB) додано сюди) ----
_TSG_PLATFORMS = ('gb',)
_TSG_KINDS = set({'tsp2': 'Capcom TaleSpin: повтор байта через один (тайли)'})

_TSG_T_PLATFORMS = PLATFORMS
PLATFORMS = tuple(dict.fromkeys(tuple(PLATFORMS) + tuple(_TSG_PLATFORMS)))

def detect(rom, platform):
    return (platform in _TSG_T_PLATFORMS and _cap2_detect(rom, platform)) or (platform in _TSG_PLATFORMS and _tsg_detect(rom, platform))


def scan_tables(rom, platform):
    out = []
    if platform in _TSG_T_PLATFORMS and _cap2_detect(rom, platform):
        r = _cap2_scan_tables(rom, platform)
        out += r or []
    if platform in _TSG_PLATFORMS and _tsg_detect(rom, platform):
        r = _tsg_scan_tables(rom, platform)
        out += r or []
    return out


def scan_full(rom, platform, opt):
    out = []
    if platform in _TSG_T_PLATFORMS and _cap2_detect(rom, platform):
        r = _cap2_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    if platform in _TSG_PLATFORMS and _tsg_detect(rom, platform):
        r = _tsg_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    return out


def unpack(rom, e):
    if entry_fmt(e) in _TSG_KINDS:
        return _tsg_unpack(rom, e)
    return _cap2_unpack(rom, e)


def pack(data, kind, meta):
    if kind in _TSG_KINDS:
        return _tsg_pack(data, kind, meta)
    return _cap2_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    if kind in _TSG_KINDS:
        return _tsg_probe_block(rom, off, kind, max_size, strict)
    return _cap2_probe_block(rom, off, kind, max_size, strict)


FORMATS = dict(FORMATS, **{'tsp2': 'Capcom TaleSpin: повтор байта через один (тайли)'})
BEHAVIORS = dict(BEHAVIORS, **{'tsp2': TSFmt})
