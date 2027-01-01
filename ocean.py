# -*- coding: utf-8 -*-
"""Плагін Rozpack. Ocean: LZW The Addams Family (Game Boy); Хаффман Hook (Game Boy); LZ Jurassic Park (SNES);
тайли Amiga в RNC The Addams Family (Mega Drive); LZ The Addams Family (SNES);
RNC з таблицями банків у Pugsley's Scavenger Hunt (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Ocean (The Addams Family GB, MD і SNES, Pugsley's Scavenger Hunt SNES, Hook GB, Jurassic Park SNES)"
PLATFORMS = ('gb', 'snes', 'md')
ORDER = 80
FORMATS = {'oclzw': 'Ocean LZW', 'jplz': 'Ocean LZ (Jurassic Park)', 'hkhf': 'Ocean Хаффман (Hook, GB)', 'rrrl': 'Ocean RLE (Road Rash, GB)',
           'afpl': 'RNC: тайли Amiga (The Addams Family, MD; показано як тайли MD)',
           'oadl': 'Ocean LZ (The Addams Family, SNES)',
           'pgrn': "RNC (The Addams Family: Pugsley's Scavenger Hunt, SNES)"}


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



# =====================================================================
#  Hook (GB): Хаффман зі спільним деревом у банку 0. Розпаковувач копіюється в WRAM ($DFA0) і ходить деревом
#  через SP: вузол — два слова (для біта 0 і 1); слово з бітом 15 — лист (молодший байт — символ), інакше —
#  зсув до наступного вузла від адреси після прочитаного слова. Біти — від старшого. Розмір даних задає код.
#  Виклик: ld de,джерело / ld bc,розмір−1 / ld hl,ціль / ld a,банк / call $DFA0 (порядок довільний).
# =====================================================================
_HK_DEC = bytes.fromhex('ea0020f308e7dff908d1df')
_HK_TREE = _re.compile(rb'\x31(..)\xcb\x11\x30\x01\xe1\x05\x20\x05', _re.S)


def _hk_root(r):
    p = r.find(_HK_DEC, 0, 0x4000)
    if p < 0:
        return None, None
    m = _HK_TREE.search(r, p, p + 0x40)
    if not m:
        return None, None
    root = int.from_bytes(m[1], 'little')
    call = 0xDFA0 + 0  # адреса копії в WRAM
    return (root if root < 0x4000 else None), call


def hk_codes(r, root):
    codes = {}
    stack = [(root, '')]
    seen = 0
    while stack:
        a, code = stack.pop()
        seen += 1
        if seen > 2000 or len(code) > 24 or a + 4 > 0x4000:
            return None
        for bit in (0, 1):
            e = r[a + 2 * bit] | r[a + 2 * bit + 1] << 8
            sp = a + 2 * bit + 2
            if e & 0x8000:
                codes.setdefault(e & 0xFF, code + str(bit))
            else:
                stack.append(((sp + e) & 0xFFFF, code + str(bit)))
    return codes


def hk_decode(r, o, n, root):
    q = o
    out = bytearray()
    try:
        c = r[q]
        q += 1
        b = 8
        while len(out) < n:
            a = root
            while True:
                bit = c >> 7 & 1
                c = c << 1 & 0xFF
                b -= 1
                if b == 0:
                    c = r[q]
                    q += 1
                    b = 8
                e = r[a + 2 * bit] | r[a + 2 * bit + 1] << 8
                sp = a + 2 * bit + 2
                if e & 0x8000:
                    out.append(e & 0xFF)
                    break
                a = (sp + e) & 0xFFFF
                if a >= 0x4000:
                    return None
    except IndexError:
        return None
    # після восьмого біта гра одразу читає наступний байт, навіть якщо він уже не потрібен
    return bytes(out), q - o - (1 if b == 8 else 0)


def hk_encode(data, codes):
    bits = []
    for v in bytes(data):
        cd = codes.get(v)
        if cd is None:
            raise ValueError('Байт $%02X не має коду в дереві Хаффмана гри — його неможливо закодувати.' % v)
        bits.extend(1 if ch == '1' else 0 for ch in cd)
    # хвіст останнього байта — кодами нуля: деякі виклики гри читають той самий потік далі (нулі)
    z = codes.get(0, '0')
    k = 0
    while len(bits) % 8:
        bits.append(1 if z[k % len(z)] == '1' else 0)
        k += 1
    out = bytearray()
    for k in range(0, len(bits), 8):
        v = 0
        for x in bits[k:k + 8]:
            v = v << 1 | x
        out.append(v)
    return bytes(out)


def _hk_loads(r, p):
    regs = {}
    q = p
    for _ in range(6):
        if q >= 2 and r[q - 2] == 0x3E and 'a' not in regs:
            regs['a'] = (r[q - 1], q - 2)
            q -= 2
            continue
        if q >= 3 and r[q - 3] in (0x11, 0x01, 0x21):
            k = {0x11: 'de', 0x01: 'bc', 0x21: 'hl'}[r[q - 3]]
            if k in regs:
                break
            regs[k] = (r[q - 2] | r[q - 1] << 8, q - 3)
            q -= 3
            continue
        break
    return regs


def hk_scan(rom):
    r = bytes(rom)
    root, call = _hk_root(r)
    if root is None:
        return []
    codes = hk_codes(r, root)
    if not codes:
        return []
    nb = len(r) // 0x4000
    res = {}
    for m in _re.finditer(_re.escape(bytes((0xCD, call & 0xFF, call >> 8))), r):
        g = _hk_loads(r, m.start())
        if not all(k in g for k in ('a', 'de', 'bc')):
            continue
        a, n, bk = g['de'][0], g['bc'][0] + 1, g['a'][0]
        if a < 0x4000:
            o = a
        elif a < 0x8000 and 0 < bk < nb:
            o = bk * 0x4000 + a - 0x4000
        else:
            continue
        x = hk_decode(r, o, n, root)
        if not x:
            continue
        e = res.setdefault(o, [o, n, x[1], 'hkhf', {'n': n, 'root': root, 'codes': codes, 'refs': ()}])
        if e[1] != n:
            e[4]['fixed'] = True
        e[4]['refs'] += ((g['de'][1], g['a'][1]),)
    out = []
    last = 0
    for o in sorted(res):
        if o >= last:
            e = res[o]
            if o < 0x4000:
                e[4]['fixed'] = True
            out.append(e)
            last = o + e[2]
    return out


class HKFmt(Fmt):
    """Блок можна перенести в будь-який банк, 1 і далі: Rozpack перепише адресу й банк у коді.
    Розмір даних задає код гри — дані мають бути тієї самої довжини."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return [] if m.get('fixed') else list(m.get('refs', ()))

    def pointers(self, app, e):
        return [pd for pd, pa in self._refs(e)]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        return 'адреса блока — у банку 0 або блок викликають із різним розміром'

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x80000, '512 КБ (MBC1: гра перемикає лише 32 банки)'

    def post_write(self, app, entry, target, state):
        rom = app.rom
        n = len(rom)
        code = rom[0x148]
        if code < 9 and n > (0x8000 << code):
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            rom.extend(b'\xFF' * (size - n))
            rom[0x148] = c
            x = 0
            for b in rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            rom[0x14D] = x

    def _problem(self, dlg, tgt, n):
        e = dlg.entry
        if tgt == e[0]:
            return None
        if not self._refs(e):
            return 'Цей блок можна замінити лише на тому ж місці: ' + self.in_place_why(dlg) + '.'
        bk = tgt // 0x4000
        if bk == 0 or (tgt + n - 1) // 0x4000 != bk:
            return 'Блок має лежати в одному банку, 1 і далі.'
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt, len(dlg.blob()))
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt, len(blob))
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал. ' % (len(blob) - dlg.entry[2])
                    + ('Вставте блок у вільне місце.' if self._refs(dlg.entry) else 'Перенести його не можна.'))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        pairs = dict(self._refs(entry))
        for pd in ptrs:
            app.rom[pd + 1] = a & 0xFF
            app.rom[pd + 2] = a >> 8
            pa = pairs.get(pd)
            if pa is not None:
                app.rom[pa + 1] = target >> 14
        return len(ptrs)

    def reprobe(self, app, e):
        m = e[4] or {}
        x = hk_decode(app.rom, e[0], m['n'], m['root'])
        return [e[0], m['n'], x[1], 'hkhf', m] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(entry[4] or {})
        x = hk_decode(app.rom, target, m['n'], m['root'])
        return [[target, m['n'], x[1], 'hkhf', m]] if x else []


