# -*- coding: utf-8 -*-
"""Плагін Rozpack. Tose LZ (Dragon Warrior I & II, Dragon Warrior III, Dragon Warrior Monsters 1–2, GBC).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Tose (Dragon Warrior I & II, III, Monsters 1–2)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'toselz': 'Tose LZ'}


# =====================================================================
#  Блок: [u16 розмір][маркер], далі байти. Байт ≠ маркер — як є; маркер, lo, hi — копія:
#  позиція q = (hi >> 4) << 8 | lo — номер байта від початку розпакованих даних (0–4095),
#  довжина (hi & $F) + 4; при $F — ще байт: довжина = (байт + $13) & $FF.
#  Якщо q ≥ розміру, гра бере q − $1000: від'ємна позиція дає 0 (так кодуються ряди нулів).
#  Розпаковувач — у банку 0 (у VRAM і в RAM). DW I–III: B = банк, DE = блок, HL = куди.
#  Dragon Warrior Monsters: D = банк, E = номер у каталозі банку (слова з $4001).
#  Адреси блоків: у коді (LD B,банк / LD DE,адреса / CALL), у таблицях слів (банк у коді), у записах
#  [lo][hi][банк] (зокрема двоступенева таблиця графіки монстрів) і в каталогах на початку банків.
#  Перший байт кожного банку — його номер: за ним гра визначає поточний банк.
# =====================================================================
def dw_decode(r, off, fwd_zero=False, maxo=0x10000):
    """off = адреса заголовка [u16 розмір][маркер]. Повертає (дані, довжина потоку).
    fwd_zero: копія з ще не записаної позиції дає 0 (гра читає там очищену пам'ять — так закодовано
    кілька блоків рівно на 4096 байтів)."""
    n=len(r)
    if off+3>n: return None
    size=r[off]|r[off+1]<<8; mk=r[off+2]; p=off+3
    if size==0 or size>maxo: return None
    out=bytearray()
    while len(out)<size:
        if p>=n: return None
        b=r[p]; p+=1
        if b!=mk:
            out.append(b); continue
        if p+2>n: return None
        lo=r[p]; hi=r[p+1]; p+=2
        L=(hi&15)+4
        if L==0x13:
            if p>=n: return None
            L=(r[p]+0x13)&0xFF; p+=1
        q=((hi>>4)<<8)|lo
        cnt=L if L else 256
        for k in range(cnt):
            if len(out)>=size: break
            if q>=size:
                q2=q-0x1000
                if q2<0:
                    out.append(0); q+=1; continue
                q=q2
            if q>=len(out):
                if not fwd_zero: return None
                out.append(0); q+=1; continue
            out.append(out[q]); q+=1
    return bytes(out), p-off


def dw_encode(data):
    d=bytes(data); n=len(d)
    if not 0<n<=0xFFFF: raise ValueError('Розмір блока має бути від 1 до 65 535 байт.')
    from collections import Counter
    cnt=Counter(d)
    order=sorted(range(256), key=lambda b:(cnt.get(b,0), b))
    heads={}
    for i in range(min(n,4096)-3+1 if n>=4 else 0):
        heads.setdefault(d[i:i+4],[]).append(i)
    # найдовша копія з позиції s < i (s < 4096)
    best=[(0,0)]*n
    zrun=[0]*(n+1)
    for i in range(n-1,-1,-1): zrun[i]=zrun[i+1]+1 if d[i]==0 else 0
    for i in range(n-3):
        lst=heads.get(d[i:i+4])
        if not lst: continue
        bl=0; bs=0; lim=min(255,n-i); steps=0
        for s in reversed(lst):
            if s>=i: continue
            steps+=1
            if steps>4096: break
            L=4
            while L<lim and d[s+L]==d[i+L]: L+=1
            if L>bl: bl, bs = L, s
            if bl==lim: break
        best[i]=(bl,bs)
    # «віртуальне джерело» 4096-k: k нулів, далі дані з початку (лише коли розмір ≤ 4095)
    zbest=[None]*n
    if n<=4095:
        for i in range(n):
            zr=zrun[i]
            if not zr: continue
            lim=min(255,n-i); bl=0; bk=0
            ks=set(range(1,min(zr,16)+1)); ks.add(min(zr,lim))
            for k in ks:
                if k>4096-n or k>lim: continue
                L=k
                while L<lim and d[i+L]==d[L-k]: L+=1
                if L>bl: bl,bk=L,k
            if bl>=4: zbest[i]=(bl,bk)
    for mk in order:
        INF=1<<40; cost=[INF]*(n+1); how=[None]*(n+1); cost[n]=0
        for i in range(n-1,-1,-1):
            c=INF; h=None
            if d[i]!=mk: c=1+cost[i+1]; h=('l',)
            bl,bs=best[i]
            for L in range(4,bl+1):
                v=(3 if L<=18 else 4)+cost[i+L]
                if v<c: c,h=v,('m',L,bs)
            zb=zbest[i]
            if zb:
                for L in range(4,zb[0]+1):
                    v=(3 if L<=18 else 4)+cost[i+L]
                    if v<c: c,h=v,('m',L,4096-min(zb[1],L) if L>=zb[1] else 4096-L)
            cost[i]=c; how[i]=h
        if cost[0]>=INF: continue
        out=bytearray([n&255,n>>8,mk]); i=0
        while i<n:
            h=how[i]
            if h[0]=='l': out.append(d[i]); i+=1
            else:
                _,L,q=h
                if L<=18: out+=bytes((mk,q&255,((q>>8)<<4)|(L-4)))
                else: out+=bytes((mk,q&255,((q>>8)<<4)|15,L-0x13))
                i+=L
        return bytes(out)
    raise ValueError('Формат не може записати ці дані: у них трапляються всі 256 значень байтів, а один із них '
                     'мусить бути маркером копії. Зазвичай графіка має невикористані значення — перевірте дані.')


_TOSE_LOOP = _re.compile(rb'\xcd(..)\x1a\x13\xe5\x21(..)\xbe', _re.S)


def tose_entries(r, dir_kind=False):
    """Входи розпаковувача в банку 0: «LD A,[$4000] / PUSH AF» перед циклом «LD A,[DE] / INC DE / … / CP [HL]».
    dir_kind=False — звичайні (банк у B, адреса в DE); True — Dragon Warrior Monsters (банк у D, номер у E)."""
    res = set()
    for m in _TOSE_LOOP.finditer(r, 0, min(len(r), 0x4000)):
        init = m.group(1)[0] | m.group(1)[1] << 8
        if init >= 0x4000:
            continue
        if dir_kind:
            if r[init:init + 4] != b'\x7a\xea\x00\x21' or r.find(b'\x11\x01\x40\x19', init, init + 24) < 0:
                continue
        elif r[init:init + 4] != b'\x78\xea\x00\x21':
            continue
        k = r.rfind(b'\xfa\x00\x40\xf5', max(0, m.start() - 32), m.start())
        if k >= 0:
            res.add(k)
    return res


def tose_detect(r):
    return len(r) >= 0x8000 and bool(tose_entries(r) or tose_entries(r, True))


def tose_scan(r):
    if not tose_detect(r):
        return []
    import re
    N = len(r)
    NB = N // 0x4000
    cache = {}

    def ok(o):
        if o in cache:
            return cache[o]
        res = None
        if 0x4000 <= o < N - 3:
            sz = r[o] | r[o + 1] << 8
            if sz and sz % 8 == 0 and sz <= 0x2000:
                d = dw_decode(r, o) or (dw_decode(r, o, True) if sz >= 0x1000 else None)
                if d and d[1] < sz + 8 and (o + d[1] - 1) // 0x4000 == o // 0x4000:
                    res = d
        cache[o] = res
        return res
    def off(bk,a): return bk*0x4000+a-0x4000 if a>=0x4000 else a
    def w(p): return r[p]|r[p+1]<<8
    def lin(h,a): return off(h//0x4000,a) if a>=0x4000 else a      # адреса в банку коду
    def o3(p,order='lhb'):
        if p+3>N: return None
        if order=='lhb': a=w(p); b=r[p+2]
        else: b=r[p]; a=w(p+1)
        return off(b,a) if 0x4000<=a<0x8000 and 0<b<NB else None
    refs={}
    def add(o,pos,kind):
        refs.setdefault(o,set()).add(pos)
    # каталоги банків: з $4001 — слова-адреси блоків цього ж банку
    dirs={}
    for b in range(1,NB):
        base=b*0x4000; ws=[]; p=base+1
        if r[base]!=b&0xFF: continue
        while p<base+0x800:
            a=w(p)
            if not 0x4000<=a<0x8000: break
            ws.append(a); p+=2
        dirs[b]=ws
    # ---- Dragon Warrior Monsters: D = банк, E = номер у каталозі
    DZ=tose_entries(r, True)
    if DZ:
        # обгортки (чекають прапорець і викликають вхід) та самі входи
        wraps=set(DZ)
        for e in DZ:
            for m in re.finditer(re.escape(bytes([0xcd,e&255,e>>8])),r[:0x4000]):
                k=r.rfind(b'\xc9',max(0,m.start()-16),m.start())
                if k>=0: wraps.add(k+1)
        callre=re.compile(b'|'.join(re.escape(bytes([op,x&255,x>>8])) for x in wraps for op in (0xcd,0xc3)))
        used=set()
        for m in callre.finditer(r):
            h=m.start(); seg=r[max(0,h-9):h]
            for k in range(len(seg)-3,-1,-1):
                if seg[k]!=0x11: continue
                b,i=seg[k+2],seg[k+1]
                ws=dirs.get(b)
                if ws and i<len(ws) and ok(off(b,ws[i])):
                    used.add(b); break
        for b,ws in dirs.items():
            if len(ws)<1: continue
            dend=0x4001+2*len(ws)
            good=[i for i,a in enumerate(ws) if ok(off(b,a))]
            if min(ws)<dend-2 or not good: continue
            # каталог графіки: майже всі записи — блоки, або на нього є виклик із коду
            if (len(ws)>=2 and len(good)>=0.75*len(ws)) or b in used:
                for i in good: add(off(b,ws[i]),(b*0x4000+1+2*i,-1),'dir')
        res=[]; last=-1
        for o in sorted(refs):
            if o<last: continue
            d=ok(o)
            res.append([o, len(d[0]), d[1], 'toselz', tuple(sorted(refs[o]))])
            last=o+d[1]
        return res
    # ---- Dragon Warrior I & II, III
    LZ=set()
    LZ |= tose_entries(r)
    if not LZ:
        return []
    # обгортки (DW Monsters 2): чекають прапорець і переходять на вхід — викликом або просто далі по коду
    for e in list(LZ):
        k=r.rfind(b'\xc9',max(0,e-12),e)
        if k>=0 and b'\xcd' not in r[k+1:e]: LZ.add(k+1)
        for m in re.finditer(re.escape(bytes([0xcd,e&255,e>>8])),r[:0x4000]):
            k=r.rfind(b'\xc9',max(0,m.start()-16),m.start())
            if k>=0: LZ.add(k+1)
    callre=re.compile(b'|'.join(re.escape(bytes([op,x&255,x>>8])) for x in LZ for op in (0xcd,0xc3)))
    calls=sorted(m.start() for m in callre.finditer(r))
    def lzcall_after(p,lim=48):
        m=callre.search(r,p,min(N,p+lim)); return m.start() if m else None
    # A: immediates
    for h in calls:
        w0=max(h-14,0); seg=r[w0:h]; found=False
        for di in range(len(seg)-3,-1,-1):
            if seg[di]!=0x11: continue
            a=seg[di+1]|seg[di+2]<<8
            if not 0x4000<=a<0x8000: continue
            cands=[]
            for k in range(len(seg)-2,-1,-1):
                if di<=k<=di+2: continue                    # байт усередині самої LD DE
                if seg[k]==0x06: cands.append(k+1)          # LD B,банк
                elif seg[k]==0x01 and k+2<len(seg): cands.append(k+2)   # LD BC,банк·256+…
            for bp in cands:
                if di<=bp<=di+2: continue
                bk=seg[bp]; o=off(bk,a)
                if 0<bk<NB and ok(o): add(o,(w0+di+1,w0+bp),'i'); found=True; break
            if found: break
    # helpers
    def find_helper(sig):
        m=re.search(sig,r[:0x4000],re.S); return m.start() if m else None
    HW=find_helper(rb'\xfa\x00\x40\xf5\x78\xea\x00\x21\x2a\x5f\x2a\x57\xf1\xea\x00\x21\xc9')   # слово з банку B
    H3=find_helper(rb'\x5f\x16\x00\x19\x19\x19\x2a\x5f\x2a\x57\xc9')
    WT=find_helper(rb'\x87\x85\x6f\x30\x01\x24\x2a\x66\x6f\xc9')
    def walk_words(tp,bk,kind,maxn=128):
        for i in range(maxn):
            a=w(tp+2*i)
            if not 0x4000<=a<0x8000: break
            o=off(bk,a)
            if not ok(o): break
            add(o,(tp+2*i,-1),kind)
    def walk3(tp,kind,maxn=128,stride=3,first_null=True):
        for i in range(maxn):
            p=tp+stride*i
            if r[p:p+3]==b'\0\0\0' and (i==0 and first_null): continue
            o=o3(p)
            if o is None or not ok(o): break
            add(o,(p,p+2),kind)
    # B: word table, fixed bank
    if HW is not None:
        for m in re.finditer(rb'\x21(..)\x19(?:\xc5)?(?:\x06(.))?\xcd'+re.escape(bytes([HW&255,HW>>8])),r,re.S):
            h=m.start(); bk=m.group(2)[0] if m.group(2) else None
            if bk is None:
                pre=r[h-12:h]; k=pre.rfind(b'\x06')
                if k<0: continue
                bk=pre[k+1]
            if lzcall_after(m.end()) is None: continue
            a=m.group(1)[0]|m.group(1)[1]<<8
            walk_words(off(bk,a),bk,'B')
    # C1: 21 L H 19 19 19 5e 23 56 23 46 ; C2: helper 5f 87 83 85 6f 7c ce 00 67 5e 23 56 23 46 c9
    for m in re.finditer(rb'\x21(..)\x19\x19\x19\x5e\x23\x56\x23\x46',r,re.S):
        if lzcall_after(m.end()) is None: continue
        walk3(lin(m.start(),w(m.start()+1)),'C1')
    for hm in re.finditer(rb'\x5f\x87\x83\x85\x6f\x7c\xce\x00\x67\x5e\x23\x56\x23\x46\xc9',r,re.S):
        hh=hm.start(); ha=hh if hh<0x4000 else 0x4000|(hh&0x3fff)
        for m in re.finditer(rb'\x21(..)\xcd'+re.escape(bytes([ha&255,ha>>8])),r,re.S):
            if hh>=0x4000 and m.start()//0x4000!=hh//0x4000: continue
            if lzcall_after(m.end(),16) is None: continue
            walk3(lin(m.start(),w(m.start()+1)),'C2')
    # C3: 21 L H cd WT ... 2a 5f 2a 57 2a 47 -> word table -> record lists
    if WT is not None:
        for m in re.finditer(rb'\x21(..)\xcd'+re.escape(bytes([WT&255,WT>>8])),r,re.S):
            q=r.find(b'\x2a\x5f\x2a\x57\x2a\x47',m.end(),m.end()+24)
            if q<0 or lzcall_after(q,16) is None: continue
            tp=lin(m.start(),w(m.start()+1))
            for i in range(64):
                a=w(tp+2*i)
                if not 0x4000<=a<0x8000: break
                walk3(lin(m.start(),a),'C3',first_null=False)
    # C4: 21 L H 19 2a 66 6f b4 c8 5e 23 56 23 46 -> word table -> one record
    for m in re.finditer(rb'\x21(..)\x19\x2a\x66\x6f\xb4\xc8\x5e\x23\x56\x23\x46',r,re.S):
        if lzcall_after(m.end(),16) is None: continue
        tp=lin(m.start(),w(m.start()+1))
        for i in range(128):
            a=w(tp+2*i)
            if a==0: continue
            if not 0x4000<=a<0x8000: break
            q=lin(m.start(),a); o=o3(q)
            if o is None or not ok(o): break
            add(o,(q,q+2),'C4')
    # D: 21 L H 19 5e 23 56 23 e5 06 bk  (записи по 4 байти)
    for m in re.finditer(rb'\x21(..)\x19\x5e\x23\x56\x23\xe5\x06(.)',r,re.S):
        if lzcall_after(m.end(),24) is None: continue
        tp=lin(m.start(),w(m.start()+1)); bk=m.group(2)[0]
        for i in range(128):
            a=w(tp+4*i)
            if not 0x4000<=a<0x8000: break
            o=off(bk,a)
            if not ok(o): break
            add(o,(tp+4*i,-1),'D')
    # E: two-level 3A9D
    if H3 is not None:
        for m in re.finditer(rb'\x21(..)\xcd'+re.escape(bytes([H3&255,H3>>8])),r[:0x4000],re.S):
            T=w(m.start()+1)
            for i in range(64):
                if r[T+3*i:T+3*i+3]==b'\0\0\0': continue
                t2=o3(T+3*i)
                if t2 is None: break
                for j in range(256):
                    if r[t2+3*j:t2+3*j+3]==b'\0\0\0' and j==0: continue
                    rc=o3(t2+3*j)
                    if rc is None: break
                    g=o3(rc+2)
                    if g is None or not ok(g): break
                    add(g,(rc+2,rc+4),'E')
    for m in re.finditer(rb'\x11(..)\x7b\xea(..)\x7a\xea..\x3e(.)\xea',r,re.S):
        a=w(m.start()+1); o=off(m.group(3)[0],a)
        if 0x4000<=a<0x8000 and ok(o): add(o,(m.start()+1,m.start()+12),"E2")
    # каталоги банків: перший блок одразу за каталогом, усі записи — блоки
    for b,ws in dirs.items():
        base=b*0x4000
        dend=0x4001+2*len(ws)
        if len(ws)<2 or min(ws)<dend or (min(ws)!=dend and len(ws)<4): continue   # після перенесень перший блок може бути деінде
        os_=[off(b,a) for a in ws]
        if all(ok(o) for o in os_):
            for i,o in enumerate(os_): add(o,(base+1+2*i,-1),'dir')
    # списки [lo][hi][банк][C][куди lo][куди hi] до $FF
    for m in re.finditer(rb'\x21(..)\x2a\xfe\xff\x28.\x5f\x2a\x57\x2a\x47\x2a\x4f',r,re.S):
        if lzcall_after(m.end(),16) is None: continue
        tp=lin(m.start(),w(m.start()+1))
        for i in range(128):
            p=tp+6*i
            if r[p]==0xFF: break
            o=o3(p)
            if o is None or not ok(o): break
            add(o,(p,p+2),'L6')
    # DWM2: таблиця слів, банк у коді; з номера lim — наступний банк:
    # LD DE,таблиця … ADD HL,HL / ADD HL,DE / LD A,[HL+] / LD E,A / LD A,[HL+] / LD D,A / LD B,банк / LDH A,[n] / CP lim / JR C / INC B
    for m in re.finditer(rb'\x11(..)\xf0.\x6f\xf0.\x67\x29\x19\x2a\x5f\x2a\x57\x06(.)\xf0.\xfe(.)\x38\x01\x04',r,re.S):
        if lzcall_after(m.end(),16) is None: continue
        tp=lin(m.start(),w(m.start()+1)); bk=m.group(2)[0]; lim=m.group(3)[0]
        for i in range(256):
            a=w(tp+2*i)
            if not 0x4000<=a<0x8000: break
            o=off(bk if i<lim else bk+1,a)
            if not ok(o): break
            add(o,(tp+2*i,-1),'W2')
    # Dragon Warrior Monsters 2: адреси лежать у безлічі різних структур (карти, монстри, предмети)
    # як записи [lo][hi][банк], що йдуть поспіль. Шукаємо такі ряди по всьому ROM — лише якщо в грі
    # немає іншого завантажувача з тим самим заголовком розміру (у DW I–III таблиці бувають і в сирих даних).
    raw_loader=any(r[m.end():m.end()+2]!=b'\x1a\xe0' for m in re.finditer(rb'\x1a\x4f\x13\x1a\x47\x13',r[:0x4000]))
    if not raw_loader:
        for o,ps in tose_runs(r,set(refs),ok).items():
            for p in ps: add(o,(p,p+2),'R')
    res = []
    last = -1
    for o in sorted(refs):
        if o < last:
            continue
        d = ok(o)
        res.append([o, len(d[0]), d[1], 'toselz', tuple(sorted(refs[o]))])
        last = o + d[1]
    return res


def tose_runs(r, code, ok):
    """Ряди записів [lo][hi][банк] (≥2 поспіль), що вказують на справжні блоки. Повертає {блок: [позиції записів]}."""
    import bisect
    N = len(r)
    NB = N // 0x4000
    sc = {}

    def strict(o):
        if o in sc:
            return sc[o]
        d = ok(o)
        res = d if d and d[1] < (r[o] | r[o + 1] << 8) else None
        sc[o] = res
        return res

    def rec(p):
        a = r[p] | r[p + 1] << 8
        b = r[p + 2]
        if not (0x4000 <= a < 0x8000 and 0 < b < NB):
            return None
        o = b * 0x4000 + a - 0x4000
        return o if strict(o) else None
    runs = []
    p = 0x4000
    while p < N - 6:
        if rec(p) is not None and rec(p + 3) is not None:
            q = p
            while q + 6 <= N and rec(q + 3) is not None:
                q += 3
            runs.append([(rec(x), x) for x in range(p, q + 3, 3)])
            p = q + 3
        else:
            p += 1
    def end(o):
        d = ok(o) or dw_decode(r, o, True)
        return o + (d[1] if d else 3)
    # ряди, що лежать усередині стиснених потоків надійних блоків, — випадкові збіги
    strong = set(code)
    for rn in runs:
        if len(rn) >= 4:
            strong |= {o for o, _x in rn}
    st = sorted(strong)
    ends_ = [end(o) for o in st]

    def inside(x):
        i = bisect.bisect_right(st, x) - 1
        return i >= 0 and x < ends_[i]
    runs = [rn for rn in runs if not any(inside(x) for _o, x in rn)]
    refs = {}
    for i, rn in enumerate(runs):
        for o, _x in rn:
            refs.setdefault(o, set()).add(i)
    for o in code:
        refs.setdefault(o, set()).add(-1)
    alive = set(refs)
    # перекриття: відкидаємо блок, що налазить на найбільше інших (хибний вказівник у середину потоку)
    while True:
        S = sorted(alive)
        pairs = [(a, b) for a, b in zip(S, S[1:]) if end(a) > b]
        if not pairs:
            break

        def nov(x):
            i = bisect.bisect_right(S, x)
            n = bisect.bisect_left(S, end(x)) - i
            n += sum(1 for y in S[max(0, i - 40):i - 1] if end(y) > x)
            return n

        def score(x):
            return (-1 in refs[x], -nov(x), len(refs[x]))
        a, b = pairs[0]
        alive.discard(a if score(a) < score(b) else b)
    dead = set(refs) - alive

    def sz(o):
        return r[o] | r[o + 1] << 8
    for i, rn in enumerate(runs):
        os_ = [o for o, _x in rn]
        if len(rn) <= 3 and dead & set(os_):
            alive -= set(os_) - code
        if len(rn) == 2 and sz(os_[0]) != sz(os_[1]):
            alive -= set(os_) - code
        if len(rn) <= 3:
            for o in os_:
                if o not in code and strict(o)[1] > 0.95 * sz(o) and all(len(runs[j]) <= 3 for j in refs[o] if j >= 0):
                    alive.discard(o)
    out = {}
    for rn in runs:
        for o, x in rn:
            if o in alive and o not in code:
                out.setdefault(o, []).append(x)
    return out


class ToseFmt(Fmt):
    """Tose LZ: адреса — 16-бітна в коді чи таблиці; банк — окремим байтом (LD B / запис [lo][hi][банк])
    або спільний у коді для цілої таблиці (і в каталогах банків) — тоді блок переносимо лише в межах банку."""
    WARN_BIGGER = True

    def _refs(self, e):
        m = e[4] if len(e) > 4 else None
        return m if isinstance(m, tuple) else ()

    def _xbank(self, e):
        rs = self._refs(e)
        return bool(rs) and all(bp >= 0 for _p, bp in rs)

    def pointers(self, app, e):
        return sorted(p for p, _b in self._refs(e))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def in_place(self, dlg):
        return not self._refs(dlg.entry)

    def bank_size(self, dlg):
        return 0x4000

    def rom_limit(self, dlg):
        return 0x400000, '4 МБ (8-бітний номер банку)'

    def _bank_free(self, app, bk, size):
        lo, hi = bk * 0x4000, min(len(app.rom), (bk + 1) * 0x4000)
        if hi - lo < 0x4000:
            return None
        z = hi
        fill = app.rom[hi - 1]
        if fill in (0, 0xFF):
            while z > lo and app.rom[z - 1] == fill:
                z -= 1
        else:
            return None
        for e in app.entries:
            if lo <= e[0] < hi:
                z = max(z, e[0] + e[2])
        t = z + 2
        return t if t + size <= hi else None

    def free_target(self, dlg):
        app, e = dlg.app, dlg.entry
        need = len(dlg.blob())
        t = self._bank_free(app, e[0] // 0x4000, need)
        if t is None and self._xbank(e):
            own = sorted({x[0] // 0x4000 for x in app.entries if entry_fmt(x) == 'toselz'})
            for b in own:
                t = self._bank_free(app, b, need)
                if t is not None:
                    return t
            # інші банки з порожнім хвостом (з запасом 32 байти — останні нулі можуть бути даними)
            for b in range(1, len(app.rom) // 0x4000):
                if b in own:
                    continue
                t = self._bank_free(app, b, need + 32)
                if t is not None:
                    return t + 32
        return t

    def end_target(self, dlg):
        app, e = dlg.app, dlg.entry
        if not self._xbank(e):
            t = self.free_target(dlg)
            return t if t is not None else e[0]
        n = len(app.rom)
        z = n
        while z > 0x4000 and app.rom[z - 1] == 0xFF:
            z -= 1
        if z < n:
            z = max([z] + [x[0] + x[2] for x in app.entries])
            z = n if z >= n else z + 2
        need = len(dlg.blob())
        if z // 0x4000 != (z + need - 1) // 0x4000:
            z = (z + 0x3FFF) & ~0x3FFF
        if z % 0x4000 == 0:
            z += 1                             # перший байт банку — його номер
        if z + need > 0x400000:                # ROM уже 4 МБ — шукаємо вільне місце всередині
            t = self.free_target(dlg)
            return t if t is not None else e[0]
        return z

    def _problem(self, dlg, tgt):
        e = dlg.entry
        if tgt == e[0]:
            return None
        if tgt < 0x4000:
            return 'Адреса в банку 0: туди блок переносити не можна.'
        if tgt % 0x4000 == 0:
            return ('Перший байт кожного банку — його номер (за ним гра визначає поточний банк). '
                    'Виберіть адресу %s.' % hx(tgt + 1))
        if tgt // 0x4000 != e[0] // 0x4000 and not self._xbank(e):
            return ('Банк блока записаний у коді гри спільно з іншими блоками: перенести можна лише в межах '
                    'банку %02X (%s–%s).' % (e[0] // 0x4000, hx(e[0] // 0x4000 * 0x4000), hx(e[0] // 0x4000 * 0x4000 + 0x3FFF)))
        if tgt + len(dlg.blob()) > 0x400000:
            return 'Гра перемикає банки 8-бітним номером: блок має лежати в перших 4 МБ.'
        return None

    def target_problem(self, dlg, tgt):
        p = self._problem(dlg, tgt)
        return (p, True) if p else None

    def go_check(self, dlg, tgt, blob):
        p = self._problem(dlg, tgt)
        if p:
            return ('Не можна вставити', p)
        if tgt == dlg.entry[0] and len(blob) > dlg.avail():
            return ('Не поміщається', 'Стиснені дані довші за оригінальний блок і перезаписали б сусідні дані, '
                    'а вільного місця %s немає. Спростіть графіку або звільніть місце.'
                    % ('в банку %02X' % (tgt // 0x4000) if not self._xbank(dlg.entry) else 'в ROM'))
        return None

    def repoint(self, app, entry, target, ptrs):
        n = 0
        a = 0x4000 | (target & 0x3FFF)
        want = set(ptrs)
        for p, bp in self._refs(entry):
            if p not in want:
                continue
            app.rom[p], app.rom[p + 1] = a & 0xFF, a >> 8
            if bp >= 0:
                app.rom[bp] = target // 0x4000
            n += 1
        return n

    def post_write(self, app, entry, target, state):
        n = len(app.rom)
        code = app.rom[0x148]
        if code < 9 and n > (0x8000 << code):
            old = 0x8000 << code
            size, c = 0x8000, 0
            while size < n:
                size <<= 1
                c += 1
            app.rom.extend(b'\xFF' * (size - n))
            # гра визначає поточний банк за першим байтом банку ($4000) — у нових банках це їхній номер
            for b in range(old // 0x4000, size // 0x4000):
                app.rom[b * 0x4000] = b & 0xFF
            app.rom[0x148] = c
            x = 0
            for b in app.rom[0x134:0x14D]:
                x = (x - b - 1) & 0xFF
            app.rom[0x14D] = x

    def reprobe(self, app, e):
        r = dw_decode(app.rom, e[0], True)
        return [e[0], len(r[0]), r[1], 'toselz', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = dw_decode(app.rom, target, True)
        return [[target, len(r[0]), r[1], 'toselz', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'gb' and tose_detect(rom)


def scan_tables(rom, platform):
    return tose_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return dw_decode(rom, e[0], True)


def pack(data, kind, meta):
    if not data:
        raise ValueError('Порожні дані.')
    return dw_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    r = dw_decode(rom, off, True)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'toselz': ToseFmt}
