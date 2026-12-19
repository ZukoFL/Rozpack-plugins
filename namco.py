# -*- coding: utf-8 -*-
"""Плагін Rozpack. Namco: тайли з повторами рядків (Splatterhouse 3, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Namco (Splatterhouse 3)'
PLATFORMS = ('md',)
ORDER = 83
FORMATS = {'nmsh': 'Namco row-repeat tiles (Splatterhouse 3)'}


# =====================================================================
#  Splatterhouse 3 (Mega Drive): набір із 256 тайлів (8 КБ). Кожен тайл — слово-заголовок:
#  біт 15 = 0 — далі 32 байти як є; біт 15 = 1 — два слова як є, потім для слів 2…15 біти 13…0:
#  1 — повторити слово, що стоїть на два слова раніше (той самий півряд попереднього рядка), 0 — слово з потоку.
#  Таблиця з 256 32-бітних вказівників у коді (MOVEA.L #таблиця,A5 / LEA (A5,D0.W),A5 / MOVEA.L (A5),A5).
#  Блок можна переносити — Rozpack перепише вказівник у таблиці.
# =====================================================================
_NM_SIG = bytes.fromhex('101008000007670000263018 32d832d84281123c000d0300'.replace(' ', ''))
_NM_TAB = _re.compile(rb'\x2a\x7c(....)\x4b\xf5\x00\x00\x2a\x55', _re.S)
_NM_N = 256


def nm_decode(r, o):
    """(дані, довжина блоку) або None."""
    out = bytearray()
    q = o
    n = len(r)
    for _ in range(_NM_N):
        if q + 2 > n:
            return None
        h = r[q] << 8 | r[q + 1]
        q += 2
        if h & 0x8000:
            if q + 4 > n:
                return None
            t = bytearray(r[q:q + 4])
            q += 4
            for b in range(13, -1, -1):
                if h >> b & 1:
                    t += t[-4:-2]
                else:
                    if q + 2 > n:
                        return None
                    t += r[q:q + 2]
                    q += 2
            out += t
        else:
            if q + 32 > n:
                return None
            out += r[q:q + 32]
            q += 32
    return bytes(out), q - o


def nm_encode(data):
    data = bytes(data)
    if len(data) != _NM_N * 32:
        raise ValueError('Розмір даних має бути рівно %d байтів (256 тайлів).' % (_NM_N * 32))
    out = bytearray()
    for i in range(0, len(data), 32):
        t = data[i:i + 32]
        w = [t[k:k + 2] for k in range(0, 32, 2)]
        h = 0x8000
        body = bytearray(t[0:4])
        for k in range(2, 16):
            if w[k] == w[k - 2]:
                h |= 1 << (15 - k)
            else:
                body += w[k]
        if len(body) + 2 >= 34:
            out += b'\x00\x00' + t
        else:
            out += struct.pack('>H', h) + body
    return bytes(out)


def nm_scan(rom):
    r = bytes(rom)
    if r.find(_NM_SIG) < 0:
        return []
    found = {}
    for m in _NM_TAB.finditer(r):
        t = int.from_bytes(m.group(1), 'big')
        if t + 4 * _NM_N > len(r):
            continue
        for i in range(_NM_N):
            p = t + 4 * i
            a = int.from_bytes(r[p:p + 4], 'big')
            if not 0x200 <= a < len(r) or a & 1:
                continue
            if a in found:
                if found[a] and p not in found[a][1]:
                    found[a][1].append(p)
                continue
            x = nm_decode(r, a)
            found[a] = (x, [p]) if x else None
    res = []
    keep = []
    # блоки не перекривають один одного: порожні записи таблиці вказують на 2 байти перед першим блоком,
    # тож перевага — блокам, після яких (з 2-байтовим хвостом) починається інший блок
    starts = {k for k, v in found.items() if v}

    def score(k):
        e = k + found[k][0][1]
        return (e in starts or e + 2 in starts, len(found[k][1]))
    for a in sorted(starts, key=lambda k: score(k), reverse=True):
        e = a + found[a][0][1]
        if all(e <= s or f <= a for s, f in keep):
            keep.append((a, e))
    for a, e in sorted(keep):
        x, refs = found[a]
        res.append([a, len(x[0]), x[1], 'nmsh', {'refs': tuple(refs)}])
    return res


class NamcoFmt(MDGameBigFmt):
    """Splatterhouse 3: вказівник на блок — у таблиці; Rozpack переписує його при перенесенні."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = nm_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'nmsh', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = nm_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'nmsh', m]]


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_NM_SIG) >= 0


def scan_tables(rom, platform):
    return nm_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return nm_decode(rom, e[0])


def pack(data, kind, meta):
    return nm_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = nm_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'nmsh': NamcoFmt}
