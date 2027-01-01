# -*- coding: utf-8 -*-
"""Плагін Rozpack. Software Creations: ресурси Spider-Man and Venom: Maximum Carnage (Mega Drive і SNES), Double Dragon 3 і Blaster Master 2 (Mega Drive) —
таблиця ресурсів із методами стиснення: RLE (набір маркерів, один маркер, повтор слів), кодек блоків
тайлів по 16 байтів і кодек карт; LZ тайлів кімнат The Simpsons: Night of the Living Treehouse of
Horror (GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Software Creations (Maximum Carnage, Separation Anxiety, Double Dragon 3, Blaster Master 2, Beauty and the Beast: Roar of the Beast, Simpsons Treehouse of Horror)'
PLATFORMS = ('md', 'gb', 'snes')
ORDER = 80
FORMATS = {'scb': 'SC RLE (набір маркерів)', 'scr': 'SC RLE (маркер)', 'scw': 'SC RLE слів',
           'sct': 'SC тайли (блоки по 16 байтів)', 'scm': 'SC карта', 'scgb': 'SC LZ (GBC)',
           'scbs': 'SC RLE (набір маркерів, SNES)', 'scrs': 'SC RLE (маркер, SNES)', 'scws': 'SC RLE слів (SNES)',
           'scts': 'SC тайли (блоки по 16 байтів, SNES)', 'scms': 'SC карта (SNES)'}


# =====================================================================
#  Три паралельні таблиці на ресурс: метод (слово: 0 — RLE з набором маркерів, 2 — RLE з маркером,
#  4 — блоки по 16 байтів, 6 — без стиснення, 8 — RLE слів, 10 — карта), адреса (u32 зі словами
#  навпаки: молодше, старше) і стиснений розмір (слово). Розпаковувач читає рівно «розмір» байтів.
#  RLE: 0 — [32 байти бітової маски маркерів] + (маркер, к-сть) або байт; 2 — [маркер] + (маркер, байт,
#  к-сть) або байт; 8 — [2 байти маркера] + пари байтів або (маркер, слово, к-сть); к-сть 0 = 256.
#  Блоки (4): байт F: $40 — 8 байтів 1 біт/піксель (+ маски $20 нулів, $10 FF), біти 0–3 — кольори;
#  $10/$20 без $40 — виклик блоку за зсувом (слово LE від початку ресурсу), після нього $20 — латки
#  (маска LE + байти), 1 — порядок слів навпаки, 2 — біти байтів навпаки; інакше маски 4 — нулів,
#  2 — FF, 1 — [байт заповнення][маска] (маски LE) і решта байтів; $80 — транспонування.
#  Карта (10): слова LE, біти 0 і 4 — команда: 0/0 — слово; 1/0 — [к-сть − 1] повторів; 0/1 — [c]
#  послідовність (c < $80 — +$12 & $FFEE, інакше −2), 1/1 — копія (старший байт + 1) слів зі зсуву LE.
# =====================================================================
_SC_TAB = _re.compile(rb'\x43\xf9(....)\x32\x31\x00\x00\xe3\x49\x33\xc1....\x43\xf9(....)\x33\xf1\x00\x00'
                      rb'....\xe3\x48\x43\xf9(....)\x22\x31\x00\x00\x48\x41', _re.S)
_SC_KIND = {0: 'scb', 2: 'scr', 4: 'sct', 8: 'scw', 10: 'scm'}


def dec(r,m,o,s):
    out=bytearray();q=o;end=o+s
    if m==6: return bytes(r[o:end])
    if m==0:
        M=set()
        for k in range(32):
            for j in range(8):
                if r[o+k]>>j&1: M.add(8*k+j)
        q=o+32
        while q<end:
            c=r[q];q+=1
            if c in M:
                n=r[q] or 256;q+=1;out+=bytes((c,))*n
            else: out.append(c)
        return bytes(out) if q==end else None
    if m==2:
        mk=r[q];q+=1
        while q<end:
            c=r[q];q+=1
            if c==mk:
                v=r[q];n=r[q+1] or 256;q+=2;out+=bytes((v,))*n
            else: out.append(c)
        return bytes(out) if q==end else None
    if m==8:
        m1,m2=r[q],r[q+1];q+=2
        while q<end:
            c=r[q];b=r[q+1];q+=2
            if c==m1 and b==m2:
                w=r[q:q+2];n=r[q+2] or 256;q+=3;out+=w*n
            else: out+=bytes((c,b))
        return bytes(out) if q==end else None
    return None

BREV=bytes(int('{:08b}'.format(i)[::-1],2) for i in range(256))
def dec4(r,o,s):
    base=o; end=o+s; A0=o; out=bytearray(); stack=[]
    A1=bytearray(16)
    steps=0
    while True:
        steps+=1
        if steps>200000: return None
        F=r[A0];A0+=1
        if F&0x40:
            D700=0
            if F&0x20:
                m=r[A0];A0+=1;D700|=m
                for i in range(8):
                    if m>>i&1: A1[i]=0
            if F&0x10:
                m=r[A0];A0+=1;D700|=m
                for i in range(8):
                    if m>>i&1: A1[i]=0xFF
            for i in range(8):
                if not D700>>i&1: A1[i]=r[A0];A0+=1
            D702=(0x8000 if F&1 else 0)|(0x80 if F&2 else 0)
            D704=(0x8000 if F&4 else 0)|(0x80 if F&8 else 0)
            for D1 in range(7,-1,-1):
                v=A1[D1];D0=0
                for k in range(8):
                    D0>>=1
                    D0|= D704 if v>>k&1 else D702
                A1[2*D1]=D0>>8;A1[2*D1+1]=D0&0xFF
            cur=F
        elif F&0x30:
            off=r[A0]|r[A0+1]<<8;A0+=2
            stack.append((F,A0));A0=base+off
            if A0>=end or len(stack)>64: return None
            continue
        else:
            m1=m2=m3=0;fill=0
            if F&4: m1=r[A0]|r[A0+1]<<8;A0+=2
            if F&2: m2=r[A0]|r[A0+1]<<8;A0+=2
            if F&1: fill=r[A0];m3=r[A0+2]<<8|r[A0+1];A0+=3
            for i in range(16):
                if m1>>i&1: A1[i]=0
                elif m2>>i&1: A1[i]=0xFF
                elif m3>>i&1: A1[i]=fill
                else: A1[i]=r[A0];A0+=1
            cur=F
        while True:
            if cur&0x80:
                T=bytearray(16);D6=0x80
                for j in range(8):
                    D3=A1[2*j];D4=A1[2*j+1]
                    for D1 in range(14,-1,-2):
                        if D3&0x80: T[D1]|=D6
                        D3=(D3<<1)&0xFF
                        if D4&0x80: T[D1+1]|=D6
                        D4=(D4<<1)&0xFF
                    D6>>=1
                A1=T
            if not stack: break
            cur,A0=stack.pop()
            if cur&0x20:
                m=r[A0]|r[A0+1]<<8;A0+=2
                for i in range(16):
                    if m>>i&1: A1[i]=r[A0];A0+=1
            if cur&1:
                for a,b in ((0,14),(2,12),(4,10),(6,8)):
                    A1[a:a+2],A1[b:b+2]=A1[b:b+2],A1[a:a+2]
            if cur&2:
                for i in range(16): A1[i]=BREV[A1[i]]
        out+=A1
        if A0==end: return bytes(out)
        if A0>end: return None

def dec10(r,o,s):
    q=o;end=o+s;out=bytearray()
    while q<end:
        w=r[q]|r[q+1]<<8;q+=2
        d=w&0xFFEE
        if d==w: out+=w.to_bytes(2,'big');continue
        if not w&0x10:
            n=r[q]+1;q+=1;out+=d.to_bytes(2,'big')*n;continue
        if w&1:
            off=r[q]|r[q+1]<<8;q+=2;n=(d>>8)+1
            if off>=len(out): return None
            for k in range(n): out+=out[off+2*k:off+2*k+2]
            continue
        c=r[q];q+=1
        if c&0x80:
            for k in range((c&0x7f)+1):
                out+=d.to_bytes(2,'big');d=(d-2)&0xFFEE
        else:
            for k in range(c+1):
                out+=d.to_bytes(2,'big');d=(d+0x12)&0xFFEE
    return bytes(out) if q==end else None

def _runs(d):
    i=0;n=len(d)
    while i<n:
        j=i
        while j<n and d[j]==d[i]: j+=1
        yield d[i],j-i
        i=j

def enc0(d):
    d=bytes(d)
    gain={}
    for v,L in _runs(d):
        k=0;rem=L
        while rem>0:
            t=min(rem,256);k+=1;rem-=t
        gain[v]=gain.get(v,0)+L-2*k
    M=[v for v in range(256) if gain.get(v,0)>0]
    bm=bytearray(32)
    for v in M: bm[v>>3]|=1<<(v&7)
    out=bytearray(bm);S=set(M)
    for v,L in _runs(d):
        if v in S:
            while L>0:
                t=min(L,256);out+=bytes((v,t&0xFF));L-=t
        else: out+=bytes((v,))*L
    return bytes(out)

def enc2(d):
    d=bytes(d)
    cnt=[0]*256
    for b in d: cnt[b]+=1
    mk=min(range(256),key=lambda v:cnt[v])
    out=bytearray((mk,))
    for v,L in _runs(d):
        while L>0:
            t=min(L,256)
            if v==mk or t>=4: out+=bytes((mk,v,t&0xFF))
            else: out+=bytes((v,))*t
            L-=t
    return bytes(out)

def enc8(d):
    d=bytes(d)
    if not d or len(d)&1: raise ValueError('Розмір даних має бути парним (дані йдуть словами).')
    W=[d[i:i+2] for i in range(0,len(d),2)]
    used=set(W)
    first=_Counter(w[0] for w in W)
    mk=None
    for a in sorted(range(256),key=lambda v:first[v]):
        for b in range(256):
            if bytes((a,b)) not in used: mk=bytes((a,b));break
        if mk: break
    out=bytearray(mk);i=0;n=len(W)
    while i<n:
        j=i
        while j<n and W[j]==W[i] and j-i<256: j+=1
        L=j-i
        if L>=3: out+=mk+W[i]+bytes((L&0xFF,));i=j
        else: out+=W[i];i+=1
    return bytes(out)

def _v(b): return b[14:16]+b[12:14]+b[10:12]+b[8:10]+b[6:8]+b[4:6]+b[2:4]+b[0:2]
def _h(b): return bytes(BREV[x] for x in b)

def enc10(d):
    d=bytes(d)
    if not d or len(d)&1: raise ValueError('Розмір карти має бути парним.')
    W=[d[i]<<8|d[i+1] for i in range(0,len(d),2)]
    if any(w&0x11 for w in W): raise ValueError('Біти 0 і 4 слів карти мають бути нульовими.')
    n=len(W)
    # match finder on words (overlap allowed)
    heads={};mm=[(0,0)]*n
    for i in range(n):
        if i+1<n:
            key=(W[i],W[i+1]);lst=heads.get(key)
            if lst:
                bl=0;bo=0
                for s in reversed(lst[-48:]):
                    if 2*s>0xFFFF: continue
                    L=0
                    while i+L<n and L<256 and W[s+L]==W[i+L]: L+=1
                    if L>bl: bl,bo=L,s
                    if L==256: break
                mm[i]=(bl,bo);lst.append(i)
            else: heads[key]=[i]
    INF=1<<40;cost=[INF]*(n+1);how=[None]*(n+1);cost[n]=0
    for i in range(n-1,-1,-1):
        c=2+cost[i+1];h=('w',)
        # run
        L=1
        while i+L<n and L<256 and W[i+L]==W[i]: L+=1
        for l in (L,) if L>1 else ():
            for ll in range(2,l+1):
                v=3+cost[i+ll]
                if v<c: c,h=v,('r',ll)
        # inc / dec
        for typ,step in (('i',lambda x:(x+0x12)&0xFFEE),('d',lambda x:(x-2)&0xFFEE)):
            L=1;x=W[i];lim=128 if typ=='d' else 128
            while i+L<n and L<lim:
                x=step(x)
                if W[i+L]!=x: break
                L+=1
            for ll in range(2,L+1):
                v=3+cost[i+ll]
                if v<c: c,h=v,(typ,ll)
        bl,bo=mm[i]
        for ll in range(2,bl+1):
            v=4+cost[i+ll]
            if v<c: c,h=v,('b',ll,bo)
        cost[i]=c;how[i]=h
    out=bytearray();i=0
    while i<n:
        h=how[i];w=W[i]
        if h[0]=='w': out+=bytes((w&0xFF,w>>8));i+=1
        elif h[0]=='r':
            t=w|1;out+=bytes((t&0xFF,t>>8,h[1]-1));i+=h[1]
        elif h[0] in 'id':
            t=w|0x10;out+=bytes((t&0xFF,t>>8,(h[1]-1)|(0x80 if h[0]=='d' else 0)));i+=h[1]
        else:
            t=((h[1]-1)<<8)|0x11;off=2*h[2];out+=bytes((t&0xFF,t>>8,off&0xFF,off>>8));i+=h[1]
    return bytes(out)

def _lit_tok(B):
    c=_Counter(x for x in B if x not in (0,0xFF))
    fill=c.most_common(1)[0][0] if c else 0x11
    m1=sum(1<<i for i in range(16) if B[i]==0)
    m2=sum(1<<i for i in range(16) if B[i]==0xFF)
    m3=sum(1<<i for i in range(16) if B[i]==fill and B[i] not in (0,0xFF))
    bb=None
    for F in range(8):
        M1=m1 if F&4 else 0;M2=m2 if F&2 else 0;M3=m3 if F&1 else 0
        tok=bytearray((F,))
        if F&4: tok+=bytes((M1&0xFF,M1>>8))
        if F&2: tok+=bytes((M2&0xFF,M2>>8))
        if F&1: tok+=bytes((fill,M3&0xFF,M3>>8))
        tok+=bytes(B[i] for i in range(16) if not ((M1|M2|M3)>>i&1))
        if bb is None or len(tok)<len(bb): bb=tok
    # 1bpp mode
    for lo4 in range(16):
        f1,f2,f4,f8=lo4&1,lo4>>1&1,lo4>>2&1,lo4>>3&1
        def fn(a,b,v): return 0 if (a,b)==(0,0) else 0xFF if (a,b)==(1,1) else v if (a,b)==(0,1) else v^0xFF
        V=[]
        ok=True
        for i in range(8):
            hi,lo=B[2*i],B[2*i+1]
            if (f1,f4) in ((0,1),(1,0)): v=hi if (f1,f4)==(0,1) else hi^0xFF
            elif (f2,f8) in ((0,1),(1,0)): v=lo if (f2,f8)==(0,1) else lo^0xFF
            else: v=0
            if fn(f1,f4,v)!=hi or fn(f2,f8,v)!=lo: ok=False;break
            V.append(v)
        if not ok: continue
        z=sum(1<<i for i in range(8) if V[i]==0); o=sum(1<<i for i in range(8) if V[i]==0xFF)
        for zm in (0,1):
            for om in (0,1):
                F=0x40|lo4|(0x20 if zm else 0)|(0x10 if om else 0)
                tok=bytearray((F,))
                if zm: tok.append(z)
                if om: tok.append(o)
                msk=(z if zm else 0)|(o if om else 0)
                tok+=bytes(V[i] for i in range(8) if not msk>>i&1)
                if len(tok)<len(bb): bb=tok
    return bytes(bb)

def _tr(A1):
    """Транспонування (прапорець $80), як у розпаковувачі."""
    T=bytearray(16);D6=0x80
    for j in range(8):
        D3=A1[2*j];D4=A1[2*j+1]
        for D1 in range(14,-1,-2):
            if D3&0x80: T[D1]|=D6
            D3=(D3<<1)&0xFF
            if D4&0x80: T[D1+1]|=D6
            D4=(D4<<1)&0xFF
        D6>>=1
    return bytes(T)


def _mk_itr():
    src={}
    for b in range(128):
        x=bytearray(16); x[b>>3]=0x80>>(b&7)
        y=_tr(x)
        for k in range(128):
            if y[k>>3]&(0x80>>(k&7)): src[k]=b
    return src
_ITR=_mk_itr()


def _itr(B):
    """Обернене до _tr: A1, з якого транспонування дасть B."""
    A=bytearray(16)
    for k in range(128):
        if B[k>>3]&(0x80>>(k&7)):
            b=_ITR[k]; A[b>>3]|=0x80>>(b&7)
    return bytes(A)


def _ndiff(x):
    """Скільки ненульових байтів у 128-бітному числі."""
    x |= x >> 4
    x |= x >> 2
    x |= x >> 1
    return bin(x & 0x01010101010101010101010101010101).count('1')


def enc4b(d, maxcand=64, tr=False):
    """Кодер блоків по 16 байтів: для кожного блоку — найкоротше з «байти як є», 1 біт/піксель, виклику вже
    записаного блоку (з перевертанням) і виклику з латками; кандидати для латок — усі різні попередні блоки."""
    d=bytes(d)
    if not d or len(d)%16: raise ValueError('Розмір даних має бути кратним 16 байтам.')
    out=bytearray();seen={}
    uniq=[]            # (ціле, позиція, глибина, блок) — різні попередні блоки, до яких можна звернутися
    for j in range(0,len(d),16):
        B=d[j:j+16]
        best=_lit_tok(B);bdep=0
        IB=_itr(B)
        tb=_lit_tok(IB)                      # байти, які після транспонування ($80) дадуть блок
        if tr and len(tb)<len(best):
            best=bytes((tb[0]|0x80,))+tb[1:]
        for t in range(4):                   # виклики — без транспонування
            X=B
            if t&2: X=_h(X)
            if t&1: X=_v(X)
            fl=t
            k=seen.get(X)
            if k is not None and 3<len(best):
                best=bytes((0x10|fl,k[0]&0xFF,k[0]>>8));bdep=k[1]+1
            if len(best)<=6:
                continue
            xi=int.from_bytes(X,'big')
            lim=len(best)-6                  # латка вигідна, лише якщо різних байтів не більше
            bk=None
            for vi,pos,dep,Bk in uniq:
                n=_ndiff(vi^xi)
                if n<=lim and (bk is None or n<bk[0]):
                    bk=(n,pos,dep,Bk)
                    if n==0: break
            if bk is not None:
                n,pos,dep,Bk=bk
                diff=[i for i in range(16) if Bk[i]!=X[i]]
                m=sum(1<<i for i in diff)
                best=bytes((0x20|fl,pos&0xFF,pos>>8,m&0xFF,m>>8))+bytes(X[i] for i in diff);bdep=dep+1
        pos=len(out);out+=best
        if B not in seen and pos<0x10000 and bdep<20:
            seen[B]=(pos,bdep)
            uniq.append((int.from_bytes(B,'big'),pos,bdep,B))
    return bytes(out)


def sc_tables(r):
    """Усі таблиці ресурсів у ромі: [(метод, адреса, розмір, к-сть, база)]. У Blaster Master 2 їх дві
    (загальна й таблиця рівнів зі своєю базою адрес)."""
    out = []
    for m in _SC_TAB.finditer(r):
        tm, ts, tp = (int.from_bytes(m.group(k), 'big') for k in (1, 2, 3))
        n = (tp - tm) // 2
        if n <= 0 or ts - tp != 4 * n or ts + 2 * n > len(r):
            continue
        e = m.end()
        base = int.from_bytes(r[e + 2:e + 6], 'big') if r[e:e + 2] == b'\x06\x81' else 0
        out.append((tm, tp, ts, n, base))
    return out


def sc_decode(r, kind, o, s):
    if kind == 'sct':
        return dec4(r, o, s)
    if kind == 'scm':
        return dec10(r, o, s)
    return dec(r, {'scb': 0, 'scr': 2, 'scw': 8}[kind], o, s)


def _uses_tr(r, ents):
    """Чи є в потоках блоків гри транспонування ($80): без нього розпаковувач гри (Maximum Carnage MD,
    Beauty and the Beast) цей біт не підтримує, тож і кодер його не вживає."""
    for e in ents:
        if e[3] not in ('sct', 'scts'):
            continue
        o = e[0]
        end = o + e[2]
        A0 = o
        while A0 < end:
            F = r[A0]
            A0 += 1
            if F & 0x80:
                return True
            if F & 0x40:
                D = 0
                if F & 0x20:
                    D |= r[A0]
                    A0 += 1
                if F & 0x10:
                    D |= r[A0]
                    A0 += 1
                A0 += 8 - bin(D).count('1')
            elif F & 0x30:
                A0 += 2
                if F & 0x20:
                    mm = r[A0] | r[A0 + 1] << 8
                    A0 += 2 + bin(mm).count('1')
            else:
                msk = 0
                if F & 4:
                    msk |= r[A0] | r[A0 + 1] << 8
                    A0 += 2
                if F & 2:
                    msk |= r[A0] | r[A0 + 1] << 8
                    A0 += 2
                if F & 1:
                    msk |= r[A0 + 2] << 8 | r[A0 + 1]
                    A0 += 3
                A0 += 16 - bin(msk).count('1')
    return False


def sc_scan(rom):
    r = bytes(rom)
    res = []
    seen = set()
    for tm, tp, ts, n, base in sc_tables(r):
        groups = {}
        for i in range(n):
            meth = r[tm + 2 * i] << 8 | r[tm + 2 * i + 1]
            kind = _SC_KIND.get(meth)
            if not kind:
                continue
            p = ((r[tp + 4 * i + 2] << 24 | r[tp + 4 * i + 3] << 16 | r[tp + 4 * i] << 8 | r[tp + 4 * i + 1])
                 + base) & 0xFFFFFFFF
            s = r[ts + 2 * i] << 8 | r[ts + 2 * i + 1]
            if not s or p + s > len(r):
                continue
            g = groups.setdefault((p, kind, s), [])
            g.append(i)
        for (p, kind, s), ids in sorted(groups.items()):
            if p in seen:
                continue
            try:
                x = sc_decode(r, kind, p, s)
            except (IndexError, ValueError):
                x = None
            if x:
                m = {'ids': tuple(ids), 'tabs': (tm, tp, ts)}
                if base:
                    m['base'] = base
                res.append([p, len(x), s, kind, m])
                seen.add(p)
    if _uses_tr(r, res):
        for e in res:
            e[4]['tr'] = True
    return sorted(res)


def sc_unpack(rom, e):
    try:
        x = sc_decode(rom, e[3], e[0], e[2])
    except (IndexError, ValueError):
        return None
    return (x, e[2]) if x else None


class SCFmt(MDGameFmt):
    """Адреса й розмір ресурсу — у таблиці ресурсів гри: блок можна переносити."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        if len(blob) > 0xFFFF:
            return ('Завеликий ресурс', 'Розмір у таблиці гри — слово: стиснені дані мають бути не довші за 65 535 байт.')
        return None

    def update_tables(self, app, entry, blob, data_len):
        tm, tp, ts = entry[4]['tabs']
        for i in entry[4]['ids']:
            struct.pack_into('>H', app.rom, ts + 2 * i, len(blob))

    def update_table_entry(self, app, entry, target, data_len, mode2):
        tm, tp, ts = entry[4]['tabs']
        v = (target - entry[4].get('base', 0)) & 0xFFFFFFFF
        for i in entry[4]['ids']:
            struct.pack_into('>HH', app.rom, tp + 4 * i, v & 0xFFFF, v >> 16)
        return ', оновлено записи %s у таблиці ресурсів' % ', '.join('#%d' % i for i in entry[4]['ids'])

    def reprobe(self, app, e):
        tm, tp, ts = e[4]['tabs']
        i = e[4]['ids'][0]
        s = app.rom[ts + 2 * i] << 8 | app.rom[ts + 2 * i + 1]
        x = sc_unpack(app.rom, [e[0], e[1], s, e[3], e[4]])
        return [e[0], len(x[0]), s, e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        s = end - target
        x = sc_unpack(app.rom, [target, entry[1], s, entry[3], entry[4]])
        return [[target, len(x[0]), s, entry[3], entry[4]]] if x else []



# =====================================================================
#  SNES-версія Maximum Carnage: ті самі методи й та сама таблиця (метод, адреса, розмір), але все LE;
#  адреса — зсув від банку з коду (LoROM, потік переходить у наступний банк). Карта (10) пише слова
#  молодшим байтом уперед і копіює БАЙТИ зі зсуву від початку виводу.
#  Venom/Spider-Man: Separation Anxiety (SNES) — те саме (таблиці $8B:8000/$8B:8B30/$8B:A190, база — банк $8C).
# =====================================================================
_SCS_TAB = _re.compile(rb'\xbf(..)([\x80-\xff])\x8d..\xbf(..)\2\x85.\x8a\x0a\xaa\xbf(..)\2'
                       rb'\x18\x69\x00\x80\x09\x00\x80\x85.\x08\xbf..\2\x0a\x28\x69(.)\x00\x85', _re.S)
_SCS_KIND = {0: 'scbs', 2: 'scrs', 4: 'scts', 8: 'scws', 10: 'scms'}


def _lorom(bank, addr):
    return ((bank & 0x7F) << 15) | (addr & 0x7FFF)


def scs_tables(r):
    m = _SCS_TAB.search(r)
    if not m:
        return None
    bk = m.group(2)[0]
    tm = _lorom(bk, int.from_bytes(m.group(1), 'little'))
    ts = _lorom(bk, int.from_bytes(m.group(3), 'little'))
    tp = _lorom(bk, int.from_bytes(m.group(4), 'little'))
    base = _lorom(m.group(5)[0], 0x8000)
    n = (tp - tm) // 2
    if n <= 0 or ts - tp != 4 * n or ts + 2 * n > len(r):
        return None
    return tm, tp, ts, n, base


def dec10s(r, o, s):
    q = o
    end = o + s
    out = bytearray()
    while q < end:
        w = r[q] | r[q + 1] << 8
        q += 2
        d = w & 0xFFEE
        if d == w:
            out += bytes((w & 255, w >> 8))
            continue
        if not w & 0x10:
            n = r[q] + 1
            q += 1
            out += bytes((d & 255, d >> 8)) * n
            continue
        if w & 1:
            off = r[q] | r[q + 1] << 8
            q += 2
            n = (d >> 8) + 1
            if off >= len(out):
                return None
            for k in range(2 * n):
                out.append(out[off + k])
            continue
        c = r[q]
        q += 1
        for k in range((c & 0x7F) + 1):
            out += bytes((d & 255, d >> 8))
            d = (d - 2) & 0xFFEE if c & 0x80 else (d + 0x12) & 0xFFEE
    return bytes(out) if q == end else None


def _swap16(d):
    b = bytearray(d)
    b[0::2], b[1::2] = d[1::2], d[0::2]
    return bytes(b)


def scs_decode(r, kind, o, s):
    if kind == 'scts':
        return dec4(r, o, s)
    if kind == 'scms':
        return dec10s(r, o, s)
    return dec(r, {'scbs': 0, 'scrs': 2, 'scws': 8}[kind], o, s)


def scs_scan(rom):
    r = bytes(rom)
    t = scs_tables(r)
    if not t:
        return []
    tm, tp, ts, n, base = t
    groups = {}
    for i in range(n):
        kind = _SCS_KIND.get(r[tm + 2 * i] | r[tm + 2 * i + 1] << 8)
        if not kind:
            continue
        p = base + int.from_bytes(r[tp + 4 * i:tp + 4 * i + 4], 'little')
        s = r[ts + 2 * i] | r[ts + 2 * i + 1] << 8
        if not s or p + s > len(r):
            continue
        groups.setdefault((p, kind, s), []).append(i)
    res = []
    for (p, kind, s), ids in sorted(groups.items()):
        try:
            x = scs_decode(r, kind, p, s)
        except (IndexError, ValueError):
            x = None
        if x:
            res.append([p, len(x), s, kind, {'ids': tuple(ids), 'tabs': (tm, tp, ts), 'base': base}])
    if _uses_tr(r, res):
        for e in res:
            e[4]['tr'] = True
    return res


def scs_unpack(rom, e):
    try:
        x = scs_decode(rom, e[3], e[0], e[2])
    except (IndexError, ValueError):
        return None
    return (x, e[2]) if x else None


class SCSnesFmt(Fmt):
    """SNES: адреса й розмір ресурсу — у таблиці ресурсів гри: блок можна переносити."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        if len(blob) > 0xFFFF:
            return ('Завеликий ресурс', 'Розмір у таблиці гри — слово: стиснені дані мають бути не довші за 65 535 байт.')
        if tgt is not None and tgt < dlg.entry[4]['base']:
            return ('Не та адреса', 'Гра рахує адреси ресурсів від зсуву 0x%X: блок не можна ставити раніше.'
                    % dlg.entry[4]['base'])
        return None

    def update_tables(self, app, entry, blob, data_len):
        tm, tp, ts = entry[4]['tabs']
        for i in entry[4]['ids']:
            struct.pack_into('<H', app.rom, ts + 2 * i, len(blob))

    def update_table_entry(self, app, entry, target, data_len, mode2):
        tm, tp, ts = entry[4]['tabs']
        for i in entry[4]['ids']:
            struct.pack_into('<I', app.rom, tp + 4 * i, target - entry[4]['base'])
        return ', оновлено записи %s у таблиці ресурсів' % ', '.join('#%d' % i for i in entry[4]['ids'])

    def reprobe(self, app, e):
        tm, tp, ts = e[4]['tabs']
        i = e[4]['ids'][0]
        s = app.rom[ts + 2 * i] | app.rom[ts + 2 * i + 1] << 8
        x = scs_unpack(app.rom, [e[0], e[1], s, e[3], e[4]])
        return [e[0], len(x[0]), s, e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        s = end - target
        x = scs_unpack(app.rom, [target, entry[1], s, entry[3], entry[4]])
        return [[target, len(x[0]), s, entry[3], entry[4]]] if x else []



# =====================================================================
#  GBC (Simpsons: Night of the Living Treehouse of Horror): тайли кімнат.
#  [кількість байтів (u16 LE)], біт 15 — режим без повторів: прапорці молодшим бітом уперед,
#  1 — нульовий байт, 0 — байт як є. Звичайний режим: прапорці молодшим бітом уперед, 0 — байт як є
#  (він же йде в кільце 2 КБ, заповнене нулями: туди потрапляють ЛИШЕ байти як є), 1 — повтор:
#  [1ddddddd] — 2 байти з кільця, d позицій назад від місця запису; [0lllLppp][pp] — l+1 байтів
#  (1–16) з абсолютної позиції p кільця. Повтори в кільце не пишуться. Потік може переходити в
#  наступний банк. Посилання — записи кімнат [банк][адреса] × 3 (третій — тайли).
# =====================================================================
_SG_SIG = _re.compile(rb'\xe5\xdf\xcb\x7f\xc2..\xc5\x4f\xdf\x61\x6f\xc1', _re.S)


def sg_decode(r, o, maxo=0x8000):
    try:
        n = r[o] | (r[o + 1] & 0x7F) << 8
        q = o + 2
        out = bytearray()
        if not n or n > maxo:
            return None
        if r[o + 1] & 0x80:
            while True:
                f = r[q]
                q += 1
                for b in range(8):
                    if f >> b & 1:
                        out.append(0)
                    else:
                        out.append(r[q])
                        q += 1
                    if len(out) == n:
                        return bytes(out), q - o
        ring = bytearray(0x800)
        wp = 0
        while True:
            f = r[q]
            q += 1
            for b in range(8):
                if not f >> b & 1:
                    c = r[q]
                    q += 1
                    out.append(c)
                    ring[wp] = c
                    wp = (wp + 1) & 0x7FF
                else:
                    b1 = r[q]
                    q += 1
                    if b1 & 0x80:
                        p = (wp - (b1 & 0x7F)) & 0x7FF
                        k = 2
                    else:
                        p = (b1 & 7) << 8 | r[q]
                        q += 1
                        k = ((b1 >> 3) & 15) + 1
                    for i in range(k):
                        out.append(ring[(p + i) & 0x7FF])
                if len(out) >= n:
                    return (bytes(out), q - o) if len(out) == n else None
    except IndexError:
        return None


class _SGRing:
    def __init__(self):
        self.r = bytearray(0x800)
        self.wp = 0
        self.idx = {b'\x00\x00': set(range(0x800))}

    def _key(self, p):
        return bytes((self.r[p & 0x7FF], self.r[(p + 1) & 0x7FF]))

    def put(self, c):
        wp = self.wp
        for p in ((wp - 1) & 0x7FF, wp):
            self.idx[self._key(p)].discard(p)
        self.r[wp] = c
        for p in ((wp - 1) & 0x7FF, wp):
            self.idx.setdefault(self._key(p), set()).add(p)
        self.wp = (wp + 1) & 0x7FF

    def find(self, d, i):
        """(найдовший повтор, його позиція, найближча відстань для 2-байтового повтору або None)"""
        if i + 1 >= len(d):
            return 0, 0, None
        c = self.idx.get(d[i:i + 2])
        if not c:
            return 0, 0, None
        bk = bp = 0
        bd = None
        lim = min(16, len(d) - i)
        r = self.r
        for p in c:
            dist = (self.wp - p) & 0x7FF
            if dist <= 127 and (bd is None or dist < bd):
                bd = dist
            if bk < lim:
                k = 2
                while k < lim and r[(p + k) & 0x7FF] == d[i + k]:
                    k += 1
                if k > bk:
                    bk, bp = k, p
        return bk, bp, bd


def _sg_lz(d, mina):
    R = _SGRing()
    toks = []
    i = 0
    n = len(d)
    while i < n:
        k, p, b = R.find(d, i)
        if k >= mina:
            toks.append((1, bytes((((k - 1) << 3) | (p >> 8), p & 0xFF))))
            i += k
        elif b is not None:
            toks.append((1, bytes((0x80 | b,))))
            i += 2
        else:
            toks.append((0, d[i:i + 1]))
            R.put(d[i])
            i += 1
    out = bytearray(struct.pack('<H', n))
    for j in range(0, len(toks), 8):
        g = toks[j:j + 8]
        out.append(sum(f << q for q, (f, _) in enumerate(g)))
        for _, b in g:
            out += b
    return bytes(out)


def _sg_raw(d):
    n = len(d)
    out = bytearray(struct.pack('<H', n | 0x8000))
    for j in range(0, n, 8):
        g = d[j:j + 8]
        out.append(sum(1 << q for q, c in enumerate(g) if c == 0))
        out += bytes(c for c in g if c)
    return bytes(out)


def sg_encode(data):
    d = bytes(data)
    if not d or len(d) > 0x7FFF:
        raise ValueError('Розмір даних має бути від 1 до 32767 байтів.')
    best = _sg_raw(d)
    for m in (3, 4, 5):
        c = _sg_lz(d, m)
        if len(c) < len(best):
            best = c
    return best


def sg_scan(rom):
    r = bytes(rom)
    if not _SG_SIG.search(r, 0, 0x4000):
        return []
    nb = len(r) // 0x4000

    def tri(i):
        bk = r[i]
        a = r[i + 1] | r[i + 2] << 8
        return bk * 0x4000 + a - 0x4000 if 0 < bk < nb and 0x4000 <= a < 0x8000 else None
    cache = {}

    def dec(o):
        if o not in cache:
            x = sg_decode(r, o)
            cache[o] = x if x and len(x[0]) % 16 == 0 and len(x[0]) <= 0x2000 and x[1] < len(x[0]) else None
        return cache[o]
    refs = {}
    for i in range(6, len(r) - 3):
        o = tri(i)
        if o is None or tri(i - 3) is None or tri(i - 6) is None:
            continue
        if not 0x0B <= r[i - 3] <= 0x0D:      # другий запис кімнати — блоки 16×16 (банки 0B–0D)
            continue
        if dec(o):
            refs.setdefault(o, []).append(i)
    # блоки без посилання, що лежать суцільним ланцюжком між знайденими
    found = {o: cache[o][1] for o in refs}
    for s0 in sorted(o + l for o, l in found.items()):
        o = s0
        ch = []
        while o not in found and o < len(r) - 2:
            x = dec(o)
            if not x:
                ch = []
                break
            ch.append(o)
            o += x[1]
        if ch and o in found:
            for c in ch:
                refs.setdefault(c, [])
    res = []
    end = 0
    for o in sorted(refs):
        if o < end:
            continue
        x = cache[o]
        res.append([o, len(x[0]), x[1], 'scgb', {'refs': tuple(refs[o])}])
        end = o + x[1]
    return res


class SCGBFmt(Fmt):
    """Тайли кімнат (GBC): адреси в записах кімнат — блок замінюється лише на тому ж місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра бере адреси цих блоків із записів кімнат, які Rozpack не переписує: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = sg_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []

def detect(rom, platform):
    if platform == 'gb':
        return _SG_SIG.search(bytes(rom), 0, 0x4000) is not None
    if platform == 'snes':
        return scs_tables(bytes(rom)) is not None
    return platform == 'md' and bool(sc_tables(bytes(rom)))


def scan_tables(rom, platform):
    if platform == 'gb':
        return sg_scan(rom)
    if platform == 'snes':
        return scs_scan(rom)
    return sc_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'scgb':
        return sg_decode(rom, e[0])
    if e[3] in _SCS_KIND.values():
        return scs_unpack(rom, e)
    return sc_unpack(rom, e)


def pack(data, kind, meta):
    data = bytes(data)
    if not data:
        raise ValueError('Порожні дані.')
    if kind == 'scgb':
        return sg_encode(data)
    if kind == 'sct':
        return enc4b(data, tr=bool((meta or {}).get('tr')))
    if kind == 'scm':
        return enc10(data)
    if kind == 'scms':
        if len(data) & 1:
            raise ValueError('Розмір карти має бути парним.')
        return enc10(_swap16(data))
    if kind == 'scts':
        return enc4b(data, tr=bool((meta or {}).get('tr')))
    if kind in ('scbs', 'scrs', 'scws'):
        return {'scbs': enc0, 'scrs': enc2, 'scws': enc8}[kind](data)
    return {'scb': enc0, 'scr': enc2, 'scw': enc8}[kind](data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {k: SCFmt for k in FORMATS}
BEHAVIORS['scgb'] = SCGBFmt
for _k in _SCS_KIND.values():
    BEHAVIORS[_k] = SCSnesFmt
