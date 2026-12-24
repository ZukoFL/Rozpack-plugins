# -*- coding: utf-8 -*-
"""Плагін Rozpack. Halfbrick (GBA): архів «HBPakFileV10» з файлами, стисненими LZ77 BIOS
(Avatar: The Last Airbender).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Halfbrick GBA: архів HBPakFile (Avatar: The Last Airbender)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'hbset': 'Halfbrick: набір тайлів .set (LZ77 BIOS)',
           'hbla': 'Halfbrick: карта шару .la (LZ77 BIOS)'}

# =====================================================================
#  Уся графіка гри лежить в одному архіві: ['HBPakFileV10\r\n\x1a\n'][u32 розмір][u16 $80][u16 кількість],
#  з +$80 — записи по 132 байти: [ім'я, 120 байтів][u32 хеш імені][u32 розмір файлу][u32 зсув від
#  початку архіву]. Прямих вказівників на файли в ROM немає, тож ядро Rozpack їх не бачить.
#   .set (тайли): [u16 к-сть тайлів][u16 прапорці][u32 0] + тайли — сирі або потік LZ77 BIOS ($10).
#   .la (карта шару): 28 байтів заголовка ([u16 0][u16 ширина px][u16 висота px][u16 ширина][u16 висота]
#     [u16][u32 к-сть клітинок][u32 зсув карти = $1C][u32 0][u32 зсув «хвоста» від початку файлу або 0]),
#     далі потік LZ77 з картою і, можливо, «хвіст» (імена та інше), який зберігаємо як є.
#  Блок у Rozpack — увесь файл: при вставці плагін збирає файл заново (заголовок, потік, хвіст),
#  оновлює к-сть тайлів у заголовку .set, а в записі архіву — розмір і (при перенесенні) зсув.
# =====================================================================
_SIG = b'HBPakFileV10\r\n\x1a\n'
_ENT = 132


def _pak(rom):
    r = bytes(rom)
    p = r.find(_SIG)
    if p < 0 or p & 3:
        return None
    tot, hs, cnt = struct.unpack_from('<IHH', r, p + 16)
    if hs != 0x80 or not 0 < cnt < 0x4000 or p + tot > len(r):
        return None
    return p, cnt


def _stream(r, a, need):
    """Потік LZ77 з адреси a, що розпаковується рівно в need байтів: (дані, довжина потоку) або None."""
    if a + 4 > len(r) or r[a] != 0x10 or (r[a + 1] | r[a + 2] << 8 | r[a + 3] << 16) != need:
        return None
    b = bios_probe(r, a, 0x40000, strict=True)
    if not b or b[2] != 'lz77' or b[0] != need:
        return None
    return decompress(r, a), b[1]


def _parse(r, a, sz, name):
    """(тип, дані, meta) для файлу архіву або None."""
    if name.endswith('.set') and sz > 12:
        nt, fl, z = struct.unpack_from('<HHI', r, a)
        x = _stream(r, a + 8, nt * 32) if nt else None
        if x and 8 + x[1] <= sz:
            return 'hbset', x[0], {'fl': fl, 'z': z}
    elif name.endswith('.la') and sz > 32:
        f = struct.unpack_from('<HHHHHHIIII', r, a)
        mo, tl = f[7], f[9]
        if mo == 0x1C and f[6] == f[3] * f[4]:
            x = _stream(r, a + mo, f[6] * 2)
            if x and mo + x[1] <= sz and (not tl or mo + x[1] <= tl <= sz):
                tail = r[a + tl:a + sz] if tl else b''
                return 'hbla', x[0], {'hdr': r[a:a + mo].hex(), 'tail': tail.hex()}
    return None


def hb_scan(rom):
    pk = _pak(rom)
    if not pk:
        return []
    p, cnt = pk
    r = bytes(rom)
    out = []
    for i in range(cnt):
        o = p + 0x80 + i * _ENT
        name = r[o:o + 120].split(b'\0')[0].decode('latin-1').lower()
        _h, sz, of = struct.unpack_from('<III', r, o + 120)
        a = p + of
        if a & 3 or a + sz > len(r):
            continue
        x = _parse(r, a, sz, name)
        if x:
            m = dict(x[2], dir=o + 120, base=p, name=name)
            out.append([a, len(x[1]), sz, x[0], m])
    out.sort()
    return out


def _pad4(b):
    return b + b'\0' * (-len(b) & 3)


def hb_pack(data, kind, meta):
    data = bytes(data)
    meta = meta or {}
    if kind == 'hbset':
        if len(data) % 32:
            raise ValueError('Розмір тайлів має бути кратним 32 байтам (зараз %d).' % len(data))
        if len(data) // 32 >= 0x10000:
            raise ValueError('Забагато тайлів для заголовка .set (максимум 65535).')
        hdr = struct.pack('<HHI', len(data) // 32, meta.get('fl', 5), meta.get('z', 0))
        return _pad4(hdr + compress(data, True))
    hdr = bytearray(bytes.fromhex(meta['hdr']))
    f = struct.unpack_from('<HHHHHHIIII', hdr, 0)
    if len(data) != f[6] * 2:
        raise ValueError('Карта шару має бути рівно %d байтів (%d×%d клітинок по 2 байти).'
                         % (f[6] * 2, f[3], f[4]))
    s = _pad4(compress(data, True))
    tail = bytes.fromhex(meta.get('tail', ''))
    if tail:
        struct.pack_into('<I', hdr, 0x18, len(hdr) + len(s))
    return _pad4(bytes(hdr) + s + tail)


def hb_unpack(rom, e):
    m = e[4] or {}
    x = _parse(bytes(rom), e[0], e[2], m.get('name', '.set' if e[3] == 'hbset' else '.la'))
    return (x[1], e[2]) if x else None


class HBFmt(Fmt):
    """Файл архіву: перенесення — зі зміною зсуву в записі архіву; розмір оновлюється завжди."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [(e[4] or {})['dir'] + 8]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return hb_pack(data, e[3], e[4])

    def target_problem(self, dlg, tgt):
        if tgt & 3:
            return ('Файл архіву має починатися з адреси, кратної 4 (LZ77 BIOS читає заголовок словом).', True)
        if tgt < (dlg.entry[4] or {}).get('base', 0):
            return ('Файл можна перенести лише за адресу після початку архіву (%06X): зсув у записі '
                    'архіву не може бути від\'ємним.' % dlg.entry[4]['base'], True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        if p:
            return ('Невдала адреса', p[0])
        return None

    def update_tables(self, app, entry, blob, data_len):
        m = entry[4] or {}
        struct.pack_into('<I', app.rom, m['dir'] + 4, len(blob))

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        q = m['dir'] + 8
        if q in ptrs:
            struct.pack_into('<I', app.rom, q, target - m['base'])
            return 1
        return 0

    def reprobe(self, app, e):
        m = e[4] or {}
        sz = struct.unpack_from('<I', app.rom, m['dir'] + 4)[0]
        x = _parse(bytes(app.rom), e[0], sz, m.get('name', ''))
        return [e[0], len(x[1]), sz, e[3], dict(m, **x[2])] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = entry[4] or {}
        x = _parse(bytes(app.rom), target, end - target, m.get('name', ''))
        return [[target, len(x[1]), end - target, entry[3], dict(m, **x[2])]] if x else []


def detect(rom, platform):
    return platform == 'gba' and _pak(rom) is not None


def scan_tables(rom, platform):
    return hb_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return hb_unpack(rom, e)


def pack(data, kind, meta):
    return hb_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    r = bytes(rom)
    for name in ('.set', '.la'):
        x = _parse(r, off, min(len(r) - off, 0x40000), name)
        if x and x[0] == kind:
            return (len(x[1]), min(len(r) - off, 0x40000))
    return None


BEHAVIORS = {'hbset': HBFmt, 'hbla': HBFmt}
