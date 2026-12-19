"""Плагін Rozpack. Intelligent Systems: Fire Emblem (GBA): The Sacred Stones і Fire Emblem (Blazing Sword).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Fire Emblem (GBA): The Sacred Stones, Blazing Sword'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'feul': 'Fire Emblem: аркуш кадрів бойової анімації (лише заміна на місці)',
           'fenp': 'Fire Emblem: аркуш без прямого вказівника (лише заміна на місці)'}

# =====================================================================
#  Уся графіка — LZ77 BIOS. Стандартний пошук пропускає:
#  1) карти розділів і екранів (розмір не кратний 32: 1200, 1202, 650…) — додаються як 'lz77';
#  2) аркуші кадрів бойових анімацій (8 КБ), на які вказують скрипти анімацій (за непарними
#     адресами) — 'feul';
#  3) аркуші, на які прямого вказівника не видно — 'fenp' (беруться блоки розміром, кратним 2 КБ).
#  Аркуші (2, 3) — лише заміна на місці: скрипт бере адресу наступного аркуша частково з
#  попереднього (молодші 16 біт), тож перенесений аркуш зламав би сусідні.
# =====================================================================
_FE_CODES = (b'BE8E', b'BE8P', b'BE8J', b'AE7E', b'AE7P', b'AE7J')


def _refs(r):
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


def _cl(r, o, cl):
    e = (cl + 3) & ~3
    return e if o + e <= len(r) and not any(r[o + cl:o + e]) else cl


def fe_scan(rom):
    r = bytes(rom)
    n = len(r)
    refs = _refs(r)
    out = []
    taken = []
    for t in sorted(refs):
        sl = refs[t]
        if t & 3:
            continue
        sz = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
        if sz < 16:
            continue
        aligned = [s for s in sl if not s & 3]
        if aligned and sz % 32 == 0:
            continue                    # такі знаходить ядро
        b = bios_probe(r, t, 0x40000, strict=True)
        if not b or b[2] != 'lz77':
            continue
        if aligned:
            if sz % 2:
                continue
            out.append([t, b[0], b[1], 'lz77', None])
        else:
            if sz % 32:
                continue
            out.append([t, b[0], _cl(r, t, b[1]), 'feul', {'slots': sorted(sl)}])
        taken.append((t, t + b[1]))
    # аркуші без видимих вказівників: перебір, оминаючи вже знайдені блоки
    taken.sort()
    ti = 0
    o = 0
    known = {t for t in refs}
    while o < n - 8:
        while ti < len(taken) and taken[ti][1] <= o:
            ti += 1
        if ti < len(taken) and taken[ti][0] <= o < taken[ti][1]:
            o = (taken[ti][1] + 3) & ~3
            continue
        if r[o] == 0x10 and r[o + 1] == 0:
            sz = r[o + 2] << 8 | r[o + 3] << 16
            if sz and sz % 0x800 == 0 and sz <= 0x10000:
                b = bios_probe(r, o, 0x40000, strict=True)
                if b and b[2] == 'lz77':
                    if o not in known:
                        out.append([o, b[0], _cl(r, o, b[1]), 'fenp', {'n': b[0]}])
                    o = (o + b[1] + 3) & ~3
                    continue
        o += 4
    return out


class FENFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return ('скрипт анімації бере адресу наступного аркуша частково з попереднього, '
                'тож аркуші не можна переносити')

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _FE_CODES


def scan_tables(rom, platform):
    return fe_scan(rom) if detect(rom, platform) else []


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
    if kind == 'fenp' and n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return compress(data, True)


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'feul': FENFmt, 'fenp': FENFmt}
