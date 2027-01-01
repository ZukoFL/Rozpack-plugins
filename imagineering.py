# -*- coding: utf-8 -*-
"""Плагін Rozpack. Imagineering (SNES): RLE графіки The Ren & Stimpy Show: Buckeroo$!

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Imagineering (SNES): Ren & Stimpy: Buckeroo$!'
PLATFORMS = ('snes',)
ORDER = 80
FORMATS = {'imrl': 'Imagineering RLE (Ren & Stimpy: Buckeroo$!)'}

# =====================================================================
#  Блок: [4 слова — довжини потоків команд площин][b][00][к-сть площин 1/2][b][8 байтів заготовок]
#  [8 байтів: тип обробника для кожного з 8 селекторів][u16 к-сть слів словника][u16 розмір словника]
#  [таблиця кінців рядків словника][словник][потоки команд]. Площини: 2 — перший потік пише парні
#  байти виводу, другий — непарні. Команда c: c < $40 — селектор 0, лічильник c & $3F; $40–$7F —
#  селектор 2, лічильник c & 7 (заготовка (c >> 3) & 7); далі селектор c >> 5, лічильник c & $1F
#  (0 теж означає 1). Обробники: 0 — байт ×n, 1 — пара байтів ×n, 2/3 — байти, що зростають/спадають,
#  4 — нулі, 5 — n байтів як є, 6 — пари (b, b xor $FF), 7 — $FF, 8 — рядок зі словника, 9 — заготовка.
#  Розпаковувач $80:847B (джерело [$20]). Адреси — 3-байтові вказівники в таблицях гри; блок
#  читається в межах банку 32 КБ.
# =====================================================================
_IM_SIG = bytes.fromhex('c230a00000a20300b72099ac07c8c8ca10f6e220b7208db407')


def im_decode(r, p, maxo=0x20000):
    try:
        L = [r[p + 2 * i] | r[p + 2 * i + 1] << 8 for i in range(4)]
        planes = r[p + 10]
        pre = r[p + 12:p + 20]
        mp = r[p + 20:p + 28]
        dcnt = r[p + 28] | r[p + 29] << 8
        dsz = r[p + 30] | r[p + 31] << 8
        if planes not in (1, 2) or max(mp) > 9 or any(L[i] for i in range(planes, 4)) or not all(L[:planes]):
            return None
        tab = p + 32
        ddat = tab + 2 * dcnt
        q = ddat + dsz
        stride = planes
        out = {}
        for pl in range(planes):
            y = pl
            used = 0
            while used < L[pl]:
                cmd = r[q]
                q += 1
                used += 1
                if cmd & 0xC0 == 0:
                    e5, c = 0, cmd & 0x3F
                elif cmd & 0xC0 == 0x40:
                    e5, c = 2, cmd & 7
                else:
                    e5, c = cmd >> 5, cmd & 0x1F
                h = mp[e5]
                n = max(c, 1)
                vals = None
                if h == 0:
                    vals = [r[q]] * n
                    q += 1
                    used += 1
                elif h == 1:
                    vals = [r[q], r[q + 1]] * n
                    q += 2
                    used += 2
                elif h == 2:
                    vals = [(r[q] + k) & 255 for k in range(n)]
                    q += 1
                    used += 1
                elif h == 3:
                    vals = [(r[q] - k) & 255 for k in range(n)]
                    q += 1
                    used += 1
                elif h == 4:
                    vals = [0] * n
                elif h == 5:
                    vals = list(r[q:q + n])
                    q += n
                    used += n
                elif h == 6:
                    v = r[q]
                    q += 1
                    used += 1
                    for _ in range(n):
                        out[y] = v
                        y += stride
                        out[y] = v ^ 0xFF
                        y += 1
                elif h == 7:
                    vals = [0xFF] * n
                elif h == 8:
                    idx = cmd & 0x1F
                    if idx == 0x1F:
                        b = r[q]
                        q += 1
                        used += 1
                        if b == 0xFF:
                            idx = r[q] + 0xFF + 0x1F
                            q += 1
                            used += 1
                        else:
                            idx = b + 0x1F
                    if idx >= dcnt:
                        return None
                    end = r[tab + 2 * idx] | r[tab + 2 * idx + 1] << 8
                    st = 0 if idx == 0 else r[tab + 2 * idx - 2] | r[tab + 2 * idx - 1] << 8
                    if not 0 <= st < end <= dsz:
                        return None
                    vals = list(r[ddat + st:ddat + end])
                else:
                    vals = [pre[(cmd >> 3) & 7]] * n
                if vals is not None:
                    for v in vals:
                        out[y] = v
                        y += stride
                if y > maxo:
                    return None
        if not out or q - p != 32 + 2 * dcnt + dsz + sum(L[:planes]):
            return None
        size = max(out) + 1
        return bytes(out.get(i, 0) for i in range(size)), q - p
    except IndexError:
        return None


def _im_stream(s, pre, allow):
    """Найкоротший потік команд для однієї площини; allow — обробники для селекторів 4–7."""
    n = len(s)
    sel = {h: 4 + i for i, h in enumerate(allow)}
    pidx = {v: i for i, v in enumerate(pre)}
    run = [1] * (n + 1)
    inc = [1] * (n + 1)
    dec = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if s[i] == s[i + 1]:
            run[i] = run[i + 1] + 1
        if s[i + 1] == (s[i] + 1) & 255:
            inc[i] = inc[i + 1] + 1
        if s[i + 1] == (s[i] - 1) & 255:
            dec[i] = dec[i + 1] + 1
    prun = [0] * (n + 2)
    for i in range(n - 2, -1, -1):
        if i + 3 < n and s[i] == s[i + 2] and s[i + 1] == s[i + 3]:
            prun[i] = prun[i + 2] + 1 if prun[i + 2] else 2
        elif i + 1 < n:
            prun[i] = 1
    crun = [0] * (n + 2)                 # пари (b, b xor FF) — лише для однієї площини
    for i in range(n - 2, -1, -1):
        if s[i + 1] == s[i] ^ 0xFF:
            crun[i] = crun[i + 2] + 1 if i + 3 < n and s[i + 2] == s[i] and crun[i + 2] else 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = INF, None
        v = s[i]
        m = run[i]
        if (v == 0 and 4 in sel) or (v == 0xFF and 7 in sel):
            hh = 4 if v == 0 else 7
            for k in range(1, min(31, m) + 1):
                if 1 + cost[i + k] < c:
                    c, h = 1 + cost[i + k], (hh, k)
        if v in pidx:
            for k in range(1, min(7, m) + 1):
                if 1 + cost[i + k] < c:
                    c, h = 1 + cost[i + k], ('p', k)
        if 0 in sel and m >= 2:
            for k in range(2, min(31, m) + 1):
                if 2 + cost[i + k] < c:
                    c, h = 2 + cost[i + k], (0, k)
        if 2 in sel and inc[i] >= 2:
            for k in range(2, min(31, inc[i]) + 1):
                if 2 + cost[i + k] < c:
                    c, h = 2 + cost[i + k], (2, k)
        if 3 in sel and dec[i] >= 2:
            for k in range(2, min(31, dec[i]) + 1):
                if 2 + cost[i + k] < c:
                    c, h = 2 + cost[i + k], (3, k)
        if 1 in sel:
            for k in range(2, min(31, prun[i]) + 1):
                if 3 + cost[i + 2 * k] < c:
                    c, h = 3 + cost[i + 2 * k], (1, k)
        if 6 in sel:
            for k in range(1, min(31, crun[i]) + 1):
                if 2 + cost[i + 2 * k] < c:
                    c, h = 2 + cost[i + 2 * k], (6, k)
        for k in range(1, min(63, n - i) + 1):
            if 1 + k + cost[i + k] < c:
                c, h = 1 + k + cost[i + k], ('l', k)
        cost[i], how[i] = c, h
    out = bytearray()
    used = {}
    i = 0
    while i < n:
        t, k = how[i]
        if t == 'l':
            out.append(k)
            out += s[i:i + k]
            i += k
        elif t == 'p':
            out.append(0x40 | pidx[s[i]] << 3 | k)
            i += k
        else:
            out.append((sel[t] & 7) << 5 | k)         # у пробному проході (понад 4 обробники) байт не важливий
            ln = 2 * k if t in (1, 6) else k
            if t in (0, 2, 3, 6):
                out.append(s[i])
            elif t == 1:
                out += s[i:i + 2]
            used[t] = used.get(t, 0) + ln
            i += ln
    return bytes(out), used


def im_encode(data, planes=2):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані.')
    cnt = {}
    i = 0
    while i < len(d):                    # заготовки — найчастіші байти коротких серій
        j = i
        while j < len(d) and d[j] == d[i]:
            j += 1
        if d[i] not in (0, 0xFF):
            cnt[d[i]] = cnt.get(d[i], 0) + (j - i)
        i = j
    pre = sorted(cnt, key=lambda v: -cnt[v])[:8]
    pre += [0] * (8 - len(pre))
    parts = [d[pl::planes] for pl in range(planes)]
    full = [0, 1, 2, 3, 4, 7] + ([6] if planes == 1 else [])
    best = None
    tot = {}
    for p in parts:
        _s, u = _im_stream(p, pre, full)
        for h, v in u.items():
            tot[h] = tot.get(h, 0) + v
    cand = sorted(full, key=lambda h: -tot.get(h, 0))
    for allow in (cand[:4], [4, 7, 0, 1], [4, 0, 1, 2], [0, 4, 7, 3]):
        allow = list(dict.fromkeys(allow))[:4]
        while len(allow) < 4:
            allow.append([h for h in full if h not in allow][0])
        streams = [_im_stream(p, pre, allow)[0] for p in parts]
        if best is None or sum(map(len, streams)) < sum(map(len, best[1])):
            best = (allow, streams)
    allow, streams = best
    if any(len(s) > 0xFFFF for s in streams):
        raise ValueError('Дані задовгі.')
    mp = bytes((5, 5, 9, 9) + tuple(allow))
    L = [len(s) for s in streams] + [0] * (4 - planes)
    hdr = b''.join(bytes((x & 255, x >> 8)) for x in L) + bytes((5, 0, planes, 1)) + bytes(pre) + mp + bytes(4)
    return hdr + b''.join(streams)


def im_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_IM_SIG) < 0 or snes_copier_header(r) or snes_is_hirom(r):
        return []
    found = {}
    for p in range(0, n - 32):
        if r[p + 10] in (1, 2) and r[p + 20] <= 9 and r[p + 21] <= 9 and r[p + 27] <= 9 and not r[p + 9]:
            x = im_decode(r, p)
            if x and len(x[0]) >= 32 and (p & 0x7FFF) + x[1] <= 0x8000:
                found[p] = x
    refs = {}
    for m in _re.finditer(rb'(?=[\x00-\xff][\x80-\xff][\x80-\xbf])', r):
        i = m.start()
        o = ((r[i + 2] & 0x7F) << 15) | ((r[i] | r[i + 1] << 8) & 0x7FFF)
        if o in found:
            refs.setdefault(o, []).append(i)
    res = []
    last = -1
    for o in sorted(found):
        if o < last:
            continue
        x = found[o]
        res.append([o, len(x[0]), x[1], 'imrl', {'refs': tuple(refs.get(o, ())), 'n': len(x[0]), 'pl': r[o + 10]}])
        last = o + x[1]
    return res


class IMFmt(Fmt):
    """Адреси — 3-байтові вказівники; блок переноситься в межах банку 32 КБ."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return list(self._m(e).get('refs', ()))

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return pack(data, 'imrl', self._m(e))

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._m(dlg.entry).get('refs'):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        a = 0x8000 | (target & 0x7FFF)
        k = 0
        for p in self._m(entry).get('refs', ()):
            if p in ptrs:
                app.rom[p] = a & 0xFF
                app.rom[p + 1] = a >> 8
                app.rom[p + 2] = 0x80 | (target >> 15)
                k += 1
        return k

    def reprobe(self, app, e):
        x = im_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'imrl', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = im_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'imrl', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_IM_SIG) >= 0


def scan_tables(rom, platform):
    return im_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return im_decode(bytes(rom), e[0])


def pack(data, kind, meta):
    n = (meta or {}).get('n')
    if n is not None and len(data) > n:
        raise ValueError('Даних має бути не більше %d байтів: більше не вміститься в пам\'ять гри.' % n)
    return im_encode(data, (meta or {}).get('pl', 2))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'imrl': IMFmt}
