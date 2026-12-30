# -*- coding: utf-8 -*-
"""Плагін Rozpack. Factor 5: LZ з копіями від початку виводу (Contra: The Alien Wars, Animaniacs, GB;
Super Turrican 2, SNES; Mega Turrican, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Factor 5 (Contra: The Alien Wars, Animaniacs, Super Turrican, Super Turrican 2, Mega Turrican)'
PLATFORMS = ('gb', 'snes', 'md')
ORDER = 85
FORMATS = {'f5lz': 'Factor 5 LZ', 'f5ph': 'Factor 5 LZ «PH» (Super Turrican 2)', 'f5sz': 'Factor 5 LZ (Super Turrican 2)',
           'f5pm': 'Factor 5 LZ «PH» (Mega Turrican)'}


# =====================================================================
#  Ресурс: [u16 заголовок]. Біт 15 = 0 — далі стільки байтів як є; біт 15 = 1 — стиснено,
#  розмір = $FFFF − заголовок. Команди: n < $80 — n+1 байтів як є; n ≥ $80 lo hi — копія
#  $100 − n байтів із виводу, починаючи з позиції hi:lo від його початку (гра копіює прямо з
#  відеопам'яті). Потік може переходити в наступний банк ($8000 → $4000 наступного банку).
#  Таблиця ресурсів: по 3 байти [банк][адреса hi][адреса lo]; гра бере ресурс за номером, а наступні
#  ресурси того самого набору — одразу за кінцем попереднього. Тому блок вставляється лише на місце
#  і завжди рівно тієї самої довжини (стискач доповнює потік, дрібнячи команди).
# =====================================================================
_DEC_SIG = bytes.fromhex('47cb7f201a2a1213cb7c20070b79b020f4')
_TAB = _re.compile(rb'(?:\x87\x80\x6f\x26\x00|\xcb\x21\xcb\x10\x81\x6f\x78\xce\x00\x67)\x01(..)\x09\x3e(.)\xe0(.)\xea\x00[\x20\x21]', _re.S)


def f5_decode(r, p, maxo=0x4000):
    """(дані, кінець, стиснено?) або None. p — файлова адреса заголовка."""
    try:
        hdr = r[p] | r[p + 1] << 8
        q = p + 2
        if not hdr & 0x8000:
            if hdr > maxo:
                return None
            return bytes(r[q:q + hdr]), q + hdr, False
        size = 0xFFFF - hdr
        if not size or size > maxo:
            return None
        out = bytearray()
        while len(out) < size:
            x = r[q]
            q += 1
            if x & 0x80:
                off = r[q] | r[q + 1] << 8
                q += 2
                n = 0x100 - x
                if off >= len(out):
                    return None
                for k in range(n):
                    out.append(out[off + k])
            else:
                out += r[q:q + x + 1]
                q += x + 1
            if len(out) > size:
                return None
        return bytes(out), q, True
    except IndexError:
        return None


def _tokens(d, tries=4096):
    n = len(d)
    # найдовший збіг для кожної позиції (будь-яка позиція раніше; довжина ≤ 128)
    chains = {}
    best = [(0, 0)] * n
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = chains.get(key)
            bl, bo = 0, 0
            if lst:
                lim = min(128, n - i)
                for j in reversed(lst[-tries:]):
                    L = 3
                    while L < lim and d[j + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bo = L, j
                        if L == lim:
                            break
            best[i] = (bl, bo)
            chains.setdefault(key, []).append(i)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    from collections import deque
    dq = deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        while dq and dq[-1][0] >= j + cost[j]:
            dq.pop()
        dq.append((j + cost[j], j))
        while dq[0][1] > i + 128:
            dq.popleft()
        c = dq[0][0] - i + 1
        h = ('L', dq[0][1] - i)
        bl, bo = best[i]
        for L in range(3, bl + 1):
            if cost[i + L] + 3 < c:
                c, h = cost[i + L] + 3, ('C', L, bo)
        cost[i] = c
        how[i] = h
    toks = []
    i = 0
    while i < n:
        h = how[i]
        toks.append(h if h[0] == 'C' else ('L', h[1]))
        i += h[1]
    return toks


def _size(toks):
    return sum(3 if t[0] == 'C' else 1 + t[1] for t in toks)


def _pad(toks, need):
    """Дробимо команди, щоб потік став рівно на need байтів довшим."""
    if need <= 0:
        return toks
    toks = list(toks)
    # 1) копії → байти як є (+L−2), найдовші, що ще влазять
    pos = 0
    out = []
    for t in toks:
        if t[0] == 'C' and need >= t[1] - 2 > 0:
            need -= t[1] - 2
            out.append(('L', t[1], pos))
        else:
            out.append(t + (pos,) if t[0] == 'L' else t)
        pos += t[1]
    toks = out
    # 2) ділимо серії «як є» на частини (+1 за кожен розріз)
    res = []
    for t in toks:
        if t[0] == 'L' and need:
            k = t[1]
            parts = min(k, need + 1)
            need -= parts - 1
            base = k // parts
            sizes = [base] * parts
            sizes[-1] += k - base * parts
            res += [('L', s) for s in sizes]
        else:
            res.append(t[:2] if t[0] == 'L' else t)
    # 2б) байт із початку копії переносимо в попередню серію «як є» (+1)
    if need:
        for i in range(1, len(res)):
            if not need:
                break
            t, pr = res[i], res[i - 1]
            if t[0] == 'C' and t[1] >= 2 and pr[0] == 'L' and pr[1] < 128:
                res[i - 1] = ('L', pr[1] + 1)
                res[i] = ('C', t[1] - 1, t[2] + 1)
                need -= 1
    # 3) ще бракує — ділимо копії навпіл (+3)
    while need >= 3:
        for i, t in enumerate(res):
            if t[0] == 'C' and t[1] >= 2:
                a = t[1] // 2
                res[i:i + 1] = [('C', a, t[2]), ('C', t[1] - a, t[2] + a)]
                need -= 3
                break
        else:
            break
    if need:
        return None
    return res


def _emit(d, toks):
    out = bytearray(struct.pack('<H', 0xFFFF - len(d)))
    i = 0
    for t in toks:
        if t[0] == 'L':
            k = t[1]
            while k:
                m = min(k, 128)
                out.append(m - 1)
                out += d[i:i + m]
                i += m
                k -= m
        else:
            L, o = t[1], t[2]
            out += bytes((0x100 - L, o & 0xFF, o >> 8))
            i += L
    return bytes(out)


def f5_encode(data, room=None):
    d = bytes(data)
    if not 1 <= len(d) <= 0x7FFF:
        raise ValueError('Розмір даних: 1–32767 байтів.')
    toks = _tokens(d)
    blob = _emit(d, toks)
    if room is None or len(blob) == room:
        return blob
    if len(blob) > room:
        return blob                              # ядро скаже, що не поміщається
    p = _pad(toks, room - len(blob))
    if p is None:
        raise ValueError('Не вдається доповнити стиснений потік точно до розміру оригіналу.')
    blob = _emit(d, p)
    if len(blob) != room:
        raise ValueError('Не вдається доповнити стиснений потік точно до розміру оригіналу.')
    return blob


# ---------------------------------------------------------------------
#  Пошук: таблиця ресурсів із коду розпаковувача; від кожного запису йдемо ланцюжком до наступного.
# ---------------------------------------------------------------------
def f5_scan(rom):
    r = bytes(rom)
    if r.find(_DEC_SIG) < 0:
        return []
    m = None
    for mm in _TAB.finditer(r, 0, 0x4000):
        m = mm
        break
    if not m:
        return []
    bk = m.group(2)[0]
    t = bk * 0x4000 + (m.group(1)[0] | m.group(1)[1] << 8) - 0x4000
    nb = len(r) // 0x4000
    starts = set()
    for i in range(256):
        b, hi, lo = r[t + 3 * i:t + 3 * i + 3]
        a = hi << 8 | lo
        if not (0 < b < nb and 0x4000 <= a < 0x8000):
            break
        starts.add(b * 0x4000 + a - 0x4000)
    ss = sorted(starts)
    res = []
    for k, s in enumerate(ss):
        nxt = ss[k + 1] if k + 1 < len(ss) else len(r)
        q = s
        chain = []
        while q < nxt and len(chain) < 64:
            x = f5_decode(r, q)
            if not x or (x[2] and not x[0]):
                break
            chain.append((q, x))
            q = x[1]
        if q != nxt:
            # ланцюжок не дійшов точно до наступного запису: беремо лише перший ресурс
            chain = chain[:1] if chain and chain[0][1][1] <= nxt else []
        for o, (d, e, comp) in chain:
            if comp:
                res.append([o, len(d), e - o, 'f5lz', {'n': len(d), 'room': e - o}])
    res.sort(key=lambda e: e[0])
    return res


class F5Fmt(Fmt):
    """Ресурси йдуть ланцюжком: наступний гра читає одразу за кінцем попереднього, тож новий потік має
    бути рівно тієї самої довжини (стискач доповнює його сам)."""
    WARN_BIGGER = True

    def in_place_err(self, dlg):
        return 'гра читає наступний ресурс одразу за кінцем цього, тож місце й довжина мають лишитися ті самі.'


# =====================================================================
#  Super Turrican 2 (SNES, LoROM): ті самі команди, заголовки: 'PH' + [розмір] ('f5ph') або просто
#  [розмір] ('f5sz'; 0 — далі [розмір] і байти без стиснення). Потік може переходити в наступний банк.
#  Таблиця ресурсів [lo hi][банк − база] (LDA табл,X / STA $20 / LDA табл+2,X / ADC #база / STA $22).
#  Ресурси лежать поспіль (частину гра читає одразу за попереднім), тож заміна — лише на місці й рівно
#  тієї самої довжини (стискач доповнює потік, дрібнячи команди).
#  Super Turrican (SNES): той самий «PH» (розпаковувач $80:DDAC; дані без 'PH' гра копіює як є) —
#  беремо блоки за заголовком 'PH', теж лише на місці.
# =====================================================================
_ST_SIG = _re.compile(rb'\xc2\x20\xa5\x28\xc9\x50\x48\xd0|\xc2\x20\xc9\x50\x48\x86\x5a\xd0\x02\x84\x5a', _re.S)
_ST_TAB = _re.compile(rb'\xbf(..)(.)\x85\x20\xe2\x20\xbf(..)\2\x18\x69(.)\x85\x22', _re.S)


def st_decode(r, o, maxo=0x10000):
    """(дані, довжина блоку, вид) або None."""
    try:
        if r[o] == 0x50 and r[o + 1] == 0x48:
            size = r[o + 2] | r[o + 3] << 8
            q = o + 4
            kind = 'f5ph'
        else:
            size = r[o] | r[o + 1] << 8
            q = o + 2
            kind = 'f5sz'
        if not size or size > maxo:
            return None
        out = bytearray()
        while len(out) < size:
            x = r[q]
            q += 1
            if x & 0x80:
                off = r[q] | r[q + 1] << 8
                q += 2
                if off >= len(out):
                    return None
                for k in range(0x100 - x):
                    out.append(out[off + k])
            else:
                if q + x + 1 > len(r):
                    return None
                out += r[q:q + x + 1]
                q += x + 1
        if len(out) != size:
            return None
        return bytes(out), q - o, kind
    except IndexError:
        return None


def st_encode(data, kind, room=None):
    d = bytes(data)
    if not 1 <= len(d) <= 0xFFFF:
        raise ValueError('Розмір даних: 1–65535 байтів.')
    head = (b'PH' if kind == 'f5ph' else b'') + struct.pack('<H', len(d))

    def emit(toks):
        return head + _emit(d, toks)[2:]
    toks = _tokens(d, 4096)
    blob = emit(toks)
    if room is None or len(blob) >= room:
        return blob
    p = _pad(toks, room - len(blob))
    if p is None or len(emit(p)) != room:
        raise ValueError('Не вдається доповнити стиснений потік точно до розміру оригіналу.')
    return emit(p)


def st_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r) or not _ST_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    found = {}
    # 1) таблиці ресурсів
    for m in _ST_TAB.finditer(b):
        a1 = m.group(1)[0] | m.group(1)[1] << 8
        a2 = m.group(3)[0] | m.group(3)[1] << 8
        if a2 != a1 + 2:
            continue
        base = m.group(4)[0]
        bk = m.group(2)[0]
        if a1 < 0x8000:
            continue
        t = (bk & 0x7F) * 0x8000 + (a1 & 0x7FFF)
        for i in range(512):
            p = t + 3 * i
            if p + 3 > len(b):
                break
            lo = b[p] | b[p + 1] << 8
            bb = (b[p + 2] + base) & 0xFF
            if lo < 0x8000:
                break
            o = (bb & 0x7F) * 0x8000 + (lo & 0x7FFF)
            if o >= len(b):
                break
            if b[o] == 0 and b[o + 1] == 0:
                continue                          # без стиснення
            x = st_decode(b, o)
            if not x:
                break
            found[o] = x
    # 2) блоки з 'PH'
    i = b.find(b'PH')
    while i >= 0:
        if i not in found:
            x = st_decode(b, i)
            if x and len(x[0]) >= 16 and x[1] <= len(x[0]) + len(x[0]) // 64 + 8:
                found[i] = x
        i = b.find(b'PH', i + 1)
    res = []
    end = -1
    for o in sorted(found):
        x = found[o]
        if o < end:
            continue
        res.append([hdr + o, len(x[0]), x[1], x[2], {'room': x[1], 'n': len(x[0])}])
        end = o + x[1]
    return res


class STFmt(Fmt):
    """Super Turrican 2: лише на місці й рівно тієї самої довжини (ресурси лежать поспіль)."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'ресурси лежать поспіль (частину гра читає одразу за попереднім), тож місце й довжина мають лишитися ті самі.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок можна замінити лише на тому ж місці.')
        if len(blob) != e[2]:
            return ('Не та довжина', 'Стиснені дані мають бути рівно %d байтів (зараз %d).' % (e[2], len(blob)))
        return None

    def reprobe(self, app, e):
        x = st_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], x[2], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Mega Turrican (MD): той самий формат «PH» (['PH'][u16 LE розмір] + команди). Адреси блоків —
