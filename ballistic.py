# -*- coding: utf-8 -*-
"""Плагін Rozpack. Double Dragon (Mega Drive, Ballistic, 1992): PackBits по стовпцях.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Double Dragon (Mega Drive, Ballistic)'
PLATFORMS = ('md',)
ORDER = 66
FORMATS = {'ddp4': 'Double Dragon: PackBits по стовпцях', 'ddp3': 'Double Dragon: PackBits'}

# =====================================================================
#  Розпаковувач $00C2C4: перший байт — вид. 3 — PackBits: c < $80 — c + 1 байтів як є, c > $80 —
#  наступний байт (−c) + 1 разів, $80 — кінець. 4 — [u16 LE розмір][u16 LE W][u16 LE H] + ті самі команди,
#  але байти пишуться стовпцями: крок W, після H байтів — наступний стовпець; $80 тут не кінець,
#  а лічильник — розпаковка зупиняється на W-му $80. (Вид 0 — RLE з маркером, у графіці не трапився.)
#  Адреси блоків — 32-бітні вказівники (таблиці об'єктів і рівнів, LEA перед викликом), тож блоки можна
#  переносити; розмір розпакованих даних (і W, H) лишається тим самим.
# =====================================================================
_SIG = bytes.fromhex('48e7fffe10180c00000067220c000001670000fc0c000002')


def _cmds(r, q, out, put, stop):
    while True:
        c = r[q]
        q += 1
        if c == 0x80:
            if stop():
                return q
        elif c < 0x80:
            for k in range(c + 1):
                put(r[q + k])
            q += c + 1
        else:
            v = r[q]
            q += 1
            for k in range(((-c) & 0xFF) + 1):
                put(v)


def dd4_dec(r, o):
    N = len(r)
    if o + 8 > N or r[o] != 4:
        return None
    size = r[o + 1] | r[o + 2] << 8
    W = r[o + 3] | r[o + 4] << 8
    H = r[o + 5] | r[o + 6] << 8
    if not W or not H or W * H != size or size > 0x10000:
        return None
    out = bytearray(size)
    st = [0, H, W]

    def put(b):
        a = st[0]
        if a >= size:
            raise IndexError
        out[a] = b
        a += W
        st[1] -= 1
        if not st[1]:
            st[1] = H
            a -= W * H - 1
        st[0] = a

    def stop():
        st[2] -= 1
        return st[2] == 0
    try:
        q = _cmds(r, o + 7, out, put, stop)
    except IndexError:
        return None
    return bytes(out), q - o, (W, H)


def dd3_dec(r, o, maxn=0x10000):
    if o + 2 > len(r) or r[o] != 3:
        return None
    out = bytearray()

    def put(b):
        if len(out) >= maxn:
            raise IndexError
        out.append(b)
    try:
        q = _cmds(r, o + 1, out, put, lambda: True)
    except IndexError:
        return None
    return bytes(out), q - o


def _packbits(s):
    n = len(s)
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if s[i] == s[i + 1]:
            run[i] = run[i + 1] + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = INF
        h = 0
        m = min(128, run[i])
        if m >= 2:
            c, h = 2 + cost[i + m], -m
            if m > 2:
                v = 2 + cost[i + 2]
                if v < c:
                    c, h = v, -2
        for k in range(1, min(128, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < c:
                c, h = v, k
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = 0
    while i < n:
        h = how[i]
        if h < 0:
            out += bytes(((1 + h) & 0xFF, s[i]))       # −(m − 1)
            i -= h
        else:
            out.append(h - 1)
            out += s[i:i + h]
            i += h
    return out


def dd4_enc(data, W, H):
    d = bytes(data)
    if len(d) != W * H:
        raise ValueError('Розмір має бути рівно %d байтів.' % (W * H))
    s = bytes(d[c + W * y] for c in range(W) for y in range(H))
    return bytes((4, len(d) & 255, len(d) >> 8, W & 255, W >> 8, H & 255, H >> 8)) + _packbits(s) + b'\x80' * W


def dd3_enc(data):
    return b'\x03' + bytes(_packbits(bytes(data))) + b'\x80'


def dd_scan(rom):
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    N = len(r)
    found = {}
    refs = {}
    for p in range(0, N - 4, 2):
        a = int.from_bytes(r[p:p + 4], 'big')
        if a < 0x200 or a >= N or r[a] not in (3, 4):
            continue
        refs.setdefault(a, []).append(p)
        if a in found:
            continue
        if r[a] == 4:
            x = dd4_dec(r, a)
            if x:
                found[a] = [a, len(x[0]), x[1], 'ddp4', {'n': len(x[0]), 'wh': x[2]}]
        elif a >= 0x20000:
            x = dd3_dec(r, a)
            if x and len(x[0]) >= 256 and not len(x[0]) % 32 and x[1] < len(x[0]):
                found[a] = [a, len(x[0]), x[1], 'ddp3', {'n': len(x[0])}]
    # справжні вказівники: після LEA/MOVEA/MOVE.L #… або поруч з іншими вказівниками на блоки (таблиці)
    blk = set(found)
    tab = {p: a for a in blk for p in refs[a]}

    def ok(p):
        op = int.from_bytes(r[p - 2:p], 'big') if p >= 2 else 0
        me = tab.get(p)
        return ((op & 0xF1FF) in (0x41F9, 0x207C) or (op & 0xF03F) == 0x203C
                or tab.get(p - 4, me) != me or tab.get(p + 4, me) != me)
    for a in blk:
        if len(refs[a]) > 4 or not a & 0xFFFF:        # «круглі» значення часто трапляються й випадково
            refs[a] = [p for p in refs[a] if ok(p)]
    res = []
    end = -1
    for a in sorted(found):
        if a < end:
            continue
        found[a][4]['refs'] = tuple(refs[a])
        res.append(found[a])
        end = a + found[a][2]
    return res


class DDFmt(Fmt):
    """Double Dragon: блоки за 32-бітними вказівниками — можна переносити (розмір даних той самий)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4].get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0] and not dlg.entry[4].get('refs'):
            return ('Не можна перенести', 'Вказівника на цей блок не знайдено: гра не знатиме нової адреси. '
                    'Блок можна замінити лише на тому ж місці.')
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4].get('refs', ()):
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def pack_for(self, rom, e, data):
        x = unpack(rom, e)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, e[3], e[4])

    def reprobe(self, app, e):
        x = unpack(app.rom, e)
        if not x or len(x[0]) != e[4]['n']:
            return None
        return [e[0], e[1], x[1], e[3], e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = unpack(app.rom, [target] + list(entry[1:]))
        return [[target, entry[1], x[1], entry[3], entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return dd_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = dd4_dec(bytes(rom), e[0]) if e[3] == 'ddp4' else dd3_dec(bytes(rom), e[0])
    return (x[0], x[1]) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    if kind == 'ddp4':
        W, H = meta['wh']
        return dd4_enc(data, W, H)
    return dd3_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'ddp4': DDFmt, 'ddp3': DDFmt}
