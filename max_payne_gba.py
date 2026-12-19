"""Плагін Rozpack. Mobius Entertainment / Rockstar: Max Payne (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Max Payne (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'mpz': 'Max Payne GBA: LZ з короткими відстанями (карти рівнів, дані)'}

# =====================================================================
#  Блок: [розмір даних 32] + потік команд. Байт c зі знаком:
#    c ≥ 0 — c+1 літералів;
#    c < 0 — повтор: наступний байт b, відстань = −((c << 2) | (b >> 6)) (1…512),
#            довжина (b & 63) + 3 (3…66).
#  Розпаковувач гри — ARM-код в IWRAM (0x03001240, копія з ROM), стоп — коли виписано розмір.
#  Так стиснені карти рівнів (шари по 16 біт на клітинку) та інші дані рівнів.
#  На блоки вказують звичайні вказівники на слово розміру, тож блок можна переносити.
#  Пошук: блок має розпакуватися рівно до розміру з заголовка, а після нього (з вирівнюванням
#  до 4 і, можливо, заповнювачем FF) має починатися інший блок, дані з вказівником або кінець ROM.
# =====================================================================

_MP_SIG = _re.compile(rb'\x04\x40\x2d\xe5\xd1\x30\xd1\xe0\x00\x00\x53\xe3..\x00\xba\x03\x20\x42\xe0', _re.S)


def mp_dec(r, o, maxout=0x40000):
    """(дані, довжина блоку з заголовком) або None."""
    if o + 5 > len(r):
        return None
    n = r[o] | r[o + 1] << 8 | r[o + 2] << 16 | r[o + 3] << 24
    if not 0 < n <= maxout:
        return None
    out = bytearray()
    p = o + 4
    try:
        while len(out) < n:
            c = r[p]
            p += 1
            if c < 0x80:
                if p + c + 1 > len(r):
                    return None
                out += r[p:p + c + 1]
                p += c + 1
            else:
                b = r[p]
                p += 1
                d = ((c - 256) << 2) | (b >> 6)
                if -d > len(out):
                    return None
                for _ in range((b & 63) + 3):
                    out.append(out[d])
    except IndexError:
        return None
    if len(out) != n:
        return None
    return bytes(out), p - o


def mp_enc(data, depth=600):
    """Оптимальний за довжиною розбір (вікно лише 512 байтів, тож перебираємо всі збіги)."""
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    # найдовший збіг для кожної позиції (відстань 1…512, довжина 3…66)
    ML = [0] * n
    MD = [0] * n
    head = {}
    prev = [-1] * n
    for i in range(n):
        if i + 3 <= n:
            k = d[i:i + 3]
            j = head.get(k, -1)
            bl, bd, cnt = 2, 0, 0
            lim = min(66, n - i)
            while j >= 0 and i - j <= 512 and cnt < depth:
                if bl < lim and d[j + bl] == d[i + bl]:
                    l = 3
                    while l < lim and d[j + l] == d[i + l]:
                        l += 1
                    if l > bl:
                        bl, bd = l, i - j
                        if l == lim:
                            break
                j = prev[j]
                cnt += 1
            if bl >= 3:
                ML[i], MD[i] = bl, bd
            prev[i] = head.get(k, -1)
            head[k] = i
        # перекриття з собою: повтор з відстані 1…2 (довжина може йти далі за i)
        if i >= 1 and i + 3 <= n:
            for dd in (1, 2):
                if i - dd >= 0:
                    lim = min(66, n - i)
                    l = 0
                    while l < lim and d[i + l] == d[i - dd + l]:
                        l += 1
                    if l > ML[i]:
                        ML[i], MD[i] = l, dd
    INF = 1 << 60
    cost = [0] * (n + 1)
    ch = [None] * n
    # літерали: cost = 1 + k + cost[i+k], k = 1…128 → ковзний мінімум (cost[j] + j)
    from collections import deque
    dq = deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        v = cost[j] + j
        while dq and dq[-1][0] >= v:
            dq.pop()
        dq.append((v, j))
        while dq[0][1] > i + 128:
            dq.popleft()
        best = 1 - i + dq[0][0]
        b = ('l', dq[0][1] - i)
        L = ML[i]
        for l in range(3, L + 1):
            v = 2 + cost[i + l]
            if v < best:
                best, b = v, ('m', l, MD[i])
        cost[i] = best
        ch[i] = b
    out = bytearray(struct.pack('<I', n))
    i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'l':
            k = c[1]
            out.append(k - 1)
            out += d[i:i + k]
            i += k
        else:
            l, dd = c[1], c[2]
            x = -dd
            out.append((x >> 2) & 0xFF)
            out.append(((x & 3) << 6) | (l - 3))
            i += l
    return bytes(out)


def mp_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    tg = {w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n}
    out = []
    for o in sorted(tg):
        if o & 3 or o + 8 > n:
            continue
        sz = r[o] | r[o + 1] << 8 | r[o + 2] << 16 | r[o + 3] << 24
        if not 16 <= sz <= 0x40000 or sz & 1:
            continue
        x = mp_dec(r, o)
        if not x:
            continue
        e = o + x[1]
        ea = (e + 3) & ~3
        pad = set(r[e:ea])
        if pad - {0} and pad - {0xFF}:
            continue
        # після блоку — заповнювач FF (лишається після вставки меншого блоку на місце)
        q = ea
        while q + 4 <= n and r[q:q + 4] == b'\xff\xff\xff\xff':
            q += 4
        if not (q in tg or q + 4 > n or mp_dec(r, q)):
            continue
        out.append([o, len(x[0]), ea - o, 'mpz', {'n': len(x[0])}])
    # перекриття не допускаємо
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class MPFmt(Fmt):
    WARN_BIGGER = True


def detect(rom, platform):
    return platform == 'gba' and _MP_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return mp_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = mp_dec(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    return mp_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    x = mp_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'mpz': MPFmt}
