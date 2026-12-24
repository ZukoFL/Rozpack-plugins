# -*- coding: utf-8 -*-
"""Плагін Rozpack. Virgin Games / Eurocom: LZ зі змінною шириною полів (The Jungle Book,
RoboCop versus The Terminator, Mega Drive); зворотний LZ Atlantis: The Lost Empire (Game Boy Color);
ресурси EDL і LZ77 Harry Potter and the Chamber of Secrets (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import deque

API = 1
NAME = 'Virgin / Eurocom (MD, GBC, GBA)'
PLATFORMS = ('md', 'gb', 'gba')
ORDER = 72
FORMATS = {'eurolz': 'Virgin LZ', 'eglz': 'Eurocom LZ з кінця (Atlantis, GBC)',
           'edl': 'Eurocom EDL (DEFLATE-подібне, GBA)', 'eclz': 'Eurocom: ресурс LZ77 BIOS (GBA)'}


# =====================================================================
#  Бітовий потік від старшого біта (гра читає його словами; початок може бути непарним).
#  [4 біти D][4 біти L] — ширина поля відстані і довжини; далі:
#    1 + 8 біт — байт як є;  0 + D біт відстані (0 — кінець) + L біт довжини − 3 — копія.
#  The Jungle Book: вихід іде в кільце 4 КБ (і звідти у VRAM) — відстань до 4095.
#  RoboCop versus The Terminator: розпаковка прямо в RAM — відстань обмежена лише шириною поля.
#  Блоки вказано 32-бітними адресами (описи рівнів тощо).
# =====================================================================
_EURO_SIG2 = bytes.fromhex('2c499cc0bdfcffff00006a04dcfc1000')        # копія з кільця 4 КБ
_EURO_SIG_RAM = bytes.fromhex('244994c03005c481b6406a08')            # копія прямо з виводу
EURO_MAX_OUT = 0x20000


def euro_window(rom):
    """Найбільша відстань копії для розпаковувача в цьому ROM (0 — розпаковувача немає)."""
    if rom.find(_EURO_SIG2) >= 0:
        return 0xFFF
    if rom.find(_EURO_SIG_RAM) >= 0:
        return 0x7FFF
    return 0


def euro_decompress(rom, off, max_out=EURO_MAX_OUT, strict=True, maxd=0x7FFF):
    """(дані, довжина_стисненого) або None. strict — без читань ще не записаних даних."""
    N = len(rom) * 8
    p = off * 8

    def get(k):
        nonlocal p
        if p + k > N:
            raise IndexError
        v = 0
        for _ in range(k):
            v = (v << 1) | ((rom[p >> 3] >> (7 - (p & 7))) & 1)
            p += 1
        return v
    out = bytearray()
    try:
        db = get(4)
        lb = get(4)
        if not db:
            return None
        while True:
            if get(1):
                out.append(get(8))
            else:
                d = get(db)
                if d == 0:
                    break
                L = get(lb) + 3
                if d > maxd:
                    return None
                if d > len(out):
                    if strict:
                        return None
                    out += bytes(L)
                    continue
                q = len(out) - d
                if d >= L:
                    out += out[q:q + L]
                else:
                    for _ in range(L):
                        out.append(out[q])
                        q += 1
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    if not out:
        return None
    return bytes(out), (p + 7) // 8 - off


def _euro_matches(data, win):
    """Для кожної позиції і кожного вікна 2^db−1 (db 10…15) — найдовший збіг (до 66) і його відстань."""
    n = len(data)
    wins = [w for w in (1023, 2047, 4095, 8191, 16383, 32767) if w <= win]
    nw = len(wins)
    bl = [[0] * nw for _ in range(n)]
    bd = [[0] * nw for _ in range(n)]
    heads = {}
    prev = [-1] * n
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            s = heads.get(key, -1)
            prev[i] = s
            heads[key] = i
            lim = min(66, n - i)
            top = 0
            tries = 0
            bli = bl[i]
            bdi = bd[i]
            while s >= 0 and i - s <= win and tries < 256:
                if top < lim and (top < 3 or data[s + top] == data[i + top]):
                    L = 3
                    while L < lim and data[s + L] == data[i + L]:
                        L += 1
                    if L > top:
                        top = L
                        d = i - s
                        for w in range(nw):
                            if d <= wins[w] and L > bli[w]:
                                bli[w] = L
                                bdi[w] = d
                        if L == lim:
                            break
                s = prev[s]
                tries += 1
    return wins, bl, bd


def euro_compress(data, win=0xFFF):
    data = bytes(data)
    n = len(data)
    if not n or n > EURO_MAX_OUT:
        raise ValueError('Розмір даних — від 1 до %d байт.' % EURO_MAX_OUT)
    wins, bl, bd = _euro_matches(data, win)
    best = None
    for w, wv in enumerate(wins):
        db = wv.bit_length()
        if w and wins[w - 1] >= n:
            break                       # ширше вікно вже нічого не дасть
        for lb in (3, 4, 5, 6):
            maxL = (1 << lb) + 2
            mc = 1 + db + lb
            cost = [0] * (n + 1)
            how = [1] * (n + 1)
            for i in range(n - 1, -1, -1):
                c, h = 9 + cost[i + 1], 1
                top = min(bl[i][w], maxL)
                if top >= 3:
                    for L in range(3, min(top, 10) + 1):
                        v = mc + cost[i + L]
                        if v < c:
                            c, h = v, L
                    if top > 10:
                        for L in (top, top - 1, (top + 10) // 2):
                            v = mc + cost[i + L]
                            if v < c:
                                c, h = v, L
                cost[i], how[i] = c, h
            if best is None or cost[0] < best[0]:
                best = (cost[0], db, lb, w, how)
    _c, db, lb, w, how = best
    out = bytearray()
    acc = 0
    nb = 0

    def put(v, k):
        nonlocal acc, nb
        acc = (acc << k) | v
        nb += k
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    put(db, 4)
    put(lb, 4)
    i = 0
    while i < n:
        L = how[i]
        if L == 1:
            put(1, 1)
            put(data[i], 8)
        else:
            put(0, 1)
            put(bd[i][w], db)
            put(L - 3, lb)
        i += L
    put(0, 1 + db)
    if nb:
        put(0, 8 - nb)
    return bytes(out) + (b'\x00' if len(out) & 1 else b'')


def euro_scan(rom):
    n = len(rom)
    win = euro_window(rom)
    if not win:
        return []
    ring = win == 0xFFF
    cand = set()
    for st in (0, 2):
        a = array('I')
        a.frombytes(bytes(rom[st:st + ((n - st) & ~3)]))
        if sys.byteorder == 'little':
            a.byteswap()
        cand.update(x for x in a if 0x200 <= x < n)
    res = []
    for o in sorted(cand):
        h = rom[o]
        if h >> 4 < (10 if ring else 8) or not 2 <= (h & 15) <= 8:
            continue
        r = euro_decompress(rom, o, maxd=win)
        if not r or not r[1] < len(r[0]) <= r[1] * (20 if ring else 64):
            continue
        if ring and (len(r[0]) < 1024 or len(r[0]) & 31):
            continue
        if not ring and len(r[0]) < 256:
            continue
        res.append([o, len(r[0]), r[1], 'eurolz', {'win': win}])
    out = []
    end = -1
    for e in res:
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


# =====================================================================
#  Atlantis: The Lost Empire (GBC): [розмір LE][довжина потоку LE] + потік, який читається з кінця
#  (байти назад, біти старшим уперед), вивід теж будується з кінця. Числа: 2 біти — ширина (4/8/12/16
#  бітів), далі значення. Перший біт: 0 — серія байтів як є (к-сть — число), 1 — повтор; після серії
#  завжди повтор, після повтору біт. Повтор: зсув (число) і довжина (число + 3). Адреси блоків — у
#  записах рівнів разом із банком, тож блок можна замінити лише на тому ж місці.
# =====================================================================
_EG_RE = _re.compile(rb'\x7b\xea..\x7a\xea..\x4e\x23\x46\x23\xe5\x62\x6b\x09\x54\x5d', _re.S)
def eg_decode(r,o,maxn=0x8000):
    """o — [розмір LE][W2 LE] + потік; біти читаються з кінця (o+3+W2) назад."""
    try:
        n=r[o]|r[o+1]<<8; w2=r[o+2]|r[o+3]<<8
        if not 0<n<=maxn or w2<1 or o+3+w2>=len(r): return None
        st={'p':o+3+w2}
        b=r[st['p']]; st['p']-=1
        st['reg']=((b<<1)|1)&0xff; first=b>>7
        def bit():
            c=st['reg']>>7; st['reg']=(st['reg']<<1)&0xff
            if st['reg']==0:
                nb=r[st['p']]; st['p']-=1
                if st['p']<o+3: raise IndexError
                st['reg']=((nb<<1)|1)&0xff; c=nb>>7
            return c
        def num():
            s=bit()*2+bit()
            k=(4,8,12,16)[s]; v=0
            for _ in range(k): v=(v<<1)|bit()
            return v
        R=bytearray(); flag=first
        while True:
            if not flag:
                c=num()
                if c==0 or len(R)+c>n: return None
                for _ in range(c):
                    v=0
                    for _ in range(8): v=(v<<1)|bit()
                    R.append(v)
                if len(R)==n: break
            off=num(); L=num()+3
            if off<1 or off>len(R) or len(R)+L>n: return None
            for _ in range(L): R.append(R[-off])
            if len(R)==n: break
            flag=bit()
        return bytes(R[::-1]), w2+4, st['p']
    except IndexError: return None

_EG_T = ((16, 6), (256, 10), (4096, 14), (65536, 18))   # (межа, біти коду числа)


def _eg_nb(v):
    for lim, b in _EG_T:
        if v < lim:
            return b
    return None


def eg_encode(data):
    d = bytes(data)
    n = len(d)
    if not 0 < n < 0x10000:
        raise ValueError('Розмір даних: 1–65535 байтів.')
    R = d[::-1]
    INF = 1 << 60
    dpm = [INF] * (n + 1)     # після збігу / на початку
    dpl = [INF] * (n + 1)     # після серії
    bm = [None] * (n + 1)
    bl = [0] * (n + 1)
    dpm[0] = 0
    tiers = ((1, 15, 6), (16, 255, 10), (256, 4095, 14), (4096, 65535, 18))
    dqs = [deque() for _ in tiers]
    heads = {}
    for i in range(n + 1):
        if i:
            best = INF
            for t, (a, b, cb) in enumerate(tiers):
                dq = dqs[t]
                k = i - a
                if k >= 0 and dpm[k] < INF:
                    v = dpm[k] - 8 * k
                    while dq and dq[-1][0] >= v:
                        dq.pop()
                    dq.append((v, k))
                while dq and dq[0][1] < i - b:
                    dq.popleft()
                if dq:
                    c = dq[0][0] + 8 * i + 1 + cb
                    if c < best:
                        best = c
                        bl[i] = dq[0][1]
            dpl[i] = best
        if i == n:
            break
        # збіг: з dpl без біта, з dpm з бітом
        base = min(dpl[i], dpm[i] + 1)
        src = 1 if dpl[i] <= dpm[i] + 1 else 0
        if base < INF and i + 3 <= n:
            lst = heads.get(R[i:i + 3])
            if lst:
                bestL = 2
                for j in reversed(lst[-256:]):
                    o = i - j
                    if o > 0xFFFF:
                        break
                    L = 0
                    m = min(n - i, 0xFFFF + 3)
                    while L < m and R[j + L] == R[i + L]:
                        L += 1
                    if L <= bestL:
                        continue
                    ob = _eg_nb(o)
                    cand = set(range(bestL + 1, min(L, 18) + 1))
                    cand.update(x for x in (L, 18, 258, 4098) if bestL < x <= L)
                    for LL in cand:
                        c = base + ob + _eg_nb(LL - 3)
                        if c < dpm[i + LL]:
                            dpm[i + LL] = c
                            bm[i + LL] = (i, src, o, LL)
                    bestL = L
                    if L == m:
                        break
        if i + 3 <= n:
            heads.setdefault(R[i:i + 3], []).append(i)
    toks = []
    j = n
    st = 1 if dpl[n] < dpm[n] else 0
    while j > 0:
        if st:
            k = bl[j]
            toks.append(('L', k, j - k))
            j = k
            st = 0
        else:
            i, src, o, LL = bm[j]
            toks.append(('M', o, LL))
            j = i
            st = src
    toks.reverse()
    bits = []

    def num(v):
        for t, (lim, b) in enumerate(_EG_T):
            if v < lim:
                bits.append(t >> 1)
                bits.append(t & 1)
                w = b - 2
                for k in range(w - 1, -1, -1):
                    bits.append(v >> k & 1)
                return
        raise ValueError
    prev = None
    for t in toks:
        if t[0] == 'L':
            bits.append(0)
            i, c = t[1], t[2]
            num(c)
            for x in R[i:i + c]:
                for k in range(7, -1, -1):
                    bits.append(x >> k & 1)
        else:
            if prev != 'L':
                bits.append(1)
            num(t[1])
            num(t[2] - 3)
        prev = t[0]
    while len(bits) % 8:
        bits.append(0)
    stream = bytes(int(''.join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits), 8))
    body = stream[::-1]
    return struct.pack('<HH', n, len(body)) + body


def _eg_ok(r, o):
    x = eg_decode(r, o)
    if not x or not o + 3 <= x[2] <= o + 4:
        return None
    if (o >> 14) != ((o + x[1] - 1) >> 14):
        return None
    return x


def eg_scan_tables(rom):
    r = bytes(rom)
    m = _EG_RE.search(r, 0, min(len(r), 0x4000))
    if not m:
        return []
    entry = m.start()
    call = b'\xcd' + struct.pack('<H', entry)
    nb = len(r) // 0x4000
    ok = {}

    def dec(p):
        if p not in ok:
            ok[p] = _eg_ok(r, p) if 0 <= p < len(r) - 4 else None
        return ok[p]

    def off(bk, ad):
        return bk * 0x4000 + ad - 0x4000 if 0x4000 <= ad < 0x8000 and 1 <= bk < nb else None
    seeds = set()
    for i in range(len(r) - 9):
        bk = r[i]
        if not 1 <= bk < nb:
            continue
        ps = [off(bk, r[i + 1 + 2 * k] | r[i + 2 + 2 * k] << 8) for k in range(4)]
        if None in ps or not all(dec(p) for p in ps):
            continue
        seeds.update(ps)
    for mm in _re.finditer(rb'\x21(..)\x11..' + _re.escape(call), r, _re.S):
        ad = int.from_bytes(mm.group(1), 'little')
        seg = r[max(0, mm.start() - 12):mm.start()]
        k = seg.rfind(b'\xc7')
        if k >= 2 and seg[k - 2] == 0x3E:
            p = off(seg[k - 1], ad)
            if p is not None and dec(p):
                seeds.add(p)
    return _eg_entries(r, seeds, dec)


def _eg_entries(r, seeds, dec):
    got = set()
    todo = list(seeds)
    while todo:
        p = todo.pop()
        if p in got:
            continue
        got.add(p)
        e = p + dec(p)[1]
        for q in (e, e + 1):
            if dec(q):
                todo.append(q)
                break
    res = []
    end = 0
    for p in sorted(got):
        if p < end:
            continue
        x = dec(p)
        res.append([p, len(x[0]), x[1], 'eglz', None])
        end = p + x[1]
    return res


def eg_scan_full(rom, opt):
    r = bytes(rom)
    if not _EG_RE.search(r, 0, min(len(r), 0x4000)):
        return []
    n = len(r)
    seeds = set()
    prog = opt.get('progress') if isinstance(opt, dict) else None
    cancel = opt.get('cancel') if isinstance(opt, dict) else None
    ok = {}

    def dec(p):
        if p not in ok:
            ok[p] = _eg_ok(r, p) if 0 <= p < n - 4 else None
        return ok[p]
    for o in range(0, n - 4):
        if not o & 0xFFFF:
            if prog:
                prog(o / n)
            if cancel and cancel():
                return None
        sz = r[o] | r[o + 1] << 8
        if not 16 <= sz <= 0x4000:
            continue
        w2 = r[o + 2] | r[o + 3] << 8
        if not 4 <= w2 <= sz + sz // 8 + 64:
            continue
        e = o + 3 + w2
        if e >= n or r[e] & 0x80 or (e >> 14) != (o >> 14):
            continue
        if dec(o):
            seeds.add(o)
    # записи, що їх уже дає scan_tables, не дублюємо
    have = {e[0] for e in eg_scan_tables(r)}
    return [e for e in _eg_entries(r, seeds, dec) if e[0] not in have]


class EGFmt(Fmt):
    """Адреса блоку — у записах рівнів гри разом із банком: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреса блоку записана в записах рівнів гри разом із банком.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреса блоку записана в записах рівнів гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = eg_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'eglz', None] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []




