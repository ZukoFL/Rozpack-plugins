# -*- coding: utf-8 -*-
"""Плагін Rozpack. HotGen: LZ Star Wars Episode I: Obi-Wan's Adventures (Game Boy Color).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'HotGen (Star Wars Episode I: Obi-Wan\'s Adventures)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'hglz': 'HotGen LZ'}


# =====================================================================
#  Потік команд без заголовка. Байт c:
#    біт 0 = 0: c >> 1 байтів як є (c = 0 — кінець);
#    біт 0 = 1: [b] — копія ((c >> 3) & $1F) + 3 байтів з відстані $400 − (((c >> 1) & 3) << 8 | b).
#  Розмір у блоці не записаний. Розпаковувач у банку 0 (HL = блок, DE = куди).
#  Де шукаємо:
#    рівні — заголовок 12 байтів [w][h]…, за ним карта w·h і тайли w·h·16: два потоки підряд, гра
#            читає другий одразу за кінцем першого, тому в Rozpack це один блок (карта, потім тайли);
#    кімнати — [w][h] + карта w·h·2, на заголовок вказує запис [банк][адреса];
#    код — LD HL,блок (+ LD DE) перед CALL розпаковувача.
#  Адреси записані в даних рівнів і в коді, тож блоки замінюються лише на місці, і розмір
#  розпакованих даних має лишатися тим самим (гра бере його з заголовка). Гра читає наступні дані
#  одразу за кінцем потоку, тому стиснений блок пакувальник доводить рівно до довжини оригіналу.
# =====================================================================
_HG_SIG = _re.compile(rb'\x2a\x0f\x30.\xe0(.)\xf6\xfc\x47\x2a\x4f\xf0\1\xe6\x7c\x0f\x0f', _re.S)


def hg_decode(r, o, maxo=0x8000):
    out = bytearray()
    q = o
    try:
        while True:
            c = r[q]
            q += 1
            if not c & 1:
                n = c >> 1
                if not n:
                    return bytes(out), q - o
                if q + n > len(r):
                    return None
                out += r[q:q + n]
                q += n
            else:
                d = 0x400 - (((c >> 1) & 3) << 8 | r[q])
                q += 1
                if d > len(out):
                    return None
                for i in range(((c >> 3) & 31) + 3):
                    out.append(out[-d])
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def hg_encode(data, target=None):
    """target — точна довжина потоку: гра читає дані одразу за кінцем блоку, тож коротший потік
    доповнюємо (ділимо літеральні серії, за потреби замінюємо повтори літералами)."""
    d = bytes(data)
    n = len(d)
    ml = [0] * n
    md = [0] * n
    heads = {}
    for i in range(n - 2):
        key = d[i:i + 3]
        lst = heads.get(key)
        if lst:
            lim = min(34, n - i)
            for s in reversed(lst):
                dist = i - s
                if dist > 0x400:
                    break
                L = 3
                while L < lim and d[s + L] == d[i + L]:
                    L += 1
                if L > ml[i]:
                    ml[i], md[i] = L, dist
                    if L == lim:
                        break
        else:
            lst = heads[key] = []
        lst.append(i)
        if len(lst) > 1024:
            del lst[:512]
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = INF, None
        for k in range(1, min(127, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < c:
                c, h = v, ('L', k)
        for L in range(3, ml[i] + 1):
            v = 2 + cost[i + L]
            if v < c:
                c, h = v, ('M', L)
        cost[i], how[i] = c, h
    toks = []
    i = 0
    while i < n:
        t, k = how[i]
        toks.append([t, i, k])
        i += k
    size = cost[0] + 1
    if target is not None and size < target:
        need = target - size
        while need > 0:
            sp = next((t for t in toks if t[0] == 'L' and t[2] >= 2), None)
            if sp is not None:
                j = toks.index(sp)
                toks[j:j + 1] = [['L', sp[1], 1], ['L', sp[1] + 1, sp[2] - 1]]
                need -= 1
                continue
            ms = [t for t in toks if t[0] == 'M' and t[2] - 1 <= need]
            if not ms:
                break
            m = max(ms, key=lambda t: t[2])     # повтор → літерали: +(L − 1) байт, далі знову ділимо
            m[0] = 'L'
            need -= m[2] - 1
        if need:
            raise ValueError('Не вдалося підігнати стиснений блок під точний розмір оригіналу.')
    out = bytearray()
    for t, i, k in toks:
        if t == 'L':
            while k:
                c = min(k, 127)
                out.append(c << 1)
                out += d[i:i + c]
                i += c
                k -= c
        else:
            v = 0x400 - md[i]
            out += bytes(((k - 3) << 3 | (v >> 8) << 1 | 1, v & 0xFF))
    out.append(0)
    return bytes(out)


def hg_scan(rom):
    r = bytes(rom)
    if not _HG_SIG.search(r, 0, 0x4000):
        return []
    N = len(r)
    nb = N // 0x4000
    found = {}

    def fits(o, x):
        return (o & 0x3FFF) + x[1] <= 0x4000

    # рівні: заголовок 12 байтів, карта w·h, тайли w·h·16
    for o in range(0x4000, N - 12):
        w, h = r[o], r[o + 1]
        if not (4 <= w <= 64 and 4 <= h <= 64) or (o & 0x3FFF) > 0x3FF0:
            continue
        x = hg_decode(r, o + 12, w * h + 1)
        if not x or len(x[0]) != w * h or not fits(o + 12, x):
            continue
        y = hg_decode(r, o + 12 + x[1], w * h * 16 + 1)
        if y and len(y[0]) == w * h * 16 and fits(o + 12 + x[1], y):
            # гра читає тайли одразу після кінця карти (HL іде далі) — тож це один блок із двох потоків
            found[o + 12] = ((x[0] + y[0], x[1] + y[1]), 'рівень: карта %d×%d + тайли' % (w, h), (w * h, x[1], y[1]))
    # кімнати: [w][h] + w·h·2, на заголовок є запис [банк][адреса]
    refs = set()
    for i in range(N - 3):
        bk = r[i]
        if 0 < bk < nb:
            a = r[i + 1] | r[i + 2] << 8
            if 0x4000 <= a < 0x8000:
                refs.add(bk * 0x4000 + a - 0x4000)
    for o in sorted(refs):
        if o + 2 >= N:
            continue
        w, h = r[o], r[o + 1]
        if w < 8 or h < 8 or w * h * 2 > 0x4000 or o + 2 in found:
            continue
        x = hg_decode(r, o + 2, w * h * 2 + 1)
        if x and len(x[0]) == w * h * 2 and fits(o + 2, x):
            found[o + 2] = (x, 'кімната', None)
    # код: LD HL,блок (+ LD DE) перед CALL/JP розпаковувача
    ents = set()
    for m0 in _HG_SIG.finditer(r, 0, 0x4000):
        ents.add(m0.start())                       # LD A,[HL+] — вхід із команди
        k = r.rfind(b'\xb7\xc8\x47', max(0, m0.start() - 0x18), m0.start())
        if k >= 0:
            ents.add(k)                            # OR A / RET Z — вхід із лічильником літералів в A
    for m in _re.finditer(rb'[\xcd\xc3](..)', r, _re.S):
        t = m.group(1)[0] | m.group(1)[1] << 8
        if t not in ents:
            continue
        i = m.start()
        mm = _re.search(rb'\x21(..)(?:\x11..)?$', r[max(0, i - 6):i], _re.S)
        if not mm:
            continue
        a = mm.group(1)[0] | mm.group(1)[1] << 8
        if a < 0x4000:
            o = a
        else:
            bk = i // 0x4000
            if not bk:
                z = r.rfind(b'\xea\x00\x21', max(0, i - 40), i)
                k = r.rfind(b'\x3e', max(0, z - 8), z) if z > 0 else -1
                if k < 0:
                    continue
                bk = r[k + 1]
            o = bk * 0x4000 + a - 0x4000
        if o in found or not 0 <= o < N:
            continue
        x = hg_decode(r, o)
        if x and len(x[0]) >= 16 and fits(o, x):
            found[o] = (x, 'з коду', None)
    res = []
    end = 0
    for o in sorted(found):
        x, what, split = found[o]
        if o < end:
            continue
        meta = {'n': len(x[0]), 'what': what, 'clen': x[1]}
        if split:
            meta['split'], meta['c1'], meta['c2'] = split
        res.append([o, len(x[0]), x[1], 'hglz', meta])
        end = o + x[1]
    return res


class HGFmt(Fmt):
    """Адреси блоків — у даних рівнів і в коді: лише заміна на місці, розмір даних незмінний."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить ці блоки через дані рівнів і код, які Rozpack не переписує: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = hg_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _HG_SIG.search(bytes(rom), 0, 0x4000) is not None


def scan_tables(rom, platform):
    return hg_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def hg_unpack(rom, e):
    x = hg_decode(rom, e[0])
    sp = (e[4] if len(e) > 4 and isinstance(e[4], dict) else {}).get('split')
    if not x or not sp:
        return x
    y = hg_decode(rom, e[0] + x[1])
    return (x[0] + y[0], x[1] + y[1]) if y else None


def unpack(rom, e):
    return hg_unpack(rom, e)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (гра бере його із заголовка рівня або кімнати).' % n)
    m = meta or {}
    sp = m.get('split')
    if sp:
        return hg_encode(data[:sp], m.get('c1')) + hg_encode(data[sp:], m.get('c2'))
    return hg_encode(data, m.get('clen'))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'hglz': HGFmt}
