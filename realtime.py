# -*- coding: utf-8 -*-
"""Плагін Rozpack. Realtime Associates: LZ графіки й карт AAAHH!!! Real Monsters (SNES і Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Realtime Associates (AAAHH!!! Real Monsters)'
PLATFORMS = ('snes', 'md')
ORDER = 76
FORMATS = {'rtlz': 'Realtime Associates LZ (Real Monsters)', 'rtmd': 'Realtime Associates LZ (Real Monsters MD)'}


# =====================================================================
#  Ресурси гри — у таблиці 3-байтових адрес [lo][hi][банк] у банку 0; записи рівнів зберігають
#  адреси елементів цієї таблиці. Розпаковувач ($81:E571): A = банк, X = адреса.
#  Блок: [прапорці F][u16 кількість команд N], далі команди; перед кожними 8 — байт-маска
#  (старший біт першим): 0 — байт як є (слово, якщо F&2), 1 — слово W: копія (W>>11)+3
#  одиниць з відстані W&7FF (одиниця — байт або слово, якщо F&2).
#  Після розпаковки: F&8 — карта у словах як різниці (наростаюча сума), F&10 — тайли 4bpp
#  «піксель на пів-байта» (молодший перший), гра переводить їх у формат SNES.
#  Rozpack показує вже готові дані (карти й тайли SNES 4bpp). Потік не може переходити межу банку.
# =====================================================================
_SIG = bytes.fromhex('a98085 77 a773 8576 c220 e673 a773 8578 e673 e673'.replace(' ', ''))
_ENTRY_BACK = 0x14           # від сигнатури до початку розпаковувача


def _f2s(o):
    return 0x800000 | ((o // 0x8000) << 16) | 0x8000 | (o & 0x7FFF)


def _s2f(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def rt_lz(r, p, maxo=0x20000):
    """(дані, кінець, F) або None."""
    n = len(r)
    if p + 3 > n:
        return None
    F = r[p]
    N = r[p + 1] | r[p + 2] << 8
    q = p + 3
    wm = F & 2
    out = bytearray()
    mask = 0x80
    ctrl = 0
    try:
        for _ in range(N):
            if mask == 0x80:
                ctrl = r[q]
                q += 1
            if mask & ctrl:
                W = r[q] | r[q + 1] << 8
                q += 2
                L = (W >> 11) + 3
                d = W & 0x7FF
                if wm:
                    d *= 2
                    L *= 2
                s = len(out) - d
                if s < 0 or not d:
                    return None
                for i in range(L):
                    out.append(out[s + i])
            elif wm:
                out += r[q:q + 2]
                q += 2
            else:
                out.append(r[q])
                q += 1
            mask = mask >> 1 or 0x80
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    if q > n:
        return None
    return bytes(out), q, F


def rt_encode(raw, F):
    wm = 2 if F & 2 else 1
    d = bytes(raw)
    if len(d) % wm:
        raise ValueError('Розмір даних цього блоку має бути парним (дані йдуть словами).')
    u = [d[i:i + 2] for i in range(0, len(d), 2)] if wm == 2 else list(d)
    n = len(u)
    heads = {}
    ml = [0] * n
    md = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = tuple(u[i:i + 3])
            lst = heads.get(key)
            if lst:
                bl = 0
                lim = min(34, n - i)
                cnt = 0
                for s in reversed(lst):
                    if i - s > 2047:
                        break
                    cnt += 1
                    if cnt > 256:
                        break
                    if bl and (bl >= lim or u[s + bl] != u[i + bl]):
                        continue
                    L = 3
                    while L < lim and u[s + L] == u[i + L]:
                        L += 1
                    if L > bl:
                        bl = L
                        ml[i] = L
                        md[i] = i - s
                        if L == lim:
                            break
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    lit = 8 * wm + 1
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = lit + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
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
            toks.append((0, u[i]))
            i += 1
        else:
            toks.append((1, ((L - 3) << 11) | md[i]))
            i += L
    if len(toks) > 0xFFFF:
        raise ValueError('Забагато даних: більше 65 535 команд.')
    out = bytearray((F & 0xFF, len(toks) & 0xFF, len(toks) >> 8))
    for k in range(0, len(toks), 8):
        grp = toks[k:k + 8]
        c = 0
        for j, t in enumerate(grp):
            if t[0]:
                c |= 0x80 >> j
        out.append(c)
        for t in grp:
            if t[0]:
                out += bytes((t[1] & 0xFF, t[1] >> 8))
            elif wm == 2:
                out += t[1]
            else:
                out.append(t[1])
    return bytes(out)


def _c2p(d):
    out = bytearray(d)
    for t in range(0, len(d) - 31, 32):
        for y in range(8):
            row = d[t + 4 * y:t + 4 * y + 4]
            p = [0, 0, 0, 0]
            for x in range(8):
                b = row[x >> 1]
                v = (b >> 4) if x & 1 else (b & 15)
                for k in range(4):
                    p[k] |= ((v >> k) & 1) << (7 - x)
            out[t + 2 * y] = p[0]
            out[t + 2 * y + 1] = p[1]
            out[t + 16 + 2 * y] = p[2]
            out[t + 17 + 2 * y] = p[3]
    return bytes(out)


def _p2c(d):
    out = bytearray(d)
    for t in range(0, len(d) - 31, 32):
        for y in range(8):
            p = (d[t + 2 * y], d[t + 2 * y + 1], d[t + 16 + 2 * y], d[t + 17 + 2 * y])
            row = bytearray(4)
            for x in range(8):
                v = 0
                for k in range(4):
                    v |= ((p[k] >> (7 - x)) & 1) << k
                row[x >> 1] |= v << 4 if x & 1 else v
            out[t + 4 * y:t + 4 * y + 4] = row
    return bytes(out)


def _undelta(d):
    out = bytearray(d)
    a = 0
    for i in range(0, len(d) - 1, 2):
        a = (a + (d[i] | d[i + 1] << 8)) & 0xFFFF
        out[i] = a & 0xFF
        out[i + 1] = a >> 8
    return bytes(out)


def _delta(d):
    out = bytearray(d)
    prev = 0
    for i in range(0, len(d) - 1, 2):
        v = d[i] | d[i + 1] << 8
        x = (v - prev) & 0xFFFF
        prev = v
        out[i] = x & 0xFF
        out[i + 1] = x >> 8
    return bytes(out)


def rt_post(F, d):
    if F & 8:
        d = _undelta(d)
    if F & 0x10:
        d = _c2p(d)
    return d


def rt_unpost(F, d):
    d = bytes(d)
    if F & 0x10:
        d = _p2c(d)
    if F & 8:
        d = _delta(d)
    return d


def _ok(r, x, p):
    return (x and len(x[0]) >= 16 and not x[2] & 0xE4 and (x[1] - 1) // 0x8000 == p // 0x8000)


def rt_table(r, hdr):
    """(початок, кінець) таблиці ресурсів у файлі або None."""
    s = r.find(_SIG)
    if s < 0:
        return None
    ent = _f2s(s - _ENTRY_BACK - hdr)
    pat = _re.compile(rb'\xa2(..)\xb5\x00\x48\xe2\x20\xb5\x02\xfa\x22' +
                      _re.escape(bytes((ent & 0xFF, (ent >> 8) & 0xFF))) + bytes((ent >> 16 & 0xFF,)), _re.S)
    n = len(r)

    def valid(o):
        if o < hdr or o + 3 > n:
            return False
        a = r[o] | r[o + 1] << 8
        b = r[o + 2]
        return 0x80 <= b <= 0xBF and a >= 0x8000 and hdr + _s2f(b << 16 | a) < n

    for m in pat.finditer(r, hdr, min(n, hdr + 0x8000 * 8)):
        x = m.group(1)[0] | m.group(1)[1] << 8
        if x < 0x8000:
            continue
        o = hdr + x - 0x8000          # таблиця в банку 0
        if not valid(o):
            continue
        a = o
        while valid(a - 3):
            a -= 3
        b = o
        while valid(b):
            b += 3
        return a, b
    return None


def rt_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    t = rt_table(r, hdr)
    if not t:
        return []
    found = {}
    for q in range(t[0], t[1], 3):
        o = hdr + _s2f(r[q + 2] << 16 | r[q] | r[q + 1] << 8)
        found.setdefault(o, []).append(q)
    res = []
    for o in sorted(found):
        x = rt_lz(r, o)
        if not _ok(r, x, o - hdr):
            continue
        res.append([o, len(x[0]), x[1] - o, 'rtlz', {'f': x[2], 'refs': tuple(found[o])}])
    return res


class RTFmt(Fmt):
    """Real Monsters: адреса блоку — у таблиці ресурсів гри, тож блок можна переносити
    (у межах одного банку SNES — потік не переходить межу банку)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def in_place(self, dlg):
        return False

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        F = self._meta(e).get('f', 1)
        return rt_encode(rt_unpost(F, data), F)

    def free_target(self, dlg):
        need = len(self.pack_for(dlg.app.rom, dlg.entry, dlg.cur_data())) + 0x10
        rom = dlg.app.rom
        hdr = snes_copier_header(rom)
        i = rom.find(b'\xff' * need, hdr)
        while i >= 0 and (i - hdr) // 0x8000 != (i - hdr + need - 1) // 0x8000:
            i = rom.find(b'\xff' * need, (i - hdr) // 0x8000 * 0x8000 + 0x8000 + hdr)
        return i if i >= 0 else None

    def target_problem(self, dlg, tgt):
        hdr = snes_copier_header(dlg.app.rom)
        n = len(self.pack_for(dlg.app.rom, dlg.entry, dlg.cur_data()))
        if (tgt - hdr) // 0x8000 != (tgt - hdr + n - 1) // 0x8000:
            return ('Блок не може переходити межу банку SNES (32 КБ): розпаковувач гри не міняє банк.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        a = _f2s(target - hdr)
        n = 0
        for p in ptrs:
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = (a >> 8) & 0xFF
            app.rom[p + 2] = a >> 16
            n += 1
        return n

    def reprobe(self, app, e):
        hdr = snes_copier_header(app.rom)
        x = rt_lz(app.rom, e[0])
        if not _ok(app.rom, x, e[0] - hdr):
            return None
        return [e[0], len(x[0]), x[1] - e[0], 'rtlz', e[4]]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        hdr = snes_copier_header(app.rom)
        x = rt_lz(app.rom, target)
        if not _ok(app.rom, x, target - hdr):
            return []
        return [[target, len(x[0]), x[1] - target, 'rtlz', dict(self._meta(entry))]]


# =====================================================================
#  AAAHH!!! Real Monsters (Mega Drive). Розпаковувач $D4AE (a0 — блок, a1 — буфер у RAM).
#  Блок: [u16 BE кількість команд N], далі команди; перед кожними 8 — байт-маска (старший біт
#  першим): 0 — байт як є; 1 — два байти b0 b1: v = b0 + 0x20, копія (v>>4)+1 байтів (3..18)
#  з відстані ((v&15)<<8)|b1 (1..4095).
#  Графіка рівнів лежить у вигляді [u16 BE розпакований розмір][блок]; вказівники в таблиці рівнів
#  ведуть на поле розміру (гра читає його словом, тож адреса парна). Карти й описи рівнів —
#  блоки без поля розміру; вказівники на них стоять у тій самій таблиці.
# =====================================================================
_MD_SIG = bytes.fromhex('78201218e14912183a0102450007e649')


def rtm_decode(r, p, cap=0x10000):
    """(дані, довжина потоку) або None."""
    n = len(r)
    if p + 2 > n:
        return None
    N = r[p] << 8 | r[p + 1]
    if not N:
        return None
    q = p + 2
    out = bytearray()
    fl = 0
    for it in range(N):
        if not it & 7:
            if q >= n:
                return None
            fl = r[q]
            q += 1
        if fl & 0x80:
            if q + 2 > n:
                return None
            v = r[q] + 0x20
            d = (v & 15) << 8 | r[q + 1]
            q += 2
            L = (v >> 4) + 1
            o = len(out)
            if not d or d > o or o + L > cap:
                return None
            if d >= L:
                out += out[o - d:o - d + L]
            else:
                for k in range(L):
                    out.append(out[o - d + k])
        else:
            if q >= n or len(out) >= cap:
                return None
            out.append(r[q])
            q += 1
        fl = (fl << 1) & 0xFF
    return bytes(out), q - p


def rtm_encode(raw):
    d = bytes(raw)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    heads = {}
    ml = [0] * n
    md = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = heads.get(key)
            if lst:
                bl = 0
                lim = min(18, n - i)
                cnt = 0
                for s in reversed(lst):
                    if i - s > 4095:
                        break
                    cnt += 1
                    if cnt > 4096:
                        break
                    if bl and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl = L
                        ml[i] = L
                        md[i] = i - s
                        if L == lim:
                            break
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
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
            toks.append((0, d[i]))
            i += 1
        else:
            toks.append((1, L, md[i]))
            i += L
    if len(toks) > 0xFFFF:
        raise ValueError('Забагато даних: більше 65 535 команд.')
    out = bytearray(len(toks).to_bytes(2, 'big'))
    for k in range(0, len(toks), 8):
        grp = toks[k:k + 8]
        c = 0
        for j, t in enumerate(grp):
            if t[0]:
                c |= 0x80 >> j
        out.append(c)
        for t in grp:
            if t[0]:
                v = ((t[1] - 1) << 4) | (t[2] >> 8)
                out += bytes((v - 0x20, t[2] & 0xFF))
            else:
                out.append(t[1])
    return bytes(out)


def _rtm_u(r, a):
    """Блок із полем розміру за адресою a: (дані, загальна довжина) або None."""
    if a & 1 or a + 4 > len(r):
        return None
    us = r[a] << 8 | r[a + 1]
    if us < 0x20:
        return None
    x = rtm_decode(r, a + 2, us)
    if not x or len(x[0]) != us:
        return None
    return x[0], x[1] + 2


def _rtm_d(r, a):
    if a & 1:
        return None
    x = rtm_decode(r, a)
    if not x or len(x[0]) < 0x20 or x[1] >= len(x[0]):
        return None
    return x


def rtm_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_MD_SIG) < 0:
        return []
    # вказівники: 32-бітні BE значення на парних адресах
    U = {}
    ptr_ok = []
    for par in (0, 2):
        for i in range(par, n - 3, 4):
            v = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
            if 0x200 <= v < n - 4:
                ptr_ok.append((i, v))
    pos = {}
    for i, v in ptr_ok:
        pos[i] = v
    ucache = {}
    for i, v in ptr_ok:
        if v & 1:
            continue
        if v not in ucache:
            ucache[v] = _rtm_u(r, v)
        if ucache[v]:
            U.setdefault(v, []).append(i)
    res = {}
    for v, refs in U.items():
        x = ucache[v]
        res[v] = [v, len(x[0]), x[1], 'rtmd', {'u': 1, 'refs': tuple(sorted(refs))}]
    # таблиці рівнів: безперервні ряди вказівників, де є блоки з полем розміру
    D = {}
    dcache = {}
    for par in (0, 2):
        i = par
        while i < n - 3:
            if i not in pos:
                i += 4
                continue
            j = i
            while j in pos:
                j += 4
            run = range(i, j, 4)
            if len(run) >= 8 and sum(1 for k in run if pos[k] in U) >= 2:
                good = []
                for k in run:
                    v = pos[k]
                    if v not in dcache:
                        dcache[v] = None if v in U else _rtm_d(r, v)
                    good.append(v in U or dcache[v] is not None)
                # блок без поля розміру приймаємо, лише якщо довкола в таблиці переважають блоки
                for t, k in enumerate(run):
                    v = pos[k]
                    if v in U or not dcache[v]:
                        continue
                    w = good[max(0, t - 4):t + 5]
                    if sum(w) >= 5:
                        D.setdefault(v, []).append(k)
            i = j + 4
    for v, refs in D.items():
        x = dcache[v]
        res.setdefault(v, [v, len(x[0]), x[1], 'rtmd', {'u': 0, 'refs': tuple(sorted(refs))}])
    out = []
    end = 0
    for v in sorted(res):
        e = res[v]
        if v < end:
            continue
        out.append(e)
        end = v + e[2]
    return out


def _rtm_meta(e):
    return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}