# =====================================================================
#  GBA (Eurocom: Harry Potter and the Chamber of Secrets). Ресурс графіки — [u32 тип] + дані:
#  0 — тайли як є, 1 — LZ77 BIOS, 2 — «EDL»: ['EDL'][тип: 0 — як є, 1 — стиснено][u32 довжина разом
#  із заголовком][u32 розмір розпакованого] + бітовий потік (32-бітні слова, від молодшого біта).
#  EDL 1 — по суті DEFLATE: блоки [1 біт: 0 — 15 біт N і N байтів як є; 1 — таблиці Гафмана
#  літер/довжин і відстаней (9 біт к-сть символів, на кожен 1 біт «нова довжина» + 4 біти довжини;
#  поточна довжина переходить і в наступні таблиці), коди канонічні, біти — від молодшого; символ
#  256 — кінець блоку; довжини й відстані — як у DEFLATE, відстань до 32 КБ][1 біт: 1 — останній].
#  Ресурс із 32-бітним вказівником на слово типу можна переносити (разом із ним); решту (зокрема кадри
#  спрайтів, які гра перебирає підряд) — лише на місці.
# =====================================================================
EDL_LB=[0,1,2,3,4,5,6,7,8,10,12,14,16,20,24,28,32,40,48,56,64,80,96,112,128,160,192,224,255]
EDL_LE=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0]
EDL_DB=[0,1,2,3,4,6,8,12,16,24,32,48,64,96,128,192,256,384,512,768,1024,1536,2048,3072,4096,6144,8192,12288,16384,24576]
EDL_DE=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13]
class EDL_BR:
    def __init__(s,d,p): s.d=d; s.p=p; s.v=0; s.n=0
    def get(s,k):
        while s.n<k:
            if s.p+4>len(s.d): raise ValueError('eof')
            s.v|=int.from_bytes(s.d[s.p:s.p+4],'little')<<s.n; s.p+=4; s.n+=32
        x=s.v&((1<<k)-1); s.v>>=k; s.n-=k; return x