# =====================================================================
#  Ocean RLE (Road Rash, GB). [розмір слово LE], далі команди: c≥$80 — (c&$7F)+1 байтів як є,
#  c<$80 — наступний байт × (c+1). Розпаковується в $8000. Адреса: LD A,банк / CALL банк / LD HL,адреса /
#  CALL розпаковувач — блок можна переносити.
# =====================================================================
_RR_DEC = bytes.fromhex('2a4f2a471100802acb7f2815e67f3cf52a')


def rr_decode(rom, o, maxn=0x1800):
    try:
        n = rom[o] | rom[o + 1] << 8
        if not 0 < n <= maxn:
            return None
        p = o + 2
        out = bytearray()
        while len(out) < n:
            c = rom[p]
            p += 1
            if c & 0x80:
                k = min((c & 0x7F) + 1, n - len(out))
                out += rom[p:p + k]
                if len(rom[p:p + k]) < k:
                    return None
                p += k
            else:
                k = min(c + 1, n - len(out))
                out += bytes((rom[p],)) * k
                p += 1
        return bytes(out), p - o
    except IndexError:
        return None


def rr_encode(data):
    data = bytes(data)
    n = len(data)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних: 1…65535 байтів.')
    out = bytearray((n & 0xFF, n >> 8))
    lit = bytearray()

    def flush():
        while lit:
            k = min(len(lit), 128)
            out.append(0x80 | (k - 1))
            out.extend(lit[:k])
            del lit[:k]
    i = 0
    while i < n:
        j = i
        while j < n and j - i < 128 and data[j] == data[i]:
            j += 1
        run = j - i
        if run >= 3 or (run == 2 and not lit):
            flush()
            out += bytes((run - 1, data[i]))
            i = j
        else:
            lit.append(data[i])
            i += 1
    flush()
    return bytes(out)


