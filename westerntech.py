# -*- coding: utf-8 -*-
"""Плагін Rozpack. Western Technologies: LZ Spider-Man: The Animated Series (Mega Drive і SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Western Technologies (Spider-Man: The Animated Series MD/SNES, X-Men)'
PLATFORMS = ('md', 'snes')
ORDER = 82
FORMATS = {'wtsm': 'Western Technologies LZ (Spider-Man MD)', 'xmbk': 'X-Men: банк спрайтів (тайли з маскою нулів)',
           'wtsn': 'Western Technologies LZ (Spider-Man SNES)'}


# =====================================================================
#  Spider-Man: The Animated Series (Mega Drive): [розмір (слово)] + байт прапорців (старший біт першим),
#  0 — байт як є, 1 — 2 байти b0 b1: довжина (b0 >> 4) + 3, відстань назад ((b0 & 0Fh) << 8 | b1) (1…4095).
#  Розпаковується рівно «розмір» байтів (тайли рівнів і заставок у RAM). Адреси — 32-бітні вказівники
#  у таблицях рівнів і в коді (MOVE.L #адреса,-(SP) / LEA). Блок можна переносити.
# =====================================================================
_WS_SIG = bytes.fromhex('34195342323c00071019e308')
_WS_OPS = (b'\x2f\x3c', b'\x41\xf9', b'\x43\xf9', b'\x45\xf9', b'\x47\xf9', b'\x49\xf9', b'\x4b\xf9',
           b'\x20\x7c', b'\x22\x7c', b'\x24\x7c', b'\x26\x7c', b'\x28\x7c', b'\x2a\x7c')


def ws_decode(r, o, maxn=0x10000):
    """(дані, довжина блоку) або None."""
    if o < 0 or o + 3 > len(r):
        return None
    n = r[o] << 8 | r[o + 1]
    if not 0 < n <= maxn:
        return None
    q = o + 2
    out = bytearray()
    try:
        while True:
            f = r[q]
            q += 1
            for _ in range(8):
                if f & 0x80:
                    b0, b1 = r[q], r[q + 1]
                    q += 2
                    d = (b0 & 15) << 8 | b1
                    if not d or d > len(out):
                        return None
                    for _ in range((b0 >> 4) + 3):
                        out.append(out[-d])
                else:
                    out.append(r[q])
                    q += 1
                f = (f << 1) & 255
                if len(out) >= n:
                    return (bytes(out), q - o) if len(out) == n else None
    except IndexError:
        return None


def ws_encode(data):
    data = bytes(data)
    n = len(data)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                cnt = 0
                for s0 in reversed(lst):
                    d = i - s0
                    if d > 4095:
                        break
                    L = 3
                    while L < lim and data[s0 + L] == data[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, d
                        if L == lim:
                            break
                    cnt += 1
                    if cnt > 2048:
                        break
                lst.append(i)
            else:
                heads[key] = [i]
    # точний розбір з урахуванням байтів прапорців (стан — позиція в групі з 8 команд)
    cost = [[0] * 8 for _ in range(n + 1)]
    how = [[1] * 8 for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        b = bl[i]
        for k in range(8):
            k1 = (k + 1) & 7
            base = 1 if k == 0 else 0
            c = base + 1 + cost[i + 1][k1]
            h = 1
            for L in range(3, b + 1):
                v = base + 2 + cost[i + L][k1]
                if v < c:
                    c, h = v, L
            cost[i][k] = c
            how[i][k] = h
    out = bytearray(struct.pack('>H', n))
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i][b]
            if L == 1:
                out.append(data[i])
            else:
                f |= 0x80 >> b
                d = bd[i]
                out += bytes(((L - 3) << 4 | d >> 8, d & 255))
            i += L
        out[fpos] = f
    return bytes(out)


def ws_scan(rom):
    r = bytes(rom)
    if r.find(_WS_SIG) < 0:
        return []
    n = len(r)

    def u32(i):
        return int.from_bytes(r[i:i + 4], 'big') if 0 <= i <= n - 4 else -1
    refs = {}
    for i in range(0, n - 4, 2):
        a = u32(i)
        if 0x200 <= a < n and not a & 1:
            refs.setdefault(a, []).append(i)
    found = {}
    for a, ps in refs.items():
        # вказівник у таблиці (поруч ще адреса ROM) або стала в коді перед викликом
        good = [p for p in ps if 0x200 <= u32(p + 4) < n or 0x200 <= u32(p - 4) < n or r[p - 2:p] in _WS_OPS]
        if not good:
            continue
        x = ws_decode(r, a)
        if x and len(x[0]) >= 32 and not len(x[0]) & 31 and x[1] < len(x[0]):
            found[a] = (x, good)
    res = []
    end = 0
    for a in sorted(found):
        if a < end:
            continue
        x, ps = found[a]
        res.append([a, len(x[0]), x[1], 'wtsm', {'refs': tuple(ps)}])
        end = a + x[1]
    return res


class WesternTechFmt(MDGameBigFmt):
    """Spider-Man MD: адреси — 32-бітні вказівники; Rozpack переписує їх при перенесенні."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = ws_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'wtsm', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ws_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'wtsm', m]]


