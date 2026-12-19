"""Плагін Rozpack. Street Fighter II (Game Boy): тайли й карти з масками нулів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Street Fighter II (GB)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'sf2m': 'Street Fighter II GB: маски нулів і XOR (тайли, карти)'}

# =====================================================================
#  Блок: [режим][кількість частин lo hi][зсув таблиці типів lo hi] + дані + таблиця типів.
#  n = режим & $0F (0–2): частина — 16 << n байтів, маска — частина / 8 байтів (біти від молодшого:
#  1 — байт із потоку, 0 — нуль). Тип частини — 2 біти (n > 0) або 1 біт (n = 0: 1 → тип 1, 0 → тип 2),
#  від молодших бітів:
#    0 — нулі; 1 — маска; 2 — маска, потім у кожному тайлі рядок ^= попередній рядок;
#    3 — режим < $10: частина як є; інакше маска, потім кожен байт ^= попередній.
#  Блоки беруться з таблиці гри (банк, адреса, куди) — переносяться в будь-який банк;
#  блоки з адресою в коді — лише на місці.
# =====================================================================
_SF_LOAD = _re.compile(rb'\x4f\xfa\x00\x40\xf5\x3e(.)\xea\x00\x21\x69\x26\x00\x44\x29\x29\x09\x01(..)\x09\x2a', _re.S)
_SF_DEC = bytes.fromhex('d55d542ae0942ae0922ae0932a4f2a47e56b62097de0907ce091e1d13e01e095')


def sf_dec(r, o):
    """(дані, кінець даних, кінець таблиці типів) або None."""
    try:
        m = r[o]
        cnt = r[o + 1] | r[o + 2] << 8
        toff = r[o + 3] | r[o + 4] << 8
        n = m & 0x0F
        if n > 2 or cnt == 0 or toff < 5:
            return None
        U = 16 << n
        MB = U // 8
        p = o + 5
        tp = o + toff
        lim = min(len(r), (o // 0x4000 + 1) * 0x4000)
        out = bytearray()
        for tc in range(cnt):
            if n:
                t = (r[tp + tc // 4] >> (2 * (tc % 4))) & 3
            else:
                t = 1 if (r[tp + tc // 8] >> (tc % 8)) & 1 else 2
            if t == 0:
                out += bytes(U)
                continue
            if t == 3 and m < 0x10:
                out += r[p:p + U]
                p += U
                continue
            mask = int.from_bytes(r[p:p + MB], 'little')
            p += MB
            b = bytearray(U)
            for k in range(U):
                if mask >> k & 1:
                    b[k] = r[p]
                    p += 1
            if t == 2:
                for h in range(0, U, 16):
                    for i in range(2, 16):
                        b[h + i] ^= b[h + i - 2]
            elif t == 3:
                for i in range(1, U):
                    b[i] ^= b[i - 1]
            out += b
            if p > lim:
                return None
        tend = tp + (cnt * (2 if n else 1) + 7) // 8
        if p > lim or tend > lim:
            return None
        return bytes(out), p, tend
    except IndexError:
        return None


def _mask_enc(b):
    mask = 0
    lit = bytearray()
    for k, v in enumerate(b):
        if v:
            mask |= 1 << k
            lit.append(v)
    return mask.to_bytes(len(b) // 8, 'little') + bytes(lit)


def sf_enc(data, mode):
    n = mode & 0x0F
    U = 16 << n
    if len(data) % U or not data:
        raise ValueError('Розмір даних має бути кратним %d байтам.' % U)
    cnt = len(data) // U
    body = bytearray()
    types = []
    for u in range(cnt):
        b = bytes(data[u * U:(u + 1) * U])
        opts = []
        if n and not any(b):
            opts.append((0, b''))
        opts.append((1, _mask_enc(b)))
        d2 = bytearray(b)
        for h in range(0, U, 16):
            for i in range(15, 1, -1):
                d2[h + i] ^= d2[h + i - 2]
        opts.append((2, _mask_enc(d2)))
        if n:
            if mode < 0x10:
                opts.append((3, b))
            else:
                d3 = bytearray(b)
                for i in range(U - 1, 0, -1):
                    d3[i] ^= d3[i - 1]
                opts.append((3, _mask_enc(bytes(d3))))
        t, enc = min(opts, key=lambda x: len(x[1]))
        types.append(t)
        body += enc
    tb = bytearray()
    if n:
        for i in range(0, cnt, 4):
            v = 0
            for j, t in enumerate(types[i:i + 4]):
                v |= t << (2 * j)
            tb.append(v)
    else:
        for i in range(0, cnt, 8):
            v = 0
            for j, t in enumerate(types[i:i + 8]):
                if t == 1:
                    v |= 1 << j
            tb.append(v)
    toff = 5 + len(body)
    if toff > 0xFFFF:
        raise ValueError('Блок задовгий.')
    return bytes((mode, cnt & 0xFF, cnt >> 8, toff & 0xFF, toff >> 8)) + bytes(body) + bytes(tb)


def _info(r):
    m = _SF_LOAD.search(r, 0, 0x4000)
    if not m or r.find(_SF_DEC, 0, 0x4000) < 0:
        return None
    tbk = m.group(1)[0]
    ta = m.group(2)[0] | m.group(2)[1] << 8
    return m.start(), m.start() + 0x2C, tbk * 0x4000 + (ta & 0x3FFF)


def sf_scan(rom):
    r = bytes(rom)
    inf = _info(r)
    if not inf:
        return []
    ent, dent, tab = inf
    nb = len(r) // 0x4000
    blocks = {}

    def add(o, ref, kind):
        if o in blocks:
            blocks[o][1].append((kind, ref))
            return
        x = sf_dec(r, o)
        if not x or x[1] != o + (r[o + 3] | r[o + 4] << 8):
            return
        blocks[o] = [x, [(kind, ref)]]

    bad = 0
    i = 0
    while bad < 6 and tab + 5 * i + 5 <= len(r):
        q = tab + 5 * i
        bk, a = r[q], r[q + 1] | r[q + 2] << 8
        i += 1
        if 0 < bk < nb and 0x4000 <= a < 0x8000:
            o = bk * 0x4000 + (a & 0x3FFF)
            n0 = len(blocks)
            had = o in blocks
            add(o, q, 't')
            if had or len(blocks) > n0:
                bad = 0
                continue
        bad += 1
    # прямі виклики: LD HL,адреса / LD DE,куди / CALL (через вектор або напряму)
    tgts = [dent]
    for mv in _re.finditer(rb'\xc3' + _re.escape(bytes((dent & 0xFF, dent >> 8))), r[:0x400]):
        tgts.append(mv.start())
    for t in tgts:
        for mc in _re.finditer(rb'\x21(..)\x11..\xcd' + _re.escape(bytes((t & 0xFF, t >> 8))), r, _re.S):
            s = mc.start()
            a = mc.group(1)[0] | mc.group(1)[1] << 8
            if s >= 0x4000 and 0x4000 <= a < 0x8000:
                add((s // 0x4000) * 0x4000 + (a & 0x3FFF), s + 1, 'c')
    out = []
    last = -1
    for o in sorted(blocks):
        x, refs = blocks[o]
        if o < last:
            continue
        out.append([o, len(x[0]), x[2] - o, 'sf2m', {'mode': r[o], 'n': len(x[0]), 'refs': refs}])
        last = x[2]
    return out


class SFFmt(Fmt):
    WARN_BIGGER = True

    def _refs(self, e):
        return [tuple(x) for x in (e[4] or {}).get('refs', [])]

    def _movable(self, e):
        refs = self._refs(e)
        return bool(refs) and all(k == 't' for k, _ in refs)

    def pointers(self, app, e):
        return [p for _, p in self._refs(e)]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._movable(dlg.entry)

    def in_place_why(self, dlg):
        return 'адреса записана в коді гри'

    def _bank_free(self, app, bk, n):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        fill = app.rom[hi - 1]
        if fill not in (0x00, 0xFF):
            return None
        while z > lo and app.rom[z - 1] == fill:
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = z + 32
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
        return 0x80000, '512 КБ (гра перемикає лише банки до $1F)'

    def post_write(self, app, entry, target, state):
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

    def _problem(self, dlg, tgt, n):
        e = dlg.entry
        if tgt == e[0]:
            return None
        if not self._movable(e):
            return 'Цей блок можна замінити лише на тому ж місці: його адреса записана в коді гри.'
        bk = tgt // 0x4000
        if bk == 0 or (tgt + n - 1) // 0x4000 != bk:
            return 'Блок має лежати в одному банку, 1 і далі.'
        if bk > 0x1F:
            return 'Гра перемикає лише банки до $1F (ROM до 512 КБ).'
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий блок: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt, len(dlg.blob()))
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt, len(blob))
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал. ' % (len(blob) - dlg.entry[2])
                    + ('Вставте блок у вільне місце.' if self._movable(dlg.entry) else 'Перенести його не можна.'))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        for p in ptrs:
            app.rom[p:p + 3] = bytes((target >> 14, a & 0xFF, a >> 8))
        return len(ptrs)

    def reprobe(self, app, e):
        x = sf_dec(app.rom, e[0])
        return [e[0], len(x[0]), x[2] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _info(bytes(rom)) is not None


def scan_tables(rom, platform):
    return sf_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = sf_dec(rom, e[0])
    return (x[0], x[2] - e[0]) if x else None


def pack(data, kind, meta):
    m = meta or {}
    data = bytes(data)
    if 'mode' not in m:
        raise ValueError('Немає опису блоку — переcкануйте ROM.')
    if m.get('n') is not None and len(data) != m['n']:
        raise ValueError('Розмір має бути рівно %d байтів: стільки гра вантажить у відеопам\'ять.' % m['n'])
    return sf_enc(data, m['mode'])


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'sf2m': SFFmt}