def EDL_table(br,st,B):
    n=br.get(9)
    if n==0: return None
    lens=[]
    for i in range(n):
        if br.get(1): st[0]=br.get(4)
        lens.append(st[0])
    # canonical codes, decode map {(len,code_rev):sym}
    order=[s for L in range(1,16) for s in range(n) if lens[s]==L]
    m={}; code=0; k=0; L=1
    ls=[lens[s] for s in order]
    if not ls: return {}
    cur=ls[0]; code=0
    # replicate: code increments within same length; shift per length step
    i=0; L=ls[0]
    while i<len(ls):
        while i<len(ls) and ls[i]==L:
            rev=int(format(code,'0%db'%L)[::-1],2) if L else 0
            m[(L,rev)]=order[i]; code+=1; i+=1
        code<<=1; L+=1
    for (L,rev),s in m.items():
        if L>B and L-B>7: raise ValueError('long')
    return m
def EDL_sym(br,m):
    v=0
    for L in range(1,16):
        v|=br.get(1)<<(L-1)
        s=m.get((L,v))
        if s is not None: return s
    raise ValueError('bad code')
def EDL_dec(d,p,ulen):
    """d: bytes, p: offset of EDL header. returns (data, stream_end)"""
    if d[p:p+3]!=b'EDL': return None
    t=d[p+3]&0x7f
    cl,ul=struct.unpack_from('<II',d,p+4)
    if t==0: return bytes(d[p+12:p+12+ul]), p+12+ul
    if t!=1: return None
    br=EDL_BR(d,p+12); out=bytearray(); st=[0]
    while True:
        if br.get(1)==0:
            n=br.get(15)
            for _ in range(n): out.append(br.get(8))
        else:
            lt=EDL_table(br,st,10); dt=EDL_table(br,st,8)
            while True:
                s=EDL_sym(br,lt)
                if s<256: out.append(s); continue
                if s==256: break
                i=s-257; ln=EDL_LB[i]+(br.get(EDL_LE[i]) if EDL_LE[i] else 0)+3
                ds=EDL_sym(br,dt); dist=EDL_DB[ds]+(br.get(EDL_DE[ds]) if EDL_DE[ds] else 0)
                q=len(out)-dist-1
                if q<0: raise ValueError('dist')
                for k in range(ln): out.append(out[q+k])
            if len(out)>ul: raise ValueError('over')
        if br.get(1): break
    return bytes(out), br.p