# =====================================================================
#  X-Men (MD): спрайти. Банк тайлів B: слово перед B — зсув до таблиці кадрів [n][n записів по 6 байтів:
#  слово зсув кадру, байт, байт прапорців, слово зсув списку тайлів]. Кадр: байт прапорців (біт 7 завжди;
#  біт 3 — «показати інший кадр» + слово зсуву, далі наступний кадр; біт 0 — +4 байти), 8 байтів, далі
#  шматки [байт розмір/прапорці][5 байтів][слова тайлів]; байт із бітом 7 — кінець кадру (і початок
#  наступного), біти 7+6 — перехід на слово-зсув. Список: [слово][n][n слів]…[0].
#  Слово тайла: біт 15 — тайл із маскою нулів (4 групи: байт-прапорці, старший біт першим, 1 = нульовий
#  байт, 0 = байт іде далі), інакше 32 байти як є; решта бітів — зсув від B. Блок = усі тайли банку за
#  порядком зсувів; вставка — на місці, кожен тайл у свій розмір (тайл із маскою доповнюється нульовими
#  байтами як даними, тож непрозорих байтів може бути не більше, ніж в оригіналі).
# =====================================================================
_XM_SIG = bytes.fromhex('343c0003323c00071018e308650812d851c9fff8600812fc000051c9ffee51caffe4')
_XM_TAB = bytes.fromhex('01020304020406080306090c04080c10') + b'\x01' * 16 + bytes(224)


def _xm_w(r, o):
    return (r[o] << 8) | r[o + 1]


def _xm_s(r, o):
    v = (r[o] << 8) | r[o + 1]
    return v - 0x10000 if v & 0x8000 else v


def _xm_frames(r, start, pos, seen, limit=6000):
    """Обійти кадри від start; pos: позиція слова тайла -> слово. False — щось не так."""
    N = len(r)
    todo = [start]
    jseen = set()
    while todo:
        a = todo.pop()
        if a in seen or a in jseen:
            continue
        if not 0 <= a < N - 12:
            return False
        f0 = r[a]
        if not f0 & 0x80:
            continue
        if f0 & 0x40:
            jseen.add(a)
            todo.append(a + _xm_s(r, a))
            continue
        seen.add(a)
        if len(seen) > limit:
            return False
        if f0 & 8:
            todo.append(a + 2 + _xm_s(r, a + 2))
            todo.append(a + 4)
            continue
        q = a + (12 if f0 & 1 else 8)
        special = f0 & 4
        while True:
            if q >= N:
                return False
            pf = r[q]
            q += 1
            if pf & 0x20:
                q += 5
            elif special:
                q += 7
            else:
                q += 5
                for _ in range(_XM_TAB[pf]):
                    if q + 2 > N:
                        return False
                    pos[q] = _xm_w(r, q)
                    q += 2
            if q >= N:
                return False
            if r[q] & 0x80:
                todo.append(q)
                break
    return True


def _xm_mlen(r, o):
    q = o
    for _ in range(4):
        if q >= len(r):
            return None
        f = r[q]
        q += 9 - bin(f).count('1')
    return q - o


