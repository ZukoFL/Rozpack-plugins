"""Плагін Rozpack. Capcom: Gyakuten Saiban 1–3 (Ace Attorney, GBA) — фони сцен шматками LZ77,
набори кадрів персонажів (Gyakuten Saiban 2–3, RLE по 16 біт).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Gyakuten Saiban 1–3 (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'gslz': 'Gyakuten Saiban: шматок фону (LZ77 BIOS) за таблицею зсувів зображення',
           'gsspr': 'Gyakuten Saiban 2–3: набір кадрів персонажа (RLE по 16 біт, лише на місці)'}

# =====================================================================
#  Фони сцен (суд, офіс, місця подій) і великі зображення: заголовок із 10 зсувів (32 біти) від його
#  початку — перший (0x28) веде на палітру (32 або 512 байтів), за якою йде перший шматок, решта дев'ять —
#  на наступні шматки. Шматок — LZ77 BIOS (гра розпаковує SWI 11 у WRAM). Прямих вказівників на шматки
#  немає, тож стандартний пошук їх не бачить.
#  Плагін показує шматки як 'gslz'. Для шматків 2–10 переписує зсув у заголовку, тож їх можна
#  переносити (адреса має бути після заголовка); перший шматок (одразу за палітрою) — лише на місці.
#  Ще плагін додає звичайні блоки 'lz77' з вказівником, розмір яких не кратний 32 (карти, 14 блоків).
#  Gyakuten Saiban 2–3: тайли кадрів персонажів (анімації в сценах) — набори
#  [u32 $80000000 | к-сть палітр][палітри по 32 байти][u32 зсуви шматків від початку таблиці][шматки];
#  останній шматок триває до наступного набору. Шматок — RLE по 16 біт: слово c, якщо біт 15 — повторити наступне слово
#  (c & $7FFF) разів, інакше скопіювати c слів. Гра знаходить набір через зсув в описі анімації, тож
#  плагін показує весь набір одним блоком 'gsspr' (шматки підряд) і замінює його лише на місці.
# =====================================================================


def _probe(r, o):
    if o + 4 > len(r) or r[o] != 0x10:
        return None
    b = bios_probe(r, o, 0x40000, strict=True)
    return b if b and b[2] == 'lz77' else None


def gs_scan(rom):
    r = bytes(rom)
    n = len(r)
    blocks = {}
    p = r.find(b'\x28\x00\x00\x00')
    while p >= 0:
        if not p & 3 and p + 40 <= n:
            offs = struct.unpack_from('<10I', r, p)
            # зсуви зазвичай ростуть, але після перенесення шматка в кінець ROM — ні
            if all(0x28 < o < n - p for o in offs[1:]):
                bs = [_probe(r, p + o) for o in offs[1:]]
                if sum(1 for b in bs if b) >= 8:
                    for k, b in enumerate(bs):
                        if b:
                            blocks[p + offs[k + 1]] = (b, p, k + 1)
                    for pal in (0x20, 0x200):
                        q = p + 0x28 + pal
                        b = _probe(r, q)
                        if b and q + b[1] <= p + min(offs[1:]):
                            blocks[q] = (b, p, None)
        p = r.find(b'\x28\x00\x00\x00', p + 1)
    out = []
    last = -1
    for q in sorted(blocks):
        b, h, k = blocks[q]
        if q < last:
            continue
        last = q + b[1]
        cl = b[1]
        e = (cl + 3) & ~3
        if q + e <= n and not any(r[q + cl:q + e]):
            cl = e
        out.append([q, b[0], cl, 'gslz', {'n': b[0], 'h': h, 'k': k}])
    # звичайні блоки з вказівником, розмір не кратний 32
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    for t in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if t in blocks or r[t] != 0x10:
            continue
        sz = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
        if sz % 32 and sz >= 16:
            b = _probe(r, t)
            if b:
                out.append([t, b[0], b[1], 'lz77', None])
    return out


def _lz_opt(d, mind=2, depth=4096):
    """Оптимальний LZ77 BIOS, безпечний для VRAM (відстань ≥ 2), без вирівнювання в кінці."""
    n=len(d);head={};prev=[-1]*n;M=[None]*n
    for i in range(n):
        if i+3<=n:
            k=d[i:i+3];j=head.get(k,-1);bl=2;cnt=0;lim=min(18,n-i);lst=[]
            while j>=0 and i-j<=4096 and cnt<depth:
                if i-j>=mind and bl<lim and d[j+bl]==d[i+bl]:
                    l=3
                    while l<lim and d[j+l]==d[i+l]: l+=1
                    if l>bl:
                        bl=l;lst.append((l,i-j))
                        if l==lim: break
                j=prev[j];cnt+=1
            M[i]=lst;prev[i]=head.get(k,-1);head[k]=i
    cost=[0]*(n+1);ch=[None]*n
    for i in range(n-1,-1,-1):
        best=9+cost[i+1];b=None;lo=3
        for L,dd in (M[i] or ()):
            for l in range(lo,L+1):
                v=17+cost[i+l]
                if v<best: best,b=v,(l,dd)
            lo=L+1
        cost[i]=best;ch[i]=b
    out=bytearray((0x10,n&255,n>>8&255,n>>16&255));i=0
    while i<n:
        fp=len(out);out.append(0);f=0
        for k in range(8):
            if i>=n: break
            c=ch[i]
            if c is None: out.append(d[i]);i+=1
            else:
                l,dd=c;x=dd-1;f|=0x80>>k;out.append(((l-3)<<4)|(x>>8));out.append(x&255);i+=l
        out[fp]=f
    return bytes(out)


def _rle_dec(r, p, end, maxo=0x10000):
    out = bytearray()
    while p < end:
        c = r[p] | r[p + 1] << 8
        p += 2
        if c & 0x8000:
            k = c & 0x7FFF
            if not k or p + 2 > end:
                return None
            out += r[p:p + 2] * k
            p += 2
        else:
            if not c or p + 2 * c > end:
                return None
            out += r[p:p + 2 * c]
            p += 2 * c
        if len(out) > maxo:
            return None
    return bytes(out) if p == end else None


def _rle_enc(d):
    """Оптимальне RLE по 16 біт (найкоротший потік)."""
    h = [d[i] | d[i + 1] << 8 for i in range(0, len(d), 2)]
    n = len(h)
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if h[i] == h[i + 1]:
            run[i] = run[i + 1] + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        L = min(run[i], 0x7FFF)
        best, b = 4 + cost[i + L], ('f', L)
        if L > 2:
            for l in (2, L - 1):
                v = 4 + cost[i + l]
                if v < best:
                    best, b = v, ('f', l)
        # літерали i..j-1; кінець — там, де починається повтор, або кінець даних
        j = i + 1
        lim = min(n, i + 0x7FFF)
        while j <= lim:
            if j == n or run[j] >= 2:
                v = 2 + 2 * (j - i) + cost[j]
                if v < best:
                    best, b = v, ('c', j - i)
                if j == n:
                    break
                if run[j] >= 3:
                    break
            j += 1
        cost[i] = best
        ch[i] = b
    out = bytearray()
    i = 0
    while i < n:
        t, l = ch[i]
        if t == 'f':
            out += struct.pack('<HH', 0x8000 | l, h[i])
        else:
            out += struct.pack('<H', l)
            for k in range(i, i + l):
                out += struct.pack('<H', h[k])
        i += l
    return bytes(out)


def spr_scan(rom):
    """Набори кадрів персонажів Gyakuten Saiban 2."""
    r = bytes(rom)
    n = len(r)
    cand = []
    i = r.find(b'\x80', 3)
    while i >= 0:
        p = i - 3
        if not p & 3 and p + 40 < n:
            npal = struct.unpack_from('<I', r, p)[0] & 0x7FFFFFFF
            if 1 <= npal <= 16:
                B = p + 4 + 32 * npal
                o0 = struct.unpack_from('<I', r, B)[0]
                if 8 <= o0 < 0x4000 and not o0 & 3 and B + o0 < n:
                    k = o0 // 4
                    offs = struct.unpack_from('<%dI' % k, r, B)
                    if all(offs[j] < offs[j + 1] for j in range(k - 1)) and B + offs[-1] < n:
                        ok = True
                        for j in range(k - 1):
                            d = _rle_dec(r, B + offs[j], B + offs[j + 1])
                            if d is None or len(d) % 32:
                                ok = False
                                break
                        if ok:
                            cand.append((p, B, offs))
        i = r.find(b'\x80', i + 1)
    res = []
    for ci, (p, B, offs) in enumerate(cand):
        if res and p < res[-1][0] + res[-1][2]:
            continue
        # останній шматок — до наступного набору (після нього бувають нулі вирівнювання)
        if ci + 1 >= len(cand):
            continue
        nxt = cand[ci + 1][0]
        q = B + offs[-1]
        if nxt <= q:
            continue
        d = None
        for end in (nxt, nxt - 2):      # за останнім шматком — до 2 байтів вирівнювання до 4
            if end > q:
                d = _rle_dec(r, q, end)
                if d is not None and not len(d) % 32:
                    break
                d = None
        if d is None:
            continue
        sizes = []
        for j in range(len(offs) - 1):
            sizes.append(len(_rle_dec(r, B + offs[j], B + offs[j + 1])))
        sizes.append(len(d))
        res.append([p, sum(sizes), nxt - p, 'gsspr', {'hdr': r[p:B].hex(), 'sizes': sizes}])
    return res


def spr_unpack(rom, e):
    r = bytes(rom)
    p = e[0]
    npal = struct.unpack_from('<I', r, p)[0] & 0x7FFFFFFF
    B = p + 4 + 32 * npal
    k = struct.unpack_from('<I', r, B)[0] // 4
    offs = list(struct.unpack_from('<%dI' % k, r, B))
    sizes = (e[4] or {}).get('sizes') if len(e) > 4 and isinstance(e[4], dict) else None
    out = bytearray()
    for j in range(k - 1):
        d = _rle_dec(r, B + offs[j], B + offs[j + 1])
        if d is None:
            return None
        out += d
    # останній шматок: до заданого розміру
    need = sizes[-1] if sizes and len(sizes) == k else None
    q = B + offs[-1]
    last = bytearray()
    while need is None or len(last) < need:
        if q + 2 > len(r):
            return None
        c = r[q] | r[q + 1] << 8
        q += 2
        if c & 0x8000:
            if not c & 0x7FFF:
                return None
            last += r[q:q + 2] * (c & 0x7FFF)
            q += 2
        else:
            if not c:
                return None
            last += r[q:q + 2 * c]
            q += 2 * c
        if need is None and len(last) % 32 == 0:
            break
        if len(last) > 0x10000:
            return None
    if need is not None and len(last) != need:
        return None
    out += last
    return bytes(out), max(q - p, e[2])


def spr_pack(data, meta):
    data = bytes(data)
    sizes = meta['sizes']
    if len(data) != sum(sizes):
        raise ValueError('Розмір має бути рівно %d байтів (усі кадри набору підряд).' % sum(sizes))
    hdr = bytes.fromhex(meta['hdr'])
    k = len(sizes)
    streams = []
    p = 0
    for s in sizes:
        streams.append(_rle_enc(data[p:p + s]))
        p += s
    offs = [4 * k]
    for z in streams[:-1]:
        offs.append(offs[-1] + len(z))
    out = hdr + struct.pack('<%dI' % k, *offs) + b''.join(streams)
    return out + b'\0' * (-len(out) & 3)


class SprFmt(Fmt):
    """Набір кадрів: лише заміна на місці (гра знаходить його за зсувом в описі анімації)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def pack_for(self, rom, e, data):
        return spr_pack(data, e[4])

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0]:
            return ('Набір кадрів гра знаходить за зсувом в описі анімації — його можна замінити лише на місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Набір кадрів можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за місце оригінального набору, а '
                    'перенести його не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None


class GSFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return (dlg.entry[4] or {}).get('k') is None

    def in_place_why(self, dlg):
        return 'перший шматок лежить одразу за палітрою зображення, зсуву на нього немає'

    def pointers(self, app, e):
        m = e[4] or {}
        return [m['h'] + 4 * m['k']] if m.get('k') else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt != dlg.entry[0] and m.get('k') and tgt <= m['h']:
            return ('Шматок задано зсувом від заголовка зображення: оберіть адресу після 0x%X.' % m['h'], True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        if not m.get('k') or target <= m['h']:
            return 0
        struct.pack_into('<I', app.rom, m['h'] + 4 * m['k'], target - m['h'])
        return 1


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xA8]) == b'GYAKUTEN'


def scan_tables(rom, platform):
    if not detect(rom, platform):
        return []
    out = gs_scan(rom)
    if bytes(rom[0xAC:0xAF]) in (b'A3G', b'A3J'):
        out += spr_scan(rom)
    return out


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'gsspr':
        return spr_unpack(rom, e)
    b = bios_probe(bytes(rom[e[0]:e[0] + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, e[0])
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    if kind == 'gsspr':
        return spr_pack(data, meta)
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return _lz_opt(data, 1)          # гра розпаковує у WRAM: повтори з відстані 1 дозволені


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'gsspr':
        x = spr_unpack(rom, [off, 0, 0, kind, None])
        return (len(x[0]), x[1]) if x else None
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'gslz': GSFmt, 'gsspr': SprFmt}