def EDL_hlen(freq, maxl):
    """Довжини кодів Гафмана з обмеженням maxl (package-merge)."""
    syms=[(f,s) for s,f in enumerate(freq) if f]
    n=len(freq); L=[0]*n
    if not syms: return L
    if len(syms)==1: L[syms[0][1]]=1; return L
    syms.sort()
    items=[(f,[s]) for f,s in syms]
    cur=list(items)
    for _ in range(maxl-1):
        pk=[]
        for i in range(0,len(cur)-1,2):
            pk.append((cur[i][0]+cur[i+1][0],cur[i][1]+cur[i+1][1]))
        cur=sorted(items+pk,key=lambda x:x[0])
    for f,ss in cur[:2*len(syms)-2]:
        for s in ss: L[s]+=1
    return L

def EDL_codes(L):
    n=len(L); order=[s for l in range(1,16) for s in range(n) if L[s]==l]
    C={}; code=0; i=0
    if not order: return C
    l=L[order[0]]
    while i<len(order):
        while i<len(order) and L[order[i]]==l:
            C[order[i]]=int(format(code,'0%db'%l)[::-1],2); code+=1; i+=1
        code<<=1; l+=1
    return C

def EDL_ok2(L,B):
    C=EDL_codes(L); mx={}
    for s,c in C.items():
        if L[s]>B:
            if L[s]-B>7: return False
            p=c&((1<<B)-1); mx[p]=max(mx.get(p,0),L[s]-B)
    return sum(1<<e for e in mx.values())<=0x1ff