def xm_bank(r, B):
    """-> dict(tiles=[(зсув, маска, довжина)], pos={позиція: слово}, start, end, gaps) або None"""
    N = len(r)
    if B < 4 or B >= N or B & 1:
        return None
    T = B - 2 + _xm_s(r, B - 2)
    if not B - 0x8000 <= T < B - 2:
        return None
    cnt = _xm_w(r, T)
    if not 0 < cnt < 0x100 or T + 2 + 6 * cnt > B:
        return None
    pos = {}
    seen = set()
    lo = T
    for k in range(cnt):
        a = T + 2 + 6 * k
        st = a + _xm_s(r, a)
        if not _xm_frames(r, st, pos, seen):
            return None
        off = _xm_s(r, a + 4)
        if off:
            q = a + 4 + off
            if not 0 <= q < B:
                return None
            lo = min(lo, q)
            q += 2
            while True:
                if q + 2 > B:
                    return None
                n = _xm_w(r, q)
                q += 2
                if n == 0:
                    break
                if n > 0x80:
                    return None
                for _ in range(n):
                    pos[q] = _xm_w(r, q)
                    q += 2
    if not pos or min(pos) < B - 0x10000 or max(pos) >= B:
        return None
    lo = min(lo, min(seen) if seen else lo, min(pos))
    byoff = {}
    for w in pos.values():
        o = w & 0x7FFF
        m = bool(w & 0x8000)
        if byoff.get(o, m) != m:
            return None
        byoff[o] = m
    tiles = []
    end = 0
    gaps = False
    for o in sorted(byoff):
        if o < end:
            return None                     # тайли перекриваються — це не банк
        if o > end:
            gaps = True
        ln = _xm_mlen(r, B + o) if byoff[o] else 32
        if ln is None or B + o + ln > N:
            return None
        tiles.append((o, byoff[o], ln))
        end = o + ln
    return {'tiles': tiles, 'pos': pos, 'start': lo, 'end': B + end, 'gaps': gaps}


def _xm_mdec(r, o):
    out = bytearray()
    q = o
    for _ in range(4):
        f = r[q]
        q += 1
        for b in range(8):
            if f & (0x80 >> b):
                out.append(0)
            else:
                out.append(r[q])
                q += 1
    return bytes(out)


def xm_unpack(r, B):
    b = xm_bank(r, B)
    if not b:
        return None
    d = b''.join(_xm_mdec(r, B + o) if m else bytes(r[B + o:B + o + 32]) for o, m, ln in b['tiles'])
    return d, b


def _xm_menc(t, size=None):
    """Тайл із маскою; size — рівно стільки байтів (доповнюємо нульовими байтами як даними)."""
    nz = [sum(1 for x in t[g * 8:g * 8 + 8] if x) for g in range(4)]
    need = 4 + sum(nz)
    if size is None:
        size = need
    if need > size or size > 36:
        return None
    extra = size - need
    out = bytearray()
    for g in range(4):
        grp = t[g * 8:g * 8 + 8]
        lit = [x != 0 for x in grp]
        for b in range(8):
            if extra and not lit[b]:
                lit[b] = True
                extra -= 1
        f = 0
        for b in range(8):
            if not lit[b]:
                f |= 0x80 >> b
        out.append(f)
        out += bytes(grp[b] for b in range(8) if lit[b])
    return bytes(out)


def xm_pack(r, e, data):
    """Новий вміст області блоку e (від e[0], e[2] байтів)."""
    B = e[4]['B']
    b = xm_bank(r, B)
    if not b:
        raise ValueError('банк спрайтів не знайдено')
    tiles = b['tiles']
    if len(data) != 32 * len(tiles):
        raise ValueError('у банку %d тайлів — розмір даних має лишитися %d байтів' % (len(tiles), 32 * len(tiles)))
    st = e[0]
    out = bytearray(r[st:st + e[2]])
    new = [bytes(data[i * 32:i * 32 + 32]) for i in range(len(tiles))]
    plan = []
    ok = True
    for (o, m, ln), t in zip(tiles, new):
        if m:
            x = _xm_menc(t, ln)
            if x is None:
                ok = False
                break
            plan.append((o, x))
        else:
            plan.append((o, t))
    if ok:
        for o, x in plan:
            out[B + o - st:B + o - st + len(x)] = x
        return bytes(out)
    bad = sum(1 for (o, m, ln), t in zip(tiles, new) if m and _xm_menc(t, ln) is None)
    raise ValueError('%d тайл(ів) мають більше непрозорих пікселів, ніж в оригіналі, і не влазять у свій розмір '
                     '(кожен тайл банку лишається на своєму місці)' % bad)


def xm_scan(rom):
    r = bytes(rom)
    if r.find(_XM_SIG) < 0:
        return []
    N = len(r)
    cands = set()
    for i in range(0, N - 4, 2):
        v = (r[i] << 24) | (r[i + 1] << 16) | (r[i + 2] << 8) | r[i + 3]
        if 0x200 <= v < N and not v & 1:
            cands.add(v)
    out = []
    for B in sorted(cands):
        b = xm_bank(r, B)
        if not b:
            continue
        out.append([b['start'], 32 * len(b['tiles']), b['end'] - b['start'], 'xmbk', {'B': B}])
    # області банків не мають перетинатися
    res = []
    last = -1
    for e in sorted(out):
        if e[0] >= last:
            res.append(e)
            last = e[0] + e[2]
    return res


