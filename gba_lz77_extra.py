"""Плагін Rozpack. GBA: LZ77/RLE/Huffman BIOS із вказівниками, але з розміром, не кратним 32.
Pokémon (Ruby, Sapphire, Emerald, FireRed, LeafGreen), Final Fantasy I & II: Dawn of Souls,
Final Fantasy IV і V Advance, Advance Wars 1–2, Super Street Fighter II Turbo Revival,
Kirby & The Amazing Mirror, Kirby: Nightmare in Dream Land, Riviera: The Promised Land,
TMNT 2: Battle Nexus, Batman Begins, Spider-Man: Mysterio's Menace, Spider-Man 3.
Monster Rancher Advance: Хаффман BIOS зі спільними вузлами дерева.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: LZ77 із розміром, не кратним 32 (Pokémon, FF Advance, Advance Wars 1–2, SSF2T, Kirby, Riviera, TMNT 2, Batman Begins, Spider-Man MM, Spider-Man 3); Хаффман зі спільними вузлами (Monster Rancher Advance)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {}

# =====================================================================
#  У цих іграх графіка — звичайні блоки BIOS із прямими 32-бітними вказівниками, і Rozpack їх
#  знаходить сам. Але карти екранів, меню, локацій і кімнат часто мають розпакований розмір,
#  не кратний 32 байтам (карти з невеликим заголовком: 200, 304, 988, 1292, 2060…), і стандартний
#  фільтр сканування їх відкидає. Плагін додає такі блоки, якщо на них є вказівник і вони чисто
#  розпаковуються. Формати — звичайні ядрові ('lz77', 'rle', 'huff4', 'huff8'), тож вставка
#  й перенесення працюють як для решти блоків.
#  Правила для кожної гри — у таблиці _GAMES нижче (коди гри в заголовку ROM).
#  Monster Rancher Advance: Хаффман BIOS (тайли меню й екранів), у дереві якого кілька вузлів мають
#  спільну пару дітей. Гра розпаковує такі блоки без проблем, а сувора перевірка ядра (кожна пара
#  дерева — рівно один раз) їх відкидає. Тут вони додаються будь-якого розміру; під час вставки
#  ядро пакує звичайне дерево.
# =====================================================================
_KINDS = {0x10: 'lz77', 0x30: 'rle', 0x24: 'huff4', 0x28: 'huff8'}

# (коди гри — початок 4-літерного коду, допустимі перші байти, мін. розмір, макс. розмір, лише парні)
_GAMES = (
    # Pokémon Ruby / Sapphire / Emerald / FireRed / LeafGreen: рамки, назви міст, табло, меню
    ((b'AXV', b'AXP', b'BPE', b'BPR', b'BPG'), (0x10,), 64, 0x40000, True),
    # Final Fantasy I & II: Dawn of Souls, FF IV Advance, FF V Advance: карти екранів і локацій
    ((b'BFFE', b'BFFP', b'BFFJ', b'BZ4E', b'BZ4P', b'BZ4J', b'BZ5E', b'BZ5P', b'BZ5J'), (0x10,), 16, 0x40000, True),
    # Advance Wars, Advance Wars 2: Black Hole Rising: карти боїв і екранів із заголовком [ширина][висота]
    ((b'AWRE', b'AWRP', b'AWRJ', b'AW2E', b'AW2P', b'AW2J'), (0x10,), 16, 0x40000, True),
    # Super Street Fighter II Turbo Revival: карти фонів, екранів і меню
    ((b'AXRE', b'AXRP', b'AXRJ'), (0x10,), 16, 0x40000, True),
    # Kirby & The Amazing Mirror, Kirby: Nightmare in Dream Land: дані кімнат (RLE, LZ77, Хаффман);
    # дані кімнат невеликі, більші збіги — звук тощо
    ((b'B8KE', b'B8KP', b'B8KJ', b'A7KE', b'A7KP', b'A7KJ'), (0x10, 0x30, 0x24, 0x28), 16, 0x8000, False),
    # Riviera: The Promised Land: тайли й карти сцен і бойових фонів (16772, 1204, 64516…)
    ((b'BREE', b'BREP', b'BREJ'), (0x10,), 16, 0x40000, True),
    # TMNT 2: Battle Nexus: карти рівнів і екранів (1204, 2052…)
    ((b'BT2E', b'BT2P', b'BT2J'), (0x10,), 16, 0x40000, True),
    # Batman Begins: карти рівнів (2664, 2792…)
    ((b'BBGE', b'BBGP', b'BBGJ'), (0x10,), 16, 0x40000, True),
    # Spider-Man: Mysterio's Menace: карти рівнів і екранів (19170, 30500, 92750…)
    ((b'ASEE', b'ASEP', b'ASEJ'), (0x10,), 16, 0x40000, True),
    # Spider-Man 3: графіка рівнів, екранів і меню (розпаковує власний потоковий LZ77 у WRAM)
    ((b'BI3E', b'BI3P', b'BI3J', b'BI3D', b'BI3F', b'BI3S', b'BI3I'), (0x10,), 16, 0x40000, False),
    # Monster Rancher Advance: Хаффман зі спільними вузлами дерева (будь-якого розміру)
    ((b'AMFE', b'AMFP', b'AMFJ'), (0x24, 0x28), 64, 0x40000, False, 'dag'),
)


def _game(rom):
    code = bytes(rom[0xAC:0xB0])
    for g in _GAMES:
        if any(code.startswith(c) for c in g[0]):
            return g
    return None


def _huff_dag_ok(r, off):
    """Дерево Хаффмана, де вузли можуть ділити пару дітей: усі посилання в межах таблиці,
    використано всі пари (крім, можливо, однієї порожньої в кінці)."""
    bits = r[off] & 15
    tree = off + 4
    tsize = (r[tree] + 1) * 2
    tend = tree + tsize
    if tend > len(r) or tsize < 4:
        return False
    npairs = (tsize - 2) // 2
    seen = set()
    stack = [tree + 1]
    while stack:
        node = stack.pop()
        v = r[node]
        child = (node & ~1) + (v & 0x3F) * 2 + 2
        if child + 1 >= tend:
            return False
        if child in seen:
            continue
        seen.add(child)
        for k, leafbit in ((0, 0x80), (1, 0x40)):
            if v & leafbit:
                if bits == 4 and r[child + k] > 15:
                    return False
            else:
                stack.append(child + k)
    return npairs - 1 <= len(seen) <= npairs


def _dag_scan(r, offs, heads, mn, mx):
    out = []
    for o in offs:
        if o + 8 > len(r) or r[o] not in heads:
            continue
        sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
        if sz < mn or sz > mx or sz % 32 == 0 and bios_probe(r, o, 0x40000, strict=True):
            continue            # звичайні блоки ядро знаходить саме (розмір, кратний 32)
        if not _huff_dag_ok(r, o):
            continue
        x = huff_decompress(r, o, 0x40000, False)
        if not x or len(x[0]) != sz or x[1] > sz + 0x400:
            continue
        out.append([o, sz, x[1], _KINDS[r[o]], None])
    return out


def ex_scan(rom, g):
    _codes, heads, mn, mx, even = g[:5]
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    base = 0x08000000
    offs = sorted({w - base for w in a if base <= w < base + n and not w & 3})
    if g[5:] == ('dag',):
        return _dag_scan(r, offs, heads, mn, mx)
    out = []
    for o in offs:
        if o + 4 > n or r[o] not in heads:
            continue
        sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
        if sz % 32 == 0 or sz < mn or sz > mx or (even and sz % 2):
            continue
        b = bios_probe(r, o, 0x40000, strict=True)
        if not b or b[2] != _KINDS[r[o]]:
            continue
        if b[1] > b[0] and len(set(r[o:o + b[1]])) < 8:
            continue            # «потік» довший за дані і майже з самих нулів — це палітра чи таблиця, не LZ77
        if b[2] == 'rle' and b[1] > b[0]:
            continue
        out.append([o, b[0], b[1], b[2], None])
    return out


def detect(rom, platform):
    return platform == 'gba' and _game(rom) is not None


def scan_tables(rom, platform):
    g = _game(rom) if platform == 'gba' else None
    return ex_scan(rom, g) if g else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return None


def pack(data, kind, meta):
    raise ValueError('Цей плагін не має власних форматів.')
