# -*- coding: utf-8 -*-
"""Плагін Rozpack. Core Design: RNC ProPack (метод 2) без заголовка — Tomb Raider (Game Boy Color).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Core Design (Tomb Raider, GBC)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'crnc': 'RNC ProPack 2 без заголовка (Tomb Raider GBC)'}


# =====================================================================
#  Розпаковувач гри — RNC метод 2 (Z80-версія): потік починається з першого байта блоку (два перші
#  біти пропускаються), кінця блоку в заголовку немає — лише код кінця в самому потоці.
#  Де шукаємо:
#    таблиці записів [банк][адреса] (адресу таблиці бере код: LD BC/HL,таблиця);
#    код — LD HL,блок (банк — LD A,n перед ним або банк коду);
#    LD BC,банк / LD DE,блок — друга частина рівня (LD A,банк / LD HL,блок перед ним — і в банках коду);
#    два виклики розпаковувача поспіль: другий блок гра розпаковує з того місця, де закінчився
#    перший (HL іде далі), — такі блоки об'єднуємо в один запис із двох частин.
#  Таблиці й код Rozpack не переписує: блоки замінюються лише на місці.
#  Лічильник довжини повтору у грі 8-бітний — пакувальник не дає повторів довших за 255.
# =====================================================================
_CD_SIG = _re.compile(rb'\x0e\x04\x87\xcc..\xcb\x10\x0d\x20.\xf5\x3e\x03\x80\x87\x4f', _re.S)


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




def _ok(r, o, cache):
    if o not in cache:
        x = al_decode(r, o, skip_hdr=0, maxo=0x8000)
        cache[o] = x if x and len(x[0]) >= 64 and not len(x[0]) % 16 and (o & 0x3FFF) + x[1] <= 0x4000 else None
    return cache[o]


def cd_scan(rom):
    r = bytes(rom)
    if not _CD_SIG.search(r, 0, 0x4000):
        return []
    nb = len(r) // 0x4000
    cache = {}

    def trip(j):
        bk = r[j]
        a = r[j + 1] | r[j + 2] << 8
        return bk * 0x4000 + a - 0x4000 if 0 < bk < nb and 0x4000 <= a < 0x8000 else None

    found = {}
    tabs = set()
    for m in _re.finditer(rb'[\x01\x11\x21](..)', r, _re.S):
        a = m.group(1)[0] | m.group(1)[1] << 8
        i = m.start()
        bk = i // 0x4000
        if a < 0x4000:
            T = a
        elif a < 0x8000:
            if r[i - 3] == 0x01 and r[i - 1] == 0 and r[i] == 0x11:
                bk = r[i - 2]                      # LD BC,банк / LD DE,блок — друга частина рівня
                if not 0 < bk < nb:
                    continue
            elif r[i] == 0x21 and r[i - 2] == 0x3E and 0 < r[i - 1] < nb and r[i + 3] == 0x01 and r[i + 5] == 0:
                bk = r[i - 1]                      # LD A,банк / LD HL,блок / LD BC,банк2 — і з банку коду
            elif not bk:
                # банк — LD A,n перед RST $00/$10 або перед самим LD HL
                k = r.rfind(b'\x3e', max(0, i - 12), i)
                while k >= 0 and r[k + 2] not in (0xC7, 0xD7) and k + 2 != i:
                    k = r.rfind(b'\x3e', max(0, i - 12), k)
                if k < 0:
                    continue
                bk = r[k + 1]
                if not 0 < bk < nb:
                    continue
            T = bk * 0x4000 + a - 0x4000
        else:
            continue
        if T + 12 <= len(r) and all(trip(T + 3 * k) is not None for k in range(4)):
            tabs.add(T)
        if a >= 0x4000:
            x = _ok(r, T, cache)
            if x and len(x[0]) >= 256 and x[1] < len(x[0]):
                found[T] = 'code'
    for T in sorted(tabs):
        n = 0
        while True:
            o = trip(T + 3 * n)
            if o is None or not _ok(r, o, cache):
                break
            n += 1
        if n >= 2:
            for k in range(n):
                found.setdefault(trip(T + 3 * k), 'tab')
    # продовження: два виклики розпаковувача поспіль без нового LD HL — другий блок гра бере з того
    # місця, де закінчився перший (HL іде далі)
    ent = r.find(b'\x37\x2a\x8f\x87\x18', 0, 0x4000)
    if ent >= 0:
        call = b'\xcd' + ent.to_bytes(2, 'little')
        for m in _re.finditer(_re.escape(call), r):
            i = m.start()
            j = r.find(call, i + 3, i + 12)
            if j < 0 or b'\x21' in r[i + 3:j]:
                continue
            mm = _re.search(rb'\x21(..)(?:\x11..)?$', r[max(0, i - 6):i], _re.S)
            if not mm:
                continue
            a = mm.group(1)[0] | mm.group(1)[1] << 8
            bk = i // 0x4000
            if a >= 0x4000 and not bk:
                k = r.rfind(b'\x3e', max(0, i - 24), i)
                while k >= 0 and r[k + 2] not in (0xC7, 0xD7):
                    k = r.rfind(b'\x3e', max(0, i - 24), k)
                if k < 0:
                    continue
                bk = r[k + 1]
            o = a if a < 0x4000 else bk * 0x4000 + a - 0x4000
            if 0 < bk < nb and _ok(r, o, cache):
                found[o] = 'code'
                e = o + cache[o][1]
                if _ok(r, e, cache):
                    found[e] = 'chain'
    res = []
    end = 0
    for o in sorted(found):
        if found[o] == 'chain' or o < end:
            continue
        parts = [len(cache[o][0])]
        data_len = parts[0]
        c = cache[o][1]
        while found.get(o + c) == 'chain':
            x = cache[o + c]
            parts.append(len(x[0]))
            data_len += len(x[0])
            c += x[1]
        res.append([o, data_len, c, 'crnc', {'parts': tuple(parts), 'c0': c}])
        end = o + c
    return res


def cd_unpack(rom, e):
    meta = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
    parts = meta.get('parts') or (None,)
    out = bytearray()
    q = e[0]
    for _n in parts:
        x = al_decode(rom, q, skip_hdr=0, maxo=0x8000)
        if not x:
            return None
        out += x[0]
        q += x[1]
    return bytes(out), q - e[0]


def cd_pack(data, kind, meta):
    data = bytes(data)
    meta = meta or {}
    parts = meta.get('parts') or (len(data),)
    if len(parts) > 1 and len(data) != sum(parts):
        raise ValueError('Блок складається з %d частин (%s байтів): розмір даних має лишитися %d байтів.'
                         % (len(parts), ' + '.join(map(str, parts)), sum(parts)))
    if not data:
        raise ValueError('Порожні дані.')
    if len(parts) == 1:
        parts = (len(data),)
    chunks = []
    p = 0
    for n in parts:
        chunks.append(data[p:p + n])
        p += n
    out = b''.join(rnc2_pack2(c) for c in chunks)
    if len(out) > meta.get('c0', 1 << 30):
        out = b''.join(rnc2_pack2(c, 5000) for c in chunks)      # повільніше, але щільніше
    return out


class CDFmt(Fmt):
    """Адреси блоків — у таблицях і коді гри: лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра знаходить ці блоки через таблиці й код, які Rozpack не переписує: '
                    'блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = cd_unpack(app.rom, e)
        return [e[0], len(x[0]), x[1], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _CD_SIG.search(bytes(rom), 0, 0x4000) is not None


def scan_tables(rom, platform):
    return cd_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return cd_unpack(rom, e)


def pack(data, kind, meta):
    return cd_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'crnc': CDFmt}
