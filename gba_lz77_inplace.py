"""Плагін Rozpack. GBA: LZ77 BIOS без вказівників (лише заміна на місці).
Mario Kart: Super Circuit, GT Advance 3: Pro Concept Racing, Mario vs. Donkey Kong,
Mega Man Battle Network, Boktai: The Sun Is in Your Hand, Boktai 2: Solar Boy Django,
The King of Fighters EX2: Howling Blood, X-Men: Reign of Apocalypse,
Lara Croft Tomb Raider: The Prophecy, Gekido Advance: Kintaro's Revenge.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: LZ77 без вказівників (Mario Kart SC, GT Advance 3, Mario vs. DK, Mega Man BN, Boktai 1–2, KOF EX2, X-Men RoA, Tomb Raider: The Prophecy, Gekido Advance)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'iplz': 'GBA: LZ77 без вказівника (лише заміна на місці)'}

# =====================================================================
#  Уся графіка — звичайний LZ77 BIOS, але більшість блоків не має прямих вказівників:
#  Mario Kart: Super Circuit — тайли трас по 4 КБ, фони меню, набори спрайтів; на них указують зсуви
#    від заголовків наборів і траси — 32-бітні від заголовка та 16-бітні таблиці по 16 записів
#    (стандартний пошук знаходить ~485 блоків із ~1280);
#  GT Advance 3 — тайли й карти трас, фони меню, машини; гра знаходить їх через власні таблиці
#    (стандартний пошук знаходить 1 блок);
#  Mario vs. Donkey Kong — тайли, карти й спрайти рівнів у файлах тем: зсуви від заголовка файлу
#    (стандартний пошук не знаходить нічого); тут беруться й карти з розміром, не кратним 32 (кратним 4);
#  Mega Man Battle Network — графіка за зсувами у власних таблицях гри (розміри кратні 4);
#  Boktai 1–2 — дані рівнів і екранів у архівах, де файл шукають за номером (розміри кратні 4);
#  The King of Fighters EX2 — кадри спрайтів бійців (гра бере їх за зсувами у своїх таблицях);
#  X-Men: Reign of Apocalypse — фони рівнів, спрайти, інтерфейс (зсуви у таблицях гри);
#  Lara Croft Tomb Raider: The Prophecy — тайли рівнів у записах [біти][2][к-сть тайлів] + LZ77 та ін.;
#  Gekido Advance — фони рівнів, бійці, заставки (зсуви від початку записів гри).
#  Після знайденого блоку пошук іде далі одразу за ним, а якщо там не LZ77 — з адреси, кратної 4.
#  Плагін шукає решту перебором (суворо перевірений LZ77, розмір кратний 32, без вказівника) і
#  показує як 'iplz': розпакування й пакування — як у LZ77 BIOS, але лише заміна на місці.
#  Правила для кожної гри — у таблиці _GAMES нижче (коди гри в заголовку ROM).
# =====================================================================
# (коди гри, допуск: стиснений блок може бути більшим за розпакований на стільки байтів, пояснення,
#  [брати й розміри, не кратні 32])
_GAMES = (
    ((b'AMKE', b'AMKP', b'AMKJ'), -1, 'на блок указують 16- і 32-бітні зсуви від заголовків, а не вказівники'),
    ((b'A2GE', b'A2GP', b'A2GJ'), 16, 'гра знаходить блок через власні таблиці, а не вказівники'),
    ((b'BM5E', b'BM5P', b'BM5J'), -1, 'гра знаходить блок за зсувом від заголовка файлу теми, а не за вказівником', True),
    ((b'AREE', b'AREP', b'AREJ'), -1, 'гра знаходить блок за зсувом у своїх таблицях, а не за вказівником', True),
    ((b'U3IE', b'U3IP', b'U3IJ'), -1, 'гра знаходить блок через свої архіви (за номером), а не за вказівником', True),
    ((b'U32E', b'U32P', b'U32J'), -1, 'гра знаходить блок через свої архіви (за номером), а не за вказівником', True),
    ((b'AEXE', b'AEXP', b'AEXJ'), -1, 'гра знаходить кадр спрайта за зсувом у своїх таблицях, а не за вказівником'),
    ((b'AXME', b'AXMP', b'AXMJ'), -1, 'гра знаходить блок за зсувом у своїх таблицях, а не за вказівником'),
    ((b'AL9E', b'AL9P', b'AL9J'), -1, 'гра знаходить блок за зсувом у своїх записах, а не за вказівником', True),
    ((b'AGEE', b'AGEP'), -1, 'гра знаходить блок за зсувом у своїх записах, а не за вказівником'),
)


def _game(rom):
    code = bytes(rom[0xAC:0xB0])
    for g in _GAMES:
        if code in g[0]:
            return g
    return None


def _has_d1(r, a):
    """Чи є в потоці LZ77 посилання на відстань 1 (тоді він не призначений для VRAM)."""
    n = r[a + 1] | r[a + 2] << 8 | r[a + 3] << 16
    p, o = a + 4, 0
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


def ip_scan(rom, g):
    slack = g[1]
    anysz = len(g) > 3 and g[3]
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    ptrs = {w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n}
    out = []
    o = 0
    while o < n - 8:
        if r[o] == 0x10:
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if 64 <= sz <= 0x10000 and (sz % 32 == 0 or o in ptrs or (anysz and not sz % 4)):
                b = bios_probe(r, o, 0x40000, strict=True)
                # справжній потік LZ77 різноманітний; повторюваний візерунок (напр. 10 00 10 00…) лише
                # випадково «розпаковується»
                # (такі збіги ще й майже не «стискають» дані; справжній потік однотонної карти теж бідний
                #  на байти, але стискає її в рази)
                if b and b[1] >= 64 and b[0] * 4 < b[1] * 5 and len(set(r[o:o + b[1]])) < 16:
                    b = None
                if b and b[2] == 'lz77' and b[1] <= b[0] + slack:
                    cl = (b[1] + 3) & ~3
                    if o + cl > n or any(r[o + b[1]:o + cl]):
                        cl = b[1]
                    if o not in ptrs:          # блоки з вказівниками знаходить ядро
                        out.append([o, b[0], cl, 'iplz', {'n': b[0], 'vs': not _has_d1(r, o)}])
                    # наступний блок — одразу за цим (якщо там LZ77) або з найближчої адреси, кратної 4
                    o += cl if o + cl < n and r[o + cl] == 0x10 else (cl + 3) & ~3
                    continue
        o = (o + 4) & ~3
    return out


class IPFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        g = _game(dlg.app.rom)
        return g[2] if g else 'на блок немає вказівника'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        b = bios_probe(bytes(app.rom), e[0], 0x40000, strict=False)
        return [e[0], b[0], max(b[1], e[2]), e[3], e[4]] if b and b[2] == 'lz77' else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and _game(rom) is not None


def scan_tables(rom, platform):
    g = _game(rom) if platform == 'gba' else None
    return ip_scan(rom, g) if g else []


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
    # VRAM-безпечне стиснення (без відстані 1), лише якщо оригінал теж такий: інакше блок іде не у VRAM,
    # а звичайне стиснення коротше й частіше вміщається на місце оригіналу
    return compress(data, (meta or {}).get('vs', True))


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'iplz': IPFmt}
