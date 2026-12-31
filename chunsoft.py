# -*- coding: utf-8 -*-
"""Плагін Rozpack. Chunsoft: Fuurai no Shiren GB (Game Boy), Dragon Quest I & II і Dragon Quest V (SNES),
Pokémon Mystery Dungeon: Red Rescue Team (GBA, AT4PX; колишній pmd_gba.py).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Chunsoft'
PLATFORMS = ('gb', 'snes')
ORDER = 80
FORMATS = {'chsr': 'Chunsoft: набір графіки (шматки по 64 байти, Fuurai no Shiren GB)',
           'chdq': 'Chunsoft: LZSS Dragon Quest I & II (SNES)',
           'chd5': 'Chunsoft: RLE у два проходи (Dragon Quest V, SNES)'}


# =====================================================================
#  Fuurai no Shiren GB. Графіку (персонажі, монстри, предмети, тайли підземель) зберігають «наборами»:
#  запис [кількість шматків][банк] [слово на кожні 8 шматків: адреса групи (біти 14–15 — +банк)]
#  [байт на шматок]. Шматок — 64 байти (4 тайли); байт шматка: 00 — нулі, 40 — 64 байти як є,
#  80+n — стиснений потік довжиною n, C0+тип — останній шматок у банку (наступний — з банк+1:4002).
#  Шматки групи лежать підряд. Розпаковувач (банк 0, $3A96) пише прямо у VRAM, тож копіює не з виводу,
#  а з байтів ROM ПЕРЕД початком шматка (словник — уже записані стиснені дані):
#    C0–FF e: n=(e&7)+4, з адреси початок−((a·256+e)>>3 & 7FF)−1;  80–BF e: n=(e&1F)+4, з початок−(((a&3F)<<3)|(e>>5))−1;
#    70–7F b c: n=c&3F, з абсолютної адреси 4000|((a&F)<<10)|(b<<2)|(c>>6) у поточному банку;
#    60–6F: (a&F)+3 повтори слова;  40–5F: (a&1F)+4 повтори байта;  20–3F: (a&1F)+1 байтів як є;  00–1F: a+2 нулі.
#  Посилання бувають і на дані попередніх наборів, тому при вставці перекодовуються також набори, що
#  посилаються на змінені байти (а якщо новий набір довший — і наступні, які він зсуває).
# =====================================================================
_SIG = _re.compile(rb'\x1a\x13\xfe\xc0\x38\x05\xcd..\x18\x30\xfe\x80\x38\x05\xcd..\x18\x27\xfe\x70', _re.S)


def _rec_chunks(r, P):
    """Шматки запису P: [(тип, адреса у файлі, банк, байт)] або None."""
    n = len(r)
    if P + 2 > n:
        return None
    b, c = r[P], r[P + 1]
    if not b or not c:
        return None
    ng = (b + 7) // 8
    gt = P + 2
    bt = gt + 2 * ng
    if bt + b > n:
        return None
    out = []
    for i in range(b):
        g = i >> 3
        w = r[gt + 2 * g] | r[gt + 2 * g + 1] << 8
        bank = c + (w >> 14)
        a = w & 0x3fff
        for j in range(g * 8, i):
            x = r[bt + j]
            if x >= 0xc0:
                a = 2
                bank += 1
            elif x >= 0x80:
                a += x & 0x3f
            else:
                a += x
        x = r[bt + i]
        t = x & 3 if x >= 0xc0 else x >> 6
        out.append((t, bank * 0x4000 + a, bank, x))
    return out


def chs_dec_chunk(r, off, bank):
    """64 байти шматка: (дані, довжина потоку, [(адреса джерела, довжина)]) або None."""
    n = len(r)
    va0 = 0x4000 + off - bank * 0x4000
    q = off
    out = bytearray()
    refs = []
    try:
        while len(out) < 64:
            a = r[q]
            q += 1
            if a >= 0x80:
                e = r[q]
                q += 1
                if a >= 0xc0:
                    k = (e & 7) + 4
                    o = ((a << 8 | e) >> 3) & 0x7ff
                else:
                    k = (e & 0x1f) + 4
                    o = ((a & 0x3f) << 3) | (e >> 5)
                v = va0 - o - 1
            elif a >= 0x70:
                b2, c2 = r[q], r[q + 1]
                q += 2
                k = c2 & 0x3f or 256
                v = 0x4000 | ((a & 0xf) << 10) | (b2 << 2) | (c2 >> 6)
            elif a >= 0x60:
                k = (a & 0xf) + 3
                out += bytes(r[q:q + 2]) * k
                q += 2
                continue
            elif a >= 0x40:
                out += bytes([r[q]]) * ((a & 0x1f) + 4)
                q += 1
                continue
            elif a >= 0x20:
                k = (a & 0x1f) + 1
                if q + k > n:
                    return None
                out += r[q:q + k]
                q += k
                continue
            else:
                out += bytes(a + 2)
                continue
            s = v if v < 0x4000 else bank * 0x4000 + v - 0x4000
            if s < 0 or s + k > n:
                return None
            out += r[s:s + k]
            refs.append((s, k))
    except IndexError:
        return None
    if len(out) != 64:
        return None
    return bytes(out), q - off, refs


def _rec_info(r, P):
    """Повний розбір запису: dict або None (усі шматки мають розпаковуватися точно)."""
    ch = _rec_chunks(r, P)
    if not ch:
        return None
    n = len(r)
    if r[P + 1] * 0x4000 >= n:
        return None
    datas = []
    spans = []
    refs = []
    has2 = False
    for t, o, bk, xx in ch:
        if t == 3 or bk * 0x4000 >= n:
            return None
        last = xx >= 0xc0
        if t == 0:
            if xx not in (0, 0xc0):
                return None
            datas.append(bytes(64))
            continue
        if t == 1:
            if xx not in (0x40, 0xc1) or o + 64 > min(n, (bk + 1) * 0x4000):
                return None
            datas.append(bytes(r[o:o + 64]))
            spans.append((o, o + 64))
            continue
        x = chs_dec_chunk(r, o, bk)
        if not x:
            return None
        d, cl, rf = x
        if (not last and cl > (xx & 0x3f)) or (last and o + cl > (bk + 1) * 0x4000):
            return None
        if not last:
            cl = xx & 0x3f        # після потоку можуть іти байти-заповнювачі (так вставляє плагін)
        for s, k in rf:
            if s + k > o + cl:     # посилання лише назад (зокрема на вже прочитані байти свого ж потоку)
                return None
        has2 = True
        datas.append(d)
        spans.append((o, o + cl))
        refs += rf
    if not has2 or not spans:
        return None
    return {'p': P, 'ch': ch, 'data': b''.join(datas), 'spans': spans, 'refs': refs,
            'start': spans[0][0], 'end': spans[-1][1], 'clen': sum(b - a for a, b in spans)}


def _find_tables(r):
    """Таблиці слів-вказівників на записи (у межах банку): {адреса таблиці: [записи]}."""
    n = len(r)
    good = {}

    nb = n // 0x4000

    def quick(P):
        if P + 3 > n:
            return False
        b, c = r[P], r[P + 1]
        if not b or not c or c >= nb:
            return False
        ng = (b + 7) // 8
        bt = P + 2 + 2 * ng
        if bt + b > n:
            return False
        two = False
        for x in r[bt:bt + b]:
            if x == 0 or x == 0x40 or 0xc0 <= x <= 0xc2:
                continue
            if 0x80 < x < 0xc0:
                two = True
                continue
            return False
        return two

    def ok(P):
        v = good.get(P)
        if v is None:
            v = good[P] = _rec_info(r, P) if quick(P) else False
        return v

    res = {}
    for bank in range(n // 0x4000):
        lo = 0x4000 if bank else 0
        top = min(n, bank * 0x4000 + 0x4000)
        T = bank * 0x4000
        while T + 4 <= top:
            ptrs = []
            k = 0
            while T + 2 * k + 2 <= top:
                p = r[T + 2 * k] | r[T + 2 * k + 1] << 8
                if not lo <= p < lo + 0x4000:
                    break
                P = bank * 0x4000 + p - 0x4000 if bank else p
                if not ok(P):
                    break
                ptrs.append(P)
                k += 1
            if len(ptrs) >= 2:
                res[T] = ptrs
                T += 2 * k
            else:
                T += 1
    return res, good


_CACHE = {}


def chs_records(rom):
    """{P: info} — усі записи наборів, знайдені через таблиці."""
    r = bytes(rom)
    if not _SIG.search(r[:0x4000]):
        return {}
    import zlib
    key = (len(r), zlib.crc32(r))
    v = _CACHE.get(key)
    if v is None:
        tabs, good = _find_tables(r)
        v = {}
        for ptrs in tabs.values():
            for P in ptrs:
                v[P] = good[P]
        # два записи з однаковими даними — один блок (лишаємо перший)
        seen = {}
        for P in sorted(v):
            s = v[P]['start']
            if s in seen:
                del v[P]
            else:
                seen[s] = P
        # записи не повинні перетинатися
        ks = sorted(v.values(), key=lambda x: x['start'])
        for a, b in zip(ks, ks[1:]):
            if b['start'] < a['end']:
                return {}
        _CACHE.clear()
        _CACHE[key] = v
    return v


def _streams(recs):
    """Ланцюжки записів у сусідніх банках (посилання сягають лише в межах банку, але набори
    переходять через межу банку, тож ланцюжок — суцільна послідовність банків)."""
    ks = sorted(recs.values(), key=lambda x: x['start'])
    out = []
    cur = []
    for x in ks:
        if cur and x['start'] // 0x4000 > (cur[-1]['end'] - 1) // 0x4000 + 1:
            out.append(cur)
            cur = []
        cur.append(x)
    if cur:
        out.append(cur)
    return out


# --------------------------- стиснення ---------------------------
def _enc_chunk(d, va, img, lo, pos, idx, maxlen=63):
    """Оптимальний розбір шматка d (64 байти), що починається за віртуальною адресою va (у банку);
    словник — байти img[lo:pos] (той самий банк). idx: 4-грама → список адрес у файлі. None, якщо > 63."""
    n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    cost[n] = 0
    ch = [None] * n
    bank0 = pos & ~0x3fff               # адреса банку у файлі
    for i in range(n - 1, -1, -1):
        best = INF
        b = None
        z = 0
        while i + z < n and d[i + z] == 0 and z < 33:
            z += 1
        for k in range(2, z + 1):
            v = 1 + cost[i + k]
            if v < best:
                best, b = v, ('z', k)
        rl = 1
        while i + rl < n and d[i + rl] == d[i] and rl < 35:
            rl += 1
        for k in range(4, rl + 1):
            v = 2 + cost[i + k]
            if v < best:
                best, b = v, ('r', k)
        if i + 1 < n:
            k = 1
            while i + 2 * k + 1 < n and d[i + 2 * k] == d[i] and d[i + 2 * k + 1] == d[i + 1] and k < 18:
                k += 1
            for m in range(3, k + 1):
                v = 3 + cost[i + 2 * m]
                if v < best:
                    best, b = v, ('w', m)
        for k in range(1, min(32, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < best:
                best, b = v, ('l', k)
        if i + 4 <= n:
            g4 = bytes(d[i:i + 4])
            cl = idx.get(g4)
            if cl:
                for s in cl[-48:]:
                    if s + 4 > pos or img[s:s + 4] != g4:
                        continue
                    L = 4
                    lim = min(63, n - i, pos - s)
                    while L < lim and img[s + L] == d[i + L]:
                        L += 1
                    sv = 0x4000 + s - bank0
                    o = va - sv - 1
                    for l in range(4, L + 1):
                        if 0 <= o < 512 and l <= 35:
                            c = 2
                        elif 0 <= o < 2048 and l <= 11:
                            c = 2
                        else:
                            c = 3
                        v = c + cost[i + l]
                        if v < best:
                            best, b = v, ('c', l, sv, c)
        cost[i] = best
        ch[i] = b
    if cost[0] > maxlen:
        return None
    out = bytearray()
    i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'z':
            out.append(c[1] - 2)
            i += c[1]
        elif c[0] == 'r':
            out += bytes((0x40 | (c[1] - 4), d[i]))
            i += c[1]
        elif c[0] == 'w':
            out += bytes((0x60 | (c[1] - 3), d[i], d[i + 1]))
            i += 2 * c[1]
        elif c[0] == 'l':
            out.append(0x20 | (c[1] - 1))
            out += d[i:i + c[1]]
            i += c[1]
        else:
            l, sv, cc = c[1], c[2], c[3]
            o = va - sv - 1
            if cc == 2 and 0 <= o < 512 and l <= 35:
                w = (o << 5) | (l - 4)
                out += bytes((0x80 | (w >> 8), w & 0xff))
            elif cc == 2:
                w = (o << 3) | (l - 4)
                out += bytes((0xc0 | (w >> 8), w & 0xff))
            else:
                out += bytes((0x70 | ((sv >> 10) & 0xf), (sv >> 2) & 0xff, ((sv & 3) << 6) | l))
            i += l
    return bytes(out)


class _Dict:
    """4-грами байтів img у межах банку від lo до поточної позиції (дописується поступово)."""

    def __init__(self, img):
        self.img = img
        self.bank = None
        self.idx = {}
        self.upto = 0

    def at(self, lo, pos):
        if self.bank != lo or pos < self.upto:
            self.bank = lo
            self.idx = {}
            self.upto = lo
        img, idx = self.img, self.idx
        for i in range(self.upto, pos - 3):
            k = bytes(img[i:i + 4])
            lst = idx.get(k)
            if lst is None:
                idx[k] = [i]
            else:
                lst.append(i)
        self.upto = max(self.upto, pos - 3)
        return idx


def _cmds(r, off):
    """Команди потоку шматка: [(зсув у потоці, довжина команди, тип, дані)]; тип 'c' — копія (адреса, n)."""
    q = off
    bank = off // 0x4000
    va0 = 0x4000 + off - bank * 0x4000
    out = []
    got = 0
    while got < 64:
        a = r[q]
        if a >= 0x80:
            e = r[q + 1]
            if a >= 0xc0:
                k = (e & 7) + 4
                o = ((a << 8 | e) >> 3) & 0x7ff
            else:
                k = (e & 0x1f) + 4
                o = ((a & 0x3f) << 3) | (e >> 5)
            v = va0 - o - 1
            out.append((q - off, 2, 'c', (v if v < 0x4000 else bank * 0x4000 + v - 0x4000, k), k))
            q += 2
        elif a >= 0x70:
            b2, c2 = r[q + 1], r[q + 2]
            k = c2 & 0x3f or 256
            v = 0x4000 | ((a & 0xf) << 10) | (b2 << 2) | (c2 >> 6)
            out.append((q - off, 3, 'c', (bank * 0x4000 + v - 0x4000, k), k))
            q += 3
        elif a >= 0x60:
            k = 2 * ((a & 0xf) + 3)
            out.append((q - off, 3, 'v', None, k))
            q += 3
        elif a >= 0x40:
            k = (a & 0x1f) + 4
            out.append((q - off, 2, 'v', None, k))
            q += 2
        elif a >= 0x20:
            k = (a & 0x1f) + 1
            out.append((q - off, 1 + k, 'v', None, k))
            q += 1 + k
        else:
            k = a + 2
            out.append((q - off, 1, 'v', None, k))
            q += 1
        got += k
    return out


def chs_plan(rom, P, newdata, _dbg=None):
    """Перебудова: набір P отримує newdata. Повертає (img, перекодовані записи) або кидає ValueError.
    Незмінені шматки переносяться зі старими байтами (адреси копій перераховуються), щоб не губити
    словник для наступних наборів; заново стискаються лише змінені шматки, ті, що посилаються на
    змінені байти, і шматки, на які ніхто не посилається (якщо так коротше)."""
    import bisect
    recs = chs_records(rom)
    if P not in recs:
        raise ValueError('набір не знайдено')
    X = recs[P]
    if len(newdata) != len(X['data']):
        raise ValueError('розмір даних має бути %d байт (%d шматків по 64)' % (len(X['data']), len(X['data']) // 64))
    stream = next(s for s in _streams(recs) if X in s)
    sstart = stream[0]['start']
    blim = {}
    for x in stream:
        for a_, b_ in x['spans']:
            bk = (b_ - 1) // 0x4000
            blim[bk] = max(blim.get(bk, 0), b_)
    for bk in list(blim):
        # хвіст банку після даних (нулі) — теж вільне місце, якщо це не останній банк ланцюжка
        if bk + 1 in blim:
            e_ = bk * 0x4000 + 0x4000
            t_ = blim[bk]
            if not any(rom[t_:e_]) or sum(1 for v in rom[t_:e_] if v) * 8 < e_ - t_:
                blim[bk] = e_
    if _dbg is not None:
        blim[max(blim)] += _dbg.get('slack', 0)
    # байти, на які посилаються інші шматки (щоб не перестискати їх без потреби)
    rv = []
    for x in stream:
        rv += [(s_, s_ + k_) for s_, k_ in x['refs']]
    rv.sort()
    mrg = []
    for a_, b_ in rv:
        if mrg and a_ <= mrg[-1][1]:
            mrg[-1][1] = max(mrg[-1][1], b_)
        else:
            mrg.append([a_, b_])
    mst = [m_[0] for m_ in mrg]

    def referenced(lo, hi):
        k = bisect.bisect_right(mst, hi - 1) - 1
        return k >= 0 and mrg[k][1] > lo

    img = bytearray(rom)
    D = _Dict(img)
    changed = []
    moved = []          # (старий початок, старий кінець, новий початок) — байти, перенесені без змін

    def hit(rf):
        for s_, k_ in rf:
            for a_, b_ in changed:
                if s_ < b_ and a_ < s_ + k_:
                    return True
        return False

    def lo_of(pos):
        return max((pos & ~0x3fff) + 2, sstart)

    def enc_at(d, pos):
        lo = lo_of(pos)
        va = 0x4000 + (pos & 0x3fff)
        z = _enc_chunk(d, va, img, lo, pos, D.at(lo, pos))
        return (z, 2) if z is not None else (bytes(d), 1)

    def map_src(s_, k_, pos):
        lo = lo_of(pos)
        for ol, oh, nl in reversed(moved):
            if ol <= s_ and s_ + k_ <= oh:
                t_ = nl + s_ - ol
                if lo <= t_ and t_ + k_ <= pos and img[t_:t_ + k_] == rom[s_:s_ + k_]:
                    return t_
                break
        if lo <= s_ and s_ + k_ <= pos and img[s_:s_ + k_] == rom[s_:s_ + k_]:
            return s_
        return None

    def relocate(o0, pos, d):
        """Старий потік шматка з адреси o0, перенесений на pos: (байти, [(ст.поч, ст.кін, нов.поч)]) або None.
        Копії, чиє джерело зникло, стискаються заново (решта байтів потоку лишається словником)."""
        out = bytearray()
        mp = []
        va = 0x4000 + (pos & 0x3fff)
        got = 0
        for so, ln_, kind, arg, kk in _cmds(rom, o0):
            seg = d[got:got + kk]
            got += kk
            if kind == 'v':
                mp.append((o0 + so, o0 + so + ln_, pos + len(out)))
                out += rom[o0 + so:o0 + so + ln_]
                continue
            s_, k_ = arg
            img[pos:pos + len(out)] = out
            t_ = map_src(s_, k_, pos + len(out))
            if t_ is None or k_ > 63:
                p2 = pos + len(out)
                lo = lo_of(p2)
                z2 = _enc_chunk(seg, va, img, lo, p2, D.at(lo, p2), 64)
                if z2 is None:
                    return None
                out += z2
                continue
            sv = 0x4000 + (t_ & 0x3fff)
            o = va - sv - 1
            if t_ == s_ and ln_ == 3 and (t_ // 0x4000 == pos // 0x4000):
                mp.append((o0 + so, o0 + so + 3, pos + len(out)))
                out += rom[o0 + so:o0 + so + 3]
            elif 0 <= o < 512 and k_ <= 35:
                w = (o << 5) | (k_ - 4)
                cmd = bytes((0x80 | (w >> 8), w & 0xff))
                if bytes(rom[o0 + so:o0 + so + 2]) == cmd:
                    mp.append((o0 + so, o0 + so + 2, pos + len(out)))
                out += cmd
            elif 0 <= o < 2048 and k_ <= 11:
                w = (o << 3) | (k_ - 4)
                cmd = bytes((0xc0 | (w >> 8), w & 0xff))
                if bytes(rom[o0 + so:o0 + so + 2]) == cmd:
                    mp.append((o0 + so, o0 + so + 2, pos + len(out)))
                out += cmd
            elif t_ // 0x4000 == pos // 0x4000:
                out += bytes((0x70 | ((sv >> 10) & 0xf), (sv >> 2) & 0xff, ((sv & 3) << 6) | k_))
            else:
                return None
        return bytes(out), mp

    def mark(lo, hi):
        i = lo
        while i < hi:
            if img[i] != rom[i]:
                j = i
                while j < hi and img[j] != rom[j]:
                    j += 1
                changed.append((i, j))
                i = j
            else:
                i += 1

    k0 = stream.index(X)
    pos = X['start']
    redone = []
    for R in stream[k0:]:
        if pos < R['start'] and (pos // 0x4000 <= R['start'] // 0x4000):
            pos = R['start']                  # набір став коротшим — далі все на старих місцях
        if not (R is X or pos != R['start'] or hit(R['refs'])):
            pos = R['end']
            continue
        data = newdata if R is X else R['data']
        Pr = R['p']
        nch = len(R['ch'])
        c = rom[Pr + 1]
        ng = (nch + 7) // 8
        gt = Pr + 2
        bt = gt + 2 * ng
        prev_type = 0
        prev_ln = 0
        gpos = pos
        for i in range(nch):
            d = data[64 * i:64 * i + 64]
            t0, o0, bk0, xx0 = R['ch'][i]
            if t0 == 2:
                cl0 = (xx0 & 0x3f) if xx0 < 0xc0 else chs_dec_chunk(rom, o0, bk0)[1]
            else:
                cl0 = 64 if t0 == 1 else 0
            if t0 != 0 and pos < o0 and (pos // 0x4000 == o0 // 0x4000):
                gap = o0 - pos
                if i % 8 == 0:
                    pos = o0                       # початок групи задає слово запису — вирівнюємось
                elif prev_type == 2 and prev_ln + gap <= 63:
                    prev_ln += gap                 # добиваємо попередній шматок заповнювачем
                    img[bt + i - 1] = 0x80 | prev_ln
                    pos = o0
            if pos & 0x3fff == 0 and d != bytes(64):
                # банк заповнено впритул — наступний шматок із банк+1:4002
                pos += 2
                if i % 8:
                    img[bt + i - 1] = 0xc0 | prev_type
            if i % 8 == 0:
                gpos = pos
            same = d == R['data'][64 * i:64 * i + 64]
            for tries in (0, 1):
                bk = pos // 0x4000
                lim = blim.get(bk, bk * 0x4000 + 0x4000)
                mp = []
                if d == bytes(64):
                    z, t, ln = b'', 0, 0
                elif same and t0 == 1:
                    z, t, ln = bytes(d), 1, 64
                    mp = [(o0, o0 + 64, pos)]
                else:
                    if same and t0 == 2:
                        bak = bytes(img[pos:pos + 128])
                        rel = relocate(o0, pos, d)
                        img[pos:pos + len(bak)] = bak
                    else:
                        rel = None
                    if rel is not None and len(rel[0]) > 63:
                        rel = None
                    if rel is not None and (pos != o0 or rel[0] != bytes(rom[o0:o0 + len(rel[0])])) \
                            and not referenced(o0, o0 + cl0):
                        fz, ft = enc_at(d, pos)
                        if ft == 2 and len(fz) < len(rel[0]):
                            rel = None
                    if rel is not None:
                        z, t = rel[0], 2
                        mp = rel[1]
                    else:
                        z, t = enc_at(d, pos)
                    ln = len(z)
                    if pos == o0 and t0 == 1 and t == 2:
                        z, t, ln = bytes(d), 1, 64          # на місці сирого шматка лишаємо сирий
                    elif pos == o0 and t0 == 2 and t == 2 and ln < cl0:
                        ln = cl0                            # добиваємо до старої довжини: далі нічого не зсувається
                if pos + ln <= lim:
                    break
                if tries or (bk + 1) not in blim:
                    raise ValueError('не поміщається: нові дані довші за місце, яке займала графіка в ROM')
                pos = (bk + 1) * 0x4000 + 2
                if i % 8:
                    img[bt + i - 1] = 0xc0 | prev_type
                else:
                    gpos = pos
            if i % 8 == 0:
                gb = gpos // 0x4000 - c
                if not 0 <= gb <= 3:
                    raise ValueError('група шматків виходить за межі банків запису')
                w = (gb << 14) | (gpos & 0x3fff)
                img[gt + 2 * (i // 8)] = w & 0xff
                img[gt + 2 * (i // 8) + 1] = w >> 8
            img[pos:pos + len(z)] = z
            img[bt + i] = (0x80 | ln) if t == 2 else (0x40 if t == 1 else 0)
            moved.extend(mp)
            prev_type = t
            prev_ln = ln
            mark(pos, pos + len(z))
            pos += ln
        mark(gt, bt + nch)
        redone.append(Pr)
        if _dbg is not None:
            _dbg.setdefault('log', []).append((Pr, R['start'], R['end'], pos))
    return img, redone


def _diff(a, b):
    out = []
    i = 0
    n = len(a)
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and (a[j] != b[j] or (j + 8 < n and a[j:j + 8] != b[j:j + 8])):
                j += 1
            out.append((i, bytes(b[i:j])))
            i = j
        else:
            i += 1
    return out


# --------------------------- Rozpack ---------------------------
def chs_scan(rom):
    out = []
    for P, x in chs_records(rom).items():
        out.append([x['start'], len(x['data']), x['clen'], 'chsr', {'p': P}])
    out.sort()
    return out


def chs_unpack(rom, e):
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
    P = m.get('p')
    x = _rec_info(bytes(rom), P) if P is not None else None
    if not x:
        rec = {v['start']: v for v in chs_records(rom).values()}.get(e[0])
        if not rec:
            return None
        x = rec
    return x['data'], x['clen']


class ChunsoftFmt(Fmt):
    """Набір графіки Shiren GB: шматки по 64 байти, посилання на байти ROM перед шматком."""

    def meta_lines(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        if 'p' in m:
            return ['набір графіки: запис %s, шматків: %d (по 4 тайли)' % (hx(m['p']), e[1] // 64)]
        return None

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'набір перебудовується на місці (адреси шматків задає запис гри)'

    def in_place_err(self, dlg):
        return 'набір можна лише перебудувати на місці.'

    def avail(self, dlg):
        # набір може стати довшим: тоді зсуваються наступні набори (перевіряє chs_plan)
        return 0x1000000 if getattr(dlg, 'chs_plan', None) else dlg.entry[2]

    def blob(self, dlg, d, comp):
        key = ('chsr', bytes(d))
        if key not in dlg.cache:
            m = dlg.entry[4] if len(dlg.entry) > 4 and isinstance(dlg.entry[4], dict) else {}
            try:
                img, redone = chs_plan(dlg.app.rom, m.get('p'), bytes(d))
                diff = _diff(dlg.app.rom, img)
                x = _rec_info(bytes(img), m.get('p'))
                bl = bytes(img[x['start']:x['end']]) if x else b''
                dlg.cache[key] = (bl, None, (diff, redone))
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex), None)
        blob, dlg.err, dlg.chs_plan = dlg.cache[key]
        return blob

    def info_first(self, dlg, d, blob):
        p = getattr(dlg, 'chs_plan', None)
        if not p:
            return None
        n = len(p[1]) - 1
        return 'Нові дані: %s байт; набір — %s байт.%s' % (
            fmt(len(d)), fmt(len(blob)),
            (' Наборів, що посилаються на змінені байти й будуть перекодовані (вигляд не зміниться): %d.' % n) if n > 0 else '')

    def place_lines(self, dlg, tgt, blob, lines):
        lines.append('Набір перебудовується на місці: адреси шматків у записі гри буде оновлено.')
        return False

    def before_apply(self, dlg, moved):
        dlg.app.chs_pending = getattr(dlg, 'chs_plan', None)

    def pack_for(self, rom, e, data):
        return NotImplemented      # вставка перебудовує й набори, що посилаються на змінені байти

    def apply(self, app, entry, blob, target, ptrs, compressed, data_len, mode2):
        pend = getattr(app, 'chs_pending', None)
        app.chs_pending = None
        if not pend:
            return True
        diff, redone = pend
        for o, b in diff:
            app.rom[o:o + len(b)] = b
        app.modified = True
        ents = merge_entries(app.rom, [e for e in app.entries if entry_fmt(e) != 'chsr'], app.platform)
        m = entry[4] if len(entry) > 4 and isinstance(entry[4], dict) else {}
        sel = next((e[0] for e in ents if entry_fmt(e) == 'chsr' and isinstance(e[4], dict)
                    and e[4].get('p') == m.get('p')), entry[0])
        app.new_offs.add(sel)
        app.fill_list(ents, select_off=sel)
        app.update_fileinfo()
        app.set_status('Набір перебудовано (перекодовано наборів: %d). Збережіть ROM (Ctrl+S).' % len(redone))
        return True


# =====================================================================
#  Dragon Quest I & II (SNES). Розпаковувач JSL $01:FD44 (A — банк, X — адреса, $56 — куди, банк 7E):
#  класичний LZSS Окумури — [u16 розмір, старший байт першим], кільце 4 КБ з нулями, запис з $FEE,
#  байт прапорців (молодший біт першим, 1 — байт як є), посилання b0 b1: позиція b0 | (b1 & F0) << 4,
#  довжина (b1 & F) + 3; кінця немає (зупиняється за розміром). Будь-які байти «розпаковуються», тож
#  блоки беремо лише з таблиць 3-байтових вказівників [lo][hi][банк] (рядки з кроком 3–16 байтів, щонайменше
#  3 поспіль, хоча б 2 різні адреси) і суворо перевіряємо потік (розмір кратний 16, невикористані біти
#  останнього байта прапорців — нулі, посилання не виходить за розмір). Частину блоків гра бере ще й
#  з коду, тож блоки замінюються лише на місці.
# =====================================================================
_DQ_SIG = bytes.fromhex('8b850c48abc220bd0000e8e8e220ebc2208504')


def dq_check(r, o, maxout=0x8000):
    """Сувора перевірка потоку: (розмір, довжина стисненого) або None."""
    n = len(r)
    if o < 0 or o + 2 > n:
        return None
    size = r[o] << 8 | r[o + 1]
    if size < 0x10 or size > maxout or size & 0xf:
        return None
    p = o + 2
    got = 0
    lim = min(n, (o // 0x8000 + 1) * 0x8000)
    while got < size:
        if p >= lim:
            return None
        fl = r[p]
        p += 1
        for b in range(8):
            if got >= size:
                if fl >> b:
                    return None
                break
            if fl >> b & 1:
                p += 1
                got += 1
            else:
                if p + 2 > lim:
                    return None
                L = (r[p + 1] & 15) + 3
                p += 2
                if got + L > size:
                    return None
                got += L
    if p > lim:
        return None
    return size, p - o


def dq_decode(r, o):
    x = dq_check(r, o)
    if not x:
        return None
    size, cl = x
    ring = bytearray(0x1000)
    rp = 0xfee
    out = bytearray()
    p = o + 2
    while len(out) < size:
        fl = r[p]
        p += 1
        for b in range(8):
            if len(out) >= size:
                break
            if fl >> b & 1:
                c = r[p]
                p += 1
                out.append(c)
                ring[rp] = c
                rp = (rp + 1) & 0xfff
            else:
                b0, b1 = r[p], r[p + 1]
                p += 2
                q = b0 | (b1 & 0xf0) << 4
                for k in range((b1 & 15) + 3):
                    c = ring[(q + k) & 0xfff]
                    out.append(c)
                    ring[rp] = c
                    rp = (rp + 1) & 0xfff
    return bytes(out), cl


_DQ_CACHE = {}


def dq_scan(rom):
    r = bytes(rom)
    if r.find(_DQ_SIG) < 0:
        return []
    import zlib
    key = (len(r), zlib.crc32(r))
    if key in _DQ_CACHE:
        return [list(e[:4]) + [dict(e[4])] for e in _DQ_CACHE[key]]
    n = len(r)
    nb = n // 0x8000
    good = {}
    V = {}
    hb = min(nb, 0x80) - 1
    pat = _re.compile(rb'(?=[\x80-\xff][%s-%s\x80-%s])' % (_re.escape(b'\x00'), _re.escape(bytes([hb])),
                                                          _re.escape(bytes([0x80 | hb]))), _re.S)
    for m in pat.finditer(r, 1):
        q = m.start() - 1
        if q + 3 > n:
            break
        b = r[q + 2] & 0x7f
        if b >= nb:
            continue
        o = b * 0x8000 + ((r[q] | r[q + 1] << 8) & 0x7fff)
        if o + 2 > n:
            continue
        sz = r[o] << 8 | r[o + 1]
        if sz & 0xf or sz < 0x10 or sz > 0x8000:
            continue
        v = good.get(o)
        if v is None:
            v = good[o] = dq_check(r, o) or False
        if v:
            V[q] = o
    refs = {}
    t3 = []
    for st in range(3, 17):
        done = set()
        for q in sorted(V):
            if q in done:
                continue
            run = []
            k = q
            while k in V:
                run.append(k)
                done.add(k)
                k += st
            if len(run) < 3:
                continue
            dist = len(set(V[x] for x in run))
            if st == 3:
                if dist < 2:
                    continue
                t3.append((run[0], run[-1]))
            elif not any(a - 0x400 <= run[0] <= b + 0x400 for a, b in t3) and (dist < 3 or st < 8):
                continue          # рядки з кроком > 3 далеко від таблиць — лише записи (крок ≥ 8, 3+ різні адреси)
            for x in run:
                refs.setdefault(V[x], set()).add(x)
    res = []
    end = -1
    for o in sorted(refs):
        size, cl = good[o]
        if o < end:
            continue
        res.append([o, size, cl, 'chdq', {'refs': tuple(sorted(refs[o]))}])
        end = o + cl
    _DQ_CACHE.clear()
    _DQ_CACHE[key] = res
    return [list(e[:4]) + [dict(e[4])] for e in res]


def dq_okenc(data):
    """Оптимальний розбір; кільце спершу заповнене нулями — на них теж можна посилатися."""
    Z = 0xFEE
    D = bytes(Z) + bytes(data)
    N = len(D)
    heads = {}
    best = [None] * N
    for i in range(N):
        if i >= Z:
            lim = min(18, N - i)
            if lim >= 3:
                lst = heads.get(D[i:i + 3], ())
                bl = 2
                bp = 0
                for j in range(len(lst) - 1, max(-1, len(lst) - 4096), -1):
                    p = lst[j]
                    if i - p > 4078:
                        break
                    if bl >= lim:
                        break
                    if D[p + bl] != D[i + bl]:
                        continue
                    L = 3
                    while L < lim and D[p + L] == D[i + L]:
                        L += 1
                    if L > bl:
                        bl, bp = L, p
                if bl >= 3:
                    best[i] = (bl, bp)
        if i + 3 <= N:
            heads.setdefault(D[i:i + 3], []).append(i)
    INF = 1 << 60
    cost = [INF] * (N + 1)
    how = [0] * (N + 1)
    cost[N] = 0
    for i in range(N - 1, Z - 1, -1):
        c = 9 + cost[i + 1]
        h = 0
        if best[i]:
            L, p = best[i]
            for m in range(3, L + 1):
                v = 17 + cost[i + m]
                if v < c:
                    c, h = v, m
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = Z
    fp = -1
    nb = 8
    while i < N:
        if nb == 8:
            fp = len(out)
            out.append(0)
            nb = 0
        m = how[i]
        if not m:
            out[fp] |= 1 << nb
            out.append(D[i])
            i += 1
        else:
            pos = best[i][1] & 0xFFF
            out += bytes((pos & 0xFF, (pos >> 4) & 0xF0 | (m - 3)))
            i += m
        nb += 1
    return bytes(out)



def dq_pack(data):
    if not data or len(data) > 0xffff:
        raise ValueError('розмір даних має бути від 1 до 65535 байтів')
    return bytes((len(data) >> 8, len(data) & 0xff)) + dq_okenc(data)


class DQFmt(Fmt):
    """Dragon Quest I & II: лише заміна на місці (частину блоків гра бере з коду)."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'на частину блоків посилається код гри, тож блок замінюється лише на місці'

    def in_place_err(self, dlg):
        return 'на частину блоків посилається код гри, тож блок можна лише замінити на місці.'

    def pack_for(self, rom, e, data):
        return dq_pack(data)


