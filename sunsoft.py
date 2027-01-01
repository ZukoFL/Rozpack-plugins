# -*- coding: utf-8 -*-
"""Плагін Rozpack. Sunsoft: LZ із читанням потоку від кінця (The Pirates of Dark Water, Mega Drive); LZSS (The Pirates of Dark Water, SNES);
RLE з байтом прапорців (Batman, Trip World, Game Boy); тайли з масками (Batman, Mega Drive); RLE з прапорцями серій (Blaster Master: Enemy Below, GBC);
LZSS з бітовим потоком (Batman: Revenge of the Joker, Mega Drive); LZ (Batman: Revenge of the Joker, SNES); тайловий кодек (Batman, SNES, прототип).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Sunsoft (The Pirates of Dark Water MD і SNES, Batman GB, MD і SNES (прототип), Batman: Revenge of the Joker MD і SNES, Trip World, Blaster Master: Enemy Below)'
PLATFORMS = ('md', 'gb', 'snes')
ORDER = 80
FORMATS = {'snlz': 'Sunsoft LZ (від кінця)', 'snfr': 'Sunsoft RLE прапорців (GB)',
           'snrl': 'Sunsoft RLE серій (Blaster Master: Enemy Below)', 'snbt': 'Sunsoft: тайли з масками (Batman, MD)',
           'snsz': 'Sunsoft LZSS (The Pirates of Dark Water, SNES)',
           'snbj': 'Sunsoft LZSS бітовий (Batman: Revenge of the Joker, MD)',
           'snbs': 'Sunsoft LZ (Batman: Revenge of the Joker, SNES)',
           'snbq': 'Sunsoft: тайловий кодек (Batman, SNES, прототип; тайли 2bpp)'}


# =====================================================================
#  Блок: [довжина решти (слово LE)] + потік, який розпаковувач читає від кінця: останні 4 байти —
#  [байт бітів][к-сть ще не прочитаних бітів у ньому][розмір розпакованого (слово LE)]. Біти — старшим
#  уперед, нові байти бітів і байти літер беруться послідовно назад; вивід теж заповнюється від кінця.
#  Цикл: біт 1 — літери (2 біти: 0–2 → 1–3 байти; 3 → ще 1–2 біти вибирають поле 4/8/16 бітів, +4),
#  байти літер лежать у прямому порядку; після літер — завжди повтор. Біт 0 — одразу повтор.
#  Повтор: 1 → довжина 2, відстань 8 бітів; 0 → [0 — довжина 3 | 1 + біт + 4/8 бітів (+4)], далі біт
#  вибирає 8/16 бітів відстані. Джерело — уже розпаковане: вивід + відстань − 1.
#  Більшість блоків має 32-бітні адреси (LEA, таблиці); решту можна замінювати лише на місці.
# =====================================================================
_SN_SIG = bytes.fromhex('7e001e20e14f1e20d3c778007a0018201a205388')


def _sn_tab(r):
    i = r.find(_SN_SIG)
    if i < 0:
        return None
    for k in range(i + len(_SN_SIG), i + len(_SN_SIG) + 16, 2):
        if r[k:k + 2] == b'\x4b\xf9':
            a = int.from_bytes(r[k + 2:k + 6], 'big')
            if a + 3 <= len(r):
                return tuple(r[a:a + 3])
    return (3, 7, 15)


def sn_decode(r,o,TAB=(3,7,15),maxo=0x10000):
    try:
        cl=r[o]|r[o+1]<<8
        if cl<5: return None
        end=o+2+cl
        if end>len(r): return None
        n=r[end-1]<<8|r[end-2]
        if not 0<n<=maxo: return None
        st={'k':r[end-3],'b':r[end-4],'a':end-5}
        if st['k']>8: return None
        out=bytearray(n); w=n; done=0
        def bit2():
            if st['k']==0:
                if st['a']<o+2: raise IndexError
                st['b']=r[st['a']]; st['a']-=1; st['k']=8
            c=(st['b']>>7)&1; st['b']=(st['b']<<1)&0xFF; st['k']-=1
            return c
        def bits(m):
            v=0
            for _ in range(m): v=v<<1|bit2()
            return v
        while True:
            if bit2():
                v=bits(2)
                if v<3: cnt=v+1
                else:
                    i=(1+bit2()) if bit2() else 0
                    cnt=bits(TAB[i]+1)+4
                a=st['a']-cnt
                if a+1<o+2 or cnt>w: return None
                w-=cnt; out[w:w+cnt]=r[a+1:a+1+cnt]; st['a']=a
                done+=cnt
                if done==n: break
            # match
            if bit2():
                L=2; off=bits(TAB[1]+1)
            else:
                if bit2():
                    i=bit2(); L=bits(TAB[i]+1)+4
                else: L=3
                i=bit2()+1; off=bits(TAB[i]+1)
            s=w+off-1
            if L>w or off<1 or s+L>n: return None
            w-=L
            for k in range(L): out[w+k]=out[s+k]
            done+=L
            if done==n: break
        if w!=0: return None
        return bytes(out), cl+2, st['a']-(o+1)
    except IndexError:
        return None


def sn_encode(data, TAB=(3,7,15), maxc=384):
    D=bytes(data); n=len(D)
    if not 0<n<=0xFFFF:
        raise ValueError('Розмір даних — від 1 до 65 535 байт.')
    if tuple(TAB)!=(3,7,15):
        raise ValueError('Невідома таблиця довжин полів — пакування не підтримується.')
    RV=D[::-1]
    INF=1<<40
    heads={}
    mi=[None]*n
    for j in range(n):
        if j+2<=n:
            lst=heads.get(RV[j:j+2],())
            k=bisect.bisect_right(lst,j-2)
            qs=lst[max(0,k-maxc):k]
            q16=None;M16=1;iv=[]
            for q in reversed(qs):
                if j-q>65535: break
                lim=min(259,n-j,j-q)
                L=0
                while L<lim and RV[q+L]==RV[j+L]: L+=1
                if L<2: continue
                if L>M16: M16,q16=L,q
                lo=max(2,j-q-254)
                if lo<=L: iv.append((lo,L,q))
            mi[j]=(M16,q16,iv)
        k2=RV[j:j+2]
        if len(k2)==2: heads.setdefault(k2,[]).append(j)
    def lcost(c):
        if c<=3: return 2
        if c<=19: return 7
        if c<=259: return 12
        return 20
    hA=[INF]*(n+1); hB=[INF]*(n+1); hA[n]=hB[n]=0
    cA=[None]*(n+1); cB=[None]*(n+1)
    nextm=[n]*(n+2)
    for j in range(n-1,-1,-1):
        bm=INF;bmo=None
        if mi[j] and mi[j][1] is not None:
            M16,q16,iv=mi[j]
            ok8=bytearray(M16+1);q8=[None]*(M16+1)
            for lo,hi,q in iv:
                for L in range(lo,hi+1):
                    if not ok8[L]: ok8[L]=1;q8[L]=q
            for L in range(2,M16+1):
                if ok8[L]:
                    mc=9 if L==2 else (11 if L==3 else (16 if L<=19 else 20)); q=q8[L]
                else:
                    if L==2: continue
                    mc=19 if L==3 else (24 if L<=19 else 28); q=q16
                v=mc+hA[j+L]
                if v<bm: bm,bmo=v,('m',L,j-q-L+1)
        hB[j]=bm;cB[j]=bmo
        nextm[j]=j if bm<INF else nextm[j+1]
        best=INF if bm>=INF else 1+bm; bo=('x',) if bm>=INF else bmo
        for c in range(1,min(259,n-j)+1):
            t=j+c
            v=1+lcost(c)+8*c+(hB[t] if t<n else 0)
            if v<best: best,bo=v,('l',c)
        if n-j>259:
            for t in ((nextm[j+260] if j+260<=n else n), n):
                c=t-j
                if 259<c<=65539:
                    v=1+lcost(c)+8*c+(hB[t] if t<n else 0)
                    if v<best: best,bo=v,('l',c)
        hA[j]=best;cA[j]=bo
    C=bytearray(); st={'slot':-1,'k':8}; hdr=[0]
    def pb(b):
        if st['k']==0:
            C.append(0); st['slot']=len(C)-1; st['k']=8
        st['k']-=1
        if b:
            if st['slot']<0: hdr[0]|=1<<st['k']
            else: C[st['slot']]|=1<<st['k']
    def pbits(v,m):
        for i in range(m-1,-1,-1): pb(v>>i&1)
    j=0; state='A'
    while j<n:
        op=cA[j] if state=='A' else cB[j]
        if op[0]=='l':
            c=op[1]; pb(1)
            if c<=3: pbits(c-1,2)
            else:
                pbits(3,2)
                if c<=19: pb(0); pbits(c-4,4)
                elif c<=259: pb(1); pb(0); pbits(c-4,8)
                else: pb(1); pb(1); pbits(c-4,16)
            C.extend(RV[j:j+c]); j+=c; state='B'
        else:
            _,L,off=op
            if state=='A': pb(0)
            if L==2 and off<=255: pb(1); pbits(off,8)
            else:
                pb(0)
                if L==3: pb(0)
                else:
                    pb(1)
                    if L<=19: pb(0); pbits(L-4,4)
                    else: pb(1); pbits(L-4,8)
                if off<=255: pb(0); pbits(off,8)
                else: pb(1); pbits(off,16)
            j+=L; state='A'
    body=bytes(C[::-1])+bytes((hdr[0],8,n&0xFF,n>>8))
    cl=len(body)
    return bytes((cl&0xFF,cl>>8))+body


def sn_scan(rom):
    r = bytes(rom)
    tab = _sn_tab(r)
    if tab is None:
        return []
    n = len(r)
    refs = {}
    for st in (0, 2):
        a = array('I')
        a.frombytes(r[st:st + ((n - st) & ~3)])
        if sys.byteorder == 'little':
            a.byteswap()
        for k, v in enumerate(a):
            if 0x200 <= v < n - 8 and not v & 1:
                refs.setdefault(v, []).append(st + 4 * k)
    res = []
    end = 0
    for o in range(0x200, n - 8, 2):
        cl = r[o] | r[o + 1] << 8
        if cl < 5 or o + 2 + cl > n or r[o + 1 + cl - 2] > 8:
            continue
        if o < end:
            continue
        x = sn_decode(r, o, tab)
        if x and x[2] == 0:
            res.append([o, len(x[0]), x[1], 'snlz', {'refs': tuple(sorted(refs.get(o, ()))), 'tab': tab}])
            end = o + x[1]
    return res


def sn_unpack(rom, e):
    tab = e[4].get('tab', (3, 7, 15)) if len(e) > 4 and isinstance(e[4], dict) else (3, 7, 15)
    x = sn_decode(rom, e[0], tab)
    return (x[0], x[1]) if x and x[2] == 0 else None


class SNFmt(Fmt):
    """Блоки з 32-бітними адресами можна переносити, решту — лише на місці."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if e[4]['refs']:
            return None
        if tgt != e[0]:
            return ('Не можна перенести', 'Вказівника на цей блок не знайдено: гра не знатиме нової адреси. '
                    'Блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна '
                    '(вказівника не знайдено). Спростіть графіку.' % (len(blob) - e[2]))
        return None

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target)
                k += 1
        return k

    def reprobe(self, app, e):
        x = sn_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], 'snlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sn_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], 'snlz', entry[4]]] if x else []


