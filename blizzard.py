# -*- coding: utf-8 -*-
"""Плагін Rozpack. Blizzard Entertainment: LZSS ресурсів Blackthorne (SNES); RLE кадрів героїв
The Death and Return of Superman (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Blizzard Entertainment (Blackthorne, Lost Vikings II, RoboCop vs The Terminator, The Death and Return of Superman)'
PLATFORMS = ('snes', 'md')
ORDER = 78
FORMATS = {'bzlz': 'Blizzard LZSS (Blackthorne, Lost Vikings II, RoboCop vs The Terminator)',
           'bzsp': 'Blizzard RLE кадрів спрайтів (The Death and Return of Superman, MD)'}


# =====================================================================
#  Ресурси — у таблиці [lo16][hi16] (LoROM): адреса = $84:8000 + hi банків + lo (lo < $8000);
#  біт $4000 у hi — особливий запис (не блок). Блок LZSS: [u16 розмір] + потік:
#  прапорці молодшим бітом уперед (1 — байт як є), посилання — слово w: позиція в кільці
#  w & $FFF, довжина (w >> 12) + 3. Кільце 4 КБ, заповнене байтом, який гра копіює DMA
#  (у Blackthorne — 00), запис починається з позиції 0. Потік може йти через межу банку.
#  Частина ресурсів не стиснена ([розмір][дані]) — їх у списку немає.
#  Lost Vikings II: та сама схема, таблиця на $8B:8000, кільце в $7E:2000 не очищується —
#  гра обнуляє лише останні $14 байтів ($FEC–$FFF), тож кодер посилається тільки на них
#  і на вже записані байти.
#  RoboCop vs The Terminator: та сама бібліотека ресурсів — таблиця на $85:8000, кільце
#  повністю обнулене.
#  The Lost Vikings: таблиця на $8B:8000, кільце обнулене; розпаковувач пише одразу у VRAM.
#  Pitfall: The Mayan Adventure: таблиця на $82:8000; великі блоки — кільце очищене лише в $FEC–$FFF.
#  The Death and Return of Superman: таблиця на $82:8000, як у Pitfall (розпаковувач тримає слово посилання в $2C/$3C).
# =====================================================================
_TAB = _re.compile(rb'\x0a\x0a\xaa\xbf(..)(.)\x18?\x69\x00\x80\x48\xbf', _re.S)
_CORE = _re.compile(rb'\xa5([\x20\x22\x2c\x3c])\x29\xff\x0f\xa8\xa5\1\x29\x00\xf0\x0a\x2a\x2a\x2a\x2a\x69\x03\x00', _re.S)
_TAB2 = _re.compile(rb'\x0a\x0a\xa8\xa9\x00\x80\x85\x26\xa9(.)\x00\x85\x28', _re.S)
_CORE2 = _re.compile(rb'\xa5\x62\x29\xff\x0f\xa8\xa5\x62\x29\x00\xf0\x0a\x2a\x2a\x2a\x2a\x69\x03\x00', _re.S)
_TAB3 = _re.compile(rb'\x0a\x0a\xa8\xa9\x00\x80\x85\x2a\xa9(.)\x00\x85\x2c(?:\xb7\x2a\x18\x69\x00\x80\xaa|\xc8\xc8\xb7\x2a\xd0)', _re.S)
_CORE3 = _re.compile(rb'\xa5\x32\x29\xff\x0f\xa8\xa5\x32\x29\x00\xf0\x0a\x2a\x2a\x2a\x2a\x69\x03\x00', _re.S)
_FILL = _re.compile(rb'\xa9\x08\x80\x8d[\x00\x70]\x43\xa9(..)\x8d[\x02\x72]\x43\xa2(.)\x8e[\x04\x74]\x43', _re.S)


def _f2s(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def bz_decode(r, o, fill=0, maxo=0x10000):
    try:
        n = r[o] | r[o + 1] << 8
        if not n or n > maxo:
            return None
        q = o + 2
        ring = bytearray((fill,)) * 4096
        x = 0
        out = bytearray()
        flags = 0
        while True:
            flags >>= 1
            if not flags & 0x100:
                flags = r[q] | 0xFF00
                q += 1
            if flags & 1:
                b = r[q]
                q += 1
                ring[x] = b
                out.append(b)
                x = (x + 1) & 0xFFF
                if len(out) >= n:
                    return bytes(out), q - o
            else:
                w = r[q] | r[q + 1] << 8
                q += 2
                y = w & 0xFFF
                for _ in range((w >> 12) + 3):
                    b = ring[y]
                    ring[x] = b
                    out.append(b)
                    x = (x + 1) & 0xFFF
                    y = (y + 1) & 0xFFF
                    if len(out) >= n:
                        return bytes(out), q - o
    except IndexError:
        return None


def bz_encode(data, fill=0, pre=4096):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    S = bytes((fill,)) * 4096 + d
    base = 4096
    heads = {}
    ins = 4096 - pre
    best = [None] * n
    for j in range(n):
        i = base + j
        while ins < i:
            heads.setdefault(S[ins:ins + 3], []).append(ins)
            ins += 1
        key = S[i:i + 3]
        bl = bs = 0
        if len(key) == 3:
            tries = 0
            for s in reversed(heads.get(key, ())):
                if s <= i - 4096 or tries > 4096:
                    break
                tries += 1
                L = 0
                while L < 18 and j + L < n and S[s + L] == S[i + L]:
                    L += 1
                if L > bl:
                    bl, bs = L, s
                    if L == 18:
                        break
        best[j] = (bl, bs)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for j in range(n - 1, -1, -1):
        c = cost[j + 1] + 9
        h = None
        bl, bs = best[j]
        for L in range(3, bl + 1):
            v = cost[j + L] + 17
            if v < c:
                c, h = v, (L, bs)
        cost[j] = c
        how[j] = h
    out = bytearray(struct.pack('<H', n))
    j = 0
    nb = 8
    fpos = 0
    while j < n:
        if nb == 8:
            fpos = len(out)
            out.append(0)
            nb = 0
        h = how[j]
        if h is None:
            out[fpos] |= 1 << nb
            out.append(d[j])
            j += 1
        else:
            L, s = h
            w = (s & 0xFFF) | ((L - 3) << 12)
            out += struct.pack('<H', w)
            j += L
        nb += 1
    return bytes(out)


def _params(r):
    m = _TAB.search(r)
    if not m or not _CORE.search(r):
        m = _TAB2.search(r)
        if m and _CORE2.search(r):
            return _f2s(m.group(1)[0] << 16 | 0x8000), m.group(1)[0], 0, 0x14
        m = _TAB3.search(r)
        if m and _CORE3.search(r):
            return _f2s(m.group(1)[0] << 16 | 0x8000), m.group(1)[0], 0, 4096
        return None
    tab = m.group(1)[0] | m.group(1)[1] << 8 | m.group(2)[0] << 16
    f = _FILL.search(r)
    fill = r[_f2s(f.group(2)[0] << 16 | f.group(1)[0] | f.group(1)[1] << 8)] if f else 0
    # Pitfall: великі блоки розпаковуються по 4 КБ, і кільце там очищається лише в останніх $14 байтах
    pre = 0x14 if r.find(b'\xa2\xec\x2f\x8e\x81\x21') >= 0 else 4096
    return _f2s(tab), tab >> 16, fill, pre


def bz_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    p = _params(r[hdr:] if hdr else r)
    if not p:
        return []
    to, bank0, fill, pre = p
    to += hdr
    base = hdr + (bank0 & 0x7F) * 0x8000
    first = r[to] | r[to + 1] << 8
    cnt = first // 4 if 0 < first < 0x4000 and not r[to + 3] else 0
    if not cnt:
        for i in range(1024):
            if (r[to + 4 * i + 2] | r[to + 4 * i + 3] << 8) & 0x4000 == 0 and (r[to + 4 * i] | r[to + 4 * i + 1] << 8):
                cnt = (r[to + 4 * i] | r[to + 4 * i + 1] << 8) // 4
                break
    ents = []
    for i in range(min(cnt, 4096)):
        lo = r[to + 4 * i] | r[to + 4 * i + 1] << 8
        hi = r[to + 4 * i + 2] | r[to + 4 * i + 3] << 8
        if hi & 0x4000 or lo >= 0x8000:
            continue
        o = base + (hi & 0xBFFF) * 0x8000 + lo
        if o + 2 < len(r):
            ents.append((o, to + 4 * i))
    offs = sorted(set(o for o, _ in ents))
    refs = {}
    for o, p_ in ents:
        refs.setdefault(o, []).append(p_)
    res = []
    for k, o in enumerate(offs):
        nx = offs[k + 1] if k + 1 < len(offs) else len(r)
        n = r[o] | r[o + 1] << 8
        if not n or n + 2 == nx - o:
            continue                 # без стиснення
        x = bz_decode(r, o, fill)
        if not x:
            continue
        e = o + x[1]
        if not (e == nx or e < nx and ((0x8000 - (e - hdr) % 0x8000) % 0x8000 < 16
                                      or r[e:nx].count(0xFF) == nx - e)):
            continue
        res.append([o, len(x[0]), x[1], 'bzlz', {'refs': tuple(refs[o]), 'fill': fill, 'base': base, 'pre': pre}])
    return res


class BZFmt(Fmt):
    """Blackthorne: адреса блоку — у таблиці ресурсів, тож блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def target_problem(self, dlg, tgt):
        if tgt < self._meta(dlg.entry).get('base', 0):
            return ('Блок має лежати не раніше %s (від початку таблиці ресурсів).'
                    % hx(self._meta(dlg.entry).get('base', 0)), True)
        return None

    def repoint(self, app, entry, target, ptrs):
        rel = target - self._meta(entry)['base']
        hi, lo = divmod(rel, 0x8000)
        n = 0
        for p in ptrs:
            struct.pack_into('<HH', app.rom, p, lo, hi)
            n += 1
        return n

    def reprobe(self, app, e):
        x = bz_decode(app.rom, e[0], self._meta(e).get('fill', 0))
        return [e[0], len(x[0]), x[1], 'bzlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = bz_decode(app.rom, target, self._meta(entry).get('fill', 0))
        return [[target, len(x[0]), x[1], 'bzlz', entry[4]]] if x else []



# =====================================================================
#  The Death and Return of Superman (Mega Drive): кадри анімації героїв. Таблиця довгих зсувів від
#  власного початку (перший зсув = розмір таблиці); біт 31 — кадр стиснений RLE.
#  Кадр: [довжина потоку (слово)] + RLE: байт c < $80 — наступний байт c разів; c >= $80 — далі
#  256 - c байтів як є. Розпакований кадр: [кількість спрайтів (слово, молодший байт першим)][2 байти]
#  [по 4 байти на спрайт] + тайли. У Rozpack показуємо лише тайли, заголовок зберігаємо як є.
#  Гра розпаковує кадр у RAM і шле в VRAM; Rozpack переписує зсув у таблиці — кадр можна переносити.
# =====================================================================
_BZSP_SIG = bytes.fromhex('3e1853476b000024101848806b0e534012d051c8fffc5248534760e6')


def bzsp_decode(r, p):
    if p + 2 > len(r):
        return None
    n = r[p] << 8 | r[p + 1]
    q = p + 2
    end = q + n
    if end > len(r):
        return None
    out = bytearray()
    while q < end:
        c = r[q]
        q += 1
        if c < 0x80:
            if not c or q >= end:
                return None
            out += bytes((r[q],)) * c
            q += 1
        else:
            k = 256 - c
            if q + k > end:
                return None
            out += r[q:q + k]
            q += k
    return bytes(out), n + 2


def bzsp_encode(data):
    d = bytes(data)
    n = len(d)
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]:
            run[i] = min(run[i + 1] + 1, 127)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        if run[i] >= 2:
            for L in (run[i], 2) if run[i] > 2 else (2,):
                c = 2 + cost[i + L]
                if c < cost[i]:
                    cost[i] = c
                    how[i] = ('r', L)
        for L in range(1, min(128, n - i) + 1):
            c = 1 + L + cost[i + L]
            if c < cost[i]:
                cost[i] = c
                how[i] = ('l', L)
            if L >= 2 and d[i + L - 1] == d[i + L - 2] and L < 128 and i + L < n and d[i + L] == d[i + L - 1]:
                break           # далі вигідніше почати повтор
    out = bytearray()
    i = 0
    while i < n:
        t, L = how[i]
        if t == 'r':
            out += bytes((L, d[i]))
        else:
            out += bytes((256 - L,)) + d[i:i + L]
        i += L
    return len(out).to_bytes(2, 'big') + bytes(out)


