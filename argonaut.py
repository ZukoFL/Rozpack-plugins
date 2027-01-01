# -*- coding: utf-8 -*-
"""Плагін Rozpack. Argonaut Games (SNES): Scooby-Doo Mystery — LZ з 9-бітними кодами.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Argonaut Games (SNES): Scooby-Doo Mystery, Star Fox, Star Fox 2'
PLATFORMS = ('snes',)
ORDER = 66
FORMATS = {'aglz': 'Argonaut LZ, 9-бітні коди (Scooby-Doo Mystery)',
           'sfxl': 'Star Fox: LZ з кінця потоку (Super FX)'}

# =====================================================================
#  Блок: [розмір, 2 байти][перший байт як є][потік бітів, молодший біт першим].
#  Код 9 біт: < $100 — байт; $100 + 3 біти n — відстань стає довшою на n біт (спершу 8);
#  $101/$102 — кінець; $103…$1FF — (код & $FF) байтів, скопійованих з відстані (поле відстані) + 1.
#  Розпаковувач — $82:F9DD (до нього $82:FA9C). Адреси записані в коді по-різному (числа в командах,
#  таблиці), тож блоки шукаємо перебором: потік має дати рівно стільки байтів, скільки в заголовку.
#  Заміна лише на місці; розмір даних лишається тим самим.
# =====================================================================
_SIG = bytes.fromhex('8b8538863aa738a8b73248' '5aa53248e220a9548d3e00a96b8d4100')


def ag_dec(r, o, maxn=0xC000):
    N = len(r)
    if o + 4 > N:
        return None
    size = r[o] | r[o + 1] << 8
    if size == 0 or size > maxn:
        return None
    out = bytearray((r[o + 2],))
    y = o + 3
    bp = 0
    w = 8
    lim = size
    try:
        while True:
            # 9 біт
            v = (r[y] | r[y + 1] << 8 | (r[y + 2] << 16 if y + 2 < N else 0)) >> bp
            c = v & 0x1FF
            bp += 9
            y += bp >> 3
            bp &= 7
            if c < 0x100:
                out.append(c)
            elif c == 0x100:
                v = (r[y] | (r[y + 1] << 8 if y + 1 < N else 0)) >> bp
                w += v & 7
                bp += 3
                y += bp >> 3
                bp &= 7
                if w > 20:
                    return None
            elif c < 0x103:
                break
            else:
                L = c & 0xFF
                v = (r[y] | r[y + 1] << 8 | (r[y + 2] << 16 if y + 2 < N else 0)
                     | (r[y + 3] << 24 if y + 3 < N else 0)) >> bp
                off = v & ((1 << w) - 1)
                bp += w
                y += bp >> 3
                bp &= 7
                s = len(out) - off - 1
                if s < 0:
                    return None
                for k in range(L):
                    out.append(out[s + k])
            if len(out) > lim:
                return None
    except IndexError:
        return None
    return bytes(out), y - o + (1 if bp else 0), size


def _wat(i, cap):
    return min(cap, max(8, (i - 1).bit_length()))


def _plan(d, cap):
    """Оптимальний розбір: ширина відстані росте з довжиною виводу до cap. (ціна в бітах, кроки)."""
    n = len(d)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 9
    ms = _MATCH.get(id(d))
    for i in range(n - 1, 0, -1):
        c = 9 + cost[i + 1]
        h = 0
        W = min(cap, max(8, (i - 1).bit_length()))
        win = 1 << W
        mc = 9 + W
        lo = 3
        for dist, L in ms[i]:
            if dist > win:
                break
            for m in range(L, max(lo, L - 24) - 1, -1):
                cc = mc + cost[i + m]
                if cc < c:
                    c, h = cc, m << 20 | (dist - 1)
            lo = L + 1
        cost[i] = c
        how[i] = h
    # перемикання ширини: приблизно по одному на кожен біт
    return cost[1] + 12 * (_wat(n, cap) - 8), how


_MATCH = {}


def _matches(d):
    """Для кожної позиції: [(відстань, довжина)] з довжиною, що зростає зі збільшенням відстані."""
    n = len(d)
    heads = {}
    res = [()] * n
    for i in range(n - 2):
        k = d[i:i + 3]
        lst = heads.get(k)
        if lst is None:
            heads[k] = [i]
            continue
        lim = min(255, n - i)
        out = []
        bl = 2
        for j in range(len(lst) - 1, max(-1, len(lst) - 400), -1):
            p = lst[j]
            if i - p > 0x10000:
                break
            if bl >= lim or d[p + bl] != d[i + bl] or d[p:p + 3] != k:
                continue
            lo_, hi_ = bl + 1, lim      # спільний початок: двійковий пошук порівнянням шматків
            while lo_ < hi_:
                mid = (lo_ + hi_ + 1) >> 1
                if d[p:p + mid] == d[i:i + mid]:
                    lo_ = mid
                else:
                    hi_ = mid - 1
            L = lo_
            if d[p:p + L] != d[i:i + L]:
                continue
            if L > bl:
                bl = L
                out.append((i - p, L))
                if L == lim:
                    break
        res[i] = out
        lst.append(i)
    return res


def ag_enc(data):
    d = bytes(data)
    n = len(d)
    if n == 0:
        raise ValueError('Порожні дані.')
    _MATCH[id(d)] = _matches(d)
    try:
        need = 8
        for ms in _MATCH[id(d)]:
            for dist, L in ms:
                need = max(need, (dist - 1).bit_length())
        best = None
        for cap in range(8, max(8, min(16, need)) + 1):
            c, how = _plan(d, cap)
            if best is None or c < best[0]:
                best = (c, cap, how)
    finally:
        _MATCH.pop(id(d), None)
    _, cap, how = best
    bits = []          # (значення, кількість біт)
    w = 8
    i = 1
    while i < n:
        W = _wat(i, cap)
        while w < W:
            st = min(7, W - w)
            bits.append((0x100, 9))
            bits.append((st, 3))
            w += st
        h = how[i]
        if h:
            m = h >> 20
            bits.append((0x100 | m, 9))
            bits.append((h & 0xFFFFF, w))
            i += m
        else:
            bits.append((d[i], 9))
            i += 1
    bits.append((0x101, 9))
    out = bytearray((n & 255, n >> 8 & 255, d[0]))
    acc = nb = 0
    for v, c in bits:
        acc |= v << nb
        nb += c
        while nb >= 8:
            out.append(acc & 255)
            acc >>= 8
            nb -= 8
    if nb:
        out.append(acc & 255)
    return bytes(out)


def _walk(r, a, b):
    out = []
    o = a
    N = len(r)
    while o < b and o < N - 4:
        s = r[o] | r[o + 1] << 8
        if 32 <= s <= 0xC000:
            x = ag_dec(r, o)
            if x and len(x[0]) == x[2]:
                out.append([o, x[2], x[1], 'aglz', {'n': x[2]}])
                o += x[1]
                continue
        o += 1
    return out


_SCAN = {}


def ag_scan(rom):
    """Перебір усього рому повільний (кілька секунд), тож після вставки перевіряємо лише змінені шматки."""
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    old = _SCAN.get('rom')
    res = None
    if old is not None and len(old) == len(r):
        res = [list(e[:4]) + [dict(e[4])] for e in _SCAN['res']]
        C = 0x1000
        for a in range(0, len(r), C):
            if r[a:a + C] == old[a:a + C]:
                continue
            lo, hi = a, a + C
            for e in res:                   # блоки, що зачіпають змінений шматок, перевіряємо заново
                if e[0] < hi and lo < e[0] + e[2]:
                    lo, hi = min(lo, e[0]), max(hi, e[0] + e[2])
            new = _walk(r, lo, hi)
            end = max([hi] + [e[0] + e[2] for e in new])
            res = [e for e in res if not (e[0] < end and lo < e[0] + e[2])] + new
        res.sort(key=lambda e: e[0])
    if res is None:
        res = _walk(r, 0, len(r))
    _SCAN['rom'] = r
    _SCAN['res'] = [list(e[:4]) + [dict(e[4])] for e in res]
    return res


_OK = {}


class AgFmt(Fmt):
    """Блок LZ: адреси записані в коді гри по-різному, тож лише заміна на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреси блоків записані в коді гри по-різному'

    def in_place_err(self, dlg):
        return 'адреси блоків записані в коді гри по-різному, тож блок можна замінити лише на місці.'

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Блок можна замінити лише на місці: ' + self.in_place_err(dlg))
        return None

    def pack_for(self, rom, e, data):
        x = ag_dec(bytes(rom), e[0])
        if x and x[0] == bytes(data):
            return bytes(rom[e[0]:e[0] + x[1]])
        return pack(data, 'aglz', e[4])

    def reprobe(self, app, e):
        o = e[0]
        c = _OK.get(o)
        if c is None or bytes(app.rom[o:o + c[1]]) != c[0]:
            x = ag_dec(app.rom, o)          # потік змінився (або ще не перевірений) — розпаковуємо
            if not x or len(x[0]) != e[4]['n']:
                return None
            c = _OK[o] = (bytes(app.rom[o:o + x[1]]), x[1])
        m = dict(e[4])
        m['room'] = max(m.get('room', 0), e[2])
        return [o, e[1], c[1], 'aglz', m]

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))


