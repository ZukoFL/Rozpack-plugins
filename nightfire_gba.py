"""Плагін Rozpack. GBA: 007: NightFire — LZ77 у загальній таблиці зсувів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: 007: NightFire (LZ77 у таблиці зсувів)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'nflz': 'NightFire: LZ77 за записом у таблиці зсувів гри'}

# =====================================================================
#  Усі ресурси гри перелічено в одній таблиці: u32-зсуви від її ж початку (0 — порожній запис);
#  перший запис указує одразу за таблицю, тож він дорівнює її довжині. Стиснені ресурси — звичайний
#  LZ77 BIOS (повноекранні картинки 240×160 у бітмап-режимі 4, заставки, меню, інтерфейс, ~320),
#  але прямих вказівників на них немає, тож стандартний пошук їх не бачить. Інші записи таблиці —
#  нестиснені дані (зокрема спрайти ворогів у вигляді смуг пікселів), їх плагін не чіпає.
#  Блок можна переносити: плагін переписує зсув у таблиці.
# =====================================================================

_CODES = (b'A7OE', b'A7OP', b'A7OJ', b'A7OD', b'A7OF')


def _table(r):
    """→ (адреса таблиці, кількість записів) або None. Перший запис указує одразу за таблицю."""
    n = len(r)
    best = None
    for b in range(0, min(n, 0x200000) - 8, 4):
        L = struct.unpack_from('<I', r, b)[0]
        if not 0x400 <= L <= 0x10000 or L % 4 or b + L > n:
            continue
        cnt = L // 4
        W = struct.unpack_from('<%dI' % cnt, r, b)
        if min(w for w in W if w) != L or max(W) >= n - b:
            continue
        hits = 0
        for w in W:
            if w and r[b + w] == 0x10:
                p = bios_probe(r, b + w, 0x40000, strict=True)
                if p and p[2] == 'lz77':
                    hits += 1
        if hits >= 16 and (best is None or hits > best[2]):
            best = (b, cnt, hits)
    return best[:2] if best else None


def nf_scan(rom):
    r = bytes(rom)
    n = len(r)
    t = _table(r)
    if not t:
        return []
    B, cnt = t
    W = struct.unpack_from('<%dI' % cnt, r, B)
    found = {}
    for i, w in enumerate(W):
        if not w:
            continue
        o = B + w
        if o + 4 > n or r[o] != 0x10:
            continue
        if o in found:
            found[o][1].append(B + 4 * i)
            continue
        p = bios_probe(r, o, 0x40000, strict=True)
        if not p or p[2] != 'lz77':
            continue
        found[o] = [p, [B + 4 * i]]
    out = []
    for o in sorted(found):
        p, slots = found[o]
        cl = (p[1] + 3) & ~3
        if o + cl > n or any(x not in (0, 0xFF) for x in r[o + p[1]:o + cl]):
            cl = p[1]
        out.append([o, p[0], cl, 'nflz', {'base': B, 'slots': slots}])
    return out


class NFFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        B = (dlg.entry[4] or {}).get('base', 0)
        if tgt <= B:
            return 'Блок можна перенести лише за таблицю ресурсів (після %06X).' % B
        return None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        B = m.get('base', 0)
        k = 0
        for p in ptrs:
            if p in m.get('slots', []):
                struct.pack_into('<I', app.rom, p, target - B)
                k += 1
        return k


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return nf_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = bytes(rom[e[0]:e[0] + 0x48000])
    p = bios_probe(r, 0, 0x40000, strict=False)
    if not p or p[2] != 'lz77':
        return None
    d = decompress(r, 0)
    d = d[0] if isinstance(d, tuple) else d
    return bytes(d[:p[0]]), max(p[1], e[2])


def pack(data, kind, meta):
    return compress(bytes(data), True)       # частина картинок іде прямо у VRAM


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'nflz': NFFmt}