class XMenFmt(Fmt):
    """X-Men: банк спрайтів вставляється лише на своє місце."""

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'тайли банку знаходять за зсувами в кадрах'

    def blob(self, dlg, d, comp):
        try:
            dlg.err = None
            return xm_pack(bytes(dlg.app.rom), dlg.entry, d)
        except ValueError as ex:
            dlg.err = str(ex)
            return bytes(dlg.app.rom[dlg.entry[0]:dlg.entry[0] + dlg.entry[2]])

    def pack_for(self, rom, e, data):
        return xm_pack(bytes(rom), e, data)

    def reprobe(self, app, e):
        x = xm_unpack(bytes(app.rom), e[4]['B'])
        return [e[0], len(x[0]), e[2], 'xmbk', e[4]] if x else None


# =====================================================================
#  Spider-Man: The Animated Series (SNES): байт прапорців (молодший біт першим), 1 — байт як є,
#  0 — 2 байти b0 b1: відстань b0 | (b1 >> 4) << 8, довжина (b1 & 15) + 3; відстань 0 — кінець.
#  Розпаковувач $80:FF04 ([$4E] → [$52]), блок не переходить межу банку (32 КБ). Адреси — 3-байтові
#  вказівники [lo hi банк|80] у заголовках рівнів (банк $82) і LDX #адреса / STX $4E / LDA #банк у коді.
# =====================================================================
_SN_SIG = bytes.fromhex('b74e8563e64ed002e64fa208004663')
_SN_PTR = _re.compile(rb'(?=..[\x80-\xff])', _re.S)
_SN_LDX = _re.compile(rb'\xa2(..)\x86\x4e\xa9([\x80-\xff])', _re.S)


def sn_decode(r, o, maxo=0x10000):
    p = o
    out = bytearray()
    try:
        while True:
            f = r[p]
            p += 1
            for _ in range(8):
                if f & 1:
                    out.append(r[p])
                    p += 1
                else:
                    b0, b1 = r[p], r[p + 1]
                    p += 2
                    d = b0 | (b1 >> 4) << 8
                    if not d:
                        return bytes(out), p - o
                    if d > len(out):
                        return None
                    for _ in range((b1 & 15) + 3):
                        out.append(out[-d])
                    if len(out) > maxo:
                        return None
                f >>= 1
    except IndexError:
        return None