# =====================================================================
#  Star Fox і Star Fox 2 (SNES, Super FX). 2D-графіка (заставки, портрети, шрифти, панелі) стиснута LZ, який читає потік
#  з кінця назад і пише результат теж з кінця: розпаковувач — програма Super FX $01:B302. Блок закінчується
#  [2 байти][розмір, 2 байти, старший першим]; перед ними 32-бітні слова (старший байт першим), біти беруться
#  з молодшого, у першому слові верхній одиничний біт — межа. Команди: 3 біти n (7 — довше: біт 0 → 4 біти + 7,
#  біт 1 → 10 біт, 0 → 18 біт) — n байтів як є; далі повтор: 2 біти довжини (2 / 3 / 4 / ще 2 біти: 5, 6,
#  7 + 2 біти, 8 біт) і відстань 8 / 12 / 14 / 16 біт. Гра передає Super FX адресу КІНЦЯ потоку
#  (у коді: JSR $AB95/$ABCD з 6 байтами після нього або LDA #…/STA $700062 і банк у $700064).
#  Потік не може перетинати межу банку (32 КБ). Блок можна переносити — адреси кінця переписуються.
# =====================================================================
class _SfBR:
    def __init__(s,r,e):
        s.r=r; s.p=e
    def word(s):
        s.p-=4
        if s.p<0: raise ValueError('eof')
        return int.from_bytes(s.r[s.p:s.p+4],'big')

