"""Плагін Rozpack. GBA: ігри Brownie Brown — Mother 3 і Sword of Mana: LZ77 у таблицях зсувів
і архівах "sar " (лише заміна на місці). Раніше називався mother3_gba.py.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: Brownie Brown — Mother 3, Sword of Mana (LZ77 у таблицях зсувів і архівах sar)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'m3lz': 'Brownie Brown (Mother 3, Sword of Mana): LZ77 у таблиці зсувів або архіві sar (лише заміна на місці)'}

# =====================================================================
#  Уся стиснена графіка Mother 3 — звичайний LZ77 BIOS, але прямих вказівників на неї майже немає
#  (стандартний пошук знаходить 15 блоків). Гра бере дані двома способами:
#   1) таблиці зсувів: [кількість N][N+1 зсувів u32 від початку таблиці]; зсув 0 — порожній запис,
#      останній зсув — кінець таблиці; розмір запису = наступний ненульовий зсув − поточний.
#      Так зберігаються тайли й карти локацій, фони, спрайти тощо (~4200 блоків);
#   2) архіви "sar ": [magic][кількість][(зсув, розмір) × кількість], зсуви від початку архіву.
#      Стиснені записи мають вигляд ["bg  "/"ccg "/"ccl "][u32 2][u32][LZ77…][вирівнювання]["~bg "…]
#      (фони битв, ефекти; ~1200 блоків).
#  Sword of Mana (той самий розробник) має ті самі таблиці зсувів (інколи гра бере і «кінцевий» зсув
#  як ще один запис), а всередині записів — таблиці 16-бітних зсувів: [u16 × k] від початку таблиці,
#  до зсуву додається 0x10000 щоразу, коли значення зменшується; перше значення = довжина таблиці,
#  нуль у кінці — закінчення (тайли й карти локацій, меню, портрети; ~2200 блоків).
#  Mother 3 займає всі 32 МБ, а 16-бітні зсуви Sword of Mana мусять іти по зростанню, тож блоки
#  замінюються лише на місці: новий стиснений блок має вміститися в місце старого (до наступного
#  запису). Решта байтів запису не змінюється.
#  Пакування VRAM-безпечне (без відстані 1), якщо такий і оригінал; інакше звичайне (коротше).
# =====================================================================

_CODES = (b'A3UJ', b'AVSE', b'AVSP', b'AVSJ', b'AVSD', b'AVSF', b'AVSI', b'AVSS')   # Mother 3; Sword of Mana


def _lz(r, a, sz):
    """Суворо перевірений LZ77 BIOS у межах sz байтів → (розпакований, стиснений, місце) або None."""
    if sz < 8 or r[a] != 0x10:
        return None
    b = bios_probe(r, a, 0x40000, True)
    if not b or b[2] != 'lz77' or b[0] < 32 or b[1] > sz:
        return None
    room = sz if sz - b[1] <= 3 else b[1]     # більший запас — там можуть бути інші дані
    return b[0], b[1], room


def _has_d1(r, a):
    """Чи є в оригінальному потоці LZ77 посилання на відстань 1 (тоді він не призначений для VRAM)."""
    n = r[a + 1] | r[a + 2] << 8 | r[a + 3] << 16
    p = a + 4
    o = 0
    while o < n and p < len(r):
        f = r[p]
        p += 1
        for b in range(8):
            if o >= n:
                break
            if f & (0x80 >> b):
                x = r[p] << 8 | r[p + 1]
                p += 2
                if not x & 0xFFF:
                    return True
                o += (x >> 12) + 3
            else:
                p += 1
                o += 1
    return False


def m3_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    ptrs = {w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n}
    found = {}

    def add(o, x):
        if o in ptrs:                       # блоки з вказівниками знаходить ядро
            return
        old = found.get(o)
        if old is None or x[2] < old[2]:
            found[o] = x

    # 1) таблиці зсувів
    blobs = []
    nw = len(a)
    for k in range(nw - 2):
        c = a[k]
        if not 1 <= c <= 0x4000 or k + c + 2 > nw:
            continue
        T = k * 4
        hs = 4 + 4 * (c + 1)
        end = a[k + c + 1]
        if end < hs or T + end > n:
            continue
        offs = a[k + 1:k + c + 2]
        prev = hs
        ok = True
        nz = []
        for o in offs[:-1]:
            if o == 0:
                continue
            if o < prev or o > end:
                ok = False
                break
            prev = o
            nz.append(o)
        if not ok or not nz:
            continue
        nz.append(end)
        for i in range(len(nz) - 1):
            o = nz[i]
            sz = nz[i + 1] - o
            blobs.append((T + o, sz))
            if sz and r[T + o] == 0x10:
                x = _lz(r, T + o, sz)
                if x:
                    add(T + o, x)
        # Sword of Mana: «кінець» інколи теж запис (гра не перевіряє межу) — розмір невідомий
        q = T + end
        if q + 8 < n:
            blobs.append((q, min(0x80000, n - q)))
            if r[q] == 0x10:
                x = _lz(r, q, min(0x40000, n - q))
                if x:
                    add(q, x)
    # 1б) у записах — таблиці 16-бітних зсувів (Sword of Mana): [u16 × k], зсув = значення +
    #     0x10000 × (скільки разів значення зменшувалося); перше значення = довжина таблиці
    for X, S in blobs:
        if S < 8 or X + 2 > n:
            continue
        f = r[X] | r[X + 1] << 8
        if f < 4 or f & 1 or f > S or f > 0x2000:
            continue
        k = f // 2
        offs = []
        w = prev = 0
        for i in range(k):
            v = r[X + 2 * i] | r[X + 2 * i + 1] << 8
            if v < prev:
                w += 1
            prev = v
            offs.append(v + (w << 16))
        if (r[X + 2 * k - 2] | r[X + 2 * k - 1] << 8) == 0:
            offs.pop()                      # нуль у кінці — закінчення таблиці
        offs = [o for o in offs if o < S]
        if len(offs) < 2:
            continue
        us = sorted(set(offs))
        res = []
        for j, o in enumerate(us):
            nxt = us[j + 1] if j + 1 < len(us) else S
            x = _lz(r, X + o, min(nxt - o, 0x40000)) if r[X + o] == 0x10 else None
            if not x:
                break
            res.append((X + o, x))
        else:
            for q, x in res:
                add(q, x)
    # 2) архіви "sar "
    for m in _re.finditer(b'sar ', r):
        s = m.start()
        if s % 4 or s + 8 > n:
            continue
        c = struct.unpack_from('<I', r, s + 4)[0]
        if not 1 <= c <= 0x4000 or s + 8 + 8 * c > n:
            continue
        for i in range(c):
            o, sz = struct.unpack_from('<II', r, s + 8 + 8 * i)
            q = s + o
            if sz < 24 or q + sz > n:
                continue
            if r[q + 4:q + 8] != b'\x02\x00\x00\x00' or r[q + sz - 4] != 0x7E:
                continue
            x = _lz(r, q + 12, sz - 16)
            if x:
                add(q + 12, x)
    return [[o, x[0], x[2], 'm3lz', {'n': x[0], 'vs': not _has_d1(r, o)}] for o, x in sorted(found.items())]


class M3Fmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'гра знаходить блок за зсувом у своїй таблиці або архіві (Mother 3 заповнює ROM повністю, а 16-бітні зсуви Sword of Mana мусять іти по зростанню)'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за місце старого блоку, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        b = bios_probe(bytes(app.rom), e[0], 0x40000, strict=False)
        return [e[0], b[0], max(b[1], e[2]), e[3], e[4]] if b and b[2] == 'lz77' else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return m3_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    b = bios_probe(bytes(rom[e[0]:e[0] + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, e[0])
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає гра.' % n)
    # VRAM-безпечне стиснення (без відстані 1), лише якщо оригінал теж такий: інакше дані йдуть
    # не у VRAM, а звичайне стиснення коротше й завжди вміщається на місце оригіналу
    return compress(data, (meta or {}).get('vs', True))


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'m3lz': M3Fmt}
