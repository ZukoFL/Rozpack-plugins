# -*- coding: utf-8 -*-
"""Плагін Rozpack. Square: Square LZ (Chrono Trigger), Square LZSS (Final Fantasy III/VI, Final Fantasy V),
LZ і тайловий кодек Front Mission, LZ Secret of Mana, графіка Trials of Mana, ресурси Front Mission: Gun Hazard; Final Fantasy Legend III (Game Boy).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Square'
PLATFORMS = ('snes', 'gb')
ORDER = 35
FORMATS = {'ct': 'Square LZ', 'ff6': 'Square LZSS (FF6)', 'smrpg': 'Square (Super Mario RPG)', 'ff5': 'Square LZSS (FF5)',
           'fmlz': 'Square LZ (Front Mission)', 'fmtl': 'Square тайли (Front Mission)',
           'somlz': 'Square LZ (Secret of Mana)', 'f3z': 'Square: заповнювач + маска (Final Fantasy Legend III)',
           'tomgs': 'Square: набори графіки (Trials of Mana)', 'tsp': 'Square: нулі + XOR (Trials of Mana)',
           'ghz': 'Gun Hazard: ресурси (RLE, маски, LZSS, LZ)'}


# ---- Square LZ (Chrono Trigger)
def ct_decompress(rom, off, max_out=0x10000, hdr=0):
    """Square LZ (Chrono Trigger, C3:0557). Повертає (дані, стиснений_розмір) або None.
    u16 = зсув кінцевого байта; групи по 8 елементів (керуючий байт, біт 1 = копія);
    кінцевий байт: біти 6-7 = режим (0: 12-біт відстань, довжина 3..18; інакше 11/3..34),
    біти 0-5 = кількість елементів у наступній групі (продовження) або 0 = кінець."""
    n_rom = len(rom)
    if off < hdr or off + 3 > n_rom:
        return None
    bank = (off - hdr) >> 16
    end = off + 2 + (rom[off] | (rom[off + 1] << 8))
    if end >= n_rom or (end - hdr) >> 16 != bank:
        return None
    if rom[end] & 0xC0:
        mask, sh = 0x7FF, 3
    else:
        mask, sh = 0xFFF, 4
    out = bytearray()
    x = off + 2
    n = 8
    while True:
        if x == end:
            t = rom[x] & 0x3F
            if t == 0:
                return bytes(out), x + 1 - off
            if x + 3 > n_rom:
                return None
            n = t
            end = off - ((off - hdr) & 0xFFFF) + (((off - hdr) + (rom[x + 1] | (rom[x + 2] << 8))) & 0xFFFF)
            x += 3
            if end < x or end >= n_rom:
                return None
            continue
        if x > end:
            return None
        c = rom[x]
        if c == 0:
            out += rom[x + 1:x + 9]
            x += 9
        else:
            x += 1
            k = n
            while True:
                if c & 1:
                    if x + 2 > n_rom:
                        return None
                    d = (rom[x] | (rom[x + 1] << 8)) & mask
                    ln = (rom[x + 1] >> sh) + 3
                    if d == 0 or d > len(out):
                        return None
                    s = len(out) - d
                    if d >= ln:
                        out += out[s:s + ln]
                    else:
                        for i in range(ln):
                            out.append(out[s + i])
                    x += 2
                else:
                    if x >= n_rom:
                        return None
                    out.append(rom[x])
                    x += 1
                c >>= 1
                k -= 1
                if k == 0 or x > end:
                    break
        n = 8
        if len(out) > max_out or x > end:
            return None

def _ct_items(data, mode):
    maxd, maxl = (0x7FF, 34) if mode else (0xFFF, 18)
    n = len(data)
    items = []
    head = {}
    prev = [0] * n
    i = 0

    def ins(j):
        if j + 3 <= n:
            k = data[j:j + 3]
            prev[j] = head.get(k, -1)
            head[k] = j
    while i < n:
        bl, bd = 0, 0
        if i + 3 <= n:
            j = head.get(data[i:i + 3], -1)
            lim = min(maxl, n - i)
            tries = 0
            while j >= 0 and i - j <= maxd and tries < 256:
                l = 3
                while l < lim and data[j + l] == data[i + l]:
                    l += 1
                if l > bl:
                    bl, bd = l, i - j
                    if l == lim:
                        break
                j = prev[j]
                tries += 1
        if bl >= 3:
            items.append((bd, bl))
            for j in range(i, i + bl):
                ins(j)
            i += bl
        else:
            items.append(data[i])
            ins(i)
            i += 1
    return items

def _ct_pack(items, mode):
    sh = 3 if mode else 4
    body = bytearray()
    full = len(items) // 8 * 8

    def group(gi):
        c = 0
        g = bytearray()
        for b, it in enumerate(gi):
            if isinstance(it, tuple):
                c |= 1 << b
                d, l = it
                w = d | ((l - 3) << (8 + sh))
                g += bytes((w & 0xFF, w >> 8))
            else:
                g.append(it)
        if len(gi) < 8 and c == 0:
            c = 0x80          # нульовий байт гра читає як 8 літералів
        return bytes((c,)) + g
    for i in range(0, full, 8):
        body += group(items[i:i + 8])
    m = 0x40 if mode else 0
    rest = items[full:]
    if not rest:
        out = bytearray(len(body).to_bytes(2, 'little')) + body + bytes((m,))
    else:
        tail = group(rest)
        out = bytearray(len(body).to_bytes(2, 'little')) + body
        fin = len(out) + 3 + len(tail)
        out += bytes((m | len(rest), fin & 0xFF, fin >> 8)) + tail + bytes((m,))
    return bytes(out)

def ct_compress(data):
    best = None
    for mode in (0, 1):
        b = _ct_pack(_ct_items(data, mode), mode)
        if best is None or len(b) < len(best):
            best = b
    return best

CT_MIN_OUT = 16

def ct_scan(rom):
    """Блоки Square LZ: перевіряємо кожен зсув; беремо лише ті, що стоять у ланцюжку
    (кінець одного блока — початок іншого): у грі вони лежать суцільно."""
    hdr = snes_copier_header(rom)
    n = len(rom)
    cand = {}
    for o in range(hdr, n - 3):
        e = o + 2 + (rom[o] | (rom[o + 1] << 8))
        if e - o < 6 or e >= n or (e - hdr) >> 16 != (o - hdr) >> 16:
            continue
        r = ct_decompress(rom, o, hdr=hdr)
        if r and len(r[0]) >= CT_MIN_OUT and r[1] <= len(r[0]) + 1024:   # пакувальник так не роздуває
            cand[o] = (len(r[0]), r[1])
    ends = {o + c for o, (u, c) in cand.items()}
    good = {o for o, (u, c) in cand.items() if o in ends or o + c in cand}
    if len(good) < 8:
        return []
    if sum(1 for o in good if cand[o][1] < cand[o][0]) * 2 < len(good):
        return []                         # здебільшого «стиснення» довше за дані — це не Square LZ
    # окремі блоки (напр. перенесені Rozpack) — якщо на них вказує таблиця гри
    for o in set(cand) - good:
        if ct_block_refs(rom, o, cand):
            good.add(o)
    good = sorted(good)
    res = []
    last = 0
    for o in good:
        if o >= last:
            u, c = cand[o]
            res.append([o, u, c, 'ct', None])
            last = o + c
    return res

def ct_block_refs(rom, off, offs):
    """Вказівники на блок Square LZ: [(позиція, 3|2)].
    3 — 24-бітна адреса в таблиці (сусідній запис теж вказує на блок);
    2 — 16-бітна таблиця в тому ж банку, що й блок (щонайменше 3 записи поспіль)."""
    hdr = snes_copier_header(rom)
    hi = snes_is_hirom(rom)
    offs = set(offs)
    n = len(rom)
    bsz = 0x10000 if hi else 0x8000

    def t3(p):
        if p < 0 or p + 3 > n:
            return None
        o = lorom_to_off(rom[p] | (rom[p + 1] << 8) | (rom[p + 2] << 16), hdr, hi)
        return o if o in offs else None

    def t2(p):
        if p < hdr or p + 2 > n:
            return None
        a = rom[p] | (rom[p + 1] << 8)
        if not hi:
            if a < 0x8000:
                return None
            a -= 0x8000
        o = p - (p - hdr) % bsz + a
        return o if o in offs else None
    res = []
    for p in find_pointers_snes(rom, off):
        if t3(p - 3) is not None or t3(p + 3) is not None:
            res.append((p, 3))
    a = off - hdr
    lo = off - a % bsz
    v = (a % bsz) + (0 if hi else 0x8000)
    pat = bytes((v & 0xFF, v >> 8))
    i = rom.find(pat, lo, lo + bsz)
    got = {q for q, _k in res}
    while i >= 0:
        if i not in got:
            for st in (i - 4, i - 2, i):
                vals = [t2(q) for q in (st, st + 2, st + 4)]
                if None not in vals and len(set(vals)) == 3:
                    res.append((i, 2))
                    break
        i = rom.find(pat, i + 1, lo + bsz)
    return sorted(res)

class SquareCTFmt(Fmt):
    """Square LZ (Chrono Trigger): блок у межах банку; 16-бітні таблиці — лише в тому самому банку."""
    SNES_POINTERS = True

    def bank_size(self, dlg):
        return 0x10000 if snes_is_hirom(dlg.app.rom) else 0x8000

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        return [p for p, _k in ct_block_refs(app.rom, e[0], [x[0] for x in app.entries if entry_fmt(x) == 'ct'])]

    def _local_refs(self, dlg):
        if not hasattr(dlg, '_ct_loc'):
            app = dlg.app
            dlg._ct_loc = any(k == 2 for _p, k in ct_block_refs(app.rom, dlg.entry[0], [x[0] for x in app.entries if entry_fmt(x) == 'ct']))
        return dlg._ct_loc

    def target_problem(self, dlg, tgt):
        hdr = snes_copier_header(dlg.app.rom)
        bs = dlg.bank_size()
        if tgt != dlg.entry[0] and self._local_refs(dlg) and (tgt - hdr) // bs != (dlg.entry[0] - hdr) // bs:
            return ('На блок вказує 16-бітна таблиця (банк задано в коді гри): за межами банку %s її не переписати — '
                    'гра й далі читатиме старий блок. Шукайте місце в тому ж банку.' % hx((dlg.entry[0] - hdr) // bs * bs), True)
        return None

    def repoint(self, app, entry, target, ptrs):
        off = entry[0]
        rp = 0
        hdr_, hi_ = snes_copier_header(app.rom), snes_is_hirom(app.rom)
        bsz = 0x10000 if hi_ else 0x8000
        kinds = dict(ct_block_refs(app.rom, off, [x[0] for x in app.entries if entry_fmt(x) == 'ct']))
        for p in ptrs:
            if kinds.get(p, 3) == 2:
                # 16-бітна таблиця: банк задано в коді гри — лише в межах того ж банку
                if (target - hdr_) // bsz != (p - hdr_) // bsz:
                    continue
                a = (target - hdr_) % bsz + (0 if hi_ else 0x8000)
                app.rom[p], app.rom[p + 1] = a & 0xFF, a >> 8
            else:
                fast = bool(app.rom[p + 2] & 0x80)
                app.rom[p:p + 3] = off_to_lorom(target, hdr_, fast, hi_).to_bytes(3, 'little')
            rp += 1
        return rp

    def reprobe(self, app, e):
        r = ct_decompress(app.rom, e[0], hdr=snes_copier_header(app.rom))
        return [e[0], len(r[0]), r[1], 'ct', None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        def one(o_):
            r = ct_decompress(app.rom, o_, hdr=snes_copier_header(app.rom))
            return [o_, len(r[0]), r[1], 'ct', None] if r else None
        return reprobe_olds(entry, target, end, one)


# =====================================================================
#  Square LZSS (Final Fantasy III US / VI, розпаковувач C2/FF6D)
#  [u16 повний розмір разом із цим словом] + групи: байт прапорців (молодший біт першим, 1 — байт як є),
#  посилання — слово: біти 0–10 — позиція в кільці 2 КБ (запис починається з 7DE, спершу там нулі),
#  біти 11–15 — довжина − 3.
#
#  Вказівники (усе знаходиться без прив'язки до адрес конкретної версії):
#   * таблиці зсувів (2 або 3 байти) від бази: сусідні записи відрізняються рівно на розмір блока —
#     за трійкою таких різниць база знаходиться однозначно; 2-байтові — лише в межах 64 КБ від бази;
#   * таблиці абсолютних адрес HiROM (C0–FF);
#   * код: LDX/LDY #адреса / STX/STY $F3 / LDA #банк / STA $F5 (або $D2/$D4 — розпаковувач карти світу)
#     і LDY #адреса / LDA #банк / JSR на обгортку, що викликає розпаковувач.
# =====================================================================
# три копії розпаковувача (C0 — карти, C2, EE — карта світу): PHB [PHD / LDX #0 / PHX / PLD] REP #$20 / LDA [dp] …
_FF6_SIG = _re.compile(rb'\x8b(?:\x0b\xa2..\xda\x2b)?\xc2\x20\xa7(.)\x85.\xa5.\x8f\x81\x21\x00', _re.S)


def ff6_decode(rom, off, max_out=0x10000):
    n = len(rom)
    if off < 0 or off + 3 > n:
        return None
    size = rom[off] | (rom[off + 1] << 8)
    if size < 3 or off + size > n:
        return None
    ring = bytearray(0x800)
    rp = 0x7DE
    out = bytearray()
    y = off + 2
    end = off + size
    while y < end:
        f = rom[y]
        y += 1
        for _ in range(8):
            if y >= end:
                break
            if f & 1:
                b = rom[y]
                y += 1
                out.append(b)
                ring[rp] = b
                rp = (rp + 1) & 0x7FF
            else:
                if y + 2 > end:
                    return None
                w = rom[y] | (rom[y + 1] << 8)
                y += 2
                sp = w & 0x7FF
                for _ in range((w >> 11) + 3):
                    b = ring[sp]
                    sp = (sp + 1) & 0x7FF
                    out.append(b)
                    ring[rp] = b
                    rp = (rp + 1) & 0x7FF
            f >>= 1
        if len(out) > max_out:
            return None
    return bytes(out), size


def ff6_encode(data, pre=2048, ff5=False):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    Z = bytes(pre) + data           # кільце спершу заповнене нулями (у FF5 — лише позиції до 7DE)
    base = pre
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    heads = {}
    prev = {}
    dmax, depth = (2048, 1024) if ff5 else (2047, 96)
    run = ends = None
    if ff5:
        LZ = len(Z)
        run = [1] * (LZ + 1)                    # довжина серії однакових байтів від позиції
        for q in range(LZ - 2, -1, -1):
            if Z[q] == Z[q + 1]:
                run[q] = run[q + 1] + 1
        ends = {}                               # (байт серії, байт після) → [(кінець, довжина)]
        q = 0
        while q < LZ:
            ln = run[q]
            ends.setdefault((Z[q], Z[q + ln] if q + ln < LZ else -1), []).append((q + ln, ln))
            q += ln
    for j in range(max(0, base - 2047), base):
        k = Z[j:j + 3]
        prev[j] = heads.get(k, -1)
        heads[k] = j
    for i in range(n):
        zi = base + i
        c0 = cost[i]
        if c0 + 9 < cost[i + 1]:
            cost[i + 1] = c0 + 9
            how[i + 1] = (0, 0)
        if i + 3 <= n:
            j = heads.get(Z[zi:zi + 3], -1)
            best = bj = steps = 0
            lim = min(34, n - i)
            while j >= 0 and zi - j <= dmax and steps < depth:
                m = 3
                while m < lim and Z[j + m] == Z[zi + m]:
                    m += 1
                if m > best:
                    best, bj = m, j
                    if m == lim:
                        break
                j = prev.get(j, -1)
                steps += 1
            if ff5 and best < lim and run[zi] >= 3:
                # усередині серії однакових байтів: шукаємо раніші серії, що закінчуються тим самим байтом
                rr = run[zi]
                key = (Z[zi], Z[zi + rr] if zi + rr < len(Z) else -1)
                for e_, ln in reversed(ends.get(key, ())):
                    if ln < rr:
                        continue
                    j = e_ - rr
                    if zi - j > dmax:
                        break
                    if j >= zi:
                        continue
                    m = 0
                    while m < lim and Z[j + m] == Z[zi + m]:
                        m += 1
                    if m > best:
                        best, bj = m, j
                        if m == lim:
                            break
            for L in range(3, best + 1):
                if c0 + 17 < cost[i + L]:
                    cost[i + L] = c0 + 17
                    how[i + L] = (L, bj)
        k = Z[zi:zi + 3]
        prev[zi] = heads.get(k, -1)
        heads[k] = zi
    toks = []
    i = n
    while i > 0:
        L, j = how[i]
        if L:
            toks.append((L, j))
            i -= L
        else:
            toks.append((0, data[i - 1]))
            i -= 1
    toks.reverse()
    out = bytearray(2)
    for g in range(0, len(toks), 8):
        f = 0
        body = bytearray()
        for b, (L, v) in enumerate(toks[g:g + 8]):
            if not L:
                f |= 1 << b
                body.append(v)
            else:
                sp = (0x7DE + v - base) & 0x7FF
                if ff5:                         # FF5: позиція = байт + 3 старші біти другого, довжина — 5 молодших
                    body += bytes((sp & 0xFF, (sp >> 8) << 5 | (L - 3)))
                else:
                    w = sp | ((L - 3) << 11)
                    body += bytes((w & 0xFF, w >> 8))
        out.append(f)
        out += body
    if len(out) > 0xFFFF:
        raise ValueError('Стиснені дані довші за 65535 байтів.')
    out[0], out[1] = len(out) & 0xFF, len(out) >> 8
    return bytes(out)


# =====================================================================
#  Final Fantasy V (SNES, розпаковувач C3/0002): LZSS, схоже на FF6 (кільце 2 КБ, запис з 7DE), але
#  посилання — 2 байти: позиція = перший байт + 3 старші біти другого × 256, довжина = 5 молодших біт
#  другого + 3; слово на початку — розмір РОЗПАКОВАНИХ даних. Кільце обнулене лише до 7DE.
#  Адреси: таблиці 16-бітних зсувів (LDA таблиця,X / CLC / ADC #таблиця / STA $04F0 … LDA #банк /
#  STA $04F2) і таблиці 16-бітних адрес, де банк збільшується, коли адреса зменшилась
#  (LDA таблиця,X / STA $04F0). Кількість записів — перший зсув / 2. Лише заміна на місці.
# =====================================================================
_FF5_SIG = _re.compile(rb'\xa2\xde\x07\x86(.)\xa6.\x8a\xa8\x9d\xff\xf7\xe8\xe8\xe4\1\xd0\xf7', _re.S)


def ff5_decode(rom, off, max_out=0x10000):
    n = len(rom)
    if off < 0 or off + 3 > n:
        return None
    size = rom[off] | (rom[off + 1] << 8)
    if not 0 < size <= max_out:
        return None
    ring = bytearray(0x800)
    rp = 0x7DE
    out = bytearray()
    y = off + 2
    try:
        while True:
            f = rom[y]
            y += 1
            for _ in range(8):
                if f & 1:
                    b = rom[y]
                    y += 1
                    out.append(b)
                    if len(out) == size:
                        return bytes(out), y - off
                    ring[rp] = b
                    rp = (rp + 1) & 0x7FF
                else:
                    lo, hi = rom[y], rom[y + 1]
                    y += 2
                    sp = lo | (hi >> 5) << 8
                    for _k in range((hi & 0x1F) + 3):
                        b = ring[sp]
                        sp = (sp + 1) & 0x7FF
                        out.append(b)
                        if len(out) == size:
                            return bytes(out), y - off
                        ring[rp] = b
                        rp = (rp + 1) & 0x7FF
                f >>= 1
    except IndexError:
        return None


def ff5_encode(data):
    data = bytes(data)
    if len(data) > 0xFFFF:
        raise ValueError('Розмір даних — не більше 65535 байтів.')
    b = bytearray(ff6_encode(data, 0x7DE, True))
    b[0], b[1] = len(data) & 0xFF, len(data) >> 8
    return bytes(b)


def ff5_scan(rom):
    r = bytes(rom)
    if not snes_is_hirom(r) or not _FF5_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    n = len(r)
    nb = (n - hdr) // 0x10000
    found = {}

    def add(bk, a):
        if not 0 <= bk < nb:
            return False
        o = hdr + bk * 0x10000 + a
        if o in found:
            return True
        x = ff5_decode(r, o)
        if not x or len(x[0]) < 16 or (o - hdr + x[1] - 1) >> 16 != bk or x[1] > len(x[0]) + len(x[0]) // 8 + 8:
            return False
        found[o] = x
        return True
    for m in _re.finditer(rb'\xbf(..)([\xc0-\xff])', r, _re.S):
        tail = r[m.end():m.end() + 12]
        k = tail.find(b'\x8d\xf0\x04')
        if k < 0:
            continue
        t = int.from_bytes(m.group(1), 'little')
        bk = m.group(2)[0] & 0x3F
        T = hdr + bk * 0x10000 + t
        if T + 2 > n:
            continue
        first = r[T] | r[T + 1] << 8
        rel = tail[:k] == b'\x18\x69' + m.group(1)
        if not rel:                             # перший запис має вказувати одразу за таблицю
            if first < t or (first - t) & 1:
                continue
            first -= t
        cnt = min(first // 2, 2048)
        if rel:                                 # зсуви від початку таблиці
            for i in range(cnt):
                w = r[T + 2 * i] | r[T + 2 * i + 1] << 8
                if t + w < 0x10000:
                    add(bk, t + w)
        else:                                   # адреси; банк росте, коли адреса зменшується
            b = bk
            prev = -1
            for i in range(cnt):
                w = r[T + 2 * i] | r[T + 2 * i + 1] << 8
                if w < prev:
                    b += 1
                prev = w
                add(b, w)
    res = []
    end = 0
    for o in sorted(found):
        if o < end:
            continue
        d, c = found[o]
        res.append([o, len(d), c, 'ff5', None])
        end = o + c
    return res


class SquareFF5Fmt(Fmt):
    """FF5: адреси — 16-бітні таблиці (зсуви від таблиці чи адреси в банку): лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу блоку записано в 16-бітних таблицях гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в 16-бітних таблицях гри: блок можна замінити '
                    'лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = ff5_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'ff5', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def ff6_decoders(rom):
    """Зсуви копій розпаковувача (від PHB, без заголовка копіювальника)."""
    if not snes_is_hirom(rom):
        return []
    hdr = snes_copier_header(rom)
    return [m.start() - hdr for m in _FF6_SIG.finditer(rom, hdr)]


