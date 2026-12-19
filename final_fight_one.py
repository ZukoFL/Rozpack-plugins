"""Плагін Rozpack. Capcom: Final Fight One (GBA) — власне LZ фонів і зображень.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Final Fight One (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ff1z': 'Final Fight One: LZ з довжиною 16 біт перед потоком (фони, зображення)'}

# =====================================================================
#  Тайли фонів рівнів і великі зображення стиснені власним LZ (розпаковувач гри 0x08045CD0, пише у VRAM).
#  Блок: [довжина стисненого 16 біт][потік]. Байт прапорців від старшого біта: 1 — літерал;
#  0 — пара b1 b2: відстань ((b1 & 0xF0) << 4) | b2 (1…4095), довжина (b1 & 15) + 3.
#  Гра розпаковує, поки не вичерпає довжину; зайві біти останнього байта прапорців мають бути 0.
#  На блок указує вказівник — або на слово довжини (таблиці), або на сам потік (у коді).
#  Плагін переписує вказівник, тож блок можна переносити; адреса блоку може бути будь-якою парною.
# =====================================================================
_FF_CODES = (b'AFFE', b'AFFP', b'AFFJ')


def ff_dec(r, p, L):
    """Розпакувати потік довжиною L з p: дані або None."""
    out = bytearray()
    end = p + L
    if end > len(r):
        return None
    while p < end:
        f = r[p]
        p += 1
        for b in range(8):
            if p >= end:
                break
            if f & (0x80 >> b):
                out.append(r[p])
                p += 1
            else:
                if p + 1 >= end:
                    return None
                b1, b2 = r[p], r[p + 1]
                p += 2
                d = ((b1 & 0xF0) << 4) | b2
                if not d or d > len(out):
                    return None
                for _ in range((b1 & 15) + 3):
                    out.append(out[-d])
    return bytes(out)


def ff_enc(data, depth=4096):
    d = bytes(data)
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
            while j >= 0 and i - j <= 4095 and cnt < depth:
                if bl < lim and d[j + bl] == d[i + bl]:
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
    cost = [0] * (n + 1)
    ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]
        b = None
        lo = 3
        for L, dd in (M[i] or ()):
            for l in range(lo, L + 1):
                v = 17 + cost[i + l]
                if v < best:
                    best, b = v, (l, dd)
            lo = L + 1
        cost[i] = best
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
            c = ch[i]
            if c is None:
                f |= 0x80 >> k
                out.append(d[i])
                i += 1
            else:
                l, dd = c
                out.append(((dd >> 4) & 0xF0) | (l - 3))
                out.append(dd & 0xFF)
                i += l
        out[fp] = f
    if len(out) > 0x7FFF:
        raise ValueError('Стиснений блок задовгий (понад 32 КБ): довжина в грі 16-бітна зі знаком.')
    return struct.pack('<H', len(out)) + bytes(out)


def ff_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    tg = {}
    for i, w in enumerate(a):
        if 0x08000000 <= w < 0x08000000 + n:
            tg.setdefault(w - 0x08000000, []).append(i * 4)
    found = {}
    for t, sl in tg.items():
        for mode in (0, 1):                    # 0 — вказівник на довжину, 1 — на потік
            lp = t if mode == 0 else t - 2
            if lp < 0 or lp & 1:
                continue
            L = struct.unpack_from('<h', r, lp)[0]
            if L < 16 or lp + 2 + L > n:
                continue
            x = ff_dec(r, lp + 2, L)
            if x and len(x) >= 32 and not len(x) % 32:
                f = found.setdefault(lp, [L, len(x), [], []])
                f[2 + mode] += sl
                break
    out = []
    last = -1
    for lp in sorted(found):
        L, sz, s0, s1 = found[lp]
        if lp < last:
            continue
        last = lp + 2 + L
        out.append([lp, sz, 2 + L, 'ff1z', {'n': sz, 's0': sorted(s0), 's1': sorted(s1)}])
    return out


class FFFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        m = e[4] or {}
        return list(m.get('s0', [])) + list(m.get('s1', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною (довжина — 16-бітне слово).', True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        s1 = set(m.get('s1', []))
        for p in ptrs:
            struct.pack_into('<I', app.rom, p, 0x08000000 + target + (2 if p in s1 else 0))
        return len(ptrs)


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _FF_CODES


def scan_tables(rom, platform):
    return ff_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    L = struct.unpack_from('<h', rom, e[0])[0]
    if L < 1:
        return None
    x = ff_dec(rom, e[0] + 2, L)
    if x is None:
        return None
    return x, max(2 + L, e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return ff_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    L = struct.unpack_from('<h', rom, off)[0]
    if L < 1:
        return None
    x = ff_dec(rom, off + 2, L)
    return (len(x), 2 + L) if x is not None else None


BEHAVIORS = {'ff1z': FFFmt}
