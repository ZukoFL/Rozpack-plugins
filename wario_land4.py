"""Плагін Rozpack. Nintendo: Wario Land 4 (GBA) — RLE шарів рівнів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Wario Land 4 (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'wl4r': 'Wario Land 4: RLE шарів кімнат і фонів (16-бітні клітинки двома площинами)'}

# =====================================================================
#  Шари кімнат (карти з 16-бітних клітинок) і фони стиснені власним RLE (розпаковувач гри 0x0806BDF8).
#  Заголовок: або [ширина][висота] (шари кімнат; клітинок ширина × висота), або [тип розміру 0–3]
#  (фони: 0x400, 0x800, 0x800, 0x1000 клітинок). Далі дві площини — спершу молодші байти клітинок,
#  потім старші. Площина: [1] — лічильники 8-бітні, [2] — 16-бітні (старший байт першим); команда c:
#  0 — кінець площини, старший біт — повтор наступного байта (c без старшого біта) разів,
#  інакше — c байтів як є. На шари вказують звичайні вказівники (в описах кімнат), тож блок можна
#  переносити. Плагін показує розпаковані клітинки (по 2 байти, молодший перший); розмір карти
#  задає заголовок, тож він має лишитися тим самим.
# =====================================================================
_WL4_CODES = (b'AWAE', b'AWAP', b'AWAJ')
_SZ = {0: 0x400, 1: 0x800, 2: 0x800, 3: 0x1000}


def _planes(r, p, n):
    out = bytearray(2 * n)
    for pl in (0, 1):
        t = r[p]
        p += 1
        o = pl
        cnt = 0
        if t not in (1, 2):
            return None
        while True:
            if t == 1:
                c = r[p]
                p += 1
                hi = 0x80
            else:
                c = r[p] << 8 | r[p + 1]
                p += 2
                hi = 0x8000
            if not c:
                break
            if c & hi:
                k = c & (hi - 1)
                v = r[p]
                p += 1
                if cnt + k > n:
                    return None
                out[o:o + 2 * k:2] = bytes((v,)) * k
                o += 2 * k
                cnt += k
            else:
                if cnt + c > n:
                    return None
                out[o:o + 2 * c:2] = r[p:p + c]
                p += c
                o += 2 * c
                cnt += c
        if cnt != n:
            return None
    return bytes(out), p


def wl_dec(r, o):
    """(дані, довжина блоку, заголовок) або None."""
    try:
        b0 = r[o]
        if b0 in _SZ and r[o + 1] in (1, 2):
            x = _planes(r, o + 1, _SZ[b0])
            if x:
                return x[0], x[1] - o, bytes(r[o:o + 1])
        w, h = r[o], r[o + 1]
        if w and h and r[o + 2] in (1, 2):
            x = _planes(r, o + 2, w * h)
            if x:
                return x[0], x[1] - o, bytes(r[o:o + 2])
    except IndexError:
        return None
    return None


def _enc_plane(p, wide):
    """Оптимальне RLE однієї площини; wide — 16-бітні лічильники."""
    n = len(p)
    mx = 0x7FFF if wide else 0x7F
    hs = 2 if wide else 1
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if p[i] == p[i + 1]:
            run[i] = run[i + 1] + 1
    from collections import deque
    cost = [0] * (n + 1)
    ch = [None] * n
    dq = deque()                      # мінімум cost[j] + j для j у (i, i + mx]
    for i in range(n - 1, -1, -1):
        j = i + 1
        v = cost[j] + j
        while dq and dq[-1][0] >= v:
            dq.pop()
        dq.append((v, j))
        while dq[0][1] > i + mx:
            dq.popleft()
        best = hs - i + dq[0][0]
        b = ('l', dq[0][1] - i)
        k = min(run[i], mx)
        v = hs + 1 + cost[i + k]
        if v <= best:
            best, b = v, ('r', k)
        cost[i] = best
        ch[i] = b
    out = bytearray((2 if wide else 1,))
    i = 0
    while i < n:
        t, k = ch[i]
        c = k | (0x8000 if wide else 0x80) if t == 'r' else k
        out += struct.pack('>H', c) if wide else bytes((c,))
        if t == 'r':
            out.append(p[i])
        else:
            out += p[i:i + k]
        i += k
    out += b'\0\0' if wide else b'\0'
    return bytes(out)


def wl_compress(data, hdr):
    d = bytes(data)
    out = bytearray(hdr)
    for pl in (0, 1):
        p = d[pl::2]
        a = _enc_plane(p, False)
        b = _enc_plane(p, True)
        out += a if len(a) <= len(b) else b
    return bytes(out)


def wl_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    tg = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n})
    out = []
    for o in tg:
        x = wl_dec(r, o)
        if x:
            out.append([o, len(x[0]), x[1], 'wl4r', {'n': len(x[0]), 'hdr': x[2].hex()}])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class WLFmt(Fmt):
    WARN_BIGGER = True


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _WL4_CODES


def scan_tables(rom, platform):
    return wl_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = wl_dec(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    m = meta or {}
    n = m.get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає заголовок шару.' % n)
    return wl_compress(data, bytes.fromhex(m.get('hdr', '')))


def probe_block(rom, off, kind, max_size, strict):
    x = wl_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'wl4r': WLFmt}