class EDL_BW:
    def __init__(s): s.v=0; s.n=0; s.o=bytearray()
    def put(s,x,k):
        s.v|=x<<s.n; s.n+=k
        while s.n>=32:
            s.o+=(s.v&0xffffffff).to_bytes(4,'little'); s.v>>=32; s.n-=32
    def done(s):
        if s.n: s.o+=(s.v&0xffffffff).to_bytes(4,'little'); s.v=0; s.n=0
        return bytes(s.o)

def EDL_lz(d, depth=48):
    n=len(d); head={}; prev=[-1]*n; toks=[]
    i=0
    def best(i):
        if i+3>n: return 0,0
        k=d[i:i+3]; j=head.get(k,-1); bl=0; bd=0; c=0; lim=min(258,n-i)
        while j>=0 and i-j<=32768 and c<depth:
            if d[j+bl]==d[i+bl] if bl<lim else False:
                l=0
                while l<lim and d[j+l]==d[i+l]: l+=1
                if l>bl:
                    bl,bd=l,i-j
                    if l==lim: break
            j=prev[j]; c+=1
        return (bl,bd) if bl>=3 else (0,0)
    def ins(i):
        if i+3<=n:
            k=d[i:i+3]; prev[i]=head.get(k,-1); head[k]=i
    while i<n:
        l,dd=best(i)
        if l and l<32 and i+1<n:
            ins(i); l2,d2=best(i+1)
            if l2>l+1:
                toks.append(d[i]); i+=1; l,dd=l2,d2
            else:
                toks.append((l,dd))
                for k in range(i+1,i+l): ins(k)
                i+=l; continue
            toks.append((l,dd)); ins(i)
            for k in range(i+1,i+l): ins(k)
            i+=l; continue
        if l:
            toks.append((l,dd)); 
            for k in range(i,i+l): ins(k)
            i+=l
        else:
            toks.append(d[i]); ins(i); i+=1
    return toks