# =====================================================================
#  Dragon Quest V (SNES). Графіку розпаковує «DMA RLE» з банку $1F ($1F:D28B/D2DB/D39F): керуючий байт
#  c: 00–7E — c+1 байтів як є (DMA з ROM); 7F — продовження з початку наступного банку; 80 — кінець;
#  81–FF — наступний байт (c & 7F)+1 разів. Ресурс — ДВА проходи поспіль однакової довжини: спершу молодші
#  байти слів ($2118), потім старші ($2119); Rozpack показує їх переплетеними (звичайні тайли SNES).
#  Ресурси лежать ланцюжками впритул один за одним; адреси гра бере з коду глибоко в різних місцях, тож
#  ланцюжки починаються з відомих (перевірених у грі) початків і йдуть уперед, поки пари проходів
#  сходяться. Лише заміна на місці.
# =====================================================================
_D5_SIG = bytes.fromhex('8d71438609b2093024c97ff0431a8d7543c22029ff')
_D5_ANCHORS = (0x18829, 0x18951, 0x2026e, 0x21287, 0x21302, 0x60000, 0x63689, 0x6a404, 0x72484,
               0x7276b, 0x72da1, 0x736c6, 0x78085, 0x7d97b, 0x7ded5, 0x7e13c, 0x7e41f, 0x1596c0)


