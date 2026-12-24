# -*- coding: utf-8 -*-
"""Плагін Rozpack. Teeny Weeny Games: стиснення «FRZ1» (Wolverine: Adamantium Rage, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Teeny Weeny Games (Wolverine: Adamantium Rage)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'frz1': 'Teeny Weeny «FRZ1»'}


# =====================================================================
#  Блок: ['FRZ1'][u32 LE розмір розпакованого][u32 LE зсув команд][u32 LE зсув літер] і три потоки:
#  прапорці (з +$10; байт на 8 кроків, молодшим бітом уперед; 1 — наступна літера), команди і літери.
#  Копії беруть байти не з виводу, а з самого потоку літер (від поточної літери назад):
#   команда b ≥ $40 — 2 байти з відстані $100 − b ($FF — двічі останню літеру);
#   b < $40 — довжина ((b >> 3) & 7) + 3 (7 → наступний байт; 0 — кінець), відстань 11 біт
#   ((b & 7) << 8 | наступний байт) − $800; якщо копія заходить за поточну літеру — візерунок повторюється.
#  Адреси блоків — 32-бітні вказівники (таблиці) або записи скриптів [обробник][наступний запис][куди] +
#  блок, на які вказує попередній запис (такий запис переноситься разом із заголовком); решта — лише на місці.
#  Стискач гірший за оригінальний (словник — лише літери), тож змінений блок зазвичай доведеться переносити.
# =====================================================================
_SIG = b'FRZ1'


def frz_decode(r, p, maxo=0x40000):
    """(дані, довжина блоку) або None. Перевіряє, що потоки прапорців і команд закінчуються на межах."""
    n = len(r)
    if r[p:p + 4] != _SIG or p + 16 > n:
        return None
    size = int.from_bytes(r[p + 4:p + 8], 'little')
    oo = int.from_bytes(r[p + 8:p + 12], 'little')
    lo = int.from_bytes(r[p + 12:p + 16], 'little')
    if not (0x10 <= oo <= lo) or p + lo > n or size > maxo:
        return None
    f = p + 0x10
    a2 = p + oo
    a3 = p + lo
    out = bytearray()
    d0 = 0
    try:
        while True:
            if d0 <= 1:
                d0 = 0x100 | r[f]
                f += 1
            bit = d0 & 1
            d0 >>= 1
            if bit:
                out.append(r[a3])
                a3 += 1
                continue
            b = r[a2]
            a2 += 1
            if b >= 0x40:
                if b == 0xFF:
                    c = r[a3 - 1]
                    out.append(c)
                    out.append(c)
                else:
                    s = a3 + b - 0x100
                    out += r[s:s + 2]
                continue
            L = ((b >> 3) & 7) + 3
            if L >= 10:
                L = r[a2]
                a2 += 1
                if not L:
                    break
            off = (((b & 7) << 8) | r[a2]) - 0x800
            a2 += 1
            s = a3 + off
            if off + L <= 0:
                out += r[s:s + L]
            else:
                per = -off
                for k in range(L):
                    out.append(r[s + k % per])
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    if f > p + oo or a2 > p + lo or len(out) != size:
        return None
    return bytes(out), a3 - p


def _frz_best(d, i, lits, n, min_long):
    m = len(lits)
    if not m:
        return 0, 0
    best_l = best_off = 0
    lo = max(0, m - 2048)
    win = bytes(lits[lo:])
    L = 3
    while i + L <= n and L <= 255:
        k = win.rfind(d[i:i + L])
        if k < 0:
            break
        best_l, best_off = L, lo + k - m
        L += 1
    for per in range(1, min(m, 16) + 1):
        base = m - per
        L = 0
        while i + L < n and L < 255 and d[i + L] == lits[base + L % per]:
            L += 1
        if L > best_l and L >= 3:
            best_l, best_off = L, -per
    if best_l < min_long:
        best_l = 0
    return best_l, best_off


def _frz_encode(data, min_long=3, lazy=True, use_s2=True):
    d = bytes(data)
    n = len(d)
    lits = bytearray()
    flags = []
    ops = bytearray()
    i = 0
    while i < n:
        L, off = _frz_best(d, i, lits, n, min_long)
        if L and lazy and i + 1 < n:
            lits.append(d[i])
            L1, _o = _frz_best(d, i + 1, lits, n, min_long)
            lits.pop()
            if L1 > L + 1:
                L = 0
        if not L and use_s2 and i + 2 <= n and lits:
            m = len(lits)
            if d[i] == lits[-1] == d[i + 1]:
                L, off = 2, -1
            else:
                lo = max(0, m - 192)
                k = bytes(lits[lo:]).rfind(d[i:i + 2])
                if k >= 0 and lo + k - m <= -2:
                    L, off = 2, lo + k - m
        if L >= 2:
            flags.append(0)
            if L == 2:
                ops.append(0xFF if off == -1 else off + 0x100)
            else:
                v = off + 0x800
                if L <= 9:
                    ops += bytes(((L - 3) << 3 | v >> 8, v & 0xFF))
                else:
                    ops += bytes((0x38 | v >> 8, L, v & 0xFF))
            i += L
        else:
            flags.append(1)
            lits.append(d[i])
            i += 1
    flags.append(0)
    ops += b'\x38\x00'
    fb = bytearray()
    for k in range(0, len(flags), 8):
        v = 0
        for j, b in enumerate(flags[k:k + 8]):
            v |= b << j
        fb.append(v)
    oo = 0x10 + len(fb)
    lo = oo + len(ops)
    return _SIG + struct.pack('<III', n, oo, lo) + bytes(fb) + bytes(ops) + bytes(lits)


def frz_encode(data, target=None):
    """Словник — лише вже записані літери, тож короткі копії інколи вигідніше записати літерами.
    Пробує кілька порогів і бере найкоротший результат (раніше — щойно влізе в target)."""
    best = None
    for mn, lz, s2 in ((5, True, False), (4, False, True), (3, True, True), (4, True, False), (6, True, False),
                       (3, False, True), (5, False, True), (4, True, True)):
        b = _frz_encode(data, mn, lz, s2)
        if best is None or len(b) < len(best):
            best = b
        if target is not None and len(best) <= target:
            break
    return best


def frz_scan(rom):
    r = bytes(rom)
    n = len(r)
    blocks = {}
    i = r.find(_SIG)
    while i >= 0:
        if not i & 1:
            x = frz_decode(r, i)
            if x:
                blocks[i] = x
        i = r.find(_SIG, i + 1)
    if not blocks:
        return []
    refs = {o: [] for o in blocks}
    for i in range(0, n - 4, 2):
        v = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
        if v in refs:
            refs[v].append(i)
    # записи скриптів: [адреса обробника][адреса наступного запису][куди] + блок; на запис указує
    # поле «наступний» попереднього запису
    rec = {}
    for o in blocks:
        if o >= 12:
            h = int.from_bytes(r[o - 12:o - 8], 'big')
            if 0x200 <= h < n:
                rec[o - 12] = []
    if rec:
        for i in range(0, n - 4, 2):
            v = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
            if v in rec:
                rec[v].append(i)
    hs = tuple(sorted({r[q - 4:q].hex() for v in rec.values() for q in v
                       if q >= 4 and 0x200 <= int.from_bytes(r[q - 4:q], 'big') < n}))
    res = []
    end = 0
    for o in sorted(blocks):
        x = blocks[o]
        if o < end:
            continue
        if rec.get(o - 12):
            # блок у записі скрипту; на сам блок може вказувати ще й таблиця (drefs) — переписуються обидва
            res.append([o - 12, len(x[0]), x[1] + 12, 'frz1', {'refs': tuple(rec[o - 12]), 'pre': 12,
                                                              'drefs': tuple(refs[o]), 'hdr': r[o - 12:o].hex(),
                                                              'hs': hs}])
        else:
            res.append([o, len(x[0]), x[1], 'frz1', {'refs': tuple(refs[o])}])
        end = o + x[1]
    return res


def _pre(e):
    return e[4].get('pre', 0) if len(e) > 4 and isinstance(e[4], dict) else 0


def frz_unpack(rom, e):
    pre = _pre(e)
    x = frz_decode(rom, e[0] + pre)
    return (x[0], x[1] + pre) if x else None


def frz_pack(data, meta, target=None):
    meta = meta or {}
    pre = meta.get('pre', 0)
    s = frz_encode(data, None if target is None else target - pre)
    return (bytes.fromhex(meta['hdr']) if pre else b'') + s


class FRZFmt(Fmt):
    """Wolverine: блоки з вказівником можна переносити, решту — лише на місці."""
    WARN_BIGGER = True

    @staticmethod
    def _find(rom, v):
        """Поточні місця 32-бітного вказівника v (парні адреси) — шукаємо щоразу заново, бо записи
        скриптів містять вказівники одне на одного і після перенесення ці місця зсуваються."""
        pat = v.to_bytes(4, 'big')
        r = bytes(rom)
        out = []
        i = r.find(pat)
        while i >= 0:
            if not i & 1:
                out.append(i)
            i = r.find(pat, i + 1)
        return out

    def _refs(self, app, e):
        m = e[4]
        if not (m['refs'] or m.get('drefs')):
            return [], []
        r = app.rom
        hs = {bytes.fromhex(h) for h in m.get('hs', ())}
        known = set(m['refs']) | set(m.get('drefs', ()))

        def good(i, v):
            # відоме місце (зі сканування) або поле «наступний запис» у записі скрипту (перед ним — адреса обробника)
            return (i in known and bytes(r[i:i + 4]) == v.to_bytes(4, 'big')) or bytes(r[i - 4:i]) in hs
        a = [i for i in self._find(r, e[0]) if good(i, e[0])]
        b = [i for i in self._find(r, e[0] + 12) if i in known] if m.get('pre') else []
        return a, b

    def pointers(self, app, e):
        a, b = self._refs(app, e)
        return a + b

    def pack_for(self, rom, e, data):
        return frz_pack(data, e[4], e[2])

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if not e[4]['refs']:
            if tgt != e[0]:
                return ('Не можна перенести', 'Вказівника на цей блок не знайдено: його можна замінити лише на тому ж місці.')
            if len(blob) > e[2]:
                return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його '
                        'не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси (гра читає заголовок довгими словами).', True)
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        a, b = self._refs(app, entry)
        k = 0
        for p in a:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        for p in b:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target + 12)
                k += 1
        return k

    def reprobe(self, app, e):
        x = frz_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], 'frz1', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = frz_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], 'frz1', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    return frz_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return frz_unpack(rom, e)


def pack(data, kind, meta):
    return frz_pack(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = frz_decode(rom, off) or frz_decode(rom, off + 12)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'frz1': FRZFmt}