def sf_dec(r,e,maxsize=0x10000):
    """e = end offset (exclusive) in ROM. -> (data, start offset)"""
    if e<8: return None
    size=(r[e-2]<<8)|r[e-1]
    if size==0 or size>maxsize: return None
    br=_SfBR(r,e-4)
    buf=br.word()
    out=bytearray(size); pos=size
    def bit():
        nonlocal buf
        c=buf&1; buf>>=1
        if buf==0:
            w=br.word()
            c=w&1; buf=(w>>1)|0x80000000
        return c
    def bits(n):
        v=0
        for _ in range(n): v=(v<<1)|bit()
        return v
    try:
        while True:
            n=bits(3)
            if n:
                if n==7:
                    if bit()==0: n=bits(4)+7
                    else:
                        n=bits(10)
                        if n==0: n=bits(18)
                for _ in range(n):
                    if pos<=0: return None
                    pos-=1; out[pos]=bits(8)
            if pos==0: break
            k=bits(2); ob=8
            if k==0: L=2
            elif k==1:
                L=3; ob=8 if bit() else 14
            else:
                if k==2: L=4
                else:
                    k2=bits(2)
                    if k2==3: L=bits(8)
                    elif k2==2: L=bits(2)+7
                    else: L=k2+5
                if bit()==0: ob=16
                else: ob=8 if bit() else 12
            d=bits(ob)
            for _ in range(L):
                if pos<=0: return None
                pos-=1
                if pos+d>=size or d==0: return None
                out[pos]=out[pos+d]
    except ValueError:
        return None
    return bytes(out), br.p

def _sf_field(n):
    if n<7: return 3
    if n<23: return 8
    if n<1024: return 14
    return 32

