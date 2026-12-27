# -*- coding: utf-8 -*-
"""Плагін Rozpack. RSP Inc.: код Гаффмана графіки Super Tom & Jerry (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'RSP (Tom and Jerry SNES)'
PLATFORMS = ('snes',)
ORDER = 78
FORMATS = {'rsph': 'RSP Huffman (Tom and Jerry)'}


# =====================================================================
#  Розпаковувач $81:CD5E. Дерево Гаффмана окремо від даних: байт N (вузлів), далі N слів «гілка 0» і
#  N слів «гілка 1». Слово з бітом 15 — листок (молодший байт — значення), інакше — зсув наступного
#  вузла (корінь — 0). Потік — 16-бітні слова, біти з молодшого. Розмір розпакованого — у таблиці гри.
#  Таблиці (розміри, режим, 3-байтові вказівники) завантажує код $81:C26E; два записи рівнів мають ту ж
#  будову (+8 режим, +0A розмір, +0F дерево, +12 дані). Слова потоку не можуть перетинати межу банку,
#  тому адреса блоку має бути парною. Розмір розпакованого лишається тим самим (його читає гра).
# =====================================================================
_RS_SIG = bytes.fromhex('4632b013bf01a47e1020973ba90000c8c42e')
_RS_TAB = _re.compile(rb'\xae\x92\x03\xbf(..)(.)\x48\xbf(..)(.)\x48\xae\x94\x03\xbf...\x29\xff\x00\x48'
                      rb'\xbf(..)(.)\x48\xa9(.)\x00\x48\xa9(..)\x48', _re.S)


def _s2f(b, a):
    return (b & 0x7F) * 0x8000 + (a & 0x7FFF)


def _f2s(o):
    return ((o // 0x8000) << 16) | 0x8000 | (o & 0x7FFF)


def _w(r, o):
    return r[o] | r[o + 1] << 8


def rs_tree(r, off):
    """(L, R) — таблиці дерева, або None, якщо дерево некоректне."""
    if off + 1 > len(r):
        return None
    n = r[off]
    if n < 1 or off + 1 + 4 * n > len(r):
        return None
    T = r[off + 1:off + 1 + 4 * n]
    seen = set()
    leaves = 0
    for t in (0, 2 * n):
        for i in range(0, 2 * n, 2):
            v = T[t + i] | T[t + i + 1] << 8
            if v & 0x8000:
                if v & 0x7F00:
                    return None
                leaves += 1
            elif v & 1 or v >= 2 * n or v == 0 or v in seen:
                return None
            else:
                seen.add(v)
    if len(seen) != n - 1 or leaves != n + 1:
        return None
    return bytes(T[:2 * n]), bytes(T[2 * n:])


def rs_decode(r, toff, doff, ln):
    """(дані, довжина стиснених) або None."""
    t = rs_tree(r, toff)
    if not t or doff & 1 or ln <= 0:
        return None
    L, R = t
    out = bytearray()
    p = doff
    x = 0
    n = len(r)
    while True:
        if p + 2 > n:
            return None
        bits = r[p] | r[p + 1] << 8
        p += 2
        for _k in range(16):
            T = R if bits & 1 else L
            bits >>= 1
            v = T[x] | T[x + 1] << 8
            if v & 0x8000:
                out.append(v & 0xFF)
                x = 0
                if len(out) == ln:
                    return bytes(out), p - doff
            else:
                x = v


def rs_codes(r, toff):
    t = rs_tree(r, toff)
    if not t:
        return None
    codes = {}
    st = [(0, 0, 0)]
    while st:
        x, c, l = st.pop()
        for b, T in ((0, t[0]), (1, t[1])):
            v = T[x] | T[x + 1] << 8
            if v & 0x8000:
                codes.setdefault(v & 0xFF, (c | b << l, l + 1))
            else:
                st.append((v, c | b << l, l + 1))
    return codes


def rs_encode(r, toff, data):
    codes = rs_codes(r, toff)
    acc = 0
    na = 0
    out = bytearray()
    for i, b in enumerate(data):
        if b not in codes:
            raise ValueError('Байта %02X немає в дереві Гаффмана гри (зсув %d у даних): цей блок може '
                             'містити лише байти, що є в оригінальному дереві.' % (b, i))
        c, l = codes[b]
        acc |= c << na
        na += l
        while na >= 16:
            out += bytes((acc & 0xFF, acc >> 8 & 0xFF))
            acc >>= 16
            na -= 16
    if na:
        out += bytes((acc & 0xFF, acc >> 8 & 0xFF))
    return bytes(out)


def rs_scan(rom):
    r = bytes(rom)
    if r.find(_RS_SIG) < 0:
        return []
    hdr = snes_copier_header(rom)
    if hdr:
        return []
    out = {}
    for m in _RS_TAB.finditer(r):
        lt = _s2f(m.group(2)[0], _w(m.group(1), 0))
        ft = _s2f(m.group(4)[0], _w(m.group(3), 0))
        pt = _s2f(m.group(6)[0], _w(m.group(5), 0))
        tr = _s2f(m.group(7)[0], _w(m.group(8), 0))
        cnt = (ft - lt) // 2
        if not 0 < cnt < 1024 or (pt - ft) // 2 != cnt or rs_tree(r, tr) is None:
            continue
        for i in range(cnt):
            p = pt + 3 * i
            ln = _w(r, lt + 2 * i)
            off = _s2f(r[p + 2], _w(r, p))
            x = rs_decode(r, tr, off, ln)
            if x and off not in out:
                out[off] = [off, ln, x[1], 'rsph', {'t': tr, 'refs': [p]}]
    # записи рівнів: +8 режим, +0A розмір, +0F дерево, +12 дані
    trees = [o for o in range(len(r) - 4) if r[o] >= 16 and rs_tree(r, o)]
    tset = set(trees)
    known = {m['t'] for e in out.values() for m in [e[4]]}
    for tr in trees:
        if tr in known:
            continue
        a = _f2s(tr)
        for pfx in (bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16)), bytes((a & 0xFF, a >> 8 & 0xFF, a >> 16 | 0x80))):
            i = r.find(pfx)
            while i >= 0:
                d = i + 3
                if d + 3 <= len(r) and i >= 7:
                    ln = _w(r, i - 5)
                    off = _s2f(r[d + 2], _w(r, d))
                    x = rs_decode(r, tr, off, ln) if 0 < ln <= 0x10000 else None
                    if x and off not in out and off not in tset:
                        out[off] = [off, ln, x[1], 'rsph', {'t': tr, 'refs': [d]}]
                i = r.find(pfx, i + 1)
    return [out[k] for k in sorted(out)]


class RSPFmt(Fmt):
    """Адреса блоку — у таблиці гри (3-байтовий вказівник), блок можна переносити на парну адресу."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def in_place(self, dlg):
        return False

    def pack_for(self, rom, e, data):
        if len(data) != e[1]:
            raise ValueError('Розмір розпакованих даних має лишитися %d байтів.' % e[1])
        return rs_encode(bytes(rom), self._meta(e)['t'], data)

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною: гра читає потік 16-бітними словами.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt & 1:
            return ('Непарна адреса', 'Адреса блоку має бути парною: гра читає потік 16-бітними словами.')
        return None

    def repoint(self, app, entry, target, ptrs):
        a = _f2s(target)
        n = 0
        for p in ptrs:
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = a >> 8 & 0xFF
            app.rom[p + 2] = (a >> 16) | (app.rom[p + 2] & 0x80)
            n += 1
        return n

    def _probe(self, rom, off, e):
        m = self._meta(e)
        x = rs_decode(bytes(rom), m['t'], off, e[1])
        return [off, e[1], x[1], 'rsph', dict(m)] if x else None

    def reprobe(self, app, e):
        return self._probe(app.rom, e[0], e)

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = self._probe(app.rom, target, entry)
        return [x] if x else []


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_RS_SIG) >= 0


def scan_tables(rom, platform):
    return rs_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
    x = rs_decode(bytes(rom), m.get('t', -1), e[0], e[1])
    return x


def pack(data, kind, meta):
    raise ValueError('Потрібне дерево Гаффмана з рому гри.')


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'rsph': RSPFmt}
