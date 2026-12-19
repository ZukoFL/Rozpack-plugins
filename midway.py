# -*- coding: utf-8 -*-
"""Плагін Rozpack. Midway: Ultimate Mortal Kombat 3, Virtual Bart (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Midway'
PLATFORMS = ('md',)
ORDER = 50
FORMATS = {'mk3': 'Midway'}


# =====================================================================
#  Mega Drive: Ultimate Mortal Kombat 3 (розпаковувач $C8EA). Заголовок: режим (слово 1–3),
#  розмір (слово), для режимів 1/2 — підрежим (1 — суцільно, 2 — спершу парні байти, потім непарні).
#  Режим 1 — лише команди, режим 2 — байт прапорців на 8 елементів (1 — байт як є);
#  команди: копія (3–18 байт, до 2 КБ назад), заповнення, зростаючі байти, серія байтів як є.
#  Режим 3 — серії слів з окремого потоку.
# =====================================================================
_MK3_TRIES = 1024
_MK3_SIG = _re.compile(rb'\x10\x18\x6a\x16\xd0\x40\x72\x00\x12\x00\xe7\x49\x12\x18\x52\x41')

def mk3_decompress(rom, off, max_out=0x10000):
    """UMK3 (Mega Drive, C8EA). Повертає (дані, стиснений_розмір) або None.
    Заголовок: режим (слово 1–3), розмір (слово); для 1/2 — байт підрежиму (1 — суцільно, 2 — дві площини)."""
    n = len(rom)
    try:
        mode = (rom[off] << 8) | rom[off + 1]
        size = (rom[off + 2] << 8) | rom[off + 3]
        if mode not in (1, 2, 3) or size == 0 or size > max_out:
            return None
        p = off + 4
        if mode == 3:
            wp = p + ((rom[p] << 8) | rom[p + 1])
            p += 2
            out = bytearray()
            while True:
                b = rom[p]; p += 1
                if b & 0x80:
                    k = 128 - (b & 0x7F)
                    out += rom[wp:wp + 2 * k]; wp += 2 * k
                else:
                    if b == 0:
                        break
                    w = rom[wp:wp + 2]; wp += 2
                    out += w * (129 - b)
                if len(out) > max_out:
                    return None
            if len(out) != size:
                return None
            return bytes(out), max(p, wp) - off
        sub = rom[p]; p += 1
        if sub not in (1, 2):
            return None
        if sub == 1:
            out = bytearray()

            def put(v):
                out.append(v)
            def get(i):
                return out[i]
            pos = lambda: len(out)
        else:
            # дві площини: спершу парні байти, потім непарні
            buf = bytearray(size + 2)
            st = {'a': 0}
            def put(v):
                if st['a'] >= len(buf):
                    raise IndexError
                buf[st['a']] = v
                st['a'] += 2
            def get(i):
                return buf[i]
            pos = lambda: st['a']
            d3 = size if size & 1 else size - 1
            written = set()
        def copy(dist, k):
            if sub == 1:
                s = len(out) - dist
                if s < 0:
                    raise ValueError
                for i in range(k):
                    out.append(out[s + i])
            else:
                s = st['a'] - 2 * dist
                if s < 0:
                    s += d3
                if s < 0:
                    raise ValueError
                for i in range(k):
                    put(buf[s]); s += 2
        if mode == 1:
            while True:
                b = rom[p]; p += 1
                if sub == 1:
                    if b & 0x80:
                        dist = ((((b >> 4) & 7) << 8) | rom[p]) + 1; p += 1
                        copy(dist, 18 - (b & 15))
                    elif b & 0x40:
                        k = 64 - (b & 0x3F)
                        for _ in range(k):
                            put(rom[p]); p += 1
                    elif b & 0x20:
                        copy((b & 0x1F) + 1, 1)
                    else:
                        if not b & 0x1F:
                            break
                        v = rom[p]; p += 1
                        for _ in range(34 - (b & 0x1F)):
                            put(v)
                else:
                    if b & 0x80:
                        dist = ((((b >> 4) & 7) << 8) | rom[p]) + 1; p += 1
                        copy(dist, 18 - (b & 15))
                    elif b & 0x40:
                        for _ in range(64 - (b & 0x3F)):
                            put(rom[p]); p += 1
                    elif b & 0x20:
                        v = rom[p]; p += 1
                        for _ in range(34 - (b & 0x1F)):
                            put(v); v = (v + 1) & 0xFF
                    else:
                        if not b & 0x1F:
                            if st['a'] & 1:
                                break
                            st['a'] = 1
                            continue
                        v = rom[p]; p += 1
                        for _ in range(34 - (b & 0x1F)):
                            put(v)
                if pos() > max_out + 2:
                    return None
        else:
            done = False
            while not done:
                fl = rom[p]; p += 1
                for _ in range(8):
                    if fl & 0x80:
                        put(rom[p]); p += 1
                    else:
                        b = rom[p]; p += 1
                        if b & 0x80:
                            dist = ((((b >> 4) & 7) << 8) | rom[p]) + 1; p += 1
                            copy(dist, 18 - (b & 15))
                        elif b & 0x40:
                            v = rom[p]; p += 1
                            for _ in range(66 - (b & 0x3F)):
                                put(v)
                        elif b == 0:
                            if sub == 1 or st['a'] & 1:
                                done = True
                                break
                            st['a'] = 1
                        else:
                            v = rom[p]; p += 1
                            for _ in range(66 - (b & 0x3F)):
                                put(v); v = (v + 1) & 0xFF
                    fl = (fl << 1) & 0xFF
                if pos() > max_out + 2:
                    return None
        if sub == 1:
            if len(out) != size:
                return None
            return bytes(out), p - off
        return bytes(buf[:size]), p - off
    except (IndexError, ValueError):
        return None

def _mk3_lcp(data, j, i, lim):
    if data[j:j + lim] == data[i:i + lim]:
        return lim
    lo, hi = 0, lim
    while hi - lo > 1:
        m = (lo + hi) >> 1
        if data[j + lo:j + m] == data[i + lo:i + m]:
            lo = m
        else:
            hi = m
    return lo

def _mk3_parse(seq, start, bound, mode, sub):
    """Розбиття seq[start:] (позиції до start — уже виведене). bound — межа площин:
    джерело копії не може її перетинати. Вартість у восьмих байта."""
    n = len(seq)
    INF = 1 << 60
    cost = {start: 0}
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[start] = 0
    head = {}
    prev = [-1] * n
    for j in range(0, start):
        if j + 3 <= n:
            k = seq[j:j + 3]
            prev[j] = head.get(k, -1)
            head[k] = j
    run = [1] * (n + 1)
    inc = [1] * (n + 1)
    for i in range(n - 2, start - 1, -1):
        if seq[i + 1] == seq[i]:
            run[i] = run[i + 1] + 1
        if seq[i + 1] == (seq[i] + 1) & 0xFF:
            inc[i] = inc[i + 1] + 1
    TOK = 17 if mode == 2 else 16
    for i in range(start, n):
        c0 = cost[i]
        if c0 < INF:
            def relax(k, c, t):
                if c0 + c < cost[i + k]:
                    cost[i + k] = c0 + c
                    back[i + k] = (k, t)
            if mode == 2:
                relax(1, 9, ('L', 1))
                fmax, imax = 66, 65
            else:
                for k in range(1, min(64, n - i) + 1):
                    relax(k, 8 + 8 * k, ('L', k))
                fmax, imax = 33, (33 if sub == 2 else 0)
                if sub == 1:
                    for d in range(1, min(32, i) + 1):
                        if seq[i - d] == seq[i]:
                            relax(1, 8, ('N', d))
                            break
            r = min(run[i], fmax)
            for k in range(3, r + 1):
                relax(k, TOK, ('F', k))
            q = min(inc[i], imax)
            for k in range(3, q + 1):
                relax(k, TOK, ('I', k))
            if i + 3 <= n:
                j = head.get(seq[i:i + 3], -1)
                lim = min(18, n - i)
                bl = 2
                tries = 0
                while j >= 0 and i - j <= 2048 and tries < _MK3_TRIES:
                    l2 = lim if j >= bound or j + lim <= bound else bound - j
                    if bl < l2 and seq[j + bl] == seq[i + bl]:
                        l = _mk3_lcp(seq, j, i, l2)
                        if l > bl:
                            for k in range(bl + 1, l + 1):
                                relax(k, TOK, ('C', i - j, k))
                            bl = l
                            if l == lim:
                                break
                    j = prev[j]
                    tries += 1
        if i + 3 <= n:
            key = seq[i:i + 3]
            prev[i] = head.get(key, -1)
            head[key] = i
    toks = []
    i = n
    while i > start:
        k, t = back[i]
        toks.append((i - k, t))
        i -= k
    toks.reverse()
    return toks

def _mk3_emit(seq, toks, mode, sub, items):
    for pos, t in toks:
        if t[0] == 'L':
            if mode == 2:
                items.append((1, bytes((seq[pos],))))
            else:
                k = t[1]
                items.append((0, bytes((0x40 | (64 - k),)) + bytes(seq[pos:pos + k])))
        elif t[0] == 'N':
            items.append((0, bytes((0x20 | (t[1] - 1),))))
        elif t[0] == 'C':
            d = t[1] - 1
            items.append((0, bytes((0x80 | ((d >> 8) << 4) | (18 - t[2]), d & 0xFF))))
        elif t[0] == 'F':
            k = t[1]
            items.append((0, bytes(((0x40 | (66 - k)) if mode == 2 else (34 - k), seq[pos]))))
        else:
            k = t[1]
            items.append((0, bytes(((66 - k) if mode == 2 else (0x20 | (34 - k)), seq[pos]))))

def _mk3_build(data, mode, sub):
    if sub == 1:
        seq = data
        items = []
        _mk3_emit(seq, _mk3_parse(seq, 0, 0, mode, sub), mode, sub, items)
        items.append((0, b'\x00'))
    else:
        ev, od = data[0::2], data[1::2]
        seq = ev + od
        items = []
        _mk3_emit(seq[:len(ev)], _mk3_parse(seq[:len(ev)], 0, 0, mode, sub), mode, sub, items)
        items.append((0, b'\x00'))
        _mk3_emit(seq, _mk3_parse(seq, len(ev), len(ev), mode, sub), mode, sub, items)
        items.append((0, b'\x00'))
    out = bytearray((0, mode, len(data) >> 8, len(data) & 0xFF, sub))
    if mode == 2:
        for g in range(0, len(items), 8):
            grp = items[g:g + 8]
            fl = 0
            for k, (lit, _b) in enumerate(grp):
                if lit:
                    fl |= 0x80 >> k
            out.append(fl)
            for _l, b in grp:
                out += b
    else:
        for _l, b in items:
            out += b
    if len(out) & 1:
        out.append(0)
    return bytes(out)

def _mk3_build3(data):
    """Режим 3: потік команд (серії слів), окремо — потік слів (з парної адреси)."""
    w = [data[k:k + 2] for k in range(0, len(data), 2)]
    n = len(w)
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if w[i + 1] == w[i]:
            run[i] = run[i + 1] + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = INF, None
        for k in range(2, min(run[i], 128) + 1):
            v = 3 + cost[i + k]
            if v < c:
                c, h = v, ('R', k)
        for k in range(1, min(128, n - i) + 1):
            v = 1 + 2 * k + cost[i + k]
            if v < c:
                c, h = v, ('L', k)
        cost[i], how[i] = c, h
    cmd = bytearray()
    words = bytearray()
    i = 0
    while i < n:
        t, k = how[i]
        if t == 'R':
            cmd.append(129 - k)
            words += w[i]
        else:
            cmd.append(0x80 | (128 - k) & 0x7F)
            for j in range(i, i + k):
                words += w[j]
        i += k
    cmd.append(0)
    if len(cmd) & 1:
        cmd.append(0)
    return bytes((0, 3, len(data) >> 8, len(data) & 0xFF)) + struct.pack('>H', len(cmd) + 2) + bytes(cmd) + bytes(words)

def mk3_compress(data):
    """UMK3 (Mega Drive): пробуємо режими 1 і 2, суцільно й дві площини, і режим 3 — беремо найкоротший."""
    data = bytes(data)
    best = _mk3_build3(data) if len(data) % 2 == 0 and len(data) else None
    for mode in (1, 2):
        for sub in (1, 2):
            if sub == 2 and len(data) < 2:
                continue
            b = _mk3_build(data, mode, sub)
            if best is None or len(b) < len(best):
                best = b
    return best


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
# Mega Drive: блоки шукаються перебором зсувів разом із вбудованими форматами (і раніше за них)
MD_PROBES_FIRST = ('mk3',)
MD_NO_DIVISOR = ('mk3',)


def md_probe_on(rom, kind):
    """Чи шукати формат у цьому ROM: лише якщо в коді гри є розпаковувач."""
    return bool(_MK3_SIG.search(bytes(rom[:min(len(rom), 0x100000)])))


def md_extra_candidates(rom, cand):
    """Деякі блоки лежать поруч із кодом і адресуються LEA (d16,PC),An."""
    n = len(rom)
    pcrel = set()
    for m in _re.finditer(rb'[\x41\x43\x45\x47\x49\x4b\x4d\x4f]\xfa', bytes(rom[:min(n, 0x100000)])):
        p = m.start()
        if not p & 1 and p + 4 <= n:
            t = p + 2 + int.from_bytes(rom[p + 2:p + 4], 'big', signed=True)
            if 0x200 <= t < n - 4 and t not in cand:
                pcrel.add(t)
    return pcrel


def md_accept(kind, size, clen):
    return size <= clen * 40          # такого стиснення в грі немає — випадковий збіг


def unpack(rom, e):
    return mk3_decompress(rom, e[0])


def pack(data, kind, meta):
    return mk3_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if off & 1:
        return None
    r = mk3_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'mk3': MDGameFmt}
