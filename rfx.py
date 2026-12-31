# -*- coding: utf-8 -*-
"""Плагін Rozpack. RFX Interactive (GBA): RAR 2.0 і RLE (Lady Sia).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'RFX Interactive (Lady Sia, GBA): RAR 2.0 і RLE'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'rfxr': 'RFX: RAR 2.0 (тайли, фони)', 'rfxl': 'RFX: RLE (кадри спрайтів)'}

# =====================================================================
#  Lady Sia. Ресурс RAR: [u32 розмір][u32 розмір потоку][потік RAR 2.0 без архіву — Huffman + LZ, як
#  Unpack20 у unrar: таблиці з дельтами довжин кодів, 4 останні відстані, «аудіо»-режим із передбаченням
#  до 4 каналів]; розпаковувач $0802E168. Ресурс RLE (кадри спрайтів, $08000248 → IWRAM):
#  [u32 розмір][байт режиму: молодші 4 біти k = 1…4 → маска $80/$C0/$E0/$F0, лічильник $7F/$3F/$1F/$0F;
#  маркер = режим & маска][байти: (b & маска) == маркер → (b & лічильник) = n, далі байт v: n = 0 — v один
#  раз, інакше v n+1 разів]. На ресурси вказують 32-бітні вказівники; блоки можна переносити.
# =====================================================================
_RX_LDecode=[0,1,2,3,4,5,6,7,8,10,12,14,16,20,24,28,32,40,48,56,64,80,96,112,128,160,192,224]
_RX_LBits=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5]
_RX_DDecode=[0,1,2,3,4,6,8,12,16,24,32,48,64,96,128,192,256,384,512,768,1024,1536,2048,3072,4096,6144,8192,12288,16384,24576,32768,49152,65536,98304,131072,196608,262144,327680,393216,458752,524288,589824,655360,720896,786432,851968,917504,983040]
_RX_DBits=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13,14,14,15,15,16,16,16,16,16,16,16,16,16,16,16,16,16,16]
_RX_SDDecode=[0,4,8,16,32,64,128,192]
_RX_SDBits=[2,2,3,4,5,6,6,6]
_RX_NC,_RX_DC,_RX_RC,_RX_BC,_RX_MC=298,48,28,19,257

class _RX_Bits:
    def __init__(s,r,o,end): s.r=r; s.o=o; s.pos=0; s.end=end
    def get(s):
        p=s.o+(s.pos>>3)
        if p>=s.end+4: raise ValueError('eof')
        b=s.r[p:p+3]+b'\0\0\0'
        v=(b[0]<<16)|(b[1]<<8)|b[2]
        return (v>>(8-(s.pos&7)))&0xffff
    def add(s,n): s.pos+=n

class _RX_Dec:
    def __init__(s,lens):
        n=len(lens); cnt=[0]*16
        for l in lens: cnt[l&15]+=1
        cnt[0]=0
        s.dl=[0]*16; s.dp=[0]*16; N=0
        for i in range(1,16):
            N=(N+cnt[i])<<1
            M=N<<(15-i)
            s.dl[i]=min(M,0xffff)
            s.dp[i]=s.dp[i-1]+cnt[i-1]
        tmp=s.dp[:]
        s.num=[0]*n
        for i,l in enumerate(lens):
            if l&15:
                s.num[tmp[l&15]]=i; tmp[l&15]+=1
        s.n=n
    def decode(s,bs):
        bf=bs.get()&0xfffe
        b=15
        for k in range(1,15):
            if bf<s.dl[k]: b=k; break
        bs.add(b)
        N=s.dp[b]+((bf-s.dl[b-1])>>(16-b))
        if N>=s.n: N=0
        return s.num[N]

class _RX_Audio:
    def __init__(s): s.K=[0]*5; s.D=[0]*4; s.last_delta=0; s.dif=[0]*11; s.bc=0; s.last_char=0

def _RX_unpack(r,o,limit_out=1<<20,stop=None):
    """resource at o: [u32 usize][u32 csize][stream]. -> (data, consumed_bytes_total)"""
    usize=int.from_bytes(r[o:o+4],'little'); csize=int.from_bytes(r[o+4:o+8],'little')
    if usize>limit_out: raise ValueError('size')
    bs=_RX_Bits(r,o+8,o+8+csize)
    out=bytearray()
    st={'old':[0]*256,'audio':False,'ch':1,'cur':0,'cd':0}
    oldd=[0,0,0,0]; odp=0; lastd=0; lastl=0
    AV=[_RX_Audio() for _ in range(4)]
    T={}
    def tables():
        bf=bs.get()
        st['audio']=bool(bf&0x8000)
        if not bf&0x4000: st['old']=[0]*(_RX_MC*4)
        if len(st['old'])<_RX_MC*4: st['old']+= [0]*(_RX_MC*4-len(st['old']))
        bs.add(2)
        if st['audio']:
            st['ch']=((bf>>12)&3)+1
            if st['cur']>=st['ch']: st['cur']=0
            bs.add(2); size=_RX_MC*st['ch']
        else: size=_RX_NC+_RX_DC+_RX_RC
        bl=[]
        for i in range(_RX_BC): bl.append(bs.get()>>12); bs.add(4)
        bd=_RX_Dec(bl)
        tab=[0]*size; i=0
        while i<size:
            n=bd.decode(bs)
            if n<16: tab[i]=(n+st['old'][i])&15; i+=1
            elif n==16:
                N=(bs.get()>>14)+3; bs.add(2)
                if i==0: raise ValueError('rep0')
                while N>0 and i<size: tab[i]=tab[i-1]; i+=1; N-=1
            else:
                if n==17: N=(bs.get()>>13)+3; bs.add(3)
                else: N=(bs.get()>>9)+11; bs.add(7)
                while N>0 and i<size: tab[i]=0; i+=1; N-=1
        if st['audio']:
            T['MD']=[_RX_Dec(tab[k*_RX_MC:(k+1)*_RX_MC]) for k in range(st['ch'])]
        else:
            T['LD']=_RX_Dec(tab[:_RX_NC]); T['DD']=_RX_Dec(tab[_RX_NC:_RX_NC+_RX_DC]); T['RD']=_RX_Dec(tab[_RX_NC+_RX_DC:])
        st['old'][:size]=tab
    def audio(delta):
        V=AV[st['cur']]
        V.bc+=1
        V.D[3]=V.D[2]; V.D[2]=V.D[1]; V.D[1]=V.last_delta-V.D[0]; V.D[0]=V.last_delta
        pch=8*V.last_char+V.K[0]*V.D[0]+V.K[1]*V.D[1]+V.K[2]*V.D[2]+V.K[3]*V.D[3]+V.K[4]*st['cd']
        pch=(pch>>3)&0xff
        ch=(pch-delta)&0xffffffff
        d=((delta&0xff)^0x80)-0x80; d<<=3
        cd=st['cd']; D=V.D
        terms=[d,d-D[0],d+D[0],d-D[1],d+D[1],d-D[2],d+D[2],d-D[3],d+D[3],d-cd,d+cd]
        for k in range(11): V.dif[k]=(V.dif[k]+abs(terms[k]))&0xffffffff
        ld=(((ch-V.last_char)&0xff)^0x80)-0x80
        st['cd']=V.last_delta=ld
        V.last_char=ch&0xffffffff
        if V.bc&0x1f==0:
            mn=V.dif[0]; nm=0; V.dif[0]=0
            for k in range(1,11):
                if V.dif[k]<mn: mn=V.dif[k]; nm=k
                V.dif[k]=0
            if nm:
                j=(nm-1)//2
                if nm&1:
                    if V.K[j]>=-16: V.K[j]-=1
                else:
                    if V.K[j]<16: V.K[j]+=1
        return ch&0xff
    tables()
    dest=usize-1
    def copy(L,dist):
        nonlocal lastd,lastl,odp,dest
        oldd[odp&3]=dist; odp+=1; lastd=dist; lastl=L; dest-=L
        if dist>len(out): raise ValueError('dist')
        for _ in range(L): out.append(out[-dist])
    while dest>=0:
        if stop is not None and len(out)>=stop: break
        if st['audio']:
            n=T['MD'][st['cur']].decode(bs)
            if n==256: tables(); continue
            out.append(audio(n)); st['cur']+=1
            if st['cur']==st['ch']: st['cur']=0
            dest-=1; continue
        n=T['LD'].decode(bs)
        if n<256: out.append(n); dest-=1; continue
        if n>269:
            n-=270; L=_RX_LDecode[n]+3
            b=_RX_LBits[n]
            if b: L+=bs.get()>>(16-b); bs.add(b)
            dn=T['DD'].decode(bs); dist=_RX_DDecode[dn]+1; b=_RX_DBits[dn]
            if b: dist+=bs.get()>>(16-b); bs.add(b)
            if dist>=0x2000:
                L+=1
                if dist>=0x40000: L+=1
            copy(L,dist); continue
        if n==269: tables(); continue
        if n==256: copy(lastl,lastd); continue
        if n<261:
            dist=oldd[(odp-(n-256))&3]
            ln=T['RD'].decode(bs); L=_RX_LDecode[ln]+2; b=_RX_LBits[ln]
            if b: L+=bs.get()>>(16-b); bs.add(b)
            if dist>=0x101:
                L+=1
                if dist>=0x2000:
                    L+=1
                    if dist>=0x40000: L+=1
            copy(L,dist); continue
        n-=261; dist=_RX_SDDecode[n]+1; b=_RX_SDBits[n]
        if b: dist+=bs.get()>>(16-b); bs.add(b)
        copy(2,dist)
    return bytes(out[:usize]), usize, csize, (bs.pos+7)>>3

_RX_RLE_TAB={1:(0x80,0x7f),2:(0xc0,0x3f),3:(0xe0,0x1f),4:(0xf0,0x0f)}
def _RX_rle_unpack(r,o):
    size=int.from_bytes(r[o:o+4],'little'); mode=r[o+4]; k=mode&15
    if k not in _RX_RLE_TAB: return None
    mask,cm=_RX_RLE_TAB[k]; mk=mode&mask
    q=o+5; out=bytearray(); left=size
    while left>0:
        b=r[q]; q+=1
        if b&mask==mk:
            n=b&cm; v=r[q]; q+=1
            if n:
                left-=n; out+=bytes([v])*n
            out.append(v); left-=1
        else:
            out.append(b); left-=1
    return bytes(out), q-o, left

def _rx_huff_lens(freq, maxlen=15):
    import heapq
    n=len(freq); syms=[i for i in range(n) if freq[i]>0]
    lens=[0]*n
    if not syms: return lens
    if len(syms)==1: lens[syms[0]]=1; return lens
    # package-merge would be ideal; use heap + length limiting
    h=[(freq[s],i,[s]) for i,s in enumerate(syms)]; heapq.heapify(h); cnt=len(h)
    depth={s:0 for s in syms}
    while len(h)>1:
        a=heapq.heappop(h); b=heapq.heappop(h)
        for s in a[2]+b[2]: depth[s]+=1
        heapq.heappush(h,(a[0]+b[0],cnt,a[2]+b[2])); cnt+=1
    for s in syms: lens[s]=depth[s]
    # limit
    while max(lens)>maxlen:
        # simple heuristic: clamp and fix kraft
        for s in syms:
            if lens[s]>maxlen: lens[s]=maxlen
        while sum(2.0**-lens[s] for s in syms)>1.0+1e-12:
            # lengthen the shortest code that is < maxlen with smallest freq
            c=[s for s in syms if lens[s]<maxlen]
            s=min(c,key=lambda s:(freq[s],-lens[s])); lens[s]+=1
    return lens

def _rx_codes(lens):
    # canonical as in RAR decoder: by length, then symbol order
    code=0; codes={}
    for L in range(1,16):
        for s,l in enumerate(lens):
            if l==L: codes[s]=(code,L); code+=1
        code<<=1
    return codes

class _RX_BW:
    def __init__(s): s.v=0; s.n=0
    def put(s,val,k):
        if k: s.v=(s.v<<k)|(val&((1<<k)-1)); s.n+=k
    def bytes(s):
        k=(-s.n)%8; v=s.v<<k; return v.to_bytes((s.n+k)//8,'big') if s.n else b''

def _rx_slot(table,bits,val):
    for i in range(len(table)-1,-1,-1):
        if table[i]<=val and val-table[i] < (1<<bits[i]): return i
    return None

def _rx_parse(data):
    n=len(data); toks=[]; heads={}; i=0
    MAXL=258
    def best(i):
        if i+3>n: return 0,0
        key=data[i:i+3]; bl=0; bd=0
        cands=heads.get(key)
        if cands:
            for j in reversed(cands[-64:]):
                d=i-j
                L=3
                while i+L<n and L<MAXL and data[i+L]==data[j+L]: L+=1
                eff=L-(1 if d>=0x2000 else 0)-(1 if d>=0x40000 else 0)
                if eff>bl: bl,bd=eff,d
                if L==MAXL: break
        return bl,bd
    def ins(i):
        if i+3<=n: heads.setdefault(data[i:i+3],[]).append(i)
    while i<n:
        L,d=best(i)
        if L>=3:
            L2,d2=best(i+1) if i+1<n else (0,0)
            if L2>L+1:
                toks.append(('l',data[i])); ins(i); i+=1; continue
            # real length includes bonus
            real=L+(1 if d>=0x2000 else 0)+(1 if d>=0x40000 else 0)
            toks.append(('m',real,d))
            for k in range(i,i+real): ins(k)
            i+=real; continue
        # short match len 2 within 256
        if i+2<=n:
            sd=0
            for d in range(1,min(i,256)+1):
                if data[i-d]==data[i] and data[i-d+1]==data[i+1]: sd=d; break
            if sd:
                toks.append(('s',sd)); ins(i); ins(i+1); i+=2; continue
        toks.append(('l',data[i])); ins(i); i+=1
    return toks

def _RX_pack_rar(data):
    toks=_rx_parse(data)
    LD=[0]*_RX_NC; DD=[0]*_RX_DC; RD=[0]*_RX_RC
    enc=[]
    for t in toks:
        if t[0]=='l': LD[t[1]]+=1; enc.append(('L',t[1]))
        elif t[0]=='s':
            d=t[1]-1; n=_rx_slot(_RX_SDDecode,_RX_SDBits,d); LD[261+n]+=1; enc.append(('S',n,d-_RX_SDDecode[n]))
        else:
            real,dist=t[1],t[2]
            L=real-(1 if dist>=0x2000 else 0)-(1 if dist>=0x40000 else 0)-3
            ln=_rx_slot(_RX_LDecode,_RX_LBits,L); dn=_rx_slot(_RX_DDecode,_RX_DBits,dist-1)
            LD[270+ln]+=1; DD[dn]+=1; enc.append(('M',ln,L-_RX_LDecode[ln],dn,dist-1-_RX_DDecode[dn]))
    ll=_rx_huff_lens(LD); dl=_rx_huff_lens(DD); rl=_rx_huff_lens(RD)
    table=ll+dl+rl
    # table RLE into BD symbols
    bsyms=[]; i=0; T=len(table)
    while i<T:
        v=table[i]
        if v==0:
            j=i
            while j<T and table[j]==0 and j-i<138: j+=1
            run=j-i
            if run>=11: bsyms.append((18,run-11,7)); i=j; continue
            if run>=3: bsyms.append((17,run-3,3)); i=j; continue
        if i>0 and table[i-1]==v:
            j=i
            while j<T and table[j]==v and j-i<6: j+=1
            run=j-i
            if run>=3: bsyms.append((16,run-3,2)); i=j; continue
        bsyms.append((v,0,0)); i+=1
    bf=[0]*_RX_BC
    for s,_,_ in bsyms: bf[s]+=1
    bl=_rx_huff_lens(bf)
    bc=_rx_codes(bl); lc=_rx_codes(ll); dc=_rx_codes(dl)
    w=_RX_BW(); w.put(0,2)
    for x in bl: w.put(x,4)
    for s,ev,eb in bsyms:
        c,L=bc[s]; w.put(c,L); w.put(ev,eb)
    for t in enc:
        if t[0]=='L': c,L=lc[t[1]]; w.put(c,L)
        elif t[0]=='S':
            c,L=lc[261+t[1]]; w.put(c,L); w.put(t[2],_RX_SDBits[t[1]])
        else:
            _,ln,le,dn,de=t
            c,L=lc[270+ln]; w.put(c,L); w.put(le,_RX_LBits[ln])
            c,L=dc[dn]; w.put(c,L); w.put(de,_RX_DBits[dn])
    s=w.bytes()
    return len(data).to_bytes(4,'little')+len(s).to_bytes(4,'little')+s

def _rx_parse2(data):
    n=len(data); toks=[]; heads={}; i=0; hist=[]
    MAXL=258
    def ins(k):
        if k+3<=n: heads.setdefault(data[k:k+3],[]).append(k)
    def mlen(i,d,mx):
        L=0
        while i+L<n and L<mx and data[i+L]==data[i+L-d]: L+=1
        return L
    def bonus_n(d): return (1 if d>=0x2000 else 0)+(1 if d>=0x40000 else 0)
    def bonus_r(d): return (1 if d>=0x101 else 0)+(1 if d>=0x2000 else 0)+(1 if d>=0x40000 else 0)
    def cands(i):
        out=[]
        key=data[i:i+3]
        if i+3<=n and key in heads:
            bl=0;bd=0
            for j in reversed(heads[key][-96:]):
                d=i-j; L=mlen(i,d,MAXL+2)
                if L-bonus_n(d)>bl-bonus_n(bd) if bd else L>bl: bl,bd=L,d
                if L>=MAXL: break
            if bd:
                b=bonus_n(bd); L=min(bl,255+3+b)
                if L-b>=3:
                    dn=_rx_slot(_RX_DDecode,_RX_DBits,bd-1)
                    out.append((L*9-(9+_RX_DBits[dn]+_RX_LBits[_rx_slot(_RX_LDecode,_RX_LBits,L-b-3)]),'m',L,bd))
        for k in range(1,min(4,len(hist))+1):
            d=hist[-k]
            if d>i: continue
            b=bonus_r(d); L=min(mlen(i,d,255+2+b),255+2+b)
            if L-b>=2:
                out.append((L*9-(7+_RX_LBits[_rx_slot(_RX_LDecode,_RX_LBits,L-b-2)]),'r',L,k))
        if i+2<=n:
            for d in range(1,min(i,256)+1):
                if data[i-d]==data[i] and data[i-d+1]==data[i+1]:
                    out.append((18-(9+_RX_SDBits[_rx_slot(_RX_SDDecode,_RX_SDBits,d-1)]),'s',2,d)); break
        return out
    while i<n:
        c=cands(i)
        lit=(0,'l')
        bestc=max(c) if c else None
        if bestc and bestc[0]>0:
            # lazy: look one ahead
            c2=cands(i+1) if i+1<n else []
            b2=max(c2) if c2 else None
            if b2 and b2[0]>bestc[0]+9:
                toks.append(('l',data[i])); ins(i); i+=1; continue
            sc,t,L,x=bestc
            if t=='m': toks.append(('m',L,x)); d=x
            elif t=='r': d=hist[-x]; toks.append(('r',L,x,d))
            else: toks.append(('s',x)); d=x
            hist.append(d)
            for k in range(i,i+L): ins(k)
            i+=L; continue
        toks.append(('l',data[i])); ins(i); i+=1
    return toks

def _RX_pack_rar2(data):
    toks=_rx_parse2(data)
    LD=[0]*_RX_NC; DD=[0]*_RX_DC; RD=[0]*_RX_RC
    enc=[]
    for t in toks:
        if t[0]=='l': LD[t[1]]+=1; enc.append(('L',t[1]))
        elif t[0]=='s':
            d=t[1]-1; n=_rx_slot(_RX_SDDecode,_RX_SDBits,d); LD[261+n]+=1; enc.append(('S',n,d-_RX_SDDecode[n]))
        elif t[0]=='r':
            _,real,k,dist=t
            b=(1 if dist>=0x101 else 0)+(1 if dist>=0x2000 else 0)+(1 if dist>=0x40000 else 0)
            L=real-b-2; ln=_rx_slot(_RX_LDecode,_RX_LBits,L)
            LD[256+k]+=1; RD[ln]+=1; enc.append(('R',k,ln,L-_RX_LDecode[ln]))
        else:
            real,dist=t[1],t[2]
            L=real-(1 if dist>=0x2000 else 0)-(1 if dist>=0x40000 else 0)-3
            ln=_rx_slot(_RX_LDecode,_RX_LBits,L); dn=_rx_slot(_RX_DDecode,_RX_DBits,dist-1)
            LD[270+ln]+=1; DD[dn]+=1; enc.append(('M',ln,L-_RX_LDecode[ln],dn,dist-1-_RX_DDecode[dn]))
    return _rx_emit(len(data),LD,DD,RD,enc)

def _rx_emit(usize,LD,DD,RD,enc):
    ll=_rx_huff_lens(LD); dl=_rx_huff_lens(DD); rl=_rx_huff_lens(RD)
    table=ll+dl+rl
    bsyms=[]; i=0; T=len(table)
    while i<T:
        v=table[i]
        if v==0:
            j=i
            while j<T and table[j]==0 and j-i<138: j+=1
            run=j-i
            if run>=11: bsyms.append((18,run-11,7)); i=j; continue
            if run>=3: bsyms.append((17,run-3,3)); i=j; continue
        if i>0 and table[i-1]==v:
            j=i
            while j<T and table[j]==v and j-i<6: j+=1
            run=j-i
            if run>=3: bsyms.append((16,run-3,2)); i=j; continue
        bsyms.append((v,0,0)); i+=1
    bf=[0]*_RX_BC
    for s,_,_ in bsyms: bf[s]+=1
    bl=_rx_huff_lens(bf)
    bc=_rx_codes(bl); lc=_rx_codes(ll); dc=_rx_codes(dl); rc=_rx_codes(rl)
    w=_RX_BW(); w.put(0,2)
    for x in bl: w.put(x,4)
    for s,ev,eb in bsyms:
        c,L=bc[s]; w.put(c,L); w.put(ev,eb)
    for t in enc:
        if t[0]=='L': c,L=lc[t[1]]; w.put(c,L)
        elif t[0]=='S':
            c,L=lc[261+t[1]]; w.put(c,L); w.put(t[2],_RX_SDBits[t[1]])
        elif t[0]=='R':
            _,k,ln,le=t
            c,L=lc[256+k]; w.put(c,L); c,L=rc[ln]; w.put(c,L); w.put(le,_RX_LBits[ln])
        else:
            _,ln,le,dn,de=t
            c,L=lc[270+ln]; w.put(c,L); w.put(le,_RX_LBits[ln])
            c,L=dc[dn]; w.put(c,L); w.put(de,_RX_DBits[dn])
    s=w.bytes()
    return usize.to_bytes(4,'little')+len(s).to_bytes(4,'little')+s


def _rx_rle_pack(data):
    best=None
    n=len(data)
    for k,(mask,cm) in _RX_RLE_TAB.items():
        for mk in range(0,256,mask&-mask):
            mk&=mask
            out=bytearray(n.to_bytes(4,'little')); out.append(mk|k)
            i=0
            while i<n:
                v=data[i]; j=i
                while j<n and data[j]==v and j-i<cm+1: j+=1
                run=j-i
                if run>=2 or (v&mask)==mk:
                    if run==1: out+=bytes([mk,v])
                    else: out+=bytes([mk|(run-1),v])
                    i=j
                else:
                    out.append(v); i+=1
            if best is None or len(out)<len(best): best=bytes(out)
    return best

def _rx_cost_tab(lens, default):
    return [l if l else default for l in lens]

def _rx_dp_parse(data, LDl, DDl, RDl):
    """Розбір з динамічним програмуванням за довжинами кодів (без повторних відстаней), далі заміна на повторні."""
    n=len(data); INF=1<<60
    lc=_rx_cost_tab(LDl,12); dc=_rx_cost_tab(DDl,10)
    cost=[INF]*(n+1); back=[None]*(n+1); cost[0]=0
    heads={}
    MAXL=258
    for i in range(n):
        c0=cost[i]
        if c0<INF:
            # literal
            c=c0+lc[data[i]]
            if c<cost[i+1]: cost[i+1]=c; back[i+1]=('l',)
            # short match
            if i+2<=n:
                for d in range(1,min(i,256)+1):
                    if data[i-d]==data[i] and data[i-d+1]==data[i+1]:
                        sn=_rx_slot(_RX_SDDecode,_RX_SDBits,d-1)
                        c=c0+lc[261+sn]+_RX_SDBits[sn]
                        if c<cost[i+2]: cost[i+2]=c; back[i+2]=('s',d)
                        break
            # normal matches: best per distance bucket
            if i+3<=n:
                key=data[i:i+3]; seenL=0
                tried=0
                for j in reversed(heads.get(key,())[-32:]):
                    d=i-j
                    L=3
                    while i+L<n and L<MAXL+2 and data[i+L]==data[j+L]: L+=1
                    tried+=1
                    if L<=seenL:
                        if seenL>=32 and tried>4: break
                        continue
                    b=(1 if d>=0x2000 else 0)+(1 if d>=0x40000 else 0)
                    dn=_rx_slot(_RX_DDecode,_RX_DBits,d-1)
                    dcost=dc[dn]+_RX_DBits[dn]
                    lo=max(3+b,seenL+1)
                    for LL in sorted(set([L]+[x+3+b for x in _RX_LDecode if lo<=x+3+b<=L])):
                        if LL<lo or LL-b-3>255: continue
                        ln=_rx_slot(_RX_LDecode,_RX_LBits,LL-b-3)
                        c=c0+lc[270+ln]+_RX_LBits[ln]+dcost
                        if c<cost[i+LL]: cost[i+LL]=c; back[i+LL]=('m',LL,d)
                    seenL=L
                    if L>=MAXL: break
        if i+3<=n: heads.setdefault(data[i:i+3],[]).append(i)
    toks=[]; j=n
    while j>0:
        b=back[j]
        if b[0]=='l': toks.append(('l',data[j-1])); j-=1
        elif b[0]=='s': toks.append(('s',b[1])); j-=2
        else: toks.append(('m',b[1],b[2])); j-=b[1]
    toks.reverse()
    # повторні відстані
    hist=[]; out=[]
    for t in toks:
        if t[0]=='l': out.append(t); continue
        d=t[1] if t[0]=='s' else t[2]
        L=2 if t[0]=='s' else t[1]
        done=False
        for k in range(1,min(4,len(hist))+1):
            if hist[-k]==d:
                b=(1 if d>=0x101 else 0)+(1 if d>=0x2000 else 0)+(1 if d>=0x40000 else 0)
                if 0<=L-b-2<=255:
                    out.append(('r',L,k,d)); done=True
                break
        if not done: out.append(t)
        hist.append(d)
    return out

def _RX_pack_dp(data):
    toks=_rx_parse2(data)
    for it in range(2):
        LD=[0]*_RX_NC; DD=[0]*_RX_DC; RD=[0]*_RX_RC
        for t in toks:
            if t[0]=='l': LD[t[1]]+=1
            elif t[0]=='s': LD[261+_rx_slot(_RX_SDDecode,_RX_SDBits,t[1]-1)]+=1
            elif t[0]=='r':
                d=t[3]; b=(1 if d>=0x101 else 0)+(1 if d>=0x2000 else 0)+(1 if d>=0x40000 else 0)
                LD[256+t[2]]+=1; RD[_rx_slot(_RX_LDecode,_RX_LBits,t[1]-b-2)]+=1
            else:
                d=t[2]; b=(1 if d>=0x2000 else 0)+(1 if d>=0x40000 else 0)
                LD[270+_rx_slot(_RX_LDecode,_RX_LBits,t[1]-b-3)]+=1; DD[_rx_slot(_RX_DDecode,_RX_DBits,d-1)]+=1
        toks=_rx_dp_parse(data,_rx_huff_lens(LD),_rx_huff_lens(DD),_rx_huff_lens(RD))
    return _rx_encode_toks(len(data),toks)

def _rx_encode_toks(usize,toks):
    LD=[0]*_RX_NC; DD=[0]*_RX_DC; RD=[0]*_RX_RC; enc=[]
    for t in toks:
        if t[0]=='l': LD[t[1]]+=1; enc.append(('L',t[1]))
        elif t[0]=='s':
            d=t[1]-1; n=_rx_slot(_RX_SDDecode,_RX_SDBits,d); LD[261+n]+=1; enc.append(('S',n,d-_RX_SDDecode[n]))
        elif t[0]=='r':
            _,real,k,dist=t
            b=(1 if dist>=0x101 else 0)+(1 if dist>=0x2000 else 0)+(1 if dist>=0x40000 else 0)
            L=real-b-2; ln=_rx_slot(_RX_LDecode,_RX_LBits,L)
            LD[256+k]+=1; RD[ln]+=1; enc.append(('R',k,ln,L-_RX_LDecode[ln]))
        else:
            real,dist=t[1],t[2]
            L=real-(1 if dist>=0x2000 else 0)-(1 if dist>=0x40000 else 0)-3
            ln=_rx_slot(_RX_LDecode,_RX_LBits,L); dn=_rx_slot(_RX_DDecode,_RX_DBits,dist-1)
            LD[270+ln]+=1; DD[dn]+=1; enc.append(('M',ln,L-_RX_LDecode[ln],dn,dist-1-_RX_DDecode[dn]))
    return _rx_emit(usize,LD,DD,RD,enc)


_RX_SIG1 = bytes.fromhex('f0b521490a685c214a4320495618716d01317165f5693562b469f461776a7369')
_RX_SIG2 = bytes.fromhex('0100d3e4071000e0020051e10600001a061010e00100d3e40300000a015045e0')


def _rx_refs(r):
    N = len(r)
    refs = {}
    a = array('I')
    a.frombytes(bytes(r[:N & ~3]))
    for i, v in enumerate(a):
        t = v - 0x08000000
        if 0 <= t < N - 8:
            refs.setdefault(t, []).append(i * 4)
    return refs


def _rx_bd_ok(r, t, cs):
    """Перші таблиці потоку: коди для таблиць мають бути повними (так пише RAR)."""
    p = t + 8
    if p + 12 > len(r):
        return False
    bits = int.from_bytes(r[p:p + 12], 'big')
    n = 96
    if bits >> (n - 1) & 1:
        return False                                   # перший блок завжди звичайний
    pos = 2
    k = 0
    for _ in range(19):
        l = (bits >> (n - pos - 4)) & 15
        pos += 4
        if l:
            k += 1 << (15 - l)
    return k == 1 << 15


def rx_scan(rom):
    r = bytes(rom)
    if r.find(_RX_SIG1) < 0 or r.find(_RX_SIG2) < 0:
        return []
    N = len(r)
    refs = _rx_refs(r)
    rar = []
    rle = []
    for t in sorted(refs):
        u, cs = struct.unpack_from('<II', r, t)
        if 16 <= u <= 0x80000 and 4 <= cs <= u + 0x100 and t + 8 + cs <= N and _rx_bd_ok(r, t, cs):
            try:
                x = _RX_unpack(r, t, stop=min(u, 512))
            except (ValueError, IndexError):
                x = None
            if x and len(x[0]) >= min(u, 512):
                rar.append([t, u, 8 + cs, 'rfxr', {'refs': tuple(refs[t])}])
                continue
        k = r[t + 4] & 15
        if 32 <= u <= 0x8000 and u % 32 == 0 and k in _RX_RLE_TAB:
            try:
                x = _RX_rle_unpack(r, t)
            except IndexError:
                x = None
            if x and x[2] == 0:
                rle.append([t, u, x[1], 'rfxl', {'refs': tuple(refs[t])}])
    # RAR достовірніший: RLE, що перетинається з RAR або з іншим RLE, відкидаємо
    out = sorted(rar)
    iv = [(e[0], e[0] + e[2]) for e in out]
    import bisect
    starts = [a for a, b in iv]
    def hit(a, b):
        i = bisect.bisect_right(starts, b - 1)
        return i > 0 and iv[i - 1][1] > a
    rle = [e for e in rle if not hit(e[0], e[0] + e[2])]
    rle.sort()
    bad = set()
    for x, y in zip(rle, rle[1:]):
        if x[0] + x[2] > y[0]:
            bad.add(x[0])
            bad.add(y[0])
    out += [e for e in rle if e[0] not in bad]
    return sorted(out)


class RfxFmt(Fmt):
    """Lady Sia: адреси ресурсів — 32-бітні вказівники; Rozpack переписує їх при перенесенні."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = (0x08000000 + e[0]).to_bytes(4, 'little')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_RX_SIG1) >= 0


def scan_tables(rom, platform):
    return rx_scan(rom) if platform == 'gba' else []


def unpack(rom, e):
    r = bytes(rom)
    if e[3] == 'rfxl':
        x = _RX_rle_unpack(r, e[0])
        return (x[0], x[1]) if x else None
    try:
        x = _RX_unpack(r, e[0])
    except (ValueError, IndexError):
        return None
    return x[0], 8 + x[2]


def pack(data, kind, meta):
    if kind == 'rfxl':
        return _rx_rle_pack(bytes(data))
    a = _RX_pack_dp(bytes(data))
    b = _RX_pack_rar2(bytes(data))
    return a if len(a) <= len(b) else b


def probe_block(rom, off, kind, max_size, strict):
    try:
        x = unpack(rom, [off, 0, 0, kind])
    except (ValueError, IndexError):
        return None
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'rfxr': RfxFmt, 'rfxl': RfxFmt}
