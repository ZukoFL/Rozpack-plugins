# -*- coding: utf-8 -*-
"""Плагін Rozpack. ChuanPu Technology: тайлсети з масками повторів Brave Battle Saga — Legend of the Magic
Warrior (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'ChuanPu (Brave Battle Saga)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'cpmk': 'ChuanPu: тайли з маскою повторів'}


# =====================================================================
#  Розпаковувач (у Brave Battle Saga — $442C) пише тайли в буфер $FF0000, далі їх копіюють у VRAM до слова
#  $3402. Потік — по тайлу (32 байти): $01 — кінець; $00 — 32 байти як є; інакше 4 байти (BE) — маска,
#  біт 31 — перший байт тайла: 1 — новий байт із потоку, 0 — повтор попереднього (попередній байт
#  переходить і через межу тайлів, тайл «як є» його не змінює).
#  Адреси — дворівнева таблиця 32-бітних вказівників (рівень → набір → тайлсет), її бере код
#  LEA таблиця,A2 / LSL.W #2,D1 / MOVEA.L (A2,D1.W),A2 / LSL.W #2,D2 / MOVEA.L (A2,D2.W),A2, який
#  викликають безпосередньо перед розпаковувачем. Блок можна переносити (Rozpack перепише вказівники),
#  але не далі $200000 — там картридж відображає SRAM збережень.
# =====================================================================
_CP_DEC = bytes.fromhex('47f900ff00000c1200016744')
_CP_TAB = _re.compile(rb'\x45\xf9(....)\xe5\x49\x24\x72\x10\x00\xe5\x4a\x24\x72\x20\x00', _re.S)
_CP_BUF = 0x5FFE      # буфер $FF0000…$FF5FFF (далі змінні гри), +слово-кінець


def _u32(r, o):
    return r[o] << 24 | r[o + 1] << 16 | r[o + 2] << 8 | r[o + 3]


def cp_decode(r, o, maxo=0x10000):
    """(дані, довжина потоку) або None."""
    out = bytearray()
    q = o
    n = len(r)
    d2 = None
    try:
        while len(out) <= maxo:
            c = r[q]
            if c == 1:
                return bytes(out), q + 1 - o
            if c == 0:
                if q + 33 > n:
                    return None
                out += r[q + 1:q + 33]
                q += 33
                continue
            m = _u32(r, q)
            q += 4
            for _k in range(32):
                if m & 0x80000000:
                    d2 = r[q]
                    q += 1
                elif d2 is None:
                    return None      # повтор байта, якого ще не було
                out.append(d2)
                m = (m << 1) & 0xFFFFFFFF
            if q > n:
                return None
    except IndexError:
        return None
    return None


def cp_encode(data):
    data = bytes(data)
    if len(data) % 32:
        raise ValueError('Розмір даних має бути кратним 32 байтам (цілі тайли).')
    if len(data) > _CP_BUF:
        raise ValueError('Гра розпаковує тайлсет у буфер на %d байтів; дані довші (%d).' % (_CP_BUF, len(data)))
    for i in range(0, len(data) - 1, 2):
        if data[i] == 0x34 and data[i + 1] == 0x02:
            raise ValueError('У даних трапляється слово $3402 (зсув %d): гра вважає його кінцем тайлсету і '
                             'скопіює у відеопам\'ять лише частину. Змініть піксель у цьому місці.' % i)
    out = bytearray()
    d2 = None
    for t in range(0, len(data), 32):
        tile = data[t:t + 32]
        m = 0
        lits = bytearray()
        prev = d2
        for k, b in enumerate(tile):
            if prev is None or b != prev:
                m |= 1 << (31 - k)
                lits.append(b)
                prev = b
        if m >> 24 < 2:          # перший байт маски $00/$01 читався б як команда
            if not m & 0x80000000:
                m |= 0x80000000
                lits = bytearray((tile[0],)) + lits
        if 4 + len(lits) < 33:
            out += m.to_bytes(4, 'big') + lits
            d2 = tile[31]
        else:
            out.append(0)
            out += tile
    out.append(1)
    return bytes(out)


def cp_scan(rom):
    r = bytes(rom)
    di = r.find(_CP_DEC)
    if di < 0:
        return []
    jdec = b'\x4e\xb8' + di.to_bytes(2, 'big') if di < 0x8000 else b'\x4e\xb9' + di.to_bytes(4, 'big')
    n = len(r)
    tables = set()
    # функцію таблиці викликають просто перед розпаковувачем: JSR fn.w / JSR розпаковувач
    for c in _re.finditer(rb'\x4e\xb8(..)' + _re.escape(jdec), r, _re.S):
        fn = int.from_bytes(c.group(1), 'big')
        m = _CP_TAB.search(r, fn, fn + 0x40)
        if m:
            tables.add(_u32(r, m.start() + 2))
    refs = {}
    for top in tables:
        if top + 4 > n:
            continue
        p0 = _u32(r, top)
        if not top < p0 < n or (p0 - top) % 4:
            continue
        cnt = (p0 - top) // 4
        subs = sorted({_u32(r, top + 4 * i) for i in range(cnt)})
        if any(not top <= s < n for s in subs):
            continue
        slots = []
        for k, s in enumerate(subs):
            e = subs[k + 1] if k + 1 < len(subs) else None
            o = s
            while o + 4 <= n and (e is None or o < e):
                p = _u32(r, o)
                if not 0x200 <= p < n:
                    break
                if e is None and slots and o >= min(x[1] for x in slots):
                    break
                slots.append((o, p))
                o += 4
        for o, p in slots:
            refs.setdefault(p, []).append(o)
    out = []
    for p in sorted(refs):
        x = cp_decode(r, p)
        if not x or not x[0] or len(x[0]) > _CP_BUF:
            continue
        out.append([p, len(x[0]), x[1], 'cpmk', {'refs': tuple(refs[p])}])
    return out


class CPFmt(MDGameFmt):
    """Адреса тайлсету — у таблиці вказівників гри: блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def dialog_pointers(self, dlg):
        return list(dlg.entry[4]['refs'])

    def pack_for(self, rom, e, data):
        return cp_encode(data)

    def rom_limit(self, dlg):
        # з $200000 картридж відображає SRAM збережень (заголовок «RA»)
        r = dlg.app.rom
        if bytes(r[0x1B0:0x1B2]) == b'RA' and _u32(r, 0x1B4) < 0x400000:
            return _u32(r, 0x1B4) & ~1, 'початок SRAM збережень'
        return 0x400000, '4 МБ (Mega Drive без маппера)'

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = cp_decode(bytes(app.rom), e[0])
        return [e[0], len(x[0]), x[1], 'cpmk', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = cp_decode(bytes(app.rom), target)
        return [[target, len(x[0]), x[1], 'cpmk', dict(entry[4])]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_CP_DEC) >= 0


def scan_tables(rom, platform):
    return cp_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return cp_decode(bytes(rom), e[0])


def pack(data, kind, meta):
    return cp_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = cp_decode(bytes(rom), off)
    return [off, len(x[0]), x[1], 'cpmk', {'refs': ()}] if x else None


BEHAVIORS = {'cpmk': CPFmt}
