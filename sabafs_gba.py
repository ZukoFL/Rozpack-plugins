"""Плагін Rozpack. GBA: файлова система SABAfs!! (Mazes of Fate) — файли, стиснені LZ77.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: файлова система SABAfs!! (Mazes of Fate)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'sabalz': 'SABAfs: файл, стиснений LZ77 BIOS'}

# =====================================================================
#  Усі ресурси гри лежать в одній «файловій системі»: заголовок 'SABAfs!!', u16 версія, u16 кількість
#  файлів, u32 зсув каталогу (від початку заголовка). Каталог — записи по 12 байтів:
#  [u32 зсув імені][u32 розмір][u32 зсув даних], усі зсуви від початку заголовка, дані вирівняно на 4.
#  Стиснені LZ77 BIOS файли: *.blz (кадри анімацій чарів) і *.sfz (кадри облич у діалогах); розмір
#  у каталозі — довжина стисненого потоку, вирівняна на 4. Розмір розпакованих даних часто не кратний
#  32 і прямих вказівників немає, тому ядро їх не бачить.
#  Інші файли — нестиснена графіка (*.blb, *.sprite, *.pal), рівні (*.dat) і скрипти Lua (*.luc,
#  частина — у Хаффмані BIOS); їх плагін не показує.
#  Файл можна переносити: плагін переписує зсув і розмір у каталозі. Ім'я файлу видно в описі блоку.
# =====================================================================

_MAGIC = b'SABAfs!!'


def _fs(r):
    """→ (база, адреса каталогу, кількість) або None."""
    p = r.find(_MAGIC)
    while p >= 0:
        if not p & 3 and p + 20 <= len(r):
            ver, cnt, dofs = struct.unpack_from('<HHI', r, p + 8)
            if 0 < cnt and p + dofs + 12 * cnt <= len(r):
                return p, p + dofs, cnt
        p = r.find(_MAGIC, p + 1)
    return None


def _lz(r, o, lim):
    """LZ77 BIOS у межах lim байтів → (дані, довжина потоку) або None."""
    n = min(len(r), o + lim)
    if o + 4 > n or r[o] != 0x10:
        return None
    size = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
    if not size:
        return None
    p = o + 4
    out = bytearray()
    while len(out) < size:
        if p >= n:
            return None
        f = r[p]
        p += 1
        for b in range(8):
            if len(out) >= size:
                break
            if f & (0x80 >> b):
                if p + 2 > n:
                    return None
                x = r[p] << 8 | r[p + 1]
                p += 2
                d = (x & 0xFFF) + 1
                if d > len(out):
                    return None
                for _ in range((x >> 12) + 3):
                    out.append(out[-d])
            else:
                if p >= n:
                    return None
                out.append(r[p])
                p += 1
    return bytes(out[:size]), p - o


def _name(r, B, no):
    s = B + no
    e = r.find(b'\0', s, s + 256)
    if e < 0:
        return '?'
    return r[s:e].decode('latin-1')


def saba_scan(rom):
    r = bytes(rom)
    fs = _fs(r)
    if not fs:
        return []
    B, D, cnt = fs
    out = []
    seen = set()
    for i in range(cnt):
        slot = D + 12 * i
        no, sz, do = struct.unpack_from('<3I', r, slot)
        o = B + do
        if sz < 8 or o + sz > len(r) or r[o] != 0x10 or o in seen:
            continue
        x = _lz(r, o, sz)
        if not x:
            continue
        seen.add(o)
        out.append([o, len(x[0]), (sz + 3) & ~3, 'sabalz',
                    {'slot': slot, 'base': B, 'name': _name(r, B, no)}])
    return out


class SabaFmt(Fmt):

    def pointers(self, app, e):
        m = e[4] or {}
        return [m['slot']] if 'slot' in m else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def meta_lines(self, app, e):
        lines = app.default_meta_lines(e)
        nm = (e[4] or {}).get('name')
        return lines + (['Файл: ' + nm] if nm else [])

    def target_problem(self, dlg, tgt):
        B = (dlg.entry[4] or {}).get('base', 0)
        if tgt < B:
            return 'Файл задано зсувом від початку файлової системи: оберіть адресу після 0x%X.' % B
        if tgt % 4:
            return 'Адреса має бути кратна 4.'
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p) if p else None

    def repoint(self, app, entry, target, ptrs):
        return 1                        # усе переписує update_table_entry

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'slot' not in m:
            return None
        x = _lz(bytes(app.rom[target:target + 0x50000]), 0, 0x50000)
        if not x:
            return None
        struct.pack_into('<II', app.rom, m['slot'] + 4, (x[1] + 3) & ~3, target - m['base'])
        return '' if target == entry[0] else ', оновлено запис у каталозі'


def detect(rom, platform):
    return platform == 'gba' and _fs(bytes(rom)) is not None


def scan_tables(rom, platform):
    return saba_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = _lz(bytes(rom[e[0]:e[0] + 0x50000]), 0, e[2] or 0x50000)
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    return compress(bytes(data), False)        # гра розпаковує у WRAM (SWI $11)


def probe_block(rom, off, kind, max_size, strict):
    x = _lz(bytes(rom[off:off + 0x50000]), 0, 0x50000)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'sabalz': SabaFmt}
