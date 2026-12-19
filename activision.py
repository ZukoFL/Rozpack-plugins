# -*- coding: utf-8 -*-
"""Плагін Rozpack. Activision: байт-коди з повторами й арифметичними серіями (Pitfall: The Mayan Adventure, Mega Drive);
той самий кодек у Top Gear 2 (Mega Drive, слова старшим байтом уперед).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Activision (Pitfall: The Mayan Adventure), Top Gear 2'
PLATFORMS = ('md',)
ORDER = 81
FORMATS = {'avpf': 'Activision byte codes (Pitfall MD)', 'avtg': 'Byte codes (Top Gear 2 MD)'}


# =====================================================================
#  Pitfall: The Mayan Adventure (Mega Drive). Потік байт-кодів до 00:
#    01–3F  n байтів як є;
#    40–4F  арифметична серія байтів (крок = останній − передостанній), 3…18;
#    50–5F  те саме для слів (молодший байт першим), 2…17 слів;
#    60–6F  повтор останнього байта 3…18;  70–7F  повтор останнього слова 2…17 разів;
#    80–BF  3 байти з відстані 3…66;  C0–DF + b — 4…11 байтів з відстані до 1026;
#    E0–FF + b + n — n + 5 байтів з відстані до 8194.
#  Ресурс (кадри анімації) — кілька таких потоків поспіль; в описах об'єктів — 16-бітна адреса
#  (банк 64 КБ — той самий, що й опису), загальний розмір і таблиця кадрів [зсув потоку][розмір].
#  Rozpack показує ресурс цілим, стискає кожен потік окремо (зберігаючи їхні розміри) і оновлює
#  зсуви в таблиці кадрів. Лише заміна на місці.
# =====================================================================
_AV_SIG = _re.compile(rb'\x70\x00\x10\x18\xe5\x48\x47\xf9(....)\x26\x73\x00\x00\x4e\xd3', _re.S)


def _av_dec(r, o, maxo=0x10000, be=False):
    """(дані, довжина потоку) або None."""
    out = bytearray(); q = o; L = len(r)
    try:
        while True:
            c = r[q]; q += 1
            if c == 0: break
            if c < 0x40:
                out += r[q:q + c]; q += c
                if q > L: return None
            elif c < 0x50:
                if len(out) < 2: return None
                d = (out[-1] - out[-2]) & 255; v = out[-1]
                for _ in range(c - 0x40 + 3): v = (v + d) & 255; out.append(v)
            elif c < 0x60:
                if len(out) < 4: return None
                if be:
                    w = out[-2] << 8 | out[-1]; p = out[-4] << 8 | out[-3]
                else:
                    w = out[-2] | out[-1] << 8; p = out[-4] | out[-3] << 8
                d = (w - p) & 0xFFFF
                for _ in range(c - 0x50 + 2):
                    w = (w + d) & 0xFFFF
                    out += bytes((w >> 8, w & 255)) if be else bytes((w & 255, w >> 8))
            elif c < 0x70:
                if len(out) < 1: return None
                out += bytes((out[-1],)) * (c - 0x60 + 3)
            elif c < 0x80:
                if len(out) < 2: return None
                out += bytes(out[-2:]) * (c - 0x70 + 2)
            else:
                if c < 0xC0: dist = c - 0x80 + 3; n = 3
                elif c < 0xE0:
                    b = r[q]; q += 1; dist = ((c & 3) << 8 | b) + 3; n = ((c - 0xC0) >> 2) + 4
                else:
                    b = r[q]; n = r[q + 1] + 5; q += 2; dist = ((c - 0xE0) << 8 | b) + 3
                if dist > len(out): return None
                for _ in range(n): out.append(out[-dist])
            if len(out) > maxo: return None
    except IndexError:
        return None
    return bytes(out), q - o


def _av_enc(data, be=False):
    data = bytes(data); n = len(data)
    INF = 1 << 30
    # match finder
    heads = {}
    m3 = [0] * n; m11 = [0] * n; d11 = [0] * n; mL = [0] * n; dL = [0] * n; d3 = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                cnt = 0
                for s in reversed(lst):
                    d = i - s
                    if d > 8194: break
                    if d < 3: continue
                    lim = min(260, n - i)
                    L = 3
                    while L < lim and data[s + L] == data[i + L]: L += 1
                    if d <= 66 and not m3[i]: m3[i] = 1; d3[i] = d
                    if d <= 1026 and L > m11[i]: m11[i] = min(L, 11); d11[i] = d
                    if L > mL[i]: mL[i] = L; dL[i] = d
                    cnt += 1
                    if cnt > 512 or mL[i] == lim: break
                lst.append(i)
            else:
                heads[key] = [i]
    cost = [INF] * (n + 1); how = [None] * (n + 1); cost[n] = 1   # 00 в кінці
    for i in range(n - 1, -1, -1):
        best = INF; bh = None
        for L in range(1, min(63, n - i) + 1):
            v = 1 + L + cost[i + L]
            if v < best: best, bh = v, ('L', L)
        # повтори й арифметика
        if i >= 1:
            v0 = data[i - 1]; k = 0
            while k < 18 and i + k < n and data[i + k] == v0: k += 1
            for L in range(3, k + 1):
                if 1 + cost[i + L] < best: best, bh = 1 + cost[i + L], ('R', L)
        if i >= 2:
            dd = (data[i - 1] - data[i - 2]) & 255; v = data[i - 1]; k = 0
            while k < 18 and i + k < n:
                v = (v + dd) & 255
                if data[i + k] != v: break
                k += 1
            for L in range(3, k + 1):
                if 1 + cost[i + L] < best: best, bh = 1 + cost[i + L], ('A', L)
            k = 0
            while k < 17 and i + 2 * k + 1 < n and data[i + 2 * k] == data[i - 2] and data[i + 2 * k + 1] == data[i - 1]: k += 1
            for W in range(2, k + 1):
                if 1 + cost[i + 2 * W] < best: best, bh = 1 + cost[i + 2 * W], ('W', W)
        if i >= 4:
            if be:
                w = data[i - 2] << 8 | data[i - 1]; p = data[i - 4] << 8 | data[i - 3]
            else:
                w = data[i - 2] | data[i - 1] << 8; p = data[i - 4] | data[i - 3] << 8
            dd = (w - p) & 0xFFFF; k = 0
            while k < 17 and i + 2 * k + 1 < n:
                w = (w + dd) & 0xFFFF
                lo, hi = (w >> 8, w & 255) if be else (w & 255, w >> 8)
                if data[i + 2 * k] != lo or data[i + 2 * k + 1] != hi: break
                k += 1
            for W in range(2, k + 1):
                if 1 + cost[i + 2 * W] < best: best, bh = 1 + cost[i + 2 * W], ('V', W)
        if m3[i] and 1 + cost[i + 3] < best: best, bh = 1 + cost[i + 3], ('C3', 3)
        for L in range(4, m11[i] + 1):
            if 2 + cost[i + L] < best: best, bh = 2 + cost[i + L], ('C11', L)
        for L in range(5, mL[i] + 1):
            if 3 + cost[i + L] < best: best, bh = 3 + cost[i + L], ('CL', L)
        cost[i], how[i] = best, bh
    out = bytearray(); i = 0
    while i < n:
        k, L = how[i]
        if k == 'L': out.append(L); out += data[i:i + L]; i += L
        elif k == 'R': out.append(0x60 + L - 3); i += L
        elif k == 'A': out.append(0x40 + L - 3); i += L
        elif k == 'W': out.append(0x70 + L - 2); i += 2 * L
        elif k == 'V': out.append(0x50 + L - 2); i += 2 * L
        elif k == 'C3': out.append(0x80 + d3[i] - 3); i += 3
        elif k == 'C11':
            d = d11[i] - 3; out += bytes((0xC0 | (L - 4) << 2 | d >> 8, d & 255)); i += L
        else:
            d = dL[i] - 3; out += bytes((0xE0 | d >> 8, d & 255, L - 5)); i += L
    out.append(0)
    return bytes(out)


def av_chain(r, o, total):
    """Потоки поспіль від o до загального розміру: (дані, довжина, [розміри частин]) або None."""
    parts = []
    out = bytearray()
    q = o
    while len(out) < total:
        x = _av_dec(r, q)
        if not x or not x[0] or len(parts) >= 64:
            return None
        parts.append(len(x[0]))
        out += x[0]
        q += x[1]
    return (bytes(out), q - o, parts) if len(out) == total else None


def av_encode(data, meta):
    data = bytes(data)
    parts = (meta or {}).get('parts') or [len(data)]
    if sum(parts) != len(data):
        raise ValueError('Розмір даних має лишитися %d байтів.' % sum(parts))
    out = bytearray()
    p = 0
    for n in parts:
        out += _av_enc(data[p:p + n])
        p += n
    return bytes(out)


def av_scan(rom):
    r = bytes(rom)
    if not _AV_SIG.search(r):
        return []
    found = {}
    cache = {}
    for i in range(0, len(r) - 4, 2):
        s = r[i + 2] << 8 | r[i + 3]
        if s < 32 or s & 31:
            continue
        t = (i & ~0xFFFF) | (r[i] << 8 | r[i + 1])
        if t < 0x200 or t >= len(r) or not 0 < r[t] < 0x40:
            continue
        k = (t, s)
        if k not in cache:
            cache[k] = av_chain(r, t, s)
        if cache[k]:
            found.setdefault(k, []).append(i)
    # ресурси не перекриваються: лишаємо довші (випадкові збіги — короткі й посеред інших)
    keep = []
    for k in sorted(found, key=lambda k: -cache[k][1]):
        t = k[0]
        e = t + cache[k][1]
        if all(e <= a or b <= t for a, b in keep):
            keep.append((t, e))
    res = []
    byst = {}
    for k in found:
        byst.setdefault(k[0], []).append(k)
    for t, e in sorted(keep):
        k = max(byst[t], key=lambda k: cache[k][1])
        d, c, parts = cache[k]
        tabs = ()
        if len(parts) > 1:
            # таблиця кадрів після заголовка: [зсув потоку][розмір] з кроком 10 — без неї ресурс не беремо
            offs = _av_offsets(r, t, parts)
            tabs = tuple(p + 16 for p in found[k] if _av_tab_ok(r, p + 16, offs, parts))
            if not tabs:
                continue
        res.append([t, len(d), c, 'avpf', {'parts': tuple(parts), 'refs': tuple(found[k]), 'tabs': tabs}])
    return res


def _av_offsets(r, t, parts):
    offs = []
    q = t
    for _ in parts:
        offs.append(q - t)
        q += _av_dec(r, q)[1]
    return offs


def _av_tab_ok(r, p, offs, parts):
    return all(r[p + 10 * k:p + 10 * k + 4] == struct.pack('>HH', offs[k], parts[k]) for k in range(len(parts)))


class ActivisionFmt(MDGameBigFmt):
    """Адреса ресурсу — 16-бітна в описах об'єктів (банк — той самий): лише заміна на місці."""

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу ресурсу записано 16-бітним числом в описах об\'єктів гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу ресурсу записано 16-бітним числом в описах об\'єктів гри: '
                    'його можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний ресурс, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def update_tables(self, app, entry, blob, data_len):
        m = entry[4] if len(entry) > 4 and isinstance(entry[4], dict) else {}
        parts = m.get('parts') or ()
        if len(parts) < 2:
            return
        offs = _av_offsets(app.rom, entry[0], parts)          # нові зсуви потоків у вставленому ресурсі
        for p in m.get('tabs', ()):
            for k, o in enumerate(offs):
                struct.pack_into('>H', app.rom, p + 10 * k, o)

    def reprobe(self, app, e):
        x = av_chain(app.rom, e[0], e[1])
        return [e[0], len(x[0]), x[1], 'avpf', dict(e[4], parts=tuple(x[2]))] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = av_chain(app.rom, target, entry[1])
        return [[target, len(x[0]), x[1], 'avpf', dict(entry[4], parts=tuple(x[2]))]] if x else []


