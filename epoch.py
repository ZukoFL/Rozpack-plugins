# -*- coding: utf-8 -*-
"""Плагін Rozpack. Epoch: LZSS The Amazing Spider-Man: Lethal Foes (SNES); бітовий LZ Donald Duck no Mahou no Boushi (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Epoch (Spider-Man: Lethal Foes, Donald Duck no Mahou no Boushi)'
PLATFORMS = ('snes',)
ORDER = 72
FORMATS = {'eplz': 'Epoch LZSS (SNES)', 'epdd': 'Epoch, бітовий LZ (Donald Duck no Mahou no Boushi)'}


# =====================================================================
#  The Amazing Spider-Man: Lethal Foes (SNES, HiROM): [розмір розпакованого (u16)] + LZSS Окумури:
#  байт прапорців (молодший біт першим), 1 — байт як є, 0 — 2 байти: позиція в кільці 4 КБ
#  (молодший байт + старші 4 біти другого), довжина = молодші 4 біти + 3. Кільце $7E3000:
#  $FEE нулів, запис з $FEE (останні 18 байтів кільця не очищаються — на них не посилаємось).
#  Розпаковувач викликається через таблицю переходів (JMP у банку $C0). Тайли рівнів: таблиця
#  довгих адрес описів рівнів (LDA $таблиця+2,X / STA $02 / … / LDA $таблиця,X / STA $12), у описі
#  перша довга адреса — стиснені тайли. Лише заміна на місці.
# =====================================================================
_EP_SIG = _re.compile(rb'\xa0\xee\x0f\xa2\x00\x00\xa9\x00\x9f(..)\x7e\xe8\x88\xd0\xf8', _re.S)


def ep_decode(r, o):
    """(дані, довжина блоку) або None; посилання на неочищені клітинки кільця не допускаються."""
    if o < 0 or o + 3 > len(r):
        return None
    n = r[o] | r[o + 1] << 8
    if not n:
        return None
    q = o + 2
    ring = bytearray(4096)
    known = bytearray(b'\x01' * 0xFEE + b'\x00' * 0x12)
    rp = 0xFEE
    out = bytearray()
    flags = 0
    try:
        while len(out) < n:
            flags >>= 1
            if not flags & 0x100:
                flags = r[q] | 0xFF00
                q += 1
            if flags & 1:
                b = r[q]
                q += 1
                out.append(b)
                ring[rp] = b
                known[rp] = 1
                rp = (rp + 1) & 0xFFF
            else:
                lo, hi = r[q], r[q + 1]
                q += 2
                p = lo | (hi & 0xF0) << 4
                for k in range((hi & 15) + 3):
                    if len(out) >= n:
                        break
                    s = (p + k) & 0xFFF
                    if not known[s]:
                        return None
                    b = ring[s]
                    out.append(b)
                    ring[rp] = b
                    known[rp] = 1
                    rp = (rp + 1) & 0xFFF
    except IndexError:
        return None
    return bytes(out), q - o


def _ep_encode(data, tie):
    """Копії беруть уже розпаковані дані або нулі початкового кільця."""
    data = bytes(data)
    n = len(data)
    N = 0x1000
    K = 0xFEE                                   # нулі початкового кільця (позиції 0…$FED) — «до» даних
    Z = bytes(K) + data
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for j in range(K + n):
        if j + 3 > K + n:
            break
        key = Z[j:j + 3]
        lst = heads.get(key)
        if lst is None:
            lst = heads[key] = []
        i = j - K
        if i >= 0 and lst:
            lim = min(18, n - i)
            for s_ in reversed(lst):
                if j - s_ > N - 18:
                    break
                L = 3
                while L < lim and Z[s_ + L] == Z[j + L]:
                    L += 1
                if L > bl[i]:
                    bl[i], bd[i] = L, j - s_
                    if L == lim:
                        break
        lst.append(j)
        if len(lst) > 4096:
            del lst[:2048]
    # точний розбір: стан — скільки команд уже в поточній групі прапорців (байт прапорців — на 0-й)
    cost = [[0] * 8 for _ in range(n + 1)]
    how = [[1] * 8 for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        ci = cost[i]
        hi_ = how[i]
        b = bl[i]
        for k in range(8):
            k1 = (k + 1) & 7
            base = 1 if k == 0 else 0
            c = base + 1 + cost[i + 1][k1]
            h = 1
            for L in range(3, b + 1):
                v = base + 2 + cost[i + L][k1]
                if v < c or (tie and v == c):
                    c, h = v, L
            ci[k] = c
            hi_[k] = h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i][b]
            if L == 1:
                f |= 1 << b
                out.append(data[i])
            else:
                pos = (0xFEE + i - bd[i]) & (N - 1)
                out += bytes((pos & 0xFF, ((pos >> 4) & 0xF0) | (L - 3)))
            i += L
        out[fpos] = f
    return bytes(out)


def ep_encode(data):
    if not 0 < len(data) <= 0xFFFF:
        raise ValueError('Розмір розпакованих даних має бути від 1 до 65535 байтів.')
    out = min((_ep_encode(data, t) for t in (False, True)), key=len)
    return struct.pack('<H', len(data)) + out


def ep_scan(rom):
    r = bytes(rom)
    if not _EP_SIG.search(r):
        return []
    hdr = snes_copier_header(r)

    def off(a):
        b = (a >> 16) & 0xFF
        if b in (0x7E, 0x7F) or (b & 0x7F < 0x40 and a & 0xFFFF < 0x8000):
            return None
        o = hdr + (b & 0x3F) * 0x10000 + (a & 0xFFFF)
        return o if o < len(r) else None

    found = {}
    for m in _re.finditer(rb'\xbf(..)(.)\x85\x02\x85\x14\xc2\x20\xbf(..)(.)\x85\x12', r, _re.S):
        a1 = int.from_bytes(m.group(1), 'little') | m.group(2)[0] << 16
        a0 = int.from_bytes(m.group(3), 'little') | m.group(4)[0] << 16
        if a1 != a0 + 2:
            continue
        t = off(a0)
        if t is None:
            continue
        for i in range(64):
            q = t + 4 * i
            if q + 4 > len(r):
                break
            ptr = r[q] | r[q + 1] << 8
            bk = r[q + 2]
            if not bk and not ptr:
                continue                          # порожній запис
            d = off(ptr | bk << 16)
            if d is None or d + 4 > len(r):
                break
            o = off((r[d] | r[d + 1] << 8) | r[d + 2] << 16)
            if o is None:
                break
            x = ep_decode(r, o)
            if not x or len(x[0]) < 64:
                break
            found[o] = [o, len(x[0]), x[1], 'eplz', None]
    res = []
    last = 0
    for o in sorted(found):
        if o >= last:
            res.append(found[o])
            last = o + found[o][2]
    return res


class EpochFmt(Fmt):
    """Адреси блоків — у описах рівнів: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу блоку записано в описі рівня.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в описі рівня: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = ep_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'eplz', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Donald Duck no Mahou no Boushi (SNES, HiROM). Розпаковувач $C01F29 (банк джерела — в A, адреси
#  джерела й призначення — у стеку). Потік: байти прапорців (старший біт першим; 1 — байт як є,
#  0 — копія), байти як є і 16-бітні слова (молодший байт першим) з кодами копій ідуть упереміш —
#  у тому порядку, в якому їх читає гра; біти в словах — від старшого, гра завжди тримає 16 бітів
#  наперед. Копія: довжина (2–255 байтів) — код Еліаса-гамма (N−1), далі відстань (1–4096) —
#  префіксний код. Кінець — довжина 255.
#  Адреси блоків: скрипти [$10][адреса 3][VRAM][розмір], записи [адреса 3][VRAM][розмір][$7E8000],
#  таблиці 3-байтових адрес, безпосередні значення перед JSL $C01F29; блоки йдуть впритул.
# =====================================================================
_DD_SIG = bytes.fromhex('e23085d7a97e85d4c2216885c7fa6885d26885d5daa5c7488b4bab64cb64cda220200620')
_DD_DCODE = ((0, 1), (2, 1), (4, 2), (8, 3), (16, 4), (32, 5), (64, 6), (128, 7), (256, 8), (512, 9),
             (1024, 10), (2048, 11))          # (початок діапазону відстаней−1, бітів після префікса)
_DD_DPFX = {0: (0b00000, 5), 2: (0b00001, 5), 4: (0b00010, 5), 8: (0b00011, 5), 16: (0b0010, 4),
            32: (0b0011, 4), 64: (0b010, 3), 128: (0b011, 3), 256: (0b100, 3), 512: (0b101, 3),
            1024: (0b110, 3), 2048: (0b111, 3)}


def dd_decode(r, p, maxout=0x10000):
    n = len(r)
    st = [p, 0, 0, 0]                  # позиція, вікно, наступне слово, бітів у ньому

    def take(k):
        w = (st[1] << k) & 0xFFFF
        cb = st[3]
        if cb >= k:
            cb -= k
            w |= (st[2] >> cb) & ((1 << k) - 1)
        else:
            d = k - cb
            w |= ((st[2] & ((1 << cb) - 1)) << d) & 0xFFFF
            q = st[0]
            if q + 2 > n:
                raise IndexError
            st[2] = r[q] | r[q + 1] << 8
            st[0] = q + 2
            cb = 16 - d
            w |= (st[2] >> cb) & ((1 << d) - 1)
        st[1] = w
        st[3] = cb
    try:
        take(16)
        out = bytearray()
        fl = fc = 0
        while True:
            if not fc:
                fl = r[st[0]]
                st[0] += 1
                fc = 8
            fc -= 1
            fl <<= 1
            if fl & 0x100:
                out.append(r[st[0]])
                st[0] += 1
                if len(out) > maxout:
                    return None
                continue
            w = st[1]
            if w & 0x8000:
                L = 1
            else:
                y = w >> 9
                if not y:
                    L = 0x80 | (w >> 2)
                    if L == 0xFF:
                        break
                    take(13)
                elif y >= 32:
                    L = 2 + (y >> 4 & 1)
                    take(2)
                elif y >= 16:
                    L = 4 + (y >> 2 & 3)
                    take(4)
                elif y >= 8:
                    L = 8 + (y & 7)
                    take(6)
                elif y >= 4:
                    L = w >> 7
                    take(8)
                elif y >= 2:
                    L = w >> 5
                    take(10)
                else:
                    L = w >> 3
                    take(12)
            w = st[1]
            a1 = (w << 1) & 0xFFFF
            if a1 >= 0x6000:
                y = a1 >> 13
                dist = ((w & 0xFFF) | 0x1000) >> (8 - y)
                k = 8 + y
            else:
                y = (w >> 6) & 0xFF
                k = (7, 7, 8, 9, 9, 9, 10, 10, 10, 10, 10, 10)[y >> 4]
                if y < 32:
                    dist = y >> 3
                elif y < 48:
                    dist = 4 + ((y - 32) >> 2)
                elif y < 64:
                    dist = 8 + ((y - 48) >> 1)
                elif y < 96:
                    dist = 16 + ((y - 64) >> 1)
                elif y < 128:
                    dist = 32 + (y - 96)
                else:
                    dist = 64 + (y - 128)
            take(k)
            s0 = len(out) - dist - 1
            if s0 < 0:
                return None
            for i in range(L + 1):
                out.append(out[s0 + i])
            if len(out) > maxout:
                return None
        # останнє слово могло бути прочитане лише «наперед» — до блоку не належить
        return bytes(out), st[0] - p - 2 * ((st[3] + 2) // 16)
    except IndexError:
        return None


def _dd_lcode(L):
    if L >= 128:
        return L & 0x7F, 14
    k = L.bit_length() - 1
    return L, 2 * k + 1


def _dd_dcode(d):
    for base, nb in reversed(_DD_DCODE):
        if d >= base:
            pf, pl = _DD_DPFX[base]
            return (pf << nb) | (d - base), pl + nb
    raise ValueError(d)


def dd_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    LC = [0, 0] + [_dd_lcode(l - 1)[1] for l in range(2, 256)]
    DC = [_dd_dcode(x)[1] for x in range(4096)]
    # кандидати копій для кожної позиції: (довжина, відстань) — найближча відстань для кожної довжини
    cands = [None] * n
    head3 = {}
    prev = [-1] * n
    last2 = {}
    for i in range(n):
        res = []
        maxl = min(255, n - i)
        if maxl >= 2:
            k2 = d[i:i + 2]
            j = last2.get(k2, -1)
            bl = 0
            if j >= 0 and i - j <= 4096:
                l = 2
                while l < maxl and d[j + l] == d[i + l]:
                    l += 1
                res.append((l, i - j))
                bl = l
            if maxl >= 3 and bl < maxl:
                j = head3.get(d[i:i + 3], -1)
                tries = 2048
                while j >= 0 and i - j <= 4096 and tries:
                    tries -= 1
                    if d[j + bl] == d[i + bl] if bl < maxl else False:
                        l = 0
                        while l < maxl and d[j + l] == d[i + l]:
                            l += 1
                        if l > bl:
                            res.append((l, i - j))
                            bl = l
                            if l == maxl:
                                break
                    j = prev[j]
        cands[i] = res
        if i + 2 < n:
            k3 = d[i:i + 3]
            prev[i] = head3.get(k3, -1)
            head3[k3] = i
        if i + 1 < n:
            last2[d[i:i + 2]] = i
    INF = 1 << 60
    full = True                        # перебираємо всі довжини
    cost = [INF] * (n + 1)
    cost[n] = 0
    choice = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        best = cost[i + 1] + 9
        ch = 0
        lo = 2
        for l, dist in cands[i]:
            dc = 1 + DC[dist - 1]
            # довжини lo..l з цією відстанню: перевіряємо межі класів довжини й саму l
            ll = l
            while ll >= lo:
                c = dc + LC[ll] + cost[i + ll]
                if c < best:
                    best = c
                    ch = ll << 13 | dist
                if full:
                    ll -= 1
                    continue
                nxt = 1 << ((ll - 1).bit_length() - 1)     # кінець меншого класу довжини
                if nxt >= ll:
                    nxt = ll - 1
                ll = nxt
            lo = l + 1
        cost[i] = best
        choice[i] = ch
    toks = []
    i = 0
    while i < n:
        ch = choice[i]
        if ch:
            l, dist = ch >> 13, ch & 0x1FFF
            toks.append((l, dist))
            i += l
        else:
            toks.append((0, d[i]))
            i += 1
    toks.append((-1, 0))
    # бітовий потік кодів копій
    bits = []
    for L, v in toks:
        if L > 0:
            c, cl = _dd_lcode(L - 1)
            bits += [(c >> (cl - 1 - t)) & 1 for t in range(cl)]
            c, cl = _dd_dcode(v - 1)
            bits += [(c >> (cl - 1 - t)) & 1 for t in range(cl)]
        elif L < 0:
            bits += [0] * 7 + [1] * 7
    bits += [0] * (32 - len(bits) % 16)

    def word(j):
        v = 0
        for b in bits[16 * j:16 * j + 16]:
            v = v << 1 | b
        return bytes((v & 0xFF, v >> 8))
    out = bytearray(word(0))
    W = 1
    C = 0
    fi = 0
    for t, (L, v) in enumerate(toks):
        if fi == 0:
            f = 0
            for u, (L2, _v2) in enumerate(toks[t:t + 8]):
                if L2 == 0:
                    f |= 0x80 >> u
            out.append(f)
        fi = (fi + 1) & 7
        if L == 0:
            out.append(v)
            continue
        if L < 0:
            break
        lc = _dd_lcode(L - 1)[1]
        dc = _dd_dcode(v - 1)[1]
        for k in ((lc - 1, dc + 1) if lc > 1 else (dc + 1,)):
            if not k:
                continue
            C += k
            while C + 16 > 16 * W:
                out += word(W)
                W += 1
    return bytes(out)


def dd_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_DD_SIG, 0, min(len(b), 0x10000)) < 0:
        return []
    n = len(b)
    cache = {}

    def D(o):
        if o not in cache:
            x = dd_decode(b, o) if 0 <= o < n - 4 else None
            cache[o] = x if x and len(x[0]) >= 64 else None
        return cache[o]

    def P(q):
        return (b[q + 2] & 0x3F) << 16 | b[q + 1] << 8 | b[q]
    refs = {}
    imm = {}
    for m in _re.finditer(rb'(?=\x10(..[\xc0-\xff])(..)(..))', b, _re.S):        # скрипти
        o = P(m.start() + 1)
        sz = m.group(3)[0] | m.group(3)[1] << 8
        if o < n and sz:
            x = D(o)
            if x and (len(x[0]) == sz or (not len(x[0]) % 32 and len(x[0]) < sz <= len(x[0]) + 0x1000)):
                refs.setdefault(o, set()).add(m.start() + 1)
    for m in _re.finditer(rb'(?=(..[\xc0-\xff])..(..)..\x7e)', b, _re.S):          # записи
        o = P(m.start())
        sz = m.group(2)[0] | m.group(2)[1] << 8
        if o < n and sz:
            x = D(o)
            if x and len(x[0]) == sz:
                refs.setdefault(o, set()).add(m.start())
    for m in _re.finditer(rb'\x22\x29\x1f\xc0', b):                               # LDX/LDY #, LDA #банк
        k = m.start()
        s0 = max(0, k - 24)
        w = b[s0:k]
        bp = [s0 + mm.start() for mm in _re.finditer(rb'(?=\xa9[\xc0-\xff])', w)]
        if not bp:
            continue
        bk = b[bp[-1] + 1]
        cands = []
        for mm in _re.finditer(rb'(?=[\xa2\xa0](..))', w, _re.S):
            o = (bk & 0x3F) << 16 | mm.group(1)[1] << 8 | mm.group(1)[0]
            if D(o):
                cands.append((o, s0 + mm.start() + 1))
        if len(cands) == 1:
            o, q = cands[0]
            imm.setdefault(o, set()).add((q, bp[-1] + 1))
    for st in range(3):                                                            # таблиці адрес
        j = st
        run = []
        while j < n - 3:
            ok = b[j + 2] >= 0xC0 and P(j) < n
            if ok:
                run.append(j)
            if not ok or j + 3 >= n - 3:
                if len(run) >= 3:
                    dec_ok = [q for q in run if D(P(q))]
                    iv = sorted(set((P(q), P(q) + D(P(q))[1]) for q in dec_ok))
                    disj = all(a[1] <= c[0] + 2 for a, c in zip(iv, iv[1:]))
                    if len(dec_ok) == len(run) and len(run) >= 4 and disj:
                        good = run
                    else:
                        good = [q for q in dec_ok if not len(D(P(q))[0]) % 32]
                    if len(good) >= 3:
                        for q in good:
                            refs.setdefault(P(q), set()).add(q)
                run = []
            j += 3
    known = set(refs) | set(imm)
    blocks = set(known)
    todo = sorted(blocks)
    while todo:                                                                    # блоки впритул
        o = todo.pop()
        e = o + D(o)[1]
        for g in (e, e + 1, e + 2):
            if g in blocks:
                break
            x = D(g)
            if x and len(x[0]) >= 256 and not len(x[0]) % 16:
                blocks.add(g)
                todo.append(g)
                break
    res = []
    for o in sorted(blocks):
        x = D(o)
        res.append([hdr + o, len(x[0]), x[1], 'epdd',
                    {'n': len(x[0]), 'refs': tuple(sorted(hdr + q for q in refs.get(o, ()))),
                     'imm': tuple(sorted((hdr + q, hdr + c) for q, c in imm.get(o, ()))), 'known': o in known}])
    # перекриття: лишаємо блоки з посиланнями
    out = []
    for e in res:
        if out and out[-1][0] + out[-1][2] > e[0]:
            if e[4]['known'] and not out[-1][4]['known']:
                out[-1] = e
            continue
        out.append(e)
    for e in out:
        del e[4]['known']
    return out


class EpochDDFmt(Fmt):
    """Donald Duck: адреси блоків — у скриптах, таблицях і коді; блок без знайденої адреси — лише на місці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        m = self._m(e)
        return list(m.get('refs', ())) + [q for q, _c in m.get('imm', ())]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        m = self._m(entry)
        cnt = 0
        for q in m.get('refs', ()):
            if q in ptrs:
                app.rom[q:q + 3] = bytes((o & 0xFF, o >> 8 & 0xFF, 0xC0 | (o >> 16)))
                cnt += 1
        for q, c in m.get('imm', ()):
            if q in ptrs:
                app.rom[q:q + 2] = bytes((o & 0xFF, o >> 8 & 0xFF))
                app.rom[c] = 0xC0 | (o >> 16)
                cnt += 1
        return cnt

    def reprobe(self, app, e):
        x = dd_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'epdd', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = dd_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._m(entry))
        if target != entry[0]:
            m['refs'] = tuple(q for q in m.get('refs', ()) if q in ptrs)
            m['imm'] = tuple(qc for qc in m.get('imm', ()) if qc[0] in ptrs)
        return [[target, len(x[0]), x[1], 'epdd', m]]


def detect(rom, platform):
    return platform == 'snes' and (_EP_SIG.search(bytes(rom)) is not None or bytes(rom).find(_DD_SIG, 0, 0x10200) >= 0)


def scan_tables(rom, platform):
    return ep_scan(rom) + dd_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'epdd':
        x = dd_decode(rom, e[0])
        return (x[0], max(x[1], e[2])) if x else None
    return ep_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'epdd':
        nn = (meta or {}).get('n')
        if nn is not None and len(data) != nn:
            raise ValueError('Розмір має бути рівно %d байтів (стільки чекає гра).' % nn)
        return dd_encode(data)
    return ep_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'epdd':
        return None
    x = ep_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'eplz': EpochFmt, 'epdd': EpochDDFmt}
