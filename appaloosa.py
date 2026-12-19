# -*- coding: utf-8 -*-
"""Плагін Rozpack. Appaloosa Interactive: LZSS і карти тайлів The Lost World: Jurassic Park (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Appaloosa Interactive (The Lost World: Jurassic Park)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'aplz': 'Appaloosa LZSS', 'aplz0': 'Appaloosa LZSS (Ecco)', 'apmp': 'Appaloosa: карта тайлів'}


# =====================================================================
#  Тайли: [FFFF][стиснена довжина (u32, молодшим байтом уперед)] + LZSS із кільцем 4 КБ (заповнене
#  пробілами $20, запис з $FEE): байт прапорців молодшим бітом уперед, 1 — байт як є, 0 — повтор
#  [b0][b1]: позиція b0 | (b1 & $F0) << 4, довжина (b1 & $F) + 3. Розпаковувач зупиняється, коли
#  прочитано всю стиснену довжину. Розпаковане — частини [зсув тайла (слово LE)][к-сть тайлів (слово LE)]
#  + тайли; у кінці ще 2 байти.
#  Карта екрана: [к-сть слів (слово)][4 адреси] + 4 потоки PackBits (старші й молодші байти слів площини A,
#  потім площини B): c < $80 — c + 1 байтів як є, c > $80 — наступний байт 257 − c разів.
#  На обидва види блоків посилаються 32-бітні адреси в описах екранів.
# =====================================================================
_LZ_SIG = bytes.fromhex('49ee100047ee0fee2a4b7c00e24e08060008')
_EC_SIG = bytes.fromhex('42817c002244d3fc000010002644d6fc0fee')
_MP_SIG = bytes.fromhex('4a016a08121948816a0244014a026a08141a48826a024402')


def ap_lz_decode(r, o, maxo=0x40000):
    try:
        if r[o] != 0xFF or r[o + 1] != 0xFF:
            return None
        cl = r[o + 2] | r[o + 3] << 8 | r[o + 4] << 16 | r[o + 5] << 24
        if not 2 <= cl <= 0x40000 or o + 6 + cl > len(r):
            return None
        q = o + 6
        end = q + cl
        ring = bytearray(b' ' * 4096)
        w = 0xFEE
        out = bytearray()
        while q < end:
            fl = r[q]
            q += 1
            for b in range(8):
                if q >= end:
                    break
                if fl >> b & 1:
                    c = r[q]
                    q += 1
                    out.append(c)
                    ring[w] = c
                    w = (w + 1) & 0xFFF
                else:
                    if q + 2 > end:
                        return None
                    b0, b1 = r[q], r[q + 1]
                    q += 2
                    p = b0 | (b1 & 0xF0) << 4
                    for i in range((b1 & 15) + 3):
                        c = ring[(p + i) & 0xFFF]
                        out.append(c)
                        ring[w] = c
                        w = (w + 1) & 0xFFF
            if len(out) > maxo:
                return None
        return bytes(out), q - o
    except IndexError:
        return None


# Ecco the Dolphin: те саме LZSS, але кільце заповнене нулями, а довжина — лічильник байтів, що зупиняє
# розпаковку на байті, який доводить його до нуля.
def ap_ec_decode(r,o,fill=0,maxo=0x40000):
    """o — 'FFFF'; потік від o+6, D5=довжина; байт, що доводить лічильник до 0, не використовується"""
    if r[o]!=0xff or r[o+1]!=0xff: return None
    cl=r[o+2]|r[o+3]<<8|r[o+4]<<16|r[o+5]<<24
    if not 2<=cl<=0x40000 or o+6+cl>len(r): return None
    q=o+6; d5=cl; ring=bytearray([fill]*4096); w=0xFEE; out=bytearray(); fl=0
    try:
        while True:
            fl>>=1
            if not fl&0x100:
                fl=r[q]|0xff00; q+=1; d5-=1
                if d5==0: break
            if fl&1:
                c=r[q]; q+=1; d5-=1
                if d5==0: break
                out.append(c); ring[w]=c; w=(w+1)&0xfff
            else:
                b0=r[q]; b1=r[q+1]; q+=2; d5-=2
                if d5<0: break
                p=b0|(b1&0xf0)<<4
                for i in range((b1&15)+3):
                    c=ring[(p+i)&0xfff]; out.append(c); ring[w]=c; w=(w+1)&0xfff
            if len(out)>maxo: return None
    except IndexError: return None
    return bytes(out), q-o


def ap_chunks_ok(d, tail=2):
    i = n = 0
    while i + 4 <= len(d):
        cnt = d[i + 2] | d[i + 3] << 8
        if not cnt:
            return False
        i += 4 + cnt * 32
        n += 1
    return n > 0 and 0 <= len(d) - i <= tail and (tail > 2 or len(d) - i in (0, 2))


def ap_lz_pack(data, ecco=False):
    """Повтори беруть лише вже розпаковані дані (пробіли початкового кільця не використовуємо)."""
    data = bytes(data)
    n = len(data)
    N, R = 0x1000, 0xFEE
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                for s in reversed(lst[-256:]):
                    if i - s > N - 18:
                        break
                    L = 3
                    while L < lim and data[s + L] == data[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, i - s
                        if L == lim:
                            break
            else:
                lst = heads[key] = []
            lst.append(i)
            if len(lst) > 1024:
                del lst[:512]
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                f |= 1 << b
                out.append(data[i])
            else:
                pos = (R + i - bd[i]) & (N - 1)
                out += bytes((pos & 0xFF, ((pos >> 4) & 0xF0) | (L - 3)))
            i += L
        out[fpos] = f
    if ecco:
        # Ecco: лічильник байтів зупиняє розпаковку на байті, що доводить його до нуля (сам байт не
        # використовується) — дописуємо такий байт: біт «як є» в останньому байті прапорців або новий байт
        used = _ap_bits_used(data, how)
        if n and used % 8:
            out[fpos] |= 1 << (used % 8)
            out.append(0)
        else:
            out.append(0)
    return b'\xff\xff' + struct.pack('<I', len(out)) + bytes(out)


def _ap_bits_used(data, how):
    i = k = 0
    while i < len(data):
        i += how[i]
        k += 1
    return k


def _pb_dec(r, q, n):
    out = bytearray()
    try:
        while len(out) < n:
            c = r[q]
            q += 1
            if c < 0x80:
                out += r[q:q + c + 1]
                q += c + 1
            else:
                if c == 0x80:
                    return None
                out += bytes((r[q],)) * (257 - c)
                q += 1
    except IndexError:
        return None
    if len(out) != n:
        return None
    return bytes(out), q


def _pb_enc(d):
    out = bytearray()
    i, n = 0, len(d)
    lit = bytearray()

    def flush():
        while lit:
            k = lit[:128]
            out.append(len(k) - 1)
            out.extend(k)
            del lit[:128]
    while i < n:
        j = i
        while j < n and d[j] == d[i] and j - i < 128:
            j += 1
        L = j - i
        if L >= 3 or (L == 2 and not lit):
            flush()
            out += bytes((257 - L, d[i]))
            i = j
        else:
            lit.append(d[i])
            i += 1
    flush()
    return bytes(out)


def ap_map_decode(r, o):
    if o + 18 > len(r) or o & 1:
        return None
    cnt = r[o] << 8 | r[o + 1]
    if not 0 < cnt <= 0x1000:
        return None
    q = o + 18
    planes = []
    for k in range(4):
        p = int.from_bytes(r[o + 2 + 4 * k:o + 6 + 4 * k], 'big')
        if p != q:
            return None
        x = _pb_dec(r, q, cnt)
        if not x:
            return None
        planes.append(x[0])
        q = x[1]
    out = bytearray()
    for hi, lo in ((planes[0], planes[1]), (planes[2], planes[3])):
        for a, b in zip(hi, lo):
            out += bytes((a, b))
    return bytes(out), q - o


def ap_map_pack(data, base):
    data = bytes(data)
    if not data or len(data) % 4 or len(data) // 4 > 0x1000:
        raise ValueError('Розмір даних має бути кратним 4 байтам (дві площини слів) і не більшим за 16 384.')
    cnt = len(data) // 4
    a, b = data[:cnt * 2], data[cnt * 2:]
    streams = [_pb_enc(a[0::2]), _pb_enc(a[1::2]), _pb_enc(b[0::2]), _pb_enc(b[1::2])]
    out = bytearray(struct.pack('>H', cnt))
    q = base + 18
    for s in streams:
        out += struct.pack('>I', q)
        q += len(s)
    for s in streams:
        out += s
    return bytes(out)


def ap_scan(rom):
    r = bytes(rom)
    n = len(r)
    has_lz = r.find(_LZ_SIG) >= 0
    has_mp = r.find(_MP_SIG) >= 0
    has_ec = r.find(_EC_SIG) >= 0
    if not (has_lz or has_mp or has_ec):
        return []
    refs = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x200 <= v < n - 6 and not v & 1:
                refs.setdefault(v, []).append(st + 4 * k)
    res = []
    for o in sorted(refs):
        if has_lz and r[o] == 0xFF and r[o + 1] == 0xFF:
            x = ap_lz_decode(r, o)
            if x and ap_chunks_ok(x[0]):
                res.append([o, len(x[0]), x[1], 'aplz', {'refs': tuple(sorted(refs[o]))}])
                continue
        if has_ec and r[o] == 0xFF and r[o + 1] == 0xFF:
            x = ap_ec_decode(r, o)
            if x and x[1] == int.from_bytes(r[o + 2:o + 6], 'little') + 6 and ap_chunks_ok(x[0], 3):
                res.append([o, len(x[0]), x[1], 'aplz0', {'refs': tuple(sorted(refs[o])), 'n': len(x[0])}])
                continue
        if has_mp and r[o + 2] == 0 and int.from_bytes(r[o + 2:o + 6], 'big') == o + 18:
            x = ap_map_decode(r, o)
            if x:
                res.append([o, len(x[0]), x[1], 'apmp', {'refs': tuple(sorted(refs[o])), 'base': o}])
    out = []
    end = 0
    for e in res:
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


def ap_unpack(rom, e):
    if e[3] == 'aplz':
        return ap_lz_decode(rom, e[0])
    if e[3] == 'aplz0':
        return ap_ec_decode(rom, e[0])
    return ap_map_decode(rom, e[0])


class APFmt(Fmt):
    """Блоки за 32-бітними адресами в описах екранів — можна переносити."""
    WARN_BIGGER = True
    MD_LIMIT = True          # ROM уже 4 МБ: місце для перенесення — лише вільні ділянки в його межах

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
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

    def post_write(self, app, entry, target, state):
        # карта: адреси потоків записано від початкового місця блоку — переносимо їх на нове
        if entry[3] == 'apmp':
            base = entry[4].get('base', entry[0])
            if target != base:
                for k in range(4):
                    p = target + 2 + 4 * k
                    v = struct.unpack_from('>I', app.rom, p)[0]
                    struct.pack_into('>I', app.rom, p, v - base + target)

    def reprobe(self, app, e):
        x = ap_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        meta = dict(entry[4])
        if entry[3] == 'apmp':
            meta['base'] = target
        x = ap_unpack(app.rom, [target] + list(entry[1:4]))
        return [[target, len(x[0]), x[1], entry[3], meta]] if x else []


def detect(rom, platform):
    if platform != 'md':
        return False
    r = bytes(rom)
    return r.find(_LZ_SIG) >= 0 or r.find(_MP_SIG) >= 0 or r.find(_EC_SIG) >= 0


def scan_tables(rom, platform):
    return ap_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ap_unpack(rom, e)


def pack(data, kind, meta):
    if kind == 'aplz':
        if not ap_chunks_ok(bytes(data)):
            raise ValueError('Дані мають складатися з частин [зсув тайла][к-сть тайлів] + тайли (як розпаковані).')
        return ap_lz_pack(data)
    if kind == 'aplz0':
        d = bytes(data)
        n = (meta or {}).get('n')
        if n is not None and len(d) != n:
            raise ValueError('Розмір даних має лишитися %d байтів.' % n)
        if not ap_chunks_ok(d, 3):
            raise ValueError('Дані мають складатися з частин [зсув тайла][к-сть тайлів] + тайли (як розпаковані).')
        b = ap_lz_pack(d, True)
        x = ap_ec_decode(b, 0)
        if not x or x[0] != d or x[1] != len(b):
            raise ValueError('Помилка стискання.')
        return b
    return ap_map_pack(data, (meta or {}).get('base', 0))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'aplz': APFmt, 'aplz0': APFmt, 'apmp': APFmt}
