# -*- coding: utf-8 -*-
"""Плагін Rozpack. Jaleco: LZSS Brawl Brothers і The Peace Keepers (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Jaleco (Brawl Brothers, The Peace Keepers)'
PLATFORMS = ('snes',)
ORDER = 72
FORMATS = {'jllz': 'Jaleco LZSS (SNES)', 'jlpk': 'Jaleco LZSS (The Peace Keepers)'}


# =====================================================================
#  Brawl Brothers (SNES): [розмір стисненого потоку (u16)] + LZSS Окумури: байт прапорців (молодший
#  біт першим), 1 — байт як є, 0 — 2 байти: позиція в кільці 4 КБ (молодший байт + старші 4 біти
#  другого), довжина = молодші 4 біти + 3. Кільце — нулі, запис з $FEE.
#  Розпаковувач читає потік, доки не вичерпає розмір (і ще одну команду після нього — як в оригіналі).
#  Блоки знаходимо за кодом гри (LDA long розмір / STA $08 / JSL розпаковувач) і за блоками,
#  що щільно прилягають до знайдених (з таблиць даних гри). Лише заміна на місці.
# =====================================================================
_JL_SIG = _re.compile(rb'\xa9\x00\x00\x8f..\x7e\xa9\xed\x0f\xa2..\x9b\xc8\x54\x7e\x7e\xa9\xee\x0f\x8d..', _re.S)


def jl_decode(r, o):
    """(дані, довжина блоку) або None; лише якщо потік точно вкладається в записаний розмір."""
    if o < 0 or o + 2 > len(r):
        return None
    size = r[o] | r[o + 1] << 8
    q = o + 2
    end = q + size
    if size < 4 or end > len(r):
        return None
    ring = bytearray(4096)
    rp = 0xFEE
    out = bytearray()
    fl = 0
    while q < end:
        fl >>= 1
        if not fl & 0x100:
            fl = r[q] | 0xFF00
            q += 1
            if q >= end:
                return None
        if fl & 1:
            b = r[q]
            q += 1
            out.append(b)
            ring[rp] = b
            rp = (rp + 1) & 0xFFF
        else:
            if q + 2 > end:
                return None
            lo, hi = r[q], r[q + 1]
            q += 2
            pos = lo | (hi & 0xF0) << 4
            for k in range((hi & 15) + 3):
                b = ring[(pos + k) & 0xFFF]
                out.append(b)
                ring[rp] = b
                rp = (rp + 1) & 0xFFF
    return bytes(out), end - o


def _jl_encode(data, tie):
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
    INF = 1 << 30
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


def jl_encode(data):
    out = min((_jl_encode(data, t) for t in (False, True)), key=len)
    if len(out) > 0xFFFF:
        raise ValueError('Стиснені дані довші за 65535 байтів.')
    return struct.pack('<H', len(out)) + out


def jl_scan(rom):
    r = bytes(rom)
    m = _JL_SIG.search(r)
    if not m:
        return []
    hdr = snes_copier_header(r)
    # початок розпаковувача: PHB / PHP / PHK / PLB / REP #$30 / PHX / PHY перед сигнатурою
    k = r.rfind(b'\x8b\x08\x4b\xab\xc2\x30\xda\x5a', max(0, m.start() - 16), m.start())
    if k < 0:
        return []
    k -= hdr
    ent = bytes(((k >> 15) | 0x80, 0x80 | (k & 0x7FFF) >> 8, k & 0xFF))[::-1]  # LoROM, банки 80+
    ent2 = bytes((ent[0], ent[1], ent[2] & 0x7F))
    jsl = (b'\x22' + ent, b'\x22' + ent2)

    def off(a):
        if a & 0xFFFF < 0x8000 or (a >> 16) & 0x7F >= 0x7E:
            return None
        o = hdr + ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)
        return o if o < len(r) else None

    iv = {}
    for q in _re.finditer(rb'\xaf(...)(?:\x85\x08|\x8d\x08\x00)', r, _re.S):
        tail = r[q.end():q.end() + 24]
        if not any(j in tail for j in jsl):
            continue
        o = off(int.from_bytes(q.group(1), 'little'))
        if o is None or o in iv:
            continue
        x = jl_decode(r, o)
        if x and x[0]:
            iv[o] = o + x[1]

    def free(o, e):
        return all(e <= a or b <= o for a, b in iv.items())

    def ok(o):
        y = jl_decode(r, o)
        if not y or len(y[0]) < 64 or len(y[0]) % 32 or (o - hdr + y[1] - 1) // 0x8000 != (o - hdr) // 0x8000:
            return None
        return y if free(o, o + y[1]) else None

    # блоки, що щільно прилягають до знайдених (розпаковані тайли — кратні 32 байтам)
    ch = True
    while ch:
        ch = False
        for s in sorted(iv):
            e = iv[s]
            if e not in iv and (e - hdr) // 0x8000 == (s - hdr) // 0x8000:
                y = ok(e)
                if y:
                    iv[e] = e + y[1]
                    ch = True
            lo = max(hdr + ((s - hdr - 1) // 0x8000) * 0x8000, s - 0x8000)
            for o in range(lo, s - 5):
                if (r[o] | r[o + 1] << 8) == s - o - 2 and o not in iv:
                    y = ok(o)
                    if y:
                        iv[o] = s
                        ch = True
                        break
    res = []
    for o in sorted(iv):
        x = jl_decode(r, o)
        res.append([o, len(x[0]), x[1], 'jllz', None])
    return res


class JalecoFmt(Fmt):
    """Адреси блоків — у коді й даних гри (розмір окремо від адреси): лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу й розмір блоку записано в коді та даних гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу й розмір блоку записано в коді та даних гри: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = jl_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'jllz', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  The Peace Keepers (SNES, HiROM): той самий LZSS, але інший розпаковувач (потоковий, кільце в $7E:F000).