def EDL_lsym(l):
    v=l-3
    for i in range(28,-1,-1):
        if EDL_LB[i]<=v and (i==28 and v==255 or i<28 and v<EDL_LB[i]+(1<<EDL_LE[i])): return i,v-EDL_LB[i]
    raise ValueError(l)
def EDL_dsym(dd):
    v=dd-1
    for i in range(29,-1,-1):
        if EDL_DB[i]<=v<EDL_DB[i]+(1<<EDL_DE[i]): return i,v-EDL_DB[i]
    raise ValueError(dd)

def EDL_enc(data, depth=48):
    data=bytes(data)
    toks=EDL_lz(data,depth)
    lf=[0]*286; df=[0]*30; T=[]
    for t in toks:
        if isinstance(t,int): lf[t]+=1; T.append(t)
        else:
            li,le=EDL_lsym(t[0]); di,de=EDL_dsym(t[1]); lf[257+li]+=1; df[di]+=1; T.append((li,le,di,de))
    lf[256]+=1
    for ml in range(15,5,-1):
        LL=EDL_hlen(lf,ml)
        if EDL_ok2(LL,10): break
    for ml in range(15,3,-1):
        DL=EDL_hlen(df,ml)
        if EDL_ok2(DL,8): break
    bw=EDL_BW(); bw.put(1,1)
    cur=[0]
    def wt(L):
        nn=max([s+1 for s,l in enumerate(L) if l] or [0])
        bw.put(nn,9)
        for s in range(nn):
            if L[s]==cur[0]: bw.put(0,1)
            else: bw.put(1,1); bw.put(L[s],4); cur[0]=L[s]
    wt(LL); wt(DL)
    LC=EDL_codes(LL); DC=EDL_codes(DL)
    for t in T:
        if isinstance(t,int): bw.put(LC[t],LL[t])
        else:
            li,le,di,de=t
            bw.put(LC[257+li],LL[257+li])
            if EDL_LE[li]: bw.put(le,EDL_LE[li])
            bw.put(DC[di],DL[di])
            if EDL_DE[di]: bw.put(de,EDL_DE[di])
    bw.put(LC[256],LL[256]); bw.put(1,1)
    body=bw.done()
    return b'EDL\x01'+struct.pack('<II',12+len(body),len(data))+body

def EDL_matches(d, depth):
    n=len(d); head={}; prev=[-1]*n; M=[None]*n
    for i in range(n):
        if i+3<=n:
            k=d[i:i+3]; j=head.get(k,-1); bl=2; c=0; lim=min(258,n-i); lst=[]
            while j>=0 and i-j<=32768 and c<depth:
                if bl<lim and d[j+bl]==d[i+bl]:
                    l=0
                    while l<lim and d[j+l]==d[i+l]: l+=1
                    if l>bl:
                        bl=l; lst.append((l,i-j))
                        if l==lim: break
                j=prev[j]; c+=1
            M[i]=lst; prev[i]=head.get(k,-1); head[k]=i
    return M