def _bzsp_frame_ok(x):
    if len(x) < 4:
        return False
    k = x[0] | (x[1] & 0x7F) << 8
    h = 4 + 4 * k
    return 0 < k < 128 and h < len(x) and (len(x) - h) % 32 == 0


def bzsp_scan(rom):
    r = bytes(rom)
    if r.find(_BZSP_SIG, 0, min(len(r), 0x80000)) < 0:
        return []
    frames = {}
    B = 0
    lim = len(r) - 8
    while B < lim:
        v0 = int.from_bytes(r[B:B + 4], 'big')
        o0 = v0 & 0x7FFFFFFF
        if o0 & 3 or not 12 <= o0 <= 0x4000 or B + o0 >= len(r):
            B += 2
            continue
        n = o0 // 4
        ok = 0
        prev = 0
        got = []
        for i in range(n):
            v = int.from_bytes(r[B + 4 * i:B + 4 * i + 4], 'big')
            o = v & 0x7FFFFFFF
            if o < prev or B + o >= len(r):
                ok = -1
                break
            prev = o
            if v & 0x80000000:
                x = frames.get(B + o) or bzsp_decode(r, B + o)
                if not x or not _bzsp_frame_ok(x[0]):
                    ok = -1
                    break
                got.append((B + o, x, B + 4 * i))
                ok += 1
        if ok < 2:
            B += 2
            continue
        for o, x, pp in got:
            if o not in frames:
                frames[o] = [x, B, []]
            if frames[o][1] == B:
                frames[o][2].append(pp)
        B += o0
    res = []
    for o in sorted(frames):
        (d, cl), base, refs = frames[o]
        k = d[0] | (d[1] & 0x7F) << 8
        h = 4 + 4 * k
        res.append([o, len(d) - h, cl, 'bzsp', {'refs': tuple(refs), 'base': base, 'head': d[:h].hex()}])
    return res


