# -*- coding: utf-8 -*-
"""Плагін Rozpack. Konami: Konami LZ (Contra III, TMNT IV, Castlevania: Dracula X), Konami LZSS на Mega Drive (TMNT: The Hyperstone Heist,
Tiny Toon Adventures), Konami LZ (Contra: Hard Corps), Metal Gear Solid (GBC), LZSS Castlevania Legends і TMNT III (GB),
RLE TMNT: Back from the Sewers (GB),
RLE і LZSS Tiny Toon Adventures: Babs' Big Break (GB), LZSS Yu-Gi-Oh! Dark Duel Stories (GBC), LZ Axelay (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Konami'
PLATFORMS = ('snes', 'md', 'gb')
ORDER = 20
FORMATS = {'kon': 'Konami LZ', 'kon2': 'Konami LZ (ранній)', 'kon3': 'Konami LZ (маска)', 'kmd': 'Konami LZSS (MD)', 'kmd0': 'Konami LZSS (MD, без розміру)', 'kmdg': 'Konami LZSS (MD, архів)', 'kmd2': 'Konami LZ (MD)', 'kmd3': 'Konami LZ (MD, кільце 1 КБ)', 'mgsz': 'Konami LZ (GBC)', 'cvlz': 'Konami LZSS (GB)', 'tmrl': 'Konami RLE (TMNT GB)', 'tbrl': 'Konami RLE (Tiny Toon GB)', 'tblz': 'Konami LZSS (Tiny Toon GB)', 'gmlz': 'Konami LZ (Goemon GBC)', 'kdlz': 'Konami LZSS (Kid Dracula GB)', 'kdrl': 'Konami RLE (Kid Dracula GB)', 'ygoz': 'Konami LZSS (Yu-Gi-Oh! GBC)', 'ksrz': 'Konami LZ (Sunset Riders)', 'kaxl': 'Konami LZ (Axelay)', 'kspk': 'Konami LZ (Sparkster)'}


# =====================================================================
#  SNES: Konami LZ (Contra III). Заголовок — 16-бітна довжина стиснених даних
#  (разом із заголовком). Команди:
#   00–7F  копія з кільцевого буфера 1 КБ: довжина (c>>2)+2, позиція
#          ((c<<8 | наступний байт) − 3DF) & 3FF; буфер на старті заповнено нулями;
#   80–9F  c&1F байтів як є;  A0–BF  (c&1F)+2 пар «00, байт»;
#   C0–DF  байт × ((c&1F)+2);  E0–FF  нулі × ((c&1F)+2).
# =====================================================================
# (Super Castlevania IV — той самий розпаковувач, але потоковий: JMP замість BRL)
_KON_SIG = _re.compile(rb'\xc9\x80\xb0\x03[\x82\x4c]..\xc9\xa0\x90.\xc9\xc0\x90.\xc9\xe0', _re.S)

# ранній варіант (TMNT IV): та сама схема, але FF n — довга серія нулів
_KON2_SIG = _re.compile(rb'\xc9\x80\xb0\x03\x4c..\xc8?\xc9\xa0\x90.\xc9\xe0\xb0.\xc9\xc0\x90.\x48\xb7.\xc8\x84.\x80.\xc9\xff\xd0', _re.S)   # (TMNT: Tournament Fighters — з INY після JMP)

# Castlevania: Dracula X: як ранній варіант (FF n), але біт 15 заголовка — прапорець режиму
# (довжина — 15 бітів), а біт 6 банку у вказівнику — теж прапорець
_KON3_SIG = _re.compile(rb'\xb7.\x10.\xc9\xa0\x90.\xc9\xc0\x90.\xc9\xe0\x90.\x64.\xc9\xff\x90', _re.S)

# Batman Returns: декодер раннього варіанта, але перед ним довжина з заголовка береться як AND #$7FFF,
# а біт 15 іде в прапорець (LDA [dp] / AND #$8000 / ORA dp / STA dp / LDA [dp] / AND #$7FFF / STA dp)
_KON3B_SIG = _re.compile(rb'\xa7.\x29\x00\x80\x05.\x85.\xa7.\x29\xff\x7f\x85', _re.S)

KON_FORMATS = ('kon', 'kon2', 'kon3')

def kon_opts(fmt_):
    """(ff, mask) для формату Konami."""
    return fmt_ in ('kon2', 'kon3'), fmt_ == 'kon3'

# Розпаковувач Dracula X / Animaniacs / Batman & Robin тощо: якщо в заголовку блоку стоїть біт 15,
# гра після розпаковування переставляє байти в кожних 16: вихід[2k] = вхід[k], вихід[2k+1] = вхід[k+8]
# (дві площини окремо → тайл SNES). Rozpack показує вже переставлені дані, а пакує у зворотному порядку.
# Блок, довжина якого не кратна 16, — не тайли (гра читає його іншим шляхом): його не переставляємо.
_KON_IL_SIG = bytes.fromhex('bf08007e990100bf01007e990200bf09007e990300')


def kon_il(rom):
    return bytes(rom[:0x80000]).find(_KON_IL_SIG) >= 0


def kon_il_flag(rom, off):
    return bool(rom[off + 1] & 0x80) and kon_il(rom)


def _kon_il(d):
    o = bytearray(d)
    for b in range(0, len(d) - 15, 16):
        o[b:b + 16:2] = d[b:b + 8]
        o[b + 1:b + 16:2] = d[b + 8:b + 16]
    return bytes(o)


def _kon_deil(d):
    o = bytearray(d)
    for b in range(0, len(d) - 15, 16):
        o[b:b + 8] = d[b:b + 16:2]
        o[b + 8:b + 16] = d[b + 1:b + 16:2]
    return bytes(o)


# Animaniacs: частину блоків гра бере з таблиць 3-байтових вказівників (порожні гнізда — 00 00 00),
# а не із записів, які впізнає основний пошук. Ряд гнізд, де кожне — нуль або вказівник на правильний
# блок, з щонайменше 8 різними вказівниками, — це таблиця.
_KON_TBL_ENGINE = bytes.fromhex('8be220a97e48abc230a5084ab00ea2000024041002e8e8fc')


def kon_slot_tables(rom, known):
    r = bytes(rom)
    if r[:0x80000].find(_KON_TBL_ENGINE) < 0:
        return []
    n = len(r)
    h0 = snes_copier_header(r)
    cache = {}

    def tgt(i):
        b = r[i + 2]
        if r[i + 1] < 0x80 or not b & 0x80:
            return None
        o = h0 + (b & 0x3F) * 0x8000 + (r[i] | r[i + 1] << 8) - 0x8000
        if o not in cache:
            x = kon_probe(r, o, 0x10000, ff=True, mask=True)
            cache[o] = x if x and x[0] >= 16 else None
        return o if cache[o] else None
    found = {}
    pat = _re.compile(rb'(?:\x00\x00\x00|.[\x80-\xff][\x80-\xff]){8,}', _re.S)
    for ph in range(3):
        pos = ph
        while True:
            m = pat.search(r, pos)
            if not m:
                break
            if (m.start() - ph) % 3:
                pos = m.start() + (ph - m.start()) % 3
                continue
            pos = m.end() - (m.end() - ph) % 3
            cur = []
            for i in range(m.start(), m.end() - 2, 3):
                if r[i:i + 3] == b'\0\0\0':
                    continue
                t = tgt(i)
                if t is None:
                    if len(set(cur)) >= 8:
                        for x in cur:
                            found[x] = cache[x]
                    cur = []
                    continue
                cur.append(t)
            if len(set(cur)) >= 8:
                for x in cur:
                    found[x] = cache[x]
    spans = sorted((e[0], e[0] + e[2]) for e in known)
    out = []
    for o in sorted(found):
        if o in {a for a, _b in spans}:
            continue
        e = o + found[o][1]
        if any(a < e and o < b for a, b in spans):
            continue
        spans.append((o, e))
        out.append([o, found[o][0], found[o][1], 'kon3', None])
    return out


def kon_engine_fix(rom, res):
    """Animaniacs-подібний рушій: прибирає хибні блоки, які основний пошук бере з неправильно
    вирівняних записів у списках [00 00]([VRAM (2)][вказівник (3)])…[FF], і зсунуті на байт
    (справжній блок починається на байт раніше, одразу після попереднього, і закінчується там,
    де починається інший відомий)."""
    r = bytes(rom)
    if r[:0x80000].find(_KON_TBL_ENGINE) < 0:
        return res
    n = len(r)
    h0 = snes_copier_header(r)

    def tgt(q):
        if q + 3 > n or r[q + 1] < 0x80 or not r[q + 2] & 0x80:
            return None
        o = h0 + (r[q + 2] & 0x3F) * 0x8000 + (r[q] | r[q + 1] << 8) - 0x8000
        x = kon_probe(r, o, 0x10000, ff=True, mask=True)
        return o if x else None
    spans = []
    good = set()
    for m in _re.finditer(rb'\xff\x00\x00', r):
        q = m.start() + 3
        recs = []
        while q + 5 <= n and r[q] != 0xFF and len(recs) < 32:
            if tgt(q + 2) is None:
                recs = None
                break
            recs.append(q + 2)
            q += 5
        if recs and q < n and r[q] == 0xFF:
            spans.append((m.start() + 3, q))
            good.update(recs)

    def in_list(p):
        return any(a <= p < b for a, b in spans)
    # індекс 3-байтових вказівників (банк із бітом 7) — один прохід замість пошуку для кожного блоку
    idx = {}
    if spans:
        for m in _re.finditer(rb'(?=.[\x80-\xff][\x80-\xff])', r, _re.S):
            q = m.start()
            o = h0 + (r[q + 2] & 0x3F) * 0x8000 + (r[q] | r[q + 1] << 8) - 0x8000
            idx.setdefault(o, []).append(q)
    out = []
    for e in res:
        ps = idx.get(e[0], [])
        if ps and all(in_list(p) and p not in good for p in ps):
            continue
        out.append(e)
    # блоки зі справжніх записів таких списків, яких ще немає
    sp = sorted((e[0], e[0] + e[2]) for e in out)
    have = {e[0] for e in out}
    for q in sorted(good):
        o = tgt(q)
        if o is None or o in have:
            continue
        x = kon_probe(r, o, 0x10000, ff=True, mask=True)
        if x[0] < 16 or any(a < o + x[1] and o < b for a, b in sp):
            continue
        sp.append((o, o + x[1]))
        have.add(o)
        out.append([o, x[0], x[1], 'kon3', None])
    ends = {e[0] + e[2] for e in out}
    starts = {e[0] for e in out}
    fixed = []
    for e in out:
        if e[3] == 'kon3' and e[0] - 1 in ends and e[0] - 1 not in starts:
            x = kon_probe(r, e[0] - 1, 0x10000, ff=True, mask=True)
            odd = r[e[0] + 1] & 0x80 and e[1] % 16      # «прапорець» у заголовку, а дані — не тайли
            if x and (e[0] - 1 + x[1] in starts or odd):
                fixed.append([e[0] - 1, x[0], x[1], 'kon3', None])
                continue
        fixed.append(e)
    return fixed


def kon_decompress(rom, src, max_out=0x10000, ff=False, mask=False):
    """Повертає (дані, стиснений_розмір) або None. ff — варіант TMNT IV: FF n — нулі × (n+2);
    mask — Dracula X: старший біт заголовка не входить у довжину."""
    n = len(rom)
    if src + 4 > n:
        return None
    ln = rom[src] | (rom[src + 1] << 8)
    if mask:
        ln &= 0x7FFF
    if ln < 3 or src + ln > n:
        return None
    p = src + 2
    end = src + ln
    out = bytearray()
    ring = bytearray(0x400)
    try:
        while p < end:
            c = rom[p]
            p += 1
            if c < 0x80:
                s_ = (((c << 8) | rom[p]) - 0x3DF) & 0x3FF
                p += 1
                for k in range((c >> 2) + 2):
                    b = ring[(s_ + k) & 0x3FF]
                    ring[len(out) & 0x3FF] = b
                    out.append(b)
                continue
            if c < 0xA0:
                seq = rom[p:p + (c & 0x1F)]
                p += c & 0x1F
            elif c < 0xC0:
                k = (c & 0x1F) + 2
                seq = bytearray(2 * k)
                seq[1::2] = rom[p:p + k]
                p += k
            elif c < 0xE0:
                seq = bytes((rom[p],)) * ((c & 0x1F) + 2)
                p += 1
            elif ff and c == 0xFF:
                seq = bytes(rom[p] + 2)
                p += 1
            else:
                seq = bytes((c & 0x1F) + 2)
            for b in seq:
                ring[len(out) & 0x3FF] = b
                out.append(b)
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    if p != end:
        return None
    return bytes(out), ln

def kon_probe(rom, src, max_out=0x8000, ff=False, mask=False):
    """Швидка перевірка без розпаковування: (розпакований_розмір, стиснений) або None."""
    try:
        return _kon_probe(rom, src, max_out, ff, mask)
    except IndexError:
        return None

def _kon_probe(rom, src, max_out, ff, mask=False):
    n = len(rom)
    if src + 4 > n:
        return None
    ln = rom[src] | (rom[src + 1] << 8)
    if mask:
        ln &= 0x7FFF
    if ln < 4 or src + ln > n:
        return None
    p = src + 2
    end = src + ln
    out = 0
    while p < end:
        c = rom[p]
        p += 1
        if c < 0x80:
            p += 1
            out += (c >> 2) + 2
        elif c < 0xA0:
            k = c & 0x1F
            if not k:                 # порожня команда — справжній пакувальник такого не пише
                return None
            p += k
            out += k
        elif c < 0xC0:
            k = (c & 0x1F) + 2
            p += k
            out += 2 * k
        elif c < 0xE0:
            p += 1
            out += (c & 0x1F) + 2
        elif ff and c == 0xFF:
            out += rom[p] + 2
            p += 1
        else:
            out += (c & 0x1F) + 2
        if out > max_out:
            return None
    if p != end:
        return None
    return out, ln

def kon_compress(data, ff=False):
    data = bytes(data)
    n = len(data)
    INF = 1 << 30
    # найдовший збіг у вікні 1 КБ для кожної позиції; у варіанті FF кільце на початку нульове —
    # копії можуть брати ці нулі (так робить і оригінальний пакувальник)
    zp = 0x400 if ff else 0
    buf = b'\x00' * zp + data
    best_len = [0] * n
    best_src = [0] * n
    heads = {}
    for i in range(zp + n - 1):
        key = buf[i:i + 2]
        lst = heads.get(key)
        if lst and i < zp:
            lst.append(i)
            if len(lst) > 1024:
                del lst[:len(lst) // 2]
        elif lst:
            bl = 1
            bs = 0
            lim = min(33, zp + n - i)
            for j in reversed(lst[-(512 if ff else 48):]):
                if i - j > 1023:
                    break
                k = 2
                while k < lim and buf[j + k] == buf[i + k]:
                    k += 1
                if k > bl:
                    bl, bs = k, j
                    if k == lim:
                        break
            if bl >= 2:
                best_len[i - zp] = bl
                best_src[i - zp] = bs - zp
            lst.append(i)
            if len(lst) > (1024 if ff else 96):
                del lst[:len(lst) // 2]
        else:
            heads[key] = [i]
    zrun = [0] * (n + 1)
    vrun = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        zrun[i] = zrun[i + 1] + 1 if data[i] == 0 else 0
        vrun[i] = vrun[i + 1] + 1 if i + 1 < n and data[i + 1] == data[i] else 1
    prun = [0] * (n + 2)
    for i in range(n - 2, -1, -1):
        prun[i] = prun[i + 2] + 1 if data[i] == 0 else 0
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    for i in range(n):
        c0 = cost[i]
        if c0 >= INF:
            continue
        # копія
        for k in range(2, best_len[i] + 1):
            if c0 + 2 < cost[i + k]:
                cost[i + k] = c0 + 2
                how[i + k] = ('c', i, k)
        # нулі (у варіанті FF команда FF — довга серія нулів, тож коротка — до 32)
        for k in range(2, min(32 if ff else 33, zrun[i]) + 1):
            if c0 + 1 < cost[i + k]:
                cost[i + k] = c0 + 1
                how[i + k] = ('z', i, k)
        if ff:
            for k in range(33, min(257, zrun[i]) + 1):
                if c0 + 2 < cost[i + k]:
                    cost[i + k] = c0 + 2
                    how[i + k] = ('Z', i, k)
        # заливка
        for k in range(2, min(33, vrun[i]) + 1):
            if c0 + 2 < cost[i + k]:
                cost[i + k] = c0 + 2
                how[i + k] = ('f', i, k)
        # пари «00, байт»
        for k in range(2, min(33, prun[i], (n - i) // 2) + 1):
            if c0 + 1 + k < cost[i + 2 * k]:
                cost[i + 2 * k] = c0 + 1 + k
                how[i + 2 * k] = ('p', i, k)
        # байти як є
        for k in range(1, min(31, n - i) + 1):
            if c0 + 1 + k < cost[i + k]:
                cost[i + k] = c0 + 1 + k
                how[i + k] = ('l', i, k)
    ops = []
    i = n
    while i > 0:
        h = how[i]
        ops.append(h)
        i = h[1]
    out = bytearray(b'\0\0')
    for t, i, k in reversed(ops):
        if t == 'c':
            w = ((best_src[i] & 0x3FF) + 0x3DF) & 0x3FF
            out += bytes((((k - 2) << 2) | (w >> 8), w & 0xFF))
        elif t == 'z':
            out.append(0xE0 | (k - 2))
        elif t == 'Z':
            out += bytes((0xFF, k - 2))
        elif t == 'f':
            out += bytes((0xC0 | (k - 2), data[i]))
        elif t == 'p':
            out.append(0xA0 | (k - 2))
            out += data[i + 1:i + 2 * k:2]
        else:
            out.append(0x80 | k)
            out += data[i:i + k]
    if len(out) > 0xFFFF:
        raise ValueError('Стиснені дані довші за 64 КБ — формат гри такого не дозволяє.')
    struct.pack_into('<H', out, 0, len(out))
    return bytes(out)

# банк таблиць вказівників Batman Returns: LDA $BB0000,X / STA dp / INX / INX / SEP #$20 / LDA $BB0000,X
_KON3B_TBL = _re.compile(rb'\xbf\x00\x00([\x80-\xbf])\x85.\xe8\xe8\xe2\x20\xbf\x00\x00\1', _re.S)

def kon3b_tables(rom):
    """(початок, кінець) банку з таблицями вказівників варіанта Batman Returns або None."""
    lim = min(len(rom), 0x80000)
    if not (_KON2_SIG.search(rom, 0, lim) and _KON3B_SIG.search(rom, 0, lim)):
        return None
    m = _KON3B_TBL.search(rom, 0, lim)
    if not m:
        return None
    lo = snes_copier_header(rom) + (m.group(1)[0] & 0x7F) * 0x8000
    return (lo, min(lo + 0x8000, len(rom))) if lo < len(rom) else None

def kon_anyflag(rom):
    """TMNT: Tournament Fighters — розпаковувач з INY після JMP; записи [вказівник][будь-який байт]."""
    m = _KON2_SIG.search(rom, 0, min(len(rom), 0x80000))
    return bool(m) and rom[m.start() + 7] == 0xC8


_KON_BANKFLAG = _re.compile(rb'\x29\x40\x85.\xbf\x00\x00.\x29\xbf', _re.S)


def kon_bankflag(rom):
    """Tiny Toon Adventures: Buster Busts Loose — біт 6 банку у вказівнику є прапорцем (AND #$40 / AND #$BF)."""
    return bool(_KON_BANKFLAG.search(rom, 0, min(len(rom), 0x80000)))


def kon3b_ptr(rom, i, anyflag=False, bankflag=False):
    """Блок, на який указує запис [вказівник (3)][прапорець 00/40/80] у p, або None.
    anyflag — четвертий байт довільний (TMNT: Tournament Fighters); bankflag — біт 6 банку — прапорець."""
    n = len(rom)
    if i < 0 or i + 4 > n or rom[i + 1] < 0x80 or rom[i + 2] & (0x80 if bankflag else 0xC0) != 0x80 or \
            (not anyflag and rom[i + 3] not in (0, 0x40, 0x80)):
        return None
    if bankflag and i >= 1 and rom[i - 1] == rom[i + 1] == rom[i + 3]:
        return None                       # таблиця 16-бітних слів з однаковим старшим байтом, а не вказівник
    o = snes_copier_header(rom) + (rom[i + 2] & 0x3F) * 0x8000 + ((rom[i] | (rom[i + 1] << 8)) - 0x8000)
    return o if o + 4 <= n else None

def kon3b_scan(rom, tb):
    """Batman Returns: записи [вказівник][прапорець] у таблицях одного банку (списки різного вигляду).
    Приймаємо вказівник, якщо поруч (до 16 байтів) є ще один на справжній блок, або записи йдуть
    з однаковим кроком (≥3), або блок прилягає до вже прийнятого; одиночний — лише на початок банку."""
    lo, hi = tb
    cand = {}
    for i in range(lo, hi - 3):
        o = kon3b_ptr(rom, i)
        if o is None:
            continue
        x = kon_probe(rom, o, 0x10000, ff=True, mask=True)
        if x and x[0] >= 32:
            cand[i] = (o, x)
    # записи [вказівник][будь-який байт] підряд з кроком 4 (TMNT: TF): обидва сусіди — справжні блоки
    loose = {}
    bf = kon_bankflag(rom)
    for i in (range(lo, hi - 3) if kon_anyflag(rom) else ()):
        if i in cand:
            continue
        o = kon3b_ptr(rom, i, True, bf)
        if o is None:
            continue
        x = kon_probe(rom, o, 0x10000, ff=True, mask=True)
        if x and x[0] >= 16:
            loose[i] = (o, x)
    allc = dict(cand)
    allc.update(loose)
    for i, v in loose.items():
        if bf and rom[i + 3:i + 5] == b'\xff\xff':
            cand[i] = v                           # одиночний запис списку перед кінцем FF FF
            continue
        for d in ((4, 5, 6) if bf else (4,)):     # записи [вказівник][…] або списки [адреса][вказівник]
            if (i - d in allc and i + d in allc) or (i - d in allc and i - 2 * d in allc) or \
                    (i + d in allc and i + 2 * d in allc):
                cand[i] = v
                break
    acc = {i for i in cand if any(j != i and j in cand for j in range(i - 16, i + 17))}
    for i in cand:
        if i not in acc and any((i + d in cand and i + 2 * d in cand) or (i - d in cand and i + d in cand) or
                                (i - d in cand and i - 2 * d in cand) for d in range(17, 65)):
            acc.add(i)
    ends = {cand[i][0] + cand[i][1][1] for i in acc}
    starts = {cand[i][0] for i in acc}
    def ffs(o):                                   # початок заповнювача FF перед блоком
        j = o
        while j > 0 and rom[j - 1] == 0xFF and o - j < 0x8000:
            j -= 1
        return j

    def ffe(o):
        j = o
        while j < len(rom) and rom[j] == 0xFF and j - o < 0x8000:
            j += 1
        return j
    h0 = snes_copier_header(rom)
    for i, (o, x) in cand.items():
        if i not in acc and (o in ends or o + x[1] in starts or not (o - h0) & 0x7FFF or
                             (bf and (ffs(o) in ends or ffe(o + x[1]) in starts or not (ffs(o) - h0) & 0x7FFF))):
            acc.add(i)
    if bf:
        # записи по 3 байти йдуть підряд: вказівник, що перекривається з таким рядом, — випадковий збіг
        def run(i):
            return (i - 3 in acc) + (i + 3 in acc)
        for i in sorted(acc):
            for j in (i + 1, i + 2):
                if i in acc and j in acc:
                    acc.discard(i if run(i) < run(j) else j)
    # перекриття (не мали б траплятися): лишаємо блок, на який більше вказівників
    cnt = {}
    for i in acc:
        cnt[cand[i][0]] = cnt.get(cand[i][0], 0) + 1
    blocks = {cand[i][0]: cand[i][1] for i in acc}
    res = []
    last = -1
    hdr_ = snes_copier_header(rom)
    for o in sorted(blocks, key=lambda k: (-cnt[k], bool((k - hdr_) & 0x7FFF), k)):   # при рівності — початок банку
        e = o + blocks[o][1]
        if any(a < e and o < b for a, b in res):
            continue
        res.append((o, e))
    if bf:
        pos = {}
        for i in acc:
            pos.setdefault(cand[i][0], []).append(i)
        return sorted([o, blocks[o][0], blocks[o][1], 'kon3', tuple(sorted(pos[o]))] for o, _e in res)
    return sorted([o, blocks[o][0], blocks[o][1], 'kon3', None] for o, _e in res)

def kon_scan(rom):
    """Блоки Konami LZ: вказівники в записах гри (VRAM-адреса або адреса в RAM + вказівник),
    перевірка, що блоки йдуть у ROM один за одним."""
    if snes_is_hirom(rom):
        return []
    tb = kon3b_tables(rom)
    if tb:
        return kon3b_scan(rom, tb)
    lim = min(len(rom), 0x80000)
    ff2 = bool(_KON2_SIG.search(rom, 0, lim))
    mask = bool(_KON3_SIG.search(rom, 0, lim)) or (ff2 and bool(_KON3B_SIG.search(rom, 0, lim)))
    ff = mask or ff2
    if not (ff or _KON_SIG.search(rom, 0, min(len(rom), 0x80000))):
        return []
    fmt_ = 'kon3' if mask else 'kon2' if ff else 'kon'
    n = len(rom)
    hdr = snes_copier_header(rom)
    nb = (n - hdr) // 0x8000
    bm = 0x3F if mask else 0x7F

    def ptr(i):
        if i + 3 > n or rom[i + 1] < 0x80 or (rom[i + 2] & bm) >= nb:
            return None
        return hdr + (rom[i + 2] & bm) * 0x8000 + ((rom[i] | (rom[i + 1] << 8)) - 0x8000)

    pr = {}

    def ok(o):
        if o not in pr:
            x = kon_probe(rom, o, ff=ff, mask=mask)
            pr[o] = x if x and x[0] >= 32 else None
        return pr[o]

    shape = []
    for m in _re.finditer(rb'(?=.[\x80-\xff].)', rom, _re.S):
        i = m.start()
        if i < 3 or ptr(i) is None:
            continue
        if rom[i - 1] < 0x80 or (ff and not mask):
            shape.append((i, 5))              # VRAM-адреса (2 байти) + вказівник; у TMNT IV — будь-яка адреса
        if rom[i - 1] in (0x7E, 0x7F):
            shape.append((i, 6))              # адреса в RAM (3 байти) + вказівник
        if mask and i + 4 <= n and (rom[i + 3] == (rom[i - 1] + 1) & 0xFF or (i >= 5 and rom[i - 1] == (rom[i - 5] + 1) & 0xFF)):
            shape.append((i, 4))              # Dracula X: номер (1 байт) + вказівник, номери підряд
        if not ff and i >= 4 and rom[i - 4:i] == rom[i + 3:i + 7]:
            shape.append((i, 7))              # Super Castlevania IV: однакові 1-записні списки [тип][адреса (3)][вказівник]
    sh = set(shape)
    recs = []
    for i, st in shape:
        if (i - st, st) in sh or (i + st, st) in sh or (st == 5 and rom[i + 3:i + 5] == b'\xff\xff') or \
                (st == 6 and not ff and rom[i + 3:i + 5] in (b'\xff\xff', b'\xfe\xff')) or \
                (mask and st == 5 and i + 3 < n and rom[i + 3] == 0xFF and rom[i - 5] == 0xFF):
            o = ptr(i)
            if ok(o):
                recs.append((i, st, o))
    recs.sort()
    groups = []
    for x in recs:
        for g in groups[-4:]:
            if g[-1][1] == x[1] and 0 < x[0] - g[-1][0] <= x[1] + 4:
                g.append(x)
                break
        else:
            groups.append([x])
    cand = set()
    for g in groups:
        if len(g) >= 2 or (g[0][1] == 5 and rom[g[0][0] + 3:g[0][0] + 5] == b'\xff\xff') or \
                (g[0][1] == 6 and not ff and rom[g[0][0] + 3:g[0][0] + 5] in (b'\xff\xff', b'\xfe\xff')) or \
                (mask and g[0][1] == 5 and rom[g[0][0] + 3] == 0xFF and rom[g[0][0] - 5] == 0xFF):
            cand.update(x[2] for x in g)
    strong = set()
    table4 = set()                         # блоки з таблиць [вказівник][номер] — лише заповнюють прогалини
    if mask:
        # Batman & Robin: списки [FF][вказівник (3)][адреса (2)]…[00 00 00] — кожен запис перевіряємо,
        # список приймаємо лише цілком (усі вказівники ведуть на блоки, є кінцевий 00 00 00)
        for m in _re.finditer(rb'\xff(?=..[\x80-\xbf])', rom, _re.S):
            i = m.end()
            got = []
            for _k in range(48):
                if rom[i:i + 3] == b'\x00\x00\x00':
                    break
                o = ptr(i)
                if o is None or rom[i + 2] & 0xC0 != 0x80 or not ok(o):
                    got = None
                    break
                got.append(o)
                i += 5
            else:
                got = None
            if got and len(got) >= 2:
                strong.update(got)
        # Biker Mice from Mars: списки [FF FE][вказівник (3)][адреса VRAM (2)]… — беремо записи підряд,
        # поки вказівник веде на блок
        for m in _re.finditer(rb'\xff\xfe(?=..[\x80-\xbf])', rom, _re.S):
            i = m.end()
            for _k in range(32):
                o = ptr(i)
                if o is None or rom[i + 2] & 0xC0 != 0x80 or not ok(o):
                    break
                strong.add(o)
                i += 5
        # таблиці записів [вказівник (3)][номер (1)]: щонайменше 4 записи підряд, номери з одного
        # діапазону (усі ≥ $80 або всі < $80), кожен вказівник — на блок
        inrun = set()
        for m in _re.finditer(rb'(?=..[\x80-\xbf])', rom, _re.S):
            i0 = m.start()
            if i0 in inrun or ptr(i0) is None or ptr(i0 + 4) is None:
                continue
            hi = rom[i0 + 3] >= 0x80
            run = []
            i = i0
            while i + 4 <= n and len(run) < 256:
                o = ptr(i)
                if o is None or (rom[i + 3] >= 0x80) != hi or not ok(o):
                    break
                run.append(o)
                inrun.add(i)
                i += 4
            ids = rom[i0 + 3:i:4]
            if len(run) >= 4 and len(set(ids)) == len(ids) and max(ids) - min(ids) < 64:
                table4.update(run)
        cand |= strong | table4
    singles = set()
    if mask:
        for g in groups:
            x = g[0]
            if len(g) == 1 and x[1] == 5 and rom[x[0] + 3:x[0] + 5] == b'\xff\xff' and x[2] in cand:
                singles.add(x[2])
    iv = {o: o + pr[o][1] for o in cand}
    occupied = []
    verified = set()

    def free(o, e):
        j = bisect.bisect_left(occupied, (o,))
        return not any(0 <= k < len(occupied) and occupied[k][0] < e and o < occupied[k][1] for k in (j - 1, j))

    def take(o):
        verified.add(o)
        bisect.insort(occupied, (o, iv[o]))

    for o in sorted(strong, key=lambda k: -(iv[k] - k)):
        if free(o, iv[o]):
            take(o)

    def ffend(e):
        j = e
        while j < n and rom[j] == 0xFF and j - e < 0x8000:
            j += 1
        return j

    def ffstart(o):
        j = o
        while j > 0 and rom[j - 1] == 0xFF and o - j < 0x8000:
            j -= 1
        return j

    live = dict(iv)
    while live:
        best = {}
        for o in sorted(live, reverse=True):
            e = live[o]
            nx = next((e + d for d in range(4) if e + d in best), None)   # між блоками буває 1–3 байти вирівнювання
            if nx is None and not ff and e < n and rom[e] == 0xFF:
                f = ffend(e)                   # вільне місце (FF) після перестисненого блоку
                nx = f if f in best else None
            best[o] = (best[nx][0] + 1, nx) if nx is not None else (1, None)
        o = max(best, key=lambda k: (best[k][0], -k))
        if best[o][0] < 3:
            break
        while o is not None:
            take(o)
            o = best[o][1]
        live = {o: e for o, e in live.items() if free(o, e)}
    while True:
        grew = False
        for g in groups:
            good = sum(1 for x in g if x[2] in verified)
            if good and good * 2 >= len(g):
                for x in g:
                    if x[2] in iv and x[2] not in verified and free(x[2], iv[x[2]]):
                        take(x[2])
                        grew = True
        ends = {iv[o] for o in verified}
        for o in cand:
            if o not in verified and free(o, iv[o]) and (any(iv[o] + d in verified for d in range(4)) or
                                                         any(o - d in ends for d in range(4)) or
                                                         (not ff and (ffend(iv[o]) in verified or
                                                                        (o > 0 and rom[o - 1] == 0xFF and ffstart(o) in ends)))):
                take(o)
                grew = True
        if not grew and mask:
            # Dracula X: таблиця «номер + вказівник» (номери підряд) — сама по собі надійна
            for g in groups:
                if g[0][1] == 4 and len(g) >= 3:
                    for x in g:
                        if x[2] in iv and x[2] not in verified and free(x[2], iv[x[2]]):
                            take(x[2])
                            grew = True
        if not grew and mask:
            # Dracula X: блоки йдуть суцільно — пробуємо одразу за кінцем знайденого
            for o in sorted(verified):
                for d in range(4):
                    e = iv[o] + d
                    if e in verified:
                        break
                    x = ok(e) if e + 4 <= n else None
                    if x and x[0] >= 128 and not x[0] & 31 and free(e, e + x[1]):
                        iv[e] = e + x[1]
                        take(e)
                        grew = True
                        break
        if not grew:
            break
    if not mask and not ff:
        # Super Castlevania IV: великі блоки з одиночних записів зі списків ([адреса][вказівник][FF FF / FE FF]),
        # що не перетинаються з уже знайденими — тайли, кратні 32 байтам
        for g in groups:
            x = g[0]
            if len(g) == 1 and x[1] in (5, 6) and rom[x[0] + 3:x[0] + 5] in (b'\xff\xff', b'\xfe\xff') and \
                    x[2] in iv and x[2] not in verified and pr[x[2]][0] >= 0x400 and not pr[x[2]][0] & 31 and \
                    free(x[2], iv[x[2]]):
                take(x[2])
    if mask and table4:
        for o in sorted(table4 - verified):
            if free(o, iv[o]):
                take(o)
    if mask and singles:
        # Batman & Robin: великий блок з одиночного запису [VRAM][вказівник][FF FF] міг програти випадковим
        # «блокам» усередині нього; якщо вони покривають меншу частину — беремо його замість них
        added = []
        for o in sorted(singles - verified, key=lambda k: -(iv[k] - k)):
            e = iv[o]
            inner = [x for x in verified if x < e and o < iv[x]]
            if any(x in strong or x < o or iv[x] > e + 3 for x in inner):
                continue
            if sum(iv[x] - x for x in inner) * 10 >= (e - o) * 6 or pr[o][0] & 31:
                continue                   # тайли — кратні 32 байтам
            for x in inner:
                verified.discard(x)
            occupied[:] = sorted((x, iv[x]) for x in verified)
            take(o)
            added.append(o)
        while added:                       # блоки, що йдуть одразу за доданим
            o = added.pop()
            for d in range(4):
                c = iv[o] + d
                if c in verified:
                    break
                x = ok(c) if c + 4 <= n else None
                if x and x[0] >= 128 and not x[0] & 31 and free(c, c + x[1]):
                    iv[c] = c + x[1]
                    take(c)
                    added.append(c)
                    break
    # блок, стиснений у 4–7 байтів, — випадковий збіг (у Dracula X такі траплялися в коді банку 0)
    # банк 0 LoROM (з кодом скидання) у цих іграх — код: збіги там випадкові (TMNT IV: $8100)
    return sorted([o, pr[o][0], pr[o][1], fmt_, None] for o in verified if pr[o][1] >= 8 and o - hdr >= 0x8000)

def kon3_find_pointers(rom, off):
    """Вказівники Dracula X: банк може мати прапорці в бітах 6–7."""
    hdr = snes_copier_header(rom)
    a = off_to_lorom(off, hdr, False)
    res = []
    for f in (0x00, 0x40, 0x80, 0xC0):
        pat = bytes((a & 0xFF, (a >> 8) & 0xFF, (a >> 16) | f))
        i = rom.find(pat)
        while i >= 0:
            res.append(i)
            i = rom.find(pat, i + 1)
    return sorted(set(res))

def kon_list_has(rom, p):
    """Чи стоїть вказівник у p у списку [FF][вказівник (3)][адреса (2)]…[00 00 00] (Batman & Robin)?"""
    def okp(q):
        return q + 3 <= len(rom) and rom[q + 1] >= 0x80 and rom[q + 2] & 0xC0 == 0x80
    q = p
    for _k in range(48):
        if not okp(q):
            return False
        if q >= 1 and rom[q - 1] == 0xFF:
            break
        q -= 5
    else:
        return False
    cnt = 0
    for _k in range(48):
        if rom[q:q + 3] == b'\x00\x00\x00':
            return cnt >= 2 and q > p
        if not okp(q):
            return False
        cnt += 1
        q += 5
    return False

def kon_record_ok(rom, p, known, anydest=False, mask=False):
    """Чи схожий збіг вказівника на запис списку гри (а не на випадкові байти коду)?"""
    if p < 3 or p + 5 > len(rom):
        return False
    if mask:
        # список «номер + вказівник» (номери підряд) або один запис VRAM + вказівник, після нього FF
        if rom[p + 3] == (rom[p - 1] + 1) & 0xFF or (p >= 5 and rom[p - 1] == (rom[p - 5] + 1) & 0xFF):
            return True
        if rom[p - 1] < 0x80 and rom[p + 3] == 0xFF and rom[p - 5] == 0xFF:
            return True
        # вказівники підряд (по 3 байти) на інші знайдені блоки
        hdr3 = snes_copier_header(rom)

        def r3(q):
            if q < 0 or q + 3 > len(rom) or rom[q + 1] < 0x80:
                return False
            return lorom_to_off(rom[q] | (rom[q + 1] << 8) | (((rom[q + 2] & 0x3F) | 0x80) << 16), hdr3) in known
        if r3(p - 3) or r3(p + 3):
            return True
        # Batman & Robin: список [FF][вказівник][адреса (2)]…[00 00 00] або таблиця [вказівник][номер]
        if kon_list_has(rom, p):
            return True

        def r4(q):
            if q < 0 or q + 4 > len(rom) or rom[q + 1] < 0x80 or rom[q + 2] & 0xC0 != 0x80:
                return False
            return lorom_to_off(rom[q] | (rom[q + 1] << 8) | ((rom[q + 2] & 0x3F) | 0x80) << 16, hdr3) in known
        if rom[p + 2] & 0xC0 == 0x80 and (rom[p + 3] >= 0x80) == (rom[p - 1] >= 0x80) and r4(p - 4) and r4(p + 4):
            return True
    if not mask and not anydest and p >= 11 and (rom[p - 4:p] == rom[p + 3:p + 7] or rom[p - 4:p] == rom[p - 11:p - 7]):
        return True                       # Super Castlevania IV: однакові 1-записні списки
    sts = []
    if not mask and not anydest and rom[p - 1] in (0x7E, 0x7F):
        sts.append(6)                     # адреса в RAM (3 байти) — перевіряємо першою
    if rom[p - 1] < 0x80 or anydest:
        sts.append(5)
    elif rom[p - 1] in (0x7E, 0x7F) and 6 not in sts:
        sts.append(6)
    return any(_kon_rec_st(rom, p, known, st, anydest, mask) for st in sts)


def _kon_rec_st(rom, p, known, st, anydest, mask):
    if st == 5 and rom[p + 3:p + 5] == b'\xff\xff':
        return True
    if st == 6 and not mask and rom[p + 3:p + 5] in (b'\xff\xff', b'\xfe\xff'):
        return True
    hdr = snes_copier_header(rom)

    def rec(q):
        if q < 3 or q + 5 > len(rom) or rom[q + 1] < 0x80:
            return False
        if not anydest and ((st == 5 and rom[q - 1] >= 0x80) or (st == 6 and rom[q - 1] not in (0x7E, 0x7F))):
            return False
        bk = (rom[q + 2] & 0x3F) | 0x80 if mask else rom[q + 2]
        return lorom_to_off(rom[q] | (rom[q + 1] << 8) | (bk << 16), hdr) in known

    # сусідні записи того самого списку: два поспіль або один і кінець списку (FFFF)
    if rec(p - st) and (rec(p + st) or rec(p - 2 * st)):
        return True
    if rec(p + st) and (rec(p + 2 * st) or (st == 5 and rom[p + st + 3:p + st + 5] == b'\xff\xff') or
                        (st == 6 and not mask and rom[p + st + 3:p + st + 5] in (b'\xff\xff', b'\xfe\xff'))):
        return True
    return False

# =====================================================================
#  Mega Drive: Konami LZSS (TMNT: The Hyperstone Heist та ін.). [розмір][довжина потоку][потік]
#  або без розміру. Прапорці — молодший біт першим (1 — байт як є), пара байтів — позиція
#  в кільці 1 КБ (заповнене пробілами, запис з $3C0) і довжина 1–64.
# =====================================================================
_KMD_SIG = _re.compile(rb'\xe2\x49\x08\x01\x00\x08\x66\x08\x22\x3c\x00\x00\xff\x00\x12\x1d\x08\x01\x00\x00\x67')

def kmd_stream(rom, p, max_out=0x10000):
    """Konami LZSS (Mega Drive): слово довжини потоку, далі прапорці (молодший біт першим, 1 — байт),
    пари: позиція в кільці 1 КБ (10 біт) + довжина (старші 6 біт першого байта) + 1.
    Кільце заповнене пробілами ($20), запис з $3C0. Повертає (дані, кінець) або None.
    Кільце моделюється буфером: 1 КБ пробілів, далі вихід; позиція q кільця — це байт буфера,
    індекс якого ≡ q + $40 (mod $400)."""
    n = len(rom)
    if p + 2 > n:
        return None
    ln = (rom[p] << 8) | rom[p + 1]
    p += 2
    end = p + ln
    if ln == 0 or end > n:
        return None
    buf = bytearray(b' ' * 0x400)
    lim = max_out + 0x400
    fl = 0
    while p < end:
        fl >>= 1
        if not fl & 0x100:
            fl = 0xFF00 | rom[p]
            p += 1
            if p >= end:
                return None
        if fl & 1:
            buf.append(rom[p])
            p += 1
        else:
            if p + 2 > end:
                return None
            b1, b2 = rom[p], rom[p + 1]
            p += 2
            L = (b1 >> 2) + 1
            w = len(buf)
            d = (w - (((b1 << 8) | b2) & 0x3FF) - 0x40) & 0x3FF or 0x400
            s = w - d
            if d >= L:
                buf += buf[s:s + L]
            else:
                for k in range(L):
                    buf.append(buf[s + k])
        if len(buf) > lim:
            return None
    if p != end:
        return None
    return bytes(buf[0x400:]), end

def kmd_decompress(rom, off, max_out=0x10000):
    """З розміром попереду: [розмір][довжина][потік]."""
    if off + 4 > len(rom):
        return None
    size = (rom[off] << 8) | rom[off + 1]
    r = kmd_stream(rom, off + 2, min(max_out, size))     # більше за розмір — уже не цей формат
    if not r or len(r[0]) != size:
        return None
    return r[0], r[1] - off

def kmd0_decompress(rom, off, max_out=0x10000):
    r = kmd_stream(rom, off, max_out)
    return (r[0], r[1] - off) if r else None

def _kmd_lcp(data, j, i, lim):
    if data[j:j + lim] == data[i:i + lim]:
        return lim
    lo, hi = 0, lim
    while hi - lo > 1:
        m = (lo + hi) >> 1
        if data[j + lo:j + m] == data[i + lo:i + m]:
            lo = m
        else:
            hi = m
    return lo

def kmd_pack(data):
    """Потік Konami LZSS (зі словом довжини). Копії можуть брати й пробіли початкового кільця
    (1 КБ перед даними)."""
    data = bytes(data)
    n = len(data)
    K = 0x400
    Z = b' ' * K + data
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    head = {}
    prev = [-1] * (K + n)
    for j in range(K - 1):                  # пробіли кільця як «попередні» позиції
        key = Z[j:j + 2]
        prev[j] = head.get(key, -1)
        head[key] = j
    for i in range(n):
        zi = K + i
        if i == 0:
            key = Z[K - 1:K + 1]
            prev[K - 1] = head.get(key, -1)
            head[key] = K - 1
        c0 = cost[i]
        if c0 < INF:
            if c0 + 9 < cost[i + 1]:
                cost[i + 1] = c0 + 9
                back[i + 1] = (1, 0)
            if i + 2 <= n:
                j = head.get(Z[zi:zi + 2], -1)
                lim = min(64, n - i)
                bl = 1
                tries = 0
                while j >= 0 and zi - j <= 0x400 and tries < 1024:
                    if bl < lim and Z[j + bl] == Z[zi + bl]:
                        l = _kmd_lcp(Z, j, zi, lim)
                        if l > bl:
                            for k in range(max(2, bl + 1), l + 1):
                                if c0 + 17 < cost[i + k]:
                                    cost[i + k] = c0 + 17
                                    back[i + k] = (k, zi - j)
                            bl = l
                            if l == lim:
                                break
                    j = prev[j]
                    tries += 1
        if i + 2 <= n:
            key = Z[zi:zi + 2]
            prev[zi] = head.get(key, -1)
            head[key] = zi
    toks = []
    i = n
    while i > 0:
        k, d = back[i]
        toks.append((i - k, k, d))
        i -= k
    toks.reverse()
    body = bytearray()
    for g in range(0, len(toks), 8):
        grp = toks[g:g + 8]
        fl = 0
        part = bytearray()
        for b, (pos, k, d) in enumerate(grp):
            if d == 0:
                fl |= 1 << b
                part.append(data[pos])
            else:
                rp = (0x3C0 + pos - d) & 0x3FF
                part += bytes((((k - 1) << 2) | (rp >> 8), rp & 0xFF))
        body.append(fl)
        body += part
    return len(body).to_bytes(2, 'big') + bytes(body)

def kmd_compress(data):
    # без байта вирівнювання: Rozpack ставить блоки на парні адреси сам, а на місці оригіналу
    # зайвий байт міг би не поміститися
    return len(data).to_bytes(2, 'big') + kmd_pack(data)

def kmd0_compress(data):
    return kmd_pack(data)

def kmd_scan(rom):
    """Блоки Konami LZSS за вказівниками (32 біти). З розміром попереду — перевірка розміру;
    без розміру — лише якщо вказівник стоїть у LEA ...,A5 або в списку записів (вказівник + слово)."""
    n = len(rom)
    if n < 0x400 or not _KMD_SIG.search(rom, 0, min(n, 0x100000)):
        return []
    where = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        for k, w in enumerate(a):
            if w < n - 4 and 0x200 <= w and not w & 1:
                where.setdefault(w, []).append(st + 4 * k)
    res = {}

    def refd(o):
        """LEA (abs).L,A5 + LEA ...,A6 або запис списку «вказівник + слово» перед FFFF / іншим записом."""
        for p in where[o]:
            if p >= 2 and rom[p - 2:p] == b'\x4b\xf9' and rom[p + 4:p + 6] == b'\x4d\xf9':
                return True
            if rom[p + 6:p + 8] == b'\xff\xff':
                return True
        return False
    loose = []
    for o in sorted(where):
        size = (rom[o] << 8) | rom[o + 1]
        ln = (rom[o + 2] << 8) | rom[o + 3]
        if size >= 32 and 0 < ln < size * 2 and o + 4 + ln <= n:
            r = kmd_decompress(rom, o)
            if r:
                res[o] = [o, len(r[0]), r[1], 'kmd', None]
                continue
        if 0 < size < 0x8000 and o + 2 + size <= n:
            loose.append(o)
    for o in loose:
        if o in res or not refd(o):
            continue
        r = kmd0_decompress(rom, o)
        if r and len(r[0]) >= 64 and not len(r[0]) & 31 and r[1] < len(r[0]) <= r[1] * 8:
            res[o] = [o, len(r[0]), r[1], 'kmd0', None]
    # сусідні записи списку — теж блоки без розміру
    grew = True
    while grew:
        grew = False
        for o in loose:
            if o in res:
                continue
            for p in where[o]:
                if any(0 <= q and q + 4 <= n and int.from_bytes(rom[q:q + 4], 'big') in res and
                       res[int.from_bytes(rom[q:q + 4], 'big')][3] == 'kmd0' for q in (p - 6, p + 6)):
                    r = kmd0_decompress(rom, o)
                    if r and len(r[0]) >= 64 and not len(r[0]) & 31 and r[1] < len(r[0]) <= r[1] * 8:
                        res[o] = [o, len(r[0]), r[1], 'kmd0', None]
                        grew = True
                    break
    # таблиці довгих вказівників (Tiny Toon Adventures): поруч у таблиці — інші такі самі блоки
    loose_set = set(loose)
    ok0 = {}

    def v0(o):
        if o not in ok0:
            r = kmd0_decompress(rom, o, 0x4000)       # блоки в таблицях — до 16 КБ; довші розбори — сміття
            ok0[o] = r if r and len(r[0]) >= 64 and not len(r[0]) & 31 and r[1] < len(r[0]) else None
        return ok0[o]
    for o in loose:
        if o in res:
            continue
        for p in where[o]:
            nb = {int.from_bytes(rom[q:q + 4], 'big') for q in range(p - 32, p + 36, 4) if q != p and 0 <= q and q + 4 <= n}
            nb = [x for x in nb if x != o and (x in loose_set or (x in res and res[x][3] == 'kmd0'))]
            if len(nb) >= 2 and v0(o) and sum(1 for x in nb if (x in res and res[x][3] == 'kmd0') or v0(x)) >= 2:
                r = v0(o)
                res[o] = [o, len(r[0]), r[1], 'kmd0', None]
                break
    return sorted(res.values(), key=lambda e: e[0])

# =====================================================================
#  Mega Drive: Konami LZ (Contra: Hard Corps). [розмір (слово)][потік]. Прапорці — байт на 8 елементів,
#  молодший біт першим: 0 — байт як є; 1 — команда: C0–FF — (c−B8) байтів як є; 80–BF — копія
#  (c>>4)−6 байт із відстані c&F; 00–7F — копія (c&1F)+3 байт із відстані ((c>>5)<<8)|наступний байт;
#  1F — кінець. Розпаковка в RAM, копія — з уже розпакованих даних.
# =====================================================================
_KMD2_SIG = bytes.fromhex('121de249650000061cdd4ed07000101d6b00001c0c00001f6700003e2400e748101d0242001f')

def kmd2_stream(rom, p, max_out=0x10000):
    out = bytearray()
    fl = k = 0
    try:
        while True:
            if k == 0:
                fl = rom[p]
                p += 1
                k = 8
            bit = fl & 1
            fl >>= 1
            k -= 1
            if not bit:
                out.append(rom[p])
                p += 1
                continue
            c = rom[p]
            p += 1
            if c >= 0xC0:
                cnt = c - 0xB8
                if p + cnt > len(rom):
                    return None
                out += rom[p:p + cnt]
                p += cnt
            elif c >= 0x80:
                cnt, d = (c >> 4) - 6, c & 0xF
                if d == 0 or d > len(out):
                    return None
                for _ in range(cnt):
                    out.append(out[-d])
            elif c == 0x1F:
                break
            else:
                d = ((c >> 5) << 8) | rom[p]
                p += 1
                if d == 0 or d > len(out):
                    return None
                for _ in range((c & 0x1F) + 3):
                    out.append(out[-d])
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), p

