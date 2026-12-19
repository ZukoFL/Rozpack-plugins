# -*- coding: utf-8 -*-
"""Плагін Rozpack. Epoch: LZSS The Amazing Spider-Man: Lethal Foes (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Epoch (Spider-Man: Lethal Foes)'
PLATFORMS = ('snes',)
ORDER = 72
FORMATS = {'eplz': 'Epoch LZSS (SNES)'}


# =====================================================================
#  The Amazing Spider-Man: Lethal Foes (SNES, HiROM): [розмір розпакованого (u16)] + LZSS Окумури:
#  байт прапорців (молодший біт першим), 1 — байт як є, 0 — 2 байти: позиція в кільці 4 КБ
#  (молодший байт + старші 4 біти другого), довжина = молодші 4 біти + 3. Кільце $7E3000:
#  $FEE нулів, запис з $FEE (останні 18 байтів кільця не очищаються — на них не посилаємось).
#  Розпаковувач викликається через таблицю переходів (JMP у банку $C0). Тайли рівнів: таблиця
#  довгих адрес описів рівнів (LDA $таблиця+2,X / STA $02 / … / LDA $таблиця,X / STA $12), у описі
#  перша довга адреса — стиснені тайли. Лише заміна на місці.
# =====================================================================
_EP_SIG = _re.compile(rb'\xa0\xee\x0f\xa2\x00\x00\xa9\x00\x9f(..)\x7e\xe8\x88\xd0\xf8', _re.S)


def ep_decode(r, o):
    """(дані, довжина блоку) або None; посилання на неочищені клітинки кільця не допускаються."""
    if o < 0 or o + 3 > len(r):
        return None
    n = r[o] | r[o + 1] << 8
    if not n:
        return None
    q = o + 2
    ring = bytearray(4096)
    known = bytearray(b'\x01' * 0xFEE + b'\x00' * 0x12)
    rp = 0xFEE
    out = bytearray()
    flags = 0
    try:
        while len(out) < n:
            flags >>= 1
            if not flags & 0x100:
                flags = r[q] | 0xFF00
                q += 1
            if flags & 1:
                b = r[q]
                q += 1
                out.append(b)
                ring[rp] = b
                known[rp] = 1
                rp = (rp + 1) & 0xFFF
            else:
                lo, hi = r[q], r[q + 1]
                q += 2
                p = lo | (hi & 0xF0) << 4
                for k in range((hi & 15) + 3):
                    if len(out) >= n:
                        break
                    s = (p + k) & 0xFFF
                    if not known[s]:
                        return None
                    b = ring[s]
                    out.append(b)
                    ring[rp] = b
                    known[rp] = 1
                    rp = (rp + 1) & 0xFFF
    except IndexError:
        return None
    return bytes(out), q - o


def _ep_encode(data, tie):
    """Копії беруть уже розпаковані дані або нулі початкового кільця."""
    data = bytes(data)
    n = len(data)
    N = 0x1000
    K = 0xFEE                                   # нулі початкового кільця (позиції 0…$FED) — «до» даних
    Z = bytes(K) + data
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for j in range(K + n):
        if j + 3 > K + n:
            break
        key = Z[j:j + 3]
        lst = heads.get(key)
        if lst is None:
            lst = heads[key] = []
        i = j - K
        if i >= 0 and lst:
            lim = min(18, n - i)
            for s_ in reversed(lst):
                if j - s_ > N - 18:
                    break
                L = 3
                while L < lim and Z[s_ + L] == Z[j + L]:
                    L += 1
                if L > bl[i]:
                    bl[i], bd[i] = L, j - s_
                    if L == lim:
                        break
        lst.append(j)
        if len(lst) > 4096:
            del lst[:2048]
    # точний розбір: стан — скільки команд уже в поточній групі прапорців (байт прапорців — на 0-й)
    cost = [[0] * 8 for _ in range(n + 1)]
    how = [[1] * 8 for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        ci = cost[i]
        hi_ = how[i]
        b = bl[i]
        for k in range(8):
            k1 = (k + 1) & 7
            base = 1 if k == 0 else 0
            c = base + 1 + cost[i + 1][k1]
            h = 1
            for L in range(3, b + 1):
                v = base + 2 + cost[i + L][k1]
                if v < c or (tie and v == c):
                    c, h = v, L
            ci[k] = c
            hi_[k] = h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i][b]
            if L == 1:
                f |= 1 << b
                out.append(data[i])
            else:
                pos = (0xFEE + i - bd[i]) & (N - 1)
                out += bytes((pos & 0xFF, ((pos >> 4) & 0xF0) | (L - 3)))
            i += L
        out[fpos] = f
    return bytes(out)


def ep_encode(data):
    if not 0 < len(data) <= 0xFFFF:
        raise ValueError('Розмір розпакованих даних має бути від 1 до 65535 байтів.')
    out = min((_ep_encode(data, t) for t in (False, True)), key=len)
    return struct.pack('<H', len(data)) + out


def ep_scan(rom):
    r = bytes(rom)
    if not _EP_SIG.search(r):
        return []
    hdr = snes_copier_header(r)

    def off(a):
        b = (a >> 16) & 0xFF
        if b in (0x7E, 0x7F) or (b & 0x7F < 0x40 and a & 0xFFFF < 0x8000):
            return None
        o = hdr + (b & 0x3F) * 0x10000 + (a & 0xFFFF)
        return o if o < len(r) else None

    found = {}
    for m in _re.finditer(rb'\xbf(..)(.)\x85\x02\x85\x14\xc2\x20\xbf(..)(.)\x85\x12', r, _re.S):
        a1 = int.from_bytes(m.group(1), 'little') | m.group(2)[0] << 16
        a0 = int.from_bytes(m.group(3), 'little') | m.group(4)[0] << 16
        if a1 != a0 + 2:
            continue
        t = off(a0)
        if t is None:
            continue
        for i in range(64):
            q = t + 4 * i
            if q + 4 > len(r):
                break
            ptr = r[q] | r[q + 1] << 8
            bk = r[q + 2]
            if not bk and not ptr:
                continue                          # порожній запис
            d = off(ptr | bk << 16)
            if d is None or d + 4 > len(r):
                break
            o = off((r[d] | r[d + 1] << 8) | r[d + 2] << 16)
            if o is None:
                break
            x = ep_decode(r, o)
            if not x or len(x[0]) < 64:
                break
            found[o] = [o, len(x[0]), x[1], 'eplz', None]
    res = []
    last = 0
    for o in sorted(found):
        if o >= last:
            res.append(found[o])
            last = o + found[o][2]
    return res


class EpochFmt(Fmt):
    """Адреси блоків — у описах рівнів: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу блоку записано в описі рівня.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в описі рівня: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = ep_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'eplz', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and _EP_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return ep_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return ep_decode(rom, e[0])


def pack(data, kind, meta):
    return ep_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ep_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'eplz': EpochFmt}
