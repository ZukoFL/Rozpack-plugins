"""Плагін Rozpack. GBA: WarioWare, Inc.: Mega Microgame$! / Minigame Mania — графіка в «описах» Nintendo R&D1.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: WarioWare, Inc. (графіка: RLE півслів + кольорові блоки)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'wwg': 'WarioWare: RLE півслів (+ блоки на 2/4 кольори) за описом'}

# =====================================================================
#  Майже вся графіка гри (тайли, карти екранів, спрайти) записана описами по 16 байтів:
#    [дані u32][керування u32][сегментів u16][розмір у півсловах u16][прапорець u8][0 0 0]
#  Керування — байти довжин сегментів, по черзі «скопіювати n півслів із даних» і «повторити останнє
#  півслово n разів» (байт 0 = 255 і читати далі). Якщо прапорець 0 — дані лежать як є; якщо 1 —
#  «дані» вказують на другий опис [A u32][півслів u16][операцій u16][C u32][D u32]: біти C (від
#  молодшого, слова по 32) вибирають «півслово як є» з A або блок; біти D вибирають тип блоку:
#  2 кольори (півслово: два кольори + к-сть груп; група = 16 пікселів по 1 біту) чи 4 кольори
#  (півслово палітри, півслово з 4 пікселями й к-стю груп; група = 8 пікселів по 2 біти).
#  Гра розпаковує це у VRAM (DMA). Стандартний пошук не знаходить нічого.
#  Розпаковані дані — готовий результат (півслова). Плагін пакує заново (свій кодувальник зазвичай
#  коротший за оригінальний) і переписує опис, тож блок можна і замінити на місці, і перенести.
#  Частини даних лежать перед описом одна за одною; плагін розглядає їх як один блок (адреса —
#  найменша з частин).
# =====================================================================

_CODES = (b'AZWE', b'AZWP', b'AZWJ')
_P0 = 0x08000000

def segs(r,c,seg):
    n=len(r);p=c;vals=[]
    for i in range(seg):
        t=0
        while True:
            if p>=n: return None
            b=r[p];p+=1
            if b==0: t+=255;continue
            t+=b;break
        vals.append(t)
    return vals,p-c
def dec2(r,d2):
    """codec2: desc [A][u16 n][u16 ops][C][D] -> (halfwords bytes, end positions)"""
    A,nh,ops,C,D=struct.unpack_from('<IHHII',r,d2)
    A-=0x8000000;C-=0x8000000;D-=0x8000000
    out=bytearray();p=A
    cw=struct.unpack_from('<I',r,C)[0];cp=C+4;cb=0
    dw=struct.unpack_from('<I',r,D)[0];dp=D+4;db=0
    for op in range(ops):
        b4=cw&1;cw>>=1;cb+=1
        if not b4:
            out+=r[p:p+2];p+=2
        else:
            b5=dw&1;dw>>=1;db+=1
            if not b5:
                fp=r[p]|r[p+1]<<8;p+=2
                c=[fp&15,(fp>>4)&15];k=fp>>8
                for g in range(k+1):
                    ip=r[p]|r[p+1]<<8;p+=2
                    for q in range(4):
                        h=0
                        for j in range(4): h|=c[(ip>>(q*4+j))&1]<<(4*j)
                        out+=struct.pack('<H',h)
            else:
                fp=r[p]|r[p+1]<<8;p+=2
                c=[(fp>>(4*i))&15 for i in range(4)]
                x=r[p]|r[p+1]<<8;p+=2
                h=0
                for j in range(4): h|=c[(x>>(8+2*j))&3]<<(4*j)
                out+=struct.pack('<H',h)
                for g in range((x&0xff)+1):
                    ip=r[p]|r[p+1]<<8;p+=2
                    for q in range(2):
                        h=0
                        for j in range(4): h|=c[(ip>>(q*8+2*j))&3]<<(4*j)
                        out+=struct.pack('<H',h)
            if db==32:
                dw=struct.unpack_from('<I',r,dp)[0];dp+=4;db=0
        if cb==32:
            cw=struct.unpack_from('<I',r,cp)[0];cp+=4;cb=0
    return bytes(out),(A,p,C,cp,D,dp,nh,ops)
def rle(lits,vals):
    out=bytearray();q=0
    for i,t in enumerate(vals):
        if i%2==0: out+=lits[q:q+2*t];q+=2*t
        else: out+=out[-2:]*t
    return bytes(out)
def ww_decode(r,d):
    w0,w1,seg,ol,fl=struct.unpack_from('<IIHHB',r,d)
    x=segs(r,w1-0x8000000,seg)
    if not x: return None
    vals,cl=x
    nl=sum(vals[0::2])
    if fl:
        L,info=dec2(r,w0-0x8000000)
        if len(L)<2*nl: return None
    else:
        L=r[w0-0x8000000:w0-0x8000000+2*nl]
    return rle(L,vals)

def ctrl_bytes(vals):
    out=bytearray()
    for t in vals:
        k=(t-1)//255
        out+=b'\0'*k+bytes([t-255*k])
    return bytes(out)
def rle_split(H):
    """H: list of halfwords -> (lits list, vals)"""
    N=len(H);vals=[];lits=[];i=0
    cur=0  # current literal count
    while i<N:
        # run length of H[i]==H[i-1]
        if i>0 and cur>=0 and H[i]==H[i-1]:
            j=i
            while j<N and H[j]==H[i-1]: j+=1
            r=j-i
            if r>=2 and cur>0:
                vals.append(cur);vals.append(r);cur=0;i=j;continue
        lits.append(H[i]);cur+=1;i+=1
    if cur: vals.append(cur)
    return lits,vals
def nib(h): return {(h>>s)&15 for s in (0,4,8,12)}
def codec2(L):
    N=len(L);INF=1<<60
    ns=[nib(h) for h in L]
    best=[INF]*(N+1);ch=[None]*N;best[N]=0
    for i in range(N-1,-1,-1):
        b=16+9+best[i+1];c=('l',)
        # mode2
        s=set();g=0;j=i
        while g<256 and j+4<=N:
            s|=ns[j]|ns[j+1]|ns[j+2]|ns[j+3]
            if len(s)>2: break
            g+=1;j+=4
            v=2+16+16*(g+1)+16*g+best[j]  # bits: C+D flags(2) + fp(16) + g*16
            v=18+16*g+best[j]
            if v<b: b=v;c=('2',g,frozenset(s))
        # mode3
        if i<N:
            s=set(ns[i]);g=0;j=i+1
            if len(s)<=4:
                while g<256 and j+2<=N:
                    s|=ns[j]|ns[j+1]
                    if len(s)>4: break
                    g+=1;j+=2
                    v=2+32+16*g+best[j]
                    if v<b: b=v;c=('3',g,frozenset(s))
        best[i]=b;ch[i]=c
    A=bytearray();cbits=[];dbits=[];i=0;ops=0
    while i<N:
        c=ch[i];ops+=1
        if c[0]=='l':
            A+=struct.pack('<H',L[i]);cbits.append(0);i+=1
        elif c[0]=='2':
            g=c[1];cols=sorted(c[2])+[0]*(2-len(c[2]));cols=cols[:2]
            idx={v:k for k,v in enumerate(cols)}
            A+=struct.pack('<H',cols[0]|cols[1]<<4|(g-1)<<8)
            for q in range(g):
                ip=0
                for t in range(4):
                    h=L[i+4*q+t]
                    for j in range(4): ip|=idx[(h>>(4*j))&15]<<(t*4+j)
                A+=struct.pack('<H',ip)
            cbits.append(1);dbits.append(0);i+=4*g
        else:
            g=c[1];cols=sorted(c[2])+[0]*(4-len(c[2]));cols=cols[:4]
            idx={v:k for k,v in enumerate(cols)}
            A+=struct.pack('<H',cols[0]|cols[1]<<4|cols[2]<<8|cols[3]<<12)
            h=L[i];x=(g-1)
            for j in range(4): x|=idx[(h>>(4*j))&15]<<(8+2*j)
            A+=struct.pack('<H',x)
            for q in range(g):
                ip=0
                for t in range(2):
                    h=L[i+1+2*q+t]
                    for j in range(4): ip|=idx[(h>>(4*j))&15]<<(t*8+2*j)
                A+=struct.pack('<H',ip)
            cbits.append(1);dbits.append(1);i+=1+2*g
    def words(bits):
        w=bytearray()
        for k in range(0,max(len(bits),1)+31,32):
            v=0
            for j,b in enumerate(bits[k:k+32]): v|=b<<j
            w+=struct.pack('<I',v)
            if k+32>len(bits): break
        return bytes(w)
    return bytes(A),words(cbits),words(dbits),ops


def ww_scan(rom):
    r = bytes(rom)
    n = len(r)
    out = []
    for d in range(0, n - 16, 4):
        if r[d + 12] > 1 or r[d + 13] or r[d + 14] or r[d + 15]:
            continue
        w0, w1, seg, ol, fl = struct.unpack_from('<IIHHB', r, d)
        if not seg or not ol or not (_P0 <= w0 < _P0 + n and _P0 <= w1 < _P0 + n):
            continue
        x = segs(r, w1 - _P0, seg)
        if not x or sum(x[0]) != ol:
            continue
        nl = sum(x[0][0::2])
        if fl:
            d2 = w0 - _P0
            if d2 + 16 > n:
                continue
            A, nh, ops, C, D = struct.unpack_from('<IHHII', r, d2)
            if nh != nl or not all(_P0 <= p < _P0 + n for p in (A, C, D)):
                continue
            try:
                L, info = dec2(r, d2)
            except (IndexError, struct.error):
                continue
            if len(L) != 2 * nl:
                continue
            parts = [(info[0], info[1]), (info[2], info[3]), (info[4], info[5]), (d2, d2 + 16),
                     (w1 - _P0, w1 - _P0 + x[1])]
        else:
            parts = [(w0 - _P0, w0 - _P0 + 2 * nl), (w1 - _P0, w1 - _P0 + x[1])]
        s = min(p[0] for p in parts)
        e = max(p[1] for p in parts)
        if s % 2 or e - s > 0x30000:
            continue
        # місце блоку — до самого опису, якщо між кінцем даних і описом лише вирівнювання/FF
        room = d - s if s < d and e <= d and all(x in (0, 0xFF) for x in r[e:d]) else e - s
        out.append([s, 2 * ol, room, 'wwg', {'desc': d, 'fl': fl}])
    return out


def _desc(rom, e):
    return (e[4] or {}).get('desc')


class WWFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [_desc(app.rom, e)]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        if tgt % 4:
            return 'Адреса має бути кратна 4 (у даних є 32-бітні слова).'
        return None

    def repoint(self, app, entry, target, ptrs):
        return 1                        # усе переписує update_table_entry

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        d = m.get('desc')
        if d is None:
            return None
        rom = app.rom
        ol = struct.unpack_from('<H', rom, d + 10)[0]
        # блок: [керування][до 4][опис2 + A + C + D] або [керування][до 2][півслова]
        p = target
        vals = []
        tot = 0
        while tot < ol:
            t = 0
            while True:
                b = rom[p]
                p += 1
                if b == 0:
                    t += 255
                    continue
                t += b
                break
            vals.append(t)
            tot += t
        seg = len(vals)
        if m.get('fl'):
            q = (p + 3) & ~3
            A, nh, ops, C, D = struct.unpack_from('<IHHII', rom, q)
            if A < _P0:                 # ще відносні зсуви — переводимо в адреси
                struct.pack_into('<IHHII', rom, q, _P0 + target + A, nh, ops, _P0 + target + C, _P0 + target + D)
            w0 = _P0 + q
        else:
            w0 = _P0 + ((p + 1) & ~1)
        struct.pack_into('<IIH', rom, d, w0, _P0 + target, seg)
        return ', оновлено опис'


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return ww_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    d = _desc(rom, e)
    try:
        x = ww_decode(bytes(rom), d)
    except (IndexError, struct.error):
        return None
    return (x, e[2]) if x else None


def pack(data, kind, meta):
    data = bytes(data)
    if len(data) % 2:
        raise ValueError('Розмір має бути парним (дані — півслова).')
    if len(data) // 2 > 0xFFFF:
        raise ValueError('Забагато даних: максимум 65535 півслів.')
    H = list(struct.unpack('<%dH' % (len(data) // 2), data))
    lits, vals = rle_split(H)
    blob = bytearray(ctrl_bytes(vals))
    if (meta or {}).get('fl'):
        A, C, D, ops = codec2(lits)
        blob += b'\0' * (-len(blob) % 4)
        q = len(blob)
        offA = q + 16
        offC = offA + len(A) + (-(offA + len(A)) % 4)
        offD = offC + len(C)
        blob += struct.pack('<IHHII', offA, len(lits), ops, offC, offD)     # відносні — див. update_table_entry
        blob += A + b'\0' * (-len(A) % 4)
        blob += C + D
    else:
        blob += b'\0' * (len(blob) % 2)
        blob += struct.pack('<%dH' % len(lits), *lits)
    blob += b'\0' * (-len(blob) % 4)
    return bytes(blob)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'wwg': WWFmt}
