"""Плагін Rozpack. Capcom: TaleSpin (Game Boy) — тайли з повтором байта «через один».

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Capcom: TaleSpin (GB)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'tsp2': 'Capcom TaleSpin: повтор байта через один (тайли)'}

# =====================================================================
#  Блок: [розмір lo hi] + групи: байт прапорців (від старшого біта) і до 8 байтів;
#  біт 1 — байт із потоку, 0 — той самий байт, що два байти тому (на початку — нулі).
#  Блоки лежать у банках ланцюжками один за одним; адреси — у коді (LD HL / LD A,банк / CALL)
#  і в описах світів. Тому — лише заміна на місці.
# =====================================================================
_TS_DEC = bytes.fromhex('afeaffc0ea00c1cb38cb19cb38cb19cb38cb19c52a4f0608cb1130032a1803faffc012')


def ts_dec(r, o):
    """(дані, кінець) або None."""
    if o + 2 > len(r):
        return None
    n = r[o] | r[o + 1] << 8
    if n == 0 or n % 8:
        return None
    p = o + 2
    lim = min(len(r), (o // 0x4000 + 1) * 0x4000)
    out = bytearray(2)
    for _ in range(n // 8):
        if p >= lim:
            return None
        f = r[p]
        p += 1
        for _k in range(8):
            if f & 0x80:
                if p >= lim:
                    return None
                out.append(r[p])
                p += 1
            else:
                out.append(out[-2])
            f = (f << 1) & 0xFF
    return bytes(out[2:]), p


def ts_enc(data):
    d = bytes(data)
    if not d or len(d) % 8 or len(d) > 0xFFF8:
        raise ValueError('Розмір даних має бути кратним 8 байтам.')
    out = bytearray((len(d) & 0xFF, len(d) >> 8))
    prev = bytearray(2) + d
    for g in range(0, len(d), 8):
        f = 0
        lit = bytearray()
        for k in range(8):
            i = g + k
            f <<= 1
            if d[i] != prev[i]:
                f |= 1
                lit.append(d[i])
        out.append(f)
        out += lit
    return bytes(out)


def _ok(r, o):
    if o + 2 > len(r):
        return None
    n = r[o] | r[o + 1] << 8
    if n % 16 or not 16 <= n <= 0x2000:
        return None
    return ts_dec(r, o)


def ts_scan(rom):
    r = bytes(rom)
    dp = r.find(_TS_DEC, 0, 0x4000)
    if dp < 0:
        return []
    # точка входу: LD A,(банк) / PUSH AF / ... — шукаємо CALL на «вхід з банком у A»
    ent = None
    for m in _re.finditer(rb'\x4f\xfa(..)\xf5\x79\xea\1\xcd..\xf1\xea\1\xc9', r[:0x4000], _re.S):
        ent = m.start()
    if ent is None:
        return []
    nb = len(r) // 0x4000
    seeds = set()
    call = _re.compile(rb'\x3e(.)\xcd' + _re.escape(bytes((ent & 0xFF, ent >> 8))), _re.S)
    var_banks = []
    for m in call.finditer(r):
        s = m.start()
        bk = m.group(1)[0]
        w = r[max(0, s - 10):s]
        for mm in _re.finditer(rb'\x21(..)', w, _re.S):
            a = mm.group(1)[0] | mm.group(1)[1] << 8
            if 0x4000 <= a < 0x8000 and 0 < bk < nb:
                seeds.add(bk * 0x4000 + (a & 0x3FFF))
        if _re.search(rb'\x2a\x66\x6f\x11..$', w, _re.S):
            var_banks.append(bk)
    # описи світів: таблиця адрес (LD HL,таблиця / ADD HL,DE / LD A,(HL+) / LD H,(HL) / LD L,A),
    # у кожному описі за зсувом 5 — адреса тайлів світу
    for m in _re.finditer(rb'\x21(..)\x19\x2a\x66\x6f', r, _re.S):
        t = m.group(1)[0] | m.group(1)[1] << 8
        if t >= 0x4000:
            continue
        for i in range(16):
            w = r[t + 2 * i] | r[t + 2 * i + 1] << 8
            if not 0x150 <= w < 0x3FF0:
                break
            a = r[w + 5] | r[w + 6] << 8
            if 0x4000 <= a < 0x8000:
                for bk in var_banks:
                    o = bk * 0x4000 + (a & 0x3FFF)
                    if _ok(r, o):
                        seeds.add(o)
    blocks = {}

    def chain(o):
        c = []
        while True:
            x = _ok(r, o)
            if not x:
                break
            c.append((o, x))
            o = x[1]
        return c

    for s in seeds:
        for o, x in chain(s):
            blocks[o] = x
    for b in range(1, nb):
        c = chain(b * 0x4000)
        if any(o in seeds for o, _ in c):
            for o, x in c:
                blocks[o] = x
    out = []
    last = -1
    for o in sorted(blocks):
        x = blocks[o]
        if o < last:
            continue
        out.append([o, len(x[0]), x[1] - o, 'tsp2', {'n': len(x[0])}])
        last = x[1]
    return out


class TSFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'блоки лежать ланцюжком, а адреси записані в коді й описах світів'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None

    def reprobe(self, app, e):
        x = ts_dec(app.rom, e[0])
        return [e[0], len(x[0]), x[1] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and bytes(rom).find(_TS_DEC, 0, 0x4000) >= 0


def scan_tables(rom, platform):
    return ts_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ts_dec(rom, e[0])


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів: його задає гра.' % n)
    return ts_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'tsp2': TSFmt}
