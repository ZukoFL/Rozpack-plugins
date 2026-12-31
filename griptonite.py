# -*- coding: utf-8 -*-
"""Плагін Rozpack. Griptonite Games (GBA): Pucrunch і набори кадрів спрайтів (The Lord of the Rings: The Two Towers);
власні LZ Harry Potter and the Prisoner of Azkaban і The Lord of the Rings: The Return of the King
(колишній harry_potter_gba.py).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Griptonite Games (GBA): LOTR: The Two Towers, The Return of the King, Harry Potter and the Prisoner of Azkaban, LEGO Star Wars'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'pucr': 'Griptonite: Pucrunch (LZ + RLE з гамма-кодами)',
           'hpgb': 'Griptonite: бітовий LZ (гамма-коди, RLE з таблицею байтів)',
           'hpgs': 'Griptonite: бітовий LZ без заголовка ресурсу (фони; лише заміна на місці)',
           'hpga': 'Griptonite: байтовий LZ/RLE (кадри спрайтів)',
           'hpfs': 'Griptonite: набір кадрів спрайта (байтовий LZ/RLE, RLE BIOS, сирі; The Return of the King, The Two Towers)',
           'hpgt': 'Griptonite: набір тайлів з кодами Хаффмана (The Third Age, LEGO Star Wars)',
           'hpec': 'Griptonite: кадри спрайтів поспіль (байтовий LZ/RLE, 007: Everything or Nothing)'}

# ============================== Pucrunch (The Two Towers) ==============================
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


def pu_detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_PU_SIG) >= 0


def pu_scan_tables(rom, platform):
    if platform != 'gba':
        return []
    out = pu_scan(rom)
    if bytes(rom).find(_TT_SIG) >= 0:
        import bisect
        taken = sorted((e[0], e[0] + e[2]) for e in out)
        st = [t[0] for t in taken]
        for e in fs_scan(rom, tt=True):
            k = bisect.bisect_right(st, e[0] + e[2] - 1) - 1
            if k >= 0 and taken[k][1] > e[0]:
                continue
            out.append(e)
        out.sort()
    return out


def pu_scan_full(rom, platform, opt):
    return []


def pu_unpack(rom, e):
    x = dec(rom, e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pu_pack(data, kind, meta):
    m = meta or {}
    data = bytes(data)
    if m.get('n') is not None and len(data) != m['n']:
        raise ValueError('Розмір має бути рівно %d байтів.' % m['n'])
    head = bytes.fromhex(m.get('head', ''))
    if len(head) < 16:
        raise ValueError('Немає заголовка блоку — відкрийте ROM заново.')
    return enc_esc(data, head)


def pu_probe_block(rom, off, kind, max_size, strict):
    x = dec(rom, off)
    return (len(x[0]), x[1]) if x else None


# ============ Harry Potter and the Prisoner of Azkaban, The Return of the King ============
# =====================================================================
#  Ресурси гри: [байт типу][розмір даних 24] + дані. Старший напівбайт першого байта: 0x80 — після
#  розпакування дельта-фільтр по 16-бітних словах (h[i] += h[i-1]); тип (молодші 3 біти напівбайта):
#  0 — без стиснення, 1–3 — LZ77/Huffman/RLE BIOS (заголовок ресурсу і є заголовком BIOS),
#  6 — бітовий потік 'hpgb', 7 — байтовий потік 'hpga'. На ресурси вказують звичайні вказівники, тож
#  блок (разом із 4-байтовим заголовком) можна переносити.
#  'hpgb' (розпаковувач гри — ARM у IWRAM): [розмір таблиці][код-втеча][біти зсуву][біти префікса p]
#  + таблиця байтів + 32-бітні слова, біти від старшого. Кожен крок: p бітів; якщо не втеча — це старші
#  біти літерала, далі 8−p бітів. Інакше гамма v: v ≥ 2 — повтор довжиною v+1 (гамма g = старша
#  частина зсуву + 1, ще «біти зсуву» і 8 бітів; g = 255 — кінець); v = 1: 0 → повтор довжиною 2 з
#  відстані до 256; 10 → літерал із префіксом-втечею і нова втеча; 11 → серія байта (гамма довжини,
#  байт із таблиці або прямо).
#  'hpga': байт c: 0 — кінець; 1…0x3F — c байтів як є; 0x40 | n — серія n+3; 0x80… — повтор
#  (довжина 3…33, відстань до 1023) або довга серія.
#  Плагін показує дані вже після дельта-фільтра (як їх бачить гра) і при вставці робить обернене.
#  Фони (тайли, карти) — такі самі бітові потоки, але без заголовка ресурсу і без вказівників (їх
#  знаходять описи фонів за зсувами): 'hpgs', лише заміна на місці, розмір даних той самий.
#  Ще плагін додає звичайні LZ77/RLE BIOS із вказівником, розмір яких не кратний 32.
#  The Return of the King: кадри персонажів — набори [вказівник на дані P0][вказівник на опис P1]…;
#  опис: [8 байтів][u16 к-сть кадрів]…, з +$0C — u16 зсуви записів кадрів (від +$0C); запис кадру:
#  [прапорці][0][u16 атрибути OBJ][u16 зсув даних від P0][u16 розмір тайлів]…; прапорець $40 — байтовий
#  LZ/RLE (як 'hpga', без заголовка, розпаковується прямо у VRAM півсловами — тож повтор з відстані 1
#  заборонено), $20 — RLE BIOS, інакше тайли як є. Плагін показує весь набір одним блоком 'hpfs'
#  (кадри підряд), при вставці складає дані наново (кожен кадр — з адреси, кратної 4) і переписує
#  зсуви в записах кадрів; набір можна й переносити (переписується вказівник P0).
# =====================================================================
_HP_SIG = bytes.fromhex('f65f2de924d04de204b090e4ff50a0e3')

class BR:
    def __init__(s,r,p): s.r=r;s.p=p;s.buf=0;s.n=0
    def bit(s):
        if s.n==0:
            s.buf=struct.unpack_from('<I',s.r,s.p)[0];s.p+=4;s.n=32
        s.n-=1
        return (s.buf>>s.n)&1
    def bits(s,k):
        v=0
        for _ in range(k): v=v*2+s.bit()
        return v
    def gamma(s):
        k=0
        while k<7 and s.bit()==1: k+=1
        return (1<<k)|s.bits(k)
def hp_dec(r,o,maxout=0x40000,trace=None):
    w=struct.unpack_from('<I',r,o)[0]
    b0=w&0xff;esc=(w>>8)&0xff;b2=(w>>16)&0xff;b3=(w>>24)&0xff
    if b0%4 or b3>8 or b0>128: return None
    T=r[o+4:o+4+b0]
    br=BR(r,o+4+b0);out=bytearray()
    try:
        while len(out)<maxout:
            pre=br.bits(b3)
            if pre!=esc:
                out.append(((pre<<(8-b3))|br.bits(8-b3))&0xff);continue
            v=br.gamma()
            if v==1:
                if br.bit()==0:
                    d=br.bits(8)+1;l=2
                elif br.bit()==0:
                    new=br.bits(b3);old=esc;esc=new
                    out.append(((old<<(8-b3))|br.bits(8-b3))&0xff);continue
                else:
                    g1=br.gamma();n=g1;fp=0
                    if g1>=0x80:
                        n=((g1<<1)|br.bit())&0xff;fp=br.gamma()-1
                    g=br.gamma()
                    if g<0x20:
                        if g-1>=len(T): return None
                        c=T[g-1]
                    else: c=((g<<3)|br.bits(3))&0xff
                    cnt=n+1+(fp<<8)
                    out+=bytes([c])*cnt;continue
            else:
                g=br.gamma()
                if g==0xff: return bytes(out),br.p-o,T
                fp=g-1
                if b2: fp=(fp<<b2)|br.bits(b2)
                fp=(fp<<8)|br.bits(8)
                d=fp+1;l=v+1
            if d>len(out): return None
            for _ in range(l): out.append(out[-d])
    except (struct.error,IndexError): return None
    return None
def decA(r,p,maxout=0x40000):
    s=p;out=bytearray()
    try:
        while True:
            c=r[p];p+=1
            if c==0: return bytes(out),p-s
            if c&0x80:
                b=r[p];p+=1;L=(b&0x1f)+2;d=(b>>5)|((c&0x7f)<<3)
                if L==2:
                    cnt=d+0x42;v=r[p];p+=1;out+=bytes([v])*cnt
                else:
                    if d<1 or d>len(out): return None
                    for _ in range(L): out.append(out[-d])
            elif c&0x40:
                cnt=(c&0x3f)+3;v=r[p];p+=1;out+=bytes([v])*cnt
            else:
                out+=r[p:p+c];p+=c
            if len(out)>maxout: return None
    except IndexError: return None


def hp_gbits(v):
    k=v.bit_length()-1
    return 14 if k>=7 else 2*k+1
def gput(w,v):
    k=v.bit_length()-1
    if k>=7:
        w.put(0x7f,7);w.put(v&0x7f,7)
    else:
        w.put((1<<k)-1,k);w.put(0,1);w.put(v&((1<<k)-1),k)
class HBW:
    def __init__(s): s.words=[];s.cur=0;s.n=0
    def put(s,v,k):
        for i in range(k-1,-1,-1):
            s.cur=(s.cur<<1)|((v>>i)&1);s.n+=1
            if s.n==32: s.words.append(s.cur);s.cur=0;s.n=0
    def done(s):
        if s.n: s.words.append(s.cur<<(32-s.n));s.cur=0;s.n=0
        return b''.join(struct.pack('<I',x) for x in s.words)
def matches(d,depth=128,win=0x10000):
    n=len(d);head={};prev=[-1]*n;M=[None]*n
    for i in range(n):
        if i+2<=n:
            k=d[i:i+2];j=head.get(k,-1);bl=1;cnt=0;lst=[];lim=min(256,n-i)
            while j>=0 and i-j<=win and cnt<depth:
                if bl<lim and d[j+bl]==d[i+bl] and d[j]==d[i]:
                    l=2
                    while l<lim and d[j+l]==d[i+l]: l+=1
                    if l>bl:
                        bl=l;lst.append((l,i-j))
                        if l==lim: break
                j=prev[j];cnt+=1
            M[i]=lst;prev[i]=head.get(k,-1);head[k]=i
    return M
def encode(d,b3,esc,b2,T,M):
    n=len(d);mask=(1<<b3)-1
    tidx={c:i+1 for i,c in enumerate(T[:31])}
    def fillbits(c):
        return hp_gbits(tidx[c]) if c in tidx else 14
    def litbits(c):
        return 8 if (c>>(8-b3) if b3 else 0)!=esc else b3+3+8
    run=[1]*n
    for i in range(n-2,-1,-1):
        if d[i]==d[i+1]: run[i]=run[i+1]+1
    INF=1<<60;cost=[INF]*(n+1);cost[n]=0;ch=[None]*n
    maxd=((253<<b2)|((1<<b2)-1))<<8|255
    for i in range(n-1,-1,-1):
        best=litbits(d[i])+cost[i+1];b=('l',)
        if run[i]>=2:
            fb=fillbits(d[i])
            for cnt in (min(run[i],128),2,run[i]) if run[i]<=128 else (128,2):
                pass
            # run counts 2..128 direct (n=cnt-1 in 1..127)
            lim=min(run[i],128)
            for cnt in range(2,lim+1):
                v=b3+3+hp_gbits(cnt-1)+fb+cost[i+cnt]
                if v<best: best,b=v,('r',cnt)
            if run[i]>128:
                # extended: n=((g1<<1)|bit)&0xff with g1>=0x80, fp=g2-1 -> cnt=n+1+(fp<<8)
                cnt=min(run[i],0xFF00)
                v=b3+3+14+1+16+fb+cost[i+cnt]
                if v<best: best,b=v,('R',cnt)
        for L,dd in (M[i] or ()):
            if dd>maxd: continue
            if dd<=256:
                v=b3+2+8+cost[i+2]
                if v<best: best,b=v,('m2',dd)
            hi=(dd-1)>>8;g=(hi>>b2)+1
            if g>254: continue
            gb=hp_gbits(g)+b2+8+b3
            for l in range(3,L+1):
                v=gb+hp_gbits(l-1)+cost[i+l]
                if v<best: best,b=v,('m',l,dd)
        cost[i]=best;ch[i]=b
    w=HBW()
    hdr=struct.pack('<BBBB',len(T),esc,b2,b3)
    def pre(): w.put(esc,b3)
    i=0
    while i<n:
        c=ch[i]
        if c[0]=='l':
            x=d[i];p=x>>(8-b3) if b3 else 0
            if p!=esc:
                w.put(x,8)
            else:
                pre();w.put(0,1);w.put(1,1);w.put(0,1);w.put(esc,b3);w.put(x&((1<<(8-b3))-1),8-b3)
            i+=1
        elif c[0] in 'rR':
            cnt=c[1];x=d[i]
            pre();w.put(0,1);w.put(1,1);w.put(1,1)
            if c[0]=='r': gput(w,cnt-1)
            else:
                m=cnt-1;fp=m>>8;nn=m&0xff
                # need g1>=0x80 with ((g1<<1)|bit)&0xff == nn
                g1=0x80|(nn>>1);gput(w,g1);w.put(nn&1,1);gput(w,fp+1)
            if x in tidx: gput(w,tidx[x])
            else: gput(w,32+(x>>3));w.put(x&7,3)
            i+=cnt
        elif c[0]=='m2':
            pre();w.put(0,1);w.put(0,1);w.put(c[1]-1,8);i+=2
        else:
            l,dd=c[1],c[2];f=dd-1;lo=f&0xff;hi=f>>8
            pre();gput(w,l-1);gput(w,(hi>>b2)+1)
            if b2: w.put(hi&((1<<b2)-1),b2)
            w.put(lo,8);i+=l
    pre();gput(w,2);gput(w,255)
    return hdr+bytes(T)+w.done()
def _unused_best_encode(d):
    import collections
    M=matches(d)
    runs=collections.Counter()
    i=0;n=len(d)
    while i<n:
        j=i
        while j<n and d[j]==d[i]: j+=1
        if j-i>=2: runs[d[i]]+=1
        i=j
    best=None
    for tsz in (4,8,16,28):
        T=[c for c,_ in runs.most_common(tsz)]
        while len(T)<tsz: T.append(0 if 0 not in T else max(set(range(256))-set(T)))
        for b3 in (0,1,2,3):
            pc=collections.Counter((x>>(8-b3)) if b3 else 0 for x in d)
            esc=min(range(1<<b3),key=lambda k:pc[k])
            for b2 in (0,1,2):
                z=encode(d,b3,esc,b2,bytes(T),M)
                if best is None or len(z)<len(best): best=z
    return best


def encode2(d,b3,esc0,b2,T,M):
    n=len(d);S=1<<b3
    tidx={c:i+1 for i,c in enumerate(T[:31])}
    fillb=lambda c: hp_gbits(tidx[c]) if c in tidx else 14
    pre=[(x>>(8-b3)) if b3 else 0 for x in d]
    run=[1]*n
    for i in range(n-2,-1,-1):
        if d[i]==d[i+1]: run[i]=run[i+1]+1
    INF=1<<60
    cost=[[0]*S for _ in range(n+1)]
    ch=[None]*n
    maxd=((253<<b2)|((1<<b2)-1))<<8|255
    esclit=b3+3+8
    for i in range(n-1,-1,-1):
        # non-literal options: list of (bits, length, token)
        opts=[]
        if run[i]>=2:
            fb=fillb(d[i])
            for cnt in range(2,min(run[i],128)+1):
                opts.append((b3+3+hp_gbits(cnt-1)+fb,cnt,('r',cnt)))
            if run[i]>128:
                cnt=min(run[i],0xFF00);opts.append((b3+3+14+1+hp_gbits(((cnt-1)>>8)+1)+fb,cnt,('R',cnt)))
        for L,dd in (M[i] or ()):
            if dd>maxd: continue
            if dd<=256: opts.append((b3+2+8,2,('m2',dd)))
            hi=(dd-1)>>8;g=(hi>>b2)+1
            if g>254: continue
            gb=hp_gbits(g)+b2+8+b3
            for l in range(3,L+1): opts.append((gb+hp_gbits(l-1),l,('m',l,dd)))
        nxt=cost[i+1];mn1=min(nxt);arg1=nxt.index(mn1)
        row=[0]*S;chr_=[None]*S;p=pre[i]
        for e in range(S):
            if p!=e: best=8+nxt[e];b=('l',)
            else: best=esclit+mn1;b=('L',arg1)
            for bits,l,tk in opts:
                v=bits+cost[i+l][e]
                if v<best: best,b=v,tk
            row[e]=best;chr_[e]=b
        cost[i]=row;ch[i]=chr_
    e=min(range(S),key=lambda k:cost[0][k]);esc0=e
    w=HBW();i=0
    while i<n:
        c=ch[i][e]
        if c[0]=='l': w.put(d[i],8);i+=1
        elif c[0]=='L':
            ne=c[1];w.put(e,b3);w.put(0,1);w.put(1,1);w.put(0,1);w.put(ne,b3);w.put(d[i]&((1<<(8-b3))-1),8-b3);e=ne;i+=1
        elif c[0] in 'rR':
            cnt=c[1];x=d[i];w.put(e,b3);w.put(0,1);w.put(1,1);w.put(1,1)
            if c[0]=='r': gput(w,cnt-1)
            else:
                m=cnt-1;fp=m>>8;nn=m&0xff;gput(w,0x80|(nn>>1));w.put(nn&1,1);gput(w,fp+1)
            if x in tidx: gput(w,tidx[x])
            else: gput(w,32+(x>>3));w.put(x&7,3)
            i+=cnt
        elif c[0]=='m2': w.put(e,b3);w.put(0,1);w.put(0,1);w.put(c[1]-1,8);i+=2
        else:
            l,dd=c[1],c[2];f=dd-1;lo=f&0xff;hi=f>>8
            w.put(e,b3);gput(w,l-1);gput(w,(hi>>b2)+1)
            if b2: w.put(hi&((1<<b2)-1),b2)
            w.put(lo,8);i+=l
    w.put(e,b3);gput(w,2);gput(w,255)
    return struct.pack('<BBBB',len(T),esc0,b2,b3)+bytes(T)+w.done()


def decA_enc(d, mind=1):
    """Оптимальний байтовий LZ/RLE для 'hpga' (mind — найменша відстань повтору)."""
    d = bytes(d)
    n = len(d)
    M = matches(d, depth=256, win=1023)
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]:
            run[i] = run[i + 1] + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    cost[n] = 1
    ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = INF
        b = None
        for k in range(1, min(63, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < best:
                best, b = v, ('l', k)
        r_ = run[i]
        for cnt in range(3, min(r_, 66) + 1):
            v = 2 + cost[i + cnt]
            if v < best:
                best, b = v, ('r', cnt)
        if r_ >= 0x42:
            cnt = min(r_, 0x42 + 1023)
            v = 3 + cost[i + cnt]
            if v < best:
                best, b = v, ('R', cnt)
        for L, dd in (M[i] or ()):
            if dd > 1023 or dd < mind:
                continue
            for l in range(3, min(L, 33) + 1):
                v = 2 + cost[i + l]
                if v < best:
                    best, b = v, ('m', l, dd)
        cost[i] = best
        ch[i] = b
    out = bytearray()
    i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'l':
            out.append(c[1])
            out += d[i:i + c[1]]
            i += c[1]
        elif c[0] == 'r':
            out += bytes((0x40 | (c[1] - 3), d[i]))
            i += c[1]
        elif c[0] == 'R':
            x = c[1] - 0x42
            out += bytes((0x80 | (x >> 3), (x & 7) << 5, d[i]))
            i += c[1]
        else:
            l, dd = c[1], c[2]
            out += bytes((0x80 | (dd >> 3), ((dd & 7) << 5) | (l - 2)))
            i += l
    out.append(0)
    return bytes(out)


def _delta(d, inv):
    h = list(struct.unpack('<%dH' % (len(d) // 2), d[:len(d) & ~1]))
    if inv:
        for i in range(len(h) - 1, 0, -1):
            h[i] = (h[i] - h[i - 1]) & 0xFFFF
    else:
        for i in range(1, len(h)):
            h[i] = (h[i] + h[i - 1]) & 0xFFFF
    return struct.pack('<%dH' % len(h), *h) + d[len(d) & ~1:]


def hp_unpack(r, t):
    """(дані після фільтра, довжина блоку, вид, параметри) або None."""
    if t + 8 > len(r):
        return None
    w = struct.unpack_from('<I', r, t)[0]
    typ = (w >> 4) & 7
    fl = w & 0x80
    sz = w >> 8
    if w & 0xF or not 0 < sz <= 0x40000:
        return None
    if typ == 6:
        x = hp_dec(r, t + 4, sz + 16)
        if not x or len(x[0]) != sz:
            return None
        d, cl = x[0], 4 + x[1]
        hw = struct.unpack_from('<I', r, t + 4)[0]
        par = {'hint': [hw & 0xFF, (hw >> 8) & 0xFF, (hw >> 16) & 0xFF, hw >> 24], 'T': bytes(x[2]).hex()}
        kind = 'hpgb'
    elif typ == 7:
        x = decA(r, t + 4, sz + 64)
        if not x or len(x[0]) != sz:
            return None
        d, cl = x[0], 4 + x[1]
        par = {}
        kind = 'hpga'
    else:
        return None
    if fl:
        d = _delta(d, False)
    par['fl'] = fl
    par['n'] = sz
    return d, cl, kind, par


def hpgb_pack(data, meta, bare=False):
    d = bytes(data)
    m = meta or {}
    fl = m.get('fl', 0)
    if fl:
        d = _delta(d, True)
    hint = m.get('hint') or [4, 1, 0, 2]
    T0 = bytes.fromhex(m.get('T', '')) or bytes(4)
    room = m.get('room')
    hdr = 0 if bare else 4
    fits = lambda z: room is not None and len(z) + hdr <= room
    # таблиці для серій: оригінальна і з найчастіших байтів серій (від частішого — коротший код)
    fc = {}
    i = 0
    while i < len(d):
        j = i
        while j < len(d) and d[j] == d[i]:
            j += 1
        if j - i >= 2:
            fc[d[i]] = fc.get(d[i], 0) + 1
        i = j
    order = sorted(fc, key=lambda c: -fc[c])
    Ts = [T0]
    for k in (4, 8, 12, 16, 20):
        T = order[:k]
        x = 0
        while len(T) < k:
            if x not in T:
                T.append(x)
            x += 1
        if bytes(T) not in Ts:
            Ts.append(bytes(T))
    best = None
    # етапи: параметри оригіналу зі швидким пошуком збігів → ретельніший пошук → перебір параметрів
    stages = [(256, [T0], [(hint[3], hint[2])]),
              (4096, [T0], [(hint[3], hint[2]), (2, 0), (1, 0), (0, 0)]),
              (4096, Ts, [(b3, b2) for b3 in (0, 1, 2, 3) for b2 in (0, 1, 2)])]
    Mc = {}
    for depth, tabs, pars in stages:
        if depth not in Mc:
            Mc[depth] = matches(d, depth=depth, win=0x40000)
        for T in tabs:
            for b3, b2 in pars:
                z = encode2(d, b3, 0, b2, T, Mc[depth])
                if best is None or len(z) < len(best):
                    best = z
                if fits(best):
                    break
            if fits(best):
                break
        if fits(best):
            break
    if bare:
        return best
    return struct.pack('<I', len(d) << 8 | 0x60 | fl) + best


def hpga_pack(data, meta):
    d = bytes(data)
    fl = (meta or {}).get('fl', 0)
    if fl:
        d = _delta(d, True)
    z = decA_enc(d)
    return struct.pack('<I', len(d) << 8 | 0x70 | fl) + z


# =====================================================================
#  Набори тайлів з кодами Хаффмана (The Lord of the Rings: The Third Age — тайли полів бою; LEGO Star Wars —
#  тайли рівнів, там кінець коду тайла часто спільний із початком наступного).
#  Ресурс: [a, 2][N, 2][список довжин — ресурс hpgb, a байтів][4 байти][таблиця 124h][біти].
#  Список: [N, 2] і для кожного тайла байт b — довжина коду тайла = b + 32 біти (FFh — далі
#  16-бітна довжина, старший байт першим); гра за ним рахує, з якого біта починається кожен
#  тайл. Таблиця: кількості кодів довжин 1..18, початки груп (18 байтів), символи (байти
#  тайла). Тайл — 32 символи; біти читаються зі слів, молодший першим; канонічні коди.
#  Розпаковувач — ARM у IWRAM (копія в ROM). Стискач будує нову таблицю для своїх даних.
# =====================================================================
_TP_REV = [format(i, '08b')[::-1] for i in range(256)]


def tp_parse(r, R):
    n = len(r)
    if R + 0x140 > n:
        return None
    a, N = struct.unpack_from('<HH', r, R)
    if not N or a < 8 or a & 3 or R + a + 8 + 0x124 > n or r[R + 4] not in (0x60, 0x70, 0xE0, 0xF0):
        return None
    x = hp_unpack(r, R + 4)
    if not x:
        return None
    lst = x[0]
    if len(lst) < 2 or (lst[0] | lst[1] << 8) != N:
        return None
    L = []
    i = 2
    while i < len(lst):
        b = lst[i]
        i += 1
        if b == 0xFF:
            if i + 2 > len(lst):
                return None
            L.append(lst[i] << 8 | lst[i + 1])
            i += 2
        else:
            L.append(b + 32)
    if len(L) < N:
        return None
    T = R + a + 8
    tab = r[T:T + 0x124]
    s = 0
    for l in range(18):
        if tab[0x12 + l] != s & 0xFF:
            return None
        s += tab[l]
    if not 1 <= s <= 256:
        return None
    nbits = sum(L[:N])
    if (T + 0x124) * 8 + nbits > n * 8:
        return None
    return a, N, L, T, x[2], x[3], nbits


def tp_decode(r, R, info=None):
    p = info or tp_parse(r, R)
    if not p:
        return None
    a, N, L, T, kind, par, nbits = p
    tab = r[T:T + 0x124]
    d0 = T + 0x124
    bits = ''.join([_TP_REV[b] for b in r[d0:d0 + (nbits + 7) // 8 + 64]])
    # таблиця кодів: рядок бітів → символ
    codes = {}
    code = 0
    k = 0
    for l in range(18):
        for j in range(tab[l]):
            codes[format(code + j, '0%db' % (l + 1))] = tab[0x24 + k]
            k += 1
        code = (code + tab[l]) << 1
    out = bytearray()
    st = 0
    end = 0
    for t in range(N):
        pos = st
        for _ in range(32):
            l = 1
            while True:
                c = codes.get(bits[pos:pos + l])
                if c is not None:
                    break
                l += 1
                if l > 18:
                    return None
            out.append(c)
            pos += l
        # LEGO Star Wars: кінець коду тайла може бути спільним із початком наступного (довжина в списку менша)
        if pos - st < L[t]:
            return None
        end = max(end, pos)
        st += L[t]
    return bytes(out), (d0 - R) + (max(end, st) + 7) // 8


def _tp_lens(freq, maxlen=18):
    import heapq
    syms = [s for s in range(256) if freq[s]]
    if len(syms) == 1:
        return {syms[0]: 1}
    f = list(freq)
    while True:
        h = [(f[s], i, [s]) for i, s in enumerate(syms)]
        heapq.heapify(h)
        Ln = dict.fromkeys(syms, 0)
        c = len(h)
        while len(h) > 1:
            x = heapq.heappop(h)
            y = heapq.heappop(h)
            for s in x[2] + y[2]:
                Ln[s] += 1
            c += 1
            heapq.heappush(h, (x[0] + y[0], c, x[2] + y[2]))
        if max(Ln.values()) <= maxlen:
            return Ln
        f = [(v >> 1) + 1 if v else 0 for v in f]


def tp_pack(data, meta):
    d = bytes(data)
    m = meta or {}
    N = m['N']
    if len(d) != N * 32:
        raise ValueError('Розмір має бути рівно %d байтів (%d тайлів по 32).' % (N * 32, N))
    freq = [0] * 256
    for c in d:
        freq[c] += 1
    Ln = _tp_lens(freq)
    order = sorted(Ln, key=lambda s: (Ln[s], s))
    cnt = [0] * 18
    for s in order:
        cnt[Ln[s] - 1] += 1
    tab = bytearray(0x124)
    tab[0:18] = bytes(cnt)
    acc = 0
    for l in range(18):
        tab[0x12 + l] = acc & 0xFF
        acc += cnt[l]
    for i, s in enumerate(order):
        tab[0x24 + i] = s
    code = {}
    c = 0
    k = 0
    for l in range(18):
        for j in range(cnt[l]):
            code[order[k]] = format(c + j, '0%db' % (l + 1))
            k += 1
        c = (c + cnt[l]) << 1
    parts = []
    lens = []
    for t in range(N):
        cur = d[32 * t:32 * t + 32]
        k = 0
        if t + 1 < N:
            # кінець тайла, що збігається з початком наступного, не пишемо вдруге (так робить і LEGO Star Wars):
            # розпаковувач дочитає ці символи з бітів наступного тайла
            nx = d[32 * t + 32:32 * t + 64]
            for kk in range(31, 0, -1):
                # довжина в списку не може бути меншою за 32 біти
                if cur[32 - kk:] == nx[:kk] and sum(len(code[x]) for x in cur[:32 - kk]) >= 32:
                    k = kk
                    break
        sbits = ''.join([code[x] for x in cur[:32 - k]])
        parts.append(sbits)
        lens.append(len(sbits))
    bits = ''.join(parts)
    bits += '0' * (-len(bits) % 32)
    stream = bytes(int(bits[i:i + 8][::-1], 2) for i in range(0, len(bits), 8))
    lst = bytearray(struct.pack('<H', N))
    for v in lens + m.get('extra', []):
        if v - 32 < 0xFF:
            lst.append(v - 32)
        else:
            lst += bytes((0xFF, v >> 8, v & 0xFF))
    if m.get('lk') == 'hpga':
        z = hpga_pack(bytes(lst), {'fl': 0})
    else:
        z = hpgb_pack(bytes(lst), {'fl': 0, 'hint': m.get('hint'), 'T': m.get('T', '')})
    z += bytes(-len(z) % 4)
    if len(z) > 0xFFFF:
        raise ValueError('Список довжин завеликий')
    return struct.pack('<HH', len(z), N) + z + bytes.fromhex(m.get('x', '00000000')) + bytes(tab) + stream


def tp_scan(r, targets):
    out = []
    for R in targets:
        if R + 8 > len(r):
            continue
        a, N = struct.unpack_from('<HH', r, R)
        if not N or a < 8 or a & 3 or r[R + 4] not in (0x60, 0x70, 0xE0, 0xF0):
            continue
        p = tp_parse(r, R)
        if not p:
            continue
        a, N, L, T, kind, par, nbits = p
        # швидка перевірка: перші тайли мають розпакуватися рівно у свої довжини
        q = tp_decode(r, R, (a, min(N, 4), L, T, kind, par, sum(L[:min(N, 4)])))
        if not q:
            continue
        cl = (T + 0x124 - R) + (nbits + 7) // 8
        cl = (cl + 3) & ~3
        out.append([R, N * 32, min(cl, len(r) - R), 'hpgt',
                    {'N': N, 'extra': L[N:], 'x': r[R + a + 4:R + a + 8].hex(), 'lk': kind,
                     'hint': par.get('hint'), 'T': par.get('T', '')}])
    return out


def hp_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    res_streams = set()
    targets = sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3})
    tps = tp_scan(r, targets)
    tpo = {e[0] for e in tps}
    out += tps
    for t in targets:
        if t + 8 > n or t in tpo:
            continue
        b0 = r[t]
        typ = (b0 >> 4) & 7
        if typ in (6, 7) and not b0 & 0xF:
            x = hp_unpack(r, t)
            if x:
                d, cl, kind, par = x
                e = (cl + 3) & ~3
                if t + e <= n and not any(r[t + cl:t + e]):
                    cl = e
                par['room'] = cl
                out.append([t, len(d), cl, kind, par])
                res_streams.add(t)
        elif b0 in (0x10, 0x30):
            sz = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
            if sz % 32 and sz >= 16:
                b = bios_probe(r, t, 0x40000, strict=True)
                if b and b[2] in ('lz77', 'rle') and b[0] == sz:
                    out.append([t, b[0], b[1], b[2], None])
    # потоки без заголовка ресурсу (фони): перебір за заголовком потоку
    taken = sorted((e[0], e[0] + e[2]) for e in out)
    import bisect
    starts = [x[0] for x in taken]
    o = 0
    while o < n - 8:
        b0, esc, b2, b3 = r[o], r[o + 1], r[o + 2], r[o + 3]
        if b0 and not b0 % 4 and b0 <= 32 and b3 <= 3 and esc < (1 << b3) and b2 <= 4 and (o - 4) not in res_streams:
            k = bisect.bisect_right(starts, o) - 1
            if k < 0 or taken[k][1] <= o:
                x = hp_dec(r, o, 0x20000)
                if x and len(x[0]) >= 64 and not len(x[0]) % 2 and (len(x[0]) % 32 == 0 or x[1] < len(x[0]) * 0.9):
                    out.append([o, len(x[0]), x[1], 'hpgs', {'n': len(x[0]), 'fl': 0, 'hint': list(r[o:o + 4]),
                                                            'T': bytes(x[2]).hex(), 'room': x[1]}])
                    o += (x[1] + 3) & ~3
                    continue
        o += 4
    out.sort()
    return out


# The Two Towers: кадри спрайтів — ті самі набори, що й у The Return of the King, але інший байтовий кодек
# (розпаковувач — ARM у IWRAM, у ROM копія з 0xB278): c = 0 — кінець; c & 0x80 — повтор довжиною
# b & 0x1F з відстані ((c & 0x7F) << 3) | (b >> 5) (b — наступний байт); c & 0x40 — серія c & 0x3F
# наступного байта; інакше c байтів як є. Розмір кадру — ширина·висота/2 (байти +2, +3 запису).
_TT_SIG = bytes.fromhex('802011e24900000a7f3001e20110dae41fe001e2a122a0e1832182e10c1087e0015062e0010015e30f00000a')


def decT(r, p, maxout=0x40000):
    s = p
    out = bytearray()
    try:
        while True:
            c = r[p]
            p += 1
            if c == 0:
                return bytes(out), p - s
            if c & 0x80:
                b = r[p]
                p += 1
                d = ((c & 0x7f) << 3) | (b >> 5)
                L = b & 0x1f
                if d < 1 or d > len(out):
                    return None
                for _ in range(L):
                    out.append(out[-d])
            elif c & 0x40:
                v = r[p]
                p += 1
                out += bytes([v]) * (c & 0x3f)
            else:
                out += r[p:p + c]
                p += c
            if len(out) > maxout:
                return None
    except IndexError:
        return None


def decT_enc(d, mind=3):
    """Оптимальний розбір для кодека The Two Towers (повтори з відстані ≥ 3, як в оригіналі:
    розпаковувач пише у VRAM півсловами)."""
    d = bytes(d)
    n = len(d)
    M = matches(d, depth=256, win=1023)
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]:
            run[i] = run[i + 1] + 1
    INF = 1 << 60
    cost = [INF] * (n + 1)
    cost[n] = 1
    ch = [None] * n
    for i in range(n - 1, -1, -1):
        best = INF
        b = None
        for k in range(1, min(63, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < best:
                best, b = v, ('l', k)
        for cnt in range(3, min(run[i], 63) + 1):
            v = 2 + cost[i + cnt]
            if v < best:
                best, b = v, ('r', cnt)
        for L, dd in (M[i] or ()):
            if dd > 1023 or dd < mind:
                continue
            for l in range(3, min(L, 31) + 1):
                v = 2 + cost[i + l]
                if v < best:
                    best, b = v, ('m', l, dd)
        cost[i] = best
        ch[i] = b
    out = bytearray()
    i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'l':
            out.append(c[1])
            out += d[i:i + c[1]]
            i += c[1]
        elif c[0] == 'r':
            out += bytes((0x40 | c[1], d[i]))
            i += c[1]
        else:
            l, dd = c[1], c[2]
            out += bytes((0x80 | (dd >> 3), ((dd & 7) << 5) | l))
            i += l
    out.append(0)
    return bytes(out)


_FS_CODES = (b'BLRE', b'BLRP', b'BLRJ', b'BLRD', b'BLRF', b'BLRS', b'BLRI')


def _fs_frames(r, p0, p1, tt=False):
    """Кадри набору: [(поз. запису, тип, зсув, розмір, довжина стисненого)] або None.
    tt — варіант The Two Towers: розмір кадру = ширина·висота/2 (байти +2, +3 запису), кодек 't'."""
    n = len(r)
    if p1 + 16 > n:
        return None
    nf = struct.unpack_from('<H', r, p1 + 6)[0]
    if not 0 < nf <= 256 or p1 + 0xC + 2 * nf > n:
        return None
    offs = struct.unpack_from('<%dH' % nf, r, p1 + 0xC)
    fr = []
    for k in range(nf):
        q = p1 + 0xC + offs[k]
        if q + 8 > n:
            return None
        fl, _z, _at, do, sz = struct.unpack_from('<BBHHH', r, q)
        if tt:
            sz = r[q + 2] * r[q + 3] // 2
        if not sz or sz % 32 or sz > 0x2000 or (do & 3 and not tt) or p0 + do >= n:
            return None
        if fl & 0x40:
            x = decT(r, p0 + do, sz) if tt else decA(r, p0 + do, sz)
            if not x or len(x[0]) != sz:
                return None
            fr.append((q, 't' if tt else 'a', do, sz, x[1]))
        elif fl & 0x20:
            b = bios_probe(r, p0 + do, 0x40000, strict=False)
            if not b or b[2] != 'rle' or b[0] != sz:
                return None
            fr.append((q, 'r', do, sz, b[1]))
        else:
            fr.append((q, 'w', do, sz, sz))
    return fr


def fs_scan(rom, tt=False):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    lo, hi = 0x08000000, 0x08000000 + n
    found = {}
    refs = {}
    prev = 0
    for i, w in enumerate(a):
        if lo <= prev < hi and lo <= w < hi:
            p0, p1 = prev - lo, w - lo
            key = (p0, p1)
            if key in found:
                if found[key]:
                    refs[key].append(4 * (i - 1))
            else:
                fr = _fs_frames(r, p0, p1, tt)
                found[key] = fr
                if fr:
                    refs[key] = [4 * (i - 1)]
        prev = w
    out = []
    for (p0, p1), fr in found.items():
        if not fr or not any(f[1] in 'art' for f in fr):
            continue
        end = max(f[2] + f[4] for f in fr)
        room = (end + 3) & ~3
        if p0 + room > n or (p0 < p1 < p0 + room):
            continue
        uniq = []
        for f in fr:
            if f[2] not in [u[2] for u in uniq]:
                uniq.append(f)
        uniq.sort(key=lambda f: f[2])
        tot = sum(f[3] for f in uniq)
        m = {'p1': p1, 'refs': tuple(refs[(p0, p1)]), 'fr': [[f[1], f[3]] for f in uniq]}
        if tt:
            m['tt'] = 1
        out.append([p0, tot, room, 'hpfs', m])
    out.sort()
    res = []
    for e in out:
        if res and e[0] < res[-1][0] + res[-1][2]:
            continue
        res.append(e)
    return res


def fs_unpack(rom, e):
    r = bytes(rom)
    m = e[4] or {}
    fr = _fs_frames(r, e[0], m['p1'], bool(m.get('tt')))
    if not fr:
        return None
    uniq = {}
    for f in fr:
        uniq.setdefault(f[2], f)
    out = bytearray()
    end = 0
    for do in sorted(uniq):
        q, t, do, sz, cl = uniq[do]
        if t == 'a':
            out += decA(r, e[0] + do, sz)[0]
        elif t == 't':
            out += decT(r, e[0] + do, sz)[0]
        elif t == 'r':
            x = entry_decompress(r, [e[0] + do, sz, cl, 'rle', None])
            out += bytes(x)
        else:
            out += r[e[0] + do:e[0] + do + sz]
        end = max(end, do + cl)
    return bytes(out), max(end, e[2])


def fs_pack(data, meta):
    data = bytes(data)
    fr = meta['fr']
    if len(data) != sum(f[1] for f in fr):
        raise ValueError('Розмір має бути рівно %d байтів (усі кадри набору підряд).' % sum(f[1] for f in fr))
    out = bytearray()
    p = 0
    for t, sz in fr:
        d = data[p:p + sz]
        p += sz
        if t == 'a':
            z = decA_enc(d, 2)
        elif t == 't':
            z = decT_enc(d)
        elif t == 'r':
            z = rle_compress(d)
        else:
            z = d
        out += z
        out += b'\0' * (-len(out) & 3)
    return bytes(out)


def _fs_layout(blob, fr):
    """Зсуви кадрів у зібраному блоці (той самий порядок, що в fs_pack)."""
    offs = []
    p = 0
    for t, sz in fr:
        offs.append(p)
        if t == 'a':
            x = decA(blob, p, sz)
            cl = x[1]
        elif t == 't':
            cl = decT(blob, p, sz)[1]
        elif t == 'r':
            cl = bios_probe(blob, p, 0x40000, strict=False)[1]
        else:
            cl = sz
        p = (p + cl + 3) & ~3
    return offs


class FSFmt(Fmt):
    """Набір кадрів: зсуви кадрів у записах переписуються; перенесення — зі зміною вказівника на дані."""
    WARN_BIGGER = True

    def _refs(self, app, e):
        v = struct.pack('<I', 0x08000000 + e[0])
        return [q for q in (e[4] or {}).get('refs', ()) if bytes(app.rom[q:q + 4]) == v]

    def pointers(self, app, e):
        return self._refs(app, e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return fs_pack(data, e[4])

    def target_problem(self, dlg, tgt):
        if tgt & 3:
            return ('Набір кадрів має починатися з адреси, кратної 4.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if len(blob) > 0xFFFF:
            return ('Завеликий набір', 'Зсуви кадрів 16-бітні: стиснені дані мають бути коротші за 64 КБ.')
        p = self.target_problem(dlg, tgt)
        return ('Невдала адреса', p[0]) if p else None

    def update_tables(self, app, entry, blob, data_len):
        """Записати нові зсуви кадрів у записи (за старими зсувами — і для спільних кадрів)."""
        m = entry[4] or {}
        r = bytes(app.rom)
        nf = struct.unpack_from('<H', r, m['p1'] + 6)[0]
        offs = struct.unpack_from('<%dH' % nf, r, m['p1'] + 0xC)
        olds = sorted({struct.unpack_from('<H', r, m['p1'] + 0xC + o + 4)[0] for o in offs})
        new = _fs_layout(bytes(blob), m['fr'])
        mp = dict(zip(olds, new))
        for o in offs:
            q = m['p1'] + 0xC + o + 4
            od = struct.unpack_from('<H', r, q)[0]
            struct.pack_into('<H', app.rom, q, mp.get(od, od))

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for q in self._refs(app, entry):
            if q in ptrs:
                struct.pack_into('<I', app.rom, q, 0x08000000 + target)
                k += 1
        return k

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = fs_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), end - target, 'hpfs', entry[4]]] if x else []



def _eeprom16(rom):
    """ROM до 16 МБ із збереженнями EEPROM: рости далі не можна — там адреси EEPROM."""
    return len(rom) <= 0x1000000 and bytes(rom).find(b'EEPROM_V') >= 0


class HPFmt(Fmt):
    WARN_BIGGER = True

    def rom_limit(self, dlg):
        if _eeprom16(dlg.app.rom):
            return 0x1000000, '16 МБ (вище — адреси збережень EEPROM)'
        return None

    def in_place(self, dlg):
        return dlg.entry[3] == 'hpgs'

    def in_place_why(self, dlg):
        return 'на фон указує опис фону зсувом, а не вказівник'


def hp_detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_HP_SIG) >= 0


def hp_scan_tables(rom, platform):
    if not hp_detect(rom, platform):
        return []
    out = hp_scan(rom)
    if bytes(rom[0xAC:0xB0]) in _FS_CODES:
        taken = [(e[0], e[0] + e[2]) for e in out]
        import bisect
        taken.sort()
        st = [t[0] for t in taken]
        for e in fs_scan(rom):
            k = bisect.bisect_right(st, e[0] + e[2] - 1) - 1
            if k >= 0 and taken[k][1] > e[0]:
                continue                      # перекривається з уже знайденим блоком
            out.append(e)
        out.sort()
    return out


def hp_scan_full(rom, platform, opt):
    return []


def hp_unpack_e(rom, e):
    if e[3] == 'hpgt':
        return tp_decode(bytes(rom), e[0])
    if e[3] == 'hpfs':
        return fs_unpack(rom, e)
    if e[3] == 'hpgs':
        x = hp_dec(rom, e[0], 0x20000)
        return (x[0], max(x[1], e[2])) if x else None
    x = hp_unpack(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def hp_pack(data, kind, meta):
    if kind == 'hpgt':
        return tp_pack(data, meta)
    if kind == 'hpfs':
        return fs_pack(data, meta)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    if kind == 'hpgb':
        return hpgb_pack(data, meta)
    if kind == 'hpgs':
        return hpgb_pack(data, meta, bare=True)
    return hpga_pack(data, meta)


def hp_probe_block(rom, off, kind, max_size, strict):
    if kind == 'hpgt':
        x = tp_decode(bytes(rom), off)
        return (len(x[0]), x[1]) if x else None
    if kind == 'hpfs':
        return None
    if kind == 'hpgs':
        x = hp_dec(rom, off, 0x20000)
        return (len(x[0]), x[1]) if x else None
    x = hp_unpack(rom, off)
    return (len(x[0]), x[1]) if x else None


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return pu_detect(rom, platform) or hp_detect(rom, platform)


# =====================================================================
#  007: Everything or Nothing (BJBE). Кадри спрайтів — той самий байтовий LZ/RLE (decA; розпаковувач у IWRAM),
#  записи анімацій [тип][кадр][дані анімації][0] або [кадр][дані][0][тип] вказують на перший кадр, наступні
#  кадри лежать одразу за ним (вирівняні на 4, проміжок — нулі); гра знаходить їх не за довжиною потоку,
#  тож кожен кадр перепаковується у своє місце (решта — нулі). Блок — ланцюжок кадрів; лише на місці.
# =====================================================================
def _ec_ok(r, o, minsz=32):
    x = decA(r, o, 0x10000)
    if x and len(x[0]) >= minsz and len(x[0]) % 32 == 0 and x[1] <= len(x[0]) * 0.9:
        return x
    return None


_EC_CACHE = {}


def ec_scan(rom, others=()):
    r = bytes(rom)
    if r[0xac:0xb0] not in (b'BJBE', b'BJBP') or r.find(_HP_SIG) < 0:
        return []
    import zlib
    key = (len(r), zlib.crc32(r))
    if _EC_CACHE.get('k') == key:
        return [list(e[:4]) + [dict(e[4])] for e in _EC_CACHE['v']]
    n = len(r)
    A = array('I')
    A.frombytes(r[:n & ~3])
    if sys.byteorder != 'little':
        A.byteswap()
    N = len(A)
    lo, hi = 0x8000000, 0x8000000 + n
    bases = {}
    for i in range(1, N - 3):
        v = A[i]
        if lo <= v < hi and not v & 3 and lo <= A[i + 1] < hi and A[i + 2] == 0 and (A[i - 1] < 16 or A[i + 3] < 16):
            o = v - lo
            if o in bases:
                continue
            x = _ec_ok(r, o)
            if x:
                bases[o] = x
    ex = sorted(others)

    def clash(a, b):
        return any(x < b and a < y for x, y in ex)
    res = []
    used = set()
    for o in sorted(bases):
        if o in used or clash(o, o + bases[o][1]):
            continue
        fr = [(o, bases[o])]
        while True:
            p, x = fr[-1]
            e = p + x[1]
            a = (e + 3) & ~3
            if any(r[e:a]) or a in bases or a in used:
                break
            y = _ec_ok(r, a, 64)
            if not y or clash(a, a + y[1]):
                break
            fr.append((a, y))
        # місце кожного кадру — до початку наступного (останнього — до вирівняного кінця)
        meta = []
        for k, (p, x) in enumerate(fr):
            slot = (fr[k + 1][0] if k + 1 < len(fr) else ((p + x[1] + 3) & ~3)) - p
            meta.append([p - o, len(x[0]), slot])
            used.add(p)
        tot = sum(m[1] for m in meta)
        room = meta[-1][0] + meta[-1][2]
        res.append([o, tot, room, 'hpec', {'fr': meta}])
    # ланцюжки не повинні перетинатися
    res.sort()
    out = []
    end = -1
    for e in res:
        if e[0] < end:
            continue
        out.append(e)
        end = e[0] + e[2]
    _EC_CACHE['k'] = key
    _EC_CACHE['v'] = out
    return [list(e[:4]) + [dict(e[4])] for e in out]


def ec_unpack(rom, e):
    r = bytes(rom)
    out = bytearray()
    for off, sz, slot in e[4]['fr']:
        x = decA(r, e[0] + off, 0x10000)
        if not x or len(x[0]) != sz:
            return None
        out += x[0]
    return bytes(out), e[2]


def ec_pack(data, meta):
    fr = meta['fr']
    if len(data) != sum(f[1] for f in fr):
        raise ValueError('розмір даних має бути рівно %d байтів (кадри: %s)' % (
            sum(f[1] for f in fr), ', '.join(str(f[1]) for f in fr)))
    out = bytearray()
    q = 0
    for k, (off, sz, slot) in enumerate(fr):
        z = decA_enc(bytes(data[q:q + sz]), 2)
        q += sz
        if len(z) > slot:
            raise ValueError('кадр %d (з %d) після стиснення займає %d байтів, а місця лише %d — спростіть цей кадр'
                             % (k + 1, len(fr), len(z), slot))
        out += z + bytes(slot - len(z))
    return bytes(out)


class ECFmt(Fmt):
    """Ланцюжок кадрів 007 EoN: кожен кадр — у своє місце, лише на місці."""

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'кадри лежать поспіль і гра знаходить їх за місцем, тож ланцюжок замінюється лише на місці'

    def in_place_err(self, dlg):
        return 'кадри лежать поспіль і гра знаходить їх за місцем, тож ланцюжок можна лише замінити на місці.'

    def meta_lines(self, app, e):
        fr = (e[4] or {}).get('fr', [])
        return ['кадрів у ланцюжку: %d (розміри: %s байтів)' % (len(fr), ', '.join(str(f[1]) for f in fr[:12])
                                                               + (' …' if len(fr) > 12 else ''))]

    def pack_for(self, rom, e, data):
        x = ec_unpack(rom, e)
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return ec_pack(data, e[4])


def scan_tables(rom, platform):
    out = []
    if pu_detect(rom, platform):
        out += pu_scan_tables(rom, platform)
    if hp_detect(rom, platform):
        out += hp_scan_tables(rom, platform)
        if bytes(rom[0xac:0xb0]) in (b'BJBE', b'BJBP'):
            out += ec_scan(rom, [(e[0], e[0] + e[2]) for e in out])
    return out


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'hpec':
        return ec_unpack(rom, e)
    return pu_unpack(rom, e) if e[3] == 'pucr' else hp_unpack_e(rom, e)


def pack(data, kind, meta):
    if kind == 'hpec':
        return ec_pack(data, meta)
    return pu_pack(data, kind, meta) if kind == 'pucr' else hp_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'hpec':
        return None
    if kind == 'pucr':
        return pu_probe_block(rom, off, kind, max_size, strict)
    return hp_probe_block(rom, off, kind, max_size, strict)


BEHAVIORS = {'pucr': PUFmt, 'hpgb': HPFmt, 'hpgs': HPFmt, 'hpga': HPFmt, 'hpfs': FSFmt, 'hpgt': HPFmt, 'hpec': ECFmt}
