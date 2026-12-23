# -*- coding: utf-8 -*-
"""Плагін Rozpack. Climax Entertainment: LZSS Landstalker: The Treasures of King Nole (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Climax Entertainment (Landstalker)'
PLATFORMS = ('md',)
ORDER = 79
FORMATS = {'cllz': 'Climax LZSS (Landstalker)'}


# =====================================================================
#  Landstalker (Mega Drive): LZSS без заголовка. Байт прапорців — 8 кроків, старшим бітом уперед:
#  1 — байт як є; 0 — два байти b1 b2: відстань = (b1 >> 4) << 8 | b2 (1…4095), довжина = 18 − (b1 & $F)
#  (3…18); відстань 0 — кінець. Розмір розпакованого гра бере з того, скільки записав розпаковувач.
#  Блоки: 32-бітні вказівники (таблиці тайлсетів, вказівники в коді — блок можна переносити),
#  LEA адреса(PC) перед викликом розпаковувача і стиснені шматки кадрів спрайтів (слово з бітом 13
#  і одразу потік) — ці лише на місці. З $200000 лежить пам'ять збережень, тож ROM не збільшується:
#  переносити можна лише у вільне місце всередині 2 МБ.
# =====================================================================
_CL_SIG = bytes.fromhex('780f760710186b4a424112183401c204d201e94a14184a426746')
_CL_SPR = _re.compile(rb'\x49\xf9(....)\x20\x54\xe5\x48\x30\x34\x00\x04', _re.S)


def cl_decode(r, o, maxo=0x20000):
    """(дані, довжина блоку) або None. Копії лише з уже розпакованого."""
    if o < 0:
        return None
    out = bytearray()
    q = o
    try:
        while True:
            c = r[q]
            q += 1
            for _ in range(8):
                if c & 0x80:
                    out.append(r[q])
                    q += 1
                else:
                    b1 = r[q]
                    b2 = r[q + 1]
                    q += 2
                    d = ((b1 >> 4) << 8) | b2
                    if not d:
                        return bytes(out), q - o
                    if d > len(out):
                        return None
                    for _ in range(18 - (b1 & 15)):
                        out.append(out[-d])
                    if len(out) > maxo:
                        return None
                c = (c << 1) & 0xFF
    except IndexError:
        return None


def cl_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    heads = {}
    best = [(0, 0)] * n
    for i in range(n):
        key = d[i:i + 3]
        bl = bd = 0
        if len(key) == 3:
            lim = min(18, n - i)
            c = 0
            for s in reversed(heads.get(key, ())):
                if i - s > 0xFFF or c > 512:
                    break
                c += 1
                L = 3
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > bl:
                    bl, bd = L, i - s
                    if L == lim:
                        break
            heads.setdefault(key, []).append(i)
        best[i] = (bl, bd)
    cost = [0] * (n + 1)
    how = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = cost[i + 1] + 9, 0
        bl, _ = best[i]
        for L in range(3, bl + 1):
            v = cost[i + L] + 17
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = t = 0
    fpos = 0

    def flag(lit):
        nonlocal fpos, t
        if not t & 7:
            fpos = len(out)
            out.append(0)
        if lit:
            out[fpos] |= 0x80 >> (t & 7)
        t += 1
    while i < n:
        L = how[i]
        if not L:
            flag(True)
            out.append(d[i])
            i += 1
        else:
            dist = best[i][1]
            flag(False)
            out += bytes((((dist >> 8) << 4) | (18 - L), dist & 0xFF))
            i += L
    flag(False)
    out += b'\x00\x00'
    return bytes(out)


def _ok(x):
    return x and len(x[0]) >= 32 and x[1] < len(x[0])


def cl_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_CL_SIG) < 0:
        return []
    found = {}        # адреса → {'refs': [...], 'fixed': bool}
    cache = {}

    def dec(p):
        if p not in cache:
            x = cl_decode(r, p)
            cache[p] = x if _ok(x) else None
        return cache[p]
    # 32-бітні вказівники
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, w in enumerate(a):
            if 0x200 <= w < n and dec(w):
                found.setdefault(w, {'refs': [], 'fixed': False})['refs'].append(st + 4 * k)
    # LEA адреса(PC),An
    for i in range(0, min(n, 0x100000) - 4, 2):
        if (r[i] & 0xF1) == 0x41 and r[i + 1] == 0xFA:
            p = i + 2 + struct.unpack_from('>h', r, i + 2)[0]
            if 0x200 <= p < n and dec(p):
                found.setdefault(p, {'refs': [], 'fixed': False})['fixed'] = True
    # кадри спрайтів: таблиця анімацій → списки кадрів → кадр: пари байтів заголовка (до байта з бітом 7),
    # далі слова шматків: біт 15 — порожні тайли, біт 13 — стиснений потік одразу за словом
    m = _CL_SPR.search(r)
    if m:
        base = int.from_bytes(m.group(1), 'big')
        try:
            t1 = int.from_bytes(r[base:base + 4], 'big')
            l1 = []
            a = t1
            while a < n and (not l1 or a < min(l1)):
                v = int.from_bytes(r[a:a + 4], 'big')
                if not t1 < v < n:
                    break
                l1.append(v)
                a += 4
            frames = set()
            if l1:
                a = min(l1)
                lim = None
                while a < n and (lim is None or a < lim):
                    v = int.from_bytes(r[a:a + 4], 'big')
                    if not a < v < n:
                        break
                    frames.add(v)
                    lim = v if lim is None else min(lim, v)
                    a += 4
            for p in frames:
                a = p
                for _ in range(64):
                    a += 1
                    b = r[a]
                    a += 1
                    if b & 0x80:
                        break
                else:
                    continue
                for _ in range(64):
                    w = r[a] << 8 | r[a + 1]
                    a += 2
                    if w & 0x8000:
                        if w & 0x4000:
                            break
                        continue
                    if w & 0x2000 and dec(a):
                        found.setdefault(a, {'refs': [], 'fixed': False})['fixed'] = True
                    break
        except IndexError:
            pass
    res = []
    last = 0
    for p in sorted(found):
        if p < last:
            continue
        x = cache[p]
        f = found[p]
        res.append([p, len(x[0]), x[1], 'cllz', {'refs': tuple(f['refs']), 'fixed': f['fixed']}])
        last = p + x[1]
    return res


class CLFmt(MDGameBigFmt):
    """Блоки з 32-бітними вказівниками можна переносити; адреси з LEA (PC) і шматки кадрів — лише на місці."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def _movable(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return not m.get('fixed') and self.pointers(app, e)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._movable(dlg.app, dlg.entry):
            m = dlg.entry[4] if isinstance(dlg.entry[4], dict) else {}
            if m.get('fixed'):
                return ('Адреса блоку записана в коді гри (відносно PC) або блок лежить усередині кадру спрайта: '
                        'замінити можна лише на тому ж місці.', True)
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0] and not self._movable(dlg.app, e):
            return ('Лише на місці', 'Блок можна замінити лише на тому ж місці.')
        if tgt == e[0] and len(blob) > e[2] and not self._movable(dlg.app, e):
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок.' % (len(blob) - e[2]))
        return None

    def rom_limit(self, dlg):
        # з $200000 у грі починається пам'ять збережень — ROM не можна збільшувати
        return 0x200000, '2 МБ (вище — пам\'ять збережень гри)'

    def reprobe(self, app, e):
        x = cl_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'cllz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = cl_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'cllz', m]]


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_CL_SIG) >= 0


def scan_tables(rom, platform):
    return cl_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return cl_decode(rom, e[0])


def pack(data, kind, meta):
    return cl_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = cl_decode(rom, off, max(max_size, 0x20000))
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'cllz': CLFmt}
