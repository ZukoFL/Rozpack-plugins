"""Плагін Rozpack. Ubisoft (GBA): Prince of Persia: The Sands of Time, TMNT (за фільмом 2007 року),
Batman: Rise of Sin Tzu.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import math as _math

API = 1
NAME = 'Ubisoft GBA: Prince of Persia SoT, TMNT (2007), Batman: Rise of Sin Tzu'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ubhl': 'Ubisoft GBA: Huffman 4 біти поверх LZ77 (лише заміна на місці)',
           'ublz': 'Ubisoft GBA: LZ77 без вказівника (лише заміна на місці)'}

# =====================================================================
#  Графіка лежить у ресурсах гри, на які немає прямих вказівників (лише зсуви всередині ресурсів),
#  тож стандартний пошук їх майже не бачить. Однаковий формат у всіх трьох іграх. Два види блоків:
#  1) 'ubhl' — Huffman BIOS (4 біти), розпакований потік якого — LZ77 BIOS (гра робить SWI 13,
#     потім SWI 11 у WRAM або SWI 12 у VRAM). Плагін показує кінцеві дані, а при вставці стискає LZ77
#     кількома способами (зокрема з урахуванням довжин кодів Хаффмана) і бере найменший результат.
#     Якщо оригінал не має повторів із відстані 1 (такий блок може йти прямо у VRAM), плагін їх теж
#     не використовує;
#  2) 'ublz' — звичайний LZ77 без вказівника (розмір кратний 32), розпаковується прямо у VRAM.
#  Обидва — лише заміна на місці; розмір даних має лишитися тим самим.
# =====================================================================
_UB_TITLES = (b'PRINCEPERSIA',)          # Prince of Persia: The Sands of Time
_UB_CODES = (b'BEXE', b'BEXP', b'BEXJ')   # TMNT (2007), назва в заголовку — «TMNT»
_UB_CODES2 = (b'BATE', b'BATP', b'BATJ')  # Batman: Rise of Sin Tzu


def _huff(r, o, maxout=0x40000):
    x = huff_decompress(r, o, maxout)
    if not x:
        return None
    return (bytes(x[0]), x[1]) if isinstance(x, tuple) else (bytes(x), None)


def ph_dec(r, o):
    """(дані, довжина Huffman-блоку, проміжний LZ77) або None."""
    if o + 8 > len(r) or r[o] != 0x24:
        return None
    x = _huff(r, o)
    if not x or not x[0] or x[0][0] != 0x10:
        return None
    inner, cl = x
    b = bios_probe(inner + b'\0' * 8, 0, 0x40000, strict=True)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(inner + b'\0' * 8, 0)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), cl, inner


# ---------- LZ77 з ціною токенів (для Хаффмана) ----------
def _matches(d, mind, depth=4096):
    n = len(d)
    head = {}
    prev = [-1] * n
    M = [None] * n
    for i in range(n):
        if i + 3 <= n:
            k = d[i:i + 3]
            j = head.get(k, -1)
            bl, cnt, lst = 2, 0, None
            lim = min(18, n - i)
            while j >= 0 and i - j <= 4096 and cnt < depth:
                if i - j >= mind and bl < lim and d[j + bl] == d[i + bl]:
                    l = 3
                    while l < lim and d[j + l] == d[i + l]:
                        l += 1
                    if l > bl:
                        bl = l
                        if lst is None:
                            lst = []
                        lst.append((l, i - j))
                        if l == lim:
                            break
                j = prev[j]
                cnt += 1
            M[i] = lst
            prev[i] = head.get(k, -1)
            head[k] = i
    return M


def _parse(d, M, bc, fc):
    n = len(d)
    cost = [0.0] * (n + 1)
    ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = bc[d[i]] + fc + cost[i + 1]
        b = None
        lst = M[i]
        if lst:
            lo = 3
            for L, dd in lst:
                x = dd - 1
                c2 = bc[x & 255] + fc
                for l in range(lo, L + 1):
                    v = bc[((l - 3) << 4) | (x >> 8)] + c2 + cost[i + l]
                    if v < best:
                        best, b = v, (l, dd)
                lo = L + 1
        cost[i] = best
        ch[i] = b
    out = bytearray((0x10, n & 255, n >> 8 & 255, n >> 16 & 255))
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            c = ch[i]
            if c is None:
                out.append(d[i])
                i += 1
            else:
                l, dd = c
                x = dd - 1
                f |= 0x80 >> k
                out.append(((l - 3) << 4) | (x >> 8))
                out.append(x & 255)
                i += l
        out[fp] = f
    while len(out) % 4:
        out.append(0)
    return bytes(out)


def _nib_costs(z):
    cnt = [1] * 16
    for b in z:
        cnt[b & 15] += 1
        cnt[b >> 4] += 1
    tot = sum(cnt)
    L = [-_math.log2(c / tot) for c in cnt]
    return [L[b >> 4] + L[b & 15] for b in range(256)]


def _has_d1(z):
    n = z[1] | z[2] << 8 | z[3] << 16
    p, o = 4, 0
    try:
        while o < n:
            f = z[p]
            p += 1
            for _k in range(8):
                if o >= n:
                    break
                if f & 0x80:
                    if not (z[p] & 15) and not z[p + 1]:
                        return True
                    o += (z[p] >> 4) + 3
                    p += 2
                else:
                    p += 1
                    o += 1
                f <<= 1
    except IndexError:
        return False
    return False


def ph_compress(data, room=None, vram_safe=False):
    """Huffman-4(LZ77(data)). Спершу варіанти, безпечні для VRAM (відстань ≥ 2); якщо жоден не
    вміщується в room — і решта."""
    d = bytes(data)
    best = None
    for mind in ((2,) if vram_safe else (2, 1)):
        M = _matches(d, mind)
        cands = [compress(d, mind == 2)]
        z = _parse(d, M, [8.0] * 256, 1.0)
        cands.append(z)
        for _it in range(3):
            bc = _nib_costs(z)
            z = _parse(d, M, bc, sum(bc) / 2048)
            cands.append(z)
        for c in cands:
            h = huff_compress(c, 4)
            if best is None or len(h) < len(best):
                best = h
        if room is None or len(best) <= room:
            break
    return best


def ub_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    ptrs = {w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n}
    out = []
    o = 0
    while o < n - 8:
        c = r[o]
        if c == 0x24:
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if 8 <= sz <= 0x40000:
                x = ph_dec(r, o)
                if x:
                    cl = x[1]
                    e = (cl + 3) & ~3
                    if o + e <= n and not any(r[o + cl:o + e]):
                        cl = e
                    out.append([o, len(x[0]), cl, 'ubhl', {'n': len(x[0]), 'room': cl,
                                                              'vs': not _has_d1(x[2])}])
                    o += (cl + 3) & ~3
                    continue
        elif c == 0x10:
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if 64 <= sz <= 0x10000 and sz % 32 == 0:
                b = bios_probe(r, o, 0x40000, strict=True)
                if b and b[2] == 'lz77' and b[1] < b[0]:
                    cl = (b[1] + 3) & ~3
                    if o + cl > n or any(r[o + b[1]:o + cl]):
                        cl = b[1]
                    if o not in ptrs:          # блоки з вказівниками знаходить ядро
                        out.append([o, b[0], cl, 'ublz', {'n': b[0]}])
                    o += (cl + 3) & ~3
                    continue
        o += 4
    return out


class UBFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'на блок указують лише зсуви всередині ресурсів гри, а не вказівники'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        x = probe_block(app.rom, e[0], e[3], 0x40000, False)
        return [e[0], x[0], max(x[1], e[2]), e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and (bytes(rom[0xA0:0xAC]) in _UB_TITLES or
                                  (bytes(rom[0xAC:0xB0]) in _UB_CODES and bytes(rom[0xA0:0xA4]) == b'TMNT') or
                                  (bytes(rom[0xAC:0xB0]) in _UB_CODES2 and bytes(rom[0xA0:0xA6]) == b'BATMAN'))


def scan_tables(rom, platform):
    return ub_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'ubhl':
        x = ph_dec(rom, e[0])
        if not x:
            return None
        return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)
    b = bios_probe(bytes(rom[e[0]:e[0] + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, e[0])
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає гра.' % n)
    if kind == 'ubhl':
        return ph_compress(data, (meta or {}).get('room'), (meta or {}).get('vs', False))
    return compress(data, True)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'ubhl':
        x = ph_dec(rom, off)
        return (len(x[0]), x[1]) if x else None
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'ubhl': UBFmt, 'ublz': UBFmt}
