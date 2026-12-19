"""Плагін Rozpack. Square: Final Fantasy VI Advance (GBA) — LZSS як у SNES-версії FF6.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import bisect

API = 1
NAME = 'Square: Final Fantasy VI Advance (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ff6a': 'Square LZSS (FF6 Advance)'}

# =====================================================================
#  Той самий LZSS, що в SNES-версії (2 байти розміру разом із ними, кільце 2 КБ із $7DE, прапорці від молодшого біта,
#  1 — байт як є, 0 — слово: позиція & $7FF, довжина (слово >> 11) + 3). Розпаковувач — $08137820 (шукаю за кодом).
#  Дані лежать як у SNES-ROM: банки C0–FF → $400000–$7FFFFF (80–BF → $000000–$3FFFFF), і вказують на них
#  ті самі таблиці 16-бітних зсувів і 3-байтових адрес. Таблиці шукаю так само, як для SNES: сусідні записи
#  мають відрізнятися рівно на розмір блоку. Ще — 32-бітні адреси в літералах коду перед викликом розпаковувача.
#  ROM уже 8 МБ і 3-байтові адреси далі не сягають, тож перенести блок можна лише в порожнє (FF) місце.
# =====================================================================
_FF6A_DEC = _re.compile(rb'\x03\x1c\x00\x20\x82\x46\x81\x46.\x4f\x1a\x78\x58\x78\x00\x02\x12\x18\x00\x92', _re.S)
_ABS = -0x800000                  # 3-байтова адреса SNES (банк ≥ $80) → зсув у ROM GBA


def _bl_sites(r, target):
    """Адреси інструкцій BL на target (Thumb)."""
    out = []
    h = array('H')
    h.frombytes(r[:len(r) & ~1])
    if sys.byteorder == 'big':
        h.byteswap()
    lim = min(len(h) - 1, 0x400000 // 2)
    for i in range(lim):
        a = h[i]
        if a & 0xF800 == 0xF000:
            b = h[i + 1]
            if b & 0xF800 == 0xF800:
                off = ((a & 0x7FF) << 12) | ((b & 0x7FF) << 1)
                if off & 0x400000:
                    off -= 0x800000
                if i * 2 + 4 + off == target:
                    out.append(i * 2)
    return out


def ff6a_decode(rom, off, max_out=0x10000):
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


def ff6a_encode(data, pre=2048, ff5=False):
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
    dmax, depth = (2048, 1024) if ff5 else (2047, 1024)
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


def ff6a_scan(rom):
    """[(блок, [(позиція, ширина|'g', база)])] — таблиці зсувів/адрес (як у SNES-версії) і літерали коду ARM."""
    r0 = bytes(rom)
    m = _FF6A_DEC.search(r0, 0, 0x400000)
    if not m:
        return []
    dec = m.start() - 12                  # початок функції (PUSH) — за 12 байтів до знайденого шматка
    hdr = 0
    rom = r0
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
            x = ff6a_decode(body, o) if 0 <= o < nb else None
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
                    if not 0 <= t_ < nb or (w == 3 and B != _ABS and V[x] >= 0x400000):
                        return False
                    z_ = sane(t_)
                    return bool(z_) and not z_[0] & 15
                if cnt >= 5:
                    while i > 0 and (V[i - 1] == V[i] or loose(i - 1)):
                        i -= 1
                    while j + 1 < m and (V[j + 1] == V[j] or loose(j + 1)):
                        j += 1
                absol = w == 3 and B == _ABS
                strong = absol or cnt >= 8 or not B & 0xFFFF or 0 <= B - (tp + cnt * w) <= 16
                good = [x for x in range(i, j + 1) if sane(B + V[x])]
                if cnt >= 5 and strong and len(good) >= 0.8 * cnt:
                    if absol:          # абсолютні адреси: беремо й сусідні записи HiROM
                        while i > 0 and body[ph + (i - 1) * w + 2] >= 0x80:
                            i -= 1
                        while j + 1 < m and body[ph + (j + 1) * w + 2] >= 0x80:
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
    for site in _bl_sites(body, dec):
        for q in range(site - 2, max(0, site - 24), -2):
            h = body[q] | body[q + 1] << 8
            if h & 0xFF00 == 0x4800:                       # LDR r0,[pc,#imm]
                lit = ((q + 4) & ~3) + (h & 0xFF) * 4
                if lit + 4 <= nb:
                    v = int.from_bytes(body[lit:lit + 4], 'little')
                    if 0x08000000 <= v < 0x08000000 + nb:
                        o = v - 0x08000000
                        x = sane(o)
                        if x:
                            found.setdefault(o, []).append((lit, 'g', 0))
                break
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
    return sorted([hdr + o, sane(o)[0], sane(o)[1], 'ff6a', tuple(tuple(r) for r in refs if not inside(r[0]))]
                  for o, e, refs in res)


class FF6AFmt(Fmt):
    """Вказівники з таблиць і коду, знайдені під час сканування (у мета-даних блока)."""
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(r[0] for r in self._refs(e))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def _only_g(self, e):
        refs = self._refs(e)
        return bool(refs) and all(r[1] == 'g' for r in refs)

    def _range(self, dlg):
        if self._only_g(dlg.entry):            # лише 32-бітні адреси в коді — можна й у кінець ROM (до 32 МБ)
            return 0, 0x2000000
        lo, hi = 0, min(len(dlg.app.rom), 0x800000)
        for r in self._refs(dlg.entry):
            if r[1] in (2, 23):                # 16-бітний зсув від бази: блок має лежати в межах 64 КБ від неї
                lo, hi = max(lo, r[2]), min(hi, r[2] + 0x10000)
            elif r[1] == 3 and r[2] != _ABS:
                lo = max(lo, r[2])
        return lo, hi

    def free_target(self, dlg):
        lo, hi = self._range(dlg)
        rom = dlg.app.rom
        need = len(dlg.blob()) + 2
        i = rom.find(b'\xff' * need, lo, hi)
        if i < 0:
            return None
        i += 1                                  # байт FF перед блоком — щоб не злипся з кінцем попереднього
        return i

    def end_target(self, dlg):
        if self._only_g(dlg.entry):
            return (len(dlg.app.rom) + 3) & ~3
        return self.free_target(dlg)

    def rom_limit(self, dlg):
        if self._only_g(dlg.entry):
            return 0x2000000, '32 МБ'
        return 0x800000, '8 МБ (3-байтові адреси гри далі не сягають)'

    def _problem(self, dlg, tgt, n):
        e = dlg.entry
        if tgt == e[0]:
            return None
        lo, hi = self._range(dlg)
        if not lo <= tgt or tgt + n > hi:
            return 'Таблиця гри дозволяє перенести блок лише в межах %s–%s.' % (hx(lo), hx(hi - 1))
        if tgt < len(dlg.app.rom) and bytes(dlg.app.rom[tgt:tgt + n]) != b'\xff' * min(n, len(dlg.app.rom) - tgt):
            return 'Нове місце зайняте: потрібна ділянка, заповнена FF.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt, len(dlg.blob()))
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt, len(blob))
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2] and not self._refs(dlg.entry):
            return ('Не поміщається', 'Стиснені дані довші за оригінал, а вказівників на блок не знайдено.')
        return None

    def repoint(self, app, entry, target, ptrs):
        t = target
        done = 0
        for r in self._refs(entry):
            if r[0] not in ptrs:
                continue
            p, w, b = r
            if w == 'g':
                app.rom[p:p + 4] = (0x08000000 + t).to_bytes(4, 'little')
            elif w == 3:
                v = t - b
                app.rom[p:p + 3] = (v & 0xFFFFFF).to_bytes(3, 'little')
            else:
                if not 0 <= t - b < 0x10000:
                    continue
                app.rom[p:p + 2] = (t - b).to_bytes(2, 'little')
                if w == 23:
                    app.rom[p + 2] = 0
            done += 1
        return done

    def reprobe(self, app, e):
        r = ff6a_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'ff6a', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = ff6a_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'ff6a', entry[4] if len(entry) > 4 else None]] if r else []


def detect(rom, platform):
    return platform == 'gba' and bool(_FF6A_DEC.search(bytes(rom), 0, 0x400000))


def _lz77_extra(rom):
    """LZ77 BIOS із вказівником, розмір не кратний 32 (ресурси GBA-версії з власним заголовком) —
    стандартний фільтр сканування їх відкидає."""
    r = bytes(rom)
    a = array('I')
    a.frombytes(r[:len(r) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    for t in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + len(r) and not w & 3}):
        if t + 4 > len(r) or r[t] != 0x10:
            continue
        n = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
        if n % 32 == 0 or n < 32:
            continue
        b = bios_probe(r, t, 0x40000, strict=True)
        if b and b[2] == 'lz77':
            out.append([t, b[0], b[1], 'lz77', None])
    return out


def scan_tables(rom, platform):
    if platform != 'gba':
        return []
    res = ff6a_scan(rom)
    have = [(e[0], e[0] + e[2]) for e in res]
    for e in _lz77_extra(rom):
        if not any(a <= e[0] < b or e[0] <= a < e[0] + e[2] for a, b in have):
            res.append(e)
    return sorted(res, key=lambda e: e[0])


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ff6a_decode(rom, e[0])


def pack(data, kind, meta):
    return ff6a_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    r = ff6a_decode(rom, off)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'ff6a': FF6AFmt}