def rr_scan(rom):
    r = bytes(rom)
    d = r.find(_RR_DEC, 0, 0x4000)
    if d < 0:
        return []
    nb = len(r) // 0x4000
    res = {}
    pat = _re.compile(rb'\x3e(.)\xcd..\x21(..)\xcd' + _re.escape(struct.pack('<H', d)), _re.S)
    for m in pat.finditer(r, 0, 0x4000):
        bk = r[m.start(1)]
        a = int.from_bytes(m.group(2), 'little')
        if not (0 < bk < nb and 0x4000 <= a < 0x8000):
            continue
        o = bk * 0x4000 + a - 0x4000
        x = rr_decode(r, o)
        if not x or (o + x[1] - 1) // 0x4000 != bk:
            continue
        ref = (m.start(2) - 1, m.start())
        if o in res:
            res[o][4]['refs'] += (ref,)
        else:
            res[o] = [o, len(x[0]), x[1], 'rrrl', {'refs': (ref,)}]
    return [res[o] for o in sorted(res)]


class RRFmt(HKFmt):
    """Блок можна перенести в будь-який банк, 1 і далі: Rozpack перепише адресу й банк у коді."""

    def reprobe(self, app, e):
        x = rr_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'rrrl', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = rr_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'rrrl', dict(entry[4] or {})]] if x else []


# =====================================================================
#  The Addams Family (Mega Drive): тайлсети — RNC (ядро Rozpack), але всередині тайли Amiga: після
#  заголовка $80 байтів (палітра й параметри) іде графіка шматками по 64 байти — 8 рядків × 4 слова
#  (площини 0–3, по 16 пікселів: старший байт — лівий тайл, молодший — правий). Гра перетворює їх у
#  тайли Mega Drive ($87A9E) і пише у VRAM. Rozpack показує блок уже перетвореним (заголовок і хвіст
#  коротше 64 байтів — як є). Адреси — у коді (LEA адреса,A0 перед розпаковкою) і в таблиці лонгів.
# =====================================================================
_AF_CONV = bytes.fromhex('41f900ff009e23fc4000000000c00004d040')
_AF_CALL = _re.compile(rb'\x41\xf9(....)(\xd1\xc0\x20\x50)?\x43\xf9\x00\xff\x00\x1e\x70\x00\x4e\xb9(....)\xee\x88(?:\x53\x40)?\x4e\xb9(....)', _re.S)


