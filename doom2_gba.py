"""Плагін Rozpack. GBA: Doom II (Torus Games) — стиснення ZW (LZW) і ZB (LZ з гамма-кодами).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: Doom II (Torus) — стиснення ZW (LZW) і ZB'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'dzw': 'Doom II: ZW — LZW як у GIF, коди 9–12 біт (лише заміна на місці)',
           'dzb': 'Doom II: ZB — LZ з гамма-кодами довжин (лише заміна на місці)'}

# =====================================================================
#  Torus Games пакує ресурси Doom II кількома способами; тип визначають перші два байти:
#   'ZW' + розмір (24 біти) + потік LZW: коди від молодшого біта, ширина 9…12 біт, 256 — скидання
#     словника, 257 — кінець, нові коди з 258 (як у GIF). Так стиснені повноекранні картинки
#     240×160 (заставки, меню, проміжні екрани між рівнями) — 42 блоки;
#   'ZB' + розмір (24 біти) + зсув бітового потоку (24 біти) + байти-літерали + біти (від старшого):
#     0 — серія літералів (довжина — гамма-код), 1 — повтор: адреса в уже розпакованому
#     (стільки бітів, скільки потрібно для поточної позиції) і довжина (гамма-код + 1) — 23 блоки
#     (палітри, шрифти, дрібна графіка меню);
#   'TD' — дельта-кодовані 16-бітні значення (звук), без мітки — нестиснено. Їх плагін не чіпає.
#  На блоки вказують зсуви від початку різних таблиць і файлів гри, тож плагін знаходить їх за міткою
#  й перевіркою (потік має розпакуватися рівно у вказаний розмір) і дає лише заміну на місці.
# =====================================================================

_CODES = (b'A9DE', b'A9DP', b'A9DJ')


# ---------- ZW (LZW) ----------
def zw_dec(r, o, maxout=0x80000):
    if r[o:o + 2] != b'ZW':
        return None
    size = r[o + 2] | r[o + 3] << 8 | r[o + 4] << 16
    if not 16 <= size <= maxout:
        return None
    n = len(r)
    base = o + 5
    bp = 0
    w, lim, nxt = 9, 512, 258
    pre = {}
    out = bytearray()
    prev = None

    def entry(c):
        s = bytearray()
        while c >= 258:
            p, ch = pre[c]
            s.append(ch)
            c = p
        s.append(c)
        s.reverse()
        return s
    while True:
        q = base + (bp >> 3)
        if q >= n:
            return None
        v = r[q] | (r[q + 1] << 8 if q + 1 < n else 0) | (r[q + 2] << 16 if q + 2 < n else 0)
        c = (v >> (bp & 7)) & ((1 << w) - 1)
        bp += w
        if c == 257:
            break
        if c == 256:
            w, lim, nxt = 9, 512, 258
            pre = {}
            prev = None
            continue
        if prev is None:
            if c >= 256:
                return None
            s = bytearray((c,))
        elif c < 256 or c in pre:
            s = entry(c)
        elif c == nxt:
            s = entry(prev)
            s.append(s[0])
        else:
            return None
        if prev is not None:
            if nxt < 4096:
                pre[nxt] = (prev, s[0])
            nxt += 1
            if nxt == lim and w < 12:
                w += 1
                lim <<= 1
        out += s
        prev = c
        if len(out) > size + 4096:
            return None
    if len(out) < size:
        return None
    return bytes(out[:size]), 5 + (bp + 7) // 8


def zw_enc(data):
    data = bytes(data)
    bits = []          # (код, ширина)
    w, lim, dnxt = 9, 512, 258        # стан декодера
    first = [True]

    def emit(c):
        bits.append((c, w_[0]))
    w_ = [9]
    # Повторюємо логіку декодера, щоб ширина коду завжди збігалася.
    dic = {}
    enxt = 258
    st = {'w': 9, 'lim': 512, 'dnxt': 258, 'first': True}

    def put(c):
        bits.append((c, st['w']))
        if c == 256:
            st['w'], st['lim'], st['dnxt'], st['first'] = 9, 512, 258, True
            return
        if st['first']:
            st['first'] = False
            return
        st['dnxt'] += 1
        if st['dnxt'] == st['lim'] and st['w'] < 12:
            st['w'] += 1
            st['lim'] <<= 1
    put(256)
    i = 0
    n = len(data)
    if n:
        cur = data[0]
        i = 1
        while i < n:
            k = data[i]
            nk = dic.get((cur, k))
            if nk is not None:
                cur = nk
                i += 1
                continue
            put(cur)
            if enxt < 4096:
                dic[(cur, k)] = enxt
                enxt += 1
                cur = k
                i += 1
            else:
                # словник повний: скидаємо (код уже виведено, рядок починаємо з k)
                put(256)
                dic = {}
                enxt = 258
                cur = k
                i += 1
        put(cur)
    put(257)
    out = bytearray(b'ZW')
    out += bytes((n & 255, n >> 8 & 255, n >> 16 & 255))
    acc = 0
    nb = 0
    for c, w in bits:
        acc |= c << nb
        nb += w
        while nb >= 8:
            out.append(acc & 255)
            acc >>= 8
            nb -= 8
    if nb:
        out.append(acc & 255)
    return bytes(out)


# ---------- ZB ----------
def zb_dec(r, o, maxout=0x80000):
    if r[o:o + 2] != b'ZB':
        return None
    size = r[o + 2] | r[o + 3] << 8 | r[o + 4] << 16
    if not 16 <= size <= maxout:
        return None
    bo = r[o + 5] | r[o + 6] << 8 | r[o + 7] << 16
    n = len(r)
    if bo < 7 or o + bo >= n:
        return None
    st = [o + bo, 1]
    lit = o + 8
    out = bytearray()

    def gb():
        st[1] -= 1
        if st[1] == 0:
            st[0] += 1
            st[1] = 8
        return (r[st[0]] >> (st[1] - 1)) & 1

    def gamma():
        v = 1
        while True:
            if gb():
                return v
            v = 2 * v + gb()
            if v > 0x100000:
                raise IndexError
    try:
        while len(out) < size:
            if not gb():
                k = gamma()
                if lit + k > o + bo + 1:
                    return None
                out += r[lit:lit + k]
                lit += k
            else:
                d = len(out)
                v = 0
                for _ in range(d.bit_length()):
                    v = 2 * v + gb()
                k = gamma() + 1
                if v >= d:
                    return None
                for t in range(k):
                    out.append(out[v + t])
    except IndexError:
        return None
    if len(out) != size:
        return None
    return bytes(out), st[0] + 1 - o


def _gbits(v):
    """Гамма-код v ≥ 1 як список бітів: після першої (неявної) одиниці — пари (0, біт), кінець — 1."""
    b = bin(v)[3:]
    out = []
    for ch in b:
        out += [0, int(ch)]
    out.append(1)
    return out


def zb_enc(data):
    data = bytes(data)
    n = len(data)
    # пошук повторів (адреса абсолютна, тож дальність не обмежена; беремо найдовший серед недавніх)
    head = {}
    prev = [-1] * n
    best = [None] * n
    for i in range(n):
        if i + 2 <= n:
            key = data[i:i + 2]
            j = head.get(key, -1)
            bl, bp_ = 1, -1
            cnt = 0
            while j >= 0 and cnt < 256:
                l = 2
                while i + l < n and data[j + l] == data[i + l] and l < 0xFFFF:
                    l += 1
                if l > bl:
                    bl, bp_ = l, j
                j = prev[j]
                cnt += 1
            if bp_ >= 0:
                best[i] = (bl, bp_)
            prev[i] = head.get(key, -1)
            head[key] = i
    # оптимальний розбір (ціна в бітах): серія з k літералів — 1 + гамма(k) + 8k;
    # повтор довжини l — 1 + біти адреси (залежать лише від позиції) + гамма(l − 1)
    def gl(v):
        return 2 * (v.bit_length() - 1) + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * n
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        bc, bo_ = INF, None
        for k in range(1, min(64, n - i) + 1):
            v = 1 + gl(k) + 8 * k + cost[i + k]
            if v < bc:
                bc, bo_ = v, ('L', k)
        b = best[i] if i else None
        if b:
            L, p = b
            base = 1 + i.bit_length()
            ls = list(range(2, min(L, 64) + 1))
            if L > 64:
                ls.append(L)
            for l in ls:
                v = base + gl(l - 1) + cost[i + l]
                if v < bc:
                    bc, bo_ = v, ('M', l, p)
        cost[i] = bc
        ch[i] = bo_
    ops = []
    i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'L':
            if ops and ops[-1][0] == 'L':              # сусідні серії зливаємо
                ops[-1] = ('L', ops[-1][1], ops[-1][2] + c[1])
            else:
                ops.append(('L', i, c[1]))
            i += c[1]
        else:
            ops.append(('M', c[2], c[1], i))
            i += c[1]
    lits = bytearray()
    bits = []
    for op in ops:
        if op[0] == 'L':
            bits.append(0)
            bits += _gbits(op[2])
            lits += data[op[1]:op[1] + op[2]]
        else:
            _, p, l, pos = op
            bits.append(1)
            nb = pos.bit_length()
            bits += [(p >> (nb - 1 - t)) & 1 for t in range(nb)]
            bits += _gbits(l - 1)
    bb = bytearray()
    for k in range(0, len(bits), 8):
        v = 0
        for t, x in enumerate(bits[k:k + 8]):
            v |= x << (7 - t)
        bb.append(v)
    bo = 8 + len(lits) - 1
    out = bytearray(b'ZB') + bytes((n & 255, n >> 8 & 255, n >> 16 & 255, bo & 255, bo >> 8 & 255, bo >> 16 & 255))
    return bytes(out + lits + bb)


def d2_scan(rom):
    r = bytes(rom)
    out = []
    for m in _re.finditer(b'Z[WB]', r):
        o = m.start()
        try:
            x = zw_dec(r, o) if r[o + 1] == 0x57 else zb_dec(r, o)
        except (IndexError, KeyError):
            x = None
        if x:
            out.append([o, len(x[0]), x[1], 'dzw' if r[o + 1] == 0x57 else 'dzb', {'n': len(x[0])}])
    return out


class D2Fmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'на блок указують зсуви від початку різних таблиць і файлів гри, а не вказівники'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return d2_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = bytes(rom[e[0]:e[0] + 0x60000])
    x = zw_dec(r, 0) if e[3] == 'dzw' else zb_dec(r, 0)
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає гра.' % n)
    return zw_enc(data) if kind == 'dzw' else zb_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'dzw': D2Fmt, 'dzb': D2Fmt}
