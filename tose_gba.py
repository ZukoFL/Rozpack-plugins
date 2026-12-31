"""Плагін Rozpack. GBA: стиснення Tose з заголовком $70 (Harvest Moon: Friends of Mineral Town,
Final Fantasy I & II: Dawn of Souls, Final Fantasy IV Advance, Final Fantasy V Advance,
Dragon Quest Monsters: Caravan Heart).

Також Final Fantasy VI Advance (Square LZSS) — колишній ff6a.py.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import heapq

API = 1
NAME = 'GBA: Tose, стиснення $70 (Harvest Moon FoMT, Final Fantasy I & II / IV / V Advance, DQM Caravan Heart); Final Fantasy VI Advance'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'tose70': 'Tose: LZ + Хаффман + дельта-фільтри (заголовок $70)'}

# =====================================================================
#  Бібліотека стиснення Tose. Заголовок u32: $70 | розмір << 8, далі бітовий потік (u32, старші біти
#  першими). Перший байт потоку — режим: біти 0–2 — спосіб (1 — LZ з 4 класами відстаней, 2 — LZ із
#  7 класами, довгими копіями й рядами літералів, 3 — те саме по 2 байти, 4 — лише літерали,
#  інше — LZ із 2 класами, рядами літералів і повторами байта), біти 3–4 — літерали (1 — Хаффман по
#  півбайтах, 2 — Хаффман по байтах, інакше 8 біт як є), біти 5–7 — фільтр після розпакування
#  (1 — дельта півбайтів, 2 — дельта байтів, 3 — дельта u16, 4 — дельта байтів через один).
#  Класи відстаней задає сам потік (4 біти на клас), дерево Хаффмана — канонічне.
#  У Harvest Moon так стиснено майже всю графіку фонів, карти й палітри, у Final Fantasy — частину
#  графіки й даних (решта там — звичайний LZ77, його знаходить ядро).
#  При вставці плагін перебирає способи й літерали, підбирає класи відстаней і зберігає фільтр
#  оригіналу. Блок можна переносити — вказівники звичайні. Плагін вмикається за кодом розпаковувача.
# =====================================================================

# початок розпаковувача; байт зміщення виклику різниться між іграми (Dragon Quest Monsters: Caravan Heart — A6)
_SIG = _re.compile(_re.escape(bytes.fromhex('10c8240a10b4a046023988440022131c082400f0')) + b'.' + _re.escape(bytes.fromhex('f83c60')), _re.S)

# ---- розпакування ----
class BR:
    def __init__(s,r,o): s.r=r;s.o=o;s.buf=0;s.n=0
    def bits(s,k):
        x=0
        for _ in range(k):
            if s.n==0:
                if s.o+4>len(s.r): raise ValueError('eof')
                s.buf=struct.unpack_from('<I',s.r,s.o)[0];s.o+=4;s.n=32
            s.n-=1; x=(x<<1)|((s.buf>>s.n)&1)
        return x
def _tree(b,n):
    # canonical: lengths 1..2n
    codes={}
    code=0
    for L in range(1,2*n+1):
        cnt=b.bits(n)
        for _ in range(cnt):
            sym=b.bits(n)
            codes[(L,code)]=sym; code+=1
            if code>(1<<L): raise ValueError('tree')
        code<<=1
    return codes
def _huff(b,codes):
    c=0
    for L in range(1,33):
        c=(c<<1)|b.bits(1)
        v=codes.get((L,c))
        if v is not None: return v
    raise ValueError('code')
def _dtab(b,k):
    t=[];base=1
    for _ in range(k):
        nb=b.bits(4)+1; t.append((base,nb)); base+=1<<nb
    return t
def dec(r,o,maxout=0x40000):
    h=struct.unpack_from('<I',r,o)[0]
    if h&0xff!=0x70: raise ValueError('magic')
    size=h>>8
    if not 0<size<=maxout: raise ValueError('size')
    b=BR(r,o+4)
    mode=b.bits(8)
    lm=(mode>>3)&3; meth=mode&7; flt=mode>>5
    if lm==1:
        codes=_tree(b,4)
        def lit(): return _huff(b,codes)<<4|_huff(b,codes)
    elif lm==2:
        codes=_tree(b,8)
        def lit(): return _huff(b,codes)
    else:
        def lit(): return b.bits(8)
    out=bytearray()
    def copy(d,l):
        if d>len(out) or d<=0: raise ValueError('dist')
        for _ in range(l): out.append(out[-d])
    if meth==1:
        t=_dtab(b,4)
        while len(out)<size:
            if b.bits(1)==0: out.append(lit())
            else:
                i=b.bits(2);d=t[i][0]+b.bits(t[i][1]);copy(d,b.bits(4)+3)
    elif meth==2:
        t=_dtab(b,7)
        while len(out)<size:
            if b.bits(1)==0: out.append(lit()); continue
            i=b.bits(3)
            if i!=7:
                d=t[i][0]+b.bits(t[i][1]);copy(d,b.bits(4)+3);continue
            v=0
            while True:
                g=b.bits(4); v=v*8+(g>>1)
                if not g&1: break
            if b.bits(1):
                i=b.bits(3)
                if i>=7: raise ValueError('idx')
                d=t[i][0]+b.bits(t[i][1]); copy(d,v*16+b.bits(4)+3)
            else:
                for _ in range(v+1): out.append(lit())
    elif meth==3:
        t=_dtab(b,3)
        def lit2():
            a=lit(); c=lit(); out.append(a); out.append(c)
        while len(out)<size:
            if b.bits(1)==0: lit2(); continue
            i=b.bits(2)
            if i!=3:
                d=(t[i][0]+b.bits(t[i][1]))*2;copy(d,(b.bits(3)+2)*2);continue
            v=0
            while True:
                g=b.bits(3); v=v*4+(g>>1)
                if not g&1: break
            if b.bits(1):
                i=b.bits(2)
                if i>=3: raise ValueError('idx')
                d=(t[i][0]+b.bits(t[i][1]))*2; copy(d,(v*8+b.bits(3)+2)*2)
            else:
                for _ in range(v+1): lit2()
    elif meth==4:
        for _ in range(size): out.append(lit())
    else:
        if meth!=5 and meth!=0 and meth!=6 and meth!=7: pass
        t=_dtab(b,2)
        while len(out)<size:
            c=b.bits(2)
            if c<2: d=t[c][0]+b.bits(t[c][1]); copy(d,b.bits(6)+3)
            elif c==2:
                for _ in range(b.bits(6)+1): out.append(lit())
            else:
                n=b.bits(6)+1; x=b.bits(8); out.append(x)
                for _ in range(n): out.append(x)
    out=out[:size]
    clen=b.o-o
    # filters on halfwords
    if flt:
        if len(out)&1: out.append(0)
        if flt==1:
            acc=0
            for i in range(0,len(out),2):
                hw=out[i]|out[i+1]<<8
                n0,n1,n2,n3=hw&15,hw>>4&15,hw>>8&15,hw>>12
                a1=(n1+acc)&15;a0=(n0+a1)&15;a3=(n3+a0)&15;a2=(n2+a3)&15;acc=a2
                out[i]=a0|a1<<4; out[i+1]=a2|a3<<4
        elif flt==2:
            acc=0
            for i in range(len(out)): acc=(acc+out[i])&255; out[i]=acc
        elif flt==3:
            acc=0
            for i in range(0,len(out),2):
                acc=(acc+(out[i]|out[i+1]<<8))&0xffff; out[i]=acc&255; out[i+1]=acc>>8
        elif flt==4:
            a=[0,0]
            for i in range(len(out)): a[i&1]=(a[i&1]+out[i])&255; out[i]=a[i&1]
        out=out[:size]
    return bytes(out),clen,mode


# ---- пакування ----

class BW:
    def __init__(s): s.v=0; s.n=0; s.out=bytearray()
    def put(s,x,k):
        for i in range(k-1,-1,-1):
            s.v=(s.v<<1)|((x>>i)&1); s.n+=1
            if s.n==32: s.out+=struct.pack('<I',s.v); s.v=0; s.n=0
    def get(s):
        o=bytearray(s.out)
        if s.n: o+=struct.pack('<I',s.v<<(32-s.n))
        return bytes(o)

def _filter_fwd(data,flt):
    out=bytearray(data)
    if not flt: return bytes(out)
    odd=len(out)&1
    if odd: out.append(0)
    if flt==1:
        prev=0
        for i in range(0,len(out),2):
            a0=out[i]&15;a1=out[i]>>4;a2=out[i+1]&15;a3=out[i+1]>>4
            n1=(a1-prev)&15;n0=(a0-a1)&15;n3=(a3-a0)&15;n2=(a2-a3)&15;prev=a2
            out[i]=n0|n1<<4; out[i+1]=n2|n3<<4
    elif flt==2:
        prev=0
        for i in range(len(out)): x=out[i]; out[i]=(x-prev)&255; prev=x
    elif flt==3:
        prev=0
        for i in range(0,len(out),2):
            x=out[i]|out[i+1]<<8; y=(x-prev)&0xffff; prev=x; out[i]=y&255; out[i+1]=y>>8
    elif flt==4:
        p=[0,0]
        for i in range(len(out)): x=out[i]; out[i]=(x-p[i&1])&255; p[i&1]=x
    if odd: out=out[:-1]
    return bytes(out)

def _matches(d,unit,maxlen,chain=192):
    """→ list per unit-position of [(len_units, dist_units)] Pareto (dist ↑, len ↑)."""
    n=len(d)//unit
    res=[None]*n
    head={}
    for i in range(n):
        p=i*unit
        key=d[p:p+3*unit] if unit==1 else d[p:p+4]
        if len(key)<(3 if unit==1 else 4):
            res[i]=(); continue
        lst=head.get(key)
        c=[]
        if lst:
            best=0
            lim=min(maxlen,n-i)
            for j in reversed(lst[-chain:]):
                q=j*unit
                if best and d[q+best*unit:q+best*unit+unit]!=d[p+best*unit:p+best*unit+unit]: continue
                # longest match in units via doubling + binary search
                lo=0;hi=1
                while hi<=lim and d[q:q+hi*unit]==d[p:p+hi*unit]: lo=hi; hi*=2
                hi=min(hi,lim+1)
                while hi-lo>1:
                    m=(lo+hi)//2
                    if d[q:q+m*unit]==d[p:p+m*unit]: lo=m
                    else: hi=m
                if lo>best:
                    best=lo; c.append((lo,i-j))
                    if lo>=lim: break
            lst.append(i)
        else:
            head[key]=[i]
        res[i]=c
    return res

def _groups(v,b):
    g=1
    while v>=(1<<b): v>>=b; g+=1
    return g

def _cls(t,dist):
    for k,(base,nb) in enumerate(t):
        if base<=dist<base+(1<<nb): return k,nb
    return None

def _mktab(nbs):
    t=[];b=1
    for nb in nbs: t.append((b,nb)); b+=1<<nb
    return t

def _parse(meth,units,M,t,lc,raw):
    """DP. units: list of literal unit values (bytes or (a,b) pairs). returns ops list."""
    n=len(units)
    INF=1<<60
    cost=[INF]*(n+1); cost[n]=0; ch=[None]*n
    K=len(t)
    if meth in (2,3):
        pre=[0]*(n+1)
        for i in range(n):
            u=units[i]
            pre[i+1]=pre[i]+(lc[u[0]]+lc[u[1]] if meth==3 else lc[u])
        RB=2 if meth==3 else 3
        RH=1+(2 if meth==3 else 3)+1
    if meth==5:
        # prefix of literal costs for runs
        pre=[0]*(n+1)
        for i in range(n): pre[i+1]=pre[i]+lc[units[i]]
        run=[1]*(n+1)
        for i in range(n-2,-1,-1):
            if raw[i]==raw[i+1]: run[i]=run[i+1]+1
    for i in range(n-1,-1,-1):
        best=INF;how=None
        if meth==1:
            v=1+lc[units[i]]+cost[i+1]
            if v<best: best,how=v,('L',)
            for L,dist in M[i]:
                c=_cls(t,dist)
                if c is None: continue
                hb=1+2+c[1]+4
                for l in range(3,min(L,18)+1):
                    v=hb+cost[i+l]
                    if v<best: best,how=v,('M',l,dist)
        elif meth==2:
            v=1+lc[units[i]]+cost[i+1]
            if v<best: best,how=v,('L',)
            for k in range(2,min(64,n-i)+1):
                v=RH+(RB+1)*_groups(k-1,RB)+pre[i+k]-pre[i]+cost[i+k]
                if v<best: best,how=v,('R',k)
            for L,dist in M[i]:
                c=_cls(t,dist)
                if c is None or c[0]>=7: continue
                hb=1+3+c[1]+4
                for l in range(3,min(L,18)+1):
                    v=hb+cost[i+l]
                    if v<best: best,how=v,('M',l,dist)
                if L>18:
                    for l in (L,):
                        vv=(l-3)>>4
                        v=1+3+4*_groups(vv,3)+1+3+c[1]+4+cost[i+l]
                        if v<best: best,how=v,('M',l,dist)
        elif meth==3:
            a,b=units[i]
            v=1+lc[a]+lc[b]+cost[i+1]
            if v<best: best,how=v,('L',)
            for k in range(2,min(64,n-i)+1):
                v=RH+(RB+1)*_groups(k-1,RB)+pre[i+k]-pre[i]+cost[i+k]
                if v<best: best,how=v,('R',k)
            for L,dist in M[i]:
                c=_cls(t,dist)
                if c is None or c[0]>=3: continue
                hb=1+2+c[1]+3
                for l in range(2,min(L,9)+1):
                    v=hb+cost[i+l]
                    if v<best: best,how=v,('M',l,dist)
                if L>9:
                    vv=(L-2)>>3
                    v=1+2+3*_groups(vv,2)+1+2+c[1]+3+cost[i+L]
                    if v<best: best,how=v,('M',L,dist)
        elif meth==4:
            best,how=lc[units[i]]+cost[i+1],('L',)
        else:  # 5
            for k in range(1,min(64,n-i)+1):
                v=8+pre[i+k]-pre[i]+cost[i+k]
                if v<best: best,how=v,('R',k)
            r=min(run[i],65)
            if r>=2:
                for l in (r,):
                    v=16+cost[i+l]
                    if v<best: best,how=v,('E',l)
                if r>2:
                    v=16+cost[i+2]
            for L,dist in M[i]:
                c=_cls(t,dist)
                if c is None or c[0]>=2: continue
                hb=2+c[1]+6
                for l in range(3,min(L,66)+1):
                    v=hb+cost[i+l]
                    if v<best: best,how=v,('M',l,dist)
        cost[i]=best; ch[i]=how
    ops=[];i=0
    while i<n:
        h=ch[i]; ops.append((i,)+h)
        if h[0]=='L': i+=1
        elif h[0]=='R': i+=h[1]
        else: i+=h[1]
    return ops,cost[0]

def _hufflens(freq,limit):
    syms=[s for s in range(len(freq)) if freq[s]]
    if not syms: return {}
    if len(syms)==1: return {syms[0]:1}
    f=list(freq)
    while True:
        h=[(f[s],s,(s,)) for s in syms]; heapq.heapify(h); depth={s:0 for s in syms}; k=1000
        while len(h)>1:
            a=heapq.heappop(h);b=heapq.heappop(h)
            for s in a[2]+b[2]: depth[s]+=1
            heapq.heappush(h,(a[0]+b[0],k,a[2]+b[2])); k+=1
        if max(depth.values())<=limit: return depth
        f=[(x>>1)+1 if x else 0 for x in f]

def _tree_ok(lens,nbits):
    cnt={}
    for s,l in lens.items(): cnt[l]=cnt.get(l,0)+1
    return all(c<(1<<nbits) for c in cnt.values())

def _write_tree(w,lens,nbits):
    codes={};code=0
    for L in range(1,2*nbits+1):
        ss=sorted(s for s,l in lens.items() if l==L)
        w.put(len(ss),nbits)
        for s in ss:
            w.put(s,nbits); codes[s]=(code,L); code+=1
        code<<=1
    return codes

def _lit_options(lits):
    """→ list of (lm, bits_total, lens) candidates"""
    n=len(lits)
    opts=[(0,8*n,None)]
    if n:
        f=[0]*256
        for x in lits: f[x]+=1
        l8=_hufflens(f,16)
        if _tree_ok(l8,8):
            hdr=16*8+8*len(l8)
            opts.append((2,hdr+sum(f[s]*l for s,l in l8.items()),l8))
        f4=[0]*16
        for x in lits: f4[x>>4]+=1; f4[x&15]+=1
        l4=_hufflens(f4,8)
        if _tree_ok(l4,4):
            hdr=8*4+4*len(l4)
            opts.append((1,hdr+sum(f4[s]*l for s,l in l4.items()),l4))
    return opts

def _lc_from(lm,lens):
    if lm==2: return [lens.get(x,24) for x in range(256)]
    if lm==1: return [lens.get(x>>4,12)+lens.get(x&15,12) for x in range(256)]
    return [8]*256

def _opt_table(dists,K,maxnb=16):
    if not dists: return [1]*K
    D=max(dists)
    cnt=[0]*(D+2)
    for d in dists: cnt[d]+=1
    P=[0]*(D+3)
    for i in range(D+2): P[i+1]=P[i]+cnt[i]
    tot=P[D+2]
    memo={}
    PEN=24
    def f(k,base):
        if base>D: return 0,()
        if k==K: return PEN*(tot-P[base]),()
        key=(k,base)
        if key in memo: return memo[key]
        best=None
        for nb in range(1,maxnb+1):
            end=base+(1<<nb)
            c=nb*(P[min(end,D+2)]-P[base])
            r=f(k+1,end)
            v=(c+r[0],(nb,)+r[1])
            if best is None or v[0]<best[0]: best=v
            if end>D: break
        memo[key]=best
        return best
    nbs=list(f(0,1)[1])
    while len(nbs)<K: nbs.append(1)
    return nbs

_K={1:4,2:7,3:3,5:2}
_MAXL={1:18,2:4096,3:4096,5:66}

def _emit(meth,ops,units,t,lm,lens,size,flt,raw):
    w=BW()
    w.put(0x70|size<<8,32)
    w.put(meth|lm<<3|flt<<5,8)
    codes=None
    if lm in (1,2): codes=_write_tree(w,lens,4 if lm==1 else 8)
    def lit(x):
        if lm==0: w.put(x,8)
        elif lm==2: c,L=codes[x]; w.put(c,L)
        else:
            c,L=codes[x>>4]; w.put(c,L); c,L=codes[x&15]; w.put(c,L)
    if meth!=4:
        for base,nb in t: w.put(nb-1,4)
    for op in ops:
        i=op[0]
        if meth==4: lit(units[i]); continue
        if meth==1:
            if op[1]=='L': w.put(0,1); lit(units[i])
            else:
                k,nb=_cls(t,op[3]); w.put(1,1); w.put(k,2); w.put(op[3]-t[k][0],nb); w.put(op[2]-3,4)
        elif meth==2:
            if op[1]=='L': w.put(0,1); lit(units[i])
            elif op[1]=='R':
                w.put(1,1); w.put(7,3); _varint(w,op[2]-1,3); w.put(0,1)
                for j in range(i,i+op[2]): lit(units[j])
            else:
                l,dist=op[2],op[3]; k,nb=_cls(t,dist)
                w.put(1,1)
                if l<=18: w.put(k,3); w.put(dist-t[k][0],nb); w.put(l-3,4)
                else:
                    w.put(7,3); v=(l-3)>>4; _varint(w,v,3); w.put(1,1)
                    w.put(k,3); w.put(dist-t[k][0],nb); w.put((l-3)&15,4)
        elif meth==3:
            if op[1]=='L': w.put(0,1); lit(units[i][0]); lit(units[i][1])
            elif op[1]=='R':
                w.put(1,1); w.put(3,2); _varint(w,op[2]-1,2); w.put(0,1)
                for j in range(i,i+op[2]): lit(units[j][0]); lit(units[j][1])
            else:
                l,dist=op[2],op[3]; k,nb=_cls(t,dist)
                w.put(1,1)
                if l<=9: w.put(k,2); w.put(dist-t[k][0],nb); w.put(l-2,3)
                else:
                    w.put(3,2); v=(l-2)>>3; _varint(w,v,2); w.put(1,1)
                    w.put(k,2); w.put(dist-t[k][0],nb); w.put((l-2)&7,3)
        else:
            if op[1]=='R':
                w.put(2,2); w.put(op[2]-1,6)
                for j in range(i,i+op[2]): lit(units[j])
            elif op[1]=='E':
                w.put(3,2); w.put(op[2]-2,6); w.put(raw[i],8)
            else:
                l,dist=op[2],op[3]; k,nb=_cls(t,dist)
                w.put(k,2); w.put(dist-t[k][0],nb); w.put(l-3,6)
    return w.get()

def _varint(w,v,b):
    # groups of b data bits, MSB group first; each group = data<<1 | more
    gs=[]
    while True:
        gs.append(v&((1<<b)-1)); v>>=b
        if not v: break
    gs.reverse()
    for j,g in enumerate(gs):
        w.put(g<<1|(1 if j<len(gs)-1 else 0),b+1)

def _lits(meth,ops,units):
    lits=[]
    for op in ops:
        if op[1]=='L': lits+= list(units[op[0]]) if meth==3 else [units[op[0]]]
        elif op[1]=='R':
            for u in units[op[0]:op[0]+op[2]]: lits+= list(u) if meth==3 else [u]
    return lits

def encode(data,flt=0,methods=(1,2,3,4,5)):
    size=len(data)
    fd=_filter_fwd(data,flt)
    best=None
    Mb=None;Mh=None
    for meth in methods:
        if meth==3:
            if size&1: continue
            units=[(fd[i],fd[i+1]) for i in range(0,size,2)]
            if Mh is None: Mh=_matches(fd,2,4096)
            M=Mh
        else:
            units=list(fd)
            if meth!=4 and Mb is None: Mb=_matches(fd,1,4096)
            M=Mb
        if meth==4:
            ops=[(i,'L') for i in range(size)]; t=[]
            lits=list(fd)
        else:
            K=_K[meth]
            starts=[[min(16,3+12*k//max(1,K-1)) for k in range(K)],
                    [min(16,8+k) for k in range(K)],
                    [min(16,2+2*k) for k in range(K)]]
            cand=None
            for st in starts:
                t=_mktab(st); lc=[8]*256
                for it in range(3):
                    ops,cst=_parse(meth,units,M,t,lc,fd)
                    if it==2: break
                    dists=[op[3] for op in ops if op[1]=='M']
                    lits=_lits(meth,ops,units)
                    t=_mktab(_opt_table(dists,K))
                    o=min(_lit_options(lits),key=lambda x:x[1])
                    lc=_lc_from(o[0],o[2])
                if cand is None or cst<cand[0]: cand=(cst,ops,t)
            _,ops,t=cand
            lits=_lits(meth,ops,units)
        for lm,bits,lens in _lit_options(lits):
            # only the best two to save time
            pass
        o=min(_lit_options(lits),key=lambda x:x[1])
        blob=_emit(meth,ops,units,t,o[0],o[2],size,flt,fd)
        if best is None or len(blob)<len(best): best=blob
    return best


def t70_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    for o in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if r[o] != 0x70:
            continue
        try:
            d, c, m = dec(r, o)
        except (ValueError, IndexError, KeyError, struct.error):
            continue
        out.append([o, len(d), c, 'tose70', {'flt': m >> 5}])
    return out


def _tose_detect(rom, platform):
    return platform == 'gba' and _SIG.search(bytes(rom)) is not None


def _tose_scan_tables(rom, platform):
    return t70_scan(rom) if _tose_detect(rom, platform) else []


def _tose_scan_full(rom, platform, opt):
    return []


def _tose_unpack(rom, e):
    try:
        d, c, m = dec(bytes(rom[e[0]:e[0] + 0x60000]), 0)
    except (ValueError, IndexError, KeyError, struct.error):
        return None
    return d, max(c, e[2])


def _tose_pack(data, kind, meta):
    data = bytes(data)
    if not 0 < len(data) < 1 << 24:
        raise ValueError('Розмір блока має бути від 1 байта до 16 МБ.')
    return encode(data, (meta or {}).get('flt', 0))


def _tose_probe_block(rom, off, kind, max_size, strict):
    x = _tose_unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {}


# =====================================================================
#  Final Fantasy VI Advance — Square LZSS (колишній ff6a.py)
# =====================================================================
import bisect


# =====================================================================
#  Той самий LZSS, що в SNES-версії (2 байти розміру разом із ними, кільце 2 КБ із $7DE, прапорці від молодшого біта,
#  1 — байт як є, 0 — слово: позиція & $7FF, довжина (слово >> 11) + 3). Розпаковувач — $08137820 (шукаю за кодом).
#  Дані лежать як у SNES-ROM: банки C0–FF → $400000–$7FFFFF (80–BF → $000000–$3FFFFF), і вказують на них
#  ті самі таблиці 16-бітних зсувів і 3-байтових адрес. Таблиці шукаю так само, як для SNES: сусідні записи
#  мають відрізнятися рівно на розмір блоку. Ще — 32-бітні адреси в літералах коду перед викликом розпаковувача.
#  ROM уже 8 МБ і 3-байтові адреси далі не сягають, тож перенести блок можна лише в порожнє (FF) місце.
# =====================================================================
_FF6A_DEC = _re.compile(rb'\x03\x1c\x00\x20\x82\x46\x81\x46.\x4f\x1a\x78\x58\x78\x00\x02\x12\x18\x00\x92', _re.S)
_ABS = -0x800000                  # 3-байтова адреса SNES (банк ≥ $80) → зсув у ROM GBA


def _bl_sites(r, target):
    """Адреси інструкцій BL на target (Thumb)."""
    out = []
    h = array('H')
    h.frombytes(r[:len(r) & ~1])
    if sys.byteorder == 'big':
        h.byteswap()
    lim = min(len(h) - 1, 0x400000 // 2)
    for i in range(lim):
        a = h[i]
        if a & 0xF800 == 0xF000:
            b = h[i + 1]
            if b & 0xF800 == 0xF800:
                off = ((a & 0x7FF) << 12) | ((b & 0x7FF) << 1)
                if off & 0x400000:
                    off -= 0x800000
                if i * 2 + 4 + off == target:
                    out.append(i * 2)
    return out


def ff6a_decode(rom, off, max_out=0x10000):
    n = len(rom)
    if off < 0 or off + 3 > n:
        return None
    size = rom[off] | (rom[off + 1] << 8)
    if size < 3 or off + size > n:
        return None
    ring = bytearray(0x800)
    rp = 0x7DE
    out = bytearray()
    y = off + 2
    end = off + size
    while y < end:
        f = rom[y]
        y += 1
        for _ in range(8):
            if y >= end:
                break
            if f & 1:
                b = rom[y]
                y += 1
                out.append(b)
                ring[rp] = b
                rp = (rp + 1) & 0x7FF
            else:
                if y + 2 > end:
                    return None
                w = rom[y] | (rom[y + 1] << 8)
                y += 2
                sp = w & 0x7FF
                for _ in range((w >> 11) + 3):
                    b = ring[sp]
                    sp = (sp + 1) & 0x7FF
                    out.append(b)
                    ring[rp] = b
                    rp = (rp + 1) & 0x7FF
            f >>= 1
        if len(out) > max_out:
            return None
    return bytes(out), size


def ff6a_encode(data, pre=2048, ff5=False):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    Z = bytes(pre) + data           # кільце спершу заповнене нулями (у FF5 — лише позиції до 7DE)
    base = pre
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    heads = {}
    prev = {}
    dmax, depth = (2048, 1024) if ff5 else (2047, 1024)
    run = ends = None
    if ff5:
        LZ = len(Z)
        run = [1] * (LZ + 1)                    # довжина серії однакових байтів від позиції
        for q in range(LZ - 2, -1, -1):
            if Z[q] == Z[q + 1]:
                run[q] = run[q + 1] + 1
        ends = {}                               # (байт серії, байт після) → [(кінець, довжина)]
        q = 0
        while q < LZ:
            ln = run[q]
            ends.setdefault((Z[q], Z[q + ln] if q + ln < LZ else -1), []).append((q + ln, ln))
            q += ln
    for j in range(max(0, base - 2047), base):
        k = Z[j:j + 3]
        prev[j] = heads.get(k, -1)
        heads[k] = j
    for i in range(n):
        zi = base + i
        c0 = cost[i]
        if c0 + 9 < cost[i + 1]:
            cost[i + 1] = c0 + 9
            how[i + 1] = (0, 0)
        if i + 3 <= n:
            j = heads.get(Z[zi:zi + 3], -1)
            best = bj = steps = 0
            lim = min(34, n - i)
            while j >= 0 and zi - j <= dmax and steps < depth:
                m = 3
                while m < lim and Z[j + m] == Z[zi + m]:
                    m += 1
                if m > best:
                    best, bj = m, j
                    if m == lim:
                        break
                j = prev.get(j, -1)
                steps += 1
            if ff5 and best < lim and run[zi] >= 3:
                # усередині серії однакових байтів: шукаємо раніші серії, що закінчуються тим самим байтом
                rr = run[zi]
                key = (Z[zi], Z[zi + rr] if zi + rr < len(Z) else -1)
                for e_, ln in reversed(ends.get(key, ())):
                    if ln < rr:
                        continue
                    j = e_ - rr
                    if zi - j > dmax:
                        break
                    if j >= zi:
                        continue
                    m = 0
                    while m < lim and Z[j + m] == Z[zi + m]:
                        m += 1
                    if m > best:
                        best, bj = m, j
                        if m == lim:
                            break
            for L in range(3, best + 1):
                if c0 + 17 < cost[i + L]:
                    cost[i + L] = c0 + 17
                    how[i + L] = (L, bj)
        k = Z[zi:zi + 3]
        prev[zi] = heads.get(k, -1)
        heads[k] = zi
    toks = []
    i = n
    while i > 0:
        L, j = how[i]
        if L:
            toks.append((L, j))
            i -= L
        else:
            toks.append((0, data[i - 1]))
            i -= 1
    toks.reverse()
    out = bytearray(2)
    for g in range(0, len(toks), 8):
        f = 0
        body = bytearray()
        for b, (L, v) in enumerate(toks[g:g + 8]):
            if not L:
                f |= 1 << b
                body.append(v)
            else:
                sp = (0x7DE + v - base) & 0x7FF
                if ff5:                         # FF5: позиція = байт + 3 старші біти другого, довжина — 5 молодших
                    body += bytes((sp & 0xFF, (sp >> 8) << 5 | (L - 3)))
                else:
                    w = sp | ((L - 3) << 11)
                    body += bytes((w & 0xFF, w >> 8))
        out.append(f)
        out += body
    if len(out) > 0xFFFF:
        raise ValueError('Стиснені дані довші за 65535 байтів.')
    out[0], out[1] = len(out) & 0xFF, len(out) >> 8
    return bytes(out)


# =====================================================================
#  Final Fantasy V (SNES, розпаковувач C3/0002): LZSS, схоже на FF6 (кільце 2 КБ, запис з 7DE), але
#  посилання — 2 байти: позиція = перший байт + 3 старші біти другого × 256, довжина = 5 молодших біт
#  другого + 3; слово на початку — розмір РОЗПАКОВАНИХ даних. Кільце обнулене лише до 7DE.
#  Адреси: таблиці 16-бітних зсувів (LDA таблиця,X / CLC / ADC #таблиця / STA $04F0 … LDA #банк /
#  STA $04F2) і таблиці 16-бітних адрес, де банк збільшується, коли адреса зменшилась
#  (LDA таблиця,X / STA $04F0). Кількість записів — перший зсув / 2. Лише заміна на місці.
# =====================================================================
_FF5_SIG = _re.compile(rb'\xa2\xde\x07\x86(.)\xa6.\x8a\xa8\x9d\xff\xf7\xe8\xe8\xe4\1\xd0\xf7', _re.S)


def ff6a_scan(rom):
    """[(блок, [(позиція, ширина|'g', база)])] — таблиці зсувів/адрес (як у SNES-версії) і літерали коду ARM."""
    r0 = bytes(rom)
    m = _FF6A_DEC.search(r0, 0, 0x400000)
    if not m:
        return []
    dec = m.start() - 12                  # початок функції (PUSH) — за 12 байтів до знайденого шматка
    hdr = 0
    rom = r0
    n = len(rom)
    body = rom[hdr:]
    nb = len(body)
    W0 = array('H', body[:nb & ~1])
    W1 = array('H', body[1:1 + ((nb - 1) & ~1)])

    # довжина серії FF від кожної позиції: після вставки меншого блока Rozpack заповнює залишок FF,
    # тож «наступний блок» — перший байт після блока й заповнення
    ffr = array('I', bytes(4 * (nb + 1)))
    for m_ in _re.finditer(rb'\xff+', body):
        a_, b_ = m_.span()
        for q in range(a_, b_):
            ffr[q] = b_ - q

    def sz(p):
        if p < 0 or p >= nb - 1:
            return 0
        s_ = W1[p >> 1] if p & 1 else W0[p >> 1]
        return s_ + ffr[p + s_] if p + s_ <= nb else s_

    def sz0(p):
        if p < 0 or p >= nb - 1:
            return 0
        return W1[p >> 1] if p & 1 else W0[p >> 1]
    trip = {}
    for p in range(nb - 1):                 # ядро таблиці — три блоки точно впритул
        s1 = sz0(p)
        if 4 <= s1 < 0x4000:
            s2 = sz0(p + s1)
            if 4 <= s2 < 0x4000:
                s3 = sz0(p + s1 + s2)
                if 4 <= s3 < 0x4000:
                    trip.setdefault((s1, s2, s3), []).append(p)
    cache = {}

    def sane(o):
        if o not in cache:
            x = ff6a_decode(body, o) if 0 <= o < nb else None
            cache[o] = (len(x[0]), x[1]) if x and len(x[0]) >= 16 and x[1] <= len(x[0]) + len(x[0]) // 8 + 3 else None
        return cache[o]
    found = {}
    weak = {}
    for w in (2, 3):
        for ph in range(w):
            V = (W0 if ph == 0 else W1) if w == 2 else [int.from_bytes(body[t:t + 3], 'little') for t in range(ph, nb - 2, 3)]
            m = len(V)
            k = 0
            while k + 3 < m:
                c = trip.get((V[k + 1] - V[k], V[k + 2] - V[k + 1], V[k + 3] - V[k + 2]))
                if not c:
                    k += 1
                    continue
                best = None
                for p in c[:50]:
                    B = p - V[k]
                    i = k
                    while i > 0 and V[i] > V[i - 1] and V[i] - V[i - 1] == sz(B + V[i - 1]):
                        i -= 1
                    j = k + 3
                    while j + 1 < m and V[j + 1] > V[j] and V[j + 1] - V[j] == sz(B + V[j]):
                        j += 1
                    if best is None or j - i + 1 > best[0]:
                        best = (j - i + 1, B, i, j)
                cnt, B, i, j = best
                tp = ph + i * w

                def loose(x):          # запис поза ланцюжком (блок змінено чи перенесено): лише правдоподібний блок
                    t_ = B + V[x]
                    if not 0 <= t_ < nb or (w == 3 and B != _ABS and V[x] >= 0x400000):
                        return False
                    z_ = sane(t_)
                    return bool(z_) and not z_[0] & 15
                if cnt >= 5:
                    while i > 0 and (V[i - 1] == V[i] or loose(i - 1)):
                        i -= 1
                    while j + 1 < m and (V[j + 1] == V[j] or loose(j + 1)):
                        j += 1
                absol = w == 3 and B == _ABS
                strong = absol or cnt >= 8 or not B & 0xFFFF or 0 <= B - (tp + cnt * w) <= 16
                good = [x for x in range(i, j + 1) if sane(B + V[x])]
                if cnt >= 5 and strong and len(good) >= 0.8 * cnt:
                    if absol:          # абсолютні адреси: беремо й сусідні записи HiROM
                        while i > 0 and body[ph + (i - 1) * w + 2] >= 0x80:
                            i -= 1
                        while j + 1 < m and body[ph + (j + 1) * w + 2] >= 0x80:
                            j += 1
                        good = []
                        for x in range(i, j + 1):
                            if sane(B + V[x]):
                                if B + V[x] in found or not sane(B + V[x])[0] & 15:
                                    good.append(x)
                                else:          # довжина не кратна 16 — лише якщо прилягає до інших блоків
                                    weak.setdefault(B + V[x], []).append((hdr + ph + x * w, w, B))
                    wk = w
                    if w == 3 and not absol and all(V[x] < 0x10000 and (B + V[x]) >> 16 == B >> 16 for x in good):
                        wk = 23                # 3-байтові записи, але гра бере лише 16 біт і банк бази
                    for x in good:
                        found.setdefault(B + V[x], []).append((hdr + ph + x * w, wk, B))
                    k = j
                else:
                    k += 1
    for site in _bl_sites(body, dec):
        for q in range(site - 2, max(0, site - 24), -2):
            h = body[q] | body[q + 1] << 8
            if h & 0xFF00 == 0x4800:                       # LDR r0,[pc,#imm]
                lit = ((q + 4) & ~3) + (h & 0xFF) * 4
                if lit + 4 <= nb:
                    v = int.from_bytes(body[lit:lit + 4], 'little')
                    if 0x08000000 <= v < 0x08000000 + nb:
                        o = v - 0x08000000
                        x = sane(o)
                        if x:
                            found.setdefault(o, []).append((lit, 'g', 0))
                break
    def nxt(o):
        e_ = o + sane(o)[1]
        return e_ + (ffr[e_] if e_ < nb else 0)
    ends = {nxt(o) for o in found}
    for o, refs in weak.items():
        if o not in found and (o in ends or nxt(o) in found):
            found[o] = refs
    # перекриття: лишаємо блоки, що стоять у ланцюжку (кінець одного — початок іншого)
    blocks = sorted(found)
    ends = {nxt(o) for o in blocks}
    chained = {o for o in blocks if o in ends or nxt(o) in found}
    # найважчий набір блоків без перекриттів (вага — вказівники й прилягання до сусідів)
    iv = sorted((o + sane(o)[1], o) for o in blocks)
    ends_ = [e_ for e_, _o in iv]
    import bisect
    best = [0.0] * (len(iv) + 1)
    take = [False] * (len(iv) + 1)
    for q, (e_, o) in enumerate(iv, 1):
        wgt = 1 + len(found[o]) + (1 if o in chained else 0)
        k_ = bisect.bisect_right(ends_, o, 0, q - 1)
        if best[k_] + wgt > best[q - 1]:
            best[q] = best[k_] + wgt
            take[q] = True
        else:
            best[q] = best[q - 1]
    res = []
    q = len(iv)
    while q > 0:
        if take[q]:
            e_, o = iv[q - 1]
            res.append((o, e_, found[o]))
            q = bisect.bisect_right(ends_, o, 0, q - 1)
        else:
            q -= 1
    # вказівник усередині іншого стисненого блока (напр. у коді заставки, який гра спершу розпаковує) —
    # це не адреса в ROM, а байти стиснених даних: такий не чіпаємо
    spans = sorted((hdr + o, hdr + e) for o, e, _r in res)
    starts_ = [a_ for a_, _b in spans]

    def inside(p_):
        k_ = bisect.bisect_right(starts_, p_) - 1
        return k_ >= 0 and p_ < spans[k_][1]
    return sorted([hdr + o, sane(o)[0], sane(o)[1], 'ff6a', tuple(tuple(r) for r in refs if not inside(r[0]))]
                  for o, e, refs in res)


class FF6AFmt(Fmt):
    """Вказівники з таблиць і коду, знайдені під час сканування (у мета-даних блока)."""
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(r[0] for r in self._refs(e))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def _only_g(self, e):
        refs = self._refs(e)
        return bool(refs) and all(r[1] == 'g' for r in refs)

    def _range(self, dlg):
        if self._only_g(dlg.entry):            # лише 32-бітні адреси в коді — можна й у кінець ROM (до 32 МБ)
            return 0, 0x2000000
        lo, hi = 0, min(len(dlg.app.rom), 0x800000)
        for r in self._refs(dlg.entry):
            if r[1] in (2, 23):                # 16-бітний зсув від бази: блок має лежати в межах 64 КБ від неї
                lo, hi = max(lo, r[2]), min(hi, r[2] + 0x10000)
            elif r[1] == 3 and r[2] != _ABS:
                lo = max(lo, r[2])
        return lo, hi

    def free_target(self, dlg):
        lo, hi = self._range(dlg)
        rom = dlg.app.rom
        need = len(dlg.blob()) + 2
        i = rom.find(b'\xff' * need, lo, hi)
        if i < 0:
            return None
        i += 1                                  # байт FF перед блоком — щоб не злипся з кінцем попереднього
        return i

    def end_target(self, dlg):
        if self._only_g(dlg.entry):
            return (len(dlg.app.rom) + 3) & ~3
        return self.free_target(dlg)

    def rom_limit(self, dlg):
        if self._only_g(dlg.entry):
            return 0x2000000, '32 МБ'
        return 0x800000, '8 МБ (3-байтові адреси гри далі не сягають)'

    def _problem(self, dlg, tgt, n):
        e = dlg.entry
        if tgt == e[0]:
            return None
        lo, hi = self._range(dlg)
        if not lo <= tgt or tgt + n > hi:
            return 'Таблиця гри дозволяє перенести блок лише в межах %s–%s.' % (hx(lo), hx(hi - 1))
        if tgt < len(dlg.app.rom) and bytes(dlg.app.rom[tgt:tgt + n]) != b'\xff' * min(n, len(dlg.app.rom) - tgt):
            return 'Нове місце зайняте: потрібна ділянка, заповнена FF.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt, len(dlg.blob()))
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt, len(blob))
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.entry[2] and not self._refs(dlg.entry):
            return ('Не поміщається', 'Стиснені дані довші за оригінал, а вказівників на блок не знайдено.')
        return None

    def repoint(self, app, entry, target, ptrs):
        t = target
        done = 0
        for r in self._refs(entry):
            if r[0] not in ptrs:
                continue
            p, w, b = r
            if w == 'g':
                app.rom[p:p + 4] = (0x08000000 + t).to_bytes(4, 'little')
            elif w == 3:
                v = t - b
                app.rom[p:p + 3] = (v & 0xFFFFFF).to_bytes(3, 'little')
            else:
                if not 0 <= t - b < 0x10000:
                    continue
                app.rom[p:p + 2] = (t - b).to_bytes(2, 'little')
                if w == 23:
                    app.rom[p + 2] = 0
            done += 1
        return done

    def reprobe(self, app, e):
        r = ff6a_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'ff6a', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = ff6a_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'ff6a', entry[4] if len(entry) > 4 else None]] if r else []


def _ff6a_detect(rom, platform):
    return platform == 'gba' and bool(_FF6A_DEC.search(bytes(rom), 0, 0x400000))


def _lz77_extra(rom):
    """LZ77 BIOS із вказівником, розмір не кратний 32 (ресурси GBA-версії з власним заголовком) —
    стандартний фільтр сканування їх відкидає."""
    r = bytes(rom)
    a = array('I')
    a.frombytes(r[:len(r) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    for t in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + len(r) and not w & 3}):
        if t + 4 > len(r) or r[t] != 0x10:
            continue
        n = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
        if n % 32 == 0 or n < 32:
            continue
        b = bios_probe(r, t, 0x40000, strict=True)
        if b and b[2] == 'lz77':
            out.append([t, b[0], b[1], 'lz77', None])
    return out


def _ff6a_scan_tables(rom, platform):
    if platform != 'gba':
        return []
    res = ff6a_scan(rom)
    have = [(e[0], e[0] + e[2]) for e in res]
    for e in _lz77_extra(rom):
        if not any(a <= e[0] < b or e[0] <= a < e[0] + e[2] for a, b in have):
            res.append(e)
    return sorted(res, key=lambda e: e[0])


def _ff6a_scan_full(rom, platform, opt):
    return []


def _ff6a_unpack(rom, e):
    return ff6a_decode(rom, e[0])


def _ff6a_pack(data, kind, meta):
    return ff6a_encode(data)


def _ff6a_probe_block(rom, off, kind, max_size, strict):
    r = ff6a_decode(rom, off)
    return (len(r[0]), r[1]) if r else None


# ---- спільний вхід плагіна (Final Fantasy VI Advance додано сюди) ----
_FF6A_PLATFORMS = ('gba',)
_FF6A_KINDS = set({'ff6a': 'Square LZSS (FF6 Advance)'})

_FF6A_T_PLATFORMS = PLATFORMS
PLATFORMS = tuple(dict.fromkeys(tuple(PLATFORMS) + tuple(_FF6A_PLATFORMS)))

def detect(rom, platform):
    return (platform in _FF6A_T_PLATFORMS and _tose_detect(rom, platform)) or (platform in _FF6A_PLATFORMS and _ff6a_detect(rom, platform))


def scan_tables(rom, platform):
    out = []
    if platform in _FF6A_T_PLATFORMS and _tose_detect(rom, platform):
        r = _tose_scan_tables(rom, platform)
        out += r or []
    if platform in _FF6A_PLATFORMS and _ff6a_detect(rom, platform):
        r = _ff6a_scan_tables(rom, platform)
        out += r or []
    return out


def scan_full(rom, platform, opt):
    out = []
    if platform in _FF6A_T_PLATFORMS and _tose_detect(rom, platform):
        r = _tose_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    if platform in _FF6A_PLATFORMS and _ff6a_detect(rom, platform):
        r = _ff6a_scan_full(rom, platform, opt)
        if r is None:
            return None
        out += r or []
    return out


def unpack(rom, e):
    if entry_fmt(e) in _FF6A_KINDS:
        return _ff6a_unpack(rom, e)
    return _tose_unpack(rom, e)


def pack(data, kind, meta):
    if kind in _FF6A_KINDS:
        return _ff6a_pack(data, kind, meta)
    return _tose_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    if kind in _FF6A_KINDS:
        return _ff6a_probe_block(rom, off, kind, max_size, strict)
    return _tose_probe_block(rom, off, kind, max_size, strict)


FORMATS = dict(FORMATS, **{'ff6a': 'Square LZSS (FF6 Advance)'})
BEHAVIORS = dict(BEHAVIORS, **{'ff6a': FF6AFmt})
