# -*- coding: utf-8 -*-
"""Плагін Rozpack. Electronic Arts: EA LZSS (Road Rash 3, Mega Drive) і той самий алгоритм у Shantae (GBC);
LZSS 2 КБ і маска нулів (Desert Strike, Jungle Strike, Urban Strike, Mega Drive); EA LZSS у Desert Strike (SNES); байт-коди Jungle Strike (SNES); ресурси Urban Strike (SNES); у Urban Strike ще й тайли «зміни щодо
попереднього» та карти тайлів (PackBits слів і словник з бітовими індексами); EA Гаффман (Haunting Starring Polterguy)
і логотип EA (LZSS із розміром LE); EA LZSS у молодших байтах слів (Road Rash); Гаффман $30FB і RefPack $10FB (FIFA 98).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import bisect as _bisect

API = 1
NAME = 'Electronic Arts'
PLATFORMS = ('md', 'gb', 'snes')
ORDER = 45
FORMATS = {'ealz': 'EA LZSS', 'shlz': 'WayForward LZSS (GBC)', 'eads': 'EA LZSS 2 КБ',
           'eazm': 'EA маска нулів', 'eadt': 'EA тайли (зміни)', 'eapb': 'EA карта (PackBits)',
           'eabm': 'EA карта (словник)', 'easn': 'EA LZSS (SNES)',
           'mjlz': 'EA LZ (Michael Jordan: Chaos in the Windy City)', 'mjhf': 'EA Гаффман, тайлсети (Michael Jordan)',
           'eahf': 'EA Гаффман (Haunting)', 'ehfb': 'EA Гаффман $30FB (FIFA 98)', 'earp': 'EA RefPack $10FB (FIFA 98)', 'ealg': 'Логотип EA (LZSS)',
           'ealw': 'EA LZSS у молодших байтах слів (Road Rash)', 'easy': 'EA LZSS з довжиною потоку (Syndicate)',
           'jslz': 'Jungle Strike (SNES): байт-коди з повторами й серіями',
           'jsmd': 'Jungle Strike (SNES): тайли Mega Drive (показано як SNES 4bpp)',
           'usds': 'Urban Strike (SNES): EA LZSS 2 КБ', 'uszm': 'Urban Strike (SNES): маска нулів',
           'usdt': 'Urban Strike (SNES): тайли «зміни»'}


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
    def after_refs(self, app, entry, target, ptrs, data_len, state):
        # захист Road Rash (сума ROM) — і для звичайних блоків EA LZSS у цій грі
        return ', оновлено перевірку цілісності гри' if ealw_fix_guard(app.rom) else ''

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



def _mj_tokens(d):
    """Оптимальний розбір: список ('l', байт) / ('m', відстань, довжина)."""
    n = len(d)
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
    toks = []; i = 0
    while i < n:
        L = how[i]
        if L == 1: toks.append(['l', d[i]]); i += 1
        else: toks.append(['m', best[i][1], L, L > 17]); i += L
    return toks


def _mj_emit(toks):
    out = bytearray(); fp = -1; nb = 0
    def flag(b):
        nonlocal fp, nb
        if nb == 0:
            fp = len(out); out.append(0); nb = 8
        nb -= 1
        if b: out[fp] |= 1 << nb
    for t in toks:
        if t[0] == 'l':
            flag(1); out.append(t[1])
        else:
            _, dist, L, lng = t
            flag(0)
            if not lng:
                w = dist | (L - 2) << 12
                out += bytes((w & 255, w >> 8))
            else:
                out += bytes((dist & 255, dist >> 8, L - 17))
    flag(0); out += b'\0\0'
    return bytes(out)


def mj_encode_exact(data, target):
    """Стиснення рівно в target байтів (гра шукає дані після блока за його довжиною)."""
    d = bytes(data)
    toks = _mj_tokens(d)
    k0 = len(toks) + 1
    B0 = sum(1 if x[0] == 'l' else (3 if x[3] else 2) for x in toks) + 2
    S = B0 + (k0 + 7) // 8
    if S > target:
        raise ValueError('Стиснений блок більший за оригінал (%d > %d байт).' % (S, target))
    D = target - S
    # дії: A — копія L=17 коротка→довга (+1 Б); C — копія 4..17 → літерал + копія L-1 (+1 Б, +1 прапорець);
    # T — копія L=3 → 3 літерали (+1 Б, +2 прапорці); E — копія L≥6 (коротка) → дві копії (+2 Б, +1 прапорець)
    nA = sum(1 for t in toks if t[0] == 'm' and t[2] == 17 and not t[3])
    nC = sum(1 for t in toks if t[0] == 'm' and 4 <= t[2] <= 17 and not t[3])
    nT = sum(1 for t in toks if t[0] == 'm' and t[2] == 3)
    nE = sum(1 for t in toks if t[0] == 'm' and 6 <= t[2] <= 17 and not t[3])
    plan = None
    for e in range(0, min(nE, D // 2 + 2) + 1):
        for t3 in range(0, min(nT, D + 2) + 1):
            for c in range(0, min(nC, D + 2) + 1):
                if c + e > nC: break
                k = k0 + c + 2 * t3 + e
                base = B0 + c + t3 + 2 * e + (k + 7) // 8
                a = target - base
                if 0 <= a <= nA - 0:
                    plan = (a, c, t3, e)
                    break
            if plan: break
        if plan: break
    if plan is None:
        raise ValueError('Не вдалося підігнати стиснений блок точно під %d байт.' % target)
    a, c, t3, e = plan
    new = []; pos = 0
    for t in toks:
        if t[0] == 'l':
            new.append(t); pos += 1; continue
        _, dist, L, lng = t
        if e and 6 <= L <= 17 and not lng and not (a and L == 17):
            h = L // 2
            new += [['m', dist, h, False], ['m', dist, L - h, False]]; e -= 1
        elif a and L == 17 and not lng:
            new.append(['m', dist, 17, True]); a -= 1
        elif c and 4 <= L <= 17 and not lng:
            new += [['l', d[pos]], ['m', dist, L - 1, False]]; c -= 1
        elif t3 and L == 3:
            new += [['l', d[pos]], ['l', d[pos + 1]], ['l', d[pos + 2]]]; t3 -= 1
        else:
            new.append(t)
        pos += L
    out = _mj_emit(new)
    if len(out) != target:
        raise ValueError('Не вдалося підігнати стиснений блок точно під %d байт (вийшло %d).' % (target, len(out)))
    x = mj_decode(out, 0)
    if not x or x[0] != d:
        raise ValueError('mj: самоперевірка не пройшла')
    return out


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
    res = [[p, len(x[0]), x[1] - p, 'mjlz', {'refs': tuple(refs.get(p, ()))}] for p, x in found]
    hf = mjhf_scan(r, starts, hdr)
    taken = [(e[0], e[0] + e[2]) for e in hf]
    res = [e for e in res if not any(a < e[0] + e[2] and e[0] < b for a, b in taken)]
    return sorted(res + hf)


class MJFmt(Fmt):
    """Michael Jordan: блоки з адресою в коді чи таблиці можна переносити; блоки з архівів — лише на місці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [p for _k, p in self._refs(e)]

    def pack_for(self, rom, e, data):
        if not self._refs(e):
            # блок з архіву рівня: гра шукає наступні дані за довжиною стисненого потоку — довжина має лишитися тією ж
            return mj_encode_exact(data, e[2])
        return mj_encode(data)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        return 'блок з архіву рівня: гра шукає наступні дані за довжиною потоку, тож пакуємо рівно в старий розмір'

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
#  Michael Jordan: тайлсети рівнів — стиснення Гаффмана з контекстом ($C1:8CD5). Розділ архіву рівня:
#  16×16 частот (дерево для кожного «попереднього пікселя»; для першого пікселя рядка — піксель над ним,
#  для першого пікселя тайла — 0), далі тайли поспіль: молодші 6 біт першого байта — довжина тайла в байтах,
#  біти коду — з 6-го біта першого байта, далі молодший біт першим. 64 пікселі 4bpp на тайл.
#  Адреса розділу — зсув у заголовку архіву; розділ можна лише замінити на місці (не більшого розміру).
# =====================================================================
def mj_tree(freq):
    """Дерево як у грі ($C1:8F0C): вузли 0–15 — листки, далі внутрішні. Повертає (корінь, діти)."""
    f = list(freq) + [0] * 16
    kids = {}
    nxt = 16
    while True:
        m1 = m2 = 0x8000; i1 = i2 = None
        for x in range(nxt - 1, -1, -1):
            a = f[x]
            if a == 0: continue
            if a < m1:
                m2, i2 = m1, i1; m1, i1 = a, x
            elif a < m2:
                m2, i2 = a, x
        if m2 & 0x8000:
            return i1, kids
        f[nxt] = m1 + m2
        f[i1] = 0
        f[i2] = 0
        kids[nxt] = (i1, i2)
        nxt += 1


def mj_codes(freq):
    root, kids = mj_tree(freq)
    codes = {}
    def walk(n, c):
        if n < 16: codes[n] = c; return
        a, b = kids[n]
        walk(a, c + [0]); walk(b, c + [1])
    if root is not None and root >= 16: walk(root, [])
    return root, kids, codes


def mjhf_tile(r, p, trees):
    """64 пікселі тайла з чанка за адресою p (довжина — молодші 6 біт першого байта)."""
    L = r[p] & 0x3F
    if L == 0: return None
    bits = [(r[p] >> 6) & 1, (r[p] >> 7) & 1]
    for q in range(p + 1, p + L):
        b = r[q]
        bits += [(b >> k) & 1 for k in range(8)]
    bi = 0; px = []
    ctx = 0
    for i in range(64):
        root, kids = trees[ctx]
        if root is None or root < 16: return None
        n = root
        while n >= 16:
            if bi >= len(bits): return None
            n = kids[n][bits[bi]]; bi += 1
        px.append(n)
        ctx = px[i - 7] if (i & 7) == 7 and i >= 7 else n
    return px, L