def kmd2_decompress(rom, off, max_out=0x10000):
    """[розмір][потік]. Повертає (дані, стиснений_розмір) або None."""
    if off & 1 or off + 3 > len(rom):
        return None
    s = (rom[off] << 8) | rom[off + 1]
    if not s or s > max_out:
        return None
    r = kmd2_stream(rom, off + 2, s)
    if not r or len(r[0]) != s:
        return None
    return r[0], r[1] - off

def kmd2_pack(data):
    data = bytes(data)
    n = len(data)
    sl = [0] * n          # найдовша копія з відстані 1–15 (до 5 байт)
    sd = [0] * n
    ll = [0] * n          # найдовша копія з відстані до 1023 (до 34 байт)
    ld = [0] * n
    heads = {}
    for i in range(n):
        lim = min(34, n - i)
        for d in range(1, min(15, i) + 1):
            L = 0
            while L < 5 and L < lim and data[i - d + L] == data[i + L]:
                L += 1
            if L > sl[i]:
                sl[i], sd[i] = L, d
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                for s in reversed(lst[-128:]):
                    if i - s > 1023:
                        break
                    L = 3
                    while L < lim and data[s + L] == data[i + L]:
                        L += 1
                    if L > ll[i]:
                        ll[i], ld[i] = L, i - s
                        if L == lim:
                            break
            else:
                lst = heads[key] = []
            lst.append(i)
            if len(lst) > 512:
                del lst[:256]
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 9
    for i in range(n - 1, -1, -1):
        b, h = 9 + cost[i + 1], ('l', 1)
        for k in range(8, min(71, n - i) + 1):
            v = 9 + 8 * k + cost[i + k]
            if v < b:
                b, h = v, ('r', k)
        for L in range(2, sl[i] + 1):
            v = 9 + cost[i + L]
            if v < b:
                b, h = v, ('s', L)
        for L in range(3, ll[i] + 1):
            if ld[i] < 256 and L == 34:
                continue                  # код 1F — ознака кінця
            v = 17 + cost[i + L]
            if v < b:
                b, h = v, ('m', L)
        cost[i], how[i] = b, h
    items = []
    i = 0
    while i < n:
        op, L = how[i]
        if op == 'l':
            items.append((0, bytes((data[i],))))
        elif op == 'r':
            items.append((1, bytes((0xB8 + L,)) + data[i:i + L]))
        elif op == 's':
            items.append((1, bytes((((L + 6) << 4) | sd[i],))))
        else:
            d = ld[i]
            items.append((1, bytes((((d >> 8) << 5) | (L - 3), d & 0xFF))))
        i += L
    items.append((1, b'\x1f'))
    out = bytearray()
    for j in range(0, len(items), 8):
        grp = items[j:j + 8]
        out.append(sum(f << q for q, (f, _b) in enumerate(grp)))
        for _f, b in grp:
            out += b
    return bytes(out)

