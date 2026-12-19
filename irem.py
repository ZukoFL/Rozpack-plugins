"""Плагін Rozpack. Irem: Hammerin' Harry: Ghost Building Company (Game Boy).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Irem: Hammerin' Harry (GB)"
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'irtl': "Irem: бітова різниця (тайли, Hammerin' Harry)",
           'irmp': "Irem: бітова різниця (карта екрана)",
           'irbf': "Irem: бітова різниця (буфер рівня)",
           'irnb': "Irem: бітові значення 3 біти (буфер рівня)"}

# =====================================================================
#  Гра вантажить графіку скриптами: байт команди + аргументи, потік іде прямо в скрипті
#  (скрипт продовжується одразу за останнім прочитаним байтом потоку).
#    04 [-n тайлів lo hi][куди lo hi] потік        — тайли (у кожному тайлі спершу 8 байтів площини 0, потім 8 площини 1)
#    22 [-n lo hi][куди lo hi][звідки lo hi][банк] — те саме, потік за адресою
#    06 [-w][-h][куди lo hi] потік                 — карта екрана w×h
#    16 [-n lo hi] потік                           — 8 рядків по n байтів (D100…D400 стовпцями, потім D500…D800)
#    18 [-n lo hi] потік                           — 8 буферів по n байтів (C900…D000)
#    1A [-n lo hi] потік                           — n значень 0–7 (C300, байт = значення × $11)
#    0E адреса (перехід), 10 банк адреса (виклик), 12 (повернення), 1C (перемикач), 00 (кінець) тощо.
#  Потік — біти від старшого, значення ширини W (8 або 3), «останнє» L = 0, лічильник сирих R = 0:
#    R > 0: R−1, читаємо W біт;
#    біт 1 — знову L;  біт 0 + W біт v: v ≠ L — v;  v = L — ще W біт u: u ≠ L — L = u, значення u;
#    u = L — 4 біти k: далі 22 + k (для W = 3: 12 + k) значень по W біт.
#  Для W = 8 значення — різниці: байт = сума всіх значень (mod 256).
# =====================================================================
_IR_SIG = bytes.fromhex('f090b720520d20051a13470e08cb0038')
_IR_RUN = bytes.fromhex('afe08b78e08aea0021f08bb7c0')
_OPSZ = {0x02: 2, 0x08: 0, 0x0A: 5, 0x0C: 3, 0x14: 3, 0x1E: 0, 0x20: 0}


class _BR:
    __slots__ = ('r', 'p', 'b', 'c')

    def __init__(self, r, p):
        self.r, self.p, self.b, self.c = r, p, 0, 0

    def bits(self, n):
        v = 0
        for _ in range(n):
            if not self.c:
                self.b = self.r[self.p]
                self.p += 1
                self.c = 8
            self.c -= 1
            v = v << 1 | (self.b >> 7 & 1)
            self.b = (self.b << 1) & 0xFF
        return v


def ir_dec(r, p, n, W):
    """(значення потоку, кінець)"""
    RB = 0x16 if W == 8 else 0x0C
    br = _BR(r, p)
    run = last = acc = 0
    out = bytearray()
    try:
        for _ in range(n):
            if run:
                run -= 1
                h = br.bits(W)
            elif br.bits(1):
                h = last
            else:
                h = br.bits(W)
                if h == last:
                    h = br.bits(W)
                    if h != last:
                        last = h
                    else:
                        run = RB + br.bits(4) - 1
                        h = br.bits(W)
            if W == 8:
                acc = (acc + h) & 0xFF
                out.append(acc)
            else:
                out.append(h * 0x11)
    except IndexError:
        return None
    return bytes(out), br.p


def ir_enc(sym, W, target=None):
    """Біти потоку для значень sym. target — точна довжина в байтах (None — найкоротше); None, якщо не вийшло."""
    RB = 0x16 if W == 8 else 0x0C
    N = len(sym)
    cnt = {}
    for v in sym:
        cnt[v] = cnt.get(v, 0) + 1
    states = [0] + [v for v, _ in sorted(cnt.items(), key=lambda x: -x[1]) if v != 0][:23]
    S = len(states)
    idx = {v: k for k, v in enumerate(states)}
    INF = 1 << 40
    C = [None] * (N + 1)
    C[N] = [0] * S
    ESC = 1 + 2 * W + 4
    for i in range(N - 1, -1, -1):
        d = sym[i]
        nx = C[i + 1]
        res = [x + 1 + W for x in nx]
        di = idx.get(d)
        if di is not None:
            res[di] = nx[di] + 1
            sv = 1 + 2 * W + nx[di]
            for s in range(S):
                if s != di and sv < res[s]:
                    res[s] = sv
        rem = N - i
        ms = set()
        for k in range(16):
            ms.add(min(RB + k, rem))
        for m in ms:
            cm = C[i + m]
            base = ESC + m * W
            for s in range(S):
                v = base + cm[s]
                if v < res[s]:
                    res[s] = v
        C[i] = res
    best = C[0][0]
    if target is None:
        tmax = tmin = None
    else:
        tmax, tmin = target * 8, target * 8 - 7
        if best > tmax:
            return None
    out = []
    i, s, spent = 0, 0, 0
    while i < N:
        d = sym[i]
        sv = states[s]
        di = idx.get(d)
        opts = []
        if d == sv:
            opts.append((1, i + 1, s, ('r',)))
        else:
            opts.append((1 + W, i + 1, s, ('l', d)))
            if di is not None:
                opts.append((1 + 2 * W, i + 1, di, ('s', d)))
        rem = N - i
        for k in range(16):
            m = min(RB + k, rem)
            opts.append((ESC + m * W, i + m, s, ('u', k, m)))
            if m == rem:
                break
        pick = None
        for c, j, t, code in opts:
            tot = spent + c + C[j][t]
            if tmax is None:
                if tot == best and pick is None:
                    pick = (tot, c, j, t, code)
            elif tot <= tmax and (pick is None or tot > pick[0]):
                pick = (tot, c, j, t, code)
        if pick is None:
            return None
        _, c, j, t, code = pick
        if code[0] == 'r':
            out.append((1, 1))
        elif code[0] == 'l':
            out += [(0, 1), (d, W)]
        elif code[0] == 's':
            out += [(0, 1), (sv, W), (d, W)]
        else:
            out += [(0, 1), (sv, W), (sv, W), (code[1], 4)]
            out += [(sym[q], W) for q in range(i, j)]
        spent += c
        i, s = j, t
    if tmin is not None and spent < tmin:
        return None
    bb = bytearray()
    acc = n = 0
    for v, w in out:
        acc = acc << w | v
        n += w
        while n >= 8:
            n -= 8
            bb.append(acc >> n & 0xFF)
        acc &= (1 << n) - 1
    if n:
        bb.append(acc << (8 - n) & 0xFF)
    return bytes(bb)


# ---------- скрипти ----------
def _cnt(r, p):
    return 0x10000 - (r[p] | r[p + 1] << 8)


def _rom_off(b, a):
    return a if a < 0x4000 else b * 0x4000 + (a & 0x3FFF)


def _entries(r):
    p = r.find(_IR_RUN, 0, 0x4000)
    if p < 0:
        return []
    pat = _re.compile(rb'\x06([\x01-\x7f])\x11(..)[\xcd\xc3]' + _re.escape(bytes((p & 0xFF, p >> 8))), _re.S)
    return [(m.group(1)[0], m.group(2)[0] | m.group(2)[1] << 8) for m in pat.finditer(r, 0, 0x4000)]


def _parse(r):
    """[(кількість/розміри, op, зсув op, зсув потоку, кінець потоку)] — усі потоки скриптів."""
    todo = _entries(r)
    seen = set()
    res = []
    n_rom = len(r)
    steps = 0
    while todo:
        b, a = todo.pop()
        while True:
            steps += 1
            if (b, a) in seen or steps > 200000:
                break
            seen.add((b, a))
            if not (a < 0x8000):
                break
            o = _rom_off(b, a)
            if o + 8 > n_rom or (a >= 0x4000 and b == 0):
                break
            op = r[o]
            if op in (0x04, 0x06, 0x16, 0x18, 0x1A):
                if op == 0x04:
                    n, h0, W = _cnt(r, o + 1) * 16, 5, 8
                elif op == 0x06:
                    n, h0, W = (0x100 - r[o + 1]) * (0x100 - r[o + 2]), 5, 8
                else:
                    n, h0 = _cnt(r, o + 1), 3
                    W = 3 if op == 0x1A else 8
                    if op != 0x1A:
                        n *= 8
                x = ir_dec(r, o + h0, n, W)
                if not x or (x[1] - 1) // 0x4000 != o // 0x4000:
                    break
                res.append((op, o, o + h0, x[1], n))
                a += x[1] - o
            elif op == 0x22:
                n = _cnt(r, o + 1) * 16
                src = r[o + 5] | r[o + 6] << 8
                bk = r[o + 7]
                if 0x4000 <= src < 0x8000 and 0 < bk < n_rom // 0x4000:
                    so = _rom_off(bk, src)
                    x = ir_dec(r, so, n, 8)
                    if x and (x[1] - 1) // 0x4000 == so // 0x4000:
                        res.append((op, o, so, x[1], n))
                a += 8
            elif op == 0x1C:
                q = o + 2
                ws = []
                lim = (o // 0x4000 + 1) * 0x4000
                while q + 2 <= lim and len(ws) < 64:
                    w = r[q] | r[q + 1] << 8
                    if not 0x4000 <= w < 0x8000:
                        break
                    ws.append(w)
                    q += 2
                    if _rom_off(b, min(ws)) <= q:
                        break
                for w in ws:
                    todo.append((b, w))
                break
            elif op == 0x0E:
                todo.append((b, r[o + 1] | r[o + 2] << 8))
                break
            elif op == 0x10:
                todo.append((r[o + 1], r[o + 2] | r[o + 3] << 8))
                a += 4
            elif op == 0x24:
                todo.append((b, r[o + 3] | r[o + 4] << 8))
                a += 5
            elif op in _OPSZ:
                a += 1 + _OPSZ[op]
            else:
                break
    return res


_KIND = {0x04: 'irtl', 0x22: 'irtl', 0x06: 'irmp', 0x16: 'irbf', 0x18: 'irbf', 0x1A: 'irnb'}


def ir_scan(rom):
    r = bytes(rom)
    if r.find(_IR_SIG) < 0 or r.find(_IR_RUN, 0, 0x4000) < 0:
        return []
    found = _parse(r)
    inl = {}
    ind = {}
    for op, o, so, e, n in found:
        if op == 0x22:
            ind.setdefault(so, (e, n, []))[2].append(o)
        else:
            inl[o] = (op, so, e, n)
    by_stream = {v[1]: o for o, v in inl.items()}
    out = []
    for o, (op, so, e, n) in inl.items():
        refs = list(ind.pop(so, (0, 0, []))[2]) if so in ind and ind[so][1] == n else []
        out.append([o, n, e - o, _KIND[op], {'op': op, 'n': n, 'h': so - o, 'hdr': r[o:so].hex(),
                                             'refs': refs, 'nop': r[0], 'inl': 1}])
    for so, (e, n, refs) in ind.items():
        if so in by_stream:
            continue
        out.append([so, n, e - so, 'irtl', {'op': 0x22, 'n': n, 'h': 0, 'refs': refs, 'inl': 0}])
    out.sort(key=lambda x: x[0])
    res = []
    last = -1
    for x in out:
        if x[0] < last:
            continue
        res.append(x)
        last = x[0] + x[2]
    return res


# ---------- перетворення даних ----------
def _syms(data, op):
    if op in (0x04, 0x22):
        o = bytearray(len(data))
        for k in range(len(data)):
            t, j = divmod(k, 16)
            o[k] = data[t * 16 + (2 * j if j < 8 else 2 * (j - 8) + 1)]
        data = o
    elif op == 0x16:
        n = len(data) // 8
        o = bytearray(len(data))
        for k in range(len(data)):
            ps, q = divmod(k, 4 * n)
            o[k] = data[(ps * 4 + q % 4) * n + q // 4]
        data = o
    if op == 0x1A:
        return [b & 7 for b in data]
    prev = 0
    s = []
    for b in data:
        s.append((b - prev) & 0xFF)
        prev = b
    return s


def _from_stream(v, op):
    if op in (0x04, 0x22):
        o = bytearray(len(v))
        for k in range(len(v)):
            t, j = divmod(k, 16)
            o[t * 16 + (2 * j if j < 8 else 2 * (j - 8) + 1)] = v[k]
        return bytes(o)
    if op == 0x16:
        n = len(v) // 8
        o = bytearray(len(v))
        for k in range(len(v)):
            ps, q = divmod(k, 4 * n)
            o[(ps * 4 + q % 4) * n + q // 4] = v[k]
        return bytes(o)
    return v


def ir_unpack(rom, e):
    m = e[4] or {}
    op = m.get('op')
    if op is None:
        return None
    so = e[0] + m.get('h', 0)
    x = ir_dec(rom, so, m['n'], 3 if op == 0x1A else 8)
    if not x:
        return None
    return _from_stream(x[0], op), x[1] - e[0]


def ir_pack(data, kind, meta):
    m = meta or {}
    op = m.get('op')
    n = m.get('n')
    data = bytes(data)
    if op is None or n is None:
        raise ValueError('Немає опису блоку — переcкануйте ROM.')
    if len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає скрипт гри.' % n)
    if op == 0x1A and any(b != (b & 7) * 0x11 for b in data):
        raise ValueError('Кожен байт тут — значення 0–7, повторене в обох півбайтах ($00, $11 … $77).')
    W = 3 if op == 0x1A else 8
    sym = _syms(data, op)
    if not m.get('inl'):
        return ir_enc(sym, W)
    hdr = bytes.fromhex(m['hdr'])
    room = m.get('room')
    best = ir_enc(sym, W)
    if room is not None:
        gap = room - len(hdr) - len(best)
        if gap == 0:
            return hdr + best
        if gap > 0:
            nop = bytes((0x0C, 0, 0, m.get('nop', 0)))
            for a in range(gap // 4, -1, -1):
                ls = room - len(hdr) - 4 * a
                s = best if ls == len(best) else ir_enc(sym, W, ls)
                if s is not None and len(s) == ls:
                    return hdr + s + nop * a
    out = hdr + best + b'\x12'
    if room is not None and len(out) == room:
        out += b'\x12'    # на старе місце не можна (там потрібне продовження скрипту) — лише перенесення
    return out


class IRFmt(Fmt):
    WARN_BIGGER = True
    SLACK = 0

    def _refs(self, e):
        return list((e[4] or {}).get('refs', []))

    def pointers(self, app, e):
        m = e[4] or {}
        return ([e[0]] if m.get('inl') else []) + self._refs(e)

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return False

    def in_place_why(self, dlg):
        return ''

    def blob(self, dlg, d, comp):
        e = dlg.entry
        m = dict(e[4] or {})
        if m.get('inl'):
            m['room'] = e[2]
        try:
            return ir_pack(d, e[3], m)
        except ValueError as ex:
            dlg.err = str(ex)
            return None

    def pack_for(self, rom, e, data):
        m = dict(e[4] or {})
        if m.get('inl'):
            m['room'] = e[2]
        return ir_pack(data, e[3], m)

    def _fits(self, e, n):
        return n <= e[2] if not (e[4] or {}).get('inl') else n == e[2]

    def _bank_free(self, app, bk, n):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        fill = app.rom[hi - 1]
        if fill not in (0x00, 0xFF):
            return None
        while z > lo and app.rom[z - 1] == fill:
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = z + 32
        return t if t + n <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        n = len(dlg.blob())
        if self._fits(e, n):
            return e[0]
        for b in [e[0] // 0x4000] + list(range(1, len(app.rom) // 0x4000)):
            if b == 0:
                continue
            t = self._bank_free(app, b, n)
            if t is not None:
                return t
        return None

    def end_target(self, dlg):
        t = self.free_target(dlg)
        return t if t is not None else len(dlg.app.rom)

    def rom_limit(self, dlg):
        return 0x80000, '512 КБ (гра перемикає лише банки до $1F)'

    def post_write(self, app, entry, target, state):
        rom = app.rom
        n = len(rom)
        code = rom[0x148]
        if code < 9 and n > (0x8000 << code):
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            rom.extend(b'\xFF' * (size - n))
            rom[0x148] = c
            x = 0
            for b in rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            rom[0x14D] = x

    def _problem(self, dlg, tgt, n):
        e = dlg.entry
        if tgt == e[0]:
            if not self._fits(e, n):
                return ('Стиснені дані на %d байт довші за оригінал. Вставте блок у вільне місце: '
                        'на старому місці лишиться виклик нового.' % (n - e[2])) if n > e[2] else \
                    'Не вдалося вирівняти потік до старої довжини. Вставте блок у вільне місце.'
            return None
        if (e[4] or {}).get('inl') and self._fits(e, n):
            return 'Блок поміщається на старе місце: вставте його туди.'
        if (e[4] or {}).get('inl') and e[2] < 7:
            return 'Блок закороткий, щоб лишити на його місці виклик нового (потрібно 7 байтів).'
        bk = tgt // 0x4000
        if bk == 0 or (tgt + n - 1) // 0x4000 != bk:
            return 'Блок має лежати в одному банку, 1 і далі.'
        if bk > 0x1F:
            return 'Гра перемикає лише банки до $1F (ROM до 512 КБ).'
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt, len(dlg.blob()))
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt, len(blob))
        return ('Не можна вставити', p) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        a = (target & 0x3FFF) | 0x4000
        bk = target >> 14
        cnt = 0
        h = m.get('h', 0) if m.get('inl') else 0
        sa = ((target + h) & 0x3FFF) | 0x4000
        for p in ptrs:
            if m.get('inl') and p == entry[0]:
                # на старому місці: виклик нового скрипту (10 банк адреса) і перехід за старий потік
                nx = entry[0] + entry[2]
                na = nx if nx < 0x4000 else (nx & 0x3FFF) | 0x4000
                app.rom[p:p + 7] = bytes((0x10, bk, a & 0xFF, a >> 8, 0x0E, na & 0xFF, na >> 8))
            else:
                app.rom[p + 5:p + 8] = bytes((sa & 0xFF, sa >> 8, (target + h) >> 14))
            cnt += 1
        return cnt

    def reprobe(self, app, e):
        x = ir_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'gb' and r.find(_IR_SIG) >= 0 and r.find(_IR_RUN, 0, 0x4000) >= 0


def scan_tables(rom, platform):
    return ir_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ir_unpack(rom, e)


def pack(data, kind, meta):
    return ir_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {k: IRFmt for k in FORMATS}