def sf_enc(data, extra=b'\0\0'):
    N=len(data)
    if not 0<N<0x10000: raise ValueError('size')
    rev=data[::-1]
    INF=1<<60
    base=[INF]*(N+1); base[0]=0; bfrom=[None]*(N+1)
    R=[INF]*(N+1); rfrom=[None]*(N+1)
    heads={}
    from collections import deque
    dq=deque(); pm=[INF,None]
    # windows: class -> (lo,hi,field)
    for i in range(N+1):
        # literal run ending at i: min over j of base[j]+8(i-j)+field(i-j)
        best=INF; bj=None
        for j in range(max(0,i-22),i+1):
            if base[j]<INF:
                c=base[j]+8*(i-j)+_sf_field(i-j)
                if c<best: best=c; bj=j
        # longer runs: approximate by scanning sparse candidates
        if i>22:
            # окно j в [i-1023, i-23]: монотонна черга мінімумів base[j]-8j
            j=i-23
            if base[j]<INF:
                v=base[j]-8*j
                while dq and dq[-1][0]>=v: dq.pop()
                dq.append((v,j))
            while dq and dq[0][1]<i-1023: dq.popleft()
            if dq:
                c=dq[0][0]+8*i+14
                if c<best: best=c; bj=dq[0][1]
            if i>1023:
                j=i-1024
                if base[j]<INF and base[j]-8*j<pm[0]: pm[0]=base[j]-8*j; pm[1]=j
                if pm[1] is not None:
                    c=pm[0]+8*i+32
                    if c<best: best=c; bj=pm[1]
        R[i]=best; rfrom[i]=bj
        if i==N: break
        # matches from i (after run)
        if R[i]<INF and i+2<=N:
            key=rev[i:i+2]
            cands=heads.get(key,())
            bestL={}
            for j in reversed(cands[-256:]):
                d=i-j
                if d>=65536: break
                L=2
                while i+L<N and L<255 and rev[i+L]==rev[j+L]: L+=1
                cls=0 if d<256 else 1 if d<4096 else 2 if d<16384 else 3
                if L>bestL.get(cls,(0,0))[0]: bestL[cls]=(L,d)
            for cls,(Lm,d) in bestL.items():
                dc = 10 if d<256 else 14 if d<4096 else 17
                for L in list(range(2,min(Lm,12)+1))+([Lm] if Lm>12 else []):
                    if L==2:
                        if d>=256: continue
                        c=2+8
                    elif L==3:
                        if d<256: c=3+8
                        elif d<16384: c=3+14
                        else: continue
                    else:
                        lc=2 if L==4 else 4 if L<=6 else 6 if L<=10 else 12
                        c=lc+dc
                    v=R[i]+c
                    if v<base[i+L]: base[i+L]=v; bfrom[i+L]=(i,L,d)
        heads.setdefault(rev[i:i+2],[]).append(i)
    # backtrack
    toks=[]; i=N; mode='R'
    while True:
        if mode=='R':
            j=rfrom[i]; toks.append(('lit',j,i-j)); i=j; mode='B'
            if i==0: break
        else:
            s,L,d=bfrom[i]; toks.append(('m',L,d)); i=s; mode='R'
    toks.reverse()
    bits=[]
    def put(v,n):
        for k in range(n-1,-1,-1): bits.append((v>>k)&1)
    for t in toks:
        if t[0]=='lit':
            _,j,n=t
            if n<7: put(n,3)
            elif n<23: put(7,3); put(0,1); put(n-7,4)
            elif n<1024: put(7,3); put(1,1); put(n,10)
            else: put(7,3); put(1,1); put(0,10); put(n,18)
            for b in rev[j:j+n]: put(b,8)
        else:
            _,L,d=t
            if L==2: put(0,2); put(d,8)
            elif L==3:
                put(1,2)
                if d<256: put(1,1); put(d,8)
                else: put(0,1); put(d,14)
            else:
                if L==4: put(2,2)
                elif L<=6: put(3,2); put(L-5,2)
                elif L<=10: put(3,2); put(2,2); put(L-7,2)
                else: put(3,2); put(3,2); put(L,8)
                if d<256: put(1,1); put(1,1); put(d,8)
                elif d<4096: put(1,1); put(0,1); put(d,12)
                else: put(0,1); put(d,16)
    B=len(bits); m=B%32
    words=[]
    w0=1<<m
    for t in range(m): w0|=bits[t]<<t
    words.append(w0)
    for k in range(m,B,32):
        w=0
        for t in range(32): w|=bits[k+t]<<t
        words.append(w)
    out=b''.join(w.to_bytes(4,'big') for w in reversed(words))
    return out+bytes(extra[:2])+N.to_bytes(2,'big')


_SF_SIG = bytes.fromhex('ee11efee213defeeeeee13efee233defee12efee223def3da91621593ea1')   # Star Fox, Star Fox 2


