"""Плагін Rozpack. Flight-Plan / Banpresto: Summon Night: Swordcraft Story 1 і 2 (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Summon Night: Swordcraft Story 1–2 (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'swclz': 'Summon Night SS: LZ77 у файлових архівах',
           'swchf': 'Summon Night SS: Huffman 8 у файлових архівах'}

# =====================================================================
#  Дані гри — у вкладених архівах: [кількість 16][1 16][4 32] + записи по 8 байтів
#  [зсув/16 32][розмір/16 32], зсув — від початку архіву. Корені — 4 архіви з таблиці вказівників
#  у коді (SS1: 0x6FB4; у SS2 формат той самий). Файли з LZ77 BIOS (графіка, карти) і Huffman 8 BIOS (зображення CG4)
#  мають лише записи в архівах, тож стандартний пошук їх не бачить.
#  Плагін переписує запис архіву (зсув і розмір), тож блок можна переносити: адреса має бути після
#  початку архіву, а відстань від нього — кратна 16 (плагін сам вирівнює «у кінець» і «вільне місце»).
# =====================================================================
_SN_TITLES = (b'SUMMONIGHSCS', b'SWORDCRAFT2\x00')    # Swordcraft Story 1, 2
_ROOT_RE = _re.compile(rb'\x00\x04\x09\x04\x05\x4a\x80\x0b\x80\x18\x49\x0b\x08\x31\x00\x68', _re.S)


def _roots(r):
    """Адреси коренів (таблиця вказівників, на яку посилається код вибору архіву)."""
    m = _ROOT_RE.search(r)
    if not m:
        return []
    # «ldr r2, [pc, #0x14]» → слово з адресою таблиці в IWRAM; таблицю в ROM шукаємо поруч:
    # її заповнює код зі списку з 4 вказівників на архіви — шукаємо такі списки
    out = []
    n = len(r)
    for i in range(0, min(n, 0x100000) - 16, 4):
        ws = struct.unpack_from('<4I', r, i)
        if all(0x08000000 <= w < 0x08000000 + n and not w & 3 for w in ws):
            if all(_is_arch(r, w - 0x08000000) for w in ws):
                out = [w - 0x08000000 for w in ws]
                break
    return out


def _is_arch(r, b):
    if b + 16 > len(r):
        return False
    cnt, v, x = struct.unpack_from('<HHI', r, b)
    return 0 < cnt < 5000 and v == 1 and x == 4 and b + 8 + 8 * cnt <= len(r)


def sn_scan(rom):
    r = bytes(rom)
    n = len(r)
    files = {}
    arch = set()

    def walk(b, depth):
        if b in arch or depth > 8 or not _is_arch(r, b):
            return
        arch.add(b)
        cnt = struct.unpack_from('<H', r, b)[0]
        for i in range(cnt):
            off, sz = struct.unpack_from('<II', r, b + 8 + 8 * i)
            if not sz:
                continue
            f = b + off * 16
            if f + 4 > n:
                continue
            files.setdefault(f, []).append((b + 8 + 8 * i, b, sz * 16))
            if _is_arch(r, f):
                walk(f, depth + 1)

    for b in _roots(r):
        walk(b, 0)
    out = []
    for f in sorted(files):
        if f in arch:
            continue
        c = r[f]
        if c == 0x10:
            kind = 'swclz'
        elif c == 0x28:
            kind = 'swchf'
        else:
            continue
        x = bios_probe(r, f, 0x40000, strict=(c == 0x10))
        if not x or x[2] not in ('lz77', 'huff8'):
            continue
        sl = files[f]
        room = min(s for _p, _b, s in sl)
        if room < x[1]:
            room = x[1]
        out.append([f, x[0], min(room, n - f), kind, {'n': x[0], 'slots': [p for p, _b, _s in sl],
                                                       'bases': [b for _p, b, _s in sl]}])
    return out


class SNFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def _bases(self, dlg):
        return (dlg.entry[4] or {}).get('bases', [0])

    def _align(self, dlg, t):
        b = self._bases(dlg)[0]
        t += (b - t) % 16
        if not t & 0xFFFF:
            t += 16
        return t

    def end_target(self, dlg):
        return self._align(dlg, len(dlg.app.rom) + 0x10)

    def free_target(self, dlg):
        need = len(dlg.blob()) + 32
        fs = free_space_start(dlg.app.rom, need)
        if fs is None:
            return None
        t = self._align(dlg, fs)
        return t if t + len(dlg.blob()) <= len(dlg.app.rom) else None

    def target_problem(self, dlg, tgt):
        if tgt == dlg.entry[0]:
            return None
        for b in self._bases(dlg):
            if tgt < b:
                return ('Файл задано зсувом від початку архіву: оберіть адресу після 0x%X.' % b, True)
            if (tgt - b) % 16:
                return ('Відстань від початку архіву (0x%X) має бути кратна 16: наприклад, 0x%X.'
                        % (b, self._align(dlg, tgt)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'slots' not in m:
            return None
        x = bios_probe(bytes(app.rom[target:target + 0x40010]), 0, 0x40000, strict=False)
        clen = x[1] if x else entry[2]
        k = 0
        for p, b in zip(m['slots'], m['bases']):
            if target < b or (target - b) % 16:
                continue
            old = struct.unpack_from('<I', app.rom, p + 4)[0]
            sz = (clen + 15) // 16
            if target == entry[0]:
                sz = max(sz, old)
            struct.pack_into('<II', app.rom, p, (target - b) // 16, sz)
            k += 1
        if target == entry[0]:
            return ''
        return ', переписано записів архіву: %d' % k

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xAC]) in _SN_TITLES


def scan_tables(rom, platform):
    return sn_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    b = bios_probe(bytes(rom[e[0]:e[0] + 0x40010]), 0, 0x40000, strict=False)
    want = 'lz77' if e[3] == 'swclz' else 'huff8'
    if not b or b[2] != want:
        return None
    if want == 'lz77':
        d = decompress(rom, e[0])
    else:
        d = huff_decompress(rom, e[0])
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    if kind == 'swchf':
        return huff_compress(bytes(data), 8)
    return compress(bytes(data), True)


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    want = 'lz77' if kind == 'swclz' else 'huff8'
    return (b[0], b[1]) if b and b[2] == want else None


BEHAVIORS = {'swclz': SNFmt, 'swchf': SNFmt}
