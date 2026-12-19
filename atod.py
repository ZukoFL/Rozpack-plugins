# -*- coding: utf-8 -*-
"""Плагін Rozpack. Atod: кадри спрайтів Bugs Bunny in Double Trouble (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Atod (Bugs Bunny in Double Trouble)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'bbsp': 'Atod, кадри спрайтів (Bugs Bunny)'}


# =====================================================================
#  Кадр спрайта — 512 байтів (16 тайлів), стиснений потоком слів. Розпаковувач — таблиця з 1563 шматків
#  коду (у ROM після кадрів): слово потоку — зсув шматка; шматок виконує рівно 6 дій і читає наступне
#  слово. Дії: L — слово з потоку, Z — нуль, R — повтор слова на 2 назад, J — слово команди: старший
#  байт — скільки слів скопіювати, молодший — на скільки слів назад (0 — кінець кадру).
#  Кадри — за таблицею лонгів (номер кадру → зсув від початку області кадрів; від'ємне — кадр без
#  стиснення в ROM). Кодувальник шукає найкоротший розбір по всіх шматках (динамічне програмування).
# =====================================================================
_BB_SN = _re.compile(rb'\x45\xf9(....)\xe6\x48\x53\x40', _re.S)
_BB_TAB = _re.compile(rb'\x49\xf9(....)\xe5\x49\x22\x34\x10\x00\x6b\x00', _re.S)
_BB_DEC = bytes.fromhex('70007200')   # перед LEA обробника команд J
_BB_CACHE = {}

def bb_snips(a, base=0x16DC76):
    W=lambda i:(a[i]<<8)|a[i+1]
    i=base; sn={}; cur=[]; st=i
    while i+6<=len(a):
        w=W(i)
        if w==0x32D8: cur.append('L'); i+=2
        elif w==0x32C0: cur.append('Z'); i+=2
        elif w==0x4E93: cur.append('J'); i+=2
        elif w==0x32E9 and W(i+2)==0xFFFC: cur.append('R'); i+=4
        elif w==0x3218 and W(i+2)==0x4EF2 and W(i+4)==0x1800:
            sn[st-base]=''.join(cur); i+=6; cur=[]; st=i
        else: break
    return sn, i
def bb_decode(a, o, sn, maxw=0x4000):
    W=lambda i:(a[i]<<8)|a[i+1]
    out=[]; p=o
    try:
        while True:
            d=W(p); p+=2
            ops=sn.get(d)
            if ops is None: return None
            for c in ops:
                if c=='L': out.append(W(p)); p+=2
                elif c=='Z': out.append(0)
                elif c=='R':
                    if len(out)<2: return None
                    out.append(out[-2])
                else:
                    w=W(p); p+=2
                    if w==0: return out, p-o
                    lo=w&0xff; hi=w>>8
                    s=len(out)-lo
                    if hi and (s<0 or lo==0): return None
                    for k in range(hi): out.append(out[s+k])
            if len(out)>maxw: return None
    except IndexError: return None

def bb_encode(words, sn):
    n=len(words)
    # trie
    kids=[{}]; term={}
    for off,s in sorted(sn.items()):
        nd=0
        for k,c in enumerate(s):
            if c not in kids[nd]:
                kids.append({}); kids[nd][c]=len(kids)-1
            nd=kids[nd][c]
        term.setdefault(nd,off)
    depth=[0]*len(kids)
    order=[0]
    for nd in order:
        for c,ch in kids[nd].items(): depth[ch]=depth[nd]+1; order.append(ch)
    # будь-який сніпет із цим префіксом (для останнього)
    anyoff={}
    for nd in reversed(order):
        if nd in term: anyoff[nd]=term[nd]
        else:
            for ch in kids[nd].values():
                if ch in anyoff: anyoff[nd]=anyoff[ch]; break
    M=[0]*(n+1); LO=[0]*(n+1)
    for i in range(n):
        best=0;bl=0
        for lo in range(1,min(255,i)+1):
            L=0
            while i+L<n and L<255 and words[i+L]==words[i-lo+L]: L+=1
            if L>best: best=L;bl=lo
        M[i]=best;LO[i]=bl
    INF=1<<30
    cost=[dict() for _ in range(n+1)]; par={}
    cost[0][0]=0
    fin=(INF,None)
    byd=sorted(range(len(kids)),key=lambda x:depth[x])
    for i in range(n+1):
        for _pass in range(2):
            for nd in sorted(cost[i],key=lambda x:depth[x]):
                c0=cost[i][nd]
                base=c0+(2 if nd==0 else 0)
                for op,ch in kids[nd].items():
                    nxt=0 if ch in term and depth[ch]==6 else ch
                    if op=='J':
                        if i==n:
                            if base+2<fin[0]: fin=(base+2,(i,nd))
                            continue
                        for h in range(0,M[i]+1):
                            j=i+h; v=base+2
                            if v<cost[j].get(nxt,INF): cost[j][nxt]=v; par[(j,nxt)]=(i,nd,op,(h<<8)|LO[i] if h else 1)
                        continue
                    if i>=n: continue
                    w=words[i]
                    if op=='L': v=base+2
                    elif op=='Z':
                        if w: continue
                        v=base
                    else:
                        if i<2 or words[i-2]!=w: continue
                        v=base
                    if v<cost[i+1].get(nxt,INF): cost[i+1][nxt]=v; par[(i+1,nxt)]=(i,nd,op,w)
    if fin[1] is None: raise ValueError('Не вдалося розібрати кадр шматками розпаковувача.')
    # відновлення
    st=fin[1]; seq=[('J',0)]
    while st!=(0,0):
        i,nd,op,arg=par[st]; seq.append((op,arg)); st=(i,nd)
    seq.reverse()
    # розбити на сніпети по 6 операцій
    out=[]; k=0
    while k<len(seq):
        grp=seq[k:k+6]; k+=6
        s=''.join(o for o,_ in grp)
        nd=0
        for c in s: nd=kids[nd][c]
        off=term[nd] if len(s)==6 else anyoff[nd]
        out.append(off)
        for o,arg in grp:
            if o=='L': out.append(arg)
            elif o=='J': out.append(arg)
    return struct.pack('>%dH'%len(out),*out)


def _bb_info(rom):
    r = bytes(rom[:min(len(rom), 0x400000)])
    m1 = _BB_SN.search(r)
    m2 = _BB_TAB.search(r)
    if not m1 or not m2:
        return None
    snb = int.from_bytes(m1.group(1), 'big')
    tab = int.from_bytes(m2.group(1), 'big')
    m3 = _re.compile(rb'\xd2\xbc(....)', _re.S).search(r, m2.end(), m2.end() + 0x80)
    if not m3 or snb >= len(r) or tab >= len(r):
        return None
    base = int.from_bytes(m3.group(1), 'big')
    key = (snb, bytes(r[snb:snb + 64]))
    sn = _BB_CACHE.get(key)
    if sn is None:
        sn = bb_snips(r, snb)[0]
        if len(sn) < 64:
            return None
        _BB_CACHE.clear()
        _BB_CACHE[key] = sn
    return snb, tab, base, sn


def bb_scan(rom):
    info = _bb_info(rom)
    if not info:
        return []
    snb, tab, base, sn = info
    r = bytes(rom)
    n = len(r)
    refs = {}
    got = {}
    k = 0
    while tab + 4 * k + 4 <= n:
        v = int.from_bytes(r[tab + 4 * k:tab + 4 * k + 4], 'big', signed=True)
        if v < 0:
            if (-v) & 0x1FF or -v > 0x400000:
                break
        else:
            p = base + v
            if p & 1 or p >= n:
                break
            if p not in got:
                got[p] = bb_decode(r, p, sn)
            if not got[p] or len(got[p][0]) != 256:
                break
            refs.setdefault(p, []).append(tab + 4 * k)
        k += 1
    res = []
    end = 0
    for p in sorted(refs):
        if p < end:
            continue
        x = got[p]
        res.append([p, 512, x[1], 'bbsp', {'refs': tuple(refs[p]), 'base': base, 'sn': sn}])
        end = p + x[1]
    return res


def bb_unpack(rom, e):
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else None
    sn = m['sn'] if m else (_bb_info(rom) or (0, 0, 0, None))[3]
    if not sn:
        return None
    x = bb_decode(rom, e[0], sn)
    if not x:
        return None
    return struct.pack('>%dH' % len(x[0]), *x[0]), x[1]


def bb_pack(data, meta):
    if not isinstance(meta, dict) or 'sn' not in meta:
        raise ValueError('Немає таблиці розпаковувача: відкрийте ROM заново.')
    d = bytes(data)
    if len(d) != 512:
        raise ValueError('Кадр спрайта має бути рівно 512 байтів (16 тайлів).')
    words = list(struct.unpack('>256H', d))
    b = bb_encode(words, meta['sn'])
    x = bb_decode(b, 0, meta['sn'])
    if not x or x[0] != words or x[1] != len(b):
        raise ValueError('Не вдалося стиснути кадр.')
    return b


class BBFmt(MDGameFmt):
    """Кадр за таблицею зсувів — можна переносити (не нижче початку області кадрів)."""

    def pointers(self, app, e):
        return list(e[4]['refs'])

    def _bad(self, e, tgt):
        if tgt & 1:
            return 'Кадр має починатися з парної адреси.'
        if tgt < e[4]['base']:
            return 'Зсув кадру рахується від $%X: блок не може лежати нижче цієї адреси.' % e[4]['base']
        return None

    def target_problem(self, dlg, tgt):
        m = self._bad(dlg.entry, tgt)
        return (m, True) if m else None

    def go_check(self, dlg, tgt, blob):
        m = self._bad(dlg.entry, tgt)
        return ('Неправильна адреса', m) if m else None

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, target - entry[4]['base'])
                k += 1
        return k

    def reprobe(self, app, e):
        x = bb_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = bb_unpack(app.rom, [target] + list(entry[1:]))
        return [[target, len(x[0]), x[1], entry[3], entry[4]]] if x else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and _bb_info(rom) is not None


def scan_tables(rom, platform):
    return bb_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return bb_unpack(rom, e)


def pack(data, kind, meta):
    return bb_pack(data, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'bbsp': BBFmt}
