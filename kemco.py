# -*- coding: utf-8 -*-
"""Плагін Rozpack. Kemco (Game Boy Color): LZSS ресурсів Batman Beyond: Return of the Joker;
LZSS і RLE тайлів, карт екранів та рівнів Bugs Bunny Crazy Castle 3 і 4; RLE екранів Crazy Castle II (GB);
Huffman BIOS з нестандартним деревом у Top Gear GT Championship (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Kemco (Batman Beyond, Bugs Bunny Crazy Castle II / 3 / 4, Top Gear GT Championship)'
PLATFORMS = ('gb', 'gba')
ORDER = 80
FORMATS = {'kmrs': 'Kemco LZ: ресурс тайлів', 'kmmp': 'Kemco LZ: карта 2 КБ',
           'cclz': 'Crazy Castle 3 LZ: тайли', 'ccrl': 'Crazy Castle 3 RLE: тайли (по площинах)',
           'ccml': 'Crazy Castle 3 RLE: карта екрана', 'cclr': 'Crazy Castle 3 RLE: рівень',
           'ccll': 'Crazy Castle 3 LZ: рівень',
           'ccsl': 'Crazy Castle 4 LZ: карта 2 КБ', 'ccsr': 'Crazy Castle 4 RLE: карта 2 КБ',
           'cc2s': 'Crazy Castle II RLE: екран 20×18',
           'kmhf': 'Huffman BIOS (дерево зі спільними вузлами)'}


# =====================================================================
#  LZSS: байт прапорців молодшим бітом уперед (1 — байт як є, 0 — повтор [b0][b1]: позиція в уже
#  розпакованому b0 | (b1 >> 4) << 8 у межах поточних 4 КБ, довжина (b1 & $F) + 3). Розмір відомий наперед.
#  Ресурс тайлів: [тип $0C/$0D/$1C/$1D][адреса у VRAM][к-сть тайлів] + потік (розмір = к-сть × 16).
#  Карта: [$2E] + потік на 2048 байтів. Гра знаходить ресурси через таблиці — лише заміна на місці.
# =====================================================================
_KM_SIG = bytes.fromhex('79e0e078e0e17be0e27ae0e3af575fe0e6e0e7')
_KM_MAP = bytes.fromhex('fe2e280afe2d280cfe2c')


def bb_lz(r,q,size):
    out=bytearray();fl=0;nb=0
    try:
        while True:
            if nb==0: fl=r[q];q+=1;nb=8
            bit=fl&1;fl>>=1;nb-=1
            if bit:
                out.append(r[q]);q+=1
                if len(out)==size: return bytes(out),q
            else:
                b=r[q];c=r[q+1];q+=2
                pos=len(out)
                P=(((pos>>8)&0xF0)|(c>>4))<<8|b
                if P>=pos: P=(P-0x400)&0xFFFF
                if P>=pos: return None
                for k in range((c&15)+3):
                    out.append(out[P+k])
                    if len(out)==size: return bytes(out),q
            if len(out)>size: return None
    except IndexError: return None
def bb_res(r,o):
    """[тип][адреса][к-сть тайлів] + LZ"""
    t=r[o]
    if (t&0x0F) not in (0x0C,0x0D) or (t&0xEF) not in (0x0C,0x0D): return None
    n=r[o+2]*16
    if not n: return None
    x=bb_lz(r,o+3,n)
    return (x[0],x[1]-o) if x else None

def bb_lz_enc(data):
    d=bytes(data);n=len(d)
    heads={};ml=[0]*n;ms=[0]*n
    for i in range(n):
        if i+3<=n:
            key=d[i:i+3];lst=heads.get(key)
            if lst:
                lo=i&~0xFFF;lim=min(18,n-i);bl=0;bs=0
                for s in reversed(lst):
                    if s<lo: break
                    L=3
                    while L<lim and d[s+L]==d[i+L]: L+=1
                    if L>bl: bl,bs=L,s
                    if L==lim: break
                ml[i],ms[i]=bl,bs;lst.append(i)
                if len(lst)>600: del lst[:300]
            else: heads[key]=[i]
    INF=1<<40;cost=[INF]*(n+1);how=[0]*(n+1);cost[n]=0
    for i in range(n-1,-1,-1):
        c=9+cost[i+1];h=1
        for L in range(3,ml[i]+1):
            v=17+cost[i+L]
            if v<c: c,h=v,L
        cost[i]=c;how[i]=h
    out=bytearray();i=0
    while i<n:
        fp=len(out);out.append(0);f=0
        for k in range(8):
            if i>=n: break
            L=how[i]
            if L==1: f|=1<<k;out.append(d[i]);i+=1
            else:
                P=ms[i]&0xFFF;out+=bytes((P&0xFF,((P>>8)<<4)|(L-3)));i+=L
        out[fp]=f
    return bytes(out)


def km_scan(rom):
    r = bytes(rom)
    if r.find(_KM_SIG) < 0:
        return []
    has_map = r.find(_KM_MAP) >= 0
    cand = []
    for o in range(0x4000, len(r) - 4):
        t = r[o]
        if t in (0x0C, 0x0D, 0x1C, 0x1D):
            x = bb_res(r, o)
            if x and len(x[0]) > x[1]:
                cand.append((o, len(x[0]), x[1], 'kmrs'))
        elif t == 0x2E and has_map:
            x = bb_lz(r, o + 1, 0x800)
            if x and 0x800 > x[1] - o:
                cand.append((o, 0x800, x[1] - o, 'kmmp'))
    cand.sort()
    keep = []
    end = 0
    for c in cand:
        if c[0] >= end:
            keep.append(c)
            end = c[0] + c[2]
    starts = {c[0] for c in keep}
    ends = {c[0] + c[2] for c in keep}
    res = []
    for o, n, c, k in keep:
        # справжні ресурси стоять щільно один за одним; великі (від 1 КБ) приймаємо й поодинці
        if o in ends or (o + c) in starts or (o + c + 1) in starts or n >= 1024:
            res.append([o, n, c, k, {'n0': n, 'hdr': r[o:o + 2]}])
    return res


# =====================================================================
#  Bugs Bunny Crazy Castle 3. Таблиці адрес на початку банків (перше слово = $4000 + 2 × к-сть).
#  Тайли: [тип][тайл у VRAM] + ...; тип & $EF = $0C/$0D — [к-сть тайлів] + LZ;
#  тип 0/1/$10/$11 — [esc][к-сть тайлів] + RLE: спершу парні байти всіх тайлів, потім непарні;
#  тип 2/3/$12/$13 — без стиснення (не показуємо).
#  RLE: байт esc, далі [значення][n] — значення n+1 разів; інші байти як є.
#  LZ: як у Batman Beyond, але позиція — (старший байт лічильника & $F8 | b1 >> 4) << 8 | b0,
#  якщо вона ≥ поточної — мінус $400.
#  Рівні (банки зі списками): [5][W][H][esc] + RLE, [$0B][W][H] + LZ, розмір W × H.
#  Карти екранів: таблиці з адрес на [$20/$07][W][H][esc] + RLE або [$17]… (W × H × 2: тайли й атрибути).
#  Crazy Castle 4: рівні [$2A][W][H][esc] + RLE на W × H × 2 (два шари); карти 2 КБ: [$2E] + LZ,
#  [$2D][esc] + RLE (теж через списки на початку банків).
# =====================================================================
_CC_SIG = bytes.fromhex('cb422809afbb28041df0e2c957f0e3be28022ac9232ae0e22a5ff0e214c9')
_CC_SIG2 = bytes.fromhex('7ae6f8b4677abc2804300e18067bbd28fc')


def cc_lz(r, q, n):
    out = bytearray(n)
    de = 0
    flags = 0
    try:
        while True:
            flags >>= 1
            if not flags & 0x100:
                flags = r[q] | 0xFF00
                q += 1
            if flags & 1:
                out[de] = r[q]
                q += 1
                de += 1
                if de == n:
                    return bytes(out), q
            else:
                lo = r[q]
                a = r[q + 1]
                q += 2
                pos = (((de >> 8) & 0xF8) | (a >> 4)) << 8 | lo
                if pos == de:
                    return None
                if pos > de:
                    pos -= 0x400
                if pos < 0:
                    return None
                for _ in range((a & 15) + 3):
                    out[de] = out[pos]
                    pos += 1
                    de += 1
                    if de == n:
                        return bytes(out), q
    except IndexError:
        return None


def _cc_code(s, cur):
    """b1 >> 4 для джерела s з позиції cur, або None."""
    D = (cur >> 8) & 0xF8
    for h in range(16):
        pos = (D | h) << 8 | (s & 0xFF)
        if pos == cur:
            continue
        if pos > cur:
            pos -= 0x400
        if pos == s:
            return h
    return None


def cc_lz_enc(data):
    d = bytes(data)
    n = len(d)
    heads = {}
    ml = [0] * n
    ms = [0] * n
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                bl = 0
                bs = 0
                for s in reversed(lst):
                    if s < i - 0x1000:
                        break
                    if _cc_code(s, i) is None:
                        continue
                    L = 3
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bs = L, s
                    if L == lim:
                        break
                ml[i], ms[i] = bl, bs
                lst.append(i)
            else:
                heads[key] = [i]
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, ml[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                f |= 1 << k
                out.append(d[i])
                i += 1
            else:
                s = ms[i]
                out += bytes((s & 0xFF, (_cc_code(s, i) << 4) | (L - 3)))
                i += L
        out[fp] = f
    if cc_lz(bytes(out) + b'\0\0', 0, n) is None or cc_lz(bytes(out) + b'\0\0', 0, n)[0] != d:
        raise ValueError('Внутрішня помилка стиснення LZ.')
    return bytes(out)


def cc_rle(r, q, n, esc):
    """Повертає (дані, кінець) або None; дані можуть бути довшими за n, якщо останній повтор переходить межу."""
    out = bytearray()
    try:
        while len(out) < n:
            b = r[q]
            q += 1
            if b == esc:
                out += bytes((r[q],)) * (r[q + 1] + 1)
                q += 2
            else:
                out.append(b)
    except IndexError:
        return None
    return bytes(out), q


def cc_rle_enc(data):
    d = bytes(data)
    cnt = [0] * 256
    for b in d:
        cnt[b] += 1
    esc = min(range(256), key=lambda v: (cnt[v], v))
    out = bytearray((esc,))
    i = 0
    n = len(d)
    while i < n:
        v = d[i]
        j = i + 1
        while j < n and j - i < 256 and d[j] == v:
            j += 1
        L = j - i
        if v == esc or L >= 4:
            out += bytes((esc, v, L - 1))
        else:
            out += bytes((v,)) * L
        i = j
    return bytes(out)


def cc_rec(r, o, kind):
    """(дані, довжина запису) або None."""
    try:
        t = r[o]
        if kind == 'cclz':
            if (t & 0xEF) not in (0x0C, 0x0D) or not r[o + 2]:
                return None
            x = cc_lz(r, o + 3, r[o + 2] * 16)
            return (x[0], x[1] - o) if x else None
        if kind == 'ccrl':
            if t & 0xEE or not r[o + 3]:
                return None
            nt = r[o + 3]
            x = cc_rle(r, o + 4, nt * 16, r[o + 2])
            if not x or len(x[0]) != nt * 16:
                return None
            out = bytearray(nt * 16)
            out[0::2] = x[0][:nt * 8]
            out[1::2] = x[0][nt * 8:]
            return bytes(out), x[1] - o
        if kind == 'ccsl':
            if t != 0x2E:
                return None
            x = cc_lz(r, o + 1, 0x800)
            return (x[0], x[1] - o) if x else None
        if kind == 'ccsr':
            if t != 0x2D:
                return None
            x = cc_rle(r, o + 2, 0x800, r[o + 1])
            if not x or len(x[0]) != 0x800:
                return None
            return x[0], x[1] - o
        if kind in ('ccml', 'cclr'):
            if kind == 'ccml' and t not in (0x20, 0x07, 0x17) or kind == 'cclr' and t not in (5, 0x2A):
                return None
            n = r[o + 1] * r[o + 2] * (2 if t in (0x17, 0x2A) else 1)
            if not n:
                return None
            x = cc_rle(r, o + 4, n, r[o + 3])
            if not x or len(x[0]) != n:
                return None
            return x[0], x[1] - o
        if kind == 'ccll':
            n = r[o + 1] * r[o + 2]
            if t != 0x0B or not n:
                return None
            x = cc_lz(r, o + 3, n)
            return (x[0], x[1] - o) if x else None
    except IndexError:
        return None
    return None


def _cc_tile_kind(t):
    if (t & 0xEF) in (0x0C, 0x0D):
        return 'cclz'
    if not t & 0xEC:
        return 'raw' if t & 2 else 'ccrl'
    return None


def _cc_item(r, base, w):
    """Запис за адресою w у банку: (o, вид, (дані, довжина)), 'skip' (без стиснення) або None."""
    if not 0x4000 <= w < 0x8000:
        return None
    o = base + w - 0x4000
    if o + 4 > len(r):
        return None
    t = r[o]
    if t in (5, 0x0B, 0x2A):
        k = 'ccll' if t == 0x0B else 'cclr'
    elif t == 0x2E:
        k = 'ccsl'
    elif t == 0x2D:
        k = 'ccsr'
    elif t == 0x2C:
        return 'skip'
    elif t == 6:
        return 'skip' if r[o + 1] and r[o + 2] else None
    elif t in (0x20, 0x07, 0x17):
        if not (0 < r[o + 1] <= 32 and 0 < r[o + 2] <= 32):
            return None
        k = 'ccml'
    elif t in (0x21, 0x08, 0x18):
        return 'skip'
    else:
        k = _cc_tile_kind(t)
        if k is None:
            return None
        if k == 'raw':
            return 'skip'
    x = cc_rec(r, o, k)
    return (o, k, x) if x else None


def _cc_list(r, base):
    """Список адрес на початку банку. Зазвичай перша адреса вказує одразу за список (= його довжина);
    якщо перший запис перенесено, кінець списку — там, де лишився старий перший запис."""
    w0 = r[base] | r[base + 1] << 8
    items = []
    for i in range(256):
        if 0x4000 + 2 * i >= 0x4200:
            break
        w = r[base + 2 * i] | r[base + 2 * i + 1] << 8
        it = _cc_item(r, base, w)
        if it is None:
            break
        items.append((it, base + 2 * i))
    if not items:
        return None
    n = (w0 - 0x4000) // 2 if not w0 & 1 else 0
    if not (1 <= n <= len(items) and w0 >= 0x4002):
        first = items[0][0]
        n = 0
        if first != 'skip':
            for k in range(2, len(items) + 1):
                old = _cc_item(r, base, 0x4000 + 2 * k)
                if (old not in (None, 'skip') and old[1] == first[1] and old[0] != first[0]
                        and r[old[0]:old[0] + 2] == r[first[0]:first[0] + 2] and len(old[2][0]) > old[2][1]):
                    n = k
                    break
        if not n:
            return None
    return [(it[0], it[1], it[2], lp) for it, lp in items[:n] if it != 'skip']


def cc_scan(rom):
    r = bytes(rom)
    if r.find(_CC_SIG) < 0 or r.find(_CC_SIG2) < 0:
        return []
    res = {}
    nb = len(r) // 0x4000
    for b in range(1, nb):
        base = b * 0x4000
        found = _cc_list(r, base)
        for o, k, x, lp in found or ():
            res.setdefault(o, (k, x, set()))[2].add(lp)
    # таблиці карт екранів у коді гри: щонайменше 4 адреси підряд на коректні карти в тому ж банку
    for b in range(1, nb):
        base = b * 0x4000
        good = {}
        for p in range(base, base + 0x4000 - 4):
            if r[p] in (0x20, 0x07, 0x17) and 0 < r[p + 1] <= 32 and 0 < r[p + 2] <= 32:
                x = cc_rec(r, p, 'ccml')
                if x:
                    good[p] = x
        if len(good) < 4:
            continue
        for par in (0, 1):
            run = []
            for i in range(base + par, base + 0x4000 - 1, 2):
                w = r[i] | r[i + 1] << 8
                o = base + w - 0x4000
                if 0x4000 <= w < 0x8000 and o in good:
                    run.append((o, i))
                    continue
                if len(run) >= 4:
                    for o2, i2 in run:
                        res.setdefault(o2, ('ccml', good[o2], set()))[2].add(i2)
                run = []
    out = []
    b0 = r[:0x4000]
    for o in sorted(res):
        k, x, refs = res[o]
        if True:
            refs = set(refs)
            # записи [адреса][банк] у банку 0 (таблиці рівнів)
            trip = bytes(((o & 0x3FFF) & 0xFF, ((o & 0x3FFF) | 0x4000) >> 8, o >> 14))
            p = b0.find(trip)
            while p >= 0:
                refs.add(p)
                p = b0.find(trip, p + 1)
            out.append([o, len(x[0]), x[1], k, {'n0': len(x[0]), 'hdr': r[o:o + 4], 'refs': tuple(sorted(refs))}])
    return out


def cc_pack(data, kind, meta):
    data = bytes(data)
    hdr = bytes((meta or {}).get('hdr', b''))
    n0 = (meta or {}).get('n0')
    if kind in ('cclz', 'ccrl'):
        if not data or len(data) % 16 or len(data) > 255 * 16:
            raise ValueError('Розмір має бути кратним 16 байтам (цілі тайли) і не більшим за 4080.')
        nt = len(data) // 16
        if kind == 'cclz':
            return (hdr[:2] or b'\x1d\x00') + bytes((nt,)) + cc_lz_enc(data)
        st = cc_rle_enc(data[0::2] + data[1::2])
        return (hdr[:2] or b'\x11\x00') + st[:1] + bytes((nt,)) + st[1:]
    if n0 is not None and len(data) != n0:
        raise ValueError('Розмір має бути рівно %d байтів (розміри задані в заголовку).' % n0)
    if kind == 'ccll':
        return hdr[:3] + cc_lz_enc(data)
    if kind == 'ccsl':
        return hdr[:1] + cc_lz_enc(data)
    if kind == 'ccsr':
        return hdr[:1] + cc_rle_enc(data)
    return hdr[:3] + cc_rle_enc(data)


def km_unpack(rom, e):
    if e[3] == 'kmhf':
        return huff_decompress(bytes(rom), e[0], 0x40000, strict=False)
    if e[3] == 'cc2s':
        x = c2s_decode(rom, e[0] + 1)
        return (x[0], x[1] - e[0]) if x else None
    if e[3].startswith('cc'):
        return cc_rec(rom, e[0], e[3])
    if e[3] == 'kmrs':
        return bb_res(rom, e[0])
    x = bb_lz(rom, e[0] + 1, 0x800)
    return (x[0], x[1] - e[0]) if x else None


class KMFmt(Fmt):
    """Ресурси знаходяться через таблиці гри: лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить ці ресурси через свої таблиці, які Rozpack не переписує: '
                    'ресурс можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний ресурс, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = km_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Bugs Bunny Crazy Castle II (GB): екрани 20 × 18. Код викликає CALL адреса, де стоїть RST 08 ($CF) і
