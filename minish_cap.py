"""Плагін Rozpack. Nintendo/Capcom: The Legend of Zelda — The Minish Cap (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Zelda: The Minish Cap (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'mclz': 'Minish Cap: LZ77 за зсувом від бази даних'}

# =====================================================================
#  Графіка (тайлсети), карти кімнат і частина групової графіки — звичайний LZ77 BIOS,
#  але вказівників на блоки немає: їх описують 12-байтові записи
#      [зсув | прапорці][куди: 02/03/05/06xxxxxx][розмір | 0x80000000 — стиснено]
#  де зсув — від бази gMapData (тайлсети й карти; береться з коду завантажувача)
#  або від бази gGlobalGfxAndPalettes (групова графіка, у старшому байті — керування мовою).
#  Тому стандартний пошук знаходить лише кілька блоків. Плагін збирає блоки з усіх таких
#  записів; при перенесенні блоку переписує зсув у кожному записі (прапорці зберігаються).
# =====================================================================
_MC_CODES = (b'BZME', b'BZMP', b'BZMJ')
# завантажувач карт: LDR r1,[r4] / LDR r0,=маска / AND / LDR r0,=база / ADD / LDR r2,[r4,#8]
_MC_LOADER = _re.compile(rb'\x21\x68.\x48\x01\x40.\x48\x09\x18\xa2\x68', _re.S)


def _bases(r):
    """База даних карт і тайлсетів (з коду завантажувача) або None."""
    m = _MC_LOADER.search(r, 0, 0x100000)
    if not m:
        return None
    s = m.start()
    lit = lambda at: ((at + 4) & ~3) + r[at] * 4
    mb = struct.unpack_from('<I', r, lit(s + 6))[0] - 0x08000000
    if not 0 < mb < len(r):
        return None
    return mb


def _lzhdr(r, p):
    return r[p + 1] | r[p + 2] << 8 | r[p + 3] << 16


def mc_scan(rom):
    r = bytes(rom)
    mb = _bases(r)
    if mb is None:
        return []
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    # база групової графіки: кандидати — літерали 0x08xxxxxx у коді; беремо той, з яким
    # записи дають найбільше стиснутих блоків
    refs = {}       # блок -> [(адреса запису, база, маска)]
    cands = []
    for i in range(0, len(a) - 2):
        d = a[i + 1]
        s = a[i + 2]
        if not s & 0x80000000 or (d >> 24) not in (2, 3, 5, 6) or d & 3:
            continue
        cands.append(i)
    for i in cands:
        w = a[i]
        sz = a[i + 2] & 0x7FFFFFFF
        p = mb + (w & 0x7FFFFFFF)
        if p + 4 <= n and not p & 3 and r[p] == 0x10 and w & 0x7FFFFFFF:
            ok = _lzhdr(r, p) == sz
            if not ok:
                b = bios_probe(r, p, 0x40000, strict=False)
                ok = bool(b) and b[2] == 'lz77' and (w & 0x7FFFFFFF) != 0
            if ok:
                refs.setdefault(p, []).append((i * 4, mb, 0x7FFFFFFF))
    lits = set()
    for w in a[:0x100000 // 4]:
        if 0x08000000 + mb < w < 0x08000000 + n and not w & 3:
            lits.add(w - 0x08000000)
    best, bestc = None, 0
    for gb in sorted(lits):
        if gb == mb or gb - mb < 0x10000:
            continue
        c = 0
        for i in cands:
            p = gb + (a[i] & 0xFFFFFF)
            if p + 4 <= n and not p & 3 and p not in refs and r[p] == 0x10 and _lzhdr(r, p) == a[i + 2] & 0x7FFFFFFF:
                c += 1
        if c > bestc and c >= 2:
            best, bestc = gb, c
    if best is not None:
        for i in cands:
            p = best + (a[i] & 0xFFFFFF)
            if p + 4 <= n and not p & 3 and r[p] == 0x10 and _lzhdr(r, p) == a[i + 2] & 0x7FFFFFFF:
                if p not in refs or all(x[0] != i * 4 for x in refs[p]):
                    refs.setdefault(p, []).append((i * 4, best, 0xFFFFFF))
    out = []
    for p in sorted(refs):
        b = bios_probe(r, p, 0x40000, strict=False)
        if not b or b[2] != 'lz77':
            continue
        sl = sorted(set(refs[p]))
        vr = any((a[x[0] // 4 + 1] >> 24) == 6 for x in sl)
        out.append([p, b[0], _padded(r, p, b[1]), 'mclz', {'vram': vr, 'slots': [x[0] for x in sl], 'bases': [x[1] for x in sl],
                                            'base': max(x[1] for x in sl), 'masks': [x[2] for x in sl],
                                            'n': b[0]}])
    return out


def mc_enc(data, vram=True, depth=4096):
    """Оптимальний (за довжиною) LZ77 BIOS; vram — без копій із відстані 1."""
    d = bytes(data); n = len(d)
    mind = 2 if vram else 1
    best_l = [0]*n; best_d = [0]*n
    head = {}; prev = [-1]*n
    for i in range(n):
        if i + 3 <= n:
            k = d[i:i+3]
            j = head.get(k, -1)
            bl = 2; bd = 0; cnt = 0
            lim = min(18, n - i)
            while j >= 0 and i - j <= 4096 and cnt < depth:
                if i - j >= mind:
                    l = 3
                    while l < lim and d[j+l] == d[i+l]: l += 1
                    if l > bl:
                        bl, bd = l, i - j
                        if l == lim: break
                j = prev[j]; cnt += 1
            if bl >= 3: best_l[i] = bl; best_d[i] = bd
            prev[i] = head.get(k, -1); head[k] = i
    INF = 1 << 60
    cost = [0]*(n+1); ch = [0]*n
    for i in range(n-1, -1, -1):
        c = 9 + cost[i+1]; b = 1
        for l in range(3, best_l[i]+1):
            v = 17 + cost[i+l]
            if v < c: c = v; b = l
        cost[i] = c; ch[i] = b
    out = bytearray((0x10, n & 255, n >> 8 & 255, n >> 16 & 255))
    i = 0
    while i < n:
        fp = len(out); out.append(0); f = 0
        for k in range(8):
            if i >= n: break
            l = ch[i]
            if l == 1:
                out.append(d[i]); i += 1
            else:
                f |= 0x80 >> k
                dd = best_d[i] - 1
                out.append((l-3) << 4 | dd >> 8); out.append(dd & 255); i += l
        out[fp] = f
    while len(out) & 3: out.append(0)
    return bytes(out)


def _padded(r, o, cl):
    """Блоки лежать з вирівнюванням на 4: нульові байти після потоку теж належать блоку."""
    e = (cl + 3) & ~3
    if o + e <= len(r) and all(b == 0 for b in r[o + cl:o + e]):
        return e
    return cl


class MCFmt(Fmt):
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
        if tgt < m.get('base', 0):
            return ('Блок задано зсувом від бази даних гри: оберіть адресу після 0x%X.' % m.get('base', 0), True)
        for bs, mk in zip(m.get('bases', []), m.get('masks', [])):
            if tgt - bs > mk:
                return ('Зсув від бази завеликий для запису гри (до 16 МБ після бази).', True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        sl = m.get('slots', [])
        mk = dict(zip(sl, m.get('masks', [])))
        bk = dict(zip(sl, m.get('bases', [])))
        rom = app.rom
        k = 0
        for p in ptrs:
            mask = mk.get(p, 0x7FFFFFFF)
            base = bk.get(p, m['base'])
            w = struct.unpack_from('<I', rom, p)[0]
            rel = target - base
            if rel < 0 or rel > mask:
                continue
            w = (w & ~mask & 0xFFFFFFFF) | rel
            rom[p:p + 4] = struct.pack('<I', w)
            k += 1
        return k


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _MC_CODES


def scan_tables(rom, platform):
    return mc_scan(rom) if detect(rom, platform) else []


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
    return bytes(d[:b[0]]), _padded(rom, o, b[1])


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його записано в описі гри.' % n)
    return mc_enc(data, (meta or {}).get('vram', True))


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'mclz': MCFmt}
