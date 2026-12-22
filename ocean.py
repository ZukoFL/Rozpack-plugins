# -*- coding: utf-8 -*-
"""Плагін Rozpack. Ocean: LZW The Addams Family (Game Boy); LZ Jurassic Park (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Ocean (The Addams Family GB, Jurassic Park SNES)'
PLATFORMS = ('gb', 'snes')
ORDER = 80
FORMATS = {'oclzw': 'Ocean LZW', 'jplz': 'Ocean LZ (Jurassic Park)'}


# =====================================================================
#  LZW: коди старшим бітом уперед, спершу 9 бітів, 10 — коли наступний вільний код стає $1FF
#  (на один раніше), далі ширина не росте. $100 — очищення словника, $101 — кінець. Словник гра
#  тримає в $D000 по 3 байти на код (байт, попередній код), тож довжина потоку обмежена лише кінцем.
#  Розміру в блоці немає. Блоки знаходимо перебором (потік LZW дуже суворий: коди не більші за
#  наступний вільний, обов'язковий код кінця) і лишаємо ті, на адресу яких є слово в ROM
#  (таблиці адрес рівнів у банку 0). Банк гра бере зі змінних, тож блоки замінюються лише на місці,
#  а розмір даних — той самий (після розпакування гра копіює рівно стільки байтів).
# =====================================================================
_OC_SIG = bytes.fromhex('f0f187280fcb13cb1230f7e0f1')
_OC_SIG2 = bytes.fromhex('3e40e0f83e80e0f1')


def oc_decode(r, o, maxo=0x8000):
    q = o
    buf = nb = 0
    n = len(r)

    def code(w):
        nonlocal q, buf, nb
        while nb < w:
            if q >= n:
                raise IndexError
            buf = (buf << 8) | r[q]
            q += 1
            nb += 8
        nb -= w
        v = (buf >> nb) & ((1 << w) - 1)
        buf &= (1 << nb) - 1
        return v

    out = bytearray()
    try:
        while True:
            w = 9
            nxt = 0x102
            dic = {}
            c = code(w)
            if c == 0x101:
                return bytes(out), q - o
            if c == 0x100:
                continue
            if c > 0xFF:
                return None
            out.append(c)
            prev = bytes((c,))
            while True:
                c = code(w)
                if c == 0x100:
                    break
                if c == 0x101:
                    return bytes(out), q - o
                if c < 0x100:
                    s = bytes((c,))
                elif c < nxt:
                    s = dic[c]
                elif c == nxt:
                    s = prev + prev[:1]
                else:
                    return None
                out += s
                dic[nxt] = prev + s[:1]
                nxt += 1
                if nxt == 0x1FF:
                    w = 10
                prev = s
                if len(out) > maxo:
                    return None
    except (IndexError, KeyError):
        return None


def _oc_bits(codes):
    out = bytearray()
    acc = nb = 0
    for c, w in codes:
        acc = (acc << w) | c
        nb += w
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    if nb:
        out.append((acc << (8 - nb)) & 0xFF)
    return bytes(out)


def oc_encode(data):
    """Жадібний LZW, як у грі. Словник очищуємо, щоб він не виходив за $DFFF (код $554),
    або раніше, якщо так коротше."""
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    best = None
    for clr in range(0x200, 0x555, 0x10):
        b = _oc_bits(_oc_fix(d, clr))
        x = oc_decode(b + b'\x00\x00', 0)
        if x and x[0] == d and (best is None or len(b) < len(best)):
            best = b
    if best is None:
        raise ValueError('Не вдалося стиснути дані.')
    return best


def _oc_fix(d, clr):
    """Жадібний LZW із шириною кодів, як її рахує розпаковувач: він додає запис, лише прочитавши
    наступний код, тож ширина росте на один код пізніше, ніж у звичайного пакувальника."""
    codes = []
    i = 0
    n = len(d)
    while True:
        dic = {bytes((k,)): k for k in range(256)}
        nxt = 0x102
        k = 0                                   # кодів після очищення

        def width():
            return 10 if 0x102 + max(0, k - 1) >= 0x1FF else 9
        cur = d[i:i + 1]
        i += 1
        while True:
            while i < n and cur + d[i:i + 1] in dic:
                cur += d[i:i + 1]
                i += 1
            codes.append((dic[cur], width()))
            k += 1
            if i >= n:
                codes.append((0x101, width()))
                return codes
            if nxt < 0x400:                     # коди від $400 у 10 біт не влазять — записи є, але ними не користуємося
                dic[cur + d[i:i + 1]] = nxt
            nxt += 1
            if nxt >= clr:
                codes.append((0x100, width()))
                break
            cur = d[i:i + 1]
            i += 1


def oc_scan(rom):
    r = bytes(rom)
    if r.find(_OC_SIG, 0, 0x4000) < 0 or r.find(_OC_SIG2, 0, 0x4000) < 0:
        return []
    words = set()
    for i in range(len(r) - 1):
        words.add(r[i] | r[i + 1] << 8)
    res = []
    end = 0
    for o in range(len(r) - 2):
        if o < end:
            continue
        a = o if o < 0x4000 else 0x4000 + o % 0x4000
        if a not in words or r[o] & 0x80:          # перший 9-бітний код < $100 — старший біт 0
            continue
        x = oc_decode(r, o, 0x4000)
        if not x or len(x[0]) < 64 or x[1] >= len(x[0]) or (o & 0x3FFF) + x[1] > 0x4000:
            continue
        res.append([o, len(x[0]), x[1], 'oclzw', {'n': len(x[0])}])
        end = o + x[1]
    return res


class OCFmt(Fmt):
    """Адреси блоків — у таблицях рівнів, банк — у змінних гри: лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Банк і адресу блоку гра бере зі своїх таблиць і змінних, які Rozpack не '
                    'переписує: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = oc_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Jurassic Park (SNES): LZ ($81:B18B) — бітовий потік 16-бітними словами (старший біт першим):
