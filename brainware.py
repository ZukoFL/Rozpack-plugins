# -*- coding: utf-8 -*-
"""Плагін Rozpack. Recreational Brainware: кодування пікселів кодами змінної довжини (Taz-Mania, Mega Drive) —
ресурси спрайтів (таблиця кодів на ресурс, кадри) і окремі блоки тайлів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Recreational Brainware (Taz-Mania, Taz in Escape from Mars, X-Men 2, Chakan)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'rbs': 'Taz-Mania: ресурс спрайтів', 'rb13': 'Brainware: ресурс кадрів ($13)', 'rbt': 'Taz-Mania: блок тайлів',
           'rb19': 'Taz in Escape from Mars: ресурс спрайтів ($19)'}


# =====================================================================
#  Таблиця кодів: пари [довжина коду 1–8][значення: (довжина серії − 1) << 4 | колір] до $FF; коди
#  розподіляються підряд у 8-бітному просторі, $FC–$FF (префікс 111111) — вставка: 8 бітів значення.
#  Потік — біти старшим уперед; кожен код дає серію однакових пікселів, 8 пікселів — 4 байти рядка тайла.
#  Ресурс спрайтів: [$15][к-сть анімацій][зсув таблиці (слово)][палітра 32 байти], анімації по 20 байтів
#  з +$24 (+$10 — к-сть кадрів, +$12 — зсув списку кадрів), у списку записи по 4 байти (+2 — зсув кадру);
#  кадр — [розмір спрайта 0–15 (слово)] + потік або посилання [≠0][..][зсув кадру]. Тайлів у кадрі —
#  таблиця 1,2,3,4,2,4,6,8,3,6,9,12,4,8,12,16. Адреса ресурсу — у таблиці переходів гри (BRA *; JMP адреса).
#  Ресурс $13 (Spider-Man vs The Kingpin): [$13][n][n зсувів кадрів][таблиця кодів] + кадри; адреса — там само.
#  Блок тайлів: [к-сть рядків по 4 байти (слово)][таблиця кодів] + потік; адреса — у даних рівнів (зсувом).
#  Під час пакування таблиця кодів лишається тією самою (дані без кодів у таблиці йдуть вставками).
# =====================================================================
_RB_SIG = bytes.fromhex('30065140320 5e0690241 00ff0c4100fc'.replace(' ', ''))
_RB_SZ = (1, 2, 3, 4, 2, 4, 6, 8, 3, 6, 9, 12, 4, 8, 12, 16)


def _w(r, i):
    return r[i] << 8 | r[i + 1]


def rb_table(r, T):
    """(256 записів (довжина, значення) або None, кінець таблиці) або None."""
    tab = [None] * 256
    i = T
    s = 0
    k = 0
    try:
        while r[i] != 0xFF:
            ln, v = r[i], r[i + 1]
            if not 1 <= ln <= 8:
                return None
            n = 1 << (8 - ln)
            if s + n > 252:
                return None
            for j in range(n):
                tab[s + j] = (ln, v)
            s += n
            i += 2
            k += 1
    except IndexError:
        return None
    if not k:
        return None
    return tab, i + 1


def rb_decode(r, q, tab, rows):
    """(дані, кінець прочитаного) або None."""
    try:
        D5 = r[q] << 8 | r[q + 1]
        q += 2
        D6 = 16
        need = rows * 8
        pix = []
        while len(pix) < need:
            p = (D5 >> (D6 - 8)) & 0xFF
            if p >= 0xFC:
                D6 -= 6
                if D6 < 9:
                    D6 += 8
                    D5 = ((D5 << 8) | r[q]) & 0xFFFFFFFF
                    q += 1
                D6 -= 8
                v = (D5 >> D6) & 0xFF
            else:
                e = tab[p]
                if e is None:
                    return None
                D6 -= e[0]
                v = e[1]
            if D6 < 9:
                D6 += 8
                D5 = ((D5 << 8) | r[q]) & 0xFFFFFFFF
                q += 1
            pix.extend([v & 15] * ((v >> 4) + 1))
        out = bytearray()
        for i in range(0, need, 2):
            out.append(pix[i] << 4 | pix[i + 1])
        # D6 бітів у вікні ще не прочитано: цілі байти з них уже не належать потоку (розпаковувач лише
        # підвантажив їх наперед), за ними можуть лежати інші дані гри
        return bytes(out), q - D6 // 8
    except IndexError:
        return None


def rb_encode(data, tab):
    """Потік для пікселів data з тією самою таблицею кодів (вирівняний до парної довжини)."""
    codes = {}
    s = 0
    for p in range(252):
        e = tab[p]
        if not e or e[1] in codes:
            continue
        n = 1 << (8 - e[0])
        # код придатний, лише якщо всі 8-бітні вікна з його префіксом дають той самий запис (коди в
        # таблиці розподіляються підряд і можуть бути не вирівняні)
        if p % n == 0 and p + n <= 256 and all(tab[p + j] == e for j in range(n)):
            codes[e[1]] = (p >> (8 - e[0]), e[0])
    pix = []
    for b in data:
        pix.append(b >> 4)
        pix.append(b & 15)
    n = len(pix)
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = pix[i]
        L = 0
        while L < 16 and i + L < n and pix[i + L] == c:
            L += 1
            v = (L - 1) << 4 | c
            k = codes.get(v)
            t = k[1] if k else 14
            if t + cost[i + L] < cost[i]:
                cost[i] = t + cost[i + L]
                how[i] = L
    bits = []
    i = 0
    while i < n:
        L = how[i]
        v = (L - 1) << 4 | pix[i]
        k = codes.get(v)
        if k:
            code, ln = k
            bits.extend((code >> (ln - 1 - j)) & 1 for j in range(ln))
        else:
            bits.extend((1, 1, 1, 1, 1, 1))
            bits.extend((v >> (7 - j)) & 1 for j in range(8))
        i += L
    while len(bits) % 8:
        bits.append(0)
    out = bytearray()
    for i in range(0, len(bits), 8):
        b = 0
        for x in bits[i:i + 8]:
            b = b << 1 | x
        out.append(b)
    if len(out) & 1:
        out.append(0)
    return bytes(out)


def rb_resource(r, R):
    """Розбір ресурсу спрайтів: dict або None."""
    try:
        if r[R] != 0x15 or not 0 < r[R + 1] <= 64:
            return None
        T = R + _w(r, R + 2)
        t = rb_table(r, T)
        if not t:
            return None
        tab, tend = t
        objs = {}
        lrefs = []
        for a in range(r[R + 1]):
            A = R + 0x24 + 20 * a
            nf = r[A + 0x10]
            fl = R + _w(r, A + 0x12)
            if fl + 4 * nf > T or fl < R + 0x24:
                return None
            for k in range(nf):
                off = _w(r, fl + 4 * k + 2)
                if off == 0 or off >= 0x8000:
                    continue
                F = R + off
                lrefs.append(fl + 4 * k + 2)
                if r[F]:
                    G = R + _w(r, F + 2)
                    if r[G] or _w(r, G) > 15:
                        return None
                    objs[F] = ('i', G)
                    objs.setdefault(G, ('f', 0))
                else:
                    if _w(r, F) > 15:
                        return None
                    objs.setdefault(F, ('f', 0))
        if not objs:
            return None
        first = min(objs)
        if first < tend:
            return None
        frames = []
        end = first
        for F in sorted(objs):
            if F < end - 2 or F & 1:
                return None
            if objs[F][0] == 'i':
                end = F + 4
                continue
            rows = _RB_SZ[_w(r, F)] * 8
            x = rb_decode(r, F + 2, tab, rows)
            if not x:
                return None
            frames.append((F, rows, x[0]))
            end = x[1]
        return {'R': R, 'T': T, 'tab': tab, 'first': first, 'end': end, 'objs': objs,
                'lrefs': lrefs, 'frames': frames}
    except IndexError:
        return None


def rb_res13(r, R):
    """Ресурс $13: [$13][n][n зсувів кадрів (слова)][таблиця кодів] + кадри [розмір спрайта][потік]."""
    try:
        if r[R] != 0x13 or not 0 < r[R + 1] <= 128:
            return None
        n = r[R + 1]
        offs = [_w(r, R + 2 + 2 * k) for k in range(n)]
        t = rb_table(r, R + 2 + 2 * n)
        if not t:
            return None
        tab, tend = t
        frames = []
        end = 0
        for o in sorted(set(offs)):
            F = R + o
            if F < tend or F & 1 or F < end - 2:
                return None
            sz = _w(r, F)
            if sz > 15:
                return None
            x = rb_decode(r, F + 2, tab, _RB_SZ[sz] * 8)
            if not x:
                return None
            frames.append((o, sz, x[0]))
            end = x[1]
        return {'offs': tuple(offs), 'frames': frames, 'tend': tend, 'end': end, 'tab': tab,
                'first': R + frames[0][0]}
    except IndexError:
        return None


def rb_res19(r, R):
    """Ресурс $19 (Taz in Escape from Mars): [$19][к-сть анімацій][зсув таблиці кодів][палітра 32 байти],
    анімації по 20 байтів з +$24 (+$10 — к-сть кадрів, +$12 — зсув списку), у списку записи по 8 байтів
    [x][y][атрибути: біти 0–3 — розмір спрайта][зсув кадру від початку ресурсу, ≤0 — порожній];
    кадр — одразу потік (розмір — з атрибутів). $18 із нульовим зсувом таблиці — кадри без стискання."""
    try:
        if r[R] != 0x19 or not 0 < r[R + 1] <= 64:
            return None
        T = R + _w(r, R + 2)
        if T < R + 0x24:
            return None
        t = rb_table(r, T)
        if not t:
            return None
        tab, tend = t
        fr = {}
        lrefs = []
        for a in range(r[R + 1]):
            A = R + 0x24 + 20 * a
            nf = r[A + 0x10]
            fl = R + _w(r, A + 0x12)
            if fl < R + 0x24 or fl + 8 * nf > T:
                return None
            for k in range(nf):
                q = fl + 8 * k
                off = _w(r, q + 6)
                if off == 0 or off >= 0x8000:
                    continue
                sz = _w(r, q + 4) & 15
                if fr.setdefault(off, sz) != sz:
                    return None
                lrefs.append(q + 6 - R)
        if not fr:
            return None
        frames = []
        end = 0
        for off in sorted(fr):
            F = R + off
            if F < tend or F < end - 2:
                return None
            x = rb_decode(r, F, tab, _RB_SZ[fr[off]] * 8)
            if not x:
                return None
            frames.append((off, fr[off], x[0]))
            end = x[1]
        return {'tab': tab, 'tend': tend, 'first': R + frames[0][0], 'end': end, 'frames': frames,
                'lrefs': tuple(lrefs)}
    except IndexError:
        return None


def _rb19_meta(r, R, d, refs):
    return {'refs': tuple(refs), 'hdr': bytes(r[R:d['first']]), 'lrefs': d['lrefs'],
            'frames': tuple((o, sz) for o, sz, _ in d['frames'])}


def rb_scan(rom):
    r = bytes(rom)
    if r.find(_RB_SIG) < 0:
        return []
    n = len(r)
    res = []
    used = []
    # ресурси спрайтів: адреси в таблиці переходів (60FE 4EF9 адреса)
    seen = set()
    for m in _re.finditer(rb'\x60\xfe\x4e\xf9', r):
        i = m.start()
        R = int.from_bytes(r[i + 4:i + 8], 'big')
        if R in seen or not 0x200 <= R < n - 0x30 or R & 1:
            continue
        seen.add(R)
        d = rb_resource(r, R)
        if not d:
            continue
        refs = tuple(j + 4 for j in (mm.start() for mm in _re.finditer(rb'\x60\xfe\x4e\xf9' + _re.escape(R.to_bytes(4, 'big')), r)))
        res.append([R, sum(len(f[2]) for f in d['frames']), d['end'] - R, 'rbs', _rb_meta(r, d, refs)])
        used.append((R, d['end']))
    for R in sorted(seen):
        if r[R] != 0x13:
            continue
        d = rb_res13(r, R)
        if not d:
            continue
        refs = tuple(j + 4 for j in (mm.start() for mm in _re.finditer(rb'\x60\xfe\x4e\xf9' + _re.escape(R.to_bytes(4, 'big')), r)))
        res.append([R, sum(len(f[2]) for f in d['frames']), d['end'] - R, 'rb13', _rb13_meta(r, R, d, refs)])
        used.append((R, d['end']))
    for R in sorted(seen):
        if r[R] != 0x19:
            continue
        d = rb_res19(r, R)
        if not d:
            continue
        refs = tuple(j + 4 for j in (mm.start() for mm in _re.finditer(rb'\x60\xfe\x4e\xf9' + _re.escape(R.to_bytes(4, 'big')), r)))
        res.append([R, sum(len(f[2]) for f in d['frames']), d['end'] - R, 'rb19', _rb19_meta(r, R, d, refs)])
        used.append((R, d['end']))
    used.sort()
    # окремі блоки тайлів: [рядки][таблиця] + потік; рядків — ціле число тайлів
    for T in range(2, n - 4):
        if not 1 <= r[T] <= 8:
            continue
        rows = r[T - 2] << 8 | r[T - 1]
        if not rows or rows & 7 or rows > 0x4000 or (T - 2) & 1:
            continue
        t = rb_table(r, T)
        if not t:
            continue
        tab, tend = t
        if sum(1 for e in tab if e) < 64:
            continue
        if any(a <= T - 2 < b for a, b in used):
            continue
        x = rb_decode(r, tend, tab, rows)
        if not x:
            continue
        o = T - 2
        res.append([o, len(x[0]), x[1] - o, 'rbt', {'hdr': bytes(r[o:tend])}])
        used.append((o, x[1]))
    res.sort()
    # кінець потоку відомий лише з точністю до попереднього читання (до 2 байтів): не заходимо на наступний
    for a, b in zip(res, res[1:]):
        if a[0] + a[2] > b[0]:
            a[2] = b[0] - a[0]
    return res


def _rb13_meta(r, R, d, refs):
    return {'refs': tuple(refs), 'hdr': bytes(r[R:d['tend']]), 'offs': d['offs'],
            'frames': tuple((o, sz) for o, sz, _ in d['frames'])}


def rb_unpack(rom, e):
    r = rom
    if e[3] == 'rbt':
        t = rb_table(r, e[0] + 2)
        if not t:
            return None
        x = rb_decode(r, t[1], t[0], _w(r, e[0]))
        return (x[0], e[2]) if x else None
    if e[3] == 'rb13':
        d = rb_res13(r, e[0])
        return (b''.join(f[2] for f in d['frames']), e[2]) if d else None
    if e[3] == 'rb19':
        d = rb_res19(r, e[0])
        return (b''.join(f[2] for f in d['frames']), e[2]) if d else None
    d = rb_resource(r, e[0])
    if not d:
        return None
    return b''.join(f[2] for f in d['frames']), e[2]


def rb_pack(data, kind, meta):
    data = bytes(data)
    hdr = bytearray(meta['hdr'])
    if kind == 'rbt':
        rows = _w(hdr, 0)
        if len(data) != rows * 4:
            raise ValueError('Розмір даних має бути %d байт (як у блоці).' % (rows * 4))
        tab = rb_table(hdr, 2)[0]
        return bytes(hdr) + rb_encode(data, tab)
    if kind == 'rb19':
        tab = rb_table(hdr, _w(hdr, 2))[0]
        frames = meta['frames']
        total = sum(_RB_SZ[sz] * 32 for _o, sz in frames)
        if len(data) != total:
            raise ValueError('Розмір даних має бути %d байт (усі кадри ресурсу).' % total)
        out = bytearray(hdr)
        if len(out) & 1:
            out.append(0)
        newo = {}
        pos = 0
        for o, sz in frames:
            k = _RB_SZ[sz] * 32
            newo[o] = len(out)
            out += rb_encode(data[pos:pos + k], tab)
            pos += k
        if len(out) >= 0x8000:
            raise ValueError('Ресурс завеликий: зсуви кадрів мають бути менші за 32 КБ.')
        for q in meta['lrefs']:
            struct.pack_into('>H', out, q, newo[_w(hdr, q)])
        return bytes(out)
    if kind == 'rb13':
        n = hdr[1]
        tab = rb_table(hdr, 2 + 2 * n)[0]
        frames = meta['frames']
        total = sum(_RB_SZ[sz] * 32 for _o, sz in frames)
        if len(data) != total:
            raise ValueError('Розмір даних має бути %d байт (усі кадри ресурсу).' % total)
        out = bytearray(hdr)
        if len(out) & 1:
            out.append(0)
        newo = {}
        pos = 0
        for o, sz in frames:
            k = _RB_SZ[sz] * 32
            newo[o] = len(out)
            out += struct.pack('>H', sz) + rb_encode(data[pos:pos + k], tab)
            pos += k
        for k, o in enumerate(meta['offs']):
            struct.pack_into('>H', out, 2 + 2 * k, newo[o])
        return bytes(out)
    # ресурс спрайтів: заголовок, таблиця кодів і списки — без змін, кадри кодуються заново
    T = _w(hdr, 2)
    tab = rb_table(hdr, T)[0]
    frames = meta['frames']            # ((адреса, рядків, розмір спрайта), ...)
    total = sum(rows * 4 for _F, rows, _s in frames)
    if len(data) != total:
        raise ValueError('Розмір даних має бути %d байт (усі кадри ресурсу).' % total)
    objs = meta['objs']                # ((адреса, 'f'|'i', ціль, 4 байти посилання), ...) за зростанням адрес
    R0 = objs[0][0] - len(hdr)
    fd = {}
    pos = 0
    for F, rows, sz in frames:
        fd[F] = (data[pos:pos + rows * 4], sz)
        pos += rows * 4
    out = bytearray(hdr)
    newpos = {}
    for F, k, _G, raw in objs:
        newpos[F] = len(out)
        if k == 'i':
            out += raw
        else:
            d_, sz = fd[F]
            out += struct.pack('>H', sz) + rb_encode(d_, tab)
    for F, k, G, _raw in objs:
        if k == 'i':
            struct.pack_into('>H', out, newpos[F] + 2, newpos[G])
    for q in meta['lrefs']:
        old = _w(hdr, q - R0)
        struct.pack_into('>H', out, q - R0, newpos[R0 + old])
    return bytes(out)


class RBFmt(MDGameFmt):
    """Ресурс спрайтів — адреса в таблиці переходів (можна переносити); блок тайлів — лише на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4].get('refs', ()))

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt & 1:
            return ('Непарна адреса', 'Блок має починатися з парної адреси.')
        if not e[4].get('refs') and (tgt != e[0] or len(blob) > e[2]):
            return ('Не поміщається', 'Адреса цього блоку записана в даних рівня зсувом, і її не знайдено: блок можна '
                    'замінити лише на тому ж місці, і він має вміститися в %d байт (зараз %d).' % (e[2], len(blob)))
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4].get('refs', ()):
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = rb_unpack(app.rom, e)
        return [e[0], len(x[0]), e[2], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        es = rb_scan_one(app.rom, target, entry)
        return [es] if es else []


def rb_scan_one(rom, o, entry):
    r = bytes(rom)
    if entry[3] == 'rb13':
        d = rb_res13(r, o)
        return [o, sum(len(f[2]) for f in d['frames']), d['end'] - o, 'rb13',
                _rb13_meta(r, o, d, entry[4].get('refs', ()))] if d else None
    if entry[3] == 'rb19':
        d = rb_res19(r, o)
        return [o, sum(len(f[2]) for f in d['frames']), d['end'] - o, 'rb19',
                _rb19_meta(r, o, d, entry[4].get('refs', ()))] if d else None
    if entry[3] == 'rbt':
        t = rb_table(r, o + 2)
        if not t:
            return None
        x = rb_decode(r, t[1], t[0], _w(r, o))
        return [o, len(x[0]), x[1] - o, 'rbt', {'hdr': bytes(r[o:t[1]])}] if x else None
    d = rb_resource(r, o)
    if not d:
        return None
    return [o, sum(len(f[2]) for f in d['frames']), d['end'] - o, 'rbs', _rb_meta(r, d, entry[4].get('refs', ()))]


def _rb_meta(r, d, refs):
    objs = tuple((F, v[0], v[1], bytes(r[F:F + 4]) if v[0] == 'i' else b'') for F, v in sorted(d['objs'].items()))
    return {'refs': tuple(refs), 'hdr': bytes(r[d['R']:d['first']]), 'objs': objs, 'lrefs': tuple(d['lrefs']),
            'frames': tuple((F, rows, _w(r, F)) for F, rows, _ in d['frames'])}


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_RB_SIG) >= 0


def scan_tables(rom, platform):
    if platform != 'md':
        return []
    return rb_scan(rom)


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return rb_unpack(rom, e)


def pack(data, kind, meta):
    return rb_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'rbs': RBFmt, 'rb13': RBFmt, 'rbt': RBFmt, 'rb19': RBFmt}