#  32-бітні (LEA #блок,A0 перед викликом розпаковувача, таблиця вказівників) — блок можна переносити.
# =====================================================================
_MT_SIG = bytes.fromhex('101848806b0812d851c8fffc')


def mt_scan(rom):
    r = bytes(rom)
    if r.find(_MT_SIG) < 0:
        return []
    n = len(r)
    blocks = {}
    i = r.find(b'PH')
    while i >= 0:
        x = st_decode(r, i)
        if x and len(x[0]) >= 16 and x[1] < len(x[0]) + 8:
            blocks[i] = x
        i = r.find(b'PH', i + 1)
    refs = {o: [] for o in blocks}
    for i in range(0, n - 4, 2):
        v = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
        if v in refs:
            refs[v].append(i)
    res = []
    end = -1
    for o in sorted(blocks):
        x = blocks[o]
        if o < end or not refs[o]:
            continue
        res.append([o, len(x[0]), x[1], 'f5pm', {'refs': tuple(refs[o])}])
        end = o + x[1]
    return res


class MTFmt(Fmt):
    """Mega Turrican: адреси блоків — 32-бітні вказівники, блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def pack_for(self, rom, e, data):
        return st_encode(data, 'f5ph')

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = st_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'f5pm', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = st_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'f5pm', entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'md':
        return bytes(rom).find(_MT_SIG) >= 0
    if platform == 'snes':
        return _ST_SIG.search(bytes(rom)) is not None
    return platform == 'gb' and bytes(rom).find(_DEC_SIG) >= 0


def scan_tables(rom, platform):
    if platform == 'md':
        return mt_scan(rom)
    if platform == 'snes':
        return st_scan(rom)
    return f5_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] in ('f5ph', 'f5sz', 'f5pm'):
        x = st_decode(rom, e[0])
        return (x[0], x[1]) if x else None
    r = f5_decode(rom, e[0])
    return (r[0], r[1] - e[0]) if r else None


def pack(data, kind, meta):
    if kind == 'f5pm':
        return st_encode(data, 'f5ph')
    if kind in ('f5ph', 'f5sz'):
        n = meta.get('n') if isinstance(meta, dict) else None
        if n is not None and len(data) != n:
            raise ValueError('Розмір даних має лишитися %d байтів.' % n)
        return st_encode(data, kind, meta.get('room') if isinstance(meta, dict) else None)
    d = bytes(data)
    n = meta.get('n') if isinstance(meta, dict) else None
    if n:
        d = d[:n] + bytes(max(0, n - len(d)))   # розмір задано в заголовку: лишаємо той самий
    return f5_encode(d, meta.get('room') if isinstance(meta, dict) else None)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('f5ph', 'f5sz', 'f5pm'):
        x = st_decode(rom, off)
        return (len(x[0]), x[1]) if x else None
    r = f5_decode(rom, off, max_size)
    return (len(r[0]), r[1] - off) if r and r[2] else None


BEHAVIORS = {'f5lz': F5Fmt, 'f5ph': STFmt, 'f5sz': STFmt, 'f5pm': MTFmt}
