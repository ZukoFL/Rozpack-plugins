"""Плагін Rozpack. Capcom: The Little Mermaid (Game Boy) — RLE тайлів і карт.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Capcom: The Little Mermaid (GB)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'lmrl': 'Capcom RLE (The Little Mermaid, GB)'}

# =====================================================================
#  Потік: байт c; c < $80 — c байтів як є; c ≥ $80 — (c & $7F) повторів наступного байта (0 означає 256).
#  Кінця немає: скільки байтів розпакувати, задає код (LD BC перед викликом розпаковувача).
#  Адреса потоку — LD HL у коді або слово в таблиці рівнів; банк — LD A,bb / CALL перемикача банку
#  перед викликом. Ті самі адреси трапляються в різних банках, тому — лише заміна на місці.
# =====================================================================
_LM_DEC = _re.compile(rb'\x7e\xcb\x7f\x28\x09\xcb\xbf\xcd..\x18\xf4\xc1\xc9\xc5\x47\x23\xf3\x7e\xcd', _re.S)
_LM_BANK = bytes.fromhex('f3ea0021ea00c1fbc9')


def lm_dec(r, p, n):
    """(дані, кінець, перебіг) або None — потік має лежати в одному банку."""
    out = bytearray()
    lim = min(len(r), (p // 0x4000 + 1) * 0x4000)
    while len(out) < n:
        if p >= lim:
            return None
        c = r[p]
        p += 1
        k = (c & 0x7F) or 256
        if c & 0x80:
            if p >= lim:
                return None
            out += bytes((r[p],)) * k
            p += 1
        else:
            if p + k > lim:
                return None
            out += r[p:p + k]
            p += k
    return bytes(out[:n]), p, len(out) - n


def lm_enc(data):
    d = bytes(data)
    N = len(d)
    INF = 1 << 60
    run = [1] * (N + 1)
    for i in range(N - 2, -1, -1):
        run[i] = run[i + 1] + 1 if d[i] == d[i + 1] else 1
    cost = [INF] * (N + 1)
    how = [None] * (N + 1)
    cost[N] = 0
    for i in range(N - 1, -1, -1):
        best, h = INF, None
        rl = min(run[i], 127)
        if rl >= 2:
            for L in range(2, rl + 1):
                v = 2 + cost[i + L]
                if v < best:
                    best, h = v, ('r', L)
        for L in range(1, min(127, N - i) + 1):
            v = 1 + L + cost[i + L]
            if v < best:
                best, h = v, ('l', L)
        cost[i], how[i] = best, h
    out = bytearray()
    i = 0
    while i < N:
        t, L = how[i]
        if t == 'r':
            out += bytes((0x80 | L, d[i]))
        else:
            out.append(L)
            out += d[i:i + L]
        i += L
    return bytes(out)


def lm_scan(rom):
    r = bytes(rom)
    m = _LM_DEC.search(r, 0, 0x4000)
    bsw = r.find(_LM_BANK, 0, 0x4000)
    if not m or bsw < 0:
        return []
    dec = m.start()
    nb = len(r) // 0x4000
    call = _re.compile(rb'[\xcd\xc3]' + _re.escape(bytes((dec & 0xFF, dec >> 8))))
    bset = _re.compile(rb'\x3e(.)[\xcd\xc3]' + _re.escape(bytes((bsw & 0xFF, bsw >> 8))), _re.S)
    found = {}
    for mc in call.finditer(r):
        s = mc.start()
        w0 = max(0, s - 48)
        w = r[w0:s]
        hl = None
        for mm in _re.finditer(rb'\x21(..)', w, _re.S):
            hl = (mm.start(), mm.group(1)[0] | mm.group(1)[1] << 8, w0 + mm.start() + 1)
        for mm in _re.finditer(rb'\xfa(..)\x6f\xfa(..)\x67', w, _re.S):
            a = mm.group(1)[0] | mm.group(1)[1] << 8
            a2 = mm.group(2)[0] | mm.group(2)[1] << 8
            if a2 == a + 1 and a < 0x4000 and (hl is None or mm.start() > hl[0]):
                hl = (mm.start(), r[a] | r[a + 1] << 8, a)
        bc = None
        for mm in _re.finditer(rb'\x01(..)', w, _re.S):
            if hl is None or mm.start() > hl[0] - 6:
                bc = mm.group(1)[0] | mm.group(1)[1] << 8
        if hl is None or bc is None or not 0x4000 <= hl[1] < 0x8000 or not 0 < bc <= 0x2000:
            continue
        a = hl[1]
        if s >= 0x4000:
            bk = s // 0x4000
        else:
            bk = None
            for mm in bset.finditer(r, max(0, s - 600), s):
                bk = mm.group(1)[0]
        cand = []
        if bk is not None and 0 < bk < nb:
            o = bk * 0x4000 + (a & 0x3FFF)
            x = lm_dec(r, o, bc)
            if x and x[2] <= 2:
                cand = [(o, x)]
        if not cand:
            for b in range(1, nb):
                o = b * 0x4000 + (a & 0x3FFF)
                x = lm_dec(r, o, bc)
                if x and x[2] == 0:
                    cand.append((o, x))
            if len(cand) != 1:
                continue
        o, x = cand[0]
        old = found.get(o)
        if old and old[0] != bc:
            if bc < old[0]:
                continue
        found[o] = (bc, x[1] - o)
    out = []
    last = -1
    for o in sorted(found):
        n, cl = found[o]
        if o < last:
            continue
        out.append([o, n, cl, 'lmrl', {'n': n}])
        last = o + cl
    return out


class LMFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреса записана в коді без номера банку (та сама адреса — в різних банках)'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        x = lm_dec(app.rom, e[0], e[1])
        return [e[0], e[1], x[1] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'gb' and bool(_LM_DEC.search(r, 0, 0x4000)) and r.find(_LM_BANK, 0, 0x4000) >= 0


def scan_tables(rom, platform):
    return lm_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    n = (e[4] or {}).get('n', e[1])
    x = lm_dec(rom, e[0], n)
    return (x[0], x[1] - e[0]) if x else None


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає код гри.' % n)
    return lm_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'lmrl': LMFmt}
