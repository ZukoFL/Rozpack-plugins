"""Плагін Rozpack. Rare: Donkey Kong Country 1–2 (GBA) — ресурси з таблиць архівів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Rare GBA: Donkey Kong Country 1–2'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'dkglz': 'Rare GBA: LZ77 BIOS у ресурсах архівів',
           'dkghf': 'Rare GBA: Huffman BIOS у ресурсах архівів',
           'dkgrl': 'Rare GBA: RLE BIOS у ресурсах архівів'}

# =====================================================================
#  Уся графіка гри — ресурси в архівах. Функція гри «ресурс(архів, номер)»:
#    таблиця T[архів] → зсув архіву; архів = [кількість][зсуви ресурсів 32 біти]; усі зсуви — від бази B
#    (T і B — у пулі констант цієї функції, у цій версії 0x0809BAC8 і 0x0809BAEC).
#  Тип ресурсу — старший напівбайт першого байта: 1 — LZ77 BIOS, 2 — Huffman BIOS, 3 — RLE BIOS,
#  0 і 4 — без стиснення.
#  Прямих вказівників на ресурси немає, тож стандартний пошук їх не бачить. Плагін переписує зсув
#  ресурсу в архіві (зсув 32-бітний, тож блок можна переносити будь-куди).
#  Кадри спрайтів лежать усередині нестиснених ресурсів-наборів: [заголовок][зсуви наборів від початку
#  ресурсу]; набір: [слово][зсуви кадрів від початку набору]; кадр — 4 байти + LZ77 чи RLE BIOS.
#  Їх плагін теж показує, але лише для заміни на місці (зсуви в наборі гра перевіряє як межі таблиць).
# =====================================================================
_RES_FN = _re.compile(rb'\x05\x4b\x80\x00\xc0\x18\x00\x68\x04\x4a\x83\x18\x89\x00\xc9\x18\x48\x68\x80\x18\x70\x47', _re.S)
_KIND = {1: 'dkglz', 2: 'dkghf', 3: 'dkgrl'}
_CORE = {'dkglz': 'lz77', 'dkghf': ('huff4', 'huff8'), 'dkgrl': 'rle'}


def _tables(r):
    m = _RES_FN.search(r)
    if not m:
        return None
    p = m.start()
    # ldr r3,[pc,#0x14] → слово за (p + 4 & ~3) + 0x14; ldr r2,[pc,#0x10] з p + 8
    T = struct.unpack_from('<I', r, ((p + 4) & ~3) + 0x14)[0] - 0x08000000
    B = struct.unpack_from('<I', r, ((p + 8 + 4) & ~3) + 0x10)[0] - 0x08000000
    if not (0 <= T < len(r) and 0 <= B < len(r)) or B <= T:
        return None
    return T, B


def _probe(r, o):
    """(розмір даних, довжина, ядровий формат)."""
    return bios_probe(bytes(r[o:o + 0x40010]), 0, 0x40000, strict=False)


def dk_scan(rom):
    r = bytes(rom)
    n = len(r)
    tb = _tables(r)
    if not tb:
        return []
    T, B = tb
    res = {}
    for ai in range((B - T) // 4):
        a = struct.unpack_from('<I', r, T + 4 * ai)[0]
        A = (B + a) & 0xFFFFFFFF
        if A + 4 > n:
            continue
        cnt = struct.unpack_from('<I', r, A)[0]
        if not 0 < cnt < 10000 or A + 4 + 4 * cnt > n:
            continue
        for j in range(cnt):
            q = A + 4 + 4 * j
            o = (struct.unpack_from('<I', r, q)[0] + B) & 0xFFFFFFFF
            if o + 4 <= n:
                res.setdefault(o, []).append(q)
    out = []
    for o in sorted(res):
        t = r[o] >> 4
        kind = _KIND.get(t)
        if not kind:
            continue
        b = _probe(r, o)
        want = _CORE[kind]
        if not b or (b[2] not in want if isinstance(want, tuple) else b[2] != want):
            continue
        cl = b[1]
        e = (cl + 3) & ~3
        if o + e <= n and not any(r[o + cl:o + e]):
            cl = e
        out.append([o, b[0], cl, kind, {'n': b[0], 'slots': res[o], 'base': B, 'h': r[o]}])
    out += _frames(r, res)
    out.sort()
    return out


def _words(r, start, base, lim):
    """Таблиця зсувів: слова з start, поки вони в (0, lim) і не заходять за найменший з них."""
    n = len(r)
    out = []
    p = start
    mn = lim
    while p < base + mn and p + 4 <= n and len(out) < 4000:
        v = struct.unpack_from('<I', r, p)[0]
        if not 0 < v < lim:
            break
        out.append(v)
        mn = min(mn, v)
        p += 4
    return out


def _frames(r, res):
    n = len(r)
    found = {}
    for o in res:
        if r[o] >> 4 not in (0, 4):
            continue
        sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
        for v in _words(r, o + 0xC, o, sz):
            S = o + v
            for v2 in _words(r, S + 4, S, 0x40000):
                p = S + v2 + 4
                if p + 4 > n or p in found or p in res or r[p] not in (0x10, 0x30):
                    continue
                b = bios_probe(r, p, 0x10000, strict=True)
                if b and b[2] in ('lz77', 'rle'):
                    found[p] = b
    out = []
    last = -1
    for p in sorted(found):
        b = found[p]
        if p < last:
            continue
        last = p + b[1]
        out.append([p, b[0], b[1], 'dkglz' if b[2] == 'lz77' else 'dkgrl', {'n': b[0], 'inplace': True, 'h': r[p]}])
    return out


def _rle_opt(d):
    """Оптимальне RLE BIOS (без вирівнювання в кінці)."""
    n=len(d);run=[1]*n
    for i in range(n-2,-1,-1):
        if d[i]==d[i+1]: run[i]=min(run[i+1]+1,130)
    INF=1<<60;cost=[INF]*(n+1);cost[n]=0;ch=[None]*n
    for i in range(n-1,-1,-1):
        best=INF;b=None
        if run[i]>=3:
            for l in range(3,run[i]+1):
                v=2+cost[i+l]
                if v<best: best,b=v,('r',l)
        for l in range(1,min(128,n-i)+1):
            v=1+l+cost[i+l]
            if v<best: best,b=v,('l',l)
        cost[i]=best;ch[i]=b
    out=bytearray((0x30,n&255,n>>8&255,n>>16&255));i=0
    while i<n:
        t,l=ch[i]
        if t=='r': out+=bytes((0x80|(l-3),d[i]))
        else: out.append(l-1);out+=d[i:i+l]
        i+=l
    return bytes(out)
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


class DKFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return bool((dlg.entry[4] or {}).get('inplace'))

    def in_place_why(self, dlg):
        return 'кадр спрайта задано зсувом у таблиці набору всередині ресурсу'

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        B = m.get('base', 0)
        k = 0
        for p in ptrs:
            if p in m.get('slots', []):
                struct.pack_into('<I', app.rom, p, (target - B) & 0xFFFFFFFF)
                k += 1
        return k


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xA4]) == b'RARE' and _RES_FN.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return dk_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    o = e[0]
    b = _probe(rom, o)
    if not b:
        return None
    buf = bytearray(rom[o:o + b[1] + 16])
    if b[2] == 'lz77':
        d = decompress(bytes(buf), 0)
    elif b[2] == 'rle':
        d = rle_decompress(bytes(buf), 0)
    else:
        d = huff_decompress(bytes(buf), 0)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    m = meta or {}
    h = m.get('h', 0)
    if kind == 'dkglz':
        return _lz_opt(data)
    if kind == 'dkghf':
        return huff_compress(data, 4 if (h & 15) == 4 else 8)
    return _rle_opt(data)


def probe_block(rom, off, kind, max_size, strict):
    b = _probe(rom, off)
    return (b[0], b[1]) if b else None


BEHAVIORS = {'dkglz': DKFmt, 'dkghf': DKFmt, 'dkgrl': DKFmt}
