# -*- coding: utf-8 -*-
"""Плагін Rozpack. Nosferatu (SNES, SETA): LZ і RLE слів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Nosferatu (SNES)'
PLATFORMS = ('snes',)
ORDER = 72
FORMATS = {'nslz': 'Nosferatu LZ', 'nsrl': 'Nosferatu RLE слів'}


# =====================================================================
#  Nosferatu (SNES, LoROM). 'nslz': [розмір розпакованого (u16)] + потік. Якщо перший байт потоку
#  має біт 7 — далі просто «розмір» байтів як є. Інакше групи: байт прапорців (старшим бітом уперед),
#  0 — байт як є, 1 — повтор: 2 байти b0 b1, відстань ((b0 >> 4) << 8 | b1) + 1, довжина (b0 & 15) + 3.
#  Розпаковувач (кілька копій у різних банках) викликається як функція C з аргументами в стеку:
#  джерело (3 байти) і куди (3 байти). Посилання: безпосередні значення перед викликом обгортки,
#  яка перераховує адресу (w = банк·256 + старший байт адреси; w += (w & $FF80) − база); записи
#  списків завантаження по 10 байтів [прапорці][джерело 3][куди 3 ($7E/$7F)][VRAM 2][…]
#  (біт $20 прапорців — RLE слів, інакше LZ); таблиця 3-байтових адрес (LDA табл,X / STA $01 …).
#  'nsrl': команди: 0 — кінець; 1…$3F — стільки слів як є; $40…$7F — слово (n & $3F) + 1 раз;
#  $80…$BF — те саме зі збільшенням на 1 після кожного; $C0…$FF — зі зменшенням.
# =====================================================================
_NS_DEC = _re.compile(rb'\x64\x03\xa6\x11\xa4\x0e\x64\x0e', _re.S)
_NS_PRO = b'\x0b\x3b\x38\xe9\x08\x00\x1b\x5b'
_NS_WRAP = _re.compile(rb'\xa5\x07\x29\x80\xff\x38\xe9(..)\x18\x65\x07\x85\x07', _re.S)
_NS_LIST = _re.compile(rb'\x89\x60\xf0.\xbc\x05\x00\x5a\xbc\x03\x00\x5a\xbc\x01\x00\x5a\x89\x20\xd0', _re.S)
_NS_TAB = _re.compile(rb'\xbf(..)(.)\x85\x01\xbf(..)\2\x85\x03', _re.S)


def ns_lz_decode(r, o, maxo=0x10000):
    try:
        n = r[o] | r[o + 1] << 8
        if not n:
            return None
        q = o + 2
        if r[q] & 0x80:
            q += 1
            if q + n > len(r):
                return None
            return bytes(r[q:q + n]), q + n - o
        out = bytearray()
        while len(out) < n:
            f = r[q]
            q += 1
            for _ in range(8):
                if f & 0x80:
                    b0, b1 = r[q], r[q + 1]
                    q += 2
                    s = len(out) - (((b0 >> 4) << 8 | b1) + 1)
                    if s < 0:
                        return None
                    for i in range((b0 & 15) + 3):
                        out.append(out[s + i])
                else:
                    out.append(r[q])
                    q += 1
                f = (f << 1) & 0xFF
                if len(out) >= n:
                    break
        return bytes(out[:n]), q - o
    except IndexError:
        return None


def ns_lz_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір розпакованих даних має бути від 1 до 65535 байтів.')
    # пошук повторів (відстань до 4096, довжина 3…18; останній повтор не виходить за кінець)
    best = [(0, 0)] * n
    heads = {}
    for i in range(n):
        key = d[i:i + 3]
        if len(key) < 3:
            break
        lst = heads.get(key)
        bl = bd = 0
        if lst:
            lim = min(18, n - i)
            c = 0
            for s in reversed(lst):
                if i - s > 4096 or c > 4096:
                    break
                c += 1
                if bl and bl < lim and d[s + bl] != d[i + bl]:
                    continue
                L = 3
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s
                    if L == lim:
                        break
            lst.append(i)
            if len(lst) > 4096:
                del lst[:2048]
        else:
            heads[key] = [i]
        best[i] = (bl, bd)
    # вартість у бітах: байт як є — 9, повтор — 17; перша команда завжди байт як є
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = 1
        bl, bd = best[i]
        if i:
            for L in range(3, bl + 1):
                v = cost[i + L] + 17
                if v <= c:
                    c, h = v, L
        cost[i] = c
        how[i] = h
    body = bytearray()
    i = t = 0
    fpos = 0
    while i < n:
        if not t & 7:
            fpos = len(body)
            body.append(0)
        L = how[i]
        if L == 1:
            body.append(d[i])
            i += 1
        else:
            body[fpos] |= 0x80 >> (t & 7)
            dist = best[i][1] - 1
            body += bytes(((dist >> 8) << 4 | (L - 3), dist & 0xFF))
            i += L
        t += 1
    if len(body) >= n + 1:
        return struct.pack('<H', n) + b'\x80' + d      # як є коротше
    return struct.pack('<H', n) + bytes(body)


def ns_rle_decode(r, o, maxo=0x10000):
    try:
        q = o
        out = bytearray()
        while True:
            c = r[q]
            q += 1
            if not c:
                return (bytes(out), q - o) if out else None
            if c < 0x40:
                if q + 2 * c > len(r):
                    return None
                out += r[q:q + 2 * c]
                q += 2 * c
            else:
                w = r[q] | r[q + 1] << 8
                q += 2
                for _ in range((c & 0x3F) + 1):
                    out += bytes((w & 0xFF, w >> 8))
                    if c >= 0xC0:
                        w = (w - 1) & 0xFFFF
                    elif c >= 0x80:
                        w = (w + 1) & 0xFFFF
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def ns_rle_encode(data):
    d = bytes(data)
    if not d or len(d) & 1:
        raise ValueError('Дані мають складатися зі слів (парна кількість байтів).')
    w = [d[i] | d[i + 1] << 8 for i in range(0, len(d), 2)]
    n = len(w)

    def run(i, step):
        k = 1
        while i + k < n and k < 64 and w[i + k] == (w[i] + step * k) & 0xFFFF:
            k += 1
        return k
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = (INF, None)
        for step, base in ((0, 0x40), (1, 0x80), (-1, 0xC0)):
            k = run(i, step)
            for L in (k,) if k < 2 else range(2, k + 1):
                v = 3 + cost[i + L]
                if v < best[0]:
                    best = (v, (base, L))
        for L in range(1, min(63, n - i) + 1):
            v = 1 + 2 * L + cost[i + L]
            if v < best[0]:
                best = (v, (0, L))
        cost[i], how[i] = best
    out = bytearray()
    i = 0
    while i < n:
        base, L = how[i]
        if base == 0:
            out.append(L)
            for k in range(L):
                out += struct.pack('<H', w[i + k])
        else:
            out.append(base | (L - 1))
            out += struct.pack('<H', w[i])
        i += L
    out.append(0)
    return bytes(out)


def _ns_off(v, hdr):
    if ((v >> 16) & 0x7F) >= 0x7E or (v & 0xFFFF) < 0x8000:
        return None
    return hdr + ((v >> 16) & 0x7F) * 0x8000 + (v & 0x7FFF)


def _ns_tr(w, base):
    return (w + (w & 0xFF80) - base) & 0xFFFF


def _ns_untr(w2, base):
    for w in range(0x10000):
        if _ns_tr(w, base) == w2:
            return w
    return None


def _ns_entries(r):
    """Адреси (LoROM, $80+) входів розпаковувача LZ і обгортки з перерахунком адреси."""
    ents = set()
    for m in _NS_DEC.finditer(r):
        p = r.rfind(_NS_PRO, max(0, m.start() - 0x20), m.start())
        if p < 0:
            continue
        a = 0x800000 | (p // 0x8000) << 16 | 0x8000 | (p & 0x7FFF)
        ents.add(a)
        if p >= 2 and r[p - 2:p] == b'\xc2\x30':
            ents.add(a - 2)
    wraps = {}
    for m in _NS_WRAP.finditer(r):
        base = m.group(1)[0] | m.group(1)[1] << 8
        tail = r[m.end():m.end() + 0x30]
        if not any(b'\x22' + (e & 0xFFFFFF).to_bytes(3, 'little') in tail for e in ents):
            continue
        p = r.rfind(b'\x0b\x3b\x5b', max(0, m.start() - 0x10), m.start())
        if p < 0:
            continue
        wraps[0x800000 | (p // 0x8000) << 16 | 0x8000 | (p & 0x7FFF)] = base
    return ents, wraps


def ns_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r) or not _NS_DEC.search(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    ents, wraps = _ns_entries(b)
    if not ents:
        return []
    blocks = {}                      # зсув → [вид, [посилання]]

    def add(o, kind, ref):
        if o is None or o >= len(b):
            return False
        x = ns_rle_decode(b, o) if kind == 'nsrl' else ns_lz_decode(b, o)
        if not x or len(x[0]) < 16:
            return False
        e = blocks.setdefault(o, [kind, []])
        if e[0] != kind:
            return False
        if ref and ref not in e[1]:
            e[1].append(ref)
        return True
    # 1) безпосередні аргументи викликів (обгортки з перерахунком і самого розпаковувача)
    targets = {a: base for a, base in wraps.items()}
    for a in ents:
        targets.setdefault(a, None)
    for a, base in targets.items():
        call = b'\xc2\x20\x22' + (a & 0xFFFFFF).to_bytes(3, 'little')
        i = b.find(call)
        while i >= 0:
            # A: LDA #банк / PHA / PEA адреса
            if i >= 6 and b[i - 6] == 0xA9 and b[i - 4] == 0x48 and b[i - 3] == 0xF4:
                bk, ad = b[i - 5], b[i - 2] | b[i - 1] << 8
                w = bk << 8 | ad >> 8
                if base is not None:
                    w = _ns_tr(w, base)
                add(_ns_off(w << 8 | (ad & 0xFF), 0), 'nslz', ['a', hdr + i - 5, hdr + i - 2, base])
            # B: PEA (старший байт, банк) / SEP #$20 / LDA #молодший / PHA
            elif i >= 8 and b[i - 8] == 0xF4 and b[i - 5:i - 3] == b'\xe2\x20' and b[i - 3] == 0xA9 and b[i - 1] == 0x48:
                w = b[i - 7] | b[i - 6] << 8
                if base is not None:
                    w = _ns_tr(w, base)
                add(_ns_off(w << 8 | b[i - 2], 0), 'nslz', ['b', hdr + i - 7, hdr + i - 2, base])
            i = b.find(call, i + 1)
    # 2) таблиці 3-байтових адрес (LDA табл,X / STA $01 / LDA табл+2,X / STA $03 … JSL розпаковувач)
    for m in _NS_TAB.finditer(b):
        a1 = m.group(1)[0] | m.group(1)[1] << 8
        a2 = m.group(3)[0] | m.group(3)[1] << 8
        if a2 != a1 + 2:
            continue
        tail = b[m.end():m.end() + 0x20]
        if not any(b'\x22' + (e & 0xFFFFFF).to_bytes(3, 'little') in tail for e in ents):
            continue
        t = _ns_off(m.group(2)[0] << 16 | a1, 0)
        if t is None:
            continue
        for k in range(256):
            p = t + 3 * k
            v = int.from_bytes(b[p:p + 3], 'little')
            if not v:
                continue
            if not add(_ns_off(v, 0), 'nslz', ['p', hdr + p]):
                break
    # 3) списки завантаження по 10 байтів
    if _NS_LIST.search(b):
        def rec(p):
            if p < 0 or p + 10 > len(b):
                return None
            f = b[p]
            if not f & 0x60:
                return 'x' if f and not f & 0x80 else None
            v = int.from_bytes(b[p + 1:p + 4], 'little')
            if b[p + 6] not in (0x7E, 0x7F):
                return None
            o = _ns_off(v, 0)
            if o is None or v >> 16 < 0x80:
                return None
            kind = 'nsrl' if f & 0x20 else 'nslz'
            x = ns_rle_decode(b, o) if kind == 'nsrl' else ns_lz_decode(b, o)
            return (o, kind) if x and len(x[0]) >= 16 else None
        cands = []
        for m in _re.finditer(rb'[\x30\x40\x50\x60\x70\xb0\xc0\xd0\xf0]..[\x80-\xbf]..[\x7e\x7f]', b, _re.S):
            p = m.start()
            x = rec(p)
            if not isinstance(x, tuple):
                continue
            if rec(p - 10) or rec(p + 10) or (p + 10 < len(b) and b[p + 10] == 0):
                cands.append((p, x))
        per = {}
        for p, x in cands:
            per[p >> 15] = per.get(p >> 15, 0) + 1
        for p, (o, kind) in cands:
            if per[p >> 15] >= 20:           # списки зібрано в одному банку
                add(o, kind, ['p', hdr + p + 1])
    res = []
    end = -1
    for o in sorted(blocks):
        kind, refs = blocks[o]
        x = ns_rle_decode(b, o) if kind == 'nsrl' else ns_lz_decode(b, o)
        if o < end:
            continue
        res.append([hdr + o, len(x[0]), x[1], kind, {'refs': refs}])
        end = o + x[1]
    return res


class NosferatuFmt(Fmt):
    """Адреси блоків — у коді, списках завантаження й таблиці: блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return [list(x) for x in m.get('refs', ())]

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x3F0000:
            return ('Блок має лежати в межах 4 МБ ROM (LoROM).', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        o = target - hdr
        a = 0x800000 | (o // 0x8000) << 16 | 0x8000 | (o & 0x7FFF)
        n = 0
        for x in self._refs(entry):
            if x[1] not in ptrs:
                continue
            if x[0] == 'p':
                app.rom[x[1]:x[1] + 3] = a.to_bytes(3, 'little')
            else:
                w = a >> 8 & 0xFFFF
                if x[3] is not None:
                    w = _ns_untr(w, x[3])
                    if w is None:
                        continue
                if x[0] == 'a':                       # банк окремо, слово адреси окремо
                    app.rom[x[1]] = w >> 8
                    app.rom[x[2]:x[2] + 2] = bytes((a & 0xFF, w & 0xFF))
                else:                                 # слово (старший байт, банк), молодший окремо
                    app.rom[x[1]:x[1] + 2] = bytes((w & 0xFF, w >> 8))
                    app.rom[x[2]] = a & 0xFF
            n += 1
        return n

    def reprobe(self, app, e):
        x = ns_rle_decode(app.rom, e[0]) if e[3] == 'nsrl' else ns_lz_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ns_rle_decode(app.rom, target) if entry[3] == 'nsrl' else ns_lz_decode(app.rom, target)
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'snes' and not snes_is_hirom(r) and _NS_DEC.search(r) is not None


def scan_tables(rom, platform):
    return ns_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return ns_rle_decode(rom, e[0]) if e[3] == 'nsrl' else ns_lz_decode(rom, e[0])


def pack(data, kind, meta):
    return ns_rle_encode(data) if kind == 'nsrl' else ns_lz_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ns_rle_decode(rom, off) if kind == 'nsrl' else ns_lz_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'nslz': NosferatuFmt, 'nsrl': NosferatuFmt}
