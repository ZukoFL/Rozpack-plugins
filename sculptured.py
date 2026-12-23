# -*- coding: utf-8 -*-
"""Плагін Rozpack. Sculptured Software / Randy Linden: стиснення Doom (SNES, Super FX) — RLC і Eclipse;
Eclipse без слова типу — Mortal Kombat II, Mortal Kombat 3 і Ultimate Mortal Kombat 3 (SNES);
LZ Mortal Kombat (SNES); LZSS The Punisher (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Sculptured Software (Doom, Mortal Kombat 1–3, WWF WrestleMania: The Arcade Game, The Punisher)'
PLATFORMS = ('snes', 'md')
ORDER = 74
FORMATS = {'sfxc': 'Sculptured RLC / Eclipse', 'mk3e': 'Sculptured Eclipse (MK3)', 'mk1z': 'Sculptured LZ (Mortal Kombat)',
           'wwft': 'Sculptured: тайли спрайтів з масками (WWF WrestleMania)', 'pulz': 'Sculptured LZSS (The Punisher, MD)'}


# =====================================================================
#  Блок: [слово типу] + дані; тип 0 — без стиснення, 4 — RLC, 8 і 12 — Eclipse (так у таблиці
#  переходів функції DeCompress гри; формати описано у відкритому коді гри, модуль comp.a).
#
#  RLC: [розмір][стиснений розмір − 2][бітовий потік словами]; потік читається з кінця, вивід
#  заповнюється з кінця. Біти (старший біт першим у числах):
#     0 0 nnn         — nnn+1 байтів (по 8 бітів) з потоку
#     0 1 oooooooo    — 2 байти з відстані o
#     1 00 o×9        — 3 байти;  1 01 o×10 — 4 байти;  1 10 nnnnnnnn o×12 — n+5 байтів
#     1 11 nnnnnnnn   — n+9 байтів з потоку
#  Eclipse: [розмір][крок 1/2][пакети … 00]; вивід теж заповнюється з кінця:
#     1LLLLOOO OOOOOOOO — L+3 байтів із відстані O (уперед від поточної позиції)
#     01LLLLLL байти…   — L+1 байтів як є
#     000LLLLL B        — B × (L+2);  00 — кінець
#     001OOOOO          — крок 1: один байт із відстані O; крок 2: зростаюча серія L+3
#  Крок 2: спершу заповнюються непарні байти, потім парні.
#
#  Вказівники — 3 байти лінійної адреси Super FX ($40–$5F або $C0–$DF): у записах таблиць
#  передачі [тип][вказівник][00]…, у списках вказівників і в коді (LDX #адреса / LDA #банк перед
#  JSL DeCompress). Блоки звукового драйвера (поруч запис у порти $2140) пропускаємо.
#  Новий блок пакуємо в Eclipse з кроком 1 — гра розпізнає формат за словом типу.
# =====================================================================
_DECOMP_SIG = _re.compile(rb'\x86(.)\x85(.)\x85.\x84.\x48\xab\xb2\1\xab\xe8\xe8\x86\1\xaa\xda\xfc', _re.S)


def _sfx_off(b, lo, hi):
    """Лінійна адреса Super FX → зсув у ROM."""
    return ((b & 0x1F) << 16) | lo | (hi << 8)


def sfx_decomp_addr(rom):
    """24-бітна адреса функції DeCompress (для JSL) або None."""
    m = _DECOMP_SIG.search(rom)
    if not m:
        return None
    o = m.start()
    return ((o >> 15) << 16) | 0x8000 | (o & 0x7FFF)


# ---------------------------------------------------------------------
#  RLC
# ---------------------------------------------------------------------
def rlc_decode(rom, off, maxout=0x10000):
    n = len(rom)
    if off + 8 > n:
        return None
    usize = rom[off + 2] | (rom[off + 3] << 8)
    csz = rom[off + 4] | (rom[off + 5] << 8)
    if not usize or usize > maxout or csz < 2 or csz & 1:
        return None
    lo = off + 6
    cd = off + 2 + csz
    if cd + 2 > n:
        return None
    out = bytearray(usize)
    st = [rom[cd] | (rom[cd + 1] << 8), cd]

    def bit():
        a = st[0]
        c = a & 1
        a >>= 1
        if not a:
            st[1] -= 2
            if st[1] < lo:
                raise IndexError
            w = rom[st[1]] | (rom[st[1] + 1] << 8)
            c = w & 1
            a = (w >> 1) | 0x8000
        st[0] = a
        return c

    def bits(k):
        v = 0
        for _ in range(k):
            v = (v << 1) | bit()
        return v

    dd = usize
    try:
        while dd > 0:
            lit = 0
            if bit():
                v = bits(2)
                if v == 3:
                    lit = bits(8) + 9
                elif v == 2:
                    cnt = bits(8) + 5
                    ob = 12
                else:
                    cnt = v + 3
                    ob = v + 9
            elif bit():
                cnt, ob = 2, 8
            else:
                lit = bits(3) + 1
            if lit:
                if lit > dd:
                    return None
                for _ in range(lit):
                    dd -= 1
                    out[dd] = bits(8)
                continue
            src = dd + bits(ob)
            if cnt > dd or src > usize:
                return None
            for _ in range(cnt):
                dd -= 1
                src -= 1
                out[dd] = out[src]
    except IndexError:
        return None
    if st[1] != lo:
        return None
    return bytes(out), csz + 4


def rlc_encode(data):
    """RLC (зі словом типу 4). Ціну рахуємо в бітах, токени — з кінця даних."""
    data = bytes(data)
    ln = len(data)
    if not ln or ln > 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    INF = 1 << 40
    cost = [INF] * (ln + 1)
    how = [None] * (ln + 1)
    cost[ln] = 0
    heads = {}
    for y in range(ln, 0, -1):
        if y + 2 <= ln:
            heads.setdefault(data[y:y + 2], []).append(y + 2)
        c0 = cost[y]
        if c0 >= INF:
            continue
        # копії: джерело закінчується в e = y + o (o ≥ 1), побайтно з кінця
        near = {}                      # найменша відстань для довжин 2, 3, 4 і найдовша загалом
        best = bo = 0
        cand = [y + 1] if y + 1 <= ln else []
        lst = heads.get(data[y - 2:y]) if y >= 2 else None
        if lst:
            cand += lst[:-65:-1]
        for e in cand:
            o = e - y
            if o > 4095:
                break
            m = 0
            lim = min(260, y)
            while m < lim and data[y - 1 - m] == data[e - 1 - m]:
                m += 1
            for L in (2, 3, 4):
                if m >= L and L not in near:
                    near[L] = o
            if m > best:
                best, bo = m, o
                if m == 260:
                    break
        if near.get(2, 999) < 256:
            if c0 + 10 < cost[y - 2]:
                cost[y - 2] = c0 + 10
                how[y - 2] = ('c', 2, near[2])
        if near.get(3, 999) < 512:
            if c0 + 12 < cost[y - 3]:
                cost[y - 3] = c0 + 12
                how[y - 3] = ('c', 3, near[3])
        if near.get(4, 9999) < 1024:
            if c0 + 13 < cost[y - 4]:
                cost[y - 4] = c0 + 13
                how[y - 4] = ('c', 4, near[4])
        for cnt in range(5, best + 1):
            if c0 + 23 < cost[y - cnt]:
                cost[y - cnt] = c0 + 23
                how[y - cnt] = ('c', cnt, bo)
        for cnt in range(1, min(8, y) + 1):
            if c0 + 5 + 8 * cnt < cost[y - cnt]:
                cost[y - cnt] = c0 + 5 + 8 * cnt
                how[y - cnt] = ('l', cnt)
        for cnt in range(9, min(264, y) + 1):
            if c0 + 11 + 8 * cnt < cost[y - cnt]:
                cost[y - cnt] = c0 + 11 + 8 * cnt
                how[y - cnt] = ('l', cnt)
    toks = []
    y = 0
    while y < ln:
        toks.append((y, how[y]))
        y += how[y][1]
    bits = []

    def put(v, k):
        for i in range(k - 1, -1, -1):
            bits.append((v >> i) & 1)
    for y, h in reversed(toks):
        if h[0] == 'l':
            cnt = h[1]
            if cnt <= 8:
                put(0, 2)
                put(cnt - 1, 3)
            else:
                put(0b111, 3)
                put(cnt - 9, 8)
            for k in range(cnt - 1, -1, -1):       # байти — з кінця
                put(data[y + k], 8)
        else:
            cnt, o = h[1], h[2]
            if cnt == 2:
                put(0b01, 2)
                put(o, 8)
            elif cnt == 3:
                put(0b100, 3)
                put(o, 9)
            elif cnt == 4:
                put(0b101, 3)
                put(o, 10)
            else:
                put(0b110, 3)
                put(cnt - 5, 8)
                put(o, 12)
    r = len(bits) % 16
    words = []
    w = 1 << r                                   # перше слово: r бітів і маркер над ними
    for i in range(r):
        w |= bits[i] << i
    words.append(w)
    for i in range(r, len(bits), 16):
        w = 0
        for k in range(16):
            w |= bits[i + k] << k
        words.append(w)
    body = b''.join(struct.pack('<H', x) for x in reversed(words))
    csz = 2 * len(words) + 2
    return struct.pack('<HHH', 4, ln, csz) + body


# ---------------------------------------------------------------------
#  Eclipse
# ---------------------------------------------------------------------
def ecl_decode(rom, off, maxout=0x10000):
    n = len(rom)
    if off + 4 > n:
        return None
    ln = rom[off] | (rom[off + 1] << 8)
    stg = rom[off + 2]
    if not ln or ln > maxout or stg not in (1, 2):
        return None
    p = off + 3
    buf = bytearray(ln)
    w = bytearray(ln)

    def put(i, v):
        if not 0 <= i < ln:
            raise IndexError
        buf[i] = v
        w[i] = 1

    def get(i):
        if not 0 <= i < ln or not w[i]:
            raise IndexError
        return buf[i]
    try:
        if stg == 1:
            y = ln
            while True:
                b0 = rom[p]
                if b0 & 0x80:
                    b1 = rom[p + 1]
                    cnt = ((b0 >> 3) & 0xF) + 3
                    y -= cnt
                    x = y + (((b0 & 7) << 8) | b1) + 1
                    offs = list(range(cnt - 2, -1, -2))
                    if cnt & 1:
                        offs.append(0)
                    for k in offs:                   # гра копіює словами, від старшого зсуву
                        a, b = get(x + k), get(x + k + 1)
                        put(y + k, a)
                        put(y + k + 1, b)
                    p += 2
                elif b0 & 0x40:
                    cnt = (b0 & 0x3F) + 1
                    y -= cnt
                    if p + 1 + cnt > n:
                        return None
                    for k in range(cnt):
                        put(y + k, rom[p + 1 + k])
                    p += cnt + 1
                elif b0 & 0x20:
                    v = get(y + (b0 & 0x1F))
                    y -= 1
                    put(y, v)
                    p += 1
                else:
                    L = b0 & 0x1F
                    p += 1
                    if not L:
                        break
                    b1 = rom[p]
                    y -= L + 2
                    for k in range(L + 2):
                        put(y + k, b1)
                    p += 1
        else:
            y = ln + (0 if ln & 1 else 1)
            half = 1
            while True:
                if y == half:
                    y = ln + (ln & 1)
                    half = None
                b0 = rom[p]
                if b0 & 0x80:
                    b1 = rom[p + 1]
                    cnt = ((b0 >> 3) & 0xF) + 3
                    y -= 2 * cnt
                    x = y + 2 * (((b0 & 7) << 8) | b1) + 2
                    if x >= ln:
                        x = x + (0 if ln & 1 else 1) - ln
                    for k in range(cnt - 1, -1, -1):
                        put(y + 2 * k, get(x + 2 * k))
                    p += 2
                elif b0 & 0x40:
                    cnt = (b0 & 0x3F) + 1
                    if p + 1 + cnt > n:
                        return None
                    for k in range(cnt):
                        put(y - 2 * (cnt - k), rom[p + 1 + k])
                    y -= 2 * cnt
                    p += cnt + 1
                elif b0 & 0x20:
                    v = rom[p + 1]
                    for _ in range((b0 & 0x1F) + 3):
                        y -= 2
                        put(y, v)
                        v = (v - 1) & 0xFF
                    p += 2
                else:
                    L = b0 & 0x1F
                    p += 1
                    if not L:
                        break
                    b1 = rom[p]
                    y -= 2 * (L + 2)
                    for k in range(L + 2):
                        put(y + 2 * k, b1)
                    p += 1
    except IndexError:
        return None
    if y != 0 or not all(w):
        return None
    return bytes(buf), p - off


def _ecl_packets(data, step, ext=b''):
    """Пакети Eclipse для послідовності data (заповнюється з кінця), без кінцевого 00.
    step 1 — звичайний режим (повтор копіюється словами: відстань ≥ 2, якщо джерело перекриває
    приймач; пакет 001 — один байт із відстані); step 2 — одна з половин режиму «крок 2»
    (повтор побайтний; пакет 001 — зростаюча серія)."""
    ln = len(data)
    if not ln:
        return b''
    full = bytes(data) + bytes(ext)        # крок 2: повтор може брати з уже розпакованої половини
    INF = 1 << 30
    cost = [INF] * (ln + 1)
    how = [None] * (ln + 1)
    cost[ln] = 0
    heads = {}
    for e in range(len(full), ln + 1, -1):
        heads.setdefault(full[e - 2:e], []).append(e)
    pmin = 2 if step == 1 else 1           # найменший період повтору з перекриттям
    for y in range(ln, 0, -1):
        if y + 2 <= ln:
            heads.setdefault(data[y:y + 2], []).append(y + 2)
        c0 = cost[y]
        if c0 >= INF:
            continue
        b = data[y - 1]
        k = 1
        while k < 33 and y - k - 1 >= 0 and data[y - k - 1] == b:
            k += 1
        for cnt in range(3, k + 1):              # L = 0 — кінець, тому серія від 3
            if c0 + 2 < cost[y - cnt]:
                cost[y - cnt] = c0 + 2
                how[y - cnt] = ('r', cnt)
        if step == 1:
            for o in range(min(32, ln - y)):
                if data[y + o] == b:
                    if c0 + 1 < cost[y - 1]:
                        cost[y - 1] = c0 + 1
                        how[y - 1] = ('s', o)
                    break
        else:
            k = 1
            while k < 34 and y - k - 1 >= 0 and data[y - k - 1] == (data[y - k] - 1) & 0xFF:
                k += 1
            for cnt in range(3, k + 1):
                if c0 + 2 < cost[y - cnt]:
                    cost[y - cnt] = c0 + 2
                    how[y - cnt] = ('d', cnt)
        # повтор: джерело x = y' + o + 1 (y' = y − cnt), кінець джерела e = y + o + 1
        if y >= 3:
            best = bo = 0
            cand = list(range(y + pmin, min(y + pmin + 2, len(full) + 1)))
            lst = heads.get(data[y - 2:y])
            if lst:
                cand += lst[::-1]
            for e in cand:
                o = e - y - 1
                if o > 2047:
                    break
                if o < pmin - 1:
                    continue
                m = 0
                lim = min(18, y, e - ln) if e > ln else min(18, y)   # джерело — цілком в одній половині
                while m < lim and data[y - 1 - m] == full[e - 1 - m]:
                    m += 1
                if m > best:
                    best, bo = m, o
                    if m == 18:
                        break
            for cnt in range(3, best + 1):
                if c0 + 2 < cost[y - cnt]:
                    cost[y - cnt] = c0 + 2
                    how[y - cnt] = ('p', cnt, bo)
        for cnt in range(1, min(64, y) + 1):
            if c0 + 1 + cnt < cost[y - cnt]:
                cost[y - cnt] = c0 + 1 + cnt
                how[y - cnt] = ('u', cnt)
    seq = []
    y = 0
    while y < ln:
        h = how[y]
        seq.append((y, h))
        y += 1 if h[0] == 's' else h[1]
    out = bytearray()
    for y, h in reversed(seq):
        t = h[0]
        if t == 'r':
            out += bytes((h[1] - 2, data[y]))
        elif t == 's':
            out.append(0x20 | h[1])
        elif t == 'd':
            out += bytes((0x20 | (h[1] - 3), data[y + h[1] - 1]))
        elif t == 'p':
            cnt, o = h[1], h[2]
            out += bytes((0x80 | ((cnt - 3) << 3) | (o >> 8), o & 0xFF))
        else:
            cnt = h[1]
            out.append(0x40 | (cnt - 1))
            out += data[y:y + cnt]
    return bytes(out)


def ecl_encode(data):
    """Eclipse без слова типу: [розмір][крок][пакети][00]; з двох режимів береться коротший."""
    data = bytes(data)
    ln = len(data)
    if not ln or ln > 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    hdr = bytes((ln & 0xFF, ln >> 8))
    a = hdr + b'\x01' + _ecl_packets(data, 1) + b'\x00'
    b = hdr + b'\x02' + _ecl_packets(data[1::2], 2) + _ecl_packets(data[0::2], 2, data[1::2]) + b'\x00'
    return a if len(a) <= len(b) else b


# ---------------------------------------------------------------------
#  Блоки й вказівники
# ---------------------------------------------------------------------
def sfxc_decode(rom, off, maxout=0x10000):
    if off + 6 > len(rom) or rom[off + 1]:
        return None
    t = rom[off]
    if t == 4:
        return rlc_decode(rom, off, maxout)
    if t in (8, 12):
        r = ecl_decode(rom, off + 2, maxout)
        return (r[0], r[1] + 2) if r else None
    return None


def _ptr_at(rom, i):
    if i < 0 or i + 3 > len(rom):
        return None
    b = rom[i + 2]
    if not (0x40 <= b <= 0x5F or 0xC0 <= b <= 0xDF):
        return None
    return _sfx_off(b, rom[i], rom[i + 1])


def sfxc_refs(rom, off, jsl=None):
    """[(позиція вказівника, вид)]: 'r' — запис таблиці передачі, 'l' — список, 'c' — код."""
    if jsl is None:
        jsl = sfx_decomp_addr(rom)
    res = []
    for bk in (0x40, 0xC0):
        pat = bytes((off & 0xFF, (off >> 8) & 0xFF, bk | (off >> 16)))
        i = rom.find(pat)
        while i >= 0:
            kind = None
            if i >= 2 and rom[i + 3:i + 4] == b'\x00' and not rom[i - 1] & 0x80 and rom[i - 2] & 1 == 0 \
                    and (rom[i - 2] | (rom[i - 1] << 8)) & 0x1FFF <= 0x1A:
                kind = 'r'
            elif _ptr_at(rom, i - 3) is not None or _ptr_at(rom, i + 3) is not None:
                kind = 'l'
            if kind:
                res.append((i, kind))
            i = rom.find(pat, i + 1)
    # LDX #адреса / LDA #банк(+банк призначення) / … / JSL DeCompress
    pat = bytes((0xA2, off & 0xFF, (off >> 8) & 0xFF, 0xA9))
    i = rom.find(pat)
    while i >= 0:
        b = rom[i + 4] if i + 5 <= len(rom) else 0
        if (0x40 <= b <= 0x5F or 0xC0 <= b <= 0xDF) and _sfx_off(b, off & 0xFF, (off >> 8) & 0xFF) == off:
            tail = rom[i + 5:i + 16]
            if jsl is None or bytes((0x22, jsl & 0xFF, (jsl >> 8) & 0xFF, jsl >> 16)) in tail:
                res.append((i + 1, 'c'))
        i = rom.find(pat, i + 1)
    return res


def _sound_code(rom, p):
    w = rom[max(0, p - 0x100):p + 0x100]
    return b'\x8d\x40\x21' in w or b'\x8f\x40\x21\x00' in w


def sfxc_scan(rom):
    jsl = sfx_decomp_addr(rom)
    if jsl is None:
        return []
    res = []
    last = -1
    for m in _re.finditer(rb'(?=\x04\x00|[\x08\x0c]\x00..[\x01\x02])', rom, _re.S):
        o = m.start()
        if o < last:
            continue
        r = sfxc_decode(rom, o)
        if not r or len(r[0]) < 16:
            continue
        refs = sfxc_refs(rom, o, jsl)
        if not refs or all(k == 'c' and _sound_code(rom, p) for p, k in refs):
            continue                      # без вказівників або звуковий драйвер
        res.append([o, len(r[0]), r[1], 'sfxc', None])
        last = o + r[1]
    return res


class SculpturedFmt(Fmt):
    """Doom (SNES): вказівники — лінійні адреси Super FX; новий блок — Eclipse з кроком 1."""
    SNES_POINTERS = True
    WARN_BIGGER = True
    REPROBE_KEEP_OFF = True

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        return sorted(p for p, _k in sfxc_refs(app.rom, e[0]))

    def repoint(self, app, entry, target, ptrs):
        for p in ptrs:
            app.rom[p] = target & 0xFF
            app.rom[p + 1] = (target >> 8) & 0xFF
            app.rom[p + 2] = (app.rom[p + 2] & 0x80) | 0x40 | (target >> 16)
        return len(ptrs)

    def reprobe(self, app, e):
        r = sfxc_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'sfxc', None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if compressed and not any(x[0] == target for x in found):
            r = sfxc_decode(app.rom, target)
            if r:
                return [[target, len(r[0]), r[1], 'sfxc', None]]
        return []


# =====================================================================
#  Mortal Kombat 3 / Ultimate MK3 (SNES): блок — той самий Eclipse ([розмір][крок 1/2][пакети][00]),
#  розпаковувач у банку $86 (UMK3 — $88), параметри: $7A–$7C — звідки, $76–$78 — куди.
#  Вказівники:
#    код     LDA #lo16 / STA $7A / LDA #банк / STA $7C                         ('c')
#    таблиці LDA tlo,X / STA $7A / LDA tbank,X / STA $7C — два 16-бітні масиви; таблиця банків
#            спільна для кількох таблиць адрес, тож блок лишається у своєму банку      ('t')
#    записи шарів арен: [банк][lo16] (3 байти), за ним можуть іти lo16 інших блоків
#            того ж банку ('r'; 'R' — від банку залежать інші блоки; 'w' — 16-бітний зсув)
#  Розпаковувач читає джерело в межах одного банку 64 КБ.
# =====================================================================
_MK3_SIG = _re.compile(rb'\x8b\xd4.\xab\xab\xa7(.)\x85.\xa8\xe6\1\xe6\1\xa7\1\x29\xff\x00\x85.', _re.S)


def _mk3_pats(src):
    """Шаблони коду й таблиць для адреси джерела в прямій сторінці (MK3 — $7A, MK2 — $6A)."""
    a, b = bytes((src,)), bytes((src + 2,))
    return (_re.compile(rb'\xa9(..)\x85' + _re.escape(a) + rb'\xa9(.)\x00\x85' + _re.escape(b), _re.S),
            _re.compile(rb'\xbf(..)(.)\x85' + _re.escape(a) + rb'\xbf(..)(.)\x85' + _re.escape(b), _re.S))


def _mk3_hoff(b, lo):
    if b >= 0xC0 or 0x40 <= b < 0x7E or ((b & 0x7F) < 0x40 and lo >= 0x8000):
        return ((b & 0x3F) << 16) | lo
    return None


def _mk3_quick(rom, off):
    """Швидка перевірка потоку (лише довжини), щоб не розпаковувати кожен випадковий збіг."""
    n = len(rom)
    if off + 4 > n:
        return False
    ln = rom[off] | (rom[off + 1] << 8)
    stg = rom[off + 2]
    if ln < 16 or stg not in (1, 2):
        return False
    p = off + 3
    done = 0
    while True:
        if p >= n:
            return False
        b0 = rom[p]
        if b0 & 0x80:
            if p + 1 >= n:
                return False
            d = (((b0 & 7) << 8) | rom[p + 1]) + 1
            if d > done:
                return False
            done += ((b0 >> 3) & 0xF) + 3
            p += 2
        elif b0 & 0x40:
            c = (b0 & 0x3F) + 1
            done += c
            p += c + 1
        elif b0 & 0x20:
            if stg == 1:
                if (b0 & 0x1F) + 1 > done:
                    return False
                done += 1
                p += 1
            else:
                done += (b0 & 0x1F) + 3
                p += 2
        else:
            if not b0 & 0x1F:
                return done == ln
            done += (b0 & 0x1F) + 2
            p += 2
        if done > ln:
            return False


def mk3_refs(rom):
    """{зсув блоку: [(позиція, вид, дод.)]} або None, якщо розпаковувача MK3 немає."""
    hdr = snes_copier_header(rom)
    n = len(rom)
    sig = _MK3_SIG.search(rom, hdr)
    if not sig:
        return None
    _MK3_CODE, _MK3_TAB = _mk3_pats(sig.group(1)[0])
    cache = {}

    def isblk(o):
        if o is None or not hdr <= o < n:
            return None
        if o not in cache:
            cache[o] = ecl_decode(rom, o) if _mk3_quick(rom, o) else None
        return cache[o]
    refs = {}

    def add(o, p, k, a=-1):
        refs.setdefault(o, set()).add((p, k, a))
    for m in _MK3_CODE.finditer(rom, hdr):
        o = _mk3_hoff(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        if o is not None and isblk(hdr + o):
            add(hdr + o, m.start() + 1, 'c')
    tabs = []
    for m in _MK3_TAB.finditer(rom, hdr):
        tl = _mk3_hoff(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        tb = _mk3_hoff(m.group(4)[0], int.from_bytes(m.group(3), 'little'))
        if tl is not None and tb is not None:
            tabs.append((hdr + tl, hdr + tb))
    for tl, tb in set(tabs):
        ends = [x for x, y in tabs if y == tb and x > tb] + [y for x, y in tabs if y > tb]
        cnt = min((min(ends) - tb) // 2, 64) if ends else 64
        for i in range(cnt):
            if tb + 2 * i + 2 > n or tl + 2 * i + 2 > n:
                break
            b = rom[tb + 2 * i] | (rom[tb + 2 * i + 1] << 8)
            if not 0xC0 <= b <= 0xFF:
                continue
            o = hdr + ((b & 0x3F) << 16) + (rom[tl + 2 * i] | (rom[tl + 2 * i + 1] << 8))
            if isblk(o):
                add(o, tl + 2 * i, 't', tb + 2 * i)

    # записи шарів: опорні — пари вказівників за 5 байтів одна від одної
    def p3(p):
        b = rom[p]
        o = _mk3_hoff(b, rom[p + 1] | (rom[p + 2] << 8))
        if o is None or b < 0x80 and 0x40 <= b:
            return None
        return hdr + o if isblk(hdr + o) else None
    seeds = set()
    for p in range(hdr, n - 8):
        if rom[p] >= 0xC0 and (rom[p + 1] or rom[p + 2]) and p3(p) is not None:
            seeds.add(p)
    sp = sorted(p for p in seeds if p + 5 in seeds or p - 5 in seeds)
    cl = []
    for p in sp:
        if cl and p - cl[-1][1] < 0x100:
            cl[-1][1] = p
            cl[-1][2] += 1
        else:
            cl.append([p, p, 1])
    rr = []
    for a, b, k in cl:
        if k < 4:
            continue
        for p in range(max(hdr, a - 0x40), min(n - 3, b + 0x41)):
            o = p3(p)
            if o is not None:
                rr.append((p, o))
    rs = {p for p, o in rr}
    dep = set()
    for p, o in rr:
        for j in (3, 5, 7, 9):
            if any(q in rs for q in range(p + j - 2, p + j + 2)):
                break
            lo = rom[p + j] | (rom[p + j + 1] << 8)
            o2 = hdr + ((rom[p] & 0x3F) << 16) + lo
            if lo and isblk(o2):
                add(o2, p + j, 'w', p)
                dep.add(p)
    for p, o in rr:
        add(o, p, 'R' if p in dep else 'r')
    return refs


def _mk3_brute(rom, refs):
    """Блоки, на які вказують 3-байтові адреси [банк][lo16] (записи скриптів гри), але не знайдені
    за шаблонами коду. Адреса може бути випадковим збігом, тож такі блоки — лише на місці."""
    hdr = snes_copier_header(rom)
    n = len(rom)
    seen = set()
    for p in range(hdr, n - 3):
        b = rom[p]
        if b < 0xC0:
            continue
        o = hdr + (((b & 0x3F) << 16) | rom[p + 1] | (rom[p + 2] << 8))
        if o >= n or o in refs or o in seen:
            continue
        if _mk3_quick(rom, o):
            seen.add(o)
            refs[o] = set()
    return refs


def mk3_scan(rom):
    refs = mk3_refs(rom)
    if refs is None:
        return []
    refs = _mk3_brute(rom, refs)
    if not refs:
        return []
    res = []
    end = -1
    for o in sorted(refs):
        r = ecl_decode(rom, o)
        if not r or o < end:
            continue
        res.append([o, len(r[0]), r[1], 'mk3e', tuple(sorted(refs[o]))])
        end = o + r[1]
    return res


class MK3Fmt(Fmt):
    """Mortal Kombat 3 (SNES): вказівники знайдено під час сканування (мета-дані блока)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(r[0] for r in self._refs(e))

    def bank_size(self, dlg):
        return 0x10000

    def _range(self, dlg):
        e = dlg.entry
        hdr = snes_copier_header(dlg.app.rom)
        if any(k in ('t', 'w', 'R') for p, k, a in self._refs(e)):
            b = hdr + ((e[0] - hdr) & ~0xFFFF)
            return b, b + 0x10000
        return hdr, hdr + 0x400000

    def free_target(self, dlg):
        lo, hi = self._range(dlg)
        if hi - lo > 0x10000:
            return NotImplemented
        need = len(dlg.blob())
        i = dlg.app.rom.find(b'\xff' * need, lo, min(hi, len(dlg.app.rom)))
        return i if i >= 0 else None

    def target_problem(self, dlg, tgt):
        if tgt == dlg.entry[0]:
            return None
        if not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        lo, hi = self._range(dlg)
        if hi - lo <= 0x10000 and not lo <= tgt < hi:
            return ('Банк блоку спільний з іншими блоками (таблиця банків або запис шару): '
                    'нове місце має бути в межах %s–%s.' % (hx(lo), hx(hi - 1)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt == dlg.entry[0]:
            return None
        if not self._refs(dlg.entry):
            return ('Лише на місці', 'Вказівника на блок не знайдено: вставте дані на його місце '
                    '(стиснені мають бути не довші за %d байт).' % dlg.entry[2])
        lo, hi = self._range(dlg)
        if hi - lo <= 0x10000 and not lo <= tgt < hi:
            return ('Задалеко', 'Блок можна перенести лише в межах %s–%s.' % (hx(lo), hx(hi - 1)))
        return None

    def repoint(self, app, entry, target, ptrs):
        t = target - snes_copier_header(app.rom)
        rom = app.rom
        n = 0
        same = ((entry[0] ^ target) & ~0xFFFF) == 0
        for p, k, a in self._refs(entry):
            if p not in ptrs:
                continue
            if k == 'c':
                rom[p], rom[p + 1] = t & 0xFF, (t >> 8) & 0xFF
                rom[p + 5] = (rom[p + 5] & 0xC0) | (t >> 16) if rom[p + 5] >= 0xC0 else 0xC0 | (t >> 16)
            elif k in ('r', 'R'):
                if k == 'R' and not same:
                    continue
                b = rom[p]
                if b < 0xC0 and (t & 0xFFFF) < 0x8000:
                    b = 0xC0
                rom[p] = (b & 0xC0) | (t >> 16)
                rom[p + 1], rom[p + 2] = t & 0xFF, (t >> 8) & 0xFF
            else:                                    # 't', 'w': лише 16-бітний зсув, банк спільний
                if not same:
                    continue
                rom[p], rom[p + 1] = t & 0xFF, (t >> 8) & 0xFF
            n += 1
        return n

    def reprobe(self, app, e):
        r = ecl_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'mk3e', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = ecl_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'mk3e', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Mortal Kombat (SNES): [00 00][розмір][крок 1/2] + групи: байт прапорців (молодший біт першим,
#  1 — байт як є), інакше 2 байти b0 b1:
#     b1 біт 7 = 0: відстань = b0 + (b1 >> 4) × 256, довжина (b1 & 15) + 3; відстань 0 — кінець;
#     b1 біт 7 = 1: (b1 & 63) + 1 байтів b0 (біт 6 — кожен наступний на 1 більший).
#  Крок 2: спершу заповнюються парні байти, потім непарні (копії й зростаючі серії — теж через байт),
#  але повтор (біт 6 = 0) завжди пишеться суцільно і зсуває позицію на свою довжину; копія чи серія
#  не може переходити межу між парними й непарними (розпаковувач не загортає її посередині). Блоки шукаємо за заголовком і за тим, що вони лежать ланцюжком або на них
#  указує 3-байтова адреса / код (LDA #адреса / STA $5E / LDA #банк / STA $60). Лише на місці.
# =====================================================================
_MK1_SIG = _re.compile(rb'\xa7(.)(?:\x8d(..)\xe6\1\xa2\x08\x00\x4e\2|\x85(.)\xe6\1\xa2\x08\x00\x46\3)\x90.\xe2\x20\xa7\1\x87(.)', _re.S)


def _mk1_run(r, o, rs=False):
    """Точна модель розпаковувача: (дані, довжина блоку, крок, позиція кінця) або None."""
    try:
        size = r[o + 2] | r[o + 3] << 8
        step = r[o + 4]
        if r[o] or r[o + 1] or not 0 < size <= 0x8000 or step not in (1, 2):
            return None
        N = (size + 1) & ~1
        mem = bytearray(N + 192)               # запас: серії можуть вийти за кінець
        p = 0
        wraps = 0
        q = o + 5
        bank_end = (o // 0x8000 + 1) * 0x8000

        def adv(n):
            nonlocal p, wraps
            p += n
            if step == 2 and p >= N:
                p = 1
                wraps += 1
        while True:
            if q >= bank_end:
                return None
            f = r[q]
            q += 1
            for _ in range(8):
                if p >= N + 64:
                    return None
                if f & 1:
                    mem[p] = r[q]
                    q += 1
                    adv(step)
                else:
                    b0, b1 = r[q], r[q + 1]
                    q += 2
                    if b1 & 0x80:
                        L = (b1 & 0x3F) + 1
                        if b1 & 0x40:                  # зростаюча серія — з кроком
                            v = b0
                            for i in range(L):
                                mem[p + step * i] = v & 255
                                v += 1
                            adv(step * L)
                        elif rs:                       # повтор з кроком (Empire Strikes Back)
                            for i in range(L):
                                mem[p + step * i] = b0
                            adv(step * L)
                        else:                          # повтор — завжди суцільно в пам'яті
                            mem[p:p + L] = bytes((b0,)) * L
                            adv(L)
                    else:
                        d = b0 | (b1 >> 4) << 8
                        if not d:
                            # заповнено все: крок 1 — дійшли до кінця, крок 2 — обидва проходи
                            full = p == N if step == 1 else wraps == 2 and p == 1
                            return bytes(mem[:size]), q - o, step, full
                        L = (b1 & 15) + 3
                        sp = p - step * d
                        if sp < 0:
                            if step == 1:
                                return None
                            sp += N - 1
                        for i in range(L):
                            mem[p + step * i] = mem[sp + step * i]
                        adv(step * L)
                f >>= 1
    except IndexError:
        return None


_MK1_RS = _re.compile(rb'\x29\x3f\x1a\x0a\x85.\xa5.\x88\x97.\xc8\xc8', _re.S)


def mk1_decode(r, o, rs=False):
    x = _mk1_run(r, o, rs)
    return (x[0], x[1]) if x else None


def _mk1_stream(data, step):
    if step == 1:
        return bytes(data)
    d = bytes(data) + bytes(len(data) & 1)
    return d[0::2] + d[1::2]


def mk1_encode(data, meta):
    meta = meta or {}
    step = meta.get('step', 1)
    rs = bool(meta.get('rs'))
    data = bytes(data)
    size = len(data)
    if not 0 < size <= 0x8000:
        raise ValueError('Розмір даних має бути від 1 до 32768 байтів.')
    S = _mk1_stream(data, step)
    N = len(S)
    h = N // 2 if step == 2 else -1
    n = N

    def cross(a, L):                           # чи перетинає [a, a+L) межу між парними й непарними
        return 0 <= h and a < h < a + L
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    heads = {}
    best = [None] * n
    for i in range(n):
        bl = bd = 0
        if i + 3 <= n:
            lst = heads.get(S[i:i + 3])
            if lst:
                lim = min(18, n - i)
                for s_ in reversed(lst):
                    d = i - s_
                    if d > 2047:                # 3 біти старшої частини (біт 7 — ознака серії)
                        break
                    L = 0
                    while L < lim and S[s_ + L] == S[i + L]:
                        L += 1
                    while L >= 3 and (cross(i, L) or cross(s_, L)):
                        L -= 1
                    if L > bl:
                        bl, bd = L, d
                        if L == lim:
                            break
            heads.setdefault(S[i:i + 3], []).append(i)
        rr = ri = 1
        # повтор пишеться суцільно в пам'ять: при кроці 2 — лише в парному проході (2L байтів,
        # непарні потім перепишуться), у непарному — замість нього копія з відстані 1
        # Empire Strikes Back: другий розпаковувач (банк 1) сприймає повтор як кінець — не вживаємо
        rmax = 0 if rs else (64 if step == 1 else (32 if i < h else 0))
        while i + rr < n and rr < rmax and S[i + rr] == S[i] and not cross(i, rr + 1):
            rr += 1
        if rmax == 0:
            rr = 1
        while i + ri < n and ri < 64 and S[i + ri] == (S[i] + ri) & 255 and not cross(i, ri + 1):
            ri += 1
        best[i] = (bl, bd, rr, ri)
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        hw = None
        bl, bd, rr, ri = best[i]
        for L in range(3, bl + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, hw = v, ('M', L, bd)
        for L in range(2, rr + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, hw = v, ('R', L, 0)
        for L in range(2, ri + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, hw = v, ('I', L, 0)
        cost[i], how[i] = c, hw
    toks = []
    i = 0
    while i < n:
        hw = how[i]
        if hw is None:
            toks.append(None)
            i += 1
        else:
            toks.append(hw + (i,))
            i += hw[1]
    toks.append('END')
    out = bytearray(struct.pack('<HHB', 0, size, step))
    i = 0
    for g in range(0, len(toks), 8):
        f = 0
        body = bytearray()
        for b, t in enumerate(toks[g:g + 8]):
            if t is None:
                f |= 1 << b
                body.append(S[i])
                i += 1
            elif t == 'END':
                body += b'\x00\x00'
            else:
                kind, L, d, at = t
                if kind == 'M':
                    body += bytes((d & 255, (d >> 8) << 4 | (L - 3)))
                elif kind == 'I':
                    body += bytes((S[at], 0xC0 | (L - 1)))
                else:
                    body += bytes((S[at], 0x80 | ((L if rs else step * L) - 1)))
                i += L
        out.append(f)
        out += body
    return bytes(out)


def mk1_scan(rom):
    r = bytes(rom)
    if not _MK1_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    rs = _MK1_RS.search(r) is not None
    cand = {}
    i = r.find(b'\x00\x00', hdr)
    while i >= 0 and i + 5 < len(r):
        if r[i + 4] in (1, 2):
            size = r[i + 2] | r[i + 3] << 8
            if 32 <= size <= 0x8000:
                x = _mk1_run(r, i, rs)
                # справжній блок заповнює весь вивід ((розмір + 1) & ~1) рівно перед кодом кінця
                if x and x[3] and x[1] < size + size // 8 + 16:
                    cand[i] = x
        i = r.find(b'\x00\x00', i + 1)
    good = set()
    for o, x in cand.items():                  # блоки лежать ланцюжком (між ними до 2 байтів або FF —
        e = o + x[1]                           # заповнення після вставки коротшого блоку)
        while e < len(r) and r[e] == 0xFF:
            e += 1
        for g in (0, 1, 2):
            if e + g in cand:
                good.add(o)
                good.add(e + g)

    def la(o):
        o -= hdr
        return (0x80 | (o // 0x8000)) << 16 | 0x8000 | (o % 0x8000)
    for o in cand:
        a = la(o)
        if r.find(a.to_bytes(3, 'little')) >= 0 or r.find((a & 0x7FFFFF).to_bytes(3, 'little')) >= 0:
            good.add(o)
    for m in _re.finditer(rb'\xa9(..)\x85\x5e\xa9(.)\x00\x85\x60', r, _re.S):
        a = m.group(2)[0] << 16 | int.from_bytes(m.group(1), 'little')
        if a & 0xFFFF >= 0x8000:
            o = hdr + ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)
            if o in cand:
                good.add(o)
    res = []
    end = 0
    for o in sorted(good):
        if o < end:
            continue
        d, c, step, k = cand[o]
        res.append([o, len(d), c, 'mk1z', {'step': step, 'rs': 1} if rs else {'step': step}])
        end = o + c
    return res


class MK1Fmt(Fmt):
    """Mortal Kombat (SNES): лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу блоку записано в коді й таблицях гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в коді й таблицях гри: блок можна замінити лише '
                    'на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = mk1_decode(app.rom, e[0], bool((e[4] or {}).get('rs')))
        return [e[0], len(x[0]), x[1], 'mk1z', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = mk1_decode(app.rom, target, bool((entry[4] or {}).get('rs')))
        return [[target, len(x[0]), x[1], 'mk1z', entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================

# =====================================================================
#  WWF WrestleMania: The Arcade Game (SNES, HiROM). Eclipse (як у MK3) — блоки шукаємо за самим форматом
#  (потік має закінчитися рівно на розмірі), лише на місці. Плюс тайли спрайтів 'wwft': набір тайлів
#  з однаковою довжиною запису s; запис = 4 байти масок (по 2 біти на слово, старшими першими:
#  00 — нуль, 01 — байт у старший, 10 — байт у молодший, 11 — слово) + дані; тайл 32 байти.
#  Набори задано записами таблиць [lo hi][банк][$80 | s]. Лише на місці, кожен тайл — рівно s байтів.
# =====================================================================
_WWF_SIG = _re.compile(rb'\xa7\x46\x85\x1c\xa0\x02\x00\xb7\x46\x85\x1e\xa0\x04\x00', _re.S)
_WT_CS = [4 + sum((0, 1, 1, 2)[(m >> (6 - 2 * k)) & 3] for k in range(4)) for m in range(256)]


def _wt_cons(r, o):
    return _WT_CS[r[o]] + _WT_CS[r[o + 1]] + _WT_CS[r[o + 2]] + _WT_CS[r[o + 3]] - 12


def wt_tile(r, o):
    q = o + 4
    out = bytearray()
    for b in r[o:o + 4]:
        for k in range(4):
            c = (b >> (6 - 2 * k)) & 3
            if c == 0:
                out += b'\0\0'
            elif c == 1:
                out += bytes((0, r[q]))
                q += 1
            elif c == 2:
                out += bytes((r[q], 0))
                q += 1
            else:
                out += bytes(r[q:q + 2])
                q += 2
    return bytes(out)


def wt_decode(r, o, s, n):
    try:
        if o + n * s > len(r) or any(_wt_cons(r, o + k * s) != s for k in range(n)):
            return None
        return b''.join(wt_tile(r, o + k * s) for k in range(n)), n * s
    except IndexError:
        return None


def wt_encode(data, meta):
    s = meta['s']
    n = meta['n']
    d = bytes(data)
    if len(d) != 32 * n:
        raise ValueError('Розмір даних має лишитися %d байтів (%d тайлів).' % (32 * n, n))
    out = bytearray()
    for t in range(n):
        tl = d[32 * t:32 * t + 32]
        codes = []
        for w in range(16):
            lo, hi = tl[2 * w], tl[2 * w + 1]
            codes.append(3 if lo and hi else 2 if lo else 1 if hi else 0)
        om = meta.get('m')
        if om:                                   # коди оригіналу, якщо вони дають ці самі дані (той самий запис)
            oc = [(int(om[8 * t + 2 * g:8 * t + 2 * g + 2], 16) >> (6 - 2 * k)) & 3 for g in range(4) for k in range(4)]
            if all((c == 3) or (c == 1 and not tl[2 * w]) or (c == 2 and not tl[2 * w + 1]) or
                   (c == 0 and not tl[2 * w] and not tl[2 * w + 1]) for w, c in enumerate(oc)):
                codes = oc
        size = 4 + sum((0, 1, 1, 2)[c] for c in codes)
        if size > s:
            raise ValueError('Тайл %d не вміщається в %d байтів запису (потрібно %d): замініть менш '
                             'заповненим тайлом.' % (t, s, size))
        need = s - size
        for w in range(16):                     # доповнюємо до s: 0 → байт у старший, байт → слово
            while need and codes[w] < 3:
                codes[w] = 1 if codes[w] == 0 else 3
                need -= 1
        if need:
            raise ValueError('Не вдається доповнити тайл %d до %d байтів.' % (t, s))
        for g in range(4):
            out.append(codes[4 * g] << 6 | codes[4 * g + 1] << 4 | codes[4 * g + 2] << 2 | codes[4 * g + 3])
        for w in range(16):
            lo, hi = tl[2 * w], tl[2 * w + 1]
            c = codes[w]
            if c == 1:
                out.append(hi)
            elif c == 2:
                out.append(lo)
            elif c == 3:
                out += bytes((lo, hi))
    return bytes(out)


def wwf_scan(rom, base=()):
    """Доповнює знайдене mk3_scan (base, з вказівниками) блоками Eclipse за форматом і наборами тайлів."""
    r = bytes(rom)
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    n = len(b)
    res = {}
    cov = bytearray(n)
    for e in base:
        o = e[0] - hdr
        res[o] = e
        cov[o:o + e[2]] = b'\x01' * e[2]
    # 1) Eclipse за форматом
    for o in range(n - 4):
        if b[o + 2] in (1, 2) and _mk3_quick(b, o):
            x = ecl_decode(b, o)
            if x and not any(cov[o:o + x[1]]):
                res[o] = [hdr + o, len(x[0]), x[1], 'mk3e', ()]
                cov[o:o + x[1]] = b'\x01' * x[1]

    # 2) набори тайлів
    def ent(p):
        f = b[p + 3]
        bk = b[p + 2]
        if not f & 0x80 or not 4 <= f & 0x3F <= 36:
            return None
        lo = b[p] | b[p + 1] << 8
        if bk < 0x80 or (bk < 0xC0 and lo < 0x8000):
            return None
        q = ((bk & 0x3F) << 16) | lo
        s_ = f & 0x3F
        if q + 3 * s_ > n or any(_wt_cons(b, q + k * s_) != s_ for k in range(3)):
            return None
        return q, s_
    sets = {}
    for p in range(n - 4):
        x = ent(p)
        if x and any(0 <= p + d < n - 4 and b[p + d + 2] >= 0x80 and ent(p + d) for d in (-4, 4)):
            sets.setdefault(x, []).append(p)
    starts = sorted({q for q, _s in sets} | set(res))
    import bisect
    for (q, s_), ps in sorted(sets.items()):
        i = bisect.bisect_right(starts, q)
        lim = starts[i] if i < len(starts) else n
        k = 0
        while k < 128 and q + (k + 1) * s_ <= lim and _wt_cons(b, q + k * s_) == s_:
            k += 1
        if not k or any(cov[q:q + k * s_]):
            continue
        cov[q:q + k * s_] = b'\x01' * (k * s_)
        m = b''.join(b[q + j * s_:q + j * s_ + 4] for j in range(k)).hex()
        res[q] = [hdr + q, 32 * k, k * s_, 'wwft', {'s': s_, 'n': k, 'm': m}]
    return [res[o] for o in sorted(res)]


class WWFTFmt(Fmt):
    """Тайли WWF: кожен запис має рівно ту саму довжину; лише на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'тайли набору йдуть записами однакової довжини, на які вказують таблиці спрайтів.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна перенести', 'Набір тайлів можна замінити лише на тому ж місці.')
        if len(blob) != dlg.entry[2]:
            return ('Не та довжина', 'Стиснені дані мають бути рівно %d байтів.' % dlg.entry[2])
        return None

    def _probe(self, rom, o, meta):
        x = wt_decode(rom, o, meta['s'], meta['n'])
        if not x:
            return None
        s_ = meta['s']
        m = dict(meta)
        m['m'] = b''.join(bytes(rom[o + j * s_:o + j * s_ + 4]) for j in range(meta['n'])).hex()
        return [o, len(x[0]), x[1], 'wwft', m]

    def reprobe(self, app, e):
        return self._probe(app.rom, e[0], e[4])

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._probe(app.rom, target, entry[4])
        return [x] if x else []


# =====================================================================
#  The Punisher (Mega Drive): LZSS. [розмір (u16 BE)], далі прапорці (молодшим бітом уперед): 1 — байт;
#  0 — два байти b1 b2: b2 біт 7 = 0 — повтор: відстань b1 | (b2 & $70) << 4 (1…2047), довжина (b2 & $F) + 3;
#  b2 біт 7 = 1: біт 6 — b1 (b2 & $3F) + 1 разів, інакше b1, b1+1, … ((b2 & $3F) + 1 байтів).
#  Розпаковка йде, доки не набереться розмір (остання команда може дати зайві байти — їх відкидаємо).
#  Блоки — за 32-бітними вказівниками (таблиці рівнів і графіки): можна переносити.
# =====================================================================
# Захист: суми слів 16 шматків по 128 КБ (від 0) порівнюються з таблицею в коді (тут — $320). Після вставки
# записуємо в таблицю нові суми шматків 1–15, самі оновлюємо контрольну суму й кінець ROM у заголовку,
# а суму шматка 0 (де лежать заголовок і таблиця) вирівнюємо словом у полі приміток заголовка ($1C8).
_PUN_GUARD = _re.compile(rb'\x41\xf8\x00\x00\x22\x7c(....)\x74\x0f\x72\xff\x70\x00\xd0\x58\x51\xc9\xff\xfc\xb0\x59', _re.S)


def _pun_chunk(rom, k):
    a = array('H')
    a.frombytes(bytes(rom[k * 0x20000:(k + 1) * 0x20000]).ljust(0x20000, b'\0'))
    if sys.byteorder == 'little':
        a.byteswap()
    return sum(a) & 0xFFFF


def pun_fix_guard(rom):
    m = _PUN_GUARD.search(bytes(rom[:0x10000]))
    if not m:
        return False
    tab = int.from_bytes(m.group(1), 'big')
    if struct.unpack_from('>I', rom, 0x1A4)[0] < len(rom) - 1:
        struct.pack_into('>I', rom, 0x1A4, len(rom) - 1)
    struct.pack_into('>H', rom, 0x18E, md_checksum(rom))
    for k in range(1, 16):
        struct.pack_into('>H', rom, tab + 2 * k, _pun_chunk(rom, k))
    struct.pack_into('>H', rom, 0x1C8, 0)
    want = struct.unpack_from('>H', rom, tab)[0]
    struct.pack_into('>H', rom, 0x1C8, (want - _pun_chunk(rom, 0)) & 0xFFFF)
    return True


_PUN_SIG = bytes.fromhex('76071418e20a6400000812d86000002e428442851818 1a1008050007'.replace(' ', ''))


def pun_decode(r, o, maxo=0x10000):
    try:
        size = r[o] << 8 | r[o + 1]
        if not 0 < size <= maxo:
            return None
        q = o + 2
        out = bytearray()
        while True:
            fl = r[q]
            q += 1
            for _ in range(8):
                if fl & 1:
                    out.append(r[q])
                    q += 1
                else:
                    b1, b2 = r[q], r[q + 1]
                    q += 2
                    if b2 & 0x80:
                        k = (b2 & 0x3F) + 1
                        if b2 & 0x40:
                            out += bytes((b1,)) * k
                        else:
                            out += bytes((b1 + i) & 0xFF for i in range(k))
                    else:
                        d = b1 | (b2 & 0xF0) << 4
                        if not d or d > len(out):
                            return None
                        for _ in range((b2 & 15) + 3):
                            out.append(out[-d])
                fl >>= 1
                if len(out) >= size:
                    return bytes(out[:size]), q - o
    except IndexError:
        return None


def pun_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65535 байтів.')
    heads = {}
    best = [(0, 0)] * n
    for i in range(n):
        key = d[i:i + 3]
        bl = bd = 0
        if len(key) == 3:
            lim = min(18, n - i)
            c = 0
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
    run = [1] * (n + 1)
    seq = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i + 1] == d[i]:
            run[i] = run[i + 1] + 1
        if d[i + 1] == (d[i] + 1) & 0xFF:
            seq[i] = seq[i + 1] + 1
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = cost[i + 1] + 9, None
        bl, bd = best[i]
        for L in range(3, bl + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, ('m', L, bd)
        for L in range(2, min(run[i], 64) + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, ('r', L, 0)
        for L in range(2, min(seq[i], 64) + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, ('s', L, 0)
        cost[i], how[i] = c, h
    out = bytearray(struct.pack('>H', n))
    i = t = 0
    fpos = 0
    while i < n:
        if not t & 7:
            fpos = len(out)
            out.append(0)
        h = how[i]
        if h is None:
            out[fpos] |= 1 << (t & 7)
            out.append(d[i])
            i += 1
        else:
            k, L, dist = h
            if k == 'm':
                out += bytes((dist & 0xFF, (dist >> 4) & 0xF0 | (L - 3)))
            elif k == 'r':
                out += bytes((d[i], 0xC0 | (L - 1)))
            else:
                out += bytes((d[i], 0x80 | (L - 1)))
            i += L
        t += 1
    return bytes(out)


def pun_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_PUN_SIG) < 0:
        return []
    refs = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, w in enumerate(a):
            if 0x200 <= w < n:
                refs.setdefault(w, []).append(st + 4 * k)
    found = {}
    for p in refs:
        if p & 1:
            continue
        x = pun_decode(r, p)
        # короткі потоки з великим стисненням — випадкові збіги в коді й даних
        if x and len(x[0]) >= 64 and 64 <= x[1] < len(x[0]) <= x[1] * 10:
            found[p] = [p, len(x[0]), x[1], 'pulz', {'refs': tuple(refs[p])}]
    res = []
    last = 0
    for p in sorted(found):
        if p < last:
            continue
        res.append(found[p])
        last = p + found[p][2]
    return res


class PunFmt(MDGameBigFmt):
    """The Punisher: 32-бітні вказівники — Rozpack переписує їх при перенесенні."""

    def pointers(self, app, e):
        a = e[0].to_bytes(4, 'big')
        return [p for p in e[4].get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено перевірку цілісності гри' if pun_fix_guard(app.rom) else ''

    def reprobe(self, app, e):
        x = pun_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'pulz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = pun_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'pulz', m]]


def detect(rom, platform):
    if platform == 'md':
        return bytes(rom).find(_PUN_SIG) >= 0
    if platform != 'snes':
        return False
    return (sfx_decomp_addr(rom) is not None or _MK3_SIG.search(rom, snes_copier_header(rom)) is not None
            or _MK1_SIG.search(bytes(rom)) is not None)


def scan_tables(rom, platform):
    return pun_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    if platform != 'snes':
        return []
    if sfx_decomp_addr(rom) is not None:
        return sfxc_scan(rom)
    m1 = mk1_scan(rom)
    if m1:
        return m1
    base = mk3_scan(rom)
    sig = _MK3_SIG.search(rom, snes_copier_header(rom))
    # WWF: розпаковувач Eclipse з адресою в $74 (у MK2 — $6A, MK3 — $7A; схожий код тайлів є й у MK2 — не чіпаємо)
    if sig and sig.group(1)[0] == 0x74 and _WWF_SIG.search(bytes(rom)):
        return wwf_scan(rom, base)
    return base


def unpack(rom, e):
    if e[3] == 'pulz':
        return pun_decode(rom, e[0])
    if e[3] == 'wwft':
        return wt_decode(rom, e[0], e[4]['s'], e[4]['n'])
    if e[3] == 'mk1z':
        return mk1_decode(rom, e[0], bool((e[4] or {}).get('rs')))
    if e[3] == 'mk3e':
        return ecl_decode(rom, e[0])
    return sfxc_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'pulz':
        return pun_encode(data)
    if kind == 'wwft':
        return wt_encode(data, meta)
    if kind == 'mk1z':
        return mk1_encode(data, meta)
    if kind == 'mk3e':
        return ecl_encode(data)
    a = rlc_encode(data)
    b = b'\x08\x00' + ecl_encode(data)
    return a if len(a) < len(b) else b


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'pulz':
        r = pun_decode(rom, off)
        return (len(r[0]), r[1]) if r else None
    if kind == 'wwft':
        return None
    if kind == 'mk1z':
        r = mk1_decode(rom, off, _MK1_RS.search(bytes(rom)) is not None)
        return (len(r[0]), r[1]) if r else None
    if kind == 'mk3e':
        r = ecl_decode(rom, off, max(max_size, 0x10000))
        return (len(r[0]), r[1]) if r else None
    r = sfxc_decode(rom, off, max(max_size, 0x10000))
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'sfxc': SculpturedFmt, 'mk3e': MK3Fmt, 'mk1z': MK1Fmt, 'wwft': WWFTFmt, 'pulz': PunFmt}
