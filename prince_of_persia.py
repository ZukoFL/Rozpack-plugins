# -*- coding: utf-8 -*-
"""Плагін Rozpack. Prince of Persia (GB, GBC): тайли з повтором рядків і RLE рівнів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Prince of Persia (GB, GBC, SNES)'
PLATFORMS = ('gb', 'snes')
ORDER = 83
FORMATS = {'poptl': 'PoP: тайли (повтор рядків)', 'poplv': 'PoP: RLE рівнів',
           'ppsp': 'PoP SNES: спрайти (маски рядків)', 'pplv': 'PoP SNES: тайли рівнів (команди)'}


# =====================================================================
#  Тайли: [маркер][кількість тайлів, 0 = 256][ніббли: довжина кожного тайла в байтах, 0 = 16]
#  [тайли]. Тайл: перший рядок — 2 байти; далі для кожного з 7 рядків або маркер (повторити
#  попередній рядок), або 2 нові байти. Ніббли дають грі змогу перейти одразу до потрібного тайла
#  (кадри спрайтів).
#  Рівні: [n][пари: байт серії, байт-замінник]×n [u16 розмір][потік]. Байт серії — серія цього
#  байта, довжина − 1 у нібблах (старший першим, 15 — продовжити), байти нібблів ідуть у потоці
#  там, де вони потрібні; байт-замінник дає байт серії одним байтом; решта — як є.
#  Адреси блоків — у таблицях без банку і в коді, вільного місця в банках немає: вставка лише на
#  місце оригіналу.
# =====================================================================
def poptl_decode(r, p, strict=True):
    """(дані, кінець) або None."""
    try:
        c = r[p]
        nt = r[p + 1] or 256
        nib = p + 2
        q = nib + (nt + 1) // 2
        out = bytearray()
        for t in range(nt):
            nb = r[nib + t // 2]
            nb = (nb >> 4 if t % 2 == 0 else nb & 15) or 16
            s = q
            a0, a1 = r[q], r[q + 1]
            q += 2
            out += bytes((a0, a1))
            for _ in range(7):
                v = r[q]
                q += 1
                if v != c:
                    a0, a1 = v, r[q]
                    q += 1
                out += bytes((a0, a1))
            if strict and q - s != nb:
                return None
        return bytes(out), q
    except IndexError:
        return None


def poptl_encode(data):
    d = bytes(data)
    if len(d) % 16:
        d += bytes(16 - len(d) % 16)
    nt = len(d) // 16
    if not 1 <= nt <= 256:
        raise ValueError('Блок тайлів має містити від 1 до 256 тайлів.')
    used = set()
    for t in range(nt):
        rows = [d[t * 16 + 2 * i:t * 16 + 2 * i + 2] for i in range(8)]
        for i in range(1, 8):
            if rows[i] != rows[i - 1]:
                used.add(rows[i][0])
    free = [v for v in range(256) if v not in used]
    if not free:
        raise ValueError('Немає вільного байта-маркера: у тайлах трапляються всі 256 значень.')
    c = free[0]
    nibs = bytearray((nt + 1) // 2)
    body = bytearray()
    for t in range(nt):
        rows = [d[t * 16 + 2 * i:t * 16 + 2 * i + 2] for i in range(8)]
        s = len(body)
        body += rows[0]
        for i in range(1, 8):
            body += bytes((c,)) if rows[i] == rows[i - 1] else rows[i]
        n = (len(body) - s) & 15
        nibs[t // 2] |= n << 4 if t % 2 == 0 else n
    return bytes((c, nt & 0xFF)) + bytes(nibs) + bytes(body)


def poplv_decode(r, p, maxn=0x2000):
    try:
        q = p
        n = r[q]
        q += 1
        fl = [0] * 256
        mp = list(range(256))
        for _ in range(n):
            a, b = r[q], r[q + 1]
            q += 2
            fl[a] += 1
            mp[b] = a
        size = r[q] | r[q + 1] << 8
        q += 2
        if not size or size > maxn:
            return None
        out = bytearray()
        tog = nb = 0
        while len(out) < size:
            c = r[q]
            q += 1
            if fl[c]:
                L = 0
                while True:
                    if not tog:
                        nb = r[q]
                        q += 1
                        v = nb >> 4
                    else:
                        v = nb & 15
                    tog ^= 1
                    L += v
                    if v != 15:
                        break
                L += 1
                out += bytes((c,)) * ((L & 0xFF or 256) + (L >> 8 << 8))
            else:
                out.append(mp[c])
            if len(out) > size:
                return None
        return bytes(out), q
    except IndexError:
        return None


def poplv_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних рівня: 1–65535 байтів.')
    runs = []
    i = 0
    while i < n:
        j = i
        while j < n and d[j] == d[i]:
            j += 1
        runs.append((d[i], j - i))
        i = j

    def nibs(L):                  # кількість нібблів довжини
        return (L - 1) // 15 + 1

    def tok(L):                   # серія токенами (по ≤255), у половинках байта
        c = 0
        while L:
            m = min(L, 255)
            c += 2 + nibs(m)
            L -= m
        return c

    byv = {}
    for v, L in runs:
        byv.setdefault(v, []).append(L)
    present = set(d)
    escapes = [v for v in range(256) if v not in present]
    plan = []
    for v, Ls in byv.items():
        plain = 2 * sum(Ls)
        noesc = 4 + sum(tok(L) for L in Ls)
        esc = 4 + sum(min(tok(L), 2 * L) for L in Ls)
        plan.append((plain - esc, v, plain, noesc, esc))
    plan.sort(reverse=True)
    fl = {}
    for _g, v, plain, noesc, esc in plan:
        if escapes and esc < min(plain, noesc):
            fl[v] = escapes.pop(0)
        elif noesc < plain:
            fl[v] = v
    out = bytearray((len(fl),))
    for v, e in fl.items():
        out += bytes((v, e))
    out += struct.pack('<H', n)
    tog = 0
    npos = 0

    def put_len(L):
        nonlocal tog, npos
        k = L - 1
        parts = [15] * (k // 15) + [k % 15]
        for v in parts:
            if not tog:
                npos = len(out)
                out.append(v << 4)
            else:
                out[npos] |= v
            tog ^= 1

    for v, L in runs:
        if v in fl:
            if fl[v] != v and 2 * L <= tok(L):
                out += bytes((fl[v],)) * L          # байт-замінник: байт серії одним байтом
                continue
            while L:
                m = min(L, 255)                  # довжина, кратна 256, у грі дає хибну серію
                out.append(v)
                put_len(m)
                L -= m
        else:
            out += bytes((v,)) * L
    return bytes(out)


# ---------------------------------------------------------------------
#  Пошук
# ---------------------------------------------------------------------
_SPR_TABLES = _re.compile(rb'\x3e(.)\xea\x00\x20\x21(..)\xfa\x00\xc1\xfe\x11\x20\x03\x21(..)\x19\x2a\xea', _re.S)
_LV_TABLE = _re.compile(rb'\x3e(.)\xea\x00\x20\x21(..)\xfa.\xc1\xcb\x27\x85\x6f\x30\x01\x24\x2a\x5f\x7e\x57\xcd(..)', _re.S)
_LV_SIG = bytes.fromhex('e52100ceaf4f220d20fc2100cf')
_BANK_SET = _re.compile(rb'\x3e(.)\xea\x00\x20', _re.S)
_CODE_REF_LV = _re.compile(rb'\x3e(.)\xea\x00\x20\x11(..)(?:..)?(?:...)?\xcd(..)', _re.S)


def _tl_ok(r, p, nb):
    x = poptl_decode(r, p)
    if not x or (x[1] - 1) // 0x4000 != p // 0x4000 or p // 0x4000 >= nb:
        return None
    return x


def _nz(r, p):
    nt = r[p + 1] or 256
    nib = r[p + 2:p + 2 + (nt + 1) // 2]
    return sum(1 for t in range(nt) if (nib[t // 2] >> 4 if t % 2 == 0 else nib[t // 2] & 15))


def pop_scan(rom):
    r = bytes(rom)
    lvf = r.find(_LV_SIG)
    if lvf < 0 or lvf >= 0x4000:
        return []
    # банки з даними: до першого суцільного FF
    nb = len(r) // 0x4000
    for b in range(1, nb):
        if r[b * 0x4000:(b + 1) * 0x4000].count(0xFF) == 0x4000:
            nb = b
            break
    res = []
    # --- рівні ---
    lv = {}
    for m in _LV_TABLE.finditer(r):
        if m.start() >= 0x4000 or (m.group(3)[0] | m.group(3)[1] << 8) != lvf:
            continue
        bk = m.group(1)[0]
        t = bk * 0x4000 + (m.group(2)[0] | m.group(2)[1] << 8) - 0x4000
        for i in range(64):
            v = r[t + 2 * i] | r[t + 2 * i + 1] << 8
            if not 0x4000 <= v < 0x8000:
                break
            o = bk * 0x4000 + v - 0x4000
            x = poplv_decode(r, o)
            if not x:
                break
            lv[o] = (len(x[0]), x[1] - o)
    for m in _CODE_REF_LV.finditer(r):
        if m.start() >= 0x4000 or (m.group(3)[0] | m.group(3)[1] << 8) != lvf:
            continue
        bk = m.group(1)[0]
        v = m.group(2)[0] | m.group(2)[1] << 8
        if 0x4000 <= v < 0x8000 and 0 < bk < nb:
            o = bk * 0x4000 + v - 0x4000
            x = poplv_decode(r, o)
            if x:
                lv[o] = (len(x[0]), x[1] - o)
    for o, (n, cl) in lv.items():
        res.append([o, n, cl, 'poplv', {'n': n}])
    # --- тайли ---
    cand = {}
    for p in range(0x4000, nb * 0x4000 - 2):
        if r[p + 1]:
            x = _tl_ok(r, p, nb)
            if x:
                cand[p] = x[1] - p
    refd = set()
    vals = set()
    for m in _SPR_TABLES.finditer(r):
        if m.start() >= 0x4000:
            continue
        bk = m.group(1)[0]
        t1 = bk * 0x4000 + (m.group(2)[0] | m.group(2)[1] << 8) - 0x4000
        t2 = bk * 0x4000 + (m.group(3)[0] | m.group(3)[1] << 8) - 0x4000
        if not 0 < t2 - t1 <= 0x400:
            continue
        for t in range(t1, t2 + (t2 - t1), 2):
            v = r[t] | r[t + 1] << 8
            if 0x4000 <= v < 0x8000:
                vals.add(v)
    for v in vals:
        bs = [b * 0x4000 + v - 0x4000 for b in range(1, nb) if b * 0x4000 + v - 0x4000 in cand]
        strong = [o for o in bs if r[o + 1] != 1 and _nz(r, o) >= 2]
        pick = strong if len(strong) == 1 else (bs if len(bs) == 1 else [])
        refd.update(pick)
    # код у банку 0: після LD A,банк / LD [$2000],A — адреси LD HL/DE/BC до виклику розпаковувача
    for m in _BANK_SET.finditer(r, 0, 0x4000):
        bk = m.group(1)[0]
        if not 0 < bk < nb:
            continue
        a = m.end()
        z = r.find(b'\xea\x00\x20', a, a + 0x60)          # до наступного перемикання банку
        z = z if z > 0 else a + 0x60
        last = r.rfind(b'\xcd\xc1\x1f', a, z)
        if last < 0:
            continue
        for k in range(a, last):
            if r[k] in (0x01, 0x11, 0x21):
                v = r[k + 1] | r[k + 2] << 8
                o = bk * 0x4000 + v - 0x4000
                if 0x4000 <= v < 0x8000 and o in cand:
                    refd.add(o)
    keep = []
    for p, cl in cand.items():
        nt = r[p + 1] or 256
        if p in refd:
            keep.append((0, -nt, p))
        elif nt >= 8 and _nz(r, p) >= 2:
            keep.append((1, -nt, p))
    taken = []
    lv_spans = [(o, o + cl) for o, (n, cl) in lv.items()]
    for _pri, _n, p in sorted(keep):
        a, b = p, p + cand[p]
        if any(a < y and x < b for x, y in taken + lv_spans):
            continue
        taken.append((a, b))
        res.append([p, (r[p + 1] or 256) * 16, cand[p], 'poptl', {'n': (r[p + 1] or 256) * 16}])
    res.sort(key=lambda e: e[0])
    return res


class PopFmt(Fmt):
    """Розмір даних фіксований: гра копіює стільки, скільки було."""
    WARN_BIGGER = True

    def in_place_err(self, dlg):
        return 'його адреса записана в таблицях без номера банку і в коді гри, а вільного місця в банках немає.'


# =====================================================================
#  Prince of Persia (SNES, LoROM)
#  1) 'ppsp' — кадри спрайтів (таблиця 3-байтних адрес у банку $0F):
#     [u16 атрибут][байт: висота·16 + ширина в клітинках 16×16] + на кожну клітинку два байти
#     масок площин (рядки тайлів 0–1 і 2–3, по 4 площини на тайл, молодшим бітом уперед);
#     площина з бітом 0 — нулі, інакше код: 00 — 8 байтів як є; FF — маска + одне значення
#     для рядків з бітом 0; решта — маска нульових рядків (біт 1) + ненульові байти.
#     Розпаковані дані — клітинки по 128 байтів (4 тайли 4bpp: лівий верхній, правий верхній,
#     лівий нижній, правий нижній).
#  2) 'pplv' — графіка рівнів (таблиця ресурсів у банку $04): спершу RLE списків і описи
#     метатайлів, далі [u16 кількість тайлів], RLE списку і команди тайлів (2bpp по 16 байтів
#     або 4bpp по 32 байти). Редагуються лише тайли; решта ресурсу зберігається як є.
# =====================================================================
_PS_FRAME = _re.compile(rb'\x20(..)\x9b\xb9\x00\x00\xc8\xc8\x85\x54\xc9\x00\x00\xf0', _re.S)
_PS_LEVEL = _re.compile(rb'\x20(..)\x86\x40\xe2\x20\x8b\x68\x85\x42', _re.S)
_PS_TAB = _re.compile(rb'\x0a\x18\x65\x54\x18\x69\x00\x80\x85\x54\xe2\x20\xa9(.)\x85\x56', _re.S)
_PS_FILL = (0, 0x55, 0xAA, 0xFF)


def _ps_f2s(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def _ps_s(off):
    return (off >> 15) << 16 | 0x8000 | (off & 0x7FFF)


def ps_plane(r, q):
    c = r[q]
    q += 1
    if c == 0:
        return bytes(r[q:q + 8]), q + 8
    out = bytearray(8)
    if c == 0xFF:
        m, v = r[q], r[q + 1]
        for i in range(8):
            out[i] = 0 if m >> i & 1 else v
        return bytes(out), q + 2
    for i in range(8):
        if not c >> i & 1:
            out[i] = r[q]
            q += 1
    return bytes(out), q


def ps_frame_decode(r, o):
    try:
        if (r[o] | r[o + 1] << 8) in (0, 0x000C):    # 0 — порожній кадр, $000C — кадр іншого виду
            return None
        hw = r[o + 2]
        w, h = hw & 15, hw >> 4
        if not w or not h:
            return None
        q = o + 3
        out = bytearray()
        for _ in range(w * h):
            cb = bytearray(128)
            for half in range(2):
                m = r[q]
                q += 1
                for b in range(8):
                    if m >> b & 1:
                        t = half * 2 + (b >> 2)
                        pl = b & 3
                        base = t * 32 + (pl >> 1) * 16 + (pl & 1)
                        v, q = ps_plane(r, q)
                        if len(v) != 8:
                            return None
                        cb[base:base + 16:2] = v
            out += cb
        if (o & 0x7FFF) + (q - o) > 0x8000:
            return None
        return bytes(out), q - o
    except IndexError:
        return None


def _ps_plane_enc(v):
    """Найкоротший код площини (8 байтів) або None, якщо вона нульова."""
    if not any(v):
        return None
    zm = 0
    nz = bytearray()
    for i, b in enumerate(v):
        if b:
            nz.append(b)
        else:
            zm |= 1 << i
    best = b'\x00' + bytes(v)
    if zm and len(nz) + 1 < len(best):
        best = bytes((zm,)) + bytes(nz)
    if len(set(nz)) == 1 and 3 < len(best):
        best = bytes((0xFF, zm, nz[0]))
    return best


def ps_frame_encode(data, attr, hw):
    d = bytes(data)
    w, h = hw & 15, hw >> 4
    if len(d) != w * h * 128:
        raise ValueError('Розмір даних має бути %d байтів (%d×%d клітинок 16×16).' % (w * h * 128, w, h))
    out = bytearray(struct.pack('<H', attr)) + bytes((hw,))
    for c in range(w * h):
        cb = d[c * 128:(c + 1) * 128]
        for half in range(2):
            m = 0
            body = bytearray()
            for b in range(8):
                t = half * 2 + (b >> 2)
                pl = b & 3
                base = t * 32 + (pl >> 1) * 16 + (pl & 1)
                code = _ps_plane_enc(cb[base:base + 16:2])
                if code is not None:
                    m |= 1 << b
                    body += code
            out.append(m)
            out += body
    return bytes(out)


class _PSS:
    __slots__ = ('r', 'q')

    def __init__(self, r, q):
        self.r = r
        self.q = q

    def b(self):
        v = self.r[self.q]
        self.q += 1
        return v

    def w(self):
        v = self.r[self.q] | self.r[self.q + 1] << 8
        self.q += 2
        return v


def _ps_rle(s, n, nine):
    out = []
    while len(out) < n:
        w = s.w()
        hi = w >> 8
        if not hi & 0xC0:
            out.append(w)
            continue
        if nine:
            v = w & 0x1FF
            c = ((hi & 0x7F) >> 1 or 0x40) if hi & 0x80 else ((hi & 0x3F) >> 1 or 0x20)
        else:
            v = w & 0xFF
            c = ((hi & 0x7F) or 0x80) if hi & 0x80 else ((hi & 0x3F) or 0x40)
        if hi & 0x80:
            out += [(v + i) & 0xFFFF for i in range(c)]
        else:
            out += [v] * c
    return out


def _ps_meta(s, lst, big):
    cnt = 0
    n = 0x30 if big else 0x18
    for e in lst:
        if e != cnt:
            continue
        cnt += 1
        k = 0
        while k < n:
            b = s.b()
            t = b & 0xE0
            if t in (0x20, 0x60):
                c = (s.b() & 0x3F) if big else (b & 0x1F)
                s.w()
                if not c:
                    raise ValueError
                k += c
            elif t == 0xA0 or (big and t == 0xE0):
                k += 1
            else:
                s.b()
                k += 1


def ps_tiles2(s, n):
    buf = bytearray(0x10000)
    p = 0x4000

    def mplane(X, Y):
        acc = 0
        for _ in range(Y):
            m = s.b()
            acc |= m
            v = s.b()
            for i in range(8):
                if m >> i & 1:
                    buf[X + 2 * i] = v
        for i in range(8):
            if not acc >> i & 1:
                buf[X + 2 * i] = s.b()

    def mword(X, Y):
        acc = 0
        for _ in range(Y):
            m = s.b()
            acc |= m
            w = s.w()
            for i in range(8):
                if m >> i & 1:
                    buf[X + 2 * i] = w & 0xFF
                    buf[X + 2 * i + 1] = w >> 8
        for i in range(8):
            if not acc >> i & 1:
                w = s.w()
                buf[X + 2 * i] = w & 0xFF
                buf[X + 2 * i + 1] = w >> 8

    def rplane(X):
        for i in range(8):
            buf[X + 2 * i] = s.b()
    for _ in range(n):
        op = s.b()
        X = p
        if op == 0:
            for i in range(8):
                w = s.w()
                buf[p + 2 * i] = w & 0xFF
                buf[p + 2 * i + 1] = w >> 8
        elif op == 1:
            buf[p:p + 16] = bytes((s.b(),)) * 16
        elif op == 2:
            w = s.w()
            buf[p:p + 16] = bytes((w & 0xFF, w >> 8)) * 8
        elif op == 3:
            for i in range(8):
                v = s.b()
                buf[p + 2 * i] = buf[p + 2 * i + 1] = v
        elif op in (4, 5):
            mplane(X, op - 3)
            for i in range(8):
                buf[X + 2 * i + 1] = buf[X + 2 * i]
        elif 6 <= op <= 9:
            mword(X, op - 5)
        elif op == 10:
            rplane(X)
            mplane(X + 1, 2)
        elif op == 11:
            mplane(X, 1)
            mplane(X + 1, 2)
        elif op == 12:
            mplane(X, 2)
            rplane(X + 1)
        elif op == 13:
            mplane(X, 2)
            mplane(X + 1, 1)
        elif op == 14:
            mplane(X, 2)
            mplane(X + 1, 2)
        elif 16 <= op <= 19:
            f = _PS_FILL[op - 16]
            m = s.w()
            for i in range(16):
                buf[p + i] = f if m >> i & 1 else s.b()
        elif op == 20:
            src = 0x4000 + ((s.w() << 4) & 0xFFFF)
            m = s.b()
            for i in range(8):
                if m >> i & 1:
                    buf[p + 2 * i] = buf[(src + 2 * i) & 0xFFFF]
                    buf[p + 2 * i + 1] = buf[(src + 2 * i + 1) & 0xFFFF]
                else:
                    buf[p + 2 * i] = s.b()
                    buf[p + 2 * i + 1] = s.b()
        else:
            raise ValueError    # 15 у грі нічого не пише — у даних її немає
        p += 16
        if p > 0xFFF0:
            raise ValueError
    return bytes(buf[0x4000:p])


def ps_tiles4(s, n):
    buf = bytearray(0x10000)
    p = 0x4000
    PL = (0, 1, 16, 17)

    def rw(X, i, a, b):
        buf[X + 2 * i] = a & 0xFF
        buf[X + 2 * i + 1] = a >> 8
        buf[X + 16 + 2 * i] = b & 0xFF
        buf[X + 17 + 2 * i] = b >> 8
    for _ in range(n):
        op = s.b()
        X = p
        if op == 0:
            for i in range(16):
                w = s.w()
                buf[p + 2 * i] = w & 0xFF
                buf[p + 2 * i + 1] = w >> 8
        elif op == 1:
            buf[p:p + 32] = bytes((s.b(),)) * 32
        elif op == 2:
            for h in (0, 16):
                w = s.w()
                buf[p + h:p + h + 16] = bytes((w & 0xFF, w >> 8)) * 8
        elif 3 <= op <= 6:
            acc = 0
            for _ in range(op - 2):
                m = s.b()
                acc |= m
                a = s.w()
                b = s.w()
                for i in range(8):
                    if m >> i & 1:
                        rw(X, i, a, b)
            for i in range(8):
                if not acc >> i & 1:
                    a = s.w()
                    b = s.w()
                    rw(X, i, a, b)
        elif op == 7:
            m = s.b()
            for i in range(8):
                for k, o in enumerate(PL):
                    buf[X + 2 * i + o] = 0xFF if m >> k & 1 else 0
        elif op == 8:
            m = s.b()
            for i in range(8):
                if m >> i & 1:
                    c = s.b()
                    for o in PL:
                        buf[X + 2 * i + o] = _PS_FILL[c & 3]
                        c >>= 2
                else:
                    a = s.w()
                    b = s.w()
                    rw(X, i, a, b)
        elif 9 <= op <= 23:
            v = op - 8
            for k, o in enumerate(PL):
                if not v >> k & 1:
                    for i in range(8):
                        buf[X + o + 2 * i] = s.b()
                else:
                    val = s.b()
                    m = s.b()
                    for i in range(8):
                        buf[X + o + 2 * i] = val if m >> i & 1 else s.b()
        elif op in (24, 25):
            idx = s.b() if op == 24 else s.w()
            src = (0x4000 + (idx << 5)) & 0xFFFF
            m = s.b()
            for i in range(8):
                for o in PL:
                    buf[X + 2 * i + o] = buf[(src + 2 * i + o) & 0xFFFF] if m >> i & 1 else s.b()
        else:
            raise ValueError
        p += 32
        if p > 0xFFE0:
            raise ValueError
    return bytes(buf[0x4000:p])


def _ps_pre_count(r, o, var):
    """Позиція й значення кількості тайлів (після RLE списку й метатайлів)."""
    s = _PSS(r, o)
    s.w()
    lst = _ps_rle(s, 0x100, False)
    _ps_meta(s, lst, var == 3)
    return s


def ps_level_parse(r, o, var):
    """var: 1 — 2bpp, 2 — 4bpp, 3 — 4bpp з великими метатайлами і додатковою частиною."""
    try:
        s = _ps_pre_count(r, o, var)
        n = s.w()
        if not 0 < n <= 0x600:
            return None
        _ps_rle(s, 0x200 if var == 1 else 0x100, var == 1)
        ts = s.q
        data = ps_tiles2(s, n) if var == 1 else ps_tiles4(s, n)
        te = s.q
        if var == 3:
            for _ in range(n):
                op = s.b()
                if op == 0:
                    s.q += 8
                elif op > 2:
                    return None
        return dict(n=n, ts=ts, te=te, end=s.q, data=data)
    except (IndexError, ValueError):
        return None


# --- кодування тайлів рівнів ------------------------------------------------
def _ps_masks(vals, Y):
    """Y найчастіших значень → [(маска, значення)] і маска покритих рядків."""
    cnt = {}
    for v in vals:
        cnt[v] = cnt.get(v, 0) + 1
    top = sorted(cnt.items(), key=lambda x: -x[1])[:Y]
    res = []
    cov = 0
    for v, c in top:
        m = 0
        for i, x in enumerate(vals):
            if x == v:
                m |= 1 << i
        res.append((m, v))
        cov |= m
    while len(res) < Y:
        res.append((0, res[0][1] if res else vals[0]))
    return res, cov


def _ps_mplane_enc(vals, Y):
    res, cov = _ps_masks(vals, Y)
    out = bytearray()
    for m, v in res:
        out += bytes((m, v))
    for i in range(8):
        if not cov >> i & 1:
            out.append(vals[i])
    return bytes(out)


def _ps_refs(tiles, rowf):
    """Для кожного тайла — найкращий попередній тайл (індекс, маска рядків, що збігаються)."""
    idx = [dict() for _ in range(8)]
    res = []
    for k, t in enumerate(tiles):
        rows = rowf(t)
        score = {}
        for i in range(8):
            for j in idx[i].get(rows[i], ()):
                score[j] = score.get(j, 0) | 1 << i
        best = None
        for j, m in score.items():
            c = bin(m).count('1')
            if best is None or c > best[2] or (c == best[2] and j < best[0]):
                best = (j, m, c)
        res.append(best)
        for i in range(8):
            idx[i].setdefault(rows[i], []).append(k)
    return res


def ps_tiles2_encode(data):
    d = bytes(data)
    tiles = [d[i:i + 16] for i in range(0, len(d), 16)]
    refs = _ps_refs(tiles, lambda t: [t[2 * i:2 * i + 2] for i in range(8)])
    out = bytearray()
    for k, t in enumerate(tiles):
        p0 = [t[2 * i] for i in range(8)]
        p1 = [t[2 * i + 1] for i in range(8)]
        rows = [t[2 * i] | t[2 * i + 1] << 8 for i in range(8)]
        cand = [b'\x00' + t]
        if len(set(t)) == 1:
            cand.append(bytes((1, t[0])))
        if len(set(rows)) == 1:
            cand.append(b'\x02' + t[:2])
        if p0 == p1:
            cand.append(b'\x03' + bytes(p0))
            for Y in (1, 2):
                cand.append(bytes((3 + Y,)) + _ps_mplane_enc(p0, Y))
        for Y in (1, 2, 3, 4):
            res, cov = _ps_masks(rows, Y)
            body = bytearray()
            for m, v in res:
                body.append(m)
                body += struct.pack('<H', v)
            for i in range(8):
                if not cov >> i & 1:
                    body += struct.pack('<H', rows[i])
            cand.append(bytes((5 + Y,)) + bytes(body))
        cand.append(b'\x0a' + bytes(p0) + _ps_mplane_enc(p1, 2))
        cand.append(b'\x0b' + _ps_mplane_enc(p0, 1) + _ps_mplane_enc(p1, 2))
        cand.append(b'\x0c' + _ps_mplane_enc(p0, 2) + bytes(p1))
        cand.append(b'\x0d' + _ps_mplane_enc(p0, 2) + _ps_mplane_enc(p1, 1))
        cand.append(b'\x0e' + _ps_mplane_enc(p0, 2) + _ps_mplane_enc(p1, 2))
        for fi, f in enumerate(_PS_FILL):
            m = 0
            lit = bytearray()
            for i, b in enumerate(t):
                if b == f:
                    m |= 1 << i
                else:
                    lit.append(b)
            if m:
                cand.append(bytes((16 + fi,)) + struct.pack('<H', m) + bytes(lit))
        rf = refs[k]
        if rf:
            j, m, _ = rf
            body = bytearray(struct.pack('<H', j)) + bytes((m,))
            for i in range(8):
                if not m >> i & 1:
                    body += t[2 * i:2 * i + 2]
            cand.append(b'\x14' + bytes(body))
        out += min(cand, key=len)
    return bytes(out)


def ps_tiles4_encode(data):
    d = bytes(data)
    tiles = [d[i:i + 32] for i in range(0, len(d), 32)]
    PL = (0, 1, 16, 17)

    def rowf(t):
        return [bytes((t[2 * i], t[2 * i + 1], t[16 + 2 * i], t[17 + 2 * i])) for i in range(8)]
    refs = _ps_refs(tiles, rowf)
    out = bytearray()
    for k, t in enumerate(tiles):
        rows = rowf(t)
        pairs = [(t[2 * i] | t[2 * i + 1] << 8, t[16 + 2 * i] | t[17 + 2 * i] << 8) for i in range(8)]
        cand = [b'\x00' + t]
        if len(set(t)) == 1:
            cand.append(bytes((1, t[0])))
        if len(set(pairs)) == 1:
            cand.append(b'\x02' + t[:2] + t[16:18])
        for Y in (1, 2, 3, 4):
            res, cov = _ps_masks(pairs, Y)
            body = bytearray()
            for m, v in res:
                body.append(m)
                body += struct.pack('<HH', *v)
            for i in range(8):
                if not cov >> i & 1:
                    body += struct.pack('<HH', *pairs[i])
            cand.append(bytes((2 + Y,)) + bytes(body))
        planes = [[t[o + 2 * i] for i in range(8)] for o in PL]
        if all(len(set(pl)) == 1 and pl[0] in (0, 0xFF) for pl in planes):
            m = sum(1 << kk for kk, pl in enumerate(planes) if pl[0] == 0xFF)
            cand.append(bytes((7, m)))
        m8 = 0
        body = bytearray()
        for i in range(8):
            if all(b in _PS_FILL for b in rows[i]):
                m8 |= 1 << i
                c = 0
                for kk, b in enumerate(rows[i]):
                    c |= _PS_FILL.index(b) << 2 * kk
                body.append(c)
            else:
                body += struct.pack('<HH', *pairs[i])
        if m8:
            cand.append(bytes((8, m8)) + bytes(body))
        v = 0
        body = bytearray()
        for kk, pl in enumerate(planes):
            enc = _ps_mplane_enc(pl, 1)
            enc = enc[1:2] + enc[0:1] + enc[2:]       # тут спершу значення, потім маска
            if len(enc) < 8:
                v |= 1 << kk
                body += enc
            else:
                body += bytes(pl)
        if v:
            cand.append(bytes((8 + v,)) + bytes(body))
        rf = refs[k]
        if rf:
            j, m, _ = rf
            lit = bytearray()
            for i in range(8):
                if not m >> i & 1:
                    lit += rows[i]
            if j < 256:
                cand.append(bytes((24, j, m)) + bytes(lit))
            cand.append(b'\x19' + struct.pack('<H', j) + bytes((m,)) + bytes(lit))
        out += min(cand, key=len)
    return bytes(out)


def _ps_tab(b, m):
    a = m.group(1)[0] | m.group(1)[1] << 8
    t = _PS_TAB.search(b, a & 0x7FFF, (a & 0x7FFF) + 48)
    return t.group(1)[0] if t else None


def ps_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    res = []
    mf = _PS_FRAME.search(b, 0, 0x10000)
    ml = _PS_LEVEL.search(b, 0, 0x10000)
    if mf:
        bank = _ps_tab(b, mf)
        if bank is not None:
            t = _ps_f2s(bank << 16 | 0x8000)
            ptrs = {}
            for k in range(4096):
                p = t + 3 * k
                if p + 3 > len(b):
                    break
                a = b[p] | b[p + 1] << 8 | b[p + 2] << 16
                if not a & 0x8000 or _ps_f2s(a) >= len(b):
                    break
                ptrs.setdefault(_ps_f2s(a), []).append(hdr + p)
            starts = sorted(ptrs)
            for i, o in enumerate(starts):
                nx = starts[i + 1] if i + 1 < len(starts) else len(b)
                x = ps_frame_decode(b, o)
                if not x or o + x[1] > nx:
                    continue
                res.append([hdr + o, len(x[0]), x[1], 'ppsp',
                            {'refs': tuple(ptrs[o]), 'attr': b[o] | b[o + 1] << 8, 'hw': b[o + 2]}])
    if ml:
        bank = _ps_tab(b, ml)
        if bank is not None:
            t = _ps_f2s(bank << 16 | 0x8000)
            ents = []
            for k in range(256):
                p = t + 3 * k
                a = b[p] | b[p + 1] << 8 | b[p + 2] << 16
                if not a & 0x8000 or _ps_f2s(a) >= len(b):
                    break
                ents.append((_ps_f2s(a), hdr + p))
            starts = sorted(set(o for o, _ in ents))
            done = set()
            for o in starts:
                k = starts.index(o)
                nx = starts[k + 1] if k + 1 < len(starts) else None
                for var in (1, 2, 3):
                    x = ps_level_parse(b, o, var)
                    if x and (nx is None or x['end'] == nx or
                              (x['end'] < nx and b[x['end']:nx].count(0xFF) == nx - x['end'])):
                        res.append([hdr + o, len(x['data']), x['end'] - o, 'pplv',
                                    {'refs': tuple(pp for oo, pp in ents if oo == o), 'var': var,
                                     'pre': bytes(b[o:x['ts']]), 'post': bytes(b[x['te']:x['end']])}])
                        break
    res.sort()
    return res


def ps_unpack(rom, e):
    if e[3] == 'ppsp':
        return ps_frame_decode(rom, e[0])
    x = ps_level_parse(rom, e[0], e[4]['var'])
    return (x['data'], x['end'] - e[0]) if x else None


def ps_pack(data, kind, meta):
    if kind == 'ppsp':
        return ps_frame_encode(data, meta['attr'], meta['hw'])
    var = meta['var']
    ts = 16 if var == 1 else 32
    pre = bytes(meta['pre'])
    s = _ps_pre_count(pre + bytes(4), 0, var)
    n = pre[s.q] | pre[s.q + 1] << 8
    if len(data) != n * ts:
        raise ValueError('Розмір даних має бути %d байтів (%d тайлів), бо кількість тайлів '
                         'записана в інших частинах ресурсу.' % (n * ts, n))
    body = ps_tiles2_encode(data) if var == 1 else ps_tiles4_encode(data)
    return pre + body + bytes(meta['post'])


class PopSnesFmt(Fmt):
    """PoP SNES: адреса блоку в таблиці — блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def bank_size(self, dlg):
        # кадр спрайта гра читає в межах одного банку (16-бітний індекс); ресурси рівнів — ні
        return 0x8000 if dlg.entry[3] == 'ppsp' else 0

    def repoint(self, app, entry, target, ptrs):
        a = _ps_s(target - snes_copier_header(app.rom))
        n = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16))
                n += 1
        if target != entry[0] and n == len(entry[4]['refs']):
            # старий блок більше ніхто не читає — затираємо, щоб сканер не показував його вдруге
            app.rom[entry[0]:entry[0] + entry[2]] = b'\xff' * entry[2]
        return n

    def reprobe(self, app, e):
        x = ps_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ps_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'snes':
        b = bytes(rom)
        return _PS_FRAME.search(b, 0, 0x10000) is not None or _PS_LEVEL.search(b, 0, 0x10000) is not None
    return platform == 'gb' and 0 <= bytes(rom).find(_LV_SIG) < 0x4000


def scan_tables(rom, platform):
    if platform == 'snes':
        return ps_scan(rom)
    return pop_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] in ('ppsp', 'pplv'):
        return ps_unpack(rom, e)
    r = poptl_decode(rom, e[0], False) if e[3] == 'poptl' else poplv_decode(rom, e[0], 0xFFFF)
    return (r[0], r[1] - e[0]) if r else None


def pack(data, kind, meta):
    if kind in ('ppsp', 'pplv'):
        return ps_pack(data, kind, meta)
    d = bytes(data)
    n = meta.get('n') if isinstance(meta, dict) else None
    if n:
        d = d[:n] + bytes(max(0, n - len(d)))
    if not d:
        raise ValueError('Порожні дані.')
    return poptl_encode(d) if kind == 'poptl' else poplv_encode(d)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('ppsp', 'pplv'):
        return None
    r = poptl_decode(rom, off, True) if kind == 'poptl' else poplv_decode(rom, off, max_size)
    return (len(r[0]), r[1] - off) if r else None


BEHAVIORS = {'poptl': PopFmt, 'poplv': PopFmt, 'ppsp': PopSnesFmt, 'pplv': PopSnesFmt}
