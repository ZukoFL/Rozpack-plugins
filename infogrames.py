# -*- coding: utf-8 -*-
"""Плагін Rozpack. Infogrames: заміна пар байтів (BPE) Asterix (SNES); RLE з кінця Asterix (GB);
RLE тайлів Fantasia (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import Counter as _Counter

API = 1
NAME = 'Infogrames (Asterix, SNES і GB; Fantasia, MD)'
PLATFORMS = ('snes', 'gb', 'md')
ORDER = 72
FORMATS = {'igbp': 'Infogrames BPE (Asterix)', 'igrl': 'Infogrames RLE з кінця (Asterix, GB)',
           'igft': 'Infogrames RLE тайлів (Fantasia, MD)'}


# =====================================================================
#  Asterix (SNES, LoROM): блок = [2 байти, розпаковувач їх пропускає] + частини
#  [n][ще (0/1)][к-сть байтів потоку (u16)] + n кодів + n лівих байтів + n правих байтів + потік.
#  n = 0 — потік як є. Інакше кожен байт потоку, що є кодом, розгортається в пару (рекурсивно);
#  код можна використати кілька разів: усередині запису i байт v розгортається найпізнішим записом
#  j < i (або ≤ i для старіших) з кодом v; на верхньому рівні — останнім записом. «Ще» = 1 —
#  далі наступна частина з новим словником. Розпаковане починається з 4 байтів заголовка (00 00 00 04
#  для тайлів). Блоки шукаємо за самим форматом (адреси передаються в стеку з різних місць коду):
#  потік має закінчуватися в межах банку, розпаковане — починатися з 00 00 00 04 (графіка); з перекритих
#  кандидатів беремо набір з найбільшим покриттям. Лише заміна на місці.
# =====================================================================
_IG_SIG = _re.compile(rb'\xa2\x01\x01\xa9\x00\x9d\x10\x01\xca\x10\xfa\xb7.\x85.\xc8\xb7.\x85.', _re.S)


def _ig_seg(r, y):
    n = r[y]
    more = r[y + 1]
    cnt = r[y + 2] | r[y + 3] << 8
    return n, more, cnt


def ig_decode(r, o, maxout=0x10000, need=None):
    """(дані, довжина блоку) або None. need — зупинитися після стількох байтів виводу."""
    y = o + 2
    out = bytearray()
    try:
        while True:
            n, more, cnt = _ig_seg(r, y)
            if more > 1:
                return None
            y += 4
            if n == 0:
                if y + cnt > len(r):
                    return None
                out += r[y:y + cnt]
                y += cnt
            else:
                A = [0] + list(r[y:y + n])
                y += n
                B = [0] + list(r[y:y + n])
                y += n
                C = [0] + list(r[y:y + n])
                y += n
                head = [0] * 256
                prev = [0] * (n + 1)
                for i in range(1, n + 1):
                    prev[i] = head[A[i]]
                    head[A[i]] = i

                def sub(v, ctx):
                    j = head[v]
                    if not j:
                        return 0
                    if j < ctx:
                        return j
                    x = prev[j]
                    while x:
                        if x <= ctx:
                            return x
                        x = prev[x]
                    return 0
                for _ in range(cnt):
                    b = r[y]
                    y += 1
                    k = head[b]
                    if not k:
                        out.append(b)
                    else:
                        st = [(C[k], k), (B[k], k)]
                        while st:
                            v, ctx = st.pop()
                            e = sub(v, ctx)
                            if e:
                                if len(st) > 600:
                                    return None
                                st.append((C[e], e))
                                st.append((B[e], e))
                            else:
                                out.append(v)
                                if len(out) > maxout:
                                    return None
                    if need and len(out) >= need:
                        return bytes(out), y - o
            if need and len(out) >= need:
                return bytes(out), y - o
            if not more:
                break
    except IndexError:
        return None
    return bytes(out), y - o


# ---------------------------------------------------------------------
#  Пакування: частини по 512 байтів і більше (вибір меж — динамічне програмування), у кожній —
#  жадібна заміна найчастішої пари на невикористаний байт (до 255 записів).
# ---------------------------------------------------------------------
def _ig_bpe(d, tie='first', maxn=255, minfreq=4):
    """Жадібна заміна найчастішої пари (точний підрахунок без перекриттів); з рівних —
    та, що трапляється першою (так робить оригінальний пакувальник) або останньою."""
    d = list(d)
    present = [0] * 256
    for v in d:
        present[v] += 1
    A = []
    B = []
    C = []
    while len(A) < maxn:
        free = [v for v in range(256) if present[v] == 0]
        if not free:
            break
        pc = _Counter(zip(d, d[1:]))
        if not pc:
            break
        top = pc.most_common(1)[0][1]
        if top < minfreq:
            break
        exact = {}
        for p, f in pc.items():
            if f < minfreq:
                continue
            if p[0] == p[1]:
                cnt = 0
                i = 0
                while i < len(d) - 1:
                    if d[i] == p[0] and d[i + 1] == p[1]:
                        cnt += 1
                        i += 2
                    else:
                        i += 1
                f = cnt
            exact[p] = f
        if not exact:
            break
        m = max(exact.values())
        if m < minfreq:
            break
        cands = {p for p, f in exact.items() if f == m}
        p = None
        if tie in ('first', 'last'):
            rng = range(len(d) - 1) if tie == 'first' else range(len(d) - 2, -1, -1)
            for i in rng:
                q = (d[i], d[i + 1])
                if q in cands:
                    p = q
                    break
        elif tie == 'lo':
            p = min(cands)
        elif tie == 'hi':
            p = max(cands)
        elif tie == 'lob':
            p = min(cands, key=lambda q: (q[1], q[0]))
        else:
            p = max(cands, key=lambda q: (q[1], q[0]))
        f = m
        c = free[0]
        a, b = p
        nd = []
        i = 0
        L = len(d)
        while i < L:
            if i < L - 1 and d[i] == a and d[i + 1] == b:
                nd.append(c)
                i += 2
            else:
                nd.append(d[i])
                i += 1
        present[a] -= f
        present[b] -= f
        present[c] += f
        d = nd
        A.append(c)
        B.append(a)
        C.append(b)
    return A, B, C, d


def _ig_part(data, ties=('first',)):
    best = bytes((0, 1)) + len(data).to_bytes(2, 'little') + bytes(data)
    for t in ties:
        A, B, C, d = _ig_bpe(data, t)
        if 3 * len(A) + len(d) < len(data):
            s = bytes((len(A), 1)) + len(d).to_bytes(2, 'little') + bytes(A) + bytes(B) + bytes(C) + bytes(d)
            if len(s) < len(best):
                best = s
    return best


def ig_encode(data, hdr2=b'\0\0'):
    """Найкоротший із кількох поділів на частини."""
    data = bytes(data)
    cands = [_ig_encode_dp(data, hdr2)]
    if len(data) <= 0x4000:
        cands.append(_ig_join(hdr2, [_ig_part(data, ('first', 'last', 'lo', 'hi', 'lob', 'hib'))]))
    cands.append(_ig_encode_dp(data, hdr2, 1024, 12288))
    if len(data) <= 0x1000:
        cands.append(_ig_encode_dp(data, hdr2, 128, 4096))
    return min(cands, key=len)


def _ig_join(hdr2, parts):
    out = bytearray(hdr2[:2].ljust(2, b'\0'))
    for k, s in enumerate(parts):
        s = bytearray(s)
        s[1] = 0 if k == len(parts) - 1 else 1
        out += s
    return bytes(out)


def _ig_encode_dp(data, hdr2=b'\0\0', step=512, maxseg=6144):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    pts = list(range(0, n, step)) + [n]
    INF = 1 << 60
    best = [INF] * len(pts)
    best[-1] = 0
    choice = [None] * len(pts)
    for i in range(len(pts) - 2, -1, -1):
        p = pts[i]
        for j in range(i + 1, len(pts)):
            e = pts[j]
            if e - p > maxseg and j > i + 1:
                break
            if e - p > 0xFFFF:
                break
            s = _ig_part(data[p:e])
            v = len(s) + best[j]
            if v < best[i]:
                best[i] = v
                choice[i] = (j, s)
    out = bytearray(hdr2[:2].ljust(2, b'\0'))
    parts = []
    i = 0
    while i < len(pts) - 1:
        j, s = choice[i]
        parts.append(s)
        i = j
    for k, s in enumerate(parts):
        s = bytearray(s)
        s[1] = 0 if k == len(parts) - 1 else 1
        out += s
    return bytes(out)


def ig_scan(rom):
    r = bytes(rom)
    if not _IG_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    full = []
    for o in range(hdr, len(r) - 8):
        if r[o + 3] > 1 or not r[o + 2]:
            continue                              # перша частина без словника — не відрізнити від сирих даних
        cnt = r[o + 4] | r[o + 5] << 8
        if not cnt:
            continue
        bank_end = hdr + ((o - hdr) // 0x8000 + 1) * 0x8000
        if o + 6 + 3 * r[o + 2] + cnt > bank_end:
            continue
        h = ig_decode(r, o, need=4)
        if not h or len(h[0]) < 4 or h[0][:4] != b'\0\0\0\x04':
            continue                              # заголовок розпакованої графіки: 00 00 00 04
        x = ig_decode(r, o)
        if not x or len(x[0]) < 64 or o + x[1] > bank_end:
            continue
        full.append((o, len(x[0]), x[1]))
    # найбільше покриття без перекриттів
    full.sort(key=lambda f: f[0] + f[2])
    ends = [f[0] + f[2] for f in full]
    import bisect
    best = [0] * (len(full) + 1)
    ch = [None] * (len(full) + 1)
    for i, f in enumerate(full):
        j = bisect.bisect_right(ends, f[0], 0, i)
        take = best[j] + f[2]
        if take > best[i]:
            best[i + 1] = take
            ch[i + 1] = (i, j)
        else:
            best[i + 1] = best[i]
    sel = []
    i = len(full)
    while i > 0:
        if ch[i]:
            sel.append(full[ch[i][0]])
            i = ch[i][1]
        else:
            i -= 1
    return [[o, n, c, 'igbp', {'h': r[o:o + 2].hex()}] for o, n, c in sorted(sel)]


class InfogramesFmt(Fmt):
    """Адреси блоків передаються з різних місць коду: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреси блоків записано в коді гри в різних місцях.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреси блоків записано в коді гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = ig_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'igbp', {'h': bytes(app.rom[e[0]:e[0] + 2]).hex()}] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Asterix (GB): [u16 A — довжина потоку][u16 B — розмір даних][6 значень][14 кодів-маркерів] + потік (A байтів).
