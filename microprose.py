# -*- coding: utf-8 -*-
"""Плагін Rozpack. MicroProse: ресурси Pirates! Gold (Mega Drive) — тайли (Kosinski) і карти тайлів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'MicroProse (Pirates! Gold)'
PLATFORMS = ('md',)
ORDER = 79
FORMATS = {'mpts': 'MicroProse: тайли ресурсу (Kosinski)', 'mpmp': 'MicroProse: карта тайлів ресурсу'}


# =====================================================================
#  Pirates! Gold (Mega Drive). Ресурси: таблиця типів (адреса — у коді завантажувача: MOVEA.L #таблиця,A0),
#  у кожного типу — список 32-бітних вказівників на ресурси. Ресурс: заголовок 8 байтів
#  [тайлів (u16)][…][ширина][висота][n][прапорці], далі частини підряд:
#    n ≠ 0 — n × 8 байтів (опис спрайта);
#    тайли ≠ 0 — прапорець $40: Kosinski, інакше тайли як є;
#    n = 0, ширина й висота ≠ 0 — карта тайлів: прапорець $20 — стиснена, інакше слова як є;
#    молодші 4 біти прапорців — ще дрібні частини.
#  Карта: [кількість слів (u16)], команди c: k = (c & $3F) + 1; c >> 6: 0 — k слів з уже розпакованого,
#  починаючи з номера (u16); 1 — [крок][перше]: арифметична послідовність; 2 — слово k разів; 3 — k слів як є.
#  Частини йдуть одна за одною (гра бере наступну там, де закінчилася попередня), тож Rozpack вставляє ресурс
#  цілком: заголовок і решта частин копіюються, вказівник у списку типу переписується — ресурс можна переносити.
# =====================================================================
_MP_LOADER = _re.compile(rb'\x02\x44\x1f\xff\x20\x7c(....)\x42\x40\x10\x03\xe5\x48', _re.S)


def mp_mapdec(r, q, maxw=0x8000):
    """(слова, кінець) або None."""
    try:
        tot = r[q] << 8 | r[q + 1]
        if not tot or tot > maxw:
            return None
        q += 2
        out = []
        while len(out) < tot:
            c = r[q]
            q += 1
            k = (c & 0x3F) + 1
            t = c >> 6
            if t == 0:
                s = r[q] << 8 | r[q + 1]
                q += 2
                for i in range(k):
                    if s + i >= len(out):
                        return None
                    out.append(out[s + i])
            elif t == 1:
                d = r[q] << 8 | r[q + 1]
                v = r[q + 2] << 8 | r[q + 3]
                q += 4
                for _ in range(k):
                    out.append(v)
                    v = (v + d) & 0xFFFF
            elif t == 2:
                out += [r[q] << 8 | r[q + 1]] * k
                q += 2
            else:
                for _ in range(k):
                    out.append(r[q] << 8 | r[q + 1])
                    q += 2
        if len(out) != tot:
            return None
        return out, q
    except IndexError:
        return None


def mp_mapenc(words):
    w = list(words)
    n = len(w)
    if not 0 < n <= 0x7FFF:
        raise ValueError('Карта має містити від 1 до 32767 слів.')
    pos = {}
    for i in range(n - 1):
        pos.setdefault((w[i], w[i + 1]), []).append(i)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best, bh = INF, None
        # як є
        for k in range(1, min(64, n - i) + 1):
            c = 1 + 2 * k + cost[i + k]
            if c < best:
                best, bh = c, (3, k, None)
        # повтор
        k = 1
        while i + k < n and k < 64 and w[i + k] == w[i]:
            k += 1
        for kk in range(2, k + 1):
            c = 3 + cost[i + kk]
            if c < best:
                best, bh = c, (2, kk, None)
        # послідовність
        if i + 2 < n:
            d = (w[i + 1] - w[i]) & 0xFFFF
            k = 2
            while i + k < n and k < 64 and (w[i + k] - w[i + k - 1]) & 0xFFFF == d:
                k += 1
            for kk in range(3, k + 1):
                c = 5 + cost[i + kk]
                if c < best:
                    best, bh = c, (1, kk, d)
        # копія з уже розпакованого
        if i + 1 < n:
            for s in pos.get((w[i], w[i + 1]), ())[:64]:
                if s >= i:
                    break
                k = 2
                while i + k < n and k < 64 and w[s + k] == w[i + k]:
                    k += 1
                for kk in range(2, k + 1):
                    c = 3 + cost[i + kk]
                    if c < best:
                        best, bh = c, (0, kk, s)
        cost[i], how[i] = best, bh
    out = bytearray(struct.pack('>H', n))
    i = 0
    while i < n:
        t, k, x = how[i]
        out.append(t << 6 | (k - 1))
        if t == 0:
            out += struct.pack('>H', x)
        elif t == 1:
            out += struct.pack('>HH', x, w[i])
        elif t == 2:
            out += struct.pack('>H', w[i])
        else:
            for j in range(k):
                out += struct.pack('>H', w[i + j])
        i += k
    return bytes(out)


def _u32(r, a):
    return struct.unpack_from('>I', r, a)[0]


def mp_resources(r):
    """[(адреса ресурсу, тип)] і межі (усі початки ресурсів і таблиць)."""
    m = _MP_LOADER.search(r)
    if not m:
        return [], []
    n = len(r)
    tab = _u32(m.group(1), 0)
    if not 0 < tab < n - 32:
        return [], []
    types = []
    for i in range(8):
        t = _u32(r, tab + 4 * i)
        if not tab < t < n:
            break
        types.append(t)
    res = []
    bounds = set(types) | {tab}
    for ti, t in enumerate(types):
        a = t
        first = None
        while a + 4 <= n:
            p = _u32(r, a)
            if not 0 < p < n or (first is not None and a >= first):
                break
            first = p if first is None else min(first, p)
            res.append((p, ti))
            bounds.add(p)
            a += 4
    return res, sorted(bounds)


def mp_parse(r, p, nxt):
    """Частини ресурсу: {'tiles': (зсув, довжина Kosinski) | None, 'map': (зсув, кінець, w, h) | None, 'end'}."""
    h = r[p:p + 8]
    if len(h) < 8:
        return None
    pos = p + 8
    nt = h[0] << 8 | h[1]
    info = {'tiles': None, 'map': None}
    if h[6]:
        pos += h[6] * 8
    if nt:
        if h[7] & 0x40:
            x = kos_decompress(r, pos, 0x20000)
            if not x or len(x[0]) != nt * 32:
                return None
            info['tiles'] = (pos - p, x[1])
            pos += x[1]
        else:
            pos += nt * 32
    if not h[6] and h[4] and h[5]:
        if h[7] & 0x20:
            x = mp_mapdec(r, pos)
            if not x or len(x[0]) != h[4] * h[5]:
                return None
            info['map'] = (pos - p, x[1] - p, h[4], h[5])
            pos = x[1]
        else:
            pos += h[4] * h[5] * 2
    if pos > nxt:
        return None
    info['end'] = nxt - p
    return info


def mp_scan(rom):
    r = bytes(rom)
    res, bounds = mp_resources(r)
    if not res:
        return []
    import bisect
    out = {}
    for p, ti in res:
        if p in out:
            continue
        k = bisect.bisect_right(bounds, p)
        nxt = bounds[k] if k < len(bounds) else len(r)
        info = mp_parse(r, p, nxt)
        if not info:
            continue
        if info['tiles']:
            t, kl = info['tiles']
            out[p] = [p, (r[p] << 8 | r[p + 1]) * 32, info['end'], 'mpts', {'t': t, 'k': kl}]
        elif info['map']:
            mo, me, w, h = info['map']
            out[p] = [p, w * h * 2, info['end'], 'mpmp', {'m': mo, 'me': me}]
    return [out[p] for p in sorted(out)]


def mp_unpack(rom, e):
    m = e[4]
    p = e[0]
    if e[3] == 'mpts':
        x = kos_decompress(rom, p + m['t'], 0x20000)
        return (x[0], e[2]) if x else None
    x = mp_mapdec(rom, p + m['m'])
    return (b''.join(struct.pack('>H', v) for v in x[0]), e[2]) if x else None


def mp_build(rom, e, data):
    """Увесь ресурс із новими тайлами чи картою."""
    p, m = e[0], e[4]
    data = bytes(data)
    old = bytes(rom[p:p + e[2]])
    if e[3] == 'mpts':
        if not data or len(data) % 32:
            raise ValueError('Розмір тайлів має бути кратний 32 байтам.')
        if len(data) // 32 > 0xFFFF:
            raise ValueError('Забагато тайлів.')
        hdr = struct.pack('>H', len(data) // 32) + old[2:m['t']]
        return hdr + kos_compress(data) + old[m['t'] + m['k']:]
    if len(data) != e[1]:
        raise ValueError('Розмір карти задає заголовок ресурсу: потрібно рівно %d байт.' % e[1])
    words = [data[i] << 8 | data[i + 1] for i in range(0, len(data), 2)]
    return old[:m['m']] + mp_mapenc(words) + old[m['me']:]


class MPFmt(MDGameBigFmt):
    """Ресурс вставляється цілком (заголовок і решта частин копіюються); вказівник — у списку типу."""

    def blob(self, dlg, d, comp):
        key = ('mp', bytes(d))
        if key not in dlg.cache:
            try:
                dlg.cache[key] = (mp_build(dlg.app.rom, dlg.entry, d), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def pack_for(self, rom, e, data):
        return mp_build(rom, e, data)

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Ресурс має починатися з парної адреси.', True)
        return None

    def reprobe(self, app, e):
        return self._probe(app.rom, e[0], e[0] + e[2])

    def _probe(self, r, p, end):
        info = mp_parse(r, p, end)
        if not info:
            return None
        if info['tiles']:
            t, kl = info['tiles']
            return [p, (r[p] << 8 | r[p + 1]) * 32, info['end'], 'mpts', {'t': t, 'k': kl}]
        if info['map']:
            mo, me, w, h = info['map']
            return [p, w * h * 2, info['end'], 'mpmp', {'m': mo, 'me': me}]
        return None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._probe(app.rom, target, target + len(compressed))
        return [x] if x else []


def detect(rom, platform):
    return platform == 'md' and _MP_LOADER.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return mp_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return mp_unpack(rom, e)


def pack(data, kind, meta):
    if kind == 'mpmp':
        data = bytes(data)
        return mp_mapenc([data[i] << 8 | data[i + 1] for i in range(0, len(data) - 1, 2)])
    return kos_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'mpts': MPFmt, 'mpmp': MPFmt}