def rtm_unpack_at(r, a, u):
    if u:
        x = _rtm_u(r, a)
        return x
    x = rtm_decode(r, a)
    return x


def rtm_pack(data, meta):
    s = rtm_encode(data)
    if (meta or {}).get('u'):
        if len(data) > 0xFFFF:
            raise ValueError('Розпаковані дані більші за 64 КБ.')
        s = len(data).to_bytes(2, 'big') + s
    return s


class RTMDFmt(MDGameBigFmt):
    """Real Monsters (MD): вказівники на блоки — у таблиці рівнів, тож блок можна переносити."""

    def pointers(self, app, e):
        a = e[0].to_bytes(4, 'big')
        return [p for p in _rtm_meta(e).get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def pack_for(self, rom, e, data):
        return rtm_pack(data, _rtm_meta(e))

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = rtm_unpack_at(app.rom, e[0], _rtm_meta(e).get('u'))
        return [e[0], len(x[0]), x[1], 'rtmd', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(_rtm_meta(entry))
        x = rtm_unpack_at(app.rom, target, m.get('u'))
        if not x:
            return []
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'rtmd', m]]


def detect(rom, platform):
    if platform == 'md':
        return bytes(rom).find(_MD_SIG) >= 0
    return platform == 'snes' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    if platform == 'md':
        return rtm_scan(rom)
    return rt_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'rtmd':
        return rtm_unpack_at(rom, e[0], _rtm_meta(e).get('u'))
    x = rt_lz(rom, e[0])
    if not x:
        return None
    return rt_post(x[2], x[0]), x[1] - e[0]


def pack(data, kind, meta):
    if kind == 'rtmd':
        return rtm_pack(data, meta)
    F = (meta or {}).get('f', 1)
    return rt_encode(rt_unpost(F, data), F)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'rtmd':
        x = _rtm_u(rom, off) or rtm_decode(rom, off)
        return x if x and x[0] else None
    x = rt_lz(rom, off)
    if not x or not x[0]:
        return None
    return rt_post(x[2], x[0]), x[1] - off


BEHAVIORS = {'rtlz': RTFmt, 'rtmd': RTMDFmt}