def sf_scan(rom):
    """Адреси кінців потоків: JSR на допоміжну процедуру + 3 байти [адреса][банк] (Star Fox: $AB95/$ABCD,
    Star Fox 2: $D674/$D6B1) або LDA #адреса / STA $70:00vv + LDA #банк / STA $70:00vv+2 (vv = 62 чи 68).
    Процедури й змінні визначаються самі: ті, що дають ≥ 3 потоки, які розпаковуються."""
    r = bytes(rom)
    if r.find(_SF_SIG) < 0:
        return []
    n = len(r)
    memo = {}

    def ok(e):
        if e in memo:
            return memo[e]
        v = None
        if 8 < e <= n:
            N = r[e - 2] << 8 | r[e - 1]
            if 16 <= N < 0x10000:
                x = sf_dec(r, e, 0x10000)
                if x and len(x[0]) == N:
                    v = x
        memo[e] = v
        return v
    groups = {}
    for m in _re.finditer(rb'\x20(..)(..)([\x00-\x3f])', r, _re.S):
        p = m.start()
        a = r[p + 3] | r[p + 4] << 8
        if a < 0x8000:
            continue
        e = r[p + 5] * 0x8000 + (a - 0x8000)
        if ok(e):
            groups.setdefault(('j', p >> 15, r[p + 1] | r[p + 2] << 8), []).append((e, (p + 3, p + 5)))
    for m in _re.finditer(rb'\xa9(..)\x8f(.)\x00\x70', r, _re.S):
        p = m.start()
        a = m.group(1)[0] | m.group(1)[1] << 8
        v = m.group(2)[0]
        if a < 0x8000:
            continue
        lo = max(0, p - 48)
        bps = [lo + m2.start() + 1 for m2 in _re.finditer(rb'\xa9(.)(?:\x00)?\x8f' + _re.escape(bytes([(v + 2) & 0xFF])) +
                                                          rb'\x00\x70', r[lo:p + 48], _re.S)]
        if not bps:
            continue
        bp = min(bps, key=lambda q: abs(q - p))       # найближчий запис банку — цього ж потоку
        e = r[bp] * 0x8000 + (a - 0x8000)
        if ok(e):
            groups.setdefault(('v', v), []).append((e, (p + 1, bp)))
    found = {}
    for g, lst in groups.items():
        if len({e for e, _ in lst}) < 3:
            continue
        for e, ref in lst:
            found.setdefault(e, set()).add(ref)
    out = []
    for e, refs in found.items():
        x = ok(e)
        out.append([x[1], len(x[0]), e - x[1], 'sfxl',
                    {'E': e, 'refs': sorted(refs), 'room': e - x[1], 'x': r[e - 4:e - 2].hex()}])
    out.sort()
    res = []
    last = -1
    for o in out:
        if o[0] >= last:
            res.append(o)
            last = o[0] + o[2]
    return res


class SFFmt(Fmt):
    """Star Fox: гра знає адресу кінця потоку; при перенесенні переписуємо її (слово адреси + байт банку)."""

    def pointers(self, app, e):
        m = e[4]
        E = m['E']
        a = 0x8000 + (E & 0x7FFF)
        r = app.rom
        return [w for w, b in m['refs'] if (r[w] | r[w + 1] << 8) == a and r[b] == E >> 15]

    def bank_size(self, dlg):
        return 0x8000

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Адреси кінця потоку в коді не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4]
        N = entry[1]
        r = app.rom
        tail = N.to_bytes(2, 'big')
        E = None
        for c in range(target + 8, min(len(r), (target | 0x7FFF) + 1) + 1):
            if r[c - 2:c] == tail:
                x = sf_dec(r, c, 0x10000)
                if x and x[1] == target and len(x[0]) == N:
                    E = c
                    break
        if E is None or (E - 1) >> 15 != target >> 15 or E & 0x7FFF == 0:
            return 0
        bmap = dict(m['refs'])
        n = 0
        for w in ptrs:
            b = bmap.get(w)
            if b is None:
                continue
            a = 0x8000 + (E & 0x7FFF)
            r[w] = a & 0xFF
            r[w + 1] = a >> 8
            r[b] = E >> 15
            n += 1
        return n


def detect(rom, platform):
    return platform == 'snes' and (bytes(rom).find(_SIG) >= 0 or bytes(rom).find(_SF_SIG) >= 0)


def scan_tables(rom, platform):
    if platform != 'snes':
        return []
    r = bytes(rom)
    return (ag_scan(rom) if r.find(_SIG) >= 0 else []) + sf_scan(rom)


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'sfxl':
        x = sf_dec(bytes(rom), e[4]['E'], 0x10000)
        return (x[0], e[2]) if x else None
    x = ag_dec(bytes(rom), e[0])
    return (x[0], max(x[1], e[2])) if x else None


def pack(data, kind, meta):
    if kind == 'sfxl':
        m = meta or {}
        b = sf_enc(bytes(data), bytes.fromhex(m.get('x', '0000')))
        room = m.get('room', 0)
        # потік читається з кінця: коротший блок вирівнюємо нулями спереду, щоб кінець лишився на місці
        return bytes(room - len(b)) + b if len(b) < room else b
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return ag_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'aglz': AgFmt, 'sfxl': SFFmt}
