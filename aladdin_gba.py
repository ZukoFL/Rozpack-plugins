"""Плагін Rozpack. Capcom / Virgin: Disney's Aladdin (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Disney's Aladdin (GBA)"
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'alm8': 'Aladdin GBA: маска + байт-заповнювач на кожні 8 байтів (тайли, карти)'}

# =====================================================================
#  Графіка стиснена групами по 8 байтів (розпаковувач гри 0x08014940): [маска][заповнювач] і далі
#  по байту на кожен встановлений біт маски (від старшого); біти 0 дають байт-заповнювач.
#  Потоки описані записами по 12 байтів: [2 × 16 біт][вказівник на потік][розмір даних 16][16 біт];
#  довжини стисненого ніде немає (потоки лежать підряд). Плагін знаходить потоки за цими записами
#  і переписує вказівники в них, тож блок можна переносити; розмір даних має лишитися тим самим.
#  Пакувальник для кожної групи бере найчастіший байт заповнювачем — це найкоротше кодування.
# =====================================================================
_AL_CODES = (b'BADE', b'BADP', b'BADJ')


def al_dec(r, p, n):
    out = bytearray()
    s = p
    try:
        while len(out) < n:
            m = r[p]
            f = r[p + 1]
            p += 2
            for b in range(8):
                if m & (0x80 >> b):
                    out.append(r[p])
                    p += 1
                else:
                    out.append(f)
    except IndexError:
        return None
    return bytes(out[:n]), p - s


def al_compress(data):
    d = bytes(data)
    if len(d) % 8:
        d += b'\0' * (8 - len(d) % 8)
    out = bytearray()
    for i in range(0, len(d), 8):
        g = d[i:i + 8]
        f = max(set(g), key=g.count)
        m = 0
        lit = bytearray()
        for b in range(8):
            if g[b] != f:
                m |= 0x80 >> b
                lit.append(g[b])
        out.append(m)
        out.append(f)
        out += lit
    return bytes(out)


def al_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    cand = {}
    for i, w in enumerate(a):
        if not 0x08000000 <= w < 0x08000000 + n or i < 1 or i + 1 >= len(a):
            continue
        sz = a[i + 1] & 0xFFFF
        # поля запису — кратні 0x100 (зсуви й розміри у VRAM); 0x4700 перед вказівником — це код (bx r0)
        if not sz or sz % 32 or a[i - 1] & 0x00FF00FF or (a[i + 1] >> 16) & 0xFF:
            continue
        t = w - 0x08000000
        cand.setdefault(t, []).append((i * 4, sz, a[i - 1] == 0x4700))
    info = {}
    for t, sl in cand.items():
        szs = {z for _q, z, _c in sl}
        if len(szs) != 1:
            continue
        sz = szs.pop()
        x = al_dec(r, t, sz)
        if x:
            info[t] = (sz, x[1], [q for q, _z, _c in sl], any(c for _q, _z, c in sl))
    ts = sorted(info)
    # справжні потоки лежать підряд і не перекриваються; хибні «потоки» поверх коду й таблиць
    # накривають інші такі ж записи — відкидаємо всі, що перекриваються
    bad = set()
    for k, t in enumerate(ts):
        e = t + info[t][1]
        j = k + 1
        while j < len(ts) and ts[j] < e:
            bad.add(t)
            bad.add(ts[j])
            j += 1
    # 0x4700 перед вказівником — це код (bx r0), а на початку ROM — код і заголовок
    for t in ts:
        if info[t][3] or t < 0x10000:
            bad.add(t)
    out = []
    for t in ts:
        if t in bad:
            continue
        sz, cl, sl, _c = info[t]
        out.append([t, sz, cl, 'alm8', {'n': sz, 'slots': sl}])
    return out


class ALFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _AL_CODES and bytes(rom[0xA0:0xA7]) == b'ALADDIN'


def scan_tables(rom, platform):
    return al_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def _size(rom, e):
    m = e[4] or {}
    sl = m.get('slots')
    if sl:
        return struct.unpack_from('<H', rom, sl[0] + 4)[0]
    return e[1]


def unpack(rom, e):
    x = al_dec(rom, e[0], _size(rom, e))
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає запис гри.' % n)
    return al_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'alm8': ALFmt}
