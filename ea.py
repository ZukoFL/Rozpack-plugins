# -*- coding: utf-8 -*-
"""Плагін Rozpack. Electronic Arts: EA LZSS (Road Rash 3, Mega Drive) і той самий алгоритм у Shantae (GBC);
LZSS 2 КБ і маска нулів (Desert Strike, Jungle Strike, Urban Strike, Mega Drive); EA LZSS у Desert Strike (SNES); у Urban Strike ще й тайли «зміни щодо
попереднього» та карти тайлів (PackBits слів і словник з бітовими індексами).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Electronic Arts'
PLATFORMS = ('md', 'gb', 'snes')
ORDER = 45
FORMATS = {'ealz': 'EA LZSS', 'shlz': 'WayForward LZSS (GBC)', 'eads': 'EA LZSS 2 КБ',
           'eazm': 'EA маска нулів', 'eadt': 'EA тайли (зміни)', 'eapb': 'EA карта (PackBits)',
           'eabm': 'EA карта (словник)', 'easn': 'EA LZSS (SNES)',
           'mjlz': 'EA LZ (Michael Jordan: Chaos in the Windy City)'}


# =====================================================================
#  Mega Drive: EA LZSS (Road Rash 3). [розмір (довге слово)][потік]: прапорці LSB-first, 1 — байт;
#  0 — 2 байти: позиція в кільці 4 КБ (молодший байт + старші 4 біти другого), довжина = молодші 4 біти + 3.
#  Кільце — пробіли, запис з $FEE. Ознаки кінця немає — розпаковка йде до заданого розміру.
# =====================================================================
_EALZ_SIG = bytes.fromhex('51cb00061c1b7607e20e64000018101b12c05382')

def ealz_decode(rom, off, max_out=0x40000, strict=False, N=0x1000, R=0xFEE, fill=0x20):
    """(дані, стиснений_розмір) або None. strict — без читань ще не записаних позицій кільця.
    N, R, fill — розмір кільця, початкова позиція запису і чим заповнене кільце."""
    n = len(rom)
    if off + 5 > n:
        return None
    size = int.from_bytes(rom[off:off + 4], 'big')
    if not 0 < size <= max_out:
        return None
    q = off + 4
    M = N - 1
    ring = bytearray(bytes((fill,)) * N)
    wr = bytearray(N) if strict else None
    w = R
    out = bytearray()
    k = fl = 0
    try:
        while True:
            if k == 0:
                fl = rom[q]
                q += 1
                k = 8
            bit = fl & 1
            fl >>= 1
            k -= 1
            if bit:
                c = rom[q]
                q += 1
                out.append(c)
                if len(out) == size:
                    break
                ring[w] = c
                if strict:
                    wr[w] = 1
                w = (w + 1) & M
            else:
                b0, b1 = rom[q], rom[q + 1]
                q += 2
                pos = (b0 | ((b1 & 0xF0) << 4)) & M
                done = False
                for i in range((b1 & 0xF) + 3):
                    pp = (pos + i) & M
                    if strict and not wr[pp]:
                        return None
                    c = ring[pp]
                    out.append(c)
                    if len(out) == size:
                        done = True
                        break
                    ring[w] = c
                    if strict:
                        wr[w] = 1
                    w = (w + 1) & M
                if done:
                    break
    except IndexError:
        return None
    return bytes(out), q - off

def ealz_decompress(rom, off, max_out=0x40000):
    return ealz_decode(rom, off, max_out)

def ealz_pack(data, N=0x1000, R=0xFEE):
    """Копії беруть лише вже розпаковані дані (без початкового вмісту кільця)."""
    data = bytes(data)
    n = len(data)
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                for s in reversed(lst[-256:]):
                    if i - s > N - 1:
                        break
                    L = 3
                    while L < lim and data[s + L] == data[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, i - s
                        if L == lim:
                            break
            else:
                lst = heads[key] = []
            lst.append(i)
            if len(lst) > 1024:
                del lst[:512]
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                f |= 1 << b
                out.append(data[i])
            else:
                pos = (R + i - bd[i]) & (N - 1)
                out += bytes((pos & 0xFF, ((pos >> 4) & 0xF0) | (L - 3)))
            i += L
        out[fpos] = f
    return bytes(out)

def ealz_compress(data):
    if not data:
        raise ValueError('Порожні дані.')
    out = len(data).to_bytes(4, 'big') + ealz_pack(data)
    return out + (b'\x00' if len(out) & 1 else b'')

def ealz_scan(rom):
    """Блоки за 32-бітними вказівниками: розмір парний, перший елемент — байт (у кільці ще нічого немає),
    жодних посилань на незаписані позиції кільця — так пакує справжній пакувальник, а випадкові дані — ні."""
    n = len(rom)
    if n < 8 or rom.find(_EALZ_SIG) < 0:
        return []
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w & 0xFFFFFF for w in a if 0x200 <= (w & 0xFFFFFF) < n - 8 and not w & 1)
    res = []
    for o in sorted(cand):
        if rom[o] or not rom[o + 4] & 1:
            continue
        s = int.from_bytes(rom[o:o + 4], 'big')
        if s < 64 or s > 0x40000 or s & 1:
            continue
        r = ealz_decode(rom, o, strict=True)
        if r and r[1] <= s + s // 8 + 8:
            res.append([o, s, r[1], 'ealz', None])
    return res

# =====================================================================
#  Mega Drive: Desert Strike, Jungle Strike, Urban Strike. Ресурси описано записами [слово][розмір (слово)][тип (слово)][довжина (u32)]
#  [адреса (u32)]. Тип 6 — EA LZSS з кільцем 2 КБ (запис з $7EE, кільце не очищується; довжина — стиснена;
#  блок: [розмір (u32)][потік]). Тип $16 — маска нулів (кадри спрайтів): на кожні 16 слів — слово-маска,
#  молодший біт першим, 1 — нульове слово, 0 — слово з потоку (довжина = розмір розпакованого).
# =====================================================================
_EADS_SIG = bytes.fromhex('3e3c07ee76007c0051cb00061c1b7607e20e')
_EAZM_SIG = bytes.fromhex('381c3601e24c6500001033dc00c00000')
_EADS_N, _EADS_R = 0x800, 0x7EE

def eads_decode(rom, off, max_out=0x10000, strict=False):
    return ealz_decode(rom, off, max_out, strict, _EADS_N, _EADS_R, 0)

def eads_compress(data):
    if not data or len(data) > 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65 535 байт.')
    out = len(data).to_bytes(4, 'big') + ealz_pack(data, _EADS_N, _EADS_R)
    return out + (b'\x00' if len(out) & 1 else b'')

def eazm_decode(rom, off, size):
    """(дані, стиснений_розмір) або None; size — розмір розпакованого (кратний 32)."""
    if size <= 0 or size & 31:
        return None
    out = bytearray()
    q = off
    try:
        for _g in range(size // 32):
            m = (rom[q] << 8) | rom[q + 1]
            q += 2
            for b in range(16):
                if m >> b & 1:
                    out += b'\x00\x00'
                else:
                    if q + 2 > len(rom):
                        return None
                    out += rom[q:q + 2]
                    q += 2
    except IndexError:
        return None
    return bytes(out), q - off

def eazm_compress(data):
    data = bytes(data)
    if not data or len(data) & 31 or len(data) > 0xFFFF:
        raise ValueError('Розмір даних має бути кратним 32 байтам (до 65 535).')
    out = bytearray()
    for g in range(0, len(data), 32):
        m = 0
        words = bytearray()
        for b in range(16):
            w = data[g + 2 * b:g + 2 * b + 2]
            if w == b'\x00\x00':
                m |= 1 << b
            else:
                words += w
        out += m.to_bytes(2, 'big') + words
    return bytes(out)

def eads_records(rom):
    """{(адреса, формат): [позиції слова типу в записах]}."""
    n = len(rom)
    has_lz = rom.find(_EADS_SIG, 0, min(n, 0x100000)) >= 0     # Jungle Strike: код далі за $40000
    has_zm = rom.find(_EAZM_SIG, 0, min(n, 0x100000)) >= 0
    if not (has_lz or has_zm):
        return {}
    res = {}
    for t, kind, ok in ((b'\x00\x06', 'eads', has_lz), (b'\x00\x16', 'eazm', has_zm)):
        if not ok:
            continue
        i = rom.find(t, 4)
        while 0 <= i < n - 10:
            if not i & 1 and rom[i - 4:i - 2] == b'\x00\x01':
                size = (rom[i - 2] << 8) | rom[i - 1]
                ln = int.from_bytes(rom[i + 2:i + 6], 'big')
                pt = int.from_bytes(rom[i + 6:i + 10], 'big')
                if size and 0x200 <= pt < n and not pt & 1 and 0 < ln < 0x10000:
                    res.setdefault((pt, kind), []).append(i)
            i = rom.find(t, i + 1)
    return res

def eads_scan(rom):
    res = []
    for (pt, kind), ps in sorted(eads_records(rom).items()):
        p = ps[0]
        size = (rom[p - 2] << 8) | rom[p - 1]
        ln = int.from_bytes(rom[p + 2:p + 6], 'big')
        if kind == 'eads':
            # точний збіг розміру й стисненої довжини із записом; кілька блоків гри беруть 1–5 байтів
            # з ще не записаного кільця (пакувальник гри вважав його нульовим) — розпаковуємо з нулями
            r = eads_decode(rom, pt)
            if r and len(r[0]) == size and r[1] == ln:
                res.append([pt, size, r[1], 'eads', {'recs': ps}])
        else:
            # довжина в записі — розмір розпакованого (Desert Strike) або стиснена довжина + 2 (частина
            # записів Urban Strike); записи з іншим значенням — не маска нулів
            r = eazm_decode(rom, pt, size)
            if r:
                lns = {q: int.from_bytes(rom[q + 2:q + 6], 'big') for q in ps}
                ok = [q for q in ps if (rom[q - 2] << 8 | rom[q - 1]) == size and lns[q] in (size, r[1] + 2)]
                if ok:
                    c2 = [q for q in ok if lns[q] != size]
                    res.append([pt, size, r[1], 'eazm', {'recs': ok, 'size': size, 'c2': c2}])
    return res

# Захист Desert Strike: сума 32-бітних слів від 0 (крім слова з контрольною сумою заголовка $18C)
# порівнюється з константою в коді; інакше — червоний екран. Константа лежить поза сумованою ділянкою,
# тож після вставки записуємо туди нову суму.
_EADS_GUARD = _re.compile(rb'\x22\x3c(....)\xb0\xfc\x01\x8c\x66\x04\x58\x48\x60\x02\xd0\x98'
                          rb'\x53\x81\x6e\xf0\x0c\x80(....)', _re.S)

def eads_fix_guard(rom):
    """Оновити константу перевірки цілісності. True — змінено."""
    m = _EADS_GUARD.search(bytes(rom))
    if not m:
        return False
    cnt = int.from_bytes(m.group(1), 'big')
    if cnt * 4 > m.start(2) or cnt * 4 > len(rom):
        return False
    a = array('I')
    a.frombytes(bytes(rom[:cnt * 4]))
    if sys.byteorder == 'little':
        a.byteswap()
    total = (sum(a) - a[0x18C // 4]) & 0xFFFFFFFF
    if int.from_bytes(rom[m.start(2):m.end(2)], 'big') == total:
        return False
    rom[m.start(2):m.end(2)] = total.to_bytes(4, 'big')
    return True

# =====================================================================
#  Urban Strike. 1) Тип $12 у записах ресурсів — тайли «зміни щодо попереднього»: [кількість тайлів (слово)],
#     далі на тайл слово керування й нові слова. Тайл — дві половини по 8 слів; біт i молодшого байта —
#     слово i першої половини береться з потоку, інакше лишається з тієї самої половини попереднього тайла;
#     старший байт — те саме для другої половини. Довжина в записі — стиснена.
#  2) Карти тайлів — описи [висота][ширина×2][режим (слово)][довжина (u32)][адреса (u32)]:
#     режим $0A — PackBits слів по рядках (c ≥ 0 — c+1 слів як є, c < 0 — 1−c повторів наступного слова);
#     режим $1E — [біт на індекс (слово)][довжина словника в байтах (u32)][словник слів][індекси: слова BE,
#     біти від молодшого, поспіль].
# =====================================================================
_EADT_SIG = bytes.fromhex('284a381ce3443a1c3c050286000000 0f'.replace(' ', ''))
_EAPB_SIG = bytes.fromhex('3e196d000022de419a476d000042')
_EABM_SIG = bytes.fromhex('3a1920192449d3c0')


def eadt_decode(rom, off, max_tiles=0x800):
    """(дані, довжина_стисненого) або None."""
    if off + 2 > len(rom):
        return None
    n = int.from_bytes(rom[off:off + 2], 'big')
    if not 0 < n <= max_tiles:
        return None
    q = off + 2
    halves = [[None] * 8, [None] * 8]
    out = bytearray()
    try:
        for _t in range(n):
            ctl = (rom[q] << 8) | rom[q + 1]
            q += 2
            for h in (0, 1):
                bits = (ctl >> (8 * h)) & 0xFF
                hv = halves[h]
                for i in range(8):
                    if bits >> i & 1:
                        hv[i] = bytes(rom[q:q + 2])
                        if len(hv[i]) < 2:
                            return None
                        q += 2
                    elif hv[i] is None:
                        return None          # слово ще не задане: перший тайл має бути повним
                out += b''.join(hv)
    except IndexError:
        return None
    return bytes(out), q - off


def eadt_compress(data):
    data = bytes(data)
    if not data or len(data) & 31 or len(data) // 32 > 0x800:
        raise ValueError('Розмір даних має бути кратним 32 байтам (цілі тайли, до 2048).')
    n = len(data) // 32
    out = bytearray(n.to_bytes(2, 'big'))
    prev = None
    for t in range(n):
        tl = data[32 * t:32 * t + 32]
        ctl = 0
        words = bytearray()
        for k in range(16):
            w = tl[2 * k:2 * k + 2]
            if prev is None or prev[2 * k:2 * k + 2] != w:
                ctl |= 1 << k
                words += w
        out += ctl.to_bytes(2, 'big') + words
        prev = tl
    return bytes(out)


def eapb_decode(rom, off, w, h, ln):
    """PackBits слів по рядках: рівно w×h слів і рівно ln байт."""
    out = bytearray()
    q = off
    end = off + ln
    if end > len(rom):
        return None
    for _y in range(h):
        left = w
        while left > 0:
            if q + 2 > end:
                return None
            c = int.from_bytes(rom[q:q + 2], 'big', signed=True)
            q += 2
            if c >= 0:
                k = c + 1
                if k > left or q + 2 * k > end:
                    return None
                out += rom[q:q + 2 * k]
                q += 2 * k
            else:
                k = 1 - c
                if k > left or q + 2 > end:
                    return None
                out += rom[q:q + 2] * k
                q += 2
            left -= k
    return (bytes(out), q - off) if q == end else None


def eapb_compress(data, w, h):
    data = bytes(data)
    if len(data) != 2 * w * h:
        raise ValueError('Карта має бути %d×%d тайлів (%d байт).' % (w, h, 2 * w * h))
    out = bytearray()
    for y in range(h):
        row = [data[2 * (y * w + x):2 * (y * w + x) + 2] for x in range(w)]
        n = len(row)
        run = [1] * (n + 1)
        for i in range(n - 2, -1, -1):
            if row[i] == row[i + 1]:
                run[i] = run[i + 1] + 1
        INF = 1 << 30
        cost = [INF] * (n + 1)
        how = [None] * (n + 1)
        cost[n] = 0
        for i in range(n - 1, -1, -1):
            for k in range(1, min(n - i, 0x7FFF) + 1):
                v = 1 + k + cost[i + k]
                if v < cost[i]:
                    cost[i], how[i] = v, ('L', k)
            if run[i] >= 2:
                for k in range(2, min(run[i], 0x8000) + 1):
                    v = 2 + cost[i + k]
                    if v < cost[i]:
                        cost[i], how[i] = v, ('R', k)
        i = 0
        while i < n:
            op, k = how[i]
            if op == 'L':
                out += (k - 1).to_bytes(2, 'big') + b''.join(row[i:i + k])
            else:
                out += (1 - k).to_bytes(2, 'big', signed=True) + row[i]
            i += k
    return bytes(out)


def eabm_decode(rom, off, w, h, ln):
    if off + 6 > len(rom) or off + ln > len(rom):
        return None
    bits = (rom[off] << 8) | rom[off + 1]
    doff = int.from_bytes(rom[off + 2:off + 6], 'big')
    if not 1 <= bits <= 16 or doff & 1 or not 0 < doff <= ln - 6:
        return None
    dic = off + 6
    st = dic + doff
    nd = doff // 2
    need = (w * h * bits + 15) // 16
    if 6 + doff + 2 * need != ln:
        return None
    acc = nb = 0
    q = st
    mask = (1 << bits) - 1
    out = bytearray()
    for _ in range(w * h):
        while nb < bits:
            acc |= ((rom[q] << 8) | rom[q + 1]) << nb
            q += 2
            nb += 16
        i = acc & mask
        acc >>= bits
        nb -= bits
        if i >= nd:
            return None
        out += rom[dic + 2 * i:dic + 2 * i + 2]
    return bytes(out), ln


def eabm_compress(data, w, h):
    data = bytes(data)
    if len(data) != 2 * w * h:
        raise ValueError('Карта має бути %d×%d тайлів (%d байт).' % (w, h, 2 * w * h))
    words = [data[i:i + 2] for i in range(0, len(data), 2)]
    dic = list(dict.fromkeys(words))
    bits = max(1, (len(dic) - 1).bit_length())
    if bits > 16:
        raise ValueError('Забагато різних тайлів для словника.')
    idx = {wd: i for i, wd in enumerate(dic)}
    st = bytearray()
    acc = nb = 0
    for wd in words:
        acc |= idx[wd] << nb
        nb += bits
        while nb >= 16:
            st += (acc & 0xFFFF).to_bytes(2, 'big')
            acc >>= 16
            nb -= 16
    if nb:
        st += (acc & 0xFFFF).to_bytes(2, 'big')
    return bits.to_bytes(2, 'big') + (2 * len(dic)).to_bytes(4, 'big') + b''.join(dic) + bytes(st)


def eamap_descs(rom):
    """{(адреса, режим): [позиції описів]} — описи карт [висота][ширина×2][режим][довжина][адреса]."""
    n = len(rom)
    lim = min(n, 0x40000)
    modes = []
    if rom.find(_EAPB_SIG, 0, lim) >= 0:
        modes.append(0x0A)
    if rom.find(_EABM_SIG, 0, lim) >= 0:
        modes.append(0x1E)
    res = {}
    for md in modes:
        pat = md.to_bytes(2, 'big')
        i = rom.find(pat, 4)
        while 0 <= i < n - 10:
            p = i - 4
            if not p & 1:
                f1 = (rom[p] << 8) | rom[p + 1]
                f2 = (rom[p + 2] << 8) | rom[p + 3]
                ln = int.from_bytes(rom[i + 2:i + 6], 'big')
                pt = int.from_bytes(rom[i + 6:i + 10], 'big')
                if (not f2 & 1 and 0 < f1 <= 0x200 and 0 < f2 <= 0x400 and 0 < ln < 0x10000
                        and 0x200 <= pt < n and not pt & 1):
                    w, h = f2 // 2, f1
                    r = (eapb_decode if md == 0x0A else eabm_decode)(rom, pt, w, h, ln)
                    if r:
                        res.setdefault((pt, md), []).append((p, w, h))
            i = rom.find(pat, i + 1)
    return res


def ea_us_scan(rom):
    res = []
    if rom.find(_EADT_SIG, 0, min(len(rom), 0x40000)) >= 0:
        recs = {}
        i = rom.find(b'\x00\x12', 4)
        n = len(rom)
        while 0 <= i < n - 10:
            if not i & 1 and rom[i - 4:i - 2] == b'\x00\x01':
                pt = int.from_bytes(rom[i + 6:i + 10], 'big')
                if 0x200 <= pt < n and not pt & 1:
                    recs.setdefault(pt, []).append(i)
            i = rom.find(b'\x00\x12', i + 1)
        for pt, ps in sorted(recs.items()):
            r = eadt_decode(rom, pt)
            if not r:
                continue
            ok = [q for q in ps if (rom[q - 2] << 8 | rom[q - 1]) == len(r[0])
                  and int.from_bytes(rom[q + 2:q + 6], 'big') == r[1]]
            if ok:
                res.append([pt, len(r[0]), r[1], 'eadt', {'recs': ok}])
    for (pt, md), ds in sorted(eamap_descs(rom).items()):
        _p, w, h = ds[0]
        ln = int.from_bytes(rom[_p + 6:_p + 10], 'big')
        r = (eapb_decode if md == 0x0A else eabm_decode)(rom, pt, w, h, ln)
        if r:
            res.append([pt, len(r[0]), r[1], 'eapb' if md == 0x0A else 'eabm',
                        {'descs': [d[0] for d in ds if d[1:] == (w, h)], 'w': w, 'h': h}])
    return res


class EADSFmt(MDGameBigFmt):
    """Desert Strike: у записах ресурсу — розмір розпакованого і (для LZSS) стиснена довжина."""

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено перевірку цілісності гри' if eads_fix_guard(app.rom) else ''

    def update_tables(self, app, entry, blob, data_len):
        if len(entry) < 5 or not isinstance(entry[4], dict):
            return
        size = data_len or entry[1]
        if entry[3] == 'eads':
            r = eads_decode(bytes(blob) + bytes(4), 0)
            ln = r[1] if r else len(blob)
        elif entry[3] == 'eadt':
            ln = len(blob)
        else:
            ln = size
        c2 = set(entry[4].get('c2', ()))
        for p in entry[4]['recs']:
            struct.pack_into('>H', app.rom, p - 2, size)
            struct.pack_into('>I', app.rom, p + 2, len(blob) + 2 if p in c2 else ln)


class EAMapFmt(EADSFmt):
    """Карта тайлів Urban Strike: розміри карти задано в описі — дані мають бути того самого розміру;
    після вставки оновлюється довжина в описах."""
    WARN_BIGGER = False

    def update_tables(self, app, entry, blob, data_len):
        if len(entry) < 5 or not isinstance(entry[4], dict):
            return
        for p in entry[4].get('descs', ()):
            struct.pack_into('>I', app.rom, p + 6, len(blob))

# =====================================================================
#  Game Boy Color: LZSS (Shantae). Той самий алгоритм, що й EA LZSS (кільце 4 КБ з пробілів, запис з $FEE,
#  прапорці LSB-first, 1 — байт), але без заголовка: адресу, банк, куди і розмір записано після
#  CALL розпаковувача — [адреса][банк][куди][банк VRAM][розмір]. Потік не виходить за свій банк.
# =====================================================================
_SHLZ_ENTRY = bytes.fromhex('e12ae0942ae0952ae0962a5fe0972a57e0982ae0992a83e09a2a8ae09b')

def shlz_sites(rom):
    """{адреса блоку: [(позиція параметрів, розмір), …]}."""
    rom = bytes(rom)
    i = rom.find(_SHLZ_ENTRY)
    if i < 0 or i >= 0x4000:
        return {}
    res = {}
    call = b'\xcd' + i.to_bytes(2, 'little')
    nb = len(rom) // 0x4000
    for m in _re.finditer(_re.escape(call), rom):
        p = m.end()
        if p + 8 > len(rom):
            continue
        a = rom[p] | rom[p + 1] << 8
        b = rom[p + 2]
        size = rom[p + 6] | rom[p + 7] << 8
        if not 0x4000 <= a < 0x8000 or not 0 < b < nb or not size:
            continue
        res.setdefault(b * 0x4000 + a - 0x4000, []).append((p, size))
    return res

def shlz_decode(rom, src, size):
    end = (src // 0x4000 + 1) * 0x4000
    r = ealz_decode(size.to_bytes(4, 'big') + bytes(rom[src:end]), 0, 0x10000)
    return (r[0], r[1] - 4) if r and len(r[0]) == size else None

def shlz_scan(rom):
    """Записи [адреса, розмір, стиснено, 'shlz', (позиції параметрів…)]."""
    res = []
    for src, ss in sorted(shlz_sites(rom).items()):
        size = max(z for _p, z in ss)
        r = shlz_decode(rom, src, size)
        if r:
            res.append([src, size, r[1], 'shlz', tuple(p for p, _z in ss)])
    return res

def shlz_decompress(rom, e):
    if len(e) > 4 and isinstance(e[4], tuple) and e[4]:
        p = e[4][0]
        return shlz_decode(rom, e[0], rom[p + 6] | rom[p + 7] << 8)
    return None

def shlz_compress(data):
    if not data or len(data) > 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байт.')
    return ealz_pack(data)

class EALZFmt(MDGameBigFmt):
    pass

class ShantaeFmt(Fmt):
    """LZSS (Shantae): розмір записано в параметрах кожного виклику розпаковувача."""
    WARN_BIGGER = True

    def update_tables(self, app, entry, blob, data_len):
        if len(entry) > 4 and isinstance(entry[4], tuple):
            for p in entry[4]:
                struct.pack_into('<H', app.rom, p + 6, data_len or entry[1])


# =====================================================================
#  SNES (Desert Strike: Return to the Gulf, LoROM): [слово розміру, молодшим байтом уперед] + EA LZSS
#  (кільце 4 КБ з пробілів, запис з $FEE). Біт 15 слова — дані без стиснення (їх не показуємо).
#  Розпаковувачі: у VRAM (A = адреса, X = банк, Y = адреса VRAM) і в WRAM $7F. Потік може переходити
#  в наступний банк LoROM (у файлі — суцільно). Посилання: LDA #адреса / LDX #банк / LDY / JSL і таблиці
#  записів [адреса (2)][банк][00] у банку розпаковувача. Лише заміна на місці.
# =====================================================================
_EASN_SIG = _re.compile(rb'\xa0\xee\x0f\x46(.)\xa5\1\x89\x00\x01\xd0.\xa7(.)', _re.S)


def _easn_view(rom, off):
    # ealz_decode читає 4-байтовий розмір BE: підставляємо його замість слова LE
    w = rom[off] | rom[off + 1] << 8
    return w.to_bytes(4, 'big') + bytes(rom[off + 2:off + 2 + 0x10000])


def easn_decompress(rom, off, max_out=0x8000):
    if off + 3 > len(rom):
        return None
    w = rom[off] | rom[off + 1] << 8
    if w & 0x8000 or not w or w > max_out:
        return None
    r = ealz_decode(_easn_view(rom, off), 0, max_out)
    return (r[0], r[1] - 2) if r else None


def _easn_pack(data, tie):
    """Копії беруть уже розпаковані дані або пробіли початкового кільця."""
    data = bytes(data)
    n = len(data)
    N = 0x1000
    K = 0xFEE                                   # пробіли початкового кільця (позиції 0…$FED) — «до» даних
    Z = b' ' * K + data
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
    out = min((_easn_pack(data, t) for t in (False, True)), key=len)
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


def easn_compress(data):
    if not 0 < len(data) < 0x8000:
        raise ValueError('Розмір даних має бути від 1 до 32767 байтів.')
    data = bytes(data)
    return struct.pack('<H', len(data)) + min((_easn_pack(data, t) for t in (False, True)), key=len)


def easn_scan(rom):
    r = bytes(rom)
    sigs = list(_EASN_SIG.finditer(r))
    if not sigs:
        return []
    hdr = snes_copier_header(r)
    nb = (len(r) - hdr) // 0x8000

    def lorom(bank, addr):
        if addr < 0x8000 or bank & 0x7F >= nb:
            return None
        return hdr + (bank & 0x7F) * 0x8000 + (addr & 0x7FFF)
    # входи: PHB / PEA $7F7F / PLB / PLB перед STA $4C (dp зі знайденої сигнатури)
    ents = set()
    for m in sigs:
        for k in _re.finditer(rb'\x8b\xf4\x7f\x7f\xab\xab[\x64\x85]', r[max(0, m.start() - 0x100):m.start()]):
            k = max(0, m.start() - 0x100) + k.start()
            ents.add(0x800000 | ((k - hdr) // 0x8000) << 16 | 0x8000 | ((k - hdr) & 0x7FFF))
    found = {}
    strong = set()

    def add(o, st=False):
        if o is None:
            return False
        if st:
            strong.add(o)
        if o in found:
            return True
        x = easn_decompress(r, o)
        if not x or len(x[0]) < 16:
            return False
        found[o] = [o, len(x[0]), x[1], 'easn', None]
        return True
    if not ents:
        return []
    call = b'(?:' + b'|'.join(b'\\x22' + _re.escape(bytes((e & 0xFF, (e >> 8) & 0xFF))) + b'[' + _re.escape(bytes(((e >> 16) & 0x7F,))) +
                               _re.escape(bytes(((e >> 16) | 0x80,))) + b']' for e in ents) + b')'
    for m in _re.finditer(rb'\xa9(..)\xa2(.)\x00\xa0..' + call, r, _re.S):
        add(lorom(m.group(2)[0], int.from_bytes(m.group(1), 'little')), True)
    # переходи JMP усередині банку розпаковувача
    for e in ents:
        b = (e >> 16) & 0x7F
        lo = hdr + b * 0x8000
        jmp = b'\x4c' + bytes((e & 0xFF, (e >> 8) & 0xFF))
        for m in _re.finditer(rb'\xa9(..)\xa2(.)\x00\xa0..' + _re.escape(jmp), r[lo:lo + 0x8000], _re.S):
            add(lorom(m.group(2)[0], int.from_bytes(m.group(1), 'little')), True)
    # таблиці [адреса][банк][00] у банках розпаковувачів: щонайменше 3 записи поспіль (стиснені
    # блоки або дані без стиснення), серед них щонайменше 2 стиснені
    for b in {(e >> 16) & 0x7F for e in ents}:
        st = hdr + b * 0x8000
        end = min(len(r) - 4, st + 0x8000)
        while st < end:
            run = []
            q = st
            while q + 4 <= len(r):
                if r[q + 3] != 0 or r[q + 1] < 0x80 or r[q + 2] >= nb:
                    break
                o = lorom(r[q + 2], r[q] | r[q + 1] << 8)
                w = r[o] | r[o + 1] << 8 if o is not None and o + 2 <= len(r) else 0
                if w & 0x8000:
                    run.append(None)                   # дані без стиснення — запис дійсний
                else:
                    x = easn_decompress(r, o) if o is not None else None
                    if not x or len(x[0]) < 16:
                        break
                    run.append(o)
                q += 4
            lz = [o for o in run if o is not None]
            if len(run) >= 3 and len(lz) >= 2:
                for o in lz:
                    add(o)
                st = q
            else:
                st += 1
    # перекриття: спершу блоки з коду, потім із таблиць (запис таблиці міг бути випадковим)
    acc = []
    for o in sorted(found, key=lambda k: (k not in strong, k)):
        e = o + found[o][2]
        if not any(a < e and o < b for a, b in acc):
            acc.append((o, e))
    return [found[o] for o, _e in sorted(acc)]


class EASnesFmt(Fmt):
    """Адреси — у коді й таблицях гри: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреси блоків записано в коді й таблицях гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреси блоків записано в коді гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = easn_decompress(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'easn', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []



# =====================================================================
#  Michael Jordan: Chaos in the Windy City (SNES): LZ ($C2:2D84) — байт-прапорці (старший біт першим):
#  1 — байт як є; 0 — слово W: відстань W & FFF (0 — кінець), довжина (W >> 12) + 2, а якщо W >> 12 = 0 —
#  ще байт: довжина байт + 17. Копія — MVN (байт за байтом). Адреси в коді: LDY #(банк:адреса_ст) / LDA #адреса;
#  частина блоків лежить в архівах рівнів (зсуви в заголовку архіву) — їх можна замінити лише на місці.
# =====================================================================
_MJ_SIG = _re.compile(rb'\xab\xa0\x00\x00\xb7(.)\xc8\x29\xff\x00\xeb\x09\x80\x00\x85(.)\x06\2\x90.\xf0.\xb7\1\xc8', _re.S)

def mj_decode(r, p, maxo=0x10000):
    """(дані, кінець) або None."""
    try:
        q = p; out = bytearray(); fl = 0; nb = 0
        while True:
            if nb == 0:
                fl = r[q]; q += 1; nb = 8
            nb -= 1
            b = fl >> 7 & 1; fl = (fl << 1) & 0xFF
            if b:
                out.append(r[q]); q += 1
            else:
                w = r[q] | r[q + 1] << 8
                d = w & 0xFFF
                if d == 0:
                    return bytes(out), q + 2
                n = w >> 12; q += 2
                if n:
                    L = n + 2
                else:
                    L = r[q] + 17; q += 1
                s = len(out) - d
                if s < 0: return None
                for k in range(L): out.append(out[s + k])
            if len(out) > maxo: return None
    except IndexError:
        return None


def mj_encode(data):
    d = bytes(data); n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    head = {}; best = [None] * n
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = head.get(key)
            if lst:
                bl = 0; bj = 0; lim = min(272, n - i); cnt = 0
                for j in reversed(lst):
                    if i - j > 4095: break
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
    INF = 1 << 60
    cost = [INF] * (n + 1); how = [1] * (n + 1); cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]; h = 1
        if best[i]:
            L0 = best[i][0]
            for L in (range(3, L0 + 1) if L0 <= 40 else list(range(3, 41)) + [L0]):
                v = (17 if L <= 17 else 25) + cost[i + L]
                if v < c: c, h = v, L
        cost[i] = c; how[i] = h
    out = bytearray(); fp = -1; nb = 0
    def flag(b):
        nonlocal fp, nb
        if nb == 0:
            fp = len(out); out.append(0); nb = 8
        nb -= 1
        if b: out[fp] |= 1 << nb
    i = 0
    while i < n:
        L = how[i]
        if L == 1:
            flag(1); out.append(d[i]); i += 1
        else:
            dist = best[i][1]
            flag(0)
            if L <= 17:
                w = dist | (L - 2) << 12
                out += bytes((w & 255, w >> 8))
            else:
                out += bytes((dist & 255, dist >> 8, L - 17))
            i += L
    flag(0); out += b'\0\0'
    return bytes(out)