def kmd2_compress(data):
    if not data or len(data) > 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65 535 байт.')
    out = len(data).to_bytes(2, 'big') + kmd2_pack(data)
    return out + (b'\x00' if len(out) & 1 else b'')

def kmd2_scan(rom):
    """Блоки Konami LZ (Contra: Hard Corps) за 32-бітними вказівниками на заголовок із розміром."""
    n = len(rom)
    if n < 8 or rom.find(_KMD2_SIG) < 0:
        return []
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w & 0xFFFFFF for w in a if 0x200 <= (w & 0xFFFFFF) < n - 4 and not w & 1)
    res = []
    for o in sorted(cand):
        s = (rom[o] << 8) | rom[o + 1]
        if s < 32:
            continue
        r = kmd2_decompress(rom, o)
        if r and r[1] < s + s // 8 + 16:          # погано стисливі дані (вставлені) — трохи більші за розмір
            res.append([o, s, r[1], 'kmd2', None])
    return res

# =====================================================================
#  Mega Drive: Konami LZ з кільцем (Castlevania: Bloodlines; TMNT: Tournament Fighters). [розмір (слово)][потік]. Ті самі команди,
#  що в Contra: Hard Corps, але довга копія бере дані з абсолютної позиції кільця 1 КБ (заповнене
#  нулями, запис з $3DF): 00–7F — (c&1F)+3 байт з позиції ((c>>5)<<8)|наступний байт (1F — кінець);
#  80–C0 — ((c>>4)&3)+2 байт з відстані c&F (0 — 1024); C1–FF — (c&3F)+8 байтів як є.
# =====================================================================
_KMD3_SIG = bytes.fromhex('51cf00067e07121d101de2496500000e1cc0118040005244c8454ed2')
# Teenage Mutant Ninja Turtles: Tournament Fighters — той самий розпаковувач, інші регістри (a0/a1/a2/a3)
_KMD3_SIG2 = bytes.fromhex('51cf00067e0712181018e2496500000e12c0158040005244c8454ed3')


def kmd3_present(rom):
    lim = min(len(rom), 0x40000)
    return rom.find(_KMD3_SIG, 0, lim) >= 0 or rom.find(_KMD3_SIG2, 0, lim) >= 0
_KMD3_RS = 0x3DF

def kmd3_stream(rom, p, max_out=0x10000):
    buf = bytearray(0x400)         # індекс i буфера — позиція кільця (i - $400 + $3DF) & $3FF
    lim = max_out + 0x400
    fl = k = 0
    try:
        while True:
            if k == 0:
                fl = rom[p]
                p += 1
                k = 8
            c = rom[p]
            p += 1
            b = fl & 1
            fl >>= 1
            k -= 1
            if not b:
                buf.append(c)
            elif c < 0x80:
                if c == 0x1F:
                    break
                pos = ((c >> 5) << 8) | rom[p]
                p += 1
                w = (len(buf) - 0x400 + _KMD3_RS) & 0x3FF
                d = ((w - pos) & 0x3FF) or 0x400
                m = (c & 0x1F) + 3
                q = len(buf) - d
                if d >= m:
                    buf += buf[q:q + m]
                else:
                    for _ in range(m):
                        buf.append(buf[q])
                        q += 1
            elif c <= 0xC0:
                q = len(buf) - ((c & 0xF) or 0x400)
                for _ in range(((c >> 4) & 3) + 2):
                    buf.append(buf[q])
                    q += 1
            else:
                m = (c & 0x3F) + 8
                if p + m > len(rom):
                    return None
                buf += rom[p:p + m]
                p += m
            if len(buf) > lim:
                return None
    except IndexError:
        return None
    return bytes(buf[0x400:]), p

def kmd3_decompress(rom, off, max_out=0x10000):
    """[розмір][потік]. Повертає (дані, стиснений_розмір) або None."""
    if off + 3 > len(rom):
        return None
    s = (rom[off] << 8) | rom[off + 1]
    if not s or s > max_out:
        return None
    r = kmd3_stream(rom, off + 2, s)
    if not r or len(r[0]) != s:
        return None
    return r[0], r[1] - off

def kmd3_pack(data):
    data = bytes(data)
    n = len(data)
    hist = bytes(0x400) + data     # кільце на початку заповнене нулями — копії можуть брати й звідти
    H = 0x400
    sl = [0] * n                   # найдовша копія з відстані 1–15 (до 5 байт)
    sd = [0] * n
    ll = [0] * n                   # найдовша копія з відстані 1–1024 (до 34 байт)
    ld = [0] * n
    heads = {}
    prev = [-1] * len(hist)
    for i in range(len(hist)):
        if i >= H:
            j = i - H
            lim = min(34, n - j)
            for d in range(1, 16):
                L = 0
                while L < 5 and L < lim and hist[i - d + L] == hist[i + L]:
                    L += 1
                if L > sl[j]:
                    sl[j], sd[j] = L, d
            if lim >= 3:
                s_ = heads.get(hist[i:i + 3], -1)
                tries = 0
                while s_ >= 0 and i - s_ <= 0x400 and tries < 1024:
                    if ll[j] < lim and hist[s_ + ll[j]] == hist[i + ll[j]] if ll[j] else True:
                        L = 0
                        while L < lim and hist[s_ + L] == hist[i + L]:
                            L += 1
                        if L > ll[j]:
                            ll[j], ld[j] = L, i - s_
                            if L == lim:
                                break
                    s_ = prev[s_]
                    tries += 1
        if i + 3 <= len(hist):
            key = hist[i:i + 3]
            prev[i] = heads.get(key, -1)
            heads[key] = i
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 9
    for i in range(n - 1, -1, -1):
        b, h = 9 + cost[i + 1], ('l', 1)
        for k in range(9, min(71, n - i) + 1):
            v = 9 + 8 * k + cost[i + k]
            if v < b:
                b, h = v, ('r', k)
        for L in range(2, sl[i] + 1):
            v = 9 + cost[i + L]
            if v < b:
                b, h = v, ('s', L)
        for L in range(3, ll[i] + 1):
            v = 17 + cost[i + L]
            if v < b:
                b, h = v, ('m', L)
        cost[i], how[i] = b, h
    items = []
    i = 0
    while i < n:
        op, L = how[i]
        if op == 'l':
            items.append((0, bytes((data[i],))))
        elif op == 'r':
            items.append((1, bytes((0xC0 | (L - 8),)) + data[i:i + L]))
        elif op == 's':
            items.append((1, bytes((0x80 | ((L - 2) << 4) | sd[i],))))
        else:
            w = (i + _KMD3_RS) & 0x3FF
            pos = (w - ld[i]) & 0x3FF
            c = ((pos >> 8) << 5) | (L - 3)
            if c == 0x1F:              # код кінця: на 1 байт коротша копія + літерал
                items.append((1, bytes((0x1E, pos & 0xFF))))
                items.append((0, bytes((data[i + L - 1],))))
            else:
                items.append((1, bytes((c, pos & 0xFF))))
        i += L
    items.append((1, b'\x1f'))
    out = bytearray()
    for j in range(0, len(items), 8):
        grp = items[j:j + 8]
        out.append(sum(f << q for q, (f, _b) in enumerate(grp)))
        for _f, b in grp:
            out += b
    return bytes(out)

def kmd3_compress(data):
    if not data or len(data) > 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65 535 байт.')
    return len(data).to_bytes(2, 'big') + kmd3_pack(data)

def kmd3_scan(rom):
    """Блоки за 32-бітними вказівниками на заголовок із розміром (розпаковане має точно дорівнювати розміру).
    Відкидаємо блок, якщо всі вказівники на нього лежать усередині інших знайдених стиснених блоків."""
    n = len(rom)
    if n < 8 or not kmd3_present(rom):
        return []
    where = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        for k, w in enumerate(a):
            w &= 0xFFFFFF
            if 0x200 <= w < n - 4 and not w & 1:
                where.setdefault(w, []).append(st + 4 * k)
    found = {}
    for o in sorted(where):
        s = (rom[o] << 8) | rom[o + 1]
        if s < 32 or s > 0x8000:          # буфери гри в RAM; більші «розміри» — випадкові слова
            continue
        r = kmd3_decompress(rom, o, s)
        if r and r[1] < s + s // 8 + 16:
            found[o] = r[1]
    iv = sorted((o, o + c) for o, c in found.items())
    st_ = [x[0] for x in iv]

    def inside(p, own):
        k = bisect.bisect_right(st_, p) - 1
        return k >= 0 and p < iv[k][1] and iv[k][0] != own
    res = []
    for o, c in sorted(found.items()):
        if all(inside(p, o) for p in where[o]):
            continue
        res.append([o, (rom[o] << 8) | rom[o + 1], c, 'kmd3', None])
    return res

# =====================================================================
#  Mega Drive: Konami LZSS в архіві груп (Tiny Toon Adventures: Buster's Hidden Treasure).
#  Таблиця довгих вказівників на групи; група — до 4 слів-зсувів від її початку, далі блоки
#  [довжина потоку][потік] (як «без розміру»). Номер ресурсу: група = n>>2, блок = n&3.
#  Зсуви 16-бітні, тому довший блок переписує всю групу (на місці або в кінці ROM).
# =====================================================================
_KMDG_RE = _re.compile(rb'\x49\xf9(....)\x34\x00\x02\x42\xff\xfc\x2a\x74\x20\x00', _re.S)

