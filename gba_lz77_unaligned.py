"""Плагін Rozpack. GBA: LZ77 BIOS із невирівняними вказівниками.
Naruto: Ninja Council 2, Final Fight One.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: LZ77 із невирівняними вказівниками (Naruto: Ninja Council 2, Final Fight One)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ualz': 'GBA: LZ77 з невирівняними вказівниками'}

# =====================================================================
#  Уся графіка — LZ77 BIOS із прямими 32-бітними вказівниками. Стандартний пошук пропускає два види:
#  1) блоки з вирівняним вказівником, але з розміром, не кратним 32 (Naruto: карти й тайли рівнів,
#     65288, 66032, 74576 байтів…);
#  2) блоки, на які вказують лише невирівняні вказівники в упакованих структурах (адреса вказівника
#     не кратна 4) — стандартний пошук вказівників такі не бачить (Naruto: палітри; Final Fight One:
#     тайли й карти рівнів, портрети).
#  Перші плагін додає як звичайні 'lz77'. Другі — як 'ualz': формат той самий (LZ77 BIOS), але
#  плагін сам знаходить і переписує невирівняні вказівники, тож блок можна переносити.
# =====================================================================
_UA_CODES = (b'BN2E', b'BN2P', b'BN2J',     # Naruto: Ninja Council 2
             b'AFFE', b'AFFP', b'AFFJ')     # Final Fight One


def _refs(r):
    """{ціль: [адреси вказівників]} для всіх 32-бітних слів 0x08xxxxxx, вирівняних чи ні."""
    n = len(r)
    refs = {}
    p = r.find(b'\x08', 3)
    while p >= 0:
        o = p - 3
        w = r[o] | r[o + 1] << 8 | r[o + 2] << 16
        if w < n and r[w] == 0x10:
            refs.setdefault(w, []).append(o)
        p = r.find(b'\x08', p + 1)
    return refs


def ua_scan(rom):
    r = bytes(rom)
    out = []
    for t, sl in sorted(_refs(r).items()):
        aligned = [s for s in sl if not s & 3]
        sz = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
        if sz < 16 or t & 3:
            continue
        if aligned:
            if sz % 32 == 0:
                continue                # такі знаходить ядро
            b = bios_probe(r, t, 0x40000, strict=True)
            if b and b[2] == 'lz77':
                out.append([t, b[0], b[1], 'lz77', None])
        else:
            b = bios_probe(r, t, 0x40000, strict=True)
            if b and b[2] == 'lz77':
                cl = (b[1] + 3) & ~3
                if t + cl > len(r) or any(r[t + b[1]:t + cl]):
                    cl = b[1]
                out.append([t, b[0], cl, 'ualz', {'slots': sorted(sl)}])
    return out


class UAFmt(Fmt):
    def pointers(self, app, e):
        r = bytes(app.rom)
        v = struct.pack('<I', 0x08000000 + e[0])
        return [s for s in (e[4] or {}).get('slots', []) if r[s:s + 4] == v]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def repoint(self, app, entry, target, ptrs):
        for p in ptrs:
            app.rom[p:p + 4] = struct.pack('<I', 0x08000000 + target)
        return len(ptrs)


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _UA_CODES


def scan_tables(rom, platform):
    return ua_scan(rom) if detect(rom, platform) else []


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
    return compress(bytes(data), True)


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'ualz': UAFmt}
