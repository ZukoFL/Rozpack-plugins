"""Плагін Rozpack. Sega / Amusement Vision: Shining Force: Resurrection of the Dark Dragon (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Shining Force: Resurrection of the Dark Dragon (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'sfchs': 'Shining Force GBA: LZSS тайлів (фрагмент CHAS)',
           'sfmps': 'Shining Force GBA: LZSS карти (фрагмент MAPS)'}

# =====================================================================
#  Ресурси гри — фрагменти на кшталт IFF: [мітка 4][розмір 32][дані]. Стиснені два види:
#    CHAS: [розмір][розмір розпакованого 32][довжина стисненого 32] + потік — тайли;
#    MAPS: [розмір][ширина 32][висота 32][довжина стисненого 32] + потік — карта (ширина × висота × 2).
#  Потік — класичний LZSS: кільце 4 КБ, заповнене нулями, запис з позиції 0xFEE; байт прапорців
#  від молодшого біта, 1 — літерал, 0 — пара: позиція в кільці = b1 | (b2 & 0xF0) << 4,
#  довжина = (b2 & 15) + 3. Розпаковувач гри (0x0800AF68) зупиняється за довжиною стисненого.
#  Фрагменти лежать усередині інших ресурсів (BG0 тощо), а ті — у списках, тож блок можна лише
#  замінити на місці: плагін пише нову довжину стисненого в заголовок, розмір фрагмента не міняє.
# =====================================================================
_SF_TITLES = (b'SHININGFORCE',)


def sf_dec(r, p, end, maxout=0x40000):
    ring = bytearray(0x1000)
    rp = 0xFEE
    out = bytearray()
    fl = 0
    if end > len(r):
        return None
    while p < end:
        fl >>= 1
        if not fl & 0x100:
            fl = r[p] | 0xFF00
            p += 1
            if p >= end:
                break
        if fl & 1:
            c = r[p]
            p += 1
            out.append(c)
            ring[rp] = c
            rp = (rp + 1) & 0xFFF
        else:
            if p + 1 >= end:
                return None
            b1, b2 = r[p], r[p + 1]
            p += 2
            o = b1 | (b2 & 0xF0) << 4
            for k in range((b2 & 15) + 3):
                c = ring[(o + k) & 0xFFF]
                out.append(c)
                ring[rp] = c
                rp = (rp + 1) & 0xFFF
        if len(out) > maxout:
            return None
    return bytes(out)


def sf_len(r, p, n):
    """Скільки байтів потоку з p дають рівно n байтів даних (або None)."""
    out = 0
    fl = 0
    s = p
    try:
        while out < n:
            fl >>= 1
            if not fl & 0x100:
                fl = r[p] | 0xFF00
                p += 1
            if fl & 1:
                p += 1
                out += 1
            else:
                out += (r[p + 1] & 15) + 3
                p += 2
    except IndexError:
        return None
    return p - s if out == n else None


def sf_enc(data, depth=4096):
    """Оптимальний за довжиною розбір; враховує нулі в кільці перед даними."""
    d = bytes(data)
    n = len(d)
    K = 0xFEE
    buf = bytes(K) + d
    N = len(buf)
    best_l = [0] * n
    best_d = [0] * n
    head = {}
    prev = [-1] * N
    for i in range(N):
        if i + 3 <= N:
            k = buf[i:i + 3]
            if i >= K:
                j = head.get(k, -1)
                bl, bd, cnt = 2, 0, 0
                lim = min(18, N - i)
                while j >= 0 and i - j < 4096 and cnt < depth:
                    if bl < lim and buf[j + bl] == buf[i + bl]:
                        l = 3
                        while l < lim and buf[j + l] == buf[i + l]:
                            l += 1
                        if l > bl:
                            bl, bd = l, i - j
                            if l == lim:
                                break
                    j = prev[j]
                    cnt += 1
                if bl >= 3:
                    best_l[i - K] = bl
                    best_d[i - K] = bd
            prev[i] = head.get(k, -1)
            head[k] = i
    cost = [0] * (n + 1)
    ch = [1] * n
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        b = 1
        for l in range(3, best_l[i] + 1):
            v = 17 + cost[i + l]
            if v < c:
                c, b = v, l
        cost[i] = c
        ch[i] = b
    out = bytearray()
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            l = ch[i]
            if l == 1:
                f |= 1 << k
                out.append(d[i])
                i += 1
            else:
                pos = (0xFEE + i - best_d[i]) & 0xFFF
                out.append(pos & 0xFF)
                out.append(((pos >> 4) & 0xF0) | (l - 3))
                i += l
        out[fp] = f
    return bytes(out)


def _chunk(r, i):
    """(вид, початок потоку, довжина стисненого, розмір даних, поле довжини, кінець фрагмента) або None."""
    n = len(r)
    if i % 4 or i + 20 > n:
        return None
    tag = bytes(r[i:i + 4])
    sz = struct.unpack_from('<I', r, i + 4)[0]
    if tag == b'CHAS':
        u, pk = struct.unpack_from('<II', r, i + 8)
        d0, fld = i + 16, i + 12
        kind = 'sfchs'
    elif tag == b'MAPS':
        w, h, pk = struct.unpack_from('<III', r, i + 8)
        if not (0 < w <= 1024 and 0 < h <= 1024):
            return None
        u, d0, fld = w * h * 2, i + 20, i + 16
        kind = 'sfmps'
    else:
        return None
    end = (i + 8 + sz + 3) & ~3
    if not (0 < pk <= 0x40000 and 0 < u <= 0x40000) or d0 + pk > end or end > n:
        return None
    return kind, d0, pk, u, fld, end


def sf_scan(rom):
    r = bytes(rom)
    out = []
    for tag in (b'CHAS', b'MAPS'):
        i = r.find(tag)
        while i >= 0:
            c = _chunk(r, i)
            if c:
                kind, d0, pk, u, fld, end = c
                d = sf_dec(r, d0, d0 + pk)
                if d is not None and len(d) == u:
                    out.append([d0, u, end - d0, kind, {'n': u, 'fld': fld}])
            i = r.find(tag, i + 1)
    out.sort()
    return out


class SFFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'фрагмент лежить усередині ресурсу гри, на нього немає вказівника'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'fld' not in m or target != entry[0]:
            return None
        # нова довжина стисненого: скільки байтів потоку дають рівно n байтів даних
        k = sf_len(app.rom, target, entry[1])
        if k is None:
            return ''
        struct.pack_into('<I', app.rom, m['fld'], k)
        return ', оновлено довжину в заголовку фрагмента'

    def reprobe(self, app, e):
        x = probe_block(app.rom, e[0], e[3], 0x40000, False)
        return [e[0], x[0], e[2], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xAC]) in _SF_TITLES


def scan_tables(rom, platform):
    return sf_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def _pk(rom, e):
    m = e[4] or {}
    if 'fld' in m:
        return struct.unpack_from('<I', rom, m['fld'])[0]
    return None


def unpack(rom, e):
    pk = _pk(rom, e)
    if pk is None:
        return None
    d = sf_dec(rom, e[0], e[0] + pk)
    if d is None:
        return None
    return d, max(pk, e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає заголовок фрагмента.' % n)
    return sf_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    # заголовок фрагмента — перед потоком
    i = off - (16 if kind == 'sfchs' else 20)
    c = _chunk(rom, i) if i >= 0 else None
    if not c or c[1] != off:
        return None
    d = sf_dec(rom, off, off + c[2])
    return (len(d), c[2]) if d is not None else None


BEHAVIORS = {'sfchs': SFFmt, 'sfmps': SFFmt}