def mjhf_decode(r, h, count):
    trees = [mj_tree(r[h + 16 * k:h + 16 * k + 16]) for k in range(16)]
    p = h + 256; out = bytearray()
    for t in range(count):
        x = mjhf_tile(r, p, trees)
        if not x: return None
        px, L = x
        tile = bytearray(32)
        for y in range(8):
            for c in range(8):
                v = px[y * 8 + c]
                for b in range(4):
                    if v >> b & 1: tile[2 * y + (b >> 1) * 16 + (b & 1)] |= 0x80 >> c
        out += tile; p += L
    return bytes(out), p


def _mj_px(t):
    px = []
    for y in range(8):
        for c in range(8):
            v = 0
            for b in range(4):
                if t[2 * y + (b >> 1) * 16 + (b & 1)] & (0x80 >> c): v |= 1 << b
            px.append(v)
    return px


def mjhf_encode(data):
    d = bytes(data)
    if not d or len(d) % 32:
        raise ValueError('Розмір має бути кратним 32 байтам (тайли 4bpp).')
    tiles = [_mj_px(d[i:i + 32]) for i in range(0, len(d), 32)]
    cnt = [[0] * 16 for _ in range(16)]
    for px in tiles:
        ctx = 0
        for i, v in enumerate(px):
            cnt[ctx][v] += 1
            ctx = px[i - 7] if (i & 7) == 7 else v
    best = None
    for scale in (255, 240, 224, 208, 192, 176, 160, 144, 128, 112, 96, 80, 64, 48):
        freq = []
        for k in range(16):
            c = cnt[k]
            m = max(c)
            if m == 0:
                freq.append([0] * 16); continue
            f = [0 if x == 0 else max(1, (x * scale + m - 1) // m) for x in c]
            if sum(1 for x in f if x) == 1:          # дереву потрібні щонайменше два листки
                f[1 if f[0] else 0] = 1
            freq.append(f)
        codes = [mj_codes(f)[2] for f in freq]
        out = bytearray(bytes(sum(freq, [])))
        okk = True
        for px in tiles:
            bits = []
            ctx = 0
            for i, v in enumerate(px):
                bits += codes[ctx][v]
                ctx = px[i - 7] if (i & 7) == 7 else v
            L = 1 + max(0, (len(bits) - 2 + 7) // 8)
            if L > 63:
                okk = False; break
            ch = bytearray(L)
            ch[0] = L
            for j, b in enumerate(bits):
                if b:
                    if j < 2: ch[0] |= 1 << (6 + j)
                    else: ch[1 + (j - 2) // 8] |= 1 << ((j - 2) % 8)
            out += ch
        if okk and (best is None or len(out) < len(best)):
            best = out
    if best is None:
        raise ValueError('Тайл не вміщається в 63 байти стисненого потоку.')
    return bytes(best)



def mjhf_scan(r, lzstarts, hdr):
    res = []
    n = len(r)
    for b in range(hdr, n - 8):
        if r[b + 1] or r[b] < 0x0B:
            continue
        rel2 = r[b + 2] | r[b + 3] << 8 | r[b + 4] << 16
        rel5 = r[b + 5] | r[b + 6] << 8 | r[b + 7] << 16
        if not (r[b] < rel2 and 0x100 < rel5 - rel2 and b + rel5 in lzstarts):
            continue
        h = b + rel2
        e = b + rel5
        p = h + 256
        cnt = 0
        ok = True
        while p < e:
            L = r[p] & 0x3F
            if L == 0:
                ok = False
                break
            if L == 1 and cnt:                   # доповнення після останнього тайла (наш пакувальник)
                p += 1
                continue
            p += L
            cnt += 1
        if not ok or p != e or not cnt:
            continue
        x = mjhf_decode(r, h, cnt)
        if x:
            res.append([h, len(x[0]), e - h, 'mjhf', {'n': cnt, 'arch': b}])
    return res


class MJHFFmt(Fmt):
    """Тайлсет рівня (Гаффман): лише на місці — розмір не може перевищувати оригінальний."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'розділ лежить усередині архіву рівня (зсуви в заголовку архіву) — замінити можна лише на місці'

    def pack_for(self, rom, e, data):
        x = mjhf_encode(data)
        if len(x) > e[2]:
            raise ValueError('Стиснений тайлсет більший за оригінал (%d > %d байт).' % (len(x), e[2]))
        return x + b'\x01' * (e[2] - len(x))   # доповнення однобайтовими «тайлами» до старого розміру

    def reprobe(self, app, e):
        x = mjhf_decode(app.rom, e[0], e[4]['n'])
        return [e[0], len(x[0]), e[2], 'mjhf', e[4]] if x else None

# =====================================================================
#  Mega Drive: EA Гаффман (Haunting Starring Polterguy). Бібліотека EA розрізняє потоки за першим байтом
#  заголовка (другий — $FB): $26 — Гаффман, $27 — Гаффман із підсумовуванням байтів (дельта).
#  Бітовий потік MSB-first: тип (16 біт), розмір (24), байт (8), число = розмір, «ключ» (8 біт) — символ-втеча.
#  Число: '1' + 2 біти → 0..3; інакше k нулів, '1', k+2 біти → значення + 2^(k+2) − 4.
#  Далі кількість кодів кожної довжини (1, 2, …, поки дерево не заповниться), потім символи:
#  число k — пропустити k вільних значень після попереднього символу (від $FF по колу).
#  Канонічні коди. Ключ: число n > 0 — повторити попередній байт n разів; 0 і біт 1 — кінець, 0 і біт 0 — байт як є.
#  Захист гри: сума довгих слів ROM порівнюється з константою — після вставки її оновлюємо.
#  Логотип EA (тут, у General Chaos, Desert/Jungle Strike): EA LZSS із розміром LE (u32) за адресою з lea (pc).
# =====================================================================
_EAHF_SIG = bytes.fromhex('2e0b303c40404840303c4040343c0007')

class _EAHBits:
    __slots__ = ('r', 'p', 'acc', 'n')

    def __init__(self, r, p):
        self.r, self.p, self.acc, self.n = r, p, 0, 0

    def get(self, k):
        while self.n < k:
            self.acc = (self.acc << 8) | self.r[self.p]
            self.p += 1
            self.n += 8
        self.n -= k
        v = self.acc >> self.n
        self.acc &= (1 << self.n) - 1
        return v

    def num(self):
        if self.n == 0:
            self.acc = self.r[self.p]
            self.p += 1
            self.n = 8
        if (self.acc >> (self.n - 1)) & 1:
            return self.get(3) & 3
        k, base = 2, 4
        while not self.get(1):
            k += 1
            base <<= 1
        return self.get(k) + base - 4


def eahf_decode(rom, off, max_out=0x40000):
    """(дані, стиснений_розмір) або None. Розмір у заголовку має збігтися з розпакованим."""
    if off + 8 > len(rom) or rom[off + 1] != 0xFB or rom[off] not in (0x26, 0x27):
        return None
    try:
        b = _EAHBits(rom, off)
        t = b.get(16)
        size = b.get(24)
        if not 0 < size <= max_out:
            return None
        b.get(8)
        if b.num() != size:
            return None
        clue = b.get(8)
        counts = []
        used = tot = 0
        L = 1
        while True:
            used <<= 1
            c = b.num()
            counts.append(c)
            tot += c
            used += c
            if used == 1 << L:
                break
            if used > 1 << L or L >= 16:
                return None
            L += 1
        if tot > 256:
            return None
        taken = bytearray(256)
        syms = []
        cur = 0xFF
        for _ in range(tot):
            k = b.num()
            for __ in range(k + 1):
                cur = (cur + 1) & 0xFF
                g = 0
                while taken[cur]:
                    cur = (cur + 1) & 0xFF
                    g += 1
                    if g > 256:
                        return None
            taken[cur] = 1
            syms.append(cur)
        # канонічні коди: (довжина, код) → символ
        table = {}
        code = si = 0
        for l, c in enumerate(counts, 1):
            for _ in range(c):
                table[(l << 16) | code] = syms[si]
                si += 1
                code += 1
            code <<= 1
        maxl = len(counts)
        out = bytearray()
        while True:
            code = l = 0
            while True:
                code = (code << 1) | b.get(1)
                l += 1
                s = table.get((l << 16) | code)
                if s is not None:
                    break
                if l >= maxl:
                    return None
            if s == clue:
                n = b.num()
                if n == 0:
                    if b.get(1):
                        break
                    out.append(b.get(8))
                else:
                    if not out:
                        return None
                    out += bytes((out[-1],)) * n
            else:
                out.append(s)
            if len(out) > size:
                return None
    except IndexError:
        return None
    if len(out) != size:
        return None
    if t >> 8 == 0x27:
        a = 0
        for i in range(len(out)):
            a = (a + out[i]) & 0xFF
            out[i] = a
    return bytes(out), b.p - off


class _EAHWriter:
    def __init__(self):
        self.out = bytearray()
        self.acc = self.n = 0

    def put(self, v, k):
        self.acc = (self.acc << k) | (v & ((1 << k) - 1))
        self.n += k
        while self.n >= 8:
            self.n -= 8
            self.out.append((self.acc >> self.n) & 0xFF)
        self.acc &= (1 << self.n) - 1

    def num(self, v):
        if v < 4:
            self.put(4 | v, 3)
            return
        k = 1
        while v + 4 >= 1 << (k + 3):
            k += 1
        self.put(1, k + 1)                       # k нулів і одиниця
        self.put(v + 4 - (1 << (k + 2)), k + 2)

    def done(self):
        if self.n:
            self.put(0, 8 - self.n)
        return bytes(self.out)


def _eahf_numbits(v):
    if v < 4:
        return 3
    k = 1
    while v + 4 >= 1 << (k + 3):
        k += 1
    return 2 * k + 3


def _eahf_lengths(freq, maxlen=16):
    import heapq
    items = [i for i in range(256) if freq[i]]
    if len(items) == 1:
        return {items[0]: 1}
    L = {i: 0 for i in items}
    h = [(freq[i], k, [i]) for k, i in enumerate(items)]
    heapq.heapify(h)
    k = len(h)
    while len(h) > 1:
        f1, _, a = heapq.heappop(h)
        f2, _, b = heapq.heappop(h)
        for i in a + b:
            L[i] += 1
        heapq.heappush(h, (f1 + f2, k, a + b))
        k += 1
    if max(L.values()) > maxlen:
        for i in L:
            L[i] = min(L[i], maxlen)
        while sum(2.0 ** -l for l in L.values()) > 1:
            j = max((i for i in L if L[i] < maxlen), key=lambda i: (L[i], -freq[i]))
            L[j] += 1
        # добити дерево до повного (декодер гри чекає заповненого простору кодів)
        while sum(2.0 ** -l for l in L.values()) < 1:
            j = max(L, key=lambda i: (L[i], freq[i]))
            L[j] -= 1
            if sum(2.0 ** -l for l in L.values()) > 1:
                L[j] += 1
                break
    return L


def _eahf_encode1(d, typ, X, clue):
    n = len(d)
    cost = [8] * 256
    cc = 8
    for _ in range(3):
        toks = []
        i = 0
        while i < n:
            if i and d[i] == d[i - 1]:
                j = i
                while j < n and d[j] == d[i - 1]:
                    j += 1
                R = j - i
                if cc + _eahf_numbits(R) < R * cost[d[i]]:
                    toks.append((1, R))
                    i = j
                    continue
            toks.append((0, d[i]))
            i += 1
        fq = [0] * 256
        for t, v in toks:
            fq[clue if t or v == clue else v] += 1
        fq[clue] += 1
        if sum(1 for f in fq if f) < 2:
            fq[(clue + 1) & 0xFF] += 1
        L = _eahf_lengths(fq)
        cost = [L.get(k, 16) for k in range(256)]
        cc = L[clue]
    order = sorted(L, key=lambda s: (L[s], s))
    maxl = max(L.values())
    counts = [0] * (maxl + 1)
    for s in order:
        counts[L[s]] += 1
    codes = {}
    code = 0
    for l in range(1, maxl + 1):
        for s in order:
            if L[s] == l:
                codes[s] = (code, l)
                code += 1
        code <<= 1
    w = _EAHWriter()
    w.put((typ << 8) | 0xFB, 16)
    w.put(n, 24)
    if X is not None:            # X = None — заголовок $30FB (FIFA 98): без байта й повтору розміру
        w.put(X, 8)
        w.num(n)
    w.put(clue, 8)
    for l in range(1, maxl + 1):
        w.num(counts[l])
    taken = bytearray(256)
    cur = 0xFF
    for s in order:
        k = 0
        c = cur
        while True:
            c = (c + 1) & 0xFF
            if taken[c]:
                continue
            if c == s:
                break
            k += 1
        w.num(k)
        taken[s] = 1
        cur = s
    for t, v in toks:
        if t:
            w.put(*codes[clue])
            w.num(v)
        elif v == clue:
            w.put(*codes[clue])
            w.num(0)
            w.put(0, 1)
            w.put(v, 8)
        else:
            w.put(*codes[v])
    w.put(*codes[clue])
    w.num(0)
    w.put(1, 1)
    return w.done()


def eahf_encode(data, typ=0x26, X=0):
    """Пробуємо кілька символів-ключів (поруч із частими байтами — дешевше записати таблицю), беремо найкоротший."""
    data = bytes(data)
    if not data:
        raise ValueError('Порожні дані.')
    if len(data) > 0xFFFFFF:
        raise ValueError('Завеликі дані.')
    d = bytearray(data)
    if typ == 0x27:
        prev = 0
        for i in range(len(d)):
            v = d[i]
            d[i] = (v - prev) & 0xFF
            prev = v
    cnt = [0] * 256
    for v in d:
        cnt[v] += 1
    used = [c for c in range(256) if cnt[c]]
    cands = []
    for c in sorted(used, key=lambda c: -cnt[c]):
        for k in (1, 2, -1):
            v = (c + k) & 0xFF
            if not cnt[v] and v not in cands:
                cands.append(v)
    cands = cands[:10] + sorted(used, key=lambda c: cnt[c])[:3]
    best = None
    for c in cands:
        e = _eahf_encode1(bytes(d), typ, X, c)
        if best is None or len(e) < len(best):
            best = e
    return best


def eahf_scan(rom):
    if rom.find(_EAHF_SIG) < 0:
        return []
    res = []
    end = 0
    for m in _re.finditer(rb'[\x26\x27]\xfb', bytes(rom)):
        o = m.start()
        if o < end:
            continue
        x = eahf_decode(rom, o)
        if x:
            res.append([o, len(x[0]), x[1], 'eahf', {'t': rom[o], 'x': rom[o + 5]}])
            end = o + x[1]
    return res


_EALG_RE = _re.compile(rb'\x47\xfa(..)\x74\x00\x14\x2b\x00\x01\xe1\x42\x14\x13\x58\x4b[\x61\x4e]', _re.S)

def ealg_decode(rom, off):
    if off + 8 > len(rom):
        return None
    hdr = bytes(rom[off:off + 4])[::-1]
    return ealz_decode(hdr + bytes(rom[off + 4:off + 0x10000]), 0, 0x10000, strict=True)


def ealg_scan(rom):
    res = []
    for m in _EALG_RE.finditer(bytes(rom)):
        o = m.start() + 2 + struct.unpack('>h', m.group(1))[0]
        x = ealg_decode(rom, o) if o >= 0 else None
        if x:
            res.append([o, len(x[0]), x[1], 'ealg', {'fixed': True}])
    return res


class EAHFFmt(MDGameBigFmt):
    """EA Гаффман: блок без знайденого вказівника замінюється лише на місці (решту місця заповнює $FF)."""

    def _ptrs(self, app, e):
        return find_pointers_md(app.rom, e[0])

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._ptrs(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено (гра шукає його за списком ресурсів): '
                    'замінити можна лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0] and not self._ptrs(dlg.app, e):
            return ('Лише на місці', 'Вказівника на блок не знайдено: замінити можна лише на тому ж місці.')
        if tgt == e[0] and len(blob) > e[2] and not self._ptrs(dlg.app, e):
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок.' % (len(blob) - e[2]))
        return None

    def pack_for(self, rom, e, data):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return eahf_encode(data, m.get('t', rom[e[0]]), m.get('x', 0))

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено перевірку цілісності гри' if eads_fix_guard(app.rom) else ''

    def reprobe(self, app, e):
        x = eahf_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'eahf', {'t': app.rom[e[0]], 'x': app.rom[e[0] + 5]}] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = eahf_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'eahf', {'t': app.rom[target], 'x': app.rom[target + 5]}]] if x else []


class EALogoFmt(MDGameBigFmt):
    """Логотип EA: адреса — у коді (lea відносно PC), тож лише на місці і не довше за оригінал."""

    def pack_for(self, rom, e, data):
        b = len(data).to_bytes(4, 'little') + ealz_pack(data)
        if len(b) > e[2]:
            raise ValueError('Стиснений логотип на %d байт довший за оригінал (%d).' % (len(b) - e[2], e[2]))
        return b

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Лише на місці', 'Адреса логотипа записана в коді гри: замінити можна лише на тому ж місці.')
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок.' % (len(blob) - dlg.entry[2]))
        return None

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Адреса логотипа записана в коді гри: замінити можна лише на тому ж місці.', True)
        return None

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено перевірку цілісності гри' if eads_fix_guard(app.rom) else ''

    def reprobe(self, app, e):
        x = ealg_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'ealg', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []

# =====================================================================
#  Road Rash (Mega Drive): EA LZSS «через слово» — потік записано в молодших байтах слів (старші — нулі):
#  [розмір u32][потік] як у EA LZSS, але кожен байт займає слово. Адреси — LEA #адреса,A3 у коді
#  і 32-бітні вказівники: блок можна переносити.
# =====================================================================
_EALW_SIG = bytes.fromhex('48e7fffe524b141be182524b141be182524b141be182524b141b')


# Захист Road Rash: сума довгих слів від 0 (без $18C) плюс непарні байти другої ділянки порівнюються
# з константою в коді (константа — поза обома ділянками).
_EALW_GUARD = _re.compile(rb'\x22\x3c(....)\xb0\xfc\x01\x8c\x66\x04\x58\x48\x60\x02\xd0\x98\x53\x81\x6e\xf0'
                          rb'\x20\x7c(....)\x22\x3c(....)\x74\x00\x14\x10\xd0\x82\x54\x48\x53\x81\x6e\xf6'
                          rb'\xb0\xbc(....)', _re.S)


def ealw_fix_guard(rom):
    m = _EALW_GUARD.search(bytes(rom))
    if not m:
        return False
    cnt, start, cnt2 = (int.from_bytes(m.group(i), 'big') for i in (1, 2, 3))
    if cnt * 4 > len(rom) or start + 2 * cnt2 > len(rom) + 1:
        return False
    a = array('I')
    a.frombytes(bytes(rom[:cnt * 4]))
    if sys.byteorder == 'little':
        a.byteswap()
    total = sum(a) - a[0x18C // 4] + sum(rom[start:start + 2 * cnt2:2])
    total &= 0xFFFFFFFF
    if int.from_bytes(rom[m.start(4):m.end(4)], 'big') == total:
        return False
    rom[m.start(4):m.end(4)] = total.to_bytes(4, 'big')
    return True


def ealw_decode(rom, off, max_out=0x40000):
    n = len(rom)
    if off & 1 or off + 16 > n:
        return None
    seg = bytes(rom[off:off + 0x80000])
    if any(seg[i] for i in range(0, 8, 2)):
        return None
    x = ealz_decode(seg[1::2], 0, max_out, strict=True)
    if not x or any(seg[i] for i in range(0, 2 * x[1], 2)):
        return None
    return x[0], 2 * x[1]


def ealw_compress(data):
    if not data:
        raise ValueError('Порожні дані.')
    s = len(data).to_bytes(4, 'big') + ealz_pack(data)
    return bytes(b for c in s for b in (0, c))


def ealw_scan(rom):
    """Портрети тощо: перед потоком 8 байтів (у непарних — адреса опису), гра читає їх за вказівником
    на потік — тоді блок починається на 8 байтів раніше (meta 'pre')."""
    r = bytes(rom)
    n = len(r)
    if r.find(_EALW_SIG) < 0:
        return []
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w for w in a if 0x200 <= w < n - 16 and not w & 1 and not r[w] and not r[w + 2])
    found = []
    for o in sorted(cand):
        x = ealw_decode(r, o)
        if x and len(x[0]) >= 32:
            found.append([o, len(x[0]), x[1], 'ealw', None])
    res = []
    last = 0
    for e in found:
        o = e[0]
        if o < last:
            continue
        v = int.from_bytes(r[o - 7:o:2], 'big') if o >= 8 else 0
        if o - 8 >= last and any(r[o - 8:o:2]) and 0x200 <= v < n and not v & 1:
            e = [o - 8, e[1], e[2] + 8, 'ealw', {'pre': 8}]
        res.append(e)
        last = o + (e[2] - (8 if e[4] else 0))
    return res


def _ealw_pre(e):
    return e[4].get('pre', 0) if len(e) > 4 and isinstance(e[4], dict) else 0


class EALWFmt(MDGameBigFmt):
    """Road Rash: потік у молодших байтах слів; вказівники — LEA і таблиці (Rozpack їх перепише).
    Блок з 'pre': 8 байтів перед потоком копіюються разом із ним, вказівники ведуть на сам потік."""

    def pointers(self, app, e):
        ps = find_pointers_md(app.rom, e[0] + _ealw_pre(e))
        return ps if len(ps) <= 16 else []      # адреса на зразок $80000 трапляється в даних — не чіпаємо

    def repoint(self, app, entry, target, ptrs):
        pre = _ealw_pre(entry)
        k = 0
        for p in ptrs:
            app.rom[p + 1:p + 4] = (target + pre).to_bytes(3, 'big')
            k += 1
        return k

    def blob(self, dlg, d, comp):
        e = dlg.entry
        key = ('ealw', bytes(d))
        if key not in dlg.cache:
            try:
                dlg.cache[key] = (bytes(dlg.app.rom[e[0]:e[0] + _ealw_pre(e)]) + ealw_compress(d), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def pack_for(self, rom, e, data):
        return bytes(rom[e[0]:e[0] + _ealw_pre(e)]) + ealw_compress(data)

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Надійного вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено перевірку цілісності гри' if ealw_fix_guard(app.rom) else ''

    def reprobe(self, app, e):
        pre = _ealw_pre(e)
        x = ealw_decode(app.rom, e[0] + pre)
        return [e[0], len(x[0]), x[1] + pre, 'ealw', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        pre = _ealw_pre(entry)
        x = ealw_decode(app.rom, target + pre)
        return [[target, len(x[0]), x[1] + pre, 'ealw', entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_full(rom, platform, opt):
    return ealz_scan(rom) if platform == 'md' else []


# =====================================================================
#  Syndicate (MD): [u16 BE довжина потоку] + класичний LZSS (кільце 4 КБ із нулів, запис з $FEE;
#  прапорці молодшим бітом уперед, 1 — байт як є; копія: позиція b0 | (b1 & $F0) << 4, довжина
#  (b1 & $F) + 3). Розмір розпакованого не записано — потік читається до кінця.
#  Адреси: LEA/PEA/MOVE.L #блок у коді та таблиці. Справжні потоки майже не читають ще не записаних
#  комірок кільця — так плагін відкидає випадкові збіги.
#  (Заставка-мультфільм — інший формат: різницеві кадри XOR, які накладаються на попередній кадр.)
# =====================================================================
_SY_SIG = bytes.fromhex('47f9ffff0a12d089284041d3323c03fb700020c051c9fffc363c0fee')
_SY_OPS = {b'\x41\xf9', b'\x43\xf9', b'\x45\xf9', b'\x47\xf9', b'\x49\xf9', b'\x4b\xf9', b'\x4d\xf9',
           b'\x48\x79', b'\x2e\xbc', b'\x2f\x3c', b'\x20\x3c', b'\x22\x3c', b'\x24\x3c'}


def easy_decode(r, p, maxo=0x20000, maxun=None):
    """(дані, довжина блоку, к-сть читань незаписаних комірок) або None (maxun — відкинути одразу,
    щойно незаписаних читань більше)."""
    n = len(r)
    if p + 3 > n:
        return None
    L = r[p] << 8 | r[p + 1]
    q = p + 2
    end = q + L
    if L < 4 or end > n:
        return None
    ring = bytearray(0x1000)
    wr = bytearray(0x1000)
    w = 0xFEE
    out = bytearray()
    f = 0
    un = 0
    while True:
        f >>= 1
        if not f & 0x100:
            if q >= end:
                break
            f = 0xFF00 | r[q]
            q += 1
        if f & 1:
            if q >= end:
                break
            c = r[q]
            q += 1
            out.append(c)
            ring[w] = c
            wr[w] = 1
            w = (w + 1) & 0xFFF
        else:
            if q + 1 >= end:
                break
            b1 = r[q + 1]
            off = r[q] | (b1 & 0xF0) << 4
            q += 2
            for k in range((b1 & 15) + 3):
                a = (off + k) & 0xFFF
                if not wr[a]:
                    un += 1
                c = ring[a]
                out.append(c)
                ring[w] = c
                wr[w] = 1
                w = (w + 1) & 0xFFF
            if maxun is not None and un > maxun:
                return None
        if len(out) > maxo:
            return None
    return bytes(out), L + 2, un


def _sy_parse(d, pre):
    """Оптимальний розбір для LZSS із кільцем 4 КБ; перед даними — pre нулів (порожнє кільце).
    Повертає список (довжина, джерело) — джерело як позиція у віртуальному рядку нулі + дані."""
    z = bytes(pre) + bytes(d)
    n = len(z)
    MAXD = 0x1000 - 18
    heads = {}
    ml = [0] * n
    ms = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = z[i:i + 3]
            lst = heads.get(key)
            if lst is not None:
                if i >= pre:
                    bl = 0
                    lim = min(18, n - i)
                    cnt = 0
                    for s in reversed(lst):
                        if i - s > MAXD:
                            break
                        cnt += 1
                        if cnt > 2048:
                            break
                        if bl and (bl >= lim or z[s + bl] != z[i + bl]):
                            continue
                        L = 3
                        while L < lim and z[s + L] == z[i + L]:
                            L += 1
                        if L > bl:
                            bl = L
                            ml[i] = L
                            ms[i] = s
                            if L == lim:
                                break
                if len(lst) < 4096 or i >= pre:
                    lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, pre - 1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    toks = []
    i = pre
    while i < n:
        L = how[i]
        if L == 1:
            toks.append((1, z[i]))
            i += 1
        else:
            toks.append((L, ms[i] - pre))
            i += L
    return toks


def _sy_emit(toks, enc):
    out = bytearray()
    for k in range(0, len(toks), 8):
        grp = toks[k:k + 8]
        f = 0
        body = bytearray()
        for b, t in enumerate(grp):
            if t[0] == 1:
                f |= 1 << b
                body.append(t[1])
            else:
                body += enc(t[0], t[1])
        out.append(f)
        out += body
    return out


def easy_pack(data):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')

    def enc(L, src):
        off = (0xFEE + src) & 0xFFF
        return bytes((off & 0xFF, (off >> 4) & 0xF0 | (L - 3)))
    s = bytes(_sy_emit(_sy_parse(d, 0xFEE), enc))
    if len(s) > 0xFFFF:
        raise ValueError('Стиснений потік довший за 64 КБ.')
    return struct.pack('>H', len(s)) + s


def easy_scan(rom):
    r = bytes(rom)
    if r.find(_SY_SIG) < 0:
        return []
    n = len(r)
    cache = {}

    def ok(a):
        if a not in cache:
            x = easy_decode(r, a, 0x20000, 40) if 0x200 <= a < n - 4 and not a & 1 else None
            cache[a] = x if x and len(x[0]) >= 0x100 and x[2] <= 40 and x[1] < len(x[0]) else None
        return cache[a]
    refs = {}
    code = set()
    for i in range(2, n - 4, 2):
        a = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
        if a < 0x200 or a >= n or a & 1:
            continue
        x = ok(a)
        if not x:
            continue
        refs.setdefault(a, []).append(i)
        if r[i - 2:i] in _SY_OPS:
            code.add(a)
    res = []
    end = 0
    for a in sorted(refs):
        x = cache[a]
        if a < end or (a not in code and x[2]):
            continue
        # блоки з таблиць (не з коду) гра може брати й іншим шляхом — їх лише на місці
        res.append([a, len(x[0]), x[1], 'easy', {'refs': tuple(refs[a]) if a in code else ()}])
        end = a + x[1]
    return res


_SY_CHK = _re.compile(rb'\x22\x3c(....)\xb0\xfc\x01\x8c\x66\x04\x58\x48\x60\x02\xd0\x98\x53\x81\x6e\xf0'
                     rb'\x0c\x80(....)', _re.S)


def sy_fix_checksum(rom):
    """Гра при старті рахує суму довгих слів від 0 (без слова за $18C) і порівнює з константою в коді;
    після змін записуємо нову суму в цю константу (вона лежить за межами підсумовуваної ділянки)."""
    m = _SY_CHK.search(bytes(rom))
    if not m:
        return False
    cnt = int.from_bytes(m.group(1), 'big')
    if cnt * 4 > m.start(2) or cnt * 4 > len(rom):
        return False
    a = array('I')
    a.frombytes(bytes(rom[:cnt * 4]))
    if sys.byteorder == 'little':
        a.byteswap()
    s = (sum(a) - a[0x18C // 4]) & 0xFFFFFFFF
    rom[m.start(2):m.start(2) + 4] = s.to_bytes(4, 'big')
    return True


class EASyFmt(Fmt):
    """Syndicate: адреси блоків — 32-бітні (код, таблиці), блок можна переносити. Після кожної вставки
    оновлюється контрольна сума, яку гра перевіряє при запуску."""
    WARN_BIGGER = True

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено контрольну суму гри' if sy_fix_checksum(app.rom) else ''

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        return easy_pack(data)

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if not e[4]['refs']:
            if tgt != e[0]:
                return ('Не можна перенести', 'Цей блок гра бере з таблиці, тож його можна замінити лише на тому ж місці.')
            if len(blob) > e[2]:
                return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його '
                        'не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси (гра читає довжину словом).', True)
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Цей блок можна замінити лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = easy_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'easy', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = easy_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'easy', entry[4]]] if x else []


# =====================================================================
#  Jungle Strike (SNES, LoROM): байт-коди з повторами й серіями. Байт op:
#    00 — кінець; 01–3F — стільки байтів як є;
#    40–4F — (op&15)+3 байтів арифметичною серією, що продовжує два останні байти;
#    50–5F — (op&15)+2 слів серією, що продовжує два останні слова;
#    60–6F — останній байт ще (op&15)+3 рази; 70–7F — останнє слово ще (op&15)+2 рази;
#    80–BF — копія 3 байтів з відстані (op&3F)+3;
#    C0–DF xx — копія ((op>>2)&7)+4 байтів з відстані ((op<<8|xx)&3FF)+3;
#    E0–FF xx n — копія n+5 байтів з відстані ((op<<8|xx)&1FFF)+3.
#  Розпаковувач у банку $A0 пише у WRAM через $2180. Записи завантаження по 10 байтів
#  [адреса 3][WRAM 3][тип u16][VRAM u16] лежать списками: тип 0 — тайли SNES (DMA як є),
#  $FFFF — тайли у форматі Mega Drive (4 біти на піксель, лівий піксель у старшому нібблі), гра
#  перетворює їх у тайли SNES — Rozpack показує їх уже перетвореними; інші типи — палітри й дані.
#  Блок читається в межах банку 32 КБ; адреси переписуються в записах (і в коді), тож блок можна переносити.
# =====================================================================
_JS_ENT = bytes.fromhex('e220c21086e385e5eb2901097e84e78c8121')
_JS_C2P = bytes.fromhex('0a36910a36900a36810a3680')


def js_decode(r, p, maxo=0x10000):
    out = bytearray()
    q = p
    try:
        while True:
            op = r[q]
            q += 1
            if op == 0:
                return bytes(out), q - p
            if op < 0x40:
                if q + op > len(r):
                    return None
                out += r[q:q + op]
                q += op
            elif op < 0x50:
                if len(out) < 2:
                    return None
                a = out[-1]
                dl = (out[-1] - out[-2]) & 0xFF
                for _ in range((op & 15) + 3):
                    a = (a + dl) & 0xFF
                    out.append(a)
            elif op < 0x60:
                if len(out) < 4:
                    return None
                w1 = out[-2] | out[-1] << 8
                dl = (w1 - (out[-4] | out[-3] << 8)) & 0xFFFF
                a = w1
                for _ in range((op & 15) + 2):
                    a = (a + dl) & 0xFFFF
                    out.append(a & 0xFF)
                    out.append(a >> 8)
            elif op < 0x70:
                if not out:
                    return None
                out += bytes((out[-1],)) * ((op & 15) + 3)
            elif op < 0x80:
                if len(out) < 2:
                    return None
                out += bytes(out[-2:]) * ((op & 15) + 2)
            else:
                if op < 0xC0:
                    d, ln = (op & 0x3F) + 3, 3
                elif op < 0xE0:
                    d, ln = ((op << 8 | r[q]) & 0x3FF) + 3, ((op >> 2) & 7) + 4
                    q += 1
                else:
                    d, ln = ((op << 8 | r[q]) & 0x1FFF) + 3, r[q + 1] + 5
                    q += 2
                if d > len(out):
                    return None
                s = len(out) - d
                for i in range(ln):
                    out.append(out[s + i])
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def js_encode(data):
    d = bytes(data)
    n = len(d)
    INF = 1 << 60
    # найдовші збіги для трьох класів відстаней
    m66 = [0] * n
    m1k = [0] * n
    m8k = [0] * n
    d66 = [0] * n
    d1k = [0] * n
    d8k = [0] * n
    head = {}
    for i in range(n - 2):
        k = d[i:i + 3]
        lst = head.get(k)
        if lst is None:
            head[k] = [i]
            continue
        lim = min(260, n - i)
        b3 = b11 = b260 = 0
        for t in range(len(lst) - 1, max(-1, len(lst) - 1025), -1):
            j = lst[t]
            dist = i - j
            if dist > 8194:
                break
            if dist < 3:
                continue
            ln = 3
            while ln < lim and d[j + ln] == d[i + ln]:
                ln += 1
            if dist <= 66 and not b3:
                b3 = 3
                d66[i] = dist
            if dist <= 1026 and ln > b11:
                b11 = min(ln, 11)
                d1k[i] = dist
            if ln > b260:
                b260 = ln
                d8k[i] = dist
                if ln == lim:
                    break
        m66[i], m1k[i], m8k[i] = b3, b11, b260
        lst.append(i)
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 1
    for i in range(n - 1, -1, -1):
        best, bc = INF, None
        for k in range(1, min(63, n - i) + 1):
            c = 1 + k + cost[i + k]
            if c < best:
                best, bc = c, (1, k)
        if i >= 1:
            v = d[i - 1]
            k = 0
            while k < 18 and i + k < n and d[i + k] == v:
                k += 1
            for kk in range(3, k + 1):
                c = 1 + cost[i + kk]
                if c < best:
                    best, bc = c, (0x60, kk)
        if i >= 2:
            dl = (d[i - 1] - d[i - 2]) & 0xFF
            a = d[i - 1]
            k = 0
            while k < 18 and i + k < n:
                a = (a + dl) & 0xFF
                if d[i + k] != a:
                    break
                k += 1
            for kk in range(3, k + 1):
                c = 1 + cost[i + kk]
                if c < best:
                    best, bc = c, (0x40, kk)
            w = d[i - 2:i]
            k = 0
            while k < 17 and i + 2 * k + 2 <= n and d[i + 2 * k:i + 2 * k + 2] == w:
                k += 1
            for kk in range(2, k + 1):
                c = 1 + cost[i + 2 * kk]
                if c < best:
                    best, bc = c, (0x70, kk)
        if i >= 4:
            w1 = d[i - 2] | d[i - 1] << 8
            dl = (w1 - (d[i - 4] | d[i - 3] << 8)) & 0xFFFF
            a = w1
            k = 0
            while k < 17 and i + 2 * k + 2 <= n:
                a = (a + dl) & 0xFFFF
                if d[i + 2 * k] != a & 0xFF or d[i + 2 * k + 1] != a >> 8:
                    break
                k += 1
            for kk in range(2, k + 1):
                c = 1 + cost[i + 2 * kk]
                if c < best:
                    best, bc = c, (0x50, kk)
        if i < n - 2:
            if m66[i]:
                c = 1 + cost[i + 3]
                if c < best:
                    best, bc = c, (0x80, 3)
            for ln in range(4, m1k[i] + 1):
                c = 2 + cost[i + ln]
                if c < best:
                    best, bc = c, (0xC0, ln)
            for ln in range(5, m8k[i] + 1):
                c = 3 + cost[i + ln]
                if c < best:
                    best, bc = c, (0xE0, ln)
        cost[i], ch[i] = best, bc
    out = bytearray()
    i = 0
    while i < n:
        t, k = ch[i]
        if t == 1:
            out.append(k)
            out += d[i:i + k]
            i += k
        elif t == 0x60 or t == 0x40:
            out.append(t | (k - 3))
            i += k
        elif t == 0x70 or t == 0x50:
            out.append(t | (k - 2))
            i += 2 * k
        elif t == 0x80:
            out.append(0x80 | (d66[i] - 3))
            i += 3
        elif t == 0xC0:
            v = d1k[i] - 3
            out += bytes((0xC0 | (k - 4) << 2 | v >> 8, v & 0xFF))
            i += k
        else:
            v = d8k[i] - 3
            out += bytes((0xE0 | v >> 8, v & 0xFF, k - 5))
            i += k
    out.append(0)
    return bytes(out)


def js_c2p(d):
    """Тайли Mega Drive (4 біти на піксель) → SNES 4bpp."""
    out = bytearray(len(d) // 32 * 32)
    for t in range(0, len(out), 32):
        for y in range(8):
            row = d[t + 4 * y:t + 4 * y + 4]
            p = [0, 0, 0, 0]
            for x in range(8):
                v = (row[x >> 1] >> (4 if not x & 1 else 0)) & 15
                for pl in range(4):
                    if v >> pl & 1:
                        p[pl] |= 0x80 >> x
            out[t + 2 * y], out[t + 2 * y + 1], out[t + 16 + 2 * y], out[t + 17 + 2 * y] = p
    return bytes(out) + bytes(d[len(out):])


def js_p2c(d):
    out = bytearray(len(d) // 32 * 32)
    for t in range(0, len(out), 32):
        for y in range(8):
            p = (d[t + 2 * y], d[t + 2 * y + 1], d[t + 16 + 2 * y], d[t + 17 + 2 * y])
            for x in range(8):
                v = 0
                for pl in range(4):
                    if p[pl] & (0x80 >> x):
                        v |= 1 << pl
                out[t + 4 * y + (x >> 1)] |= v << (4 if not x & 1 else 0)
    return bytes(out) + bytes(d[len(out):])


def _js_lo(b, a):
    return ((b & 0x7F) << 15) | (a & 0x7FFF)


def _js_ok(r, p, cache):
    if p not in cache:
        x = js_decode(r, p) if p < len(r) else None
        cache[p] = (len(x[0]), x[1]) if x and len(x[0]) >= 16 and (p & 0x7FFF) + x[1] <= 0x8000 else None
    return cache[p]


def js_scan(rom):
    r = bytes(rom)
    ent = r.find(_JS_ENT)
    if ent < 0:
        return []
    jsl = bytes((0x22, (ent & 0x7FFF | 0x8000) & 0xFF, (ent & 0x7FFF | 0x8000) >> 8, 0x80 | ent >> 15))
    n = len(r)
    cache = {}
    recs = {}
    for i in range(n - 10):
        b = r[i + 2]
        a = r[i] | r[i + 1] << 8
        if b < 0x80 or a < 0x8000 or r[i + 5] not in (0x7E, 0x7F):
            continue
        t = r[i + 6] | r[i + 7] << 8
        if t and t < 0xFFF8:
            continue
        p = _js_lo(b, a)
        if _js_ok(r, p, cache):
            recs[i] = (p, t)
    blocks = {}
    for i, (p, t) in recs.items():
        if i - 10 in recs or i + 10 in recs:          # записи лежать списками
            b = blocks.setdefault(p, [set(), []])
            b[0].add(t)
            b[1].append(('rec', i))
    for m in _re.finditer(rb'\xa9(.)[\x7e\x7f]\xa2(..)\xa0..' + _re.escape(jsl), r, _re.S):
        b = m.group(1)[0]
        a = m.group(2)[0] | m.group(2)[1] << 8
        if b < 0x80 or a < 0x8000:
            continue
        p = _js_lo(b, a)
        if not _js_ok(r, p, cache):
            continue
        tail = r[m.end():m.end() + 0x40]
        if tail.find(_JS_C2P) < 0:
            continue                    # дані для звукового процесора тощо — не графіка
        bl = blocks.setdefault(p, [set(), []])
        bl[0].add(0xFFFF)
        bl[1].append(('imm', m.start() + 4, m.start() + 5, m.start() + 1))
    out = []
    for p in sorted(blocks):
        ts, refs = blocks[p]
        ln, cl = cache[p]
        md = 0xFFFF in ts and not ln % 32
        out.append([p, ln, cl, 'jsmd' if md else 'jslz', {'refs': tuple(refs)}])
    return out


class JSFmt(Fmt):
    """Jungle Strike (SNES): адреси — у записах завантаження й у коді; блок у межах банку 32 КБ."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [x[1] for x in e[4]['refs']]

    def dialog_pointers(self, dlg):
        return [x[1] for x in dlg.entry[4]['refs']]

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return pack(data, e[3], e[4])

    def extra_warnings(self, dlg, d):
        if len(d) != dlg.entry[1]:
            return [('Розмір розпакованих даних (%d) не такий, як в оригіналу (%d): гра чекає стільки ж.'
                     % (len(d), dlg.entry[1]), True)]
        return []

    def target_problem(self, dlg, tgt):
        if tgt >= len(dlg.app.rom) or tgt >= 0x400000:
            return ('Адреса за межами ROM.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if (tgt & 0x7FFF) + len(blob) > 0x8000:
            return ('Не поміщається в банк', 'Блок має вміститися в один банк 32 КБ (до зсуву 0x%X).'
                    % ((tgt | 0x7FFF) + 1))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = 0x8000 | (target & 0x7FFF)
        b = 0x80 | (target >> 15)
        k = 0
        for x in entry[4]['refs']:
            if x[1] not in ptrs:
                continue
            if x[0] == 'rec':
                app.rom[x[1]:x[1] + 3] = bytes((a & 0xFF, a >> 8, b))
            else:
                app.rom[x[1]] = a & 0xFF
                app.rom[x[2]] = a >> 8
                app.rom[x[3]] = b
            k += 1
        return k

    def reprobe(self, app, e):
        x = js_decode(bytes(app.rom), e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = js_decode(bytes(app.rom), target)
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []



# =====================================================================
#  Urban Strike (SNES): ресурси з версії Mega Drive. Записи по 16 байтів (LE):
#  [u32 прапорці][розмір розпакованого u16][тип u16][довжина u32][адреса lo hi банк 00].
#  Тип 6 — EA LZSS 2 КБ ([розмір u32 BE][потік], довжина — стиснена), $16 — маска нулів, $12 — тайли
#  «зміни щодо попереднього» (усе як у Mega Drive). Тайли лишилися у форматі Mega Drive (лівий піксель —
#  старший ніббл), гра перетворює їх у тайли SNES; Rozpack показує вже перетвореними.
#  Розпаковувач читає потік через [dp] з 16-бітним зсувом — блок має лежати в одному банку 32 КБ.
#  Адреса й довжини переписуються в усіх записах, тож блок можна переносити.
# =====================================================================
_USS_SIG = bytes.fromhex('a9ee07851ca90000850ca90000850ea900008518a90000851ac60c1014a72ce62c')
_USS_T = {6: 'usds', 0x16: 'uszm', 0x12: 'usdt'}


def _uss_dec(rom, kind, off, size):
    if kind == 'usds':
        return eads_decode(rom, off)
    if kind == 'uszm':
        return eazm_decode(rom, off, size)
    return eadt_decode(rom, off)


def uss_scan(rom):
    r = bytes(rom)
    if r.find(_USS_SIG) < 0 or snes_copier_header(rom):
        return []
    n = len(r)
    recs = {}
    for i in range(0, n - 16):
        if r[i + 1] or r[i + 2] or r[i + 3] or r[i + 15] or r[i + 7]:
            continue
        kind = _USS_T.get(r[i + 6])
        if not kind:
            continue
        a = r[i + 12] | r[i + 13] << 8
        b = r[i + 14]
        if b < 0x80 or a < 0x8000:
            continue
        size = r[i + 4] | r[i + 5] << 8
        ln = int.from_bytes(r[i + 8:i + 12], 'little')
        if not size or size & 31 or not 0 < ln <= 0x10000:
            continue
        recs.setdefault((((b & 0x7F) << 15) | (a & 0x7FFF), kind), []).append((i, size, ln))
    out = []
    for (off, kind), lst in sorted(recs.items()):
        size = lst[0][1]
        x = _uss_dec(r, kind, off, size)
        if not x or len(x[0]) != size or (off + x[1] - 1) >> 15 != off >> 15:
            continue
        ok = [i for i, sz, ln in lst if sz == size and (ln == x[1] or (kind == 'uszm' and ln in (size, x[1] + 2)))]
        if not ok:
            continue
        lmode = {i: ('s' if kind == 'uszm' and lst_ln == size else '2' if kind == 'uszm' and lst_ln == x[1] + 2 else 'c')
                 for i, sz, lst_ln in lst if i in ok}
        out.append([off, size, x[1], kind, {'recs': ok, 'lm': lmode, 'size': size}])
    return out


class USSFmt(Fmt):
    """Urban Strike (SNES): адреса й довжини — у записах ресурсів; блок у межах банку 32 КБ."""
    WARN_BIGGER = True
    SNES_POINTERS = True

    def pointers(self, app, e):
        return [p + 12 for p in e[4]['recs']]

    def dialog_pointers(self, dlg):
        return [p + 12 for p in dlg.entry[4]['recs']]

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return pack(data, e[3], e[4])

    def extra_warnings(self, dlg, d):
        if len(d) != dlg.entry[1]:
            return [('Розмір розпакованих даних (%d) не такий, як в оригіналу (%d): гра виділяє під них '
                     'стільки ж місця.' % (len(d), dlg.entry[1]), True)]
        return []

    def go_check(self, dlg, tgt, blob):
        if (tgt & 0x7FFF) + len(blob) > 0x8000:
            return ('Не поміщається в банк', 'Блок має вміститися в один банк 32 КБ (до зсуву 0x%X).'
                    % ((tgt | 0x7FFF) + 1))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = 0x8000 | (target & 0x7FFF)
        k = 0
        for p in entry[4]['recs']:
            if p + 12 not in ptrs:
                continue
            app.rom[p + 12] = a & 0xFF
            app.rom[p + 13] = a >> 8
            app.rom[p + 14] = (target >> 15) | (app.rom[p + 14] & 0x80)
            k += 1
        return k

    def update_tables(self, app, entry, blob, data_len):
        size = data_len or entry[1]
        if entry[3] == 'usds':
            x = eads_decode(bytes(blob) + bytes(4), 0)
            ln = x[1] if x else len(blob)
        else:
            ln = len(blob)
        lm = entry[4].get('lm', {})
        for p in entry[4]['recs']:
            m = lm.get(p, 'c')
            struct.pack_into('<H', app.rom, p + 4, size)
            struct.pack_into('<I', app.rom, p + 8, size if m == 's' else ln + 2 if m == '2' else ln)

    def _dec(self, rom, off, e):
        return _uss_dec(bytes(rom), e[3], off, e[4]['size'])

    def reprobe(self, app, e):
        x = self._dec(app.rom, e[0], e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(entry[4])
        if data_len:
            m['size'] = data_len
        x = _uss_dec(bytes(app.rom), entry[3], target, m['size'])
        return [[target, len(x[0]), x[1], entry[3], m]] if x else []



# =====================================================================
#  Mega Drive: бібліотека стиснення EA «xxFB» (FIFA 98). Блок: [тип][$FB]; тип $30/$32/$34 — Гаффман
#  (як $26FB вище, але бітовий потік одразу з розміру (24 біти) і ключа; $32 — з підсумовуванням байтів,
#  $34 — з подвійним підсумовуванням), $10 — RefPack (розмір 24 біти BE, далі команди: 0xxxxxxx — 2 байти,
#  копія 3–10 байтів з відстані до 1 КБ; 10xxxxxx — 3 байти, 4–67 з відстані до 16 КБ; 110xxxxx — 4 байти,
#  5–1028 з відстані до 128 КБ; у кожній ще 0–3 байти як є перед копією; 111xxxxx < $FC — 4–112 байтів
#  як є; $FC–$FF — кінець і 0–3 байти). Непарний тип — ще 3 байти (стиснений розмір) після $FB.
#  Ресурси — у списку зсувів (u32) від початку списку; адреса списку — у таблиці переходів (jmp abs).
# =====================================================================
_EAFB_SIG = bytes.fromhex('16180c1800fb')
_EAFB_SIG2 = bytes.fromhex('0c03001067')


def earp_decode(rom, o, maxout=0x80000):
    n = len(rom)
    if o + 6 > n or rom[o + 1] != 0xFB or rom[o] & 0xFE != 0x10:
        return None
    p = o + 2 + (3 if rom[o] & 1 else 0)
    size = int.from_bytes(rom[p:p + 3], 'big')
    p += 3
    if not 0 < size <= maxout:
        return None
    out = bytearray()
    try:
        while True:
            b = rom[p]
            if b < 0x80:
                b2 = rom[p + 1]
                p += 2
                lit, L, off = b & 3, ((b >> 2) & 7) + 3, ((b & 0x60) << 3) + b2 + 1
            elif b < 0xC0:
                b2, b3 = rom[p + 1], rom[p + 2]
                p += 3
                lit, L, off = b2 >> 6, (b & 0x3F) + 4, ((b2 & 0x3F) << 8) + b3 + 1
            elif b < 0xE0:
                b2, b3, b4 = rom[p + 1], rom[p + 2], rom[p + 3]
                p += 4
                lit, L, off = b & 3, ((b & 0xC) << 6) + b4 + 5, ((b & 0x10) << 12) + (b2 << 8) + b3 + 1
            elif b < 0xFC:
                p += 1
                lit, L, off = ((b & 0x1F) + 1) * 4, 0, 0
            else:
                p += 1
                lit = b & 3
                if p + lit > n:
                    return None
                out += rom[p:p + lit]
                p += lit
                break
            if p + lit > n:
                return None
            out += rom[p:p + lit]
            p += lit
            if L:
                if off > len(out):
                    return None
                s0 = len(out) - off
                if off >= L:
                    out += out[s0:s0 + L]
                else:
                    for i in range(L):
                        out.append(out[s0 + i])
            if len(out) > size:
                return None
    except IndexError:
        return None
    if len(out) != size:
        return None
    return bytes(out), p - o


def earp_encode(data):
    data = bytes(data)
    n = len(data)
    if not 0 < n <= 0xFFFFFF:
        raise ValueError('Розмір даних — від 1 байта до 16 МБ.')
    out = bytearray(b'\x10\xfb') + n.to_bytes(3, 'big')
    head = {}
    prev = [-1] * n

    def ins(i):
        if i + 3 <= n:
            k = data[i:i + 3]
            prev[i] = head.get(k, -1)
            head[k] = i

    def best(i):
        if i + 3 > n:
            return 0, 0
        bl = bo = 0
        j = head.get(data[i:i + 3], -1)
        tries = 96
        mx = min(1028, n - i)
        while j >= 0 and tries:
            off = i - j
            if off > 0x20000:
                break
            if data[j + bl] == data[i + bl]:
                L = 3
                while L < mx and data[j + L] == data[i + L]:
                    L += 1
                if L > bl and (L >= 5 or (L == 4 and off <= 0x4000) or off <= 0x400):
                    bl, bo = L, off
                    if L == mx:
                        break
            j = prev[j]
            tries -= 1
        return bl, bo

    def flush(lits, last):
        while len(lits) > 3:
            k = min(112, len(lits) & ~3)
            out.append(0xE0 + k // 4 - 1)
            out.extend(lits[:k])
            del lits[:k]

    lits = bytearray()
    i = 0
    cur = None
    while i < n:
        if cur is None:
            cur = best(i)
        L, off = cur
        if L >= 3:
            ins(i)
            nxt = best(i + 1)
            if nxt[0] > L + 1:
                lits.append(data[i])
                i += 1
                cur = nxt
                continue
            flush(lits, False)
            k = len(lits)
            o1 = off - 1
            if L <= 10 and off <= 0x400:
                out += bytes(((o1 >> 3) & 0x60 | (L - 3) << 2 | k, o1 & 0xFF))
            elif L <= 67 and off <= 0x4000:
                out += bytes((0x80 | (L - 4), k << 6 | o1 >> 8, o1 & 0xFF))
            else:
                out += bytes((0xC0 | (o1 >> 12) & 0x10 | ((L - 5) >> 6) & 0x0C | k, (o1 >> 8) & 0xFF, o1 & 0xFF,
                              (L - 5) & 0xFF))
            out += lits
            lits = bytearray()
            for q in range(i + 1, i + L):
                ins(q)
            i += L
            cur = None
        else:
            ins(i)
            lits.append(data[i])
            i += 1
            cur = None
    flush(lits, True)
    out.append(0xFC | len(lits))
    out += lits
    return bytes(out)


def ehfb_decode(rom, off, max_out=0x80000):
    """Гаффман $30/$32/$34FB: (дані, стиснений_розмір) або None."""
    if off + 6 > len(rom) or rom[off + 1] != 0xFB or rom[off] not in (0x30, 0x32, 0x34):
        return None
    t = rom[off]
    try:
        b = _EAHBits(rom, off + 2)
        size = b.get(24)
        if not 0 < size <= max_out:
            return None
        clue = b.get(8)
        counts = []
        used = tot = 0
        L = 1
        while True:
            used <<= 1
            c = b.num()
            counts.append(c)
            tot += c
            used += c
            if used == 1 << L:
                break
            if used > 1 << L or L >= 16:
                return None
            L += 1
        if not 0 < tot <= 256:
            return None
        taken = bytearray(256)
        syms = []
        cur = 0xFF
        for _ in range(tot):
            k = b.num()
            for __ in range(k + 1):
                cur = (cur + 1) & 0xFF
                g = 0
                while taken[cur]:
                    cur = (cur + 1) & 0xFF
                    g += 1
                    if g > 256:
                        return None
            taken[cur] = 1
            syms.append(cur)
        table = {}
        code = si = 0
        for l, c in enumerate(counts, 1):
            for _ in range(c):
                table[(l << 16) | code] = syms[si]
                si += 1
                code += 1
            code <<= 1
        maxl = len(counts)
        out = bytearray()
        get = b.get
        while True:
            code = l = 0
            while True:
                code = (code << 1) | get(1)
                l += 1
                s = table.get((l << 16) | code)
                if s is not None:
                    break
                if l >= maxl:
                    return None
            if s == clue:
                k = b.num()
                if k == 0:
                    if get(1):
                        break
                    out.append(get(8))
                else:
                    if not out:
                        return None
                    out += bytes((out[-1],)) * k
            else:
                out.append(s)
            if len(out) > size:
                return None
    except IndexError:
        return None
    if len(out) != size:
        return None
    if t in (0x32, 0x34):
        a = c2 = 0
        for i in range(len(out)):
            a = (a + out[i]) & 0xFF
            if t == 0x34:
                c2 = (c2 + a) & 0xFF
                out[i] = c2
            else:
                out[i] = a
    return bytes(out), b.p - off


def ehfb_encode(data, typ=0x30):
    data = bytes(data)
    if not data:
        raise ValueError('Порожні дані.')
    if len(data) > 0xFFFFFF:
        raise ValueError('Завеликі дані.')
    d = bytearray(data)
    for _ in range({0x32: 1, 0x34: 2}.get(typ, 0)):
        prev = 0
        for i in range(len(d)):
            v = d[i]
            d[i] = (v - prev) & 0xFF
            prev = v
    cnt = [0] * 256
    for v in d:
        cnt[v] += 1
    used = [c for c in range(256) if cnt[c]]
    cands = []
    for c in sorted(used, key=lambda c: -cnt[c]):
        for k in (1, 2, -1):
            v = (c + k) & 0xFF
            if not cnt[v] and v not in cands:
                cands.append(v)
    cands = cands[:8] + sorted(used, key=lambda c: cnt[c])[:2]
    best = None
    for c in cands:
        e = _eahf_encode1(bytes(d), typ, None, c)
        if best is None or len(e) < len(best):
            best = e
    return best


def eafb_decode(rom, off, kind=None, max_out=0x80000):
    t = rom[off] if off < len(rom) else 0
    if kind in (None, 'ehfb') and t in (0x30, 0x32, 0x34):
        return ehfb_decode(rom, off, max_out)
    if kind in (None, 'earp') and t & 0xFE == 0x10:
        return earp_decode(rom, off, max_out)
    return None


def _eafb_table(rom, T):
    """Список зсувів ресурсів від T: кількість записів = найменший додатний зсув / 4."""
    n = len(rom)
    if T + 8 > n:
        return None
    first = int.from_bytes(rom[T:T + 4], 'big')
    if not 8 <= first < 0x10000 or first & 3:
        return None
    vals = struct.unpack_from('>%dI' % (first // 4), rom, T) if T + first <= n else None
    if not vals:
        return None
    pos = [v for v in vals if 0 < v < 0x80000000]
    if not pos or min(pos) != first:
        return None
    return vals


def eafb_scan(rom):
    r = bytes(rom)
    if r.find(_EAFB_SIG) < 0 or r.find(_EAFB_SIG2) < 0:
        return []
    n = len(r)
    seen = set()
    res = {}
    for m in _re.finditer(rb'\x4e\xf9\x00(...)', r):
        T = int.from_bytes(m.group(1), 'big')
        if T in seen or T & 1 or T >= n:
            continue
        seen.add(T)
        vals = _eafb_table(r, T)
        if not vals:
            continue
        found = {}
        bad = 0
        for i, v in enumerate(vals):
            if not v:
                continue
            a = (T + v) & 0xFFFFFF
            if a + 6 > n or r[a + 1] != 0xFB:
                continue
            t = r[a]
            if t not in (0x30, 0x32, 0x34) and t & 0xFE != 0x10:
                continue
            if a in found:
                found[a][1].append(T + 4 * i)
                continue
            x = eafb_decode(r, a)
            if x:
                found[a] = (x, [T + 4 * i])
            else:
                bad += 1
        if len(found) < 8 or bad > len(found) // 4:
            continue
        starts = sorted(set((T + v) & 0xFFFFFF for v in vals if v) | {T})
        for a, (x, refs) in found.items():
            if a not in res:
                k = 'ehfb' if r[a] in (0x30, 0x32, 0x34) else 'earp'
                m = {'T': T, 'refs': refs, 't': r[a]}
                j = _bisect.bisect_right(starts, a)
                if j < len(starts) and 0 < starts[j] - a - x[1] < 4:
                    m['room'] = starts[j] - a      # до наступного ресурсу (вирівнювання)
                res[a] = [a, len(x[0]), x[1], k, m]
    return [res[a] for a in sorted(res)]


_EAFB_SUM_RE = _re.compile(rb'\x70\x00\x91\xc8\x22\x3a(..)\xe4\x89\x24\x01\x67\x00..\x53\x81\xb4\xba(..)', _re.S)
_EAFB_SUM_END = _re.compile(rb'\x90\xb8\x01\x8c\xb0\xba(..)\x66', _re.S)


def eafb_fix_sum(rom):
    """Захист FIFA 98: сума довгих слів від 0 (не більше заданої кількості, без $18C) порівнюється з
    константою біля процедури перевірки; інакше гра зависає з порожнім екраном. Перераховуємо константу."""
    r = bytes(rom[:min(len(rom), 0x400000)])
    m = _EAFB_SUM_RE.search(r)
    if not m:
        return False
    k = _EAFB_SUM_END.search(r, m.end(), m.end() + 0x80)
    if not k:
        return False
    rel = lambda g, mm: mm.start(g) + struct.unpack('>h', mm.group(g))[0]
    a_len, a_max, a_exp = rel(1, m), rel(2, m), rel(1, k)
    if max(a_len, a_max, a_exp) + 4 > len(r):
        return False
    n1 = int.from_bytes(r[a_len:a_len + 4], 'big') >> 2
    mx = int.from_bytes(r[a_max:a_max + 4], 'big')
    cnt = min(n1, mx)
    if not 0 < cnt * 4 <= len(r) or n1 <= mx:
        return False                 # другу ділянку (за кінцем ROM) не рахуємо — такого варіанта не бачили
    a = array('I')
    a.frombytes(r[:cnt * 4])
    if sys.byteorder == 'little':
        a.byteswap()
    tot = (sum(a) - a[0x18C // 4]) & 0xFFFFFFFF
    if a_exp < cnt * 4:
        return False
    rom[a_exp:a_exp + 4] = tot.to_bytes(4, 'big')
    return True


class EAFBFmt(MDGameFmt):
    """Ресурс FIFA 98: адреса — зсув у списку ресурсів, тож блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs']) if len(e) > 4 and isinstance(e[4], dict) else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def room(self, app, entry):
        m = entry[4] if len(entry) > 4 and isinstance(entry[4], dict) else {}
        return max(entry[2], m.get('room', 0))

    def pack_for(self, rom, e, data):
        t = e[4].get('t', rom[e[0]]) if len(e) > 4 and isinstance(e[4], dict) else rom[e[0]]
        if e[3] == 'earp':
            return earp_encode(data)
        return ehfb_encode(data, t if t in (0x30, 0x32, 0x34) else 0x30)

    def rom_limit(self, dlg):
        r = dlg.app.rom
        if bytes(r[0x1B0:0x1B2]) == b'RA':
            a = int.from_bytes(bytes(r[0x1B4:0x1B8]), 'big')
            if a < 0x400000:
                return a & ~1, 'початок SRAM збережень'
        return 0x400000, '4 МБ (Mega Drive без маппера)'

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено перевірку цілісності гри' if eafb_fix_sum(app.rom) else ''

    def repoint(self, app, entry, target, ptrs):
        m = entry[4]
        k = 0
        for p in m['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, (target - m['T']) & 0xFFFFFFFF)
                k += 1
        return k

    def reprobe(self, app, e):
        x = eafb_decode(bytes(app.rom), e[0], e[3])
        if not x:
            return None
        m = e[4]
        if x[1] > m.get('room', 0):
            m = dict(m)
            m.pop('room', None)
        return [e[0], len(x[0]), x[1], e[3], m]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = eafb_decode(bytes(app.rom), target, entry[3])
        if not x:
            return []
        m = dict(entry[4])
        m.pop('room', None)
        return [[target, len(x[0]), x[1], entry[3], m]]


def scan_tables(rom, platform):
    if platform == 'md':
        return (eads_scan(rom) + ea_us_scan(rom) + eahf_scan(rom) + ealg_scan(rom) + ealw_scan(rom) + easy_scan(rom)
                + eafb_scan(rom))
    if platform == 'snes':
        return easn_scan(rom) + mj_scan(rom) + js_scan(rom) + uss_scan(rom)
    return shlz_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    k = e[3]
    if k in ('usds', 'uszm', 'usdt'):
        x = _uss_dec(bytes(rom), k, e[0], e[4]['size'] if len(e) > 4 and isinstance(e[4], dict) else e[1])
        return (js_c2p(x[0]), x[1]) if x else None
    if k in ('jslz', 'jsmd'):
        x = js_decode(bytes(rom), e[0])
        if not x:
            return None
        return (js_c2p(x[0]) if k == 'jsmd' else x[0]), x[1]
    if k == 'easy':
        x = easy_decode(rom, e[0])
        return (x[0], x[1]) if x else None
    if k == 'eahf':
        return eahf_decode(rom, e[0])
    if k in ('ehfb', 'earp'):
        return eafb_decode(rom, e[0], k)
    if k == 'ealw':
        pre = _ealw_pre(e)
        x = ealw_decode(rom, e[0] + pre)
        return (x[0], x[1] + pre) if x else None
    if k == 'ealg':
        return ealg_decode(rom, e[0])
    if k == 'mjlz':
        x = mj_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if k == 'mjhf':
        x = mjhf_decode(rom, e[0], e[4]['n']) if isinstance(e[4], dict) else None
        return (x[0], e[2]) if x else None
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
    if kind in ('usds', 'uszm', 'usdt'):
        data = bytes(data)
        if not data or len(data) % 32:
            raise ValueError('Розмір даних має бути кратним 32 байтам (цілі тайли).')
        md = js_p2c(data)
        return eads_compress(md) if kind == 'usds' else eazm_compress(md) if kind == 'uszm' else eadt_compress(md)
    if kind in ('jslz', 'jsmd'):
        return js_encode(js_p2c(data) if kind == 'jsmd' else data)
    if kind == 'easy':
        return easy_pack(data)
    if kind == 'ealw':
        return ealw_compress(data)
    if kind == 'eahf':
        m = meta if isinstance(meta, dict) else {}
        return eahf_encode(data, m.get('t', 0x26), m.get('x', 0))
    if kind == 'earp':
        return earp_encode(data)
    if kind == 'ehfb':
        t = meta.get('t', 0x30) if isinstance(meta, dict) else 0x30
        return ehfb_encode(data, t if t in (0x30, 0x32, 0x34) else 0x30)
    if kind == 'ealg':
        return len(data).to_bytes(4, 'little') + ealz_pack(data)
    if kind == 'mjlz':
        return mj_encode(data)
    if kind == 'mjhf':
        return mjhf_encode(data)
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
    if kind in ('jslz', 'jsmd'):
        return None
    if kind == 'easn':
        r = easn_decompress(rom, off)
    elif kind == 'ealz':
        r = ealz_decode(rom, off, max(max_size, 0x40000))
    elif kind == 'eads':
        r = eads_decode(rom, off, max(max_size, 0x10000))
    elif kind == 'eadt':
        r = eadt_decode(rom, off)
    elif kind == 'eahf':
        r = eahf_decode(rom, off, max(max_size, 0x40000))
    elif kind in ('ehfb', 'earp'):
        r = eafb_decode(rom, off, kind, max(max_size, 0x80000))
    elif kind == 'mjlz':
        r = mj_decode(rom, off)
        return (len(r[0]), r[1] - off) if r else None
    else:
        return None
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'ealz': EALZFmt, 'shlz': ShantaeFmt, 'eads': EADSFmt, 'eazm': EADSFmt, 'eadt': EADSFmt,
             'eapb': EAMapFmt, 'eabm': EAMapFmt, 'easn': EASnesFmt, 'mjlz': MJFmt, 'mjhf': MJHFFmt,
             'eahf': EAHFFmt, 'ealg': EALogoFmt, 'ealw': EALWFmt, 'easy': EASyFmt,
             'ehfb': EAFBFmt, 'earp': EAFBFmt,
             'jslz': JSFmt, 'jsmd': JSFmt, 'usds': USSFmt, 'uszm': USSFmt, 'usdt': USSFmt}
