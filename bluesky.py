# -*- coding: utf-8 -*-
"""Плагін Rozpack. BlueSky Software: LZSS Desert Demolition, Ren & Stimpy: Stimpy's Invention (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'BlueSky Software (Desert Demolition)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'bslz': 'BlueSky LZSS'}


# =====================================================================
#  Блок: [u16 BE розмір − 1] + прапорці (байт на 8 кроків, старшим бітом уперед; 0 — байт
#  як є, 1 — команда). Команда c: біт 7 = 0 — наступний байт (c & $7F) + 3 рази; біт 7 = 1 —
#  повтор: відстань = (наступний байт << 3 | (c >> 4) & 7) & $7FF (1–2047), довжина (c & $F) + 3.
#  Адреси: у скриптах [00 00 обробник][адреса], у коді (LEA #адреса,A3 / JSR розпаковувача)
#  і в списках вказівників на [к-сть тайлів][0000] + блок; також 32-бітні вказівники на блоки з цілою
#  кількістю тайлів (Ren & Stimpy).
# =====================================================================
_DEC_VRAM = _re.compile(rb'\x48\xe7..\x42\x46\x34\x1b\x3f\x02\x40\xe7\x46\xfc\x27\x00', _re.S)
_DEC_RAM = _re.compile(rb'\x48\xe7..\x34\x1b\x3f\x02\x72\x01\x53\x41\x66\x04\x10\x1b\x72\x08', _re.S)


def bs_decode(r, o, maxo=0x20000):
    try:
        n = (r[o] << 8 | r[o + 1]) + 1
        if n > maxo:
            return None
        q = o + 2
        out = bytearray()
        fl = nb = 0
        while len(out) < n:
            if not nb:
                fl = r[q]
                q += 1
                nb = 8
            b = fl & 0x80
            fl = (fl << 1) & 0xFF
            nb -= 1
            if not b:
                out.append(r[q])
                q += 1
                continue
            c = r[q]
            q += 1
            if not c & 0x80:
                out += bytes((r[q],)) * ((c & 0x7F) + 3)
                q += 1
            else:
                d = ((r[q] << 3) | ((c >> 4) & 7)) & 0x7FF
                q += 1
                if not d or d > len(out):
                    return None
                for _ in range((c & 0xF) + 3):
                    out.append(out[-d])
        if len(out) != n:
            return None
        return bytes(out), q - o
    except IndexError:
        return None


def bs_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0x10000:
        raise ValueError('Розмір даних має бути від 1 до 65536 байтів.')
    heads = {}
    best = [(0, 0)] * n
    run = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        run[i] = run[i + 1] + 1 if i + 1 < n and d[i + 1] == d[i] else 1
    for i in range(n):
        key = d[i:i + 3]
        bl = bd = 0
        if len(key) == 3:
            c = 0
            lim = min(18, n - i)
            for s in reversed(heads.get(key, ())):
                if i - s > 0x7FF or c > 256:
                    break
                c += 1
                L = 3
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s
                    if L == lim:
                        break
            heads.setdefault(key, []).append(i)
        best[i] = (bl, bd)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd = best[i]
        for L in range(3, bl + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, ('m', L, bd)
        rl = min(run[i], 130)
        for L in range(3, rl + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, ('r', L, 0)
        cost[i] = c
        how[i] = h
    out = bytearray(struct.pack('>H', n - 1))
    i = t = 0
    fpos = 0
    while i < n:
        if not t & 7:
            fpos = len(out)
            out.append(0)
        h = how[i]
        if h is None:
            out.append(d[i])
            i += 1
        else:
            out[fpos] |= 0x80 >> (t & 7)
            k, L, dist = h
            if k == 'r':
                out += bytes((L - 3, d[i]))
            else:
                out += bytes((0x80 | (L - 3) | (dist & 7) << 4, dist >> 3))
            i += L
        t += 1
    return bytes(out)


def _u32(r, i):
    return r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]


def bs_scan(rom):
    r = bytes(rom)
    decs = [m.start() for m in _DEC_VRAM.finditer(r, 0, 0x100000)] + \
           [m.start() for m in _DEC_RAM.finditer(r, 0, 0x100000)]
    if not decs:
        return []
    n = len(r)
    blocks = {}          # початок → [вид ('b' — потік, 'h' — із заголовком), посилання]

    def add(o, kind, ref):
        b = blocks.setdefault(o, [kind, []])
        if ref is not None and ref not in b[1]:
            b[1].append(ref)
    # виклики розпаковувача: JSR adr.L
    jsrs = []
    for a in decs:
        pat = b'\x4e\xb9' + struct.pack('>I', a)
        i = r.find(pat)
        while i >= 0:
            jsrs.append(i)
            i = r.find(pat, i + 1)
    # LEA #адреса,A3 перед викликом
    for j in jsrs:
        for k in range(j - 24, j, 2):
            if k >= 0 and r[k:k + 2] == b'\x47\xf9':
                p = _u32(r, k + 2)
                if p < n and bs_decode(r, p):
                    add(p, 'b', k + 2)
    # обробники скриптів: підпрограма (до $40 байтів перед викликом), на яку посилаються [0000 адр][вказівник]
    for j in jsrs:
        for h in range(max(0, j - 0x40), j, 2):
            if h >= 0x10000:
                break
            pat = b'\x00\x00' + struct.pack('>H', h)
            i = r.find(pat)
            refs = []
            while i >= 0 and len(refs) < 4096:
                if not i & 1 and i + 8 <= n:
                    p = _u32(r, i + 4)
                    if p < n and not p & 0 or True:
                        refs.append((i + 4, p))
                i = r.find(pat, i + 1)
            good = [(q, p) for q, p in refs if p < n and bs_decode(r, p)]
            if len(good) >= 3 and len(good) * 2 >= len(refs):
                for q, p in good:
                    add(p, 'b', q)
    # вказівники на [к-сть тайлів][0000] + блок
    cache = {}
    for i in range(0, n - 4, 2):
        p = _u32(r, i)
        if p < 0x200 or p >= n - 8 or p & 1 or r[p + 2] or r[p + 3]:
            continue
        cnt = r[p] << 8 | r[p + 1]
        if not cnt:
            continue
        if p not in cache:
            x = bs_decode(r, p + 4)
            cache[p] = bool(x) and len(x[0]) == cnt * 32
        if cache[p]:
            add(p, 'h', i)
    # 32-бітні вказівники на блоки з тайлами (Ren & Stimpy: виклики через BSR, адреси в таблицях об'єктів):
    # лише потоки, що дають ціле число тайлів і коротші за розпаковане; лише якщо інші способи нічого не дали
    for i in (range(0, n - 4, 2) if not blocks else ()):
        p = _u32(r, i)
        if p < 0x200 or p >= n - 4 or p & 1:
            continue
        if p in blocks:
            if blocks[p][0] == 'b' and i not in blocks[p][1]:
                blocks[p][1].append(i)
            continue
        k = ('t', p)
        if k not in cache:
            x = bs_decode(r, p, 0x10000)
            cache[k] = bool(x) and len(x[0]) >= 32 and not len(x[0]) & 31 and x[1] < len(x[0])
        # вказівник має стояти в таблиці вказівників (поруч інші адреси ROM), а не випадково в коді чи даних
        if cache[k] and sum(1 for j in range(-3, 4) if 0x200 <= _u32(r, i + 4 * j) < n) >= 5:
            add(p, 'b', i)
    res = []
    end = 0
    for o in sorted(blocks):
        kind, refs = blocks[o]
        x = bs_decode(r, o + 4 if kind == 'h' else o)
        if not x or o < end:
            continue
        c = x[1] + (4 if kind == 'h' else 0)
        res.append([o, len(x[0]), c, 'bslz', {'h': kind == 'h', 'refs': tuple(sorted(refs))}])
        end = o + c
    return res


def bs_unpack(rom, e):
    h = e[4].get('h') if len(e) > 4 and isinstance(e[4], dict) else False
    x = bs_decode(rom, e[0] + 4 if h else e[0])
    return (x[0], x[1] + (4 if h else 0)) if x else None


class BSFmt(Fmt):
    """Desert Demolition: адреси блоків у скриптах, коді й списках — блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = bs_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], 'bslz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = bs_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], 'bslz', entry[4]]] if x else []


def detect(rom, platform):
    if platform != 'md':
        return False
    r = bytes(rom)
    return _DEC_VRAM.search(r, 0, 0x100000) is not None or _DEC_RAM.search(r, 0, 0x100000) is not None


def scan_tables(rom, platform):
    return bs_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return bs_unpack(rom, e)


def pack(data, kind, meta):
    s = bs_encode(data)
    if (meta or {}).get('h'):
        if len(data) % 32:
            raise ValueError('Розмір даних має бути кратний 32 байтам (кількість тайлів у заголовку).')
        return struct.pack('>HH', len(data) // 32, 0) + s
    return s


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'bslz': BSFmt}
