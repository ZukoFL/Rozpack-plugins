# -*- coding: utf-8 -*-
"""Плагін Rozpack. Heartbeat / Enix: LZSS (Dragon Quest III і Dragon Quest VI, SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Heartbeat (Dragon Quest III, Dragon Quest VI)"
PLATFORMS = ('snes',)
ORDER = 77
FORMATS = {'dqlz': 'Heartbeat LZSS (Dragon Quest III / VI)'}


# =====================================================================
#  Dragon Quest III і VI (SFC): LZSS з кільцевим буфером 1 КБ (заповнений нулями, запис починається з 3BEh).
#  Байт прапорців — молодший біт перший, 1 = байт як є; посилання — 2 байти:
#     позиція в буфері = b0 | (b1 >> 6) << 8, довжина = (b1 & 3Fh) + 3 (3–66).
#  Кінця в потоці немає: гра розпаковує рівно ширина × висота слів (розмір береться із запису таблиці).
#  Таблиці гри: записи з 3-байтовою адресою HiROM ($C0–$FF) і розмірами; адресу таблиці та розмір запису
#  бере службова функція доступу до таблиць (JSL $C9xxxx з параметрами одразу після команди).
#  Тут лежать карти міст, підземель і світу та розкладки вікон/екранів (тайлові карти, не самі тайли:
#  тайли графіки в цій грі не стиснені).
# =====================================================================
_DQ_SIG = _re.compile(rb'\x46\x19\x66\x18\xa5\x19\x4a\xb0\x07\xb7\x00\xc8\x85\x18\xc6\x19\xa5\x18\x4a', _re.S)
_DQ_TAB = _re.compile(rb'\x22..\xc9\x00([\x08\x09])\x00(..)([\xc0-\xff])', _re.S)
_DQ_LAYOUTS = {9: (6, 0, 1), 8: (0, 5, 6)}      # розмір запису: (адреса, ширина, висота)
_DQ_ZERO = {9: 5, 8: 7}                         # байт запису, що завжди 0 або 1
_DQ_RP0 = 0x3BE


def dq_decode(rom, off, nbytes):
    """(дані, довжина стиснених) — розпаковує рівно nbytes байтів (як гра), або None."""
    n = len(rom)
    ring = bytearray(0x400)
    rp = _DQ_RP0
    out = bytearray()
    i = off
    try:
        while len(out) < nbytes:
            fl = rom[i]
            i += 1
            for k in range(8):
                if len(out) >= nbytes:
                    break
                if fl >> k & 1:
                    b = rom[i]
                    i += 1
                    out.append(b)
                    ring[rp] = b
                    rp = (rp + 1) & 0x3FF
                else:
                    b0, b1 = rom[i], rom[i + 1]
                    i += 2
                    s = b0 | (b1 >> 6) << 8
                    for _ in range((b1 & 0x3F) + 3):
                        b = ring[s]
                        s = (s + 1) & 0x3FF
                        out.append(b)
                        ring[rp] = b
                        rp = (rp + 1) & 0x3FF
                        if len(out) >= nbytes:
                            break
    except IndexError:
        return None
    if i > n:
        return None
    return bytes(out), i - off


def dq_encode(data):
    """Оптимальний розбір: історія = 1 КБ нулів (початковий стан буфера) + дані, відстані 1–1024."""
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    H = bytes(0x400) + d
    Z = 0x400
    INF = 1 << 40
    bl = [0] * n
    bd = [0] * n
    heads = {}
    prev = [-1] * len(H)

    def add(p):
        if p + 3 <= len(H):
            k = H[p:p + 3]
            prev[p] = heads.get(k, -1)
            heads[k] = p
    for p in range(0, Z):                 # нулі початкового буфера теж можна копіювати
        add(p)
    for i in range(n):
        p = Z + i
        lim = min(66, n - i)
        best = bdist = 0
        if lim >= 3:
            j = heads.get(H[p:p + 3], -1)
            steps = 0
            while j >= 0 and p - j <= 0x400 and steps < 2200:
                if best < 3 or (H[j + best] == H[p + best] and H[j:j + best] == H[p:p + best]):
                    m = best if best > 3 else 3
                    while m < lim and H[j + m] == H[p + m]:
                        m += 1
                    if m > best:
                        best, bdist = m, p - j
                        if m == lim:
                            break
                j = prev[j]
                steps += 1
        bl[i], bd[i] = best, bdist
        add(p)
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    toks = []
    i = 0
    while i < n:
        L = how[i]
        if L == 1:
            toks.append((1, d[i:i + 1]))
        else:
            s = (_DQ_RP0 + i - bd[i]) & 0x3FF
            toks.append((0, bytes((s & 0xFF, ((s >> 8) << 6) | (L - 3)))))
        i += L
    out = bytearray()
    for g in range(0, len(toks), 8):
        grp = toks[g:g + 8]
        out.append(sum(t[0] << k for k, t in enumerate(grp)))
        for t in grp:
            out += t[1]
    return bytes(out)


def _dq_off(p, hdr, n):
    o = (p & 0x3FFFFF) + hdr
    return o if p >> 22 == 3 and o < n else None


def _dq_tables(r, hdr):
    """[(позиція запису, розмір запису)] — кандидати таблиць із параметрів функцій доступу."""
    seen = set()
    for m in _DQ_TAB.finditer(r, hdr, min(len(r), hdr + 0x100000)):
        size = m.group(1)[0]
        a = m.group(2)[0] | m.group(2)[1] << 8 | m.group(3)[0] << 16
        o = _dq_off(a, hdr, len(r))
        if o is not None:
            seen.add((o, size))
    return sorted(seen)


def _dq_parse(r, hdr, base, size):
    """{адреса блоку: [(позиція вказівника, слів)]} для таблиці або {}."""
    po, wo, ho = _DQ_LAYOUTS[size]
    recs = {}
    j = base
    n = len(r)
    k = 0
    while j + size <= n and k < 8192:
        p = r[j + po] | r[j + po + 1] << 8 | r[j + po + 2] << 16
        o = _dq_off(p, hdr, n)
        if r[j + _DQ_ZERO[size]] > 1:       # службовий байт запису (0/1); інакше таблиця скінчилася
            o = None
        if o is None:
            if any(r[j:j + size]) and k:
                break
        else:
            recs.setdefault(o, []).append((j + po, r[j + wo] * r[j + ho]))
        j += size
        k += 1
    return recs


def dq_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    if not _DQ_SIG.search(r, hdr, min(len(r), hdr + 0x100000)):
        return []
    got = {}
    for base, size in _dq_tables(r, hdr):
        recs = _dq_parse(r, hdr, base, size)
        if len(recs) < 4:
            continue
        ps = sorted(recs)
        nxt = dict(zip(ps, ps[1:]))
        blocks = {}
        exact = 0
        for o in ps:
            sizes = sorted({w for _, w in recs[o] if w}, reverse=True)
            lim = nxt.get(o, len(r)) - o
            pick = None
            for w in sizes:
                x = dq_decode(r, o, 2 * w)
                if x and x[1] <= lim:
                    # рівно до наступного блоку або далі лише нулі (запас після перепакування)
                    if x[1] == lim or (lim - x[1] < 0x1000 and not any(r[o + x[1]:o + lim])):
                        pick = (w, x)
                        exact += 1
                        break
                    if pick is None:
                        pick = (w, x)
            if pick:
                blocks[o] = pick
        if exact < max(4, len(ps) * 3 // 4):
            continue
        for o, (w, x) in blocks.items():
            if o in got:
                continue
            got[o] = [o, len(x[0]), x[1], 'dqlz',
                      {'refs': tuple(p for p, _ in recs[o]), 'words': w}]
    res = []
    last = -1
    for o in sorted(got):
        if o < last:
            continue
        res.append(got[o])
        last = o + got[o][2]
    return res


class DQFmt(Fmt):
    """Dragon Quest III: адреса блоку — у записах таблиць гри (3 байти HiROM); перенести можна в межах 4 МБ."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def pack_for(self, rom, e, data):
        return dq_encode(data)

    def extra_warnings(self, dlg, d):
        w = self._meta(dlg.entry).get('words')
        if w and len(d) < 2 * w:
            return ['Гра розпаковує рівно %d байтів (розмір із таблиці): даних менше — решта буде сміттям.' % (2 * w)]
        return None

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._meta(dlg.entry).get('refs'):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        n = 0
        for p in self._meta(entry).get('refs', ()):
            if p not in ptrs:
                continue
            app.rom[p] = o & 0xFF
            app.rom[p + 1] = (o >> 8) & 0xFF
            app.rom[p + 2] = 0xC0 | (o >> 16)
            n += 1
        return n

    def _probe(self, app, off, e):
        m = self._meta(e)
        w = m.get('words')
        x = dq_decode(app.rom, off, 2 * w) if w else None
        return [off, len(x[0]), x[1], 'dqlz', m] if x else None

    def reprobe(self, app, e):
        return self._probe(app, e[0], e)

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._probe(app, target, entry)
        return [x] if x else []


def detect(rom, platform):
    if platform != 'snes':
        return False
    r = bytes(rom)
    hdr = snes_copier_header(r)
    return _DQ_SIG.search(r, hdr, min(len(r), hdr + 0x100000)) is not None


def scan_tables(rom, platform):
    return dq_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
    w = m.get('words')
    if not w:
        return None
    return dq_decode(rom, e[0], 2 * w)


def pack(data, kind, meta):
    return dq_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'dqlz': DQFmt}
