"""Плагін Rozpack. Nintendo / Capcom: The Legend of Zelda: A Link to the Past & Four Swords (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Zelda: A Link to the Past & Four Swords (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'zllz': 'Zelda ALttP GBA: LZ77 за зсувом від бази даних'}

# =====================================================================
#  Більшість графіки — звичайний LZ77 BIOS із прямими вказівниками, Rozpack її знаходить сам.
#  Але частину блоків (тайлсети, карти, графіка Four Swords) гра бере за зсувом від бази даних,
#  адреса якої лежить у змінній IWRAM (0x3000030 у USA-версії):
#    • записи груп графіки [керування | зсув 24][куди 02/03/05/06xxxxxx][0x80000000 | довжина стисненого];
#    • таблиці й літерали коду зі «голим» зсувом (додається до бази перед викликом розпаковувача).
#  Баз дві (для ALttP і для Four Swords). Плагін знаходить їх (пари літералів «адреса змінної, база»
#  у коді ініціалізації, перевірені записами груп графіки), збирає такі
#  блоки і при перенесенні переписує всі посилання: зсуви (зберігаючи старший байт керування),
#  довжину стисненого в записах і, якщо є, прямі 32-бітні вказівники.
# =====================================================================
_ZL_CODES = (b'AZLE', b'AZLP', b'AZLJ')


def _cands(r, a):
    """Кандидати бази: літерал 0x08xxxxxx одразу після літерала-адреси змінної в IWRAM."""
    n = len(r)
    out = set()
    for i in range(min(len(a), 0x200000 // 4) - 1):
        v, w = a[i], a[i + 1]
        if 0x03000000 <= v < 0x03008000 and not v & 3 and 0x08000000 < w < 0x08000000 + n and not w & 3:
            out.add(w - 0x08000000)
    return out


def zl_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    rec = []           # (індекс слова, зсув, довжина)
    for i in range(len(a) - 2):
        s = a[i + 2]
        if not s & 0x80000000 or (a[i + 1] >> 24) not in (2, 3, 5, 6):
            continue
        cl = s & 0x7FFFFFFF
        if 0 < cl <= 0x40000:
            rec.append((i, a[i] & 0xFFFFFF, cl))
    probe = {}

    def ok(p):
        if p not in probe:
            b = bios_probe(r, p, 0x40000, strict=False) if p + 4 <= n and r[p] == 0x10 and not p & 3 else None
            probe[p] = b if b and b[2] == 'lz77' else None
        return probe[p]

    refs = {}           # блок -> [(слот, тип, база)]
    bases = []
    for g in sorted(_cands(r, a)):
        hits = []
        for i, off, cl in rec:
            p = g + off
            if p + 4 <= n and r[p] == 0x10:
                b = ok(p)
                if b and cl in (b[1], (b[1] + 3) & ~3):
                    hits.append((p, i * 4))
        if len(hits) >= 4:
            bases.append(g)
            for p, s in hits:
                refs.setdefault(p, []).append((s, 'rec', g))
    if not bases:
        return []
    # «голі» зсуви (таблиці, літерали коду): строга перевірка блоку
    for g in bases:
        for i, w in enumerate(a):
            if not 0 < w < n - g:
                continue
            p = g + w
            if p & 3 or r[p] != 0x10:
                continue
            if any(s == i * 4 for s, _t, _g in refs.get(p, [])):
                continue
            if p not in refs:
                b = bios_probe(r, p, 0x40000, strict=True)
                if not b or b[2] != 'lz77' or b[0] < 32:     # крихітні «блоки» за голим зсувом — випадкові збіги
                    continue
                probe[p] = b
            refs.setdefault(p, []).append((i * 4, 'off', g))
    out = []
    for p in sorted(refs):
        b = probe.get(p) or ok(p)
        if not b:
            continue
        sl = refs[p]
        # прямі вказівники на той самий блок (щоб перенесення оновило й їх)
        for q in find_pointers(r, p):
            sl.append((q, 'abs', 0))
        cl = b[1]
        e = (cl + 3) & ~3
        if p + e <= n and not any(r[p + cl:p + e]):
            cl = e
        vram = any(t == 'rec' and (a[s // 4 + 1] >> 24) == 6 for s, t, _g in sl)
        out.append([p, b[0], cl, 'zllz', {'slots': [x[0] for x in sl], 'types': [x[1] for x in sl],
                                           'bases': [x[2] for x in sl], 'base': max(x[2] for x in sl),
                                           'n': b[0], 'vram': vram}])
    return out


class ZLFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt == dlg.entry[0]:
            return None
        if tgt & 3:
            return ('Адреса має бути вирівняна на 4 байти.', True)
        bs = [g for g, t in zip(m.get('bases', []), m.get('types', [])) if t != 'abs']
        if bs and (tgt < max(bs) or tgt - min(bs) > 0xFFFFFF):
            return ('Блок задано зсувом від бази даних гри: оберіть адресу від 0x%X до 0x%X.'
                    % (max(bs), min(bs) + 0xFFFFFF), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'slots' not in m:
            return None
        rom = app.rom
        b = bios_probe(rom, target, 0x40000, strict=False)
        cl = ((b[1] + 3) & ~3) if b else entry[2]
        for s, t, g in zip(m['slots'], m['types'], m['bases']):
            rel = target - g
            w = struct.unpack_from('<I', rom, s)[0]
            if t == 'rec':
                struct.pack_into('<I', rom, s, (w & 0xFF000000) | rel)
                sw = struct.unpack_from('<I', rom, s + 8)[0]
                struct.pack_into('<I', rom, s + 8, (sw & 0x80000000) | cl)
            elif t == 'off':
                struct.pack_into('<I', rom, s, rel)
            elif t == 'abs':
                struct.pack_into('<I', rom, s, 0x08000000 + target)
        return ', переписано посилань: %d' % len(m['slots']) if target != entry[0] else ''


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _ZL_CODES


def scan_tables(rom, platform):
    return zl_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    o = e[0]
    if o + 4 > len(rom) or rom[o] != 0x10:
        return None
    b = bios_probe(bytes(rom[o:o + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, o)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return compress(data, True)


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'zllz': ZLFmt}
