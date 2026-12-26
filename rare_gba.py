"""Плагін Rozpack. Rare: Donkey Kong Country 1–3 (GBA) — ресурси з таблиць архівів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Rare GBA: Donkey Kong Country 1–3'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'dkglz': 'Rare GBA: LZ77 BIOS у ресурсах архівів',
           'dkgah': 'Rare GBA: адаптивний Хаффман у ресурсах архівів (DKC3)',
           'dkgsh': 'Rare GBA: статичний Хаффман у ресурсах архівів (DKC3)',
           'dkghf': 'Rare GBA: Huffman BIOS у ресурсах архівів',
           'dkgrl': 'Rare GBA: RLE BIOS у ресурсах архівів'}

# =====================================================================
#  Уся графіка гри — ресурси в архівах. Функція гри «ресурс(архів, номер)»:
#    таблиця T[архів] → зсув архіву; архів = [кількість][зсуви ресурсів 32 біти]; усі зсуви — від бази B
#    (T і B — у пулі констант цієї функції, у цій версії 0x0809BAC8 і 0x0809BAEC).
#  Тип ресурсу — старший напівбайт першого байта: 1 — LZ77 BIOS, 2 — Huffman BIOS, 3 — RLE BIOS,
#  5 і 6 — статичний і адаптивний Хаффман Rare (DKC3, див. нижче), 0 і 4 — без стиснення.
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
        if r[o] in (0x50, 0x60):
            x = (sh_decode if r[o] == 0x50 else ah_decode)(r, o + 4)
            if x and len(x[0]) == r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16:
                out.append([o, len(x[0]), 4 + x[1], 'dkgsh' if r[o] == 0x50 else 'dkgah',
                            {'n': len(x[0]), 'slots': res[o], 'base': B, 'h': r[o]}])
            continue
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


# =====================================================================
#  Тип 6 (Donkey Kong Country 3): адаптивний Хаффман Rare. Ресурс: [60h][розмір даних, 24 біти]
#  і бітовий потік (32-бітні слова, молодший біт першим). Дерево стартує з двох листків:
#  256 — кінець, 257 — «новий байт» (за ним 8 бітів байта, старший першим). Новий листок
#  з'являється розщепленням останнього вузла; після кожного байта — оновлення ваг
#  з перестановками, а коли вага кореня сягає 8000h — перебудова з половинними вагами.
#  Розпаковувач гри — ARM-код, що копіюється з ROM у IWRAM. Стискач повторює модель точно
#  (оригінальні потоки відтворюються байт у байт).
# =====================================================================
class _AHModel:
    def __init__(s):
        # nodes: w, parent, kid (0x8000|sym for leaf)
        s.w=[0]*0x220; s.par=[0]*0x220; s.kid=[0]*0x220
        s.leaf=[0xffff]*0x102
        s.w[0]=2; s.par[0]=-1; s.kid[0]=1
        s.w[1]=1; s.par[1]=0; s.kid[1]=0x8100; s.leaf[0x100]=1
        s.w[2]=1; s.par[2]=0; s.kid[2]=0x8101; s.leaf[0x101]=2
        s.n=3
    def add(s,c):
        n=s.n; s.n=n+2
        s.leaf[c]=n+1
        s.kid[n+1]=c|0x8000; s.par[n+1]=n-1; s.w[n+1]=0
        s.w[n]=s.w[n-1]; s.kid[n]=s.kid[n-1]; s.par[n]=n-1
        old=s.kid[n-1]; s.kid[n-1]=n
        s.leaf[old&0x7fff]=n
    def swap(s,a,b):
        for x,y in ((a,b),(b,a)):
            k=s.kid[x]
            if k&0x8000: s.leaf[k&0x7fff]=y
            else: s.par[k]=y; s.par[k+1]=y
        s.kid[a],s.kid[b]=s.kid[b],s.kid[a]
        s.w[a],s.w[b]=s.w[b],s.w[a]
    def rescale(s):
        w,par,kid=s.w,s.par,s.kid
        n=s.n
        j=n-1
        for i in range(n-1,-1,-1):
            if kid[i]&0x8000:
                w[j]=w[i]; par[j]=par[i]; kid[j]=kid[i]
                w[j]=(w[j]+1)>>1
                j-=1
        r6=j; r5=n-2
        while r6>=0:
            t=(w[r5]+w[r5+1])&0xffffffff
            w[r6]=t
            kid[r6]&=0x7fff
            r4=r6+1
            while t<w[r4]: r4+=1
            r4-=1
            for q in range(r6,r4):
                w[q]=w[q+1]; par[q]=par[q+1]; kid[q]=kid[q+1]
            w[r4]=t; kid[r4]=r5
            r5-=2; r6-=1
        for i in range(n-1,-1,-1):
            k=kid[i]
            if k&0x8000: s.leaf[k&0x7fff]=i
            else: par[k]=i; par[k+1]=i
    def update(s,c):
        if s.w[0]>=0x8000: s.rescale()
        i=s.leaf[c]
        while True:
            t=s.w[i]+1; s.w[i]=t
            j=i-1
            while j>=0 and s.w[j]<t: j-=1
            j+=1
            if j!=i: s.swap(i,j)
            i=s.par[j]
            if i==-1: break
def ah_decode(r, p, maxn=0x40000):
    m=_AHModel(); out=bytearray(); q=p; bits=0; nb=0; L=len(r)
    def bit():
        nonlocal q,bits,nb
        if nb==0:
            if q+4>L: raise IndexError
            bits=int.from_bytes(r[q:q+4],'little'); q+=4; nb=32
        b=bits&1; bits>>=1; nb-=1; return b
    try:
        while True:
            x=0
            while not m.kid[x]&0x8000:
                x=m.kid[x]+bit()
            sym=m.kid[x]&0x7fff
            if sym==0x100: break
            if sym==0x101:
                v=0
                for i in range(8): v=v<<1|bit()
                c=v; m.add(c)
            else: c=sym
            out.append(c)
            if len(out)>maxn: return None
            m.update(c)
    except (IndexError,):
        return None
    return bytes(out), q-p
def ah_encode(d):
    m=_AHModel(); out=bytearray(); acc=0; nb=0
    def put(b):
        nonlocal acc,nb
        acc|=b<<nb; nb+=1
        if nb==32: out.extend(acc.to_bytes(4,'little')); acc=0; nb=0
    def code(x):
        path=[]
        while x:
            p=m.par[x]; path.append(x-m.kid[p]); x=p
        for b in reversed(path): put(b)
    for c in d:
        if m.leaf[c]!=0xffff:
            code(m.leaf[c])
        else:
            code(m.leaf[0x101])
            for i in range(7,-1,-1): put(c>>i&1)
            m.add(c)
        m.update(c)
    code(m.leaf[0x100])
    if nb: out.extend(acc.to_bytes(4,'little'))
    return bytes(out)


# =====================================================================
#  Тип 5 (DKC3): статичний Хаффман Rare. Ресурс: [50h][розмір, 24 біти][частоти: пари (a, b)
#  і b−a+1 байтів частот символів a..b; далі пара з a = 0 — кінець (її другий байт не
#  читається)][вирівнювання до 4][бітовий потік, як у типу 6]. Дерево: щоразу два вузли з
#  найменшою вагою (за рівності — менший номер), символ 256 — кінець (вага 1).
#  Частоти — кількості, поділені на ⌈max/255⌉ (не менше 1); проміжки з 3+ нулів — нова пара.
#  Стискач відтворює оригінальні потоки байт у байт.
# =====================================================================
def _sh_build(freq):
    W=list(freq)+[0]*(0x202-len(freq)); W[0x201]=0xffff
    C={}
    ip=0x101
    while True:
        r6=r7=0x201
        for i in range(ip):
            w=W[i]
            if w:
                if w<W[r7]: r6=r7; r7=i
                elif w<W[r6]: r6=i
        if r6==0x201: return ip-1, C
        W[ip]=(W[r6]+W[r7])&0xffff; W[r7]=0; W[r6]=0
        C[ip]=(r7,r6); ip+=1
def _sh_hdr(r,p):
    freq=[0]*0x101; q=p
    a,b=r[q],r[q+1]; q+=2
    while True:
        for s in range(a,b+1): freq[s]=r[q]; q+=1
        a,b=r[q],r[q+1]; q+=2
        if a==0: break
    q-=1
    q=(q+3)&~3
    freq[0x100]=1
    return freq,q
def sh_decode(r, p, maxn=0x40000):
    try:
        freq,q=_sh_hdr(r,p)
    except IndexError: return None
    root,C=_sh_build(freq)
    if root<=0x100: return None
    out=bytearray(); bits=0; nb=0; L=len(r)
    while True:
        x=root
        while x>0x100:
            if nb==0:
                if q+4>L: return None
                bits=int.from_bytes(r[q:q+4],'little'); q+=4; nb=32
            b=bits&1; bits>>=1; nb-=1
            x=C[x][b]
        if x==0x100: break
        out.append(x)
        if len(out)>maxn: return None
    return bytes(out), q-p
def sh_encode(d):
    if not d:
        raise ValueError('Порожні дані')
    cnt=[0]*256
    for c in d: cnt[c]+=1
    mx=max(cnt) if d else 1
    div=max(1,-(-mx//255))
    freq=[(max(1,c//div) if c else 0) for c in cnt]
    nz=[i for i in range(256) if freq[i]]
    rng=[]
    for i in nz:
        if rng and i-rng[-1][1]<=3: rng[-1][1]=i
        else: rng.append([i,i])
    hdr=bytearray()
    for a,b in rng: hdr+=bytes((a,b))+bytes(freq[a:b+1])
    hdr.append(0)
    while len(hdr)&3: hdr.append(0)
    root,C=_sh_build(freq+[1])
    par={}
    for p,(a,b) in C.items(): par[a]=(p,0); par[b]=(p,1)
    codes={}
    for s in list(set(d))+[0x100]:
        x=s; path=[]
        while x!=root:
            p,b=par[x]; path.append(b); x=p
        codes[s]=path[::-1]
    out=bytearray(); acc=0; nb=0
    for s in list(d)+[0x100]:
        for b in codes[s]:
            acc|=b<<nb; nb+=1
            if nb==32: out+=acc.to_bytes(4,'little'); acc=0; nb=0
    if nb: out+=acc.to_bytes(4,'little')
    return bytes(hdr+out)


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


def _eeprom16(rom):
    """ROM до 16 МБ із збереженнями EEPROM: рости далі не можна — там адреси EEPROM."""
    return len(rom) <= 0x1000000 and bytes(rom).find(b'EEPROM_V') >= 0


def _ff_gaps(rom, need, lim=0x1000000):
    """Великі (від 16 КБ) проміжки FF у ROM нижче lim, куди вміщується need байтів."""
    r = bytes(rom[:lim])
    out = []
    for m in _re.finditer(rb'\xff{16384,}', r):
        a = (m.start() + 0x100 + 3) & ~3          # запас: попередні дані можуть закінчуватися FF
        if a + need + 0x10 <= m.end():
            out.append(a)
    return out


class DKFmt(Fmt):
    WARN_BIGGER = True

    def rom_limit(self, dlg):
        if _eeprom16(dlg.app.rom):
            return 0x1000000, '16 МБ (вище — адреси збережень EEPROM)'
        return None

    def free_target(self, dlg):
        if not _eeprom16(dlg.app.rom) or self.in_place(dlg):
            return NotImplemented
        g = _ff_gaps(dlg.app.rom, len(dlg.blob()))
        return g[0] if g else None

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
    if e[3] in ('dkgah', 'dkgsh'):
        x = (ah_decode if e[3] == 'dkgah' else sh_decode)(bytes(rom), o + 4)
        return (x[0], 4 + x[1]) if x else None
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
    if kind in ('dkgah', 'dkgsh'):
        n = len(data)
        h = 0x60 if kind == 'dkgah' else 0x50
        return bytes((h, n & 255, n >> 8 & 255, n >> 16 & 255)) + (ah_encode if h == 0x60 else sh_encode)(data)
    if kind == 'dkglz':
        return _lz_opt(data)
    if kind == 'dkghf':
        return huff_compress(data, 4 if (h & 15) == 4 else 8)
    return _rle_opt(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('dkgah', 'dkgsh'):
        x = (ah_decode if kind == 'dkgah' else sh_decode)(bytes(rom), off + 4)
        return (len(x[0]), 4 + x[1]) if x else None
    b = _probe(rom, off)
    return (b[0], b[1]) if b else None


BEHAVIORS = {'dkglz': DKFmt, 'dkghf': DKFmt, 'dkgrl': DKFmt, 'dkgah': DKFmt, 'dkgsh': DKFmt}