def ff6_decoder(rom):
    d = ff6_decoders(rom)
    return d[0] if d else None


def ff6_scan(rom):
    """[(блок, [(позиція, ширина|'c', база|позиція банку)])]."""
    decs = ff6_decoders(rom)
    if not decs:
        return []
    hdr = snes_copier_header(rom)
    n = len(rom)
    body = rom[hdr:]
    nb = len(body)
    W0 = array('H', body[:nb & ~1])
    W1 = array('H', body[1:1 + ((nb - 1) & ~1)])

    # довжина серії FF від кожної позиції: після вставки меншого блока Rozpack заповнює залишок FF,
    # тож «наступний блок» — перший байт після блока й заповнення
    ffr = array('I', bytes(4 * (nb + 1)))
    for m_ in _re.finditer(rb'\xff+', body):
        a_, b_ = m_.span()
        for q in range(a_, b_):
            ffr[q] = b_ - q

    def sz(p):
        if p < 0 or p >= nb - 1:
            return 0
        s_ = W1[p >> 1] if p & 1 else W0[p >> 1]
        return s_ + ffr[p + s_] if p + s_ <= nb else s_

    def sz0(p):
        if p < 0 or p >= nb - 1:
            return 0
        return W1[p >> 1] if p & 1 else W0[p >> 1]
    trip = {}
    for p in range(nb - 1):                 # ядро таблиці — три блоки точно впритул
        s1 = sz0(p)
        if 4 <= s1 < 0x4000:
            s2 = sz0(p + s1)
            if 4 <= s2 < 0x4000:
                s3 = sz0(p + s1 + s2)
                if 4 <= s3 < 0x4000:
                    trip.setdefault((s1, s2, s3), []).append(p)
    cache = {}

    def sane(o):
        if o not in cache:
            x = ff6_decode(body, o) if 0 <= o < nb else None
            cache[o] = (len(x[0]), x[1]) if x and len(x[0]) >= 16 and x[1] <= len(x[0]) + len(x[0]) // 8 + 3 else None
        return cache[o]
    found = {}
    weak = {}
    for w in (2, 3):
        for ph in range(w):
            V = (W0 if ph == 0 else W1) if w == 2 else [int.from_bytes(body[t:t + 3], 'little') for t in range(ph, nb - 2, 3)]
            m = len(V)
            k = 0
            while k + 3 < m:
                c = trip.get((V[k + 1] - V[k], V[k + 2] - V[k + 1], V[k + 3] - V[k + 2]))
                if not c:
                    k += 1
                    continue
                best = None
                for p in c[:50]:
                    B = p - V[k]
                    i = k
                    while i > 0 and V[i] > V[i - 1] and V[i] - V[i - 1] == sz(B + V[i - 1]):
                        i -= 1
                    j = k + 3
                    while j + 1 < m and V[j + 1] > V[j] and V[j + 1] - V[j] == sz(B + V[j]):
                        j += 1
                    if best is None or j - i + 1 > best[0]:
                        best = (j - i + 1, B, i, j)
                cnt, B, i, j = best
                tp = ph + i * w

                def loose(x):          # запис поза ланцюжком (блок змінено чи перенесено): лише правдоподібний блок
                    t_ = B + V[x]
                    if not 0 <= t_ < nb or (w == 3 and B != -0xC00000 and V[x] >= 0x400000):
                        return False
                    z_ = sane(t_)
                    return bool(z_) and not z_[0] & 15
                if cnt >= 5:
                    while i > 0 and (V[i - 1] == V[i] or loose(i - 1)):
                        i -= 1
                    while j + 1 < m and (V[j + 1] == V[j] or loose(j + 1)):
                        j += 1
                absol = w == 3 and B == -0xC00000
                strong = absol or cnt >= 8 or not B & 0xFFFF or 0 <= B - (tp + cnt * w) <= 16
                good = [x for x in range(i, j + 1) if sane(B + V[x])]
                if cnt >= 5 and strong and len(good) >= 0.8 * cnt:
                    if absol:          # абсолютні адреси: беремо й сусідні записи HiROM
                        while i > 0 and body[ph + (i - 1) * w + 2] >= 0xC0:
                            i -= 1
                        while j + 1 < m and body[ph + (j + 1) * w + 2] >= 0xC0:
                            j += 1
                        good = []
                        for x in range(i, j + 1):
                            if sane(B + V[x]):
                                if B + V[x] in found or not sane(B + V[x])[0] & 15:
                                    good.append(x)
                                else:          # довжина не кратна 16 — лише якщо прилягає до інших блоків
                                    weak.setdefault(B + V[x], []).append((hdr + ph + x * w, w, B))
                    wk = w
                    if w == 3 and not absol and all(V[x] < 0x10000 and (B + V[x]) >> 16 == B >> 16 for x in good):
                        wk = 23                # 3-байтові записи, але гра бере лише 16 біт і банк бази
                    for x in good:
                        found.setdefault(B + V[x], []).append((hdr + ph + x * w, wk, B))
                    k = j
                else:
                    k += 1
    jsls = [bytes((0x22, d & 0xFF, (d >> 8) & 0xFF, 0xC0 | (d >> 16))) for d in decs]
    for m_ in _re.finditer(rb'(..)[\x84\x86][\xf3\xd2]\xa9([\xc0-\xff])\x85[\xf5\xd4]|\xa0(..)\xa9([\xc0-\xff])[\x20\x4c\x22]', body, _re.S):
        if m_.group(1) is not None:
            lp, bp = m_.start(1), m_.start(2)
        else:
            lp, bp = m_.start(3), m_.start(4)
            q = m_.end()
            if q + 2 > nb:
                continue
            if body[q - 1] == 0x22:
                T = ((body[q + 2] & 0x3F) << 16) | body[q] | (body[q + 1] << 8)
            else:
                T = (m_.start() & 0xFF0000) | body[q] | (body[q + 1] << 8)
            if T not in decs and not any(j in body[T:T + 24] for j in jsls):
                continue
        o = ((body[bp] & 0x3F) << 16) | body[lp] | (body[lp + 1] << 8)
        x = sane(o)
        if x and x[0] >= 64:
            found.setdefault(o, []).append((hdr + lp, 'c', hdr + bp))
    def nxt(o):
        e_ = o + sane(o)[1]
        return e_ + (ffr[e_] if e_ < nb else 0)
    ends = {nxt(o) for o in found}
    for o, refs in weak.items():
        if o not in found and (o in ends or nxt(o) in found):
            found[o] = refs
    # перекриття: лишаємо блоки, що стоять у ланцюжку (кінець одного — початок іншого)
    blocks = sorted(found)
    ends = {nxt(o) for o in blocks}
    chained = {o for o in blocks if o in ends or nxt(o) in found}
    # найважчий набір блоків без перекриттів (вага — вказівники й прилягання до сусідів)
    iv = sorted((o + sane(o)[1], o) for o in blocks)
    ends_ = [e_ for e_, _o in iv]
    import bisect
    best = [0.0] * (len(iv) + 1)
    take = [False] * (len(iv) + 1)
    for q, (e_, o) in enumerate(iv, 1):
        wgt = 1 + len(found[o]) + (1 if o in chained else 0)
        k_ = bisect.bisect_right(ends_, o, 0, q - 1)
        if best[k_] + wgt > best[q - 1]:
            best[q] = best[k_] + wgt
            take[q] = True
        else:
            best[q] = best[q - 1]
    res = []
    q = len(iv)
    while q > 0:
        if take[q]:
            e_, o = iv[q - 1]
            res.append((o, e_, found[o]))
            q = bisect.bisect_right(ends_, o, 0, q - 1)
        else:
            q -= 1
    # вказівник усередині іншого стисненого блока (напр. у коді заставки, який гра спершу розпаковує) —
    # це не адреса в ROM, а байти стиснених даних: такий не чіпаємо
    spans = sorted((hdr + o, hdr + e) for o, e, _r in res)
    starts_ = [a_ for a_, _b in spans]

    def inside(p_):
        k_ = bisect.bisect_right(starts_, p_) - 1
        return k_ >= 0 and p_ < spans[k_][1]
    return sorted([hdr + o, sane(o)[0], sane(o)[1], 'ff6', tuple(tuple(r) for r in refs if not inside(r[0]))]
                  for o, e, refs in res)