#  Гра читає потік з кінця й пише дані теж з кінця. Байт потоку (читаючи назад):
#    код 2i   → значення i × (16-біт лічильник: далі c, b);   код 2i+1 → значення i × c;
#    код 12   → v, c, b: байт v × bc;   код 13 → v, c: байт v × c (0 — 256);   інше — сам байт.
#  Блоки лежать підряд у банках; адреси більшості передаються з таблиць рівнів — лише заміна на місці.
# =====================================================================
_IR_SIG = _re.compile(rb'\x3a\xe5\x21..\x0e\x06\xbe\x23\x28.\xbe\x23\x28.\x0d\x20\xf5', _re.S)


def ir_decode(r, o):
    try:
        A = r[o] | r[o + 1] << 8
        B = r[o + 2] | r[o + 3] << 8
        if not A or not B or B > 0x8000:
            return None
        V = r[o + 4:o + 10]
        E = r[o + 10:o + 24]
        out = bytearray(B)
        w = B - 1
        lo = o + 24
        h = lo + A - 1
        if h >= len(r):
            return None
        while w >= 0:
            if h < lo:
                return None
            a = r[h]
            h -= 1
            n = None
            for i in range(6):
                if a == E[2 * i]:
                    n = (r[h - 1] << 8 | r[h]) or 0x10000
                    h -= 2
                    v = V[i]
                    break
                if a == E[2 * i + 1]:
                    n = r[h] or 256
                    h -= 1
                    v = V[i]
                    break
            if n is None:
                if a == E[12]:
                    v = r[h]
                    n = (r[h - 2] << 8 | r[h - 1]) or 0x10000
                    h -= 3
                elif a == E[13]:
                    v = r[h]
                    n = r[h - 1] or 256
                    h -= 2
                else:
                    out[w] = a
                    w -= 1
                    continue
            if n > w + 1:
                return None
            out[w - n + 1:w + 1] = bytes((v,)) * n
            w -= n
        if h != lo - 1:
            return None
        return bytes(out), 24 + A
    except IndexError:
        return None


