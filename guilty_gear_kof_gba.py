"""Плагін Rozpack. GBA: Guilty Gear X: Advance Edition, The King of Fighters EX: NeoBlood — власне стиснення графіки (типи 1, 2, 3).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import heapq

API = 1
NAME = 'GBA: Guilty Gear X: Advance Edition, The King of Fighters EX: NeoBlood (стиснення типів 1–3)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'ggx': 'Guilty Gear X / KOF EX: стиснення гри (1 — 4bpp MTF+Хаффман, 2 — побайтові посилання, 3 — 8bpp MTF+Хаффман)'}

# =====================================================================
#  Ігри не використовують стиснення BIOS: фони, портрети, меню, інтерфейс розпаковує власна функція
#  (спрайти бійців лежать нестиснені — їх гра копіює прямо з ROM).
#  Перший байт — тип, далі бітовий потік (u32, молодші біти першими):
#   1 — тайли 4bpp: [N:8][тайлів:16], дерево Хаффмана з N+1 вузлів (пари 5-бітових значень:
#       0–15 — лист, 16+k — вузол k, корінь — вузол N), а листи — індекси «перенесення наперед» (MTF)
#       у таблиці з 16 кольорів;
#   2 — побайтово: [тайлів:16], на кожен байт код: 1+8 біт — літерал, 00 — як попередній байт,
#       010 — як байт на тому ж місці в попередньому слові, 011+4 біти — байт із двох однакових півбайтів;
#   3 — як 1, але 8bpp: 9-бітові значення (0–255 — лист, 256+k — вузол k), таблиця з 256 значень.
#  Пакувальник відтворює оригінальні потоки байт у байт; за цим плагін і відсіює випадкові збіги
#  (блок береться, лише якщо на нього є вказівник і повторне пакування дає ті самі байти).
#  Блок можна переносити — вказівники звичайні. Плагін вмикається за кодом розпаковувача, а не за назвою гри.
#  Guilty Gear X: Advance Edition — 194 блоки, The King of Fighters EX: NeoBlood — 46.
# =====================================================================

_SIG = bytes.fromhex('00b50a78022a0ad0022a02dc012a03d00be0032a06d0')   # вибір типу в розпаковувачі гри

# ---- розпакування ----
def _bits(r,o,nbytes):
    nb=min(nbytes,len(r)-o)&~3
    w=struct.unpack_from('<%dI'%(nb//4),r,o)
    return ''.join([format(x,'032b')[::-1] for x in w])
def dec(r,o,maxout=0x40000):
    t=r[o]
    if t not in (1,2,3) or o+4>len(r): raise ValueError('type')
    T=r[o+2]|r[o+3]<<8 if t!=2 else r[o+1]|r[o+2]<<8
    if t==2: cnt=T*32; outb=cnt; maxbits=24+cnt*9
    else:
        cnt=T*64; outb=cnt//2 if t==1 else cnt
        L=16 if t==1 else 256; vb=5 if t==1 else 9; N=r[o+1]
        maxbits=32+(N+1)*2*vb+cnt*(N+1)
    if cnt==0 or outb>maxout: raise ValueError('size')
    s=_bits(r,o,(maxbits+31)//32*4+4)
    if t==2:
        p=24; out=bytearray(cnt); prev=0; pw=(0,0,0,0)
        try:
            for i in range(cnt):
                if s[p]=='1': x=int(s[p+1:p+9][::-1],2); p+=9
                elif s[p+1]=='0': x=prev; p+=2
                elif s[p+2]=='1': n=int(s[p+3:p+7][::-1],2); x=n|n<<4; p+=7
                else: x=pw[i&3]; p+=3
                out[i]=x; prev=x
                if i&3==3: pw=out[i-3:i+1]
        except IndexError: raise ValueError('eof')
        if p>len(s): raise ValueError('eof')
        return bytes(out),(p+31)//32*4
    p=32; tree=[]
    try:
        for i in range(N+1):
            a=int(s[p:p+vb][::-1],2); b=int(s[p+vb:p+2*vb][::-1],2); p+=2*vb
            tree.append((a,b))
    except ValueError: raise ValueError('eof')
    for a in tree:
        for v in a:
            if v>=L and v-L>N: raise ValueError('tree')
    # build code->sym dict by walking (detect cycles)
    codes={}
    stack=[(N,'',0)]
    while stack:
        nd,pre,dep=stack.pop()
        if dep>40 or len(codes)>4096: raise ValueError('loop')
        for bit,v in zip('01',tree[nd]):
            if v<L: codes[pre+bit]=v
            else: stack.append((v-L,pre+bit,dep+1))
    mx=max(len(k) for k in codes)
    mtf=list(range(L)); out=[0]*cnt
    try:
        for k in range(cnt):
            q=p+1
            while s[p:q] not in codes:
                q+=1
                if q-p>mx: raise ValueError('code')
            if q>len(s): raise ValueError('eof')
            v=codes[s[p:q]]; p=q
            x=mtf.pop(v); mtf.insert(0,x); out[k]=x
    except IndexError: raise ValueError('eof')
    if t==1: data=bytes([out[i]|out[i+1]<<4 for i in range(0,cnt,2)])
    else: data=bytes(out)
    return data,(p+31)//32*4


# ---- пакування ----
class BW:
    def __init__(s): s.bl=[]
    def put(s,x,k):
        for i in range(k): s.bl.append((x>>i)&1)
    def get(s):
        bl=s.bl+[0]*(-len(s.bl)%32); out=bytearray()
        for i in range(0,len(bl),32):
            out+=struct.pack('<I',sum(bl[i+j]<<j for j in range(32)))
        return bytes(out)
def _huff(freq,L):
    # returns tree list (pairs) with root last, codes dict
    syms=[s for s in range(L) if freq[s]]
    if len(syms)==1: syms.append(0 if syms[0] else 1)
    h=[(freq[s],i,('l',s)) for i,s in enumerate(syms)]; heapq.heapify(h); c=len(h)
    nodes=[]
    while len(h)>1:
        a=heapq.heappop(h);b=heapq.heappop(h)
        nodes.append((a[2],b[2])); heapq.heappush(h,(a[0]+b[0],c,('n',len(nodes)-1))); c+=1
    tree=[];codes={}
    def ref(x): return x[1] if x[0]=='l' else L+x[1]
    for a,b in nodes: tree.append((ref(a),ref(b)))
    def walk(x,p):
        if x[0]=='l': codes[x[1]]=p
        else:
            a,b=nodes[x[1]]; walk(a,p+[0]); walk(b,p+[1])
    walk(h[0][2],[])
    return tree,codes
def enc(data,t):
    w=BW(); w.put(t,8)
    L=16 if t==1 else 256; vb=5 if t==1 else 9
    if t==1:
        assert len(data)%32==0
        px=[]
        for x in data: px+=[x&15,x>>4]
    else:
        assert len(data)%64==0; px=list(data)
    mtf=list(range(L)); idx=[]
    for x in px:
        v=mtf.index(x); mtf.pop(v); mtf.insert(0,x); idx.append(v)
    freq=[0]*L
    for v in idx: freq[v]+=1
    tree,codes=_huff(freq,L)
    w.put(len(tree)-1,8); w.put(len(px)//64,16)
    for a,b in tree: w.put(a,vb); w.put(b,vb)
    for v in idx:
        for bit in codes[v]: w.bl.append(bit)
    return w.get()
def enc2(data):
    w=BW(); w.put(2,8); w.put(len(data)//32,16); prev=0; pw=b'\0\0\0\0'
    for i,x in enumerate(data):
        if i>0 and x==prev: w.put(0,2)
        elif i>=4 and x==pw[i&3]: w.put(0,1);w.put(1,1);w.put(0,1)
        elif x>>4==x&15: w.put(0,1);w.put(1,1);w.put(1,1);w.put(x&15,4)
        else: w.put(1,1);w.put(x,8)
        prev=x
        if i&3==3: pw=data[i-3:i+1]
    return w.get()


def _pack(data, t):
    data = bytes(data)
    q = 64 if t == 3 else 32
    if len(data) % q:
        data += bytes(q - len(data) % q)
    return enc2(data) if t == 2 else enc(data, t)


def _exact(r, o):
    try:
        d, c = dec(r, o)
    except (ValueError, IndexError, struct.error):
        return None
    return (d, c) if _pack(d, r[o]) == r[o:o + c] else None


def gg_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    for o in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if r[o] not in (1, 2, 3) or (r[o] == 1 and r[o + 1] > 15):
            continue
        x = _exact(r, o)
        if x:
            out.append([o, len(x[0]), x[1], 'ggx', {'t': r[o]}])
    return out


def detect(rom, platform):
    return platform == 'gba' and _SIG in bytes(rom[:0x10000])


def scan_tables(rom, platform):
    return gg_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    try:
        d, c = dec(bytes(rom[e[0]:e[0] + 0x50000]), 0)
    except (ValueError, IndexError, struct.error):
        return None
    return d, max(c, e[2])


def pack(data, kind, meta):
    return _pack(data, (meta or {}).get('t', 1))


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {}
