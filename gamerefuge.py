# -*- coding: utf-8 -*-
"""Плагін Rozpack. Game Refuge: LZSS General Chaos (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Game Refuge (General Chaos)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'grlz': 'Game Refuge LZSS (General Chaos)'}


# =====================================================================
#  General Chaos (Mega Drive): [розмір даних, u32, молодшим байтом уперед] + LZSS Окумури: кільце 4 КБ,
#  заповнене пробілами (20h), запис з $FEE; байт прапорців молодшим бітом уперед, 1 — байт як є,
#  0 — [b0][b1]: позиція b0 | (b1 & F0h) << 4, довжина (b1 & 0Fh) + 3. Розпаковувач зупиняється, щойно
#  видав потрібну кількість байтів. Гра написана на C: адреси блоків — 32-бітні сталі в коді
#  (PEA / LEA / MOVE.L #адреса) перед викликом розпаковувача. Блок можна переносити — Rozpack перепише ці сталі.
# =====================================================================
_GR_SIG = _re.compile(rb'\x45\xf9(?:\x00\xff|\xff\xff)..\x20\x4a\x26\x3c\x20\x20\x20\x20\x30\x3c\x03\xff\x20\xc3\x51\xc8\xff\xfc'
                      rb'\x3e\x3c\x0f\xee', _re.S)
_GR_IMM = _re.compile(rb'(?:[\x41\x43\x45\x47\x49\x4b\x4d]\xf9|\x48\x79|\x2d\x7c|\x2f\x3c|[\x20\x22\x24\x26\x28\x2a\x2c\x2e]\x3c)'
                      rb'(\x00[\x00-\x3f]..)', _re.S)


def gr_decode(r, o, maxn=0x10000):
    """(дані, довжина блоку) або None."""
    if o < 0 or o + 5 > len(r):
        return None
    n = struct.unpack_from('<I', r, o)[0]
    if not 0 < n <= maxn:
        return None
    ring = bytearray(b' ' * 4096)
    rp = 0xFEE
    q = o + 4
    out = bytearray()
    fl = nb = 0
    try:
        while True:
            if not nb:
                fl = r[q]
                q += 1
                nb = 8
            nb -= 1
            b = fl & 1
            fl >>= 1
            if b:
                c = r[q]
                q += 1
                out.append(c)
                if len(out) == n:
                    break
                ring[rp] = c
                rp = (rp + 1) & 0xFFF
            else:
                b0, b1 = r[q], r[q + 1]
                q += 2
                p = b0 | (b1 & 0xF0) << 4
                done = False
                for _ in range((b1 & 15) + 3):
                    c = ring[p]
                    p = (p + 1) & 0xFFF
                    out.append(c)
                    if len(out) == n:
                        done = True
                        break
                    ring[rp] = c
                    rp = (rp + 1) & 0xFFF
                if done:
                    break
    except IndexError:
        return None
    return bytes(out), q - o


def gr_encode(data):
    data = bytes(data)
    n = len(data)
    if not 1 <= n <= 0x10000:
        raise ValueError('Розмір даних має бути від 1 до 65 536 байтів.')
    N = 0x1000
    K = 0xFEE                               # пробіли початкового кільця (позиції 0…$FED) — «до» даних
    Z = b' ' * K + data
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for j in range(K + n - 2):
        key = Z[j:j + 3]
        lst = heads.get(key)
        if lst is None:
            lst = heads[key] = []
        i = j - K
        if i >= 0 and lst:
            lim = min(18, n - i)
            cnt = 0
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
                cnt += 1
                if cnt > 2048:
                    break
        lst.append(j)
        if len(lst) > 4096:
            del lst[:2048]
    INF = 1 << 30
    cost = [[0] * 8 for _ in range(n + 1)]
    how = [[1] * 8 for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        b = bl[i]
        for k in range(8):
            k1 = (k + 1) & 7
            base = 1 if k == 0 else 0
            c = base + 1 + cost[i + 1][k1]
            h = 1
            for L in range(3, b + 1):
                # копія, що виходить за кінець, обрізається розпаковувачем — довжина не більша за залишок
                v = base + 2 + cost[i + L][k1]
                if v < c:
                    c, h = v, L
            cost[i][k] = c
            how[i][k] = h
    out = bytearray(struct.pack('<I', n))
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


def gr_scan(rom):
    r = bytes(rom)
    if not _gr_has(r):
        return []
    found = {}
    for m in _GR_IMM.finditer(r):
        if m.start() & 1:
            continue
        a = int.from_bytes(m.group(1), 'big')
        if a < 0x200 or a & 1 or a >= len(r):
            continue
        p = m.end() - 4
        if a in found:
            if found[a]:
                found[a][1].append(p)
            continue
        x = gr_decode(r, a)
        # справжні блоки: розмір кратний 4, стиснене коротше за розпаковане
        found[a] = (x, [p]) if x and len(x[0]) >= 16 and not len(x[0]) & 3 and x[1] < len(x[0]) else None
    res = []
    end = 0
    for a in sorted(k for k, v in found.items() if v):
        x, refs = found[a]
        if a < end:
            continue
        res.append([a, len(x[0]), x[1], 'grlz', {'refs': tuple(refs)}])
        end = a + x[1]
    return res


class GameRefugeFmt(MDGameBigFmt):
    """General Chaos: адреси — 32-бітні сталі в коді; Rozpack переписує їх при перенесенні."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = gr_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'grlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = gr_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'grlz', m]]


# розмір читається молодшим байтом уперед (у EA LZSS з тим самим кільцем — старшим, це інший формат)
_GR_LE = bytes.fromhex('342b0002e05a48423413e05a')


def _gr_has(r):
    return _GR_SIG.search(r) is not None and r.find(_GR_LE) >= 0


def detect(rom, platform):
    return platform == 'md' and _gr_has(bytes(rom))


def scan_tables(rom, platform):
    return gr_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return gr_decode(rom, e[0])


def pack(data, kind, meta):
    return gr_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = gr_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'grlz': GameRefugeFmt}
