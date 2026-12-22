"""Плагін Rozpack. Who Wants to Be a Millionaire Junior (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Who Wants to Be a Millionaire Junior (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'wmjr': 'Millionaire Jr: LZ77 у банках зображень'}

# =====================================================================
#  Зображення лежать у «банках»: [кількість 16][2 байти][4 байти][зсуви записів 32 × кількість,
#  від початку банку][таблиця описів по 4 байти]…; запис = [номер опису 32] + LZ77 BIOS.
#  На банки є звичайні вказівники, на записи — лише зсуви в банку, тож стандартний пошук їх не бачить.
#  Плагін показує дані LZ77 (без 4-байтового номера опису; при вставці номер додається назад)
#  і при перенесенні переписує зсув у банку (адреса має бути після початку банку).
# =====================================================================
_WW_TITLES = (b'WHO WANTS TO',)


def _banks(r):
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    for B in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if B + 8 > n:
            continue
        cnt = r[B] | r[B + 1] << 8
        if not 1 <= cnt <= 4000 or B + 8 + 4 * cnt > n:
            continue
        offs = struct.unpack_from('<%dI' % cnt, r, B + 8)
        ok = sum(1 for o in offs if 8 + 4 * cnt <= o < n - B - 5 and r[B + o + 4] == 0x10)
        if ok >= max(1, cnt * 0.8):
            out.append((B, cnt, offs))
    return out


def ww_scan(rom):
    r = bytes(rom)
    n = len(r)
    found = {}
    for B, cnt, offs in _banks(r):
        for i, o in enumerate(offs):
            E = B + o
            if E + 9 > n or r[E + 4] != 0x10:
                continue
            b = bios_probe(r, E + 4, 0x40000, strict=False)
            if not b or b[2] != 'lz77':
                continue
            f = found.setdefault(E, [b, [], []])
            f[1].append(B + 8 + 4 * i)
            f[2].append(B)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    absr = {}
    for i, w in enumerate(a):
        if 0x08000004 <= w < 0x08000000 + n and (w - 0x08000004) in found:
            absr.setdefault(w - 0x08000004, []).append(i * 4)
    out = []
    for E in sorted(found):
        b, sl, bs = found[E]
        # на кілька записів є ще й прямий вказівник на сам потік LZ77 — його теж переписуємо
        for p in absr.get(E, []):
            sl.append(p)
            bs.append(-1)
        cl = 4 + b[1]
        e = (cl + 3) & ~3
        if E + e <= n and not any(r[E + cl:E + e]):
            cl = e
        out.append([E, b[0], cl, 'wmjr', {'slots': sl, 'bases': bs, 'pre': r[E:E + 4].hex(), 'n': b[0]}])
    return out


class WWFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt == dlg.entry[0]:
            return None
        if tgt < max(m.get('bases', [0])):
            return ('Запис задано зсувом від початку банку: оберіть адресу після 0x%X.' % max(m.get('bases', [0])), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        bk = dict(zip(m.get('slots', []), m.get('bases', [])))
        k = 0
        for p in ptrs:
            if bk.get(p) == -1:
                struct.pack_into('<I', app.rom, p, 0x08000000 + target + 4)
                k += 1
            elif p in bk and target >= bk[p]:
                struct.pack_into('<I', app.rom, p, target - bk[p])
                k += 1
        return k


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xAC]) in _WW_TITLES


def scan_tables(rom, platform):
    return ww_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    b = bios_probe(bytes(rom[e[0] + 4:e[0] + 4 + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, e[0] + 4)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(4 + b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    pre = bytes.fromhex((meta or {}).get('pre', '00000000'))
    return pre + compress(bytes(data), True)


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(bytes(rom[off + 4:off + 4 + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], 4 + b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'wmjr': WWFmt}
