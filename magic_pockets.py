"""Плагін Rozpack. Magic Pockets (GBA): Baldur's Gate: Dark Alliance, Action Man: Robot Atak, Harry Potter and the Goblet of Fire — EZ00 і спрайти PACK.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import heapq

API = 1
NAME = "Magic Pockets (GBA): Baldur's Gate: Dark Alliance, Action Man: Robot Atak, Harry Potter and the Goblet of Fire"
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ez00': 'Magic Pockets EZ00: LZ із кодами Хаффмана', 'mppk': 'Magic Pockets: спрайти PACK (RLE, Action Man)'}

# =====================================================================
#  Ресурси гри лежать у файловій таблиці на початку ROM: записи [зсув від таблиці][розмір],
#  запис 0 — сама таблиця. Частина файлів стиснена форматом «EZ00»:
#    [«EZ00»][розмір даних 32][довжина бітового потоку 32][кількість блоків 8][3 нулі]
#    [бітовий потік 16-бітними словами, біти від молодшого][літерали байтами]
#  Блок: три таблиці Хаффмана (кількість символів 5 біт, довжини кодів по 4 біти) — для довжин серій
#  літералів, відстаней−1 і довжин−2; далі кількість серій (16 біт) і серія, (збіг, серія)…
#  Значення кодуються групою: символ 0/1 — саме значення, символ s ≥ 2 — 1 і ще s−1 біт.
#  Розпаковувач (ARM, копіюється в IWRAM) не використовує розмір із таблиці файлів, тож блок
#  можна переносити: плагін переписує зсув і розмір у записі таблиці.
# =====================================================================
_EZ_SIG = bytes.fromhex('fe1f2de900c0a0e101b0a0e104009ce4')
_EZ_TAB = _re.compile(rb'.\x4a\x40\x0b\x80\x18\x41\x68', _re.S)
import bisect

def ez_dec(r, o):
    """(дані, довжина стисненого) або None."""
    n_r = len(r)
    if o < 0 or o + 18 > n_r or bytes(r[o:o + 4]) != b'EZ00':
        return None
    outsize, litoff = struct.unpack_from('<II', r, o + 4)
    nblk = r[o + 12]
    if not 0 < outsize <= 0x40000 or litoff > 0x40000 or not nblk:
        return None
    ip = o + 16
    lit = ip + litoff
    if lit > n_r:
        return None
    st = [r[ip] | r[ip + 1] << 8, 0, ip]     # біти, лічильник, позиція

    def refill():
        st[2] += 2
        st[1] += 16
        p = st[2]
        h = (r[p] | r[p + 1] << 8) if p + 1 < n_r else 0
        st[0] |= h << st[1]

    def gb(n):
        v = st[0] & ((1 << n) - 1)
        st[0] >>= n
        st[1] -= n
        if st[1] < 0:
            refill()
        return v

    def table():
        n = gb(5)
        lens = [gb(4) for _ in range(n)]
        ent = []
        code, step = 0, 0x8000
        for L in range(1, 17):
            for i, l in enumerate(lens):
                if l == L:
                    c = code >> (16 - L)
                    ent.append(((1 << L) - 1, int(format(c, '0%db' % L)[::-1], 2), i, L))
                    code += step
            step >>= 1
        if not ent or len(ent) > 16:
            raise ValueError
        return ent

    def dec(t):
        bits = st[0] & 0xFFFF
        for m, c, s, L in t:
            if bits & m == c:
                break
        else:
            raise ValueError
        st[0] >>= L
        st[1] -= L
        if st[1] < 0:
            refill()
        if s < 2:
            return s
        return gb(s - 1) | (1 << (s - 1))

    out = bytearray()
    try:
        gb(2)
        for _ in range(nblk):
            t0, t1, t2 = table(), table(), table()
            cnt = gb(16)
            if not cnt:
                return None
            while True:
                n = dec(t0)
                if lit + n > n_r or len(out) + n > outsize:
                    return None
                out += r[lit:lit + n]
                lit += n
                cnt -= 1
                if not cnt:
                    break
                d = dec(t1) + 1
                L = dec(t2) + 2
                if d > len(out) or len(out) + L > outsize:
                    return None
                for _k in range(L):
                    out.append(out[-d])
            if st[2] > o + 16 + litoff + 2:
                return None
    except (ValueError, IndexError):
        return None
    if len(out) != outsize:
        return None
    return bytes(out), lit - o


def _sym(v):
    return v if v < 2 else v.bit_length()
def _hlens(freq):
    syms = [s for s in range(len(freq)) if freq[s]]
    if not syms:
        return [1]
    if len(syms) == 1:
        L = [0] * (syms[0] + 1); L[syms[0]] = 1; return L
    h = [(freq[s], i, [s]) for i, s in enumerate(syms)]
    heapq.heapify(h); depth = {s: 0 for s in syms}; k = len(h)
    while len(h) > 1:
        a = heapq.heappop(h); b = heapq.heappop(h)
        for s in a[2] + b[2]: depth[s] += 1
        k += 1; heapq.heappush(h, (a[0] + b[0], k, a[2] + b[2]))
    L = [0] * (max(syms) + 1)
    for s in syms: L[s] = depth[s]
    return L
def _codes(L):
    out = {}; code = 0; step = 0x8000
    for l in range(1, 17):
        for i, x in enumerate(L):
            if x == l:
                c = code >> (16 - l)
                out[i] = (int(format(c, '0%db' % l)[::-1], 2), l)
                code += step
        step >>= 1
    return out
class _BW:
    def __init__(s): s.v = 0; s.n = 0; s.out = bytearray()
    def put(s, val, n):
        s.v |= (val & ((1 << n) - 1)) << s.n; s.n += n
        while s.n >= 16:
            s.out += struct.pack('<H', s.v & 0xFFFF); s.v >>= 16; s.n -= 16
    def flush(s):
        if s.n: s.out += struct.pack('<H', s.v & 0xFFFF); s.v = 0; s.n = 0
        return bytes(s.out)
def _parse(d, maxd=0x8000, maxl=0x8000, depth=64):
    n = len(d); head = {}; prev = [-1] * n
    toks = []; lit = 0; i = 0
    def best(i):
        if i + 2 > n: return 0, 0
        k = d[i:i+2]; j = head.get(k, -1); bl = 0; bd = 0; c = 0
        lim = min(maxl, n - i)
        while j >= 0 and i - j <= maxd and c < depth:
            if d[j + bl] == d[i + bl] if bl < lim else False:
                l = 2
                while l < lim and d[j + l] == d[i + l]: l += 1
                if l > bl:
                    bl, bd = l, i - j
                    if l == lim: break
            j = prev[j]; c += 1
        return bl, bd
    def ins(i):
        if i + 2 <= n:
            k = d[i:i+2]; prev[i] = head.get(k, -1); head[k] = i
    run = 0
    while i < n:
        l, dd = best(i)
        if l >= 3 or (l == 2 and dd <= 16):
            l2, d2 = best(i + 1) if i + 1 < n else (0, 0)
            if l2 > l + 1:
                ins(i); run += 1; i += 1; continue
            toks.append((run, dd, l)); run = 0
            for k in range(l): ins(i + k)
            i += l
        else:
            ins(i); run += 1; i += 1
    toks.append((run, 0, 0))
    return toks
def ez_enc(data, toks=None, per=65535):
    d = bytes(data)
    if toks is None:
        toks = _parse(d)
    R = [t[0] for t in toks]                       # серії літералів
    M = [None] + [(t[1], t[2]) for t in toks[:-1]]   # M[k] — збіг між R[k-1] і R[k]
    if max(R) >= 0x8000:
        raise ValueError('Задовга серія без повторів (понад 32 КБ).')
    blocks = []      # (серії, збіги між ними)
    k = 0
    while k < len(R):
        if not blocks:
            rr = R[k:k + per]; mm = M[k + 1:k + len(rr)]; k += len(rr)
        else:
            rr = [0] + R[k:k + per - 1]; mm = M[k:k + len(rr) - 1]; k += len(rr) - 1
        blocks.append((rr, mm))
    if len(blocks) > 255: raise ValueError('Забагато блоків.')
    bw = _BW(); lits = bytearray(); pos = 0
    bw.put(0, 2)
    for rr, mm in blocks:
        f0 = [0]*17; f1 = [0]*17; f2 = [0]*17
        for run in rr: f0[_sym(run)] += 1
        for dd, l in mm: f1[_sym(dd - 1)] += 1; f2[_sym(l - 2)] += 1
        tabs = []
        for f in (f0, f1, f2):
            L = _hlens(f)
            if max(L) > 15: raise ValueError('Код Хаффмана задовгий.')
            bw.put(len(L), 5)
            for x in L: bw.put(x, 4)
            tabs.append(_codes(L))
        bw.put(len(rr), 16)
        def val(t, v):
            s = _sym(v); c, l = t[s]; bw.put(c, l)
            if s >= 2: bw.put(v & ((1 << (s - 1)) - 1), s - 1)
        for j, run in enumerate(rr):
            val(tabs[0], run); lits.extend(d[pos:pos + run]); pos += run
            if j < len(mm):
                dd, l = mm[j]
                val(tabs[1], dd - 1); val(tabs[2], l - 2); pos += l
    assert pos == len(d)
    bits = bw.flush()
    hdr = b'EZ00' + struct.pack('<II', len(d), len(bits)) + bytes((len(blocks), 0, 0, 0))
    return hdr + bits + bytes(lits)

def _matches(d, maxd=0x8000, maxl=0x7FFF, depth=256):
    """Для кожної позиції — список (довжина, найближча відстань) зі зростанням довжини."""
    n = len(d); head = {}; prev = [-1] * n
    BL = [None] * n; BD = None
    for i in range(n):
        if i + 2 <= n:
            k = d[i:i+2]; j = head.get(k, -1); bl = 1; bd = 0; c = 0
            lim = min(maxl, n - i)
            while j >= 0 and i - j <= maxd and c < depth:
                if bl < lim and d[j + bl] == d[i + bl]:
                    l = 2
                    while l < lim and d[j + l] == d[i + l]: l += 1
                    if l > bl:
                        bl, bd = l, i - j
                        if BL[i] is None: BL[i] = []
                        BL[i].append((l, bd))
                        if l == lim: break
                j = prev[j]; c += 1
            prev[i] = head.get(k, -1); head[k] = i
    return BL, BD

def _bits(v, tab):
    s = _sym(v)
    return tab.get(s, 20) + (s - 1 if s >= 2 else 0)

def _opt(d, BL, BD, c0, c1, c2):
    n = len(d); INF = 1 << 60
    # cost[i] — мін. біт від позиції i до кінця, якщо в i починається нова серія (після збігу)
    # просте наближення: літерал = 8 біт + (c0 серії розподілено), збіг = c1+c2+c0(0-серії)
    run0 = c0.get(0, 4)
    cost = [0] * (n + 1); ch = [0] * n
    for i in range(n - 1, -1, -1):
        best = 8 + cost[i + 1] + 1; b = 0
        lst = BL[i]
        if lst:
            lo = 2
            for L, dd in lst:
                dc = _bits(dd - 1, c1) + 3
                rng = range(lo, L + 1) if L - lo < 64 else list(range(lo, lo + 32)) + [L]
                for l in rng:
                    v = dc + _bits(l - 2, c2) + cost[i + l]
                    if v < best: best = v; b = (l, dd)
                lo = L + 1
        cost[i] = best; ch[i] = b
    toks = []; run = 0; i = 0
    while i < n:
        c = ch[i]
        if c: toks.append((run, c[1], c[0])); run = 0; i += c[0]
        else: run += 1; i += 1
    toks.append((run, 0, 0))
    return toks


def _lens_map(f):
    L = _hlens(f)
    return {s: L[s] for s in range(len(L)) if L[s]}


def ez_compress(data, iters=2):
    """Найкоротший з кількох варіантів: розбір із підбором ціни за таблицями Хаффмана, різні розміри блоків."""
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    if len(d) > 0x40000:
        raise ValueError('Дані задовгі (понад 256 КБ).')
    BL, _ = _matches(d)
    toks = _parse(d)
    best = None
    for _it in range(iters + 1):
        for per in (65535, 4096, 2048, 1024, 512):
            z = ez_enc(d, toks, per)
            if best is None or len(z) < len(best):
                best = z
        f0, f1, f2 = [0] * 17, [0] * 17, [0] * 17
        for run, dd, l in toks:
            f0[_sym(run)] += 1
            if l:
                f1[_sym(dd - 1)] += 1
                f2[_sym(l - 2)] += 1
        toks = _opt(d, BL, None, _lens_map(f0), _lens_map(f1), _lens_map(f2))
    return best


def _table(r):
    """База файлової таблиці (зсув у ROM) і список (номер, зсув запису, зсув файлу, розмір)."""
    for m in _EZ_TAB.finditer(r):
        s = m.start()
        lit = ((s + 4) & ~3) + r[s] * 4
        if lit + 4 > len(r):
            continue
        b = struct.unpack_from('<I', r, lit)[0] - 0x08000000
        if not 0 <= b < len(r) - 8:
            continue
        o0, n8 = struct.unpack_from('<II', r, b)
        if o0 != 0 or not 8 <= n8 <= 0x80000 or n8 & 7 or b + n8 > len(r):
            continue
        res = []
        for i in range(n8 // 8):
            o, sz = struct.unpack_from('<II', r, b + 8 * i)
            if b + o + sz > len(r):
                continue                 # не файл (або пошкоджений запис) — пропускаємо
            res.append((i, b + 8 * i, b + o, sz))
        # перевірка, що це справді таблиця: більшість записів ідуть один за одним
        seq = sum(1 for k in range(1, len(res)) if 0 <= res[k][2] - (res[k - 1][2] + res[k - 1][3]) < 4)
        if len(res) >= 2 and seq * 2 >= len(res):
            return b, res
    return None, []


def ez_scan(rom):
    r = bytes(rom)
    if r.find(_EZ_SIG) < 0:
        return []
    b, files = _table(r)
    if b is None:
        return []
    starts = sorted(f[2] for f in files)
    out = []
    for i, slot, p, sz in files:
        if r[p:p + 4] != b'EZ00':
            continue
        x = ez_dec(r, p)
        if not x:
            continue
        cl = x[1]
        # місце до наступного файлу (файли вирівняно на 4)
        k = bisect.bisect_right(starts, p)
        nxt = starts[k] if k < len(starts) else len(r)
        room = max(cl, min(nxt, (p + max(cl, sz) + 3) & ~3) - p)
        out.append([p, len(x[0]), room, 'ez00', {'slot': slot, 'base': b, 'n': len(x[0])}])
    return out


class EZFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        m = e[4] or {}
        return [m['slot']] if 'slot' in m else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt == dlg.entry[0]:
            return None
        if tgt & 3:
            return ('Адреса має бути вирівняна на 4 байти: розпаковувач читає заголовок словами.', True)
        if tgt < m.get('base', 0):
            return ('Файл задано зсувом від файлової таблиці: оберіть адресу після 0x%X.' % m.get('base', 0), True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'slot' not in m:
            return None
        x = ez_dec(app.rom, target)
        size = x[1] if x else entry[2]
        struct.pack_into('<II', app.rom, m['slot'], target - m['base'], size)
        return ', оновлено запис файлової таблиці' if target != entry[0] else ''


# =====================================================================
#  Action Man: Robot Atak: спрайти у файлі «PACK»: [«PACK»][зсуви шматків від початку файлу, 32 біти],
#  шматок — 64 тайли (2048 байтів, останній може бути коротшим), стиснені RLE (ARM у IWRAM):
#    1nnnnnnn — n байтів як є; 01nnnnnn — n нулів; 00nnnnnn b — байт b × n.
#  Гра розпаковує лише потрібні тайли (пропускає початок шматка) і дочитує потік у наступний шматок,
#  тож шматки йдуть впритул: лише заміна на місці, залишок заповнюється $80 (команда без виводу).
# =====================================================================
_PK_SIG = bytes.fromhex('7e002de90240b0e11300000a0120d0e4825cb0e1')


def pk_dec(r, p, n=2048):
    """(дані, довжина стисненого); n=None — до першої команди з нулем (останній шматок)."""
    out = bytearray()
    q = p
    try:
        while n is None or len(out) < n:
            b = r[q]
            if b & 0x80:
                k = b & 0x7F
                if not k:
                    break
                if q + 1 + k > len(r):
                    return None
                out += r[q + 1:q + 1 + k]
                q += 1 + k
            elif b & 0x40:
                k = b & 0x3F
                if not k:
                    break
                out += bytes(k)
                q += 1
            else:
                k = b & 0x3F
                if not k:
                    break
                out += bytes((r[q + 1],)) * k
                q += 2
            if len(out) > 0x10000:
                return None
    except IndexError:
        return None
    if n is not None and len(out) != n:
        return None
    if n is None and (not out or len(out) % 32):
        return None
    return bytes(out), q - p


def pk_enc(data, last=False):
    data = bytes(data)
    out = bytearray()
    lit = bytearray()

    def flush():
        while lit:
            k = min(len(lit), 127)
            out.append(0x80 | k)
            out.extend(lit[:k])
            del lit[:k]
    i, n = 0, len(data)
    while i < n:
        j = i
        while j < n and j - i < 63 and data[j] == data[i]:
            j += 1
        run = j - i
        z = data[i] == 0
        if (z and run >= 2) or run >= 3 or (run == 2 and not lit):
            flush()
            if z:
                out.append(0x40 | run)
            else:
                out += bytes((run, data[i]))
            i = j
        else:
            lit.append(data[i])
            i += 1
    flush()
    if last:
        out.append(0)          # кінець останнього шматка (для повторного сканування)
    return bytes(out)


def pk_scan(rom):
    r = bytes(rom)
    if r.find(_PK_SIG) < 0:
        return []
    res = []
    p = r.find(b'PACK')
    while p >= 0:
        if not p & 3 and p + 8 <= len(r):
            # перший шматок завжди лежить одразу за таблицею (його не переносимо) — він задає її довжину
            lim = struct.unpack_from('<I', r, p + 4)[0]
            offs = []
            if 8 <= lim < len(r) - p and not lim & 3 and lim <= 4 + 4 * 0x4000:
                for i in range((lim - 4) // 4):
                    v = struct.unpack_from('<I', r, p + 4 + 4 * i)[0]
                    if not lim <= v < len(r) - p:
                        offs = []
                        break
                    offs.append(v)
            if offs:
                starts = sorted(set(offs))
                cur = []
                ok = True
                for i, v in enumerate(offs):
                    a = p + v
                    k = bisect.bisect_right(starts, v)
                    nxt = p + starts[k] if k < len(starts) else None
                    last = i == len(offs) - 1
                    x = pk_dec(r, a, None if last else 2048)
                    if last and not x and i > 1:
                        break                 # Goblet of Fire: останній зсув — лише кінець даних
                    if not x or (nxt is not None and a + x[1] > nxt):
                        ok = False
                        break
                    room = (nxt - a) if nxt is not None else x[1] + (1 if last else 0)
                    cur.append([a, len(x[0]), max(room, x[1]), 'mppk',
                                {'slot': p + 4 + 4 * i, 'base': p, 'n': len(x[0]), 'last': last, 'first': i == 0}])
                if ok and len(cur) >= 2:
                    res += cur
        p = r.find(b'PACK', p + 4)
    return res


class PKFmt(Fmt):
    """Шматок спрайтів Action Man. Гра дочитує потік далі в наступний шматок (спрайт може починатися
    в кінці одного шматка й тягтися в наступний), тож шматки мусять іти впритул: лише заміна на місці,
    а коротший потік доповнюється командами без виводу ($80)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'шматки PACK мусять іти впритул один за одним'

    def in_place_err(self, dlg):
        return 'шматки PACK мусять іти впритул один за одним (гра читає потік далі в наступний шматок).'

    def _blob(self, e, d):
        m = e[4] or {}
        if m.get('n') is not None and len(d) != m['n']:
            raise ValueError('Розмір шматка має лишитися %d байтів (гра шукає тайли за номером).' % m['n'])
        b = pk_enc(d, bool(m.get('last')))
        if len(b) < e[2]:
            b += b'\x80' * (e[2] - len(b))
        return b

    def blob(self, dlg, d, comp):
        key = ('mppk', dlg.entry[0], bytes(d))
        if key not in dlg.cache:
            try:
                dlg.cache[key] = (self._blob(dlg.entry, bytes(d)), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def pack_for(self, rom, e, data):
        return self._blob(e, bytes(data))

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Шматок PACK можна замінити лише на місці: ' + self.in_place_err(dlg))
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснений шматок на %d байт довший за місце, а перенести його не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        m = e[4] or {}
        x = pk_dec(app.rom, e[0], None if m.get('last') else m.get('n', 2048))
        return [e[0], len(x[0]), max(e[2], x[1]), 'mppk', m] if x else None


def detect(rom, platform):
    return platform == 'gba' and (bytes(rom).find(_EZ_SIG) >= 0 or bytes(rom).find(_PK_SIG) >= 0)


def scan_tables(rom, platform):
    return ez_scan(rom) + pk_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'mppk':
        m = e[4] or {}
        x = pk_dec(rom, e[0], None if m.get('last') else m.get('n', 2048))
        return (x[0], x[1]) if x else None
    x = ez_dec(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if kind == 'mppk':
        if n is not None and len(data) != n:
            raise ValueError('Розмір шматка має лишитися %d байтів (гра шукає тайли за номером).' % n)
        return pk_enc(data, bool((meta or {}).get('last')))
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: гра виділяє під файл стільки пам\'яті.' % n)
    return ez_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'mppk':
        return None
    x = ez_dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'ez00': EZFmt, 'mppk': PKFmt}
