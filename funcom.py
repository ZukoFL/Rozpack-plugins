# -*- coding: utf-8 -*-
"""Плагін Rozpack. Funcom: стиснення BHC3 (Pocahontas, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Funcom (BHC3)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'bhc3': 'Funcom BHC3'}


# =====================================================================
#  Блок: 'BHC3' [розмір розпакованого (u32)][довжина потоку бітів (u32)][режим літер][к-сть байтів
#  таблиці літер] + таблиця літер + три таблиці кодів ([довжина (слово)] + записи по 4 байти:
#  [скільки ще бітів коду прочитати][к-сть додаткових бітів n][код, вирівняний вліво (слово)]; значення —
#  2^n + n бітів): к-сті літер, відстані, довжини повторів. Потік бітів читається 32-бітними словами від
#  кінця, старшим бітом уперед; вивід заповнюється від кінця. Біт 1 — літери (кожна: режим 7 — 8 бітів;
#  інакше біт 1 + індекс у таблиці літер або біт 0 + 8 бітів), біт 0 — повтор (відстань, довжина).
#  Розпаковане — ресурси IFF (BODY, FORM SEGATLHD, GRAB, MAP). На блоки вказують 32-бітні адреси.
# =====================================================================
_BHC_SIG = b'\x0c\x98BHC3'


def bhc_decode(r,o,maxo=0x80000):
    try:
        if r[o:o+4]!=b'BHC3': return None
        osz,blen=struct.unpack('>II',r[o+4:o+12])
        if not 0<osz<=maxo or blen&3 or blen>len(r): return None
        b=r[o+12]; D2=(b&7)-1; n3=r[o+13]
        q=o+14; lit=r[q:q+n3]; q+=n3
        tabs=[]
        for k in range(3):
            L=r[q]<<8|r[q+1]; q+=2
            if L&3: return None
            tabs.append([(r[q+i],r[q+i+1],r[q+i+2]<<8|r[q+i+3]) for i in range(0,L,4)]); q+=L
        bs=q; end=q+blen
        if end>len(r) or end&1: return None
        st={'a':end,'v':0,'n':0}
        def bit():
            if st['n']==0:
                st['a']-=4
                if st['a']<bs: raise IndexError
                st['v']=struct.unpack('>I',r[st['a']:st['a']+4])[0]; st['n']=32
            st['n']-=1
            return (st['v']>>st['n'])&1
        def bits(m):
            v=0
            for _ in range(m): v=v<<1|bit()
            return v
        def huff(t):
            c=0;L=0
            for dl,nx,code in t:
                for _ in range(dl): c=c<<1|bit()
                L+=dl
                if L>16: return None
                if L and ((c<<(16-L))&0xFFFF)==code or (L==0 and code==0 and False):
                    return (1<<nx)|bits(nx) if nx else 1
                if L==0 and code==0: return (1<<nx)|bits(nx) if nx else 1
            return None
        out=bytearray(osz); w=osz
        while w>0:
            if bit():
                c=huff(tabs[0])
                if c is None or c>w: return None
                for _ in range(c):
                    if D2==6: v=bits(8)
                    elif bit(): v=lit[bits(D2+1)] if D2>=0 else lit[0]
                    else: v=bits(8)
                    w-=1; out[w]=v
            else:
                off=huff(tabs[1]); L=huff(tabs[2])
                if off is None or L is None or L>w or w-1+off+L>osz+L: return None
                for _ in range(L):
                    s=w-1+off
                    if s>=osz: return None
                    w-=1; out[w]=out[s]
        return bytes(out), end-o, st['a']-bs
    except (IndexError,struct.error):
        return None

def _cls(v): return v.bit_length()-1

def _huff_lens(freq, maxlen=16):
    syms=[s for s in freq if freq[s]>0]
    if not syms: return {}
    if len(syms)==1: return {syms[0]:0}
    f=dict(freq)
    while True:
        h=[(f[s],i,(s,)) for i,s in enumerate(syms)]
        _heapq.heapify(h); cnt=len(h)
        depth={s:0 for s in syms}
        while len(h)>1:
            a=_heapq.heappop(h);b=_heapq.heappop(h)
            for s in a[2]+b[2]: depth[s]+=1
            cnt+=1; _heapq.heappush(h,(a[0]+b[0],cnt,a[2]+b[2]))
        if max(depth.values())<=maxlen: return depth
        for s in syms: f[s]=(f[s]>>1)+1

def _table(lens):
    # returns (bytes, codes{sym:(code,len)})
    items=sorted(lens.items(),key=lambda x:(x[1],x[0]))
    out=bytearray(); codes={}; code=0; prev=0; first=True
    for s,L in items:
        if not first: code+=1
        code<<=(L-prev)
        out+=bytes((L-prev,s))+((code<<(16-L))&0xFFFF if L else 0).to_bytes(2,'big')
        codes[s]=(code,L); prev=L; first=False
    return bytes(out),codes

def bhc_encode(data):
    D=bytes(data); n=len(D)
    if not 0<n<=0xFFFFFF:
        raise ValueError('Розмір даних — від 1 байта до 16 МБ.')
    RV=D[::-1]
    MAXV=0x7FFF
    # match candidates
    heads={}
    cands=[None]*n
    for j in range(n):
        if j+2<=n:
            lst=heads.get(RV[j:j+2])
            res=[]
            if lst:
                bestL=1
                for q in reversed(lst[-64:]):
                    off=j-q
                    if off>MAXV: break
                    lim=min(MAXV,n-j)
                    L=2
                    while L<lim and RV[q+L]==RV[j+L]: L+=1
                    if L>bestL:
                        res.append((off,L)); bestL=L
                        if L==lim: break
                lst.append(j)
                if len(lst)>256: del lst[:128]
            else: heads[RV[j:j+2]]=[j]
            cands[j]=res
    def parse(costA,costB,costC,litc):
        INF=1<<60
        pre=[0]*(n+1)
        for i in range(n): pre[i+1]=pre[i]+litc[RV[i]]
        cost=[INF]*(n+1); how=[None]*(n+1); cost[n]=0
        for j in range(n-1,-1,-1):
            best=INF;bh=None
            for c in range(1,min(64,n-j)+1):
                v=1+costA(c)+pre[j+c]-pre[j]+cost[j+c]
                if v<best: best,bh=v,('l',c)
            # long literal stretch
            done=set()
            for off,M in cands[j] or ():
                co=1+costB(off)
                Ls={M}
                k=2
                while k<M: Ls.add(k-1) if k-1>=2 else None; Ls.add(k); k<<=1
                for L in Ls:
                    if L<2 or L>M: continue
                    v=co+costC(L)+cost[j+L]
                    if v<best: best,bh=v,('m',L,off)
            cost[j]=best;how[j]=bh
        ops=[];j=0
        while j<n:
            h=how[j];ops.append(h);j+=h[1]
        return ops
    est=lambda v: 2*_cls(v)+2
    ops=parse(est,est,est,[9]*256)
    for it in range(2):
        fA={};fB={};fC={};lf=[0]*256
        j=0
        for h in ops:
            if h[0]=='l':
                c=_cls(h[1]);fA[c]=fA.get(c,0)+1
                for b in RV[j:j+h[1]]: lf[b]+=1
            else:
                fB[_cls(h[2])]=fB.get(_cls(h[2]),0)+1;fC[_cls(h[1])]=fC.get(_cls(h[1]),0)+1
            j+=h[1]
        lA=_huff_lens(fA);lB=_huff_lens(fB);lC=_huff_lens(fC)
        order=sorted(range(256),key=lambda b:-lf[b])
        best=None
        tot=sum(lf)
        for k in range(0,7):
            T=set(order[:1<<k]); c=sum(lf[b]*(1+k if b in T else 9) for b in range(256))
            if best is None or c<best[0]: best=(c,k)
        if 8*tot<=best[0]: mode=7
        else: mode=best[1]
        if mode==7: litc=[8]*256
        else:
            T=set(order[:1<<mode]); litc=[(1+mode if b in T else 9) for b in range(256)]
        if it==1: break
        def mk(l):
            return lambda v: (l[_cls(v)]+_cls(v)) if _cls(v) in l else 99
        ops=parse(mk(lA),mk(lB),mk(lC),litc)
    tA,cA=_table(lA);tB,cB=_table(lB);tC,cC=_table(lC)
    if mode==7: tab=b''
    else:
        tab=bytes(order[:1<<mode])
        if len(tab)&1: tab+=b'\x00'
    idx={b:i for i,b in enumerate(order[:1<<mode])} if mode!=7 else {}
    bits=[]
    def put(v,m):
        for i in range(m-1,-1,-1): bits.append(v>>i&1)
    def putv(codes,v):
        c=_cls(v);code,L=codes[c];put(code,L);put(v-(1<<c),c)
    j=0
    for h in ops:
        if h[0]=='l':
            bits.append(1);putv(cA,h[1])
            for b in RV[j:j+h[1]]:
                if mode==7: put(b,8)
                elif b in idx: bits.append(1);put(idx[b],mode)
                else: bits.append(0);put(b,8)
        else:
            bits.append(0);putv(cB,h[2]);putv(cC,h[1])
        j+=h[1]
    while len(bits)%32: bits.append(0)
    longs=[]
    for i in range(0,len(bits),32):
        v=0
        for b in bits[i:i+32]: v=v<<1|b
        longs.append(v)
    bs=b''.join(struct.pack('>I',v) for v in reversed(longs))
    hdr=b'BHC3'+struct.pack('>II',n,len(bs))+bytes((mode,len(tab)))+tab
    for t in (tA,tB,tC): hdr+=struct.pack('>H',len(t))+t
    return hdr+bs


def bhc_scan(rom):
    r = bytes(rom)
    if r.find(_BHC_SIG) < 0:
        return []
    n = len(r)
    res = []
    for m in _re.finditer(b'BHC3', r):
        o = m.start()
        if o & 1:
            continue
        x = bhc_decode(r, o)
        if x and x[2] == 0:
            res.append([o, len(x[0]), x[1], 'bhc3', {'refs': tuple(find_pointers_md(r, o))}])
    return res


def bhc_unpack(rom, e):
    x = bhc_decode(rom, e[0])
    return (x[0], x[1]) if x and x[2] == 0 else None


class BHCFmt(Fmt):
    """Блоки за 32-бітними адресами — можна переносити."""
    WARN_BIGGER = True
    MD_LIMIT = True          # Mega Drive без маппера: гра адресує лише 4 МБ

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt & 1:
            return ('Непарна адреса', 'Блок BHC3 має починатися з парної адреси (гра читає його словами).')
        if tgt != e[0] and not e[4]['refs']:
            return ('Не можна перенести', 'Вказівника на цей блок не знайдено: гра не знатиме нової адреси. '
                    'Блок можна замінити лише на тому ж місці.')
        if tgt == e[0] and not e[4]['refs'] and len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна '
                    '(вказівника не знайдено).' % (len(blob) - e[2]))
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                app.rom[p + 1:p + 4] = target.to_bytes(3, 'big')
                k += 1
        return k

    def reprobe(self, app, e):
        x = bhc_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], 'bhc3', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = bhc_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], 'bhc3', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_BHC_SIG) >= 0


def scan_tables(rom, platform):
    return bhc_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return bhc_unpack(rom, e)


def pack(data, kind, meta):
    if not data:
        raise ValueError('Порожні дані.')
    return bhc_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'bhc3': BHCFmt}
