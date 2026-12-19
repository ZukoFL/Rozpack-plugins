# -*- coding: utf-8 -*-
"""Плагін Rozpack. Warthog: словникове стиснення з кодами по 1–4 ніббли (Tom and Jerry in Mouse Attacks!, GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import Counter as _WCounter

API = 1
NAME = 'Warthog (Tom and Jerry in Mouse Attacks!)'
PLATFORMS = ('gb',)
ORDER = 79
FORMATS = {'whdc': 'Warthog словник + коди ніббл (GBC)'}


# =====================================================================
#  Блок: [кількість символів − 1 (слово LE)][n1|n2<<4][n3|n4<<4] — скільки значень першого ніббла
#  відведено під коди довжиною 1, 2, 3, 4 ніббли; далі для кожного непорожнього класу — скільки в ньому
#  рядків по 1, 2, 3, 4 байти (клас 1 — ніббли, клас 2 — байти, клас 3 — по 12 біт, клас 4 — слова);
#  [зсув словника від початку блоку (слово)], потік кодів (ніббли, молодший першим), словник —
#  рядки класів підряд. Код = номер рядка в класі; рядок копіюється у вивід.
#  Розпаковувач — $284A у банку 0. Повноекранні картинки (заставки, меню). Лише заміна на місці.
# =====================================================================
_WH_SIG = _re.compile(rb'\xf0(.)\xa7\xc2..\x3c\xe0\1\x7e\xe6\x0f\xc9\x3d\xe0\1\x2a\xe6\xf0\xcb\x37\xc9', _re.S)
_WH_CAP = (1, 16, 256, 4096)


def _wh_header(r, o):
    p = o
    cnt = r[p] | r[p + 1] << 8
    n = (r[p + 2] & 15, r[p + 2] >> 4, r[p + 3] & 15, r[p + 3] >> 4)
    p += 4
    c = [(0, 0, 0, 0)] * 4
    if n[0]:
        c[0] = (r[p] & 15, r[p] >> 4, r[p + 1] & 15, r[p + 1] >> 4)
        p += 2
    if n[1]:
        c[1] = tuple(r[p:p + 4])
        p += 4
    if n[2]:
        b = r[p:p + 6]
        c[2] = (b[0] | (b[1] & 15) << 8, (b[1] >> 4) | b[2] << 4, b[3] | (b[4] & 15) << 8, (b[4] >> 4) | b[5] << 4)
        p += 6
    if n[3]:
        c[3] = tuple(r[p + 2 * i] | r[p + 2 * i + 1] << 8 for i in range(4))
        p += 8
    off = r[p] | r[p + 1] << 8
    return cnt, n, c, p + 2, o + off


def wh_decode(r, o, maxd=0x10000, exact=False):
    """(дані, довжина блоку) або None. exact — потік має закінчуватися точно перед словником."""
    try:
        cnt, n, c, sp, dp = _wh_header(r, o)
    except IndexError:
        return None
    if not 0 < sum(n) <= 16 or dp <= sp:
        return None
    for k in range(4):
        if (not n[k] and sum(c[k])) or sum(c[k]) > n[k] * _WH_CAP[k]:
            return None
    secs = []
    b = dp
    for k in range(4):
        s = []
        for L, cn in enumerate(c[k], 1):
            s.append((b, L, cn))
            b += L * cn
        secs.append(s)
    end = b
    if end > len(r):
        return None
    st = (0, n[0], n[0] + n[1], n[0] + n[1] + n[2])
    p, half = sp, 0
    out = bytearray()
    for _ in range(cnt + 1):
        if p >= dp:
            return None
        v = r[p] >> 4 if half else r[p] & 15
        p, half = (p + 1, 0) if half else (p, 1)
        k = 3 if v >= st[3] else 2 if v >= st[2] else 1 if v >= st[1] else 0
        code = v
        for _ in range(k):
            if p >= dp:
                return None
            x = r[p] >> 4 if half else r[p] & 15
            p, half = (p + 1, 0) if half else (p, 1)
            code = code << 4 | x
        code -= st[k] << (4 * k)
        for q0, L, cn in secs[k]:
            if code < cn:
                q = q0 + L * code
                out += r[q:q + L]
                break
            code -= cn
        else:
            return None
        if len(out) > maxd:
            return None
    if exact and p + half != dp:
        return None
    return bytes(out), end - o


def _wh_assign(fr):
    N = len(fr)
    pre = [0]
    for f in fr:
        pre.append(pre[-1] + f)

    def S(a, b):
        a, b = min(a, N), min(b, N)
        return pre[b] - pre[a] if b > a else 0
    best = None
    for n1 in range(16):
        for n2 in range(min(16, 17 - n1)):
            for n3 in range(min(16, 17 - n1 - n2)):
                cap = n1 + 16 * n2 + 256 * n3
                n4 = 0 if N <= cap else -(-(N - cap) // 4096)
                tot = n1 + n2 + n3 + n4
                if tot > 16 or n4 > 15 or (tot == 16 and N >= cap + 4096 * n4):
                    continue
                c = S(0, n1) + 2 * S(n1, n1 + 16 * n2) + 3 * S(n1 + 16 * n2, cap) + 4 * S(cap, N)
                if best is None or c < best[0]:
                    best = (c, (n1, n2, n3, n4))
    if best is None:
        raise ValueError('Забагато різних рядків у словнику.')
    return best[1]


def _wh_build(toks, fr):
    order = sorted(fr, key=lambda s: (-fr[s], len(s), s))
    ns = _wh_assign([fr[s] for s in order])
    cls = []
    k = 0
    for cl in range(4):
        take = order[k:k + ns[cl] * _WH_CAP[cl]]
        k += len(take)
        cls.append(take)
    groups = [[sorted([s for s in cls[c] if len(s) == L], key=lambda s: -fr[s]) for L in (1, 2, 3, 4)]
              for c in range(4)]
    gc = [[len(groups[c][L]) for L in range(4)] for c in range(4)]
    if max(gc[0]) > 15 or max(gc[1]) > 255 or max(gc[2]) > 4095:
        return None
    code = {}
    st = (0, ns[0], ns[0] + ns[1], ns[0] + ns[1] + ns[2])
    for c in range(4):
        idx = 0
        for L in range(4):
            for s in groups[c][L]:
                code[s] = ((st[c] << (4 * c)) + idx, c + 1)
                idx += 1
    nib = []
    for t in toks:
        v, ln = code[t]
        for j in range(ln - 1, -1, -1):
            nib.append((v >> (4 * j)) & 15)
    stream = bytearray((len(nib) + 1) // 2)
    for j, x in enumerate(nib):
        stream[j >> 1] |= x << 4 if j & 1 else x
    hdr = bytearray((len(toks) - 1).to_bytes(2, 'little'))
    hdr += bytes((ns[0] | ns[1] << 4, ns[2] | ns[3] << 4))
    if ns[0]:
        hdr += bytes((gc[0][0] | gc[0][1] << 4, gc[0][2] | gc[0][3] << 4))
    if ns[1]:
        hdr += bytes(gc[1])
    if ns[2]:
        a = gc[2]
        hdr += bytes((a[0] & 255, a[0] >> 8 | (a[1] & 15) << 4, a[1] >> 4,
                      a[2] & 255, a[2] >> 8 | (a[3] & 15) << 4, a[3] >> 4))
    if ns[3]:
        for x in gc[3]:
            hdr += x.to_bytes(2, 'little')
    hdr += (len(hdr) + 2 + len(stream)).to_bytes(2, 'little')
    return bytes(hdr) + bytes(stream) + b''.join(b''.join(groups[c][L]) for c in range(4) for L in range(4))


def _wh_try(d, fmin, rounds=8, ncand=6000):
    n = len(d)
    D = {bytes((b,)) for b in set(d)}
    cost = {s: 2.0 for s in D}
    cand = _WCounter()
    for L in (2, 3, 4):
        for i in range(n - L + 1):
            cand[d[i:i + L]] += 1
    best = None
    for rnd in range(rounds):
        if rnd < rounds - 2:
            add = []
            for s, f in cand.items():
                if s in cost or f < fmin:
                    continue
                ben = f * (sum(cost.get(bytes((ch,)), 3) for ch in s) - 3) - len(s) * 2
                if ben > 0:
                    add.append((ben, s))
            add.sort(reverse=True)
            for _b, s in add[:ncand]:
                cost[s] = 3.0
        INF = 1e18
        bc = [INF] * (n + 1)
        how = [0] * (n + 1)
        bc[n] = 0
        for i in range(n - 1, -1, -1):
            b, h = INF, 0
            for L in (1, 2, 3, 4):
                if i + L > n:
                    break
                c = cost.get(d[i:i + L])
                if c is not None and c + bc[i + L] < b:
                    b, h = c + bc[i + L], L
            bc[i], how[i] = b, h
        toks = []
        i = 0
        while i < n:
            toks.append(d[i:i + how[i]])
            i += how[i]
        fr = _WCounter(toks)
        if len(toks) > 0x10000:
            return best
        out = _wh_build(toks, fr)
        if out is not None and (best is None or len(out) < len(best)):
            best = out
        order = sorted(fr, key=lambda s: (-fr[s], len(s), s))
        ns = _wh_assign([fr[s] for s in order])
        cost = {}
        k = 0
        for cl in range(4):
            for _j in range(ns[cl] * _WH_CAP[cl]):
                if k < len(order):
                    s = order[k]
                    cost[s] = cl + 1 + 2 * len(s) / fr[s]
                    k += 1
        for b in set(d):
            cost.setdefault(bytes((b,)), 5.0)
    return best


def wh_encode(data):
    d = bytes(data)
    if not d or len(d) > 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    best = None
    for fmin in (2, 3, 4):
        c = _wh_try(d, fmin)
        if c is not None and (best is None or len(c) < len(best)):
            best = c
    if best is None:
        raise ValueError('Не вдалося стиснути дані цим форматом.')
    x = wh_decode(best, 0)
    if not x or x[0] != d:
        raise ValueError('Внутрішня помилка пакувальника.')
    return best


def wh_scan(rom):
    r = bytes(rom)
    if not _WH_SIG.search(r, 0, min(len(r), 0x4000)):
        return []
    res = []
    end = 0
    for o in range(0x4000, len(r) - 16):
        if o < end:
            continue
        b, c = r[o + 2], r[o + 3]
        s = (b & 15) + (b >> 4) + (c & 15) + (c >> 4)
        if not 0 < s <= 16 or not (r[o] | r[o + 1]):
            continue
        x = wh_decode(r, o, exact=True)
        if x and len(x[0]) >= 64 and (o & 0x3FFF) + x[1] <= 0x4000:
            res.append([o, len(x[0]), x[1], 'whdc', None])
            end = o + x[1]
    return res


class WarthogFmt(Fmt):
    """Адреси картинок — у таблицях зсувів на початку банків: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреса блоку записана в таблиці свого банку.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = wh_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'whdc', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _WH_SIG.search(bytes(rom), 0, min(len(rom), 0x4000)) is not None


def scan_tables(rom, platform):
    return wh_scan(rom) if platform == 'gb' else []


def unpack(rom, e):
    return wh_decode(rom, e[0])


def pack(data, kind, meta):
    return wh_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = wh_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'whdc': WarthogFmt}
