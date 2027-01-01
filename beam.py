# -*- coding: utf-8 -*-
"""Плагін Rozpack. Beam Software: бітовий LZ Shadowrun (SNES); LZSS MechWarrior 3050 (SNES); RLE кадрів спрайтів
True Lies (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Beam Software (Shadowrun, MechWarrior 3050, Radical Rex, WildC.A.T.S, SNES; True Lies, MD)'
PLATFORMS = ('snes', 'md')
ORDER = 72
FORMATS = {'bmlz': 'Beam LZ (Shadowrun)', 'bmlt': 'Beam LZ, 128 байтів (Shadowrun)', 'tlsp': 'Beam RLE: банк кадрів спрайтів (True Lies)',
           'bmmw': 'Beam LZSS (MechWarrior 3050; лише на місці)'}


# =====================================================================
#  Shadowrun (SNES, LoROM). 'bmlz': [розмір розпакованого (u16)][w1 (u16)] + байти як є + бітовий потік
#  з позиції слова w1 + w1 (слова по 16 біт, старший біт першого байта — перший). Спершу серія байтів
#  як є: довжина — гамма-код Еліаса (1, далі пари «0, біт», кінець — 1); після серії завжди повтор;
#  після повтору біт: 1 — ще повтор, 0 — серія. Повтор: абсолютна позиція в уже розпакованому
#  (бітів: позиція < 256 — її довжина в бітах, інакше 8 + довжина старшого байта), довжина — гамма + 2.
#  Байти як є закінчуються точно там, де починається бітовий потік. Посилання — 3-байтові адреси й
#  LDA #адреса / LDY #банк. 'bmlt': те саме без поля розміру, завжди 128 байтів (кадри спрайтів):
#  таблиця слів, банк = база + номер / 256; лише заміна на місці.
#  Radical Rex (SNES): той самий 'bmlz', інший розпаковувач (LDA #банк / LDY #адреса); беремо лише блоки зі знайденою
#  адресою, а переносити можна тільки в перший мегабайт ROM (банк вибирає таблиця MVN на 32 банки).
# =====================================================================
_BM_SIG = _re.compile(rb'\xc6\xef\x10\x12\x48\xa9\x0f\x00\x85\xef\xa4\xe5\xb7\xe1\xeb\x85\xf1', _re.S)
_BM_SIG2 = _re.compile(rb'\x86(.)\x86.\x84(.)\xb2\2\x85.\xc8\xc8\x84\2\x98\x18\x72\2\x85.', _re.S)   # Radical Rex, WildC.A.T.S: інший розпаковувач
_BM_MVN = _re.compile(rb'(?:\x54\x7e[\x80-\xff]\x4c..){8,}', _re.S)      # таблиця MVN: з яких банків розпаковувач уміє читати


def _bm_limit(r):
    """Межа ROM, з якої читає розпаковувач Radical Rex / WildC.A.T.S (за таблицею MVN), або None."""
    sg = _BM_SIG2.search(r)
    m = _BM_MVN.search(r, sg.start() if sg else 0)      # таблиця — одразу за розпаковувачем
    if not m:
        return 0x100000
    top = max(m.group(0)[i + 2] for i in range(0, len(m.group(0)), 6))
    return (top - 0x7F) * 0x8000
_BM_TAB = _re.compile(rb'\x69(.)\x00\xa8.{0,16}?\xbf(..)(.)\xfa\x22', _re.S)


def bm_decode2(r, p, n, maxo=0x10000):
    """p — позиція слова w1. (дані, кінець байтів як є, кінець бітового потоку) або None."""
    try:
        if not n:
            return None
        bp = p + (r[p] | r[p + 1] << 8)
        lp = p + 2
        if bp < lp:
            return None
        st = [bp, 0, 0]
        out = bytearray()

        def gb():
            if not st[2]:
                st[1] = r[st[0]] << 8 | r[st[0] + 1]
                st[0] += 2
                st[2] = 16
            st[2] -= 1
            return (st[1] >> st[2]) & 1

        def gam():
            v = 1
            while not gb():
                v = v << 1 | gb()
                if v > 0x20000:
                    raise IndexError
            return v
        lit = True
        while True:
            if lit:
                k = gam()
                out += r[lp:lp + k]
                lp += k
                if lp > bp:
                    return None
                if len(out) >= n:
                    break
            q = len(out)
            nb = 8 + (q >> 8).bit_length() if q >= 256 else q.bit_length()
            v = 0
            for _ in range(nb):
                v = v << 1 | gb()
            L = gam() + 2
            if v >= q:
                return None
            for i in range(L):
                out.append(out[v + i])
            if len(out) >= n:
                break
            if len(out) > maxo:
                return None
            lit = not gb()
        end = st[0] - 2 + ((16 - st[2] + 7) >> 3) if st[0] > bp else bp
        return bytes(out[:n]), lp, end
    except IndexError:
        return None


def bm_decode(r, o):
    """'bmlz': (дані, довжина блоку) або None; байти як є мають закінчуватися перед бітовим потоком."""
    if o + 4 > len(r):
        return None
    x = bm_decode2(r, o + 2, r[o] | r[o + 1] << 8)
    if not x or x[1] != o + 2 + (r[o + 2] | r[o + 3] << 8):
        return None
    return x[0], x[2] - o


def bm_decode_t(r, o):
    x = bm_decode2(r, o, 0x80)
    if not x or x[1] != o + (r[o] | r[o + 1] << 8):
        return None
    return x[0], x[2] - o


def _gam_bits(v):
    s = bin(v)[3:]
    return ''.join('0' + c for c in s) + '1'


def _gam_len(v):
    return 2 * (v.bit_length() - 1) + 1


def _nb(q):
    return 8 + (q >> 8).bit_length() if q >= 256 else q.bit_length()


def bm_encode_body(data):
    """[w1][байти як є][бітовий потік]."""
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    # найдовший повтор з будь-якої попередньої позиції (позиція кодується абсолютно)
    ml = [0] * n
    mv = [0] * n
    heads = {}
    pv = pl = 0
    for i in range(n):
        bl = bv = 0
        if pl > 3:                                   # продовження повтору з попередньої позиції
            bl, bv = pl - 1, pv + 1
        key = d[i:i + 3]
        if len(key) == 3:
            lst = heads.get(key)
            if lst:
                c = 0
                for s in reversed(lst):
                    c += 1
                    if c > 512:
                        break
                    if bl and (i + bl >= n or d[s + bl] != d[i + bl]):
                        continue
                    L = 0
                    while i + L < n and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bv = L, s
                lst.append(i)
            else:
                heads[key] = [i]
        if bl >= 3:
            ml[i], mv[i] = bl, bv
        pv, pl = bv, bl
    INF = 1 << 60
    # стан 0 — щойно закінчилась серія (далі обов'язково повтор або кінець), 1 — після повтору
    F0 = [INF] * (n + 1)
    F1 = [INF] * (n + 1)
    G = [INF] * (n + 1)          # серія байтів як є від позиції i (з наступним станом 0)
    H0 = [None] * (n + 1)
    H1 = [None] * (n + 1)
    HG = [0] * (n + 1)
    F0[n] = F1[n] = 0
    K = 256 if n <= 0x1000 else 64
    for i in range(n - 1, -1, -1):
        # повтор із позиції i
        bm = INF
        bh = None
        L0 = ml[i]
        if L0 >= 3 and i:
            nb = _nb(i)
            Ls = set(range(3, min(L0, 40) + 1))
            Ls.add(L0)
            for L in Ls:
                v = nb + _gam_len(L - 2) + F1[i + L]
                if v < bm:
                    bm, bh = v, L
        F0[i] = bm
        H0[i] = bh
        # серія байтів як є від i (довгі серії — продовженням серії з i + 1, вартість гамма-коду наближено)
        g = INF
        gk = 0
        for k in range(1, min(K, n - i) + 1):
            v = 8 * k + _gam_len(k) + F0[i + k]
            if v < g:
                g, gk = v, k
        if n - i > K and G[i + 1] < INF and 10 + G[i + 1] < g:
            g, gk = 10 + G[i + 1], 1 + HG[i + 1]
        G[i] = g
        HG[i] = gk
        # після повтору: біт + (повтор або серія)
        if bm <= g:
            F1[i], H1[i] = 1 + bm, ('m', bh)
        else:
            F1[i], H1[i] = 1 + g, ('l', None)
    bits = []
    lit = bytearray()
    i = 0
    state = 'start'

    def run_len(i):
        return HG[i]
    while i < n:
        if state == 'start' or (state == 'after_m' and H1[i][0] == 'l'):
            if state == 'after_m':
                bits.append('0')
            k = run_len(i)
            bits.append(_gam_bits(k))
            lit += d[i:i + k]
            i += k
            state = 'after_l'
        else:
            if state == 'after_m':
                bits.append('1')
                L = H1[i][1]
            else:
                L = H0[i]
                if L is None:
                    raise ValueError('Не вдалося закодувати дані.')
            nb = _nb(i)
            v = mv[i]
            bits.append(format(v, '0%db' % nb))
            bits.append(_gam_bits(L - 2))
            i += L
            state = 'after_m'
    s = ''.join(bits)
    s += '0' * (-len(s) % 8)
    bs = int(s, 2).to_bytes(len(s) // 8, 'big') if s else b''
    if 2 + len(lit) > 0xFFFF:
        raise ValueError('Стиснені дані задовгі.')
    return struct.pack('<H', 2 + len(lit)) + bytes(lit) + bs


def bm_encode(data):
    if not 0 < len(data) <= 0xFFFF:
        raise ValueError('Розмір розпакованих даних має бути від 1 до 65535 байтів.')
    return struct.pack('<H', len(data)) + bm_encode_body(data)


def bm_encode_t(data):
    if len(data) != 0x80:
        raise ValueError('Кадр має бути рівно 128 байтів.')
    return bm_encode_body(data)


def _lo(v):
    if ((v >> 16) & 0x7F) >= 0x7E or (v & 0xFFFF) < 0x8000:
        return None
    return ((v >> 16) & 0x7F) * 0x8000 + (v & 0x7FFF)


def _la(o):
    return 0x800000 | (o // 0x8000) << 16 | 0x8000 | (o & 0x7FFF)


def bm_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r) or not (_BM_SIG.search(r) or _BM_SIG2.search(r)):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    rr = not _BM_SIG.search(r)             # Radical Rex / WildC.A.T.S: беремо лише блоки з адресою
    wc = rr and _bm_limit(r) > 0x100000    # WildC.A.T.S: ще й записи сценаріїв [02][адреса][00]
    res = {}
    cov = bytearray(len(b))
    # 1) кадри по 128 байтів із таблиці слів
    for m in _BM_TAB.finditer(b):
        base = m.group(1)[0]
        t = _lo(m.group(3)[0] << 16 | m.group(2)[0] | m.group(2)[1] << 8)
        if t is None or base < 0x80:
            continue
        got = {}
        for i in range(0x1000):
            w = b[t + 2 * i] | b[t + 2 * i + 1] << 8
            A = (base + (i >> 8)) << 16 | ((w + 2) & 0xFFFF)
            o = _lo(A)
            if o is None or o >= len(b) or (base + (i >> 8)) > 0xFF:
                break
            x = bm_decode_t(b, o)
            if not x:
                break
            got.setdefault(o, [x, []])[1].append(hdr + t + 2 * i)
        if len(got) < 16:
            continue
        for o, (x, refs) in got.items():
            res[o] = [hdr + o, len(x[0]), x[1], 'bmlt', {'tab': refs}]
            for k in range(o, o + x[1]):
                cov[k] = 1
    # 2) блоки з розміром: перебір за форматом; посилання — 3-байтові адреси й LDA #/LDY #
    ptr = {}
    for p in range(len(b) - 2):
        bk = b[p + 2]
        if 0x80 <= bk < 0xC0 or 0x00 < bk < 0x40:
            if b[p + 1] & 0x80:
                ptr.setdefault(((bk & 0x7F) * 0x8000) | ((b[p + 1] & 0x7F) << 8) | b[p], []).append(('p', p))
    for m in _re.finditer(rb'\xa9(..)\xa0(.)\x00', b, _re.S):
        bk = m.group(2)[0]
        ad = m.group(1)[0] | m.group(1)[1] << 8
        if ad & 0x8000 and (0x80 <= bk < 0xC0 or 0 < bk < 0x40):
            ptr.setdefault((bk & 0x7F) * 0x8000 + (ad & 0x7FFF), []).append(('i', m.start()))
    for m in (_re.finditer(rb'\xa9(.)\x00\xa0(..)', b, _re.S) if not _BM_SIG.search(r) else ()):   # Radical Rex: LDA #банк / LDY #адреса
        bk = m.group(1)[0]
        ad = m.group(2)[0] | m.group(2)[1] << 8
        if ad & 0x8000 and (0x80 <= bk < 0xC0 or 0 < bk < 0x40):
            ptr.setdefault((bk & 0x7F) * 0x8000 + (ad & 0x7FFF), []).append(('j', m.start()))
    cands = []
    for o in range(len(b) - 6):
        if cov[o]:
            continue
        nn = b[o] | b[o + 1] << 8
        w1 = b[o + 2] | b[o + 3] << 8
        if nn < 16 or w1 < 3 or o + 2 + w1 >= len(b):
            continue
        refs = ptr.get(o, [])
        if not refs and (nn < 1024 or rr):   # такий блок однаково не взяли б — не розпаковуємо даремно
            continue
        x = bm_decode(b, o)
        if not x or any(cov[o:o + x[1]]):
            continue
        if refs or (nn >= 1024 and 64 <= x[1] <= nn):
            cands.append((0 if refs else 1, o, x, refs))
    # з перекритих — спершу ті, на які є посилання, потім довші
    cands.sort(key=lambda c: (c[0], -c[2][1]))
    for _w, o, x, refs in cands:
        if any(cov[o:o + x[1]]):
            continue
        for k in range(o, o + x[1]):
            cov[k] = 1
        res[o] = [hdr + o, len(x[0]), x[1], 'bmlz', refs]
    # надійні посилання: LDA #/LDY #, запис ресурсу [03 00 ?][адреса], або таблиця адрес (поруч інша адреса блоку)
    refpos = {}
    for o, e in res.items():
        if e[3] == 'bmlz':
            for t, p in e[4]:
                refpos.setdefault(p, set()).add(o)
    for o, e in res.items():
        if e[3] != 'bmlz':
            continue
        good = []
        for t, p in e[4]:
            if t in ('i', 'j') or (p >= 3 and b[p - 3] == 3 and b[p - 2] == 0) or \
                    (wc and p >= 1 and b[p - 1] == 2 and b[p + 3] == 0) or \
                    any(refpos.get(p + d, {o}) - {o} for d in (-6, -5, -4, -3, 3, 4, 5, 6)):
                good.append([t, hdr + p])
        e[4] = {'refs': good}
    if not _BM_SIG.search(r):
        # Radical Rex: без знайденого вказівника трапляються випадкові збіги — беремо лише блоки з адресою
        return [res[o] for o in sorted(res) if res[o][3] != 'bmlz' or res[o][4]['refs']]
    return [res[o] for o in sorted(res)]


class BeamFmt(Fmt):
    """Блоки з розміром можна переносити (переписуються адреси); кадри — лише на місці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        m = self._m(e)
        return [x[1] for x in m.get('refs', ())] + list(m.get('tab', ()))

    def in_place(self, dlg):
        return dlg.entry[3] == 'bmlt' or not self._m(dlg.entry).get('refs')

    def in_place_err(self, dlg):
        if dlg.entry[3] == 'bmlt':
            return 'банк кадру визначається його номером у таблиці.'
        return 'вказівника на блок не знайдено.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if self.in_place(dlg):
            if tgt != e[0]:
                return ('Не можна перенести', 'Цей блок можна замінити лише на тому ж місці.')
            if len(blob) > e[2]:
                return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                        % (len(blob) - e[2]))
        return None

    def target_problem(self, dlg, tgt):
        r = dlg.app.rom
        if not _BM_SIG.search(bytes(r)) and _BM_SIG2.search(bytes(r)):
            lim = _bm_limit(bytes(r))
            if tgt - snes_copier_header(r) >= lim:
                return ('Розпаковувач гри вміє читати лише перші 0x%X байтів ROM: блок має лежати там.' % lim, True)
        if tgt - snes_copier_header(r) >= 0x3F0000:
            return ('Блок має лежати в межах 4 МБ ROM (LoROM).', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        a = _la(target - hdr)
        n = 0
        for t, p in self._m(entry).get('refs', ()):
            if p not in ptrs:
                continue
            if t == 'p':
                hi = app.rom[p + 2] & 0x80
                app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8 & 0xFF, (a >> 16 & 0x7F) | hi))
            elif t == 'j':
                hi = app.rom[p + 1] & 0x80
                app.rom[p + 1] = (a >> 16 & 0x7F) | hi
                app.rom[p + 4:p + 6] = bytes((a & 0xFF, a >> 8 & 0xFF))
            else:
                hi = app.rom[p + 4] & 0x80
                app.rom[p + 1:p + 3] = bytes((a & 0xFF, a >> 8 & 0xFF))
                app.rom[p + 4] = (a >> 16 & 0x7F) | hi
            n += 1
        return n

    def reprobe(self, app, e):
        x = bm_decode_t(app.rom, e[0]) if e[3] == 'bmlt' else bm_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = bm_decode_t(app.rom, target) if entry[3] == 'bmlt' else bm_decode(app.rom, target)
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  True Lies (Mega Drive): банк кадрів спрайтів. [таблиця слів: зсув кадру від початку банку, біт 15 —
#  кадр стиснений] + кадри по 128 байтів (4 тайли): стиснений — RLE (c ≥ $80: байт × (128 − (c & $7F));
#  1 ≤ c < $80: 128 − c байтів як є; 0 — кінець), нестиснений — 128 байтів за парною адресою.
#  На банк вказують лонги (біт 31 | адреса) в описах графіки об'єктів; банк можна переносити.
# =====================================================================
_TL_SIG = bytes.fromhex('70001018670cd0006400011612184efb000c')


def tl_rle_decode(r, o, maxo=128):
    out = bytearray()
    p = o
    try:
        while True:
            c = r[p]
            p += 1
            if c == 0:
                return bytes(out), p - o
            if c & 0x80:
                out += bytes((r[p],)) * (128 - (c & 0x7F))
                p += 1
            else:
                k = 128 - c
                if p + k > len(r):
                    return None
                out += r[p:p + k]
                p += k
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def tl_rle_encode(d):
    d = bytes(d)
    n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 1
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]:
            run[i] = run[i + 1] + 1
    for i in range(n - 1, -1, -1):
        for k in range(1, min(127, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < cost[i]:
                cost[i], how[i] = v, ('L', k)
        for k in range(2, min(128, run[i]) + 1):
            v = 2 + cost[i + k]
            if v < cost[i]:
                cost[i], how[i] = v, ('R', k)
    out = bytearray()
    i = 0
    while i < n:
        t, k = how[i]
        if t == 'L':
            out.append(128 - k)
            out += d[i:i + k]
        else:
            out += bytes((0x80 | (128 - k) & 0x7F, d[i]))
        i += k
    out.append(0)
    return bytes(out)


def tl_bank(r, b):
    """(записи таблиці: індекси кадрів, кадри: [(зсув, стиснений, довжина)], кінець) або None."""
    n = len(r)
    if b & 1:
        return None
    ent = []
    lim = 0x8000
    k = 0
    fr = {}
    while 2 * k < lim:
        if b + 2 * k + 2 > n:
            return None
        w = r[b + 2 * k] << 8 | r[b + 2 * k + 1]
        o = w & 0x7FFF
        if o < 2 * (k + 1) or b + o >= n:
            return None
        if o not in fr:
            if w & 0x8000:
                x = tl_rle_decode(r, b + o)
                if not x or len(x[0]) != 128:
                    return None
                fr[o] = (True, x[1])
            else:
                if (b + o) & 1 or b + o + 128 > n:
                    return None
                fr[o] = (False, 128)
        elif fr[o][0] != bool(w & 0x8000):
            return None
        ent.append(o)
        lim = min(lim, o)
        k += 1
    p = lim
    order = sorted(fr)
    for o in order:
        if o != p and not (o == p + 1 and not fr[o][0] and (b + p) & 1):
            return None
        p = o + fr[o][1]
    idx = {o: i for i, o in enumerate(order)}
    return tuple(idx[o] for o in ent), [(o,) + fr[o] for o in order], p


def tl_scan(rom):
    r = bytes(rom)
    if r.find(_TL_SIG, 0, min(len(r), 0x100000)) < 0:
        return []
    n = len(r)
    refs = {}
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'little':
        a.byteswap()
    a2 = array('I')
    a2.frombytes(r[2:2 + ((n - 2) & ~3)])
    if sys.byteorder == 'little':
        a2.byteswap()
    for st, arr in ((0, a), (2, a2)):
        for k, v in enumerate(arr):
            if v & 0x80000000:
                b = v & 0x7FFFFFFF
                if 0x200 <= b < n - 2 and not b & 1:
                    refs.setdefault(b, []).append(st + 4 * k)
    found = []
    for b in sorted(refs):
        x = tl_bank(r, b)
        # щонайменше 2 кадри (таблиця з одного слова збігається будь-де)
        if x and len(x[1]) >= 2:
            found.append((b, x))
    res = []
    end = 0
    for b, (ent, frames, p) in sorted(found, key=lambda t: (t[0], -t[1][2])):
        if b < end:
            continue
        data = b''.join(tl_rle_decode(r, b + o)[0] if c else r[b + o:b + o + 128] for o, c, _l in frames)
        res.append([b, len(data), p, 'tlsp', {'refs': tuple(refs[b]), 'ent': ent, 'n': len(frames)}])
        end = b + p
    return res


def tl_unpack(rom, e):
    x = tl_bank(bytes(rom), e[0])
    if not x:
        return None
    ent, frames, p = x
    r = rom
    return b''.join(tl_rle_decode(r, e[0] + o)[0] if c else bytes(r[e[0] + o:e[0] + o + 128])
                    for o, c, _l in frames), p


def tl_pack(data, meta):
    d = bytes(data)
    nf = meta['n']
    if len(d) != nf * 128:
        raise ValueError('Розмір даних має лишитися %d байтів (%d кадрів по 128).' % (nf * 128, nf))
    ent = meta['ent']
    body = bytearray()
    pos = 2 * len(ent)
    offs = []
    for k in range(nf):
        fdat = d[128 * k:128 * k + 128]
        c = tl_rle_encode(fdat)
        if len(c) < 128 + ((pos + len(body)) & 1):
            offs.append((pos + len(body)) | 0x8000)
            body += c
        else:
            if (pos + len(body)) & 1:
                body.append(0)
            offs.append(pos + len(body))
            body += fdat
    if pos + len(body) > 0x7FFF:
        raise ValueError('Банк кадрів задовгий (зсуви мають уміститися в 32 КБ).')
    tab = b''.join(struct.pack('>H', offs[i]) for i in ent)
    return tab + bytes(body)


class TLFmt(MDGameFmt):
    """Банк кадрів True Lies: адреса — лонги (біт 31 | адреса) в описах об'єктів; можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Банк має починатися з парної адреси.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt & 1:
            return ('Непарна адреса', 'Банк має починатися з парної адреси.')
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, 0x80000000 | target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = tl_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = tl_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  MechWarrior 3050 (SNES, HiROM). 'bmmw': [u16 розмір][тип] + байти прапорців (молодший біт першим,
#  1 — байт як є) і пари байтів b0 b1 посилань; молодший ніббл типу задає їх будову:
#    0 — довжина b0 + 2 (b0 = 0 — кінець), відстань b1 + 1;
#    1 — довжина (b1 >> 4) + 2 (0 — кінець), відстань (b0 | (b1 & 15) << 8) + 1;
#    2 — довжина (b0 | (b1 & 15) << 8) + 2 (0 — кінець), відстань (b1 >> 4) + 1.
#  Копіює MVN (на байт більше, зайвий байт перекриває наступна команда). Блок читається в межах банку
#  64 КБ. Адреси блоків гра бере через номери ресурсів — прямих вказівників не знайдено, тож лише на місці.
# =====================================================================
_MW_SIG = bytes.fromhex('bd0000857ae8e8e220bd0000290f8578e8a908857c')
_MW_PAR = {0: (256, 257, 3), 1: (4096, 17, 3), 2: (16, 4097, 3)}


def mw_decode(r, p, maxo=0x10000):
    try:
        size = r[p] | r[p + 1] << 8
        t = r[p + 2] & 15
        if t > 2 or not size:
            return None
        q = p + 3
        out = bytearray()
        while True:
            f = r[q]
            q += 1
            for _ in range(8):
                if f & 1:
                    out.append(r[q])
                    q += 1
                else:
                    b0, b1 = r[q], r[q + 1]
                    q += 2
                    if t == 0:
                        ln, d = b0, b1 + 1
                    elif t == 1:
                        ln, d = b1 >> 4, (b0 | (b1 & 15) << 8) + 1
                    else:
                        ln, d = b0 | (b1 & 15) << 8, (b1 >> 4) + 1
                    if not ln:
                        return (bytes(out), q - p) if len(out) == size else None
                    if d > len(out):
                        return None
                    s = len(out) - d
                    for i in range(ln + 2):
                        out.append(out[s + i])
                if len(out) > maxo or len(out) > size:
                    return None
                f >>= 1
    except IndexError:
        return None


def mw_encode(data, typ):
    d = bytes(data)
    n = len(d)
    t = typ & 15
    W, M, mn = _MW_PAR[t]
    ML = [0] * n
    MD = [0] * n
    if t == 2:
        for i in range(1, n):
            best = bd = 0
            lim = min(M, n - i)
            for dist in range(1, min(16, i) + 1):
                j = i - dist
                ln = 0
                while ln < lim and d[j + ln] == d[i + ln]:
                    ln += 1
                if ln > best:
                    best, bd = ln, dist
                    if ln == lim:
                        break
            if best >= mn:
                ML[i], MD[i] = best, bd
    else:
        head = {}
        for i in range(n - 2):
            k = d[i:i + 3]
            lst = head.get(k)
            if lst is None:
                head[k] = [i]
                continue
            lim = min(M, n - i)
            best = bd = 0
            for x in range(len(lst) - 1, max(-1, len(lst) - 2049), -1):
                j = lst[x]
                if i - j > W:
                    break
                ln = 3
                while ln < lim and d[j + ln] == d[i + ln]:
                    ln += 1
                if ln > best:
                    best, bd = ln, i - j
                    if ln == lim:
                        break
            ML[i], MD[i] = best, bd
            lst.append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, b = 9 + cost[i + 1], 1
        if ML[i] >= mn:
            if t == 2:
                rng = (ML[i],) if ML[i] > 64 else range(mn, ML[i] + 1)
            else:
                rng = range(mn, ML[i] + 1)
            for ln in rng:
                v = 17 + cost[i + ln]
                if v < c:
                    c, b = v, ln
        cost[i], ch[i] = c, b
    out = bytearray((n & 0xFF, n >> 8, typ))
    fpos = -1
    nb = 8

    def item(bit, payload):
        nonlocal fpos, nb
        if nb == 8:
            fpos = len(out)
            out.append(0)
            nb = 0
        if bit:
            out[fpos] |= 1 << nb
        nb += 1
        out.extend(payload)

    i = 0
    while i < n:
        ln = ch[i]
        if ln == 1:
            item(1, d[i:i + 1])
        else:
            L, D = ln - 2, MD[i] - 1
            if t == 0:
                pl = (L, D)
            elif t == 1:
                pl = (D & 0xFF, L << 4 | D >> 8)
            else:
                pl = (L & 0xFF, D << 4 | L >> 8)
            item(0, bytes(pl))
        i += ln
    item(0, b'\x00\x00')
    return bytes(out)


def mw_scan(rom):
    r = bytes(rom)
    if r.find(_MW_SIG) < 0:
        return []
    out = []
    n = len(r)
    p = 0
    while p < n - 3:
        if r[p + 2] in (0x10, 0x11, 0x12) and (r[p] | r[p + 1] << 8) >= 64:
            x = mw_decode(r, p)
            if x and (p & 0xFFFF) + x[1] <= 0x10000:
                out.append([p, len(x[0]), x[1], 'bmmw', {'typ': r[p + 2]}])
                p += x[1]
                continue
        p += 1
    return out


class MWFmt(Fmt):
    """MechWarrior 3050: лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def pack_for(self, rom, e, data):
        return mw_encode(data, e[4]['typ'])

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Прямих вказівників на ці блоки не знайдено, тож блок можна замінити лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Цей блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за місце оригінального блоку, а '
                    'перенести його не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None



def detect(rom, platform):
    r = bytes(rom)
    if platform == 'md':
        return r.find(_TL_SIG, 0, min(len(r), 0x100000)) >= 0
    if platform == 'snes' and r.find(_MW_SIG) >= 0:
        return True
    return platform == 'snes' and not snes_is_hirom(r) and (_BM_SIG.search(r) is not None or _BM_SIG2.search(r) is not None)


def scan_tables(rom, platform):
    if platform == 'md':
        return tl_scan(rom)
    if platform == 'snes' and bytes(rom).find(_MW_SIG) >= 0:
        return mw_scan(rom)
    return bm_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'bmmw':
        return mw_decode(bytes(rom), e[0])
    if e[3] == 'tlsp':
        return tl_unpack(rom, e)
    return bm_decode_t(rom, e[0]) if e[3] == 'bmlt' else bm_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'bmmw':
        return mw_encode(data, (meta or {}).get('typ', 0x11))
    if kind == 'tlsp':
        return tl_pack(data, meta)
    return bm_encode_t(data) if kind == 'bmlt' else bm_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'bmmw':
        x = mw_decode(bytes(rom), off)
        return (len(x[0]), x[1]) if x else None
    if kind == 'tlsp':
        return None
    x = bm_decode_t(rom, off) if kind == 'bmlt' else bm_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'bmlz': BeamFmt, 'bmlt': BeamFmt, 'tlsp': TLFmt, 'bmmw': MWFmt}
