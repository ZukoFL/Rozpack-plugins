# -*- coding: utf-8 -*-
"""Плагін Rozpack. Black Pearl Software: стиснення The Mask (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Black Pearl Software (The Mask)'
PLATFORMS = ('snes',)
ORDER = 76
FORMATS = {'bpmk': 'Black Pearl LZ (The Mask)'}


# =====================================================================
#  Ресурси гри перелічено в таблиці [lo][hi][банк] (LoROM, кінець — FFFE).
#  Ресурс: [тип] — 80: без стиснення ([u16 розмір][дані]); інакше LZ:
#     у кожному банку: [u16 кількість команд][команди]; коли команди банку скінчилися,
#     потік триває з $8000 наступного банку (знову з кількості);
#     00–7F        — (n+1) байтів як є;
#     80–FF c      — L = (n&7F)>>2: L = 0 — кінець (лише цей один байт), інакше L+1 байтів з відстані
#                    ((c<<2) | (n&1)<<1 | (n>>1)&1) + 1.
#  Після розпаковки тип 81 і 82 — перестановка бітів у блоках по 64 і 32 байти,
#  83 — дві половини перемежовуються байт через байт. Rozpack показує вже готові дані.
# =====================================================================
_SIG = _re.compile(rb'\x0a\x65(.)\xaa\xbf(...)\xc9\xfe\xff', _re.S)


def _f2s(a):
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def _s2f(o):
    return 0x800000 | ((o // 0x8000) << 16) | 0x8000 | (o & 0x7FFF)


def bp_decode(r, off, hdr=0, maxo=0x10000):
    """(тип, сирі дані до перестановки, кінець) або None; off — зсув у файлі, hdr — заголовок копіювальника."""
    try:
        t = r[off]
        if t == 0x80:
            return None
        q = off + 1
        out = bytearray()
        while True:
            cb = (q - hdr) // 0x8000          # банк цієї частини
            cnt = r[q] | r[q + 1] << 8
            q += 2
            cnt = cnt or 0x10000
            for _ in range(cnt):
                b = r[q]
                if b < 0x80:
                    n = b + 1
                    if (q + 1 - hdr) // 0x8000 != (q + n - hdr) // 0x8000:
                        return None
                    out += r[q + 1:q + 1 + n]
                    q += 1 + n
                else:
                    L = (b & 0x7F) >> 2
                    if L == 0:          # кінець — один байт; наступний байт уже належить іншому ресурсу
                        return t, bytes(out), q + 1
                    c = r[q + 1]
                    q += 2
                    d = ((c << 2) | (b & 1) << 1 | (b >> 1) & 1) + 1
                    if d > len(out):
                        return None
                    for _ in range(L + 1):
                        out.append(out[-d])
                if len(out) > maxo:
                    return None
            q = hdr + (cb + 1) * 0x8000
    except IndexError:
        return None


def _p81(d):
    out = bytearray(len(d))
    for b in range(0, len(d) - 63, 64):
        blk = bytearray(d[b:b + 64])
        for yk in (0, 1, 16, 17, 32, 33, 48, 49):
            for j in range(8):
                A = 0
                for i in range(8):
                    v = blk[8 * j + i]
                    A = (A << 1) | (v >> 7)
                    blk[8 * j + i] = (v << 1) & 0xFF
                out[b + yk + 2 * j] = A
    return bytes(out)


def _p82(d):
    out = bytearray(len(d))
    for b in range(0, len(d) - 31, 32):
        blk = bytearray(d[b:b + 32])
        for yk in (0, 1, 16, 17):
            for j in range(8):
                A = 0
                for i in range(4):
                    v = blk[4 * j + i]
                    A = (A << 1) | (v >> 7)
                    v = (v << 1) & 0xFF
                    A = (A << 1) | (1 if v & 0x10 else 0)
                    blk[4 * j + i] = v & 0xEF
                out[b + yk + 2 * j] = A & 0xFF
    return bytes(out)


_PERM = {}


def _perm(t):
    """Для блоку перестановки: список (вихідний біт ← вхідний біт)."""
    if t not in _PERM:
        n, f = (64, _p81) if t == 0x81 else (32, _p82)
        m = [0] * (n * 8)
        for k in range(n * 8):
            d = bytearray(n)
            d[k >> 3] = 0x80 >> (k & 7)
            o = f(bytes(d))
            for j, v in enumerate(o):
                if v:
                    m[j * 8 + (8 - v.bit_length())] = k
        _PERM[t] = (n, m)
    return _PERM[t]


def bp_post(t, d):
    if t == 0x81:
        return _p81(d)
    if t == 0x82:
        return _p82(d)
    if t == 0x83:
        h = len(d) // 2
        out = bytearray(2 * h)
        out[0::2] = d[:h]
        out[1::2] = d[h:2 * h]
        return bytes(out)
    return bytes(d)


def bp_unpost(t, d):
    d = bytes(d)
    if t in (0x81, 0x82):
        n, m = _perm(t)
        if len(d) % n:
            raise ValueError('Розмір даних має бути кратним %d байтам.' % n)
        out = bytearray(len(d))
        for b in range(0, len(d), n):
            for j in range(n * 8):
                if d[b + (j >> 3)] & (0x80 >> (j & 7)):
                    k = m[j]
                    out[b + (k >> 3)] |= 0x80 >> (k & 7)
        return bytes(out)
    if t == 0x83:
        if len(d) % 2:
            raise ValueError('Потрібна парна кількість байтів.')
        return d[0::2] + d[1::2]
    return d


def _tokens(d):
    """Оптимальний розбір: ('L', n) — n байтів як є (1–128), ('M', n, dist) — 2–32 з відстані 1–1024."""
    n = len(d)
    best = [None] * n
    heads = {}
    for i in range(n):
        if i >= 1:
            heads.setdefault(d[i - 1:i + 1], []).append(i - 1)
        bl = bd = 0
        key = d[i:i + 2]
        if len(key) == 2:
            tries = 0
            for s in reversed(heads.get(key, ())):
                if s < i - 1024 or tries > 3000:
                    break
                tries += 1
                L = 2
                while L < 32 and i + L < n and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s
                    if L == 32:
                        break
        best[i] = (bl, bd)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    from collections import deque
    dq = deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        while dq and dq[-1][0] >= j + cost[j]:
            dq.pop()
        dq.append((j + cost[j], j))
        while dq[0][1] > i + 128:
            dq.popleft()
        c = dq[0][0] - i + 1
        h = ('L', dq[0][1] - i)
        bl, bd = best[i]
        for L in range(2, bl + 1):
            v = cost[i + L] + 2
            if v < c:
                c, h = v, ('M', L, bd)
        cost[i] = c
        how[i] = h
    toks = []
    i = 0
    while i < n:
        toks.append(how[i])
        i += how[i][1]
    return toks


def bp_encode(t, raw, at):
    """Потік для файлового зсуву at (без заголовка копіювальника): команди не перетинають межі банків."""
    toks = _tokens(raw)
    out = bytearray((t,))
    pos = at + 1
    chunk = None      # індекс лічильника в out
    cnt = 0
    bend = (pos // 0x8000 + 1) * 0x8000

    def room():
        return bend - pos

    def new_chunk(first):
        nonlocal pos, chunk, cnt, bend
        if chunk is not None:
            struct.pack_into('<H', out, chunk, cnt & 0xFFFF)
            pad = room()
            out.extend(b'\xff' * pad)
            pos += pad
            bend = pos + 0x8000
        chunk = len(out)
        out.extend(b'\0\0')
        pos += 2
        cnt = 0
    if room() < 4:
        raise ValueError('Блок не може починатися в самому кінці банку.')
    new_chunk(True)
    i = 0
    items = []
    for tk in toks:
        if tk[0] == 'L':
            items.append(('L', i, tk[1]))
        else:
            items.append(('M', tk[1], tk[2]))
        i += tk[1]
    items.append(('E',))
    k = 0
    while k < len(items):
        it = items[k]
        if it[0] == 'L':
            _, s, n = it
            need = 1 + n
            if need > room():
                if room() >= 2:          # частину байтів — у цей банк
                    m = room() - 1
                    out.append(m - 1)
                    out += raw[s:s + m]
                    pos += 1 + m
                    cnt += 1
                    items[k] = ('L', s + m, n - m)
                new_chunk(False)
                continue
            out.append(n - 1)
            out += raw[s:s + n]
            pos += need
        elif it[0] == 'M':
            if room() < 2:
                new_chunk(False)
                continue
            _, L, dist = it
            dm = dist - 1
            out += bytes((0x80 | (L - 1) << 2 | (dm & 1) << 1 | (dm >> 1) & 1, dm >> 2))
            pos += 2
        else:
            if room() < 1:
                new_chunk(False)
                continue
            out += b'\x80'            # кінець — один байт (як в оригінальних потоках)
            pos += 1
        cnt += 1
        if cnt > 0xFFFF:
            raise ValueError('Забагато команд в одному банку.')
        k += 1
    struct.pack_into('<H', out, chunk, cnt & 0xFFFF)
    return bytes(out)


def bp_scan(rom):
    r = bytes(rom)
    hdr = snes_copier_header(r)
    m = _SIG.search(r)
    if not m:
        return []
    tab = m.group(2)[0] | m.group(2)[1] << 8 | m.group(2)[2] << 16
    if not tab & 0x8000:
        return []
    to = hdr + _f2s(tab)
    found = {}
    for i in range(4096):
        p = to + 3 * i
        if p + 3 > len(r):
            break
        lo = r[p] | r[p + 1] << 8
        bk = r[p + 2]
        if lo == 0xFFFE or bk < 0x80 or lo < 0x8000:
            break
        o = hdr + _f2s(bk << 16 | lo)
        if o >= len(r):
            continue
        x = bp_decode(r, o, hdr)
        if not x or not x[1]:
            continue
        if x[0] == 0x83 and len(x[1]) % 2:
            continue
        found.setdefault(o, (x, []))[1].append(p)
    res = []
    for o, (x, refs) in sorted(found.items()):
        res.append([o, len(x[1]), x[2] - o, 'bpmk', {'t': x[0], 'refs': tuple(refs)}])
    return res


class BPFmt(Fmt):
    """The Mask (SNES): адреса блоку — у таблиці ресурсів, тож блок можна переносити."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._meta(e).get('refs', ()))

    def in_place(self, dlg):
        return False

    def blob(self, dlg, d, comp):
        tgt = parse_hex(dlg.v_target.get()) if hasattr(dlg, 'v_target') else None
        if tgt is None:
            tgt = dlg.entry[0]
        hdr = snes_copier_header(dlg.app.rom)
        t = self._meta(dlg.entry).get('t', 0)
        key = ('bpmk', tgt, bytes(d))
        if key not in dlg.cache:
            try:
                raw = bp_unpost(t, d)
                if t == 0x83 and len(raw) > 0xAAAA or len(raw) > 0xFFC0:
                    raise ValueError('Забагато даних: буфер гри в пам\'яті — до %d байт.' % (0xAAAA if t == 0x83 else 0xFFC0))
                dlg.cache[key] = (bp_encode(t, raw, tgt - hdr), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def pack_for(self, rom, e, data):
        hdr = snes_copier_header(rom)
        return bp_encode(self._meta(e).get('t', 0), bp_unpost(self._meta(e).get('t', 0), data), e[0] - hdr)

    def free_target(self, dlg):
        need = len(self.blob(dlg, dlg.cur_data(), 4)) + 0x40
        rom = dlg.app.rom
        hdr = snes_copier_header(rom)
        i = rom.find(b'\xff' * need, hdr)
        while i >= 0 and (i - hdr) % 0x8000 > 0x7FF0:
            i = rom.find(b'\xff' * need, i + 1)
        return i if i >= 0 else None

    def target_problem(self, dlg, tgt):
        hdr = snes_copier_header(dlg.app.rom)
        if (tgt - hdr) % 0x8000 > 0x7FFB:
            return ('Блок не може починатися в самому кінці банку.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        a = _s2f(target - hdr)
        n = 0
        for p in ptrs:
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = (a >> 8) & 0xFF
            app.rom[p + 2] = a >> 16
            n += 1
        return n

    def reprobe(self, app, e):
        x = bp_decode(app.rom, e[0], snes_copier_header(app.rom))
        if not x or x[0] != self._meta(e).get('t'):
            return None
        return [e[0], len(x[1]), x[2] - e[0], 'bpmk', e[4]]

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = bp_decode(app.rom, target, snes_copier_header(app.rom))
        if not x:
            return []
        meta = dict(self._meta(entry))
        return [[target, len(x[1]), x[2] - target, 'bpmk', meta]]


def detect(rom, platform):
    return platform == 'snes' and _SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return bp_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = bp_decode(rom, e[0], snes_copier_header(rom))
    if not x:
        return None
    return bp_post(x[0], x[1]), x[2] - e[0]


def pack(data, kind, meta):
    t = (meta or {}).get('t', 0)
    # без адреси вставки: вважаємо, що блок починається на початку банку
    return bp_encode(t, bp_unpost(t, data), 0)


def probe_block(rom, off, kind, max_size, strict):
    x = bp_decode(rom, off, snes_copier_header(rom))
    if not x or not x[1]:
        return None
    return bp_post(x[0], x[1]), x[2] - off


BEHAVIORS = {'bpmk': BPFmt}