#  0 + 8 біт — байт; 1 0 — копія 2 байтів; 1 1 vvv — копія v+2 (v=1–7); 1 1 000 + 8 біт b — копія b+9
#  (b=0 — кінець); після довжини — 10 біт відстані d (копія з d+1 байтів назад). Графіка в RNC — ядро.
#  Адреси: у коді (LDX #адреса / LDA #банк / … / JSL розпаковувач або обгортку). Решта блоків — лише на місці.
# =====================================================================
_JP_SIG = _re.compile(rb'\x86(.)\x85(.)\x8b\xa9\x7f\x7f\x48\xab\xab\xa9\x00\x80\x80\x1b', _re.S)

def jp_decode(r, p, maxo=0x10000):
    """(дані, кінець) або None. Бітовий потік 16-бітними словами (старший біт першим)."""
    st = [0x8000, p]
    def bit():
        a = st[0]
        c = a >> 15; a = (a << 1) & 0xFFFF
        if a == 0:
            q = st[1]
            w = r[q] | r[q + 1] << 8; st[1] = q + 2
            a = ((w << 1) | 1) & 0xFFFF       # rol: вхідний перенос = 1 (маркер)
            c = w >> 15
        st[0] = a
        return c
    def bits(n):
        v = 0
        for _ in range(n): v = v << 1 | bit()
        return v
    out = bytearray()
    try:
        while True:
            if not bit():
                out.append(bits(8))
            else:
                if not bit():
                    v = 0
                else:
                    v = bits(3)
                    if v == 0:
                        b = bits(8)
                        if b == 0:
                            return bytes(out), st[1]
                        v = b + 7
                d = bits(10)
                s = len(out) - d - 1
                if s < 0: return None
                for k in range(v + 2): out.append(out[s + k])
            if len(out) > maxo: return None
    except IndexError:
        return None


