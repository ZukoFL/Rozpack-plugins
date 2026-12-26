"""Плагін Rozpack. GBA: стиснення Tose з заголовком $70 (Harvest Moon: Friends of Mineral Town,
Final Fantasy I & II: Dawn of Souls, Final Fantasy IV Advance, Final Fantasy V Advance,
Dragon Quest Monsters: Caravan Heart).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import heapq

API = 1
NAME = 'GBA: Tose, стиснення $70 (Harvest Moon FoMT, Final Fantasy I & II / IV / V Advance, DQM Caravan Heart)'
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


def detect(rom, platform):
    return platform == 'gba' and _SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return t70_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    try:
        d, c, m = dec(bytes(rom[e[0]:e[0] + 0x60000]), 0)
    except (ValueError, IndexError, KeyError, struct.error):
        return None
    return d, max(c, e[2])


def pack(data, kind, meta):
    data = bytes(data)
    if not 0 < len(data) < 1 << 24:
        raise ValueError('Розмір блока має бути від 1 байта до 16 МБ.')
    return encode(data, (meta or {}).get('flt', 0))


def probe_block(rom, off, kind, max_size, strict):
    x = unpack(rom, [off, 0, 0, kind, None])
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {}
