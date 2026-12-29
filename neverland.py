# -*- coding: utf-8 -*-
"""Плагін Rozpack. Neverland: каталог ресурсів (CIMA: The Enemy, GBA) — тайлсети LZ77 BIOS без вказівників.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Neverland (CIMA: The Enemy)'
PLATFORMS = ('gba',)
ORDER = 66
FORMATS = {'nvlz': 'LZ77 BIOS з каталогу ресурсів (Neverland)'}

# =====================================================================
#  GBA: CIMA: The Enemy. Каталог: записи по 16 байтів [тип u32][кількість тайлів u32][зсув u32][розмір u32];
#  зсув — від початку області ресурсів B (адреса B — у коді гри), розмір — стиснений, кратний 4.
#  Тип 1 — тайлсет: LZ77 BIOS (розпаковується прямо у відеопам'ять), розмір даних = тайли × 32.
#  Прямих вказівників на ці блоки немає, тож звичайний пошук їх не бачить. Базу B знаходимо «голосуванням»:
#  для кожного запису типу 1 і кожного блоку LZ77 потрібного розміру B = блок − зсув.
# =====================================================================


def _lz_blocks(r, sizes):
    """Блоки LZ77 BIOS потрібних розмірів (позиція кратна 4) — {позиція: (розмір, стиснено)}."""
    res = {}
    n = len(r)
    for m in _re.finditer(b'\x10', r):
        o = m.start()
        if o & 3 or o + 8 > n:
            continue
        sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
        if sz not in sizes:
            continue
        b = bios_probe(r, o, 0x40000, strict=True)
        if b and b[2] == 'lz77' and b[0] == sz:
            res[o] = (b[0], b[1])
    return res


def nv_records(r):
    """Записи типу 1: [(позиція, тайли, зсув, розмір)]."""
    a = array('I')
    a.frombytes(r[:len(r) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    for i in range(0, len(a) - 4):
        if a[i] == 1 and 0 < a[i + 1] <= 0x2000 and a[i + 2] and 0 < a[i + 3] <= 0x40000 and not a[i + 3] & 3:
            out.append((4 * i, a[i + 1], a[i + 2], a[i + 3]))
    return out


def nv_scan(rom):
    r = bytes(rom)
    recs = nv_records(r)
    if len(recs) < 4:
        return []
    blocks = _lz_blocks(r, {cnt * 32 for p, cnt, off, sz in recs})
    if not blocks:
        return []
    bysize = {}
    for o, (sz, cl) in blocks.items():
        bysize.setdefault(sz, []).append(o)
    votes = {}
    for p, cnt, off, sz in recs:
        for o in bysize.get(cnt * 32, ()):
            if (blocks[o][1] + 3) & ~3 == sz:
                B = o - off
                votes[B] = votes.get(B, 0) + 1
    if not votes:
        return []
    B, v = max(votes.items(), key=lambda x: x[1])
    if v < 4:
        return []
    found = {}
    for p, cnt, off, sz in recs:
        o = B + off
        if o in blocks and blocks[o][0] == cnt * 32 and (blocks[o][1] + 3) & ~3 == sz:
            if o in found:
                found[o][4]['refs'].append(p)
            else:
                found[o] = [o, blocks[o][0], blocks[o][1], 'nvlz', {'B': B, 'refs': [p], 'room': sz}]
    if len(found) < 4:
        return []
    return [found[o] for o in sorted(found)]


class NvFmt(Fmt):
    """Адреса блоку — зсув у каталозі ресурсів: блок можна переносити (зсув і розмір переписуються)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def pack_for(self, rom, e, data):
        if len(data) % 32:
            raise ValueError('Розмір тайлсета має бути кратним 32 байтам.')
        return compress(bytes(data))

    def update_tables(self, app, entry, blob, data_len):
        for p in entry[4]['refs']:
            struct.pack_into('<I', app.rom, p + 4, data_len // 32)
            struct.pack_into('<I', app.rom, p + 12, (len(blob) + 3) & ~3)

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('<I', app.rom, p + 8, target - entry[4]['B'])
                k += 1
        return k

    def reprobe(self, app, e):
        b = bios_probe(app.rom, e[0], 0x40000, strict=True)
        if not b or b[2] != 'lz77':
            return None
        m = dict(e[4])
        if b[1] > m.get('room', 0):
            m.pop('room', None)
        return [e[0], b[0], b[1], 'nvlz', m]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        b = bios_probe(app.rom, target, 0x40000, strict=True)
        if not b or b[2] != 'lz77':
            return []
        m = dict(entry[4])
        m.pop('room', None)
        return [[target, b[0], b[1], 'nvlz', m]]


def detect(rom, platform):
    return platform == 'gba'


def scan_tables(rom, platform):
    return nv_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    b = bios_probe(rom, e[0], 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    return decompress(rom, e[0]), b[1]


def pack(data, kind, meta):
    return compress(bytes(data))


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(rom, off, max(max_size, 0x40000), strict)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'nvlz': NvFmt}
