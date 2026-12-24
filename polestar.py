# -*- coding: utf-8 -*-
"""Плагін Rozpack. Polestar: LZSS Magical Pop'n (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Polestar (Magical Pop'n)"
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'pslz': "Polestar LZSS (Magical Pop'n)"}

# =====================================================================
#  Magical Pop'n (SNES, LoROM). Блок: [стиснутий розмір u32][розпакований розмір u32] + LZSS Окумури
#  (прапорці молодшим бітом першим, 1 — байт як є; копія — 2 байти: позиція 12 біт, довжина 3–18).
#  Кільце 4 КБ заповнене заздалегідь: кожне значення 0…255 по 13 разів, потім 0…255, 255…0, 128 нулів і
#  110 пробілів; запис з $FEE. Розпаковувач $80B7C6 (у WRAM) / $80B797 (у VRAM) читає блок через Y у
#  банку DB — блок не може перетинати межу 32-КБ банку LoROM.
#  Блоки шукаємо за заголовком (стиснутий розмір має точно збігтися з прочитаним), адреси — 4-байтові
#  записи [адреса][банк][0] у таблицях гри: такі блоки можна переносити.
# =====================================================================
_PS_DEC = bytes.fromhex('5aa20010a9009500950195029503950495059506')


def _ps_ring():
    r = bytearray()
    for b in range(256):
        r += bytes((b,)) * 13
    r += bytes(range(256)) + bytes(range(255, -1, -1)) + bytes(128) + b'\x20' * 110
    return r + bytes(0x12)


_PS_RING = bytes(_ps_ring())


def ps_decode(r, p, maxout=0x20000):
    try:
        if r[p + 2] or r[p + 3] or r[p + 6] or r[p + 7]:
            return None
        size = r[p + 4] | r[p + 5] << 8
        if not size or size > maxout:
            return None
        ring = bytearray(_PS_RING)
        w = 0xFEE
        q = p + 8
        out = bytearray()
        fl = fc = 0
        while len(out) < size:
            if not fc:
                fl = r[q]
                q += 1
                fc = 8
            fc -= 1
            bit = fl & 1
            fl >>= 1
            if bit:
                v = r[q]
                q += 1
                out.append(v)
                ring[w] = v
                w = (w + 1) & 0xFFF
            else:
                lo = r[q]
                hi = r[q + 1]
                q += 2
                pos = lo | (hi & 0xF0) << 4
                for i in range((hi & 15) + 3):
                    if len(out) >= size:
                        break
                    v = ring[(pos + i) & 0xFFF]
                    out.append(v)
                    ring[w] = v
                    w = (w + 1) & 0xFFF
        return bytes(out), q - p
    except IndexError:
        return None


def ps_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    # віртуальний потік: початкове кільце (позиції $FEE…$FFF, потім 0…$FED), далі дані
    V = _PS_RING[0xFEE:] + _PS_RING[:0xFEE] + d
    B = 4096
    head = {}
    prev = [-1] * len(V)
    for j in range(B):
        k = V[j:j + 3]
        prev[j] = head.get(k, -1)
        head[k] = j
    best = [None] * n
    for i in range(n):
        a = B + i
        bl = 0
        bj = -1
        if i + 2 < n:
            maxl = min(18, n - i)
            j = head.get(V[a:a + 3], -1)
            tries = 4096
            while j >= 0 and a - j <= 4096 and tries:
                tries -= 1
                if bl < maxl and V[j + bl] == V[a + bl]:
                    l = 0
                    while l < maxl and V[j + l] == V[a + l]:
                        l += 1
                    if l > bl:
                        bl, bj = l, j
                        if l == maxl:
                            break
                j = prev[j]
        best[i] = (bl, bj) if bl >= 3 else None
        k = V[a:a + 3]
        if len(k) == 3:
            prev[a] = head.get(k, -1)
            head[k] = a
    cost = [0] * (n + 1)
    ch = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        k = 0
        if best[i]:
            for l in range(3, best[i][0] + 1):
                v = cost[i + l] + 17
                if v < c:
                    c = v
                    k = l
        cost[i] = c
        ch[i] = k
    body = bytearray()
    i = 0
    fpos = -1
    fc = 8
    while i < n:
        if fc == 8:
            fpos = len(body)
            body.append(0)
            fc = 0
        l = ch[i]
        if l:
            pos = (best[i][1] + 0xFEE) & 0xFFF
            body.append(pos & 0xFF)
            body.append((pos >> 4) & 0xF0 | (l - 3))
            i += l
        else:
            body[fpos] |= 1 << fc
            body.append(d[i])
            i += 1
        fc += 1
    return struct.pack('<II', len(body), n) + bytes(body)


def ps_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_PS_DEC, 0, min(len(b), 0x20000)) < 0:
        return []
    n = len(b)
    hits = []
    p = 0
    while p < n - 8:
        if not (b[p + 2] | b[p + 3] | b[p + 6] | b[p + 7]):
            cs = b[p] | b[p + 1] << 8
            us = b[p + 4] | b[p + 5] << 8
            if 8 < cs <= us and us >= 32 and p + 8 + cs <= n and (p >> 15) == ((p + 7 + cs) >> 15):
                x = ps_decode(b, p)
                if x and x[1] == cs + 8:
                    hits.append([p, len(x[0]), x[1]])
                    p += x[1]
                    continue
        p += 1
    keys = {}
    for o, _s, _c in hits:
        a = 0x8000 | (o & 0x7FFF)
        keys[bytes((a & 0xFF, a >> 8, o >> 15, 0))] = o
    refs = {}
    for m in _re.finditer(rb'(?=(..[\x00-\x7f]\x00))', b, _re.S):
        o = keys.get(m.group(1))
        if o is not None:
            refs.setdefault(o, []).append(hdr + m.start())
    return [[hdr + o, s, c, 'pslz', {'n': s, 'refs': tuple(refs.get(o, ()))}] for o, s, c in hits]


class PolestarFmt(Fmt):
    """Блок з адресою в таблиці гри можна переносити (у межах одного 32-КБ банку LoROM)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._m(e).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x8000

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        o = tgt - snes_copier_header(dlg.app.rom)
        if o >= 0x400000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x8000 | (o & 0x7FFF)
        k = 0
        for q in self._m(entry).get('refs', ()):
            if q in ptrs:
                app.rom[q:q + 3] = bytes((a & 0xFF, a >> 8, o >> 15))
                k += 1
        return k

    def reprobe(self, app, e):
        x = ps_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'pslz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ps_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._m(entry))
        if target != entry[0]:
            m['refs'] = tuple(q for q in m.get('refs', ()) if q in ptrs)
        return [[target, len(x[0]), x[1], 'pslz', m]]


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_PS_DEC, 0, 0x20200) >= 0


def scan_tables(rom, platform):
    return ps_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ps_decode(rom, e[0])


def pack(data, kind, meta):
    nn = (meta or {}).get('n')
    if nn is not None and len(data) != nn:
        raise ValueError('Розмір має бути рівно %d байтів (стільки чекає гра).' % nn)
    return ps_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = ps_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'pslz': PolestarFmt}
