# -*- coding: utf-8 -*-
"""Плагін Rozpack. Ocean: LZW The Addams Family (Game Boy).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Ocean (The Addams Family, GB)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'oclzw': 'Ocean LZW'}


# =====================================================================
#  LZW: коди старшим бітом уперед, спершу 9 бітів, 10 — коли наступний вільний код стає $1FF
#  (на один раніше), далі ширина не росте. $100 — очищення словника, $101 — кінець. Словник гра
#  тримає в $D000 по 3 байти на код (байт, попередній код), тож довжина потоку обмежена лише кінцем.
#  Розміру в блоці немає. Блоки знаходимо перебором (потік LZW дуже суворий: коди не більші за
#  наступний вільний, обов'язковий код кінця) і лишаємо ті, на адресу яких є слово в ROM
#  (таблиці адрес рівнів у банку 0). Банк гра бере зі змінних, тож блоки замінюються лише на місці,
#  а розмір даних — той самий (після розпакування гра копіює рівно стільки байтів).
# =====================================================================
_OC_SIG = bytes.fromhex('f0f187280fcb13cb1230f7e0f1')
_OC_SIG2 = bytes.fromhex('3e40e0f83e80e0f1')


def oc_decode(r, o, maxo=0x8000):
    q = o
    buf = nb = 0
    n = len(r)

    def code(w):
        nonlocal q, buf, nb
        while nb < w:
            if q >= n:
                raise IndexError
            buf = (buf << 8) | r[q]
            q += 1
            nb += 8
        nb -= w
        v = (buf >> nb) & ((1 << w) - 1)
        buf &= (1 << nb) - 1
        return v

    out = bytearray()
    try:
        while True:
            w = 9
            nxt = 0x102
            dic = {}
            c = code(w)
            if c == 0x101:
                return bytes(out), q - o
            if c == 0x100:
                continue
            if c > 0xFF:
                return None
            out.append(c)
            prev = bytes((c,))
            while True:
                c = code(w)
                if c == 0x100:
                    break
                if c == 0x101:
                    return bytes(out), q - o
                if c < 0x100:
                    s = bytes((c,))
                elif c < nxt:
                    s = dic[c]
                elif c == nxt:
                    s = prev + prev[:1]
                else:
                    return None
                out += s
                dic[nxt] = prev + s[:1]
                nxt += 1
                if nxt == 0x1FF:
                    w = 10
                prev = s
                if len(out) > maxo:
                    return None
    except (IndexError, KeyError):
        return None


def _oc_bits(codes):
    out = bytearray()
    acc = nb = 0
    for c, w in codes:
        acc = (acc << w) | c
        nb += w
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    if nb:
        out.append((acc << (8 - nb)) & 0xFF)
    return bytes(out)


def oc_encode(data):
    """Жадібний LZW, як у грі. Словник очищуємо, щоб він не виходив за $DFFF (код $554),
    або раніше, якщо так коротше."""
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    best = None
    for clr in range(0x200, 0x555, 0x10):
        b = _oc_bits(_oc_fix(d, clr))
        x = oc_decode(b + b'\x00\x00', 0)
        if x and x[0] == d and (best is None or len(b) < len(best)):
            best = b
    if best is None:
        raise ValueError('Не вдалося стиснути дані.')
    return best


def _oc_fix(d, clr):
    """Жадібний LZW із шириною кодів, як її рахує розпаковувач: він додає запис, лише прочитавши
    наступний код, тож ширина росте на один код пізніше, ніж у звичайного пакувальника."""
    codes = []
    i = 0
    n = len(d)
    while True:
        dic = {bytes((k,)): k for k in range(256)}
        nxt = 0x102
        k = 0                                   # кодів після очищення

        def width():
            return 10 if 0x102 + max(0, k - 1) >= 0x1FF else 9
        cur = d[i:i + 1]
        i += 1
        while True:
            while i < n and cur + d[i:i + 1] in dic:
                cur += d[i:i + 1]
                i += 1
            codes.append((dic[cur], width()))
            k += 1
            if i >= n:
                codes.append((0x101, width()))
                return codes
            if nxt < 0x400:                     # коди від $400 у 10 біт не влазять — записи є, але ними не користуємося
                dic[cur + d[i:i + 1]] = nxt
            nxt += 1
            if nxt >= clr:
                codes.append((0x100, width()))
                break
            cur = d[i:i + 1]
            i += 1


def oc_scan(rom):
    r = bytes(rom)
    if r.find(_OC_SIG, 0, 0x4000) < 0 or r.find(_OC_SIG2, 0, 0x4000) < 0:
        return []
    words = set()
    for i in range(len(r) - 1):
        words.add(r[i] | r[i + 1] << 8)
    res = []
    end = 0
    for o in range(len(r) - 2):
        if o < end:
            continue
        a = o if o < 0x4000 else 0x4000 + o % 0x4000
        if a not in words or r[o] & 0x80:          # перший 9-бітний код < $100 — старший біт 0
            continue
        x = oc_decode(r, o, 0x4000)
        if not x or len(x[0]) < 64 or x[1] >= len(x[0]) or (o & 0x3FFF) + x[1] > 0x4000:
            continue
        res.append([o, len(x[0]), x[1], 'oclzw', {'n': len(x[0])}])
        end = o + x[1]
    return res


class OCFmt(Fmt):
    """Адреси блоків — у таблицях рівнів, банк — у змінних гри: лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Банк і адресу блоку гра бере зі своїх таблиць і змінних, які Rozpack не '
                    'переписує: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = oc_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'gb' and r.find(_OC_SIG, 0, 0x4000) >= 0 and r.find(_OC_SIG2, 0, 0x4000) >= 0


def scan_tables(rom, platform):
    return oc_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return oc_decode(rom, e[0])


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (гра копіює після розпакування рівно стільки).' % n)
    return oc_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'oclzw': OCFmt}
