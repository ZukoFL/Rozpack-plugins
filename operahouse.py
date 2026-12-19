# -*- coding: utf-8 -*-
"""Плагін Rozpack. ISCO / Opera House: LZ з кільцем 2 КБ Captain America and the Avengers (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'ISCO / Opera House (Captain America and the Avengers)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'oplz': 'Opera House LZ (кільце 2 КБ)'}


# =====================================================================
#  Ресурс: [слово LE = довжина+2][слово LE = довжина потоку] + потік (може лежати за непарною адресою).
#  Команди: 10nnnnnn — n+1 байтів як є; 11Lpp ccc [c] — шаблон з pp+1 байтів повторити c+2 разів (L=1:
#  лічильник 11 бітів, ще байт); 0ooooooo oooo llll — копія l+2 байтів з кільця 2 КБ на o байтів назад
#  (через тимчасовий буфер: перекриття читає старий вміст кільця). Вивід — у відеопам'ять або в RAM.
#  Ресурси — за таблицями 32-бітних адрес.
# =====================================================================
_OP_CHAIN = 4096
_OP_SIG = bytes.fromhex('1018' '6a000094' '08000006' '6636' '0240003f')


def op_decode(r, o, maxo=0x40000):
    if o + 4 > len(r):
        return None
    L = r[o + 2] | r[o + 3] << 8
    p = o + 4
    end = p + L
    if L == 0 or end > len(r) or (r[o] | r[o + 1] << 8) != L + 2:
        return None
    ring = bytearray(0x800)
    out = bytearray()
    d4 = 0
    try:
        while p < end:
            b = r[p]
            p += 1
            if b & 0x80:
                if not b & 0x40:
                    k = (b & 0x3F) + 1
                    seq = r[p:p + k]
                    p += k
                    if len(seq) < k:
                        return None
                    reps = 1
                else:
                    c = b & 7
                    if b & 0x20:
                        c = (c << 8) | r[p]
                        p += 1
                    pl = ((b >> 3) & 3) + 1
                    seq = r[p:p + pl]
                    p += pl
                    if len(seq) < pl:
                        return None
                    reps = c + 2
                for _ in range(reps):
                    for x in seq:
                        out.append(x)
                        ring[d4] = x
                        d4 = (d4 + 1) & 0x7FF
            else:
                n = r[p]
                p += 1
                off = (b << 4) | (n >> 4)
                ln = (n & 15) + 2
                s = (d4 - off) & 0x7FF
                tmp = bytes(ring[(s + k) & 0x7FF] for k in range(ln))
                for x in tmp:
                    out.append(x)
                    ring[d4] = x
                    d4 = (d4 + 1) & 0x7FF
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    if p != end:
        return None
    return bytes(out), L + 4


def op_encode(data):
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    # найдовший збіг (довжина 2..17, зсув 1..2047, без перекриття)
    ml = [0] * n
    mo = [0] * n
    heads = {}
    for i in range(n - 1):
        key = d[i:i + 2]
        lst = heads.get(key)
        if lst:
            best = 1
            bo = 0
            for j in reversed(lst[-_OP_CHAIN:]):
                o = i - j
                if o > 2047:
                    break
                m = min(17, o, n - i)
                if m <= best:
                    continue
                k = 2
                while k < m and d[j + k] == d[i + k]:
                    k += 1
                if k > best:
                    best, bo = k, o
                    if k == 17:
                        break
            if best >= 2:
                ml[i], mo[i] = best, bo
        heads.setdefault(key, []).append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best = INF
        bc = None
        for k in range(1, min(64, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < best:
                best, bc = v, ('L', k)
        for k in range(2, ml[i] + 1):
            v = 2 + cost[i + k]
            if v < best:
                best, bc = v, ('M', k)
        for pl in range(1, 5):
            if i + 2 * pl > n:
                break
            pat = d[i:i + pl]
            r = 1
            while r < 2049 and d[i + r * pl:i + (r + 1) * pl] == pat:
                r += 1
            if r < 2:
                continue
            for rr in set(list(range(2, min(r, 9) + 1)) + [r]):
                v = (1 if rr <= 9 else 2) + pl + cost[i + rr * pl]
                if v < best:
                    best, bc = v, ('R', pl, rr)
        cost[i] = best
        ch[i] = bc
    out = bytearray()
    i = 0
    while i < n:
        t = ch[i]
        if t[0] == 'L':
            k = t[1]
            out.append(0x80 | (k - 1))
            out += d[i:i + k]
            i += k
        elif t[0] == 'M':
            k = t[1]
            o = mo[i]
            out += bytes((o >> 4, ((o & 15) << 4) | (k - 2)))
            i += k
        else:
            _, pl, rr = t
            c = rr - 2
            if c < 8:
                out.append(0xC0 | ((pl - 1) << 3) | c)
            else:
                out += bytes((0xE0 | ((pl - 1) << 3) | (c >> 8), c & 0xFF))
            out += d[i:i + pl]
            i += rr * pl
    L = len(out)
    if L + 2 > 0xFFFF:
        raise ValueError('Стиснені дані задовгі (понад 64 КБ).')
    blob = struct.pack('<HH', L + 2, L) + bytes(out)
    x = op_decode(blob, 0)
    if not x or x[0] != d:
        raise ValueError('Помилка стискання.')
    return blob


def op_scan(rom):
    r = bytes(rom)
    if r.find(_OP_SIG) < 0:
        return []
    n = len(r)
    refs = {}
    ok = {}
    a = array('I')
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x200 <= v < n - 4:
                if v not in ok:
                    ok[v] = op_decode(r, v)
                if ok[v]:
                    refs.setdefault(v, []).append(st + 4 * k)
    res = []
    end = 0
    for p in sorted(refs):
        if p < end:
            continue
        x = ok[p]
        # лише записи таблиць: поруч ще адреса ресурсу
        good = [i for i in refs[p] if any(int.from_bytes(r[j:j + 4], 'big') in ok and ok[int.from_bytes(r[j:j + 4], 'big')]
                                         for j in (i - 4, i + 4) if 0 <= j <= n - 4)]
        if not good:
            continue
        res.append([p, len(x[0]), x[1], 'oplz', {'refs': tuple(good), 'n': len(x[0])}])
        end = p + x[1]
    return res


def op_unpack(rom, e):
    return op_decode(rom, e[0])


class OPFmt(MDGameFmt):
    """Ресурс за 32-бітними адресами в таблицях — можна переносити (і за непарну адресу)."""
    MD_ODD_NOTE = False

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = op_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = op_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and bytes(rom[:min(len(rom), 0x100000)]).find(_OP_SIG) >= 0


def scan_tables(rom, platform):
    return op_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return op_unpack(rom, e)


def pack(data, kind, meta):
    n = meta.get('n') if isinstance(meta, dict) else None
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (гра пише рівно стільки у відеопам\'ять або буфер).' % n)
    return op_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'oplz': OPFmt}