def mj_scan(rom):
    r = bytes(rom)
    if not _MJ_SIG.search(r, 0, min(len(r), 0x80000)):
        return []
    hdr = snes_copier_header(r)
    found = []
    p = hdr
    while p < len(r):
        if r[p] == r[p + 1] == r[p + 2] == r[p + 3] if p + 4 <= len(r) else True:
            p += 1                              # заповнення (FF/00) — не потік
            continue
        x = mj_decode(r, p)
        if x and len(x[0]) >= 128 and 32 <= x[1] - p < len(x[0]) and len(x[0]) <= 12 * (x[1] - p):
            found.append((p, x))
            p = x[1]
        else:
            p += 1
    starts = {p for p, _ in found}
    refs = {}
    for m in _re.finditer(rb'\xa0(.)([\xc0-\xff])\xa9(.)(.)', r, _re.S):   # LDY #(банк, адреса ст.) / LDA #адреса
        if m.group(1) != m.group(4):
            continue
        o = (((m.group(2)[0] & 0x3F) << 16) | m.group(3)[0] | m.group(4)[0] << 8) + hdr
        if o in starts:
            refs.setdefault(o, []).append(('c', m.start()))
    for m in _re.finditer(rb'(?=(..)([\xc0-\xff]))', r, _re.S):            # таблиці [адреса][банк]
        o = (((m.group(2)[0] & 0x3F) << 16) | m.group(1)[0] | m.group(1)[1] << 8) + hdr
        if o in starts and not any(k == 'c' and q <= m.start() <= q + 5 for k, q in refs.get(o, ())):
            refs.setdefault(o, []).append(('t', m.start()))
    return [[p, len(x[0]), x[1] - p, 'mjlz', {'refs': tuple(refs.get(p, ()))}] for p, x in found]


