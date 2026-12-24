# -*- coding: utf-8 -*-
"""Плагін Rozpack. Piko Interactive: LZSS заставок і екранів Duke Nukem 3D (Mega Drive, 2015).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Piko Interactive (Duke Nukem 3D, Mega Drive)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'pkls': 'Piko LZSS (з розміром)', 'pkla': 'Piko LZSS (з довжиною потоку)'}


# =====================================================================
#  Два розпаковувачі, обидва пишуть одразу у відеопам'ять (аргументи на стеку: команда VDP, адреса блоку).
#  'pkls' — класичний LZSS: [u32 BE розмір розпакованого], кільце 4 КБ із нулів, запис з $FEE;
#    байт-прапорець на 8 кроків (молодшим бітом уперед; 1 — байт як є, 0 — два байти:
#    позиція b0 | (b1 & $F0) << 4, довжина (b1 & $F) + 3).
#  'pkla' — [u16 BE довжина решти потоку] + LZSS з кільцем із нулів, запис з 0;
#    позиція b0 | (b1 & $F) << 8, довжина (b1 >> 4) + 3; розміру розпакованого немає.
#  Адреси: PEA #блок / PEA #команда / JSR розпаковувача у коді, а для картинок епізодів —
#  таблиця вказівників на записи [к-сть тайлів по 512 байтів][0] + блок 'pkls'.
#  Блоки 'pkla' гра читає ще й іншим шляхом (затерте старе місце вішає гру), тож їх замінюємо лише на місці.
# =====================================================================
_SIG_S = _re.compile(rb'\x4e\x56\xff\xea\x48\xe7\x0f\x04\x2e\x2e\x00\x08\x2a\x6e\x00\x0c\x2d\x4d\xff\xf8'
                     rb'\x42\x46\x42\x45\x42\x44\x4e\xb9....\x23\xc7\x00\xc0\x00\x04', _re.S)
_SIG_A = bytes.fromhex('23ef000400c00004206f00087000301848e73f3443f900c00000')


def pkls_decode(r, p, maxo=0x40000):
    n = len(r)
    if p + 5 > n:
        return None
    size = r[p] << 24 | r[p + 1] << 16 | r[p + 2] << 8 | r[p + 3]
    if not size or size > maxo:
        return None
    ring = bytearray(0x1000)
    w = 0xFEE
    q = p + 4
    out = bytearray()
    fl = 0
    while len(out) < size:
        fl >>= 1
        if not fl & 0x100:
            if q >= n:
                return None
            fl = 0xFF00 | r[q]
            q += 1
        if fl & 1:
            if q >= n:
                return None
            c = r[q]
            q += 1
            out.append(c)
            ring[w] = c
            w = (w + 1) & 0xFFF
        else:
            if q + 2 > n:
                return None
            b1 = r[q + 1]
            off = r[q] | (b1 & 0xF0) << 4
            q += 2
            for k in range((b1 & 15) + 3):
                if len(out) >= size:
                    break
                c = ring[(off + k) & 0xFFF]
                out.append(c)
                ring[w] = c
                w = (w + 1) & 0xFFF
    return bytes(out), q - p


def pkla_decode(r, p):
    n = len(r)
    if p + 3 > n:
        return None
    L = r[p] << 8 | r[p + 1]
    q = p + 2
    end = q + L
    if not L or end > n:
        return None
    ring = bytearray(0x1000)
    w = 0
    out = bytearray()
    fl = 0
    while q < end:
        if not fl & 0x100:
            fl = 0xFF00 | r[q]
            q += 1
            if q >= end:
                break
        lit = fl & 1
        fl >>= 1
        if lit:
            c = r[q]
            q += 1
            out.append(c)
            ring[w] = c
            w = (w + 1) & 0xFFF
        else:
            if q + 2 > end:
                return None
            b1 = r[q + 1]
            off = r[q] | (b1 & 15) << 8
            q += 2
            for k in range((b1 >> 4) + 3):
                c = ring[(off + k) & 0xFFF]
                out.append(c)
                ring[w] = c
                w = (w + 1) & 0xFFF
    return bytes(out), L + 2


def _parse(d, pre):
    """Оптимальний розбір для LZSS із кільцем 4 КБ; перед даними — pre нулів (порожнє кільце).
    Повертає список (довжина, джерело) — джерело як позиція у віртуальному рядку нулі + дані."""
    z = bytes(pre) + bytes(d)
    n = len(z)
    MAXD = 0x1000 - 18
    heads = {}
    ml = [0] * n
    ms = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = z[i:i + 3]
            lst = heads.get(key)
            if lst is not None:
                if i >= pre:
                    bl = 0
                    lim = min(18, n - i)
                    cnt = 0
                    for s in reversed(lst):
                        if i - s > MAXD:
                            break
                        cnt += 1
                        if cnt > 2048:
                            break
                        if bl and (bl >= lim or z[s + bl] != z[i + bl]):
                            continue
                        L = 3
                        while L < lim and z[s + L] == z[i + L]:
                            L += 1
                        if L > bl:
                            bl = L
                            ml[i] = L
                            ms[i] = s
                            if L == lim:
                                break
                if len(lst) < 4096 or i >= pre:
                    lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, pre - 1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    toks = []
    i = pre
    while i < n:
        L = how[i]
        if L == 1:
            toks.append((1, z[i]))
            i += 1
        else:
            toks.append((L, ms[i] - pre))
            i += L
    return toks


def _emit(toks, enc):
    out = bytearray()
    for k in range(0, len(toks), 8):
        grp = toks[k:k + 8]
        f = 0
        body = bytearray()
        for b, t in enumerate(grp):
            if t[0] == 1:
                f |= 1 << b
                body.append(t[1])
            else:
                body += enc(t[0], t[1])
        out.append(f)
        out += body
    return out


def pkls_encode(data):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    toks = _parse(d, 0xFEE)

    def enc(L, s):
        off = (0xFEE + s) & 0xFFF
        return bytes((off & 0xFF, (off >> 4) & 0xF0 | (L - 3)))
    return struct.pack('>I', len(d)) + bytes(_emit(toks, enc))


def pkla_encode(data):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    toks = _parse(d, 0x1000)

    def enc(L, s):
        off = s & 0xFFF
        return bytes((off & 0xFF, (L - 3) << 4 | off >> 8))
    s = bytes(_emit(toks, enc))
    if len(s) > 0xFFFF:
        raise ValueError('Стиснений блок довший за 64 КБ.')
    return struct.pack('>H', len(s)) + s


def _u32(r, i):
    return r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]


def pk_scan(rom):
    r = bytes(rom)
    n = len(r)
    decs = {}
    m = _SIG_S.search(r)
    if m:
        decs[m.start()] = 'pkls'
    i = r.find(_SIG_A)
    if i >= 0:
        decs[i] = 'pkla'
    if not decs:
        return []
    found = {}
    # PEA #блок / PEA #команда VDP / JSR розпаковувач
    for a, kind in decs.items():
        pat = b'\x4e\xb9' + struct.pack('>I', a)
        j = r.find(pat)
        while j >= 0:
            if j >= 12 and r[j - 12:j - 10] == b'\x48\x79' and r[j - 6:j - 4] == b'\x48\x79':
                p = _u32(r, j - 10)
                if 0x200 <= p < n - 4:
                    found.setdefault(p, [kind, 0, []])[2].append(j - 10)
            j = r.find(pat, j + 1)
    # записи картинок: [к-сть тайлів][0] + блок 'pkls' розміром к-сть × 512
    if 'pkls' in decs.values():
        for i in range(0, n - 4, 2):
            p = _u32(r, i)
            if (0x200 <= p < n - 8 and not p & 1 and r[p] and not r[p + 1] and not r[p + 2] and
                    _u32(r, p + 2) == r[p] * 512):
                found.setdefault(p, ['pkls', 2, []])[2].append(i)
    res = []
    end = 0
    for p in sorted(found):
        kind, pre, refs = found[p]
        x = (pkls_decode if kind == 'pkls' else pkla_decode)(r, p + pre)
        if not x or p < end or len(x[0]) < 32 or x[1] >= len(x[0]) + 8:
            continue
        res.append([p, len(x[0]), x[1] + pre, kind, {'pre': pre, 'refs': tuple(sorted(refs))}])
        end = p + x[1] + pre
    return res


def _meta(e):
    return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}


def pk_unpack(rom, e):
    pre = _meta(e).get('pre', 0)
    x = (pkls_decode if e[3] == 'pkls' else pkla_decode)(rom, e[0] + pre)
    return (x[0], x[1] + pre) if x else None


def pk_pack(data, kind, meta):
    if kind == 'pkla':
        return pkla_encode(data)
    if (meta or {}).get('pre'):
        if len(data) % 512 or not 0 < len(data) // 512 <= 255:
            raise ValueError('Розмір картинки має бути кратний 512 байтам (16 тайлів), не більше 255 × 512.')
        return bytes((len(data) // 512, 0)) + pkls_encode(data)
    return pkls_encode(data)


class PikoFmt(Fmt):
    """Duke Nukem 3D: адреси блоків — 32-бітні (PEA у коді, таблиця картинок), блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        if e[3] == 'pkla':
            return []
        return list(_meta(e).get('refs', ()))

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if e[3] == 'pkla' or not _meta(e).get('refs'):
            if tgt != e[0]:
                return ('Не можна перенести', 'Цей блок можна замінити лише на тому ж місці.')
            if len(blob) > e[2]:
                return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його '
                        'не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None

    def pack_for(self, rom, e, data):
        return pk_pack(data, e[3], _meta(e))

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and (dlg.entry[3] == 'pkla' or not _meta(dlg.entry).get('refs')):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in _meta(entry).get('refs', ()):
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = pk_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = pk_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


def detect(rom, platform):
    if platform != 'md':
        return False
    r = bytes(rom)
    return _SIG_S.search(r) is not None or r.find(_SIG_A) >= 0


def scan_tables(rom, platform):
    return pk_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return pk_unpack(rom, e)


def pack(data, kind, meta):
    return pk_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'pkls': PikoFmt, 'pkla': PikoFmt}
