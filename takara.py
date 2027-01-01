# -*- coding: utf-8 -*-
"""Плагін Rozpack. Takara: бітовий LZ Battle Arena Toshinden (GB), набори тайлів Samurai Shodown (MD),
LZ Samurai Shodown (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Takara (Battle Arena Toshinden GB, Samurai Shodown MD/SNES)'
PLATFORMS = ('gb', 'md', 'snes')
ORDER = 80
FORMATS = {'tkbt': 'Takara LZ (GB)', 'tkss': 'Samurai Shodown: набір тайлів (маски)',
           'tksn': 'Samurai Shodown LZ (SNES)'}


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


# =====================================================================
#  Samurai Shodown (MD): набори тайлів. Таблиці за індексом набору (знаходяться за кодом $1FD0/$20E2):
#  режим, к-сть тайлів (0 = 256) і три байти адреси (старший, середній, молодший — окремі таблиці).
#  Режими тайла: 0 — 8 байтів маски непорожніх пікселів + півбайти кольорів (молодший першим);
#  1 — 4 площини, на площину байт-маска «новий байт / повтор попереднього» по рядках;
#  2 — те саме по стовпцях. Розпаковувач $2248 пише в буфер $FFD000, звідти DMA; бійців гра потім
#  складає з цих тайлів. Режим 3 — карти фонів (не графіка, не показуються). Набори можна переносити.
# =====================================================================
_TKS_SIG = _re.compile(rb'\x41\xf9(....)\x10\x30\x20\x00\x48\x40\x41\xf9(....)\x10\x30\x20\x00\xe1\x48'
                       rb'\x41\xf9(....)\x10\x30\x20\x00\x20\x40\x43\xf9(....)', _re.S)
_TKS_CNT = _re.compile(rb'\x41\xf9(....)\x10\x30\x10\x00\x66\x04\x30\x3c\x01\x00', _re.S)


def tks_dec_tile(d,o,m):
    t=bytearray(32)
    if m==0:
        mk=d[o:o+8]; q=o+8; ph=1; cur=0
        for r in range(8):
            row=0
            for c in range(8):
                v=0
                if mk[r]>>(7-c)&1:
                    ph^=1
                    if ph==0: cur=d[q]; q+=1; v=cur&15
                    else: v=cur>>4
                row=row<<4|v
            t[4*r:4*r+4]=row.to_bytes(4,'big')
        return bytes(t),q
    q=o
    for pl in range(4):
        hb=0x10<<pl; lb=0x01<<pl
        mk=d[q]; q+=1; cur=0
        for k in range(8):
            if mk>>(7-k)&1: cur=d[q]; q+=1
            if m==1:   # row k
                for j in range(8):
                    if cur>>(7-j)&1: t[4*k+(j>>1)]|= hb if j%2==0 else lb
            else:      # column k
                for rr in range(8):
                    if cur>>(7-rr)&1: t[4*rr+(k>>1)]|= hb if k%2==0 else lb
    return bytes(t),q
def tks_dec_set(d,p,m,n):
    out=bytearray(); q=p
    for _ in range(n):
        t,q=tks_dec_tile(d,q,m); out+=t
    return bytes(out),q-p
def tks_enc_tile(t,m):
    if m==0:
        mk=bytearray(8); nib=[]
        for r in range(8):
            row=int.from_bytes(t[4*r:4*r+4],'big')
            for c in range(8):
                v=row>>(28-4*c)&15
                if v: mk[r]|=0x80>>c; nib.append(v)
        if len(nib)&1: nib.append(0)
        return bytes(mk)+bytes(nib[k]|nib[k+1]<<4 for k in range(0,len(nib),2))
    out=bytearray()
    for pl in range(4):
        hb=0x10<<pl; lb=0x01<<pl
        bs=[]
        for k in range(8):
            v=0
            for j in range(8):
                if m==1: r,c=k,j
                else: r,c=j,k
                if t[4*r+(c>>1)]&(hb if c%2==0 else lb): v|=0x80>>j
            bs.append(v)
        mk=0; dat=bytearray(); prev=0
        for k,v in enumerate(bs):
            if v!=prev: mk|=0x80>>k; dat.append(v); prev=v
        out.append(mk); out+=dat
    return bytes(out)
def tks_enc_set(u,m):
    return b''.join(tks_enc_tile(u[k:k+32],m) for k in range(0,len(u),32))


def tks_tables(rom):
    r = bytes(rom)
    m = _TKS_SIG.search(r)
    c = _TKS_CNT.search(r)
    if not m or not c:
        return None
    hi, mid, lo, md = (int.from_bytes(m.group(k), 'big') for k in (1, 2, 3, 4))
    cnt = int.from_bytes(c.group(1), 'big')
    n = hi - mid
    if not (0 < n < 0x400 and mid - lo == n and max(hi, md, cnt) + n <= len(r)):
        return None
    return hi, mid, lo, md, cnt, n


def tks_scan(rom):
    t = tks_tables(rom)
    if not t:
        return []
    hi, mid, lo, md, cnt, n = t
    r = bytes(rom)
    out = []
    for i in range(n):
        m = r[md + i]
        if m > 2:
            continue
        k = r[cnt + i] or 256
        p = r[hi + i] << 16 | r[mid + i] << 8 | r[lo + i]
        if p + 8 > len(r):
            continue
        try:
            u, cl = tks_dec_set(r, p, m, k)
        except IndexError:
            continue
        out.append([p, len(u), cl, 'tkss', {'i': i, 'm': m, 'n': k, 'refs': (lo + i,), 'tab': (hi, mid, lo)}])
    if len(out) < 16:
        return []
    out.sort(key=lambda e: e[0])
    return out


class TKSFmt(Fmt):
    """Samurai Shodown: набір тайлів можна переносити (адреса — у трьох байтових таблицях)."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def meta_lines(self, app, e):
        return ['набір тайлів №%d, режим %d (%s), %d тайлів' % (e[4]['i'], e[4]['m'],
                ('маска + півбайти', 'площини по рядках', 'площини по стовпцях')[e[4]['m']], e[4]['n'])]

    def pack_for(self, rom, e, data):
        try:
            u, cl = tks_dec_set(bytes(rom), e[0], e[4]['m'], e[4]['n'])
        except IndexError:
            u = None
        if u == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return tks_pack(data, e[4])

    def repoint(self, app, entry, target, ptrs):
        m = entry[4]
        if m['refs'][0] not in ptrs:
            return 0
        hi, mid, lo = m['tab']
        i = m['i']
        app.rom[hi + i] = target >> 16 & 0xFF
        app.rom[mid + i] = target >> 8 & 0xFF
        app.rom[lo + i] = target & 0xFF
        return 1

    def reprobe(self, app, e):
        try:
            u, cl = tks_dec_set(bytes(app.rom), e[0], e[4]['m'], e[4]['n'])
        except IndexError:
            return None
        return [e[0], len(u), cl, 'tkss', e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        try:
            u, cl = tks_dec_set(bytes(app.rom), target, entry[4]['m'], entry[4]['n'])
        except IndexError:
            return []
        return [[target, len(u), cl, 'tkss', entry[4]]]


def tks_pack(data, meta):
    if len(data) != meta['n'] * 32:
        raise ValueError('розмір даних має лишитися %d байтів (%d тайлів)' % (meta['n'] * 32, meta['n']))
    return tks_enc_set(bytes(data), meta['m'])


# =====================================================================
#  Samurai Shodown (SNES): LZ. Заголовок — u16 (старший байт першим): к-сть команд (біт 15 — інший
#  режим, у грі не трапляється). Далі 16-бітні слова прапорців (молодший біт першим) і дані: k одиниць —
#  k байтів як є (серія до кінця слова закінчує його), 0 — повтор: слово w, відстань (w>>4)+1,
#  довжина (w&15)+3. Розпаковувач $C1:0010 пише у WRAM $7F:2000 (копіювання MVN), звідти — у VRAM.
#  Адреси — у 4-байтових таблицях [lo hi банк|C0 00] (фони арен, картинки). ROM 4 МБ без вільного
#  місця, тож лише заміна на місці.
# =====================================================================
_SN_SIG = b'\x8b\xa7\x40\x85\x5c\xa9\x10\x00\x85\x60\xa4\x3c\xa6\x40\xe8\xe8\xe4\x40'
_SN_TAB = _re.compile(rb'(?:..[\xc0-\xff]\x00){8,}', _re.S)


def sn_decode(r, o, maxout=0x10000):
    n = len(r)
    if o + 4 > n:
        return None
    cnt = (r[o] << 8 | r[o + 1]) & 0x7FFF
    if not cnt or r[o] & 0x80:
        return None
    p = o + 2
    out = bytearray()
    while cnt:
        if p + 2 > n:
            return None
        fl = r[p] | r[p + 1] << 8
        p += 2
        bits = 16
        while True:
            if fl & 1:
                k = 0
                while fl & 1:
                    fl >>= 1
                    k += 1
                if p + k > n:
                    return None
                out += r[p:p + k]
                p += k
                cnt -= 1
                if not cnt:
                    break
                bits -= k
                if bits <= 0:
                    break
                fl >>= 1
            else:
                fl >>= 1
            if p + 2 > n:
                return None
            w = r[p] | r[p + 1] << 8
            p += 2
            d = (w >> 4) + 1
            if d > len(out):
                return None
            for _ in range((w & 15) + 3):
                out.append(out[-d])
            if len(out) > maxout:
                return None
            cnt -= 1
            if not cnt or bits == 1:
                break
            bits -= 1
    return bytes(out), p - o


def sn_encode(data):
    d = bytes(data)
    n = len(d)
    if not n or n > 0xE000:
        raise ValueError('Розмір даних має бути від 1 до 57344 байтів.')
    # найкоротший розбір (біти: байт як є ≈ 9, повтор ≈ 17)
    head = {}
    prev = [-1] * n
    for i in range(n - 2):
        k = d[i:i + 3]
        prev[i] = head.get(k, -1)
        head[k] = i
    best = [None] * n
    for i in range(n - 2):           # найдовший збіг для кожної позиції
        j = prev[i]
        bl, bd = 0, 0
        t = 0
        while j >= 0 and i - j <= 4096 and t < 256:
            l = 3
            while l < 18 and i + l < n and d[j + l] == d[i + l]:
                l += 1
            if l > bl:
                bl, bd = l, i - j
                if l == 18:
                    break
            j = prev[j]
            t += 1
        if bl >= 3:
            best[i] = (bl, bd)
    # prev тут шукає лише збіги, що починаються раніше; збіги з перекриттям (d < l) теж годяться
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 0
        b = best[i]
        if b:
            for l in range(3, b[0] + 1):
                if i + l <= n and 17 + cost[i + l] < c:
                    c, h = 17 + cost[i + l], l
        cost[i], how[i] = c, h
    toks = []
    i = 0
    while i < n:
        l = how[i]
        if l:
            toks.append((l, best[i][1]))
            i += l
        else:
            if toks and toks[-1][0] == 0:
                toks[-1] = (0, toks[-1][1] + 1)
            else:
                toks.append((0, 1))
            i += 1
    # запис: слова прапорців
    out = bytearray(2)
    fpos = -1
    rem = 0
    fl = 0
    cmds = 0
    pos = 0

    def newword():
        nonlocal fpos, rem, fl
        if fpos >= 0:
            out[fpos] = fl & 0xFF
            out[fpos + 1] = fl >> 8
        fpos = len(out)
        out.extend(b'\0\0')
        rem = 16
        fl = 0

    for ti, (l, dist) in enumerate(toks):
        if l == 0:
            left = dist
            while left:
                if rem == 0:
                    newword()
                k = min(left, rem)
                fl |= ((1 << k) - 1) << (16 - rem)
                out += d[pos:pos + k]
                pos += k
                left -= k
                cmds += 1
                if k == rem:
                    rem = 0
                else:
                    rem -= k          # далі нуль — це біт наступного повтору
                    if not left:
                        break
        else:
            if rem == 0:
                newword()
            rem -= 1
            w = (dist - 1) << 4 | (l - 3)
            out += bytes((w & 0xFF, w >> 8))
            pos += l
            cmds += 1
    if fpos >= 0:
        out[fpos] = fl & 0xFF
        out[fpos + 1] = fl >> 8
    if cmds >= 0x8000:
        raise ValueError('Забагато команд.')
    out[0] = cmds >> 8
    out[1] = cmds & 0xFF
    return bytes(out)


def sn_scan(rom):
    r = bytes(rom)
    if _SN_SIG not in r:
        return []
    found = {}
    for m in _SN_TAB.finditer(r):
        ent = [(m.start() + 4 * i, (r[m.start() + 4 * i + 2] & 0x3F) << 16 | r[m.start() + 4 * i + 1] << 8 | r[m.start() + 4 * i])
               for i in range((m.end() - m.start()) // 4)]
        good = [(p, o) for p, o in ent if o in found or sn_decode(r, o) and len(sn_decode(r, o)[0]) >= 1024]
        if len(good) < 8:
            continue
        for p, o in good:
            if o not in found:
                x = sn_decode(r, o)
                found[o] = [o, len(x[0]), x[1], 'tksn', {'refs': []}]
            found[o][4]['refs'].append(p)
    return [found[o] for o in sorted(found)]


class TKNFmt(Fmt):
    """Samurai Shodown (SNES): ROM заповнений, лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'у ROM (4 МБ) немає вільного місця для перенесення.'

    def meta_lines(self, app, e):
        return ['адреса в таблицях: ' + ', '.join('0x%X' % p for p in e[4]['refs'])]

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'У ROM немає вільного місця: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def pack_for(self, rom, e, data):
        x = sn_decode(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return sn_encode(data)

    def reprobe(self, app, e):
        x = sn_decode(bytes(app.rom), e[0])
        return [e[0], len(x[0]), max(e[2], x[1]), 'tksn', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    if platform == 'snes':
        return _SN_SIG in bytes(rom)
    if platform == 'md':
        return tks_tables(rom) is not None
    return platform == 'gb' and _TK_SIG.search(bytes(rom), 0, 0x4000) is not None


def scan_tables(rom, platform):
    if platform == 'snes':
        return sn_scan(rom)
    if platform == 'md':
        return tks_scan(rom)
    return tk_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'tksn':
        x = sn_decode(bytes(rom), e[0])
        return (x[0], x[1]) if x else None
    if e[3] == 'tkss':
        try:
            return tks_dec_set(bytes(rom), e[0], e[4]['m'], e[4]['n'])
        except IndexError:
            return None
    x = tk_decode(rom, e[0])
    return (x[0], e[2]) if x else None


def pack(data, kind, meta):
    if kind == 'tksn':
        return sn_encode(data)
    if kind == 'tkss':
        return tks_pack(data, meta)
    return tk_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'tksn':
        x = sn_decode(bytes(rom), off)
        return (len(x[0]), x[1]) if x else None
    if kind == 'tkss':
        return None
    x = tk_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'tkbt': TKFmt, 'tkss': TKSFmt, 'tksn': TKNFmt}