class SquareFF6Fmt(Fmt):
    """Square LZSS (FF6): вказівники з таблиць і коду, знайдені під час сканування (у мета-даних блока)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(r[0] for r in self._refs(e))

    def _range(self, dlg):
        """Межі нової адреси, які дозволяють 2-байтові таблиці (або None)."""
        hdr = snes_copier_header(dlg.app.rom)
        lo, hi = hdr, hdr + 0x400000
        for r in self._refs(dlg.entry):
            if r[1] in (2, 23):            # 16-бітний зсув, банк бази зашитий у коді
                bk = r[2] & ~0xFFFF
                lo, hi = max(lo, hdr + bk), min(hi, hdr + bk + 0x10000)
            elif r[1] == 3 and r[2] != -0xC00000:
                lo = max(lo, hdr + r[2])
        return lo, hi

    def free_target(self, dlg):
        lo, hi = self._range(dlg)
        if hi - lo >= 0x400000:
            return NotImplemented          # стандартний пошук
        rom = dlg.app.rom
        need = len(dlg.blob())
        hi = min(hi, len(rom))
        pat = b'\xff' * need
        i = rom.find(pat, lo, hi)
        return i if i >= 0 and i + need <= hi else None

    def target_problem(self, dlg, tgt):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi:
            return ('На блок вказує таблиця 16-бітних зсувів (банк задано в коді гри): нове місце має бути в межах %s–%s.'
                    % (hx(lo), hx(hi - 1)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi:
            return ('Задалеко', 'Таблиця гри дозволяє перенести блок лише в межах %s–%s.' % (hx(lo), hx(hi - 1)))
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        t = target - hdr
        done = 0
        for r in self._refs(entry):
            if r[0] not in ptrs:
                continue
            p, w, b = r
            if w == 'c':
                app.rom[p], app.rom[p + 1] = t & 0xFF, (t >> 8) & 0xFF
                app.rom[b] = 0xC0 | (t >> 16)
            elif w == 3:
                v = t + 0xC00000 if b == -0xC00000 else t - b
                app.rom[p:p + 3] = (v & 0xFFFFFF).to_bytes(3, 'little')
            else:
                if t >> 16 != b >> 16:
                    continue
                app.rom[p:p + 2] = ((t - b) & 0xFFFF).to_bytes(2, 'little')
                if w == 23:
                    app.rom[p + 2] = 0
            done += 1
        return done

    def reprobe(self, app, e):
        r = ff6_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'ff6', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = ff6_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'ff6', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Super Mario RPG: архіви (тайли, карти тайлів) у банках, що починаються таблицею 16-бітних зсувів
#  (перше слово — і розмір таблиці, і зсув першого блоку; індекс переходить у наступний банк).
#  Блок: [01][команди][FF]. Команди: 00–EF — c+1 байтів як є; F0 — серія 4-бітного значення;
#  F1/F3 — серія байта/слова; F2 — серія слова з двох півбайтів; F4 — серія трійки;
#  F5/F6/F7 — сталий байт/слово/трійка, перемежовані з байтами потоку; F8/F9/FA — зростаюча,
#  спадна, арифметична послідовність байтів; FB — те саме для слів; FC/FD/FE — копії з виводу
#  (FC: відстань ≤ 4096, 4–19 байтів; FD: ≤ 256, 20–275; FE: відстань 8·k, 3–18); FF — кінець.
#  Розпаковувач — C0:F7B6 (спільний для основного процесора і SA-1).
# =====================================================================
import bisect as _bisect

_SMRPG_SIG = bytes.fromhex('b720c8c9f0900e8623c220290f000aaae2207c')

class _SmBad(Exception):
    pass
def smrpg_decode(src, off, max_out=0x10000):
    n=len(src); y=off+1; mem=bytearray(); wr=bytearray()   # wr: written flags
    x=0
    def W(a,v):
        if a>=max_out+64: raise _SmBad
        if a>=len(mem): mem.extend(b'\0'*(a+1-len(mem))); wr.extend(b'\0'*(a+1-len(wr)))
        mem[a]=v&0xFF; wr[a]=1
    def W2(a,v): W(a,v); W(a+1,v>>8)
    def R(a):
        if a<0 or a>=len(mem) or not wr[a]: raise _SmBad
        return mem[a]
    try:
        while True:
            c=src[y]; y+=1
            if c<0xF0:
                m=c+1
                for k in range(m): W(x+k,src[y+k])
                x+=m; y+=m; continue
            t=c&0xF
            if t==0xF: break
            if t==0:
                b=src[y]; v=b>>4; m=(b&0xF)+1
                if m&1: W(x,v); x+=1
                for k in range((m>>1)+1): W2(x,v|v<<8); x+=2
                y+=1
            elif t==1:
                nn=src[y]; v=src[y+1]; y+=2
                if nn&1: W(x,v); x+=1
                for k in range((nn>>1)+2): W2(x,v|v<<8); x+=2
            elif t==2:
                nn=src[y]; b=src[y+1]; y+=2; w=(b&0xF)|((b>>4)<<8)
                for k in range(nn+2): W2(x,w); x+=2
            elif t==3:
                nn=src[y]; w=src[y+1]|src[y+2]<<8; y+=3
                for k in range(nn+2): W2(x,w); x+=2
            elif t==4:
                nn=src[y]; a=src[y+1]; w0=src[y+2]; w1=src[y+3]; y+=4
                for k in range(nn+2): W(x,a); W(x+1,w0); W(x+2,w1); x+=3
            elif t==5:
                nn=src[y]; a=src[y+1]; y+=2
                for k in range(nn+4): W(x,a); W(x+1,src[y]); y+=1; x+=2
            elif t==6:
                nn=src[y]; w=src[y+1]|src[y+2]<<8; y+=3
                for k in range(nn+3): W2(x,w); W(x+2,src[y]); y+=1; x+=3
            elif t==7:
                nn=src[y]; w=src[y+1]|src[y+2]<<8; a2=src[y+3]; y+=4
                for k in range(nn+2): W2(x,w); W(x+2,a2); W(x+3,src[y]); y+=1; x+=4
            elif t in (8,9):
                nn=src[y]; v=src[y+1]; y+=2; s=1 if t==8 else -1
                for k in range(nn+4): W(x,v); v+=s; x+=1
            elif t==0xA:
                nn=src[y]; v=src[y+1]; s=src[y+2]; y+=3
                for k in range(nn+5): W(x,v); v+=s; x+=1
            elif t==0xB:
                nn=src[y]; w=src[y+1]|src[y+2]<<8; s=src[y+3]; y+=4
                if s>=0x80: s-=0x100
                for k in range(nn+3): W2(x,w); w=(w+s)&0xFFFF; x+=2
            elif t==0xC:
                d=src[y]|((src[y+1]&0xF)<<8); cnt=src[y+1]>>4; y+=2
                p=x-1-d
                # 2 words, then optional byte, then words — emulate word reads
                def cw():
                    nonlocal p,x
                    a,b2=R(p),R(p+1); W(x,a); W(x+1,b2); p+=2; x+=2
                cw(); cw()
                if cnt:
                    if cnt&1: W(x,R(p)); p+=1; x+=1
                    for k in range(cnt>>1): cw()
            elif t==0xD:
                d=src[y]; L=src[y+1]+0x14; y+=2; p=x-1-d
                if L&1: W(x,R(p)); p+=1; x+=1
                for k in range(L>>1):
                    a,b2=R(p),R(p+1); W(x,a); W(x+1,b2); p+=2; x+=2
            elif t==0xE:
                b=src[y]; y+=1; D=((b&0xF0)>>1)+8; cnt=b&0xF; p=x-D
                a,b2=R(p),R(p+1); W(x,a); W(x+1,b2); p+=2; x+=2
                for k in range(cnt+1): W(x,R(p)); p+=1; x+=1
            if x>max_out: return None
    except (IndexError,_SmBad):
        return None
    return bytes(mem[:x]), y-off


def smrpg_encode(data, hdr=1):
    d = bytes(data); n = len(d)
    INF = 1 << 30
    cost = [INF] * (n + 1); how = [None] * (n + 1); cost[n] = 1   # FF
    # forward-looking helpers computed on the fly (backward DP needs suffix info)
    run = [0] * (n + 1)          # однакові байти від i
    for i in range(n - 1, -1, -1):
        run[i] = run[i + 1] + 1 if i + 1 < n and d[i + 1] == d[i] else 1
    # match finder (hash on 3 bytes), positions < i
    pos = {}
    for i in range(n - 2):
        pos.setdefault(d[i:i + 3], []).append(i)
    def best(i, k, c, kind, arg=None):
        nonlocal_cost = cost[i + k] + c
        if nonlocal_cost < cost[i]:
            cost[i] = nonlocal_cost; how[i] = (kind, k, arg)
    for i in range(n - 1, -1, -1):
        rem = n - i
        # literals
        ci = INF; hi = None
        for L in range(1, min(240, rem) + 1):
            v = cost[i + L] + 1 + L
            if v < ci: ci = v; hi = ('L', L, None)
        cost[i] = ci; how[i] = hi
        v = d[i]
        r = run[i]
        if r >= 3 and v < 16:                    # F0: 3..18
            for L in range(3, min(18, r) + 1): best(i, L, 2, 'F0', v)
        if r >= 4:                               # F1: 4..259
            for L in range(4, min(259, r) + 1): best(i, L, 3, 'F1', v)
        if rem >= 4:
            w0, w1 = d[i], d[i + 1]
            k = 0
            while i + 2 * k + 1 < n and d[i + 2 * k] == w0 and d[i + 2 * k + 1] == w1 and k < 257: k += 1
            if k >= 2:
                c = 3 if w0 < 16 and w1 < 16 else 4
                for m in range(2, k + 1): best(i, 2 * m, c, 'F2' if c == 3 else 'F3', (w0, w1))
        if rem >= 6:
            t = d[i:i + 3]; k = 0
            while i + 3 * k + 3 <= n and d[i + 3 * k:i + 3 * k + 3] == t and k < 257: k += 1
            for m in range(2, k + 1): best(i, 3 * m, 5, 'F4', t)
        if rem >= 8:                             # F5: (a, lit) × 4..259
            a = d[i]; k = 0
            while i + 2 * k + 1 < n and d[i + 2 * k] == a and k < 259: k += 1
            for m in range(4, k + 1): best(i, 2 * m, 3 + m, 'F5', a)
        if rem >= 9:                             # F6: (w, lit) × 3..258
            w = d[i:i + 2]; k = 0
            while i + 3 * k + 2 < n and d[i + 3 * k:i + 3 * k + 2] == w and k < 258: k += 1
            for m in range(3, k + 1): best(i, 3 * m, 4 + m, 'F6', w)
        if rem >= 8:                             # F7: (w0,w1,a2,lit) × 2..257
            t = d[i:i + 3]; k = 0
            while i + 4 * k + 3 < n and d[i + 4 * k:i + 4 * k + 3] == t and k < 257: k += 1
            for m in range(2, k + 1): best(i, 4 * m, 5 + m, 'F7', t)
        if rem >= 4:                             # F8/F9/FA: арифметичні послідовності
            s = (d[i + 1] - d[i]) & 0xFF; k = 1
            while i + k < n and (d[i + k] - d[i + k - 1]) & 0xFF == s and k < 260: k += 1
            if s in (1, 0xFF):
                for L in range(4, min(259, k) + 1): best(i, L, 3, 'F8' if s == 1 else 'F9', v)
            if s and k >= 5:
                for L in range(5, min(260, k) + 1): best(i, L, 4, 'FA', (v, s))
        if rem >= 6:                             # FB: 16-бітна послідовність × 3..258
            w = d[i] | d[i + 1] << 8; s = ((d[i + 2] | d[i + 3] << 8) - w) & 0xFFFF
            if s < 0x80 or s >= 0xFF80:
                k = 1
                while i + 2 * k + 1 < n and (d[i + 2 * k] | d[i + 2 * k + 1] << 8) == (w + k * s) & 0xFFFF and k < 258: k += 1
                for m in range(3, k + 1): best(i, 2 * m, 5, 'FB', (w, s & 0xFF))
        # копії: FE (D = 8..128 крок 8, L 3..18) — лише найдовша
        bL = 0; bD = 0
        for D in range(8, 129, 8):
            if D > i: break
            L = 0
            while L < 18 and i + L < n and d[i + L - D] == d[i + L]: L += 1
            if L > bL: bL, bD = L, D
        for m in range(3, bL + 1): best(i, m, 2, 'FE', bD)
        # FC (D 2..4096, L 4..19), FD (D 2..256, L 20..275)
        if rem >= 4 and i >= 2:
            lst = pos.get(d[i:i + 3])
            if lst:
                k = _bisect.bisect_left(lst, i - 1) - 1      # s0 <= i-2
                cL = cD = fL = fD = 0; steps = 0
                while k >= 0 and steps < 96:
                    s0 = lst[k]; D = i - s0
                    if D > 4096: break
                    k -= 1; steps += 1
                    lim = min(275 if D <= 256 else 19, rem)
                    L = 3
                    while L < lim and d[s0 + L] == d[i + L]: L += 1
                    if min(L, 19) > cL: cL, cD = min(L, 19), D
                    if D <= 256 and L > fL: fL, fD = L, D
                    if fL >= min(275, rem): break
                if k >= 0 and lst[k] >= i - 4096 and fL < min(275, rem):
                    # багато входжень (напр. нулі): перебрати всі близькі відстані
                    for D in range(2, min(256, i) + 1):
                        s0 = i - D
                        if d[s0] != d[i]:
                            continue
                        lim = min(275, rem)
                        L = 0
                        while L < lim and d[s0 + L] == d[i + L]: L += 1
                        if min(L, 19) > cL: cL, cD = min(L, 19), D
                        if L > fL: fL, fD = L, D
                        if fL >= lim: break
                for m in range(4, cL + 1): best(i, m, 3, 'FC', cD)
                for m in range(20, fL + 1): best(i, m, 3, 'FD', fD)
    # видача
    out = bytearray([hdr])
    i = 0
    while i < n:
        kind, L, arg = how[i]
        if kind == 'L':
            out.append(L - 1); out += d[i:i + L]
        elif kind == 'F0':
            out += bytes((0xF0, (arg << 4) | (L - 3)))
        elif kind == 'F1':
            out += bytes((0xF1, L - 4, arg))
        elif kind == 'F2':
            out += bytes((0xF2, L // 2 - 2, arg[0] | (arg[1] << 4)))
        elif kind == 'F3':
            out += bytes((0xF3, L // 2 - 2, arg[0], arg[1]))
        elif kind == 'F4':
            out += bytes((0xF4, L // 3 - 2)) + arg
        elif kind == 'F5':
            out += bytes((0xF5, L // 2 - 4, arg)) + d[i + 1:i + L:2]
        elif kind == 'F6':
            out += bytes((0xF6, L // 3 - 3)) + arg + d[i + 2:i + L:3]
        elif kind == 'F7':
            out += bytes((0xF7, L // 4 - 2)) + arg + d[i + 3:i + L:4]
        elif kind in ('F8', 'F9'):
            out += bytes((0xF8 if kind == 'F8' else 0xF9, L - 4, arg))
        elif kind == 'FA':
            out += bytes((0xFA, L - 5, arg[0], arg[1]))
        elif kind == 'FB':
            out += bytes((0xFB, L // 2 - 3, arg[0] & 0xFF, arg[0] >> 8, arg[1]))
        elif kind == 'FE':
            out += bytes((0xFE, (((arg - 8) >> 3) << 4) | (L - 3)))
        elif kind == 'FC':
            dd = arg - 1
            out += bytes((0xFC, dd & 0xFF, ((L - 4) << 4) | (dd >> 8)))
        elif kind == 'FD':
            out += bytes((0xFD, arg - 1, L - 20))
        i += L
    out.append(0xFF)
    return bytes(out)


def smrpg_banks(rom):
    """[(база банку, [зсуви блоків], кінець останнього блоку)] — банки-архіви SMRPG."""
    if len(rom) < 0x40000 or rom.find(_SMRPG_SIG, 0, min(len(rom), 0x20000)) < 0:
        return []
    res = []
    for base in range(0, len(rom) - 4, 0x10000):
        w = rom[base] | (rom[base + 1] << 8)
        if w < 4 or w & 1 or w > 0x400:
            continue
        offs = [rom[base + 2 * k] | (rom[base + 2 * k + 1] << 8) for k in range(w // 2)]
        if any(o < w for o in offs):
            continue
        # після перенесень зсуви вже не обов'язково зростають — перевіряємо, що блоки не перекриваються
        so = sorted(set(offs))
        ok = True
        end = None
        for k, o in enumerate(so):
            r = smrpg_decode(rom, base + o)
            nx = so[k + 1] if k + 1 < len(so) else 0x10000
            if not r or o + r[1] > nx:
                ok = False
                break
            end = max(end or 0, base + o + r[1])
        if ok:
            res.append((base, offs, end))
    return res


def smrpg_scan(rom):
    res = []
    for base, offs, end in smrpg_banks(rom):
        refs = {}
        for k, o in enumerate(offs):
            refs.setdefault(o, []).append(k)
        for o in sorted(refs):
            r = smrpg_decode(rom, base + o)
            ks = refs[o]
            res.append([base + o, len(r[0]), r[1], 'smrpg', (tuple(base + 2 * k for k in ks), 0 in ks, end)])
    return res


class SquareSMRPGFmt(Fmt):
    """Super Mario RPG: зсув у таблиці на початку банку — блок лишається в межах свого банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else None

    def pointers(self, app, e):
        m = self._meta(e)
        return list(m[0]) if m and not m[1] else []

    def bank_size(self, dlg):
        return 0x10000

    def _range(self, dlg):
        b = dlg.entry[0] & ~0xFFFF
        return b, b + 0x10000

    def free_target(self, dlg):
        m = self._meta(dlg.entry)
        if not m or m[1]:
            return None
        lo, hi = self._range(dlg)
        need = len(dlg.blob())
        rom = dlg.app.rom
        start = max(lo, m[2] or lo)
        for fill in (b'\x00', b'\xff'):
            i = rom.find(fill * (need + 16), start, min(hi, len(rom)))
            if i >= 0:
                return i + 16
        return None

    def target_problem(self, dlg, tgt):
        if tgt == dlg.entry[0]:
            return None
        m = self._meta(dlg.entry)
        if not m or m[1]:
            return ('Перший блок банку: його зсув у таблиці — це водночас розмір таблиці, тож замінити його '
                    'можна лише на тому ж місці.', True)
        lo, hi = self._range(dlg)
        if not lo <= tgt < hi:
            return ('Таблиця архіву зберігає 16-бітний зсув у межах банку: нове місце має бути в межах %s–%s.'
                    % (hx(lo), hx(hi - 1)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt == dlg.entry[0]:
            return None
        m = self._meta(dlg.entry)
        if not m or m[1]:
            return ('Лише на місці', 'Перший блок банку можна замінити лише на тому ж місці '
                    '(стиснені дані — не довші за %d байт).' % dlg.entry[2])
        lo, hi = self._range(dlg)
        if not lo <= tgt or tgt + len(blob) > hi:
            return ('Задалеко', 'Блок можна перенести лише в межах %s–%s.' % (hx(lo), hx(hi - 1)))
        return None

    def repoint(self, app, entry, target, ptrs):
        m = self._meta(entry)
        if not m or m[1] or (target ^ entry[0]) & ~0xFFFF:
            return 0
        n = 0
        for p in m[0]:
            if p in ptrs:
                app.rom[p], app.rom[p + 1] = target & 0xFF, (target >> 8) & 0xFF
                n += 1
        return n

    def reprobe(self, app, e):
        r = smrpg_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'smrpg', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = smrpg_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'smrpg', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Front Mission (SNES, G-Craft / Square)
#  Таблиця ресурсів $CF:2000 — 3-байтові адреси HiROM. Тип ресурсу обирає код, що його викликає:
#  · LZ ($C0:8E0C): [u16 кількість команд]; байт-прапорці (молодший біт першим): 0 — байт як є;
#    1 — байт c: парний — повтор попереднього байта (c >> 1) + 3 разів; непарний — копія
#    ((c >> 1) & 7) + 2 слів з відстані ((c >> 4) << 8 | наступний байт) байтів назад.
#  · Тайли ($C1:0600): [кількість тайлів 4bpp, 0 = 256] і бітовий потік (молодший біт байта першим).
#    Кожен тайл — 3 біти режиму і пікселі одним із 6 способів (палітра з LRU, палітра з повторами,
#    повтори з ескейп-кольором, пари колір+довжина, різниці ±1 з базою, різниці в локальній палітрі);
#    прапорець — пікселі записано по стовпцях.
# =====================================================================
def fm_decode(r, p, maxout=0x10000):
    n = len(r)
    if p + 2 > n: return None
    cnt = r[p] | r[p+1] << 8
    q = p + 2; out = bytearray(); sh = 1; fl = 0
    try:
        for _ in range(cnt):
            c0 = sh & 1; sh >>= 1
            if c0:
                fl = r[q]; q += 1; sh = 0x80
            b = fl & 1; fl >>= 1
            if not b:
                out.append(r[q]); q += 1
            else:
                c = r[q]
                if c & 1:
                    L = ((c >> 1) & 7) + 2
                    d = (c >> 4) << 8 | r[q+1]; q += 2
                    s = len(out) - d
                    if s < 0 or d < 2: return None
                    for i in range(2 * L):
                        out.append(out[s + i])
                else:
                    if not out: return None
                    L = (c >> 1) + 3; q += 1
                    out += bytes((out[-1],)) * L
            if len(out) > maxout: return None
    except IndexError:
        return None
    return bytes(out), q


def fm_encode(data):
    d = bytes(data); n = len(d)
    if not 1 <= n <= 0xFFFF: raise ValueError
    # кандидати копій: парна довжина 4..18, відстань 2..4095
    head = {}; best = [None] * n
    for i in range(n):
        if i + 4 <= n:
            key = d[i:i + 4]
            lst = head.get(key)
            if lst:
                bl = 0; bd = 0; lim = min(18, n - i)
                for s in reversed(lst):
                    if i - s > 4095: break
                    if i - s < 2: continue
                    if bl and (bl >= lim or d[s + bl] != d[i + bl]): continue
                    L = 4
                    while L < lim and d[s + L] == d[i + L]: L += 1
                    if L > bl:
                        bl, bd = L, i - s
                        if L == lim: break
                if bl >= 4: best[i] = (bl & ~1, bd)
                lst.append(i)
                if len(lst) > 512: del lst[:256]
            else:
                head[key] = [i]
    INF = 1 << 60
    cost = [INF] * (n + 1); how = [0] * (n + 1); cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]; h = 1
        if i:
            j = i; p = d[i - 1]
            while j < n and d[j] == p and j - i < 130: j += 1
            for L in range(3, j - i + 1):
                v = 9 + cost[i + L]
                if v < c: c, h = v, -L
        if best[i]:
            for L in range(4, best[i][0] + 1, 2):
                v = 17 + cost[i + L]
                if v < c: c, h = v, L
        cost[i] = c; how[i] = h
    toks = []; i = 0
    while i < n:
        h = how[i]
        if h == 1: toks.append((0, d[i])); i += 1
        elif h < 0: toks.append((1, ((-h - 3) << 1),)); i += -h
        else:
            dd = best[i][1]; toks.append((1, (((h >> 1) - 2) << 1) | 1 | ((dd >> 8) << 4), dd & 255)); i += h
    if len(toks) > 0xFFFF: raise ValueError
    out = bytearray((len(toks) & 255, len(toks) >> 8))
    for g in range(0, len(toks), 8):
        grp = toks[g:g + 8]
        f = 0
        for k, t in enumerate(grp):
            if t[0]: f |= 1 << k
        out.append(f)
        for t in grp: out += bytes(t[1:])
    return bytes(out)


_FM_T0 = bytes.fromhex('ff0100010001010100010101010101010100'[:34])
_FM_T1 = bytes.fromhex('ff0101020203030303040404040404040404'[:34])
_FM_T2 = bytes.fromhex('ff01030 70f'.replace(' ', '')) + bytes(16)


class _FmBR:
    def __init__(s, r, p):
        s.r = r; s.p = p; s.cur = r[p]; s.k = 0
    def read(s, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | (s.cur & 1); s.cur >>= 1; s.k += 1
            if s.k == 8:
                s.k = 0; s.p += 1; s.cur = s.r[s.p]
        return v
    def end(s):
        return s.p + (1 if s.k else 0)


def _fm_tile(br, dp):
    """64 пікселів (порядок як у буфері гри), transposed-прапорець."""
    rd = br.read
    px = []
    mode = rd(3)
    if mode == 0:
        hi = rd(8); lo = rd(8); m = hi << 8 | lo
        N = 0
        for c in range(16):
            if m >> c & 1:
                dp[0x6e + N] = c; dp[0xc1 + N] = N; N += 1
        if N == 0: raise ValueError
        d8d = _FM_T0[N]; d8f = _FM_T1[N]; d8b = _FM_T2[d8f]
        fl = rd(1)
        ab = rd(2) + 1; ad = _FM_T2[ab]
        d95 = (6 + d8f + 3 * ab - 1) // ab
        for x in range(ad + 1): dp[0xb1 + x] = 0
        af = 0
        while len(px) < 64:
            v = rd(ab)
            if v == ad:
                c = rd(d8f)
                if c == d8b and d8d:
                    n = rd(6) + d95
                    v = rd(ab)
                    af = (af + 1) & 255; dp[(0xb1 + v) & 255] = af
                    col = dp[(0x6e + dp[(0xc1 + v) & 255]) & 255]
                    px += [col] * n
                    continue
                a = 0xff; y = 0
                for x in range(ad):
                    if a > dp[0xb1 + x]:
                        a = dp[0xb1 + x]; y = x
                dp[0xc1 + y] = c; af = (af + 1) & 255; dp[0xb1 + y] = af
                v = y
            af = (af + 1) & 255; dp[(0xb1 + v) & 255] = af
            px.append(dp[(0x6e + dp[(0xc1 + v) & 255]) & 255])
    elif mode == 1:
        hi = rd(8); lo = rd(8); m = hi << 8 | lo
        N = 0
        for c in range(16):
            if m >> c & 1:
                dp[0x6e + N] = c; N += 1
        d8d = _FM_T0[N]
        fl = rd(1)
        k = rd(2) + 1
        d93 = 6 - k
        d95 = ((d93 + 3 * k - 1) & 255) // k
        while len(px) < 64:
            v = rd(k)
            if v == 0 and d8d:
                n = rd(d93) + d95
                c = rd(k)
                px += [dp[(0x6d + c) & 255]] * n
            else:
                px.append(dp[(0x6e + v - d8d) & 255])
    elif mode == 2:
        fl = rd(1); w = rd(2) + 2; esc = rd(4)
        while len(px) < 64:
            v = rd(4)
            if v != esc:
                px.append(v); continue
            n = rd(w)
            if n:
                px += [esc] * n
            else:
                n = rd(w) + 5; c = rd(4); px += [c] * n
    elif mode == 3:
        fl = rd(1); w = rd(2) + 2
        while len(px) < 64:
            c = rd(4); n = rd(w) + 1; px += [c] * n
    elif mode in (4, 5):
        fl = rd(1); w = rd(2) + 2; base = rd(4)
        if mode == 5:
            k = rd(4) or 256
            pal = [rd(4) for _ in range(k)]
            if k > 16: raise ValueError
        else:
            pal = None
        cur = 0
        while len(px) < 64:
            t = rd(2)
            n = 1
            if t != 3:
                cur = (cur + t - 1) & 255
            elif not rd(1):
                cur = base
            elif not rd(1):
                cur = rd(4)
            else:
                n = rd(w) + 2
            if pal is None:
                px += [cur] * n
            else:
                if cur >= len(pal): raise ValueError
                px += [pal[cur]] * n
    else:
        raise ValueError
    if len(px) != 64: raise ValueError
    if fl:
        px = [px[(i & 7) * 8 + (i >> 3)] for i in range(64)]
    return px, mode, fl


def _fm_to4bpp(px):
    out = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = px[y * 8 + x]
            for b in range(4):
                if c >> b & 1:
                    out[2 * y + (b >> 1) * 16 + (b & 1)] |= 0x80 >> x
    return out


def fmt_decode(r, p, stats=None):
    try:
        n = r[p] or 256
        br = _FmBR(r, p + 1)
        dp = bytearray(256)
        out = bytearray()
        for _ in range(n):
            px, m, fl = _fm_tile(br, dp)
            if any(c > 15 for c in px): return None
            if stats is not None: stats.append((m, fl))
            out += _fm_to4bpp(px)
        return bytes(out), br.end()
    except (IndexError, ValueError):
        return None


class _FmBW:
    def __init__(s):
        s.out = bytearray(); s.k = 0
    def put(s, v, n):
        for i in range(n - 1, -1, -1):
            if s.k == 0: s.out.append(0)
            if v >> i & 1: s.out[-1] |= 1 << s.k
            s.k = (s.k + 1) & 7


def _fm_from4bpp(t):
    px = []
    for y in range(8):
        for x in range(8):
            c = 0
            for b in range(4):
                if t[2 * y + (b >> 1) * 16 + (b & 1)] & (0x80 >> x): c |= 1 << b
            px.append(c)
    return px


def _fm_enc_m3(px):
    best = None
    for w in range(4):
        W = w + 2; mx = 1 << W
        toks = []; i = 0
        while i < 64:
            c = px[i]; j = i
            while j < 64 and px[j] == c and j - i < mx: j += 1
            toks.append((c, j - i)); i = j
        bits = 3 + 1 + 2 + len(toks) * (4 + W)
        if best is None or bits < best[0]: best = (bits, w, toks)
    bits, w, toks = best
    def emit(bw):
        bw.put(w, 2)
        for c, n in toks:
            bw.put(c, 4); bw.put(n - 1, w + 2)
    return bits, emit


def _fm_enc_m2(px):
    best = None
    for e in range(16):
        for w in range(4):
            W = w + 2
            INF = 1 << 30
            cost = [INF] * 65; how = [None] * 65; cost[64] = 0
            for i in range(63, -1, -1):
                c = px[i]
                if c != e:
                    cost[i] = 4 + cost[i + 1]; how[i] = ('p', 1)
                j = i
                while j < 64 and px[j] == c: j += 1
                run = j - i
                if c == e:
                    for n in range(1, min(run, (1 << W) - 1) + 1):
                        v = 4 + W + cost[i + n]
                        if v < cost[i]: cost[i] = v; how[i] = ('e', n)
                for n in range(5, min(run, (1 << W) + 4) + 1):
                    v = 4 + 2 * W + 4 + cost[i + n]
                    if v < cost[i]: cost[i] = v; how[i] = ('r', n)
            if cost[0] >= INF: continue
            bits = 3 + 1 + 2 + 4 + cost[0]
            if best is None or bits < best[0]: best = (bits, e, w, how)
    if best is None: return None
    bits, e, w, how = best
    def emit(bw):
        bw.put(w, 2); bw.put(e, 4); W = w + 2; i = 0
        while i < 64:
            k, n = how[i]
            if k == 'p': bw.put(px[i], 4)
            elif k == 'e': bw.put(e, 4); bw.put(n, W)
            else: bw.put(e, 4); bw.put(0, W); bw.put(n - 5, W); bw.put(px[i], 4)
            i += n
    return bits, emit


def _fm_enc_delta(seq, K, w, base):
    """seq — значення 0..K-1 (кольори або індекси палітри); DP за (позиція, поточне)."""
    W = w + 2; INF = 1 << 30
    cost = [[INF] * 16 for _ in range(65)]
    how = [[None] * 16 for _ in range(65)]
    for c in range(16): cost[64][c] = 0
    for i in range(63, -1, -1):
        s = seq[i]
        j = i
        while j < 64 and seq[j] == s: j += 1
        run = j - i
        for cur in range(16):
            b = INF; h = None
            # нове значення s
            d = (s - cur) & 255
            if d in (255, 0, 1):
                v = 2 + cost[i + 1][s]
                if v < b: b, h = v, ('d', (d + 1) & 255)
            if s == base:
                v = 3 + cost[i + 1][s]
                if v < b: b, h = v, ('b',)
            v = 7 + cost[i + 1][s]
            if v < b: b, h = v, ('s',)
            if cur == s:
                for n in range(2, min(run, (1 << W) + 1) + 1):
                    v = 4 + W + cost[i + n][s]
                    if v < b: b, h = v, ('r', n)
            cost[i][cur] = b; how[i][cur] = h
    return cost, how


def _fm_enc_m45(px, mode):
    cols = sorted(set(px))
    variants = []
    if mode == 4:
        variants.append((None, px))
    else:
        if len(cols) > 15: return None
        first = []
        for c in px:
            if c not in first: first.append(c)
        for pal in (cols, first):
            variants.append((pal, [pal.index(c) for c in px]))
    best = None
    for pal, seq in variants:
        cands = sorted(set(seq), key=lambda c: -seq.count(c))[:3]
        for base in cands:
            for w in range(4):
                cost, how = _fm_enc_delta(seq, 16, w, base)
                bits = 3 + 1 + 2 + 4 + cost[0][0] + (4 + 4 * len(pal) if pal is not None else 0)
                if best is None or bits < best[0]: best = (bits, pal, seq, base, w, how)
    bits, pal, seq, base, w, how = best
    def emit(bw):
        bw.put(w, 2); bw.put(base, 4)
        if pal is not None:
            bw.put(len(pal), 4)
            for c in pal: bw.put(c, 4)
        cur = 0; i = 0; W = w + 2
        while i < 64:
            h = how[i][cur]
            if h[0] == 'd': bw.put(h[1], 2); cur = seq[i]; i += 1
            elif h[0] == 'b': bw.put(3, 2); bw.put(0, 1); cur = base; i += 1
            elif h[0] == 's': bw.put(3, 2); bw.put(1, 1); bw.put(0, 1); bw.put(seq[i], 4); cur = seq[i]; i += 1
            else: bw.put(3, 2); bw.put(1, 1); bw.put(1, 1); bw.put(h[1] - 2, W); i += h[1]
    return bits, emit


def _fm_enc_m1(px):
    cols = sorted(set(px)); N = len(cols)
    d8d = _FM_T0[N]
    k = max(1, (N - 1 + d8d).bit_length())
    if k > 4: return None
    d93 = 6 - k; d95 = (d93 + 3 * k - 1) // k
    rmax = d95 + (1 << d93) - 1
    idx = {c: i for i, c in enumerate(cols)}
    INF = 1 << 30
    cost = [INF] * 65; how = [None] * 65; cost[64] = 0
    for i in range(63, -1, -1):
        cost[i] = k + cost[i + 1]; how[i] = 1
        if d8d:
            j = i
            while j < 64 and px[j] == px[i]: j += 1
            for n in range(d95, min(j - i, rmax) + 1):
                v = 6 + k + cost[i + n]
                if v < cost[i]: cost[i] = v; how[i] = n
    bits = 3 + 16 + 1 + 2 + cost[0]
    m = sum(1 << c for c in cols)
    def emit(bw):
        bw.put(k - 1, 2)
        i = 0
        while i < 64:
            n = how[i]
            if n == 1: bw.put(idx[px[i]] + d8d, k)
            else: bw.put(0, k); bw.put(n - d95, d93); bw.put(idx[px[i]] + 1, k)
            i += n
    return bits, emit, m


def _fm_enc_m0(px):
    """Палітра з LRU-слотами (режим 0): жадібне кодування з точним відтворенням стану розпаковувача."""
    cols = sorted(set(px)); N = len(cols)
    idx = {c: i for i, c in enumerate(cols)}
    d8d = _FM_T0[N]; d8f = _FM_T1[N]; d8b = _FM_T2[d8f]
    best = None
    for ab in range(1, 5):
        ad = _FM_T2[ab]
        d95 = (6 + d8f + 3 * ab - 1) // ab
        slot = {x: x for x in range(min(N, ad))}    # слот -> індекс палітри (лише відомі)
        b1 = [0] * (ad + 1); af = 0
        toks = []; bits = 0; i = 0
        while i < 64:
            pi = idx[px[i]]
            j = i
            while j < 64 and px[j] == px[i]: j += 1
            run = j - i
            s_ = next((x for x in range(ad) if slot.get(x) == pi), None)
            if s_ is None:
                a = 0xff; y = 0
                for x in range(ad):
                    if a > b1[x]: a = b1[x]; y = x
                slot[y] = pi; af += 1; b1[y] = af
                af += 1; b1[y] = af
                toks.append(('e', pi)); bits += ab + d8f; i += 1
                continue
            if d8d and run >= d95 and run * ab > 6 + d8f + 2 * ab:
                n = min(run, d95 + 63)
                af += 1; b1[s_] = af
                toks.append(('r', n, s_)); bits += 2 * ab + d8f + 6; i += n
                continue
            af += 1; b1[s_] = af
            toks.append(('s', s_)); bits += ab; i += 1
        bits += 3 + 16 + 1 + 2
        if best is None or bits < best[0]: best = (bits, ab, toks, d95)
    bits, ab, toks, d95 = best
    m = sum(1 << c for c in cols)
    ad = _FM_T2[ab]
    def emit(bw):
        bw.put(ab - 1, 2)
        for t in toks:
            if t[0] == 's': bw.put(t[1], ab)
            elif t[0] == 'e': bw.put(ad, ab); bw.put(t[1], d8f)
            else: bw.put(ad, ab); bw.put(d8b, d8f); bw.put(t[1] - d95, 6); bw.put(t[2], ab)
    return bits, emit, m


def _fm_enc_tile(bw, px):
    best = None
    for fl in (0, 1):
        s = px if not fl else [px[(i & 7) * 8 + (i >> 3)] for i in range(64)]
        for mode, f in ((3, _fm_enc_m3), (2, _fm_enc_m2), (4, lambda p: _fm_enc_m45(p, 4)), (5, lambda p: _fm_enc_m45(p, 5)), (1, _fm_enc_m1), (0, _fm_enc_m0)):
            x = f(s)
            if x and (best is None or x[0] < best[0]): best = (x[0], mode, fl, x)
    bits, mode, fl, x = best
    bw.put(mode, 3)
    if mode in (0, 1):
        bw.put(x[2] >> 8, 8); bw.put(x[2] & 255, 8)
    bw.put(fl, 1)
    x[1](bw)


def fmt_encode(data):
    d = bytes(data)
    if not d or len(d) % 32 or len(d) > 256 * 32:
        raise ValueError('Розмір — кратний 32 байтам (тайли 4bpp), до 256 тайлів.')
    n = len(d) // 32
    bw = _FmBW()
    for t in range(n):
        _fm_enc_tile(bw, _fm_from4bpp(d[32 * t:32 * t + 32]))
    return bytes((n & 255,)) + bytes(bw.out)


_FM_SIG = _re.compile(rb'\x8b\xf4\x00\x00\x2b\x5a\xab\xab\x85\x26\x85\x24\xbf(..)([\xc0-\xff])\x85\x20\xbf..\2\x85\x22\xa7\x20\x1a\xaa', _re.S)


def _fm_off(a, hdr):
    return ((a >> 16) & 0x3F) << 16 | (a & 0xFFFF) if (a >> 16) >= 0xC0 else None


def fm_table(rom):
    """(файловий зсув таблиці, [адреси ресурсів у файлі]) або None."""
    r = bytes(rom)
    m = _FM_SIG.search(r)
    if not m:
        return None
    hdr = snes_copier_header(r)
    t = _fm_off(int.from_bytes(m.group(1) + m.group(2), 'little'), 0)
    if t is None:
        return None
    t += hdr
    offs = []
    lim = len(r)
    p = t
    while p + 3 <= len(r) and p < lim and len(offs) < 0x2000:
        a = int.from_bytes(r[p:p + 3], 'little')
        o = _fm_off(a, 0)
        if o is None or o + hdr >= len(r):
            break
        offs.append(o + hdr)
        lim = min(lim, o + hdr)
        p += 3
    return (t, offs) if offs else None


def _fm_kind(r, p, nx):
    """'fmlz', 'fmtl' або None. nx — початок наступного ресурсу (або None)."""
    a = fm_decode(r, p)
    b = fmt_decode(r, p)
    def fits(x):
        if not x:
            return False
        if nx is not None:
            return 0 <= nx - x[1] <= 1
        return x[1] >= len(r) or r[x[1]] in (0, 0xFF)
    if fits(a):
        return 'fmlz', a
    if fits(b):
        return 'fmtl', b
    if nx is None:
        if a:
            return 'fmlz', a
        if b:
            return 'fmtl', b
    return None, None


def fm_scan(rom):
    r = bytes(rom)
    tb = fm_table(r)
    if not tb:
        return []
    t, offs = tb
    refs = {}
    for i, o in enumerate(offs):
        refs.setdefault(o, []).append(t + 3 * i)
    S = sorted(refs)
    res = []
    for j, p in enumerate(S):
        nx = S[j + 1] if j + 1 < len(S) else None
        k, x = _fm_kind(r, p, nx)
        if not k:
            continue
        res.append([p, len(x[0]), x[1] - p, k, {'refs': refs[p]}])
    return res


class SquareFMFmt(Fmt):
    """Front Mission: адреса ресурсу — у таблиці $CF:2000; блок можна перенести в будь-яке вільне місце ROM."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0

    def pack_for(self, rom, e, data):
        return fm_encode(data) if self.kind == 'fmlz' else fmt_encode(data)

    def free_target(self, dlg):
        rom = dlg.app.rom
        need = len(self.pack_for(rom, dlg.entry, dlg.cur_data())) + 1
        n = len(rom)
        # вільне місце — ділянки FF (з кінця ROM)
        best = None
        p = 0
        while p < n:
            if rom[p] == 0xFF:
                q = p
                while q < n and rom[q] == 0xFF:
                    q += 1
                s = p + 16 if p else p
                if q - s >= need:
                    best = s
                p = q
            else:
                p += 1
        return best

    def target_problem(self, dlg, tgt):
        rom = dlg.app.rom
        n = len(self.pack_for(rom, dlg.entry, dlg.cur_data()))
        if tgt + n > len(rom):
            return ('Блок не вміщається в ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(bytes(app.rom))
        o = target - hdr
        a = 0xC00000 | o
        k = 0
        for p in ptrs:
            app.rom[p:p + 3] = a.to_bytes(3, 'little')
            k += 1
        return k

    def _dec(self, rom, off):
        return fm_decode(rom, off) if self.kind == 'fmlz' else fmt_decode(rom, off)

    def reprobe(self, app, e):
        x = self._dec(app.rom, e[0])
        if not x:
            return None
        return [e[0], len(x[0]), x[1] - e[0], self.kind, e[4] if len(e) > 4 else None]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = self._dec(app.rom, target)
        if not x:
            return []
        return [[target, len(x[0]), x[1] - target, self.kind, dict(self._meta(entry))]]


# =====================================================================
#  Secret of Mana: LZ. Заголовок [тип, u16 LE 0–5][розмір, u16 BE]; команди: c < 80h — c+1 байтів як є;
#  c ≥ 80h, b — копія з відстані ((c−80h) & маска)·256 + b + 1, довжина (c−80h) / (маска+1) + 3;
#  маска за типом: 1F, 0F, 07, 03, 01, 00 (довші посилання — коротші довжини). Розпаковувач ($C1:4C30)
#  читає джерело 16-бітним індексом у межах банку, тому блок не може перетинати межу банку HiROM.
#  Адреси: таблиця наборів графіки (записи по 8 байтів [банк][адреса]…, береться з LDA long,X у коді)
#  і код перед викликом розпаковувача (LDX #адреса + банк у A).
# =====================================================================
_SOM_MASK={0:0x1f,1:0x0f,2:0x07,3:0x03,4:0x01,5:0x00}
def som_dec(r,o,maxsz=0x10000,minsz=16):
    if o+4>len(r) or r[o+1]!=0 or r[o]>5: return None
    m=_SOM_MASK[r[o]]; size=r[o+2]<<8|r[o+3]
    if not minsz<=size<=maxsz: return None
    p=o+4; out=bytearray()
    try:
        while len(out)<size:
            b=r[p]
            if b<0x80:
                out+=r[p+1:p+2+b]; p+=b+2
                if p>len(r): return None
            else:
                b2=r[p+1]; p+=2
                off=((b-0x80)&m)*256+b2+1; L=(b-0x80)//(m+1)+3
                s=len(out)-off
                if s<0: return None
                for k in range(L): out.append(out[s+k])
    except IndexError: return None
    if len(out)!=size: return None
    return bytes(out),p-o

def som_enc_t(d,t):
    m=_SOM_MASK[t]; mb=m.bit_length(); maxoff=(m+1)*256; maxlen=(0x7f//(m+1))+3
    n=len(d); INF=1<<40
    heads={}; prev=[-1]*n; best=[None]*n
    for i in range(n):
        if i+3<=n:
            k=d[i:i+3]; j=heads.get(k,-1); bl=0; bo=0; steps=0
            lim=min(maxlen,n-i)
            while j>=0 and i-j<=maxoff and steps<512:
                if bl<3 or (d[j+bl]==d[i+bl] if bl<lim else False) or bl>=lim:
                    L=3
                    while L<lim and d[j+L]==d[i+L]: L+=1
                    if L>bl: bl,bo=L,i-j
                    if L==lim: break
                j=prev[j]; steps+=1
            best[i]=(bl,bo)
            prev[i]=heads.get(k,-1); heads[k]=i
    C=[INF]*(n+1); H=[None]*(n+1); C[n]=0
    for i in range(n-1,-1,-1):
        c=INF; h=None
        for L in range(1,min(128,n-i)+1):
            v=1+L+C[i+L]
            if v<c: c=v; h=('l',L)
        if best[i] and best[i][0]>=3:
            bl,bo=best[i]
            for L in range(3,bl+1):
                v=2+C[i+L]
                if v<c: c=v; h=('m',L,bo)
        C[i]=c; H[i]=h
    out=bytearray([t,0,n>>8,n&255]); i=0
    while i<n:
        h=H[i]
        if h[0]=='l': L=h[1]; out.append(L-1); out+=d[i:i+L]
        else:
            L,o=h[1],h[2]; v=o-1
            out+=bytes([0x80+(L-3)*(m+1)+(v>>8), v&255])
        i+=h[1]
    return bytes(out)

def som_enc(data):
    d=bytes(data)
    return min((som_enc_t(d,t) for t in range(6)),key=len)


_SOM_SIG = _re.compile(rb'\x4a\x4a\x4a\x4a\x4a\x18\x69\x02\x85\x01\xc2\x20\x98\x38\xe5\x03\xda\xaa\xa5\x01\x54', _re.S)
_SOM_ENTRY = _re.compile(rb'\x0b\x08\xc2\x30\x48\x3b\x38\xe9\x31\x00\x5b\x1b', _re.S)
_SOM_TAB = _re.compile(rb'\xbf(..)([\xc0-\xff])\x85\x95\x85\x9d', _re.S)


def som_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    if not _SOM_SIG.search(r) or hdr:
        return []
    m = _SOM_ENTRY.search(r)
    if not m:
        return []
    ent = m.start()
    bank = ent & 0xFF0000
    calls = []
    jsr = bytes((0x20, ent & 0xFF, (ent >> 8) & 0xFF))
    for c in _re.finditer(_re.escape(jsr), r[bank:bank + 0x10000]):
        calls.append(bank + c.start())
        if r[bank + c.start() + 3] == 0x6B:                # заглушка JSR + RTL у таблиці переходів
            st = bank + c.start()
            jsl = bytes((0x22, st & 0xFF, (st >> 8) & 0xFF, 0xC0 | (st >> 16)))
            calls += [x.start() for x in _re.finditer(_re.escape(jsl), r)]
    refs = {}
    for c in calls:
        w = r[max(0, c - 24):c]
        base = c - len(w)
        xi = w.rfind(b'\xa2')
        while xi >= 0 and xi + 3 > len(w):
            xi = w.rfind(b'\xa2', 0, xi)
        bi = max(w.rfind(b'\xeb\xa9'), w.rfind(b'\xeb\x09'))
        if xi < 0 or bi < 0:
            continue
        bk = w[bi + 2]
        if bk < 0xC0:
            continue
        o = ((bk & 0x3F) << 16) | w[xi + 1] | w[xi + 2] << 8
        refs.setdefault(o, []).append(('c', base + xi + 1, base + bi + 2))
    for t in _SOM_TAB.finditer(r):
        tb = ((t.group(2)[0] & 0x3F) << 16) | t.group(1)[0] | t.group(1)[1] << 8
        for k in range(128):
            e = tb + 8 * k
            if e + 8 > len(r):
                break
            bk, hi = r[e], r[e + 1]
            if bk < 0xC0 or hi not in (0x00, 0x7E, 0x7F):
                break
            o = ((bk & 0x3F) << 16) | r[e + 2] | r[e + 3] << 8
            if ('t', e + 2, e) not in refs.get(o, ()):
                refs.setdefault(o, []).append(('t', e + 2, e))
    # адреси, зашиті в стиснений код гри (розпаковується у WRAM): лише заміна на місці
    inner = set()
    jsls = [r[c:c + 4] for c in calls if r[c] == 0x22]
    for o in list(refs):
        x = som_dec(r, o)
        if not x or len(x[0]) < 0x1000:
            continue
        code = x[0]
        for js in set(jsls):
            for m2 in _re.finditer(_re.escape(js), code):
                c = m2.start()
                w = code[max(0, c - 24):c]
                xi = w.rfind(b'\xa2')
                while xi >= 0 and xi + 3 > len(w):
                    xi = w.rfind(b'\xa2', 0, xi)
                bi = max(w.rfind(b'\xeb\xa9'), w.rfind(b'\xeb\x09'))
                if xi < 0 or bi < 0 or w[bi + 2] < 0xC0:
                    continue
                t = ((w[bi + 2] & 0x3F) << 16) | w[xi + 1] | w[xi + 2] << 8
                if t not in refs:
                    inner.add(t)
    for t in inner:
        refs[t] = []
    res = []
    for o in sorted(refs):
        x = som_dec(r, o)
        if not x or x[1] > len(x[0]) + len(x[0]) // 8 + 16:
            continue
        if (o & 0xFFFF) + x[1] > 0x10000:
            continue
        res.append([o, len(x[0]), x[1], 'somlz', {'refs': tuple(refs[o]), 'inner': o in inner}])
    return res


class SquareSoMFmt(Fmt):
    """Secret of Mana: адреси в таблиці наборів графіки і в коді; блок не може перетинати межу банку (64 КБ)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def bank_size(self, dlg):
        return 0x10000

    def pack_for(self, rom, e, data):
        return som_enc(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            if dlg.entry[4].get('inner'):
                return ('Адреса блоку записана всередині стисненого коду гри: замінити можна лише на тому ж місці.', True)
            if dlg.entry[4].get('fixed'):
                return ('Гра зберігає лише 16-бітну адресу блоку в його банку: замінити можна лише на тому ж місці.', True)
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for k, p, q in self._refs(entry):
            if p not in ptrs:
                continue
            app.rom[p] = target & 0xFF
            app.rom[p + 1] = (target >> 8) & 0xFF
            app.rom[q] = 0xC0 | (target >> 16)
            n += 1
        return n

    def reprobe(self, app, e):
        x = som_dec(app.rom, e[0], minsz=1)
        return [e[0], len(x[0]), x[1], 'somlz', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = som_dec(app.rom, target)
        return [[target, len(x[0]), x[1], 'somlz', entry[4]]] if x else []


# =====================================================================
#  Final Fantasy Legend III (Game Boy): блоки «заповнювач + маска». Потік: [k] (блок 8·2^k байтів), далі
#  блоки: [байт-заповнювач][маска: біт на байт, старший перший][байти для бітів 1]; біт 0 — заповнювач.
#  Кінця в потоці немає: гра розпаковує до адреси кінця, а це початок наступного блоку з таблиці
#  16-бітних адрес (банк задає код). Тому розмір стисненого блоку має лишитися рівно тим самим —
#  пакувальник за потреби записує частину заповнювачів як звичайні байти. Лише заміна на місці.
# =====================================================================
def f3_dec(r,s,e):
    if e<=s+1 or e>len(r): return None
    k=r[s]
    if k>3: return None
    bs=8<<k; nm=bs//8; p=s+1; out=bytearray()
    while p<e:
        if p+1+nm>e: return None
        f=r[p]; m=r[p+1:p+1+nm]; p+=1+nm
        for mb in m:
            for b in range(7,-1,-1):
                if mb>>b&1:
                    if p>=e: return None
                    out.append(r[p]); p+=1
                else: out.append(f)
    if p!=e: return None
    return bytes(out),k
def f3_enc(data,k,target=None):
    bs=8<<k; d=bytes(data)
    if len(d)%bs: raise ValueError('Розмір даних має бути кратним %d байтам.'%bs)
    blocks=[]
    for i in range(0,len(d),bs):
        blk=d[i:i+bs]
        f=max(set(blk),key=blk.count)
        blocks.append([blk,f,[x!=f for x in blk]])
    size=1+sum(1+bs//8+sum(b[2]) for b in blocks)
    if target is not None:
        extra=target-size
        if extra<0: raise ValueError('Не поміщається: на %d байт довше за оригінал.'%(-extra))
        for b in blocks:
            if extra<=0: break
            for j in range(bs):
                if extra<=0: break
                if not b[2][j]: b[2][j]=True; extra-=1
        if extra>0:
            # додаткові блоки неможливі — дані надто короткі
            raise ValueError('Не вдалося підігнати розмір під оригінал.')
    out=bytearray([k])
    for blk,f,lit in blocks:
        out.append(f)
        for j in range(0,bs,8):
            out.append(sum(1<<(7-t) for t in range(8) if lit[j+t]))
        out+=bytes(blk[j] for j in range(bs) if lit[j])
    return bytes(out)


_F3_SIG = _re.compile(rb'\x0a\xea(..)\xc5\x06\x08\xfa\1\xcb\x27\xea\1\x38\x06\xfa..\x12\x18\x02\x2a\x12', _re.S)


def f3_scan(rom):
    r = bytes(rom)
    if not _F3_SIG.search(r, 0, 0x4000):
        return []
    n = len(r)
    runs = []
    i = 0
    while i < n - 8:
        run = []
        j = i
        while j + 2 <= n:
            v = r[j] | r[j + 1] << 8
            if not 0x4000 <= v < 0x8000 or (run and v <= run[-1]):
                break
            run.append(v)
            j += 2
        if len(run) >= 5:
            best = None
            for B in range(1, n // 0x4000):
                ok = 0
                for a, b in zip(run, run[1:]):
                    if f3_dec(r, B * 0x4000 + a - 0x4000, B * 0x4000 + b - 0x4000):
                        ok += 1
                    else:
                        break
                if ok >= 4 and (best is None or ok > best[1]):
                    best = (B, ok)
            if best:
                B, ok = best
                runs.append([(B * 0x4000 + a - 0x4000, B * 0x4000 + b - 0x4000, i + 2 * k)
                             for k, (a, b) in enumerate(zip(run[:ok], run[1:ok + 1]))])
            i = j
        else:
            i += 2
    runs.sort(key=len, reverse=True)
    taken = []
    res = {}
    for run in runs:
        for s, e, p in run:
            if s in res:
                res[s][4]['refs'] = res[s][4]['refs'] + (p,)
                continue
            if any(s < b and a < e for a, b in taken):
                continue
            d, k = f3_dec(r, s, e)
            taken.append((s, e))
            res[s] = [s, len(d), e - s, 'f3z', {'refs': (p,), 'k': k, 'n': len(d), 'clen': e - s}]
    return sorted(res.values())


class SquareF3Fmt(Fmt):
    """FFL3: кінець блоку — початок наступного; лише заміна на місці, стиснений розмір незмінний."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра визначає кінець блоку за початком наступного в таблиці: '
                    'замінити можна лише на тому ж місці.')
        if len(blob) != e[2]:
            return ('Не той розмір', 'Стиснений блок має бути рівно %d байтів, а вийшло %d.' % (e[2], len(blob)))
        return None

    def pack_for(self, rom, e, data):
        return f3_enc(data, e[4]['k'], e[2])

    def reprobe(self, app, e):
        x = f3_dec(app.rom, e[0], e[0] + e[2])
        return [e[0], len(x[0]), e[2], 'f3z', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Trials of Mana (Seiken Densetsu 3): два формати.
#  tomgs — набори графіки з таблиці 3-байтових адрес. Блок: слово-заголовок (біт 15 = стиснено,
#  біти 13-14 — режим, біти 0-9 — кількість тайлів), далі групи [байт прапорців][байти]: біт 1 (старший
#  перший) — новий байт, 0 — повтор байта, що був на 2 позиції раніше. Режими 2/3 — 3bpp: гра сама
#  вставляє нулі в рядки 8-15 тайла (режим 2 — обидва байти, режим 3 — лише другий).
#  tsp — [байт прапорців][ненульові байти] (біт 0 — нуль), потім XOR кожного рядка з попереднім
#  (окремо площини 0-1 і 2-3). Кінця в потоці немає, тож лише заміна на місці з тим самим розміром.
# =====================================================================
_TOM_SIG = _re.compile(rb'\xbf(..)([\xc0-\xff])\x85\x73\xe2\x20\xbf..\2\x85\x75', _re.S)
_TSP_TAB = _re.compile(rb'\xbf(..)([\xc0-\xff])\x85\x10\xe2\x20\xa9\2\x85\x12\xc2\x20\xa9..\x85\x28\x64\x15\x64\x17\x22', _re.S)
_TSP_LOAD = _re.compile(rb'\xa9(.)\x00\x85\x26\xaf(..)([\xc0-\xff])\x85\x10\xa9\3\x00\x85\x12\xa9(..)\x85\x28', _re.S)


def _tom_ins_pos(mode, n):
    """Позиції байтів, які вставляє гра (а не потік)."""
    res = set()
    if mode < 2:
        return res
    row = bi = 0
    for i in range(n):
        if (row & 8) and (mode == 2 or bi == 1):
            res.add(i)
        bi += 1
        if bi >= 2:
            bi = 0
            row = (row + 1) & 15
    return res


def tom_dec(r, o):
    if o + 3 > len(r):
        return None
    h = r[o] | r[o + 1] << 8
    if not h & 0x8000 or h == 0xFFFF:
        return None
    mode = (h >> 13) & 3
    tiles = h & 0x3FF
    if not tiles:
        return None
    F = tiles * (2, 4, 2, 3)[mode] if mode >= 2 else tiles * 4
    p = o + 2
    out = bytearray()
    a1 = a2 = 0
    row = bi = 0
    try:
        for _ in range(F):
            fl = r[p]
            p += 1
            for k in range(8):
                while mode >= 2 and (row & 8) and (mode == 2 or bi == 1):
                    out.append(0)
                    bi += 1
                    if bi >= 2:
                        bi = 0
                        row = (row + 1) & 15
                if fl & (0x80 >> k):
                    v = r[p]
                    p += 1
                else:
                    v = a2
                a2 = a1
                a1 = v
                out.append(v)
                if mode >= 2:
                    bi += 1
                    if bi >= 2:
                        bi = 0
                        row = (row + 1) & 15
    except IndexError:
        return None
    return bytes(out), p - o


def tom_enc(data, h):
    mode = (h >> 13) & 3
    tiles = h & 0x3FF
    d = bytes(data)
    ins = _tom_ins_pos(mode, len(d))
    stream = [v for i, v in enumerate(d) if i not in ins]
    need = tiles * (8 * (2, 4, 2, 3)[mode] if mode >= 2 else 32)
    stream = (stream + [0] * need)[:need]
    out = bytearray([h & 255, h >> 8])
    a1 = a2 = 0
    for i in range(0, need, 8):
        fl = 0
        lits = bytearray()
        for k in range(8):
            v = stream[i + k]
            if v != a2:
                fl |= 0x80 >> k
                lits.append(v)
            a2 = a1
            a1 = v
        out.append(fl)
        out += lits
    return bytes(out)


def tsp_dec(r, o, tiles):
    p = o
    out = bytearray()
    try:
        for _ in range(tiles * 4):
            fl = r[p]
            p += 1
            for k in range(8):
                if fl & (0x80 >> k):
                    out.append(r[p])
                    p += 1
                else:
                    out.append(0)
    except IndexError:
        return None
    s15 = s17 = 0
    for t in range(tiles):
        b = t * 32
        for y in range(0, 16, 2):
            s15 ^= out[b + y] | out[b + y + 1] << 8
            out[b + y] = s15 & 255
            out[b + y + 1] = s15 >> 8
            s17 ^= out[b + 16 + y] | out[b + 17 + y] << 8
            out[b + 16 + y] = s17 & 255
            out[b + 17 + y] = s17 >> 8
    return bytes(out), p - o


def tsp_enc(data, target=None, orig=None):
    """target — точний розмір; orig — старий потік: його «зайві» нулі-байти беруться першими."""
    d = bytearray(data)
    if len(d) % 32:
        raise ValueError('Розмір даних має бути кратним 32 байтам.')
    s15 = s17 = 0
    for t in range(len(d) // 32):
        b = t * 32
        for y in range(0, 16, 2):
            w = d[b + y] | d[b + y + 1] << 8
            v = w ^ s15
            s15 = w
            d[b + y] = v & 255
            d[b + y + 1] = v >> 8
            w = d[b + 16 + y] | d[b + 17 + y] << 8
            v = w ^ s17
            s17 = w
            d[b + 16 + y] = v & 255
            d[b + 17 + y] = v >> 8
    lit0 = set()
    if orig is not None:
        p = 0
        try:
            for g in range(len(d) // 8):
                fl = orig[p]
                p += 1
                for k in range(8):
                    if fl & (0x80 >> k):
                        if orig[p] == 0:
                            lit0.add(g * 8 + k)
                        p += 1
        except IndexError:
            pass
    base = len(d) // 8 + sum(1 for x in d if x)
    extra = 0 if target is None else target - base
    if extra < 0:
        raise ValueError('Стиснений блок вийшов на %d байтів більшим, ніж місце (%d).' % (-extra, target))
    force = set()
    for i in sorted(lit0):
        if extra <= 0:
            break
        if d[i] == 0:
            force.add(i)
            extra -= 1
    out = bytearray()
    for i in range(0, len(d), 8):
        fl = 0
        lit = bytearray()
        for k in range(8):
            v = d[i + k]
            if v or i + k in force or (extra > 0 and not v):
                if not v and i + k not in force:
                    extra -= 1
                fl |= 0x80 >> k
                lit.append(v)
        out.append(fl)
        out += lit
    return bytes(out)


def _tom_bank(t):
    return (0xC0 | (t >> 16)) if t < 0x400000 else (t >> 16)


def tom_scan(rom):
    r = bytes(rom)
    m = _TOM_SIG.search(r)
    if not m:
        return []
    res = {}
    tab = ((m.group(2)[0] & 0x3F) << 16) | m.group(1)[0] | m.group(1)[1] << 8
    for k in range(2048):
        q = tab + 3 * k
        if q + 3 > len(r) or r[q + 2] < 0xC0:
            break
        p = ((r[q + 2] & 0x3F) << 16) | r[q] | r[q + 1] << 8
        if p in res:
            res[p][4]['refs'] = res[p][4]['refs'] + ((k, q, q + 2),)
            continue
        x = tom_dec(r, p)
        if not x:
            continue
        h = r[p] | r[p + 1] << 8
        res[p] = [p, len(x[0]), x[1], 'tomgs', {'refs': ((k, q, q + 2),), 'h': h, 'n': len(x[0])}]
    out = list(res.values())
    # tsp
    t = _TSP_TAB.search(r)
    if t:
        bank = t.group(2)[0]
        tb = ((bank & 0x3F) << 16) | t.group(1)[0] | t.group(1)[1] << 8
        loads = {}
        for L in _TSP_LOAD.finditer(r):
            if L.group(3)[0] != bank:
                continue
            a = ((bank & 0x3F) << 16) | L.group(2)[0] | L.group(2)[1] << 8
            idx = (a - tb) // 2
            if a < tb or (a - tb) % 2 or idx > 64:
                continue
            loads[idx] = L.group(1)[0] * (L.group(4)[0] | L.group(4)[1] << 8)
        if loads:
            cnt = max(loads) + 1
            starts = [((bank & 0x3F) << 16) | r[tb + 2 * i] | r[tb + 2 * i + 1] << 8 for i in range(cnt)]
            uniq = sorted(set(starts))
            for i, s in enumerate(starts):
                if any(o[0] == s for o in out):
                    continue
                nxt = min([u for u in uniq if u > s] or [None]) if any(u > s for u in uniq) else None
                tiles = None
                if i in loads:
                    tiles = loads[i]
                    if nxt is not None:
                        x = tsp_dec(r, s, tiles)
                        if x and s + x[1] > nxt:
                            tiles = None
                if tiles is None and nxt is not None:
                    c = g = 0
                    while c < nxt - s:
                        c += 1 + bin(r[s + c]).count('1')
                        g += 1
                    if c != nxt - s or g % 4:
                        continue
                    tiles = g // 4
                if not tiles:
                    continue
                x = tsp_dec(r, s, tiles)
                if not x:
                    continue
                out.append([s, len(x[0]), x[1], 'tsp', {'tiles': tiles, 'clen': x[1]}])
    out += _tom_som(r, set(o[0] for o in out))
    return sorted(out)


_TOM_D0 = _re.compile(rb'\x0a\xaa\xbf\x00\x00([\xc0-\xff])\xaa\xbf\x02\x00\1\xeb', _re.S)


def _tom_som(r, have):
    """Блоки Secret of Mana LZ у Trials of Mana: адреси 16-бітні в межах банку, лише заміна на місці."""
    m = _SOM_ENTRY.search(r)
    if not m:
        return []
    ent = m.start()
    bank = ent & 0xFF0000
    offs = set()
    jsr = bytes((0x20, ent & 0xFF, (ent >> 8) & 0xFF, 0x6B))
    for c in _re.finditer(_re.escape(jsr), r[bank:bank + 0x10000]):
        st = bank + c.start()
        jsl = bytes((0x22, st & 0xFF, (st >> 8) & 0xFF, 0xC0 | (st >> 16)))
        for x in _re.finditer(_re.escape(jsl), r):
            w = r[max(0, x.start() - 20):x.start()]
            if len(w) < 5:
                continue
            if w[-5] == 0xA9 and w[-3] == 0xA2 and w[-4] >= 0xC0:
                offs.add(((w[-4] & 0x3F) << 16) | w[-2] | w[-1] << 8)
            elif w[-2] == 0xA9 and w[-1] >= 0xC0:
                bk = w[-1]
                t = _re.search(rb'(?:\xaf(..)' + bytes((bk,)) + rb'\xaa|\xae(..)\xab)', w, _re.S)
                if t:
                    a = t.group(1) or t.group(2)
                    q = ((bk & 0x3F) << 16) | a[0] | a[1] << 8
                    offs.add(((bk & 0x3F) << 16) | r[q] | r[q + 1] << 8)
    for t in _TOM_D0.finditer(r):
        tb = (t.group(1)[0] & 0x3F) << 16
        w = [r[tb + 2 * i] | r[tb + 2 * i + 1] << 8 for i in range(0x200)]
        n = w[0] // 2 if w[0] % 2 == 0 else 0
        for i in range(n):
            if w[i] >= 2 * n:
                offs.add(tb + w[i])
    res = []
    for o in sorted(offs):
        if o in have:
            continue
        x = som_dec(r, o, minsz=1)
        if not x or (o & 0xFFFF) + x[1] > 0x10000:
            continue
        res.append([o, len(x[0]), x[1], 'somlz', {'refs': (), 'inner': False, 'fixed': True}])
    return res


class SquareToMFmt(Fmt):
    """Trials of Mana: tomgs — адреси в таблиці (можна переносити); tsp — лише на місці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4].get('refs', ()) if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if entry_fmt(e) == 'tsp':
            if tgt != e[0]:
                return ('Не можна перенести', 'Гра знає лише початок блоку, а розмір рахує з кількості тайлів: '
                        'замінити можна лише на тому ж місці.')
            if len(blob) != e[2]:
                return ('Не той розмір', 'Стиснений блок має бути рівно %d байтів, а вийшло %d.' % (e[2], len(blob)))
        return None

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Цей блок можна замінити лише на тому ж місці.', True)
        return None

    def pack_for(self, rom, e, data):
        if entry_fmt(e) == 'tsp':
            return tsp_enc(data, e[2], bytes(rom[e[0]:e[0] + e[2]]))
        return tom_enc(data, e[4]['h'])

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for k, p, q in self._refs(entry):
            if p not in ptrs:
                continue
            app.rom[p] = target & 0xFF
            app.rom[p + 1] = (target >> 8) & 0xFF
            app.rom[q] = _tom_bank(target)
            n += 1
        return n

    def reprobe(self, app, e):
        if entry_fmt(e) == 'tsp':
            x = tsp_dec(app.rom, e[0], e[4]['tiles'])
            return [e[0], len(x[0]), x[1], 'tsp', e[4]] if x else None
        x = tom_dec(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'tomgs', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if entry_fmt(entry) == 'tsp' or any(f[0] == target for f in found):
            return []
        x = tom_dec(app.rom, target)
        return [[target, len(x[0]), x[1], 'tomgs', entry[4]]] if x else []


# =====================================================================
#  Front Mission Series: Gun Hazard (SNES). Таблиця 1112 3-байтних вказівників (C7:D400) на ресурси
#  [тип 0x2k][дані]: k=0 — як є [u16 n][n]; 1 — RLE півбайтів (тайли 4bpp); 2 — маски нульових байтів
#  (групи 1/2/4 байти, необов'язкова заміна кольорів); 3/5 — LZSS (12-біт відстань, довжина 3..18);
#  4/6 — LZ з двома видами копій. 5 і 6 розпаковують «по два пікселі в байті» і переводять у 4bpp.
#  Ресурс не може перетинати межу банку (64 КБ). Гра при старті рахує суму всіх 16-бітних слів ROM
#  і порівнює зі словом за $FFAE, тож сума решти слів має бути 0: після кожної вставки її вирівнює
#  слово за $FFB6 (зарезервоване поле заголовка).
#  Декодер — E9:6FA2 (таблиця обробників E9:6FC0).
# =====================================================================
def gh_chunky2planar(b):
    out=bytearray()
    for t in range(0,len(b)-31,32):
        tl=bytearray(32)
        for r in range(8):
            px=[]
            for k in range(4):
                v=b[t+r*4+k]; px+= [v>>4, v&15]
            for pl in range(4):
                byte=0
                for p in px: byte=byte<<1|((p>>pl)&1)
                tl[(pl>>1)*16+r*2+(pl&1)]=byte
        out+=tl
    return bytes(out)
def gh_d_raw(d,o):
    n=struct.unpack_from('<H',d,o)[0]; return d[o+2:o+2+n],2+n
def gh_d_rle(d,o):
    w=struct.unpack_from('<H',d,o)[0]; nt=w>>5
    if nt==0: return None
    pos=o+2; ph=0; last=None; px=[]
    need=nt*64
    def nib():
        nonlocal pos,ph
        v=d[pos]
        if ph&1: r=v&15; pos+=1
        else: r=v>>4
        ph+=1; return r
    while len(px)<need:
        v=nib()
        if v!=last: last=v; px.append(v)
        else:
            n=nib()+1; px+= [last]*n
    px=px[:need]
    out=bytearray()
    for t in range(nt):
        tl=bytearray(32)
        for r in range(8):
            for c in range(8):
                p=px[t*64+r*8+c]
                for pl in range(4):
                    if (p>>pl)&1: tl[(pl>>1)*16+r*2+(pl&1)]|=0x80>>c
        out+=tl
    end=pos+(1 if ph&1 else 0)
    return bytes(out),end-o
def gh_d_mask(d,o):
    n=struct.unpack_from('<H',d,o)[0]
    if n==0 or n&31: return None
    f=d[o+2]; g=f&0x7f
    if g not in (1,2,4): return None
    pos=o+3; mp=None
    if f&0x80:
        mp=[]
        for b in d[pos:pos+8]: mp+=[b>>4,b&15]
        pos+=8
    groups=32//(8*g); out=bytearray()
    for t in range(n//32):
        buf=bytearray()
        for _ in range(groups):
            m=d[pos]; pos+=1
            for bit in range(8):
                if m>>bit&1: buf+=d[pos:pos+g]; pos+=g
                else: buf+=bytes(g)
        if mp:
            nb=bytearray(32)
            for r in range(8):
                for c in range(8):
                    p=sum(((buf[q*8+r]>>(7-c))&1)<<pl for pl,q in ((0,0),(1,2),(2,1),(3,3)))
                    p=mp[p]
                    for pl,q in ((0,0),(1,2),(2,1),(3,3)):
                        if p>>pl&1: nb[q*8+r]|=0x80>>c
            buf=nb
        tl=bytearray(32)
        for k in range(16): tl[2*k]=buf[k]; tl[2*k+1]=buf[16+k]
        out+=tl
    return bytes(out),pos-o
def gh_d_lzss(d,o):
    n=struct.unpack_from('<H',d,o)[0]; pos=o+2; out=bytearray()
    if n==0: return None
    while True:
        fl=d[pos]; pos+=1
        for b in range(8):
            if fl>>b&1:
                out.append(d[pos]); pos+=1
            else:
                b0,b1=d[pos],d[pos+1]; pos+=2
                L=(b1&15)+3; dist=b0|(b1>>4)<<8
                for _ in range(L):
                    s=len(out)-dist
                    out.append(out[s] if 0<=s<len(out) else 0)
                    if len(out)>=n: break
            if len(out)>=n: return bytes(out[:n]),pos-o
def gh_d_lz3(d,o):
    n=struct.unpack_from('<H',d,o)[0]; pos=o+2; out=bytearray()
    if n==0: return None
    fl=0; cnt=0
    def bit():
        nonlocal fl,cnt,pos
        if cnt==0: fl=d[pos]; pos+=1; cnt=8
        b=fl&1; fl>>=1; cnt-=1; return b
    while len(out)<n:
        if bit():
            out.append(d[pos]); pos+=1; continue
        if bit():
            b0,b1=d[pos],d[pos+1]
            if b1&7: L=(b1&7)+2; pos+=2
            else: L=d[pos+2]+1; pos+=3
            dist=b0|(b1>>3)<<8
        else:
            a=bit(); a=a<<1|bit(); L=a+3   # 3 incs
            dist=d[pos]; pos+=1
        for _ in range(L):
            s=len(out)-dist
            out.append(out[s] if 0<=s<len(out) else 0)
            if len(out)>=n: break
    return bytes(out[:n]),pos-o
def gh_decode(d,o):
    t=d[o]
    f={0:gh_d_raw,1:gh_d_rle,2:gh_d_mask,3:gh_d_lzss,4:gh_d_lz3,5:gh_d_lzss,6:gh_d_lz3}.get(t&15)
    if t>>4!=2 or not f: return None
    x=f(d,o+1)
    if not x: return None
    u,c=x
    if t&15 in (5,6): u=gh_chunky2planar(u)
    return u,c+1

def gh_planar2chunky(b):
    out=bytearray()
    for t in range(0,len(b),32):
        for r in range(8):
            px=[]
            for c in range(8):
                p=0
                for pl in range(4):
                    if b[t+(pl>>1)*16+r*2+(pl&1)]&(0x80>>c): p|=1<<pl
                px.append(p)
            for k in range(0,8,2): out.append(px[k]<<4|px[k+1])
    return bytes(out)
def gh_cands(d,i,head,prev,win,limit=48):
    n=len(d); res=[]
    if i+2>n: return res
    key=d[i]|d[i+1]<<8
    j=head.get(key,-1); k=0
    while j>=0 and i-j<=win and k<limit:
        L=2; m=min(n-i,256)
        while L<m and d[j+L]==d[i+L]: L+=1
        res.append((i-j,L)); j=prev[j]; k+=1
    return res
def gh_ins(d,i,head,prev):
    if i+1<len(d):
        key=d[i]|d[i+1]<<8; prev[i]=head.get(key,-1); head[key]=i
def gh_lz3_enc(d):
    n=len(d); INF=1<<60
    cost=[INF]*(n+1); cost[n]=0; how=[None]*(n+1)
    head={}; prev=[-1]*n; C=[None]*n
    for i in range(n):
        C[i]=gh_cands(d,i,head,prev,8191); gh_ins(d,i,head,prev)
    for i in range(n-1,-1,-1):
        best=9+cost[i+1]; bh=None
        cs=C[i]
        if cs:
            ms=max([L for dd,L in cs if dd<=255]+[0]); ma=max(L for dd,L in cs)
            ma=min(ma,n-i)
            ms=min(ms,n-i)
            for L in range(2,min(ma,9)+1):
                if L>=3 and L<=6 and ms>=L: c=12
                elif L>=3: c=18
                else: c=26
                v=c+cost[i+L]
                if v<best: best=v; bh=L
            if ma>9:
                for L in (ma,):
                    v=26+cost[i+L]
                    if v<best: best=v; bh=L
        cost[i]=best; how[i]=bh
    # emit
    bits=[];byts=[];out=bytearray(struct.pack('<H',n))
    flags=[];stream=[]  # interleave flag bytes lazily
    res=bytearray(); fpos=-1; fcnt=8
    def putbit(b):
        nonlocal fpos,fcnt
        if fcnt==8: fpos=len(res); res.append(0); fcnt=0
        if b: res[fpos]|=1<<fcnt
        fcnt+=1
    i=0
    while i<n:
        L=how[i]
        if L is None:
            putbit(1); res.append(d[i]); i+=1; continue
        cs=C[i]
        sh=[dd for dd,LL in cs if dd<=255 and LL>=L]
        if 3<=L<=6 and sh:
            putbit(0); putbit(0); a=L-3; putbit(a>>1&1); putbit(a&1); res.append(sh[0])
        else:
            dd=min(dd for dd,LL in cs if LL>=L)
            putbit(0); putbit(1)
            if 3<=L<=9: res+=bytes([dd&255,(dd>>8)<<3|(L-2)])
            else: res+=bytes([dd&255,(dd>>8)<<3,L-1])
        i+=L
    return bytes(out+res)
def gh_lzss_enc(d):
    n=len(d); INF=1<<60
    cost=[INF]*(n+1); cost[n]=0; how=[None]*(n+1)
    head={}; prev=[-1]*n; C=[None]*n
    for i in range(n):
        C[i]=gh_cands(d,i,head,prev,4095); gh_ins(d,i,head,prev)
    for i in range(n-1,-1,-1):
        best=9+cost[i+1]; bh=None
        if C[i]:
            ma=min(max(L for dd,L in C[i]),18,n-i)
            for L in range(3,ma+1):
                v=17+cost[i+L]
                if v<best: best=v; bh=L
        cost[i]=best; how[i]=bh
    res=bytearray(); fpos=-1; fcnt=8
    def putbit(b):
        nonlocal fpos,fcnt
        if fcnt==8: fpos=len(res); res.append(0); fcnt=0
        if b: res[fpos]|=1<<fcnt
        fcnt+=1
    i=0
    while i<n:
        L=how[i]
        if L is None: putbit(1); res.append(d[i]); i+=1; continue
        dd=min(dd for dd,LL in C[i] if LL>=L)
        putbit(0); res+=bytes([dd&255,(dd>>8)<<4|(L-3)]); i+=L
    return struct.pack('<H',n)+bytes(res)
def gh_rle_enc(d,low5=0):
    nt=len(d)//32; px=[]
    for t in range(nt):
        for r in range(8):
            for c in range(8):
                px.append(sum(((d[t*32+(pl>>1)*16+r*2+(pl&1)]>>(7-c))&1)<<pl for pl in range(4)))
    nib=[]; last=None; i=0
    while i<len(px):
        p=px[i]; j=i
        while j<len(px) and px[j]==p: j+=1
        L=j-i
        nib.append(p); last=p; L-=1
        while L>0:
            k=min(L,16); nib+= [p,k-1]; L-=k
        i=j
    if len(nib)&1: nib.append(0)
    return struct.pack('<H',nt<<5|low5)+bytes(nib[k]<<4|nib[k+1] for k in range(0,len(nib),2))
def gh_mask_enc(d):
    best=None
    for g in (1,2,4):
        out=bytearray(struct.pack('<H',len(d))+bytes([g]))
        for t in range(0,len(d),32):
            tl=d[t:t+32]; buf=bytes(tl[2*k] for k in range(16))+bytes(tl[2*k+1] for k in range(16))
            for q in range(0,32,8*g):
                m=0; dat=bytearray()
                for b in range(8):
                    ch=buf[q+b*g:q+b*g+g]
                    if any(ch): m|=1<<b; dat+=ch
                out.append(m); out+=dat
        if best is None or len(out)<len(best): best=bytes(out)
    return best
def gh_encode(t,u,meta=None):
    k=t&15
    if k==0: return bytes([t])+struct.pack('<H',len(u))+u
    if k==1: return bytes([t])+gh_rle_enc(u,(meta or {}).get('w5',0))
    if k==2: return bytes([t])+gh_mask_enc(u)
    if k in (3,5): return bytes([t])+gh_lzss_enc(gh_planar2chunky(u) if k==5 else u)
    if k in (4,6): return bytes([t])+gh_lz3_enc(gh_planar2chunky(u) if k==6 else u)
def gh_px(tl):
    return [[sum(((tl[(pl>>1)*16+r*2+(pl&1)]>>(7-c))&1)<<pl for pl in range(4)) for c in range(8)] for r in range(8)]
def gh_tile(px):
    tl=bytearray(32)
    for r in range(8):
        for c in range(8):
            p=px[r][c]
            for pl in range(4):
                if p>>pl&1: tl[(pl>>1)*16+r*2+(pl&1)]|=0x80>>c
    return tl
gh_ORDER=sorted(range(16),key=lambda v:(bin(v).count('1'),v))
def gh_mask_enc2(d,origmap=None):
    import collections
    P=[gh_px(d[t:t+32]) for t in range(0,len(d),32)]
    cnt=collections.Counter(p for t in P for row in t for p in row)
    maps=[None]
    used=[c for c,_ in cnt.most_common()]
    inv={c:gh_ORDER[k] for k,c in enumerate(used)}   # output colour -> stored code
    m=[0]*16
    for c,s in inv.items(): m[s]=c
    free=[s for s in range(16) if s not in inv.values()]
    rest=[c for c in range(16) if c not in inv]
    for s,c in zip(free,rest): m[s]=c
    maps.append(m)
    if origmap and len(set(origmap))==16: maps.append(list(origmap))
    best=None
    for mp in maps:
        if mp is None: src=d
        else:
            iv={c:s for s,c in enumerate(mp)}
            src=b''.join(gh_tile([[iv[p] for p in row] for row in t]) for t in P)
        for g in (1,2,4):
            out=bytearray(struct.pack('<H',len(d))+bytes([g|(0x80 if mp else 0)]))
            if mp: out+=bytes(mp[2*k]<<4|mp[2*k+1] for k in range(8))
            for t in range(0,len(src),32):
                tl=src[t:t+32]; buf=bytes(tl[2*k] for k in range(16))+bytes(tl[2*k+1] for k in range(16))
                for q in range(0,32,8*g):
                    mm=0; dat=bytearray()
                    for b in range(8):
                        ch=buf[q+b*g:q+b*g+g]
                        if any(ch): mm|=1<<b; dat+=ch
                    out.append(mm); out+=dat
            if best is None or len(out)<len(best): best=bytes(out)
    return best


_GH_TAB = 0x7D400
_GH_N = 1112


def gh_detect(rom):
    r = rom
    if len(r) < 0x300000 or bytes(r[0xFFC0:0xFFCA]) != b'GUN HAZARD':
        return False
    for i in (0, 1, _GH_N - 1):
        a = int.from_bytes(r[_GH_TAB + 3 * i:_GH_TAB + 3 * i + 3], 'little')
        if a < 0xC00000 or (r[a & 0x3FFFFF] >> 4) != 2:
            return False
    return True


def gh_scan(rom):
    if not gh_detect(rom):
        return []
    r = bytes(rom)
    out = []
    for i in range(_GH_N):
        p = _GH_TAB + 3 * i
        a = int.from_bytes(r[p:p + 3], 'little') & 0x3FFFFF
        t = r[a]
        if t & 15 == 0 or t & 15 > 6:
            continue                      # як є — не стиснено
        try:
            x = gh_decode(r, a)
        except IndexError:
            x = None
        if not x:
            continue
        m = {'i': i, 'refs': (p,), 't': t}
        if t & 15 == 1:
            m['w5'] = r[a + 1] & 31
        if t & 15 == 2 and r[a + 3] & 0x80:
            m['map'] = tuple(v for b in r[a + 4:a + 12] for v in (b >> 4, b & 15))
        out.append([a, len(x[0]), x[1], 'ghz', m])
    out.sort(key=lambda e: e[0])
    return out


def gh_pack(data, meta):
    t = meta['t']
    k = t & 15
    if k in (1, 2, 5, 6) and len(data) % 32:
        raise ValueError('розмір має бути кратний 32 байтам (тайли 4bpp)')
    if k == 2:
        return bytes([t]) + gh_mask_enc2(bytes(data), meta.get('map'))
    if len(data) > 0xFFFF:
        raise ValueError('завеликий ресурс')
    return gh_encode(t, bytes(data), meta)


def gh_fix_sum(rom):
    """Сума 16-бітних слів перших 3 МБ без слова $FFAE має бути 0 — вирівнюємо словом $FFB6."""
    n = min(len(rom), 0x300000) & ~1
    a = array('H')
    a.frombytes(bytes(rom[:n]))
    if sys.byteorder != 'little':
        a.byteswap()
    s = (sum(a) - a[0xFFAE // 2]) & 0xFFFF
    if not s:
        return False
    v = (a[0xFFB6 // 2] - s) & 0xFFFF
    struct.pack_into('<H', rom, 0xFFB6, v)
    return True


class SquareGHFmt(Fmt):
    """Gun Hazard: ресурси з таблиці вказівників — можна переносити (у межах одного банку)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        return None

    def go_check(self, dlg, tgt, blob):
        if (tgt >> 16) != ((tgt + len(blob) - 1) >> 16):
            return ('Перетин банку', 'Ресурс не може перетинати межу банку (64 КБ): гра читає його в межах '
                    'одного банку. Виберіть інше місце.')
        if len(dlg.entry) > 4 and dlg.entry[4] and tgt >= 0x400000:
            return ('Задалеко', 'HiROM не може бути більшим за 4 МБ.')
        return None

    def meta_lines(self, app, e):
        names = {1: 'RLE півбайтів', 2: 'маски нульових байтів', 3: 'LZSS', 4: 'LZ', 5: 'LZSS (тайли)', 6: 'LZ (тайли)'}
        return ['ресурс №%d з таблиці C7:D400, тип %02X (%s)' % (e[4]['i'], e[4]['t'], names.get(e[4]['t'] & 15, '?'))]

    def pack_for(self, rom, e, data):
        try:
            x = gh_decode(bytes(rom), e[0])
        except IndexError:
            x = None
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        if len(data) != e[1]:
            raise ValueError('розмір даних має лишитися %d байтів' % e[1])
        return gh_pack(data, e[4])

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                app.rom[p:p + 3] = (0xC00000 | target).to_bytes(3, 'little')
                n += 1
        return n

    def after_refs(self, app, entry, target, ptrs, data_len, state):
        return ', оновлено контрольну суму гри ($FFB6)' if gh_fix_sum(app.rom) else ''

    def reprobe(self, app, e):
        try:
            x = gh_decode(bytes(app.rom), e[0])
        except IndexError:
            x = None
        return [e[0], len(x[0]), x[1], 'ghz', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        try:
            x = gh_decode(bytes(app.rom), target)
        except IndexError:
            x = None
        return [[target, len(x[0]), x[1], 'ghz', entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_tables(rom, platform):
    if platform == 'gb':
        return f3_scan(rom)
    if platform != 'snes':
        return []
    return fm_scan(rom) or tom_scan(rom) or som_scan(rom) or gh_scan(rom)


def scan_full(rom, platform, opt):
    if platform != 'snes':
        return []
    if fm_table(rom) is not None or _SOM_SIG.search(bytes(rom)) or _TOM_SIG.search(bytes(rom)) or gh_detect(rom):
        return []
    if ff6_decoder(rom) is not None:
        return ff6_scan(rom)
    f5 = ff5_scan(rom)
    if f5:
        return f5
    sm = smrpg_scan(rom)
    if sm:
        return sm
    return ct_scan(rom)


def unpack(rom, e):
    if entry_fmt(e) == 'ghz':
        try:
            return gh_decode(bytes(rom), e[0])
        except IndexError:
            return None
    if entry_fmt(e) == 'tomgs':
        return tom_dec(rom, e[0])
    if entry_fmt(e) == 'tsp':
        return tsp_dec(rom, e[0], e[4]['tiles'])
    if entry_fmt(e) == 'f3z':
        x = f3_dec(rom, e[0], e[0] + e[2])
        return (x[0], e[2]) if x else None
    if entry_fmt(e) == 'somlz':
        return som_dec(rom, e[0], minsz=1)
    if entry_fmt(e) == 'fmlz':
        x = fm_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if entry_fmt(e) == 'fmtl':
        x = fmt_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if entry_fmt(e) == 'smrpg':
        return smrpg_decode(rom, e[0])
    if entry_fmt(e) == 'ff6':
        return ff6_decode(rom, e[0])
    if entry_fmt(e) == 'ff5':
        return ff5_decode(rom, e[0])
    return ct_decompress(rom, e[0], hdr=snes_copier_header(rom))


def pack(data, kind, meta):
    m = meta or {}
    if kind in ('tomgs', 'tsp') and m.get('n', m.get('tiles', 0) * 32) and len(data) != m.get('n', m.get('tiles', 0) * 32):
        raise ValueError('Розмір даних має лишитися %d байтів.' % m.get('n', m.get('tiles', 0) * 32))
    if kind == 'ghz':
        return gh_pack(data, m)
    if kind == 'tomgs':
        return tom_enc(data, m['h'])
    if kind == 'tsp':
        return tsp_enc(data, m.get('clen'))
    if kind == 'f3z':
        m = meta or {}
        if m.get('n') is not None and len(data) != m['n']:
            raise ValueError('Розмір даних має лишитися %d байтів.' % m['n'])
        return f3_enc(data, m.get('k', 0), m.get('clen'))
    if kind == 'somlz':
        return som_enc(data)
    if kind == 'fmlz':
        return fm_encode(data)
    if kind == 'fmtl':
        return fmt_encode(data)
    if kind == 'smrpg':
        return smrpg_encode(data)
    if kind == 'ff6':
        return ff6_encode(data)
    if kind == 'ff5':
        return ff5_encode(data)
    return ct_compress(data)


BEHAVIORS = {'ct': SquareCTFmt, 'ff6': SquareFF6Fmt, 'smrpg': SquareSMRPGFmt, 'ff5': SquareFF5Fmt,
             'fmlz': SquareFMFmt, 'fmtl': SquareFMFmt, 'somlz': SquareSoMFmt, 'f3z': SquareF3Fmt,
             'tomgs': SquareToMFmt, 'tsp': SquareToMFmt, 'ghz': SquareGHFmt}
