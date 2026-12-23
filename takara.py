# -*- coding: utf-8 -*-
"""Плагін Rozpack. Takara: бітовий LZ Battle Arena Toshinden (GB).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Takara (бітовий LZ на GB: Battle Arena Toshinden)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'tkbt': 'Takara LZ (GB)'}


# =====================================================================
#  Блок: [u16 розмір даних], далі 16-бітні слова бітів (молодший байт першим, біти від старшого), між якими
#  лежать байти. 1 — байт як є; 01 — копія 2 байтів (відстань — байт, або байт + 3 біти старшої частини);
#  копія 3–272 байтів (відстань — байт, або байт + змінна старша частина), заповнення нулями, байтом,
#  або 20–275 байтів як є. Розпаковувач пише у WRAM ($CB90), звідти гра копіює у VRAM.
#  Адреси блоків — у коді й у списках завантаження (банк, адреса, ціль, кількість), а також у таблицях
#  бійців і арен; блоки лежать підряд у банках. Лише заміна на місці.
# =====================================================================
_TK_SIG = _re.compile(rb'\x2a\xea(..)\x2a\xea(..)\xcd..\xfa\2\xa7\x20\x0f\xfa\1\xa7\x20\x09', _re.S)


class _TkE(Exception):
    pass


def tk_decode(r,o,maxo=0x6000):
    st={'q':o}
    def byte():
        q=st['q']; st['q']=q+1
        if q>=len(r): raise _TkE()
        return r[q]
    try:
        size=byte()|byte()<<8
        if size==0 or size>maxo: return None
        W=[0,0]
        def load():
            lo=byte(); hi=byte(); W[0]=(hi<<8)|lo; W[1]=16
        load()
        def bit(): return (W[0]>>15)&1
        def adv():
            W[0]=(W[0]<<1)&0xffff; W[1]-=1
            if W[1]==0: load()
        out=bytearray()
        def length():
            if bit(): return 3
            adv()
            if bit(): return 4
            adv()
            if bit(): return 5
            adv()
            if bit(): return 6
            adv()
            if bit():
                adv(); return 8 if bit() else 7
            adv()
            if bit():
                return byte()+0x11
            adv(); c=0
            if bit(): c+=4
            adv()
            if bit(): c+=2
            adv()
            if bit(): c+=1
            return c+9
        def copy(dist,n):
            s=len(out)-dist
            if s<0 or dist==0: raise _TkE()
            for j in range(n): out.append(out[s+j])
        rem=size
        while rem>0:
            if bit():
                out.append(byte()); rem-=1; adv(); continue
            adv()
            if not bit():
                # A
                c=byte(); adv()
                if bit():
                    adv(); b=0
                    if bit(): b+=4
                    adv()
                    if bit(): b+=2
                    adv()
                    if bit(): b+=1
                    b+=1
                    copy(b<<8|c,2); rem-=2; adv(); continue
                if c==0:
                    adv(); n=length(); rem-=n; out.extend(bytes(n)); adv(); continue
                copy(c,2); rem-=2; adv(); continue
            c=byte(); adv()
            if bit():
                # B: long offset hi
                adv(); b=0
                if bit(): b+=1
                adv()
                if not bit(): b+=1
                else:
                    adv(); b<<=1
                    if bit(): b+=1
                    adv()
                    if not bit(): b+=3
                    else:
                        adv(); b<<=1
                        if bit(): b+=1
                        adv()
                        if not bit(): b+=7
                        else:
                            adv(); b<<=1
                            if bit(): b+=1
                            adv()
                            if not bit(): b+=0xf
                            else:
                                adv(); b<<=1
                                if bit(): b+=1
                                adv()
                                if not bit(): b+=0x1f
                                else:
                                    adv(); b<<=1
                                    if bit(): b+=1
                                    adv(); b<<=1
                                    if bit(): b+=1
                                    b+=0x3f
                b&=0xff
                adv(); n=length(); rem-=n; copy(b<<8|c,n); adv(); continue
            if c!=0:
                adv(); n=length(); rem-=n; copy(c,n); adv(); continue
            # C
            adv()
            if bit():
                c=byte(); adv(); n=c+0x14; rem-=n
                for _ in range(n): out.append(byte())
                continue
            v=byte(); adv(); n=length(); rem-=n; out.extend(bytes((v,))*n); adv(); continue
        if rem!=0: return None
        return bytes(out), st['q']-o
    except _TkE: return None


def _tk_lenbits(n):
    if n==3: return 1
    if n==4: return 2
    if n==5: return 3
    if n==6: return 4
    if n<=8: return 6
    if n<=16: return 9
    return 14
def _tk_len_tokens(n):
    # tokens excluding the 'last' bit which caller emits; returns (tokens, lastbit)
    if n==3: return [],1
    if n==4: return [('A',0)],1
    if n==5: return [('A',0)]*2,1
    if n==6: return [('A',0)]*3,1
    if n<=8: return [('A',0)]*4+[('A',1)], (1 if n==8 else 0)
    if n<=16:
        c=n-9; return [('A',0)]*6+[('A',c>>2&1),('A',c>>1&1)], c&1
    return [('A',0)]*5+[('Y',n-17)],1
def _tk_hi_tokens(b):
    # b>=1; returns tokens after third bit (A1 already), including final consumed-by-29a9 bit
    for lev,(base,nb) in enumerate(((1,1),(3,2),(7,3),(15,4),(31,5))):
        if base<=b<base+(1<<nb):
            x=b-base; bits=[(x>>(nb-1-k))&1 for k in range(nb)]
            t=[]
            for k,v in enumerate(bits):
                t.append(('A',v))
                t.append(('A',1 if k<nb-1 else 0))
            return t
    x=b-63
    if not 0<=x<128: return None
    bits=[(x>>(6-k))&1 for k in range(7)]
    t=[]
    for k in range(5): t+= [('A',bits[k]),('A',1)]
    t+=[('A',bits[5]),('A',bits[6])]
    return t
def _tk_hibits(b):
    for base,nb in ((1,1),(3,2),(7,3),(15,4),(31,5)):
        if base<=b<base+(1<<nb): return 2*nb
    return 12 if b<=190 else None
def tk_encode(data, window=0xBEFF, tries=1024):
    d=bytes(data); n=len(d)
    if not 1<=n<=0xFFFF: raise ValueError('Розмір даних — від 1 до 65535 байтів.')
    heads={}; cands=[()]*n
    zr=[0]*(n+1)
    for i in range(n-1,-1,-1): zr[i]=zr[i+1]+1 if d[i]==0 else 0
    run=[1]*(n+1)
    for i in range(n-2,-1,-1):
        if d[i+1]==d[i]: run[i]=run[i+1]+1
    for i in range(n):
        key=d[i:i+2]
        lst=heads.get(key)
        if lst and len(key)==2:
            best=[]; kmax=1; lim=min(272,n-i)
            for j in reversed(lst[-tries:]):
                dist=i-j
                if dist>window: break
                k=2
                while k<lim and d[j+k]==d[i+k]: k+=1
                if k>kmax:
                    best.append((k,dist)); kmax=k
                    if k==lim: break
            cands[i]=best
        if len(key)==2: heads.setdefault(key,[]).append(i)
    INF=1<<40; cost=[INF]*(n+1); how=[None]*(n+1); cost[n]=0
    for i in range(n-1,-1,-1):
        best=9+cost[i+1]; h=('L',)
        # zero run
        if zr[i]>=3:
            for L in range(3,min(272,zr[i])+1):
                c=11+_tk_lenbits(L)+cost[i+L]
                if c<best: best,h=c,('Z',L)
        elif run[i]>=3 and d[i]!=0:
            for L in range(3,min(272,run[i])+1):
                c=20+_tk_lenbits(L)+cost[i+L]
                if c<best: best,h=c,('F',L)
        for L in range(20,min(275,n-i)+1):
            c=12+8*L+cost[i+L]
            if c<best: best,h=c,('R',L)
        for k,dist in cands[i]:
            # len 2
            if dist<=255: c2=11
            elif dist<=2303: c2=14
            else: c2=None
            if c2 is not None and 2+cost[i+2]+c2-2<best+0 and c2+cost[i+2]<best: best,h=c2+cost[i+2],('C',2,dist)
            if k>=3:
                if dist<=255: base=11
                else:
                    hb=_tk_hibits(dist>>8)
                    if hb is None: continue
                    base=11+hb
                for L in range(3,k+1):
                    c=base+_tk_lenbits(L)+cost[i+L]
                    if c<best: best,h=c,('C',L,dist)
        cost[i],how[i]=best,h
    T=[]
    i=0
    while i<n:
        h=how[i]
        if h[0]=='L':
            T+=[('Y',d[i]),('A',1)]; i+=1; continue
        if h[0]=='Z':
            L=h[1]; lt,last=_tk_len_tokens(L)
            T+=[('A',0),('Y',0),('A',0),('A',0)]+lt+[('A',last)]; i+=L; continue
        if h[0]=='R':
            L=h[1]
            T+=[('A',0),('Y',0),('A',1),('A',0),('Y',L-20),('A',1)]+[('Y',v) for v in d[i:i+L]]; i+=L; continue
        if h[0]=='F':
            L=h[1]; lt,last=_tk_len_tokens(L)
            T+=[('A',0),('Y',0),('A',1),('A',0),('Y',d[i]),('A',0)]+lt+[('A',last)]; i+=L; continue
        L,dist=h[1],h[2]
        c=dist&255; b=dist>>8
        if L==2:
            if dist<=255:
                T+=[('A',0),('Y',c),('A',0),('A',0)]
            else:
                bb=b-1
                T+=[('A',0),('Y',c),('A',0),('A',1),('A',bb>>2&1),('A',bb>>1&1),('A',bb&1)]
        else:
            lt,last=_tk_len_tokens(L)
            if dist<=255:
                T+=[('A',0),('Y',c),('A',1),('A',0)]+lt+[('A',last)]
            else:
                T+=[('A',0),('Y',c),('A',1),('A',1)]+_tk_hi_tokens(b)+lt+[('A',last)]
        i+=L
    out=bytearray((n&255,n>>8,0,0)); slot=2; k=0; w=0
    for t,v in T:
        if t=='Y': out.append(v)
        else:
            if v: w|=1<<(15-k)
            k+=1
            if k==16:
                out[slot]=w&255; out[slot+1]=w>>8
                slot=len(out); out+=b'\0\0'; k=0; w=0
    if k == 0 and slot == len(out) - 2:
        del out[slot:]              # слово, яке гра прочитає після останнього біта, вже не потрібне
    else:
        out[slot]=w&255; out[slot+1]=w>>8
    return bytes(out)


def _tk_ok(r, o):
    x = tk_decode(r, o)
    return x if x and len(x[0]) >= 32 and len(x[0]) % 16 == 0 and x[1] <= len(x[0]) else None


def tk_scan(rom):
    r = bytes(rom)
    if not _TK_SIG.search(r, 0, 0x4000):
        return []
    cand = {}
    for o in range(0x4000, len(r) - 4):
        n = r[o] | r[o + 1] << 8
        if not 64 <= n <= 0x2000 or n % 16:
            continue
        x = _tk_ok(r, o)
        if x and o // 0x4000 == (o + x[1] - 1) // 0x4000:
            cand[o] = x
    # блоки йдуть ланцюжками: перевага тим, що продовжують попередній (кінець ±1 байт)
    S = sorted(cand)
    ends = {}
    for o in S:
        e = o + cand[o][1]
        for k in (-1, 0, 1):
            ends.setdefault(e + k, o)
    out = []
    last = 0
    for i, o in enumerate(S):
        if o < last:
            continue
        nxt = S[i + 1] if i + 1 < len(S) else None
        if nxt is not None and nxt < o + cand[o][1] and nxt in ends and ends[nxt] != o and o not in ends:
            continue
        out.append(o)
        last = o + cand[o][1] - 2
    res = []
    for i, o in enumerate(out):
        x = cand[o]
        lim = min(out[i + 1] if i + 1 < len(out) else len(r), (o // 0x4000 + 1) * 0x4000)
        room = max(x[1], lim - o) if lim - o <= x[1] + 2 else x[1]
        res.append([o, len(x[0]), min(room, lim - o), 'tkbt', {}])
    return res


class TKFmt(Fmt):
    """Адреси блоків — у коді та в таблицях гри: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреси блоків записано в коді й таблицях гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреси блоків записано в коді й таблицях гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = tk_decode(app.rom, e[0])
        return [e[0], len(x[0]), e[2], 'tkbt', {}] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _TK_SIG.search(bytes(rom), 0, 0x4000) is not None


def scan_tables(rom, platform):
    return tk_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = tk_decode(rom, e[0])
    return (x[0], e[2]) if x else None


def pack(data, kind, meta):
    return tk_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = tk_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'tkbt': TKFmt}
