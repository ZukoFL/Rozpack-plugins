"""Плагін Rozpack. Ubisoft (GBA): Prince of Persia: The Sands of Time, TMNT (за фільмом 2007 року),
Batman: Rise of Sin Tzu, Rayman: Raving Rabbids, Open Season.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import math as _math

API = 1
NAME = 'Ubisoft GBA: Prince of Persia SoT, TMNT (2007), Batman: Rise of Sin Tzu, Rayman: Raving Rabbids, Open Season'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ubrn': 'Ubisoft GBA: RNC ProPack 2 без заголовка (Rayman Raving Rabbids)',
           'ubhl': 'Ubisoft GBA: Huffman 4 біти поверх LZ77 (лише заміна на місці)',
           'ublz': 'Ubisoft GBA: LZ77 без вказівника (лише заміна на місці)',
           'ublr': 'Rayman: Raving Rabbids: LZSS у таблиці ресурсів',
           'ubos': 'Open Season: LZ77 у ресурсі спрайтів (номер ресурсу замість вказівника)'}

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



# =====================================================================
#  Rayman: Raving Rabbids. Ресурси — у таблиці записів по 16 байтів [тип][розмір][зсув від таблиці][0];
#  тип $12345678 — стиснено: дані з міткою 67 45 23 01, далі LZSS Окумури (кільце 4 КБ із пробілами $20,
#  початок $FEE, прапорці від молодшого біта, 1 — літерал; посилання: 12 біт позиції в кільці,
#  4 біти довжини − 3). Розмір у записі — довжина потоку (гра розпаковує, поки його не вичерпає).
#  Плагін переписує розмір і зсув у записі, тож блок можна переносити (після початку таблиці).
# =====================================================================
_RR_CODES = (b'BQ3E', b'BQ3P', b'BQ3J')
_RR_MAGIC = bytes.fromhex('67452301')


def rr_dec(r, p, clen, maxo=0x80000):
    end = p + clen
    out = bytearray()
    flags = 0
    q = p
    try:
        while q < end:
            flags >>= 1
            if not flags & 0x100:
                flags = r[q] | 0xFF00
                q += 1
                if q >= end:
                    break
            if flags & 1:
                out.append(r[q])
                q += 1
            else:
                b0 = r[q]
                b1 = r[q + 1]
                q += 2
                pos = b0 | ((b1 & 0xF0) << 4)
                d = ((0xFEE + len(out)) - pos) & 0xFFF or 0x1000
                for _ in range((b1 & 15) + 3):
                    out.append(out[-d] if d <= len(out) else 0x20)
            if len(out) > maxo:
                return None
        return bytes(out)
    except IndexError:
        return None


def rr_len(r, p, n):
    """Довжина потоку LZSS, що дає n байтів."""
    out = 0
    flags = 0
    q = p
    try:
        while out < n:
            flags >>= 1
            if not flags & 0x100:
                flags = r[q] | 0xFF00
                q += 1
            if flags & 1:
                out += 1
                q += 1
            else:
                out += (r[q + 1] & 15) + 3
                q += 2
    except IndexError:
        return None
    return q - p


def rr_enc(data, tries=4096):
    Z = 18                       # кільце спершу заповнене пробілами ($20) — на них теж можна посилатися
    src = b' ' * Z + bytes(data)
    n = len(data)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    cost[n] = 0
    ch = [None] * (n + 1)
    head = {}
    prev = [-1] * len(src)
    M = [None] * n
    for gi in range(len(src)):
        i = gi - Z
        best = []
        if i >= 0 and gi + 3 <= len(src):
            key = src[gi:gi + 3]
            j = head.get(key, -1)
            t = tries
            bl = 2
            lim = min(18, n - i)
            while j >= 0 and t:
                d = gi - j
                if d > 4095:
                    break
                l = 3
                while l < lim and src[j + l] == src[gi + l]:
                    l += 1
                if l > bl:
                    best.append((l, d))
                    bl = l
                if l == lim:
                    break
                j = prev[j]
                t -= 1
        if gi + 3 <= len(src):
            key = src[gi:gi + 3]
            prev[gi] = head.get(key, -1)
            head[key] = gi
        if i >= 0:
            M[i] = best
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        b = None
        lo = 3
        for l, d in M[i]:
            for L in range(lo, l + 1):
                cc = 17 + cost[i + L]
                if cc < c:
                    c = cc
                    b = (L, d)
            lo = l + 1
        cost[i] = c
        ch[i] = b
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            b = ch[i]
            if b is None:
                f |= 1 << k
                out.append(data[i])
                i += 1
            else:
                L, d = b
                pos = (0xFEE + i - d) & 0xFFF
                out.append(pos & 0xFF)
                out.append(((pos >> 4) & 0xF0) | (L - 3))
                i += L
        out[fpos] = f
    return bytes(out)


def rr_table(r):
    """Початок таблиці ресурсів (за записами типу $12345678, що вказують на мітку) або None."""
    import collections as _c
    marks = set()
    p = r.find(_RR_MAGIC)
    while p >= 0:
        marks.add(p)
        p = r.find(_RR_MAGIC, p + 1)
    cnt = _c.Counter()
    p = r.find(b'\x78\x56\x34\x12')
    while p >= 0:
        if not p & 3 and p + 16 <= len(r):
            off = struct.unpack_from('<I', r, p + 8)[0]
            for k in range(0, 4096):
                b = p - 16 * k
                if b < 0:
                    break
                if b + off - 4 in marks:
                    cnt[b] += 1
        p = r.find(b'\x78\x56\x34\x12', p + 4)
    if not cnt:
        return None
    b, c = cnt.most_common(1)[0]
    return b if c >= 8 else None


def rr_scan(rom):
    r = bytes(rom)
    base = rr_table(r)
    if base is None:
        return []
    first = struct.unpack_from('<I', r, base + 8)[0]
    out = []
    for i in range(min(first // 16, 0x4000)):
        t, sz, off, z = struct.unpack_from('<4I', r, base + 16 * i)
        if t != 0x12345678 or base + off + sz > len(r) or bytes(r[base + off - 4:base + off]) != _RR_MAGIC:
            continue
        d = rr_dec(r, base + off, sz)
        if not d:
            continue
        out.append([base + off - 4, len(d), sz + 4, 'ublr', {'slot': base + 16 * i, 'base': base, 'n': len(d)}])
    return sorted(out)


class RRFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        m = e[4] or {}
        return [m['slot']] if 'slot' in m else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt != dlg.entry[0] and tgt < m.get('base', 0):
            return ('Ресурс задано зсувом від таблиці ресурсів: оберіть адресу після 0x%X.' % m.get('base', 0), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'slot' not in m:
            return None
        rom = app.rom
        sz = rr_len(rom, target + 4, data_len if data_len else m.get('n', 0))
        if sz is None:
            return None
        struct.pack_into('<II', rom, m['slot'] + 4, sz, target + 4 - m['base'])
        return ', оновлено запис у таблиці ресурсів'

    def pre_write(self, app, entry, compressed):
        return None

    def reprobe(self, app, e):
        m = e[4] or {}
        sz = struct.unpack_from('<I', app.rom, m['slot'] + 4)[0]
        d = rr_dec(app.rom, e[0] + 4, sz)
        return [e[0], len(d), sz + 4, 'ublr', m] if d else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(entry[4] or {})
        sz = struct.unpack_from('<I', app.rom, m['slot'] + 4)[0]
        d = rr_dec(app.rom, target + 4, sz)
        return [[target, len(d), sz + 4, 'ublr', m]] if d else []


# =====================================================================
#  Open Season: тайли спрайтів (персонажі в заставках і на рівнях) — ресурси [кількість тайлів u16][1][0]
#  і далі LZ77 BIOS (гра робить SWI 12 — прямо у VRAM). Вказівника на ресурс немає: в анімаціях записано номер w,
#  адреса = база + 4·w (база — константа в коді гри). Плагін шукає ресурси з номерами, при перенесенні
#  переписує номери; розмір даних має лишитися тим самим.
# =====================================================================
_OS_CODES = (b'BOAE', b'BOAP', b'BOAJ', b'BOAD', b'BOAF', b'BOAS', b'BOAI', b'BOAX', b'BOAY')
_OS_SIG = bytes.fromhex('021f1268033204235b421a40801889004018')


def os_base(r):
    k = r.find(_OS_SIG, 0, 0x200000)
    if k < 0 or k + 0x20 > len(r):
        return None
    b = struct.unpack_from('<I', r, k + 0x1C)[0] - 0x08000000
    return b if 0 <= b < len(r) else None


def os_scan(rom):
    r = bytes(rom)
    B = os_base(r)
    if B is None:
        return []
    a = array('I')
    a.frombytes(r[:len(r) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    want = {}
    for p in range(B, len(r) - 8, 4):
        if r[p + 4] != 0x10 or r[p + 2] != 1 or r[p + 3]:
            continue
        n = r[p] | r[p + 1] << 8
        if not n or (r[p + 5] | r[p + 6] << 8 | r[p + 7] << 16) != n * 32:
            continue
        want[(p - B) >> 2] = (p, n)
    refs = {}
    for i, w in enumerate(a):
        if w in want:
            refs.setdefault(w, []).append(4 * i)
    out = []
    for w in sorted(refs):
        p, n = want[w]
        b = bios_probe(r, p + 4, 0x40000, strict=True)
        if not b or b[2] != 'lz77' or b[0] != n * 32:
            continue
        m = {'n': n * 32, 'B': B, 'refs': refs[w]}
        if b[1] & 3:
            m['room'] = (4 + b[1] + 3) & ~3      # потоки доповнені нулями до межі 4 байтів
        out.append([p, n * 32, 4 + b[1], 'ubos', m])
    out.sort(key=lambda e: e[0])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


def os_unpack(rom, e):
    b = bios_probe(bytes(rom[e[0] + 4:e[0] + 0x40014]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, e[0] + 4)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(4 + b[1], e[2])


class OSFmt(Fmt):
    """Ресурс спрайтів Open Season: можна переносити (номери ресурсу в анімаціях переписуються)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def go_check(self, dlg, tgt, blob):
        B = dlg.entry[4]['B']
        if tgt < B or (tgt - B) & 3:
            return ('Не можна вставити', 'Ресурс має лежати за адресою $%X або далі й на межі 4 байтів '
                    '(гра рахує адресу як базу + 4 × номер).' % B)
        return None

    def repoint(self, app, entry, target, ptrs):
        B = entry[4]['B']
        if target < B or (target - B) & 3:
            raise ValueError('Ресурс має лежати не раніше $%X і на межі 4 байтів.' % B)
        k = 0
        for p in ptrs:
            struct.pack_into('<I', app.rom, p, (target - B) >> 2)
            k += 1
        return k

    def reprobe(self, app, e):
        x = os_unpack(app.rom, e)
        if not x or len(x[0]) != e[4]['n']:
            return None
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), (x[1] + 3) & ~3)
        return [e[0], len(x[0]), x[1], 'ubos', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        e = [target, entry[1], compressed, 'ubos', dict(entry[4])]
        x = os_unpack(app.rom, e)
        if not x:
            return []
        e[4]['room'] = (x[1] + 3) & ~3
        e[4]['refs'] = list(ptrs) if ptrs else (list(entry[4]['refs']) if target == entry[0] else [])
        e[2] = x[1]
        return [e]


# =====================================================================
#  Rayman Raving Rabbids: лого, заставки й частина фонів — потоки RNC ProPack метод 2 без заголовка
#  (розпаковувач у ROM на $08002B60 / $08002EF4 — у пам'ять / у VRAM півсловами). Адреси —
#  32-бітні вказівники в таблицях ресурсів. Беремо потоки, які розпаковуються до кінцевої позначки,
#  дають графіку (кратно 32 байтам), справді стиснені й на які є вказівник поза іншими даними.
# =====================================================================
_RN_SIG = bytes.fromhex('000050e10150d0e40550b5e0055095e0890000ea0150d0e4055085e0035095e02534a0e1013013e2300000ea')


def rn_dec(src, p0, maxout=0x40000, scan=False):
    p = p0
    out = bytearray()
    st = [0, 0]

    def getbit():
        nonlocal p
        if st[1] == 0:
            st[0] = src[p]
            p += 1
            st[1] = 8
        st[1] -= 1
        return (st[0] >> st[1]) & 1

    def rb():
        nonlocal p
        v = src[p]
        p += 1
        return v

    def offhi():
        if getbit() == 0:
            return 0
        ef = getbit()
        if getbit():
            ef = ((ef << 1) | getbit()) | 4
            if getbit():
                return ef
            return (ef << 1) | getbit()
        if ef != 0:
            return ef
        return 2 | getbit()
    try:
        getbit()
        getbit()
        while True:
            while getbit() == 0:
                out.append(rb())
                if scan and p - p0 > 4096 and len(out) < (p - p0) * 1.15:
                    return None
            cnt = 2
            hi = 0
            if getbit() == 0:
                cnt = (cnt << 1) | getbit()
                if getbit():
                    cnt = ((cnt - 1) << 1) | getbit()
                    if cnt == 9:
                        k = 0
                        for _ in range(4):
                            k = (k << 1) | getbit()
                        ln = (k + 3) * 4
                        if p + ln > len(src):
                            return None
                        out += src[p:p + ln]
                        p += ln
                        continue
                hi = offhi()
            else:
                if getbit() == 0:
                    cnt = 2
                    hi = 0
                else:
                    cnt = 3
                    if getbit() == 0:
                        hi = offhi()
                    else:
                        c = rb()
                        if c == 0:
                            if getbit():
                                continue
                            break
                        cnt = c + 8
                        hi = offhi()
            d = (hi << 8 | rb()) + 1
            s = len(out) - d
            if s < 0:
                return None
            for k in range(cnt):
                out.append(out[s + k])
            if len(out) > maxout:
                return None
            if scan and p - p0 > 4096 and len(out) < (p - p0) * 1.15:
                return None            # пошук: випадкові байти майже не «стискаються»
    except IndexError:
        return None
    return bytes(out), p - p0


def rn_scan(rom, others=()):
    r = bytes(rom)
    n = len(r)
    import zlib
    key = (n, zlib.crc32(r))
    if _RN_CACHE.get('k') == key:
        return [list(e[:4]) + [dict(e[4])] for e in _RN_CACHE['v']]
    A = array('I')
    A.frombytes(r[:n & ~3])
    if sys.byteorder != 'little':
        A.byteswap()
    lo, hi = 0x8000000, 0x8000000 + n
    refs = {}
    for i, v in enumerate(A):
        if lo <= v < hi:
            o = v - lo
            if r[o] < 0x40:
                refs.setdefault(o, []).append(4 * i)
    good = {}
    for o in refs:                 # перші два біти потоку (прапорці RNC) — нулі: r[o] < 0x40
        x = rn_dec(r, o, 0x20000, True)
        if x and len(x[0]) >= 64 and len(x[0]) % 32 == 0 and x[1] <= len(x[0]) * 0.9:
            good[o] = x
    regions = [(o, o + x[1]) for o, x in good.items()] + list(others)
    res = []
    end = -1
    for o in sorted(good):
        x = good[o]
        rr = [q for q in refs[o] if not any(a <= q < b for a, b in regions)]
        if not rr or o < end or any(o < b and a < o + x[1] for a, b in others):
            continue
        res.append([o, len(x[0]), x[1], 'ubrn', {'refs': tuple(rr)}])
        end = o + x[1]
    _RN_CACHE['k'] = key
    _RN_CACHE['v'] = res
    return [list(e[:4]) + [dict(e[4])] for e in res]


_RN_CACHE = {}


# Щільніший пакувальник RNC 2 (з core_design.py)
def _rn_hib(hi):
    if hi==0: return [0]
    if hi==1: return [1,1,0]
    if hi in (2,3): return [1,0,0,hi&1]
    if hi<8: v=hi-4; return [1,v>>1,1,v&1,1]
    v=(hi>>1)&3; return [1,v>>1,1,v&1,0,hi&1]
def _rn_lb(n):
    if n==2: return [1,0]
    if n==3: return [1,1,0]
    if n in (4,5): return [0,n&1,0]
    if n in (6,7): return [0,0,1,n&1]
    if n==8: return [0,1,1,0]
    return None
def rn_pack(data,cand=96):
    data=bytes(data);n=len(data)
    heads={};segs=[None]*n
    for i in range(n-1):
        key=data[i:i+2];lst=heads.setdefault(key,[])
        sg=[];kmax=1;lim=min(255,n-i)   # лічильник копіювання у грі 8-бітний
        for j in reversed(lst[-cand:]):
            if i-j>0x1000: break
            k=2
            while k<lim and data[j+k]==data[i+k]: k+=1
            if k>kmax: sg.append((k,i-j));kmax=k
            if k==lim: break
        segs[i]=sg;lst.append(i)
    INF=1<<40;cost=[INF]*(n+1);how=[None]*(n+1);cost[0]=0
    for i in range(n):
        c0=cost[i]
        if c0>=INF: continue
        if c0+9<cost[i+1]: cost[i+1]=c0+9;how[i+1]=('l',i,1)
        for k in range(12,min(72,n-i)+1,4):
            c=c0+9+8*k
            if c<cost[i+k]: cost[i+k]=c;how[i+k]=('b',i,k)
        lo=2
        for k,d in segs[i] or ():
            hb=len(_rn_hib((d-1)>>8))
            for L in range(lo,k+1):
                if L==2:
                    if d>256: continue
                    c=11
                else:
                    lb=_rn_lb(L);c=(12 if lb is None else 1+len(lb))+hb+8
                if c0+c<cost[i+L]: cost[i+L]=c0+c;how[i+L]=('m',i,L,d)
            lo=k+1
    ops=[];i=n
    while i>0: h=how[i];ops.append(h);i=h[1]
    ops.reverse()
    out=bytearray();slot=[None,0]
    def bit(b):
        if slot[0] is None or slot[1]==8: slot[0]=len(out);slot[1]=0;out.append(0)
        if b: out[slot[0]]|=0x80>>slot[1]
        slot[1]+=1
    bit(0);bit(0)
    for op in ops:
        if op[0]=='l': bit(0);out.append(data[op[1]])
        elif op[0]=='b':
            k=op[2];v=k//4-3
            for b in (1,0,1,1,1): bit(b)
            for s in (3,2,1,0): bit((v>>s)&1)
            out+=data[op[1]:op[1]+k]
        else:
            _,i,L,d=op;v=d-1;hi=v>>8
            bit(1)
            if L==2: bit(1);bit(0);out.append(v&0xFF);continue
            lb=_rn_lb(L)
            if lb is None: bit(1);bit(1);bit(1);out.append(L-8)
            else:
                for b in lb: bit(b)
            for b in _rn_hib(hi): bit(b)
            out.append(v&0xFF)
    for b in (1,1,1,1): bit(b)
    out.append(0);bit(0)
    return bytes(out)






class RNFmt(Fmt):
    """Потік RNC без заголовка; адреса — 32-бітні вказівники."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        x = rn_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return rn_pack(data)

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for q in (entry[4] or {}).get('refs', ()):
            if q in ptrs:
                struct.pack_into('<I', app.rom, q, 0x8000000 + target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = rn_dec(bytes(app.rom), e[0])
        return [e[0], len(x[0]), x[1], 'ubrn', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = rn_dec(bytes(app.rom), target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs) if ptrs else (m.get('refs', ()) if target == entry[0] else ())
        return [[target, len(x[0]), x[1], 'ubrn', m]]


def detect(rom, platform):
    return platform == 'gba' and (bytes(rom[0xAC:0xB0]) in _OS_CODES or bytes(rom[0xA0:0xAC]) in _UB_TITLES or bytes(rom[0xAC:0xB0]) in _RR_CODES or
                                  (bytes(rom[0xAC:0xB0]) in _UB_CODES and bytes(rom[0xA0:0xA4]) == b'TMNT') or
                                  (bytes(rom[0xAC:0xB0]) in _UB_CODES2 and bytes(rom[0xA0:0xA6]) == b'BATMAN'))


def scan_tables(rom, platform):
    if platform == 'gba' and bytes(rom[0xAC:0xB0]) in _RR_CODES:
        a = rr_scan(rom)
        if bytes(rom).find(_RN_SIG) >= 0:
            a = a + rn_scan(rom, [(e[0], e[0] + e[2]) for e in a])
        return a
    if platform == 'gba' and bytes(rom[0xAC:0xB0]) in _OS_CODES:
        return os_scan(rom)
    return ub_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'ubrn':
        return rn_dec(bytes(rom), e[0])
    if e[3] == 'ubos':
        return os_unpack(rom, e)
    if e[3] == 'ublr':
        sz = e[2] - 4
        m = e[4] or {}
        if 'slot' in m:
            sz = struct.unpack_from('<I', rom, m['slot'] + 4)[0]
        d = rr_dec(rom, e[0] + 4, sz)
        return (d, max(sz + 4, e[2])) if d else None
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
    if kind == 'ublr':
        return _RR_MAGIC + rr_enc(data)
    if kind == 'ubrn':
        return rn_pack(data)
    if kind == 'ubos':
        z = compress(data, True)        # гра розпаковує прямо у VRAM (SWI 12): без повторів із відстані 1
        z = z + bytes(-len(z) % 4)
        return struct.pack('<HBB', len(data) // 32, 1, 0) + z
    if kind == 'ubhl':
        return ph_compress(data, (meta or {}).get('room'), (meta or {}).get('vs', False))
    return compress(data, True)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'ubrn':
        x = rn_dec(bytes(rom), off)
        return (len(x[0]), x[1]) if x else None
    if kind in ('ublr', 'ubos'):
        return None
    if kind == 'ubhl':
        x = ph_dec(rom, off)
        return (len(x[0]), x[1]) if x else None
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'ubrn': RNFmt, 'ubhl': UBFmt, 'ublz': UBFmt, 'ublr': RRFmt, 'ubos': OSFmt}
