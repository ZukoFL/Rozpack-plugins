# -*- coding: utf-8 -*-
"""Плагін Rozpack. Angel (SNES): Bishoujo Senshi Sailor Moon — тайли з масками й кодами та Kosinski;
Sailor Moon: Another Story — Kosinski.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Angel (SNES): Bishoujo Senshi Sailor Moon, Sailor Moon: Another Story'
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'agtl': 'Angel: тайли з кодами й масками байтів',
           'agkos': 'Angel: Kosinski (графіка й дані у WRAM)'}

# =====================================================================
#  Завантажувач гри бере записи по 6 байтів [адреса lo hi банк][призначення u16][тип]: тип 0, $7E, $7F —
#  формат тайлів (у VRAM чи WRAM), тип 1–$7D — Kosinski (як у Sega: 16-бітні слова-описувачі, біти від
#  молодшого; у WRAM, звідти DMA у VRAM). Записи лежать списками (таблиця в банку $C6 і списки рівнів).
#  Формат тайлів: [тип t][u16 кількість тайлів][u16 зсув потоку кодів від початку блоку], далі дані.
#  Тип: молодший ніббл 0/1/2 — 2/4/8bpp (16/32/64 байти на тайл), $10 і вище — інший сенс коду 3.
#  Коди тайлів: для 2bpp по біту (1 → код 1, 0 → код 2), інакше по 2 біти, від молодших.
#    0 — порожній тайл; 1 — маска (2/4/8 байтів, біти від молодшого) і ненульові байти;
#    2 — як 1, далі кожен рядок XOR попередній (окремо по парах площин);
#    3 — тип < $10: тайл як є; інакше як 1, далі кожен байт XOR попередній.
#  Обидва формати читаються в межах одного банку 64 КБ (зсуви 16-бітні).
# =====================================================================
_SIG_T = bytes.fromhex('85058ba7008509a00100c220b700850a')
_SIG_K = bytes.fromhex('c230a700e600e600851aa01000461a')
_TYPES = (0, 1, 2, 0x10, 0x11, 0x12)
_MB = (2, 4, 8)
_TB = (16, 32, 64)
_GRP = ((0,), (0, 16), (0, 16, 32, 48))


def ag_decode(r, p, strict=True):
    """(тайли, кінець блоку) або None."""
    n = len(r)
    if p + 5 > n:
        return None
    typ = r[p]
    if typ not in _TYPES:
        return None
    t = typ & 15
    cnt = r[p + 1] | r[p + 2] << 8
    co = r[p + 3] | r[p + 4] << 8
    if not cnt or cnt > 2048 or co < 5 or p + co >= n or (p & 0xFFFF) + co > 0xFFFF:
        return None
    c = p + co
    y = p + 5
    tb, mb = _TB[t], _MB[t]
    out = bytearray()
    bi = 0
    for _ in range(cnt):
        if c >= n:
            return None
        if t == 0:
            if bi == 8:
                c += 1
                bi = 0
                if c >= n:
                    return None
            code = 1 if (r[c] >> bi) & 1 else 2
        else:
            if bi == 4:
                c += 1
                bi = 0
                if c >= n:
                    return None
            code = (r[c] >> (2 * bi)) & 3
        bi += 1
        if code == 0:
            out += bytes(tb)
            continue
        if code == 3 and typ < 0x10:
            out += r[y:y + tb]
            y += tb
        else:
            m = int.from_bytes(r[y:y + mb], 'little')
            y += mb
            buf = bytearray(tb)
            for i in range(tb):
                if (m >> i) & 1:
                    buf[i] = r[y]
                    y += 1
            if code == 2:
                for g in _GRP[t]:
                    for i in range(g, g + 14):
                        buf[i + 2] ^= buf[i]
            elif code == 3:
                for i in range(tb - 1):
                    buf[i + 1] ^= buf[i]
            out += buf
        if y > p + co:
            return None
    if strict and y != p + co:
        return None
    return bytes(out), c + 1


def _masked(buf):
    m = 0
    lit = bytearray()
    for i, b in enumerate(buf):
        if b:
            m |= 1 << i
            lit.append(b)
    return m.to_bytes(len(buf) // 8, 'little') + bytes(lit)


def ag_encode(data, typ):
    t = typ & 15
    tb = _TB[t]
    d = bytes(data)
    if not d or len(d) % tb:
        raise ValueError('Розмір має бути кратним %d байтам.' % tb)
    cnt = len(d) // tb
    if cnt > 2048:
        raise ValueError('Забагато тайлів (більше 2048).')
    body = bytearray()
    codes = []
    for k in range(cnt):
        buf = d[k * tb:(k + 1) * tb]
        opts = []
        if t and not any(buf):
            opts.append((0, b''))
        opts.append((1, _masked(buf)))
        e = bytearray(buf)
        for g in _GRP[t]:
            for i in range(g + 13, g - 1, -1):
                e[i + 2] ^= buf[i]
        opts.append((2, _masked(e)))
        if t:
            if typ < 0x10:
                opts.append((3, buf))
            else:
                e = bytearray(buf)
                for i in range(tb - 1, 0, -1):
                    e[i] ^= buf[i - 1]
                opts.append((3, _masked(e)))
        code, z = min(opts, key=lambda o: len(o[1]))
        codes.append(code)
        body += z
    ctrl = bytearray()
    if t == 0:
        for i in range(0, cnt, 8):
            v = 0
            for j, c in enumerate(codes[i:i + 8]):
                if c == 1:
                    v |= 1 << j
            ctrl.append(v)
    else:
        for i in range(0, cnt, 4):
            v = 0
            for j, c in enumerate(codes[i:i + 4]):
                v |= c << (2 * j)
            ctrl.append(v)
    co = 5 + len(body)
    if co > 0xFFFF:
        raise ValueError('Дані не вміщуються в банк 64 КБ.')
    return bytes((typ, cnt & 0xFF, cnt >> 8, co & 0xFF, co >> 8)) + bytes(body) + bytes(ctrl)


def ag_kos(r, p):
    """Kosinski в межах банку: (дані, довжина) або None."""
    x = kos_decompress(r, p)
    if not x or len(x[0]) < 32 or (p & 0xFFFF) + x[1] > 0x10000:
        return None
    return x


def _probe(r, p, kos, cache):
    k = (p, kos)
    if k not in cache:
        if kos:
            x = ag_kos(r, p)
            cache[k] = (len(x[0]), x[1]) if x else None
        else:
            x = ag_decode(r, p)
            cache[k] = (len(x[0]), x[1] - p) if x else None
    return cache[k]


def ag_scan(rom):
    r = bytes(rom)
    if r.find(_SIG_T) < 0 or r.find(_SIG_K) < 0:
        return []
    n = len(r)
    cache = {}
    recs = {}
    top = 0xC0 + ((n - 1) >> 16)
    for i in range(n - 6):
        b = r[i + 2]
        if b < 0xC0 or b > top:
            continue
        ty = r[i + 5]
        if not (ty <= 0x20 or ty in (0x7E, 0x7F)):
            continue
        p = ((b - 0xC0) << 16) | r[i] | r[i + 1] << 8
        kos = 0 < ty < 0x7E
        if _probe(r, p, kos, cache):
            recs[i] = (p, kos)
    blocks = {}
    for i, (p, kos) in recs.items():
        if i - 6 in recs or i + 6 in recs:          # записи лежать списками — поодинокі не беремо
            blocks.setdefault((p, kos), []).append(i)
    out = []
    spans = []
    for (p, kos), refs in sorted(blocks.items()):
        ln, cl = _probe(r, p, kos, cache)
        out.append([p, ln, cl, 'agkos' if kos else 'agtl',
                    {'refs': tuple(sorted(refs))} if kos else {'refs': tuple(sorted(refs)), 'typ': r[p]}])
        spans.append((p, p + cl))
    spans.sort()
    # блоки тайлів без знайдених записів — лише заміна на місці
    import bisect
    starts = [s[0] for s in spans]
    p = 0
    while p < n - 5:
        if r[p] in _TYPES and r[p + 1] | r[p + 2] << 8 >= 8:
            x = ag_decode(r, p)
            if x and len(x[0]) >= 256:
                e = x[1]
                k = bisect.bisect_left(starts, e)
                if not any(not (e <= a or p >= b) for a, b in spans[max(0, k - 2):k]):
                    if (p, False) not in blocks:
                        out.append([p, len(x[0]), e - p, 'agtl', {'refs': (), 'typ': r[p]}])
                    p = e
                    continue
        p += 1
    out.sort(key=lambda e: e[0])
    return out


class AgFmt(Fmt):
    """Адреса — у записах завантажувача (3 байти); блок має лежати в межах одного банку 64 КБ."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return list(dlg.entry[4]['refs'])

    def in_place(self, dlg):
        return not dlg.entry[4]['refs']

    def in_place_err(self, dlg):
        return 'записів завантажувача з адресою цього блоку не знайдено.'

    def bank_size(self, dlg):
        return 0x10000

    def pack_for(self, rom, e, data):
        return pack(data, e[3], e[4])

    def extra_warnings(self, dlg, d):
        if len(d) != dlg.entry[1]:
            return [('Розмір розпакованих даних (%d) не такий, як в оригіналу (%d): гра чекає стільки ж.'
                     % (len(d), dlg.entry[1]), True)]
        return []

    def target_problem(self, dlg, tgt):
        if tgt >= len(dlg.app.rom) or tgt >= 0x400000:
            return ('Адреса за межами ROM.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if (tgt & 0xFFFF) + len(blob) > 0x10000:
            return ('Не поміщається в банк', 'Блок має вміститися в один банк 64 КБ (до зсуву 0x%X).'
                    % ((tgt | 0xFFFF) + 1))
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                app.rom[p:p + 3] = bytes((target & 0xFF, target >> 8 & 0xFF, 0xC0 | target >> 16))
                k += 1
        return k

    def _one(self, rom, entry, off):
        if entry[3] == 'agkos':
            x = ag_kos(bytes(rom), off)
            return [off, len(x[0]), x[1], 'agkos', entry[4]] if x else None
        x = ag_decode(bytes(rom), off)
        return [off, len(x[0]), x[1] - off, 'agtl', dict(entry[4], typ=rom[off])] if x else None

    def reprobe(self, app, e):
        return self._one(app.rom, e, e[0])

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._one(app.rom, entry, target)
        return [x] if x else []



# =====================================================================
#  Bishoujo Senshi Sailor Moon: Another Story (SNES): той самий Kosinski (розпаковувач $80:9BD5, джерело
#  [$10], ціль у WRAM). Адреси блоків: записи по 6 байтів [джерело][ціль у WRAM $7E/$7F] (списки
#  завантаження й скрипти) і таблиці 3-байтових адрес. Блок читається в межах банку 64 КБ.
# =====================================================================
_SIG_AS = bytes.fromhex('a51648abc230a710e610e610850aa01000460a88d00ba710e610')


def as_scan(rom):
    r = bytes(rom)
    if r.find(_SIG_AS) < 0:
        return []
    n = len(r)
    top = 0xC0 + ((n - 1) >> 16)
    cache = {}

    def ok(p):
        if p >= n:
            return None
        if p not in cache:
            x = ag_kos(r, p)
            cache[p] = (len(x[0]), x[1]) if x and x[1] <= len(x[0]) + 16 else None
        return cache[p]
    refs = {}
    for m in _re.finditer(rb'(?=[\x00-\xff][\x00-\xff][\xc0-\xff][\x00-\xff][\x00-\xff][\x7e\x7f])', r):
        i = m.start()
        if r[i + 2] > top:
            continue
        p = ((r[i + 2] - 0xC0) << 16) | r[i] | r[i + 1] << 8
        if ok(p):
            refs.setdefault(p, set()).add(i)
    for ph in range(3):
        seq = []
        q = ph
        while q <= n - 3:
            b = r[q + 2]
            o = ((b - 0xC0) << 16) | r[q] | r[q + 1] << 8 if 0xC0 <= b <= top else None
            if o is not None and ok(o):
                seq.append((q, o))
            else:
                if len(seq) >= 3:                 # таблиці: щонайменше три адреси поспіль
                    for a, oo in seq:
                        refs.setdefault(oo, set()).add(a)
                seq = []
            q += 3
    out = []
    last = -1
    for p in sorted(refs):
        if p < last:
            continue
        ln, cl = cache[p]
        out.append([p, ln, cl, 'agkos', {'refs': tuple(sorted(refs[p]))}])
        last = p + cl
    return out


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'snes' and (r.find(_SIG_T) >= 0 and r.find(_SIG_K) >= 0 or r.find(_SIG_AS) >= 0)


def scan_tables(rom, platform):
    return ag_scan(rom) + as_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'agkos':
        x = ag_kos(bytes(rom), e[0])
        return (bytes(x[0]), x[1]) if x else None
    x = ag_decode(bytes(rom), e[0])
    return (x[0], x[1] - e[0]) if x else None


def pack(data, kind, meta):
    if kind == 'agkos':
        return kos_compress(data)
    return ag_encode(data, (meta or {}).get('typ', 0x11))


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'agkos':
        x = ag_kos(bytes(rom), off)
        return (len(x[0]), x[1]) if x else None
    x = ag_decode(bytes(rom), off, strict)
    return (len(x[0]), x[1] - off) if x else None


BEHAVIORS = {'agtl': AgFmt, 'agkos': AgFmt}
