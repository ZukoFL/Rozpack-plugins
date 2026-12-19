# -*- coding: utf-8 -*-
"""Плагін Rozpack. Westwood: LCW / Format80 (Dune: The Battle for Arrakis, Mega Drive; The Lion King, SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Westwood'
PLATFORMS = ('md', 'snes')
ORDER = 65
FORMATS = {'wwlz': 'Westwood LCW', 'wwlzh': 'Westwood LCW (з розміром)', 'wwsn': 'Westwood LCW (SNES)'}


# =====================================================================
#  Westwood LCW (Format80) — Dune: The Battle for Arrakis (Mega Drive). Команди до байта 80:
#  0LLLdddd dddddddd — копія L+3 байт із відстані d назад; 10nnnnnn — n байт як є;
#  11nnnnnn aaaa — копія n+3 байт з абсолютної позиції a (від початку розпакованих даних, LE);
#  FE nnnn v — заповнення; FF nnnn aaaa — довга копія з абсолютної позиції.
# =====================================================================
_WWLZ_SIG = bytes.fromhex('0c0100fe67620c0100ff6716020100' '3f')   # cmpi.b #$FE / #$FF, andi.b #$3F

def wwlz_stream(src, p, max_out=0x20000):
    out = bytearray()
    n = len(src)
    try:
        while True:
            c = src[p]
            p += 1
            if c < 0x80:
                d = ((c & 0xF) << 8) | src[p]
                p += 1
                if d == 0 or d > len(out):
                    return None
                for _ in range((c >> 4) + 3):
                    out.append(out[-d])
            elif c < 0xC0:
                if c == 0x80:
                    break
                k = c & 0x3F
                if p + k > n:
                    return None
                out += src[p:p + k]
                p += k
            elif c == 0xFE:
                k = src[p] | (src[p + 1] << 8)
                out += bytes((src[p + 2],)) * k
                p += 3
            else:
                if c == 0xFF:
                    k = src[p] | (src[p + 1] << 8)
                    a = src[p + 2] | (src[p + 3] << 8)
                    p += 4
                else:
                    k = (c & 0x3F) + 3
                    a = src[p] | (src[p + 1] << 8)
                    p += 2
                if a >= len(out):
                    return None
                for j in range(k):
                    out.append(out[a + j])
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), p

def wwlz_decompress(rom, off, max_out=0x10000):
    r = wwlz_stream(rom, off, max_out)
    return (r[0], r[1] - off) if r else None

def wwlzh_decompress(rom, off, max_out=0x10000):
    """[розмір (слово)][LCW]."""
    if off & 1 or off + 3 > len(rom):
        return None
    s = (rom[off] << 8) | rom[off + 1]
    r = wwlz_stream(rom, off + 2, max_out)
    if not r or len(r[0]) != s:
        return None
    return r[0], r[1] - off

def wwlz_pack(data):
    data = bytes(data)
    n = len(data)
    INF = 1 << 40
    rel_l = [0] * n
    rel_d = [0] * n
    abs_l = [0] * n
    abs_a = [0] * n
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        run[i] = run[i + 1] + 1 if data[i] == data[i + 1] else 1
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                for s in reversed(lst[-192:]):
                    lim = n - i
                    L = 3
                    while L < lim and L < 0xFFFF and data[s + L] == data[i + L]:
                        L += 1
                    if i - s <= 4095 and L > rel_l[i]:
                        rel_l[i], rel_d[i] = min(L, 10), i - s
                    if s <= 0xFFFF and L > abs_l[i]:
                        abs_l[i], abs_a[i] = L, s
                    if L >= 64 and rel_l[i] == 10:
                        break
            else:
                lst = heads[key] = []
            lst.append(i)
            if len(lst) > 1024:
                del lst[:512]
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 1
    for i in range(n - 1, -1, -1):
        b, h = INF, None
        for k in range(1, min(63, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < b:
                b, h = v, ('l', k)
        for L in range(3, rel_l[i] + 1):
            v = 2 + cost[i + L]
            if v < b:
                b, h = v, ('r', L)
        for L in range(3, min(64, abs_l[i]) + 1):
            v = 3 + cost[i + L]
            if v < b:
                b, h = v, ('a', L)
        if abs_l[i] > 64:
            v = 5 + cost[i + abs_l[i]]
            if v < b:
                b, h = v, ('A', abs_l[i])
        if run[i] >= 4:
            L = min(run[i], 0xFFFF)
            v = 4 + cost[i + L]
            if v < b:
                b, h = v, ('f', L)
        cost[i], how[i] = b, h
    out = bytearray()
    i = 0
    while i < n:
        op, L = how[i]
        if op == 'l':
            out.append(0x80 | L)
            out += data[i:i + L]
        elif op == 'r':
            d = rel_d[i]
            out += bytes((((L - 3) << 4) | (d >> 8), d & 0xFF))
        elif op == 'a':
            a = abs_a[i]
            out += bytes((0xC0 | (L - 3), a & 0xFF, a >> 8))
        elif op == 'A':
            a = abs_a[i]
            out += bytes((0xFF, L & 0xFF, L >> 8, a & 0xFF, a >> 8))
        else:
            out += bytes((0xFE, L & 0xFF, L >> 8, data[i]))
        i += L
    out.append(0x80)
    return bytes(out)

def wwlz_compress(data):
    if not data or len(data) > 0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65 535 байт.')
    return wwlz_pack(data)

def wwlzh_compress(data):
    out = len(data).to_bytes(2, 'big') + wwlz_compress(data)
    return out + (b'\x00' if len(out) & 1 else b'')

def wwlz_scan(rom, div=32):
    """Потоки LCW за 24-бітними вказівниками (розмір кратний div — тайли; інакше випадкових збігів забагато)."""
    n = len(rom)
    if n < 8 or rom.find(_WWLZ_SIG, 0, min(n, 0x40000)) < 0:
        return []
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(w & 0xFFFFFF for w in a if 0x200 <= (w & 0xFFFFFF) < n - 4)
    res = []
    loose = []
    for o in sorted(cand):
        if o & 1:
            continue                      # дані гри лежать за парними адресами; непарні збіги — випадкові
        if rom[o] < 0x80:
            hd = wwlzh_decompress(rom, o)
            if hd and len(hd[0]) >= 64 and (not div or len(hd[0]) % div == 0):
                res.append([o, len(hd[0]), hd[1], 'wwlzh', None])
            continue
        r = wwlz_decompress(rom, o)
        if r and len(r[0]) >= 64 and r[1] <= len(r[0]) + len(r[0]) // 63 + 2:   # не довше, ніж дає пакувальник на нестисливих даних
            if not div or len(r[0]) % div == 0:
                res.append([o, len(r[0]), r[1], 'wwlz', None])
            elif len(r[0]) <= r[1] * 40:
                loose.append([o, len(r[0]), r[1], 'wwlz', None])
    # інший розмір (карти рівнів тощо) — лише якщо поруч у таблиці гри є інші такі самі блоки
    if loose:
        valid = {e[0] for e in res} | {e[0] for e in loose}
        for e in loose:
            nb = set()
            for p in find_pointers_md(rom, e[0]):
                for q in range(max(0, p - 0x40), min(n - 4, p + 0x44), 2):
                    if q != p:
                        v = int.from_bytes(rom[q:q + 4], 'big') & 0xFFFFFF
                        if v in valid and v != e[0]:
                            nb.add(v)
            if len(nb) >= 2:
                res.append(e)
        res.sort(key=lambda e: e[0])
    return res


# =====================================================================
#  SNES (The Lion King): той самий LCW, розпаковувач у WRAM (JSL $C1CCFE; параметри: $0A–$0C — куди,
#  $0D–$0F — звідки). Вказівники на блоки:
#    код  LDA #lo16 / STA $0D / LDX #bank / STX $0F                       ('A')
#    код  LDA #lo16 / STA $0D / LDA #(hi,bank) / STA $0E                   ('B')
#    поля записів рівнів ([$DF],Y): 3-байтові адреси; таблицю записів і номери полів бере код гри ('s')
#  Джерело читається в межах одного банку 64 КБ (лічильник 16-бітний).
# =====================================================================
_WWS_SIG = bytes.fromhex('a9808f114300a50f8f144300a50c48ab')
_WWS_A = _re.compile(rb'\xa9(..)\x85\x0d\xa2(.)\x86\x0f', _re.S)
_WWS_B = _re.compile(rb'\xa9(.)(.)\x85\x0d\xa9\2(.)\x85\x0e', _re.S)
_WWS_TAB = _re.compile(rb'\xbf(..)([\xc0-\xff])\x85\xdf\xbf(..)\2\x85\xe1', _re.S)
_WWS_REC1 = _re.compile(rb'\xa9(.)(.)\x85\xdf\xa9\2([\xc0-\xff])\x85\xe0', _re.S)
_WWS_REC2 = _re.compile(rb'\xa9(..)\x85\xdf\xa2([\xc0-\xff])\x86\xe1', _re.S)
_WWS_FLD1 = _re.compile(rb'\xa0(.)\x00?\xb7\xdf\x85\x0d', _re.S)
_WWS_FLD2 = _re.compile(rb'\xa0(.)\x00\xb7\xdf', _re.S)


def _wws_off(hdr, n, bank, lo16):
    if bank >= 0xC0 or 0x40 <= bank < 0x7E:
        o = hdr + ((bank & 0x3F) << 16) + lo16
        if o < n:
            return o
    return None


def wws_refs(rom):
    """{зсув блоку: [(позиція, вид)]} або None, якщо розпаковувача немає."""
    hdr = snes_copier_header(rom)
    n = len(rom)
    lim = min(n, hdr + 0x40000)
    if rom.find(_WWS_SIG, hdr, lim) < 0:
        return None
    refs = {}
    def add(o, p, k):
        if o is not None:
            refs.setdefault(o, []).append((p, k))
    for m in _WWS_A.finditer(rom, hdr, lim):
        add(_wws_off(hdr, n, m.group(2)[0], int.from_bytes(m.group(1), 'little')), m.start() + 1, 'A')
    for m in _WWS_B.finditer(rom, hdr, lim):
        add(_wws_off(hdr, n, m.group(3)[0], m.group(1)[0] | (m.group(2)[0] << 8)), m.start() + 1, 'B')
    # записи рівнів: які поля містять адресу для розпаковувача
    flds = {m.group(1)[0] for m in _WWS_FLD1.finditer(rom, hdr, lim)}
    for m in _WWS_FLD2.finditer(rom, hdr, lim):
        if rom.find(b'\x85\x0e\x88\xb7\xdf\x85\x0d', m.end(), m.end() + 24) >= 0 and m.group(1)[0]:
            flds.add(m.group(1)[0] - 1)
    recs = set()
    for m in _WWS_TAB.finditer(rom, hdr, lim):
        a = int.from_bytes(m.group(1), 'little')
        if int.from_bytes(m.group(3), 'little') != a + 2:
            continue
        t = _wws_off(hdr, n, m.group(2)[0], a)
        if t is None:
            continue
        first = n
        k = 0
        while k < 256 and t + 3 * k + 3 <= min(n, first):
            e = t + 3 * k
            r = _wws_off(hdr, n, rom[e + 2], rom[e] | (rom[e + 1] << 8)) if rom[e + 2] >= 0xC0 else None
            if r is None:
                break
            recs.add(r)
            if r > t:
                first = min(first, r)
            k += 1
    for m in _WWS_REC1.finditer(rom, hdr, lim):
        recs.add(_wws_off(hdr, n, m.group(3)[0], m.group(1)[0] | (m.group(2)[0] << 8)))
    for m in _WWS_REC2.finditer(rom, hdr, lim):
        recs.add(_wws_off(hdr, n, m.group(2)[0], int.from_bytes(m.group(1), 'little')))
    recs.discard(None)
    for r in recs:
        for f in flds:
            p = r + f
            if p + 3 <= n and rom[p + 2] >= 0xC0:
                add(_wws_off(hdr, n, rom[p + 2], rom[p] | (rom[p + 1] << 8)), p, 's')
    return refs


def wws_decompress(rom, off, max_out=0x10000):
    r = wwlz_stream(rom, off, max_out)
    if not r or (off ^ (r[1] - 1)) >> 16:          # джерело не перетинає межу банку 64 КБ
        return None
    return r[0], r[1] - off


def wws_scan(rom):
    refs = wws_refs(rom)
    if not refs:
        return []
    hdr = snes_copier_header(rom)
    res = []
    for o in sorted(refs):
        if (o - hdr) & 0xFFFF == 0xFFFF:
            continue
        r = wws_decompress(rom, o)
        if not r or len(r[0]) < 16 or r[1] > len(r[0]) + len(r[0]) // 63 + 2:
            continue
        res.append([o, len(r[0]), r[1], 'wwsn', tuple(sorted(set(refs[o])))])
    out = []
    end = -1
    for e in res:                                    # перекриття — випадковий збіг, лишаємо перший
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


class WestwoodSnesFmt(Fmt):
    """The Lion King (SNES): вказівники знайдено під час сканування (мета-дані блока)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(r[0] for r in self._refs(e))

    def bank_size(self, dlg):
        return 0x10000                 # 16-бітний лічильник джерела: блок не може перетнути межу банку

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        t = target - snes_copier_header(app.rom)
        n = 0
        for p, k in self._refs(entry):
            if p not in ptrs:
                continue
            if k == 's':
                b = app.rom[p + 2] & 0xC0
                app.rom[p:p + 3] = bytes((t & 0xFF, (t >> 8) & 0xFF, b | (t >> 16)))
            elif k == 'A':
                b = app.rom[p + 5] & 0xC0
                app.rom[p], app.rom[p + 1], app.rom[p + 5] = t & 0xFF, (t >> 8) & 0xFF, b | (t >> 16)
            else:
                b = app.rom[p + 6] & 0xC0
                app.rom[p], app.rom[p + 1], app.rom[p + 5], app.rom[p + 6] = \
                    t & 0xFF, (t >> 8) & 0xFF, (t >> 8) & 0xFF, b | (t >> 16)
            n += 1
        return n

    def reprobe(self, app, e):
        r = wws_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'wwsn', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = wws_decompress(app.rom, target)
        return [[target, len(r[0]), r[1], 'wwsn', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'snes':
        hdr = snes_copier_header(rom)
        return rom.find(_WWS_SIG, hdr, min(len(rom), hdr + 0x40000)) >= 0
    return True


def scan_tables(rom, platform):
    return []


def scan_full(rom, platform, opt):
    if platform == 'snes':
        return wws_scan(rom)
    if platform != 'md':
        return []
    return wwlz_scan(rom, opt['divisor'] if opt['divisible'] else 0)


def unpack(rom, e):
    if e[3] == 'wwsn':
        return wws_decompress(rom, e[0])
    return wwlz_decompress(rom, e[0]) if e[3] == 'wwlz' else wwlzh_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'wwsn':
        return wwlz_compress(data)
    return wwlz_compress(data) if kind == 'wwlz' else wwlzh_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'wwsn':
        r = wws_decompress(rom, off, max_size)
        return (len(r[0]), r[1]) if r else None
    r = (wwlz_decompress if kind == 'wwlz' else wwlzh_decompress)(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'wwlz': MDGameBigFmt, 'wwlzh': MDGameBigFmt, 'wwsn': WestwoodSnesFmt}
