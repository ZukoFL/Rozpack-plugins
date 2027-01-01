# -*- coding: utf-8 -*-
"""Плагін Rozpack. HAL Laboratory: Kirby's Dream Land 1/2 та інші ігри HAL (GB), Kirby Super Star, EarthBound,
Kirby's Dream Land 3 і Alcahest (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'HAL Laboratory'
PLATFORMS = ('gb', 'snes')
ORDER = 76
FORMATS = {'hal': 'HAL Laboratory', 'halc': 'HAL Laboratory (Alcahest; лише заміна на місці)'}


# дзеркальні байти (біти в зворотному порядку)
_G2_REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


# =====================================================================
#  Game Boy: стиснення HAL Laboratory (Kirby's Dream Land, Kirby's Pinball Land, Ghostbusters II та ін.). Команда: 3 біти коду + довжина-1 (5 біт;
#  код 7 — довга форма, 10 біт довжини), FF — кінець. 0 — байти як є, 1 — повтор байта, 2 — повтор пари
#  байтів, 3 — зростаюча послідовність, 4 — копія, 5 — копія з віддзеркаленими бітами, 6 — копія задом
#  наперед (адреса — 2 байти від початку виводу, старший перший). Адреси — LD HL / LD DE / LD C,банк / CALL.
# =====================================================================
_HAL_SIG = bytes.fromhex('7efeffc8e6e0fee02010')
# Ghostbusters II: CP $FF / JR NZ / POP BC / RET замість RET Z
_HAL_SIG2 = bytes.fromhex('7efeff2002c1c9e6e0fee02010')


def _hal_find(rom):
    i = rom.find(_HAL_SIG)
    if i < 0:
        i = rom.find(_HAL_SIG2)
    return i


def _hal_is(rom):
    i = _hal_find(rom)
    # у Pokémon Gold/Silver той самий початок, але є коротка відносна адреса (1ooooooo) — там це g2lz
    return i >= 0 and rom.find(bytes.fromhex('2acb7f280be67f2f83'), i, i + 0x100) < 0

def hal_stream(rom, p, lim=0x8000, strict=True):
    o = bytearray()
    q = p
    prev = None
    try:
        while True:
            b = rom[q]
            if b == 0xFF:
                return bytes(o), q + 1
            if b & 0xE0 == 0xE0:
                cmd = (b << 3) & 0xE0
                L = ((b & 3) << 8 | rom[q + 1]) + 1
                q += 2
            else:
                cmd = b & 0xE0
                L = (b & 0x1F) + 1
                q += 1
            if cmd == 0x00:
                # пакувальник HAL не ставить дві команди «байти як є» поспіль — так відсіюємо випадкові дані
                if strict is True and prev is not None and prev < 1024:
                    return None
                if q + L > len(rom):
                    return None
                o += rom[q:q + L]
                q += L
                prev = L
                if len(o) > lim:
                    return None
                continue
            prev = None
            if cmd == 0x20:
                o += bytes((rom[q],)) * L
                q += 1
            elif cmd == 0x40:
                o += bytes((rom[q], rom[q + 1])) * L
                q += 2
            elif cmd == 0x60:
                v = rom[q]
                q += 1
                o += bytes((v + k) & 0xFF for k in range(L))
            elif cmd in (0x80, 0xA0, 0xC0):
                s = rom[q] << 8 | rom[q + 1]
                q += 2
                if cmd == 0xC0:
                    if strict and (s >= len(o) or s - L + 1 < 0):
                        return None
                    for k in range(L):
                        o.append(o[s - k] if 0 <= s - k < len(o) else 0)
                else:
                    if strict and s >= len(o):
                        return None
                    for k in range(L):
                        v = o[s + k] if s + k < len(o) else 0
                        o.append(_G2_REV[v] if cmd == 0xA0 else v)
            else:
                return None
            if len(o) > lim:
                return None
    except IndexError:
        return None

def hal_decompress(rom, off):
    r = hal_stream(rom, off, 0x10000, False)
    return (r[0], r[1] - off) if r else None

def hal_scan(rom):
    rom = bytes(rom)
    if not _hal_is(rom):
        return []
    n = len(rom)
    nb = n // 0x4000
    sig = _hal_find(rom)
    # початок: LD A,E / LD (адреса),A / LD A,D / LD (адреса),A — 8 байтів, або через LDH — 6
    dec = sig - 6 if _re.match(rb'\x7b\xe0.\x7a\xe0.', rom[sig - 6:sig], _re.S) else sig - 8
    if rom[sig:sig + len(_HAL_SIG2)] == _HAL_SIG2 and rom[sig - 9] == 0xC5:
        dec = sig - 9   # PUSH BC / LD A,E / LD (a),A / LD A,D / LD (a),A
    m = _re.search(rb'\xfa..\xf5\x79\xea|\xf0.\xf5\x79\xf7', rom[max(0, dec - 0x40):dec], _re.S)
    far = max(0, dec - 0x40) + m.start() if m else -1
    found = set()

    def add(b, a):
        if 0 < b < nb and 0x4000 <= a < 0x8000:
            t = b * 0x4000 + a - 0x4000
            r = hal_stream(rom, t)
            if r and len(r[0]) >= 16 and (r[1] - 1) // 0x4000 == b:
                found.add(t)

    if far >= 0:
        call = _re.escape(b'\xcd' + far.to_bytes(2, 'little'))
        for m in _re.finditer(rb'\x21(..)\x11..\x0e(.)' + call, rom, _re.S):
            add(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        for m in _re.finditer(rb'\x21(..)\x11..\x3e(.)\x4f' + call, rom, _re.S):
            add(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        call = b'[\xcd\xc3]' + _re.escape(far.to_bytes(2, 'little'))
        for m in _re.finditer(rb'\x21(..)\x11..\x0e(.)' + call, rom, _re.S):
            add(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        # дані в банку 0: LD HL,адр / LD DE / CALL декодер напряму
        for m in _re.finditer(rb'\x21(..)\x11..\xcd' + _re.escape(dec.to_bytes(2, 'little')), rom, _re.S):
            a = int.from_bytes(m.group(1), 'little')
            if 0x150 <= a < 0x4000:
                r = hal_stream(rom, a)
                if r and len(r[0]) >= 16 and r[1] <= 0x4000:
                    found.add(a)

        def bank_of(pos, a):
            return a if a < 0x4000 else (pos // 0x4000) * 0x4000 + a - 0x4000

        def ptrs(tb, cnt=64):
            out = []
            for k in range(cnt):
                if tb + 2 * k + 1 >= n:
                    break
                out.append(rom[tb + 2 * k] | rom[tb + 2 * k + 1] << 8)
            return out

        def add_list(bk, lst):
            for a in lst:
                if not 0x4000 <= a < 0x8000:
                    break
                t = bk * 0x4000 + a - 0x4000
                r = hal_stream(rom, t) if 0 < bk < nb else None
                if not (r and len(r[0]) >= 16 and (r[1] - 1) // 0x4000 == bk):
                    break
                found.add(t)
        # обгортки: LD DE / LD C,банк / CALL далекий виклик без LD HL — HL дає викликач (Ghostbusters II)
        for m in _re.finditer(rb'(?:\x11..)?\x0e(.)' + call, rom, _re.S):
            st = m.start()
            for e0 in range(st, max(0, st - 16), -1):
                if e0 // 0x4000 != st // 0x4000 or b'\x21' in rom[e0:st]:
                    continue
                ea = e0 if e0 < 0x4000 else 0x4000 + e0 % 0x4000
                for c in _re.finditer(rb'\x21(..)\xcd' + _re.escape(ea.to_bytes(2, 'little')), rom, _re.S):
                    if e0 >= 0x4000 and c.start() // 0x4000 != e0 // 0x4000:
                        continue
                    add(m.group(1)[0], int.from_bytes(c.group(1), 'little'))
        # дворівнева таблиця: LD HL,T / індекс / ADD HL,BC / LD A,(HL+) / LD H,(HL) / LD L,A / індекс / ADD HL,BC / … / LD C,банк
        for m in _re.finditer(rb'\x21(..)\xfa..\x87\x4f\x06\x00\x09\x2a\x66\x6f\xfa..\x87\x4f\x09\x2a\x66\x6f(?:\x11..)?\x0e(.)' + call, rom, _re.S):
            t = int.from_bytes(m.group(1), 'little')
            if t >= 0x4000 and m.start() < 0x4000:
                continue
            tb = bank_of(m.start(), t)
            outer = []
            for a in ptrs(tb, 16):
                if not (t & 0xC000) == (a & 0xC000) or bank_of(m.start(), a) >= n:
                    break
                outer.append(bank_of(m.start(), a))
            for ob in outer:
                add_list(m.group(2)[0], ptrs(ob, 32))
        # записи по 6 байтів [плитки][дані банк b1][дані банк b2], банк плиток — в E (LD HL,T / LD E,банк / CALL функція)
        pat = (rb'\xe5\x2a\x66\x6f\x4b\x11..' + call + rb'\xe1\x23\x23\xe5\x2a\x66\x6f\x11..\x0e(.)' + call +
               rb'\xe1\x23\x23\x2a\x66\x6f\x11..\x0e(.)' + call)
        for m in _re.finditer(pat, rom, _re.S):
            k = rom.rfind(b'\xc9', m.start() - 24, m.start())
            k = rom.rfind(b'\xfa', k, m.start())
            if k < 0:
                continue
            ea = k if k < 0x4000 else 0x4000 + k % 0x4000
            for c in _re.finditer(rb'\x21(..)\x1e(.)\xcd' + _re.escape(ea.to_bytes(2, 'little')), rom, _re.S):
                if k >= 0x4000 and c.start() // 0x4000 != k // 0x4000:
                    continue
                tb = bank_of(c.start(), int.from_bytes(c.group(1), 'little'))
                for j in range(8):
                    rec = ptrs(tb + 6 * j, 3)
                    before = len(found)
                    for bk, a in zip((c.group(2)[0], m.group(1)[0], m.group(2)[0]), rec):
                        add_list(bk, [a])
                    if len(found) == before:
                        break
        # інший порядок: LD C,банк / [LD DE] / LD HL або LD HL / LD C,банк (Ghostbusters II)
        for m in _re.finditer(rb'\x0e(.)(?:\x11..)?\x21(..)' + call, rom, _re.S):
            add(m.group(1)[0], int.from_bytes(m.group(2), 'little'))
        for m in _re.finditer(rb'\x21(..)\x0e(.)' + call, rom, _re.S):
            add(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        # таблиця вказівників: LD HL,T / ADD HL,BC|DE / LD A,(HL+) / LD H,(HL) / LD L,A / [LD DE] / LD C,банк
        for m in _re.finditer(rb'\x21(..)[\x09\x19]\x2a\x66\x6f(?:\x11..)?\x0e(.)' + call, rom, _re.S):
            t = int.from_bytes(m.group(1), 'little')
            bk = m.group(2)[0]
            tb = t if t < 0x4000 else (m.start() // 0x4000) * 0x4000 + t - 0x4000
            if t >= 0x4000 and m.start() < 0x4000:
                continue
            for k in range(64):
                a = rom[tb + 2 * k] | rom[tb + 2 * k + 1] << 8
                if not 0x4000 <= a < 0x8000:
                    break
                before = len(found)
                add(bk, a)
                if len(found) == before and bk * 0x4000 + a - 0x4000 not in found:
                    break
    call = b'[\xcd\xc3]' + _re.escape(dec.to_bytes(2, 'little'))
    # обгортки в банку 0: LDH (x),A … CALL декодер — банк передають в A
    wraps = {m.start() for m in _re.finditer(rb'\xe0.', rom[:0x4000], _re.S)
             if _re.search(rb'\xcd' + _re.escape(dec.to_bytes(2, 'little')), rom[m.start():m.start() + 14])}
    for m in _re.finditer(rb'\x3e(.)\x21(..)\x11..[\xcd\xc3](..)', rom, _re.S):
        if int.from_bytes(m.group(3), 'little') in wraps:
            add(m.group(1)[0], int.from_bytes(m.group(2), 'little'))
    for m in _re.finditer(rb'\x21(..)\x11..' + call, rom, _re.S):
        if m.start() >= 0x4000:
            add(m.start() // 0x4000, int.from_bytes(m.group(1), 'little'))
        else:
            # код у банку 0: банк вмикають перед цим (LD A,банк / CALL перемикання)
            bk = list(_re.finditer(rb'\x3e(.)\xcd..', rom[max(0, m.start() - 8):m.start()], _re.S))
            if bk:
                add(bk[-1].group(1)[0], int.from_bytes(m.group(1), 'little'))
    # Adventures of Lolo: обгортка міняє HL і DE місцями (PUSH HL / PUSH DE / POP HL / POP DE / CALL декодер),
    # тож виклик — LD DE,джерело / LD HL,куди / CALL обгортка; банк — LD A,банк / RST 30 перед тим
    swp = b'\xe5\xd5\xe1\xd1\xcd' + dec.to_bytes(2, 'little')
    for k in _re.finditer(_re.escape(swp), rom[:0x4000]):
        for wst in range(max(0, k.start() - 12), k.start() + 1):
            wcall = b'[\xcd\xc3]' + _re.escape(wst.to_bytes(2, 'little'))
            for m in _re.finditer(rb'\x11(..)(?:\x7b\xea..\x7a\xea..|\x7b\xe0.\x7a\xe0.)?\x21..' + wcall, rom, _re.S):
                p = m.start()
                w = rom[max(0, p - 60, (p // 0x4000) * 0x4000):p]
                bks = list(_re.finditer(rb'\x3e(.)(?:\xf7|\xcd..)', w, _re.S))
                if bks and b'\xc9' not in w[bks[-1].end():]:
                    b = bks[-1].group(1)[0]
                elif p >= 0x4000:
                    b = p // 0x4000
                else:
                    continue
                add(b, int.from_bytes(m.group(1), 'little'))
    # таблиці [банк][старший][молодший] (по 3 або 5 байтів), щонайменше три записи поспіль
    memo = {}

    def ok(t):
        if t not in memo:
            r = hal_stream(rom, t, 0x4000)
            # крихітні «потоки» з 2–5 байтів у таблицях майже завжди випадкові збіги
            memo[t] = (r is not None and len(r[0]) >= 16 and r[1] - t >= 6
                       and (r[1] - 1) // 0x4000 == t // 0x4000)
        return memo[t]

    tab = set()
    for stride in (3, 5, 6):
        for st in range(stride):
            for big in (True, False):
                cur = []
                gap = 0
                for i in range(st, n - 2, stride):
                    b = rom[i]
                    a = rom[i + 1] << 8 | rom[i + 2] if big else rom[i + 2] << 8 | rom[i + 1]
                    good = 0 < b < nb and 0x4000 <= a < 0x8000
                    if good and ok(b * 0x4000 + a - 0x4000):
                        cur.append(b * 0x4000 + a - 0x4000)
                        gap = 0
                        continue
                    # одиничний пропуск (вказівник на нестиснені дані) не обриває таблицю
                    if good and cur and gap == 0:
                        gap = 1
                        continue
                    if len(cur) >= 3:
                        tab.update(cur)
                    cur = []
                    gap = 0
    # KDL2: таблиці кімнат [мол][ст][банк] → запис R: [ш][в][4 байти][вказівник P][..]; стиснене в R+16;
    # P: [вказівник Q][к-сть] стиснене в P+4; Q: [байт] стиснене в Q+1
    def ptr(i):
        b = rom[i + 2]
        a = rom[i] | rom[i + 1] << 8
        if 0 < b < nb and 0x4000 <= a < 0x8000:
            return b * 0x4000 + a - 0x4000
        return None

    def room(t):
        if t is None or t + 16 >= n or not ok(t + 16):
            return None
        pp = ptr(t + 6)
        return (t + 16, pp) if pp is not None else None

    for st in range(3):
        cur = []
        for i in range(st, n - 3, 3):
            rr = room(ptr(i))
            if rr:
                cur.append(rr)
                continue
            if len(cur) >= 3:
                for t16, pp in cur:
                    tab.add(t16)
                    if pp + 4 < n and ok(pp + 4):
                        tab.add(pp + 4)
                        q = ptr(pp)
                        if q is not None and ok(q + 1):
                            tab.add(q + 1)
            cur = []
    deccall = b'[\xcd\xc3]' + _re.escape(dec.to_bytes(2, 'little'))
    # Kirby's Pinball Land: LD A,банк / CALL перемикання / (LD DE / LD HL / CALL декодер)×N
    deccall = b'[\xcd\xc3]' + _re.escape(dec.to_bytes(2, 'little'))
    for m in _re.finditer(rb'\x11..\x21(..)' + deccall, rom, _re.S):
        w = rom[max(0, m.start() - 48):m.start()]
        bks = list(_re.finditer(rb'\x3e(.)\xcd..', w, _re.S))
        if bks and b'\xc9' not in w[bks[-1].end():]:
            b = bks[-1].group(1)[0]
            add(b, int.from_bytes(m.group(1), 'little'))
    # дворівневі таблиці: LD HL,T / RST 00 (вказівник[A]) / … / RST 00 / … / LD A,банк / CALL перемикання / … / CALL декодер
    for m in _re.finditer(rb'\x21(..)\xc7', rom[:0x4000], _re.S):
        t = int.from_bytes(m.group(1), 'little')
        w = rom[m.end():m.end() + 40]
        k2 = w.find(b'\xc7')
        if t >= 0x4000 or t < 0x100 or k2 < 0 or k2 > 16:
            continue
        mb = _re.search(rb'\x3e(.)\xcd..', w[k2:], _re.S)
        if not mb or b'\xc9' in w[:k2 + mb.end()]:
            continue
        rest = w[k2 + mb.end():]
        mc = _re.search(deccall, rest)
        if not mc or b'\xc9' in rest[:mc.start()] or mc.start() > 16:
            continue
        b = mb.group(1)[0]
        lim = 0x4000
        i = t
        while i < lim and i + 1 < 0x4000:
            a = rom[i] | rom[i + 1] << 8
            if not (t < a < 0x4000):
                break
            lim = min(lim, a)
            for q in range(64):
                pa = rom[a + 2 * q] | rom[a + 2 * q + 1] << 8
                if not (0x4000 <= pa < 0x8000 and 0 < b < nb and ok(b * 0x4000 + pa - 0x4000)):
                    break
                found.add(b * 0x4000 + pa - 0x4000)
            i += 2
    # паралельні таблиці в банку 0: n вказівників + n байтів-банків (щонайменше 3 поспіль збігаються)
    def runs(cond, step):
        out = []
        for st in range(step):
            i = st
            while i < 0x4000 - step:
                j = i
                while j < 0x4000 - step and cond(j):
                    j += step
                if (j - i) // step >= 3:
                    out.append((i, (j - i) // step))
                i = j + step
        return out

    wr = runs(lambda i: 0x40 <= rom[i + 1] < 0x80, 2)
    br = runs(lambda i: 0 < rom[i] < nb, 1)
    for wi, wn in wr:
        for bi, bn in br:
            if not (wi - 64 <= bi <= wi + 2 * wn + 64):
                continue
            for k in range(-bn + 1, wn):
                seg = []
                for q in range(max(0, k), min(wn, k + bn)):
                    b = rom[bi + q - k]
                    a = rom[wi + 2 * q] | rom[wi + 2 * q + 1] << 8
                    t = b * 0x4000 + a - 0x4000
                    if ok(t):
                        seg.append(t)
                        continue
                    if len(seg) >= 3:
                        found.update(seg)
                    seg = []
                if len(seg) >= 3:
                    found.update(seg)
    # ланцюжки: стиснені блоки часто лежать впритул — після відомого блоку пробуємо наступний
    chained = set()
    for p in sorted(found):
        q = hal_stream(rom, p)[1]
        while q not in found and q not in chained and q < n and ok(q):
            chained.add(q)
            q = hal_stream(rom, q)[1]
    found |= chained
    spans = {}
    for p in found | tab:
        r = hal_stream(rom, p)
        spans[p] = r[1]
    order = sorted(spans)
    clash = {a for a, b in zip(order, order[1:]) if spans[a] > b} | {b for a, b in zip(order, order[1:]) if spans[a] > b}
    found |= tab - clash
    res = []
    last = 0
    for p in sorted(found):
        if p < last:
            continue
        r = hal_stream(rom, p)
        res.append([p, len(r[0]), r[1] - p, 'hal', None])
        last = r[1]
    return res

def hal_compress(data):
    d = bytes(data)
    if not 1 <= len(d) <= 0x10000:
        raise ValueError('Розмір даних має бути від 1 до 65536 байт.')
    # два режими пошуку: ближні збіги (швидко) і глибший (далекі та обернені збіги) — беремо коротший
    return min((_hal_compress(d, deep) for deep in (False, True)), key=len)


def _hal_compress(d, deep):
    n = len(d)

    def hl(L):
        return 1 if L <= 32 else 2

    pos = {}
    rpos = {}
    rv = {}
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    # довжини серій наперед (інакше на довгих повтореннях пакування квадратичне)
    rl = [1] * (n + 1)
    il = [1] * (n + 1)
    pl = [2] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i + 1] == d[i]:
            rl[i] = rl[i + 1] + 1
        if d[i + 1] == (d[i] + 1) & 0xFF:
            il[i] = il[i + 1] + 1
        if i + 2 < n and d[i + 2] == d[i]:
            pl[i] = pl[i + 1] + 1
    for i in range(n):
        c = cost[i]
        cand = []
        if i + 2 < n:
            k3 = d[i:i + 3]
            best = 2
            top = min(1024, n - i)              # довший збіг неможливий — далі не шукаємо
            nc = 4 if rl[i] >= 64 else 256 if deep else 64   # усередині довгої серії вистачить кількох кандидатів
            for j in reversed(pos.get(k3, [])[-nc:]):
                L = 0
                while i + L < n and L < 1024 and d[j + L] == d[i + L]:
                    L += 1
                if L > best:
                    best = L
                    cand.append((4, L, j))
                    if L >= top:
                        break
            b5 = 2
            for j in (reversed(rv.get(d[i], [])[-nc:]) if deep else rv.get(d[i], [])[-min(nc, 48):]):
                L = 0
                while i + L < n and L < 1024 and _G2_REV[d[j + L]] == d[i + L]:
                    L += 1
                if L > b5:
                    b5 = L
                    cand.append((5, L, j))
                    if L >= top:
                        break
            b6 = 2
            for j in (reversed(rpos.get(k3, [])[-nc:]) if deep else rpos.get(k3, [])[-min(nc, 48):]):
                L = 0
                while i + L < n and j - L >= 0 and L < 1024 and d[j - L] == d[i + L]:
                    L += 1
                if L > b6:
                    b6 = L
                    cand.append((6, L, j))
                    if L >= top:
                        break
        if c < INF:
            for L in range(1, min(1024, n - i) + 1):
                cc = c + hl(L) + L
                if cc < cost[i + L]:
                    cost[i + L] = cc
                    back[i + L] = (0, L)
                if L > 64 and cc > cost[i + L] + 40:
                    break
            k = min(rl[i], 1024)
            for L in (range(2, k + 1) if k <= 40 else list(range(2, 33)) + [k]):
                cc = c + hl(L) + 1
                if cc < cost[i + L]:
                    cost[i + L] = cc
                    back[i + L] = (1, L)
            k = min(il[i], 1024)
            for L in (range(2, k + 1) if k <= 40 else list(range(2, 33)) + [k]):
                cc = c + hl(L) + 1
                if cc < cost[i + L]:
                    cost[i + L] = cc
                    back[i + L] = (3, L)
            if i + 1 < n:
                k = min(pl[i], 2048)
                for P in (range(2, k // 2 + 1) if k <= 80 else list(range(2, 33)) + [k // 2]):
                    cc = c + hl(P) + 2
                    if cc < cost[i + 2 * P]:
                        cost[i + 2 * P] = cc
                        back[i + 2 * P] = (2, 2 * P)
            for cmd, L, j in cand:
                for LL in ((range(3, L + 1) if L <= 40 else list(range(3, 33)) + [L]) if deep else {L, min(L, 32), 3}):
                    if 3 <= LL <= L:
                        cc = c + hl(LL) + 2
                        if cc < cost[i + LL]:
                            cost[i + LL] = cc
                            back[i + LL] = (cmd, LL, j)
        if i + 2 < n and not (deep and i >= 2 and rl[i - 2] >= 5 and (i & 31)):
            # усередині серії однакових байтів зберігаємо не кожну позицію — інакше вони витісняють
            # з пошуку далекі, але довші збіги
            pos.setdefault(d[i:i + 3], []).append(i)
        rv.setdefault(_G2_REV[d[i]], []).append(i)
        if i >= 2:
            rpos.setdefault(bytes((d[i], d[i - 1], d[i - 2])), []).append(i)
    toks = []
    i = n
    while i:
        t = back[i]
        toks.append((i - t[1],) + t)
        i -= t[1]
    toks.reverse()
    # сусідні «байти як є» зливаємо (гра так розпакує, а скан Rozpack інакше не впізнає блок)
    merged = []
    for t in toks:
        if t[1] == 0 and merged and merged[-1][1] == 0 and merged[-1][2] < 1024:
            i0, _c, L0 = merged[-1]
            tot = L0 + t[2]
            merged[-1] = (i0, 0, min(tot, 1024))
            if tot > 1024:
                merged.append((i0 + 1024, 0, tot - 1024))
        else:
            merged.append(t)
    toks = merged
    out = bytearray()
    for t in toks:
        i, cmd, L = t[:3]
        cnt = L // 2 if cmd == 2 else L
        cnt -= 1
        out += bytes((cmd << 5 | cnt,)) if cnt < 32 else bytes((0xE0 | cmd << 2 | cnt >> 8, cnt & 0xFF))
        if cmd == 0:
            out += d[i:i + L]
        elif cmd in (1, 3):
            out.append(d[i])
        elif cmd == 2:
            out += d[i:i + 2]
        else:
            out += bytes((t[3] >> 8, t[3] & 0xFF))
    out.append(0xFF)
    return bytes(out)


# =====================================================================
#  SNES (Kirby Super Star, SA-1; EarthBound): той самий формат HAL. Адреси — 3 байти (банк C0–FF), у таблицях
#  [адреса][00] або [адреса] поспіль і в коді LDA #банк / LDX #адреса / LDY #куди / JSL. Блоки лежать
#  щільно — за прийнятим блоком перевіряємо наступний (тайли: розмір кратний 16, стиснення дає виграш).
# =====================================================================
_HAL_SNES_SIG = _re.compile(rb'\xb7(.)\xc9\xff\xd0.(?:\xc2\x20\x98\x38\x65\1\x85\1|\x28\x2b\xab\x6b\x29\xe0\xc9\xe0|\x28\x6b\x29\xe0\xc9\xe0)', _re.S)


def hal_snes_scan(rom):
    hdr = snes_copier_header(rom)
    body = bytes(rom[hdr:])
    n = len(body)
    m = _HAL_SNES_SIG.search(body, 0, min(n, 0x100000))
    if not m:
        return []
    sig0 = m.start()
    # розпаковувач EarthBound: «байти як є» бувають поспіль (у Kirby's Dream Land 3 — ні)
    eb = body[m.end() - 8:m.end()] == bytes.fromhex('282bab6b29e0c9e0')
    cache = {}

    def ok(o):
        if o not in cache:
            x = hal_stream(body, o, 0x10000, 'refs' if eb else True) if 0 <= o < n else None
            cache[o] = (len(x[0]), x[1] - o) if x and len(x[0]) >= 64 and x[1] - o < len(x[0]) else None
        return cache[o]
    refs = {}
    for stride in (3, 4):
        for ph in range(stride):
            run = []
            p = ph
            while p <= n - 4:
                b = body[p + 2]
                if b >= 0xC0 and (stride == 3 or body[p + 3] == 0):
                    run.append((p, ((b & 0x3F) << 16) | body[p] | (body[p + 1] << 8)))
                else:
                    if len(run) >= 3:
                        good = [(q, o) for q, o in run if ok(o)]
                        if len(good) >= 3 and len(good) >= 0.6 * len(run):
                            for q, o in good:
                                refs.setdefault(o, []).append((q, q + 2, 't'))
                    run = []
                p += stride
    for m in _re.finditer(rb'\xa9([\xc0-\xff])\x00\xa2(..)\xa0..\x22', body, _re.S):
        o = ((m.group(1)[0] & 0x3F) << 16) | m.group(2)[0] | (m.group(2)[1] << 8)
        if ok(o):
            refs.setdefault(o, []).append((m.start() + 4, m.start() + 1, 'c'))
    # Kirby's Dream Land 3: LDA #адреса / LDX #банк / LDY #куди / JSL|JML на обгортку розпаковувача (поруч із ним)
    sig_a = 0x8000 | sig0 if sig0 < 0x8000 else None
    if sig_a is not None:
        for m2 in _re.finditer(rb'\xa9(..)\xa2([\xc0-\xff])\x00\xa0..[\x22\x5c](..)[\x00\x80]', body, _re.S):
            t = m2.group(3)[0] | m2.group(3)[1] << 8
            if not 0 <= t - sig_a <= 0x200:
                continue
            o = ((m2.group(2)[0] & 0x3F) << 16) | m2.group(1)[0] | (m2.group(1)[1] << 8)
            if ok(o):
                refs.setdefault(o, []).append((m2.start() + 1, m2.start() + 4, 'c'))
    # EarthBound: LDA #адреса / STA $0E / LDA #банк / STA $10 (… / JSL розпаковувач); тут розпаковувач
    # гри відомий, тож потік перевіряємо м'якше (пакувальник EarthBound ставить «байти як є» поспіль)
    sig = m.start() if eb else -1

    def calls_dec(p, w):                        # JSL на розпаковувач (перед його циклом) за кілька байтів
        for q in _re.finditer(rb'\x22(...)', body[p:p + w], _re.S):
            t = int.from_bytes(q.group(1), 'little')
            if t >> 16 >= 0xC0 and 0 <= sig - (t & 0x3FFFFF) <= 0x40:
                return True
        return False
    for m in _re.finditer(rb'\xa9(..)\x85\x0e\xa9([\xc0-\xff])\x00\x85\x10', body, _re.S):
        if not eb or not calls_dec(m.end(), 32):
            continue
        o = ((m.group(2)[0] & 0x3F) << 16) | m.group(1)[0] | (m.group(1)[1] << 8)
        if o in cache and cache[o]:
            refs.setdefault(o, []).append((m.start() + 1, m.start() + 6, 'c'))
            continue
        x = hal_stream(body, o, 0x10000, False) if o < n else None
        if x and len(x[0]) >= 16 and x[1] - o <= len(x[0]) + 16:
            cache[o] = (len(x[0]), x[1] - o)
            refs.setdefault(o, []).append((m.start() + 1, m.start() + 6, 'c'))
    acc = set(refs)
    todo = list(acc)
    while todo:
        o = todo.pop()
        e = o + ok(o)[1]
        if e not in acc and ok(e) and not ok(e)[0] & 15:
            acc.add(e)
            todo.append(e)
    res = []
    last = -1
    for o in sorted(acc, key=lambda o: (o, -len(refs.get(o, ())))):
        if o < last:
            continue
        u, c = ok(o)
        res.append([hdr + o, u, c, 'hal', tuple((hdr + a, hdr + b, k) for a, b, k in refs.get(o, ()))])
        last = o + c
    return res


class HalSnesFmt(BigBufFmt):
    """SNES: вказівники — 16-бітна адреса + банк C0–FF (з мета-даних сканування); на GB — як раніше."""
    SNES_POINTERS = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        if app.platform != 'snes':
            return super().pointers(app, e) if hasattr(super(), 'pointers') else None
        return sorted(r[0] for r in self._refs(e))

    def repoint(self, app, entry, target, ptrs):
        if app.platform != 'snes':
            return super().repoint(app, entry, target, ptrs)
        t = target - snes_copier_header(app.rom)
        n = 0
        for lo, bk, _k in self._refs(entry):
            if lo in ptrs:
                app.rom[lo], app.rom[lo + 1] = t & 0xFF, (t >> 8) & 0xFF
                app.rom[bk] = 0xC0 | (t >> 16)
                n += 1
        return n

    def reprobe(self, app, e):
        if app.platform != 'snes':
            return super().reprobe(app, e)
        r = hal_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'hal', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if app.platform != 'snes':
            return super().reprobe_new(app, entry, target, end, compressed, data_len, ptrs, found)
        r = hal_decompress(app.rom, target)
        return [[target, len(r[0]), r[1], 'hal', entry[4] if len(entry) > 4 else None]] if r else []




# =====================================================================
#  Alcahest (SNES, LoROM): той самий формат HAL; розпаковувач $80:87C6 (A = банк, X = адреса, Y = куди).
#  Адреси блоків: LDX #адреса / LDA #банк перед JSL, 24-бітні вказівники [адреса][банк 80–9F] у таблицях
#  кімнат, пари таблиць «адреси / банки» (LDA табл1,X / TAY / LDA табл2,X / TYX), записи рівнів. Блоки
#  лежать щільно — за прийнятим блоком перевіряємо наступний. Посилання різноманітні (частина — у записах
#  рівнів), тож блоки замінюються лише на місці; пакувальник Rozpack стискає не гірше за оригінал.
# =====================================================================
_ALC_SIG = _re.compile(rb'\xb7(.)\xc9\xff\xd0\x03\x28\x2b\x60\x29\xe0\xc9\xe0', _re.S)


def _alc_off(b, a):
    return ((b & 0x7F) << 15) | (a & 0x7FFF) if a >= 0x8000 and 0x80 <= b <= 0xFF else None


def alc_scan(rom):
    r = bytes(rom)
    n = len(r)
    if snes_copier_header(r) or snes_is_hirom(r) or not _ALC_SIG.search(r, 0, min(n, 0x10000)):
        return []
    cache = {}

    def ok(o):
        if o is None or not 0 <= o < n:
            return None
        if o not in cache:
            x = hal_stream(r, o, 0x10000, True)
            cache[o] = (len(x[0]), x[1] - o) if x and len(x[0]) >= 64 and x[1] - o < len(x[0]) else None
        return cache[o]
    acc = set()
    # 24-бітні вказівники
    for m in _re.finditer(rb'[\x00-\xff][\x80-\xff][\x80-\x9f]', r):
        p = m.start()
        if ok(_alc_off(r[p + 2], r[p] | r[p + 1] << 8)):
            acc.add(_alc_off(r[p + 2], r[p] | r[p + 1] << 8))
    # LDX #адреса / LDA #банк (у будь-якому порядку) перед JSL розпаковувача
    for m in _re.finditer(rb'\x22\xc6\x87\x80', r):
        w = r[max(0, m.start() - 24):m.start()]
        for mx in _re.finditer(rb'\xa2(..)', w, _re.S):
            for ma in _re.finditer(rb'\xa9(.)\x00', w, _re.S):
                o = _alc_off(ma.group(1)[0], mx.group(1)[0] | mx.group(1)[1] << 8)
                if ok(o):
                    acc.add(o)
    # пари таблиць «адреси / банки»
    for m in _re.finditer(rb'\xbf(..)([\x80-\x9f])\xa8(?:\xa6.)?\xbf(..)([\x80-\x9f])\xbb', r, _re.S):
        t1 = _alc_off(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        t2 = _alc_off(m.group(4)[0], int.from_bytes(m.group(3), 'little'))
        if t1 is None or t2 is None:
            continue
        lim1 = t2 if t1 < t2 else t1 + 0x200
        banks = {r[q] for q in range(t2, min(n, t2 + 0x200), 2) if 0x80 <= r[q] <= 0x9F}
        for q in range(t1, min(n - 1, lim1), 2):
            a = r[q] | r[q + 1] << 8
            for b in banks:
                if ok(_alc_off(b, a)):
                    acc.add(_alc_off(b, a))
    todo = list(acc)
    while todo:                                  # блоки, що йдуть щільно за прийнятими
        o = todo.pop()
        e = o + ok(o)[1]
        if e not in acc and ok(e):
            acc.add(e)
            todo.append(e)
    res = []
    last = -1
    for o in sorted(acc):
        if o < last:
            continue
        u, c = ok(o)
        res.append([o, u, c, 'halc', None])
        last = o + c
    return res


class HalAlcFmt(Fmt):
    """Alcahest: лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Адреси блоків лежать і в записах рівнів, тож блок можна замінити лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Цей блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за місце оригінального блоку, а '
                    'перенести його не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None

# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_tables(rom, platform):
    return hal_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return hal_snes_scan(rom) + alc_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return hal_decompress(rom, e[0])


def pack(data, kind, meta):
    return hal_compress(data)


BEHAVIORS = {'hal': HalSnesFmt, 'halc': HalAlcFmt}
