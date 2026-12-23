"""Плагін Rozpack. GBA: LZ77 BIOS із невирівняними вказівниками.
Naruto: Ninja Council 2, Final Fight One; RLE BIOS за невирівняними адресами — Mortal Kombat: Tournament Edition.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: невирівняні LZ77/RLE (Naruto: Ninja Council 2, Final Fight One, Mortal Kombat: Tournament Edition)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ualz': 'GBA: LZ77 з невирівняними вказівниками', 'uarl': 'GBA: RLE BIOS за невирівняною адресою'}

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
#  3) Mortal Kombat: Tournament Edition — блоки RLE BIOS за адресами, не кратними 4 (тайли меню, екран
#     введення імені, шрифти, частина ефектів), на які вказують звичайні вирівняні вказівники. Стандартний
#     пошук бере лише вирівняні блоки; плагін додає їх як 'uarl': формат RLE BIOS, але пакувальник не
#     доповнює потік нулями до кратного 4 (блоки лежать упритул), а вказівники плагін переписує сам.
_RL_CODES = (b'AW4E', b'AW4P', b'AW4J')


def rl_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    slots = {}
    for i, w in enumerate(a):
        t = w - 0x08000000
        if 0 <= t < n - 4 and t & 3 and r[t] == 0x30:
            slots.setdefault(t, []).append(i * 4)
    for t in sorted(slots):
        sz = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
        if sz < 32 or sz % 32:
            continue
        x = _rl_dec(r, t)
        if x and len(x[0]) == sz:
            out.append([t, sz, x[1], 'uarl', {'slots': slots[t], 'n': sz}])
    return out


def _rl_dec(r, o):
    n = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
    p = o + 4
    out = bytearray()
    try:
        while len(out) < n:
            f = r[p]
            p += 1
            if f & 0x80:
                out += bytes((r[p],)) * ((f & 0x7F) + 3)
                p += 1
            else:
                k = f + 1
                if p + k > len(r):
                    return None
                out += r[p:p + k]
                p += k
    except IndexError:
        return None
    return (bytes(out[:n]), p - o) if len(out) == n else None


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
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _UA_CODES + _RL_CODES


def scan_tables(rom, platform):
    if platform != 'gba':
        return []
    code = bytes(rom[0xAC:0xB0])
    if code in _RL_CODES:
        return rl_scan(rom)
    return ua_scan(rom) if code in _UA_CODES else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'uarl':
        x = _rl_dec(rom, e[0])
        return (x[0], max(x[1], e[2])) if x else None
    b = bios_probe(bytes(rom[e[0]:e[0] + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, e[0])
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    if kind == 'uarl':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів.' % n)
        b = rle_compress(bytes(data))
        x = _rl_dec(b + b'\0' * 4, 0)
        return b[:x[1]]
    return compress(bytes(data), True)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'uarl':
        x = _rl_dec(rom, off) if rom[off] == 0x30 else None
        return (len(x[0]), x[1]) if x else None
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'ualz': UAFmt, 'uarl': UAFmt}
