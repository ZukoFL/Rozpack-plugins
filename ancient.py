# -*- coding: utf-8 -*-
"""Плагін Rozpack. Ancient: стиснення Beyond Oasis / The Story of Thor і Streets of Rage 2 (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Ancient'
PLATFORMS = ('md',)
ORDER = 68
FORMATS = {'ancA': 'Ancient LZ, байтовий', 'ancB': 'Ancient LZ, бітовий'}


# =====================================================================
#  Розпаковувач у ROM — 0x3820. Блок складається зі шматків: [довжина шматка (слово LE)] … [прапорець],
#  прапорець 0 — кінець, інакше далі ще один шматок. Формат визначає третій байт першого шматка:
#
#  A (байт ≠ 0), команди:
#    0nnnnnnn… літерали: 00nnnnn — n байт; 001nnnnn nnnnnnnn — n байт (до 8191);
#    01…       заповнення: 01b0nnnn — n+4 копій наступного байта (b — біт 5 кількості, 0x60–0x6F — n+0x20+4);
#              01b1hhhh nnnnnnnn — (b hhhh nnnnnnnn)+4 копій;
#    1LLddddd dddddddd — копія L+4 байт (4–7) з відстані d (1–8191); далі байти 011nnnnn продовжують
#              ту саму копію ще на n байт (0 — 256), поки не трапиться інший байт або кінець шматка.
#
#  B (байт = 0): [довжина (слово LE)] [00] [8 бітів керування] …, далі керування — слова LE по 16 бітів,
#    біти від молодшого; поля з кількох бітів — від старшого. Читаються в міру потреби, упереміш із байтами.
#    0 — літерал (байт); 10 + байт d — копія з відстані d (1–255);
#    11 + 5 біт + байт = v: v ≥ 2 — копія з відстані v; v = 0 — кінець шматка;
#       v = 1 — заповнення: біт b, 4 біти n (+ байт, якщо b), байт заповнення; кількість n+14;
#    довжина копії: 1 → 2; 01 → 3; 001 → 4; 0001 → 5; 00001 + 3 біти → 6–13; 00000 + байт → 14–269.
# =====================================================================
_ANC_SIG = bytes.fromhex('4a280002670000a6220874001418')   # tst.b 2(a0) / beq / move.l a0,d1 / moveq / move.b (a0)+,d2
# Streets of Rage 2: розпаковувач лише формату A (без перевірки третього байта й варіанта B)
_ANC_SIG_A = bytes.fromhex('48e7e020220874001418101' '8e1488440d481b1c26700')


def anc_variant(rom):
    """'AB' — є обидва формати (Beyond Oasis), 'A' — лише байтовий (Streets of Rage 2), None — не Ancient."""
    lim = min(len(rom), 0x20000)
    if rom.find(_ANC_SIG, 0, lim) >= 0:
        return 'AB'
    if rom.find(_ANC_SIG_A, 0, lim) >= 0:
        return 'A'
    return None
ANC_MAX_DIST = 8191
ANC_CHUNK = 0x8000          # розпакованих байтів на шматок при стисненні


def _anc_dec(r, s, lim, zero_cont=256):
    out = bytearray()
    p = s
    if r[p + 2] != 0:
        kind = 'ancA'
        while True:
            end = p + (r[p] | (r[p + 1] << 8))
            p += 2
            if end <= p:
                return None
            while p != end:
                if p > end:
                    return None
                c = r[p]
                p += 1
                if c & 0x80:
                    n = ((c >> 5) & 3) + 4
                    d = ((c & 0x1F) << 8) | r[p]
                    p += 1
                    if d == 0 or d > len(out):
                        return None
                    q = len(out) - d
                    for _ in range(n):
                        out.append(out[q])
                        q += 1
                    while p != end and (r[p] & 0xE0) == 0x60:
                        k = (r[p] & 0x1F) or zero_cont
                        p += 1
                        for _ in range(k):
                            out.append(out[q])
                            q += 1
                elif c & 0x40:
                    if c & 0x10:
                        k = ((c & 0x2F) << 8) | r[p]     # біт 4 знято, решта — старший байт кількості
                        p += 1
                    else:
                        k = c & 0x2F
                    out += bytes((r[p],)) * (k + 4)
                    p += 1
                else:
                    k = c & 0x1F
                    if c & 0x20:
                        k = (k << 8) | r[p]
                        p += 1
                    if k == 0:
                        return None
                    if p + k > end:
                        return None
                    out += r[p:p + k]
                    p += k
                if len(out) > lim:
                    return None
            f = r[p]
            p += 1
            if not f:
                return bytes(out), p - s, kind
    kind = 'ancB'
    while True:
        st = p
        if r[p + 2] != 0:
            return None
        p += 4
        bv = r[p - 1]
        bn = 8

        def bit():
            nonlocal p, bv, bn
            if bn == 0:
                bv = r[p] | (r[p + 1] << 8)
                p += 2
                bn = 16
            bn -= 1
            b = bv & 1
            bv >>= 1
            return b

        def bits(k):
            v = 0
            for _ in range(k):
                v = (v << 1) | bit()
            return v
        while True:
            if not bit():
                out.append(r[p])
                p += 1
            else:
                if not bit():
                    dist = r[p]
                    p += 1
                else:
                    v = (bits(5) << 8) | r[p]
                    p += 1
                    if v == 0:
                        break
                    if v == 1:
                        lb = bit()
                        k = bits(4)
                        if lb:
                            k = (k << 8) | r[p]
                            p += 1
                        out += bytes((r[p],)) * (k + 14)
                        p += 1
                        if len(out) > lim:
                            return None
                        continue
                    dist = v
                n = 2
                while n < 6 and not bit():
                    n += 1
                if n == 6:
                    if bit():
                        n = bits(3) + 6
                    else:
                        n = r[p] + 14
                        p += 1
                if dist == 0 or dist > len(out):
                    return None
                q = len(out) - dist
                for _ in range(n):
                    out.append(out[q])
                    q += 1
            if len(out) > lim:
                return None
        if (r[st] | (r[st + 1] << 8)) != p - st:
            return None
        f = r[p]
        p += 1
        if not f:
            return bytes(out), p - s, kind


def anc_decompress(rom, off, max_out=0x20000, var=None):
    """(дані, довжина_стисненого, 'ancA'/'ancB') або None. var — anc_variant(rom): у Streets of Rage 2
    продовження копії з нулем означає 65536 байт (subq.w), у Beyond Oasis — 256 (subq.b)."""
    if off + 6 > len(rom):
        return None
    if var is None:
        var = anc_variant(rom)
    try:
        r = _anc_dec(rom, off, max_out, 0x10000 if var == 'A' else 256)
    except IndexError:
        return None
    if not r or not r[0]:
        return None
    return r


# ---------------------------------------------------------------------
#  Стискання
# ---------------------------------------------------------------------
def _anc_matches(data, lo, hi, maxlen):
    """Для позицій lo…hi-1: найдовший збіг (довжина, відстань) у вікні 8191, + найближчий збіг довжини ≥2."""
    n = len(data)
    heads = {}
    prev = [-1] * n
    best = [None] * n
    near = [None] * n
    start = max(0, lo - ANC_MAX_DIST)
    for i in range(start, hi):
        if i + 2 <= n:
            key = data[i:i + 2]
            pv = heads.get(key, -1)
            prev[i] = pv
            heads[key] = i
            if i < lo or pv < 0:
                continue
            lim = min(maxlen, n - i)
            bl, bd = 1, 0
            s = pv
            steps = 0
            while s >= 0 and i - s <= ANC_MAX_DIST:
                if data[s + bl] == data[i + bl] if bl < lim else False:
                    ln = 2
                    while ln < lim and data[s + ln] == data[i + ln]:
                        ln += 1
                    if ln > bl:
                        bl, bd = ln, i - s
                        if ln >= lim:
                            break
                steps += 1
                if steps > 96:
                    break
                s = prev[s]
            if bd:
                best[i] = (bl, bd)
                near[i] = i - pv
    return best, near


def _ancA_chunk(data, lo, hi):
    """Команди формату A для data[lo:hi] (копії можуть брати дані й до lo)."""
    from collections import deque
    best, _near = _anc_matches(data, lo, hi, 0x10000)
    n = hi - lo
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    run = [1] * (n + 1)
    for j in range(n - 2, -1, -1):
        if data[lo + j] == data[lo + j + 1]:
            run[j] = run[j + 1] + 1
    # літерали: коротка форма (1 байт заголовка, до 31) і довга (2 байти, до 8191) — мінімум
    # g[i] = cost[i] + i у вікні шукаємо монотонними чергами
    qs, ql = deque(), deque()
    for j in range(n - 1, -1, -1):
        i = j + 1
        g = cost[i] + i
        for q in (qs, ql):
            while q and cost[q[-1]] + q[-1] >= g:
                q.pop()
            q.append(i)
        while qs[0] > j + 31:
            qs.popleft()
        while ql[0] > j + 8191:
            ql.popleft()
        b, h = INF, None
        t = qs[0]
        v = 1 + cost[t] + t - j
        if v < b:
            b, h = v, ('L', t - j)
        t = ql[0]
        v = 2 + cost[t] + t - j
        if v < b:
            b, h = v, ('L', t - j)
        m = best[lo + j]
        if m:
            ml, md = m
            ml = min(ml, n - j)
            if ml >= 4:
                cand = set(range(4, min(ml, 7) + 1))
                t = 7
                while t + 31 <= ml:
                    t += 31
                    cand.add(t)
                cand.add(ml)
                for ln in cand:
                    v = 2 + (max(0, ln - 7) + 30) // 31 + cost[j + ln]
                    if v < b:
                        b, h = v, ('M', ln, md)
        if run[j] >= 4:
            rl = min(run[j], 0x0FFF + 4)
            for ln in {4, min(rl, 19), rl}:
                if ln >= 4:
                    v = (2 if ln <= 19 else 3) + cost[j + ln]
                    if v < b:
                        b, h = v, ('R', ln)
        cost[j], how[j] = b, h
    out = bytearray()
    j = 0
    while j < n:
        h = how[j]
        if h[0] == 'L':
            k = h[1]
            if k <= 31:
                out.append(k)
            else:
                out += bytes((0x20 | (k >> 8), k & 0xFF))
            out += data[lo + j:lo + j + k]
            j += k
        elif h[0] == 'R':
            k = h[1] - 4
            if k <= 15:
                out.append(0x40 | k)
            else:
                out += bytes((0x50 | (k >> 8), k & 0xFF))
            out.append(data[lo + j])
            j += h[1]
        else:
            ln, d = h[1], h[2]
            base = min(ln, 7)
            out += bytes((0x80 | ((base - 4) << 5) | (d >> 8), d & 0xFF))
            rest = ln - base
            while rest > 0:
                k = min(rest, 31)
                out.append(0x60 | k)
                rest -= k
            j += ln
    return bytes(out)


def ancA_compress(data):
    data = bytes(data)
    if not data:
        raise ValueError('Порожні дані.')
    res = bytearray()
    pos = 0
    while pos < len(data):
        step = ANC_CHUNK
        while True:
            body = _ancA_chunk(data, pos, min(len(data), pos + step))
            if len(body) + 2 <= 0xFFFF:
                break
            step //= 2
        if pos == 0 and body[0] == 0:
            raise ValueError('внутрішня помилка')
        res += (len(body) + 2).to_bytes(2, 'little') + body
        pos = min(len(data), pos + step)
        res.append(1 if pos < len(data) else 0)
    return bytes(res)


class _BitW:
    """Потік формату B: біти керування в словах LE, що вставляються в міру потреби."""

    def __init__(self, out):
        self.out = out
        self.slot = len(out)
        out.append(0)               # перший байт керування (8 біт)
        self.width = 8
        self.used = 0
        self.val = 0

    def bit(self, b):
        if self.used == self.width:
            self.flush()
            self.slot = len(self.out)
            self.out += b'\x00\x00'
            self.width = 16
            self.used = 0
            self.val = 0
        self.val |= (b & 1) << self.used
        self.used += 1

    def bits(self, v, k):
        for i in range(k - 1, -1, -1):
            self.bit((v >> i) & 1)

    def flush(self):
        if self.width == 8:
            self.out[self.slot] = self.val & 0xFF
        else:
            self.out[self.slot] = self.val & 0xFF
            self.out[self.slot + 1] = self.val >> 8


def _lenB(n):
    return 1 if n == 2 else 2 if n == 3 else 3 if n == 4 else 4 if n == 5 else 8 if n <= 13 else 13


def _ancB_chunk(data, lo, hi):
    best, near = _anc_matches(data, lo, hi, 269)
    n = hi - lo
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    run = [1] * (n + 1)
    for j in range(n - 2, -1, -1):
        if data[lo + j] == data[lo + j + 1]:
            run[j] = run[j + 1] + 1
    for j in range(n - 1, -1, -1):
        b, h = 9 + cost[j + 1], ('L',)
        m = best[lo + j]
        if m:
            ml, md = m
            ml = min(ml, n - j)
            dc = 10 if md <= 255 else 15
            for ln in range(2, ml + 1):
                v = dc + _lenB(ln) + cost[j + ln]
                if v < b:
                    b, h = v, ('M', ln, md)
            nd = near[lo + j]
            if nd and nd <= 255 and md > 255:
                # найближчий короткий збіг (мінімум 2 байти)
                ln = 2
                while ln < min(269, n - j) and data[lo + j + ln] == data[lo + j + ln - nd]:
                    ln += 1
                for l2 in range(2, ln + 1):
                    v = 10 + _lenB(l2) + cost[j + l2]
                    if v < b:
                        b, h = v, ('M', l2, nd)
        if run[j] >= 14:
            rl = min(run[j], 4109)
            for ln in {14, min(rl, 29), rl}:
                v = (16 + 1 + 4 + 8 + (8 if ln > 29 else 0)) + cost[j + ln]
                if v < b:
                    b, h = v, ('R', ln)
        cost[j], how[j] = b, h
    return how


def ancB_compress(data):
    data = bytes(data)
    if not data:
        raise ValueError('Порожні дані.')
    res = bytearray()
    pos = 0
    while pos < len(data):
        step = ANC_CHUNK
        while True:
            hi = min(len(data), pos + step)
            how = _ancB_chunk(data, pos, hi)
            out = bytearray(b'\x00\x00\x00')
            w = _BitW(out)
            j = 0
            n = hi - pos
            while j < n:
                h = how[j]
                if h[0] == 'L':
                    w.bit(0)
                    out.append(data[pos + j])
                    j += 1
                    continue
                if h[0] == 'R':
                    ln = h[1]
                    k = ln - 14
                    w.bit(1); w.bit(1); w.bits(0, 5)
                    out.append(1)
                    if k <= 15:
                        w.bit(0); w.bits(k, 4)
                    else:
                        w.bit(1); w.bits(k >> 8, 4)
                        out.append(k & 0xFF)
                    out.append(data[pos + j])
                    j += ln
                    continue
                ln, d = h[1], h[2]
                w.bit(1)
                if d <= 255:
                    w.bit(0)
                    out.append(d)
                else:
                    w.bit(1); w.bits(d >> 8, 5)
                    out.append(d & 0xFF)
                if ln <= 5:
                    w.bits(1, ln - 1)
                elif ln <= 13:
                    w.bits(0, 4); w.bit(1); w.bits(ln - 6, 3)
                else:
                    w.bits(0, 4); w.bit(0)
                    out.append(ln - 14)
                j += ln
            w.bit(1); w.bit(1); w.bits(0, 5)
            out.append(0)
            w.flush()
            if len(out) <= 0xFFFF:
                break
            step //= 2
        out[0:2] = len(out).to_bytes(2, 'little')
        res += out
        pos = hi
        res.append(1 if pos < len(data) else 0)
    return bytes(res)


# ---------------------------------------------------------------------
#  Пошук
# ---------------------------------------------------------------------
def _anc_quick(rom, s, n):
    if s + 6 > n:
        return False
    L = rom[s] | (rom[s + 1] << 8)
    if L < 5 or s + L >= n:
        return False
    if rom[s + L]:
        if s + L + 3 >= n or (rom[s + L + 1] | (rom[s + L + 2] << 8)) < 5:
            return False
    return True


def _anc_ok(r, clen):
    return len(r[0]) >= 32 and clen >= 8 and len(r[0]) <= clen * 40


def anc_scan(rom, cancel=None):
    n = len(rom)
    var = anc_variant(rom)
    if var is None:
        return []
    kinds = ('ancA', 'ancB') if var == 'AB' else ('ancA',)
    a = array('I')
    a.frombytes(bytes(rom[:n & ~3]))
    if sys.byteorder == 'little':
        a.byteswap()
    b = array('I')
    b.frombytes(bytes(rom[2:2 + ((n - 2) & ~3)]))
    if sys.byteorder == 'little':
        b.byteswap()
    cand = {w for w in a if 0x200 <= w < n and not w & 1} | {w for w in b if 0x200 <= w < n and not w & 1}
    found = {}
    for k, s in enumerate(sorted(cand)):
        if cancel and not k & 1023 and cancel():
            return None
        if not _anc_quick(rom, s, n):
            continue
        r = anc_decompress(rom, s, var=var)
        if r and r[2] in kinds and _anc_ok(r, r[1]):
            found[s] = [s, len(r[0]), r[1], r[2], None]
    # блоки, що йдуть одразу за знайденими (на них посилаються відносно або з таблиць іншого вигляду)
    todo = list(found.values())
    while todo:
        e = todo.pop()
        for s in (e[0] + e[2], e[0] + e[2] + 1):
            if s & 1 or s in found or not _anc_quick(rom, s, n):
                continue
            r = anc_decompress(rom, s, var=var)
            if r and r[2] in kinds and _anc_ok(r, r[1]):
                found[s] = [s, len(r[0]), r[1], r[2], None]
                todo.append(found[s])
    res = sorted(found.values())
    # перекриття (випадкові збіги всередині справжніх блоків) — лишаємо ранній
    out = []
    end = -1
    for e in res:
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and anc_variant(rom) is not None


def scan_full(rom, platform, opt):
    if platform != 'md':
        return []
    return anc_scan(rom, opt.get('cancel'))


def unpack(rom, e):
    r = anc_decompress(rom, e[0])
    return (r[0], r[1]) if r else None


def pack(data, kind, meta):
    return ancA_compress(data) if kind == 'ancA' else ancB_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    r = anc_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r and r[2] == kind else None


BEHAVIORS = {'ancA': MDGameBigFmt, 'ancB': MDGameBigFmt}