# =====================================================================
#  Top Gear 2 (Mega Drive): той самий набір байт-кодів, але серії слів (50–5F) — старшим байтом уперед.
#  Один потік на блок. Адреси: LEA адреса,A0 перед JSR розпаковувач і блоки, що щільно прилягають
#  до знайдених (за 32-бітними вказівниками в описах). Блок можна переносити — Rozpack перепише вказівники.
# =====================================================================
_TG_SIG = bytes.fromhex('1e1808070007660000ce08070006670000b2')


def _tg_calltarget(r, i):
    if i + 6 > len(r):
        return None
    w = r[i] << 8 | r[i + 1]
    if w in (0x4EBA, 0x6100):
        return i + 2 + struct.unpack('>h', r[i + 2:i + 4])[0]
    if w == 0x4EB9:
        return int.from_bytes(r[i + 2:i + 6], 'big')
    if r[i] == 0x61 and r[i + 1]:
        return i + 2 + struct.unpack('b', r[i + 1:i + 2])[0]
    return None


def tg_scan(rom):
    r = bytes(rom)
    dec_at = r.find(_TG_SIG)
    if dec_at < 0:
        return []
    n = len(r)
    found = {}

    def add(a, p):
        if a in found:
            if found[a] and p not in found[a][1]:
                found[a][1].append(p)
            return
        x = _av_dec(r, a, be=True)
        found[a] = (x, [p]) if x and len(x[0]) >= 16 and x[1] < len(x[0]) else None
    for m in _re.finditer(rb'\x41\xf9(....)', r, _re.S):
        if m.start() & 1:
            continue
        a = int.from_bytes(m.group(1), 'big')
        if not 0x200 <= a < n:
            continue
        j = m.end()
        for _ in range(4):                     # LEA …,A0, кілька простих команд, виклик розпаковувача
            if _tg_calltarget(r, j) == dec_at:
                add(a, m.start() + 2)
                break
            w = r[j] << 8 | r[j + 1]
            j += 6 if w in (0x43F9, 0x45F9) else 4 if (w & 0xFFF8) == 0x43E8 else 2
    # 32-бітні вказівники на блоки, що щільно прилягають до знайдених (описи трас, машин)
    ptr = {}
    for i in range(0, n - 4, 2):
        a = int.from_bytes(r[i:i + 4], 'big')
        if 0x200 <= a < n:
            ptr.setdefault(a, []).append(i)
    cache = {}

    def dec(a):
        if a not in cache:
            x = _av_dec(r, a, be=True)
            cache[a] = x if x and len(x[0]) >= 16 and x[1] < len(x[0]) else None
        return cache[a]
    cand = {a: ps for a, ps in ptr.items() if a not in found and not a & 1 and dec(a)}
    changed = True
    while changed:
        changed = False
        good = {a: v for a, v in found.items() if v}
        ends = {a + v[0][1] for a, v in good.items()}
        for a in list(cand):
            x = cache[a]
            if a in ends or a - 1 in ends or a + x[1] in good or a + x[1] + 1 in good:
                found[a] = (x, list(cand.pop(a)))
                changed = True
    res = []
    end = 0
    for a in sorted(k for k, v in found.items() if v):
        x, ps = found[a]
        if a < end:
            continue
        res.append([a, len(x[0]), x[1], 'avtg', {'refs': tuple(ps)}])
        end = a + x[1]
    return res


