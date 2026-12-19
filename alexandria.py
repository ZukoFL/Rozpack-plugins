# -*- coding: utf-8 -*-
"""Плагін Rozpack. Alexandria: стиснення ресурсів Demolition Man (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Alexandria'
PLATFORMS = ('md',)
ORDER = 69
FORMATS = {'alxlz': 'Alexandria LZ'}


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
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and rom.find(_ALX_SIG) >= 0


def scan_tables(rom, platform):
    return alx_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return alx_decompress(rom, e[0])


def pack(data, kind, meta):
    return alx_compress(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    r = alx_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'alxlz': MDGameBigFmt}
