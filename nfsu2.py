"""Плагін Rozpack. Pocketeers / EA: Need for Speed: Underground 2 (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Need for Speed: Underground 2 (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'nfsz': 'NFS Underground 2: LZ77 у таблицях зображень'}

# =====================================================================
#  Зображення (екрани 240×160 по 8 біт, спрайти, текстури) описані таблицями записів по 0x24 байти:
#    [номер 16][прапорці 16: 0x40 — стиснено][4 байти][зсув 32 від бази банку][ширина 16][висота 16]…
#  База банку — адреса в коді гри (у цій версії 0x150138 і 0x1F51A4). Стиснені дані — LZ77 у форматі
#  BIOS ([10][розмір 24] + потік), але розпаковувач гри власний: кільцевий буфер 4 КБ, заповнений
#  0xFF, тож посилання «до початку» дають 0xFF. Пакувальник плагіна теж ними користується
#  (оптимальний розбір), тож стискає не гірше за оригінал. Вказівників на блоки немає — плагін переписує
#  зсув у записі таблиці, тож блок можна переносити (після бази банку).
# =====================================================================
_NF_TITLES = (b'NFSUG2',)


def nf_dec(r, o, maxout=0x40000):
    """(дані, довжина стисненого) або None."""
    if o + 4 > len(r) or r[o] != 0x10:
        return None
    n = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
    if not 0 < n <= maxout:
        return None
    ring = bytearray(b'\xff' * 0x1000)
    rp = 0xFEE
    out = bytearray()
    p = o + 4
    try:
        while len(out) < n:
            f = r[p]
            p += 1
            for _ in range(8):
                if len(out) >= n:
                    break
                if f & 0x80:
                    b1, b2 = r[p], r[p + 1]
                    p += 2
                    d = ((b1 & 15) << 8 | b2) + 1
                    for _k in range((b1 >> 4) + 3):
                        c = ring[(rp - d) & 0xFFF]
                        out.append(c)
                        ring[rp] = c
                        rp = (rp + 1) & 0xFFF
                else:
                    c = r[p]
                    p += 1
                    out.append(c)
                    ring[rp] = c
                    rp = (rp + 1) & 0xFFF
                f = (f << 1) & 0xFF
    except IndexError:
        return None
    return bytes(out[:n]), p - o


def nf_enc(data, depth=2048):
    """Оптимальний за довжиною LZ77 (формат BIOS) з урахуванням кільця гри, заповненого 0xFF:
    збіг може брати байти «до початку» (там 0xFF)."""
    d = bytes(data)
    n = len(d)
    K = 0xFEE                                     # стільки байтів 0xFF доступні перед даними
    buf = b'\xff' * K + d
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
                while j >= 0 and i - j <= 4096 and cnt < depth:
                    if buf[j + bl] == buf[i + bl] if bl < lim else False:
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
    out = bytearray((0x10, n & 255, n >> 8 & 255, n >> 16 & 255))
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
                out.append(d[i])
                i += 1
            else:
                f |= 0x80 >> k
                dd = best_d[i] - 1
                out.append((l - 3) << 4 | dd >> 8)
                out.append(dd & 255)
                i += l
        out[fp] = f
    return bytes(out)


def _rec_ok(r, q):
    if q + 0x24 > len(r):
        return False
    fl = r[q + 2] | r[q + 3] << 8
    off = struct.unpack_from('<I', r, q + 8)[0]
    w, h = struct.unpack_from('<HH', r, q + 0xC)
    return off < len(r) and 0 < w <= 1024 and 0 < h <= 1024 and not fl & 0xFF00 and r[q + 0x12] < 2 and r[q + 0x13] < 2


def _tables(r):
    out = []
    n = len(r)
    q = 0
    while q < n - 0x24 * 4:
        if _rec_ok(r, q) and _rec_ok(r, q + 0x24) and _rec_ok(r, q + 0x48) and _rec_ok(r, q + 0x6C):
            s = q
            while _rec_ok(r, q):
                q += 0x24
            out.append((s, (q - s) // 0x24))
        else:
            q += 4
    return out


def _sizes(w, h):
    return (w * h, w * h // 2, w * h * 2)


def nf_scan(rom):
    r = bytes(rom)
    n = len(r)
    tabs = _tables(r)
    comp = []
    for s, k in tabs:
        for i in range(k):
            q = s + 0x24 * i
            if r[q + 2] & 0x40:
                off = struct.unpack_from('<I', r, q + 8)[0]
                w, h = struct.unpack_from('<HH', r, q + 0xC)
                comp.append((q, off, w, h))
    if not comp:
        return []
    # бази банків: голосування за збігом заголовка [10][розмір] (розмір = ширина×висота)
    hdr = {}
    p = r.find(b'\x10')
    while p >= 0:
        if p + 4 <= n:
            hdr.setdefault(r[p + 1] | r[p + 2] << 8 | r[p + 3] << 16, []).append(p)
        p = r.find(b'\x10', p + 1)
    votes = {}
    for q, off, w, h in comp:
        for sz in set(_sizes(w, h)):
            for P in hdr.get(sz, ())[:400]:
                if P >= off:
                    votes[P - off] = votes.get(P - off, 0) + 1
    bases = sorted((b for b, v in votes.items() if v >= 3), key=lambda b: -votes[b])[:8]
    found = {}
    for q, off, w, h in comp:
        for B in bases:
            P = B + off
            if P + 4 <= n and r[P] == 0x10 and (r[P + 1] | r[P + 2] << 8 | r[P + 3] << 16) in _sizes(w, h):
                if P not in found:
                    x = nf_dec(r, P)
                    if not x:
                        continue
                    found[P] = [x, []]
                found[P][1].append((q + 8, B))
                break
    out = []
    starts = sorted(found)
    for k, P in enumerate(starts):
        x, sl = found[P]
        cl = x[1]
        e = (cl + 3) & ~3
        if P + e <= n and not any(r[P + cl:P + e]):
            cl = e
        # пакувальник гри інколи «зекономив» останній байт: він збігається з першим байтом
        # наступного блоку — місце для блоку тоді лише до початку наступного
        if k + 1 < len(starts) and P + cl > starts[k + 1]:
            cl = starts[k + 1] - P
        out.append([P, len(x[0]), cl, 'nfsz', {'slots': [s for s, _b in sl], 'bases': [b for _s, b in sl],
                                               'n': len(x[0])}])
    return out


class NFFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt == dlg.entry[0]:
            return None
        if tgt < max(m.get('bases', [0])):
            return ('Блок задано зсувом від бази банку: оберіть адресу після 0x%X.' % max(m.get('bases', [0])), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        bk = dict(zip(m.get('slots', []), m.get('bases', [])))
        k = 0
        for p in ptrs:
            if p in bk and target >= bk[p]:
                struct.pack_into('<I', app.rom, p, target - bk[p])
                k += 1
        return k


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xA6]) in _NF_TITLES


def scan_tables(rom, platform):
    return nf_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = nf_dec(rom, e[0])
    if not x:
        return None
    return x[0], (e[2] if len(e) > 2 and e[2] else x[1])


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задають ширина й висота в таблиці.' % n)
    return nf_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    x = nf_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'nfsz': NFFmt}