#  одразу за ним дані: байт $FF — [значення][кількість], інші байти як є; рівно 360 тайлів.
#  Лише заміна на місці.
# =====================================================================
_C2S_SIG = bytes.fromhex('e10100981168012afeff20142ae0902ae091')


def c2s_decode(r, q, n=360):
    out = bytearray()
    try:
        while len(out) < n:
            b = r[q]
            q += 1
            if b == 0xFF:
                v, c = r[q], r[q + 1]
                q += 2
                if not c or len(out) + c > n:
                    return None
                out += bytes((v,)) * c
            else:
                out.append(b)
    except IndexError:
        return None
    return bytes(out), q


def c2s_encode(data):
    d = bytes(data)
    out = bytearray(b'\xcf')
    i = 0
    while i < len(d):
        v = d[i]
        j = i + 1
        while j < len(d) and j - i < 255 and d[j] == v:
            j += 1
        L = j - i
        if v == 0xFF or L >= 4:
            out += bytes((0xFF, v, L))
        else:
            out += bytes((v,)) * L
        i = j
    return bytes(out)


def c2s_scan(rom):
    r = bytes(rom)
    if r[8:11] != b'\xc3' + r[9:11] or r.find(_C2S_SIG, 0, 0x4000) < 0:
        return []
    ent = r[9] | r[10] << 8
    if r.find(_C2S_SIG, ent, ent + 64) < 0:
        return []
    nb = len(r) // 0x4000
    out = {}
    for m in _re.finditer(rb'\xcd(..)', r, _re.S):
        a = m.group(1)[0] | m.group(1)[1] << 8
        p = m.start()
        if a < 0x150:
            continue
        if a < 0x4000:
            o = a
        elif a < 0x8000:
            b = p // 0x4000 or 1
            if b >= nb:
                continue
            o = b * 0x4000 + a - 0x4000
        else:
            continue
        if r[o] != 0xCF or o in out:
            continue
        x = c2s_decode(r, o + 1)
        if not x or x[1] - o >= 360 or (x[1] - 1) // 0x4000 != o // 0x4000:
            continue
        if r[x[1]:x[1] + 3] != b'\xff\xff\x00':
            continue
        out[o] = x[1] - o
    return [[o, 360, out[o], 'cc2s', {'n': 360}] for o in sorted(out)]