# =====================================================================
#  Game Boy (Batman, 1990): групи по 8 байтів — [прапорці, старший біт першим] + нові байти.
#  Біт 1 — береться наступний байт, 0 — повторюється попередній. Прапорці 0 — кінець.
#  (На початку групи «попередній» — сам байт прапорців, тож перший біт пакувальник завжди ставить.)
#  Адреси: таблиці на початку банків 3–5 — записи [куди (слово)][звідки (слово)]; блоки — лише на місці.
#  Trip World: таблиця груп [банк][перший номер][адреса BE], у кожній групі — такі самі записи [куди][звідки].
# =====================================================================
_SNGB_SIG = bytes.fromhex('1aa728104f0608cb213001131a2205')
_SNGB_GRP = _re.compile(rb'\x21(..)\x19\x2a\x47\x2a\x5f\x2a\x6e\x67', _re.S)


def snfr_decode(r, o, maxo=0x8000):
    out = bytearray()
    q = o
    try:
        while True:
            f = r[q]
            if not f:
                return bytes(out), q + 1 - o
            for b in range(8):
                if f & (0x80 >> b):
                    q += 1
                out.append(r[q])
            q += 1
            if len(out) > maxo:
                return None
    except IndexError:
        return None


def snfr_encode(data):
    d = bytes(data)
    if not d or len(d) % 8:
        raise ValueError('Розмір даних має бути кратним 8 байтам.')
    out = bytearray()
    for g in range(0, len(d), 8):
        f = 0x80
        body = bytearray((d[g],))
        for b in range(1, 8):
            if d[g + b] != d[g + b - 1]:
                f |= 0x80 >> b
                body.append(d[g + b])
        out.append(f)
        out += body
    out.append(0)
    return bytes(out)


def snfr_scan(rom):
    r = bytes(rom)
    if r.find(_SNGB_SIG, 0, 0x4000) < 0:
        return []
    nb = len(r) // 0x4000
    found = {}
    for bk in range(1, nb):
        base = bk * 0x4000
        k = 0
        while base + 4 * k + 4 <= len(r):
            p = base + 4 * k
            dst = r[p] | r[p + 1] << 8
            src = r[p + 2] | r[p + 3] << 8
            if not (0x4000 <= src < 0x8000 and (0x8000 <= dst < 0xA000 or 0xC000 <= dst < 0xE000)):
                break
            o = base + src - 0x4000
            x = snfr_decode(r, o)
            if not x or (o & 0x3FFF) + x[1] > 0x4000:
                break
            found.setdefault(o, (x, []))[1].append(p + 2)
            k += 1
    # Trip World: таблиця груп [банк][перший номер][адреса BE] → записи [куди][звідки] у банку групи
    for m in _SNGB_GRP.finditer(r, 0, 0x4000):
        t = m.group(1)[0] | m.group(1)[1] << 8
        b = _re.search(rb'\x3e(.)(?:\xe0.)?\xea\x00[\x20-\x3f]', r[max(0, m.start() - 0x18):m.start()], _re.S)
        if not b or not 0x4000 <= t < 0x8000:
            continue
        tb = b.group(1)[0]
        if not 0 < tb < nb:
            continue
        T = tb * 0x4000 + t - 0x4000
        grp = []
        for i in range(256):
            q = T + 4 * i
            if q + 4 > len(r) or q >= (tb + 1) * 0x4000:
                break
            bk, first, ah, al = r[q:q + 4]
            a = ah << 8 | al
            if not (0 < bk < nb and 0x4000 <= a < 0x8000) or first > i or (grp and first < grp[-1][1]):
                break
            if not grp or grp[-1][:3] != (bk, first, a):
                grp.append([bk, first, a, i])
            else:
                grp[-1][3] = i
        for bk, first, a, last in grp:
            cnt = last + 1 - first
            for k in range(cnt):
                p = bk * 0x4000 + a - 0x4000 + 4 * k
                if p + 4 > (bk + 1) * 0x4000:
                    break
                dst = r[p] | r[p + 1] << 8
                src = r[p + 2] | r[p + 3] << 8
                if not (0x4000 <= src < 0x8000 and (0x8000 <= dst < 0xA000 or 0xC000 <= dst < 0xE000)):
                    continue
                o = bk * 0x4000 + src - 0x4000
                x = snfr_decode(r, o)
                if not x or (o & 0x3FFF) + x[1] > 0x4000:
                    continue
                refs = found.setdefault(o, (x, []))[1]
                if p + 2 not in refs:
                    refs.append(p + 2)
    res = []
    end = 0
    for o in sorted(found):
        if o < end:
            continue
        x, refs = found[o]
        res.append([o, len(x[0]), x[1], 'snfr', {'n': len(x[0]), 'refs': tuple(refs)}])
        end = o + x[1]
    return res