def af_p2c(d, off=0x80):
    d = bytearray(d)
    for b in range(off, len(d) - 63, 64):
        t0 = bytearray(32)
        t1 = bytearray(32)
        for y in range(8):
            w = [d[b + 8 * y + 2 * k] << 8 | d[b + 8 * y + 2 * k + 1] for k in range(4)]
            for t, dst in ((0, t0), (1, t1)):
                for x in range(8):
                    bit = 15 - (8 * t + x)
                    p = ((w[3] >> bit) & 1) << 3 | ((w[2] >> bit) & 1) << 2 | ((w[1] >> bit) & 1) << 1 | ((w[0] >> bit) & 1)
                    dst[4 * y + (x >> 1)] |= p << (4 if not x & 1 else 0)
        d[b:b + 32] = t0
        d[b + 32:b + 64] = t1
    return bytes(d)


def af_c2p(d, off=0x80):
    d = bytearray(d)
    for b in range(off, len(d) - 63, 64):
        w = [[0, 0, 0, 0] for _ in range(8)]
        for t in (0, 1):
            src = d[b + 32 * t:b + 32 * t + 32]
            for y in range(8):
                for x in range(8):
                    p = (src[4 * y + (x >> 1)] >> (4 if not x & 1 else 0)) & 15
                    bit = 15 - (8 * t + x)
                    for k in range(4):
                        if p >> k & 1:
                            w[y][k] |= 1 << bit
        out = bytearray()
        for y in range(8):
            for k in range(4):
                out += w[y][k].to_bytes(2, 'big')
        d[b:b + 64] = out
    return bytes(d)


def af_scan(rom):
    r = bytes(rom)
    k = r.find(_AF_CONV)
    if k < 0:
        return []
    refs = {}
    for m in _AF_CALL.finditer(r):
        if int.from_bytes(m.group(4), 'big') != k:
            continue
        a = int.from_bytes(m.group(1), 'big')
        if m.group(2):                       # таблиця лонгів, номер рівня — індекс
            t = a
            while t + 4 <= len(r):
                o = int.from_bytes(r[t:t + 4], 'big')
                if not (o + 18 <= len(r) and r[o:o + 3] == b'RNC'):
                    break
                refs.setdefault(o, []).append(t)
                t += 4
        elif a + 18 <= len(r) and r[a:a + 3] == b'RNC':
            refs.setdefault(a, []).append(m.start() + 2)
    out = []
    for o in sorted(refs):
        x = rnc_decompress(r, o)
        if x and len(x[0]) > 0x80:
            out.append([o, len(x[0]), x[1], 'afpl', {'refs': tuple(sorted(refs[o])), 'm': r[o + 3]}])
    return out