def ir_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0x8000:
        raise ValueError('Розмір даних — від 1 до 32768 байтів.')
    runs = []
    i = 0
    while i < n:
        j = i
        while j < n and d[j] == d[i]:
            j += 1
        runs.append((d[i], j - i))
        i = j
    from collections import Counter
    gain = Counter()
    for v, L in runs:
        if L >= 3:
            gain[v] += L
    V = [v for v, _ in gain.most_common(6)]
    while len(V) < 6:
        V.append(next(x for x in range(256) if x not in V))
    freq = Counter(d)
    E = sorted(range(256), key=lambda x: (freq[x], x in V, x))[:14]
    Es = set(E)
    vi = {v: k for k, v in enumerate(V)}
    toks = []                       # у порядку даних

    def run_tok(v, L):
        if v in vi:
            k = vi[v]
            if L <= 256:
                return bytes((L & 0xFF, E[2 * k + 1]))
            return bytes((L >> 8 & 0xFF, L & 0xFF, E[2 * k]))
        if L <= 256:
            return bytes((L & 0xFF, v, E[13]))
        return bytes((L >> 8 & 0xFF, L & 0xFF, v, E[12]))
    for v, L in runs:
        while L > 0:
            k = min(L, 0xFFFF)
            lit = k * (3 if v in Es else 1)
            rt = run_tok(v, k)
            if len(rt) < lit:
                toks.append(rt)
            elif v in Es:
                toks.extend(bytes((1, v, E[13])) for _ in range(k))
            else:
                toks.append(bytes((v,)) * k)
            L -= k
    st = b''.join(toks)
    if len(st) > 0xFFFF:
        raise ValueError('Потік задовгий.')
    return struct.pack('<HH', len(st), n) + bytes(V) + bytes(E) + st