class MJFmt(Fmt):
    """Michael Jordan: блоки з адресою в коді чи таблиці можна переносити; блоки з архівів — лише на місці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [p for _k, p in self._refs(e)]

    def pack_for(self, rom, e, data):
        return mj_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено (блок з архіву рівня): замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = o & 0xFFFF
        b = 0xC0 | (o >> 16)
        n = 0
        for k, p in self._refs(entry):
            if p not in ptrs:
                continue
            if k == 'c':
                app.rom[p + 1] = a >> 8
                app.rom[p + 2] = b
                app.rom[p + 4] = a & 0xFF
                app.rom[p + 5] = a >> 8
            else:
                app.rom[p] = a & 0xFF
                app.rom[p + 1] = a >> 8
                app.rom[p + 2] = b
            n += 1
        return n

    def reprobe(self, app, e):
        x = mj_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1] - e[0], 'mjlz', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = mj_decode(app.rom, target)
        return [[target, len(x[0]), x[1] - target, 'mjlz', entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_full(rom, platform, opt):
    return ealz_scan(rom) if platform == 'md' else []


def scan_tables(rom, platform):
    if platform == 'md':
        return eads_scan(rom) + ea_us_scan(rom)
    if platform == 'snes':
        return easn_scan(rom) + mj_scan(rom)
    return shlz_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    k = e[3]
    if k == 'mjlz':
        x = mj_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if k == 'easn':
        return easn_decompress(rom, e[0])
    if k == 'ealz':
        return ealz_decompress(rom, e[0])
    if k == 'eads':
        return eads_decode(rom, e[0])
    if k == 'eazm':
        if len(e) > 4 and isinstance(e[4], dict):
            return eazm_decode(rom, e[0], e[4]['size'])
        return None
    if k == 'eadt':
        return eadt_decode(rom, e[0])
    if k in ('eapb', 'eabm'):
        if len(e) > 4 and isinstance(e[4], dict) and e[4].get('descs'):
            p = e[4]['descs'][0]
            ln = int.from_bytes(rom[p + 6:p + 10], 'big')
            return (eapb_decode if k == 'eapb' else eabm_decode)(rom, e[0], e[4]['w'], e[4]['h'], ln)
        return None
    return shlz_decompress(rom, e)


def pack(data, kind, meta):
    if kind == 'mjlz':
        return mj_encode(data)
    if kind == 'easn':
        return easn_compress(data)
    if kind == 'ealz':
        return ealz_compress(data)
    if kind == 'eads':
        return eads_compress(data)
    if kind == 'eazm':
        return eazm_compress(data)
    if kind == 'eadt':
        return eadt_compress(data)
    if kind in ('eapb', 'eabm'):
        if not isinstance(meta, dict) or 'w' not in meta:
            raise ValueError('Невідомі розміри карти.')
        return (eapb_compress if kind == 'eapb' else eabm_compress)(data, meta['w'], meta['h'])
    return shlz_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'easn':
        r = easn_decompress(rom, off)
    elif kind == 'ealz':
        r = ealz_decode(rom, off, max(max_size, 0x40000))
    elif kind == 'eads':
        r = eads_decode(rom, off, max(max_size, 0x10000))
    elif kind == 'eadt':
        r = eadt_decode(rom, off)
    elif kind == 'mjlz':
        r = mj_decode(rom, off)
        return (len(r[0]), r[1] - off) if r else None
    else:
        return None
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'ealz': EALZFmt, 'shlz': ShantaeFmt, 'eads': EADSFmt, 'eazm': EADSFmt, 'eadt': EADSFmt,
             'eapb': EAMapFmt, 'eabm': EAMapFmt, 'easn': EASnesFmt, 'mjlz': MJFmt}