def jp_encode(data):
    d = bytes(data); n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    head = {}; best = [None] * n; b2 = [None] * n
    last2 = {}
    for i in range(n):
        if i + 2 <= n:
            k2 = d[i:i + 2]
            j = last2.get(k2)
            if j is not None and i - j <= 1024: b2[i] = i - j
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = head.get(key)
            if lst:
                bl = 0; bj = 0; lim = min(264, n - i); cnt = 0
                for j in reversed(lst):
                    if i - j > 1024: break
                    cnt += 1
                    if cnt > 256: break
                    if bl and (bl >= lim or d[j + bl] != d[i + bl]): continue
                    L = 3
                    while L < lim and d[j + L] == d[i + L]: L += 1
                    if L > bl:
                        bl, bj = L, j
                        if L == lim: break
                if bl >= 3: best[i] = (bl, i - bj)
                lst.append(i)
            else:
                head[key] = [i]
        if i + 2 <= n: last2[d[i:i + 2]] = i
    INF = 1 << 60
    cost = [INF] * (n + 1); how = [None] * (n + 1); cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]; h = None
        if b2[i] and i + 2 <= n:
            v = 12 + cost[i + 2]
            if v < c: c, h = v, (2, b2[i])
        if best[i]:
            L0, dist = best[i]
            for L in (range(3, L0 + 1) if L0 <= 40 else list(range(3, 41)) + [L0]):
                v = (15 if L <= 9 else 23) + cost[i + L]
                if v < c: c, h = v, (L, dist)
        cost[i] = c; how[i] = h
    bits = []
    def put(v, k):
        for s in range(k - 1, -1, -1): bits.append(v >> s & 1)
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            put(0, 1); put(d[i], 8); i += 1; continue
        L, dist = h
        put(1, 1)
        if L == 2: put(0, 1)
        elif L <= 9: put(1, 1); put(L - 2, 3)
        else: put(1, 1); put(0, 3); put(L - 9, 8)
        put(dist - 1, 10)
        i += L
    put(1, 1); put(1, 1); put(0, 3); put(0, 8)
    while len(bits) % 16: bits.append(0)
    out = bytearray()
    for k in range(0, len(bits), 16):
        w = 0
        for b in bits[k:k + 16]: w = w << 1 | b
        out += bytes((w & 255, w >> 8))
    return bytes(out)



def _jp_addr(p):
    return 0x800000 | ((p >> 15) << 16) | 0x8000 | (p & 0x7FFF)


