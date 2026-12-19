# -*- coding: utf-8 -*-
"""Плагін Rozpack. Sony Interactive Studios America: тайли фонів Spawn (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Sony Interactive (Spawn)'
PLATFORMS = ('snes',)
ORDER = 74
FORMATS = {'sy2b': 'Sony Imagesoft 2-bit dictionary (SNES)'}


# =====================================================================
#  Spawn (SNES, HiROM): тайли фону — рівно 32 КБ (вся пам'ять тайлів BG, через WRAM $7E6000).
#  Блок: [3 байти-словник] + $2000 байтів кодів (по 2 біти, старші першими) + байти як є.
#  Код 0 — наступний байт із потоку «як є», 1…3 — байт словника. Таблиця блоків — [адреса (3)][0]
#  (LDA табл,X / STA $12 / LDA табл+2,X / STA $14 у розпаковувачі). Блок можна переносити:
#  Rozpack перепише його адресу в таблиці.
# =====================================================================
_SY_SIG = _re.compile(rb'\xb7\x12\x85\x01\xa9\x00\x06\x01\x2a\x06\x01\x2a\xc9\x00\xd0.\xb7\x1e', _re.S)
_SY_TAB = _re.compile(rb'\xbf(..)(.)\x85\x12\xbf(..)(.)\x85\x14', _re.S)
_SY_N = 0x8000
_SY_CODES = _SY_N // 4


def _off(r, a):
    hdr = snes_copier_header(r)
    if a < 0xC00000:
        return None
    o = hdr + (a & 0x3FFFFF)
    return o if o < len(r) else None


def sy_decode(r, o):
    """(дані, довжина блоку) або None."""
    if o is None or o + 3 + _SY_CODES > len(r):
        return None
    c = (0, r[o], r[o + 1], r[o + 2])
    q = o + 3 + _SY_CODES
    codes = r[o + 3:q]
    lit = sum(((b >> 6) & 3 == 0) + ((b >> 4) & 3 == 0) + ((b >> 2) & 3 == 0) + (b & 3 == 0) for b in codes)
    if q + lit > len(r):
        return None
    out = bytearray(_SY_N)
    p = 0
    for b in codes:
        for s in (6, 4, 2, 0):
            k = (b >> s) & 3
            if k:
                out[p] = c[k]
            else:
                out[p] = r[q]
                q += 1
            p += 1
    return bytes(out), q - o


def sy_encode(data, meta=None):
    data = bytes(data)
    if len(data) != _SY_N:
        raise ValueError('Розмір даних має бути рівно %d байтів (32 КБ тайлів фону).' % _SY_N)
    cnt = _Counter(data)
    top = [v for v, _ in sorted(cnt.items(), key=lambda t: (-t[1], t[0]))[:3]]
    # як в оригіналі, якщо його словник не гірший
    old = list((meta or {}).get('dict', ()))
    if len(old) == 3 and sum(cnt[v] for v in set(old)) >= sum(cnt[v] for v in top):
        top = old
    while len(top) < 3:
        top.append(next(v for v in range(256) if v not in top))
    idx = {}
    for k in (3, 2, 1):
        idx[top[k - 1]] = k
    codes = bytearray(_SY_CODES)
    lit = bytearray()
    for i, v in enumerate(data):
        k = idx.get(v, 0)
        if not k:
            lit.append(v)
        codes[i >> 2] |= k << (6 - 2 * (i & 3))
    return bytes(top) + bytes(codes) + bytes(lit)


def sy_scan(rom):
    r = bytes(rom)
    m = _SY_SIG.search(r)
    if not m:
        return []
    hdr = snes_copier_header(r)
    res = []
    seen = set()
    for t in _SY_TAB.finditer(r, max(0, m.start() - 0x80), m.start()):
        a1 = t.group(2)[0] << 16 | int.from_bytes(t.group(1), 'little')
        a2 = t.group(4)[0] << 16 | int.from_bytes(t.group(3), 'little')
        if a2 != a1 + 2:
            continue
        T = _off(r, a1)
        if T is None or T in seen:
            continue
        seen.add(T)
        lim = len(r)
        i = 0
        while T + 4 * i + 4 <= min(lim, len(r)) and i < 256:
            p = T + 4 * i
            a = int.from_bytes(r[p:p + 3], 'little')
            o = _off(r, a)
            if r[p + 3] or o is None:
                break
            x = sy_decode(r, o)
            if not x:
                break
            if T < o:
                lim = min(lim, o)
            res.append([o, _SY_N, x[1], 'sy2b', {'ref': p, 'dict': tuple(r[o:o + 3])}])
            i += 1
    out = []
    for e in sorted(res):
        if out and out[-1][0] == e[0]:
            continue
        out.append(e)
    return out


class SonyFmt(Fmt):
    """Адреса блоку — у таблиці гри [адреса (3)][0]: блок можна переносити."""
    SNES_POINTERS = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        p = self._meta(e).get('ref')
        return [p] if p is not None else []

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        a = 0xC00000 | (target - hdr)
        n = 0
        for p in ptrs:
            app.rom[p:p + 3] = a.to_bytes(3, 'little')
            n += 1
        return n

    def reprobe(self, app, e):
        x = sy_decode(app.rom, e[0])
        if not x:
            return None
        m = dict(self._meta(e))
        m['dict'] = tuple(app.rom[e[0]:e[0] + 3])
        return [e[0], _SY_N, x[1], 'sy2b', m]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sy_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._meta(entry))
        m['dict'] = tuple(app.rom[target:target + 3])
        return [[target, _SY_N, x[1], 'sy2b', m]]


def detect(rom, platform):
    return platform == 'snes' and _SY_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return sy_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return sy_decode(rom, e[0])


def pack(data, kind, meta):
    return sy_encode(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = sy_decode(rom, off)
    return (_SY_N, x[1]) if x else None


BEHAVIORS = {'sy2b': SonyFmt}
