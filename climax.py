# -*- coding: utf-8 -*-
"""Плагін Rozpack. Climax Entertainment: LZSS Landstalker: The Treasures of King Nole (Mega Drive);
стиснені картинки Shining Force (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Climax Entertainment (Landstalker, Shining Force)'
PLATFORMS = ('md',)
ORDER = 79
FORMATS = {'cllz': 'Climax LZSS (Landstalker)', 'clsf': 'Climax картинки (Shining Force)'}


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



# =====================================================================
#  Shining Force (Mega Drive): картинки (портрети, бойові сцени, титул, вікна). Блок: [ширина][висота]
#  (у тайлах, кратні 4) + потік бітів зі слів (старший першим). Картинка — по пікселю на байт:
#  «пропуск» (гамма-код: k нулів, 1, k+1 біт; пропуск = 2^(k+1) − 2 + значення), колір (4 біти),
#  далі 0 — ні, 1 — «слід» цього ж кольору вниз: 1x — на рядок нижче зі зсувом 0/+1, 01 — −1,
#  001x — ±2, 000 — кінець сліду. Кінець — коли пропуск виходить за картинку. Незаписані пікселі
#  беруть колір попереднього (по рядках). Далі гра ріже картинку на тайли блоками 4×4 (як спрайти).
#  Адреси — 32-бітні вказівники; блоки з ними можна переносити (у межах 2 МБ), решту — лише на місці.
# =====================================================================
_SF_SIG = bytes.fromhex('d04055ccfff44044e96d')
# картинки, які гра бере ще й іншим шляхом (перевірено в емуляторі: після перенесення ламається заставка)
_SF_FIXED = (0xC5844, 0x12F938)


def sf_decode(r, p, maxpix=1 << 18):
    if p + 4 > len(r) or p & 1:
        return None
    w = r[p]
    h = r[p + 1]
    if not w or not h or w & 3 or h & 3:
        return None
    W = w * 8
    N = W * h * 8
    if N > maxpix:
        return None
    buf = bytearray(N)
    q = p + 2
    n = len(r)
    acc = 0
    nb = 0

    def bit():
        nonlocal q, acc, nb
        if not nb:
            if q + 2 > n:
                raise IndexError
            acc = r[q] << 8 | r[q + 1]
            q += 2
            nb = 16
        nb -= 1
        return acc >> nb & 1
    pos = -1
    try:
        while True:
            k = 0
            while not bit():
                k += 1
                if k > 20:
                    return None
            v = 0
            for _ in range(k + 1):
                v = v << 1 | bit()
            pos += (2 << k) - 2 + v
            if pos >= N:
                break
            if pos < 0:
                return None
            c = bit() << 3 | bit() << 2 | bit() << 1 | bit()
            buf[pos] = 0x80 | c
            if bit():
                a = pos
                while True:
                    if bit():
                        a += W + bit()
                    elif bit():
                        a += W - 1
                    elif bit():
                        a += W + 2 if bit() else W - 2
                    else:
                        break
                    if not 0 <= a < N:
                        return None
                    buf[a] = 0x80 | c
    except IndexError:
        return None
    if pos > N + 1:
        return None
    px = bytearray(N)
    last = -1
    for i in range(N):
        b = buf[i]
        if b & 0x80:
            last = b & 15
        elif last < 0:
            return None
        px[i] = last
    for i in range(0, N, 2):
        if buf[i] == 0x80 and buf[i + 1] == 0x80:      # гра тут зупинилась би
            return None
    out = bytearray()
    for gx in range(w // 4):
        for gy in range(h // 4):
            for cx in range(4):
                x0 = (gx * 4 + cx) * 8
                for y in range(gy * 32, gy * 32 + 32):
                    o = y * W + x0
                    out += bytes((px[o + i] << 4) | px[o + i + 1] for i in range(0, 8, 2))
    return bytes(out), q - p


def _sf_px(t, w, h):
    W = w * 8
    px = bytearray(W * h * 8)
    k = 0
    for gx in range(w // 4):
        for gy in range(h // 4):
            for cx in range(4):
                x0 = (gx * 4 + cx) * 8
                for y in range(gy * 32, gy * 32 + 32):
                    for i in range(4):
                        b = t[k]
                        k += 1
                        px[y * W + x0 + 2 * i] = b >> 4
                        px[y * W + x0 + 2 * i + 1] = b & 15
    return px


_SF_STEPS = ((0, (1, 0)), (1, (1, 1)), (-1, (0, 1)), (2, (0, 0, 1, 1)), (-2, (0, 0, 1, 0)))


def sf_encode(data, w, h, depth=5):
    t = bytes(data)
    if len(t) != w * h * 32:
        raise ValueError('Розмір картинки має лишитися %d×%d тайлів (%d байтів).' % (w, h, w * h * 32))
    W = w * 8
    N = W * h * 8
    px = _sf_px(t, w, h)
    need = bytearray(N)
    need[0] = 1
    for i in range(1, N):
        if px[i] != px[i - 1]:
            need[i] = 1
    cov = bytearray(N)
    bits = []
    MAINC = 12

    def gamma(d):
        k = 0
        while d >= (2 << (k + 1)) - 2:
            k += 1
        bits.extend([0] * k)
        bits.append(1)
        v = d - ((2 << k) - 2)
        for s in range(k, -1, -1):
            bits.append(v >> s & 1)

    def can(b, c):
        # той самий колір (нуль — лише там, де він і так потрібен: пара «явних нулів» зупинила б гру)
        # або піксель, який пізніше однаково буде перемальовано своїм кольором
        if px[b] == c:
            return bool(c) or bool(need[b])
        return bool(need[b]) and not cov[b]

    def gain(b, c, code):
        return (MAINC if need[b] and not cov[b] and px[b] == c else 0) - len(code)

    def best(a, c, d, seen):
        if not d:
            return 0
        bv = 0
        for dx, code in _SF_STEPS:
            b = a + W + dx
            if 0 <= b < N and b not in seen and can(b, c):
                seen.add(b)
                v = gain(b, c, code) + best(b, c, d - 1, seen)
                seen.discard(b)
                if v > bv:
                    bv = v
        return bv
    pos = -1
    for i in range(N):
        if not need[i] or cov[i]:
            continue
        gamma(i - pos)
        pos = i
        c = px[i]
        bits.extend((c >> 3 & 1, c >> 2 & 1, c >> 1 & 1, c & 1))
        cov[i] = 1
        a = i
        trail = []
        while True:
            bv = 0
            bs = None
            for dx, code in _SF_STEPS:
                b = a + W + dx
                if 0 <= b < N and can(b, c):
                    v = gain(b, c, code) + best(b, c, depth - 1, {b})
                    if v > bv:
                        bv, bs = v, (b, code)
            if not bs:
                break
            b, code = bs
            trail.append(code)
            a = b
            if px[b] == c:
                cov[b] = 1
        if trail:
            bits.append(1)
            for code in trail:
                bits.extend(code)
            bits.extend((0, 0, 0))
        else:
            bits.append(0)
    gamma(N - pos)
    while len(bits) & 15:
        bits.append(0)
    out = bytearray((w, h))
    for k in range(0, len(bits), 16):
        v = 0
        for b in bits[k:k + 16]:
            v = v << 1 | b
        out += v.to_bytes(2, 'big')
    return bytes(out)


def sf_scan(rom):
    r = bytes(rom)
    if r.find(_SF_SIG, 0, min(len(r), 0x20000)) < 0:
        return []
    n = len(r)
    refs = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x10000 <= v < n and not v & 1:
                refs.setdefault(v, []).append(st + 4 * k)
    res = []
    p = 0x10000
    while p < n - 4:
        w, h = r[p], r[p + 1]
        if w and h and not w & 3 and not h & 3 and w <= 40 and h <= 40:
            x = sf_decode(r, p)
            if x and x[1] >= 16:
                rf = () if p in _SF_FIXED else tuple(refs.get(p, ()))
                res.append([p, len(x[0]), x[1], 'clsf', {'w': w, 'h': h, 'refs': rf, 'fixed': p in _SF_FIXED}])
                p += (x[1] + 1) & ~1
                continue
        p += 2
    return res


class SFFmt(CLFmt):
    """Shining Force: картинки; з 32-бітним вказівником — можна переносити (у межах 2 МБ)."""

    def pack_for(self, rom, e, data):
        return sf_encode(data, e[4]['w'], e[4]['h'])

    def extra_warnings(self, dlg, d):
        m = dlg.entry[4]
        if len(d) != m['w'] * m['h'] * 32:
            return [('Розмір картинки має лишитися %d×%d тайлів.' % (m['w'], m['h']), True)]
        if m.get('refs'):
            return [('Якщо картинка не влізе на старе місце й Rozpack її перенесе, перевір цей екран у грі: деякі '
                     'картинки гра може брати й іншим шляхом, ніж через знайдений вказівник.', False)]
        return []

    def reprobe(self, app, e):
        x = sf_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'clsf', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sf_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4])
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'clsf', m]]

def detect(rom, platform):
    r = bytes(rom)
    return platform == 'md' and (r.find(_CL_SIG) >= 0 or r.find(_SF_SIG, 0, min(len(r), 0x20000)) >= 0)


def scan_tables(rom, platform):
    return cl_scan(rom) + sf_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] == 'clsf':
        return sf_decode(rom, e[0])
    return cl_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'clsf':
        return sf_encode(data, meta['w'], meta['h'])
    return cl_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'clsf':
        x = sf_decode(rom, off)
        return (len(x[0]), x[1]) if x else None
    x = cl_decode(rom, off, max(max_size, 0x20000))
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'cllz': CLFmt, 'clsf': SFFmt}