def ir_scan(rom):
    r = bytes(rom)
    if not _IR_SIG.search(r, 0, 0x4000):
        return []
    found = []
    n = len(r)
    for o in range(n - 24):
        A = r[o] | r[o + 1] << 8
        B = r[o + 2] | r[o + 3] << 8
        if not (8 <= A <= 0x4000 and 64 <= B <= 0x8000 and B + 24 >= A):
            continue
        if o >= 0x4000 and o // 0x4000 != (o + 23 + A) // 0x4000:
            continue
        E = r[o + 10:o + 24]
        if len(set(E)) != 14:
            continue
        x = ir_decode(r, o)
        if x and x[1] <= len(x[0]):
            found.append((o, len(x[0]), x[1]))
    out = []
    last = 0
    for o, m, c in sorted(found):
        if o >= last:
            out.append([o, m, c, 'igrl', {}])
            last = o + c
    return out


class InfogramesGBFmt(Fmt):
    """Адреси блоків — у таблицях рівнів і в коді: лише заміна на місці (розмір у заголовку блоку)."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреси блоків передаються з таблиць рівнів гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреси блоків передаються з таблиць рівнів: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = ir_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'igrl', {}] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []



# =====================================================================
#  Fantasia (Mega Drive): тайли по одному. Перед кожним — байт режиму: 0 — кінець; 2 — 32 байти як є;
#  4 — пікселі по стовпчиках; інший (гра пише 3) — по рядках. Пікселі задано серіями: байт
#  (довжина << 4) | колір, серії тривають, доки наступний байт < $10 (це вже режим наступного тайла).
#  Блоки графіки рівнів: [кількість тайлів (слово)] + потік — гра тримає вказівники і на слово, і на
#  потік. Блоки спрайтів: потік, кількість тайлів — у записі [... кількість (слово)][вказівник].
#  Rozpack переписує вказівники й кількість тайлів, тож блок можна переносити.
# =====================================================================
_FZ_SIG = bytes.fromhex('1018670000b60c40000267000' + '0bc0c4000046700003c')


def fz_decode(r, p, maxt=4096):
    out = bytearray()
    q = p
    n = len(r)
    while True:
        if q >= n:
            return None
        m = r[q]
        q += 1
        if m == 0:
            break
        if m > 15:
            return None
        if m == 2:
            if q + 32 > n:
                return None
            out += r[q:q + 32]
            q += 32
        else:
            px = []
            while True:
                if q >= n:
                    return None
                b = r[q]
                if not b >> 4:
                    break
                px += [b & 15] * (b >> 4)
                q += 1
                if len(px) > 64:
                    return None
            if len(px) != 64:
                return None
            t = bytearray(32)
            if m == 4:
                for i, c in enumerate(px):
                    x, y = divmod(i, 8)
                    t[y * 4 + x // 2] |= c << 4 if not x & 1 else c
            else:
                for i, c in enumerate(px):
                    t[i // 2] |= c << 4 if not i & 1 else c
            out += t
        if len(out) > maxt * 32:
            return None
    return bytes(out), q - p


def _fz_runs(px):
    out = bytearray()
    i = 0
    while i < 64:
        j = i
        while j < 64 and j - i < 15 and px[j] == px[i]:
            j += 1
        out.append((j - i) << 4 | px[i])
        i = j
    return bytes(out)


def fz_encode(data):
    d = bytes(data)
    out = bytearray()
    for k in range(0, len(d) - len(d) % 32, 32):
        t = d[k:k + 32]
        row = [t[i // 2] >> 4 if not i & 1 else t[i // 2] & 15 for i in range(64)]
        col = [row[y * 8 + x] for x in range(8) for y in range(8)]
        a = b'\x03' + _fz_runs(row)
        b = b'\x04' + _fz_runs(col)
        c = b'\x02' + t
        out += min((c, a, b), key=len)       # такий порядок при рівній довжині — як в оригіналі
    return bytes(out) + b'\0'


def fz_scan(rom):
    r = bytes(rom)
    if r.find(_FZ_SIG, 0, min(len(r), 0x40000)) < 0:
        return []
    # кандидати — усі довгі вказівники на потоки (запис спрайта або пара вказівників рівня)
    res = {}
    cache = {}

    def dec(p):
        if p not in cache:
            cache[p] = fz_decode(r, p)
        return cache[p]
    n = len(r)
    for q in range(0, n - 8, 2):
        if r[q] or r[q + 1] >= 0x40:
            continue
        p = int.from_bytes(r[q:q + 4], 'big')
        if not 0x200 <= p < n - 2:
            continue
        nxt = int.from_bytes(r[q + 4:q + 8], 'big')
        if nxt == p - 2:
            # рівень: [вказівник на потік][вказівник на слово кількості]
            x = dec(p)
            if not x or (r[p - 2] << 8 | r[p - 1]) != len(x[0]) // 32:
                continue
            e = res.setdefault(p - 2, ['lvl', x, [], []])
            if e[0] == 'lvl':
                e[2].append((q, 2))
                e[2].append((q + 4, 0))
        elif q >= 2:
            cnt = r[q - 2] << 8 | r[q - 1]
            if not cnt:
                continue
            x = dec(p)
            if not x or cnt != len(x[0]) // 32:
                continue
            e = res.setdefault(p, ['spr', x, [], []])
            if e[0] == 'spr':
                e[2].append((q, 0))
                e[3].append(q - 2)
    out = []
    for o in sorted(res):
        kind, (d, cl), refs, cnts = res[o]
        lvl = kind == 'lvl'
        out.append([o, len(d), cl + (2 if lvl else 0), 'igft',
                    {'lvl': lvl, 'refs': tuple(refs), 'cnt': tuple(cnts)}])
    # прибираємо перекриття (вкладені потоки — хибні збіги)
    keep = []
    end = -1
    for e in out:
        if e[0] >= end:
            keep.append(e)
            end = e[0] + e[2]
    return keep


def fz_unpack(rom, e):
    off = e[0] + (2 if e[4]['lvl'] else 0)
    x = fz_decode(bytes(rom), off)
    if not x:
        return None
    return x[0], x[1] + (2 if e[4]['lvl'] else 0)


def fz_pack(data, meta):
    z = fz_encode(data)
    if meta.get('lvl'):
        z = (len(data) // 32).to_bytes(2, 'big') + z
    return z


class FantasiaFmt(Fmt):
    """Fantasia (MD): вказівники на блок — у записах гри; блок можна переносити."""
    MD_LIMIT = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [q for q, _d in e[4]['refs']]

    def pack_for(self, rom, e, data):
        return fz_pack(data, e[4])

    def extra_warnings(self, dlg, d):
        w = []
        if len(d) % 32:
            w.append(('Розмір має бути кратним 32 байтам (цілі тайли).', True))
        if len(d) != dlg.entry[1]:
            w.append(('Кількість тайлів змінилась (%d → %d): Rozpack оновить її в записах гри, але місця у '
                      'відеопам\'яті може не вистачити.' % (dlg.entry[1] // 32, len(d) // 32), False))
        return w

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for q, dl in entry[4]['refs']:
            if q in ptrs:
                app.rom[q:q + 4] = (target + dl).to_bytes(4, 'big')
                k += 1
        return k

    def update_tables(self, app, entry, blob, data_len):
        for q in entry[4]['cnt']:
            app.rom[q:q + 2] = (data_len // 32).to_bytes(2, 'big')

    def _probe(self, rom, e, off):
        x = fz_unpack(rom, [off, 0, 0, 'igft', e[4]])
        return [off, len(x[0]), x[1], 'igft', e[4]] if x else None

    def reprobe(self, app, e):
        return self._probe(app.rom, e, e[0])

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._probe(app.rom, entry, target)
        return [x] if x else []

def detect(rom, platform):
    if platform == 'md':
        return bytes(rom).find(_FZ_SIG, 0, min(len(rom), 0x40000)) >= 0
    if platform == 'gb':
        return _IR_SIG.search(bytes(rom), 0, 0x4000) is not None
    return platform == 'snes' and _IG_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    if platform == 'md':
        return fz_scan(rom)
    if platform == 'gb':
        return ir_scan(rom)
    return ig_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'igft':
        return fz_unpack(rom, e)
    if e[3] == 'igrl':
        return ir_decode(rom, e[0])
    return ig_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'igft':
        return fz_pack(data, meta)
    if kind == 'igrl':
        return ir_encode(data)
    # перші 2 байти блоку розпаковувач пропускає — зберігаємо оригінальні
    h = bytes.fromhex(meta['h']) if isinstance(meta, dict) and meta.get('h') else b'\0\0'
    return ig_encode(data, h)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'igft':
        return None
    x = ir_decode(rom, off) if kind == 'igrl' else ig_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'igbp': InfogramesFmt, 'igrl': InfogramesGBFmt, 'igft': FantasiaFmt}
