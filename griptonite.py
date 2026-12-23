# -*- coding: utf-8 -*-
"""Плагін Rozpack. Griptonite Games (GBA): стиснення Pucrunch (The Lord of the Rings: The Two Towers).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Griptonite Games (GBA): Pucrunch (The Lord of the Rings: The Two Towers)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'pucr': 'Griptonite: Pucrunch (LZ + RLE з гамма-кодами)'}

# =====================================================================
#  Графіку (фони, екрани, спрайти) стиснено варіантом Pucrunch (Pasi Ojala). Розпаковувач — ARM у IWRAM
#  (у ROM копія лежить з 0x264), пише просто у VRAM півсловами.
#  Заголовок: [2 байти, гра не читає]["pu"][2 байти][escape][2][біти escape][maxGamma][1<<(maxGamma-1)]
#  [додаткові біти відстані][2][кількість рангів][ранги…], далі біти (старший перший).
#  Команди після escape-коду: гамма-код довжини ≥2 — LZ (гамма старшої частини відстані + додаткові
#  біти + 8 біт; гамма = 2·(1<<(maxGamma-1))−1 — кінець); 1 0 — LZ довжини 2 (відстань ≤ 256);
#  1 1 0 — новий escape і літерал; 1 1 1 — RLE (довжина гаммою, байт — ранг або гамма + 3 біти).
#  Пакувальник шукає оптимальний розбір і сам перемикає escape-коди, тож потік виходить приблизно
#  таким, як в оригіналі. Блок із вказівником (32-бітним) можна переносити; без вказівника — лише на місці.
# =====================================================================
_PU_SIG = bytes.fromhex('ff5f2de944d04de200a0a0e30241a0e3060451e30100003a010011e3')

class Bits:
    def __init__(s,r,p): s.r=r; s.p=p; s.buf=0; s.n=0
    def bit(s):
        if s.n==0:
            s.buf=s.r[s.p]; s.p+=1; s.n=8
        s.n-=1
        return (s.buf>>s.n)&1
    def bits(s,k):
        v=0
        for _ in range(k): v=(v<<1)|s.bit()
        return v
def gamma(b,maxg):
    k=0
    while k<maxg-1:
        if not b.bit(): break
        k+=1
    return (1<<k)|b.bits(k)
def hdr(r,o):
    esc=r[o+6]; eb=r[o+9]; mg=r[o+10]; t14=r[o+11]; xb=r[o+12]; nr=r[o+15]
    ranks=r[o+16:o+16+nr]
    return esc,eb,mg,t14,xb,ranks,o+16+nr
def dec(r,o,maxout=0x40000):
    try:
        esc,eb,mg,t14,xb,ranks,p=hdr(r,o)
        if eb>8 or not 2<=mg<=15 or t14!=(1<<(mg-1)) or xb>8: return None
        b=Bits(r,p); out=bytearray()
        eof=2*t14-1
        while True:
            v=b.bits(eb)
            if v!=esc:
                out.append(((v<<(8-eb))|b.bits(8-eb))&255)
            else:
                g=gamma(b,mg)
                if g>=2:
                    g2=gamma(b,mg)
                    if g2==eof: break
                    ph=((g2-1)<<xb)|b.bits(xb)
                    low=b.bits(8); L=g+1
                elif not b.bit():
                    ph=0; low=b.bits(8); L=2
                elif not b.bit():
                    old=esc; esc=b.bits(eb); out.append(((old<<(8-eb))|b.bits(8-eb))&255); continue
                else:
                    g2=gamma(b,mg); hi=0
                    if g2>=t14:
                        g2=(g2<<(9-mg))|b.bits(9-mg)  # sp+0x1c = 9-mg bits
                        hi=gamma(b,mg)-1
                    rk=gamma(b,mg)
                    if rk<0x20: val=ranks[rk-1]
                    else: val=((rk<<3)|b.bits(3))&255
                    n=(g2+1)+(hi<<8)
                    out+=bytes([val])*n
                    if len(out)>maxout: return None
                    continue
                d=(ph+1)*256-low
                if d>len(out) or d<=0: return None
                for _ in range(L): out.append(out[-d])
            if len(out)>maxout: return None
        return bytes(out), b.p-o
    except IndexError: return None

class BW:
    def __init__(s): s.out=bytearray(); s.acc=0; s.n=0
    def bits(s,v,k):
        for i in range(k-1,-1,-1):
            s.acc=(s.acc<<1)|((v>>i)&1); s.n+=1
            if s.n==8: s.out.append(s.acc); s.acc=0; s.n=0
    def done(s):
        if s.n: s.out.append(s.acc<<(8-s.n)); s.acc=0; s.n=0
        return bytes(s.out)
def gbits(v,maxg):
    k=v.bit_length()-1
    pre=(1<<k)-1  # k ones
    if k<maxg-1: return [(pre<<1,k+1),(v&((1<<k)-1),k)]
    return [(pre,k),(v&((1<<k)-1),k)]
def glen(v,maxg):
    k=v.bit_length()-1
    return k+(1 if k<maxg-1 else 0)+k

def enc_opt(data,head,tries=4096):
    esc=head[6]; eb=head[9]; mg=head[10]; t14=head[11]; xb=head[12]; nr=head[15]
    ranks=list(head[16:16+nr]); rpos={}
    for _i,_v in enumerate(ranks[:31]): rpos.setdefault(_v,_i+1)
    maxL=(1<<mg); eof=2*t14-1
    maxph=((eof-1)<<xb)-1+(1<<xb) if False else (((eof-2)<<xb)|((1<<xb)-1))
    maxd=(maxph+1)*256
    n=len(data)
    GL=[0]*(1<<16)
    def glen(v):
        k=v.bit_length()-1
        return k+(1 if k<mg-1 else 0)+k
    lowmask=(1<<(8-eb))-1
    def litc(v): return 8 if (v>>(8-eb))!=esc else 2*eb+3+(8-eb)+glen(1)-1
    def valc(v): return glen(rpos[v]) if v in rpos else glen(32+(v>>3))+3
    def lzc(L,d):
        if L==2: return eb+glen(1)+1+8
        ph=(d-1)>>8
        return eb+glen(L-1)+glen((ph>>xb)+1)+xb+8
    def rlec(m,v):
        if m-1<t14: return eb+glen(1)+2+glen(m-1)+valc(v)
        hi=(m-1)//256-1; x=m-1-hi*256
        return eb+glen(1)+2+glen(x>>(9-mg))+(9-mg)+glen(hi+1)+valc(v)
    # runs
    run=[1]*n
    for i in range(n-2,-1,-1):
        if data[i]==data[i+1]: run[i]=run[i+1]+1
    INF=1<<60
    cost=[INF]*(n+1); cost[0]=0; how=[None]*(n+1)
    headt={}; prev=[-1]*n
    for i in range(n):
        ci=cost[i]
        if ci>=INF: continue
        # literal
        c=ci+litc(data[i])
        if c<cost[i+1]: cost[i+1]=c; how[i+1]=('l',)
        # rle
        r=run[i]
        if r>=2:
            v=data[i]
            top=min(r,t14)
            for m in range(2,top+1):
                c=ci+rlec(m,v)
                if c<cost[i+m]: cost[i+m]=c; how[i+m]=('r',m)
            if r-1>=256:
                for m in sorted({r, 257, 513, 769, (r//256)*256+1}):
                    if 257<=m<=r:
                        c=ci+rlec(m,v)
                        if c<cost[i+m]: cost[i+m]=c; how[i+m]=('r',m)
        # L=2 short
        if i+1<n:
            for dd in range(1,min(256,i)+1):
                if data[i-dd]==data[i] and data[i-dd+1]==data[i+1]:
                    c=ci+lzc(2,dd)
                    if c<cost[i+2]: cost[i+2]=c; how[i+2]=('z',2,dd)
                    break
        # longer
        if i+3<=n:
            key=data[i:i+3]; j=headt.get(key,-1); t=tries; bestl=2
            while j>=0 and t:
                d=i-j
                if d>maxd: break
                l=3
                lim=min(maxL,n-i)
                while l<lim and data[j+l]==data[i+l]: l+=1
                if l>bestl:
                    for L in range(bestl+1,l+1):
                        c=ci+lzc(L,d)
                        if c<cost[i+L]: cost[i+L]=c; how[i+L]=('z',L,d)
                    bestl=l
                    if l==lim: break
                j=prev[j]; t-=1
            prev[i]=headt.get(key,-1); headt[key]=i
    # backtrack
    ops=[]; p=n
    while p>0:
        h=how[p]
        if h[0]=='l': ops.append(('l',p-1)); p-=1
        elif h[0]=='r': ops.append(('r',p-h[1],h[1])); p-=h[1]
        else: ops.append(('z',p-h[1],h[1],h[2])); p-=h[1]
    ops.reverse()
    W=BW()
    def G(v):
        for a,k in gbits(v,mg):
            if k: W.bits(a,k)
    for op in ops:
        if op[0]=='l':
            v=data[op[1]]
            if (v>>(8-eb))!=esc: W.bits(v>>(8-eb),eb); W.bits(v&lowmask,8-eb)
            else: W.bits(esc,eb); G(1); W.bits(1,1); W.bits(0,1); W.bits(esc,eb); W.bits(v&lowmask,8-eb)
        elif op[0]=='r':
            m=op[2]; v=data[op[1]]
            W.bits(esc,eb); G(1); W.bits(1,1); W.bits(1,1)
            if m-1<t14: G(m-1)
            else:
                hi=(m-1)//256-1; x=m-1-hi*256
                G(x>>(9-mg)); W.bits(x&((1<<(9-mg))-1),9-mg); G(hi+1)
            if v in rpos: G(rpos[v])
            else: G(32+(v>>3)); W.bits(v&7,3)
        else:
            L,d=op[2],op[3]
            if L==2: W.bits(esc,eb); G(1); W.bits(0,1); W.bits(256-d,8)
            else:
                ph=(d-1)>>8; low=(ph+1)*256-d
                W.bits(esc,eb); G(L-1); G((ph>>xb)+1); W.bits(ph&((1<<xb)-1),xb); W.bits(low,8)
    W.bits(esc,eb); G(2); G(eof)
    return bytes(head)+W.done()

def enc_esc(data,head,tries=4096):
    eb=head[9]; mg=head[10]; t14=head[11]; xb=head[12]; nr=head[15]
    ranks=list(head[16:16+nr]); rpos={}
    for _i,_v in enumerate(ranks[:31]): rpos.setdefault(_v,_i+1)
    if eb>5:
        return enc_opt(data,head,tries)
    S=1<<eb
    maxL=(1<<mg); eof=2*t14-1
    maxph=(((eof-2)<<xb)|((1<<xb)-1)); maxd=(maxph+1)*256
    n=len(data)
    def glen(v):
        k=v.bit_length()-1
        return k+(1 if k<mg-1 else 0)+k
    lowmask=(1<<(8-eb))-1
    def valc(v): return glen(rpos[v]) if v in rpos else glen(32+(v>>3))+3
    LZC=[0]*(maxL+1)
    for L in range(3,maxL+1): LZC[L]=eb+glen(L-1)+8+xb
    def lzc(L,d):
        if L==2: return eb+glen(1)+1+8
        return LZC[L]+glen((((d-1)>>8)>>xb)+1)
    def rlec(m,v):
        if m-1<t14: return eb+glen(1)+2+glen(m-1)+valc(v)
        hi=(m-1)//256-1; x=m-1-hi*256
        return eb+glen(1)+2+glen(x>>(9-mg))+(9-mg)+glen(hi+1)+valc(v)
    esclit=eb+glen(1)+2+eb+(8-eb)
    run=[1]*n
    for i in range(n-2,-1,-1):
        if data[i]==data[i+1]: run[i]=run[i+1]+1
    INF=1<<40
    cost=[None]*(n+1); cmax=[INF]*(n+1)
    how=[None]*(n+1)
    cost[0]=[0]*S; cmax[0]=0; how[0]=[None]*S
    rS=range(S)
    def relax(j,ci,cmin,c,op):
        if cmin+c>=cmax[j]: return
        cj=cost[j]
        if cj is None:
            cost[j]=[x+c for x in ci]; how[j]=[op]*S; cmax[j]=max(cost[j]); return
        hj=how[j]; ch=False
        for e in rS:
            v=ci[e]+c
            if v<cj[e]: cj[e]=v; hj[e]=op; ch=True
        if ch: cmax[j]=max(cj)
    headt={}; prev=[-1]*n
    for i in range(n):
        ci=cost[i]
        if ci is None: continue
        cmin=min(ci)
        v=data[i]; top=v>>(8-eb)
        # plain literal (e != top)
        j=i+1
        cj=cost[j]
        if cj is None: cj=cost[j]=[INF]*S; how[j]=[None]*S
        hj=how[j]
        for e in rS:
            if e!=top:
                x=ci[e]+8
                if x<cj[e]: cj[e]=x; hj[e]=(1,1,0,e)
        # escaped literal from e==top to any e'
        x=ci[top]+esclit
        for e in rS:
            if x<cj[e]: cj[e]=x; hj[e]=(2,1,0,top)
        cmax[j]=max(cj)
        r=run[i]
        if r>=2:
            ms=list(range(2,min(r,t14)+1))
            if r-1>=256: ms+= [m for m in sorted({r,257,513,(r//256)*256+1}) if 257<=m<=r]
            for m in ms: relax(i+m,ci,cmin,rlec(m,v),(3,m,0,None))
        if i+1<n:
            w=data[i+1]
            for dd in range(1,min(256,i)+1):
                if data[i-dd]==v and data[i-dd+1]==w:
                    relax(i+2,ci,cmin,lzc(2,dd),(4,2,dd,None)); break
        if i+3<=n:
            key=data[i:i+3]; jj=headt.get(key,-1); t=tries; bestl=2
            lim=min(maxL,n-i)
            while jj>=0 and t:
                d=i-jj
                if d>maxd: break
                l=3
                while l<lim and data[jj+l]==data[i+l]: l+=1
                if l>bestl:
                    for L in range(bestl+1,l+1): relax(i+L,ci,cmin,lzc(L,d),(4,L,d,None))
                    bestl=l
                    if l==lim: break
                jj=prev[jj]; t-=1
            prev[i]=headt.get(key,-1); headt[key]=i
    cn=cost[n]; e=min(rS,key=lambda q:cn[q]); p=n; ops=[]
    while p>0:
        k,L,d,pe=how[p][e]
        if pe is None: pe=e
        ops.append((k,p-L,L,d,e,pe)); p-=L; e=pe
    ops.reverse()
    esc0=ops[0][5] if ops else 0
    h=bytearray(head); h[6]=esc0
    W=BW()
    def G(v):
        for a,k in gbits(v,mg):
            if k: W.bits(a,k)
    esc=esc0
    for k,pos,L,d,ecur,pe in ops:
        if k==1:
            v=data[pos]; W.bits(v>>(8-eb),eb); W.bits(v&lowmask,8-eb)
        elif k==2:
            v=data[pos]; W.bits(esc,eb); G(1); W.bits(1,1); W.bits(0,1); W.bits(ecur,eb); W.bits(v&lowmask,8-eb); esc=ecur
        elif k==3:
            m=L; v=data[pos]
            W.bits(esc,eb); G(1); W.bits(1,1); W.bits(1,1)
            if m-1<t14: G(m-1)
            else:
                hi=(m-1)//256-1; x=m-1-hi*256
                G(x>>(9-mg)); W.bits(x&((1<<(9-mg))-1),9-mg); G(hi+1)
            if v in rpos: G(rpos[v])
            else: G(32+(v>>3)); W.bits(v&7,3)
        else:
            if L==2: W.bits(esc,eb); G(1); W.bits(0,1); W.bits(256-d,8)
            else:
                ph=(d-1)>>8; low=(ph+1)*256-d
                W.bits(esc,eb); G(L-1); G((ph>>xb)+1); W.bits(ph&((1<<xb)-1),xb); W.bits(low,8)
    W.bits(esc,eb); G(2); G(eof)
    return bytes(h)+W.done()


def pu_head(r, o):
    nr = r[o + 15]
    return bytes(r[o:o + 16 + nr])


def pu_scan(rom):
    r = bytes(rom)
    if r.find(_PU_SIG) < 0:
        return []
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    cand = {}
    p = r.find(b'pu')
    while p >= 0:
        o = p - 2
        if o >= 0 and not o & 3 and r[o + 10] in range(2, 16) and r[o + 11] == 1 << (r[o + 10] - 1):
            x = dec(r, o)
            if x and len(x[0]) >= 32:
                cand[o] = x
        p = r.find(b'pu', p + 1)
    refs = {}
    for i, w in enumerate(a):
        t = w - 0x08000000
        if t in cand:
            refs.setdefault(t, []).append(i * 4)
    out = []
    last = -1
    for o in sorted(cand):
        if o < last:
            continue
        x = cand[o]
        out.append([o, len(x[0]), x[1], 'pucr', {'n': len(x[0]), 'head': pu_head(r, o).hex(),
                                                 'refs': tuple(refs.get(o, ()))}])
        last = o + x[1]
    return out


class PUFmt(Fmt):
    WARN_BIGGER = True

    def _refs(self, e):
        return list((e[4] or {}).get('refs', ()))

    def pointers(self, app, e):
        return self._refs(e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def in_place_why(self, dlg):
        return 'вказівника на блок не знайдено (гра бере його за зсувом у власних даних)'

    def repoint(self, app, entry, target, ptrs):
        for p in ptrs:
            struct.pack_into('<I', app.rom, p, 0x08000000 + target)
        return len(ptrs)

    def reprobe(self, app, e):
        x = dec(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'pucr', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = dec(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs) if ptrs else (m.get('refs', ()) if target == entry[0] else ())
        return [[target, len(x[0]), x[1], 'pucr', m]]


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_PU_SIG) >= 0


def scan_tables(rom, platform):
    return pu_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = dec(rom, e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    m = meta or {}
    data = bytes(data)
    if m.get('n') is not None and len(data) != m['n']:
        raise ValueError('Розмір має бути рівно %d байтів.' % m['n'])
    head = bytes.fromhex(m.get('head', ''))
    if len(head) < 16:
        raise ValueError('Немає заголовка блоку — відкрийте ROM заново.')
    return enc_esc(data, head)


def probe_block(rom, off, kind, max_size, strict):
    x = dec(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'pucr': PUFmt}
