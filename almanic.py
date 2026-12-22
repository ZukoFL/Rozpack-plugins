# -*- coding: utf-8 -*-
"""Плагін Rozpack. Almanic: LZSS графіки E.V.O.: Search for Eden (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Almanic (E.V.O.)'
PLATFORMS = ('snes',)
ORDER = 77
FORMATS = {'evlz': 'Almanic LZSS (E.V.O.: Search for Eden)'}


# =====================================================================
#  Таблиця ресурсів: список банків (N байтів) і одразу за ним список u16-адрес (N слів).
#  Код розпаковувача ($88:8000) читає її командами LDA $BBLLHH,X — звідти беремо адреси таблиць.
#  Ресурс: [H][u16 розмір]; H & 7F — найменша довжина копії (зазвичай 3), H & 80 — дозволено
#  довгі копії. Далі байт-прапорці (молодший біт першим): 1 — байт як є, 0 — слово W:
#  копія (W >> 12) + мін. довжина байтів з відстані (W & FFF) + 1; якщо W >> 12 = 15 і H & 80 —
#  ще байт, який додається до довжини.
#  Розпаковувач читає блок у межах одного банку, тому блок не може перетинати межу 32 КБ.
# =====================================================================
_TAB_RE = _re.compile(rb'\xbf(...)\x85\xf8\xc2\x20\x68\x48\x29\xff\x0f\x0a\xaa\xbf(...)\x85\xf0', _re.S)
_MAXSIZE = 0xFFFF


def ev_decode(r, p):
    """(дані, кінець) або None."""
    n = len(r)
    if p + 4 > n:
        return None
    h = r[p]
    ml = h & 0x7F
    ext = h & 0x80
    if not 2 <= ml <= 4:
        return None
    size = r[p + 1] | r[p + 2] << 8
    if size < 16:
        return None
    q = p + 3
    out = bytearray()
    k = 8
    fl = 0
    try:
        while len(out) < size:
            if k == 8:
                fl = r[q]
                q += 1
                k = 0
            k += 1
            b = fl & 1
            fl >>= 1
            if b:
                out.append(r[q])
                q += 1
            else:
                W = r[q] | r[q + 1] << 8
                q += 2
                f = W >> 12
                L = f + ml
                if f == 15 and ext:
                    L += r[q]
                    q += 1
                s = len(out) - ((W & 0xFFF) + 1)
                if s < 0:
                    return None
                L = min(L, size - len(out))
                for i in range(L):
                    out.append(out[s + i])
    except IndexError:
        return None
    return bytes(out), q


def ev_encode(data, h=0x83):
    d = bytes(data)
    n = len(d)
    if not 16 <= n <= _MAXSIZE:
        raise ValueError('Розмір даних — від 16 до %d байт.' % _MAXSIZE)
    ml = h & 0x7F
    ext = h & 0x80
    maxl = ml + 15 + (255 if ext else 0)
    heads = {}
    cand = [None] * n
    for i in range(n):
        if i + ml <= n:
            key = d[i:i + ml]
            lst = heads.get(key)
            if lst:
                lim = min(maxl, n - i)
                bl = 0
                bd = 0
                for s in reversed(lst):
                    if i - s > 4096:
                        break
                    if bl and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = ml
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, i - s
                        if L == lim:
                            break
                cand[i] = (bl, bd)
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        hw = 1
        cd = cand[i]
        if cd:
            for L in range(ml, cd[0] + 1):
                bits = 25 if (ext and L >= ml + 15) else 17
                v = bits + cost[i + L]
                if v < c:
                    c, hw = v, L
        cost[i] = c
        how[i] = hw
    out = bytearray((h, n & 0xFF, n >> 8))
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                f |= 1 << k
                out.append(d[i])
                i += 1
            else:
                x = cand[i][1] - 1
                c = L - ml
                if ext and c >= 15:
                    out += struct.pack('<H', 0xF000 | x) + bytes((c - 15,))
                else:
                    out += struct.pack('<H', (c << 12) | x)
                i += L
        out[fp] = f
    return bytes(out)


def _lorom(a24):
    b = (a24 >> 16) & 0x7F
    a = a24 & 0xFFFF
    return b * 0x8000 + a - 0x8000 if a >= 0x8000 else None


def _table(r):
    """(файл. зсув списку банків, файл. зсув списку адрес, N) або None."""
    hdr = snes_copier_header(r)
    m = _TAB_RE.search(r)
    if not m:
        return None
    bk = _lorom(int.from_bytes(m.group(1), 'little'))
    ad = _lorom(int.from_bytes(m.group(2), 'little'))
    if bk is None or ad is None:
        return None
    N = ad - bk
    if not 1 <= N <= 0x800:
        return None
    return bk + hdr, ad + hdr, N


def ev_scan(rom):
    r = bytes(rom)
    t = _table(r)
    if not t:
        return []
    hdr = snes_copier_header(r)
    bk, ad, N = t
    refs = {}
    for i in range(N):
        a = r[ad + 2 * i] | r[ad + 2 * i + 1] << 8
        if a < 0x8000:
            continue
        p = _lorom(r[bk + i] << 16 | a)
        if p is None:
            continue
        refs.setdefault(p + hdr, []).append(i)
    res = []
    for p in sorted(refs):
        x = ev_decode(r, p)
        if not x:
            continue
        if (x[1] - 1 - hdr) // 0x8000 != (p - hdr) // 0x8000:
            continue
        res.append([p, len(x[0]), x[1] - p, 'evlz', {'idx': refs[p], 'h': r[p]}])
    return res


class EVFmt(Fmt):
    """E.V.O.: адреса ресурсу — банк і u16-адреса в таблиці ресурсів; блок можна перенести в будь-яке
    вільне місце ROM, якщо він не перетинає межу 32-КБ банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        t = _table(bytes(app.rom))
        if not t:
            return []
        return [t[1] + 2 * i for i in self._meta(e).get('idx', [])]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x8000

    def in_place(self, dlg):
        return False

    def pack_for(self, rom, e, data):
        return ev_encode(data, self._meta(e).get('h', 0x83) | 0)

    def _free(self, rom, need):
        """Вільне місце (заповнене FF або 00) у межах одного банку, з кінця ROM."""
        hdr = snes_copier_header(bytes(rom))
        n = len(rom)
        for b in range(n - 0x8000, hdr - 1, -0x8000):
            end = b + 0x8000
            fill = rom[end - 1]
            if fill not in (0, 0xFF):
                continue
            s = end
            while s > b and rom[s - 1] == fill:
                s -= 1
            s += 16
            if s + need <= end:
                return s
        return None

    def free_target(self, dlg):
        rom = dlg.app.rom
        need = len(self.pack_for(rom, dlg.entry, dlg.cur_data()))
        return self._free(rom, need)

    def target_problem(self, dlg, tgt):
        rom = dlg.app.rom
        e = dlg.entry
        if tgt == e[0]:
            return None
        hdr = snes_copier_header(bytes(rom))
        n = len(self.pack_for(rom, e, dlg.cur_data()))
        if tgt < hdr or (tgt - hdr) // 0x8000 != (tgt + n - 1 - hdr) // 0x8000:
            return ('Блок не може перетинати межу 32-КБ банку: розпаковувач читає його в межах одного банку.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        t = _table(bytes(app.rom))
        if not t:
            return 0
        bk, ad, N = t
        hdr = snes_copier_header(bytes(app.rom))
        o = target - hdr
        bank = 0x80 | (o // 0x8000)
        addr = 0x8000 + o % 0x8000
        k = 0
        for i in self._meta(entry).get('idx', []):
            app.rom[bk + i] = bank
            struct.pack_into('<H', app.rom, ad + 2 * i, addr)
            k += 1
        return k

    def reprobe(self, app, e):
        x = ev_decode(app.rom, e[0])
        if not x:
            return None
        m = dict(self._meta(e))
        m['h'] = app.rom[e[0]]
        return [e[0], len(x[0]), x[1] - e[0], 'evlz', m]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = ev_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._meta(entry))
        m['h'] = app.rom[target]
        return [[target, len(x[0]), x[1] - target, 'evlz', m]]


def detect(rom, platform):
    return platform == 'snes' and _table(bytes(rom)) is not None


def scan_tables(rom, platform):
    return ev_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = ev_decode(rom, e[0])
    if not x:
        return None
    return x[0], x[1] - e[0]


def pack(data, kind, meta):
    h = meta.get('h', 0x83) if isinstance(meta, dict) else 0x83
    return ev_encode(data, h)


def probe_block(rom, off, kind, max_size, strict):
    x = ev_decode(rom, off)
    if not x:
        return None
    return x[0], x[1] - off


BEHAVIORS = {'evlz': EVFmt}
