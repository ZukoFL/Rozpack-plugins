"""Плагін Rozpack. GBA: Tales of Phantasia — блоки BIOS у контейнерах [F0][n][0][0].

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: Tales of Phantasia (стиснені блоки в контейнерах)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'tpc': 'Tales of Phantasia: блок BIOS (Huffman/LZ77/RLE) із заголовком контейнера'}

# =====================================================================
#  Більшість графіки Rozpack знаходить сам (LZ77 і RLE з вказівниками). Але частину гра зберігає
#  в «контейнерах»: 4-байтовий заголовок [F0][n][00][00], одразу за ним — звичайний блок BIOS
#  (Huffman 4/8, LZ77, RLE). n — кількість шарів: розпакований блок сам є блоком BIOS, і так n
#  разів (найчастіше Huffman 4 → LZ77; буває RLE → Huffman → LZ77). Вказівник у ROM стоїть на
#  заголовок, тож стандартний пошук блок не бачить (тайли й карти локацій, фони, портрети, ~990).
#  Плагін показує готові дані (після всіх шарів) як 'tpc' з адресою заголовка, а пакує в ті самі
#  шари в тому самому порядку; блок можна переносити — вказівники на заголовок переписуються.
#  Додатково — блоки з прямим вказівником, які стандартний фільтр відкидає: LZ77 із розміром,
#  не кратним 32, і Huffman, що не проходить суворої перевірки (дерево з незвичним розміром);
#  вони додаються як звичайні ядрові 'lz77'/'huff8'/'huff4'.
# =====================================================================

_CODES = (b'AN8E', b'AN8P', b'AN8J')
_KIND = {0x10: 'lz77', 0x24: 'huff4', 0x28: 'huff8', 0x30: 'rle'}


def _probe(r, q):
    t = r[q] if q < len(r) else None
    k = _KIND.get(t)
    if not k:
        return None
    size = r[q + 1] | r[q + 2] << 8 | r[q + 3] << 16
    if not 16 <= size <= 0x40000:
        return None
    b = bios_probe(r, q, 0x40000, True)
    if not b and k.startswith('huff'):
        x = huff_decompress(r, q, 0x40000, False)
        if x and x[1] is not None and len(x[0]) >= size and x[1] <= size + 0x400:
            b = (size, x[1], k)
    if not b or b[2] != k:
        return None
    return b


def _dec(b, o):
    """Один шар: блок BIOS у b з позиції o → розпаковані дані (рівно за заголовком) або None."""
    t = b[o]
    if t == 0x10:
        d = decompress(b, o)
    elif t == 0x30:
        d = rle_decompress(b, o)
    else:
        d = huff_decompress(b, o, 0x40000, False)
    if isinstance(d, tuple):
        d = d[0]
    sz = b[o + 1] | b[o + 2] << 8 | b[o + 3] << 16
    if not d or len(d) < sz:
        return None
    return bytes(d[:sz])


def _has_d1(z):
    n = z[1] | z[2] << 8 | z[3] << 16
    p, o = 4, 0
    while o < n and p + 1 < len(z):
        f = z[p]
        p += 1
        for k in range(8):
            if o >= n:
                break
            if f & (0x80 >> k):
                x = z[p] << 8 | z[p + 1]
                p += 2
                if not x & 0xFFF:
                    return True
                o += (x >> 12) + 3
            else:
                p += 1
                o += 1
    return False


def _layers(r, h):
    """Контейнер: n шарів стиснення один в одному → (готові дані, [типи шарів], vs) або None."""
    nl = r[h + 1]
    if not 1 <= nl <= 4:
        return None
    chain = [r[h + 4]]
    vs = True
    cur = r
    o = h + 4
    d = None
    for i in range(nl):
        if cur[o] == 0x10 and _has_d1(cur[o:o + 0x48000]):
            vs = False
        d = _dec(cur, o)
        if d is None:
            return None
        if i + 1 < nl:
            if d[0] not in _KIND:
                return None
            chain.append(d[0])
            cur = d + b'\0' * 16
            o = 0
    return d, chain, vs


def tp_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    tg = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3})
    out = []
    for h in tg:
        if h + 8 > n:
            continue
        if r[h] == 0xF0 and r[h + 2] == 0 and r[h + 3] == 0:
            b = _probe(r, h + 4)
            x = _layers(r, h) if b else None
            if x:
                cl = 4 + ((b[1] + 3) & ~3)
                if h + cl > n:
                    cl = 4 + b[1]
                out.append([h, len(x[0]), cl, 'tpc', {'chain': x[1], 'hdr': bytes(r[h:h + 4]),
                                                      'vs': x[2]}])
            continue
        # блоки з прямим вказівником, які відкидає стандартний фільтр
        t = r[h]
        size = r[h + 1] | r[h + 2] << 8 | r[h + 3] << 16
        if t == 0x10 and size % 32 and 16 <= size <= 0x40000 and not size % 2:
            b = bios_probe(r, h, 0x40000, True)
            if b and b[2] == 'lz77':
                out.append([h, b[0], b[1], 'lz77', None])
        elif t in (0x24, 0x28) and 16 <= size <= 0x40000:
            if not bios_probe(r, h, 0x40000, True):
                b = _probe(r, h)
                if b:
                    out.append([h, b[0], b[1], b[2], None])
    return out


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return tp_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = bytes(rom[e[0]:e[0] + 0x48000])
    b = _probe(r, 4) if r[:1] == b'\xf0' else None
    x = _layers(r, 0) if b else None
    if not x:
        return None
    return x[0], max(4 + b[1], e[2])


def _comp(data, t, vs):
    k = _KIND.get(t, 'huff4')
    if k == 'lz77':
        return bytes(compress(data, vs))
    if k == 'rle':
        return bytes(rle_compress(data))
    return bytes(huff_compress(data, 4 if k == 'huff4' else 8))


def pack(data, kind, meta):
    m = meta or {}
    z = bytes(data)
    chain = m.get('chain', [0x24])
    for i, t in enumerate(reversed(chain)):
        if i:
            z += b'\0' * (-len(z) % 4)        # внутрішній потік — ціле число слів
        z = _comp(z, t, m.get('vs', True))
    z += b'\0' * (-len(z) % 4)
    return bytes(m.get('hdr', b'\xf0\x01\x00\x00')) + z


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {}