def EDL_parse(d, M, lc, dc):
    n=len(d); INF=1<<60
    cost=[0]*(n+1); ch=[None]*n
    lsy=[None]*259; 
    for l in range(3,259):
        li,le=EDL_lsym(l); lsy[l]=(li,EDL_LE[li])
    for i in range(n-1,-1,-1):
        best=lc[d[i]]+cost[i+1]; b=None; lo=3
        for L,dd in (M[i] or ()):
            di,de=EDL_dsym(dd); dcost=dc[di]+EDL_DE[di]
            for l in range(lo,L+1):
                li,eb=lsy[l]; v=lc[257+li]+eb+dcost+cost[i+l]
                if v<best: best,b=v,(l,dd)
            lo=L+1
        cost[i]=best; ch[i]=b
    toks=[]; i=0
    while i<n:
        c=ch[i]
        if c is None: toks.append(d[i]); i+=1
        else: toks.append(c); i+=c[0]
    return toks

def EDL_emit(data,toks):
    lf=[0]*286; df=[0]*30; T=[]
    for t in toks:
        if isinstance(t,int): lf[t]+=1; T.append(t)
        else:
            li,le=EDL_lsym(t[0]); di,de=EDL_dsym(t[1]); lf[257+li]+=1; df[di]+=1; T.append((li,le,di,de))
    lf[256]+=1
    for ml in range(15,5,-1):
        LL=EDL_hlen(lf,ml)
        if EDL_ok2(LL,10): break
    for ml in range(15,3,-1):
        DL=EDL_hlen(df,ml)
        if EDL_ok2(DL,8): break
    bw=EDL_BW(); bw.put(1,1); cur=[0]
    def wt(L):
        nn=max([s+1 for s,l in enumerate(L) if l] or [0])
        bw.put(nn,9)
        for s in range(nn):
            if L[s]==cur[0]: bw.put(0,1)
            else: bw.put(1,1); bw.put(L[s],4); cur[0]=L[s]
    wt(LL); wt(DL)
    LC=EDL_codes(LL); DC=EDL_codes(DL)
    for t in T:
        if isinstance(t,int): bw.put(LC[t],LL[t])
        else:
            li,le,di,de=t
            bw.put(LC[257+li],LL[257+li])
            if EDL_LE[li]: bw.put(le,EDL_LE[li])
            bw.put(DC[di],DL[di])
            if EDL_DE[di]: bw.put(de,EDL_DE[di])
    bw.put(LC[256],LL[256]); bw.put(1,1)
    body=bw.done()
    return b'EDL\x01'+struct.pack('<II',12+len(body),len(data))+body, LL, DL

def EDL_enc_opt(data, depth=64, iters=2):
    data=bytes(data)
    if not data:
        raise ValueError('Порожні дані.')
    best,LL,DL=EDL_emit(data,EDL_lz(data,depth))
    M=EDL_matches(data,depth)
    for _ in range(iters):
        lc=[l if l else 15 for l in LL]; dc=[l if l else 15 for l in DL]
        z,LL2,DL2=EDL_emit(data,EDL_parse(data,M,lc,dc))
        if len(z)<len(best): best=z
        LL,DL=LL2,DL2
    return best


_EC_CODES = (b'A7HE', b'A7HP', b'A7HJ', b'A7HD', b'A7HF', b'A7HS', b'A7HI')