#  Списки завантаження в банку розпаковувача: записи по 6 байтів [адреса блоку 3][куди 3], кінець — $FFFF;
#  адреса вказує на [розмір][потік]. Ще один блок задано в коді: LDA #адреса / STA $B4 / LDA #банк /
#  STA $B6 … LDA long (адреса − 2) / STA $BC. Вказівники переписуються, тож блок можна переносити
#  (у межах банку 64 КБ).
# =====================================================================
_PK_SIG = bytes.fromhex('b7b4c88c7612cebc0030d60900ff8db200')
_PK_IMM = _re.compile(rb'\xa9(..)\x85\xb4\xa9(.)\x00\x85\xb6.{0,16}?\xaf(..)(.)\x85\xbc', _re.S)


def pk_scan(rom):
    r = bytes(rom)
    k = r.find(_PK_SIG)
    if k < 0:
        return []
    n = len(r)
    cache = {}

    def ok(p):
        if p not in cache:
            x = jl_decode(r, p) if 0 <= p < n else None
            cache[p] = (len(x[0]), x[1]) if x and len(x[0]) >= 16 and (p & 0xFFFF) + x[1] <= 0x10000 else None
        return cache[p]

    bank = k & ~0xFFFF
    recs = {}
    for i in range(bank, min(n, bank + 0x10000) - 6):     # списки — у банку розпаковувача
        b = r[i + 2]
        if b < 0xC0 or r[i + 5] not in (0x7E, 0x7F):
            continue
        p = ((b & 0x3F) << 16) | r[i] | r[i + 1] << 8
        if ok(p):
            recs[i] = p
    blocks = {}
    for i, p in recs.items():
        if i - 6 in recs or i + 6 in recs or r[i + 6:i + 8] == b'\xff\xff':
            blocks.setdefault(p, []).append(('rec', i))
    for m in _PK_IMM.finditer(r):
        a = m.group(1)[0] | m.group(1)[1] << 8
        b = m.group(2)[0]
        la = m.group(3)[0] | m.group(3)[1] << 8
        if b < 0xC0 or m.group(4)[0] != b or la != a - 2:
            continue
        p = ((b & 0x3F) << 16) | la
        if ok(p):
            blocks.setdefault(p, []).append(('imm', m.start() + 1, m.start() + 6, m.end() - 5))
    # блоки, що перекриваються з іншими, — випадкові збіги
    L = sorted((p, cache[p][1]) for p in blocks)
    bad = set()
    for (a, la), (b, lb) in zip(L, L[1:]):
        if a + la > b:
            bad.add(a if len(blocks[a]) < len(blocks[b]) else b)
    out = []
    for p in sorted(blocks):
        if p in bad:
            continue
        ln, cl = cache[p]
        out.append([p, ln, cl, 'jlpk', {'refs': tuple(blocks[p])}])
    return out


class PKFmt(Fmt):
    """The Peace Keepers: адреси — у списках завантаження й у коді; блок у межах банку 64 КБ."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [x[1] for x in e[4]['refs']]

    def dialog_pointers(self, dlg):
        return [x[1] for x in dlg.entry[4]['refs']]

    def bank_size(self, dlg):
        return 0x10000

    def pack_for(self, rom, e, data):
        return jl_encode(data)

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
        rom = app.rom
        b = 0xC0 | target >> 16
        k = 0
        for x in entry[4]['refs']:
            if x[1] not in ptrs:
                continue
            if x[0] == 'rec':
                rom[x[1]:x[1] + 3] = bytes((target & 0xFF, target >> 8 & 0xFF, b))
            else:
                _t, pa, pb, pl = x
                a = (target + 2) & 0xFFFF
                rom[pa:pa + 2] = bytes((a & 0xFF, a >> 8))
                rom[pb] = b
                rom[pl:pl + 3] = bytes((target & 0xFF, target >> 8 & 0xFF, b))
            k += 1
        return k

    def reprobe(self, app, e):
        x = jl_decode(bytes(app.rom), e[0])
        return [e[0], len(x[0]), x[1], 'jlpk', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = jl_decode(bytes(app.rom), target)
        return [[target, len(x[0]), x[1], 'jlpk', entry[4]]] if x else []



def detect(rom, platform):
    r = bytes(rom)
    return platform == 'snes' and (_JL_SIG.search(r) is not None or r.find(_PK_SIG) >= 0)


def scan_tables(rom, platform):
    return jl_scan(rom) + pk_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return jl_decode(rom, e[0])


def pack(data, kind, meta):
    return jl_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = jl_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'jllz': JalecoFmt, 'jlpk': PKFmt}