class AFFmt(Fmt):
    """The Addams Family (MD): тайлсети в RNC; адреси — лонги в коді й таблиці, блок можна переносити."""
    WARN_BIGGER = True
    MD_LIMIT = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        return pack(data, 'afpl', e[4])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                app.rom[p:p + 4] = target.to_bytes(4, 'big')
                k += 1
        return k

    def reprobe(self, app, e):
        x = rnc_decompress(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'afpl', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = rnc_decompress(app.rom, target)
        return [[target, len(x[0]), x[1], 'afpl', entry[4]]] if x else []




# =====================================================================
#  The Addams Family (SNES): той самий LZ, що й у Jurassic Park, але слова бітового потоку — старшим
#  байтом уперед (розпаковувач $80:DB83: A — банк, X — адреса, Y — куди в $7E). Адреси блоків:
#  рівні — банки $82–$92: [16 слів-адрес блоків банку] + блок тайлів з $8020 (банк гра рахує від $8A);
#  таблиця $80:F7B2 по 3 байти [банк][адреса]; код LDA #банк / STA $34 / LDX #адреса / STX $36 [/ $38].
#  Лише заміна на місці; розмір розпакованих даних лишається тим самим.
# =====================================================================
_AD_SIG = bytes.fromhex('865585578ba97e7e48ababa90080801c')
_AD_CODE = _re.compile(rb'\xa9(.)\x85\x34\x64\x35\xa2(..)\x86\x36(?:\xa2(..)\x86\x38)?', _re.S)


def _swap2(b):
    b = bytearray(b)
    b[0:len(b) & ~1:2], b[1:len(b) & ~1:2] = b[1:len(b) & ~1:2], b[0:len(b) & ~1:2]
    return bytes(b)


def ad_decode(r, o, maxo=0x10000):
    x = jp_decode(_swap2(bytes(r[o:o + 0x10000])), 0, maxo)
    return (x[0], x[1]) if x else None


def ad_encode(data):
    return _swap2(jp_encode(data))


def ad_scan(rom):
    r = bytes(rom)
    if r.find(_AD_SIG) < 0:
        return []
    lo = lambda b, a: (b & 0x7F) * 0x8000 + (a & 0x7FFF)
    found = {}

    def add(o):
        if o in found or o + 4 > len(r):
            return
        x = ad_decode(r, o, 0x8000)
        if x and len(x[0]) >= 32:
            found[o] = x
    nb = len(r) >> 15
    for b in range(2, min(nb, 0x14)):
        o = b * 0x8000
        if ad_decode(r, o + 0x20, 0x8000):
            add(o + 0x20)
            for i in range(16):
                w = r[o + 2 * i] | r[o + 2 * i + 1] << 8
                if w >= 0x8020:
                    add(lo(b, w))
    T = 0x77B2
    for i in range(64):
        bk = r[T + 3 * i]
        a = r[T + 3 * i + 1] | r[T + 3 * i + 2] << 8
        if a >= 0x8000 and bk < nb:
            add(lo(bk, a))
    for m in _AD_CODE.finditer(r):
        bk = m.group(1)[0]
        for g in (2, 3):
            if m.group(g):
                a = m.group(g)[0] | m.group(g)[1] << 8
                if a >= 0x8000 and bk < nb:
                    add(lo(bk, a))
    res = []
    end = -1
    for o in sorted(found):
        if o < end:
            continue
        d, cl = found[o]
        res.append([o, len(d), cl, 'oadl', {'n': len(d)}])
        end = o + cl
    return res


class ADFmt(Fmt):
    """The Addams Family (SNES): лише заміна на місці (банк блоків рівня гра рахує сама)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків — у таблицях рівнів, банк гра обчислює сама'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в таблицях рівнів, а банк гра обчислює сама, тож блок можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Блок можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = ad_decode(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'oadl', e[4])

    def reprobe(self, app, e):
        x = ad_decode(app.rom, e[0])
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [e[0], e[1], x[1], 'oadl', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []



# =====================================================================
#  The Addams Family: Pugsley's Scavenger Hunt (SNES): графіка в RNC ProPack (метод 1). Ядро ці блоки
#  знаходить, але не бачить більшості посилань: таблиці на початку банків з записами [банк][адреса lo][hi]
#  по три на рівень (перший — 35-байтовий опис рівня, за яким одразу йде RNC: код бере адресу + $23),
#  і таблицю в $92:8000. PEA-виклики розпаковувача ядро знаходить саме.
#  Блоки переносяться в межах 32-КБ банку; RNC, що йде за описом рівня, переноситься разом з описом
#  (блок починається з опису, Rozpack показує розпаковану графіку).
# =====================================================================
_PG_SIG = bytes.fromhex('bd01801869230048bd008029ff0048')


def _pg_off(b, a):
    return ((b & 0x7F) << 15) | (a & 0x7FFF)


def pg_scan(rom):
    r = bytes(rom)
    if r.find(_PG_SIG) < 0 or snes_copier_header(r) or snes_is_hirom(r):
        return []
    cache = {}

    def dec(o):
        if o not in cache:
            cache[o] = rnc_decompress(r, o) if r[o:o + 3] == b'RNC' else None
        return cache[o]
    tab, fix = {}, {}
    for bk in range(len(r) // 0x8000):
        p = bk * 0x8000
        while p + 3 <= len(r):
            b, a = r[p], r[p + 1] | r[p + 2] << 8
            if not (0x80 <= b < 0x80 + len(r) // 0x8000 and a >= 0x8000):
                break
            o = _pg_off(b, a)
            if dec(o):
                tab.setdefault(o, []).append(p)
            elif o + 0x23 < len(r) and dec(o + 0x23):
                fix.setdefault(o + 0x23, []).append(p)
            else:
                break
            p += 3
    res = []
    for o in sorted(set(tab) | set(fix)):
        x = dec(o)
        m = {'n': len(x[0]), 'm': r[o + 3]}
        if o in fix:                      # опис рівня + RNC — одне ціле: переноситься разом
            m.update(tab=tuple(fix[o]), fix=True, hdr=r[o - 0x23:o].hex())
            res.append([o - 0x23, len(x[0]), x[1] + 0x23, 'pgrn', m])
        if o in tab:
            m = dict(m, tab=tuple(tab[o]), fix=False)
            res.append([o, len(x[0]), x[1], 'pgrn', m])
    return res


def pg_unpack(rom, e):
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
    k = 0x23 if m.get('fix') else 0
    x = rnc_decompress(bytes(rom), e[0] + k)
    return (x[0], x[1] + k) if x else None


class PGFmt(_RNCFmt):
    """Pugsley's Scavenger Hunt: RNC з таблицями [банк][адреса] на початку банків."""
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        core = [] if self._m(e).get('fix') else (_RNCFmt.pointers(self, app, e) or [])
        return sorted(set(core) | {p + 1 for p in self._m(e).get('tab', ())})

    def target_problem(self, dlg, tgt):
        e = dlg.entry
        if tgt != e[0] and not self.pointers(dlg.app, e):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        tabs = {p + 1 for p in self._m(entry).get('tab', ())}
        n = 0
        a = 0x8000 | (target & 0x7FFF)
        for p in ptrs:
            if p in tabs:
                app.rom[p - 1] = 0x80 | (target >> 15)
                app.rom[p] = a & 0xFF
                app.rom[p + 1] = a >> 8
                n += 1
        rest = [p for p in ptrs if p not in tabs]
        if rest:
            n += _RNCFmt.repoint(self, app, entry, target, rest) or 0
        return n

    def pack_for(self, rom, e, data):
        return pack(data, 'pgrn', self._m(e))

    def reprobe(self, app, e):
        x = pg_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], 'pgrn', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = pg_unpack(app.rom, [target, 0, 0, 'pgrn', entry[4]])
        return [[target, len(x[0]), x[1], 'pgrn', entry[4]]] if x else []


