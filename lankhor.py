# -*- coding: utf-8 -*-
"""Плагін Rozpack. Lankhor (Mega Drive): картинки з серій пікселів — Formula One (Domark).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Lankhor (MD): Formula One — картинки з серій пікселів'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'lkpc': 'Formula One: картинка з прямокутників (серії пікселів у 18 порядках обходу)'}

# =====================================================================
#  Formula One (USA) MD. Картинка (заставки, меню, подіум, шрифти, аркуші спрайтів) — це [байт][n][палітра 32 байти]
#  і n прямокутників: [слово l0][слово l1][x][y][байт op][байт прапорці][w][h] + дані. Пікселі прямокутника
#  ((w+2)&~1) × (h+1) обходяться в одному з 18 порядків (op: рядки/стовпці «змійкою», смуги по 1–6 рядків
#  чи 2/4 стовпці, шахові пари, діагоналі) і кодуються серіями: довжини серій — ніббли (15 = додай і читай
#  далі), колір кожної серії — ніббл. Ділянка кольорів (l0) може бути стиснута повторами шаблонів нібблів
#  (прапорець 1), ділянка довжин (l1) — повторами шаблонів байтів (прапорець 2). Розпаковувач $0D18F0 малює
#  у буфер екрана 320 px (кольори з переставленими бітами, таблиця $0D1AA2). Блок = уся картинка як тайли
#  320 px завширшки. Нові дані кодуються в тих самих прямокутниках; пікселі поза ними змінювати не можна.
# =====================================================================
def _lk_bandH(W,H,B,ck):
    out=[]
    for k,y0 in enumerate(range(0,H,B)):
        rows=list(range(y0,min(y0+B,H)))
        cols=list(range(W)) if k%2==0 else list(range(W-1,-1,-1))
        if not ck:
            for ci,x in enumerate(cols):
                ys=rows if ci%2==0 else rows[::-1]
                out+=[(x,y) for y in ys]
        else:
            ci=0
            while ci<len(cols):
                if ci+1<len(cols):
                    xa,xb=cols[ci],cols[ci+1]
                    for j,y in enumerate(rows): out.append((xa if j%2==0 else xb,y))
                    for j in range(len(rows)-1,-1,-1): out.append((xb if j%2==0 else xa,rows[j]))
                    ci+=2
                else:
                    out+=[(cols[ci],y) for y in rows]; ci+=1
    return out
def _lk_zig(W,H):
    out=[]
    for d in range(W+H-1):
        if d%2==0:
            for x in range(min(d,W-1),-1,-1):
                y=d-x
                if y<H: out.append((x,y))
        else:
            for x in range(max(0,d-H+1),min(d,W-1)+1):
                out.append((x,d-x))
    return out
def _lk_gen(kind,W,H):
    t=kind[0]
    if t=='row': return [(x,y) for y in range(H) for x in range(W)]
    if t=='col': return [(x,y) for x in range(W) for y in range(H)]
    if t=='zig': return _lk_zig(W,H)
    if t=='H': return _lk_bandH(W,H,kind[1] or H,kind[2])
    if t=='V': return [(x,y) for (y,x) in _lk_bandH(H,W,kind[1] or W,kind[2])]

OPK={1:('H',1,False),2:('H',0,False),3:('H',2,False),4:('V',2,False),5:('H',3,False),6:('V',4,False),7:('row',),8:('col',),
     9:('H',4,False),10:('H',6,False),11:('zig',),12:('H',2,True),13:('V',0,True),14:('V',2,True),15:('H',3,True),16:('V',4,True),
     17:('H',4,True),18:('H',6,True)}
REV=[int('{:04b}'.format(i)[::-1],2) for i in range(16)]
class Nib:
    def __init__(s,r,o): s.r=r; s.p=o; s.hi=True
    def get(s):
        b=s.r[s.p]
        if s.hi: s.hi=False; return b>>4
        s.hi=True; s.p+=1; return b&15
def _count(n):
    v=n.get()
    if v<15: return v-1
    d=0
    while True:
        v=n.get(); d+=v
        if v!=15: break
    d*=15; d+=n.get(); return d-1
def nib_rle_dec(r,o,ln):
    n=Nib(r,o); end=o+ln-1; out=[]
    while n.p<end:
        c5=_count(n); c4=_count(n)
        if c5<0 or c4<0: raise ValueError('cnt')
        save=(n.p,n.hi)
        for _ in range(c5+1):
            n.p,n.hi=save
            for _ in range(c4+1): out.append(n.get())
        if len(out)>200000: raise ValueError('big')
    return out
def byte_rle_dec(r,o,ln):
    n=Nib(r,o); end=o+ln-1; out=bytearray()
    while n.p<end:
        c5=_count(n); c4=_count(n)
        if c5<0 or c4<0: raise ValueError('cnt')
        if not n.hi: n.hi=True; n.p+=1
        pat=r[n.p:n.p+c4+1]
        out+=pat*(c5+1); n.p+=c4+1
        if len(out)>200000: raise ValueError('big')
    return out
def nibs_of(b):
    o=[]
    for x in b: o+= [x>>4,x&15]
    return o
def rec_decode(r,a):
    l0,l1,x,y=struct.unpack_from('>HHhh',r,a); op=r[a+8]; fl=r[a+9]; w,h=struct.unpack_from('>HH',r,a+10)
    s=(w+2)//2; W=2*s; H=h+1; d=a+14
    if op==0:
        px=nibs_of(r[d:d+s*H]); return x,y,W,H,px
    s2=d+l0+((l0+l1)&1)
    cols=nib_rle_dec(r,d,l0) if fl&1 else nibs_of(r[d:d+l0])
    runs=nibs_of(byte_rle_dec(r,s2,l1)) if fl&2 else nibs_of(r[s2:s2+l1])
    order=_lk_gen(OPK[op],W,H)
    px=[0]*(W*H); ri=0; ci=0; k=0; total=W*H
    while k<total:
        L=0
        while True:
            v=runs[ri]; ri+=1; L+=v
            if v!=15: break
        c=cols[ci]; ci+=1
        if L==0: raise ValueError('L0')
        for _ in range(L):
            if k>=total: break
            xx,yy=order[k]; px[yy*W+xx]=c; k+=1
    return x,y,W,H,px
def pic_decode(r,p):
    n=r[p+1]; a=p+0x22; recs=[]
    for _ in range(n):
        l0,l1=struct.unpack_from('>HH',r,a)
        recs.append((a,rec_decode(r,a)))
        a+=(l0+l1+0xf)&~1
    return recs,a
def compose(recs,width=320):
    hmax=max(y+H for a,(x,y,W,H,px) in recs)
    scr=[0]*(width*hmax); cov=[False]*(width*hmax)
    for a,(x,y,W,H,px) in recs:
        for yy in range(H):
            for xx in range(W):
                X=(x&~1)+xx
                if X<width: scr[(y+yy)*width+X]=REV[px[yy*W+xx]]; cov[(y+yy)*width+X]=True
    return scr,cov,hmax

def _cnt_nibs(N):
    if N<1: raise ValueError('N')
    if N<15: return [N]
    S,t=divmod(N,15)
    o=[15]
    while S>=15: o.append(15); S-=15
    o.append(S); o.append(t)
    return o
def _rle_groups(seq,maxp=8,unit=1):
    """оптимальне розбиття на групи (повтори, шаблон); unit — ціна одного елемента в нібблах"""
    n=len(seq); INF=1<<60
    cost=[INF]*(n+1); back=[None]*(n+1); cost[0]=0
    cl=[0]+[len(_cnt_nibs(k)) for k in range(1,max(n,64)+2)]
    def cc(k): return cl[k] if k<len(cl) else len(_cnt_nibs(k))
    for i in range(n):
        c0=cost[i]
        if c0>=INF: continue
        for L in range(1,min(96,n-i)+1):
            c=c0+1+cc(L)+L*unit+(1 if unit==2 else 0)
            if c<cost[i+L]: cost[i+L]=c; back[i+L]=(i,1,L)
        for p in range(1,min(maxp,(n-i)//2)+1):
            pat=seq[i:i+p]; rep=1
            while i+(rep+1)*p<=n and seq[i+rep*p:i+(rep+1)*p]==pat: rep+=1
            for k in range(2,rep+1):
                c=c0+cc(k)+cc(p)+p*unit+(1 if unit==2 else 0)
                if c<cost[i+k*p]: cost[i+k*p]=c; back[i+k*p]=(i,k,p)
    groups=[]; j=n
    while j>0:
        i,k,p=back[j]; groups.append((k,seq[i:i+p])); j=i
    groups.reverse()
    return groups
def _pack_nibs(nibs):
    if len(nibs)%2: nibs=nibs+[0]
    return bytes((nibs[i]<<4)|nibs[i+1] for i in range(0,len(nibs),2))
def nib_rle_enc(nibs):
    out=[]
    for rep,pat in _rle_groups(nibs,maxp=32):
        out+=_cnt_nibs(rep)+_cnt_nibs(len(pat))+list(pat)
    ln=len(out)//2+1
    b=_pack_nibs(out)
    return (b+bytes(ln))[:ln]
def byte_rle_enc(data):
    out=[]  # nibble list with byte-aligned patterns
    for rep,pat in _rle_groups(list(data),maxp=24,unit=2):
        out+=_cnt_nibs(rep)+_cnt_nibs(len(pat))
        if len(out)%2: out.append(0)
        for b in pat: out+=[b>>4,b&15]
    b=_pack_nibs(out)
    return b+b'\0'
def _runs(seq):
    runs=[]; cols=[]; k=0; n=len(seq)
    while k<n:
        c=seq[k]; L=1
        while k+L<n and seq[k+L]==c: L+=1
        cols.append(c); k+=L
        while L>=15: runs.append(15); L-=15
        runs.append(L)
    return runs,cols
def rec_encode(x,y,w,h,px,op,ops=None):
    """px: W*H values (buffer nibbles). Returns record bytes (best op/flags)."""
    s=(w+2)//2; W=2*s; H=h+1
    best=None
    for o in (ops or [op]):
        if o==0:
            b=_pack_nibs(list(px)); sec=[(0,b,b'')]
        else:
            order=_lk_gen(OPK[o],W,H)
            runs,cols=_runs([px[yy*W+xx] for xx,yy in order])
            c_raw=_pack_nibs(cols); c_rle=nib_rle_enc(cols)
            rb=_pack_nibs(runs); r_rle=byte_rle_enc(rb)
            sec=[(fl,c,rr) for fl,c,rr in ((0,c_raw,rb),(1,c_rle,rb),(2,c_raw,r_rle),(3,c_rle,r_rle))]
        for fl,c,rr in sec:
            l0,l1=len(c),len(rr)
            body=c+(b'\0' if (l0+l1)&1 else b'')+rr
            rec=struct.pack('>HHhhBBHH',l0,l1,x,y,o,fl,w,h)+body
            if best is None or len(rec)<len(best): best=rec
    return best
def pic_encode(r,p,scr,width=320,try_ops=True):
    """scr: screen pixel values (palette index, as on screen) width*hmax"""
    n=r[p+1]; a=p+0x22; out=bytearray(r[p:p+0x22])
    for _ in range(n):
        l0,l1,x,y=struct.unpack_from('>HHhh',r,a); op=r[a+8]; w,h=struct.unpack_from('>HH',r,a+10)
        s=(w+2)//2; W=2*s; H=h+1
        px=[]
        for yy in range(H):
            for xx in range(W):
                X=(x&~1)+xx
                px.append(REV[scr[(y+yy)*width+X]] if X<width else 0)
        ops=[op] if (op==0 or not try_ops) else list(range(1,19))
        out+=rec_encode(x,y,w,h,px,op,ops)
        a+=(l0+l1+0xf)&~1
    return bytes(out)


def _lk_parse(r, p):
    N = len(r)
    if p + 0x22 > N:
        return None
    n = r[p + 1]
    if not 1 <= n <= 60:
        return None
    a = p + 0x22
    for _ in range(n):
        if a + 14 > N:
            return None
        l0, l1, x, y = struct.unpack_from('>HHhh', r, a)
        op, fl = r[a + 8], r[a + 9]
        w, h = struct.unpack_from('>HH', r, a + 10)
        if op > 18 or fl > 3 or not (0 <= x < 320 and 0 <= y < 240 and w < 320 and h < 240) or l0 + l1 == 0:
            return None
        a += (l0 + l1 + 0xF) & ~1
        if a > N:
            return None
    return a


_LK_SIG = bytes.fromhex('0d1aa2')   # таблиця перестановки бітів кольору


def lk_scan(rom):
    r = bytes(rom)
    if r.find(bytes.fromhex('0008040c020a060e')) < 0 or r.find(bytes.fromhex('47f900ff10ea')) < 0:
        return []
    N = len(r)
    refs = {}
    for i in range(0, N - 4, 2):
        v = (r[i] << 24) | (r[i + 1] << 16) | (r[i + 2] << 8) | r[i + 3]
        if 0x200 <= v < N and not v & 1:
            refs.setdefault(v, []).append(i)
    out = []
    for p in sorted(refs):
        end = _lk_parse(r, p)
        if end is None:
            continue
        try:
            rec_decode(r, p + 0x22)
        except (ValueError, IndexError, KeyError):
            continue
        out.append([p, 0, end - p, 'lkpc', {}])
    res = []
    last = -1
    for e in out:
        if e[0] >= last:
            try:
                recs, end = pic_decode(r, e[0])
                scr, cov, hm = compose(recs)
            except (ValueError, IndexError, KeyError):
                continue
            hm = (hm + 7) & ~7
            e[1] = 160 * hm
            res.append(e)
            last = e[0] + e[2]
    return res


def _lk_tiles(scr, hm):
    rows = (hm + 7) // 8
    out = bytearray()
    full = scr + [0] * (320 * rows * 8 - len(scr))
    for ty in range(rows):
        for tx in range(40):
            for y in range(8):
                o = (ty * 8 + y) * 320 + tx * 8
                for x in range(0, 8, 2):
                    out.append((full[o + x] << 4) | full[o + x + 1])
    return bytes(out)


def _lk_untiles(d, hm):
    rows = (hm + 7) // 8
    scr = [0] * (320 * rows * 8)
    k = 0
    for ty in range(rows):
        for tx in range(40):
            for y in range(8):
                o = (ty * 8 + y) * 320 + tx * 8
                for x in range(0, 8, 2):
                    b = d[k]
                    k += 1
                    scr[o + x] = b >> 4
                    scr[o + x + 1] = b & 15
    return scr


def lk_unpack(r, p):
    recs, end = pic_decode(r, p)
    scr, cov, hm = compose(recs)
    return _lk_tiles(scr, hm), end - p


def lk_pack(r, p, data):
    recs, end = pic_decode(r, p)
    scr0, cov, hm = compose(recs)
    rows = (hm + 7) // 8
    if len(data) != rows * 8 * 160:
        raise ValueError('розмір картинки має лишитися %d байтів' % (rows * 8 * 160))
    scr = _lk_untiles(data, hm)
    bad = sum(1 for i in range(len(scr0)) if not cov[i] and scr[i] != scr0[i])
    bad += sum(1 for i in range(len(scr0), len(scr)) if scr[i])
    if bad:
        raise ValueError('%d пікселів змінено поза прямокутниками картинки — там гра нічого не малює' % bad)
    return pic_encode(r, p, scr[:len(scr0)], try_ops=False)


class LkFmt(Fmt):
    """Formula One: картинка пакується разом з ROM (потрібні її прямокутники)."""

    def blob(self, dlg, d, comp):
        e = dlg.entry
        r = bytes(dlg.app.rom)
        try:
            dlg.err = None
            if lk_unpack(r, e[0])[0] == bytes(d):
                return r[e[0]:e[0] + e[2]]
            return lk_pack(r, e[0], d)
        except ValueError as ex:
            dlg.err = str(ex)
            return r[e[0]:e[0] + e[2]]

    def pack_for(self, rom, e, data):
        r = bytes(rom)
        if lk_unpack(r, e[0])[0] == bytes(data):
            return r[e[0]:e[0] + e[2]]
        return lk_pack(r, e[0], data)


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(bytes.fromhex('0008040c020a060e')) >= 0


def scan_tables(rom, platform):
    return lk_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    try:
        return lk_unpack(bytes(rom), e[0])
    except (ValueError, IndexError, KeyError):
        return None


def pack(data, kind, meta):
    raise ValueError('картинку Formula One можна запакувати лише разом із ROM')


def probe_block(rom, off, kind, max_size, strict):
    try:
        d, n = lk_unpack(bytes(rom), off)
    except (ValueError, IndexError, KeyError, TypeError):
        return None
    return len(d), n


BEHAVIORS = {'lkpc': LkFmt}
