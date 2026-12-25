# -*- coding: utf-8 -*-
"""Плагін Rozpack. Psygnosis: файли XPK (стиснення NUKE) у Flink (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Psygnosis (Flink, Mega Drive)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'xnuk': 'XPK NUKE (Psygnosis)'}


# =====================================================================
#  Файл XPK з Amiga: 'XPKF' [довжина-8] 'NUKE' [розмір розпакованого] [перші 16 байтів даних]
#  [прапорці][контр. байт][2 байти] — XOR усіх 36 байтів заголовка = 0. Далі частини:
#  [тип: 1 — стиснена, 15 — кінець][контр. байт][XOR слів даних (слово)][довжина (слово)][розмір (слово)]
#  + дані (довжина кратна 4). Частина NUKE: на початку — бітові потоки (слова й довгі слова, які
#  розпаковувач підтягує по черзі, коли котрийсь закінчується), байти «як є» лежать у кінці частини
#  задом наперед. Команди: біт A=1 — повтор; 01 — один байт як є; 00 — кілька (коди по 2 біти з
#  потоку B: 3/2/1 — ще 2/3/4 байти, 0 — 3 байти й ще код), після байтів «як є» — завжди повтор.
#  Повтор: півбайт k (з довгого слова, молодшим першим) — клас: 0–3 довжина 2, 4–9 — 3, 10–15 —
#  3 + коди B (3/2/1 → +1/+2/+3, 0 → +3 і півбайти: 0 — ще 15, n — ще 16-n); відстань = BASE[k] +
#  BITS[k] бітів з потоку C. Кінець частини — коли після байтів «як є» набрано розмір.
#  Гра (Flink) читає частини, доки не набере розмір; більшість файлів лежить у контейнерах
#  'ANIM'/'CELL'… з довжиною, тож їх замінюємо на місці; файли за прямими вказівниками можна переносити.
# =====================================================================
_NUKE_BITS = (4, 6, 8, 9, 4, 7, 9, 11, 13, 14, 5, 7, 9, 11, 13, 14)
_NUKE_BASE = (0, 0x10, 0x50, 0x150, 0, 0x10, 0x90, 0x290, 0xa90, 0x2a90, 0, 0x20, 0xa0, 0x2a0, 0xaa0, 0x2aa0)
_NUKE_SIG = bytes.fromhex('0c9358504b46')       # CMPI.L #'XPKF',(A3) у завантажувачі гри
_CHUNK = 30000


class _Stop(Exception):
    pass


def nuke_chunk(src, clen, ulen):
    pos = 0
    lit = clen
    out = bytearray()
    ab = an = bb = bn = nb = nn = cb = cn = 0

    def word():
        nonlocal pos
        if pos + 2 > lit:
            raise _Stop
        pos += 2
        return src[pos - 2] << 8 | src[pos - 1]
    try:
        state = 0
        while True:
            if state == 0:
                if not an:
                    ab = word()
                    an = 16
                an -= 1
                if ab >> an & 1:
                    state = 1
                    continue
                if not an:
                    ab = word()
                    an = 16
                an -= 1
                if ab >> an & 1:
                    n = 1
                else:
                    n = 0
                    while True:
                        if bn < 2:
                            c = 0
                            for _ in range(2):
                                if not bn:
                                    bb = word()
                                    bn = 16
                                bn -= 1
                                c = c << 1 | (bb >> bn & 1)
                        else:
                            bn -= 2
                            c = bb >> bn & 3
                        if c:
                            n += 5 - c
                            break
                        n += 3
                if lit - n < pos:
                    raise _Stop
                for _ in range(n):
                    lit -= 1
                    out.append(src[lit])
                if len(out) >= ulen:
                    break
            # повтор
            if not nn:
                nb = word() << 16 | word()
                nn = 8
            k = nb & 15
            nb >>= 4
            nn -= 1
            v = 0
            for _ in range(_NUKE_BITS[k]):
                if not cn:
                    cb = word()
                    cn = 16
                cn -= 1
                v = v << 1 | (cb >> cn & 1)
            d = v + _NUKE_BASE[k]
            if k < 4:
                L = 2
            elif k < 10:
                L = 3
            else:
                c = 0
                for _ in range(2):
                    if not bn:
                        bb = word()
                        bn = 16
                    bn -= 1
                    c = c << 1 | (bb >> bn & 1)
                if c:
                    L = 7 - c
                else:
                    L = 6
                    while True:
                        if not nn:
                            nb = word() << 16 | word()
                            nn = 8
                        m = nb & 15
                        nb >>= 4
                        nn -= 1
                        if m:
                            L += 16 - m
                            break
                        L += 15
            if not 0 < d <= len(out) or len(out) + L > ulen:
                return None
            for _ in range(L):
                out.append(out[-d])
            state = 0
    except (_Stop, IndexError):
        return None
    return bytes(out) if len(out) == ulen else None


def xpk_parse(r, p):
    """Повертає (дані, повна довжина файлу, розміри частин) або None."""
    if r[p:p + 4] != b'XPKF' or r[p + 8:p + 12] != b'NUKE' or p + 0x24 > len(r):
        return None
    crlen = int.from_bytes(r[p + 4:p + 8], 'big')
    ulen = int.from_bytes(r[p + 12:p + 16], 'big')
    end = p + 8 + crlen
    if end > len(r) or r[p + 0x20] & 0x07 or not 0 < ulen <= 0x100000:
        return None
    q = p + 0x24
    out = bytearray()
    sizes = []
    while q + 8 <= end:
        typ = r[q]
        clen = int.from_bytes(r[q + 4:q + 6], 'big')
        cu = int.from_bytes(r[q + 6:q + 8], 'big')
        if typ == 15:
            break
        if typ != 1 or q + 8 + clen > end:
            return None
        x = nuke_chunk(r[q + 8:q + 8 + clen], clen, cu)
        if x is None:
            return None
        out += x
        sizes.append(cu)
        q += 8 + ((clen + 3) & ~3)
    if len(out) != ulen:
        return None
    return bytes(out), 8 + crlen, sizes


# ---------------------------------------------------------------------
#  Кодувальник: найкоротший розбір (динамічне програмування за бітами), потім збирання потоків
#  у тому порядку, в якому їх підтягує розпаковувач.
# ---------------------------------------------------------------------
_MAXLEN = 0x1000


def _dclass(d, grp):
    ks = (0, 1, 2, 3) if grp == 0 else (4, 5, 6, 7, 8, 9) if grp == 1 else (10, 11, 12, 13, 14, 15)
    for k in ks:
        if _NUKE_BASE[k] <= d < _NUKE_BASE[k] + (1 << _NUKE_BITS[k]):
            return k
    return None


def _lenbits(L):
    if L <= 3:
        return 0
    if L <= 6:
        return 2
    return 2 + 4 * ((L - 7) // 15 + 1)


def _parse(d):
    n = len(d)
    INF = 1 << 60
    # стани: 0 — після повтору / на початку; 1 — серія з 1 байта; 2,3,4 — серія ≥2 байтів, довжина % 3
    cost = [[INF] * 5 for _ in range(n + 1)]
    back = [[None] * 5 for _ in range(n + 1)]
    cost[0][0] = 0
    head = {}
    prev = [-1] * n
    maxd = 0x2aa0 + (1 << 14) - 1
    for i in range(n):
        ci = cost[i]
        # байт як є
        for s in range(5):
            c = ci[s]
            if c >= INF:
                continue
            if s == 0:
                t, add = 1, 10
            elif s == 1:
                t, add = 2 + 2 % 3, 10
            else:
                m = s - 2
                t, add = 2 + (m + 1) % 3, 8 + (2 if m == 1 else 0)
            if c + add < cost[i + 1][t]:
                cost[i + 1][t] = c + add
                back[i + 1][t] = (s, 0, 0)
        # повтори
        if i + 2 <= n and i < n - 1:
            key = d[i:i + 2]
            best = {}
            j = head.get(key, -1)
            tries = 0
            while j >= 0 and i - j <= maxd and tries < 256:
                tries += 1
                lim = min(_MAXLEN, n - i - 1)    # останній байт — завжди «як є»
                L = 0
                while L < lim and d[j + L] == d[i + L]:
                    L += 1
                if L >= 2:
                    dist = i - j
                    for LL in range(2, L + 1) if L <= 64 else list(range(2, 65)) + [L]:
                        if LL not in best:
                            best[LL] = dist
                j = prev[j]
            if best:
                mflag = [1, 0, 0, 0, 0]
                for L, dist in best.items():
                    grp = 0 if L == 2 else 1 if L == 3 else 2
                    k = _dclass(dist, grp)
                    if k is None:
                        continue
                    mc = 4 + _NUKE_BITS[k] + _lenbits(L)
                    for s in range(5):
                        c = ci[s]
                        if c >= INF:
                            continue
                        v = c + mc + mflag[s]
                        if v < cost[i + L][0]:
                            cost[i + L][0] = v
                            back[i + L][0] = (s, L, dist)
        if i + 1 < n:
            key = d[i:i + 2]
            prev[i] = head.get(key, -1)
            head[key] = i
    # кінець — лише після байтів «як є»
    s = min(range(1, 5), key=lambda t: cost[n][t])
    toks = []
    i = n
    while i > 0:
        ps, L, dist = back[i][s]
        if L:
            toks.append(('m', L, dist))
            i -= L
        else:
            toks.append(('l', 1, 0))
            i -= 1
        s = ps
    toks.reverse()
    # склеюємо байти в серії
    out = []
    for t in toks:
        if t[0] == 'l' and out and out[-1][0] == 'l':
            out[-1] = ('l', out[-1][1] + 1, 0)
        else:
            out.append(t)
    return out


class _BW:
    def __init__(self):
        self.buf = bytearray()
        self.sl = {}

    def bits(self, r, v, n, w=2):
        for i in range(n - 1, -1, -1):
            st = self.sl.get(r)
            if st is None or st[1] == 0:
                st = [len(self.buf), 16]
                self.buf += b'\0\0'
                self.sl[r] = st
            st[1] -= 1
            if v >> i & 1:
                self.buf[st[0] + (15 - st[1]) // 8] |= 0x80 >> ((15 - st[1]) % 8)

    def nib(self, v):
        st = self.sl.get('n')
        if st is None or st[1] == 0:
            st = [len(self.buf), 8]
            self.buf += b'\0\0\0\0'
            self.sl['n'] = st
        k = 8 - st[1]
        st[1] -= 1
        L = int.from_bytes(self.buf[st[0]:st[0] + 4], 'big') | (v << (4 * k))
        self.buf[st[0]:st[0] + 4] = L.to_bytes(4, 'big')


def nuke_encode_chunk(d):
    toks = _parse(d)
    bw = _BW()
    lits = bytearray()
    pos = 0
    after_lit = False
    for t in toks:
        if t[0] == 'l':
            n = t[1]
            bw.bits('a', 0, 1)
            if n == 1:
                bw.bits('a', 1, 1)
            else:
                bw.bits('a', 0, 1)
                m = n
                while m > 4:
                    bw.bits('b', 0, 2)
                    m -= 3
                bw.bits('b', 5 - m, 2)
            lits += d[pos:pos + n]
            pos += n
            after_lit = True
        else:
            _, L, dist = t
            if not after_lit:
                bw.bits('a', 1, 1)
            grp = 0 if L == 2 else 1 if L == 3 else 2
            k = _dclass(dist, grp)
            bw.nib(k)
            bw.bits('c', dist - _NUKE_BASE[k], _NUKE_BITS[k])
            if grp == 2:
                if L <= 6:
                    bw.bits('b', 7 - L, 2)
                else:
                    bw.bits('b', 0, 2)
                    m = L - 6
                    while m > 15:
                        bw.nib(0)
                        m -= 15
                    bw.nib(16 - m)
            pos += L
            after_lit = False
    pad = (-(len(bw.buf) + len(lits))) % 4
    return bytes(bw.buf) + bytes(pad) + bytes(reversed(lits))


def _xor(b):
    x = 0
    for v in b:
        x ^= v
    return x


def xpk_encode(data, sizes=None):
    d = bytes(data)
    if not sizes or sum(sizes) != len(d):
        sizes = [min(_CHUNK, len(d) - i) for i in range(0, len(d), _CHUNK)] or [0]
    body = bytearray()
    q = 0
    for cu in sizes:
        z = nuke_encode_chunk(d[q:q + cu])
        q += cu
        cs = 0
        for i in range(0, len(z), 2):
            cs ^= z[i] << 8 | z[i + 1]
        h = bytearray(b'\x01\x00' + cs.to_bytes(2, 'big') + len(z).to_bytes(2, 'big') + cu.to_bytes(2, 'big'))
        h[1] = _xor(h)
        body += h + z
    body += b'\x0f\x0f\x00\x00\x00\x00\x00\x00'
    hdr = bytearray(b'XPKF' + (0x24 - 8 + len(body)).to_bytes(4, 'big') + b'NUKE' + len(d).to_bytes(4, 'big')
                    + d[:16].ljust(16, b'\0') + b'\0\0\0\0')
    hdr[0x21] = _xor(hdr)
    return bytes(hdr + body)


def xn_scan(rom):
    r = bytes(rom)
    if r.find(_NUKE_SIG) < 0:
        return []
    res = []
    end = 0
    i = r.find(b'XPKF')
    while i >= 0:
        if i >= end and not i & 1 and r[i + 8:i + 12] == b'NUKE':
            x = xpk_parse(r, i)
            if x:
                refs = []
                pat = i.to_bytes(4, 'big')
                j = r.find(pat)
                while j >= 0:
                    if not j & 1:
                        refs.append(j)
                    j = r.find(pat, j + 1)
                res.append([i, len(x[0]), x[1], 'xnuk', {'refs': tuple(refs), 'sz': tuple(x[2])}])
                end = i + x[1]
        i = r.find(b'XPKF', i + 1)
    return res


class XNukeFmt(Fmt):
    """Flink: файли XPK; з прямими вказівниками — можна переносити, решту — лише на місці."""
    MD_LIMIT = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4].get('refs', ()))

    def pack_for(self, rom, e, data):
        return xpk_encode(data, e[4].get('sz'))

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not dlg.entry[4].get('refs'):
            return ('Цей файл лежить у контейнері гри з довжиною: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in ptrs:
            app.rom[p:p + 4] = target.to_bytes(4, 'big')
            k += 1
        return k

    def reprobe(self, app, e):
        x = xpk_parse(app.rom, e[0])
        return [e[0], len(x[0]), e[2], 'xnuk', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = xpk_parse(app.rom, target)
        return [[target, len(x[0]), x[1], 'xnuk', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_NUKE_SIG, 0, min(len(rom), 0x100000)) >= 0


def scan_tables(rom, platform):
    return xn_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = xpk_parse(bytes(rom), e[0])
    return (x[0], x[1]) if x else None


def pack(data, kind, meta):
    return xpk_encode(data, (meta or {}).get('sz'))


def probe_block(rom, off, kind, max_size, strict):
    x = xpk_parse(bytes(rom), off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'xnuk': XNukeFmt}
