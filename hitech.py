# -*- coding: utf-8 -*-
"""Плагін Rozpack. Hi Tech Expressions: LZ з гамма-кодами Tom and Jerry: Frantic Antics (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Hi Tech Expressions (Tom and Jerry: Frantic Antics)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'htlz': 'Hi Tech LZ', 'htl2': 'Hi Tech LZ (варіант 2)', 'htt2': 'Hi Tech LZ, група тайлів'}


# =====================================================================
#  Блок: [розмір розпакованого (слово)][зсув потоку бітів + 2 (слово)] + байти літер + потік бітів (старшим
#  уперед). Числа — гамма-коди: 1, потім пари (0, біт), закінчує 1. Літери: гамма = к-сть байтів.
#  Повтор: адреса в уже розпакованому (стільки бітів, скільки в поточній довжині виводу), довжина гамма + 2.
#  Варіант 1: перед кожною дією біт (0 — літери, 1 — повтор). Варіант 2: спочатку літери, після літер завжди
#  повтор, після повтору біт (1 — повтор, 0 — літери). На блоки вказують 32-бітні адреси.
# =====================================================================
_HT_SIG1 = bytes.fromhex('30187e003e1855472448d5c72649')
_HT_SIG2 = bytes.fromhex('3618301847f000fe')
_HT_LEA = {bytes((0x41 + 2 * k, 0xF9)) for k in range(7)}


NB=[0]+[x.bit_length() for x in range(1,256)]
def nbits(p): return 8+NB[p>>8] if p>=256 else NB[p]
def tj_decode(r,o,v2=False,maxo=0x10000):
    try:
        n=r[o]<<8|r[o+1];off=r[o+2]<<8|r[o+3]
        if not 0<n<=maxo or off<2: return None
        lit=o+4;bp=o+2+off
        st=[bp,0,0]
        def bit():
            if st[1]==0:
                st[2]=r[st[0]];st[0]+=1;st[1]=8
            st[1]-=1;c=st[2]>>7&1;st[2]=(st[2]<<1)&0xFF;return c
        def gamma():
            v=1
            while not bit():
                v=v<<1|bit()
                if v>0x10000: raise IndexError
            return v
        out=bytearray()
        def litrun():
            nonlocal lit
            L=gamma()
            if lit+L>bp: raise IndexError
            out.extend(r[lit:lit+L]);lit+=L
        def match():
            p=len(out);a=0
            for _ in range(nbits(p)): a=a<<1|bit()
            L=gamma()+2
            if a>=p: raise IndexError
            for k in range(L): out.append(out[a+k])
        if v2:
            litrun()
            while len(out)<n:
                match()
                if len(out)>=n: break
                if not bit():
                    litrun()
                    if len(out)>=n: break
        else:
            while len(out)<n:
                if bit(): match()
                else: litrun()
        if len(out)!=n or lit!=bp: return None
        return bytes(out),st[0]-o
    except IndexError: return None

def _glen(v): return 2*(v.bit_length()-1)+1
def tj_encode(data,v2=False,maxlit=128,maxm=2048,chain=48):
    d=bytes(data);n=len(d)
    if not 0<n<=0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65 535 байт.')
    ml=[0]*n;ma=[0]*n;heads={}
    for p in range(n):
        if p+3<=n:
            key=d[p:p+3];lst=heads.get(key)
            if lst:
                bl=0;ba=0;lim=min(maxm,n-p)
                for a in reversed(lst[-chain:]):
                    L=3
                    while L<lim and d[a+L]==d[p+L]: L+=1
                    if L>bl: bl,ba=L,a
                    if L==lim: break
                ml[p],ma[p]=bl,ba;lst.append(p)
            else: heads[key]=[p]
    INF=1<<60
    pre=[0]*(n+1)
    # cost arrays: A = state where next op needs flag (v1 always; v2 after match), B = v2 after literal (match mandatory)
    cA=[INF]*(n+1);cB=[INF]*(n+1);hA=[None]*(n+1);hB=[None]*(n+1)
    cA[n]=cB[n]=0
    nextB=[n]*(n+2)
    for p in range(n-1,-1,-1):
        nb=nbits(p)
        # match options (from p)
        bm=INF;bo=None
        for L in range(3,ml[p]+1):
            v=nb+_glen(L-2)+cA[p+L]
            if v<bm: bm,bo=v,('m',L,ma[p])
        # literal runs
        bl=INF;blo=None
        Ls=list(range(1,min(maxlit,n-p)+1))
        if v2 and n-p>maxlit:
            q=nextB[p+maxlit+1] if p+maxlit+1<=n else n
            if q-p<=0xFFFF: Ls.append(q-p)
        for L in Ls:
            nxt=cB[p+L] if v2 else cA[p+L]
            v=_glen(L)+8*L+nxt
            if v<bl: bl,blo=v,('l',L)
        if v2:
            cB[p]=bm;hB[p]=bo
            nextB[p]=p if bm<INF else nextB[p+1]
            # state A: flag
            a1=1+bm if bo else INF;a0=1+bl
            if a1<=a0: cA[p],hA[p]=a1,bo
            else: cA[p],hA[p]=a0,blo
        else:
            a1=1+bm if bo else INF;a0=1+bl
            if a1<=a0: cA[p],hA[p]=a1,bo
            else: cA[p],hA[p]=a0,blo
    bits=[];lits=bytearray()
    def put(v,m):
        for i in range(m-1,-1,-1): bits.append(v>>i&1)
    def gam(v):
        k=v.bit_length()-1
        for i in range(k-1,-1,-1): bits.append(0);bits.append(v>>i&1)
        bits.append(1)
    p=0;state='S'
    if v2:
        # first must be literal run without flag
        best=None
        Ls=list(range(1,min(maxlit,n)+1))
        if n>maxlit: Ls.append(nextB[maxlit+1] if maxlit+1<=n else n)
        for L in Ls:
            v=_glen(L)+8*L+(cB[L] if L<n else 0)
            if best is None or v<best[0]: best=(v,L)
        L=best[1];gam(L);lits+=d[:L];p=L;state='B'
    while p<n:
        if v2 and state=='B':
            op=hB[p]
        else:
            op=hA[p]
            bits.append(1 if op[0]=='m' else 0)
        if op[0]=='m':
            _,L,a=op;put(a,nbits(p));gam(L-2);p+=L;state='A'
        else:
            L=op[1];gam(L);lits+=d[p:p+L];p+=L;state='B'
    while len(bits)%8: bits.append(0)
    bb=bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,len(bits),8))
    off=len(lits)+2
    if off>0xFFFF:
        raise ValueError('Забагато байтів без стиснення (понад 65 533) — дані не вміщаються у формат.')
    return bytes((n>>8,n&0xFF,off>>8,off&0xFF))+bytes(lits)+bb


def ht_scan(rom):
    r = bytes(rom)
    s1, s2 = r.find(_HT_SIG1) >= 0, r.find(_HT_SIG2) >= 0
    if not (s1 or s2):
        return []
    n = len(r)
    ptr = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x200 <= v < n - 8 and not v & 1:
                ptr.setdefault(v, []).append(st + 4 * k)
    found = {}
    for p in sorted(ptr):
        kind = x = None
        if s1:
            x = tj_decode(r, p)
            kind = 'htlz'
        if not x and s2:
            x = tj_decode(r, p, True)
            kind = 'htl2'
        if x:
            found[p] = (kind, x)

    def lw(i):
        return int.from_bytes(r[i:i + 4], 'big') if 0 <= i <= n - 4 else 0
    res = []
    end = 0
    for p in sorted(found):
        if p < end:
            continue
        kind, x = found[p]
        refs = ptr[p]
        # LEA адреса,A0 + LEA $A0xxxx,A1 — розпаковка в пам'ять Z80 (звуковий драйвер), не графіка
        if any(r[i - 2:i] == b'\x41\xf9' and r[i + 4:i + 7] == b'\x43\xf9\x00' and r[i + 7] == 0xA0 for i in refs):
            continue
        if len(refs) > 4:
            # «круглі» адреси ($20000…) часто трапляються як числа: лишаємо LEA і записи поруч з іншими блоками
            refs = [i for i in refs if r[i - 2:i] in _HT_LEA or
                    any(lw(j) in found and lw(j) != p and lw(j) & 0xFFFF for j in (i - 4, i + 4))]
        res.append([p, len(x[0]), x[1], kind, {'refs': tuple(refs)}])
        end = p + x[1]
    return res


def ht_unpack(rom, e):
    if e[3] == 'htt2':
        return htt_decode(rom, e[0])
    return tj_decode(rom, e[0], e[3] == 'htl2')


# =====================================================================
#  Blades of Vengeance: тайли шару групами по 8 (256 байтів), кожна група — окремий потік варіанта 2 без
#  слова розміру ([зсув потоку бітів] + літери + біти). Групи — за таблицею 32-бітних адрес; гра розпаковує
#  групу в буфер і пише тайли у відеопам'ять (з дзеркаленням за потреби).
# =====================================================================
_HTT_SIG = bytes.fromhex('3600600848e70c0c24493618')


def htt_decode(r, o):
    if o & 1 or o + 4 > len(r):
        return None
    x = tj_decode(b'\x01\x00' + bytes(r[o:o + 0x600]), 0, True)
    return (x[0], x[1] - 2) if x else None


def htt_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_HTT_SIG) < 0 or r.find(_HT_SIG2) < 0:
        return []
    cache = {}

    def ok(p):
        if p not in cache:
            cache[p] = htt_decode(r, p) if 0x200 <= p < n - 4 else None
        return cache[p]
    lw = lambda i: int.from_bytes(r[i:i + 4], 'big')
    refs = {}
    i = 0
    while i < n - 4:
        j = i
        while j <= n - 4 and ok(lw(j)):
            j += 4
        if j - i >= 32:
            for k in range(i, j, 4):
                refs.setdefault(lw(k), []).append(k)
            i = j
        else:
            i += 2
    res = []
    end = 0
    for p in sorted(refs):
        if p < end:
            continue
        x = cache[p]
        res.append([p, len(x[0]), x[1], 'htt2', {'refs': tuple(refs[p])}])
        end = p + x[1]
    return res


class HTFmt(MDGameFmt):
    """Блоки за 32-бітними адресами — можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt & 1:
            return ('Непарна адреса', 'Блок має починатися з парної адреси (гра читає заголовок словами).')
        if tgt != e[0] and not e[4]['refs']:
            return ('Не можна перенести', 'Вказівника на цей блок не знайдено: блок можна замінити лише на тому ж місці.')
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
        x = ht_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ht_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


def detect(rom, platform):
    r = bytes(rom)
    return platform == 'md' and (r.find(_HT_SIG1) >= 0 or r.find(_HT_SIG2) >= 0)


def scan_tables(rom, platform):
    if platform != 'md':
        return []
    t = htt_scan(rom)
    if not t:
        return ht_scan(rom)
    import bisect
    st = [e[0] for e in t]

    def free(e):
        k = bisect.bisect_right(st, e[0] + e[2] - 1) - 1
        return k < 0 or t[k][0] + t[k][2] <= e[0]
    return [e for e in ht_scan(rom) if free(e)] + t


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ht_unpack(rom, e)


def pack(data, kind, meta):
    if kind == 'htt2':
        if len(data) != 256:
            raise ValueError('Група тайлів має бути рівно 256 байтів (8 тайлів).')
        b = tj_encode(data, True)[2:]
        x = htt_decode(b, 0)
        if not x or x[0] != bytes(data):
            raise ValueError('Не вдалося стиснути групу тайлів.')
        return b
    return tj_encode(data, kind == 'htl2')


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'htlz': HTFmt, 'htl2': HTFmt, 'htt2': HTFmt}