def kmdg_groups(rom):
    """[(база таблиці, номер групи, адреса групи, [зсуви блоків])]."""
    n = len(rom)
    m = _KMDG_RE.search(bytes(rom[:min(n, 0x20000)]))
    if not m:
        return []
    base = int.from_bytes(m.group(1), 'big')
    res = []
    g = 0
    while base + 4 * g + 4 <= n:
        a = int.from_bytes(rom[base + 4 * g:base + 4 * g + 4], 'big')
        if not 0x200 <= a < n - 8 or a & 1:
            break
        w0 = (rom[a] << 8) | rom[a + 1]
        k = min(4, w0 // 2) if w0 and not w0 & 1 else 0
        if not k:
            break
        offs = list(struct.unpack_from('>%dH' % k, rom, a))
        if any(not kmd0_decompress(rom, a + o) for o in offs):
            break
        res.append((base, g, a, offs))
        g += 1
    return res

def kmdg_scan(rom):
    res = []
    for base, g, a, offs in kmdg_groups(rom):
        for k, o in enumerate(offs):
            r = kmd0_decompress(rom, a + o)
            res.append([a + o, len(r[0]), r[1], 'kmdg', ('kg', base, g, k)])
    return res

def kmdg_rebuild(rom, g, k, data):
    """Нова група (байти, зсув нового блоку від її початку, стара довжина групи)."""
    for base, gg, a, offs in kmdg_groups(rom):
        if gg == g:
            break
    else:
        raise ValueError('Групу архіву не знайдено.')
    blocks = []
    span = 2 * len(offs)
    for o in offs:
        r = kmd0_decompress(rom, a + o)
        blocks.append(bytes(rom[a + o:a + o + r[1]]))
        span = max(span, o + r[1])
    blocks[k] = kmd0_compress(data)
    hdr_len = 2 * len(offs)
    body = bytearray()
    new_offs = []
    for b in blocks:
        new_offs.append(hdr_len + len(body))
        body += b + (b'\x00' if len(b) & 1 else b'')
    if hdr_len + len(body) > 0xFFFF:
        raise ValueError('Група архіву не може бути більшою за 64 КБ.')
    return struct.pack('>%dH' % len(new_offs), *new_offs) + bytes(body), new_offs[k], (span + 1) & ~1

# =====================================================================
#  Game Boy Color: Konami LZ (Metal Gear Solid). Блок: [розмір LE][байт-маркер], далі байти як є;
#  маркер M — посилання: M, зсув, X; довжина = (X & 0F) + 4, а 0F — ще один байт + $13 (до 255);
#  джерело = (X >> 4 << 8 | зсув) — абсолютна позиція від початку виводу (вікно 4 КБ);
#  якщо вона ≥ розміру, від неї віднімається $1000 і там читаються нулі.
#  Адреси блоків — у таблицях [lo hi банк], у коді (LD B,банк / LD DE,адреса) і на початку банків.
# =====================================================================
_MGSZ_SIG = bytes.fromhex('1ae0ab131a13f5e60fc604fe13')

def mgsz_stream(rom, p, max_out=0x4000, need_ref=True):
    """(дані, кінець, літерали — позиції) або None. Читання ще не записаного виводу — помилка."""
    try:
        size = rom[p] | rom[p + 1] << 8
        esc = rom[p + 2]
        if size < (16 if need_ref else 1) or size > max_out:
            return None
        q = p + 3
        o = bytearray()
        lits = []
        nm = 0
        while len(o) < size:
            c = rom[q]
            q += 1
            if c != esc:
                lits.append(len(o))
                o.append(c)
                continue
            off = rom[q]
            x = rom[q + 1]
            q += 2
            L = (x & 15) + 4
            if L == 0x13:
                L = (rom[q] + 0x13) & 0xFF or 0x100   # лічильник у грі 8-бітний
                q += 1
            s = (x >> 4) << 8 | off
            if s >= size:
                s -= 0x1000
            for _ in range(min(L, size - len(o))):
                if s >= len(o):
                    return None
                o.append(o[s] if s >= 0 else 0)
                s += 1
            nm += 1
        if need_ref and not nm:
            return None
        return bytes(o), q, lits
    except IndexError:
        return None

def mgsz_decompress(rom, off, max_out=0x4000):
    r = mgsz_stream(rom, off, max_out, False)
    return (r[0], r[1] - off) if r else None

def _mgsz_greedy(o, lits):
    """Пакувальник гри не лишає літерал там, де є збіг ≥ 4 байт у вікні, — так відсіюємо випадкові збіги."""
    pos = {}
    li = 0
    ls = set(lits)
    for i in range(len(o) - 3):
        k = o[i:i + 4]
        if i in ls:
            for j in pos.get(k, ()):
                if j < 0x1000:
                    return False
        if i < 0x1000:
            pos.setdefault(k, []).append(i)
    return True

def mgsz_scan(rom):
    """Записи [адреса, розмір, стиснено, 'mgsz', None]."""
    rom = bytes(rom)
    if rom.find(_MGSZ_SIG) < 0:
        return []
    n = len(rom)
    nb = n // 0x4000
    memo = {}

    def hit(p):
        if p in memo:
            return memo[p]
        res = None
        if 0 < p < n - 3:
            r = mgsz_stream(rom, p)
            if r and (r[1] - 1) // 0x4000 == p // 0x4000 and _mgsz_greedy(r[0], r[2]):
                res = (len(r[0]), r[1] - p)
        memo[p] = res
        return res

    def tgt(i):
        b = rom[i + 2]
        a = rom[i] | rom[i + 1] << 8
        if not 0 < b < nb or not 0x4000 <= a < 0x8000:
            return None
        t = b * 0x4000 + a - 0x4000
        if t + 3 >= n:
            return None
        sz = rom[t] | rom[t + 1] << 8
        return t if 16 <= sz <= 0x4000 else None

    seeds = set()
    tab_src = {}
    # таблиці [lo hi банк] — щонайменше два записи поспіль
    prev = {}
    for i in range(n - 2):
        t = tgt(i)
        if t is None:
            continue
        j = i - 3
        if j in prev:
            for x, at in ((prev[j], j), (t, i)):
                if hit(x):
                    tab_src.setdefault(x, set()).add(at)
        prev[i] = t
    for m in _re.finditer(rb'\x06(.)\x11(..)|\x11(..)\x06(.)', rom, _re.S):
        b = (m.group(1) or m.group(4))[0]
        a = int.from_bytes(m.group(2) or m.group(3), 'little')
        if 0 < b < nb and 0x4000 <= a < 0x8000 and hit(b * 0x4000 + a - 0x4000):
            seeds.add(b * 0x4000 + a - 0x4000)
    for b in range(1, nb):
        h = hit(b * 0x4000 + 1)
        if h and h[0] % 16 == 0:
            seeds.add(b * 0x4000 + 1)
    hard = set(seeds)

    def grow(start):
        acc = set(start)
        q = list(start)
        while q:
            e = q.pop()
            e += memo[e][1]
            nxt = [e] if e < n else []
            if not nxt or not hit(e):
                k = e
                while k < n and rom[k] == 0xFF and k - e < 0x1000:
                    k += 1
                nxt = [x for x in range(e + 1, k + 1) if x // 0x4000 == e // 0x4000] if k > e else []
            for x in nxt:
                if hit(x) and x not in acc:
                    acc.add(x)
                    q.append(x)
                    break
        return acc

    # ланцюжки: блоки лежать один за одним (після вставки Rozpack — через заповнення FF)
    acc = grow(hard | set(tab_src))
    # «таблиця», що лежить усередині стисненого блоку, — випадковий збіг байтів
    spans = sorted((p, p + memo[p][1]) for p in acc)
    starts = [a for a, _b in spans]

    def inside(at, own):
        k = bisect.bisect_right(starts, at) - 1
        return k >= 0 and spans[k][0] != own and spans[k][0] <= at and at + 3 <= spans[k][1]

    good = {x for x, ats in tab_src.items() if any(not inside(at, x) for at in ats)}
    acc = grow(hard | good)
    res = []
    last = 0
    for p in sorted(acc):
        if p < last:
            continue
        sz, cl = memo[p]
        res.append([p, sz, cl, 'mgsz', None])
        last = p + cl
    return res

def mgsz_compress(data):
    d = bytes(data)
    n = len(d)
    if n < 1 or n > 0x4000:
        raise ValueError('Розмір даних має бути від 1 до 16384 байт.')
    cnt = [0] * 256
    for b in d:
        cnt[b] += 1
    esc = min(range(256), key=lambda b: (cnt[b], b))
    if cnt[esc]:
        raise ValueError('У даних трапляються всі 256 значень байта — для маркера посилання не лишилося вільного значення.')
    # перед виводом гра «бачить» нулі: позиції ≥ розміру читаються як нулі (якщо блок менший за 4 КБ)
    Z = max(0, 0x1000 - n)
    V = bytes(Z) + d
    pos = {}
    M = [None] * n
    for i in range(n):
        m = []
        vi = Z + i
        if i + 3 < n:
            k = V[vi:vi + 4]
            best = 3
            for j in reversed(pos.get(k, [])[-512:]):
                L = 4
                while i + L < n and L < 0xFF and V[j + L] == V[vi + L]:
                    L += 1
                if L > best:
                    best = L
                    m.append((L, j - Z))
            if i < 0x1000:
                pos.setdefault(k, []).append(vi)
        if Z and d[i] == 0:
            # нулі «до початку», можливо з продовженням у вже розпаковані байти
            z = 0
            while i + z < n and z < 0xFF and d[i + z] == 0:
                z += 1
            for kz in sorted({min(z, Z), *range(1, min(17, z + 1, Z + 1))}):
                L = 0
                while i + L < n and L < 0xFF and V[Z - kz + L] == V[vi + L]:
                    L += 1
                if L >= 4:
                    m.append((L, -kz))
        M[i] = m
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    for i in range(n):
        c = cost[i]
        # як і пакувальник гри, не лишаємо літерал там, де є збіг (інакше скан не впізнає блок)
        if not any(j >= 0 for _L, j in M[i]) and c + 1 < cost[i + 1]:
            cost[i + 1] = c + 1
            back[i + 1] = (1, None)
        for L, j in M[i]:
            for LL in {L, *range(4, min(L, 18) + 1)}:
                if LL < 4:
                    continue
                cc = c + (2 if LL <= 18 else 3) + 1
                if cc < cost[i + LL]:
                    cost[i + LL] = cc
                    back[i + LL] = (LL, j)
    toks = []
    i = n
    while i:
        L, j = back[i]
        toks.append((i - L, L, j))
        i -= L
    toks.reverse()
    out = bytearray([n & 255, n >> 8, esc])
    for i, L, j in toks:
        if j is None:
            out.append(d[i])
            continue
        s = j if j >= 0 else j + 0x1000
        if L <= 18:
            out += bytes((esc, s & 255, (s >> 8) << 4 | (L - 4)))
        else:
            out += bytes((esc, s & 255, (s >> 8) << 4 | 15, L - 0x13))
    return bytes(out)

# ---------------------------------------------------------------------------
#  Game Boy: LZSS (Castlevania Legends). Кільце 1 КБ, 0..$3DD заповнено пробілами ($20), запис з $3DE.
#  Байт прапорців (молодший біт першим): 1 — байт як є; 0 — два байти: [lo][d]: адреса в кільці
#  lo | ((d >> 5) & 3) << 8, довжина (d & $1F) + 3. Довжина виходу — з таблиці завантажень:
#  записи по 7 байтів [тип 1][банк][адреса][куди][тайлів], тип 0 — кінець списку.
# ---------------------------------------------------------------------------
_CVLZ_SIG = bytes.fromhex('57e61fc603')

def cvlz_stream(rom, p, n):
    """(дані, кінець, чи читалися ще не записані комірки кільця)."""
    ring = bytearray(b' ' * 0x3DE) + bytearray(0x22)
    known = bytearray(b'\x01' * 0x3DE) + bytearray(0x22)
    r = 0x3DE
    o = bytearray()
    q = p
    flags = cnt = 0
    stale = False
    if n <= 0:
        return b'', p, False
    while True:
        if cnt == 0:
            flags = rom[q]
            q += 1
            cnt = 8
        bit = flags & 1
        flags >>= 1
        cnt -= 1
        if bit:
            v = rom[q]
            q += 1
            o.append(v)
            ring[r] = v
            known[r] = 1
            r = (r + 1) & 0x3FF
            if len(o) >= n:
                return bytes(o), q, stale
        else:
            lo = rom[q]
            d = rom[q + 1]
            q += 2
            src = lo | ((d >> 5) & 3) << 8
            for _ in range((d & 0x1F) + 3):
                if not known[src]:
                    stale = True
                v = ring[src]
                src = (src + 1) & 0x3FF
                o.append(v)
                ring[r] = v
                known[r] = 1
                r = (r + 1) & 0x3FF
                if len(o) >= n:
                    return bytes(o), q, stale

def cvlz_decompress(rom, e):
    if not (len(e) > 4 and isinstance(e[4], dict)):
        return None
    m = e[4]
    n = max([rom[p + 6] * 16 for p in m.get('pos', ())] + [rom[p] | rom[p + 1] << 8 for p in m.get('bc', ())]
            + list(m.get('fixed', ())))
    try:
        d, q, _ = cvlz_stream(rom, e[0], n)
    except IndexError:
        return None
    return d, q - e[0]

def cvlz_compress(data, meta=None):
    d = bytes(data)
    n = len(d)
    if isinstance(meta, dict) and meta.get('fixed') and n != max(meta['fixed']):
        raise ValueError('Розмір даних має лишитися %d байтів (розмір спільний для всіх наборів у коді гри).'
                         % max(meta['fixed']))
    if isinstance(meta, dict) and meta.get('pos'):
        if not 16 <= n <= 255 * 16 or n % 16:
            raise ValueError('Розмір даних має бути кратним 16 (цілі тайли), від 1 до 255 тайлів.')
    elif not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байт.')
    P = 0x3DE
    V = b' ' * P + d
    INF = 1 << 60
    cost = [INF] * (n + 1)
    nxt = [None] * (n + 1)
    cost[n] = 0
    # кандидати збігів: для кожної позиції — найдовший збіг у вікні 1024 байти
    heads = {}
    best = [(0, 0)] * n
    for k in range(P):
        heads.setdefault(V[k:k + 3], []).append(k)
    for i in range(n):
        c = P + i
        bl, bk = 0, 0
        if i + 3 <= n:
            lst = heads.get(V[c:c + 3], ())
            tried = 0
            for k in reversed(lst):
                if c - k > 1024:
                    break
                L = 3
                mx = min(34, n - i)
                while L < mx and V[k + L] == V[c + L]:
                    L += 1
                if L > bl:
                    bl, bk = L, k
                    if L == mx:
                        break
                tried += 1
                if tried >= 512:
                    break
        best[i] = (bl, bk)
        heads.setdefault(V[c:c + 3], []).append(c)
    for i in range(n - 1, -1, -1):
        cost[i] = cost[i + 1] + 9
        nxt[i] = None
        bl, bk = best[i]
        for L in range(3, bl + 1):
            cc = cost[i + L] + 17
            if cc < cost[i]:
                cost[i] = cc
                nxt[i] = (L, bk)
    o = bytearray()
    i = 0
    fpos = -1
    bitn = 8
    while i < n:
        if bitn == 8:
            fpos = len(o)
            o.append(0)
            bitn = 0
        m = nxt[i]
        if m is None:
            o[fpos] |= 1 << bitn
            o.append(d[i])
            i += 1
        else:
            L, k = m
            src = k & 0x3FF
            o += bytes((src & 0xFF, (src >> 8) << 5 | (L - 3)))
            i += L
        bitn += 1
    return bytes(o)

def cvlz_scan(rom):
    rom = bytes(rom)
    i3 = rom.find(b'\x01\xde\x03', 0, 0x4000)
    if _CVLZ_SIG not in rom[:0x4000] or i3 < 0x1F:
        return []
    n = len(rom)
    nb = n // 0x4000

    def rec(p):
        """Довжина запису списку завантажень (0 — не запис) і адреса стисненого блоку для типу 1."""
        if p + 7 > n:
            return 0, None
        t = rom[p]
        if t == 3:
            # Konami (TMNT III): операція над тайлами у відеопам'яті, 7 або 8 байтів
            return 7 + (rom[p + 6] >> 7), None
        if t in (6, 7) and rom[p + 1] == 1 and p + 8 <= n:
            # Azure Dreams: 8 байтів [тип][1][банк][адреса][куди][тайлів] (карти у відеопам'ять);
            # запис зсунуто на 1, щоб [банк][адреса] … [тайлів] лежали як у 7-байтовому
            b = rom[p + 2]
            a = rom[p + 3] | rom[p + 4] << 8
            if 0 < b < nb and 0x4000 <= a < 0x8000 and rom[p + 7]:
                return 8, b * 0x4000 + a - 0x4000
            return 0, None
        if t == 9:
            # Azure Dreams: завантаження палітри, 7 байтів (не стиснене)
            return 7, None
        if t not in (1, 2):
            return 0, None
        b = rom[p + 1]
        a = rom[p + 2] | rom[p + 3] << 8
        dst = rom[p + 4] | rom[p + 5] << 8
        if 0 < b < nb and 0x4000 <= a < 0x8000 and rom[p + 6] and 0x80 <= dst < 0x300:
            return 7, b * 0x4000 + a - 0x4000
        return 0, None

    def good(t, size):
        try:
            d, e, stale = cvlz_stream(rom, t, size)
        except IndexError:
            return False
        return not stale and (e - 1) // 0x4000 == t // 0x4000

    by = {}
    for p in range(n - 7):
        if rom[p] not in (1, 6, 7):
            continue
        L, t = rec(p)
        if t is None:
            continue
        q = p + L
        while True:
            L2, _ = rec(q)
            if not L2:
                break
            q += L2
        pp = p + 1 if L == 8 and rom[p] in (6, 7) else p
        if q >= n or rom[q] != 0 or not good(t, rom[pp + 6] * 16):
            continue
        by.setdefault(t, {'pos': (), 'bc': ()})
        by[t]['pos'] += (pp,)
    # прямі виклики: LD HL,дані / LD DE,куди / LD BC,розмір / CALL розпаковувач (вхід у відеопам'ять або в RAM)
    e1 = i3 - 0x1F
    ents = {e1, e1 + 7}
    # Tiny Toon Adventures 2: кілька входів (вивід у VRAM / RAM / з прапорцями) трохи раніше
    for m in _re.finditer(rb'[\xcd\xc3](..)', rom[:0x4000], _re.S):
        t = int.from_bytes(m.group(1), 'little')
        if i3 - 0x40 <= t <= i3 - 0x14:
            ents.add(t)
    # функції перемикання банку: LD A,банк / LD ($2000-$3FFF),A / RET
    helpers = {}
    for m in _re.finditer(rb'\x3e(.)\xea(.)([\x20-\x3f])\xc9', rom[:0x4000], _re.S):
        helpers[m.start()] = m.group(1)[0]
    for m in _re.finditer(rb'\x21(..)\x11(..)\x01(..)[\xcd\xc3](..)', rom, _re.S):
        if int.from_bytes(m.group(4), 'little') not in ents:
            continue
        a = int.from_bytes(m.group(1), 'little')
        size = int.from_bytes(m.group(3), 'little')
        if not 0x4000 <= a < 0x8000 or not size:
            continue
        c = m.start()
        if c >= 0x4000:
            b = c // 0x4000
        else:
            b = None
            # банк вмикає раніше виклик функції «PUSH AF / LD A,банк …»
            for k in _re.finditer(rb'\xcd(..)', rom[max(0, c - 0x40):c], _re.S):
                f = int.from_bytes(k.group(1), 'little')
                if f < 0x4000 and rom[f] == 0xF5 and rom[f + 1] == 0x3E:
                    b = rom[f + 2]
                elif f in helpers:
                    b = helpers[f]
        if not b or b >= nb:
            continue
        t = b * 0x4000 + a - 0x4000
        if not good(t, size):
            continue
        by.setdefault(t, {'pos': (), 'bc': ()})
        by[t]['bc'] += (m.start(3),)
    def bank_ctx(c, back=0x40):
        """Банк, увімкнений перед адресою c (останній виклик перемикання), і умовні
        перемикання «LD A,(змінна) / CP k / JR NZ / CALL перемикання» → {(змінна, k): банк}."""
        lo = max(0, c - back)
        dflt = None
        cond = {}
        for k in _re.finditer(rb'\xcd(..)', rom[lo:c], _re.S):
            f2 = int.from_bytes(k.group(1), 'little')
            if f2 not in helpers:
                continue
            p0 = lo + k.start()
            mm = _re.match(rb'\xfa(..)\xfe(.)[\x20\xc2]', rom[p0 - 7:p0], _re.S)
            if mm:
                cond[(mm.group(1), mm.group(2)[0])] = helpers[f2]
            else:
                dflt = helpers[f2]
                cond = {}
        return dflt, cond

    def helper_banks(c, back=0x40):
        d_, cond = bank_ctx(c, back)
        return ([d_] if d_ is not None else []) + list(cond.values())

    amb = []

    def caller_banks(c):
        # код таблиці — всередині функції; банк вмикає той, хто її викликає (CALL перемикання / CALL функція)
        for f in range(c, max(0, c - 0x20), -1):
            out = []
            for k in _re.finditer(rb'\xcd(..)[\xcd\xc3]' + _re.escape(f.to_bytes(2, 'little')), rom, _re.S):
                f2 = int.from_bytes(k.group(1), 'little')
                if f2 in helpers:
                    out.append(helpers[f2])
            if out:
                return out
        return []

    def add_t(banks, a, size, pos=None, bc=None):
        if not size or not 0x4000 <= a < 0x8000:
            return False
        hit = sorted({b for b in banks if 0 < b < nb and good(b * 0x4000 + a - 0x4000, size)})
        if not hit:
            return False
        if len(hit) > 1:
            # банк залежить від рівня: вибір відкладаємо, доки не будуть відомі однозначні блоки
            amb.append((hit, a, size, pos, bc))
            return True
        t = hit[-1] * 0x4000 + a - 0x4000
        by.setdefault(t, {'pos': (), 'bc': ()})
        if pos is not None and pos not in by[t]['pos']:
            by[t]['pos'] += (pos,)
        if bc is not None and bc not in by[t]['bc']:
            by[t]['bc'] += (bc,)
        return True
    if helpers:
        ent_re0 = b'(?:' + b'|'.join(_re.escape(x.to_bytes(2, 'little')) for x in sorted(ents)) + b')'
        # записи [розмір][адреса] по 4 байти: LD HL,T / RST 28 / LD C,(HL) … / LD DE,куди / CALL вхід
        for m in _re.finditer(rb'\x21(..)\xef\x4e\x23\x46\x23\x2a\x66\x6f\x11..[\xcd\xc3]' + ent_re0, rom[:0x4000], _re.S):
            t0 = int.from_bytes(m.group(1), 'little')
            banks = helper_banks(m.start(), 0x60)
            for j in range(32):
                q = t0 + 4 * j
                if not add_t(banks, rom[q + 2] | rom[q + 3] << 8, rom[q] | rom[q + 1] << 8, bc=q):
                    break
        # дворівнева таблиця адрес зі сталим розміром: LD HL,T / RST 08 / … / RST 08 / LD DE / LD BC / CALL вхід
        for m in _re.finditer(rb'\x21(..)\xcf\xfa..\xcf\x11..\x01(..)[\xcd\xc3]' + ent_re0, rom[:0x4000], _re.S):
            th = int.from_bytes(m.group(1), 'little')
            size = int.from_bytes(m.group(2), 'little')
            banks = helper_banks(m.start()) + caller_banks(m.start())
            for i in range(32):
                oh = rom[th + 2 * i] | rom[th + 2 * i + 1] << 8
                if not 0x100 <= oh < 0x4000 or oh == th:
                    break
                for j in range(32):
                    if not add_t(banks, rom[oh + 2 * j] | rom[oh + 2 * j + 1] << 8, size, bc=m.start(2)):
                        break
    # дворівневі таблиці (Tiny Toon 2): LD HL,розміри / RST 08 / … / RST 28 / CALL байт→BC (×16) /
    # LD HL,адреси / RST 08 / … / RST 08 / CALL вхід; банк — виклик функції перемикання перед тим
    if helpers:
        ent_re = b'(?:' + b'|'.join(_re.escape(x.to_bytes(2, 'little')) for x in sorted(ents)) + b')'
        pat = (rb'\x21(..)\xcf\xfa..\xef\xcd(..)\xfa..\x21(..)\xcf\xfa..\xcf(?:\x11..)?\xcd' + ent_re)
        # початки всіх таблиць LD HL,T / RST 08 у банку 0 — межі масивів
        tab_starts = [int.from_bytes(x.group(1), 'little') for x in _re.finditer(rb'\x21(..)\xcf', rom[:0x4000], _re.S)]
        for x in _re.finditer(rb'\x21(..)\xcf', rom[:0x4000], _re.S):
            t_ = int.from_bytes(x.group(1), 'little')
            if 0x100 <= t_ < 0x4000:
                for i in range(32):
                    v = rom[t_ + 2 * i] | rom[t_ + 2 * i + 1] << 8
                    if not (t_ < v < 0x4000):
                        break
                    tab_starts.append(v)
        for m in _re.finditer(pat, rom[:0x4000], _re.S):
            f = int.from_bytes(m.group(2), 'little')
            if rom[f:f + 4] != b'\x7e\xe6\x0f\x4f':
                continue
            tn = int.from_bytes(m.group(1), 'little')
            th = int.from_bytes(m.group(3), 'little')
            dflt, cond = bank_ctx(m.start())
            # зовнішній індекс — LD A,(змінна) перед LD HL,T (внутрішній — після RST 08)
            var = rom[m.start() - 2:m.start()] if rom[m.start() - 3] == 0xFA else None
            if dflt is None and not cond:
                continue

            def w(a):
                return rom[a] | rom[a + 1] << 8
            outs = []
            for i in range(32):
                on, oh = w(tn + 2 * i), w(th + 2 * i)
                if not (0x100 <= on < 0x4000 and 0x100 <= oh < 0x4000) or on in (tn, th) or oh in (tn, th):
                    break
                outs.append((on, oh))
            # межі внутрішніх масивів: початки інших масивів і таблиць
            bounds = sorted({tn, th} | {x for pr in outs for x in pr} | set(tab_starts))
            for i, (on, oh) in enumerate(outs):
                ln = min([x for x in bounds if x > on] + [on + 32]) - on
                lh = (min([x for x in bounds if x > oh] + [oh + 64]) - oh) // 2
                for j in range(min(32, ln, lh)):
                    size = rom[on + j] * 16
                    a = w(oh + 2 * j)
                    if not size or not 0x4000 <= a < 0x8000:
                        break
                    bk_ = cond.get((var, i), dflt)
                    if bk_ is None or not add_t([bk_], a, size, pos=on + j - 6):
                        break
    # Azure Dreams: набори тайлів поверхів — записи по 22 байти з трійок [адреса][банк]; друга й третя
    # трійки — тайли, їхні розміри — сталі в коді (LD HL,змінна / LD BC,сталі / CALL копіювання)
    cm = list(_re.finditer(rb'\x21(..)\x01(..)\xcd(..)\x21(..)\x01(..)\xcd\3\x21(..)\x0e\x07', rom, _re.S))
    if cm:
        m0 = cm[0]
        base = (m0.start() // 0x4000) * 0x4000 - (0x4000 if m0.start() >= 0x4000 else 0)

        def cst(g):
            a_ = int.from_bytes(m0.group(g), 'little')
            return rom[base + a_ + 2] * 16 if 0x4000 <= a_ < 0x8000 else 0
        sizes = (cst(2), cst(5))
        if all(sizes):
            def trips(p):
                out_ = []
                for k in range(6):
                    if p + 3 + 3 * k > n:
                        return None
                    a_, b_ = rom[p + 3 * k] | rom[p + 1 + 3 * k] << 8, rom[p + 2 + 3 * k]
                    if not (0 < b_ < nb and 0x4000 <= a_ < 0x8000):
                        return None
                    out_.append(b_ * 0x4000 + a_ - 0x4000)
                return out_
            for p in range(n - 44):
                trip = trips(p)
                # запис серед подібних (сусідній через 22 байти) і обидва перші блоки чисто розпаковуються
                if not trip or not (trips(p + 22) or (p >= 22 and trips(p - 22))):
                    continue
                if not all(good(t, sz) for t, sz in zip(trip[1:3], sizes)):
                    continue
                for t, sz in zip(trip[1:3], sizes):
                    by.setdefault(t, {'pos': (), 'bc': ()})
                    by[t]['fixed'] = (sz,)
    if amb:
        def span(t):
            m_ = by[t]
            r_ = cvlz_decompress(rom, [t, 0, 0, 'cvlz', m_])
            return t, t + r_[1]
        sp = [span(t) for t in by]
        for hit, a, size, pos, bc in amb:
            ok_ = []
            for b in hit:
                t = b * 0x4000 + a - 0x4000
                if t in by:
                    ok_ = [b]
                    break
                ok_.append(b)
            if len(ok_) == 1:
                t = ok_[0] * 0x4000 + a - 0x4000
                by.setdefault(t, {'pos': (), 'bc': ()})
                if pos is not None and pos not in by[t]['pos']:
                    by[t]['pos'] += (pos,)
                if bc is not None and bc not in by[t]['bc']:
                    by[t]['bc'] += (bc,)
    res = []
    for t in sorted(by):
        e = [t, 0, 0, 'cvlz', by[t]]
        r = cvlz_decompress(rom, e)
        e[1], e[2] = len(r[0]), r[1]
        res.append(e)
    # Tiny Toon 2: розмір у грі кратний тайлу, тож останні кілька байтів потоку беруться з початку
    # наступного блоку — місце для заміни обмежуємо. Блок, що починається глибоко всередині
    # іншого, — випадковий збіг.
    def min_end(e):
        m_ = e[4]
        ns = ([rom[p + 6] * 16 for p in m_.get('pos', ())] + [rom[p] | rom[p + 1] << 8 for p in m_.get('bc', ())]
              + list(m_.get('fixed', ())))
        try:
            return cvlz_stream(rom, e[0], min(ns))[1]
        except (IndexError, ValueError):
            return e[0] + e[2]
    out = []
    for e in res:
        if out and out[-1][0] + out[-1][2] - e[0] > 0x20 and min_end(out[-1]) - e[0] > 0x20:
            continue
        out.append(e)
    for a_, b_ in zip(out, out[1:]):
        if a_[0] + a_[2] > b_[0]:
            a_[2] = b_[0] - a_[0]
    return out

class KonamiSnesFmt(Fmt):
    """Konami LZ (SNES): блок читається в межах одного банку."""
    SNES_POINTERS = True
    REPROBE_KEEP_OFF = True

    def bank_size(self, dlg):
        return 0x8000

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        off = e[0]
        k = entry_fmt(e)
        known = {x[0] for x in app.entries if entry_fmt(x) in KON_FORMATS}
        spans = sorted((x[0], x[0] + x[2]) for x in app.entries)
        starts = [a for a, _b in spans]
        res = []
        tb = kon3b_tables(app.rom) if k == 'kon3' else None
        if tb and len(e) > 4 and isinstance(e[4], tuple):
            # Buster Busts Loose: усі записи на блок у банку таблиць, крім тих, що перекриваються
            # з підтвердженими вказівниками інших блоків
            other = set()
            for x in app.entries:
                if x is not e and x[0] != off and len(x) > 4 and isinstance(x[4], tuple):
                    for q in x[4]:
                        other.update(range(q - 2, q + 3))
            res = [p for p in kon3_find_pointers(app.rom, off) if tb[0] <= p < tb[1] and p not in other and
                   kon3b_ptr(app.rom, p, True, True) == off]
            return sorted(set(res) | {p for p in e[4] if kon3b_ptr(app.rom, p, True, True) == off})
        if tb:
            # Batman Returns: записи [вказівник][прапорець] у банку таблиць
            return [p for p in kon3_find_pointers(app.rom, off) if tb[0] <= p < tb[1] and
                    kon3b_ptr(app.rom, p, kon_anyflag(app.rom), kon_bankflag(app.rom)) == off]
        fp = kon3_find_pointers(app.rom, off) if k == 'kon3' else find_pointers_snes(app.rom, off)
        for p in fp:
            j = bisect.bisect_right(starts, p) - 1
            if j >= 0 and p < spans[j][1]:
                continue                  # збіг усередині стисненого блоку — це дані
            if kon_record_ok(app.rom, p, known, k == 'kon2', k == 'kon3'):
                res.append(p)
        return res

    def reprobe(self, app, e):
        ff_, mk_ = kon_opts(entry_fmt(e))
        r = kon_probe(app.rom, e[0], 0x10000, ff=ff_, mask=mk_)
        return [e[0], r[0], r[1], entry_fmt(e), None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        kind = entry_fmt(entry)
        if compressed and not any(e[0] == target for e in found):
            ff_, mk_ = kon_opts(kind)
            r = kon_probe(app.rom, target, 0x10000, ff=ff_, mask=mk_)
            if r:
                return [[target, r[0], r[1], kind, None]]
        return []

class KonamiDXFmt(KonamiSnesFmt):
    """Konami LZ (Dracula X): біт 7 другого байта заголовка — прапорець режиму; у вказівниках біт 6 банку — прапорець."""

    def rom_limit(self, dlg):
        app = dlg.app
        if app.platform == 'snes' and not snes_is_gsu(app.rom):
            return 0x200000, '2 МБ (у вказівниках цього формату біт 6 банку — прапорець)'
        return Fmt.rom_limit(self, dlg)

    def pack_for(self, rom, e, data):
        if not len(data) % 16 and kon_il_flag(rom, e[0]):
            data = _kon_deil(bytes(data))      # гра сама переставить байти після розпаковування
        return kon_compress(data, ff=True)

    def pre_write(self, app, entry, compressed):
        return app.rom[entry[0] + 1] & 0x80 if compressed else 0

    def post_write(self, app, entry, target, state):
        if state:
            app.rom[target + 1] |= 0x80          # прапорець режиму з оригінального заголовка

    def repoint(self, app, entry, target, ptrs):
        rp = 0
        a = off_to_lorom(target, snes_copier_header(app.rom), False)
        for p in ptrs:
            app.rom[p], app.rom[p + 1] = a & 0xFF, (a >> 8) & 0xFF
            app.rom[p + 2] = (app.rom[p + 2] & 0xC0) | (a >> 16)
            rp += 1
        return rp

class KonamiMDFmt(Fmt):
    MD_LIMIT = True
    MD_ODD_NOTE = True

class KonamiMD2Fmt(KonamiMDFmt):
    WARN_BIGGER = True

class KonamiArcFmt(KonamiMDFmt):
    """Konami LZSS в архіві груп (Tiny Toon Adventures): 16-бітні зсуви — довший блок переписує всю групу."""

    def meta_lines(self, app, e):
        if len(e) > 4 and isinstance(e[4], tuple):
            return ['архів %s: група %d, блок %d (ресурс #%d)' % (hx(e[4][1]), e[4][2], e[4][3], e[4][2] * 4 + e[4][3])]
        return None

    def dialog_pointers(self, dlg):
        return [dlg.meta[1] + 4 * dlg.meta[2]]

    def dialog_init(self, dlg):
        _b, _g, ga, _o = next(x for x in kmdg_groups(dlg.app.rom) if x[1] == dlg.meta[2])
        dlg.kg_start = ga

    def initial_target(self, dlg):
        return dlg.kg_start if len(dlg.blob()) <= dlg.kg_span else dlg.end_target()

    def avail(self, dlg):
        return getattr(dlg, 'kg_span', dlg.entry[2])

    def blob(self, dlg, d, comp):
        key = ('kg', bytes(d))
        if key not in dlg.cache:
            if len(d) > dlg.entry[1]:
                dlg.cache[key] = (b'', 'Гра розпаковує ці блоки в буфер %d байт, за яким іде кільце розпаковувача — '
                                  'більші дані його зіпсують. Зменште кількість тайлів.' % dlg.entry[1], 0, 0)
            else:
                try:
                    r = kmdg_rebuild(dlg.app.rom, dlg.meta[2], dlg.meta[3], d)
                    dlg.cache[key] = (r[0], None, r[1], r[2])
                except ValueError as ex:
                    dlg.cache[key] = (b'', str(ex), 0, 0)
        blob, dlg.err, dlg.kg_newoff, span = dlg.cache[key]
        if span:
            dlg.kg_span = span
        return blob

    def place_lines(self, dlg, tgt, blob, lines):
        if tgt == dlg.entry[0]:
            return None
        warn = False
        lines.append('Блок у групі архіву (зсуви 16-бітні): групу з %d блоків буде перебудовано.' % len(next(
            x for x in kmdg_groups(dlg.app.rom) if x[1] == dlg.meta[2])[3]))
        if tgt == dlg.kg_start:
            if len(blob) > dlg.kg_span:
                lines.append('Нова група на %s байт довша за стару і перезапише наступні дані. Виберіть «У кінець ROM».'
                             % fmt(len(blob) - dlg.kg_span))
                warn = True
            else:
                lines.append('Поміщається на старе місце групи.')
        else:
            lines.append('Групу буде скопійовано сюди, вказівник у таблиці архіву (%s) буде переписано.' % hx(dlg.ptrs[0]))
        return warn

    def before_apply(self, dlg, moved):
        dlg.app.rr_pending = (dlg.kg_start, dlg.kg_span, dlg.kg_newoff)

    def apply(self, app, entry, blob, target, ptrs, compressed, data_len, mode2):
        pend = getattr(app, 'rr_pending', None)
        app.rr_pending = None
        if not pend or not blob:
            return True
        gstart, span, newoff = pend
        end = target + len(blob)
        if end > len(app.rom):
            app.rom.extend(b'\xFF' * (app.grown_size(end) - len(app.rom)))
        app.rom[target:end] = blob
        if target == gstart and len(blob) < span:
            app.rom[end:gstart + span] = b'\xFF' * (gstart + span - end)
        if target != gstart:
            for p in ptrs:
                app.rom[p:p + 4] = target.to_bytes(4, 'big')
        app.modified = True
        sel = target + newoff
        ents = merge_entries(app.rom, [e for e in app.entries if entry_fmt(e) != 'kmdg'], app.platform)
        app.new_offs.add(sel)
        app.fill_list(ents, select_off=sel)
        app.update_fileinfo()
        app.set_status('Групу архіву перебудовано за адресою %s (%s байт)%s. Збережіть ROM (Ctrl+S).'
                       % (hx(target), fmt(len(blob)), ', вказівник у таблиці переписано' if target != gstart else ''))
        return True

class KonamiGBCFmt(Fmt):
    """Konami LZ (Metal Gear Solid GBC)."""
    WARN_BIGGER = True

class KonamiGBFmt(Fmt):
    """LZSS (Castlevania Legends, TMNT III): кількість тайлів / розмір записано в записах завантаження і в коді."""
    WARN_BIGGER = True

    def update_tables(self, app, entry, blob, data_len):
        if len(entry) > 4 and isinstance(entry[4], dict):
            for p in entry[4].get('pos', ()):
                app.rom[p + 6] = (data_len or entry[1]) // 16
            for p in entry[4].get('bc', ()):
                struct.pack_into('<H', app.rom, p, data_len or entry[1])


# =====================================================================
#  GB: RLE TMNT: Back from the Sewers. Потік команд до 00:
#   01–7F  байт × n;   81–FF  (n&7F) байтів як є;
#   80 y   (y < 80) — y байтів, що зростають на 1 від наступного байта (y = 0 → 256);
#   80 y k (y ≥ 80) — k пар байтів (k = 0 → 256), кожна з одного байта x за режимом y&7F:
#          1 (x,0)  2 (0,x)  3 (x,x)  4 (FF,x)  5 (x,FF)  інші (~x,x).
#  Тайли: «скрипти» записів [01][адреса потоку][номер тайла] (тип 2 — 6/7 байтів, тип 3 — 6,
#  кінець 00) у тому самому банку; карти: потік із заголовком [адреса призначення], на який
#  указує код (LD DE) або таблиця рівнів на початку банку. Деякі потоки мають спільний хвіст:
#  інший запис указує всередину потоку, тож при стисканні хвіст лишається на своєму місці.
# =====================================================================
_TMRL_SIG = _re.compile(rb'\x3e\x01\x18\x01\xaf\xea(..)\x1a\x6f\x13\x1a\x67\x13\x18\x08'
                        rb'\x3e\x01\x18\x01\xaf\xea\1\x1a\xb7\xc8\x13\x47\xe6\x7f\xb8\x28', _re.S)


def tmrl_stream(r, p, maxo=0x4000):
    """(дані, кінець, [(позиція в потоці, позиція у виводі)…]) або None."""
    try:
        out = bytearray()
        q = p
        bounds = []
        while True:
            bounds.append((q, len(out)))
            n = r[q]
            q += 1
            if n == 0:
                return bytes(out), q, bounds
            if n < 0x80:
                out += bytes((r[q],)) * n
                q += 1
            elif n > 0x80:
                k = n & 0x7F
                if q + k > len(r):
                    return None
                out += r[q:q + k]
                q += k
            else:
                y = r[q]
                q += 1
                if y < 0x80:
                    v = r[q]
                    q += 1
                    for k in range(y or 256):
                        out.append((v + k) & 0xFF)
                else:
                    m = y & 0x7F
                    k = r[q] or 256
                    q += 1
                    xs = r[q:q + k]
                    if len(xs) < k:
                        return None
                    q += k
                    for x in xs:
                        if m == 1:
                            out += bytes((x, 0))
                        elif m == 2:
                            out += bytes((0, x))
                        elif m == 3:
                            out += bytes((x, x))
                        elif m == 4:
                            out += bytes((0xFF, x))
                        elif m == 5:
                            out += bytes((x, 0xFF))
                        else:
                            out += bytes((x ^ 0xFF, x))
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def _tm_pair(m, a, b):
    """Байт x, якщо пара (a,b) підходить під режим m, інакше None."""
    if m == 1:
        return a if b == 0 else None
    if m == 2:
        return b if a == 0 else None
    if m == 3:
        return a if a == b else None
    if m == 4:
        return b if a == 0xFF else None
    if m == 5:
        return a if b == 0xFF else None
    return b if a == b ^ 0xFF else None


def _tm_tokens(d):
    n = len(d)
    R = [0] * (n + 1)
    Q = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        R[i] = R[i + 1] + 1 if i + 1 < n and d[i + 1] == d[i] else 1
        Q[i] = Q[i + 1] + 1 if i + 1 < n and d[i + 1] == (d[i] + 1) & 0xFF else 1
    P = {}
    for m in range(1, 7):
        pm = [0] * (n + 2)
        for i in range(n - 2, -1, -1):
            if _tm_pair(m, d[i], d[i + 1]) is not None:
                pm[i] = pm[i + 2] + 1
        P[m] = pm
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    from collections import deque
    dq = deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        while dq and dq[-1][0] >= j + cost[j]:
            dq.pop()
        dq.append((j + cost[j], j))
        while dq[0][1] > i + 127:
            dq.popleft()
        c = dq[0][0] - i + 1
        h = ('L', dq[0][1] - i)
        for L in range(1, min(R[i], 127) + 1):
            if cost[i + L] + 2 < c:
                c, h = cost[i + L] + 2, ('R', L)
        q = Q[i]
        if q >= 3:
            for L in list(range(3, min(q, 127) + 1)) + ([256] if q >= 256 else []):
                if cost[i + L] + 3 < c:
                    c, h = cost[i + L] + 3, ('I', L)
        for m in range(1, 7):
            k = min(P[m][i], 256)
            if k >= 2:
                cand = set(range(2, min(k, 24) + 1))
                cand.add(k)
                for t in cand:
                    v = cost[i + 2 * t] + 3 + t
                    if v < c:
                        c, h = v, ('M', 2 * t, m)
        cost[i] = c
        how[i] = h
    toks = []
    i = 0
    while i < n:
        toks.append(how[i])
        i += how[i][1]
    return toks


def _tm_tsize(t):
    if t[0] == 'L':
        return 1 + t[1]
    if t[0] == 'R':
        return 2
    if t[0] == 'I':
        return 3
    return 3 + t[1] // 2


def _tm_pad(toks, need):
    """Дробимо команди, щоб потік став рівно на need байтів довшим (None — не вдається)."""
    toks = list(toks)
    while need > 0:
        for i, t in enumerate(toks):
            if t[0] == 'L' and t[1] >= 2:          # +1
                toks[i:i + 1] = [('L', 1), ('L', t[1] - 1)]
                need -= 1
                break
        else:
            for i, t in enumerate(toks):
                if t[0] in 'RI' and 2 <= t[1] <= 127 and t[1] - _tm_tsize(t) + 1 <= need:   # → як є
                    need -= 1 + t[1] - _tm_tsize(t)
                    toks[i] = ('L', t[1])
                    break
            else:
                for i, t in enumerate(toks):
                    if t[0] == 'R' and t[1] >= 2 and need >= 2:
                        toks[i:i + 1] = [('R', 1), ('R', t[1] - 1)]
                        need -= 2
                        break
                    if t[0] == 'M' and t[1] >= 4 and need >= 3:
                        a = t[1] // 4 * 2
                        toks[i:i + 1] = [('M', a, t[2]), ('M', t[1] - a, t[2])]
                        need -= 3
                        break
                else:
                    return None
    return toks


def _tm_emit(d, toks, end=True):
    out = bytearray()
    i = 0
    for t in toks:
        L = t[1]
        if t[0] == 'L':
            k = L
            while k:
                m = min(k, 127)
                out.append(0x80 | m)
                out += d[i:i + m]
                i += m
                k -= m
            continue
        if t[0] == 'R':
            out += bytes((L, d[i]))
        elif t[0] == 'I':
            out += bytes((0x80, L & 0xFF, d[i]))
        else:
            m = t[2]
            out += bytes((0x80, 0x80 | m, (L // 2) & 0xFF))
            for j in range(i, i + L, 2):
                out.append(_tm_pair(m, d[j], d[j + 1]))
        i += L
    if end:
        out.append(0)
    return bytes(out)


def tmrl_compress(data, meta=None):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    cuts = (meta or {}).get('cuts', []) if isinstance(meta, dict) else []
    out = bytearray()
    prev = 0
    for c in sorted(cuts):
        k, slen = c[0], c[1]
        movable = len(c) > 2 and bool(c[2])
        if k > len(d):
            raise ValueError('Дані коротші за спільний хвіст, на який указує інший запис гри.')
        part = d[prev:k]
        toks = _tm_tokens(part)
        blob = _tm_emit(part, toks, False)
        room = slen - len(out)
        if len(blob) > room and not movable:
            raise ValueError('Частина до спільного хвоста (його читає інший запис гри) не поміщається на своє місце.')
        if len(blob) < room:
            # хвіст лишаємо на старому місці: доповнюємо частину перед ним
            t2 = _tm_pad(toks, room - len(blob))
            if t2 is not None:
                blob = _tm_emit(part, t2, False)
            elif not movable:
                raise ValueError('Не вдається доповнити частину до спільного хвоста точно до розміру оригіналу.')
        out += blob
        prev = k
    part = d[prev:]
    out += _tm_emit(part, _tm_tokens(part)) if part else b'\x00'
    return bytes(out)


def tmrl_cut_pos(blob, k):
    """Позиція в потоці, з якої починається вивід із байта k (межа команди) або None."""
    x = tmrl_stream(blob, 0, 0x10000)
    if not x:
        return None
    for q, o in x[2]:
        if o == k:
            return q
        if o > k:
            return None
    return None


def tmrl_scan(rom):
    r = bytes(rom)
    m = _TMRL_SIG.search(r, 0, 0x4000)
    if not m:
        return []
    hdr_ent = (m.start() + 0, m.start() + 4)          # 3E 01 … / AF … — з адресою призначення в потоці
    nb = len(r) // 0x4000
    F = lambda b, a: b * 0x4000 + a - 0x4000
    found = {}

    def ok_block(o, bk):
        x = tmrl_stream(r, o)
        if not x or not x[0] or (x[1] - 1) // 0x4000 != bk:
            return None
        return x

    # 1) скрипти тайлів: записи 01/02/03, на початок яких є вказівник
    wref = bytearray(0x4000)
    for i in range(len(r) - 1):
        hi = r[i + 1]
        if 0x40 <= hi < 0x80:
            wref[(hi << 8 | r[i]) - 0x4000] = 1

    def script(q):
        bk = q // 0x4000
        srcs = []
        for _ in range(100):
            if q + 7 > len(r) or q // 0x4000 != bk:
                return None
            t = r[q]
            if t == 0:
                return srcs or None
            if t == 1:
                src = r[q + 1] | r[q + 2] << 8
                idx = r[q + 3] | r[q + 4] << 8
                if not (0x4000 <= src < 0x8000 and 0x80 <= idx < 0x280):
                    return None
                o = F(bk, src)
                x = ok_block(o, bk)
                if not x or idx * 16 + 0x7800 + len(x[0]) > 0xA000:
                    return None
                srcs.append((o, q + 1))
                q += 5
            elif t == 2:
                q += 7 if r[q + 5] & 0x10 else 6
            elif t == 3:
                q += 6
            else:
                return None
        return None
    refs = {}
    for q in range(0x4000, len(r)):
        if r[q] in (1, 2, 3) and wref[q & 0x3FFF]:
            s = script(q)
            if s:
                for o, rp in s:
                    found.setdefault(o, None)
                    refs.setdefault(o, set()).add(rp)

    # 2) карти із заголовком: банк вмикає виклик функції з банку 0 (F5 3E nn 18 …)
    sw = {}
    for mm in _re.finditer(rb'\xf5\x3e(.)\x18', r[:0x4000], _re.S):
        sw[mm.start()] = mm.group(1)[0]
    lvl = {}
    for mm in _re.finditer(rb'\xcd(..)\x21(..)\xfa..\xef\x7e\xf5\x18', r[:0x4000], _re.S):
        f = mm.group(1)[0] | mm.group(1)[1] << 8
        if f in sw:
            lvl[mm.start()] = (sw[f], mm.group(2)[0] | mm.group(2)[1] << 8)

    def add_h(bk, p):
        if not (0 < bk < nb and 0x4000 <= p < 0x7FFE):
            return
        o = F(bk, p)
        dst = r[o] | r[o + 1] << 8
        if not (0x8000 <= dst < 0xA000 or 0xC000 <= dst < 0xE000):
            return
        if ok_block(o + 2, bk):
            found[o + 2] = dst
    hi = hdr_ent[0] >> 8
    for mm in _re.finditer(rb'\x11(..)\xcd[' + bytes(a & 0xFF for a in hdr_ent) + rb']' + bytes((hi,)), r[:0x4000], _re.S):
        p = mm.group(1)[0] | mm.group(1)[1] << 8
        for k in range(mm.start() - 3, max(0, mm.start() - 20), -1):
            f = r[k + 1] | r[k + 2] << 8
            if r[k] == 0xCD and f in sw:
                add_h(sw[f], p)
                break
    for mm in _re.finditer(rb'\xcd(..)\x21\x00\x40\xfa..\x87\xef\xcf\x54\x5d\xcd[' +
                           bytes(a & 0xFF for a in hdr_ent) + rb']' + bytes((hi,)), r[:0x4000], _re.S):
        f = mm.group(1)[0] | mm.group(1)[1] << 8
        if f in lvl:
            b, t = lvl[f]
            for l in range(64):
                bk = r[F(b, t) + l]
                if not 0 < bk < nb:
                    break
                pp = r[F(bk, 0x4000) + 2 * l] | r[F(bk, 0x4000) + 2 * l + 1] << 8
                add_h(bk, pp)

    # блоки зі спільним хвостом
    offs = sorted(found)
    info = {o: tmrl_stream(r, o) for o in offs}
    res = []
    for o in offs:
        d, e, bounds = info[o]
        cuts = []
        bmap = dict(bounds)
        for o2 in offs:
            if o < o2 < e:
                if o2 in bmap and info[o2][1] == e:
                    cuts.append((bmap[o2], o2 - o, sorted(refs.get(o2, ()))))
        meta = {'cuts': cuts} if cuts else {}
        if found[o] is not None:
            meta['dst'] = found[o]
        res.append([o, len(d), e - o, 'tmrl', meta])
    return res


class KonamiTMFmt(Fmt):
    """RLE TMNT: Back from the Sewers — адресу потоку записано в скриптах і в коді, тож лише на місце.
    Якщо інший запис указує на хвіст цього потоку і хвіст зсунувся, переписуємо адресу в тих записах."""
    WARN_BIGGER = True

    def update_tables(self, app, entry, blob, data_len):
        meta = entry[4] if len(entry) > 4 and isinstance(entry[4], dict) else {}
        for c in meta.get('cuts', ()):
            if len(c) < 3 or not c[2]:
                continue
            q = tmrl_cut_pos(blob, c[0])
            if q is None:
                continue
            a = 0x4000 | ((entry[0] + q) & 0x3FFF)
            for rp in c[2]:
                struct.pack_into('<H', app.rom, rp, a)


# =====================================================================
#  GB: Tiny Toon Adventures: Babs' Big Break.
#  1) RLE (тайли й карти): 00–3F нулі ×n (0 → 256), 40–7E байт ×(n&3F), 80–FE (n&7F) байтів як є
#     (80 → 256), 7F — новий шматок: [адреса призначення] (або для тайлів «через байт» — друга
#     площина з адреси+1), FF — кінець.
#  2) LZSS Окумури: прапорці молодшим бітом уперед (1 — байт як є), посилання lo, hi:
#     позиція lo | (hi>>4)<<8, довжина (hi&15)+3; кільце 1 КБ (старт $3EE) або 512 Б (старт $1F0),
#     заповнене пробілами. Розмір — u16 перед потоком або зашитий у функції розпаковки.
#  Тайли перелічено в таблиці записів [dest hi][dest lo|режим|банк][src], карти — у коді.
# =====================================================================
_TB_RLE = _re.compile(rb'\xaf\xe0(.)\x2a\x5f\x2a\x57\x2a\xcb\x7f\x28\x0f\xfe\xff\xc8', _re.S)
_TB_TAB = _re.compile(rb'\x01(..)\x6f\x26\x00\x29\x29\x09\x2a\x57\x7e\xe6\x03\xcb\xd7\xea(..)', _re.S)


def tb_rle(r, p, inter=False, maxo=0x8000):
    """(сегменти [(адреса|None, дані)], кінець) або None."""
    try:
        q = p
        segs = []
        out = bytearray()
        dst = None
        while True:
            n = r[q]
            q += 1
            if n == 0xFF:
                segs.append((dst, bytes(out)))
                return segs, q
            if n & 0x80:
                k = n & 0x7F or 256
                if q + k > len(r):
                    return None
                out += r[q:q + k]
                q += k
            elif n == 0x7F:
                segs.append((dst, bytes(out)))
                out = bytearray()
                if inter:
                    if len(segs) > 1:
                        return None
                    dst = None
                else:
                    dst = r[q] | r[q + 1] << 8
                    q += 2
            elif n & 0x40:
                out += bytes((r[q],)) * (n & 0x3F or 256)
                q += 1
            else:
                out += bytes(n or 256)
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def tb_rle_data(r, p, meta):
    x = tb_rle(r, p, bool(meta.get('inter')))
    if not x:
        return None
    segs, e = x
    if meta.get('inter'):
        if len(segs) != 2 or len(segs[0][1]) != len(segs[1][1]):
            return None
        a, b = segs[0][1], segs[1][1]
        out = bytearray(2 * len(a))
        out[0::2] = a
        out[1::2] = b
        return bytes(out), e
    return b''.join(d for _, d in segs), e


def _tb_rle_enc(d):
    n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    R = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        R[i] = R[i + 1] + 1 if i + 1 < n and d[i + 1] == d[i] else 1
    from collections import deque
    dq = deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        while dq and dq[-1][0] >= j + cost[j]:
            dq.pop()
        dq.append((j + cost[j], j))
        while dq[0][1] > i + 126:          # 80|7F = FF — це кінець, тож щонайбільше 126
            dq.popleft()
        c = dq[0][0] - i + 1
        h = ('L', dq[0][1] - i)
        if d[i] == 0:                       # нулі: 1–63 або 256
            cand = list(range(1, min(R[i], 63) + 1)) + ([256] if R[i] >= 256 else [])
            w = 1
        else:                               # 40|3F = 7F — це новий шматок, тож щонайбільше 62
            cand = range(1, min(R[i], 62) + 1)
            w = 2
        for L in cand:
            v = cost[i + L] + w
            if v < c:
                c, h = v, ('R', L)
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = 0
    while i < n:
        t, L = how[i]
        if t == 'L':
            out.append(0x80 | L)
            out += d[i:i + L]
        elif d[i] == 0:
            out.append(L & 0xFF if L < 256 else 0)
        else:
            out += bytes((0x40 | L, d[i]))
        i += L
    return bytes(out)


def tb_rle_compress(data, meta):
    d = bytes(data)
    meta = meta or {}
    if meta.get('inter'):
        if len(d) % 2:
            raise ValueError('Тайли зберігаються двома площинами: потрібна парна кількість байтів.')
        return _tb_rle_enc(d[0::2]) + b'\x7f' + _tb_rle_enc(d[1::2]) + b'\xff'
    segs = meta.get('segs') or []
    out = bytearray()
    pos = 0
    bounds = []
    for ln, dst in segs:
        bounds.append((pos + ln, dst))
        pos += ln
    prev = 0
    for k, dst in bounds:
        if k > len(d):
            raise ValueError('Дані коротші за оригінал: блок складається з кількох шматків, і всі вони мають лишитися.')
        out += _tb_rle_enc(d[prev:k]) + b'\x7f' + struct.pack('<H', dst)
        prev = k
    out += _tb_rle_enc(d[prev:]) + b'\xff'
    return bytes(out)


def tb_lz(r, p, size, N=1024):
    ring = bytearray(b' ' * N)
    rp = N - 18 if N == 1024 else N - 16
    out = bytearray()
    q = p
    flags = nb = 0
    try:
        while len(out) < size:
            if nb == 0:
                flags = r[q]
                q += 1
                nb = 8
            bit = flags & 1
            flags >>= 1
            nb -= 1
            if bit:
                b = r[q]
                q += 1
                out.append(b)
                ring[rp] = b
                rp = (rp + 1) % N
            else:
                c, h = r[q], r[q + 1]
                q += 2
                pos = (c | (h >> 4) << 8) % N
                for _ in range((h & 15) + 3):
                    b = ring[pos]
                    pos = (pos + 1) % N
                    out.append(b)
                    ring[rp] = b
                    rp = (rp + 1) % N
                    if len(out) >= size:
                        break
        return bytes(out), q
    except IndexError:
        return None


def tb_lz_compress(data, N=1024):
    d = bytes(data)
    start = N - 18 if N == 1024 else N - 16
    S = b' ' * start + d
    n = len(d)
    INF = 1 << 30
    # кандидати збігів (позиція в S) через хеш трьох байтів
    heads = {}
    ins = 0
    best = [None] * n
    for j in range(n):
        i = start + j
        while ins < i:                      # усе, що вже лежить у кільці (і перекриття)
            heads.setdefault(S[ins:ins + 3], []).append(ins)
            ins += 1
        key = S[i:i + 3]
        bl, bs = 0, 0
        if len(key) == 3:
            tries = 0
            for s in reversed(heads.get(key, ())):
                if s <= i - N or tries > 400:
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
    # вартість у бітах: байт 9, посилання 17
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
    out = bytearray()
    j = 0
    fpos = None
    nb = 8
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
            pos = s % N
            out += bytes((pos & 0xFF, (pos >> 8) << 4 | (L - 3)))
            j += L
        nb += 1
    return bytes(out)


def tb_scan(rom):
    r = bytes(rom)
    m = _TB_RLE.search(r, 0, 0x4000)
    t = _TB_TAB.search(r, 0, 0x4000)
    if not m or not t:
        return []
    rle_hdr = m.start()
    rle_nohdr = None
    mm = _re.compile(rb'\xaf\xe0' + _re.escape(m.group(1)) + rb'\x18(.)', _re.S).search(r, max(0, rle_hdr - 0x40), rle_hdr)
    if mm:
        rle_nohdr = mm.start()
    nb = len(r) // 0x4000
    F = lambda b, a: b * 0x4000 + a - 0x4000
    sw = {k.start(): k.group(1)[0] for k in _re.finditer(rb'\x3e(.)\xea' + _re.escape(t.group(2)) + rb'\xc9', r[:0x4000], _re.S)}
    found = {}

    def put(o, kind, meta):
        if o not in found:
            found[o] = (kind, meta)

    # записи тайлів
    tab = t.group(1)[0] | t.group(1)[1] << 8
    lzh = None
    k2 = _re.compile(rb'\xcc(..)').match(r, t.end() + 0x15) or _re.compile(rb'\xcc(..)').search(r, t.end(), t.end() + 0x30)
    if k2:
        lzh = k2.group(1)[0] | k2.group(1)[1] << 8
    for i in range(128):
        o = tab + 4 * i
        dh, x, lo, hi = r[o:o + 4]
        if not (0x80 <= dh < 0xA0 and 0x40 <= hi < 0x80):
            continue
        bk = 4 | (x & 3)
        if bk >= nb:
            continue
        md = x & 0x0C
        src = F(bk, lo | hi << 8)
        if md == 0:
            n = r[src] | r[src + 1] << 8
            if not 0 < n <= 0x2000:
                continue
            y = tb_lz(r, src + 2, n)
            if y and (y[1] - 1) // 0x4000 == bk:
                put(src, 'tblz', {'N': 1024, 'hdr': True})
        else:
            meta = {'inter': bool(md & 4)}
            y = tb_rle(r, src, meta['inter'])
            if not y or (y[1] - 1) // 0x4000 != bk:
                continue
            if meta['inter']:
                if len(y[0]) != 2 or len(y[0][0][1]) != len(y[0][1][1]):
                    continue
            else:
                if any(not (0x8000 <= (d or 0x8000) < 0xA000) for d, _ in y[0]):
                    continue
                if len(y[0]) > 1:
                    meta['segs'] = [(len(b), y[0][j + 1][0]) for j, (_, b) in enumerate(y[0][:-1])]
            put(src, 'tbrl', meta)

    def bank_at(pos):
        bk = pos // 0x4000
        if bk:
            return bk
        for k in range(pos - 3, max(0, pos - 18), -1):
            g = r[k + 1] | r[k + 2] << 8
            if r[k] == 0xCD and g in sw:
                return sw[g]
        return None

    # фіксовані розпаковки LZSS (розмір зашитий у функції)
    fixed = {}
    for k in _re.finditer(rb'\x3e(.)\xe0\xd8\x3e(.)', r[:0x4000], _re.S):
        e = k.start()
        size = k.group(1)[0] | k.group(2)[0] << 8
        q = k.end()
        if r[q] == 0x18:
            q = q + 2 + (r[q + 1] - 256 if r[q + 1] > 127 else r[q + 1])
            q -= 0          # q вказує на ldh [$D9],a
        else:
            q = q
        if r[q:q + 2] != b'\xe0\xd9':
            continue
        tail = r[q + 2:q + 18]
        if tail.startswith(b'\xaf\xe0\xd1\xe0\xdf\x3c\xe0\xd2'):
            fixed[e] = (size, 512)
        elif tail.startswith(b'\xaf\xe0\xdf\x3c\xe0\xd1\x11'):
            fixed[e] = (size, 1024)
    if fixed:
        ents = b'(?:' + b'|'.join(_re.escape(struct.pack('<H', e)) for e in fixed) + b')'
        tabs = []
        for k in _re.finditer(rb'\x21(..)(\xcf)?[\xcd\xc3](' + ents + rb')', r, _re.S):
            p = k.group(1)[0] | k.group(1)[1] << 8
            e = k.group(3)[0] | k.group(3)[1] << 8
            bk = bank_at(k.start())
            if not bk or not 0x4000 <= p < 0x8000:
                continue
            if k.group(2):
                tabs.append((F(bk, p), bk, e))
            else:
                put(F(bk, p), 'tblz', {'N': fixed[e][1], 'n': fixed[e][0]})
        tstarts = sorted(x[0] for x in tabs)
        for to, bk, e in tabs:
            nxt = [x for x in tstarts if x > to]
            lim = min(16, (nxt[0] - to) // 2) if nxt else 16
            for i in range(lim):
                p = r[to + 2 * i] | r[to + 2 * i + 1] << 8
                if not 0x4000 <= p < 0x8000:
                    break
                o = F(bk, p)
                if tb_lz(r, o, fixed[e][0], fixed[e][1]):
                    put(o, 'tblz', {'N': fixed[e][1], 'n': fixed[e][0]})

    # карти (RLE з адресою призначення або з адресою в DE)
    wr = {}
    for k in _re.finditer(rb'\xcd(..)\xcd(..)', r[:0x4000], _re.S):
        f = k.group(1)[0] | k.group(1)[1] << 8
        g = k.group(2)[0] | k.group(2)[1] << 8
        if f in sw and g in (rle_hdr, rle_nohdr):
            wr[k.start()] = (sw[f], g)

    def add_map(o, hdr):
        bk = o // 0x4000
        if hdr:
            dst = r[o] | r[o + 1] << 8
            if not 0x8000 <= dst < 0xA000:
                return
            o += 2
        y = tb_rle(r, o)
        if not y or (y[1] - 1) // 0x4000 != bk or not sum(len(b) for _, b in y[0]):
            return
        if any(d is not None and not 0x8000 <= d < 0xA000 for d, _ in y[0]):
            return
        meta = {}
        if len(y[0]) > 1:
            meta['segs'] = [(len(b), y[0][j + 1][0]) for j, (_, b) in enumerate(y[0][:-1])]
        put(o, 'tbrl', meta)
    for k in _re.finditer(rb'\x21(..)(?:\x11..)?\xcd(..)', r, _re.S):
        p = k.group(1)[0] | k.group(1)[1] << 8
        f = k.group(2)[0] | k.group(2)[1] << 8
        if not 0x4000 <= p < 0x8000:
            continue
        if f in wr:
            bk, g = wr[f]
        elif f in (rle_hdr, rle_nohdr):
            bk, g = bank_at(k.start()), f
        elif f in sw:                       # LD HL; CALL банк; CALL RLE
            q = k.end()
            if r[q] == 0xCD and (r[q + 1] | r[q + 2] << 8) in (rle_hdr, rle_nohdr):
                bk, g = sw[f], r[q + 1] | r[q + 2] << 8
            else:
                continue
        else:
            continue
        if bk and 0 < bk < nb:
            add_map(F(bk, p), g == rle_hdr)
    res = []
    for o, (kind, meta) in sorted(found.items()):
        if kind == 'tblz':
            if meta.get('hdr'):
                n = r[o] | r[o + 1] << 8
                y = tb_lz(r, o + 2, n)
            else:
                n = meta['n']
                y = tb_lz(r, o, n, meta['N'])
            res.append([o, n, y[1] - o, kind, meta])
        else:
            y = tb_rle_data(r, o, meta)
            if y:
                res.append([o, len(y[0]), y[1] - o, kind, meta])
    return res


def tb_unpack(rom, e):
    meta = e[4] or {}
    if e[3] == 'tblz':
        if meta.get('hdr'):
            n = rom[e[0]] | rom[e[0] + 1] << 8
            y = tb_lz(rom, e[0] + 2, n)
        else:
            y = tb_lz(rom, e[0], meta.get('n', 0), meta.get('N', 1024))
        return (y[0], y[1] - e[0]) if y else None
    y = tb_rle_data(rom, e[0], meta)
    return (y[0], y[1] - e[0]) if y else None


def tb_pack(data, kind, meta):
    meta = meta or {}
    if kind == 'tbrl':
        return tb_rle_compress(data, meta)
    if meta.get('hdr'):
        if not 0 < len(data) <= 0xFFFF:
            raise ValueError('Неприпустимий розмір даних.')
        return struct.pack('<H', len(data)) + tb_lz_compress(data, 1024)
    if len(data) != meta.get('n'):
        raise ValueError('Розмір цього блоку зашитий у код гри: потрібно рівно %d байт.' % meta.get('n'))
    return tb_lz_compress(data, meta.get('N', 1024))


class KonamiTBFmt(Fmt):
    """Tiny Toon (GB) — адреси в таблиці записів і в коді, тож лише на місце."""
    WARN_BIGGER = True


# =====================================================================
#  GB: Kid Dracula (1993). Той самий рушій, що в Tiny Toon: LZSS Окумури (кільце 1 КБ від $3EE,
#  пробіли) і RLE: 00–3F нулі ×n (0 → 256), 40–7E байт ×(n&3F), 80–FE (n&7F) байтів як є, FF — кінець.
#  У тайлах RLE пише площинами: потік першої площини, 7F, потік другої. 
#  Тайли: списки записів по 4 байти [біт 6 — RLE | адреса hi & 3F][адреса lo][куди lo & F0 | біт 3 —
#  далі ще запис | банк − 6][куди hi]; LZSS — з розміром (u16) перед потоком.
#  Карти екранів: [адреса у VRAM] + RLE (7F — новий шматок: [адреса] і далі) у банку 5; на них указує код
#  (LD HL / CALL) або таблиці адрес (LD HL / RST 08 / CALL).
#  Карти рівнів: LZSS без розміру ($760 байтів) за таблицями адрес банку 5; блоки, всередині яких
#  починається інший блок, пропущено. Усе — лише заміна на місці.
# =====================================================================
_KD_LIST = _re.compile(rb'\x2a\xea(..)\x47\xe6\x3f\xf6\x40\x57\x5e\xd5\x23\x7e\xe6\x07\xc6(.)\xea', _re.S)
_KD_RLE = _re.compile(rb'\xfa\xff\x7f\xf5\xcd(..)\xd5\xcd(..)\xd1\xc3', _re.S)
_KD_LZ = _re.compile(rb'\xfa\xff\x7f\xf5\xea(..)\xaf\xea(..)\xcd(..)\xc3', _re.S)


def kd_map(r, o):
    """Карта: [адреса (u16)] + RLE (7F — новий шматок зі своєю адресою). (дані, кінець, сегменти) або None."""
    try:
        dst = r[o] | r[o + 1] << 8
    except IndexError:
        return None
    if not 0x8000 <= dst < 0xA000:
        return None
    y = tb_rle(r, o + 2)
    if not y or any(d is not None and not 0x8000 <= d < 0xA000 for d, _ in y[0]):
        return None
    segs = y[0]
    data = b''.join(d for _, d in segs)
    return data, y[1], [(len(b), segs[j + 1][0]) for j, (_, b) in enumerate(segs[:-1])]


def kd_map_compress(data, meta):
    meta = meta or {}
    return struct.pack('<H', meta.get('dst', 0x9800)) + tb_rle_compress(data, {'segs': meta.get('segs') or []})


def kd_scan(rom):
    r = bytes(rom)
    m = _KD_LIST.search(r, 0, 0x4000)
    if not m:
        return []
    nb = len(r) // 0x4000
    b0 = m.group(2)[0]
    F = lambda b, a: b * 0x4000 + a - 0x4000
    found = {}
    # списки тайлів
    ent = None
    for k in range(m.start(), max(0, m.start() - 8), -1):
        if r[k:k + 4] == b'\xfa\xff\x7f\xf5':
            ent = k
            break
    starts = set()
    if ent is not None:
        for q in _re.finditer(rb'\x21(..)[\xcd\xc3]' + _re.escape(struct.pack('<H', ent)), r, _re.S):
            a = q.group(1)[0] | q.group(1)[1] << 8
            if a < 0x4000:
                starts.add(a)
    seen = set()
    todo = sorted(starts)
    while todo:
        p = todo.pop()
        while p not in seen and p + 4 <= 0x4000:
            seen.add(p)
            x0, lo, x2, dh = r[p:p + 4]
            bk = b0 + (x2 & 7)
            if x0 & 0x80 or not 0x80 <= dh < 0xA0 or not 0 < bk < nb:
                break
            src = F(bk, ((x0 & 0x3F) | 0x40) << 8 | lo)
            if x0 & 0x40:
                y = tb_rle_data(r, src, {'inter': True})
                if y and (y[1] - 1) // 0x4000 == bk:
                    found.setdefault(src, ('kdrl', {'inter': True}))
            else:
                n = r[src] | r[src + 1] << 8
                y = tb_lz(r, src + 2, n) if 0 < n <= 0x2000 else None
                if y and (y[1] - 1) // 0x4000 == bk:
                    found.setdefault(src, ('kdlz', {'N': 1024, 'hdr': True}))
            if not x2 & 8:
                break
            p += 4
    # карти екранів: [адреса] + RLE у банку функції розпаковки (LD HL [/ RST 08 — таблиця адрес] / CALL)
    sw = {k.start(): k.group(1)[0] for k in _re.finditer(rb'\x3e(.)\xea\x45\x23\xc9', r[:0x4000], _re.S)}

    def add_map(o, bk):
        y = kd_map(r, o)
        if not y or not y[0] or (y[1] - 1) // 0x4000 != bk:
            return False
        meta = {'dst': r[o] | r[o + 1] << 8}
        if y[2]:
            meta['segs'] = tuple(y[2])
        found.setdefault(o, ('kdrl', meta))
        return True
    for q in _KD_RLE.finditer(r, 0, 0x4000):
        f = q.group(1)[0] | q.group(1)[1] << 8
        if f not in sw or not 0 < sw[f] < nb:
            continue
        bk = sw[f]
        e = q.start()
        for c in _re.finditer(rb'\x21(..)(\xcf)?(?:\x11..)?[\xcd\xc3]' + _re.escape(struct.pack('<H', e)), r, _re.S):
            a = c.group(1)[0] | c.group(1)[1] << 8
            if not 0x4000 <= a < 0x8000:
                continue
            if not c.group(2):
                add_map(F(bk, a), bk)
                continue
            lim = 0x8000
            i = a
            while i + 2 <= lim:
                t = r[F(bk, i)] | r[F(bk, i) + 1] << 8
                if not (a < t < 0x8000 and add_map(F(bk, t), bk)):
                    break
                lim = min(lim, t)
                i += 2
    # карти рівнів (LZSS $760 без розміру, таблиці адрес)
    lz = []
    lzent = {}
    for q in _KD_LZ.finditer(r, 0, 0x4000):
        lzent[q.start()] = q
    for q in _re.finditer(rb'\xcf\x01(..)\x11..\x3e.\xc3(..)', r[:0x4000], _re.S):
        e = q.group(2)[0] | q.group(2)[1] << 8
        if e not in lzent:
            continue
        n = q.group(1)[0] | q.group(1)[1] << 8
        sb = r.rfind(b'\x3e', max(0, q.start() - 0x30), q.start())
        tabs = [t.group(1)[0] | t.group(1)[1] << 8 for t in _re.finditer(rb'\x21(..)', r[max(0, q.start() - 12):q.start()], _re.S)]
        bk = None
        for k in range(q.start() - 3, max(0, q.start() - 0x40), -1):
            if r[k] in (0xCD, 0xC4, 0xCC) and (r[k + 1] | r[k + 2] << 8) in sw:
                bk = sw[r[k + 1] | r[k + 2] << 8]
                break
        if bk is None:
            bk = 5
        for t in tabs:
            if not 0x4000 <= t < 0x8000:
                continue
            for i in range(32):
                a = r[F(bk, t) + 2 * i] | r[F(bk, t) + 2 * i + 1] << 8
                if not t < a < 0x8000:
                    break
                o = F(bk, a)
                y = tb_lz(r, o, n)
                if not y or (y[1] - 1) // 0x4000 != bk:
                    break
                lz.append((o, y[1], n))
    lz = sorted(set(lz))
    for o, e, n in lz:
        if any(o2 != o and o < e2 and o2 < e for o2, e2, _n in lz):
            continue
        if any(o2 != o and o2 < e and o < o2 + 1 for o2 in found):
            continue
        found.setdefault(o, ('kdlz', {'N': 1024, 'n': n}))
    res = []
    end = 0
    for o in sorted(found):
        kind, meta = found[o]
        if o < end:
            continue
        x = kd_unpack(r, [o, 0, 0, kind, meta])
        if not x:
            continue
        res.append([o, len(x[0]), x[1], kind, meta])
        end = o + x[1]
    return res


def kd_unpack(rom, e):
    meta = e[4] or {}
    if e[3] == 'kdlz':
        return tb_unpack(rom, [e[0], 0, 0, 'tblz', meta])
    if meta.get('inter'):
        return tb_unpack(rom, [e[0], 0, 0, 'tbrl', meta])
    y = kd_map(rom, e[0])
    return (y[0], y[1] - e[0]) if y else None


def kd_pack(data, kind, meta):
    meta = meta or {}
    if kind == 'kdlz':
        return tb_pack(data, 'tblz', meta)
    if meta.get('inter'):
        return tb_rle_compress(data, meta)
    return kd_map_compress(data, meta)


class KonamiKDFmt(Fmt):
    """Kid Dracula (GB): адреси в списках записів, таблицях і коді — лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'На блок указують списки завантаження, таблиці й код гри: '
                    'його можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = kd_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  GBC: Ganbare Goemon: Hoshizorashi Dynamites Arawaru!! LZ.
#  [довжина блоку разом із заголовком (u16 LE), біт 15 — тайли збережено площинами] + команди:
#   00–7F c b  повтор 33 − (c>>2) байтів з відстані $400 − ((c&3)<<8 | b);
#   80–9F      31 − (c&$1F) байтів як є;      A0–BF  0xC1 − c пар (0, наступний байт);
#   C0–DF x    x × (0xE1 − c);   E1–FF  нулі × (0x101 − c);   E0 n  нулі × (0x101 − n).
#  Режим площин: кожні 16 байтів — спершу 8 молодших, потім 8 старших площин; гра їх переплітає.
#  Посилання: списки завантаження [F9–FE][банк][адреса][куди] … FF у коді гри та таблиці
#  6-байтових записів [банк][адреса][банк WRAM][куди] … FF (поступове розпакування).
#  Списки Rozpack не переписує, тож блоки замінюються лише на місці.
# =====================================================================
_GML_SIG = _re.compile(rb'\x2a\xfe\x80\x38.\xfe\xa0\x38.\xfe\xc0\x38.\xfe\xe0\x38.\xfe\xe1\x30', _re.S)


def gml_decode(r, o, maxo=0x8000, raw=False):
    try:
        ln = r[o] | (r[o + 1] & 0x7F) << 8
        mode = r[o + 1] >> 7
        end = o + ln
        if ln < 3 or end > len(r):
            return None
        q = o + 2
        out = bytearray()
        while q < end:
            c = r[q]
            q += 1
            if c < 0x80:
                off = ((c & 3) << 8 | r[q]) - 0x400
                q += 1
                if len(out) + off < 0:
                    return None
                for i in range(33 - (c >> 2)):
                    out.append(out[off])
            elif c < 0xA0:
                n = 31 - (c & 0x1F)
                if q + n > end:
                    return None
                out += r[q:q + n]
                q += n
            elif c < 0xC0:
                for i in range(0xC1 - c):
                    out.append(0)
                    out.append(r[q])
                    q += 1
            elif c < 0xE0:
                out += bytes((r[q],)) * (0xE1 - c)
                q += 1
            elif c == 0xE0:
                a = r[q]
                q += 1
                t = 0
                while True:
                    t += 30
                    a = (a + 0x1E) & 0xFF
                    if a >= 0xE1:
                        break
                out += bytes(t + 0x101 - a)
            else:
                out += bytes(0x101 - c)
            if len(out) > maxo:
                return None
        if q != end:
            return None
    except IndexError:
        return None
    if mode and not raw:
        if len(out) % 16:
            return None
        b = bytearray(out)
        for d in range(0, len(b), 16):
            b[d:d + 16:2] = out[d:d + 8]
            b[d + 1:d + 16:2] = out[d + 8:d + 16]
        out = b
    return bytes(out), ln


def gml_encode(data):
    d = bytes(data)
    n = len(d)
    INF = 1 << 30
    # найдовший повтор у кожній позиції
    ml = [0] * n
    md = [0] * n
    heads = {}
    for i in range(n - 1):
        key = d[i:i + 2]
        lst = heads.get(key)
        if lst:
            lim = min(33, n - i)
            best = 1
            bd = 0
            for s in reversed(lst):
                if i - s > 0x400:
                    break
                L = 2
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > best:
                    best, bd = L, i - s
                    if L == lim:
                        break
            if best >= 2:
                ml[i], md[i] = best, bd
        else:
            lst = heads[key] = []
        lst.append(i)
        if len(lst) > 512:
            del lst[:256]
    # довжини серій однакових байтів і пар (0, x)
    run = [1] * (n + 1)
    run[n] = 0
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]:
            run[i] = run[i + 1] + 1
    pr = [0] * (n + 2)
    for i in range(n - 2, -1, -1):
        if d[i] == 0:
            pr[i] = pr[i + 2] + 1 if i + 3 < n + 1 else 1
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = INF, None
        for k in range(1, min(31, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < c:
                c, h = v, ('L', k)
        for L in range(2, ml[i] + 1):
            v = 2 + cost[i + L]
            if v < c:
                c, h = v, ('M', L)
        R = run[i]
        if R >= 2:
            if d[i] == 0:
                for L in range(2, min(R, 257) + 1):
                    v = (1 if L <= 32 else 2) + cost[i + L]
                    if v < c:
                        c, h = v, ('Z', L)
            else:
                for L in range(2, min(R, 33) + 1):
                    v = 2 + cost[i + L]
                    if v < c:
                        c, h = v, ('R', L)
        P = min(pr[i], 33, (n - i) // 2)
        for k in range(2, P + 1):
            v = 1 + k + cost[i + 2 * k]
            if v < c:
                c, h = v, ('P', k)
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    while i < n:
        t, k = how[i]
        if t == 'L':
            out.append(0x80 | (31 - k))
            out += d[i:i + k]
            i += k
        elif t == 'M':
            off = 0x400 - md[i]
            out += bytes((((33 - k) << 2) | off >> 8, off & 0xFF))
            i += k
        elif t == 'Z':
            out += bytes((0x101 - k,)) if k <= 32 else bytes((0xE0, 0x101 - k))
            i += k
        elif t == 'R':
            out += bytes((0xE1 - k, d[i]))
            i += k
        else:
            out.append(0xC1 - k)
            out += d[i + 1:i + 2 * k:2]
            i += 2 * k
    return bytes(out)


def gml_pack(data, mode):
    d = bytes(data)
    if mode:
        if len(d) % 16:
            raise ValueError('Розмір має бути кратним 16 байтам (цілі тайли).')
        b = bytearray(d)
        for k in range(0, len(d), 16):
            b[k:k + 8] = d[k:k + 16:2]
            b[k + 8:k + 16] = d[k + 1:k + 16:2]
        d = bytes(b)
    body = gml_encode(d)
    ln = len(body) + 2
    if ln > 0x7FFF:
        raise ValueError('Стиснений блок задовгий (понад 32 КБ).')
    return struct.pack('<H', ln | (0x8000 if mode else 0)) + body


def _gml_at(r, nb, bk, s):
    if not (0 < bk < nb and 0x4000 <= s < 0x8000):
        return None
    o = bk * 0x4000 + s - 0x4000
    ln = r[o] | (r[o + 1] & 0x7F) << 8
    if (o & 0x3FFF) + ln > 0x4000:
        return None
    return o if gml_decode(r, o) else None


def gml_scan(rom):
    r = bytes(rom)
    if not _GML_SIG.search(r, 0, 0x4000):
        return []
    nb = len(r) // 0x4000
    refs = {}
    # списки [F9–FE] + записи … FF
    for st in range(0x4000, len(r) - 6):
        if r[st] not in (0xF9, 0xFA, 0xFC, 0xFE):
            continue
        i = st
        cmd = None
        got = []
        ok = False
        while i + 7 <= len(r):
            b = r[i]
            if b == 0xFF:
                ok = True
                break
            if b >= 0xF9:
                cmd = b - 0xF9
                i += 1
            if cmd in (0, 1, 3):
                bk, sl, sh, dl, dh = r[i:i + 5]
                dd = dl | dh << 8
                if cmd == 3:
                    good = dd == 0xFFFF or 0xC000 <= dd < 0xE000
                else:
                    good = dd == 0xFFFF or 0x8000 <= (dd | 0x8000) < 0xA000
                o = _gml_at(r, nb, bk, sl | sh << 8) if good else None
                if o is None:
                    break
                got.append((o, i))
                i += 5
            elif cmd == 5:
                bk, sl, sh, wb, dl, dh = r[i:i + 6]
                dd = dl | dh << 8
                good = wb < 8 and (dd == 0xFFFF or 0xC000 <= dd < 0xE000)
                o = _gml_at(r, nb, bk, sl | sh << 8) if good else None
                if o is None:
                    break
                got.append((o, i))
                i += 6
            elif cmd == 2:
                if not (0 < r[i] < nb and 0x4000 <= (r[i + 1] | r[i + 2] << 8) < 0x8000):
                    break
                i += 7
            elif cmd == 4:
                i += 5 if r[i + 5] & 0x80 else 6
            else:
                break
        if ok:
            for o, p in got:
                refs.setdefault(o, set()).add(p)
    # таблиці 6-байтових записів … FF
    ends = [m.start() for m in _re.finditer(b'\xff', r)]
    for e in ends:
        p = e - 6
        got = []
        while p >= 0x4000:
            b = r[p]
            if b >= 0xF0:
                if b == 0xFF:
                    break
                p -= 6
                continue
            bk, sl, sh, wb, dl, dh = r[p:p + 6]
            dd = dl | dh << 8
            if not (wb < 8 and 0xC000 <= dd < 0xE000):
                break
            o = _gml_at(r, nb, bk, sl | sh << 8)
            if o is None or r[o + 1] & 0x80:
                break
            got.append((o, p))
            p -= 6
        for o, q in got:
            refs.setdefault(o, set()).add(q)
    # блоки без власного посилання, що йдуть суцільним ланцюжком між знайденими (гра читає їх підряд)
    found = {}
    for o in refs:
        x = gml_decode(r, o)
        found[o] = x[1]
    extra = []
    for s0 in sorted(set(o + l for o, l in found.items()) | set(range(0x4000, len(r), 0x4000))):
        o = s0
        ch = []
        while o not in found and (o & 0x3FFF) + 2 <= 0x4000:
            x = gml_decode(r, o)
            if not x or (o & 0x3FFF) + x[1] > 0x4000 or len(x[0]) < 16:
                ch = []
                break
            ch.append(o)
            o += x[1]
        if ch and o in found:
            extra += ch
    for o in extra:
        refs.setdefault(o, set())
    res = []
    end = 0
    for o in sorted(refs):
        if o < end:
            continue
        x = gml_decode(r, o)
        res.append([o, len(x[0]), x[1], 'gmlz', {'mode': r[o + 1] >> 7, 'refs': tuple(sorted(refs[o]))}])
        end = o + x[1]
    return res


class KonamiGMFmt(Fmt):
    """Goemon (GBC): блоки перелічено в списках завантаження, які Rozpack не переписує, — лише на місце."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить ці блоки через свої списки завантаження (банк і адреса), '
                    'які Rozpack не переписує: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = gml_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def _kmd_padded(rom, res):
    """Блоки Mega Drive вирівняні на парну адресу: байт 00 після блоку непарної довжини — його вирівнювання.
    Його рахуємо в місце блоку, щоб той самий стиснений блок (з вирівнюванням) поміщався на місце."""
    st = {e[0] for e in res}
    k3 = kmd3_present(rom)
    for e in res:
        # [розмір][потік з кільцем 1 КБ], що дає рівно «розмір» байтів — це kmd3, а не kmd0
        # (Tiny Toon: Acme All-Stars, LEA адреса,A5 / MOVE.W (A5)+,D0 / JSR розпаковувач)
        if k3 and e[3] == 'kmd0':
            x = kmd3_decompress(rom, e[0])
            if x and len(x[0]) >= 32:
                e[1], e[2], e[3] = len(x[0]), x[1], 'kmd3'
                if len(e) > 4:
                    e[4] = None

        o, c = e[0], e[2]
        if (o + c) & 1 and o + c < len(rom) and rom[o + c] == 0 and (o + c + 1 in st or (o + c + 1) not in st):
            e[2] = c + 1
    return res


# =====================================================================
#  GBC: Yu-Gi-Oh! Dark Duel Stories. LZSS Окумури: кільце 1 КБ із пробілами, запис із $3DE,
#  прапорці молодшим бітом уперед (1 — байт як є), посилання lo, hi: позиція lo | ((hi>>5)&3)<<8,
#  довжина (hi&31)+3 (3–34). Розміру в потоці немає: гра просить скільки треба (таблиця архівів
#  [банк][функція][розмір]); кожна функція — таблиці адрес і банків блоків. Справжня довжина блоку —
#  там, де потік доходить до початку наступного. Лише заміна на місці.
# =====================================================================
_YG_DISP = _re.compile(rb'\x21(..)\x09\x2a\x66\x6f\x2a\xcd', _re.S)
_YG_FN = _re.compile(rb'\xf5\xe5\x21(..)\x09\x56\xcb\x21\xcb\x10\x21(..)\x09\x2a\x46\x4f\xe1\xf1\xc9', _re.S)
_YG_FN2 = _re.compile(rb'\x01(..)\x16(.)', _re.S)
_YG_SIG = bytes.fromhex('11ded30e80cd')


def yg_profile(r, o, maxs):
    """(дані, [(вихід, спожито)]) до maxs байтів виводу або до кінця ROM."""
    ring = bytearray(b' ' * 1024)
    rp = 0x3DE
    out = bytearray()
    p = o
    prof = []
    n = len(r)
    while len(out) < maxs:
        if p >= n:
            break
        f = r[p]
        p += 1
        for k in range(8):
            if f >> k & 1:
                if p >= n:
                    return bytes(out), prof
                v = r[p]
                p += 1
                out.append(v)
                ring[rp] = v
                rp = (rp + 1) & 1023
            else:
                if p + 2 > n:
                    return bytes(out), prof
                lo, hi = r[p], r[p + 1]
                p += 2
                pos = lo | ((hi >> 5) & 3) << 8
                for j in range((hi & 31) + 3):
                    v = ring[(pos + j) & 1023]
                    out.append(v)
                    ring[rp] = v
                    rp = (rp + 1) & 1023
            prof.append((len(out), p - o))
            if len(out) >= maxs:
                break
    return bytes(out), prof


def yg_decode(r, o, size):
    d, prof = yg_profile(r, o, size)
    if len(d) < size:
        return None
    c = next(c for n, c in prof if n >= size)
    return d[:size], c


def yg_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    base = 0x3DE
    buf = b' ' * base + d
    L = len(buf)
    heads = {}
    best = [None] * L
    for i in range(L - 2):
        k = buf[i:i + 3]
        lst = heads.get(k)
        if i >= base and lst:
            bl = bo = 0
            lim = min(34, L - i)
            for j in reversed(lst):
                if i - j > 1023:
                    break
                m = 3
                while m < lim and buf[j + m] == buf[i + m]:
                    m += 1
                if m > bl:
                    bl, bo = m, j
                    if m == lim:
                        break
            if bl >= 3:
                best[i] = (bl, bo)
        if lst is None:
            heads[k] = lst = []
        lst.append(i)
        if len(lst) > 1024:
            del lst[:512]
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], None
        b = best[base + i]
        if b:
            for m in range(3, min(b[0], n - i) + 1):
                v = 17 + cost[i + m]
                if v < c:
                    c, h = v, (m, b[1])
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        for k in range(8):
            if i >= n:
                break
            h = how[i]
            if h is None:
                out[fp] |= 1 << k
                out.append(d[i])
                i += 1
            else:
                m, j = h
                pos = j & 1023                  # позиція в кільці: віртуальний індекс = кільце
                out += bytes((pos & 0xFF, (pos >> 8) << 5 | (m - 3)))
                i += m
    return bytes(out)


def yg_scan(rom):
    r = bytes(rom)
    if r.find(_YG_SIG, 0, 0x4000) < 0:
        return []
    m = _YG_DISP.search(r, 0, 0x4000)
    if not m:
        return []
    T = m.group(1)[0] | m.group(1)[1] << 8
    nb = len(r) // 0x4000
    arch = {}
    for i in range(64):
        p = r[T + 2 * i] | r[T + 2 * i + 1] << 8
        if not 0x100 <= p < 0x3FF0:
            break
        bk, fn, sz = r[p], r[p + 1] | r[p + 2] << 8, r[p + 3] | r[p + 4] << 8
        if 0 < bk < nb and 0x4000 <= fn < 0x8000 and sz:
            arch[(bk, fn)] = max(arch.get((bk, fn), 0), sz)
    blocks = {}
    for (bk, fn), sz in arch.items():
        o = bk * 0x4000 + fn - 0x4000
        f = _YG_FN.match(r, o)
        if f:
            BT = f.group(1)[0] | f.group(1)[1] << 8
            PT = f.group(2)[0] | f.group(2)[1] << 8
            if not 0x4000 <= PT < BT < 0x8000:
                continue
            for i in range((BT - PT) // 2):
                q = bk * 0x4000 + PT - 0x4000 + 2 * i
                a = r[q] | r[q + 1] << 8
                b = r[bk * 0x4000 + BT - 0x4000 + i]
                if 0 < b < nb and 0x4000 <= a < 0x8000:
                    x = b * 0x4000 + a - 0x4000
                    blocks[x] = max(blocks.get(x, 0), sz)
        else:
            for g in _YG_FN2.finditer(r, o, o + 0x14):
                a, b = g.group(1)[0] | g.group(1)[1] << 8, g.group(2)[0]
                if 0 < b < nb and 0x4000 <= a < 0x8000:
                    x = b * 0x4000 + a - 0x4000
                    blocks[x] = max(blocks.get(x, 0), sz)
    starts = sorted(blocks)
    res = []
    for k, o in enumerate(starts):
        lim = (o // 0x4000 + 1) * 0x4000
        nxt = starts[k + 1] if k + 1 < len(starts) and starts[k + 1] < lim else None
        d, prof = yg_profile(r[:lim], o, blocks[o])
        size = None
        if nxt is not None:
            for nn, c in prof:
                if c == nxt - o:
                    size = nn
                    break
                if c > nxt - o:
                    break
        if size is None:
            ok = [nn for nn, c in prof if (nxt is None or c <= nxt - o)]
            if not ok:
                continue
            size = ok[-1]
        x = yg_decode(r, o, size)
        if x and size >= 16:
            res.append([o, size, x[1], 'ygoz', {'n': size}])
    return res


class KonamiYGFmt(Fmt):
    """Адреси — у таблицях архівів: лише заміна на місці, розмір даних незмінний."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = yg_decode(app.rom, e[0], e[1])
        return [e[0], e[1], x[1], 'ygoz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Sunset Riders (SNES, LoROM): 'ksrz'. Потік команд до байта 00 у буфер WRAM:
#   01 k — $22 + k нулів;  02–3F b x… — (c & $1F) + 2 пар «b, x»;
#   40–5F lo hi — (c & $1F) байтів (0 — 256) з позиції lo|hi уже розпакованого (від початку буфера);
#   60–7F lo hi — слово × ((c & $1F) + 2);  80–9F — (c & $1F) + 1 байтів як є;
#   A0–BF — (c & $1F) + 1 пар «00, x»;  C0–DF b — байт × ((c & $1F) + 2);  E0–FF — нулі × ((c & $1F) + 2).
#  Записи завантаження в банку $9F: [прапорці 2][VRAM 2][буфер 2][адреса 2][банк] (+4 байти, якщо прапорці & 8).
# =====================================================================
_KSR_SIG = _re.compile(rb'\xb1\x4a\xf0.\xc8\xc9\x02\x90.\xc9\x40\x90.\xc9\x60\x90.\xc9\x80\xb0\x03\x82', _re.S)
_KSR_REC = _re.compile(rb'\xbf\x08\x00(.)\x85\xd4', _re.S)


def ksr_decode(r, o, maxo=0x10000):
    try:
        q = o
        out = bytearray()
        while True:
            c = r[q]
            q += 1
            if not c:
                return bytes(out), q - o
            n = c & 0x1F
            if c == 1:
                out += bytes(0x22 + r[q])
                q += 1
            elif c < 0x40:
                b = r[q]
                q += 1
                for _ in range(n + 2):
                    out.append(b)
                    out.append(r[q])
                    q += 1
            elif c < 0x60:
                off = r[q] | r[q + 1] << 8
                q += 2
                for i in range(n or 256):
                    if off + i >= len(out):
                        return None
                    out.append(out[off + i])
            elif c < 0x80:
                out += bytes(r[q:q + 2]) * (n + 2)
                q += 2
            elif c < 0xA0:
                if q + n + 1 > len(r):
                    return None
                out += r[q:q + n + 1]
                q += n + 1
            elif c < 0xC0:
                for _ in range(n + 1):
                    out.append(0)
                    out.append(r[q])
                    q += 1
            elif c < 0xE0:
                out += bytes((r[q],)) * (n + 2)
                q += 1
            else:
                out += bytes(n + 2)
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def ksr_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір розпакованих даних має бути від 1 до 65535 байтів.')
    # довжини серій
    run = [0] * (n + 1)            # однакові байти від i
    for i in range(n - 1, -1, -1):
        run[i] = run[i + 1] + 1 if i + 1 < n and d[i + 1] == d[i] else 1
    ev = [0] * (n + 2)             # однакові байти через один (d[i], d[i+2], …), пара має бути повною
    for i in range(n - 1, -1, -1):
        ev[i] = (ev[i + 2] + 1 if i + 2 < n and d[i + 2] == d[i] else 1) if i + 1 < n else 0
    wr = [0] * (n + 2)             # повтори слова від i
    for i in range(n - 1, -1, -1):
        wr[i] = (wr[i + 2] + 1 if i + 3 < n and d[i + 2] == d[i] and d[i + 3] == d[i + 1] else 1) if i + 1 < n else 0
    # повтори з будь-якої попередньої позиції
    ml = [0] * n
    mo = [0] * n
    heads = {}
    pl = po = 0
    for i in range(n):
        bl = bo = 0
        if pl > 1:
            bl, bo = pl - 1, po + 1
        key = d[i:i + 3]
        if len(key) == 3:
            lst = heads.get(key)
            if lst:
                c = 0
                for s in reversed(lst):
                    c += 1
                    if c > 256 or bl >= 256:
                        break
                    if bl and (i + bl >= n or d[s + bl] != d[i + bl]):
                        continue
                    L = 0
                    while L < 256 and i + L < n and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bo = L, s
                lst.append(i)
            else:
                heads[key] = [i]
        ml[i], mo[i] = (bl, bo) if bl >= 3 else (0, 0)
        pl, po = bl, bo
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        h = None
        for k in range(1, min(32, n - i) + 1):            # байти як є
            v = 1 + k + cost[i + k]
            if v < best:
                best, h = v, ('L', k)
        r_ = run[i]
        if d[i] == 0:
            for k in range(2, min(r_, 33) + 1):
                v = 1 + cost[i + k]
                if v < best:
                    best, h = v, ('Z', k)
            if r_ >= 0x22:
                k = min(r_, 0x22 + 255)
                v = 2 + cost[i + k]
                if v < best:
                    best, h = v, ('Z1', k)
        elif r_ >= 2:
            for k in (2, min(r_, 33)):
                v = 2 + cost[i + k]
                if v < best:
                    best, h = v, ('F', k)
        e_ = ev[i]
        if e_ >= 2:
            for m in range(2, min(e_, 33) + 1):
                v = 2 + m + cost[i + 2 * m]
                if v < best:
                    best, h = v, ('P', m)
        if d[i] == 0 and e_ >= 1:
            for m in range(1, min(e_, 32) + 1):
                v = 1 + m + cost[i + 2 * m]
                if v < best:
                    best, h = v, ('PZ', m)
        w_ = wr[i]
        if w_ >= 2:
            for m in (2, min(w_, 33)):
                v = 3 + cost[i + 2 * m]
                if v < best:
                    best, h = v, ('W', m)
        L0 = ml[i]
        if L0 >= 3:
            for L in list(range(3, min(L0, 31) + 1)) + ([256] if L0 >= 256 else []):
                v = 3 + cost[i + L]
                if v < best:
                    best, h = v, ('C', L)
        cost[i], how[i] = best, h
    out = bytearray()
    i = 0
    while i < n:
        t, k = how[i]
        if t == 'L':
            out.append(0x80 | (k - 1))
            out += d[i:i + k]
            i += k
        elif t == 'Z':
            out.append(0xE0 | (k - 2))
            i += k
        elif t == 'Z1':
            out += bytes((1, k - 0x22))
            i += k
        elif t == 'F':
            out += bytes((0xC0 | (k - 2), d[i]))
            i += k
        elif t == 'P':
            out += bytes((0x20 | (k - 2), d[i]))
            out += d[i + 1:i + 2 * k:2]
            i += 2 * k
        elif t == 'PZ':
            out.append(0xA0 | (k - 1))
            out += d[i + 1:i + 2 * k:2]
            i += 2 * k
        elif t == 'W':
            out += bytes((0x60 | (k - 2), d[i], d[i + 1]))
            i += 2 * k
        else:
            o_ = mo[i]
            out += bytes((0x40 | (k & 0x1F), o_ & 0xFF, o_ >> 8))
            i += k
    out.append(0)
    return bytes(out)


def ksr_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r) or not _KSR_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    m = _KSR_REC.search(b)
    if not m:
        return []
    bank = m.group(1)[0]
    lo_ = (bank & 0x7F) * 0x8000
    hi_ = min(len(b), lo_ + 0x8000)

    def lor(v):
        if (v & 0xFFFF) < 0x8000:
            return None
        o = ((v >> 16) & 0x7F) * 0x8000 + (v & 0x7FFF)
        return o if o < len(b) else None
    cache = {}

    def rec(p):
        if p < lo_ or p + 9 > hi_:
            return None
        if p in cache:
            return cache[p]
        res = None
        fl = b[p] | b[p + 1] << 8
        bk = b[p + 8]
        if fl <= 0xFF and 0x80 <= bk < 0xC0:
            o = lor(bk << 16 | b[p + 6] | b[p + 7] << 8)
            if o is not None:
                x = ksr_decode(b, o)
                if x and len(x[0]) >= 16:
                    res = (o, fl, x)
        cache[p] = res
        return res
    found = {}
    for p in range(lo_, hi_ - 9):
        x = rec(p)
        if not x:
            continue
        ln = 13 if x[1] & 8 else 9
        ok = rec(p + ln) or (p + ln + 1 < hi_ and b[p + ln] == 0xFF and b[p + ln + 1] == 0xFF)
        if not ok:
            for k in (9, 13):
                y = rec(p - k)
                if y and (13 if y[1] & 8 else 9) == k:
                    ok = True
                    break
        if ok:
            found.setdefault(x[0], [x[2], []])[1].append(hdr + p + 6)
    res = []
    end = -1
    # з перекритих — довший
    sel = sorted(found.items(), key=lambda t: -t[1][0][1])
    taken = []
    for o, (x, ps) in sel:
        if any(o < e and s < o + x[1] for s, e in taken):
            continue
        taken.append((o, o + x[1]))
        res.append([hdr + o, len(x[0]), x[1], 'ksrz', {'refs': ps}])
    return sorted(res)


class KonamiSRFmt(Fmt):
    """Адреси — у записах завантаження (банк $9F): блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def bank_size(self, dlg):
        return 0x8000            # потік читається через (адреса),Y у межах одного банку LoROM

    def target_problem(self, dlg, tgt):
        if tgt - snes_copier_header(dlg.app.rom) >= 0x3F0000:
            return ('Блок має лежати в межах 4 МБ ROM (LoROM).', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x800000 | (o // 0x8000) << 16 | 0x8000 | (o & 0x7FFF)
        n = 0
        for p in (entry[4] or {}).get('refs', ()):
            if p in ptrs:
                app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16))
                n += 1
        return n

    def reprobe(self, app, e):
        x = ksr_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'ksrz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ksr_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'ksrz', entry[4]]] if x else []


# =====================================================================
#  SNES: Axelay — LZ із бітами-прапорцями, що йдуть упереміш із байтами (старший біт першим).
#    1 + байт                       — байт як є;
#    0 0 nn + байт b                — копія nn+2 байтів з відстані 256−b (1–256);
#    0 1 + b0 b1                    — відстань 8192 − (b0<<5 | b1>>3); довжина (b1&7)+2, а якщо b1&7 = 0 —
#                                     ще байт c: c = 0 — кінець, інакше c+1 байтів.
#  Заголовка немає. Розпаковувач $00:8922: X = адреса, A = банк<<8 | банк призначення, Y = куди.
#  Адреси — у коді (LDX #адреса / LDA #банк / XBA / LDY # / LDA # / JSL); блоки здебільшого йдуть
#  один за одним, тож Rozpack знаходить і ті, що йдуть за ними.
# =====================================================================
_KAX_SIG = bytes.fromhex('a7e0eb4a4a4a0900e085e9')
_KAX_CALL = _re.compile(rb'\xa2(..)\xa9(.)\xeb\xa0..\xa9.\x22(..)[\x00\x80]', _re.S)


def kax_decode(r, p, maxo=0x10000, v=0):
    n = len(r)
    q = p
    out = bytearray()
    f = 0
    c = 0
    try:
        while True:
            if not c:
                f = r[q]
                q += 1
                c = 8
            c -= 1
            b = (f >> 7) ^ v
            f = (f << 1) & 0xFF
            if b:
                out.append(r[q])
                q += 1
                continue
            if not c:
                f = r[q]
                q += 1
                c = 8
            c -= 1
            b = (f >> 7) ^ v
            f = (f << 1) & 0xFF
            if b:
                b0 = r[q]
                b1 = r[q + 1]
                q += 2
                if v:
                    d = 4096 - ((b0 << 4) | (b1 >> 4))
                    L = b1 & 15
                else:
                    d = 8192 - ((b0 << 5) | (b1 >> 3))
                    L = b1 & 7
                if L:
                    L += 2
                else:
                    L = r[q]
                    q += 1
                    if not L:
                        break
                    L += 1
            else:
                nn = 0
                for _ in range(2):
                    if not c:
                        f = r[q]
                        q += 1
                        c = 8
                    c -= 1
                    nn = (nn << 1) | (f >> 7)
                    f = (f << 1) & 0xFF
                d = 256 - r[q]
                q += 1
                L = nn + 2
            s = len(out) - d
            if s < 0:
                return None
            for i in range(L):
                out.append(out[s + i])
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    if q > n:
        return None
    return bytes(out), q


def kax_encode(data, v=0, size=None):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    W = 4096 if v else 8192             # найбільша відстань
    NL = 17 if v else 9                 # найбільша довжина без додаткового байта
    heads = {}
    ml = [0] * n
    md = [0] * n
    sh = [0] * n
    shd = [0] * n
    for i in range(n):
        if i + 2 <= n:
            key = d[i:i + 2]
            lst = heads.get(key)
            if lst:
                lim = min(256, n - i)
                bl = 0
                cnt = 0
                for s in reversed(lst):
                    dist = i - s
                    if dist > W:
                        break
                    cnt += 1
                    if cnt > 1024:
                        break
                    if dist <= 256 and sh[i] < 5:
                        L = 2
                        while L < 5 and i + L < n and d[s + L] == d[i + L]:
                            L += 1
                        if L > sh[i]:
                            sh[i] = L
                            shd[i] = dist
                    if bl and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = 2
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl = L
                        ml[i] = L
                        md[i] = dist
                        if L == lim and sh[i] >= min(5, lim):
                            break
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = ('l',)
        for L in range(2, sh[i] + 1):
            cv = 12 + cost[i + L]
            if cv < c:
                c, h = cv, ('s', L, shd[i])
        for L in range(2, ml[i] + 1):
            cv = (18 if L <= NL else 26) + cost[i + L]
            if cv < c:
                c, h = cv, ('g', L, md[i])
        cost[i] = c
        how[i] = h
    out = bytearray()
    st = {'fp': -1, 'k': 0}

    def bit(b):
        if not st['k']:
            st['fp'] = len(out)
            out.append(0)
            st['k'] = 8
        st['k'] -= 1
        if b:
            out[st['fp']] |= 1 << st['k']

    def long_ref(dist, cval, extra=None):
        bit(v)
        bit(1 ^ v)
        o = W - dist
        if v:
            out.append(o >> 4)
            out.append(((o & 15) << 4) | cval)
        else:
            out.append(o >> 5)
            out.append(((o & 31) << 3) | cval)
        if extra is not None:
            out.append(extra)
    # токени з формами: l — байт, s — короткий повтор, gn — повтор у 2 байти, ge — у 3 байти
    T = []
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'l':
            T.append(['l', 1, 0])
            i += 1
        elif h[0] == 's':
            T.append(['s', h[1], h[2]])
            i += h[1]
        else:
            T.append(['gn' if 3 <= h[1] <= NL else 'ge', h[1], h[2]])
            i += h[1]
    if size is not None:
        # точна довжина (блок у ланцюжку): довжина = байти даних + ceil(біти прапорців / 8)
        FB = {'l': (1, 1), 's': (1, 4), 'gn': (2, 2), 'ge': (3, 2)}
        D = 3 + sum(FB[t[0]][0] for t in T)
        F = 2 + sum(FB[t[0]][1] for t in T)
        if D + (F + 7) // 8 > size:
            raise ValueError('Стиснені дані на %d байт довші за місце блоку в ланцюжку.' % (D + (F + 7) // 8 - size))
        idx = {'gn': [], 's': []}
        for k, t in enumerate(T):
            if t[0] in idx:
                idx[t[0]].append(k)
        while D + (F + 7) // 8 < size:
            cur = D + (F + 7) // 8
            best = None
            # (з форми, у форму, ΔD, ΔF)
            for fr, to, dd, df in (('gn', 'ge', 1, 0), ('s', 'gn', 1, -2), ('s', 'ge', 2, -2)):
                if not idx[fr]:
                    continue
                if to == 'gn' and T[idx[fr][-1]][1] < 3:
                    continue
                nl = D + dd + (F + df + 7) // 8
                if cur < nl <= size and (best is None or nl > best[0]):
                    best = (nl, fr, to, dd, df)
            if best is None:
                # короткий повтор з 2 байтів → 2 байти як є
                ks = [k for k in idx['s'] if T[k][1] == 2]
                if ks and D + 1 + (F - 2 + 7) // 8 <= size:
                    k = ks[-1]
                    idx['s'].remove(k)
                    T[k] = ['l2', 2, 0]
                    D += 1
                    F -= 2
                    continue
                raise ValueError('Не вдається доповнити стиснені дані до %d байтів (виходить %d).' % (size, cur))
            nl, fr, to, dd, df = best
            k = idx[fr].pop()
            T[k][0] = to
            if to == 'gn':
                idx['gn'].append(k)
            D += dd
            F += df
    i = 0
    for t in T:
        f, L, dd = t
        if f == 'l':
            bit(1 ^ v)
            out.append(d[i])
        elif f == 'l2':
            bit(1 ^ v)
            out.append(d[i])
            bit(1 ^ v)
            out.append(d[i + 1])
        elif f == 's':
            bit(v)
            bit(v)
            bit((L - 2) >> 1)
            bit((L - 2) & 1)
            out.append(256 - dd)
        elif f == 'gn':
            long_ref(dd, L - 2)
        else:
            long_ref(dd, 0, L - 1)
        i += L
    long_ref(W, 0, 0)              # кінець
    if size is not None and len(out) != size:
        raise ValueError('Стиснені дані мають займати рівно %d байтів (за блоком іде наступний), а виходить %d.'
                         % (size, len(out)))
    return bytes(out)


def kax_scan(rom):
    r = bytes(rom)
    if r.find(_KAX_SIG) < 0:
        return []
    hdr = snes_copier_header(r)
    fn = r.find(_KAX_SIG) - 0xC1 - hdr                  # початок розпаковувача ($8922 у Axelay)
    ent = 0x8000 | (fn & 0x7FFF)
    refs = {}
    for m in _KAX_CALL.finditer(r):
        if (m.group(3)[0] | m.group(3)[1] << 8) != ent:
            continue
        a = m.group(1)[0] | m.group(1)[1] << 8
        if a < 0x8000:
            continue
        o = hdr + (m.group(2)[0] & 0x7F) * 0x8000 + a - 0x8000
        if o < len(r):
            refs.setdefault(o, []).append(m.start())
    blocks = {}

    def good(o, x):
        return x and len(x[0]) >= 64 and (x[1] - 1 - hdr) // 0x8000 == (o - hdr) // 0x8000

    for s in sorted(refs):
        p = s
        while p not in blocks:
            x = kax_decode(r, p)
            if not (x if p in refs else good(p, x)):
                break
            blocks[p] = (len(x[0]), x[1] - p)
            p = x[1]
    res = []
    for p in sorted(blocks):
        s, c = blocks[p]
        res.append([p, s, c, 'kaxl', {'refs': tuple(refs.get(p, ()))}])
    return res


class KonamiAxFmt(Fmt):
    """Axelay: адреса блоку в коді — тоді блок можна переносити (Rozpack перепише код);
    блоки, на які вказівника в коді немає (йдуть за іншими), — лише на місце оригіналу."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._meta(dlg.entry).get('refs')

    def in_place_why(self, dlg):
        return 'адреси блоку в коді гри не знайдено'

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return kax_encode(data)

    def target_problem(self, dlg, tgt):
        hdr = snes_copier_header(dlg.app.rom)
        n = len(kax_encode(dlg.cur_data()))
        if (tgt - hdr) // 0x8000 != (tgt - hdr + n - 1) // 0x8000:
            return ('Блок не може переходити межу банку SNES (32 КБ): розпаковувач гри не міняє банк.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        o = target - hdr
        k = 0
        for p in ptrs:
            app.rom[p + 1] = (o & 0x7FFF) & 0xFF
            app.rom[p + 2] = 0x80 | ((o & 0x7FFF) >> 8)
            app.rom[p + 4] = (app.rom[p + 4] & 0x80) | (o // 0x8000)
            k += 1
        return k

    def reprobe(self, app, e):
        x = kax_decode(app.rom, e[0])
        if not x:
            return None
        return [e[0], len(x[0]), x[1] - e[0], 'kaxl', e[4]]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = kax_decode(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1] - target, 'kaxl', dict(self._meta(entry))]]


# =====================================================================
#  SNES: Sparkster — той самий LZ, що й в Axelay, але з оберненими першими двома бітами і 12-бітною
#  відстанню:  0 + байт — байт як є;  1 1 nn + b — nn+2 байтів з відстані 256−b;
#  1 0 + b0 b1 — відстань 4096 − (b0<<4 | b1>>4), довжина (b1&15)+2, а якщо 0 — ще байт c
#  (0 — кінець, інакше c+1).  Розпаковувач $84:BB0E (X = адреса, A = банк<<8 | банк призначення,
#  Y = куди); вхід $84:BB30 продовжує читати з місця, де закінчився попередній блок (ланцюжки).
#  Адреси — у таблиці завантажень ($81:9EEA, записи по 10 байтів: звідки 3, куди 3, розмір, VRAM)
#  і в коді (LDX/LDA/XBA/LDY/LDA/JSL). Блоки в ланцюжку — лише на місці й тієї самої довжини.
# =====================================================================
_KSP_SIG = bytes.fromhex('a75feb4a4a4a4a0900f08568')
_KSP_B = bytes.fromhex('846b8400e220eba00080a97e22')


def ksp_decode(r, p, maxo=0x10000):
    return kax_decode(r, p, maxo, v=1)


def ksp_scan(rom):
    r = bytes(rom)
    sp = r.find(_KSP_SIG)
    if sp < 0:
        return []
    hdr = snes_copier_header(r)
    fn = sp - 0xC9
    ent = bytes((fn & 0xFF, 0x80 | (fn >> 8 & 0x7F), 0x80 | ((fn - hdr) >> 15)))
    refs = {}

    def add(o, kind, p):
        if 0 <= o < len(r):
            refs.setdefault(o, []).append((kind, p))

    def off(lo, hi, b):
        return hdr + (b & 0x7F) * 0x8000 + ((hi << 8 | lo) & 0x7FFF)

    m = _re.search(rb'\xbf(..)(.)\x85\x5f\xbf', r, _re.S)
    if m:
        t = hdr + (m.group(2)[0] & 0x7F) * 0x8000 + ((m.group(1)[0] | m.group(1)[1] << 8) & 0x7FFF)
        for i in range(256):
            e = r[t + 10 * i:t + 10 * i + 10]
            if len(e) < 10 or e[5] not in (0, 0x7E, 0x7F):
                break
            if e[1] >= 0x80 and e[2] >= 0x80:
                add(off(e[0], e[1], e[2]), 't', t + 10 * i)
    for mm in _re.finditer(rb'\xa2(..)\xa9(.)\xeb\xa0..\xa9[\x7e\x7f]\x22' + _re.escape(ent), r, _re.S):
        if mm.group(1)[1] >= 0x80:
            add(off(mm.group(1)[0], mm.group(1)[1], mm.group(2)[0]), 'c', mm.start())
    q = r.find(_KSP_B)
    if q >= 0:
        e2 = bytes(((q + 2) & 0xFF, 0x80 | ((q + 2) >> 8 & 0x7F), 0x80 | ((q + 2 - hdr) >> 15)))
        for mm in _re.finditer(rb'\xa2(..)\xa9(.)\x00\xa0..\x22' + _re.escape(e2), r, _re.S):
            if mm.group(1)[1] >= 0x80:
                add(off(mm.group(1)[0], mm.group(1)[1], mm.group(2)[0]), 'c', mm.start())
    blocks = {}
    for o in sorted(refs):
        x = ksp_decode(r, o)
        if x and x[1] - o <= 2 * len(x[0]) + 16:
            blocks[o] = [len(x[0]), x[1] - o, refs[o], None]
    # ланцюжки: наступний блок гра читає з кінця попереднього
    for o in sorted(blocks):
        p = o + blocks[o][1]
        cur = o
        while p not in blocks:
            x = ksp_decode(r, p)
            if not x or len(x[0]) < 64 or x[1] - p > len(x[0]) or (x[1] - 1 - hdr) // 0x8000 != (p - hdr) // 0x8000:
                break
            blocks[p] = [len(x[0]), x[1] - p, [], None]
            blocks[cur][3] = p
            cur = p
            p = x[1]
    res = []
    for o in sorted(blocks):
        s, c, rf, nx = blocks[o]
        res.append([o, s, c, 'kspk', {'refs': tuple(rf), 'cl': c if nx else None, 'chain': bool(nx) or not rf}])
    return res


class KonamiSpFmt(Fmt):
    """Sparkster: блок з адресою в таблиці чи коді можна переносити; блоки ланцюжків — лише на місці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        m = self._m(e)
        return [] if m.get('chain') else [p for k, p in m.get('refs', ())]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return bool(self._m(dlg.entry).get('chain'))

    def in_place_why(self, dlg):
        m = self._m(dlg.entry)
        if m.get('cl'):
            return 'за блоком іде наступний, який гра читає з кінця цього'
        return 'адреси блоку в коді гри не знайдено (гра читає його з кінця попереднього)'

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return kax_encode(data, v=1, size=self._m(e).get('cl'))

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if self._m(e).get('chain'):
            if tgt != e[0]:
                return ('Не можна перенести', 'Цей блок гра читає в ланцюжку, тож його можна замінити лише на тому ж місці.')
            if len(blob) > e[2]:
                return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                        % (len(blob) - e[2]))
        return None

    def target_problem(self, dlg, tgt):
        hdr = snes_copier_header(dlg.app.rom)
        n = len(kax_encode(dlg.cur_data(), v=1))
        if (tgt - hdr) // 0x8000 != (tgt - hdr + n - 1) // 0x8000:
            return ('Блок не може переходити межу банку SNES (32 КБ): розпаковувач гри не міняє банк.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        o = target - hdr
        lo, hi, bk = o & 0xFF, 0x80 | (o >> 8 & 0x7F), 0x80 | (o >> 15)
        k = 0
        for kind, p in self._m(entry).get('refs', ()):
            if p not in ptrs:
                continue
            if kind == 't':
                app.rom[p:p + 3] = bytes((lo, hi, bk))
            else:
                app.rom[p + 1] = lo
                app.rom[p + 2] = hi
                app.rom[p + 4] = bk
            k += 1
        return k

    def reprobe(self, app, e):
        x = ksp_decode(app.rom, e[0])
        if not x:
            return None
        return [e[0], len(x[0]), x[1] - e[0], 'kspk', e[4]]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = ksp_decode(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1] - target, 'kspk', dict(self._m(entry))]]


def scan_full(rom, platform, opt):
    if platform == 'snes':
        res = kon_scan(rom)
        if any(e[3] == 'kon3' for e in res):
            res += kon_slot_tables(rom, res)
            res = kon_engine_fix(rom, res)
        return res
    if platform == 'md':
        k2 = kmd2_scan(rom)
        s2 = {e[0] for e in k2}
        # блок без розміру (kmd0) на тому ж місці, що й блок Konami LZ з розміром, — хибний: лишаємо kmd2
        k0 = [e for e in kmd_scan(rom) if not (e[3] == 'kmd0' and e[0] in s2)]
        return _kmd_padded(rom, k0 + k2 + kmd3_scan(rom))
    return []


def scan_tables(rom, platform):
    if platform == 'snes':
        return ksr_scan(rom) + kax_scan(rom) + ksp_scan(rom)
    if platform == 'md':
        return kmdg_scan(rom)
    if platform == 'gb':
        return mgsz_scan(rom) + cvlz_scan(rom) + tmrl_scan(rom) + tb_scan(rom) + gml_scan(rom) + kd_scan(rom) + yg_scan(rom)
    return []


def unpack(rom, e):
    f = e[3]
    if f in KON_FORMATS:
        ff_, mk_ = kon_opts(f)
        x = kon_decompress(rom, e[0], ff=ff_, mask=mk_)
        if x and f == 'kon3' and not len(x[0]) % 16 and kon_il_flag(rom, e[0]):
            x = (_kon_il(x[0]), x[1])
        return x
    if f == 'kmd':
        return kmd_decompress(rom, e[0])
    if f in ('kmd0', 'kmdg'):
        return kmd0_decompress(rom, e[0])
    if f == 'kmd2':
        return kmd2_decompress(rom, e[0])
    if f == 'kmd3':
        return kmd3_decompress(rom, e[0])
    if f == 'mgsz':
        return mgsz_decompress(rom, e[0])
    if f == 'cvlz':
        return cvlz_decompress(rom, e)
    if f == 'tmrl':
        x = tmrl_stream(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if f in ('tbrl', 'tblz'):
        return tb_unpack(rom, e)
    if f == 'gmlz':
        return gml_decode(rom, e[0])
    if f in ('kdlz', 'kdrl'):
        return kd_unpack(rom, e)
    if f == 'ygoz':
        return yg_decode(rom, e[0], e[1])
    if f == 'kspk':
        x = ksp_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if f == 'kaxl':
        x = kax_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if f == 'ksrz':
        return ksr_decode(rom, e[0])
    return None


def pack(data, kind, meta):
    if kind in KON_FORMATS:
        return kon_compress(data, ff=kon_opts(kind)[0])
    if kind == 'kmd':
        return kmd_compress(data)
    if kind in ('kmd0', 'kmdg'):
        return kmd0_compress(data)
    if kind == 'kmd2':
        return kmd2_compress(data)
    if kind == 'kmd3':
        return kmd3_compress(data)
    if kind == 'mgsz':
        return mgsz_compress(data)
    if kind == 'cvlz':
        return cvlz_compress(data, meta)
    if kind == 'tmrl':
        return tmrl_compress(data, meta)
    if kind in ('tbrl', 'tblz'):
        return tb_pack(data, kind, meta)
    if kind == 'gmlz':
        return gml_pack(data, (meta or {}).get('mode', 0))
    if kind in ('kdlz', 'kdrl'):
        return kd_pack(data, kind, meta)
    if kind == 'ygoz':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір даних має лишитися %d байтів.' % n)
        return yg_encode(data)
    if kind == 'ksrz':
        return ksr_encode(data)
    if kind == 'kaxl':
        return kax_encode(data)
    if kind == 'kspk':
        return kax_encode(data, v=1, size=(meta or {}).get('cl'))
    raise ValueError(kind)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('kmd', 'kmd0'):
        if off & 1:
            return None
        r = (kmd_decompress if kind == 'kmd' else kmd0_decompress)(rom, off, max_size)
    elif kind == 'kmd2':
        r = kmd2_decompress(rom, off, max_size)
    elif kind == 'kmd3':
        r = kmd3_decompress(rom, off, max_size)
    elif kind == 'mgsz':
        r = mgsz_decompress(rom, off, max(max_size, 0x4000))
    elif kind == 'tmrl':
        x = tmrl_stream(rom, off, max(max_size, 0x4000))
        r = (x[0], x[1] - off) if x and x[0] else None
    else:
        return None
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'kon': KonamiSnesFmt, 'kon2': KonamiSnesFmt, 'kon3': KonamiDXFmt,
             'kmd': KonamiMDFmt, 'kmd0': KonamiMDFmt, 'kmd2': KonamiMD2Fmt, 'kmd3': KonamiMD2Fmt, 'kmdg': KonamiArcFmt,
             'mgsz': KonamiGBCFmt, 'cvlz': KonamiGBFmt, 'tmrl': KonamiTMFmt, 'tbrl': KonamiTBFmt, 'tblz': KonamiTBFmt, 'gmlz': KonamiGMFmt,
             'kdlz': KonamiKDFmt, 'kdrl': KonamiKDFmt, 'ygoz': KonamiYGFmt, 'ksrz': KonamiSRFmt, 'kaxl': KonamiAxFmt, 'kspk': KonamiSpFmt}