def _ec_ptrs(r):
    a = array('I')
    a.frombytes(r[:len(r) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    P = {}
    for i, w in enumerate(a):
        if 0x08000000 <= w < 0x08000000 + len(r) and not w & 3:
            P.setdefault(w - 0x08000000, []).append(i * 4)
    return P


def ec_scan(rom):
    r = bytes(rom)
    n = len(r)
    P = _ec_ptrs(r)
    out = []
    for m in _re.finditer(b'EDL\x01', r):
        o = m.start()
        if o & 3 or o < 4 or r[o - 4:o] != b'\x02\x00\x00\x00':
            continue
        cl, ul = struct.unpack_from('<II', r, o + 4)
        if not 16 <= cl <= n - o or not 0 < ul <= 0x40000 or cl & 3:
            continue
        refs = tuple(P.get(o - 4, ()))
        out.append([o - 4, ul, 4 + cl, 'edl', {'pre': 4, 'hdr': r[o - 4:o].hex(), 'refs': refs}])
    if r[0xAC:0xB0] in _EC_CODES:
        for m in _re.finditer(b'\x01\x00\x00\x00\x10', r):
            o = m.start() + 4
            if o & 3:
                continue
            b = bios_probe(r, o, 0x40000, strict=True)
            if not b or b[2] != 'lz77':
                continue
            # вказівник прямо на слово типу — ресурс можна переносити; кадри спрайтів (запис за 20 байтів
            # до ресурсу) гра перебирає підряд, тож їх — лише на місці
            pre = 4
            refs = tuple(P.get(o - 4, ()))
            cl = b[1]
            e4 = (cl + 3) & ~3
            if o + e4 <= n and not any(r[o + cl:o + e4]):
                cl = e4
            out.append([o - pre, b[0], pre + cl, 'eclz', {'pre': pre, 'hdr': r[o - pre:o].hex(), 'refs': refs}])
    out.sort()
    res = []
    for e in out:
        if res and e[0] < res[-1][0] + res[-1][2]:
            continue                    # перекривається з попереднім ресурсом
        res.append(e)
    return res


def ec_unpack(rom, e):
    m = e[4] or {}
    o = e[0] + m.get('pre', 4)
    r = bytes(rom)
    if e[3] == 'edl':
        try:
            x = EDL_dec(r, o, None)
        except (ValueError, IndexError):
            return None
        return (x[0], max(x[1] - e[0], e[2])) if x else None
    b = bios_probe(r, o, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(r, o)
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(m.get('pre', 4) + b[1], e[2])


def ec_pack(data, kind, meta):
    meta = meta or {}
    hdr = bytes.fromhex(meta.get('hdr', '02000000' if kind == 'edl' else '01000000'))
    if kind == 'edl':
        return hdr + EDL_enc_opt(data)
    z = compress(bytes(data), True)
    return hdr + z + b'\0' * (-len(z) & 3)


class ECFmt(Fmt):
    """Ресурс Eurocom (GBA): із вказівником — можна переносити, без — лише на місці."""
    WARN_BIGGER = True

    def _refs(self, app, e):
        m = e[4] or {}
        v = struct.pack('<I', 0x08000000 + e[0])
        return [q for q in m.get('refs', ()) if bytes(app.rom[q:q + 4]) == v]

    def pointers(self, app, e):
        return self._refs(app, e)

    def dialog_pointers(self, dlg):
        return self._refs(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return ec_pack(data, e[3], e[4])

    def target_problem(self, dlg, tgt):
        if tgt & 3:
            return ('Ресурс має починатися з адреси, кратної 4.', True)
        if tgt != dlg.entry[0] and not (dlg.entry[4] or {}).get('refs'):
            return ('Вказівника на цей ресурс не знайдено: його можна замінити лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        p = self.target_problem(dlg, tgt)
        if p:
            return ('Невдала адреса', p[0])
        if tgt == e[0] and not (e[4] or {}).get('refs') and len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний ресурс, а перенести його '
                    'не можна. Спростіть графіку.' % (len(blob) - e[2]))
        return None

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
        m = dict(entry[4] or {})
        m['refs'] = tuple(q for q in m.get('refs', ()) if q in ptrs)
        x = ec_unpack(app.rom, [target, 0, end - target, entry[3], m])
        return [[target, len(x[0]), end - target, entry[3], m]] if x else []


def _ec_detect(rom):
    r = bytes(rom)
    return r.count(b'EDL\x01') >= 4 or r[0xAC:0xB0] in _EC_CODES


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'gba':
        return _ec_detect(rom)
    if platform == 'gb':
        return _EG_RE.search(bytes(rom[:0x4000])) is not None
    return platform == 'md' and euro_window(rom) > 0


def scan_tables(rom, platform):
    if platform == 'gba':
        return ec_scan(rom) if _ec_detect(rom) else []
    return eg_scan_tables(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    if platform == 'gb':
        return eg_scan_full(rom, opt)
    return euro_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    if e[3] in ('edl', 'eclz'):
        return ec_unpack(rom, e)
    if e[3] == 'eglz':
        x = eg_decode(rom, e[0])
        return (x[0], x[1]) if x else None
    return euro_decompress(rom, e[0], strict=False)


def pack(data, kind, meta):
    if kind in ('edl', 'eclz'):
        return ec_pack(data, kind, meta)
    if kind == 'eglz':
        return eg_encode(data)
    return euro_compress(data, meta.get('win', 0xFFF) if isinstance(meta, dict) else 0xFFF)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('edl', 'eclz'):
        x = ec_unpack(rom, [off, 0, 0, kind, {'pre': 4}])
        return (len(x[0]), x[1]) if x else None
    if kind == 'eglz':
        x = eg_decode(rom, off)
        return (len(x[0]), x[1]) if x else None
    r = euro_decompress(rom, off, max(max_size, EURO_MAX_OUT), maxd=euro_window(rom) or 0xFFF)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'eurolz': MDGameBigFmt, 'eglz': EGFmt, 'edl': ECFmt, 'eclz': ECFmt}
