# -*- coding: utf-8 -*-
"""Плагін Rozpack. Digital Eclipse: RNC ProPack (метод 2) на Game Boy Color (Alice in Wonderland) —
блоки із заголовком RNC і без нього (байт-префікс + потік).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Digital Eclipse (RNC на GBC)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'dern': 'RNC ProPack 2 (GBC)', 'derb': 'RNC ProPack 2 без заголовка (GBC)'}


# =====================================================================
#  Розпаковувач гри — RNC метод 2: два перші біти пропускаються, далі 0 — байт, 1 — повтор
#  (довжина/відстань кодами RNC2), «9» — від 12 до 72 байтів як є, байт 0 після коду довжини — кінець.
#  Блоки: з заголовком 'RNC\x02' (18 байтів) або без нього: [байт-префікс] + потік (виклик пропускає префікс).
#  Гра шукає блоки через код і таблиці рівнів у RAM, тому блоки замінюються лише на місці.
# =====================================================================
_DE_SIG = _re.compile(rb'\x0e\x04\x87\x28.\xcb\x10\x0d\x20\xf8\xf5\x3e\x03\x80\x87\x4f', _re.S)


def al_decode(r,o,skip_hdr=1,maxo=0x10000):
    try:
        q=o+skip_hdr
        st={'a':0}
        b=r[q];q+=1
        A=((b<<1)|1)&0x1FF  # SCF;ADC
        # we model as bit buffer: list
        bits=[]
        class S: pass
        s=S();s.q=q;s.cur=(b<<1|1)&0xFF;   # after ADC: A=(b<<1|1)&0xFF ; carry=b>>7
        def getbit():
            c=(s.cur>>7)&1;s.cur=(s.cur<<1)&0xFF
            if s.cur==0:
                nb=r[s.q];s.q+=1
                c=(nb>>7)&1;s.cur=((nb<<1)|1)&0xFF
            return c
        getbit()  # ADD A,A at 2994 (discard)
        out=bytearray()
        while True:
            if not getbit():
                out.append(r[s.q]);s.q+=1
                if len(out)>maxo: return None
                continue
            C=2;B=0
            if not getbit():
                C=(C<<1)|getbit()
                if getbit():
                    C=((C-1)<<1)|getbit()
                    if C==9:
                        B=0
                        for _ in range(4): B=(B<<1)|getbit()
                        n=2*(3+B)
                        out+=r[s.q:s.q+2*n];s.q+=2*n
                        continue
                lenpath='hi'
            else:
                if not getbit():
                    lenpath='lo'
                else:
                    C=3
                    if getbit():
                        v=r[s.q];s.q+=1
                        if v==0:
                            if getbit(): continue
                            break
                        C=v+8
                    lenpath='hi'
            if lenpath=='hi':
                if getbit():
                    B=getbit()
                    if getbit():
                        B=((B<<1)|getbit())|4
                        if not getbit():
                            B=(B<<1)|getbit()
                    else:
                        if B==0:
                            B=1;B=(B<<1)|getbit()
            d=((B<<8)|r[s.q])+1;s.q+=1
            if d>len(out): return None
            for k in range(C): out.append(out[-d])
            if len(out)>maxo: return None
        return bytes(out),s.q-o
    except IndexError: return None


def _hib(hi):
    if hi==0: return [0]
    if hi==1: return [1,1,0]
    if hi in (2,3): return [1,0,0,hi&1]
    if hi<8: v=hi-4; return [1,v>>1,1,v&1,1]
    v=(hi>>1)&3; return [1,v>>1,1,v&1,0,hi&1]
def _lb(n):
    if n==2: return [1,0]
    if n==3: return [1,1,0]
    if n in (4,5): return [0,n&1,0]
    if n in (6,7): return [0,0,1,n&1]
    if n==8: return [0,1,1,0]
    return None
def rnc2_pack2(data,cand=96):
    data=bytes(data);n=len(data)
    heads={};segs=[None]*n
    for i in range(n-1):
        key=data[i:i+2];lst=heads.setdefault(key,[])
        sg=[];kmax=1;lim=min(255,n-i)   # лічильник копіювання у грі 8-бітний
        for j in reversed(lst[-cand:]):
            if i-j>0x1000: break
            k=2
            while k<lim and data[j+k]==data[i+k]: k+=1
            if k>kmax: sg.append((k,i-j));kmax=k
            if k==lim: break
        segs[i]=sg;lst.append(i)
    INF=1<<40;cost=[INF]*(n+1);how=[None]*(n+1);cost[0]=0
    for i in range(n):
        c0=cost[i]
        if c0>=INF: continue
        if c0+9<cost[i+1]: cost[i+1]=c0+9;how[i+1]=('l',i,1)
        for k in range(12,min(72,n-i)+1,4):
            c=c0+9+8*k
            if c<cost[i+k]: cost[i+k]=c;how[i+k]=('b',i,k)
        lo=2
        for k,d in segs[i] or ():
            hb=len(_hib((d-1)>>8))
            for L in range(lo,k+1):
                if L==2:
                    if d>256: continue
                    c=11
                else:
                    lb=_lb(L);c=(12 if lb is None else 1+len(lb))+hb+8
                if c0+c<cost[i+L]: cost[i+L]=c0+c;how[i+L]=('m',i,L,d)
            lo=k+1
    ops=[];i=n
    while i>0: h=how[i];ops.append(h);i=h[1]
    ops.reverse()
    out=bytearray();slot=[None,0]
    def bit(b):
        if slot[0] is None or slot[1]==8: slot[0]=len(out);slot[1]=0;out.append(0)
        if b: out[slot[0]]|=0x80>>slot[1]
        slot[1]+=1
    bit(0);bit(0)
    for op in ops:
        if op[0]=='l': bit(0);out.append(data[op[1]])
        elif op[0]=='b':
            k=op[2];v=k//4-3
            for b in (1,0,1,1,1): bit(b)
            for s in (3,2,1,0): bit((v>>s)&1)
            out+=data[op[1]:op[1]+k]
        else:
            _,i,L,d=op;v=d-1;hi=v>>8
            bit(1)
            if L==2: bit(1);bit(0);out.append(v&0xFF);continue
            lb=_lb(L)
            if lb is None: bit(1);bit(1);bit(1);out.append(L-8)
            else:
                for b in lb: bit(b)
            for b in _hib(hi): bit(b)
            out.append(v&0xFF)
    for b in (1,1,1,1): bit(b)
    out.append(0);bit(0)
    return bytes(out)


def de_scan(rom):
    r = bytes(rom)
    if not _DE_SIG.search(r):
        return []
    res = {}
    for m in _re.finditer(b'RNC\x02', r):
        o = m.start()
        x = rnc_decompress(r, o)
        if x:
            res[o] = [o, len(x[0]), x[1], 'dern', {'c0': x[1], 'tail': bytes(r[o + 16:o + 18])}]
    # без заголовка: префікс $03, точний кінець потоку; справжні блоки стоять щільно один за одним
    cand = []
    for o in range(len(r) - 4):
        if r[o] != 3:
            continue
        x = al_decode(r, o, maxo=0x4000)
        if x and 16 <= len(x[0]) and len(x[0]) > x[1]:
            cand.append((o, len(x[0]), x[1]))
    cand.sort()
    keep = []
    end = 0
    for c in cand:
        if c[0] >= end:
            keep.append(c)
            end = c[0] + c[2]
    # ланцюжок — лише з інших блоків без заголовка: одиночний «блок» поруч із RNC буває випадковим збігом
    # у звичайних даних (Ghosts'n Goblins: серія байтів $03 перед RNC-блоком)
    starts = {o for o, n, c in keep}
    ends = {o + c for o, n, c in keep}
    for o, n, c in keep:
        if (o + c) in starts or o in ends:
            res.setdefault(o, [o, n, c, 'derb', {'c0': c, 'pre': r[o]}])
    out = []
    end = 0
    for o in sorted(res):
        if o >= end:
            out.append(res[o])
            end = o + res[o][2]
    return out


def de_unpack(rom, e):
    if e[3] == 'dern':
        x = rnc_decompress(rom, e[0])
        return (x[0], x[1]) if x else None
    return al_decode(rom, e[0])


def de_pack(data, kind, meta):
    data = bytes(data)
    if not data:
        raise ValueError('Порожні дані.')
    meta = meta or {}
    c0 = meta.get('c0', 1 << 30)
    hdr = 18 if kind == 'dern' else 1
    p = rnc2_pack2(data)
    if len(p) + hdr > c0:
        p = rnc2_pack2(data, 5000)      # повільніше, але щільніше
    if kind == 'derb':
        return bytes((meta.get('pre', 3),)) + p
    return (b'RNC\x02' + len(data).to_bytes(4, 'big') + len(p).to_bytes(4, 'big') +
            rnc_crc16(data).to_bytes(2, 'big') + rnc_crc16(p).to_bytes(2, 'big') + meta.get('tail', b'\x00\x01') + p)


class DEFmt(Fmt):
    """Адреси блоків — у коді й таблицях рівнів у RAM: лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить ці блоки через код і таблиці рівнів, які Rozpack не переписує: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = de_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _DE_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return de_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return de_unpack(rom, e)


def pack(data, kind, meta):
    return de_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'dern': DEFmt, 'derb': DEFmt}
