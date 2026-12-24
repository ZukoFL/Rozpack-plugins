"""Плагін Rozpack. Griptonite / EA: Harry Potter and the Prisoner of Azkaban, The Lord of the Rings:
The Return of the King (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Griptonite (GBA): Harry Potter and the Prisoner of Azkaban, LOTR: The Return of the King'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'hpgb': 'Harry Potter GBA: бітовий LZ (гамма-коди, RLE з таблицею байтів)',
           'hpgs': 'Harry Potter GBA: бітовий LZ без заголовка ресурсу (фони; лише заміна на місці)',
           'hpga': 'Harry Potter GBA: байтовий LZ/RLE (кадри спрайтів)',
           'hpfs': 'Griptonite GBA: набір кадрів спрайта (байтовий LZ/RLE, RLE BIOS, сирі)'}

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
def dec(r,o,maxout=0x40000,trace=None):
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


def gbits(v):
    k=v.bit_length()-1
    return 14 if k>=7 else 2*k+1
def gput(w,v):
    k=v.bit_length()-1
    if k>=7:
        w.put(0x7f,7);w.put(v&0x7f,7)
    else:
        w.put((1<<k)-1,k);w.put(0,1);w.put(v&((1<<k)-1),k)
class BW:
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
        return gbits(tidx[c]) if c in tidx else 14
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
                v=b3+3+gbits(cnt-1)+fb+cost[i+cnt]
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
            gb=gbits(g)+b2+8+b3
            for l in range(3,L+1):
                v=gb+gbits(l-1)+cost[i+l]
                if v<best: best,b=v,('m',l,dd)
        cost[i]=best;ch[i]=b
    w=BW()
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
    fillb=lambda c: gbits(tidx[c]) if c in tidx else 14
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
                opts.append((b3+3+gbits(cnt-1)+fb,cnt,('r',cnt)))
            if run[i]>128:
                cnt=min(run[i],0xFF00);opts.append((b3+3+14+1+gbits(((cnt-1)>>8)+1)+fb,cnt,('R',cnt)))
        for L,dd in (M[i] or ()):
            if dd>maxd: continue
            if dd<=256: opts.append((b3+2+8,2,('m2',dd)))
            hi=(dd-1)>>8;g=(hi>>b2)+1
            if g>254: continue
            gb=gbits(g)+b2+8+b3
            for l in range(3,L+1): opts.append((gb+gbits(l-1),l,('m',l,dd)))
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
    w=BW();i=0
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
        x = dec(r, t + 4, sz + 16)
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


def hp_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    out = []
    res_streams = set()
    for t in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if t + 8 > n:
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
                x = dec(r, o, 0x20000)
                if x and len(x[0]) >= 64 and not len(x[0]) % 2 and (len(x[0]) % 32 == 0 or x[1] < len(x[0]) * 0.9):
                    out.append([o, len(x[0]), x[1], 'hpgs', {'n': len(x[0]), 'fl': 0, 'hint': list(r[o:o + 4]),
                                                            'T': bytes(x[2]).hex(), 'room': x[1]}])
                    o += (x[1] + 3) & ~3
                    continue
        o += 4
    out.sort()
    return out


_FS_CODES = (b'BLRE', b'BLRP', b'BLRJ', b'BLRD', b'BLRF', b'BLRS', b'BLRI')


def _fs_frames(r, p0, p1):
    """Кадри набору: [(поз. запису, тип, зсув, розмір, довжина стисненого)] або None."""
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
        if not sz or sz % 32 or sz > 0x2000 or do & 3 or p0 + do >= n:
            return None
        if fl & 0x40:
            x = decA(r, p0 + do, sz)
            if not x or len(x[0]) != sz:
                return None
            fr.append((q, 'a', do, sz, x[1]))
        elif fl & 0x20:
            b = bios_probe(r, p0 + do, 0x40000, strict=False)
            if not b or b[2] != 'rle' or b[0] != sz:
                return None
            fr.append((q, 'r', do, sz, b[1]))
        else:
            fr.append((q, 'w', do, sz, sz))
    return fr


def fs_scan(rom):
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
                fr = _fs_frames(r, p0, p1)
                found[key] = fr
                if fr:
                    refs[key] = [4 * (i - 1)]
        prev = w
    out = []
    for (p0, p1), fr in found.items():
        if not fr or not any(f[1] in 'ar' for f in fr):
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
        out.append([p0, tot, room, 'hpfs', {'p1': p1, 'refs': tuple(refs[(p0, p1)]),
                                            'fr': [[f[1], f[3]] for f in uniq]}])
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
    fr = _fs_frames(r, e[0], m['p1'])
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



class HPFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return dlg.entry[3] == 'hpgs'

    def in_place_why(self, dlg):
        return 'на фон указує опис фону зсувом, а не вказівник'


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_HP_SIG) >= 0


def scan_tables(rom, platform):
    if not detect(rom, platform):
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


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'hpfs':
        return fs_unpack(rom, e)
    if e[3] == 'hpgs':
        x = dec(rom, e[0], 0x20000)
        return (x[0], max(x[1], e[2])) if x else None
    x = hp_unpack(rom, e[0])
    if not x:
        return None
    return x[0], max(x[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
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


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'hpfs':
        return None
    if kind == 'hpgs':
        x = dec(rom, off, 0x20000)
        return (len(x[0]), x[1]) if x else None
    x = hp_unpack(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'hpgb': HPFmt, 'hpgs': HPFmt, 'hpga': HPFmt, 'hpfs': FSFmt}
