# -*- coding: utf-8 -*-
"""Плагін Rozpack. NOVA: стиснення тайлів Battle City (GB).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'NOVA (Battle City GB)'
PLATFORMS = ('gb',)
ORDER = 79
FORMATS = {'nvtl': 'NOVA тайли (Battle City GB)'}


# =====================================================================
#  Блок: [кількість тайлів − 1][режими: по 2 біти на тайл, старші першими][дані тайлів].
#  Режим 0 — 16 нулів; 1 — 16 байтів як є; 2 — маска (слово, другий байт — старший; старший біт
#  маски першим): біт 1 — наступний байт, 0 — нуль; 3 — як 2, потім рядок i ^= рядок i−2 (по черзі).
#  Розпаковувач — $3FE9 (HL — блок, DE — куди). Адреси — LD HL,блок перед викликом. Лише на місці.
# =====================================================================
_NV_SIG = _re.compile(rb'\x7b\xe0(.)\x7a\xe0(.)\x5d\x54\x7e\x0f\x0f\xe6\x3f\x3c\x4f\x06\x00\x09\x1a\x4f\x0c\x23\x13', _re.S)


def nv_decode(r, o):
    """(дані, довжина блоку) або None."""
    n = len(r)
    if o >= n:
        return None
    nt = r[o] + 1
    mp = o + 1
    p = o + 1 + (r[o] >> 2) + 1
    out = bytearray()
    for t in range(nt):
        if mp + (t >> 2) >= n:
            return None
        m = (r[mp + (t >> 2)] >> (6 - 2 * (t & 3))) & 3
        if m == 0:
            out += bytes(16)
            continue
        if m == 1:
            if p + 16 > n:
                return None
            out += r[p:p + 16]
            p += 16
            continue
        if p + 2 > n:
            return None
        mask = r[p + 1] << 8 | r[p]
        p += 2
        tile = bytearray(16)
        for i in range(16):
            if mask & (0x8000 >> i):
                if p >= n:
                    return None
                tile[i] = r[p]
                p += 1
        if m == 3:
            for i in range(14):
                tile[i + 2] ^= tile[i]
        out += tile
    return bytes(out), p - o


def nv_encode(data):
    d = bytes(data)
    if not d or len(d) % 16 or len(d) > 256 * 16:
        raise ValueError('Розмір даних має бути кратним 16 байтам (1–256 тайлів).')
    nt = len(d) // 16
    modes = bytearray((nt + 3) // 4)
    body = bytearray()
    for t in range(nt):
        tile = d[16 * t:16 * t + 16]
        if not any(tile):
            m, enc = 0, b''
        else:
            m, enc = 1, tile
            for mm, src in ((2, tile), (3, bytes(tile[i] ^ (tile[i - 2] if i >= 2 else 0) for i in range(16)))):
                mask = 0
                nz = bytearray()
                for i in range(16):
                    if src[i]:
                        mask |= 0x8000 >> i
                        nz.append(src[i])
                e = bytes((mask & 0xFF, mask >> 8)) + bytes(nz)
                if len(e) < len(enc):
                    m, enc = mm, e
        modes[t >> 2] |= m << (6 - 2 * (t & 3))
        body += enc
    return bytes((nt - 1,)) + bytes(modes) + bytes(body)


def nv_scan(rom):
    r = bytes(rom)
    m = _NV_SIG.search(r)
    if not m:
        return []
    ent = m.start()
    bk = ent // 0x4000
    a = ent if not bk else ent % 0x4000 + 0x4000
    res = {}
    for c in _re.finditer(rb'\x21(..)(?:\x11..)?[\xcd\xc3]' + _re.escape(bytes((a & 0xFF, a >> 8))), r, _re.S):
        x = c.group(1)[0] | c.group(1)[1] << 8
        cb = c.start() // 0x4000
        if x < 0x4000:
            o = x
        elif x < 0x8000:
            if cb == 0 and len(r) > 0x8000:
                continue                       # банк невідомий
            o = (cb or 1) * 0x4000 + x - 0x4000
        else:
            continue
        y = nv_decode(r, o)
        if y and y[1] < len(y[0]):
            res[o] = [o, len(y[0]), y[1], 'nvtl', None]
    return [res[o] for o in sorted(res)]


class NovaFmt(Fmt):
    """Адреса — у коді (LD HL,блок): лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = nv_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'nvtl', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _NV_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return nv_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    return nv_decode(rom, e[0])


def pack(data, kind, meta):
    return nv_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = nv_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'nvtl': NovaFmt}