class CCFmt(Fmt):
    """Crazy Castle 3: на запис указують адреси в таблицях того ж банку — його можна перенести
    у вільне місце в кінці цього ж банку (таблиці виправляються)."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return list(m.get('refs', ()))

    def pointers(self, app, e):
        return self._refs(e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        return 'адреса зашита в код гри'

    def bank_size(self, dlg):
        return 0x4000

    def _bank_free(self, app, bk, n):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        z = hi
        while z > lo and app.rom[z - 1] in (0x00, 0xFF):
            z -= 1
        for x in app.entries:
            if lo <= x[0] < hi:
                z = max(z, x[0] + x[2])
        t = (z + 16 + 15) & ~15        # запас: хвіст останніх даних банку може закінчуватися нулями
        return t if t + n <= hi else None

    def free_target(self, dlg):
        e = dlg.entry
        if not self._refs(e):
            return None
        return self._bank_free(dlg.app, e[0] // 0x4000, len(dlg.blob()))

    def end_target(self, dlg):
        t = self.free_target(dlg)
        return t if t is not None else dlg.entry[0]

    def _problem(self, dlg, tgt):
        e = dlg.entry
        n = len(dlg.blob())
        if tgt == e[0]:
            return None
        if not self._refs(e):
            return 'Гра знаходить цей запис через свій код: його можна замінити лише на тому ж місці.'
        if tgt // 0x4000 != e[0] // 0x4000 or (tgt + n - 1) // 0x4000 != e[0] // 0x4000:
            return ('Таблиці гри зберігають лише адресу в межах банку: запис має лишитися в банку $%02X '
                    '(%s–%s).' % (e[0] // 0x4000, hx(e[0] & ~0x3FFF), hx((e[0] | 0x3FFF))))
        if tgt < e[0] + e[2] and e[0] < tgt + n:
            return 'Нове місце перекриває старий запис: оберіть адресу поза ним.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний запис. ' % (len(blob) - dlg.entry[2])
                    + ('Вставте його у вільне місце в кінці банку.' if self._refs(dlg.entry)
                       else 'Перенести його не можна.'))
        return None

    def repoint(self, app, entry, target, ptrs):
        a = (target & 0x3FFF) | 0x4000
        n = 0
        for p in ptrs:
            if p < 0x4000:                     # запис [адреса][банк] у банку 0
                app.rom[p:p + 3] = bytes((a & 0xFF, a >> 8, target >> 14))
            else:
                app.rom[p:p + 2] = bytes((a & 0xFF, a >> 8))
            n += 1
        return n

    def reprobe(self, app, e):
        x = cc_rec(app.rom, e[0], e[3])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Top Gear GT Championship (GBA): графіка — Huffman BIOS (4 і 8 біт), але пакувальник Kemco будує
#  дерево, у якому кілька вузлів указують на ту саму пару нащадків. BIOS це розпаковує, а стандартний
#  суворий пошук Rozpack такі блоки відкидає. Плагін бере блоки Huffman, на які є 32-бітний вказівник,
#  і що чисто розпаковуються. Пакування — звичайне дерево Huffman; блок можна переносити.
# =====================================================================
_KH_CODES = (b'ATC',)


def kh_scan(rom):
    r = bytes(rom)
    if r[0xAC:0xAF] not in _KH_CODES:
        return []
    n = len(r)
    targets = set()
    for i in range(0, n - 3, 4):
        v = r[i] | r[i + 1] << 8 | r[i + 2] << 16 | r[i + 3] << 24
        if 0x08000000 <= v < 0x08000000 + n and not v & 3 and r[v - 0x08000000] in (0x24, 0x28):
            targets.add(v - 0x08000000)
    out = []
    for o in sorted(targets):
        size = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
        if size < 32 or size > 0x40000:
            continue
        bits = r[o] & 15
        tree = o + 4
        if _huff_tree_ok(r, tree, (r[tree] + 1) * 2, bits):
            continue        # такі знаходить стандартний пошук
        x = huff_decompress(r, o, 0x40000, strict=False)
        if not x or len(x[0]) != size or x[1] > size * 2:
            continue
        out.append([o, size, x[1], 'kmhf', {'bits': bits}])
    return out


class KHFmt(Fmt):
    """Блок Huffman за 32-бітним вказівником: можна переносити (Rozpack перепише вказівники)."""

    def pack_for(self, rom, e, data):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        return huff_compress(bytes(data), m.get('bits', 4))

    def reprobe(self, app, e):
        x = huff_decompress(bytes(app.rom), e[0], 0x40000, strict=False)
        return [e[0], len(x[0]), x[1], 'kmhf', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(x[0] == target for x in found):
            return []
        x = huff_decompress(bytes(app.rom), target, 0x40000, strict=False)
        if not x:
            return []
        m = dict(entry[4]) if len(entry) > 4 and isinstance(entry[4], dict) else {}
        m['bits'] = app.rom[target] & 15
        return [[target, len(x[0]), x[1], 'kmhf', m]]


def detect(rom, platform):
    r = bytes(rom)
    if platform == 'gba':
        return r[0xAC:0xAF] in _KH_CODES
    return platform == 'gb' and (r.find(_KM_SIG) >= 0 or (r.find(_CC_SIG) >= 0 and r.find(_CC_SIG2) >= 0)
                                 or r.find(_C2S_SIG, 0, 0x4000) >= 0)


def scan_tables(rom, platform):
    if platform == 'gba':
        return kh_scan(rom)
    return (km_scan(rom) + cc_scan(rom) + c2s_scan(rom)) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return km_unpack(rom, e)


def pack(data, kind, meta):
    if kind == 'kmhf':
        return huff_compress(bytes(data), (meta or {}).get('bits', 4))
    if kind == 'cc2s':
        if len(data) != 360:
            raise ValueError('Екран — рівно 360 байтів (20 × 18 тайлів).')
        return c2s_encode(data)
    if kind.startswith('cc'):
        return cc_pack(data, kind, meta)
    data = bytes(data)
    if kind == 'kmmp':
        if len(data) != 0x800:
            raise ValueError('Карта має бути рівно 2048 байтів.')
        return b'\x2e' + bb_lz_enc(data)
    if not data or len(data) % 16 or len(data) > 255 * 16:
        raise ValueError('Розмір має бути кратним 16 байтам (цілі тайли) і не більшим за 4080.')
    hdr = (meta or {}).get('hdr', b'\x1d\x00')
    return bytes(hdr) + bytes((len(data) // 16,)) + bb_lz_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {k: (KHFmt if k == 'kmhf' else KMFmt if k.startswith('km') or k == 'cc2s' else CCFmt) for k in FORMATS}
