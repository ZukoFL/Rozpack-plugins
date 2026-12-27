# -*- coding: utf-8 -*-
"""Плагін Rozpack. Winkysoft: LZ графіки Ghost Chaser Densei (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Winkysoft (Ghost Chaser Densei)'
PLATFORMS = ('snes',)
ORDER = 78
FORMATS = {'wklz': 'Winkysoft LZ (Ghost Chaser Densei)'}


# =====================================================================
#  Розпаковувач $81:8BB1 (джерело $60–$62, приймач у WRAM через $2180). Біти керування — з байтів
#  потоку, старший біт першим (байт керування читається, коли попередній вичерпано):
#    1            — байт як є;
#    0 1 w(2 байти, старший перший)
#                 — копія: відстань 2000h − (w >> 3), довжина (w & 7) + 2; якщо w & 7 = 0 —
#                   ще байт e: e = 0 — кінець потоку, інакше довжина e + 1;
#    0 0 x y b    — копія: довжина 2·x + y + 2, відстань 100h − b.
#  Адреси потоків гра бере з команд сценаріїв (параметри по 6 байтів), прямих вказівників у ромі немає.
#  Тому блоки шукаються перебором: потік має закінчитися кінцевою командою, а всі копії — посилатися
#  на вже розпаковане. Із кількох розборів, що закінчуються в одному місці, береться той, що дає
#  розмір, кратний 32 (найбільший; при рівності — пізніший початок). Лише заміна на місці.
# =====================================================================
_WK_SIG = bytes.fromhex('0666900c2666bd0000c9fff0c2e885670667b0e3066690082666bd0000e8856706679027')


def wk_probe(r, o, n, maxout=0x20000):
    p=o; out=0; c=0; cnt=0
    def bit():
        nonlocal p,c,cnt
        if cnt==0:
            if p>=n: raise IndexError
            c=r[p]; p+=1; cnt=8
        cnt-=1; b=c>>7&1; c=(c<<1)&255; return b
    try:
        while True:
            if bit():
                p+=1; out+=1
            elif bit():
                if p+2>n: return None
                w=r[p]<<8|r[p+1]; p+=2
                k=w&7
                if k: L=k+2
                else:
                    e=r[p]; p+=1
                    if e==0: return (out, p-o) if p<=n else None
                    L=e+1
                if 0x2000-(w>>3)>out: return None
                out+=L
            else:
                L=bit()*2; L+=bit()+2
                if 0x100-r[p]>out: return None
                p+=1; out+=L
            if out>maxout or p>n: return None
    except IndexError: return None


def wk_decode(r, o, maxout=0x20000):
    """(дані, довжина стиснених) або None."""
    n = len(r)
    p = o
    out = bytearray()
    c = cnt = 0

    def bit():
        nonlocal p, c, cnt
        if cnt == 0:
            c = r[p]
            p += 1
            cnt = 8
        cnt -= 1
        b = c >> 7 & 1
        c = (c << 1) & 255
        return b
    try:
        while True:
            if bit():
                out.append(r[p])
                p += 1
            elif bit():
                w = r[p] << 8 | r[p + 1]
                p += 2
                k = w & 7
                if k:
                    ln = k + 2
                else:
                    e = r[p]
                    p += 1
                    if e == 0:
                        break
                    ln = e + 1
                s_ = len(out) - (0x2000 - (w >> 3))
                if s_ < 0:
                    return None
                for i in range(ln):
                    out.append(out[s_ + i])
            else:
                ln = bit() * 2
                ln += bit() + 2
                s_ = len(out) - (0x100 - r[p])
                p += 1
                if s_ < 0:
                    return None
                for i in range(ln):
                    out.append(out[s_ + i])
            if len(out) > maxout or p > n:
                return None
    except IndexError:
        return None
    return bytes(out), p - o


def wk_encode(data, depth=1024):
    d=bytes(data); n=len(d)
    INF=1<<60
    head={}; prev=[-1]*n
    M=[None]*n
    for i in range(n):
        lst=[]
        if i+1<n:
            key=d[i:i+2]; j=head.get(key,-1); bl=1; cnt=0
            while j>=0 and i-j<=0x2000 and cnt<depth:
                if d[j+bl:j+bl+1]==d[i+bl:i+bl+1] or bl<2:
                    l=0; lim=min(256,n-i)
                    while l<lim and d[j+l]==d[i+l]: l+=1
                    if l>bl:
                        bl=l; lst.append((l,i-j))
                        if l==lim: break
                j=prev[j]; cnt+=1
            prev[i]=head.get(key,-1); head[key]=i
        M[i]=lst
    cost=[INF]*(n+1); ch=[None]*(n+1); cost[n]=0
    for i in range(n-1,-1,-1):
        best=9+cost[i+1]; b=None
        lo=2
        for l,dist in M[i]:
            for k in range(lo,l+1):
                if dist<=256 and k<=5: c=12
                elif k>=3 and k<=9: c=18
                else: c=26
                v=c+cost[i+k]
                if v<best: best,b=v,(k,dist)
            lo=l+1
        cost[i]=best; ch[i]=b
    out=bytearray(); st={'pos':-1,'cnt':0}
    def bit(b):
        if st['cnt']==0:
            st['pos']=len(out); out.append(0); st['cnt']=8
        st['cnt']-=1
        if b: out[st['pos']]|=1<<st['cnt']
    i=0
    while i<n:
        c=ch[i]
        if c is None:
            bit(1); out.append(d[i]); i+=1; continue
        k,dist=c
        if dist<=256 and k<=5:
            bit(0); bit(0); x=k-2; bit(x>>1); bit(x&1); out.append((0x100-dist)&255)
        else:
            bit(0); bit(1); w=(0x2000-dist)<<3
            if 3<=k<=9: w|=k-2; out+=bytes((w>>8,w&255))
            else: out+=bytes((w>>8,w&255,k-1))
        i+=k
    bit(0); bit(1); out+=b'\x00\x00\x00'
    return bytes(out)


def _wk_select(C):
    C=sorted(c for c in C if c[1]>=512)
    byend={}
    for o,ol,cl in C: byend.setdefault(o+cl,[]).append((o,ol,cl))
    best=[]
    for e,g in byend.items():
        rnd=[c for c in g if c[1]%32==0]
        if rnd:
            m=max(c[1] for c in rnd); cand=[c for c in rnd if c[1]==m]
            best.append(max(cand))          # tie -> later start
        else:
            best.append(min(g))
    best.sort()
    acc=[]; last=-1
    for c in best:
        if c[0]<last: continue
        acc.append(c); last=c[0]+c[2]
    return acc


def wk_scan(rom):
    r = bytes(rom)
    if r.find(_WK_SIG) < 0:
        return []
    n = len(r)
    cands = []
    for o in range(n):
        x = wk_probe(r, o, n)
        if x and x[0] >= 64:
            cands.append((o, x[0], x[1]))
    return [[o, ol, cl, 'wklz', None] for o, ol, cl in _wk_select(cands)]


class WinkyFmt(Fmt):
    """Адреси блоків — у командах сценаріїв: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу блоку записано в сценаріях гри.'

    def pack_for(self, rom, e, data):
        if len(data) != e[1]:
            raise ValueError('Розмір розпакованих даних має лишитися %d байтів.' % e[1])
        blob = wk_encode(data)
        if len(blob) > e[2]:
            blob = min(blob, wk_encode(data, 8192), key=len)     # глибший пошук збігів
        return blob

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу блоку записано в сценаріях гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = wk_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'wklz', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and bytes(rom).find(_WK_SIG) >= 0


def scan_tables(rom, platform):
    return wk_scan(rom) if platform == 'snes' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return wk_decode(bytes(rom), e[0])


def pack(data, kind, meta):
    return wk_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = wk_decode(bytes(rom), off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'wklz': WinkyFmt}
