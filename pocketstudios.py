# -*- coding: utf-8 -*-
"""Плагін Rozpack. Pocket Studios: Alone in the Dark: The New Nightmare (Game Boy Color) —
бітовий LZ (заставки, вікна) і словниковий формат (фони кімнат і портрети).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Pocket Studios (Alone in the Dark: The New Nightmare)'
PLATFORMS = ('gb',)
ORDER = 81
FORMATS = {'psbit': 'Pocket Studios: бітовий LZ', 'psdict': 'Pocket Studios: словникове стиснення'}


# =====================================================================
#  1) Бітовий LZ: заголовок 18 байтів — '   \x02', [розпаковано, u32 BE], [стиснено, u32 BE], 6 байтів службових;
#     далі потік: біти старшим уперед (перші два біти першого байта не використовуються),
#     байти даних ідуть у тому ж потоці. 0 — байт як є; 1 — посилання (довжини 2–256, відстань до 4096)
#     або серія 12–72 байтів як є; кінець — довжина з байтом 0. Розпаковувач у банку $0E пише прямо у VRAM.
#  2) Словниковий: [N, u16][n1|n2][n3|n4][кількості фраз][зсув словника] + потік півбайтів (молодший
#     перший) + словник фраз по 1–4 байти. Кожен з N+1 кодів — 1–4 півбайти: перший півбайт вибирає клас
#     (n1 кодів по 1 півбайту, n2·16 по 2, n3·256 по 3, n4·4096 по 4). Розпаковувач копіюється у WRAM ($C200).
#  Адреси блоків — у таблицях гри, які Rozpack не переписує: лише заміна на місці.
# =====================================================================
_PS_BIT_SIG = _re.compile(rb'\x87\x38\x0b\xf5\xcd..\x2a\x12\x13\xf1\x87\x30\xea\x28\xe4', _re.S)
_PS_DICT_SIG = _re.compile(rb'\xf0(.)\xa7\xc2..\x3c\xe0\1\x7e\xe6\x0f\xc9\x3d\xe0\1\x2a\xe6\xf0\xcb\x37\xc9', _re.S)

def aitd_dec(r, p, maxout=0x10000):
    """p = first byte of stream (after header skip). returns (out, end)"""
    out=bytearray()
    st={'a':0,'cy':0,'z':0,'p':p}
    def add():
        a=st['a']; st['cy']=a>>7; a=(a<<1)&255; st['a']=a; st['z']=(a==0)
    def adcload():
        b=r[st['p']]; st['p']+=1; v=b*2+st['cy']; st['cy']=v>>8; st['a']=v&255; st['z']=(st['a']==0)
    def bit():  # pattern: add a,a; jr nz,ok; ld a,(hl+); adc a,a
        add()
        if st['z']: adcload()
        return st['cy']
    def lit(n=1):
        for _ in range(n): out.append(r[st['p']]); st['p']+=1
    # entry
    st['cy']=1; adcload(); add()
    L='43ae'; b=c=0
    while True:
        if len(out)>maxout: return None
        if L=='43a2':
            adcload(); L='43be' if st['cy'] else '43a6'
        elif L=='43a6':
            lit(); L='43ae'
        elif L=='43ae':
            add()
            if st['cy']: L='43bc'
            else:
                lit(); add()
                L='43a6' if not st['cy'] else '43bc'
        elif L=='43bc':
            L='43a2' if st['z'] else '43be'
        elif L=='43be':
            b=0;c=2; add()
            if st['z']:
                adcload(); L='43c6' if st['cy'] else '4353'
            else: L='4353' if not st['cy'] else '43c6'
        elif L=='4353':
            bit(); nc=((c<<1)|st['cy']); st['cy']=c>>7; c=nc&255
            bit()
            if not st['cy']: L='436c'
            else:
                bit(); c=(c-1)&255; v=c*2+st['cy']; st['cy']=v>>8; c=v&255
                L='432f' if c==9 else '436c'
        elif L=='432f':
            for _ in range(4):
                bit(); nb=(b<<1)|st['cy']; b=nb&255
            n=((3+b)*2)&255 or 256
            for _ in range(n): lit(2)
            L='43ae'
        elif L=='436c':
            bit()
            if st['cy']:
                bit(); b=((b<<1)|st['cy'])&255
                bit()
                if st['cy']:
                    bit(); b=((b<<1)|st['cy'])|4; b&=255
                    bit()
                    if not st['cy']:
                        bit(); b=((b<<1)|st['cy'])&255
                else:
                    if b==0:
                        b=1; bit(); b=((b<<1)|st['cy'])&255
            # 438b
            off=b*256+r[st['p']]+1; st['p']+=1
            n=c or 256
            s=len(out)-off
            if s<0: return None
            for k in range(n): out.append(out[s+k])
            L='43ae'
        elif L=='43c6':
            bit()
            if not st['cy']: L='438b0'
            else:
                c=3; bit()
                if not st['cy']: L='436c'
                else:
                    c=r[st['p']]; st['p']+=1
                    if c==0:
                        bit()
                        if st['cy']: L='43ae'
                        else: return bytes(out), st['p']
                    else:
                        c=(c+8)&255; L='436c'
        elif L=='438b0':
            off=b*256+r[st['p']]+1; st['p']+=1; n=c or 256
            s=len(out)-off
            if s<0: return None
            for k in range(n): out.append(out[s+k])
            L='43ae'

def _hb_bits(b):
    if b==0: return [0]
    if b==1: return [1,1,0]
    if b<4: return [1,0,0,b&1]
    if b<8: return [1,(b>>1)&1,1,b&1,1]
    return [1,(b>>2)&1,1,(b>>1)&1,0,b&1]
def _hb_cost(b): return (1,3,4,4,5,5,5,5)[b] if b<8 else 6

def aitd_enc(data):
    d=bytes(data); n=len(d)
    INF=1<<60
    # match candidates
    heads={}; prev=[-1]*n
    best={}  # i -> list of (L, off) best offset (min cost) for each length
    cand=[None]*n
    for i in range(n):
        lst={}
        if i+2<=n:
            k=d[i:i+2]; j=heads.get(k,-1); steps=0
            while j>=0 and i-j<=4096 and steps<4000:
                m=2; lim=min(256,n-i)
                while m<lim and d[j+m]==d[i+m]: m+=1
                off=i-j; b=(off-1)>>8
                oc=_hb_cost(b)
                for L in range(2,m+1):
                    if L==2 and off>256: continue
                    c=oc if L>2 else 0
                    if L not in lst or c<lst[L][0]: lst[L]=(c,off)
                j=prev[j]; steps+=1
            prev[i]=heads.get(k,-1); heads[k]=i
        cand[i]=lst
    def lcost(L):
        if L==2: return 3
        if L==3: return 4
        if L<=5: return 4
        if L<=8: return 5
        return 4+8
    cost=[INF]*(n+1); how=[None]*(n+1); cost[n]=0
    for i in range(n-1,-1,-1):
        c=9+cost[i+1]; h=('l',1)
        for nn in range(16):
            L=(nn+3)*4
            if i+L<=n:
                v=9+8*L+cost[i+L]
                if v<c: c=v; h=('r',nn)
        for L,(oc,off) in cand[i].items():
            v=lcost(L)+oc+8+cost[i+L]
            if v<c: c=v; h=('m',L,off)
        cost[i]=c; how[i]=h
    out=bytearray([0]); st={'bi':0,'bc':2}
    def pb(x):
        if st['bc']==8: out.append(0); st['bi']=len(out)-1; st['bc']=0
        if x: out[st['bi']]|=0x80>>st['bc']
        st['bc']+=1
    def pbs(xs):
        for x in xs: pb(x)
    i=0
    while i<n:
        h=how[i]
        if h[0]=='l':
            pb(0); out.append(d[i]); i+=1
        elif h[0]=='r':
            nn=h[1]; L=(nn+3)*4
            pbs([1,0,1,1,1]); pbs([(nn>>3)&1,(nn>>2)&1,(nn>>1)&1,nn&1]); out+=d[i:i+L]; i+=L
        else:
            L,off=h[1],h[2]; b=(off-1)>>8; lo=(off-1)&255
            if L==2: pbs([1,1,0]); out.append(lo)
            else:
                if L==3: pbs([1,1,1,0])
                elif L==4: pbs([1,0,0,0])
                elif L==5: pbs([1,0,1,0])
                elif L==6: pbs([1,0,0,1,0])
                elif L==7: pbs([1,0,0,1,1])
                elif L==8: pbs([1,0,1,1,0])
                else:
                    pbs([1,1,1,1]); out.append((L-8)&255)
                pbs(_hb_bits(b)); out.append(lo)
            i+=L
    pbs([1,1,1,1]); out.append(0); pb(0)
    return bytes(out)


def dd_parse_header(r, h):
    p=h
    N=r[p]|r[p+1]<<8; p+=2
    n1=r[p]&15; n2=r[p]>>4; p+=1; n3=r[p]&15; n4=r[p]>>4; p+=1
    A=[0]*4;B=[0]*4;C=[0]*4;D=[0]*4
    if n1: A=[r[p]&15,r[p]>>4,r[p+1]&15,r[p+1]>>4]; p+=2
    if n2: B=list(r[p:p+4]); p+=4
    if n3:
        b=r[p:p+6]; C=[b[0]|(b[1]&15)<<8,(b[1]>>4)|b[2]<<4,b[3]|(b[4]&15)<<8,(b[4]>>4)|b[5]<<4]; p+=6
    if n4: D=[r[p+2*i]|r[p+2*i+1]<<8 for i in range(4)]; p+=8
    doff=r[p]|r[p+1]<<8; p+=2
    return dict(N=N,n=(n1,n2,n3,n4),cnt=(A,B,C,D),doff=doff,stream=p)

def dd_decode(r, h, maxout=0x20000):
    """returns (data, header_len, dict_start, dict_len, stream_end)"""
    H=dd_parse_header(r,h)
    n1,n2,n3,n4=H['n']; A,B,C,D=H['cnt']
    if n1+n2+n3+n4>16: return None
    dstart=h+H['doff']; q=dstart
    tabs=[]
    for cnt in (A,B,C,D):
        cls=[]
        for L in range(4):
            cls.append((q,cnt[L])); q+=cnt[L]*(L+1)
        tabs.append(cls)
    dend=q
    if dend>len(r): return None
    p=H['stream']; half=0; out=bytearray()
    def nib():
        nonlocal p,half
        if half==0: half=1; return r[p]&15
        half=0; v=r[p]>>4; p+=1; return v
    def emit(cls,idx):
        for L in range(4):
            base,cnt=tabs[cls][L]
            if idx<cnt:
                out.extend(r[base+idx*(L+1):base+(idx+1)*(L+1)]); return True
            idx-=cnt
        return False
    s1=n1; s2=n1+n2; s3=n1+n2+n3
    for t in range(H['N']+1):
        if p>=dstart and p>=len(r): return None
        v=nib()
        if v<s1: ok=emit(0,v)
        elif v<s2: ok=emit(1,(v-n1)*16+nib())
        elif v<s3: x=nib(); y=nib(); ok=emit(2,((v-s2)<<8)|(x<<4)|y)
        else: x=nib(); y=nib(); z=nib(); ok=emit(3,((v-s3)<<12)|(x<<8)|(y<<4)|z)
        if not ok or len(out)>maxout: return None
    send=p+(1 if half else 0)
    return bytes(out), H, dstart, dend, send

def _assign(freqs):
    """freqs sorted desc -> (n1,n2,n3,n4), total cost in nibbles"""
    m=len(freqs)
    pre=[0]
    for f in freqs: pre.append(pre[-1]+f)
    def S(a,b): a=min(a,m); b=min(b,m); return pre[b]-pre[a] if b>a else 0
    best=None
    for n1 in range(0,16):
        for n2 in range(0,17-n1):
            for n3 in range(0,17-n1-n2):
                cap=n1+16*n2+256*n3
                n4=0
                if cap<m:
                    n4=(m-cap+4095)//4096
                    if n1+n2+n3+n4>16: continue
                cost=S(0,n1)+2*S(n1,n1+16*n2)+3*S(n1+16*n2,cap)+4*S(cap,m)
                if best is None or cost<best[0]: best=(cost,(n1,n2,n3,n4))
    return best

def dd_encode(data, iters=6):
    d=bytes(data); n=len(d)
    import collections
    # candidate phrases
    cnt=[collections.Counter() for _ in range(5)]
    for L in range(1,5):
        c=cnt[L]
        for i in range(n-L+1): c[d[i:i+L]]+=1
    # initial dict: all single bytes + multi-byte phrases with good score
    ent={}
    for p,f in cnt[1].items(): ent[p]=f
    for L in (2,3,4):
        for p,f in cnt[L].items():
            if f*(2*L-2.5) > 2*L+4: ent[p]=f
    codelen={}
    for it in range(iters):
        fr=sorted(ent.items(),key=lambda x:-x[1])
        cost,(n1,n2,n3,n4)=_assign([f for _,f in fr])
        codelen={}
        for k,(p,f) in enumerate(fr):
            codelen[p]=1 if k<n1 else 2 if k<n1+16*n2 else 3 if k<n1+16*n2+256*n3 else 4
        # optimal parse
        INF=1<<40; C=[INF]*(n+1); how=[0]*(n+1); C[n]=0
        for i in range(n-1,-1,-1):
            best=INF; bl=1
            for L in range(1,5):
                if i+L>n: break
                cl=codelen.get(d[i:i+L])
                if cl is not None:
                    v=cl+C[i+L]
                    if v<best: best=v; bl=L
            C[i]=best; how[i]=bl
        use=collections.Counter(); i=0; toks=[]
        while i<n:
            L=how[i]; p=d[i:i+L]; use[p]+=1; toks.append(p); i+=L
        # prune / re-add
        new={}
        for p,f in use.items():
            if len(p)==1 or f*1.0*(2*len(p)) > 2*len(p)+f*codelen[p]-0: new[p]=f
        # ensure single bytes needed for fallbacks exist
        for b in set(d): new.setdefault(bytes([b]),0)
        # keep only used or required single
        ent={p:f for p,f in new.items() if f>0 or len(p)==1 and False}
        # make sure parse always possible: single bytes present when needed
        for b in set(d):
            if bytes([b]) not in ent:
                # only needed if parse uses it; parse uses existing entries, so add with tiny freq
                ent[bytes([b])]=0
        ent={p:f for p,f in ent.items() if f>0 or len(p)==1}
    # final: build from last parse (toks, codelen) — recompute assignment on actual use
    fr=sorted(use.items(),key=lambda x:-x[1])
    cost,(n1,n2,n3,n4)=_assign([f for _,f in fr])
    order=[p for p,_ in fr]
    caps=[n1,16*n2,256*n3,4096*n4]
    classes=[]; k=0
    for ci in range(4):
        cls=order[k:k+caps[ci]]; k+=len(cls); classes.append(cls)
    # within class sort by length; index map
    code={}
    cntA=[]
    dict_bytes=bytearray()
    starts=[0,n1,n1+n2,n1+n2+n3]
    for ci,cls in enumerate(classes):
        cls=sorted(cls,key=len); counts=[sum(1 for p in cls if len(p)==L) for L in (1,2,3,4)]
        cntA.append(counts)
        for idx,p in enumerate(cls):
            dict_bytes+=p
            if ci==0: code[p]=[idx]
            elif ci==1: v=idx+n1*16; code[p]=[v>>4,v&15]
            elif ci==2: v=idx+((n1+n2)<<8); code[p]=[v>>8,(v>>4)&15,v&15]
            else: v=idx+((n1+n2+n3)<<12); code[p]=[v>>12,(v>>8)&15,(v>>4)&15,v&15]
    nibs=[]
    for p in toks: nibs+=code[p]
    stream=bytearray()
    for j in range(0,len(nibs),2):
        lo=nibs[j]; hi=nibs[j+1] if j+1<len(nibs) else 0
        stream.append(lo|hi<<4)
    A,B,Cc,D=cntA
    hdr=bytearray(); N=len(toks)-1
    hdr+=bytes([N&255,N>>8, n1|n2<<4, n3|n4<<4])
    if n1: hdr+=bytes([A[0]|A[1]<<4, A[2]|A[3]<<4])
    if n2: hdr+=bytes(B)
    if n3: hdr+=bytes([Cc[0]&255,(Cc[0]>>8)|(Cc[1]&15)<<4,Cc[1]>>4, Cc[2]&255,(Cc[2]>>8)|(Cc[3]&15)<<4,Cc[3]>>4])
    if n4:
        for v in D: hdr+=bytes([v&255,v>>8])
    doff=len(hdr)+2+len(stream)
    hdr+=bytes([doff&255,doff>>8])
    return bytes(hdr+stream+dict_bytes)


def _safe(f, *a):
    try:
        return f(*a)
    except (IndexError, ValueError):
        return None


def ps_scan(rom):
    r = bytes(rom)
    res = []
    if not (_PS_BIT_SIG.search(r) and _PS_DICT_SIG.search(r)):     # гра Pocket Studios має обидва розпаковувачі
        return res
    if True:
        for m in _re.finditer(_re.escape(b'\x20\x20\x20\x02'), r):
            h = m.start()
            un = int.from_bytes(r[h + 4:h + 8], 'big')
            pk = int.from_bytes(r[h + 8:h + 12], 'big')
            if not (0 < un <= 0x10000 and 0 < pk <= 0x10000):
                continue
            x = _safe(aitd_dec, r, h + 18, un + 16)
            if x and len(x[0]) == un and x[1] - (h + 18) == pk:
                res.append([h, un, 18 + pk, 'psbit', {'hdr': r[h:h + 18].hex(), 'n': un}])
    if True:
        n = len(r)
        i = 0
        while i < n - 16:
            b2, b3 = r[i + 2], r[i + 3]
            n1, n2, n3, n4 = b2 & 15, b2 >> 4, b3 & 15, b3 >> 4
            if 2 <= n1 + n2 + n3 + n4 <= 16 and n1 < 16:
                H = _safe(dd_parse_header, r, i)
                if H:
                    A, B, C, D = H['cnt']
                    if (sum(A) <= n1 and sum(B) <= 16 * n2 and sum(C) <= 256 * n3 and sum(D) <= 4096 * n4
                            and (not n1 or sum(A)) and (not n2 or sum(B)) and (not n3 or sum(C)) and (not n4 or sum(D))
                            and H['stream'] - i < H['doff'] < 0x8000 and H['N'] >= 64):
                        x = _safe(dd_decode, r, i)
                        if x and x[4] == x[2] and len(x[0]) >= 256:
                            res.append([i, len(x[0]), x[3] - i, 'psdict', {'n': len(x[0])}])
                            i = x[3]
                            continue
            i += 1
    res.sort()
    return res


class PSFmt(Fmt):
    """Адреси блоків — у таблицях гри: лише заміна на місці, розмір даних незмінний."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить ці блоки через свої таблиці, які Rozpack не переписує: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    if platform != 'gb':
        return False
    r = bytes(rom)
    return _PS_BIT_SIG.search(r) is not None and _PS_DICT_SIG.search(r) is not None


def scan_tables(rom, platform):
    return ps_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = bytes(rom[e[0]:e[0] + e[2] + 16])
    if e[3] == 'psbit':
        un = int.from_bytes(r[4:8], 'big')
        x = _safe(aitd_dec, r, 18, un + 16)
        return (x[0], x[1]) if x and len(x[0]) == un else None
    x = _safe(dd_decode, r, 0)
    return (x[0], x[3]) if x else None


def pack(data, kind, meta):
    data = bytes(data)
    m = meta or {}
    n = m.get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (буфер і таблиці гри розраховані на нього).' % n)
    if kind == 'psbit':
        c = aitd_enc(data)
        h = bytearray(bytes.fromhex(m['hdr']) if m.get('hdr') else b'\x20\x20\x20\x02' + bytes(14))
        h[4:8] = len(data).to_bytes(4, 'big')
        h[8:12] = len(c).to_bytes(4, 'big')
        return bytes(h) + c
    return dd_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'psbit': PSFmt, 'psdict': PSFmt}