class SNFRFmt(Fmt):
    """Адреси — у таблицях банків: лише заміна на місці, розмір даних незмінний."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = snfr_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Blaster Master: Enemy Below (GBC): [розмір (слово LE)] + групи [прапорці, молодший біт першим]:
#  1 — серія [байт][кількість, 0 = 256], 0 — байт як є. Розпаковка зупиняється рівно на розмірі.
#  Адреси: LD HL,адреса / таблиці (зокрема дворівневі) перед CALL розпаковувача; банк — LD A,n
#  або обчислений із номера рівня (ADD A,n). Блоки замінюються лише на місці.
# =====================================================================
_SNRL_SIG = _re.compile(rb'\x2a\xd6\x01\xe0(.)\x2a\xde\x00\xe0(.)\x2a\xe0(.)\x06\x08\xf0\3\xcb\x3f\xe0\3\x30', _re.S)
_SNRL_BS = _re.compile(rb'(?:\xfa..((?:\xcb\x3f)*)(?:\xc6(.)|(\x3c))?|\x3e(.))\xe0.', _re.S)


def snrl_decode(r, o, maxd=0x10000):
    lim = min(len(r), (o // 0x4000 + 1) * 0x4000)
    if o + 4 > lim:
        return None
    size = r[o] | r[o + 1] << 8
    if not 1 <= size <= maxd:
        return None
    p = o + 2
    out = bytearray()
    while True:
        if p >= lim:
            return None
        f = r[p]
        p += 1
        for k in range(8):
            if f >> k & 1:
                if p + 2 > lim:
                    return None
                v, c = r[p], r[p + 1] or 256
                p += 2
                if len(out) + c >= size:
                    out += bytes((v,)) * (size - len(out))
                    return bytes(out), p - o
                out += bytes((v,)) * c
            else:
                if p >= lim:
                    return None
                out.append(r[p])
                p += 1
                if len(out) == size:
                    return bytes(out), p - o


def snrl_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if d[i] == d[i + 1]:
            run[i] = min(run[i + 1] + 1, 256)
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 0
        for L in range(2, run[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray(struct.pack('<H', n))
    i = 0
    while i < n:
        fp = len(out)
        out.append(0)
        for k in range(8):
            if i >= n:
                break
            L = how[i]
            if L:
                out[fp] |= 1 << k
                out += bytes((d[i], L & 0xFF))
                i += L
            else:
                out.append(d[i])
                i += 1
    return bytes(out)


def snrl_scan(rom):
    r = bytes(rom)
    m = _SNRL_SIG.search(r, 0, min(len(r), 0x4000))
    if not m:
        return []
    ent = m.start()
    n = len(r)
    nb = n // 0x4000
    cache = {}

    def dec(bk, a):
        if not (0x4000 <= a < 0x8000 and 0 < bk < nb):
            return None
        o = bk * 0x4000 + a - 0x4000
        if o not in cache:
            x = snrl_decode(r, o)
            cache[o] = x if (x and not len(x[0]) % 256 and len(x[0]) <= 0x2000
                             and x[1] <= len(x[0]) + len(x[0]) // 8 + 4) else None
        return o if cache[o] else None

    def addr(bk, a):
        if a < 0x4000:
            return a
        return bk * 0x4000 + a - 0x4000 if 0 < bk < nb else None
    res = set()
    for mm in _re.finditer(rb'[\xcd\xc3]' + bytes((ent & 0xFF, ent >> 8)), r):
        s = mm.start()
        cb = s // 0x4000
        lo = max(cb * 0x4000, s - 96)
        W = r[lo:s]
        sets = []
        for k in _SNRL_BS.finditer(W):
            if r[lo + k.end():lo + k.end() + 3] != b'\xea\x00\x20':
                continue
            if k.group(4) is not None:
                sets.append((lo + k.start(), [k.group(4)[0]]))
            else:
                base = k.group(2)[0] if k.group(2) else (1 if k.group(3) else 0)
                sets.append((lo + k.start(), ('c', base, k.group(1).count(b'\xcb\x3f'))))
        st = [x for x in sets if x[0] < s]
        dbk = st[-1][1] if st else ([cb] if cb else None)
        if not dbk:
            continue
        comp = isinstance(dbk, tuple)

        def entries(T, tbks, depth, oi=None):
            got = set()
            for tb in tbks:
                base = addr(tb, T)
                if base is None:
                    continue
                cur = dbk[1] if comp else None
                for i in range(64):
                    p = base + 2 * i
                    if p + 2 > n:
                        break
                    w = r[p] | r[p + 1] << 8
                    if not 0x4000 <= w < 0x8000:
                        break
                    if depth:
                        sub = entries(w, [tb], 0, i)
                        if not sub:
                            break
                        got |= sub
                        continue
                    hit = []
                    if comp:
                        bs = [dbk[1] + (oi >> dbk[2])] if oi is not None else range(cur, min(nb, dbk[1] + 16))
                        for bb in bs:
                            h = dec(bb, w)
                            if h is not None:
                                hit = [h]
                                cur = bb
                                break
                    else:
                        hit = [h for h in (dec(b, w) for b in dbk) if h is not None]
                    if not hit:
                        break
                    got.update(hit)
            return got
        for k in _re.finditer(rb'\x21(.)([\x00-\x7f])', W, _re.S):
            a = k.group(1)[0] | k.group(2)[0] << 8
            q = lo + k.start()
            j = r.find(b'\x09\x2a\x66\x6f', q + 3, min(s, q + 26))
            if j >= 0:
                two = r.find(b'\x09\x09\x2a\x66\x6f', j + 4, min(s, j + 16)) >= 0
                tb = [x for x in sets if x[0] < q]
                tb = tb[-1][1] if tb else None
                if isinstance(tb, tuple):
                    tb = None
                if tb is None:
                    q0 = max(cb * 0x4000, q - 0x200)
                    ex = [x for x in _SNRL_BS.finditer(r[q0:q]) if x.group(4) is not None
                          and r[q0 + x.end():q0 + x.end() + 3] == b'\xea\x00\x20']
                    tb = [ex[-1].group(4)[0]] if ex else ([cb] if cb else [])
                if a < 0x4000:
                    tb = [0]
                res |= entries(a, tb, 1 if two else 0)
            elif a >= 0x4000:
                if comp:
                    for b in range(dbk[1], min(nb, dbk[1] + 16)):
                        h = dec(b, a)
                        if h is None:
                            break
                        res.add(h)
                else:
                    for b in dbk:
                        h = dec(b, a)
                        if h is not None:
                            res.add(h)
    out = []
    end = 0
    for o in sorted(res):
        if o >= end:
            x = cache[o]
            out.append([o, len(x[0]), x[1], 'snrl', None])
            end = o + x[1]
    return out


class SNRLFmt(SNFRFmt):
    """Адреси — у коді й таблицях разом з окремо заданим банком: лише заміна на місці."""

    def reprobe(self, app, e):
        x = snrl_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'snrl', None] if x else None


# =====================================================================
#  Batman (Mega Drive, 1990): тайли по одному, пишуться прямо у VDP. Тайл: [n (0–5)] + n записів
#  [байт][маска 32 біти BE] — байт стоїть на позиціях, де біт маски 1 (біт 31 — перший байт тайла;
#  перший запис має перевагу), решта 32 байтів — літери підряд. n ≥ $80 — кінець блоку.
#  Адреси — у таблицях 32-бітних вказівників (на них дивиться код: MOVEA.L (abs).L,A0), деякі
#  записи вказують на списки вказівників. Один вказівник може вести всередину іншого блоку
#  (з межі тайла) — такий запис оновлюється разом з основним блоком.
# =====================================================================
_SNBT_SIG = bytes.fromhex('7c001c10bc1066fabc1066f652884a066b0000ea70059046e7484efb')


def snbt_decode(r, p, strict=True, tiles=False, maxt=4096):
    out = bytearray()
    st = p
    offs = []
    try:
        while True:
            offs.append(p - st)
            n = r[p]
            p += 1
            if n & 0x80:
                offs.pop()
                return (bytes(out), p - st, offs) if tiles else (bytes(out), p - st)
            if n > 5:
                return None
            ents = []
            used = 0
            for _ in range(n):
                v = r[p]
                m = int.from_bytes(r[p + 1:p + 5], 'big')
                if p + 5 > len(r):
                    return None
                p += 5
                if strict and (m & used or bin(m).count('1') < 4 or any(v == e[0] for e in ents)):
                    return None
                used |= m
                ents.append((v, m))
            lit = []
            for b in range(32):
                bit = 31 - b
                for v, m in ents:
                    if m >> bit & 1:
                        out.append(v)
                        break
                else:
                    out.append(r[p])
                    lit.append(r[p])
                    p += 1
            if strict and n < 5 and lit and max(lit.count(x) for x in set(lit)) >= 7:
                return None
            if len(out) > maxt * 32:
                return None
    except IndexError:
        return None


def snbt_encode(data, tiles=False):
    d = bytes(data)
    if not d or len(d) % 32:
        raise ValueError('Розмір даних має бути кратним 32 байтам (цілі тайли).')
    out = bytearray()
    offs = []
    for t in range(0, len(d), 32):
        offs.append(len(out))
        tl = d[t:t + 32]
        cnt = {}
        for x in tl:
            cnt[x] = cnt.get(x, 0) + 1
        ents = sorted((v for v in cnt if cnt[v] >= 6), key=lambda v: -cnt[v])[:5]
        out.append(len(ents))
        for v in ents:
            m = 0
            for b, x in enumerate(tl):
                if x == v:
                    m |= 1 << (31 - b)
            out.append(v)
            out += m.to_bytes(4, 'big')
        es = set(ents)
        out += bytes(x for x in tl if x not in es)
    out.append(0xFF)
    return (bytes(out), offs) if tiles else bytes(out)


def snbt_scan(rom):
    r = bytes(rom)
    n = len(r)
    if r.find(_SNBT_SIG, 0, min(n, 0x40000)) < 0:
        return []

    def u32(q):
        return int.from_bytes(r[q:q + 4], 'big')
    slots = set()
    for m in _re.finditer(rb'\x20\x79(....)', r[:min(n, 0x40000)], _re.S):
        q = int.from_bytes(m.group(1), 'big')
        if 0x200 <= q < n - 4 and not q & 1:
            slots.add(q)
    # таблиці: суцільні ряди вказівників навколо слотів
    tabs = set()
    for q in slots:
        for step in (4, -4):
            k = q
            while 0 <= k < n - 4 and 0x200 <= u32(k) < n and abs(k - q) < 0x1000:
                tabs.add(k)
                k += step
    found = {}

    def tryadd(p, ref):
        x = snbt_decode(r, p, tiles=True)
        if x and len(x[0]) >= 64:
            found.setdefault(p, [x, []])[1].append(ref)
            return True
        return False
    for q in sorted(tabs):
        p = u32(q)
        if tryadd(p, q):
            continue
        for k in range(64):
            pp = u32(p + 4 * k) if p + 4 * k + 4 <= n else 0
            if not 0x200 <= pp < n or not tryadd(pp, p + 4 * k):
                break
    res = []
    last_end = 0
    st = sorted(found)
    subs = {}
    for p in st:
        x, refs = found[p]
        # блок, що починається всередині попереднього на межі його тайла
        host = next((h for h in res if h[0] < p < h[0] + h[2]), None)
        if host is not None:
            hx = found[host[0]][0]
            if p - host[0] in hx[2] and host[0] + host[2] == p + x[1]:
                ti = hx[2].index(p - host[0])
                host[4]['subs'] = host[4]['subs'] + tuple((q, ti) for q in refs)
            continue
        if p < last_end:
            continue
        res.append([p, len(x[0]), x[1], 'snbt', {'refs': tuple(refs), 'subs': ()}])
        last_end = p + x[1]
    return res


class SNBTFmt(SNFmt):
    """Batman (MD): адреси в таблицях — блок можна переносити; вкладені адреси оновлюються теж."""

    def reprobe(self, app, e):
        x = snbt_decode(app.rom, e[0], strict=False)
        return [e[0], len(x[0]), x[1], 'snbt', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = snbt_decode(app.rom, target, strict=False)
        return [[target, len(x[0]), x[1], 'snbt', entry[4]]] if x else []

    def update_table_entry(self, app, entry, target, data_len, mode2):
        subs = entry[4].get('subs') or ()
        if not subs:
            return None                       # звичайне перенаправлення вказівників
        x = snbt_decode(app.rom, target, strict=False, tiles=True)
        if not x:
            return None
        k = 0
        if target != entry[0]:
            for q in entry[4]['refs']:
                struct.pack_into('>I', app.rom, q, target)
                k += 1
        for q, ti in subs:
            if ti < len(x[2]):
                struct.pack_into('>I', app.rom, q, target + x[2][ti])
        return ', оновлено вказівників: %d (з них вкладених — %d)' % (k + len(subs), len(subs))


# =====================================================================
#  The Pirates of Dark Water (SNES, LoROM): 'snsz'. Блок: [розмір u16][0 0] + LZSS Окумури (прапорці
#  молодшим бітом першим, 1 — байт як є; копія — 2 байти: позиція 12 біт, довжина 3–18), кільце 4 КБ
#  з нулів, запис з $FEE. Розпаковувач $82E59E читає через [$23] і не міняє банк — блок не може
#  перетинати межу 32-КБ банку LoROM. Адреси: LDX #адреса / STX $23 / LDA #банк / STA $25 у коді й
#  4-байтові записи [адреса][банк][0] у таблицях. Будь-які байти «розпаковуються», тож блоки без адреси
#  в коді беремо лише тоді, коли копії майже не читають ще не записане кільце.
# =====================================================================
_SNS_DEC = _re.compile(rb'\xa9\x80\x8d\x15\x21\xc2\x20\xa5(.)\x8d\x16\x21\xa7(.)\x8d..\xa5\2\x18\x69\x04\x00\x85\2', _re.S)


def sns_decode(r, p, maxout=0x10000):
    try:
        if r[p + 2] or r[p + 3]:
            return None
        size = r[p] | r[p + 1] << 8
        if not size or size > maxout:
            return None
        ring = bytearray(4096)
        w = 0xFEE
        q = p + 4
        out = bytearray()
        fl = 0
        while len(out) < size:
            fl >>= 1
            if not fl & 0x100:
                fl = r[q] | 0xFF00
                q += 1
            if fl & 1:
                v = r[q]
                q += 1
                out.append(v)
                ring[w] = v
                w = (w + 1) & 0xFFF
            else:
                lo = r[q]
                hi = r[q + 1]
                q += 2
                pos = lo | (hi & 0xF0) << 4
                for i in range((hi & 15) + 3):
                    if len(out) >= size:
                        break
                    v = ring[(pos + i) & 0xFFF]
                    out.append(v)
                    ring[w] = v
                    w = (w + 1) & 0xFFF
        return bytes(out), q - p
    except IndexError:
        return None


def _sns_quality(r, p, lim=4096):
    """(копій, копій з ще не записаного кільця) у перших lim байтах."""
    size = r[p] | r[p + 1] << 8
    q = p + 4
    wr = bytearray(4096)
    w = 0xFEE
    out = fl = m = un = 0
    try:
        while out < min(size, lim):
            fl >>= 1
            if not fl & 0x100:
                fl = r[q] | 0xFF00
                q += 1
            if fl & 1:
                q += 1
                wr[w] = 1
                w = (w + 1) & 0xFFF
                out += 1
            else:
                lo = r[q]
                hi = r[q + 1]
                q += 2
                m += 1
                if not wr[lo | (hi & 0xF0) << 4]:
                    un += 1
                for _ in range((hi & 15) + 3):
                    wr[w] = 1
                    w = (w + 1) & 0xFFF
                    out += 1
    except IndexError:
        return 0, 1
    return m, un


def sns_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    B = 4096
    V = bytes(B) + d                    # кільце з нулів «перед» даними
    head = {}
    prev = [-1] * len(V)
    for j in range(B):
        k = V[j:j + 3]
        prev[j] = head.get(k, -1)
        head[k] = j
    best = [None] * n
    for i in range(n):
        a = B + i
        bl = 0
        bj = -1
        if i + 2 < n:
            maxl = min(18, n - i)
            j = head.get(V[a:a + 3], -1)
            tries = 2048
            while j >= 0 and a - j <= 4096 and tries:
                tries -= 1
                if bl < maxl and V[j + bl] == V[a + bl]:
                    l = 0
                    while l < maxl and V[j + l] == V[a + l]:
                        l += 1
                    if l > bl:
                        bl, bj = l, j
                        if l == maxl:
                            break
                j = prev[j]
        best[i] = (bl, bj) if bl >= 3 else None
        k = V[a:a + 3]
        if len(k) == 3:
            prev[a] = head.get(k, -1)
            head[k] = a
    cost = [0] * (n + 1)
    ch = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        k = 0
        if best[i]:
            for l in range(3, best[i][0] + 1):
                v = cost[i + l] + 17
                if v < c:
                    c = v
                    k = l
        cost[i] = c
        ch[i] = k
    body = bytearray()
    i = 0
    fpos = -1
    fc = 8
    while i < n:
        if fc == 8:
            fpos = len(body)
            body.append(0)
            fc = 0
        l = ch[i]
        if l:
            pos = (best[i][1] + 0xFEE) & 0xFFF
            body.append(pos & 0xFF)
            body.append((pos >> 4) & 0xF0 | (l - 3))
            i += l
        else:
            body[fpos] |= 1 << fc
            body.append(d[i])
            i += 1
        fc += 1
    return struct.pack('<HH', n, 0) + bytes(body)


def sns_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if not _SNS_DEC.search(b, 0, min(len(b), 0x40000)):
        return []
    n = len(b)

    def lo2(a, bk):
        if a < 0x8000 or (bk & 0x7F) >= 0x7E:
            return -1
        o = (bk & 0x7F) << 15 | (a & 0x7FFF)
        return o if o < n - 4 else -1
    imm = {}
    for m in _re.finditer(rb'\xa2(..)\x86\x23(?:\xa2(.)\x00\x86\x25|\xa9(.)\x85\x25)', b, _re.S):
        o = lo2(m.group(1)[0] | m.group(1)[1] << 8, (m.group(2) or m.group(3))[0])
        if o >= 0:
            imm.setdefault(o, set()).add((hdr + m.start() + 1, hdr + m.start() + 6))
    p4 = {}
    for m in _re.finditer(rb'(?=(..)([\x80-\xff])\x00)', b, _re.S):
        o = lo2(m.group(1)[0] | m.group(1)[1] << 8, m.group(2)[0])
        if o >= 0 and not (b[o + 2] | b[o + 3]):
            p4.setdefault(o, set()).add(hdr + m.start())
    cand = {}
    for o in set(imm) | set(p4):
        x = sns_decode(b, o)
        if not x or x[1] >= len(x[0]) or len(x[0]) < 64 or (o >> 15) != ((o + x[1] - 1) >> 15):
            continue
        if o not in imm:
            if len(x[0]) > 0xC000 or len(x[0]) % 32:
                continue
            m, un = _sns_quality(b, o)
            if un * 4 >= m:
                continue
        cand[o] = x
    res = []
    for o in sorted(cand):
        x = cand[o]
        if res and res[-1][0] + res[-1][2] > hdr + o + 2:
            if o in imm and res[-1][0] - hdr not in imm:
                res.pop()
            else:
                continue
        res.append([hdr + o, len(x[0]), x[1], 'snsz', {'n': len(x[0]), 'imm': tuple(sorted(imm.get(o, ()))),
                                                         'refs': tuple(sorted(p4.get(o, ())))}])
    # спільні байти на стику (кінець одного блоку читається «наперед»): місткість — до наступного блоку
    for a, c in zip(res, res[1:]):
        if a[0] + a[2] > c[0]:
            a[2] = c[0] - a[0]
    return res


class SNSFmt(Fmt):
    """Dark Water (SNES): блок з адресою в коді чи таблиці можна переносити в межах 32-КБ банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        m = self._m(e)
        return [q for q, _c in m.get('imm', ())] + list(m.get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def bank_size(self, dlg):
        return 0x8000

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt - snes_copier_header(dlg.app.rom) >= 0x3F0000:
            return ('Блок має лежати в перших 4 МБ ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x8000 | (o & 0x7FFF)
        bk = o >> 15
        m = self._m(entry)
        k = 0
        for q, c in m.get('imm', ()):
            if q in ptrs:
                app.rom[q] = a & 0xFF
                app.rom[q + 1] = a >> 8
                app.rom[c] = (app.rom[c] & 0x80) | bk
                k += 1
        for q in m.get('refs', ()):
            if q in ptrs:
                app.rom[q] = a & 0xFF
                app.rom[q + 1] = a >> 8
                app.rom[q + 2] = (app.rom[q + 2] & 0x80) | bk
                k += 1
        return k

    def reprobe(self, app, e):
        x = sns_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'snsz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = sns_decode(app.rom, target)
        if not x:
            return []
        m = dict(self._m(entry))
        if target != entry[0]:
            m['imm'] = tuple(qc for qc in m.get('imm', ()) if qc[0] in ptrs)
            m['refs'] = tuple(q for q in m.get('refs', ()) if q in ptrs)
        return [[target, len(x[0]), x[1], 'snsz', m]]


# =====================================================================
#  Batman: Revenge of the Joker (MD). Блок: [слово W — біти позиції, 4..15], далі бітовий потік
#  (32-бітні слова, старшим бітом уперед; пакувальник пише 16-бітними словами). Кільце 2^W байтів,
#  запис починається з комірки 1. Біт 1 — байт (8 бітів); біт 0 — позиція в кільці (W бітів; 0 — кінець)
#  і 4 біти довжини: копія довжина + (W + 6) // 9 + 1 байтів. Розміру в блоці немає.
#  Адреси: 32-бітні вказівники (LEA перед викликом, таблиці рівнів) — блок можна переносити.
#  Справжні потоки ніколи не читають незаписаних комірок кільця — так плагін відкидає випадкові дані.
# =====================================================================
_SNBJ_SIG = bytes.fromhex('721f03006700004051c900062018721f7607780003006700000407c451c900062018721f51cbffee')


def snbj_decode(r, p, cap=0x10000):
    """(дані, довжина блоку) або None; блок, що читає незаписані комірки кільця, відкидається."""
    n = len(r)
    if p + 6 > n:
        return None
    W = r[p] << 8 | r[p + 1]
    if not 4 <= W <= 15:
        return None
    mask = (1 << W) - 1
    minl = (W + 6) // 9 + 1
    ring = bytearray(mask + 1)
    wr = bytearray(mask + 1)
    w = 1
    q = p + 2
    acc = 0
    nb = 0
    used = 0
    out = bytearray()

    def need(k):
        nonlocal acc, nb, q
        while nb < k:
            if q + 2 > n:
                raise IndexError
            acc = acc << 16 | r[q] << 8 | r[q + 1]
            q += 2
            nb += 16

    try:
        while True:
            need(1)
            nb -= 1
            used += 1
            if acc >> nb & 1:
                need(8)
                nb -= 8
                used += 8
                c = acc >> nb & 0xFF
                out.append(c)
                ring[w] = c
                wr[w] = 1
                w = (w + 1) & mask
            else:
                need(W)
                nb -= W
                used += W
                pos = acc >> nb & mask
                if not pos:
                    break
                need(4)
                nb -= 4
                used += 4
                L = (acc >> nb & 15) + minl
                for k in range(L):
                    a = (pos + k) & mask
                    if not wr[a]:
                        return None
                    c = ring[a]
                    out.append(c)
                    ring[w] = c
                    wr[w] = 1
                    w = (w + 1) & mask
            acc &= (1 << nb) - 1
            if len(out) > cap:
                return None
    except IndexError:
        return None
    return bytes(out), 2 + 2 * ((used + 15) // 16)


def snbj_encode(data, W=12):
    d = bytes(data)
    n = len(d)
    size = 1 << W
    mask = size - 1
    minl = (W + 6) // 9 + 1
    maxl = minl + 15
    maxd = size - maxl - 1
    heads = {}
    ml = [0] * n
    ms = [0] * n
    for i in range(n):
        if i + minl <= n:
            key = d[i:i + minl]
            lst = heads.get(key)
            if lst:
                bl = 0
                lim = min(maxl, n - i)
                cnt = 0
                for s in reversed(lst):
                    if i - s > maxd:
                        break
                    cnt += 1
                    if cnt > 4096:
                        break
                    if not (1 + s) & mask:
                        continue
                    if bl and (bl >= lim or d[s + bl] != d[i + bl]):
                        continue
                    L = minl
                    while L < lim and d[s + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl = L
                        ml[i] = L
                        ms[i] = s
                        if L == lim:
                            break
                lst.append(i)
            else:
                heads[key] = [i]
    mb = 1 + W + 4
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(minl, ml[i] + 1):
            v = mb + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    bits = []

    def put(v, k):
        for b in range(k - 1, -1, -1):
            bits.append(v >> b & 1)
    i = 0
    while i < n:
        L = how[i]
        if L == 1:
            put(1, 1)
            put(d[i], 8)
            i += 1
        else:
            put(0, 1)
            put((1 + ms[i]) & mask, W)
            put(L - minl, 4)
            i += L
    put(0, 1)
    put(0, W)
    while len(bits) % 16:
        bits.append(0)
    out = bytearray(struct.pack('>H', W))
    for k in range(0, len(bits), 8):
        v = 0
        for b in bits[k:k + 8]:
            v = v << 1 | b
        out.append(v)
    return bytes(out)


def snbj_scan(rom):
    r = bytes(rom)
    if r.find(_SNBJ_SIG, 0, 0x40000) < 0:
        return []
    n = len(r)
    refs = {}
    cache = {}
    for i in range(0, n - 4, 2):
        a = r[i] << 24 | r[i + 1] << 16 | r[i + 2] << 8 | r[i + 3]
        if a < 0x200 or a >= n - 6 or a & 1 or r[a] or not 4 <= r[a + 1] <= 15:
            continue
        if a not in cache:
            x = snbj_decode(r, a)
            cache[a] = x if x and len(x[0]) >= 32 else None
        if cache[a]:
            refs.setdefault(a, []).append(i)
    res = []
    for a in sorted(refs):
        x = cache[a]
        res.append([a, len(x[0]), x[1], 'snbj', {'w': r[a + 1], 'refs': tuple(refs[a])}])
    return res


class SNBJFmt(SNFmt):
    """Revenge of the Joker: адреси блоків — 32-бітні вказівники, блок можна переносити."""

    def pack_for(self, rom, e, data):
        return snbj_encode(data, e[4].get('w', 12))

    def reprobe(self, app, e):
        x = snbj_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'snbj', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = snbj_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'snbj', entry[4]]] if x else []



# =====================================================================
#  Batman: Revenge of the Joker (SNES, прототип; LoROM, хоча заголовок — як у HiROM). Розпаковувач $82:F66C
#  (джерело [$DB], вивід у $7E:2000): байт c < $80 — c+1 байтів як є; c ≥ $80 і байт L — копія L байтів
#  з відстані 256 − c (1..128); L = 0 — кінець. Розміру в блоці немає.
#  Адреси: LDX #адреса / STX $DB / LDA #банк / STA $DD (і варіанти), LDX # / LDA # / JSL $82:F6CA і пара
#  таблиць слів «адреси / банки» ($82:A081). Блок можна переносити в межах 32-КБ банку.
# =====================================================================
_SNBS_SIG = bytes.fromhex('a00000bbb7db30131a8d2a11c8b7db9d0020e8ce2a11d0f4c880e9c8')


def snbs_decode(r, p, maxo=0x10000):
    out = bytearray()
    y = p
    n = len(r)
    try:
        while True:
            c = r[y]
            if c < 0x80:
                L = c + 1
                if y + 1 + L > n:
                    return None
                out += r[y + 1:y + 1 + L]
                y += 1 + L
            else:
                L = r[y + 1]
                y += 2
                if not L:
                    break
                s = len(out) - (256 - c)
                if s < 0:
                    return None
                for i in range(L):
                    out.append(out[s + i])
            if len(out) > maxo:
                return None
    except IndexError:
        return None
    return bytes(out), y - p


def snbs_encode(data):
    d = bytes(data)
    n = len(d)
    head = {}
    prev = [-1] * n
    best = [None] * n
    for x in range(n):
        if x + 3 <= n:
            k = d[x:x + 3]
            y = head.get(k, -1)
            bl, bd = 2, 0
            top = min(255, n - x)
            while y >= 0 and x - y <= 128:
                if bl < top and d[y + bl] == d[x + bl]:
                    l = 0
                    while l < top and d[y + l] == d[x + l]:
                        l += 1
                    if l > bl:
                        bl, bd = l, x - y
                        if l == top:
                            break
                y = prev[y]
            prev[x] = head.get(k, -1)
            head[k] = x
            if bl >= 3:
                best[x] = (bl, bd)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    ch = [None] * (n + 1)
    cost[n] = 0
    for x in range(n - 1, -1, -1):
        c, b = INF, None
        if best[x]:
            L, dd = best[x]
            for l in range(3, L + 1):
                v = 2 + cost[x + l]
                if v < c:
                    c, b = v, ('m', l, dd)
        for l in range(1, min(128, n - x) + 1):
            v = 1 + l + cost[x + l]
            if v < c:
                c, b = v, ('l', l)
        cost[x], ch[x] = c, b
    out = bytearray()
    x = 0
    while x < n:
        t = ch[x]
        if t[0] == 'm':
            out += bytes((256 - t[2], t[1]))
            x += t[1]
        else:
            out.append(t[1] - 1)
            out += d[x:x + t[1]]
            x += t[1]
    return bytes(out + b'\xff\x00')


def snbs_scan(rom):
    r = bytes(rom)
    n = len(r)
    if n & 0x7FFF or r.find(_SNBS_SIG) < 0:
        return []

    def off(b, a):
        return ((b & 0x7F) << 15) | (a & 0x7FFF) if a >= 0x8000 else None
    refs = {}
    cache = {}

    def add(o, lp, bp):
        if o is None or o >= n:
            return
        if o not in cache:
            x = snbs_decode(r, o)
            cache[o] = x if x and len(x[0]) >= 32 and x[1] <= len(x[0]) + 16 and (o & 0x7FFF) + x[1] <= 0x8000 else None
        if cache[o]:
            refs.setdefault(o, []).append((lp, bp))
    for p in (rb'\xa2(..)\x86\xdb\xa9(.)\x00?\x85\xdd', rb'\xa9(..)\x85\xdb\xa2(.)\x86\xdd',
              rb'\xa2(..)\xa9(.)\x22\xca\xf6\x82'):
        for m in _re.finditer(p, r, _re.S):
            add(off(m.group(2)[0], int.from_bytes(m.group(1), 'little')), m.start(1), m.start(2))
    for m in _re.finditer(rb'\xbf(..)([\x80-\xff])\x85\xdb', r, _re.S):
        m2 = _re.search(rb'\xbf(..)([\x80-\xff])\x85\xdd', r[m.end():m.end() + 48], _re.S)
        if not m2:
            continue
        T = off(m.group(2)[0], int.from_bytes(m.group(1), 'little'))
        B = off(m2.group(2)[0], int.from_bytes(m2.group(1), 'little'))
        if T is None or B is None or not T < B <= T + 0x100:
            continue
        for i in range((B - T) // 2):
            add(off(r[B + 2 * i], r[T + 2 * i] | r[T + 2 * i + 1] << 8), T + 2 * i, B + 2 * i)
    res = []
    last = -1
    for o in sorted(refs):
        if o < last:
            continue
        x = cache[o]
        res.append([o, len(x[0]), x[1], 'snbs', {'refs': tuple(refs[o]), 'n': len(x[0])}])
        last = o + x[1]
    return res


class SNBSFmt(Fmt):
    """Batman: Revenge of the Joker (SNES): адреса й банк — у коді й таблиці; переноситься в межах банку."""
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return sorted(lp for lp, _bp in self._m(e).get('refs', ()))

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return pack(data, 'snbs', self._m(e))

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._m(dlg.entry).get('refs'):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        a = 0x8000 | (target & 0x7FFF)
        k = 0
        for lp, bp in self._m(entry).get('refs', ()):
            if lp in ptrs:
                app.rom[lp] = a & 0xFF
                app.rom[lp + 1] = a >> 8
                app.rom[bp] = 0x80 | (target >> 15)
                k += 1
        return k

    def reprobe(self, app, e):
        x = snbs_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'snbs', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = snbs_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'snbs', entry[4]]] if x else []



# =====================================================================
#  Batman (SNES, прототип 1990-х, LoROM 512 КБ). Ресурси графіки — таблиця в банку 0: формат (слово),
#  стиснений розмір (слово) і 32-бітний зсув від початку даних ($05:8000). Формат 6 — дані як є (Rozpack
#  і так бачить ці тайли), формат 4 — тайловий кодек (тут), 8 і 10 — карти. Тайл 2bpp (16 байтів) —
#  команда + дані: $40 — двоколірний тайл (кольори в бітах 0–3, маски нульових/повних рядків, рядки 1bpp);
#  $10/$30 — посилання на тайл за зсувом від початку ресурсу (+ $20: маска й байти поверх, біт 0 —
#  віддзеркалення по вертикалі, біт 1 — по горизонталі); інакше — маски байтів 00 / FF / байта-заповнювача
#  й решта байтів як є. Біт 7 — поворот тайла. Кінець — за розміром із таблиці. Блок можна переносити
#  куди завгодно (Rozpack перепише зсув і розмір у таблиці).
# =====================================================================
_SNBQ_LD = _re.compile(rb'\xb9(..)\x8d\xc8\x09\xb9(..)\x85\x8d\x98\x0a\xa8\xb9(..)\x18\x69\x00\x80\x09\x00\x80\x85\x81\x08\xb9..\x0a\x28\x69(.)\x00', _re.S)
_SNBQ_REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def _snbq_T(b):
    nb = bytearray(16)
    bit = 0x80
    for i in range(8):
        b0, b1 = b[2 * i], b[2 * i + 1]
        for j in range(8):
            row = 7 - j
            if b0 & (0x80 >> j):
                nb[2 * row] |= bit
            if b1 & (0x80 >> j):
                nb[2 * row + 1] |= bit
        bit >>= 1
    return bytes(nb)


def _snbq_Ti(b):
    return _snbq_T(_snbq_T(_snbq_T(b)))


def _snbq_VF(b):
    return b''.join(b[2 * i:2 * i + 2] for i in range(7, -1, -1))


def _snbq_HF(b):
    return bytes(_SNBQ_REV[x] for x in b)


def snbq_decode(r, base, size):
    end = base + size
    out = bytearray()
    buf = bytearray(16)

    def tile(p, depth):
        if depth > 64:
            raise ValueError
        cmd = r[p]
        p += 1
        if cmd & 0x40:
            m95 = 0
            if cmd & 0x20:
                m = r[p]
                p += 1
                m95 |= m
                for x in range(8):
                    if m >> x & 1:
                        buf[x] = 0
            if cmd & 0x10:
                m = r[p]
                p += 1
                m95 |= m
                for x in range(8):
                    if m >> x & 1:
                        buf[x] = 0xFF
            for x in range(8):
                if not m95 >> x & 1:
                    buf[x] = r[p]
                    p += 1
            c0, c1 = cmd & 3, (cmd >> 2) & 3
            for x in range(7, -1, -1):
                row = buf[x]
                lo = hi = 0
                for k in range(8):
                    c = c1 if row >> k & 1 else c0
                    lo |= (c & 1) << k
                    hi |= (c >> 1 & 1) << k
                buf[2 * x] = lo
                buf[2 * x + 1] = hi
        elif cmd & 0x30:
            off = r[p] | r[p + 1] << 8
            p += 2
            tile(base + off, depth + 1)
            if cmd & 0x20:
                m = r[p] | r[p + 1] << 8
                p += 2
                for x in range(16):
                    if m >> x & 1:
                        buf[x] = r[p]
                        p += 1
            if cmd & 1:
                buf[:] = _snbq_VF(bytes(buf))
            if cmd & 2:
                buf[:] = _snbq_HF(bytes(buf))
        else:
            mA = mB = mC = 0
            fill = 0
            if cmd & 4:
                mA = r[p] | r[p + 1] << 8
                p += 2
            if cmd & 2:
                mB = r[p] | r[p + 1] << 8
                p += 2
            if cmd & 1:
                fill = r[p]
                mC = r[p + 1] | r[p + 2] << 8
                p += 3
            for x in range(16):
                if mA >> x & 1:
                    buf[x] = 0
                elif mB >> x & 1:
                    buf[x] = 0xFF
                elif mC >> x & 1:
                    buf[x] = fill
                else:
                    buf[x] = r[p]
                    p += 1
        if cmd & 0x80:
            buf[:] = _snbq_T(bytes(buf))
        return p
    p = base
    try:
        while p < end:
            p = tile(p, 0)
            out += buf
    except (IndexError, ValueError):
        return None
    return bytes(out), p - base


def _snbq_plain(t):
    best = None
    mA = sum(1 << x for x in range(16) if t[x] == 0)
    mB = sum(1 << x for x in range(16) if t[x] == 0xFF)
    cnt = {}
    for x in range(16):
        if t[x] not in (0, 0xFF):
            cnt[t[x]] = cnt.get(t[x], 0) + 1
    fills = [None] + sorted(cnt, key=lambda v: -cnt[v])[:2]
    for useA in (0, 1):
        for useB in (0, 1):
            for fill in fills:
                A = mA if useA else 0
                B = mB if useB else 0
                C = sum(1 << x for x in range(16) if fill is not None and t[x] == fill and not (A | B) >> x & 1)
                o = bytearray([(4 if useA else 0) | (2 if useB else 0) | (1 if fill is not None else 0)])
                if useA:
                    o += bytes((A & 255, A >> 8))
                if useB:
                    o += bytes((B & 255, B >> 8))
                if fill is not None:
                    o += bytes((fill, C & 255, C >> 8))
                for x in range(16):
                    if not (A | B | C) >> x & 1:
                        o.append(t[x])
                if best is None or len(o) < len(best):
                    best = bytes(o)
    px = []
    cols = set()
    for i in range(8):
        lo, hi = t[2 * i], t[2 * i + 1]
        row = [(lo >> k & 1) | ((hi >> k & 1) << 1) for k in range(8)]
        px.append(row)
        cols |= set(row)
    if len(cols) <= 2:
        cl = sorted(cols)
        pairs = [(cl[0], cl[-1]), (cl[-1], cl[0])] if len(cl) == 2 else \
            [(cl[0], c) for c in range(4)] + [(c, cl[0]) for c in range(4)]
        for c0, c1 in pairs:
            rows = [0] * 8 if c0 == c1 else [sum(1 << k for k in range(8) if px[i][k] == c1) for i in range(8)]
            z = sum(1 << i for i in range(8) if rows[i] == 0)
            f = sum(1 << i for i in range(8) if rows[i] == 0xFF)
            for useZ in (0, 1):
                for useF in (0, 1):
                    o = bytearray([0x40 | c0 | (c1 << 2) | (0x20 if useZ else 0) | (0x10 if useF else 0)])
                    if useZ:
                        o.append(z)
                    if useF:
                        o.append(f)
                    m = (z if useZ else 0) | (f if useF else 0)
                    for i in range(8):
                        if not m >> i & 1:
                            o.append(rows[i])
                    if len(o) < len(best):
                        best = bytes(o)
    return best


def _snbq_diff(a, b):
    x = a ^ b
    x |= x >> 4
    x |= x >> 2
    x |= x >> 1
    return bin(x & 0x01010101010101010101010101010101).count('1')


def snbq_encode(data):
    data = bytes(data)
    if len(data) % 16:
        raise ValueError('Розмір даних має бути кратним 16 байтам (тайли 2bpp).')
    out = bytearray()
    seen = {}
    hist = []
    for k in range(0, len(data), 16):
        t = data[k:k + 16]
        pos = len(out)
        ref = seen.get(t)
        a = _snbq_plain(t)
        b = _snbq_plain(_snbq_Ti(t))
        b = bytes((b[0] | 0x80,)) + b[1:]
        enc = a if len(a) <= len(b) else b
        if ref is not None and len(enc) > 3:
            p, fl = ref
            enc = bytes((0x10 | fl, p & 255, p >> 8))
        elif ref is None and len(enc) > 5 and hist:
            bestc = len(enc) - 5
            vs = []
            for fl in range(8):
                y = t
                if fl & 4:
                    y = _snbq_Ti(y)
                if fl & 2:
                    y = _snbq_HF(y)
                if fl & 1:
                    y = _snbq_VF(y)
                vs.append((fl, y, int.from_bytes(y, 'little')))
            bb = None
            for hp, hi, hb in hist:
                for fl, y, yi in vs:
                    c = _snbq_diff(hi, yi)
                    if c < bestc:
                        bestc, bb = c, (hp, hb, fl, y)
            if bb:
                hp, hb, fl, y = bb
                m = sum(1 << x for x in range(16) if hb[x] != y[x])
                enc = bytes((0x30 | (fl & 3) | (0x80 if fl & 4 else 0), hp & 255, hp >> 8, m & 255, m >> 8)) + \
                    bytes(y[x] for x in range(16) if m >> x & 1)
        out += enc
        if pos <= 0xFFFF:
            hist.append((pos, int.from_bytes(t, 'little'), t))
            for fl in range(8):
                x = t
                if fl & 1:
                    x = _snbq_VF(x)
                if fl & 2:
                    x = _snbq_HF(x)
                if fl & 4:
                    x = _snbq_T(x)
                seen.setdefault(x, (pos, (fl & 3) | (0x80 if fl & 4 else 0)))
    return bytes(out)


def snbq_scan(rom):
    r = bytes(rom)
    m = _SNBQ_LD.search(r, 0, min(len(r), 0x80000))
    if not m:
        return []
    F = int.from_bytes(m.group(1), 'little') & 0x7FFF
    S = int.from_bytes(m.group(2), 'little') & 0x7FFF
    O = int.from_bytes(m.group(3), 'little') & 0x7FFF
    base = m.group(4)[0] * 0x8000
    if not F < O < S:
        return []
    res = []
    for i in range((O - F) // 2):
        f = r[F + 2 * i] | r[F + 2 * i + 1] << 8
        sz = r[S + 2 * i] | r[S + 2 * i + 1] << 8
        o = int.from_bytes(r[O + 4 * i:O + 4 * i + 4], 'little') + base
        if f != 4 or not sz or o + sz > len(r):
            continue
        x = snbq_decode(r, o, sz)
        if not x or x[1] != sz:
            continue
        res.append([o, len(x[0]), sz, 'snbq', {'fp': O + 4 * i, 'sp': S + 2 * i, 'base': base, 'n': len(x[0])}])
    return res


class SNBQFmt(Fmt):
    """Batman (SNES, прототип): зсув і розмір — у таблиці ресурсів; переноситься куди завгодно."""
    WARN_BIGGER = True

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return [self._m(e)['fp']] if self._m(e) else []

    def pack_for(self, rom, e, data):
        return pack(data, 'snbq', self._m(e))

    def update_tables(self, app, entry, blob, data_len):
        self._blen = len(blob)

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = self._m(entry)
        if not m:
            return None
        ln = getattr(self, '_blen', entry[2])
        app.rom[m['fp']:m['fp'] + 4] = (target - m['base']).to_bytes(4, 'little')
        app.rom[m['sp']] = ln & 0xFF
        app.rom[m['sp'] + 1] = ln >> 8
        return ', оновлено запис у таблиці ресурсів'

    def target_problem(self, dlg, tgt):
        if tgt < self._m(dlg.entry).get('base', 0):
            return ('Блок має лежати після початку даних ресурсів.', True)
        return None

    def reprobe(self, app, e):
        x = snbq_decode(app.rom, e[0], e[2])
        return [e[0], len(x[0]), x[1], 'snbq', e[4]] if x else None


def detect(rom, platform):
    if platform == 'snes':
        return (_SNS_DEC.search(bytes(rom), 0, 0x40200) is not None or bytes(rom).find(_SNBS_SIG) >= 0 or
                _SNBQ_LD.search(bytes(rom), 0, min(len(rom), 0x80000)) is not None)
    if platform == 'gb':
        r = bytes(rom)
        return r.find(_SNGB_SIG, 0, 0x4000) >= 0 or _SNRL_SIG.search(r, 0, min(len(r), 0x4000)) is not None
    return platform == 'md' and (bytes(rom).find(_SN_SIG) >= 0 or bytes(rom).find(_SNBT_SIG, 0, 0x40000) >= 0 or
                                 bytes(rom).find(_SNBJ_SIG, 0, 0x40000) >= 0)


def scan_tables(rom, platform):
    if platform == 'snes':
        return sns_scan(rom) + snbs_scan(rom) + snbq_scan(rom)
    if platform == 'gb':
        return snfr_scan(rom) + snrl_scan(rom)
    return sn_scan(rom) + snbt_scan(rom) + snbj_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] == 'snbj':
        return snbj_decode(rom, e[0])
    if e[3] == 'snbs':
        return snbs_decode(bytes(rom), e[0])
    if e[3] == 'snbq':
        return snbq_decode(bytes(rom), e[0], e[2])
    if e[3] == 'snsz':
        x = sns_decode(rom, e[0])
        return (x[0], max(x[1], e[2])) if x else None
    if e[3] == 'snbt':
        return snbt_decode(rom, e[0], strict=False)
    if e[3] == 'snfr':
        return snfr_decode(rom, e[0])
    if e[3] == 'snrl':
        return snrl_decode(rom, e[0])
    return sn_unpack(rom, e)


def pack(data, kind, meta):
    if kind == 'snbj':
        return snbj_encode(data, (meta or {}).get('w', 12))
    if kind == 'snbq':
        n = (meta or {}).get('n')
        if n is not None and len(data) > n:
            raise ValueError('Даних має бути не більше %d байтів: більше не вміститься в пам\'ять гри.' % n)
        return snbq_encode(data)
    if kind == 'snbs':
        n = (meta or {}).get('n')
        if n is not None and len(data) > n:
            raise ValueError('Даних має бути не більше %d байтів: більше не вміститься в буфер гри.' % n)
        return snbs_encode(data)
    if kind == 'snsz':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір даних має лишитися %d байтів.' % n)
        return sns_encode(data)
    if kind == 'snbt':
        return snbt_encode(data)
    if kind == 'snrl':
        return snrl_encode(data)
    if kind == 'snfr':
        n = (meta or {}).get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір даних має лишитися %d байтів.' % n)
        return snfr_encode(data)
    return sn_encode(data, (meta or {}).get('tab', (3, 7, 15)))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'snlz': SNFmt, 'snfr': SNFRFmt, 'snrl': SNRLFmt, 'snbt': SNBTFmt, 'snsz': SNSFmt, 'snbj': SNBJFmt, 'snbs': SNBSFmt, 'snbq': SNBQFmt}
