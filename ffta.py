"""Плагін Rozpack. Square: Final Fantasy Tactics Advance (GBA) — LZ77, LZSS Square і архіви «41 37».

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Square: Final Fantasy Tactics Advance (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ffam': 'FFTA: LZ77 в архіві карт (зсуви від початку архіву)',
           'fflz': 'FFTA: LZSS Square в архіві карт (тайли полів бою)',
           'ffl2': 'FFTA: LZSS Square (вказівник на блок)',
           'ffpk': 'FFTA: архів «41 37» зі словником (меню, написи)',
           'ffpt': 'FFTA: LZSS Square у наборі ресурсів (портрети)',
           'ffsp': 'FFTA: LZ77 із 4-байтовим заголовком спрайта'}

# =====================================================================
#  1) Архів карт: записи по $58 байтів, у кожному — зсуви ресурсів від початку архіву.
#     Ресурс — команди: 10 … — LZ77 BIOS; 11 FFFFFF — очистити буфер, далі наступна команда.
#     Адресу архіву бере з коду розпаковувача (LDR перед MULS на $58). Зсуви відносні — лише на місці.
#     Тайли поля бою — перше слово запису: 20 xxxxxx + LZSS Square або 22 … (+8) + LZSS Square.
#  LZSS Square (розпаковувач $0800543C): 4 байти розміру (старший перший), далі коди:
#    1LLLLDDD dddddddd — копія L+3 з відстані D+1;  01NNNNNN — N+1 байтів як є;  001NNNNN — N+2 нулі;
#    0001LLLL HHDDDDDD dddddddd — копія (HH<<4 | LLLL)+4 з відстані D+1;  00000010 N — N+3 нулі;
#    00000001 N — N+3 байтів FF;  00000000 N D16 — копія N+5 з відстані D+1; інші байти пропускаються.
#  Архів «41 37»: [41 37][кількість частин, 16 біт][зсув параметрів, 32 біти][зсуви частин, 32 біти]…,
#    параметри: [тип 0][біти b][розмір частини, 16 біт] + словник. Частина: 1NNNNNNN — N+1 байтів як є,
#    0LLLLL… (2 байти) — L+3 байтів зі словника за індексом (15−b біт). Розмір і порядок частин зберігаються.
#  Набір ресурсів: [04][?][кількість, 16 біт LE][зсуви від кінця заголовка, 32 біти LE]… — портрети
#    у LZSS Square; блок можна перенести в кінець ROM, зсув у наборі переписується.
#  2) Спрайти: [x][y][FD 7F] + LZ77 BIOS, на заголовок є звичайний 32-бітний вказівник —
#     такі блоки можна переносити (заголовок переноситься разом із даними).
# =====================================================================


def ff_dec(r, o, maxn=0x40000):
    """LZSS Square: (дані, довжина потоку, перебіг) або None."""
    n=int.from_bytes(r[o:o+4],'big')
    if n==0 or n>maxn: return None
    p=o+4;out=bytearray()
    try:
        while len(out)<n:
            c=r[p];p+=1
            if c&0x80:
                y=((c&7)<<8|r[p])+1;p+=1;L=((c>>3)&15)+3
                if y>len(out): return None
                for _ in range(L): out.append(out[-y])
            elif c&0x40:
                L=(c&0x3f)+1;out+=r[p:p+L];p+=L
            elif c&0x20:
                out+=bytes((c&0x1f)+2)
            elif c&0x10:
                b2,b3=r[p],r[p+1];p+=2
                L=((c&15)|((b2>>2)&0x30))+4
                y=((b2&0x3f)<<8|b3)+1
                if y>len(out): return None
                for _ in range(L): out.append(out[-y])
            elif c==2:
                out+=bytes(r[p]+3);p+=1
            elif c==1:
                out+=b'\xff'*(r[p]+3);p+=1
            elif c==0:
                x=r[p];y=(r[p+1]<<8|r[p+2])+1;p+=3
                if y>len(out): return None
                for _ in range(x+5): out.append(out[-y])
            else:
                pass
    except IndexError: return None
    return bytes(out[:n]),p-o,len(out)-n


def ff_enc(data, depth=48):
    """Оптимальний розбір для LZSS Square."""
    d = bytes(data); N = len(d)
    INF = 1 << 60
    # кандидати збігів: для кожної позиції — кілька (довжина, відстань)
    head = {}
    prev = [-1] * N
    cands = [None] * N
    for i in range(N):
        best = []
        if i + 3 <= N:
            key = d[i:i + 3]
            j = head.get(key, -1)
            cnt = 0
            bestlen = 0
            lim = min(260, N - i)
            while j >= 0 and cnt < depth:
                dist = i - j
                if dist > 65536: break
                L = 3
                while L < lim and d[j + L] == d[i + L]: L += 1
                if L > bestlen or (L >= 3 and dist <= 2048 and not any(dd <= 2048 for _, dd in best)) or (L >= 4 and dist <= 16384 and not any(dd <= 16384 for _, dd in best)):
                    best.append((L, dist))
                    if L > bestlen: bestlen = L
                if L == lim and dist <= 2048: break
                j = prev[j]; cnt += 1
            prev[i] = head.get(key, -1)
            head[key] = i
        cands[i] = best
    zr = [0] * (N + 1); fr = [0] * (N + 1)
    for i in range(N - 1, -1, -1):
        zr[i] = zr[i + 1] + 1 if d[i] == 0 else 0
        fr[i] = fr[i + 1] + 1 if d[i] == 0xFF else 0
    cost = [INF] * (N + 1); how = [None] * (N + 1); cost[N] = 0
    for i in range(N - 1, -1, -1):
        b = INF; h = None
        for k in range(1, min(64, N - i) + 1):
            v = 1 + k + cost[i + k]
            if v < b: b, h = v, ('l', k)
        z = zr[i]
        if z >= 2:
            for k in range(2, min(33, z) + 1):
                v = 1 + cost[i + k]
                if v < b: b, h = v, ('z', k)
            if z >= 34:
                for k in range(34, min(258, z) + 1):
                    v = 2 + cost[i + k]
                    if v < b: b, h = v, ('Z', k)
        f = fr[i]
        if f >= 3:
            for k in range(3, min(258, f) + 1):
                v = 2 + cost[i + k]
                if v < b: b, h = v, ('F', k)
        for L, dist in cands[i]:
            for k in range(3, L + 1):
                if k <= 18 and dist <= 2048: c = 2
                elif 4 <= k <= 67 and dist <= 16384: c = 3
                elif k >= 5: c = 4
                else: continue
                v = c + cost[i + k]
                if v < b: b, h = v, ('m', k, dist, c)
        cost[i], how[i] = b, h
    out = bytearray(N.to_bytes(4, 'big'))
    i = 0
    while i < N:
        h = how[i]
        t = h[0]
        if t == 'l':
            k = h[1]; out.append(0x40 | (k - 1)); out += d[i:i + k]
        elif t == 'z':
            k = h[1]; out.append(0x20 | (k - 2))
        elif t == 'Z':
            k = h[1]; out += bytes((2, k - 3))
        elif t == 'F':
            k = h[1]; out += bytes((1, k - 3))
        else:
            k, dist, c = h[1], h[2], h[3]
            y = dist - 1
            if c == 2: out += bytes((0x80 | ((k - 3) << 3) | (y >> 8), y & 0xFF))
            elif c == 3:
                l = k - 4; out += bytes((0x10 | (l & 15), ((l >> 4) << 6) | (y >> 8), y & 0xFF))
            else: out += bytes((0, k - 5, y >> 8, y & 0xFF))
        i += k
    return bytes(out)


def pk_items(r, o):
    n=r[o+2]<<8|r[o+3];po=int.from_bytes(r[o+4:o+8],'big')
    return n,po,[int.from_bytes(r[o+8+4*i:o+12+4*i],'big') for i in range(n)]
def pk_dec(r, o, maxout=0x40000):
    """архів «словник»: (дані, кінець блоку (за найдальшим посиланням у словник), розміри частин) або None"""
    try:
        n,po,offs=pk_items(r,o)
        if n==0 or n>4096 or po<8+4*n or o+po>=len(r): return None
        P=o+po;typ=r[P];bits=r[P+1]
        if typ not in (0,3) or not 1<=bits<=7: return None
        if typ==0: fixed=r[P+2]<<8|r[P+3];D=P+4
        else: fixed=None;D=P+2
        mask=0xFFFF>>(bits+1);sh=8-bits
        out=bytearray();sizes=[];dend=D;iend=0
        for i in range(n):
            p=o+offs[i]
            if not o+8+4*n<=p<P: return None
            if fixed is None: size=r[p]<<8|r[p+1];p+=2
            else: size=fixed
            got=0
            while got<size:
                c=r[p];p+=1
                if c&0x80:
                    k=(c&0x7f)+1;out+=r[p:p+k];p+=k;got+=k
                else:
                    L=((c<<1)>>sh)+3;idx=(c<<8|r[p])&mask;p+=1
                    out+=r[D+idx:D+idx+L];got+=L;dend=max(dend,D+idx+L)
                if len(out)>maxout: return None
            if got!=size: return None
            if p>P: return None
            iend=max(iend,p)
            sizes.append(size)
        return bytes(out),dend-o,sizes,(typ,bits,fixed,P,D,iend)
    except IndexError: return None


def pk_item_enc(seg, dic, bits):
    """Один фрагмент: байти як є (до 128) і посилання в словник (довжина 3…2^bits+2, індекс < 2^(15-bits))."""
    N = len(seg)
    maxL = (1 << bits) + 2
    maxI = 1 << (15 - bits)
    D = dic[:maxI + maxL]
    idx = {}
    for j in range(min(len(D), maxI) ):
        if j + 3 <= len(D):
            idx.setdefault(D[j:j + 3], []).append(j)
    INF = 1 << 60
    cost = [INF] * (N + 1); how = [None] * (N + 1); cost[N] = 0
    for i in range(N - 1, -1, -1):
        b, h = INF, None
        for k in range(1, min(128, N - i) + 1):
            v = 1 + k + cost[i + k]
            if v < b: b, h = v, ('l', k)
        if i + 3 <= N:
            bl, bj = 0, -1
            lim = min(maxL, N - i)
            for j in idx.get(seg[i:i + 3], ()):
                L = 3
                while L < lim and j + L < len(D) and D[j + L] == seg[i + L]:
                    L += 1
                if L > bl:
                    bl, bj = L, j
                    if L == lim:
                        break
            for k in range(3, bl + 1):
                v = 2 + cost[i + k]
                if v < b: b, h = v, ('m', k, bj)
        cost[i], how[i] = b, h
    out = bytearray(); i = 0
    sh = 7 - bits
    while i < N:
        h = how[i]
        if h[0] == 'l':
            k = h[1]; out.append(0x80 | (k - 1)); out += seg[i:i + k]
        else:
            k, j = h[1], h[2]
            code = ((k - 3) << (15 - bits)) | j
            out += bytes((code >> 8, code & 0xFF))
        i += k
    return bytes(out)


def pk_build(data, meta):
    m = meta
    bits = m['bits']
    dic = bytes.fromhex(m['dict'])
    sizes = m['sizes']
    if len(data) != sum(sizes):
        raise ValueError('Розмір має бути рівно %d байтів: його задають частини архіву.' % sum(sizes))
    items = []
    p0 = 0
    for sz in sizes:
        seg = data[p0:p0 + sz]
        p0 += sz
        e = pk_item_enc(seg, dic, bits)
        if m['typ'] == 3:
            e = bytes((sz >> 8, sz & 0xFF)) + e
        items.append(e)
    n = len(sizes)
    offs = []
    p = 8 + 4 * n
    for e in items:
        offs.append(p)
        p += len(e)
    par = bytes((m['typ'], bits)) + (bytes((m['fixed'] >> 8, m['fixed'] & 0xFF)) if m['typ'] == 0 else b'')
    out = bytes.fromhex(m['hdr']) + bytes((n >> 8, n & 0xFF)) + p.to_bytes(4, 'big')
    out += b''.join(o.to_bytes(4, 'big') for o in offs) + b''.join(items) + par + dic
    return out


_FF_ARC = _re.compile(rb'\x58\x20\x0a\x1c\x42\x43(.)\x4b\xd2\x18\x11\x79\x50\x79', _re.S)


def _lz_probe(r, o):
    if o + 4 > len(r) or r[o] != 0x10:
        return None
    b = bios_probe(r, o, 0x40000, strict=True)
    if not b or b[2] != 'lz77':
        return None
    end = o + b[1]
    pad = (end + 3) & ~3
    if r[end:pad] == bytes(pad - end):       # потоки вирівняно на 4 байти нулями — це теж місце блоку
        return b[0], pad - o, b[2]
    return b


def _arc_base(r):
    m = _FF_ARC.search(r, 0, 0x200000)
    if not m:
        return None
    pc = m.start() + 6
    lit = ((pc + 4) & ~3) + m.group(1)[0] * 4
    if lit + 4 > len(r):
        return None
    v = struct.unpack_from('<I', r, lit)[0]
    if not 0x08000000 <= v < 0x08000000 + len(r):
        return None
    return v - 0x08000000


def ff_scan(rom):
    r = bytes(rom)
    if r[0xAC:0xB0] not in (b'AFXE', b'AFXP', b'AFXJ'):
        return []
    out = {}
    base = _arc_base(r)
    if base is not None:
        for i in range(4096):
            q = base + i * 0x58
            if q + 0x58 > len(r):
                break
            w0 = struct.unpack_from('<I', r, q + 4)[0]
            if not 0 < w0 < len(r) - base:
                break
            o0 = base + struct.unpack_from('<I', r, q)[0]
            if o0 < len(r) and r[o0] in (0x20, 0x22):
                so = o0 + (4 if r[o0] == 0x20 else 8)
                x = ff_dec(r, so)
                if x and x[2] == 0 and so not in out:
                    out[so] = [so, len(x[0]), x[1], 'fflz', None]
            elif o0 < len(r) and r[o0] == 0x12:
                b = _lz_probe(r, o0 + 4)
                if b and (o0 + 4) not in out:
                    out[o0 + 4] = [o0 + 4, b[0], b[1], 'ffam', None]
            for k in range(21):
                off = struct.unpack_from('<I', r, q + 4 * k)[0]
                if not 0 < off < len(r) - base:
                    continue
                o = base + off
                if r[o:o + 4] == b'\x11\xff\xff\xff':
                    o += 4
                b = _lz_probe(r, o)
                if b and o not in out:
                    out[o] = [o, b[0], b[1], 'ffam', None]
    # спрайти: вказівник на [x][y][FD 7F], одразу за ним LZ77
    a = array('I')
    a.frombytes(r[:len(r) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    tg = {w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + len(r) and not w & 3}
    for t in tg:
        if t + 8 > len(r) or r[t + 2:t + 4] != b'\xfd\x7f' or t in out:
            continue
        b = _lz_probe(r, t + 4)
        if b and (t + 4) not in out:
            out[t] = [t, b[0], b[1] + 4, 'ffsp', {'pre': r[t:t + 4].hex()}]
    # набори ресурсів (04 ?? n16 + 32-бітні зсуви) з блоками LZSS Square — портрети
    for t in sorted(tg):
        if t + 8 > len(r) or r[t] != 4:
            continue
        n = r[t + 2] | r[t + 3] << 8
        if not 2 <= n <= 4096 or t + 4 + 4 * n > len(r):
            continue
        offs = [struct.unpack_from('<I', r, t + 4 + 4 * i)[0] for i in range(n)]
        if min(offs) < 4 * n or t + 4 + max(offs) >= len(r):
            continue
        blocks = []
        for i, o0 in enumerate(offs):
            o = t + 4 + o0
            x = ff_dec(r, o) if r[o] == 0 and r[o + 1] < 4 else None
            if not x or x[2]:
                blocks = None
                break
            blocks.append((o, x, t + 4 + 4 * i))
        for o, x, slot in blocks or []:
            if o in out:
                out[o][4]['slots'].append(slot)
            else:
                out[o] = [o, len(x[0]), x[1], 'ffpt', {'slots': [slot], 'base': t + 4}]
    # архіви «41 37»
    for mm in _re.finditer(rb'\x41\x37', r):
        t = mm.start()
        if t & 3 or t in out:
            continue
        x = pk_dec(r, t)
        if not x or len(x[0]) < 32:
            continue
        typ, bits, fixed, P, D, iend = x[3]
        end = t + x[1]
        out[t] = [t, len(x[0]), x[1], 'ffpk', {'typ': typ, 'bits': bits, 'fixed': fixed or 0, 'sizes': x[2],
                                              'hdr': r[t:t + 2].hex(), 'dict': r[D:end].hex()}]
    # LZSS Square з прямим вказівником на блок
    for t in tg:
        if t + 8 > len(r) or t in out or r[t] != 0 or r[t + 1] > 3:
            continue
        n = int.from_bytes(r[t:t + 4], 'big')
        if n < 32:
            continue
        x = ff_dec(r, t)
        if x and x[2] == 0 and x[1] <= n + n // 8 + 16:
            out[t] = [t, n, x[1], 'ffl2', None]
    res = []
    last = -1
    for o in sorted(out):
        e = out[o]
        if o < last:
            continue
        res.append(e)
        last = o + e[2]
    return res


class FFArcFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'зсув записаний в архіві карт відносно його початку'

    def go_check(self, dlg, tgt, blob):
        if len(blob) > dlg.entry[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінал, а перенести блок не можна.'
                    % (len(blob) - dlg.entry[2]))
        return None


class FFSpFmt(Fmt):
    pass


class FFRelFmt(Fmt):
    """Блок у наборі ресурсів: зсув від заголовка набору — новий блок кладемо після набору (кінець ROM)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt != dlg.entry[0] and (tgt < m.get('base', 0) or tgt & 3):
            return ('Зсув у наборі ресурсів не може бути від\'ємним: оберіть адресу після набору, вирівняну на 4.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        rel = target - m['base']
        for p in ptrs:
            app.rom[p:p + 4] = struct.pack('<I', rel)
        return len(ptrs)


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in (b'AFXE', b'AFXP', b'AFXJ')


def scan_tables(rom, platform):
    return ff_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'ffpk':
        x = pk_dec(bytes(rom[e[0]:e[0] + 0x80000]), 0)
        return (x[0], x[1]) if x else None
    if e[3] in ('fflz', 'ffl2', 'ffpt'):
        x = ff_dec(rom, e[0])
        return (x[0], x[1]) if x and x[2] == 0 else None
    o = e[0] + (4 if e[3] == 'ffsp' else 0)
    if o + 4 > len(rom) or rom[o] != 0x10:
        return None
    b = _lz_probe(bytes(rom[o:o + 0x40010]), 0)
    if not b:
        return None
    d = decompress(rom, o)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), b[1] + (4 if e[3] == 'ffsp' else 0)


def pack(data, kind, meta):
    if kind == 'ffpk':
        if not meta or 'dict' not in meta:
            raise ValueError('Немає опису архіву — переcкануйте ROM.')
        return pk_build(bytes(data), meta)
    if kind in ('fflz', 'ffl2', 'ffpt'):
        return ff_enc(data)
    z = compress(bytes(data), True)
    if kind == 'ffsp':
        pre = bytes.fromhex((meta or {}).get('pre', '0000fd7f'))
        return pre + z
    return z


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'ffam': FFArcFmt, 'fflz': FFArcFmt, 'ffl2': FFSpFmt, 'ffsp': FFSpFmt, 'ffpk': FFSpFmt, 'ffpt': FFRelFmt}