def bzsp_unpack(rom, e):
    x = bzsp_decode(bytes(rom), e[0])
    if not x:
        return None
    h = len(e[4]['head']) // 2
    return x[0][h:], x[1]


class BZSPFmt(Fmt):
    """Superman (MD): кадр героя — за зсувом у таблиці кадрів; кадр можна переносити."""
    MD_LIMIT = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        return bzsp_encode(bytes.fromhex(e[4]['head']) + bytes(data))

    def extra_warnings(self, dlg, d):
        if len(d) != dlg.entry[1]:
            return [('Розмір тайлів (%d) не такий, як в оригіналу (%d): кількість тайлів кадру задана в його '
                     'заголовку, тож гра чекає стільки ж.' % (len(d), dlg.entry[1]), True)]
        return []

    def target_problem(self, dlg, tgt):
        if tgt <= dlg.entry[4]['base']:
            return ('Кадр має лежати після початку своєї таблиці кадрів (%s).' % hx(dlg.entry[4]['base']), True)
        return None

    def repoint(self, app, entry, target, ptrs):
        v = 0x80000000 | (target - entry[4]['base'])
        n = 0
        for p in ptrs:
            app.rom[p:p + 4] = v.to_bytes(4, 'big')
            n += 1
        return n

    def _probe(self, rom, e, off):
        x = bzsp_decode(bytes(rom), off)
        if not x:
            return None
        h = len(e[4]['head']) // 2
        if x[0][:h].hex() != e[4]['head']:
            return None
        return [off, len(x[0]) - h, x[1], 'bzsp', e[4]]

    def reprobe(self, app, e):
        return self._probe(app.rom, e, e[0])

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._probe(app.rom, entry, target)
        return [x] if x else []


def detect(rom, platform):
    if platform == 'md':
        return bytes(rom).find(_BZSP_SIG, 0, min(len(rom), 0x80000)) >= 0
    return platform == 'snes' and _params(bytes(rom)) is not None


def scan_tables(rom, platform):
    if platform == 'md':
        return bzsp_scan(rom)
    return bz_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'bzsp':
        return bzsp_unpack(rom, e)
    x = bz_decode(rom, e[0], (e[4] or {}).get('fill', 0))
    return (x[0], x[1]) if x else None


def pack(data, kind, meta):
    if kind == 'bzsp':
        return bzsp_encode(bytes.fromhex(meta['head']) + bytes(data))
    return bz_encode(data, (meta or {}).get('fill', 0), (meta or {}).get('pre', 4096))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'bzlz': BZFmt, 'bzsp': BZSPFmt}
