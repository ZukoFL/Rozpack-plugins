# -*- coding: utf-8 -*-
"""Плагін Rozpack. Arcade Zone: LZ Legend (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Arcade Zone (Legend)'
PLATFORMS = ('snes',)
ORDER = 79
FORMATS = {'azlz': 'Arcade Zone LZ (Legend)'}


# =====================================================================
#  Блок: [00 00][розмір BE][00 00][к-сть байтів-літер BE] + байти-літери + бітовий потік
#  (16-бітні слова, старший байт першим, біти від старшого). Біт 0 — байт із потоку літер;
#  біт 1 — повтор: 1 → 2 байти; 01 vvv → 3–10; 001 vvv → 11–18; 000 + байт літер → 19–274.
#  Відстань: байт літер ·16 + 4 біти, плюс 1 (до 4096). Останнє слово потоку може бути
#  обрізане до одного байта, якщо з нього потрібні лише старші 8 бітів.
#  Адреси: у коді (LDA #lo / STA $78 / LDA #банк / STA $7A) і в таблицях [lo][hi][банк][00].
# =====================================================================
_SIG = _re.compile(rb'\xa5\x78\x18\x69\x08\x00\x85\x7c\xe6\x78\xe6\x78\xb2\x78', _re.S)
_CODE = _re.compile(rb'\xa9(..)\x85\x78\xa9(.)\x00\x85\x7a', _re.S)


def _f2s(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def _s(off):
    return 0x8000 | (off & 0x7FFF), 0x80 | (off >> 15)


def az_decode(r, o, maxo=0x10000):
    try:
        if r[o] or r[o + 1] or r[o + 4] or r[o + 5]:
            return None
        size = r[o + 2] << 8 | r[o + 3]
        lit = r[o + 6] << 8 | r[o + 7]
        if not size or size > maxo or lit > size:
            return None
        lp = o + 8
        bp = o + 8 + lit
        st = [r[bp] << 8 | r[bp + 1], 16, bp + 2]

        def bit():
            w, nb, p = st
            b = (w >> 15) & 1
            w = (w << 1) & 0xFFFF
            nb -= 1
            if not nb:
                w = r[p] << 8 | r[p + 1]
                p += 2
                nb = 16
            st[0], st[1], st[2] = w, nb, p
            return b
        out = bytearray()
        while len(out) < size:
            if not bit():
                out.append(r[lp])
                lp += 1
                continue
            if bit():
                L = 2
            elif bit():
                v = 0
                for _ in range(3):
                    v = v << 1 | bit()
                L = v + 3
            elif bit():
                v = 0
                for _ in range(3):
                    v = v << 1 | bit()
                L = v + 11
            else:
                L = r[lp] + 19
                lp += 1
            d = r[lp]
            lp += 1
            for _ in range(4):
                d = d << 1 | bit()
            d += 1
            if d > len(out):
                return None
            for _ in range(L):
                out.append(out[-d])
        if lp != o + 8 + lit:
            return None
        w, nb, p = st
        end = (p - 2 + (1 if 16 - nb <= 8 else 2)) if nb < 16 else p - 2
        return bytes(out[:size]), end - o
    except IndexError:
        return None


def az_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    heads = {}
    last2 = {}
    best = [None] * n
    pbl = pbd = 0
    for i in range(n):
        bl = bd = 0
        if True:
            key = d[i:i + 3]
            if len(key) == 3:
                tries = 0
                for s0 in reversed(heads.get(key, ())):
                    if i - s0 > 4096 or tries > 512:
                        break
                    tries += 1
                    lim = min(274, n - i)
                    if bl >= 3 and (bl >= lim or d[s0 + bl] != d[i + bl]):
                        continue
                    L = 3
                    while L < lim and d[s0 + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bd = L, i - s0
                        if L == lim:
                            break
            if bl < 2:
                s0 = last2.get(d[i:i + 2])
                if s0 is not None and i - s0 <= 4096 and i + 1 < n:
                    bl, bd = 2, i - s0
        best[i] = (bl, bd)
        pbl, pbd = bl, bd
        if i + 3 <= n:
            heads.setdefault(d[i:i + 3], []).append(i)
        if i + 2 <= n:
            last2[d[i:i + 2]] = i
    def mcost(L):
        return 14 if L == 2 else 18 if L <= 10 else 19 if L <= 18 else 24
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = None
        bl, bd = best[i]
        cand = range(2, bl + 1) if bl <= 40 else list(range(2, 41)) + [bl]
        for L in cand:
            v = cost[i + L] + mcost(L)
            if v < c:
                c, h = v, (L, bd)
        cost[i] = c
        how[i] = h
    lits = bytearray()
    bits = []
    i = 0
    while i < n:
        h = how[i]
        if h is None:
            bits.append(0)
            lits.append(d[i])
            i += 1
            continue
        L, dist = h
        bits.append(1)
        if L == 2:
            bits.append(1)
        elif L <= 10:
            bits += [0, 1] + [(L - 3) >> k & 1 for k in (2, 1, 0)]
        elif L <= 18:
            bits += [0, 0, 1] + [(L - 11) >> k & 1 for k in (2, 1, 0)]
        else:
            bits += [0, 0, 0]
            lits.append(L - 19)
        dm = dist - 1
        lits.append(dm >> 4)
        bits += [dm >> k & 1 for k in (3, 2, 1, 0)]
        i += L
    words = bytearray()
    for k in range(0, len(bits), 16):
        chunk = bits[k:k + 16]
        v = 0
        for b in chunk:
            v = v << 1 | b
        v <<= 16 - len(chunk)
        if len(chunk) <= 8 and k + 16 >= len(bits):
            words.append(v >> 8)
        else:
            words += bytes((v >> 8, v & 0xFF))
    if not words:
        words = bytearray(1)
    return bytes((0, 0, n >> 8, n & 0xFF, 0, 0, len(lits) >> 8, len(lits) & 0xFF)) + bytes(lits) + bytes(words)


def az_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    body = r[hdr:] if hdr else r
    if not _SIG.search(body):
        return []
    found = {}
    for o in range(len(body) - 8):
        if body[o] == 0 and body[o + 1] == 0 and body[o + 4] == 0 and body[o + 5] == 0 and (body[o + 2] or body[o + 3]):
            x = az_decode(body, o)
            if x:
                found[o] = x
    refs = {}
    for m in _CODE.finditer(body):
        o = _f2s(m.group(2)[0] << 16 | m.group(1)[0] | m.group(1)[1] << 8)
        if o in found:
            refs.setdefault(o, []).append(('c', hdr + m.start() + 1, hdr + m.start() + 6))
    for o in found:
        a, b = _s(o)
        pat = bytes((a & 0xFF, a >> 8, b, 0))
        i = body.find(pat)
        while i >= 0:
            refs.setdefault(o, []).append(('t', hdr + i, 0))
            i = body.find(pat, i + 1)
    res = []
    end = -1
    # спершу блоки з вказівниками, потім решта, без перекриттів
    order = sorted(found, key=lambda o: (o not in refs, o))
    taken = []
    for o in order:
        x = found[o]
        if any(a < o + x[1] and o < b for a, b in taken):
            continue
        if o not in refs and x[1] < 16:
            continue
        taken.append((o, o + x[1]))
        res.append([hdr + o, len(x[0]), x[1], 'azlz', {'refs': tuple(refs.get(o, ()))}])
    res.sort()
    return res


class AZFmt(Fmt):
    """Legend: адреси блоків у коді й таблицях — блок можна переносити (якщо вказівник знайдено)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        a, b = _s(target - snes_copier_header(app.rom))
        n = 0
        for k, p, q in self._refs(entry):
            if p not in ptrs:
                continue
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = a >> 8
            if k == 't':
                app.rom[p + 2] = b
            else:
                app.rom[q] = b
            n += 1
        if target != entry[0] and n == len(self._refs(entry)):
            # старий блок більше ніхто не читає — затираємо, щоб сканер не показував його вдруге
            app.rom[entry[0]:entry[0] + entry[2]] = b'\xff' * entry[2]
        return n

    def reprobe(self, app, e):
        x = az_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'azlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = az_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'azlz', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'snes' and _SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return az_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return az_decode(rom, e[0])


def pack(data, kind, meta):
    return az_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = az_decode(rom, off)
    return x if x else None


BEHAVIORS = {'azlz': AZFmt}