def jp_scan(rom):
    r = bytes(rom)
    m = _JP_SIG.search(r, 0, min(len(r), 0x80000))
    if not m:
        return []
    hdr = snes_copier_header(r)
    tg = {_jp_addr(m.start() - hdr)}
    for w in _re.finditer(rb'\x5a\xa0..\x22(...)', r[:0x80000], _re.S):     # обгортки: PHY / LDY # / JSL
        if int.from_bytes(w.group(1), 'little') in tg:
            tg.add(_jp_addr(w.start() - hdr))
    cache = {}

    def dec(o):
        if o not in cache:
            x = jp_decode(r, o) if 0 <= o < len(r) - 2 else None
            cache[o] = x if x and len(x[0]) >= 16 else None
        return cache[o]
    refs = {}
    for c in _re.finditer(rb'(?:\xa2(..)\xa9(.)\x00|\xa9(.)\x00\xa2(..))((?:\xa0..)?)[\x22\x5c](...)', r, _re.S):
        if int.from_bytes(c.group(6), 'little') not in tg:
            continue
        if c.group(1):
            lo, b, lp, bp = c.group(1), c.group(2)[0], c.start() + 1, c.start() + 4
        else:
            lo, b, lp, bp = c.group(4), c.group(3)[0], c.start() + 4, c.start() + 1
        a = lo[0] | lo[1] << 8
        if a < 0x8000:
            continue
        o = ((b & 0x7F) << 15 | (a & 0x7FFF)) + hdr
        if dec(o):
            refs.setdefault(o, []).append((lp, bp))
    # перебір: потік суворий (відстань не за початок виводу, обов'язковий код кінця)
    found = {}
    n = len(r)
    try:
        rnc = [(e[0], e[0] + e[2]) for e in rnc_scan(r)]
    except Exception:
        rnc = []
    # перебираємо лише «щільні» ділянки (стиснені дані мають високу ентропію), поза блоками RNC
    dense = bytearray(n // 0x400 + 2)
    for w in range(0, n, 0x400):
        if len(set(r[w:w + 0x400])) >= 160:
            dense[w // 0x400] = 1
    for a, b in rnc:
        for w in range(a // 0x400 + 1, b // 0x400):
            dense[w] = 0
    p = hdr
    while p < n - 4:
        if not (dense[p // 0x400] or dense[p // 0x400 - 1] if p >= 0x400 else dense[0]):
            p = (p // 0x400 + 1) * 0x400
            continue
        if r[p] == r[p + 1] == r[p + 2] == r[p + 3]:
            p += 1
            continue
        x = jp_decode(r, p)
        if x and len(x[0]) >= 128 and 16 <= x[1] - p < len(x[0]) and len(x[0]) <= 12 * (x[1] - p):
            found[p] = x
            p = x[1]
        else:
            p += 1
    S = sorted(found)
    keep = set(o for o in refs)
    def _nxt(e):                                # наступний блок: одразу або після нульового доповнення
        q = e
        while q < n:
            if q in found and q - e <= 3 or q in found and not any(r[e:q]):
                return q
            if q - e > 3 and r[q - 1]:
                return None
            q += 1
        return None
    for a in S:                                  # блоки, що йдуть щільно один за одним
        b = _nxt(found[a][1])
        if b is not None:
            keep.add(a)
            keep.add(b)
    acc = set(refs)
    todo = list(acc)
    while todo:
        o = todo.pop()
        b = _nxt((found.get(o) or dec(o))[1])
        if b is not None and b not in acc:
            acc.add(b)
            todo.append(b)
    keep |= acc
    res = []
    taken = list(rnc)
    # спершу блоки з адресою в коді (вони точно справжні), далі решта — без перекриттів
    for o in sorted(keep, key=lambda o: (o not in refs, o)):
        x = found.get(o) or dec(o)
        if not x or any(a < x[1] and o < b for a, b in taken):
            continue
        res.append([o, len(x[0]), x[1] - o, 'jplz', {'refs': tuple(refs.get(o, ()))}])
        taken.append((o, x[1]))
    return sorted(res)


class JPFmt(Fmt):
    """Jurassic Park: блоки з адресою в коді можна переносити (у межах 32-КБ банку); решту — лише на місці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [lp for lp, _bp in self._refs(e)]

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return jp_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x8000 | (o & 0x7FFF)
        n = 0
        for lp, bp in self._refs(entry):
            if lp in ptrs:
                app.rom[lp] = a & 0xFF
                app.rom[lp + 1] = a >> 8
                app.rom[bp] = (app.rom[bp] & 0x80) | (o >> 15)
                n += 1
        return n

    def reprobe(self, app, e):
        x = jp_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1] - e[0], 'jplz', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = jp_decode(app.rom, target)
        return [[target, len(x[0]), x[1] - target, 'jplz', entry[4]]] if x else []



def detect(rom, platform):
    r = bytes(rom)
    if platform == 'snes':
        return _JP_SIG.search(r, 0, min(len(r), 0x80000)) is not None
    return platform == 'gb' and r.find(_OC_SIG, 0, 0x4000) >= 0 and r.find(_OC_SIG2, 0, 0x4000) >= 0


def scan_tables(rom, platform):
    if platform == 'snes':
        return jp_scan(rom)
    return oc_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'jplz':
        x = jp_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    return oc_decode(rom, e[0])


def pack(data, kind, meta):
    data = bytes(data)
    if kind == 'jplz':
        return jp_encode(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (гра копіює після розпакування рівно стільки).' % n)
    return oc_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'oclzw': OCFmt, 'jplz': JPFmt}
