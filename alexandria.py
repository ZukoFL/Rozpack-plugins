# -*- coding: utf-8 -*-
"""Плагін Rozpack. Alexandria: стиснення ресурсів Demolition Man (Mega Drive і SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Alexandria'
PLATFORMS = ('md', 'snes')
ORDER = 69
FORMATS = {'alxlz': 'Alexandria LZ', 'alxrl': 'Alexandria RLE (SNES)'}


# =====================================================================
#  Ресурс: [тип (байт)] [байт] [розмір розпакованого (u32 BE)] [дані]. Тип 1 — без стиснення,
#  тип 5 — LZ (розпаковувач у ROM — 0x1FE1AC, ресурси завантажує 0x1FE0A2).
#  Потік LZ складається з символів 0…0x1FE: байт < FF — символ, FF xx — символ FF+xx.
#    [розмір: 2 символи, старший і молодший] далі:
#    < 100 — байт; 100 Lc Dc — копія Lc+4 байт з відстані Dc; 101 Lc Dh Dl — відстань (Dh<<8)|Dl;
#    102 Lh Ll Dc — копія ((Lh<<8)|Ll)+0x103 байт; 103 Lh Ll Dh Dl;
#    більші символи — повтор попередньої копії (довжина й відстань ті самі).
# =====================================================================
_ALX_SIG = bytes.fromhex('121052910c4100ff660c205142411210064100ff')   # читання символу (FF xx → FF+xx)


def _alx_stream(r, p0, size_lim):
    p = p0

    def sym():
        nonlocal p
        b = r[p]
        p += 1
        if b == 0xFF:
            b = r[p] + 0xFF
            p += 1
        return b
    size = ((sym() << 8) | sym()) & 0xFFFF
    if size > size_lim:
        return None
    out = bytearray()
    rem = size
    ln = d = None
    while rem:
        s = sym()
        if s < 0x100:
            out.append(s)
            rem -= 1
            continue
        if s == 0x100:
            ln = sym() + 4
            d = sym()
        elif s == 0x101:
            ln = sym() + 4
            d = ((sym() << 8) | sym()) & 0xFFFF
        elif s == 0x102:
            ln = (((sym() << 8) | sym()) + 0x103) & 0xFFFF
            d = sym()
        elif s == 0x103:
            ln = (((sym() << 8) | sym()) + 0x103) & 0xFFFF
            d = ((sym() << 8) | sym()) & 0xFFFF
        elif ln is None:
            return None
        if not d or d > len(out) or ln > rem:
            return None
        q = len(out) - d
        if d >= ln:
            out += out[q:q + ln]
        else:
            for _ in range(ln):
                out.append(out[q])
                q += 1
        rem -= ln
    return bytes(out), p


def alx_decompress(rom, off, max_out=0x10000):
    """Ресурс типу 5 за адресою off. (дані, довжина_з_заголовком) або None."""
    if off + 8 > len(rom) or rom[off] != 5:
        return None
    size = int.from_bytes(rom[off + 2:off + 6], 'big')
    if not size or size > min(max_out, 0xFFFF):
        return None
    try:
        r = _alx_stream(rom, off + 6, size)
    except IndexError:
        return None
    if not r or len(r[0]) != size:
        return None
    return r[0], r[1] - off


def _sc(v):
    return 1 if v < 0xFF else 2


def _put(out, v):
    if v < 0xFF:
        out.append(v)
    else:
        out += bytes((0xFF, v - 0xFF))


def alx_pack(data):
    data = bytes(data)
    n = len(data)
    if not n or n > 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65 535 байт.')
    heads = {}
    prev = [-1] * n
    cands = [None] * n               # [(макс. довжина, відстань)] — найдовші для «коротких» і «довгих» відстаней
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            s = heads.get(key, -1)
            prev[i] = s
            heads[key] = i
            lim = min(0xFFFF, n - i)
            bs = (0, 0)              # відстань < FF (1 байт)
            bm = (0, 0)              # відстань < 1FF (2 байти)
            bl = (0, 0)              # будь-яка
            tries = 0
            while s >= 0 and tries < 64:
                d = i - s
                top = max(bs[0], bm[0], bl[0])
                if top < lim and data[s + top] == data[i + top] if top else True:
                    L = 0
                    while L < lim and data[s + L] == data[i + L]:
                        L += 1
                    if d < 0xFF and L > bs[0]:
                        bs = (L, d)
                    if d < 0x1FF and L > bm[0]:
                        bm = (L, d)
                    if L > bl[0]:
                        bl = (L, d)
                    if L >= lim:
                        break
                s = prev[s]
                tries += 1
            c = [x for x in (bs, bm, bl) if x[0] >= 4]
            if c:
                cands[i] = c
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        b, h = _sc(data[i]) + cost[i + 1], None
        for ml, d in cands[i] or ():
            dc = _sc(d) if d < 0x1FF else 2 + _sc(d & 0xFF)
            lens = set(range(4, min(ml, 48) + 1))
            lens.update(x for x in (0xFE + 4, 0x1FE + 4, ml) if x <= ml)
            for L in lens:
                lc = _sc(L - 4) if L <= 0x202 else _sc((L - 0x103) >> 8) + _sc((L - 0x103) & 0xFF)
                v = 2 + lc + dc + cost[i + L]
                if v < b:
                    b, h = v, (L, d)
        cost[i], how[i] = b, h
    out = bytearray()
    _put(out, n >> 8)
    _put(out, n & 0xFF)
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            _put(out, data[i])
            i += 1
            continue
        L, d = h
        long_l = L > 0x202
        long_d = d >= 0x1FF
        _put(out, 0x100 + (2 if long_l else 0) + (1 if long_d else 0))
        if long_l:
            v = L - 0x103
            _put(out, v >> 8)
            _put(out, v & 0xFF)
        else:
            _put(out, L - 4)
        if long_d:
            _put(out, d >> 8)
            _put(out, d & 0xFF)
        else:
            _put(out, d)
        i += L
    return bytes(out)


def alx_compress(data, meta=None):
    b1 = meta.get('b1', 2) if isinstance(meta, dict) else 2
    out = bytes((5, b1)) + len(data).to_bytes(4, 'big') + alx_pack(data)
    return out + (b'\x00' if len(out) & 1 else b'')


def alx_scan(rom):
    n = len(rom)
    if rom.find(_ALX_SIG) < 0:
        return []
    res = []
    i = rom.find(b'\x05')
    while 0 <= i < n - 8:
        if not i & 1 and rom[i + 2] == 0 and rom[i + 3] == 0:
            r = alx_decompress(rom, i)
            if r and len(r[0]) >= 16 and find_pointers_md(rom, i):
                res.append([i, len(r[0]), r[1], 'alxlz', {'b1': rom[i + 1]}])
        i = rom.find(b'\x05', i + 1)
    return res


# =====================================================================
#  SNES (Demolition Man): RLE для графіки рівнів. [E1][E2], далі два проходи — спершу парні байти
#  результату, потім непарні (площини тайлів по черзі):
#    E2 c      — c&7F байтів 00 (біт 7 c — байтів FF);
#    E1 v c    — c байтів v;  E1 E1 00 — кінець першого проходу (другий триває до тієї ж довжини);
#    інше      — байт як є.
#  Розпаковувач $8B:E7E9 (і копія $A1:E7E4) читає потік і через межу банку. Адреси блоків —
#  у заголовках рівнів (записи по $57 байтів, поля +0, +6, +F, +15, +1B, +4F: [адреса][банк]).
# =====================================================================
_ARL_SIG = bytes.fromhex('c57fd025c8d005a00080e676b774100729')
_ARL_FIELDS = (0x00, 0x06, 0x0F, 0x15, 0x1B, 0x4F)


def _arl_lo(r, hdr, o):
    if o + 3 > len(r) or r[o + 1] < 0x80 or not 0x80 <= r[o + 2] < 0xC0:
        return None
    t = hdr + (r[o + 2] & 0x7F) * 0x8000 + (r[o] | r[o + 1] << 8) - 0x8000
    return t if t < len(r) else None


def arl_decode(r, p, maxo=0x10000):
    """(дані, кінець) або None."""
    n = len(r)
    if p + 3 > n:
        return None
    e1, e2 = r[p], r[p + 1]
    if e1 == e2:
        return None
    q = p + 2
    out = bytearray(2 * maxo + 260)
    w = 0
    end = None
    lim = 2 * maxo
    try:
        for pas in (0, 1):
            if pas:
                w = 1
            while True:
                if pas and w >= end:
                    break
                b = r[q]
                q += 1
                if b == e2:
                    c = r[q]
                    q += 1
                    v = 0xFF if c & 0x80 else 0
                    c &= 0x7F
                elif b == e1:
                    v = r[q]
                    c = r[q + 1]
                    q += 2
                    if not pas and v == e1 and not c:
                        end = w
                        break
                else:
                    out[w] = b
                    w += 2
                    if w > lim:
                        return None
                    continue
                if not c:
                    return None
                for _ in range(c):
                    out[w] = v
                    w += 2
                if w > lim + 2:
                    return None
    except IndexError:
        return None
    if w != end + 1 or not end:
        return None
    return bytes(out[:end]), q


def _arl_stream(vals, e1, e2, final):
    out = bytearray()
    i = 0
    n = len(vals)
    while i < n:
        v = vals[i]
        L = 1
        while i + L < n and vals[i + L] == v:
            L += 1
        if v in (0, 0xFF) and (L >= 2 or v in (e1, e2)):
            k = L
            while k:
                c = min(k, 127)
                out += bytes((e2, c | (0x80 if v else 0)))
                k -= c
        elif L >= 4 or v in (e1, e2):
            k = L
            while k:
                c = min(k, 255)
                if c < 4 and v not in (e1, e2):
                    out += bytes((v,)) * c
                else:
                    out += bytes((e1, v, c))
                k -= c
        else:
            out += bytes((v,)) * L
        i += L
    if final:
        out += bytes((e1, e1, 0))
    return out


def arl_encode(data):
    d = bytes(data)
    if not d or len(d) & 1:
        raise ValueError('Розмір даних має бути парним (дані йдуть парами байтів).')
    cnt = [0] * 256
    for b in d:
        cnt[b] += 1
    order = [v for c, v in sorted((c, v) for v, c in enumerate(cnt))][:6]
    ev, od = d[0::2], d[1::2]
    best = None
    for e1 in order:
        for e2 in order:
            if e1 == e2:
                continue
            x = bytes((e1, e2)) + bytes(_arl_stream(ev, e1, e2, True)) + bytes(_arl_stream(od, e1, e2, False))
            if best is None or len(x) < len(best):
                best = x
    return best


def arl_scan(rom):
    r = bytes(rom)
    if r.find(_ARL_SIG) < 0:
        return []
    hdr = snes_copier_header(r)
    D = {}

    def dec(t):
        if t not in D:
            D[t] = arl_decode(r, t) if t is not None else None
        return D[t]

    found = {}
    for h in range(hdr, len(r) - 0x58):
        if r[h + 2] < 0x80 or r[h + 0x17] < 0x80 or r[h + 0x51] < 0x80:
            continue
        a = _arl_lo(r, hdr, h)
        b = _arl_lo(r, hdr, h + 0x15)
        c = _arl_lo(r, hdr, h + 0x4F)
        if not (a and b and c and dec(a) and dec(b) and dec(c)):
            continue
        for k in _ARL_FIELDS:
            t = _arl_lo(r, hdr, h + k)
            x = dec(t)
            if x and len(x[0]) >= 64:
                found.setdefault(t, []).append(h + k)
    res = []
    for t in sorted(found):
        x = D[t]
        res.append([t, len(x[0]), x[1] - t, 'alxrl', {'refs': tuple(sorted(set(found[t])))}])
    return res


class AlxSnesFmt(Fmt):
    """Demolition Man (SNES): адреса блоку — у заголовках рівнів, тож блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return arl_encode(data)

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        k = 0
        for p in ptrs:
            app.rom[p] = (o & 0x7FFF) & 0xFF
            app.rom[p + 1] = 0x80 | ((o & 0x7FFF) >> 8)
            app.rom[p + 2] = 0x80 | (o // 0x8000)
            k += 1
        return k

    def reprobe(self, app, e):
        x = arl_decode(app.rom, e[0])
        if not x:
            return None
        return [e[0], len(x[0]), x[1] - e[0], 'alxrl', e[4]]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = arl_decode(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1] - target, 'alxrl', dict(self._meta(entry))]]


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'snes':
        return bytes(rom).find(_ARL_SIG) >= 0
    return platform == 'md' and rom.find(_ALX_SIG) >= 0


def scan_tables(rom, platform):
    if platform == 'snes':
        return arl_scan(rom)
    return alx_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'alxrl':
        x = arl_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    return alx_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'alxrl':
        return arl_encode(data)
    return alx_compress(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'alxrl':
        x = arl_decode(rom, off)
        return (len(x[0]), x[1] - off) if x else None
    r = alx_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'alxlz': MDGameBigFmt, 'alxrl': AlxSnesFmt}
