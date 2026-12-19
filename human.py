# -*- coding: utf-8 -*-
"""Плагін Rozpack. Human Entertainment: LZ з гамма-кодами довжин (Clock Tower, SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Human Entertainment (Clock Tower)'
PLATFORMS = ('snes',)
ORDER = 74
FORMATS = {'hmlz': 'Human LZ (SNES)'}


# =====================================================================
#  Clock Tower (SNES). Один потік байтів, у якому перемежовані: байти прапорців (старший біт першим,
#  1 — байт як є), самі байти і 16-бітні слова бітового потоку (молодший байт першим, біти — від
#  старшого). Слово береться з потоку тоді, коли 16-бітному «вікну» розпаковувача бракує бітів
#  (на початку — одразу перше слово). Копія: довжина − 1 = v — гамма-код Еліаса (1 → «1»,
#  2–3 → «01x», …, 64–127), 128–254 — сім нулів і 7 біт; v = 255 — кінець. Відстань − 1 = d:
#  0–3 — «0»+5 біт (d), 4–7 — «0»+6 біт (d+4), 8–31 — «0»+7 біт (d+16), 32–127 — «0»+8 біт (d+64),
#  128–4095 — 3 біти групи (011…111) і решта біт. Копіюється з уже розпакованого.
#  Адреси: таблиця ресурсів гри (вказівник у C2:0000) — записи [адреса, 3][розмір, 2][куди, 2][прапорці];
#  біт 7 прапорців — без стиснення, інакше розмір — розпакований. Лише заміна на місці,
#  розмір розпакованого не змінюється.
# =====================================================================
_HM_SIG = _re.compile(rb'\xa7\x71\x85\x7e\xe6\x71\xd0\x06\xe6\x72\xd0\x02\xe6\x73\x06\x7e\x90.\xa7\x71\x87\x6e', _re.S)


class _HMBits:
    """Бітове «вікно» розпаковувача: 16 наступних біт; слова беруться з потоку байтів за потреби."""

    def __init__(self, r, q):
        self.r = r
        self.q = q
        self.win = 0
        self.res = 0
        self.av = 0
        self.get(16)

    def byte(self):
        b = self.r[self.q]
        self.q += 1
        return b

    def get(self, n):
        self.win = (self.win << n) & 0xFFFF
        if self.av >= n:
            self.av -= n
            self.win |= (self.res >> self.av) & ((1 << n) - 1)
        else:
            k = n - self.av
            self.win |= ((self.res & ((1 << self.av) - 1)) << k) & 0xFFFF
            self.res = self.r[self.q] | self.r[self.q + 1] << 8
            self.q += 2
            self.av = 16 - k
            self.win |= (self.res >> self.av) & ((1 << k) - 1)


_HM_LEN8 = [0] * 8 + list(range(8, 16)) + [4] * 4 + [5] * 4 + [6] * 4 + [7] * 4 + [2] * 16 + [3] * 16
_HM_DNB = [7, 7, 8, 9, 9, 9, 10, 10, 10, 10, 10, 10]


def hm_decode(r, o, maxo=0x20000):
    """(дані, довжина блоку) або None."""
    try:
        return _hm_dec(r, o, maxo)
    except IndexError:
        return None


def _hm_dec(r, o, maxo):
    b = _HMBits(r, o)
    out = bytearray()
    fl = cnt = 0
    while True:
        if cnt == 0:
            fl = b.byte()
            cnt = 8
        bit = fl & 0x80
        fl = (fl << 1) & 0xFF
        cnt -= 1
        if bit:
            out.append(b.byte())
        else:
            w = b.win
            used = 0
            if w & 0x8000:
                v = 1
            else:
                Y = (w >> 9) & 0x3F
                if Y == 0:
                    v = (w >> 2) | 0x80
                    if v == 0xFF:
                        # останнє слово могло знадобитися лише як запас «вікна» — воно вже не з цього блоку
                        return bytes(out), (b.q - 2 if 16 - b.av <= 2 else b.q) - o
                    used = 13
                elif Y >= 8:
                    v = _HM_LEN8[Y]
                    used = 6 if Y < 16 else 4 if Y < 32 else 2
                else:
                    v = (w >> 1) >> (2 if Y == 1 else 4 if Y < 4 else 6)
                    used = 12 if Y == 1 else 10 if Y < 4 else 8
            if used:
                b.get(used)
            P = (b.win << 1) & 0xFFFF
            if P < 0x6000:
                Y = (P >> 7) & 0xFF
                d = Y >> 3 if Y < 32 else (Y >> 2) - 4 if Y < 48 else (Y >> 1) - 16 if Y < 96 else Y - 64
                nb = _HM_DNB[Y >> 4]
            else:
                Y = P >> 13
                d = ((b.win & 0x0FFF) | 0x1000) >> (8 - Y)
                nb = Y + 8
            b.get(nb)
            s = len(out) - d - 1
            if s < 0:
                return None
            for k in range(v + 1):
                out.append(out[s + k])
        if len(out) > maxo:
            return None


def _hm_lenbits(v):
    return 1 if v == 1 else 14 if v >= 128 else 2 * v.bit_length() - 1


def _hm_lencode(v):
    if v == 1:
        return '1'
    if v >= 128:
        return '0000000' + format(v - 128, '07b')
    return '0' * (v.bit_length() - 1) + format(v, 'b')


def _hm_distbits(d):
    return 6 if d < 4 else 7 if d < 8 else 8 if d < 32 else 9 if d < 128 else d.bit_length() + 2


def _hm_distcode(d):
    if d < 4:
        return '0' + format(d, '05b')
    if d < 8:
        return '0' + format(d + 4, '06b')
    if d < 32:
        return '0' + format(d + 16, '07b')
    if d < 128:
        return '0' + format(d + 64, '08b')
    k = d.bit_length()
    return format(k - 5, '03b') + format(d & ((1 << (k - 1)) - 1), '0%db' % (k - 1))


_HM_BOUND = (2, 4, 8, 16, 32, 64, 128, 255)


def _hm_parse(data, depth=1024, tp=0, exact=False):
    n = len(data)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    cost[n] = 0
    how = [None] * (n + 1)
    heads = {}
    heads8 = {}                                 # довгі ключі: далекі збіги, яких не видно за повторами
    cands = [()] * n
    for i in range(n - 1):
        lst = heads.setdefault(data[i:i + 2], [])
        cl = []
        for s_ in reversed(lst[-depth:]):
            if i - s_ > 4096:
                break
            cl.append(s_)
        lst.append(i)
        if len(lst) > 4 * depth:
            del lst[:2 * depth]
        if i + 8 <= n:
            l8 = heads8.setdefault(data[i:i + 8], [])
            for s_ in reversed(l8[-64:]):
                if i - s_ > 4096:
                    break
                cl.append(s_)
            l8.append(i)
            if len(l8) > 256:
                del l8[:128]
            cl = sorted(set(cl), reverse=True)
        cands[i] = cl
    # варіанти на кожній позиції: (довжина, відстань, біти коду без прапорця)
    opts = [None] * n
    for i in range(n - 1, -1, -1):
        o_ = {}
        cur = 1
        lim = min(255, n - i)
        for s_ in cands[i]:
            if data[s_ + cur:s_ + cur + 1] != data[i + cur:i + cur + 1]:
                continue                        # не довший за вже знайдений
            if data[s_:s_ + lim] == data[i:i + lim]:
                ml = lim
            else:                               # двійковий пошук довжини збігу (порівняння зрізів)
                lo, hi = 2, lim
                while hi - lo > 1:
                    mid = (lo + hi) >> 1
                    if data[s_:s_ + mid] == data[i:i + mid]:
                        lo = mid
                    else:
                        hi = mid
                ml = lo
            if ml > cur:
                d = i - s_ - 1
                db = _hm_distbits(d)
                for L in (range(cur + 1, ml + 1) if ml - cur <= 40 else
                          {cur + 1, ml} | set(range(cur + 1, min(ml, cur + 40))) | {x for x in _HM_BOUND if cur < x < ml}):
                    c = db + _hm_lenbits(L - 1)
                    if L not in o_ or c < o_[L][1]:
                        o_[L] = (d, c)
                cur = ml
                if ml == lim:
                    break
        opts[i] = [(L, dc[0], dc[1]) for L, dc in o_.items()]
    toks = []
    if not exact:
        for i in range(n - 1, -1, -1):
            best = 9 + tp + cost[i + 1]
            bh = None
            for L, d, c in opts[i]:
                v = 1 + tp + c + cost[i + L]
                if v < best:
                    best, bh = v, (L, d)
            cost[i] = best
            how[i] = bh
        i = 0
        while i < n:
            h = how[i]
            if h is None:
                toks.append(data[i])
                i += 1
            else:
                toks.append(h)
                i += h[0]
        return toks
    # точніше: стан — номер команди в групі прапорців (байт прапорців — на 0-й)
    C = [[0] * 8 for _ in range(n + 1)]
    C[n][0] = 8                                 # код кінця теж займає місце в групі прапорців
    H_ = [[None] * 8 for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        Ci = C[i]
        Hi = H_[i]
        nxt1 = C[i + 1]
        for k in range(8):
            k1 = (k + 1) & 7
            f = 8 if k == 0 else 0
            best = f + 8 + nxt1[k1]
            bh = None
            for L, d, c in opts[i]:
                v = f + c + C[i + L][k1]
                if v < best:
                    best, bh = v, (L, d)
            Ci[k] = best
            Hi[k] = bh
    i = k = 0
    while i < n:
        h = H_[i][k]
        if h is None:
            toks.append(data[i])
            i += 1
        else:
            toks.append(h)
            i += h[0]
        k = (k + 1) & 7
    return toks


def hm_encode(data):
    data = bytes(data)
    return min((_hm_encode(data, _hm_parse(data, exact=ex)) for ex in (False, True)), key=len)


def _hm_encode(data, toks):
    bs = ''.join(_hm_lencode(t[0] - 1) + _hm_distcode(t[1]) for t in toks if isinstance(t, tuple))
    bs += '0000000' + '1111111'
    bs += '0' * (-len(bs) % 16) + '0' * 16
    words = [int(bs[k:k + 16], 2) for k in range(0, len(bs), 16)]
    out = bytearray()
    st = {'wi': 0, 'av': 0, 'last': -1}

    def get(nb):                               # як у розпаковувачі: слово — коли бракує бітів
        if st['av'] >= nb:
            st['av'] -= nb
        else:
            w = words[st['wi']]
            st['wi'] += 1
            out.extend((w & 255, w >> 8))
            st['av'] = 16 - (nb - st['av'])
            st['last'] = len(out)
    get(16)
    allt = toks + [None]
    for gi in range(0, len(allt), 8):
        grp = allt[gi:gi + 8]
        f = 0
        for k, t in enumerate(grp):
            if isinstance(t, int):
                f |= 0x80 >> k
        out.append(f)
        for t in grp:
            if isinstance(t, int):
                out.append(t)
            elif t is not None:
                lb = len(_hm_lencode(t[0] - 1))
                if lb > 1:
                    get(lb - 1)
                get(len(_hm_distcode(t[1])) + 1)
    # останнє слово, потрібне лише як запас «вікна», не записуємо (як в оригіналі)
    if 16 - st['av'] <= 2 and st['wi'] > 1 and st['last'] == len(out):
        del out[-2:]
    return bytes(out)


def _hm_off(r, a):
    hdr = snes_copier_header(r)
    if (a >> 16) < 0xC0 and (a >> 16) & 0x7F < 0x40 and (a & 0xFFFF) < 0x8000:
        return None
    o = hdr + (a & 0x3FFFFF)
    return o if o < len(r) else None


def hm_scan(rom):
    r = bytes(rom)
    if not _HM_SIG.search(r):
        return []
    found = {}
    for m in _re.finditer(rb'\x18\x6f(..)(.)\x08\x85\x64', r, _re.S):
        pa = _hm_off(r, m.group(2)[0] << 16 | int.from_bytes(m.group(1), 'little'))
        if pa is None or pa + 3 > len(r):
            continue
        T = _hm_off(r, r[pa] | r[pa + 1] << 8 | r[pa + 2] << 16)
        if T is None:
            continue
        for i in range(4096):
            p = T + 8 * i
            if p + 8 > len(r) or r[p + 2] < 0xC0:
                break
            if r[p + 7] & 0x80:
                continue
            o = _hm_off(r, r[p] | r[p + 1] << 8 | r[p + 2] << 16)
            size = r[p + 3] | r[p + 4] << 8
            if o is None or o in found:
                if o in found:
                    found[o][2].append(p)
                continue
            x = hm_decode(r, o)
            if x and len(x[0]) == (size or 0x10000):
                found[o] = [len(x[0]), x[1], [p]]
    res = []
    end = 0
    for o in sorted(found):
        n, c, refs = found[o]
        if o < end:
            continue
        res.append([o, n, c, 'hmlz', {'n': n}])
        end = o + c
    return res


class HumanFmt(Fmt):
    """Адреси блоків — у таблиці ресурсів гри (з розміром розпакованого): лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу й розмір блоку записано в таблиці ресурсів гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в таблиці ресурсів гри: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = hm_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'hmlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and _HM_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return hm_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return hm_decode(rom, e[0])


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів: його записано в таблиці ресурсів гри.' % n)
    return hm_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = hm_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'hmlz': HumanFmt}
