"""Плагін Rozpack. Bram Stoker's Dracula (Game Boy): LZ тайлів, карт рівнів і екранів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "Bram Stoker's Dracula (GB)"
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'drlz': 'Dracula LZ: тайли', 'drmp': 'Dracula LZ: карта рівня', 'drsc': 'Dracula LZ: екран (карта + тайли)'}

# =====================================================================
#  Потік: байт c < $80 — c+1 байтів як є; c ≥ $80 — [c][n]: n байтів з відстані $100 - c (1–128); n = 0 — кінець.
#  Де лежать потоки:
#   • таблиця рівнів (записи по 16 байтів з початку банку): [банк][тайли][банк][карта: 6 байтів заголовка
#     (ширина × висота / 2 — розмір) + потік][банк][таблиця спрайтів: перше слово — потік у банку 7];
#   • екрани: [висота][карта 20 × висота][тайли], на запис указують трійки [адреса][банк];
#   • LD A,банк / … / LD HL,потік / LD DE,$C7B3 / CALL розпаковувача.
#  Розмір розпакованих даних задає гра, тож він має лишитися тим самим. Блоки, на які вказують лише
#  трійки з банком, можна переносити в будь-який банк.
# =====================================================================
_DR_SIG = bytes.fromhex('4ecb79200b23410 42a121305 20fa18f0'.replace(' ', ''))


def dr_decode(r, q, maxo=0x8000):
    out = bytearray()
    try:
        while True:
            c = r[q]
            if not c & 0x80:
                n = c + 1
                if q + 1 + n > len(r):
                    return None
                out += r[q + 1:q + 1 + n]
                q += 1 + n
            else:
                L = r[q + 1]
                q += 2
                if not L:
                    return bytes(out), q
                s = len(out) - (0x100 - c)
                if s < 0:
                    return None
                for i in range(L):
                    out.append(out[s + i])
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def dr_encode(data):
    d = bytes(data)
    N = len(d)
    ml = [0] * N
    md = [0] * N
    chains = {}
    for i in range(N):
        if i + 2 <= N:
            key = d[i:i + 2]
            ch = chains.get(key)
            if ch:
                lim = min(255, N - i)
                bl = 0
                for s in reversed(ch):
                    if i - s > 128:
                        break
                    if bl >= 2 and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = 2
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, ml[i], md[i] = L, L, i - s
                        if L == lim:
                            break
                ch.append(i)
            else:
                chains[key] = [i]
    INF = 1 << 60
    # стан: A[i] — найкраща вартість від i; серія літералів довжиною до 128 — 1 + k байтів
    A = [INF] * (N + 1)
    how = [None] * (N + 1)
    A[N] = 2
    for i in range(N - 1, -1, -1):
        best, h = INF, None
        for k in range(1, min(128, N - i) + 1):
            v = 1 + k + A[i + k]
            if v < best:
                best, h = v, ('l', k)
        for L in range(2, ml[i] + 1):
            v = 2 + A[i + L]
            if v < best:
                best, h = v, ('m', L)
        A[i], how[i] = best, h
    out = bytearray()
    i = 0
    while i < N:
        h = how[i]
        if h[0] == 'l':
            out.append(h[1] - 1)
            out += d[i:i + h[1]]
            i += h[1]
        else:
            out += bytes((0x100 - md[i], h[1]))
            i += h[1]
    out += b'\xff\x00'
    return bytes(out)


def _dr_off(r, b, a):
    nb = len(r) // 0x4000
    return b * 0x4000 + a - 0x4000 if 0 < b < nb and 0x4000 <= a < 0x8000 else None


def _dr_ok(r, o, size=None, mul=None):
    if o is None or o >= len(r):
        return None
    x = dr_decode(r, o, 0x4000)
    if not x or (x[1] - 1) // 0x4000 != o // 0x4000:
        return None
    n = len(x[0])
    if size is not None and n != size:
        return None
    if mul and (not n or n % mul):
        return None
    return x


def dr_scan(rom):
    r = bytes(rom)
    if r.find(_DR_SIG, 0, 0x4000) < 0:
        return []
    nb = len(r) // 0x4000
    ents = {}

    def add(o, kind, size, end, ref, meta=None):
        e = ents.setdefault(o, [kind, size, end, set(), meta or {}])
        e[3].add(ref)

    for b in range(1, nb):
        base = b * 0x4000
        good = []
        for i in range(64):
            q = base + 16 * i
            rec = r[q:q + 16]
            t = _dr_off(r, rec[0], rec[1] | rec[2] << 8)
            m = _dr_off(r, rec[3], rec[4] | rec[5] << 8)
            xt = _dr_ok(r, t, mul=16)
            xm = _dr_ok(r, m + 6, size=r[m] * r[m + 1] // 2) if m is not None and m + 6 < len(r) else None
            if not (xt and xm):
                break
            good.append((q, t, xt, m, xm, rec))
        if len(good) < 2:
            continue
        for q, t, xt, m, xm, rec in good:
            add(t, 'drlz', len(xt[0]), xt[1], ('blh', q))
            add(m, 'drmp', len(xm[0]), xm[1], ('blh', q + 3))
            sp = _dr_off(r, rec[6], rec[7] | rec[8] << 8)
            if sp is not None:
                s7 = _dr_off(r, 7, r[sp] | r[sp + 1] << 8)
                xs = _dr_ok(r, s7, mul=16)
                if xs:
                    add(s7, 'drlz', len(xs[0]), xs[1], ('w', sp))
    for p in range(0, len(r) - 3):
        o = _dr_off(r, r[p + 2], r[p] | r[p + 1] << 8)
        if o is None:
            continue
        h = r[o]
        if not 1 <= h <= 32:
            continue
        x1 = _dr_ok(r, o + 1, size=20 * h)
        if not x1:
            continue
        x2 = _dr_ok(r, x1[1], mul=16)
        if not x2:
            continue
        add(o, 'drsc', 20 * h + len(x2[0]), x2[1], ('lhb', p), {'nmap': 20 * h, 'ntil': len(x2[0])})
    for m in _re.finditer(rb'\x3e(.)\xe0\xfe\xea\x50\x21\x21(..)\x11\xb3\xc7\xcd\x68\x12', r, _re.S):
        o = _dr_off(r, m.group(1)[0], m.group(2)[0] | m.group(2)[1] << 8)
        x = _dr_ok(r, o, mul=16)
        if x:
            add(o, 'drlz', len(x[0]), x[1], ('w', m.start() + 8))
    out = []
    last = -1
    for o in sorted(ents):
        kind, size, end, refs, meta = ents[o]
        if o < last:
            continue
        meta = dict(meta, n=size, refs=tuple(sorted(refs)))
        if kind == 'drmp':
            meta['hdr'] = r[o:o + 6]
        out.append([o, size, end - o, kind, meta])
        last = end
    return out


def dr_unpack(r, e):
    k = e[3]
    m = e[4] or {}
    o = e[0]
    if k == 'drlz':
        x = dr_decode(r, o)
        return (x[0], x[1] - o) if x else None
    if k == 'drmp':
        x = dr_decode(r, o + 6)
        return (x[0], x[1] - o) if x else None
    x1 = dr_decode(r, o + 1)
    if not x1:
        return None
    x2 = dr_decode(r, x1[1])
    return (x1[0] + x2[0], x2[1] - o) if x2 else None


class DRFmt(Fmt):
    """Блок, на який указують лише трійки з номером банку, можна перенести в будь-який банк."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return list(m.get('refs', ()))

    def _movable(self, e):
        rs = self._refs(e)
        return bool(rs) and all(k in ('blh', 'lhb') for k, p in rs)

    def pointers(self, app, e):
        return [p for k, p in self._refs(e)] if self._movable(e) else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._movable(dlg.entry)

    def in_place_why(self, dlg):
        return 'адреса записана в коді або в таблиці без номера банку'

    def bank_size(self, dlg):
        return 0x4000

    def _bank_free(self, app, bk, n):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        while z > lo and app.rom[z - 1] in (0xFF, 0x00):
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = (z + 16 + 15) & ~15
        return t if t + n <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._movable(e):
            return None
        n = len(dlg.blob())
        for b in [e[0] // 0x4000] + list(range(1, len(app.rom) // 0x4000)):
            t = self._bank_free(app, b, n)
            if t is not None:
                return t
        return None

    def end_target(self, dlg):
        t = self.free_target(dlg)
        if t is not None or not self._movable(dlg.entry):
            return t if t is not None else dlg.entry[0]
        return len(dlg.app.rom)

    def rom_limit(self, dlg):
        return 0x200000, '2 МБ (MBC1)'

    def post_write(self, app, entry, target, state):
        # ROM збільшився — доповнюємо до степеня двійки й виправляємо розмір і контрольну суму заголовка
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

    def _problem(self, dlg, tgt):
        e = dlg.entry
        n = len(dlg.blob())
        if tgt == e[0]:
            return None
        if not self._movable(e):
            return 'Цей блок можна замінити лише на тому ж місці: його адреса записана без номера банку.'
        bk = tgt // 0x4000
        if bk == 0 or (tgt + n - 1) // 0x4000 != bk:
            return 'Блок має лежати в одному банку, 1 і далі.'
        if bk == 0x20 or bk == 0x40 or bk == 0x60 or bk > 0x7F:
            return 'MBC1 не вмикає банки $20, $40, $60 і далі за $7F.'
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал. ' % (len(blob) - dlg.entry[2])
                    + ('Вставте блок у вільне місце.' if self._movable(dlg.entry) else 'Перенести його не можна.'))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        kinds = dict((p, k) for k, p in self._refs(entry))
        for p in ptrs:
            if kinds.get(p) == 'lhb':
                app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8, target >> 14))
            else:
                app.rom[p:p + 3] = bytes((target >> 14, a & 0xFF, a >> 8))
        return len(ptrs)

    def reprobe(self, app, e):
        x = dr_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and bytes(rom).find(_DR_SIG, 0, 0x4000) >= 0


def scan_tables(rom, platform):
    return dr_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return dr_unpack(rom, e)


def pack(data, kind, meta):
    data = bytes(data)
    m = meta or {}
    n = m.get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає гра.' % n)
    if kind == 'drlz':
        return dr_encode(data)
    if kind == 'drmp':
        hdr = m.get('hdr')
        if hdr is None:
            raise ValueError('Немає заголовка карти.')
        return bytes(hdr) + dr_encode(data)
    nm = m['nmap']
    return bytes((nm // 20,)) + dr_encode(data[:nm]) + dr_encode(data[nm:])


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {k: DRFmt for k in FORMATS}
