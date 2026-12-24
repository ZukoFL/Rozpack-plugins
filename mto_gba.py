# -*- coding: utf-8 -*-
"""Плагін Rozpack. MTO (GBA): архів ресурсів і записи з LZ77 BIOS (GT Advance 2: Rally Racing).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'MTO (GBA): GT Advance 2: Rally Racing'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'mtoar': 'MTO: файл архіву ресурсів (LZ77 BIOS)',
           'mtolz': 'MTO: запис [розмір][0] + LZ77 BIOS (лише заміна на місці)'}

# =====================================================================
#  1) Архів: [u32 $3039][u32 к-сть файлів][u32 к-сть файлів кожного з 11 типів] і таблиця 32-бітних
#     зсувів від початку архіву (молодші 2 біти гра відкидає). Файл: [u32 тип][u32 номер] + дані;
#     у типів 1, 2, 5, 7, 8, 10 дані — потік LZ77 BIOS (тайли й карти трас, фони, небо, меню).
#     Прямих вказівників немає. Файл можна переносити: плагін переписує його зсув у таблиці.
#  2) Записи інших наборів ресурсів (спрайти машин, значки, частини екранів): [u32 довжина потоку,
#     вирівняна до 4][u32 0] + потік LZ77. Гра знаходить їх через вкладені таблиці зсувів, тож тут —
#     лише заміна на місці (довжину в записі плагін оновлює).
# =====================================================================
_CODES = (b'AGWE', b'AGWP', b'AGWJ')
_NT = 11


def _arch(r):
    """(база, к-сть, [(позиція поля зсуву, тип, номер)]) або None."""
    for m in _re.finditer(b'\x39\x30\x00\x00', r):
        b = m.start()
        if b & 3 or b + 8 + 4 * _NT > len(r):
            continue
        n = struct.unpack_from('<I', r, b + 4)[0]
        cnt = struct.unpack_from('<%dI' % _NT, r, b + 8)
        if not 0 < n < 0x4000 or sum(cnt) != n or b + 52 + 4 * n > len(r):
            continue
        out = []
        k = 0
        for t, c in enumerate(cnt):
            for i in range(c):
                out.append((b + 52 + 4 * k, t, i))
                k += 1
        return b, n, out
    return None


def _lz(r, a):
    """(данні, довжина потоку) для суворо перевіреного LZ77 BIOS з адреси a або None."""
    if a + 4 > len(r) or r[a] != 0x10:
        return None
    b = bios_probe(r, a, 0x40000, strict=True)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(r, a)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), b[1]


def _pad4(b):
    return b + b'\0' * (-len(b) & 3)


def mto_scan(rom):
    r = bytes(rom)
    out = []
    seen = set()
    ar = _arch(r)
    if ar:
        B, n, ents = ar
        for q, t, i in ents:
            a = B + (struct.unpack_from('<I', r, q)[0] & ~3)
            if a + 12 > len(r) or struct.unpack_from('<II', r, a) != (t, i):
                continue
            x = _lz(r, a + 8)
            if not x:
                continue
            cl = (8 + x[1] + 3) & ~3
            if a + cl > len(r):
                cl = 8 + x[1]
            out.append([a, len(x[0]), cl, 'mtoar', {'q': q, 'base': B, 'hdr': r[a:a + 8].hex()}])
            seen.add(a + 8)
    for o in range(8, len(r) - 8, 4):
        if r[o] != 0x10 or o in seen:
            continue
        cl, z = struct.unpack_from('<II', r, o - 8)
        if z or not 8 < cl < 0x40000 or cl & 3:
            continue
        x = _lz(r, o)
        if x and (x[1] + 3) & ~3 == cl:
            out.append([o - 8, len(x[0]), 8 + cl, 'mtolz', {'room': cl}])
    out.sort()
    return out


def mto_pack(data, kind, meta):
    data = bytes(data)
    if len(data) >= 1 << 24:
        raise ValueError('Забагато даних для заголовка LZ77 (максимум 16 МБ).')
    s = _pad4(compress(data, True))
    if kind == 'mtoar':
        return bytes.fromhex((meta or {}).get('hdr', '0000000000000000')) + s
    return struct.pack('<II', len(s), 0) + s


def mto_unpack(rom, e):
    x = _lz(bytes(rom), e[0] + 8)
    return (x[0], max(8 + x[1], e[2])) if x else None


class MTOArFmt(Fmt):
    """Файл архіву: перенесення — зі зміною зсуву в таблиці архіву."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [(e[4] or {})['q']]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return mto_pack(data, e[3], e[4])

    def target_problem(self, dlg, tgt):
        if tgt & 3:
            return ('Файл архіву має починатися з адреси, кратної 4 (гра відкидає молодші біти зсуву).', True)
        if tgt < (dlg.entry[4] or {}).get('base', 0):
            return ('Файл можна перенести лише за адресу після початку архіву (%06X): зсув у таблиці '
                    'не може бути від\'ємним.' % dlg.entry[4]['base'], True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Невдала адреса', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        if m['q'] in ptrs:
            struct.pack_into('<I', app.rom, m['q'], target - m['base'])
            return 1
        return 0

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = _lz(bytes(app.rom), target + 8)
        return [[target, len(x[0]), end - target, 'mtoar', entry[4]]] if x else []


class MTOLzFmt(Fmt):
    """Запис із довжиною: лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def pack_for(self, rom, e, data):
        return mto_pack(data, e[3], e[4])

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Цей блок гра знаходить через вкладені таблиці зсувів — його можна замінити лише на '
                    'тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Цей блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за місце оригінального блоку, а '
                    'перенести його не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return mto_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return mto_unpack(rom, e)


def pack(data, kind, meta):
    return mto_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = _lz(bytes(rom), off + 8)
    return (len(x[0]), 8 + x[1]) if x else None


BEHAVIORS = {'mtoar': MTOArFmt, 'mtolz': MTOLzFmt}