_TG_SUM = _re.compile(rb'\xd0\x58\xb1\xfc(....)\x66\xf6', _re.S)


def _tg_sum_end(rom):
    """Кінець області, яку гра перевіряє контрольною сумою (сталий у коді), або None."""
    m = _TG_SUM.search(bytes(rom[:0x10000]))
    return int.from_bytes(m.group(1), 'big') if m else None


class TopGearFmt(MDGameBigFmt):
    """Top Gear 2: вказівники — у коді й описах; Rozpack переписує їх при перенесенні.
    Гра рахує контрольну суму лише до сталої адреси в коді (1 МБ) — блок за нею зламає перевірку."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        end = _tg_sum_end(dlg.app.rom)
        if end and tgt != dlg.entry[0] and tgt + len(dlg.blob()) > end:
            return ('Гра перевіряє контрольну суму лише перших %d КБ ROM (стала в коді): блок за цією межею '
                    'зламає перевірку і гра не запуститься. Замініть на місці або зменште дані.' % (end // 1024), True)
        return None

    def go_check(self, dlg, tgt, blob):
        end = _tg_sum_end(dlg.app.rom)
        if end and tgt != dlg.entry[0] and tgt + len(blob) > end:
            return ('Не можна вставити сюди', 'Гра перевіряє контрольну суму лише перших %d КБ ROM (стала в коді): '
                    'блок за цією межею зламає перевірку, і гра не запуститься. Замініть блок на місці '
                    '(стиснені дані мають поміститися в оригінал).' % (end // 1024))
        return None

    def reprobe(self, app, e):
        x = _av_dec(app.rom, e[0], be=True)
        return [e[0], len(x[0]), x[1], 'avtg', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = _av_dec(app.rom, target, be=True)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'avtg', m]]


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'md' and (_AV_SIG.search(r) is not None or r.find(_TG_SIG) >= 0)


def scan_tables(rom, platform):
    if platform != 'md':
        return []
    return av_scan(rom) + tg_scan(rom)


def unpack(rom, e):
    if e[3] == 'avtg':
        return _av_dec(rom, e[0], be=True)
    x = av_chain(rom, e[0], e[1])
    return (x[0], x[1]) if x else None


def pack(data, kind, meta):
    if kind == 'avtg':
        return _av_enc(data, be=True)
    return av_encode(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'avtg':
        x = _av_dec(rom, off, be=True)
        return (len(x[0]), x[1]) if x else None
    return None


BEHAVIORS = {'avpf': ActivisionFmt, 'avtg': TopGearFmt}
