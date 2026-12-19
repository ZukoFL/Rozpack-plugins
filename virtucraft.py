"""Плагін Rozpack. Virtucraft: LZ карт рівнів Croc (Game Boy Color).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Virtucraft (Croc, GBC)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'vclz': 'Virtucraft LZ: шар карти рівня 4 КБ'}

# =====================================================================
#  Croc. Розпакувальник копіюється в WRAM ($C900) і пише по 4 КБ у банки WRAM 2–7.
#  Заголовок рівня: 8 байтів (байти 4–6 ≠ 0 — є шар 1/2/3, байт 7 — шар без стиснення),
#  далі по дві трійки [банк][адреса] на шар.
#  Потік: байт прапорців (старший біт першим): 0 — літерал, 1 — токен:
#    $00–$0E: n+8 літералів, $0F b: b+$1E, $0F FF lo hi: hi:lo — після них одразу наступний токен;
#    $10–$1E: повтор попереднього байта n-$10+2 разів, $1F b: b+$11;
#    $20–$4F: копія (t&$F)+3 байтів з відстані ((t-$20)>>4)*256 + b + 2;
#    $50–$5E b c: копія c+4 з відстані (t-$50)*256 + b + 1, $5F h b c — відстань h*256 + b + 1;
#    $60–$6F b: копія t-$60+3 байтів у зворотному порядку з відстані b+1 (і далі назад);
#    $70–$7E: попередній байт +1, +2… (t-$70+2 разів), $7F b: (b+$11) & $FF (0 = 256);
#    $80–$FE: копія ((t>>5)&3)+2 байтів з відстані (t&$1F) + довжина; $FF — кінець.
# =====================================================================
_VC_SIG = bytes.fromhex('372a8f4738312a1213cb2038')
_VC_SIG2 = bytes.fromhex('c52afe8030a4d6703035c610')
_VC_SIZE = 0x1000

def vc_decode(r, q, maxout=0x2000):
    """Croc GBC LZ. Повертає (дані, кінець) або None."""
    out = bytearray()
    try:
        while True:
            fl = r[q]; q += 1
            for bit in range(8):
                if not (fl >> (7 - bit)) & 1:
                    out.append(r[q]); q += 1
                    if len(out) > maxout: return None
                    continue
                while True:      # токен; після серії літералів — одразу наступний токен
                    t = r[q]; q += 1
                    if t < 0x10:
                        if t < 0x0F:
                            n = t + 8
                        else:
                            b = r[q]; q += 1
                            if b == 0xFF:
                                n = r[q] | r[q + 1] << 8; q += 2
                                if n == 0: return None
                            else:
                                n = b + 0x1E
                        out += r[q:q + n]
                        if q + n > len(r): return None
                        q += n
                        if len(out) > maxout: return None
                        continue
                    break
                if t == 0xFF:
                    return bytes(out), q
                if t >= 0x80:
                    n = ((t >> 5) & 3) + 2
                    d = (t & 0x1F) + n
                    src = len(out) - d
                    if src < 0: return None
                    for i in range(n): out.append(out[src + i])
                elif t >= 0x70:
                    if t == 0x7F:
                        n = (r[q] + 0x11) & 0xFF or 256; q += 1   # див. примітку
                    else:
                        n = t - 0x70 + 2
                    if not out: return None
                    v = out[-1]
                    for i in range(n):
                        v = (v + 1) & 0xFF; out.append(v)
                elif t >= 0x60:
                    n = t - 0x60 + 3
                    d = r[q] + 1; q += 1
                    src = len(out) - d
                    if src - n + 1 < 0: return None
                    for i in range(n): out.append(out[src - i])
                elif t >= 0x50:
                    if t == 0x5F:
                        hi = r[q]; q += 1
                    else:
                        hi = t - 0x50
                    d = hi * 256 + r[q] + 1
                    n = r[q + 1] + 4; q += 2
                    src = len(out) - d
                    if src < 0: return None
                    for i in range(n): out.append(out[src + i])
                elif t >= 0x20:
                    n = (t & 0x0F) + 3
                    d = (((t - 0x20) >> 4) & 3) * 256 + r[q] + 2; q += 1
                    src = len(out) - d
                    if src < 0: return None
                    for i in range(n): out.append(out[src + i])
                else:
                    if t == 0x1F:
                        n = r[q] + 0x11; q += 1
                    else:
                        n = t - 0x10 + 2
                    if not out: return None
                    out += bytes((out[-1],)) * n
                if len(out) > maxout: return None
    except IndexError:
        return None

_VC_LIT = tuple(range(8, 23)) + tuple(range(30, 285, 1))


def _vc_lens(a, b):
    """Довжини для перебору: усі короткі (до 20) і кілька найдовших — решта майже не дає виграшу."""
    if b - a < 40:
        return range(a, b + 1)
    return list(range(a, 21)) + list(range(max(21, b - 15), b + 1))


def vc_encode(data):
    d = bytes(data)
    N = len(d)
    INF = 1 << 60
    # найближчі джерела для кожної довжини (пряме копіювання)
    chains = {}
    best = []          # для i: список (L, dist) — мінімальна відстань для довжин до L
    for i in range(N):
        lst = []
        mx = 1
        if i + 2 <= N:
            for dist in range(2, min(i, 33) + 1):      # довжина 2 — лише короткий токен ($80–$FE)
                if d[i - dist] == d[i] and d[i - dist + 1] == d[i + 1]:
                    lst.append((2, dist))
                    mx = 2
                    break
        if i + 3 <= N:
            key = d[i:i + 3]
            ch = chains.get(key)
            if ch:
                lim = min(N - i, 259)
                cnt = 0
                for s in reversed(ch):
                    cnt += 1
                    if cnt > 2048:
                        break
                    if mx >= 3 and (mx >= lim or d[s + mx] != d[i + mx]):
                        continue
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > mx:
                        lst.append((L, i - s))
                        mx = L
                        if L == lim:
                            break
                ch.append(i)
            else:
                chains[key] = [i]
        best.append(lst)
    # зворотне копіювання: d[i+k] == d[s-k]
    rchains = {}
    rev = [None] * N
    for i in range(N):
        if i + 1 < N:
            ch = rchains.get((d[i], d[i + 1]))
            bl, bd = 0, 0
            if ch:
                for s in reversed(ch):
                    dd = i - s
                    if dd > 256:
                        break
                    if bl >= 2 and (i + bl >= N or s - bl < 0 or d[i + bl] != d[s - bl]):
                        continue
                    L = 2
                    while L < 18 and i + L < N and s - L >= 0 and d[i + L] == d[s - L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, dd
                        if L == 18:
                            break
            if bl >= 3:
                rev[i] = (bl, bd)
        if i >= 1:
            rchains.setdefault((d[i], d[i - 1]), []).append(i)
    A = [INF] * (N + 1)
    T = [INF] * (N + 1)
    hA = [None] * (N + 1)
    hT = [None] * (N + 1)
    T[N] = 8
    hT[N] = ('end',)
    A[N] = 9
    hA[N] = ('tok',)
    for i in range(N - 1, -1, -1):
        bt = INF
        ht = None
        # пряме копіювання
        prevL = 1
        for (Lmax, dist) in best[i]:
            for L in _vc_lens(prevL + 1, Lmax):
                if L <= 5 and 0 <= dist - L <= 31 and not (L == 5 and dist - L == 31):
                    c = 8
                elif 3 <= L <= 18 and 2 <= dist <= 769:
                    c = 16
                elif L >= 4 and dist <= 0xE00:
                    c = 24
                elif L >= 4:
                    c = 32
                else:
                    continue
                if L > 259:
                    continue
                v = c + A[i + L]
                if v < bt:
                    bt, ht = v, ('cp', L, dist)
            prevL = Lmax
        if i > 0:
            p = d[i - 1]
            j = i
            while j < N and j - i < 272 and d[j] == p:
                j += 1
            for L in _vc_lens(2, j - i):
                v = (8 if L <= 16 else 16) + A[i + L]
                if v < bt:
                    bt, ht = v, ('rle', L)
            j = i
            v0 = p
            while j < N and j - i < 256 and d[j] == (v0 + 1) & 0xFF:
                v0 = d[j]
                j += 1
            for L in _vc_lens(2, j - i):
                v = (8 if L <= 16 else 16) + A[i + L]
                if v < bt:
                    bt, ht = v, ('inc', L)
        if rev[i]:
            bl, bd = rev[i]
            for L in range(3, bl + 1):
                v = 16 + A[i + L]
                if v < bt:
                    bt, ht = v, ('rev', L, bd)
        # серія літералів перед токеном
        for L in _VC_LIT:
            if i + L > N:
                break
            v = 8 + 8 * L + T[i + L]
            if v < bt:
                bt, ht = v, ('lit', L)
        T[i] = bt
        hT[i] = ht
        a1 = 9 + A[i + 1]
        a2 = 1 + bt
        if a1 <= a2:
            A[i], hA[i] = a1, ('l',)
        else:
            A[i], hA[i] = a2, ('tok',)
    # запис
    out = bytearray()
    fpos = None
    nbit = 8

    def bit(b):
        nonlocal fpos, nbit
        if nbit == 8:
            fpos = len(out)
            out.append(0)
            nbit = 0
        if b:
            out[fpos] |= 0x80 >> nbit
        nbit += 1

    i = 0
    while True:
        h = hA[i]
        if h[0] == 'l':
            bit(0)
            out.append(d[i])
            i += 1
            continue
        bit(1)
        while True:
            t = hT[i]
            if t[0] == 'end':
                out.append(0xFF)
                return bytes(out)
            if t[0] == 'lit':
                L = t[1]
                if L <= 22:
                    out.append(L - 8)
                else:
                    out += bytes((0x0F, L - 0x1E))
                out += d[i:i + L]
                i += L
                continue
            break
        k = t[0]
        L = t[1]
        if k == 'cp':
            dist = t[2]
            if L <= 5 and 0 <= dist - L <= 31 and not (L == 5 and dist - L == 31):
                out.append(0x80 | (L - 2) << 5 | (dist - L))
            elif 3 <= L <= 18 and 2 <= dist <= 769:
                x = dist - 2
                out += bytes((0x20 + (x >> 8) * 16 + (L - 3), x & 0xFF))
            elif dist <= 0xE00:
                x = dist - 1
                out += bytes((0x50 + (x >> 8), x & 0xFF, L - 4))
            else:
                x = dist - 1
                out += bytes((0x5F, x >> 8, x & 0xFF, L - 4))
        elif k == 'rle':
            out += bytes((0x10 + L - 2,)) if L <= 16 else bytes((0x1F, L - 0x11))
        elif k == 'inc':
            out += bytes((0x70 + L - 2,)) if L <= 16 else bytes((0x7F, L - 0x11))
        elif k == 'rev':
            out += bytes((0x60 + L - 3, t[2] - 1))
        i += L


def vc_scan(rom):
    r = bytes(rom)
    if r.find(_VC_SIG) < 0 or r.find(_VC_SIG2) < 0:
        return []
    cache = {}

    def stream(p):
        b = r[p]
        a = r[p + 1] | r[p + 2] << 8
        if not (1 <= b and 0x4000 <= a < 0x8000):
            return None
        o = b * 0x4000 + a - 0x4000
        if o >= len(r):
            return None
        if o not in cache:
            x = vc_decode(r, o, _VC_SIZE)
            cache[o] = (len(x[0]), x[1] - o) if x and len(x[0]) == _VC_SIZE and (x[1] - 1) // 0x4000 == o // 0x4000 else None
        return (o,) + cache[o] if cache[o] else None

    res = {}
    n = len(r)
    for p in range(8, n - 18):
        b = r[p]
        if not b or r[p + 2] < 0x40 or r[p + 2] >= 0x80:
            continue
        h = r[p - 8:p]
        if not h[4]:
            continue
        k = 1 if not h[5] else (2 if not h[6] else 3)
        tr = []
        for i in range(2 * k):
            x = stream(p + 3 * i)
            if not x:
                tr = None
                break
            tr.append((p + 3 * i, x))
        if not tr:
            continue
        for q, x in tr:
            res.setdefault(x[0], [x, set()])[1].add(q)
    out = []
    for o in sorted(res):
        x, refs = res[o]
        out.append([o, x[1], x[2], 'vclz', {'refs': tuple(sorted(refs))}])
    return out


def vc_pack(data):
    data = bytes(data)
    if len(data) != _VC_SIZE:
        raise ValueError('Шар карти має бути рівно 4096 байтів.')
    return vc_encode(data)


class VCFmt(Fmt):
    """На потік указують трійки [банк][адреса] в заголовку рівня: його можна перенести в будь-який банк."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return list(m.get('refs', ()))

    def pointers(self, app, e):
        return self._refs(e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        return 'адреса зашита в код гри'

    def bank_size(self, dlg):
        return 0x4000

    def _bank_free(self, app, bk, n):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        while z > lo and app.rom[z - 1] in (0x00, 0xFF):
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = lo if z == lo else (z + 16 + 15) & ~15      # запас: дані банку можуть закінчуватися нулями
        return t if t + n <= hi else None

    def free_target(self, dlg):
        e = dlg.entry
        if not self._refs(e):
            return None
        n = len(dlg.blob())
        t = self._bank_free(dlg.app, e[0] // 0x4000, n)
        if t is None:
            for b in range(1, min(len(dlg.app.rom) // 0x4000, 0x100)):
                t = self._bank_free(dlg.app, b, n)
                if t is not None:
                    break
        return t

    def end_target(self, dlg):
        t = self.free_target(dlg)
        return t if t is not None else dlg.entry[0]

    def _problem(self, dlg, tgt):
        e = dlg.entry
        n = len(dlg.blob())
        if tgt == e[0]:
            return None
        if not self._refs(e):
            return 'Гра знаходить цей потік через свій код: його можна замінити лише на тому ж місці.'
        bk = tgt // 0x4000
        if bk == 0:
            return 'Потік має лежати в банку 1 і далі (від 004000).'
        if bk >= 0x100:
            return 'Номер банку — один байт: потік має лежати в перших 4 МБ.'
        if (tgt + n - 1) // 0x4000 != bk:
            return 'Потік має лежати в одному банку: не далі %s.' % hx(bk * 0x4000 + 0x3FFF)
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий потік: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний потік. ' % (len(blob) - dlg.entry[2])
                    + ('Вставте його у вільне місце.' if self._refs(dlg.entry) else 'Перенести його не можна.'))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p:p + 3] = bytes((target >> 14, a & 0xFF, a >> 8))
        return len(ptrs)

    def reprobe(self, app, e):
        x = vc_decode(app.rom, e[0], _VC_SIZE)
        return [e[0], len(x[0]), x[1] - e[0], e[3], e[4]] if x and len(x[0]) == _VC_SIZE else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'gb' and r.find(_VC_SIG) >= 0 and r.find(_VC_SIG2) >= 0


def scan_tables(rom, platform):
    return vc_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = vc_decode(rom, e[0], _VC_SIZE)
    return (x[0], x[1] - e[0]) if x else None


def pack(data, kind, meta):
    return vc_pack(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'vclz': VCFmt}
