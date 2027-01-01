# -*- coding: utf-8 -*-
"""Плагін Rozpack. Iguana Entertainment (SNES): зворотний бітовий LZ (Aero the Acro-Bat 1 і 2).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Iguana Entertainment (SNES): Aero the Acro-Bat 1 і 2, Zero the Kamikaze Squirrel, Side Pocket'
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'igbl': 'Iguana: зворотний бітовий LZ (лише заміна на місці)'}

# =====================================================================
#  Блок: [u16 L] … [байт бітів][u8 к-сть дійсних бітів у ньому][u16 розмір розпакованого] — останні
#  4 байти лежать з +L−2. Потік читається з кінця назад (від +L−3 до +2), біти — від старшого,
#  розпаковане пишеться теж з кінця. Байти бітів беруться по потребі, «сирі» байти вставок — зі
#  спільного потоку (ідуть у звичайному порядку). Розпаковувач у банку $80 (дані — у $7F:0000).
#    вгорі: біт 1 → вставка: 2 біти n; n<3 — n+1 байтів, інакше біт: 0 — 4 біти+4, 1 — біт:
#           0 — 8 біт+4, 1 — 16 біт+4; після вставки — завжди повтор. Біт 0 → одразу повтор.
#    повтор: біт 1 → 2 байти, зсув 8 біт; біт 0 → біт: 0 — 3 байти, 1 — біт: 0 — 4 біти+4,
#           1 — 8 біт+4; далі біт: 0 — зсув 8 біт, 1 — 16 біт. Копія — з уже розпакованого,
#           з позиції (поточна + зсув − 1).
#  Таблиці адрес блоків не знайдено (адреси — у скриптах рівнів; частину блоків гра, схоже, знаходить
#  ланцюжком — за довжиною попереднього), тож вставка — лише на місце і з тією самою довжиною блоку
#  (коротший блок доповнюється нулями після заголовка, їх розпаковувач не читає).
# =====================================================================
_SIG = bytes.fromhex('a5da85ea85edc23064e2a7d8a8b7d885e6')
_SIG1 = bytes.fromhex('a5d28d2c058d2f05c2309c2405a7d0a8b7d08d28051865d3')    # Aero the Acro-Bat, Side Pocket (той самий формат)


def _has_sig(r):
    return r.find(_SIG) >= 0 or r.find(_SIG1) >= 0


def ig_decode(r, p, strict=True, maxo=0x10000):
    n = len(r)
    if p + 4 > n:
        return None
    L = r[p] | r[p + 1] << 8
    if L < 4 or p + L + 2 > n:
        return None
    us = r[p + L] | r[p + L + 1] << 8
    if not us or us > maxo:
        return None
    de = r[p + L - 1]
    if de > 7:
        return None
    e0 = r[p + L - 2]
    S = [0x80 if de == 0 else ((e0 & 0xFE) | (0x80 >> de)) & 0xFF, p + L - 3]
    lo = p + 2

    def bit():
        reg = S[0]
        c = reg >> 7
        reg = (reg << 1) & 0xFF
        if not reg:
            q = S[1]
            if q < lo:
                raise IndexError
            b = r[q]
            S[1] = q - 1
            c = b >> 7
            reg = ((b << 1) | 1) & 0xFF
        S[0] = reg
        return c

    def bits(k):
        v = 0
        for _ in range(k):
            v = (v << 1) | bit()
        return v
    out = bytearray(us)
    o = us
    try:
        while True:
            if bit():
                k = bits(2)
                if k < 3:
                    ln = k + 1
                elif not bit():
                    ln = bits(4) + 4
                else:
                    ln = bits(16 if bit() else 8) + 4
                q = S[1] - ln
                if q + 1 < lo or ln > o:
                    return None
                out[o - ln:o] = r[q + 1:q + 1 + ln]
                S[1] = q
                o -= ln
                if o <= 0:
                    break
            if bit():
                ln = 2
                v = bits(8)
            else:
                ln = 3 if not bit() else 4 + bits(8 if bit() else 4)
                v = bits(16 if bit() else 8)
            src = o + v - 1
            dst = o - ln
            if dst < 0 or src + ln > us:
                return None
            for k in range(ln):
                out[dst + k] = out[src + k]
            o = dst
            if o <= 0:
                break
    except IndexError:
        return None
    if strict and S[1] != lo - 1 and (S[1] < lo - 1 or any(r[lo:S[1] + 1])):
        return None
    return bytes(out), L + 2


def _cands(R, depth):
    n = len(R)
    head = {}
    prev = [-1] * n
    M = [None] * n
    for x in range(n):
        lst = []
        if x + 2 <= n:
            k = R[x:x + 2]
            y = head.get(k, -1)
            best = 1
            c = 0
            top = min(259, n - x)
            while y >= 0 and c < depth:
                d = x - y
                if d > 65535 + 259:
                    break
                lim = min(d, top)
                if lim > best and R[y + best] == R[x + best]:
                    l = 0
                    while l < lim and R[y + l] == R[x + l]:
                        l += 1
                    if l > best:
                        lst.append((l, d))
                        best = l
                        if l == top:
                            break
                y = prev[y]
                c += 1
            prev[x] = head.get(k, -1)
            head[k] = x
        M[x] = lst
    return M


def _mcost(ln, v):
    oc = 9 if v <= 255 else 17
    if ln == 2:
        return 9 if v <= 255 else None
    if ln == 3:
        return 2 + oc
    return (7 if ln <= 19 else 11) + oc


def _enc(data, depth):
    us = len(data)
    R = data[::-1]
    M = _cands(R, depth)
    INF = 1 << 60
    ft = [INF] * (us + 1)
    fm = [INF] * (us + 1)
    ct = [None] * (us + 1)
    cm = [None] * (us + 1)
    ft[us] = fm[us] = 0
    big = INF
    bigj = None
    for x in range(us - 1, -1, -1):
        best = INF
        b = None
        lo = 2
        for L, d in M[x]:
            for ln in range(lo, L + 1):
                v = d - ln + 1
                if v < 1 or v > 65535:
                    continue
                c = _mcost(ln, v)
                if c is None:
                    continue
                c += ft[x + ln]
                if c < best:
                    best, b = c, (ln, v)
            lo = L + 1
        fm[x], cm[x] = best, b
        best = 1 + fm[x]
        b = None
        for ln in range(1, min(259, us - x) + 1):
            c = 1 + (2 if ln <= 3 else 7 if ln <= 19 else 12) + 8 * ln + fm[x + ln]
            if c < best:
                best, b = c, ln
        j = x + 260
        if j <= us and fm[j] + 8 * j < big:
            big, bigj = fm[j] + 8 * j, j
        if bigj is not None and big < INF and 21 + big - 8 * x < best:
            best, b = 21 + big - 8 * x, bigj - x
        ft[x], ct[x] = best, b
    if ft[0] >= INF:
        raise ValueError('Не вдалося стиснути дані.')
    ev = []
    x = 0
    top = True
    while x < us:
        if top:
            ln = ct[x]
            if ln is None:
                ev.append((0, 1))
                top = False
                continue
            ev.append((1, 1))
            if ln <= 3:
                ev.append((ln - 1, 2))
            elif ln <= 19:
                ev += [(3, 2), (0, 1), (ln - 4, 4)]
            elif ln <= 259:
                ev += [(3, 2), (1, 1), (0, 1), (ln - 4, 8)]
            else:
                ev += [(3, 2), (1, 1), (1, 1), (ln - 4, 16)]
            ev.append(R[x:x + ln])
            x += ln
            top = False
            continue
        ln, v = cm[x]
        if ln == 2:
            ev += [(1, 1), (v, 8)]
        else:
            ev.append((0, 1))
            if ln == 3:
                ev.append((0, 1))
            else:
                ev.append((1, 1))
                ev += [(0, 1), (ln - 4, 4)] if ln <= 19 else [(1, 1), (ln - 4, 8)]
            ev += [(0, 1), (v, 8)] if v <= 255 else [(1, 1), (v, 16)]
        x += ln
        top = True
    stream = bytearray()
    e0 = 0
    left = 7
    slot = None
    for e in ev:
        if isinstance(e, tuple):
            v, k = e
            for i in range(k - 1, -1, -1):
                c = (v >> i) & 1
                if left == 0:
                    stream.append(0)
                    slot = len(stream) - 1
                    left = 8
                if slot is None:
                    e0 |= c << left
                else:
                    stream[slot] |= c << (left - 1)
                left -= 1
        else:
            stream += e
    L = len(stream) + 4
    if L > 0xFFFF:
        raise ValueError('Стиснені дані задовгі.')
    return bytes([L & 255, L >> 8]) + bytes(stream[::-1]) + bytes([e0 & 0xFF, 7, us & 255, us >> 8])


def _pad_to(z, room):
    """Доповнити блок до room байтів нулями одразу після заголовка (розпаковувач їх не читає): гра
    може шукати наступний блок ланцюжка за довжиною попереднього, тож довжина має зберегтися."""
    if room is None or len(z) >= room:
        return z
    L = room - 2
    return bytes([L & 255, L >> 8]) + b'\0' * (room - len(z)) + z[2:]


def ig_encode(data, room=None):
    data = bytes(data)
    if not 0 < len(data) <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    best = None
    for depth in (64, 400, 1500):        # глибший пошук — лише коли не вміщається
        z = _enc(data, depth)
        if best is None or len(z) < len(best):
            best = z
        if room is None or len(best) <= room:
            break
    return _pad_to(best, room)


def ig_scan(rom):
    r = bytes(rom)
    if not _has_sig(r):
        return []
    n = len(r)
    out = []
    p = 0
    while p < n - 4:
        L = r[p] | r[p + 1] << 8
        if 8 <= L and p + L + 2 <= n and r[p + L - 1] <= 7:
            us = r[p + L] | r[p + L + 1] << 8
            if 32 <= us:
                x = ig_decode(r, p)
                if x:
                    out.append([p, len(x[0]), x[1], 'igbl', {'cl': x[1]}])
                    p += x[1]
                    continue
        p += 1
    return out


class IGFmt(Fmt):
    """Лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def pack_for(self, rom, e, data):
        return ig_encode(data, e[2])

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Адреси цих блоків лежать у скриптах рівнів, тож блок можна замінити лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Цей блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за місце оригінального блоку, а '
                    'перенести його не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None


def detect(rom, platform):
    return platform == 'snes' and _has_sig(bytes(rom))


def scan_tables(rom, platform):
    return ig_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = ig_decode(bytes(rom), e[0], strict=False)
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    return ig_encode(data, (meta or {}).get('cl'))


def probe_block(rom, off, kind, max_size, strict):
    x = ig_decode(bytes(rom), off, strict=False)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'igbl': IGFmt}