def d5_pass(r, p, maxout=0x8000):
    """Один прохід: (дані, кінець) або None."""
    n = len(r)
    out = bytearray()
    while True:
        if p >= n:
            return None
        c = r[p]
        if c == 0x80:
            return bytes(out), p + 1
        if c == 0x7f:
            p = (p // 0x8000 + 1) * 0x8000
            continue
        if c < 0x80:
            k = c + 1
            if p + 1 + k > min(n, (p // 0x8000 + 1) * 0x8000):
                return None
            out += r[p + 1:p + 1 + k]
            p += 1 + k
        else:
            if p + 2 > n:
                return None
            out += bytes([r[p + 1]]) * ((c & 0x7f) + 1)
            p += 2
        if len(out) > maxout:
            return None


def d5_pair(r, p):
    a = d5_pass(r, p)
    if not a or len(a[0]) < 16:
        return None
    b = d5_pass(r, a[1])
    if not b or len(b[0]) != len(a[0]):
        return None
    return bytes(x for pr in zip(a[0], b[0]) for x in pr), b[1] - p


def d5_scan(rom):
    r = bytes(rom)
    if r.find(_D5_SIG) < 0 or r[0x7fc0:0x7fcc] != b'DRAGONQUEST5':
        return []
    seen = {}
    for a in _D5_ANCHORS:
        p = a
        while p not in seen:
            x = d5_pair(r, p)
            if not x:
                break
            seen[p] = (len(x[0]), x[1])
            p += x[1]
    res = []
    end = -1
    for p in sorted(seen):
        if p < end:
            continue
        res.append([p, seen[p][0], seen[p][1], 'chd5', {}])
        end = p + seen[p][1]
    return res


def _d5_cmds(d):
    """Оптимальний розбір одного проходу: [('l', байти) | ('r', байт, n)]."""
    n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    cost[n] = 0
    how = [None] * n
    for i in range(n - 1, -1, -1):
        rl = 1
        while i + rl < n and d[i + rl] == d[i] and rl < 128:
            rl += 1
        best, h = INF, None
        for k in range(2, rl + 1):
            v = 2 + cost[i + k]
            if v < best:
                best, h = v, ('r', k)
        for k in range(1, min(127, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < best:
                best, h = v, ('l', k)
        cost[i] = best
        how[i] = h
    out = []
    i = 0
    while i < n:
        t, k = how[i]
        out.append(('l', d[i:i + k]) if t == 'l' else ('r', d[i], k))
        i += k
    return out


def d5_layout(p, passes, limit):
    """Розкладає проходи з адреси p (з переходами 7F через межу банку). -> {адреса: байти} або None."""
    w = {}
    for d in passes:
        for cmd in _d5_cmds(d) + [('e',)]:
            while True:
                be = (p // 0x8000 + 1) * 0x8000
                need = 1 if cmd[0] == 'e' else (2 if cmd[0] == 'r' else 1 + len(cmd[1]))
                if p + need <= be - (0 if cmd[0] == 'e' else 1) or (cmd[0] == 'e' and p + 1 <= be):
                    break
                if cmd[0] == 'l' and be - 1 - p >= 2:
                    k = be - 1 - p - 1           # частина літералу до межі банку, далі 7F
                    w[p] = bytes((k - 1,)) + bytes(cmd[1][:k])
                    p += 1 + k
                    cmd = ('l', cmd[1][k:])
                    continue
                w[p] = b'\x7f'
                p = be
                if p >= limit:
                    return None
            if cmd[0] == 'e':
                b = b'\x80'
            elif cmd[0] == 'r':
                b = bytes((0x80 | (cmd[2] - 1), cmd[1]))
            else:
                b = bytes((len(cmd[1]) - 1,)) + bytes(cmd[1])
            w[p] = b
            p += len(b)
            if p > limit:
                return None
    return w


class D5Fmt(Fmt):
    """Dragon Quest V: два проходи RLE, лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси ресурсів гра бере з коду, тож ресурс замінюється лише на місці'

    def in_place_err(self, dlg):
        return 'адреси ресурсів гра бере з коду, тож ресурс можна лише замінити на місці.'

    def pack_for(self, rom, e, data):
        return d5_pack_at(e[0], data, e[0] + e[2])


def d5_pack_at(p, data, limit):
    if len(data) % 2:
        raise ValueError('розмір даних має бути парним (слова відеопам\'яті)')
    w = d5_layout(p, [bytes(data[0::2]), bytes(data[1::2])], limit)
    if w is None:
        # не вмістилося — повертаємо послідовне кодування (Rozpack скаже, що більше за оригінал)
        w = d5_layout(p, [bytes(data[0::2]), bytes(data[1::2])], 1 << 30)
    lo = min(w)
    hi = max(k + len(v) for k, v in w.items())
    out = bytearray(b'\xff' * (hi - lo))
    for k, v in w.items():
        out[k - lo:k - lo + len(v)] = v
    return bytes(out)


def _chs_detect(rom, platform):
    if platform == 'gb':
        return bool(_SIG.search(bytes(rom[:0x4000])))
    if platform == 'snes':
        r = bytes(rom)
        return r.find(_DQ_SIG) >= 0 or r.find(_D5_SIG) >= 0
    return False


def _chs_scan_tables(rom, platform):
    if platform == 'gb':
        return chs_scan(rom)
    if platform == 'snes':
        return dq_scan(rom) + d5_scan(rom)
    return []


def _chs_probe_block(rom, off, kind, max_size, strict):
    if kind == 'chdq':
        return dq_check(rom, off)
    if kind == 'chd5':
        x = d5_pair(bytes(rom), off)
        return (len(x[0]), x[1]) if x else None
    if kind != 'chsr':
        return None
    for x in chs_records(rom).values():
        if x['start'] == off:
            return len(x['data']), x['clen']
    return None


def _chs_unpack(rom, e):
    if entry_fmt(e) == 'chdq':
        return dq_decode(bytes(rom), e[0])
    if entry_fmt(e) == 'chd5':
        return d5_pair(bytes(rom), e[0])
    return chs_unpack(rom, e)


def _chs_pack(data, kind, meta):
    if kind == 'chdq':
        return dq_pack(data)
    if kind == 'chd5':
        raise ValueError('ресурс Dragon Quest V пакується лише вставкою на місце')
    raise ValueError('набір Shiren перебудовується лише вставкою в ROM')


BEHAVIORS = {'chsr': ChunsoftFmt, 'chdq': DQFmt, 'chd5': D5Fmt}


# =====================================================================
#  Pokémon Mystery Dungeon (GBA) — AT4PX (колишній pmd_gba.py)
# =====================================================================
# =====================================================================
#  Блок: [«AT4PX»][довжина блоку 16][9 керівних напівбайтів][розмір даних 16] + потік.
#  Байт прапорців (від старшого біта): 1 — літерал; 0 — команда-байт c:
#    старший напівбайт h дорівнює i-му керівному → два байти за шаблоном i з молодшого напівбайта L
#      (i=0: LLLL; 1: L,L+1,L+1,L+1; 2: L,L−1,L,L; 3: L,L,L−1,L; 4: L,L,L,L−1; 5: L,L−1,L−1,L−1;
#       6: L,L+1,L,L; 7: L,L,L+1,L; 8: L,L,L,L+1 — напівбайти по порядку старший/молодший);
#    інакше — повтор довжиною h+3 з відстані 0x1000 − (молодший напівбайт c × 256 + наступний байт).
#  Розпаковувач гри (0x0800AAB4) зупиняється за довжиною блоку. На блоки є звичайні вказівники,
#  тож блок можна переносити. ROM уже має 32 МБ, тому «вільне місце» й «у кінець» — це прогалини
#  з FF усередині ROM.
# =====================================================================
_PAT = ((0, 0, 0, 0), (0, 1, 1, 1), (0, -1, 0, 0), (0, 0, -1, 0), (0, 0, 0, -1),
        (0, -1, -1, -1), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))


def px_dec(r, o):
    """(дані, довжина блоку) або None."""
    if bytes(r[o:o + 5]) != b'AT4PX' or o + 18 > len(r):
        return None
    clen = r[o + 5] | r[o + 6] << 8
    flags = list(r[o + 7:o + 16])
    dlen = r[o + 16] | r[o + 17] << 8
    if clen < 18 or o + clen > len(r):
        return None
    p = o + 18
    end = o + clen
    out = bytearray()
    while p < end:
        f = r[p]
        p += 1
        for b in range(8):
            if p >= end:
                break
            if f & (0x80 >> b):
                out.append(r[p])
                p += 1
                continue
            c = r[p]
            p += 1
            h, L = c >> 4, c & 15
            i = None
            for k in range(9):              # як у грі: за збігу кількох перемагає останній
                if flags[k] == h:
                    i = k
            if i is not None:
                ns = [(L + x) & 15 for x in _PAT[i]]
                out.append(ns[0] << 4 | ns[1])
                out.append(ns[2] << 4 | ns[3])
            else:
                if p >= end:
                    return None
                d = 0x1000 - ((L << 8) | r[p])
                p += 1
                if d > len(out):
                    return None
                for _ in range(h + 3):
                    out.append(out[-d])
        if len(out) > 0x10000:
            return None
    if len(out) != dlen:
        return None
    return bytes(out), clen


def _pattern(b1, b2):
    ns = (b1 >> 4, b1 & 15, b2 >> 4, b2 & 15)
    L = ns[0]
    for i, pt in enumerate(_PAT):
        if all(((L + pt[k]) & 15) == ns[k] for k in range(4)):
            return i, L
    return None


def _matches(d, depth=256):
    n = len(d)
    head = {}
    prev = [-1] * n
    M = [None] * n
    for i in range(n):
        if i + 3 <= n:
            k = d[i:i + 3]
            j = head.get(k, -1)
            bl, c, lst = 2, 0, None
            lim = min(18, n - i)
            while j >= 0 and i - j <= 0x1000 and c < depth:
                if bl < lim and d[j + bl] == d[i + bl]:
                    l = 3
                    while l < lim and d[j + l] == d[i + l]:
                        l += 1
                    if l > bl:
                        bl = l
                        if lst is None:
                            lst = []
                        lst.append((l, i - j))
                        if l == lim:
                            break
                j = prev[j]
                c += 1
            M[i] = lst
            prev[i] = head.get(k, -1)
            head[k] = i
    return M


def _encode(d, M, flags):
    n = len(d)
    fl = set(flags)
    allowed = [h for h in range(16) if h not in fl]
    pat = [None] * n
    for i in range(n - 1):
        pat[i] = _pattern(d[i], d[i + 1])
    cost = [0] * (n + 1)
    ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = 9 + cost[i + 1]
        b = None
        if pat[i] is not None:
            v = 9 + cost[i + 2]
            if v < best:
                best, b = v, ('p',)
        if M[i]:
            lo = 3
            for L, dd in M[i]:
                for h in allowed:
                    l = h + 3
                    if lo <= l <= L:
                        v = 17 + cost[i + l]
                        if v < best:
                            best, b = v, ('m', l, dd)
                lo = L + 1
        cost[i] = best
        ch[i] = b
    body = bytearray()
    i = 0
    while i < n:
        fp = len(body)
        body.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            c = ch[i]
            if c is None:
                f |= 0x80 >> k
                body.append(d[i])
                i += 1
            elif c[0] == 'p':
                pi, L = pat[i]
                body.append(flags[pi] << 4 | L)
                i += 2
            else:
                l, dd = c[1], c[2]
                v = 0x1000 - dd
                body.append((l - 3) << 4 | v >> 8)
                body.append(v & 0xFF)
                i += l
        body[fp] = f
    clen = 18 + len(body)
    if clen > 0xFFFF:
        raise ValueError('Стиснений блок задовгий (понад 64 КБ).')
    return b'AT4PX' + struct.pack('<H', clen) + bytes(flags) + struct.pack('<H', n) + bytes(body)


def px_compress(data, hint=None):
    d = bytes(data)
    if len(d) > 0xFFFF:
        raise ValueError('Дані задовгі (понад 64 КБ).')
    M = _matches(d)
    # гістограма корисних довжин збігів (довжина − 3): залишаємо 7 найкорисніших
    hist = [0] * 16
    for lst in M:
        if lst:
            hist[min(lst[-1][0], 18) - 3] += lst[-1][0]
    order = sorted(range(16), key=lambda h: -hist[h])
    cands = []
    for keep in (order[:7], [0, 1, 2, 3, 4, 5, 15], [0, 1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 6, 15]):
        flags = [h for h in range(16) if h not in keep][:9]
        if flags not in cands:
            cands.append(flags)
    if hint and len(hint) == 9 and len(set(hint)) == 9 and list(hint) not in cands:
        cands.insert(0, list(hint))
    best = None
    bf = None
    for flags in cands:
        z = _encode(d, M, flags)
        if best is None or len(z) < len(best):
            best, bf = z, flags
    # місцевий пошук: міняємо один керівний напівбайт на одну з довжин
    for _round in range(2):
        improved = False
        keep = [h for h in range(16) if h not in bf]
        for hin in list(bf):
            for hout in keep:
                fl = [hout if x == hin else x for x in bf]
                z = _encode(d, M, fl)
                if len(z) < len(best):
                    best, bf, improved = z, fl, True
                    break
            if improved:
                break
        if not improved:
            break
    return best


def px_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    offs = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n})
    out = []
    for o in offs:
        if r[o] != 0x41 or r[o:o + 5] != b'AT4PX':
            continue
        x = px_dec(r, o)
        if x:
            out.append([o, len(x[0]), x[1], 'at4px', {'n': len(x[0]), 'flags': list(r[o + 7:o + 16])}])
    return out


class PXFmt(Fmt):
    def free_target(self, dlg):
        """ROM гри вже 32 МБ (більше GBA не вміє), тож «вільне місце» — це прогалини з байтів FF
        усередині ROM (у цій версії ~0x272B3C, понад 560 КБ). Шукаємо першу, що вміщує блок."""
        need = len(dlg.blob()) + 0x20
        rom = dlg.app.rom
        i = bytes(rom).find(b'\xff' * (need + 0x10), 0x100000)
        if i < 0:
            return None
        return (i + 0x10 + 3) & ~3

    def end_target(self, dlg):
        n = len(dlg.app.rom)
        if n >= 0x2000000:
            t = self.free_target(dlg)
            if t is not None:
                return t
        return None


def _pmd_detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(b'AT4PX') >= 0


def _pmd_scan_tables(rom, platform):
    return px_scan(rom) if platform == 'gba' else []


def _pmd_scan_full(rom, platform, opt):
    return []


def _pmd_unpack(rom, e):
    return px_dec(rom, e[0])


def _pmd_pack(data, kind, meta):
    return px_compress(data, (meta or {}).get('flags'))


def _pmd_probe_block(rom, off, kind, max_size, strict):
    x = px_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


# ---- спільний вхід плагіна (Pokémon Mystery Dungeon (GBA) додано сюди) ----
_PMD_PLATFORMS = ('gba',)
_PMD_KINDS = set({'at4px': 'Chunsoft AT4PX: LZ + двобайтові шаблони напівбайтів'})

_PMD_T_PLATFORMS = PLATFORMS
PLATFORMS = tuple(dict.fromkeys(tuple(PLATFORMS) + tuple(_PMD_PLATFORMS)))

def detect(rom, platform):
    return (platform in _PMD_T_PLATFORMS and _chs_detect(rom, platform)) or (platform in _PMD_PLATFORMS and _pmd_detect(rom, platform))


def scan_tables(rom, platform):
    out = []
    if platform in _PMD_T_PLATFORMS and _chs_detect(rom, platform):
        r = _chs_scan_tables(rom, platform)
        out += r or []
    if platform in _PMD_PLATFORMS and _pmd_detect(rom, platform):
        r = _pmd_scan_tables(rom, platform)
        out += r or []
    return out


def scan_full(rom, platform, opt):
    out = []
    if platform in _PMD_PLATFORMS and _pmd_detect(rom, platform):
        r = _pmd_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    return out


def unpack(rom, e):
    if entry_fmt(e) in _PMD_KINDS:
        return _pmd_unpack(rom, e)
    return _chs_unpack(rom, e)


def pack(data, kind, meta):
    if kind in _PMD_KINDS:
        return _pmd_pack(data, kind, meta)
    return _chs_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    if kind in _PMD_KINDS:
        return _pmd_probe_block(rom, off, kind, max_size, strict)
    return _chs_probe_block(rom, off, kind, max_size, strict)


FORMATS = dict(FORMATS, **{'at4px': 'Chunsoft AT4PX: LZ + двобайтові шаблони напівбайтів'})
BEHAVIORS = dict(BEHAVIORS, **{'at4px': PXFmt})
