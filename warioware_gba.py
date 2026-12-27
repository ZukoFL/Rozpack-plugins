"""Плагін Rozpack. GBA: WarioWare, Inc.: Mega Microgame$! / Minigame Mania і WarioWare: Twisted! — графіка в «описах» Nintendo R&D1.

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

_CODES = (b'AZWE', b'AZWP', b'AZWJ', b'RZWE', b'RZWP', b'RZWJ')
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


# ---- кодувальник (оптимальний розбір блоків, кілька порогів RLE — береться найкоротший) ----
def nib_enc(lit):
    """-> (data halfwords, Pbits, Qbits, n2)"""
    N = len(lit)
    nibs = [frozenset((v & 15, v >> 4 & 15, v >> 8 & 15, v >> 12)) for v in lit]
    def maxend(lim):
        me = [0] * N; cnt = {}; j = 0
        for i in range(N):
            if j < i: j = i; cnt = {}
            while j < N:
                new = [x for x in nibs[j] if x not in cnt]
                if len(cnt) + len(new) > lim: break
                for x in nibs[j]: cnt[x] = cnt.get(x, 0) + 1
                j += 1
            me[i] = j
            if j > i:
                for x in nibs[i]:
                    cnt[x] -= 1
                    if not cnt[x]: del cnt[x]
        return me
    m2 = maxend(2); m4 = maxend(4)
    INF = 1 << 60
    best = [INF] * (N + 1); ch = [None] * (N + 1); best[N] = 0
    for i in range(N - 1, -1, -1):
        b = 17 + best[i + 1]; c = ('r',)
        kmax = min(256, (m2[i] - i) // 4)
        for k in range(1, kmax + 1):
            v = 18 + 16 * k + best[i + 4 * k]
            if v < b: b, c = v, ('a', k)
        gmax = min(256, (m4[i] - i - 1) // 2)
        for g in range(1, gmax + 1):
            v = 34 + 16 * g + best[i + 1 + 2 * g]
            if v < b: b, c = v, ('b', g)
        best[i] = b; ch[i] = c
    data = []; P = []; Q = []; i = 0; n2 = 0
    while i < N:
        c = ch[i]; n2 += 1
        if c[0] == 'r':
            P.append(0); data.append(lit[i]); i += 1
        elif c[0] == 'a':
            k = c[1]; seg = lit[i:i + 4 * k]
            cols = sorted(set().union(*[nibs[i + t] for t in range(4 * k)]))
            if len(cols) == 1: cols = cols * 2
            ix = {cols[0]: 0, cols[1]: 1}
            P.append(1); Q.append(0)
            data.append(cols[0] | cols[1] << 4 | (k - 1) << 8)
            for g in range(k):
                w = 0
                for h in range(4):
                    v = seg[4 * g + h]
                    for t in range(4): w |= ix[v >> (4 * t) & 15] << (4 * h + t)
                data.append(w)
            i += 4 * k
        else:
            g = c[1]; seg = lit[i:i + 1 + 2 * g]
            cols = sorted(set().union(*[nibs[i + t] for t in range(1 + 2 * g)]))
            while len(cols) < 4: cols.append(cols[0])
            ix = {}
            for t, x in enumerate(cols): ix.setdefault(x, t)
            P.append(1); Q.append(1)
            data.append(cols[0] | cols[1] << 4 | cols[2] << 8 | cols[3] << 12)
            w = g - 1
            for t in range(4): w |= ix[seg[0] >> (4 * t) & 15] << (8 + 2 * t)
            data.append(w)
            for q in range(g):
                w = 0
                for h in range(2):
                    v = seg[1 + 2 * q + h]
                    for t in range(4): w |= ix[v >> (4 * t) & 15] << (8 * h + 2 * t)
                data.append(w)
            i += 1 + 2 * g
    return data, P, Q, n2

def _bits(b):
    out = bytearray()
    for i in range(0, max(len(b), 1), 32):
        w = 0
        for k, x in enumerate(b[i:i + 32]): w |= x << k
        out += struct.pack('<I', w)
    return bytes(out)

def _cnt(v):
    out = bytearray(); z = (v - 1) // 255
    out += b'\0' * z; out.append(v - 255 * z); return out

def rle_enc(h, T):
    """-> (lit list, control bytes, n runs)"""
    N = len(h); lit = []; ctl = bytearray(); n = 0; i = 0
    while i < N:
        # copy run from i: find first j>=i such that h[j]==h[j+1]==... run len >= T+1
        j = i
        while True:
            if j >= N: break
            k = j + 1
            while k < N and h[k] == h[j]: k += 1
            if k - j - 1 >= T: break
            j = k
        if j >= N:
            lit += h[i:N]; ctl += _cnt(N - i); n += 1; break
        k = j + 1
        while k < N and h[k] == h[j]: k += 1
        lit += h[i:j + 1]; ctl += _cnt(j + 1 - i); n += 1
        ctl += _cnt(k - j - 1); n += 1
        i = k
    return lit, bytes(ctl), n


def pack(data, kind, meta):
    data = bytes(data)
    if len(data) % 2:
        raise ValueError('Розмір має бути парним (дані — півслова).')
    if len(data) // 2 > 0xFFFF:
        raise ValueError('Забагато даних: максимум 65535 півслів.')
    H = list(struct.unpack('<%dH' % (len(data) // 2), data))
    fl = (meta or {}).get('fl')
    best = None
    for T in ((2, 3, 4, 6, 8) if fl else (1, 2, 3)):
        lits, ctl, nseg = rle_enc(H, T)
        if nseg > 0xFFFF:
            continue
        blob = bytearray(ctl)
        if fl:
            d, P, Q, ops = nib_enc(lits)
            if ops > 0xFFFF:
                continue
            A = struct.pack('<%dH' % len(d), *d)
            C = _bits(P)
            D = _bits(Q) if Q else b''
            blob += b'\0' * (-len(blob) % 4)
            offA = len(blob) + 16
            offC = offA + len(A) + (-(offA + len(A)) % 4)
            offD = offC + len(C) if D else offC      # бітів D немає — вказівник може бути будь-яким
            blob += struct.pack('<IHHII', offA, len(lits), ops, offC, offD)     # відносні — див. update_table_entry
            blob += A + b'\0' * (-len(A) % 4)
            blob += C + D
        else:
            blob += b'\0' * (len(blob) % 2)
            blob += struct.pack('<%dH' % len(lits), *lits)
        blob += b'\0' * (-len(blob) % 4)
        if best is None or len(blob) < len(best):
            best = bytes(blob)
    if best is None:
        raise ValueError('Забагато сегментів для формату гри (максимум 65535).')
    return best


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'wwg': WWFmt}