def detect(rom, platform):
    r = bytes(rom)
    if platform == 'md':
        return r.find(_AF_CONV) >= 0
    if platform == 'snes':
        return _JP_SIG.search(r, 0, min(len(r), 0x80000)) is not None or r.find(_AD_SIG) >= 0 or r.find(_PG_SIG) >= 0
    return platform == 'gb' and ((r.find(_OC_SIG, 0, 0x4000) >= 0 and r.find(_OC_SIG2, 0, 0x4000) >= 0)
                                 or r.find(_HK_DEC, 0, 0x4000) >= 0 or r.find(_RR_DEC, 0, 0x4000) >= 0)


def scan_tables(rom, platform):
    if platform == 'md':
        return af_scan(rom)
    if platform == 'snes':
        return jp_scan(rom) + ad_scan(rom) + pg_scan(rom)
    return oc_scan(rom) + hk_scan(rom) + rr_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'afpl':
        x = rnc_decompress(bytes(rom), e[0])
        return (af_p2c(x[0]), x[1]) if x else None
    if e[3] == 'rrrl':
        return rr_decode(rom, e[0])
    if e[3] == 'hkhf':
        m = e[4] or {}
        return hk_decode(rom, e[0], m['n'], m['root'])
    if e[3] == 'oadl':
        return ad_decode(rom, e[0])
    if e[3] == 'pgrn':
        return pg_unpack(rom, e)
    if e[3] == 'jplz':
        x = jp_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    return oc_decode(rom, e[0])


def pack(data, kind, meta):
    data = bytes(data)
    if kind == 'afpl':
        raw = af_c2p(data)
        return rnc1_compress(raw) if (meta or {}).get('m') == 1 else rnc_compress(raw)
    if kind == 'jplz':
        return jp_encode(data)
    if kind == 'pgrn':
        n = (meta or {}).get('n')
        if n is not None and len(data) > n:
            raise ValueError('Даних має бути не більше %d байтів: більше не вміститься в буфер гри.' % n)
        z = rnc1_compress(data) if (meta or {}).get('m', 1) == 1 else rnc_compress(data)
        return bytes.fromhex(meta['hdr']) + z if (meta or {}).get('fix') else z
    if kind == 'oadl':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів.' % n)
        return ad_encode(data)
    if kind == 'rrrl':
        return rr_encode(data)
    if kind == 'hkhf':
        m = meta if isinstance(meta, dict) else {}
        if not m.get('codes'):
            raise ValueError('Немає дерева Хаффмана — відкрийте ROM заново.')
        if m.get('n') is not None and len(data) != m['n']:
            raise ValueError('Розмір даних має лишитися %d байтів (його задає код гри).' % m['n'])
        return hk_encode(data, m['codes'])
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (гра копіює після розпакування рівно стільки).' % n)
    return oc_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'oclzw': OCFmt, 'jplz': JPFmt, 'hkhf': HKFmt, 'rrrl': RRFmt, 'afpl': AFFmt, 'oadl': ADFmt, 'pgrn': PGFmt}
