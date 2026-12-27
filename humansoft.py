# -*- coding: utf-8 -*-
"""Плагін Rozpack. Humansoft: LZ із власними префіксними кодами (Lara Croft Tomb Raider: Legend, GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import heapq

API = 1
NAME = 'Humansoft (Tomb Raider: Legend, GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'hsft': 'Humansoft LZ + префіксні коди (Tomb Raider: Legend)'}


# =====================================================================
#  Потік: [k][розмір, k байтів][NL<<4 | ND][NL слів кодів довжин][ND слів кодів відстаней]
#  [бітовий потік, старший біт першим]. Слово коду: біти 15..12 — E (кількість додаткових
#  бітів), нижче — сам код із бітом-маркером зверху (довжина коду = позиція маркера, ≤ 11).
#  Розпаковувач (ARM у IWRAM) шукає перший код довжин, що збігся: E = 0 — далі 8 бітів
#  байта; інакше довжина копії = E бітів + 2^E, потім код відстані: відстань = E бітів +
#  2^E − 1. Таблиці в RAM гри вміщують не більше 12 кодів кожна (тому довжина ≤ 4095,
#  відстань ≤ 8190). Таблиці кодів у кожному ресурсі свої, тож стискач будує власні (Хаффман
#  до 11 бітів, оптимальний розбір) і часто виходить коротше за оригінал.
#  На ресурси вказують 32-бітові вказівники — їх переписуємо при перенесенні.
# =====================================================================
_HS_SIG = bytes.fromhex('0130d0e42342a0e10f3003e20150a0e30460a0e114729fe50080e0e30190d0e4')

def _hs_tab(r,q,n):
    T=[]
    for _ in range(n):
        w=r[q]|r[q+1]<<8; q+=2
        e=w>>12; c=w&0xfff
        L=11
        while L>0 and not (c>>L)&1: L-=1
        # L = marker position; if c==0 -> L=0 and marker absent (game: loop stops at 0 too)
        code=c&((1<<L)-1)
        T.append((e,L,code))
    return T,q
def hs_decode(r,p,maxn=0x100000):
    n0=len(r)
    try:
        h=r[p]
        k=h&15
        if not 1<=k<=4 or h>>4: return None
        size=int.from_bytes(r[p+1:p+1+k],'little')
        if not 0<size<=maxn: return None
        q=p+1+k
        nl,nd=r[q]>>4,r[q]&15; q+=1
        if not nl or not nd or nl>12 or nd>12: return None
        LT,q=_hs_tab(r,q,nl); DT,q=_hs_tab(r,q,nd)
        if not any(e==0 for e,_,_ in LT): return None
        for T in (LT,DT):
            cs=[(L,c) for e,L,c in T]
            if any(L==0 for L,c in cs) or len(set(cs))!=len(cs): return None
            for i,(L1,c1) in enumerate(cs):
                for j,(L2,c2) in enumerate(cs):
                    if i!=j and L1<=L2 and (c2>>(L2-L1))==c1: return None
            if sum(2.0**-L for L,c in cs)>1.0000001: return None
        acc=int.from_bytes(r[q:q+4],'big'); q+=4; cnt=-8   # cnt: game r7
        # simpler: bit buffer as big int with position
        bitpos=0; base=q-4
        def peek(nb):
            # nb<=32 bits starting at bitpos from base
            i=bitpos>>3; o=bitpos&7
            v=int.from_bytes(r[base+i:base+i+6].ljust(6,b'\0'),'big')
            return (v>>(48-o-nb))&((1<<nb)-1) if nb else 0
        out=bytearray(); rem=size
        while True:
            w=peek(32)
            for e,L,c in LT:
                if L==0 or (w>>(32-L))==c: break
            else: e,L,c=LT[-1]
            bitpos+=L
            if e==0:
                out.append(peek(8)); bitpos+=8; rem-=1
                if rem<=0: break
                continue
            ln=peek(e)+(1<<e); bitpos+=e
            w=peek(32)
            for e2,L2,c2 in DT:
                if L2==0 or (w>>(32-L2))==c2: break
            else: e2,L2,c2=DT[-1]
            bitpos+=L2
            d=peek(e2)+(1<<e2)-1; bitpos+=e2
            if d<1 or d>len(out): return None
            for _ in range(ln): out.append(out[-d])
            rem-=ln
            if rem<=0: break
            if base+(bitpos>>3)>n0: return None
        if base+(bitpos>>3)>n0+4: return None
        cons=(base-p)+((bitpos+7)>>3)
        if rem!=0: return None
        return bytes(out), cons
    except IndexError:
        return None


def _hufflens(freq, maxlen=11):
    syms=[s for s in freq if freq[s]>0]
    if len(syms)==1: return {syms[0]:1}
    f=dict(freq)
    while True:
        h=[(f[s],i,[s]) for i,s in enumerate(syms)]; heapq.heapify(h); L={s:0 for s in syms}; cnt=len(h)
        while len(h)>1:
            a=heapq.heappop(h); b=heapq.heappop(h)
            for s in a[2]+b[2]: L[s]+=1
            cnt+=1; heapq.heappush(h,(a[0]+b[0],cnt,a[2]+b[2]))
        if max(L.values())<=maxlen: return L
        for s in syms: f[s]=(f[s]>>1)+1
def _canon(L):
    out={}; code=0; prev=0
    for s in sorted(L,key=lambda s:(L[s],s)):
        code<<=(L[s]-prev); prev=L[s]; out[s]=code; code+=1
    return out
def _lcls(n): return n.bit_length()-1
def _dcls(d): return (d+1).bit_length()-1
def _parse(d, lcost, dcost, matches):
    n=len(d); INF=1<<60
    cost=[INF]*(n+1); cost[0]=0; back=[None]*(n+1)
    for i in range(n):
        c=cost[i]
        if c>=INF: continue
        x=c+lcost[0]+8
        if x<cost[i+1]: cost[i+1]=x; back[i+1]=(i,0,0)
        for ln,dist in matches[i]:
            dc=dcost.get(_dcls(dist))
            if dc is None: continue
            dc+=_dcls(dist)
            # try lengths from 2..ln (only class boundaries + max for speed)
            cands={ln}
            e=1
            while (1<<e)<=ln:
                cands.add(min(ln,(1<<(e+1))-1)); cands.add(1<<e); e+=1
            for L in cands:
                if L<2: continue
                lc=lcost.get(_lcls(L))
                if lc is None: continue
                y=c+lc+_lcls(L)+dc
                if y<cost[i+L]: cost[i+L]=y; back[i+L]=(i,L,dist)
    toks=[]; i=n
    while i>0:
        j,L,dist=back[i]; toks.append((L,dist) if L else (0,d[j])); i=j
    return toks[::-1]
def _matches(d, depth=16, maxlen=4095, win=8190):
    """Кандидати копій для кожної позиції: (довжина, відстань), довжини зростають.
    Усередині довгої копії її «хвіст» переноситься далі, а пошук стає неглибоким."""
    n=len(d); head={}; prev=[-1]*n; M=[[] for _ in range(n)]
    carry=None
    for i in range(n):
        k=d[i:i+2]
        lst=M[i]
        long_=carry is not None and carry[0]>32
        if i+2<=n:
            j=head.get(k,-1); best=1; t=0; dep=4 if long_ else depth
            while j>=0 and i-j<=win and t<dep:
                L=2; lim=min(maxlen,n-i)
                while L<lim and d[j+L]==d[i+L]: L+=1
                if L>best: best=L; lst.append((L,i-j))
                if L==lim: break
                j=prev[j]; t+=1
            if long_ and carry[0]-1>best:
                lst.append((carry[0]-1,carry[1]))
            carry=lst[-1] if lst else None
            prev[i]=head.get(k,-1); head[k]=i
    return M


def hs_encode(data):
    d=bytes(data); n=len(d)
    if not n: raise ValueError('Порожні дані')
    M=_matches(d)
    lcost={e:4 for e in range(12)}; lcost[0]=1
    dcost={e:5 for e in range(1,13)}
    best=None
    for it in range(6):
        toks=_parse(d,lcost,dcost,M)
        lf={}; df={}
        for L,x in toks:
            if L==0: lf[0]=lf.get(0,0)+1
            else:
                lf[_lcls(L)]=lf.get(_lcls(L),0)+1; df[_dcls(x)]=df.get(_dcls(x),0)+1
        if not df: df={1:1}
        if len(lf)==1: lf[1 if 0 in lf else 0]=1
        if len(df)==1: df[2 if 1 in df else 1]=1
        LL=_hufflens(lf); DL=_hufflens(df)
        out=_emit(n,toks,LL,DL)
        if best is None or len(out)<len(best): best=out
        # невикористаним класам — ціна трохи гірша за найдовший код (2 байти на запис таблиці)
        ml=max(LL.values())+2; md=max(DL.values())+2
        lcost={e:LL.get(e,ml) for e in range(12)}; dcost={e:DL.get(e,md) for e in range(1,13)}
    return best
def _emit(n,toks,LL,DL):
    LC=_canon(LL); DC=_canon(DL)
    k=2 if n<0x10000 else 4     # як в оригіналі: гра десь читає розмір словом, 3 байти ламають
    hdr=bytearray([k])+n.to_bytes(k,'little')+bytes([len(LL)<<4|len(DL)])
    for e in sorted(LL,key=lambda s:(LL[s],s)): hdr+=(e<<12|1<<LL[e]|LC[e]).to_bytes(2,'little')
    for e in sorted(DL,key=lambda s:(DL[s],s)): hdr+=(e<<12|1<<DL[e]|DC[e]).to_bytes(2,'little')
    bits=[]; acc=0; nb=0; out=bytearray()
    def put(v,c):
        nonlocal acc,nb
        acc=(acc<<c)|v; nb+=c
        while nb>=8: nb-=8; out.append((acc>>nb)&255)
        acc&=(1<<nb)-1
    for L,x in toks:
        if L==0: put(LC[0],LL[0]); put(x,8)
        else:
            e=_lcls(L); put(LC[e],LL[e]); put(L-(1<<e),e)
            e2=_dcls(x); put(DC[e2],DL[e2]); put(x-((1<<e2)-1),e2)
    if nb: out.append((acc<<(8-nb))&255)
    return bytes(hdr+out)


def hs_scan(rom):
    r = bytes(rom)
    if r.find(_HS_SIG) < 0:
        return []
    L = len(r)
    refs = {}
    for i, w in enumerate(struct.unpack('<%dI' % (L >> 2), r[:L & ~3])):
        if 0x08000000 <= w < 0x08000000 + L and not w & 3 and 1 <= r[w - 0x08000000] <= 4:
            refs.setdefault(w - 0x08000000, []).append(4 * i)
    out = []
    for o in sorted(refs):
        x = hs_decode(r, o)
        if x and x[1] <= len(x[0]) * 5 // 4 + 64:
            out.append([o, len(x[0]), min((x[1] + 3) & ~3, L - o), 'hsft', {'refs': refs[o]}])
    return out


class HSFmt(Fmt):
    """Ресурс Humansoft: перенесення — з переписуванням 32-бітових вказівників."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return hs_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt & 3:
            return ('Адреса має бути кратна 4.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Невдала адреса', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for q in (entry[4] or {}).get('refs', ()):
            if q in ptrs:
                struct.pack_into('<I', app.rom, q, 0x08000000 + target)
                n += 1
        return n

    def reprobe(self, app, e):
        m = e[4] or {}
        p = struct.unpack_from('<I', app.rom, m['refs'][0])[0] - 0x08000000
        x = hs_decode(bytes(app.rom), p)
        return [p, len(x[0]), (x[1] + 3) & ~3, 'hsft', dict(m)] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = hs_decode(bytes(app.rom), target)
        return [[target, len(x[0]), (x[1] + 3) & ~3, 'hsft', dict(entry[4] or {})]] if x else []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_HS_SIG) >= 0


def scan_tables(rom, platform):
    return hs_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return hs_decode(bytes(rom), e[0])


def pack(data, kind, meta):
    return hs_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = hs_decode(bytes(rom), off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'hsft': HSFmt}
