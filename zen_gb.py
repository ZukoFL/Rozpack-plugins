"""Плагін Rozpack. Konami: Zen: Intergalactic Ninja (Game Boy) — LZSS тайлів і карт.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Konami: Zen: Intergalactic Ninja (GB)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'znlz': 'Konami LZSS (Zen, GB)'}

# =====================================================================
#  LZSS: кільце 1 КБ, заповнене пробілами, запис з $3EE; прапорці від молодшого біта, 1 — байт як є,
#  0 — пара lo, hi: позиція lo | (hi >> 4) << 8, довжина (hi & $0F) + 3. Заголовка немає:
#  розмір задає код (LD BC перед викликом), адресу — LD HL у коді або таблиця за номером рівня,
#  банк — виклик перемикача банку перед тим. Тому — лише заміна на місці.
# =====================================================================
_ZN_DEC = bytes.fromhex('11ee03010000cb38cb1978b72006cd')
_ZN_ENT = _re.compile(rb'\x3e\x01\xea(..)\xaf\xea(..)\x18\x15\xaf\xea\1\x3e\x01\xea\2\x11..\x18\x07\xaf\xea\1\xea\2', _re.S)


def zn_dec(r, p, size, N=1024):
    ring = bytearray(b' ' * N)
    rp = N - 18
    out = bytearray()
    q = p
    flags = nb = 0
    lim = min(len(r), (p // 0x4000 + 1) * 0x4000)
    try:
        while len(out) < size:
            if q >= lim:
                return None
            if nb == 0:
                flags = r[q]
                q += 1
                nb = 8
            bit = flags & 1
            flags >>= 1
            nb -= 1
            if bit:
                b = r[q]
                q += 1
                out.append(b)
                ring[rp] = b
                rp = (rp + 1) % N
            else:
                c, h = r[q], r[q + 1]
                q += 2
                pos = (c | (h >> 4) << 8) % N
                for _ in range((h & 15) + 3):
                    b = ring[pos]
                    pos = (pos + 1) % N
                    out.append(b)
                    ring[rp] = b
                    rp = (rp + 1) % N
                    if len(out) >= size:
                        break
        if q > lim:
            return None
        return bytes(out), q
    except IndexError:
        return None


def zn_enc(data, N=1024):
    d = bytes(data)
    start = N - 18 if N == 1024 else N - 16
    S = b' ' * start + d
    n = len(d)
    INF = 1 << 30
    # кандидати збігів (позиція в S) через хеш трьох байтів
    heads = {}
    ins = 0
    best = [None] * n
    for j in range(n):
        i = start + j
        while ins < i:                      # усе, що вже лежить у кільці (і перекриття)
            heads.setdefault(S[ins:ins + 3], []).append(ins)
            ins += 1
        key = S[i:i + 3]
        bl, bs = 0, 0
        if len(key) == 3:
            tries = 0
            for s in reversed(heads.get(key, ())):
                if s <= i - N or tries > 400:
                    break
                tries += 1
                L = 0
                while L < 18 and j + L < n and S[s + L] == S[i + L]:
                    L += 1
                if L > bl:
                    bl, bs = L, s
                    if L == 18:
                        break
        best[j] = (bl, bs)
    # вартість у бітах: байт 9, посилання 17
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for j in range(n - 1, -1, -1):
        c = cost[j + 1] + 9
        h = None
        bl, bs = best[j]
        for L in range(3, bl + 1):
            v = cost[j + L] + 17
            if v < c:
                c, h = v, (L, bs)
        cost[j] = c
        how[j] = h
    out = bytearray()
    j = 0
    fpos = None
    nb = 8
    while j < n:
        if nb == 8:
            fpos = len(out)
            out.append(0)
            nb = 0
        h = how[j]
        if h is None:
            out[fpos] |= 1 << nb
            out.append(d[j])
            j += 1
        else:
            L, s = h
            pos = s % N
            out += bytes((pos & 0xFF, (pos >> 8) << 4 | (L - 3)))
            j += L
        nb += 1
    return bytes(out)


def _tw(r, t, i):
    return r[t + 2 * i] | r[t + 2 * i + 1] << 8


def zn_scan(rom):
    r = bytes(rom)
    if r.find(_ZN_DEC, 0, 0x4000) < 0:
        return []
    m = _ZN_ENT.search(r, 0, 0x4000)
    if not m:
        return []
    ents = (m.start(), m.start() + 0x0B, m.start() + 0x19)
    nb = len(r) // 0x4000
    bsw = {k.start(): k.group(1)[0] for k in _re.finditer(rb'\x3e(.)\xea\x80\x21\xc9', r[:0x4000], _re.S)}
    found = {}
    # усі таблиці адрес і розмірів (LD HL,t / RST 08 і LD BC,t / RST 18): таблиця закінчується там,
    # де починається наступна
    tabs = sorted({k.group(1)[0] | k.group(1)[1] << 8 for k in _re.finditer(rb'[\x21\x01](..)[\xcf\xdf]', r[:0x4000], _re.S)})

    def tab_end(t0):
        for t in tabs:
            if t > t0:
                return t
        return t0 + 32

    for t in ents:
        for mc in _re.finditer(rb'[\xcd\xc3]' + _re.escape(bytes((t & 0xFF, t >> 8))), r):
            s = mc.start()
            w0 = max(0, s - 48)
            w = r[w0:s]
            hl = None
            for mm in _re.finditer(rb'\x21(..)(\xcf)?', w, _re.S):
                if mm.start() + 3 + (1 if mm.group(2) else 0) <= len(w):
                    hl = (mm.start(), mm.group(1)[0] | mm.group(1)[1] << 8, bool(mm.group(2)))
            if hl is None or hl[0] < len(w) - 16:
                continue
            # розмір: LD BC,n / таблиця слів (LD HL,t / RST 08 / LD B,H / LD C,L) / таблиці байтів (RST 18)
            sz = None
            seg = w[max(0, hl[0] - 14):]
            mb = None
            for mm in _re.finditer(rb'\x01(..)(?!\xdf)', w[hl[0]:], _re.S):
                mb = mm.group(1)[0] | mm.group(1)[1] << 8
            if mb is not None:
                sz = lambda i, v=mb: v
            else:
                mw = _re.search(rb'\x21(..)\xcf\x44\x4d', seg, _re.S)
                m2 = _re.search(rb'\x01(..)\xdf\x0a\x5f.{0,4}\x01(..)\xdf\x0a\x47\x4b', seg, _re.S)
                m3 = _re.search(rb'\x01(..)\xdf\x0a\x4f\x06(.)', w[hl[0]:], _re.S)
                if mw:
                    tt = mw.group(1)[0] | mw.group(1)[1] << 8
                    sz = lambda i, tt=tt: _tw(r, tt, i)
                elif m2:
                    t1 = m2.group(1)[0] | m2.group(1)[1] << 8
                    t2 = m2.group(2)[0] | m2.group(2)[1] << 8
                    sz = lambda i, t1=t1, t2=t2: r[t1 + i] | r[t2 + i] << 8
                elif m3:
                    t1 = m3.group(1)[0] | m3.group(1)[1] << 8
                    hi = m3.group(2)[0]
                    sz = lambda i, t1=t1, hi=hi: r[t1 + i] | hi << 8
            if sz is None:
                continue
            if s >= 0x4000:
                bk = s // 0x4000
            else:
                bk = None
                lo = max(0, s - 96)
                q = r.rfind(b'\xc9', lo, s)        # не заходимо в попередню функцію
                if q >= 0:
                    lo = q + 1
                for mm in _re.finditer(rb'\xcd(..)', r[lo:s], _re.S):
                    a = mm.group(1)[0] | mm.group(1)[1] << 8
                    if a in bsw:
                        bk = bsw[a]
            if bk is None or not 0 < bk < nb:
                continue
            if hl[2]:
                t0 = hl[1]
                if t0 >= 0x4000:
                    continue
                items = []
                for i in range(min(16, (tab_end(t0) - t0) // 2)):
                    a = _tw(r, t0, i)
                    if not 0x4000 <= a < 0x8000:
                        break
                    items.append((i, a, t0 + 2 * i))
            else:
                items = [(0, hl[1], w0 + hl[0] + 1)]
            for i, a, ref in items:
                if not 0x4000 <= a < 0x8000:
                    break
                n = sz(i)
                if not 16 <= n <= 0x2000:
                    break
                o = bk * 0x4000 + (a & 0x3FFF)
                x = zn_dec(r, o, n)
                if not x:
                    break
                old = found.get(o)
                if old is None or n > old[0]:
                    found[o] = (n, x[1] - o)
    out = []
    last = -1
    for o in sorted(found):
        n, cl = found[o]
        if o < last:
            continue
        out.append([o, n, cl, 'znlz', {'n': n}])
        last = o + cl
    return out


class ZNFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреса записана в коді або таблиці без номера банку'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        x = zn_dec(app.rom, e[0], e[1])
        return [e[0], e[1], x[1] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'gb' and r.find(_ZN_DEC, 0, 0x4000) >= 0 and bool(_ZN_ENT.search(r, 0, 0x4000))


def scan_tables(rom, platform):
    return zn_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    n = (e[4] or {}).get('n', e[1])
    x = zn_dec(rom, e[0], n)
    return (x[0], x[1] - e[0]) if x else None


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає код гри.' % n)
    return zn_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'znlz': ZNFmt}