def sn_encode(data):
    data = bytes(data)
    n = len(data)
    if not 1 <= n <= 0x10000:
        raise ValueError('Розмір даних має бути від 1 до 65 536 байтів.')
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                cnt = 0
                for s0 in reversed(lst):
                    d = i - s0
                    if d > 4095:
                        break
                    L = 3
                    while L < lim and data[s0 + L] == data[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, d
                        if L == lim:
                            break
                    cnt += 1
                    if cnt > 2048:
                        break
                lst.append(i)
            else:
                heads[key] = [i]
    # точний розбір з урахуванням байтів прапорців і кінцевої команди (стан — позиція в групі з 8)
    end = [(1 if k == 0 else 0) + 2 for k in range(8)]
    cost = [[0] * 8 for _ in range(n + 1)]
    how = [[1] * 8 for _ in range(n + 1)]
    cost[n] = end
    for i in range(n - 1, -1, -1):
        b = bl[i]
        for k in range(8):
            k1 = (k + 1) & 7
            base = 1 if k == 0 else 0
            c = base + 1 + cost[i + 1][k1]
            h = 1
            for L in range(3, b + 1):
                v = base + 2 + cost[i + L][k1]
                if v < c:
                    c, h = v, L
            cost[i][k] = c
            how[i][k] = h
    out = bytearray()
    i = 0
    done = False
    while not done:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                out += b'\0\0'
                done = True
                break
            L = how[i][b]
            if L == 1:
                f |= 1 << b
                out.append(data[i])
            else:
                d = bd[i]
                out += bytes((d & 255, (d >> 8) << 4 | (L - 3)))
            i += L
        out[fpos] = f
    return bytes(out)


def sn_scan(rom):
    r = bytes(rom)
    if r.find(_SN_SIG) < 0:
        return []
    n = len(r)
    refs = {}
    for m in _SN_PTR.finditer(r):
        p = m.start()
        a = r[p] | r[p + 1] << 8
        if a < 0x8000:
            continue
        o = (r[p + 2] & 0x7F) * 0x8000 + (a & 0x7FFF)
        if o < n:
            refs.setdefault(o, []).append(('t', p))
    for m in _SN_LDX.finditer(r):
        a = m.group(1)[0] | m.group(1)[1] << 8
        if a >= 0x8000:
            o = (m.group(2)[0] & 0x7F) * 0x8000 + (a & 0x7FFF)
            if o < n:
                refs.setdefault(o, []).append(('c', m.start()))
    big, small = {}, {}
    for o, rf in refs.items():
        x = sn_decode(r, o)
        if not x or len(x[0]) < 32 or (o + x[1] - 1) // 0x8000 != o // 0x8000:
            continue
        if len(x[0]) >= 128 and x[1] <= len(x[0]):
            big[o] = [len(x[0]), x[1], rf]
        elif x[1] <= len(x[0]) * 1.25 + 8:
            small[o] = [len(x[0]), x[1], rf]
    # малі блоки (палітри) — лише поруч з іншими вказівниками
    while True:
        tp = {p for v in big.values() for k, p in v[2] if k == 't'}
        new = [o for o, v in small.items() if o not in big and any(k == 'c' or p - 3 in tp or p + 3 in tp for k, p in v[2])]
        if not new:
            break
        for o in new:
            big[o] = small[o]
    # надійні вказівники: у коді, поруч з іншим вказівником або в банку заголовків рівнів
    tp = {p for v in big.values() for k, p in v[2] if k == 't'}
    cnt = {}
    for p in tp:
        if p - 3 in tp or p + 3 in tp:
            cnt[p // 0x8000] = cnt.get(p // 0x8000, 0) + 1
    hb = max(cnt, key=cnt.get) if cnt else -1
    res = []
    last = 0
    for o in sorted(big):
        if o < last:
            continue
        s, c, rf = big[o]
        # запис [адреса][7E/7F …] — це DMA зі стисненого місця як із сирих даних, не вказівник на блок
        good = tuple((k, p) for k, p in rf if k == 'c' or r[p + 3:p + 4] not in (b'\x7e', b'\x7f') and
                     (p - 3 in tp or p + 3 in tp or p // 0x8000 == hb))
        if not good:
            continue
        res.append([o, s, c, 'wtsn', {'refs': good}])
        last = o + c
    return res


class WesternTechSnFmt(Fmt):
    """Spider-Man SNES: блок можна переносити (у межах банку 32 КБ), вказівники переписуються."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return [p for k, p in self._m(e).get('refs', ())]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x8000

    def target_problem(self, dlg, tgt):
        n = len(sn_encode(dlg.cur_data()))
        if tgt // 0x8000 != (tgt + n - 1) // 0x8000:
            return ('Блок не може переходити межу банку SNES (32 КБ): розпаковувач гри не міняє банк.', True)
        if tgt >= 0x400000:
            return ('Адреса за межами 4 МБ.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        lo, hi, bk = target & 0xFF, 0x80 | (target >> 8 & 0x7F), 0x80 | (target >> 15)
        k = 0
        for kind, p in self._m(entry).get('refs', ()):
            if p not in ptrs:
                continue
            if kind == 't':
                app.rom[p:p + 3] = bytes((lo, hi, bk))
            else:
                app.rom[p + 1] = lo
                app.rom[p + 2] = hi
                app.rom[p + 6] = bk
            k += 1
        return k

    def reprobe(self, app, e):
        x = sn_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'wtsn', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sn_decode(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1], 'wtsn', dict(self._m(entry))]]


def detect(rom, platform):
    if platform == 'snes':
        return bytes(rom).find(_SN_SIG) >= 0
    return platform == 'md' and bytes(rom).find(_WS_SIG) >= 0


def scan_tables(rom, platform):
    if platform == 'snes':
        return sn_scan(rom)
    return ws_scan(rom) + xm_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'wtsn':
        return sn_decode(rom, e[0])
    if e[3] == 'xmbk':
        x = xm_unpack(bytes(rom), e[4]['B'])
        return (x[0], e[2]) if x else None
    return ws_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'wtsn':
        return sn_encode(data)
    if kind == 'xmbk':
        raise ValueError('банк X-Men пакується лише разом із ROM')
    return ws_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'xmbk':
        return None
    if kind == 'wtsn':
        x = sn_decode(rom, off)
        return (len(x[0]), x[1]) if x else None
    x = ws_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'wtsm': WesternTechFmt, 'xmbk': XMenFmt, 'wtsn': WesternTechSnFmt}
