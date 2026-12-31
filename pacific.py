# -*- coding: utf-8 -*-
"""Плагін Rozpack. Pacific Softscape: Generations Lost (MD) — набори спрайтів із масками й фонові картинки.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Pacific Softscape (Generations Lost MD)'
PLATFORMS = ('md',)
ORDER = 80

# =====================================================================
#  Generations Lost (MD).
#  1) Набори спрайтів (розпаковувач $074C / $0884). «База» набору — адреса з об'єктів гри; слово за базою —
#     зсув до таблиці анімацій T (записи по 4 байти вниз від T: [?][зсув таблиці кадрів]); таблиця кадрів —
#     записи [зсув кадру][тривалість] до нуля; кадр — заголовок (довжина з таблиці $072A за молодшими 4 бітами),
#     шматки [розмір спрайта][5 байтів] + слова тайлів (к-сть з таблиці $073A), поки старший біт не 1.
#     Слово тайла w: w<=0 — дані читаються НАЗАД від база+w: 4×[маска, байти для одиничних бітів] (нулі решта);
#     w>0 і біт 14 — вперед від база+(w&$3FFF): 4×[байт заповнення, маска, байти]; інакше 32 байти як є від база+4w.
#     Дані «назад» займають [T, база), «вперед» — від база+2. Розпаковане — усі різні тайли набору.
#     Пакування заново розкладає тайли в ці дві області й переписує слова в кадрах (лише на місці).
#  2) Фонові картинки (розпаковувач $0FAC): [слово $8000|n][n тайлів], на 4 тайли байт кодів по 2 біти:
#     0 — 32 байти як є, 1 — заповнення 0 + маски, 2 — попереднє заповнення, 3 — новий байт заповнення;
#     далі 4×[маска, байти]. Посилання — u32 у заголовках картинок [ширина][висота][…][потік][карта].
# =====================================================================
_TT = bytes.fromhex('00010203010305070205080b03070b0f')
_HS = bytes.fromhex('060a0e12080c10140a0e12160c101418')


def _s16(r, a):
    return struct.unpack_from('>h', r, a)[0]


def gl_frame_words(r, F, lim):
    if F < 0 or F >= lim:
        return None
    h = r[F]
    q = F + _HS[h & 15]
    out = []
    n = 0
    while True:
        if q >= lim:
            return None
        sz = r[q]
        if sz & 0x80:
            break
        if sz > 15:
            return None
        k = _TT[sz] + 1
        q += 6
        out += [q + 2 * i for i in range(k)]
        q += 2 * k
        n += 1
        if n > 32:
            return None
    return out or None


def gl_tile(r, base, w):
    """(тайл, початок, кінець даних)"""
    if w >= 0x8000 or w == 0:
        a = base + w - (0x10000 if w >= 0x8000 else 0)
        e = a
        t = bytearray(32)
        o = 0
        for g in range(4):
            a -= 1
            m = r[a]
            for L in range(2):
                for b in range(4):
                    if m & 0x80:
                        a -= 1
                        t[o + b] = r[a]
                    m = (m << 1) & 0xFF
                o += 4
        return bytes(t), a, e
    if w & 0x4000:
        a = base + (w & 0x3FFF)
        s = a
        t = bytearray()
        for g in range(4):
            f = r[a]
            m = r[a + 1]
            a += 2
            for L in range(2):
                v = bytearray([f] * 4)
                for b in range(4):
                    if m & 0x80:
                        v[b] = r[a]
                        a += 1
                    m = (m << 1) & 0xFF
                t += v
        return bytes(t), s, a
    a = base + ((w << 2) & 0xFFFF)
    return bytes(r[a:a + 32]), a, a + 32


def gl_bank(r, base, strict=True):
    n = len(r)
    if base & 1 or base + 2 > n:
        return None
    T = base + _s16(r, base)
    if not (0 < T < base) or T & 1:
        return None
    anims = []
    k = 0
    while k < 256:
        p = T - 4 * k - 2
        if p < 0 or (anims and p < max(a[1] for a in anims)):
            break
        tab = p + _s16(r, p)
        if not (0 <= tab < p) or tab & 1:
            break
        q = tab
        fr = []
        ok = False
        while q < p:
            w = _s16(r, q)
            if w == 0:
                ok = True
                break
            fr.append(q + w)
            q += 4
        if not ok or not fr or any(gl_frame_words(r, f, base) is None for f in fr):
            if k == 0:
                return None
            break
        anims.append((tab, q + 2, fr))
        k += 1
    if not anims:
        return None
    frames = sorted(set(f for a in anims for f in a[2]))
    words = {}
    for F in frames:
        for a in gl_frame_words(r, F, base):
            words[a] = struct.unpack_from('>H', r, a)[0]
    lo = min(min(frames), min(a[0] for a in anims))
    fmax = base + 2
    bmin = base
    try:
        for a, w in words.items():
            t, s, e = gl_tile(r, base, w)
            if s < 0 or e > n:
                return None
            if w >= 0x8000 or w == 0:
                bmin = min(bmin, s)
            else:
                fmax = max(fmax, e)
    except IndexError:
        return None
    if bmin < T or (strict and bmin > T + 1):
        return None
    if max(max(frames), max(a[1] for a in anims)) > T:
        return None
    return {'T': T, 'lo': lo, 'fend': fmax, 'words': words}


def _gl_bw(t):
    seq = bytearray()
    for g in range(4):
        grp = t[8 * g:8 * g + 8]
        m = 0
        dat = bytearray()
        for i in range(8):
            if grp[i]:
                m |= 0x80 >> i
                dat.append(grp[i])
        seq.append(m)
        seq += dat
    return bytes(reversed(seq))


def _gl_fw(t):
    out = bytearray()
    for g in range(4):
        grp = t[8 * g:8 * g + 8]
        f = max(set(grp), key=grp.count)
        m = 0
        dat = bytearray()
        for i in range(8):
            if grp[i] != f:
                m |= 0x80 >> i
                dat.append(grp[i])
        out += bytes([f, m]) + dat
    return bytes(out)


def gl_unique(r, base, words):
    """Різні тайли (за вмістом) у порядку першої появи; повертає (список тайлів, {адреса слова: № тайла})."""
    tiles = []
    seen = {}
    idx = {}
    cache = {}
    for a in sorted(words):
        w = words[a]
        t = cache.get(w)
        if t is None:
            t = cache[w] = gl_tile(r, base, w)[0]
        if t not in seen:
            seen[t] = len(tiles)
            tiles.append(t)
        idx[a] = seen[t]
    return tiles, idx


def gl_bank_pack(rom_bytes, e, data):
    """Повертає нові байти набору [lo, fend)."""
    m = e[4]
    r = bytes(rom_bytes)
    base = m['base']
    b = gl_bank(r, base, False)
    if not b:
        raise ValueError('набір спрайтів не знайдено на місці')
    order, idx = gl_unique(r, base, b['words'])
    if len(data) != 32 * len(order):
        raise ValueError('розмір даних має лишитися %d байтів (%d тайлів)' % (32 * len(order), len(order)))
    lo, T, fend = b['lo'], b['T'], m['fend']
    out = bytearray(r[lo:fend])
    tiles = [bytes(data[32 * i:32 * i + 32]) for i in range(len(order))]
    uniq = {}
    for t in tiles:
        uniq.setdefault(t, None)
    def _try(U, ovl):
        out = bytearray(r[lo:fend])
        cb = {t: len(_gl_bw(t)) for t in U}
        cf = {t: min(len(_gl_fw(t)), 32) for t in U}
        capB = base - T
        capF = fend - (base + 2)
        back = {t for t in U if cb[t] <= cf[t]}
        sb = sum(cb[t] for t in back)
        sf = sum(cf[t] for t in U if t not in back) + 4 * sum(1 for t in U if t not in back and cf[t] >= 32)
        if sb > capB:
            for t in sorted(back, key=lambda t: cf[t] - cb[t]):
                if sb <= capB:
                    break
                back.discard(t)
                sb -= cb[t]
                sf += cf[t] + (4 if cf[t] >= 32 else 0)
        elif sf > capF:
            for t in sorted((t for t in U if t not in back), key=lambda t: cb[t] - cf[t]):
                if sf <= capF or sb + cb[t] > capB:
                    continue
                back.add(t)
                sb += cb[t]
                sf -= cf[t] + (4 if cf[t] >= 32 else 0)
        newword = {}
        bpos = base
        for t in U:
            if t in back:
                enc = _gl_bw(t)
                k = 0
                if ovl and bpos < base:
                    j = bytes(out[bpos - lo:base - lo]).find(enc)
                    if j >= 0:
                        newword[t] = (bpos + j + len(enc) - base) & 0xFFFF
                        continue
                if ovl and bpos < base:
                    cur = out[bpos - lo:base - lo]
                    for kk in range(min(len(enc) - 1, len(cur)), 0, -1):
                        if enc[len(enc) - kk:] == cur[:kk]:
                            k = kk
                            break
                e0 = bpos + k
                s0 = e0 - len(enc)
                if s0 < T or base - s0 > 0x8000:
                    raise ValueError('тайлам не вистачає місця в наборі (бракує %d байтів) — спростіть малюнок'
                                     % (T - s0))
                out[s0 - lo:e0 - lo] = enc
                newword[t] = (e0 - base) & 0xFFFF
                bpos = s0
        fpos = base + 2
        fw = [t for t in U if t not in back]
        fw.sort(key=lambda t: cf[t] >= 32)          # спершу з масками (зсув до $3FFF), потім «як є»
        for t in fw:
            enc = _gl_fw(t)
            off = fpos - base
            if len(enc) < 32 and off <= 0x3FFF:
                k = 0
                if ovl and fpos > base + 2:
                    j = bytes(out[base + 2 - lo:fpos - lo]).find(enc)
                    if j >= 0 and j + 2 <= 0x3FFF:
                        newword[t] = 0x4000 | (j + 2)
                        continue
                if ovl and fpos > base + 2:
                    cur = out[base + 2 - lo:fpos - lo]
                    for kk in range(min(len(enc) - 1, len(cur)), 0, -1):
                        if enc[:kk] == cur[len(cur) - kk:]:
                            k = kk
                            break
                fpos -= k
                off = fpos - base
                if fpos + len(enc) > fend:
                    raise ValueError('тайлам не вистачає місця в наборі (бракує %d байтів) — спростіть малюнок'
                                     % (fpos + len(enc) - fend))
                out[fpos - lo:fpos - lo + len(enc)] = enc
                newword[t] = 0x4000 | off
                fpos += len(enc)
            else:
                al = (fpos - base + 3) & ~3
                if al > 0xFFFC or base + al + 32 > fend:
                    raise ValueError('тайлам не вистачає місця в наборі (бракує %d байтів) — спростіть малюнок'
                                     % (base + al + 32 - fend))
                out[base + al - lo:base + al + 32 - lo] = t
                newword[t] = al >> 2
                fpos = base + al + 32

        return out, newword
    U0 = list(uniq)
    err = None
    res = _gl_hybrid(r, base, b, lo, T, fend, order, tiles)
    for U, ovl in () if res else ((U0, True), (U0, False), (U0[::-1], True), (sorted(U0, key=lambda t: len(_gl_bw(t))), True),
                   (sorted(U0, key=lambda t: -len(_gl_bw(t))), True)):
        try:
            res = _try(U, ovl)
            break
        except ValueError as x:
            err = x if err is None else err
    if res is None:
        raise err
    out, newword = res
    for a in b['words']:
        struct.pack_into('>H', out, a - lo, newword[tiles[idx[a]]])
    return bytes(out)


def _gl_hybrid(r, base, b, lo, T, fend, order, tiles):
    """Залишає незмінні тайли на старих місцях; змінені кладе у вільні проміжки."""
    out = bytearray(r[lo:fend])
    oldw = {}
    for a, w in b['words'].items():
        oldw.setdefault(gl_tile(r, base, w)[0], w)
    newword = {}
    used = bytearray(fend - lo)
    for i, t in enumerate(tiles):
        if t == order[i] and t in oldw:
            w = oldw[t]
            newword[t] = w
            _t, s0, e0 = gl_tile(r, base, w)
            for q in range(max(s0, lo), min(e0, fend)):
                used[q - lo] = 1
    for q in range(lo, T):
        used[q - lo] = 1
    used[base - lo:base + 2 - lo] = b'\x01\x01'

    def gaps(a0, a1):
        g = []
        q = a0
        while q < a1:
            if used[q - lo]:
                q += 1
                continue
            s0 = q
            while q < a1 and not used[q - lo]:
                q += 1
            g.append((s0, q))
        return g
    def kind(w):
        return 'b' if (w >= 0x8000 or w == 0) else ('f' if w & 0x4000 else 'r')

    def put_b(t):
        enc = _gl_bw(t)
        for s0, e0 in gaps(max(T, base - 0x8000), base):
            if e0 - s0 >= len(enc):
                out[e0 - len(enc) - lo:e0 - lo] = enc
                for q in range(e0 - len(enc), e0):
                    used[q - lo] = 1
                newword[t] = (e0 - base) & 0xFFFF
                return True
        return False

    def put_f(t):
        enc = _gl_fw(t)
        for s0, e0 in gaps(base + 2, min(fend, base + 0x3FFF)):
            if e0 - s0 >= len(enc):
                out[s0 - lo:s0 + len(enc) - lo] = enc
                for q in range(s0, s0 + len(enc)):
                    used[q - lo] = 1
                newword[t] = 0x4000 | (s0 - base)
                return True
        return False

    def put_r(t):
        for s0, e0 in gaps(base + 4, min(fend, base + 0x10000)):
            a = base + ((s0 - base + 3) & ~3)
            if a + 32 <= e0:
                out[a - lo:a + 32 - lo] = t
                for q in range(a, a + 32):
                    used[q - lo] = 1
                newword[t] = (a - base) >> 2
                return True
        return False
    put = {'b': put_b, 'f': put_f, 'r': put_r}
    wof = {}
    for a, w in b['words'].items():
        wof.setdefault(gl_tile(r, base, w)[0], w)
    for i, t in enumerate(tiles):
        if t in newword:
            continue
        k0 = kind(wof.get(order[i], 0))
        for k in (k0,) + tuple(x for x in 'bfr' if x != k0):
            if put[k](t):
                break
        else:
            return None
    return out, newword


def gl_bank_unpack(rom, e):
    r = bytes(rom)
    base = e[4]['base']
    b = gl_bank(r, base, False)
    if not b:
        return None
    return b''.join(gl_unique(r, base, b['words'])[0]), e[2]


def gl_bg_dec(r, o):
    n = struct.unpack_from('>H', r, o)[0]
    if not n & 0x8000:
        return None
    n &= 0x7FFF
    if n == 0:
        return None
    a = o + 2
    out = bytearray()
    fill = 0
    k = 0
    while k < n:
        h = r[a]
        a += 1
        for q in range(4):
            if k >= n:
                break
            code = (h >> (6 - 2 * q)) & 3
            if code == 0:
                out += r[a:a + 32]
                a += 32
            else:
                if code == 1:
                    f = 0
                elif code == 3:
                    f = r[a]
                    a += 1
                    fill = f
                else:
                    f = fill
                for g in range(4):
                    m = r[a]
                    a += 1
                    for L in range(2):
                        v = bytearray([f] * 4)
                        for b in range(4):
                            if m & 0x80:
                                v[b] = r[a]
                                a += 1
                            m = (m << 1) & 0xFF
                        out += v
            k += 1
    return bytes(out), a - o


def gl_bg_enc(data):
    n = len(data) // 32
    if len(data) % 32 or not 0 < n < 0x8000:
        raise ValueError('розмір має бути кратний 32 байтам')
    tiles = [bytes(data[32 * k:32 * k + 32]) for k in range(n)]
    INF = 1 << 30
    # стан — поточний байт заповнення (на початку невідомий: -1, код 2 заборонено)
    cost = {-1: 0}
    back = []
    for t in tiles:
        cnt = {}
        for v in t:
            cnt[v] = cnt.get(v, 0) + 1
        c0 = 4 + 32 - cnt.get(0, 0)
        nc = {}
        bk = {}
        best_prev = min(cost.items(), key=lambda x: x[1])
        for f, c in cost.items():
            opts = [(32, 0), (c0, 1)] + ([(4 + 32 - cnt.get(f, 0), 2)] if f >= 0 else [])
            cc, code = min(opts)
            v = c + cc
            if v < nc.get(f, INF):
                nc[f] = v
                bk[f] = (f, code)
        for b, m in cnt.items():
            v = best_prev[1] + 5 + 32 - m
            if v < nc.get(b, INF):
                nc[b] = v
                bk[b] = (best_prev[0], 3)
        cost = nc
        back.append(bk)
    f = min(cost, key=lambda x: cost[x])
    plan = []
    for k in range(n - 1, -1, -1):
        pf, code = back[k][f]
        plan.append((code, f))
        f = pf
    plan.reverse()
    out = bytearray(struct.pack('>H', 0x8000 | n))
    for k0 in range(0, n, 4):
        hp = len(out)
        out.append(0)
        h = 0
        for q in range(4):
            k = k0 + q
            if k >= n:
                break
            t = tiles[k]
            code, f = plan[k]
            h |= code << (6 - 2 * q)
            if code == 0:
                out += t
                continue
            if code == 1:
                f = 0
            elif code == 3:
                out.append(f)
            for g in range(4):
                m = 0
                dat = bytearray()
                for i in range(8):
                    if t[8 * g + i] != f:
                        m |= 0x80 >> i
                        dat.append(t[8 * g + i])
                out.append(m)
                out += dat
        out[hp] = h
    return bytes(out)


_GL_SIG = bytes.fromhex('10121e2d002208000004660002300240000f103b00ca')


def gl_detect(r):
    return len(r) >= 0x80000 and r.find(_GL_SIG, 0, 0x10000) >= 0


def gl_scan(rom):
    r = bytes(rom)
    if not gl_detect(r):
        return []
    n = len(r)
    vals = {}
    for i in range(0, n - 3, 2):
        v = struct.unpack_from('>I', r, i)[0]
        if 0x200 <= v < n - 2 and not v & 1:
            vals.setdefault(v, []).append(i)
    banks = []
    for v in sorted(vals):
        try:
            b = gl_bank(r, v)
        except IndexError:
            b = None
        if b:
            banks.append((v, b))
    banks.sort(key=lambda x: x[1]['lo'])
    out = []
    for i, (base, b) in enumerate(banks):
        nxt = banks[i + 1][1]['lo'] if i + 1 < len(banks) else n
        if i and banks[i - 1][1]['fend'] - 4 > b['lo']:
            continue
        fend = min(b['fend'], nxt)
        order = gl_unique(r, base, b['words'])[0]
        out.append([b['lo'], 32 * len(order), fend - b['lo'], 'glsp', {'base': base, 'fend': fend}])
    # фонові картинки
    used = [(e[0], e[0] + e[2]) for e in out]
    for v, refs in vals.items():
        if not r[v] & 0x80:
            continue
        if not any(i >= 8 and 2 <= struct.unpack_from('>H', r, i - 8)[0] <= 64
                   and 1 <= struct.unpack_from('>H', r, i - 6)[0] <= 64 for i in refs):
            continue
        try:
            x = gl_bg_dec(r, v)
        except IndexError:
            continue
        if not x or len(x[0]) > 1200 * 32 or v + x[1] > n or v < 0x40000:
            continue
        if any(a < v + x[1] and v < b for a, b in used):
            continue
        out.append([v, len(x[0]), x[1], 'glbg', {'refs': tuple(refs)}])
    out.sort(key=lambda e: e[0])
    return out


class GLSpFmt(Fmt):
    """Набір спрайтів: лише на місці (тайли розкладаються заново в межах набору)."""

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'кадри посилаються на тайли зсувами від бази набору, тож набір перебудовується лише на місці'

    def in_place_err(self, dlg):
        return 'набір спрайтів можна лише перебудувати на місці.'

    def meta_lines(self, app, e):
        return ['набір спрайтів, база $%06X: %d різних тайлів' % (e[4]['base'], e[1] // 32)]

    def pack_for(self, rom, e, data):
        x = gl_bank_unpack(rom, e)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return gl_bank_pack(rom, e, data)

    def reprobe(self, app, e):
        x = gl_bank_unpack(app.rom, e)
        return [e[0], len(x[0]), e[2], 'glsp', e[4]] if x else None


class GLBgFmt(Fmt):
    """Фонова картинка: можна переносити (u32 у заголовках картинок)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        try:
            x = gl_bg_dec(bytes(rom), e[0])
        except IndexError:
            x = None
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return gl_bg_enc(bytes(data))

    def reprobe(self, app, e):
        try:
            x = gl_bg_dec(bytes(app.rom), e[0])
        except IndexError:
            return None
        return [e[0], len(x[0]), x[1], 'glbg', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        try:
            x = gl_bg_dec(bytes(app.rom), target)
        except IndexError:
            return []
        return [[target, len(x[0]), x[1], 'glbg', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'md' and gl_detect(bytes(rom))


def scan_tables(rom, platform):
    return gl_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'glsp':
        return gl_bank_unpack(rom, e)
    try:
        return gl_bg_dec(bytes(rom), e[0])
    except IndexError:
        return None


def pack(data, kind, meta):
    if kind == 'glbg':
        return gl_bg_enc(bytes(data))
    raise ValueError('набір спрайтів пакується лише на місці')


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'glsp': GLSpFmt, 'glbg': GLBgFmt}
FORMATS = {'glsp': 'Generations Lost: набір спрайтів (маски, тайли назад/вперед)',
           'glbg': 'Generations Lost: фонова картинка (маски з заповненням)'}
