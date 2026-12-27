# -*- coding: utf-8 -*-
"""Плагін Rozpack. Conspiracy Entertainment: шари BIOS-стиснень (Gadget Racers, GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Conspiracy Entertainment (Gadget Racers, GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'cech': 'Conspiracy: шари BIOS-стиснень (Хаффман → LZ77 / RLE) із заголовком даних'}


# =====================================================================
#  Ресурс — потік BIOS (старша тетрада першого байта: 1 — LZ77, 2 — Хаффман, 3 — RLE).
#  Функція гри розпаковує його, а якщо результат знову починається із заголовка BIOS —
#  розпаковує ще раз, і так доти, доки не дійде до заголовка з тетрадою 0:
#  [x0][розмір разом із заголовком, 24 біти][дані]. Зазвичай це Хаффман поверх LZ77 або
#  просто RLE. Rozpack показує кінцеві дані, а пакує тими самими шарами у зворотному
#  порядку. На ресурси вказують звичайні 32-бітові вказівники — їх переписуємо при
#  перенесенні.
# =====================================================================
_CE_SIG = bytes.fromhex('70b5031c0d1c161c19680806000f002814d1080a041f0433002e02d0')
_HDRS = (0x10, 0x24, 0x28, 0x30)


def _huff(rom, off, max_size=0x40000):
    """Хаффман BIOS (як huff_decompress ядра), але побайтовими переходами — швидше."""
    n=len(rom)
    if off+6>n or rom[off] not in (0x24,0x28): return None
    bits=rom[off]&15
    size=rom[off+1]|rom[off+2]<<8|rom[off+3]<<16
    hl=4
    if size==0:
        return None
    if size>max_size: return None
    tree=off+hl; tsize=(rom[tree]+1)*2; tend=tree+tsize; root=tree+1
    if tend>n: return None
    # build transition table per (node, byte)
    cache={}
    def walk(node, byte):
        syms=[]
        for bit in range(7,-1,-1):
            v=rom[node]
            child=(node&~1)+(v&0x3F)*2+2
            if child+1>=tend: return None
            if (byte>>bit)&1: node,leaf=child+1,v&0x40
            else: node,leaf=child,v&0x80
            if leaf:
                sym=rom[node]
                if bits==4 and sym>15: return None
                syms.append(sym); node=root
        return node, syms
    nsym=size*8//bits
    out=[]; node=root; pos=tend; cnt=0
    while cnt<nsym:
        if pos+4>n: return None
        w=rom[pos:pos+4]; pos+=4
        for byte in (w[3],w[2],w[1],w[0]):
            k=(node,byte)
            t=cache.get(k)
            if t is None:
                t=walk(node,byte)
                if t is None: return None
                cache[k]=t
            node,syms=t
            out.extend(syms); cnt+=len(syms)
    out=out[:nsym]
    if bits==8: data=bytes(out)
    else:
        data=bytes((out[i]|out[i+1]<<4) for i in range(0,len(out)-1,2))
    return data[:size], pos-off


def _layer(buf, off):
    t = buf[off] >> 4
    if t == 1:
        p = probe(buf, off)
        return (decompress(buf, off), p[1]) if p else None
    if t == 2:
        return _huff(buf, off)
    if t == 3:
        return rle_decompress(buf, off, strict=True)
    return None


def ce_chain(rom, off):
    """(дані, довжина у ROM, шари) або None."""
    seq = []
    clen = None
    cur, o = rom, off
    for _ in range(5):
        h = cur[o]
        if h >> 4 == 0:
            n = cur[o + 1] | cur[o + 2] << 8 | cur[o + 3] << 16
            if seq and 4 <= n <= len(cur) - o < n + 4:
                return bytes(cur[o + 4:o + n]), clen, seq + [h]
            return None
        if h not in _HDRS:
            return None
        try:
            x = _layer(cur, o)
        except (IndexError, ValueError):
            return None
        if not x or not x[0]:
            return None
        if clen is None:
            clen = x[1]
        seq.append(h)
        cur, o = x[0], 0
    return None


def _lz_opt(d, mind=2, depth=4096):
    """Оптимальний LZ77 BIOS (mind — найменша відстань)."""
    n=len(d);head={};prev=[-1]*n;M=[None]*n
    for i in range(n):
        if i+3<=n:
            k=d[i:i+3];j=head.get(k,-1);bl=2;cnt=0;lim=min(18,n-i);lst=[]
            while j>=0 and i-j<=4096 and cnt<depth:
                if i-j>=mind and bl<lim and d[j+bl]==d[i+bl]:
                    l=3
                    while l<lim and d[j+l]==d[i+l]: l+=1
                    if l>bl:
                        bl=l;lst.append((l,i-j))
                        if l==lim: break
                j=prev[j];cnt+=1
            M[i]=lst;prev[i]=head.get(k,-1);head[k]=i
    cost=[0]*(n+1);ch=[None]*n
    for i in range(n-1,-1,-1):
        best=9+cost[i+1];b=None;lo=3
        for L,dd in (M[i] or ()):
            for l in range(lo,L+1):
                v=17+cost[i+l]
                if v<best: best,b=v,(l,dd)
            lo=L+1
        cost[i]=best;ch[i]=b
    out=bytearray((0x10,n&255,n>>8&255,n>>16&255));i=0
    while i<n:
        fp=len(out);out.append(0);f=0
        for k in range(8):
            if i>=n: break
            c=ch[i]
            if c is None: out.append(d[i]);i+=1
            else:
                l,dd=c;x=dd-1;f|=0x80>>k;out.append(((l-3)<<4)|(x>>8));out.append(x&255);i+=l
        out[fp]=f
    return bytes(out)


def ce_pack(data, layers):
    n = len(data) + 4
    if n >= 1 << 24:
        raise ValueError('Завеликі дані')
    d = bytes((layers[-1] & 0x0F, n & 255, n >> 8 & 255, n >> 16)) + bytes(data)
    for h in reversed(layers[:-1]):
        if h == 0x30:
            d = rle_compress(d)
        elif h == 0x10:
            d = _lz_opt(d, mind=1)
        else:
            d = huff_compress(d, h & 15)
        while len(d) & 3:
            d += b'\0'
    return d


def ce_scan(rom):
    r = bytes(rom)
    if r.find(_CE_SIG) < 0:
        return []
    L = len(r)
    refs = {}
    for i, w in enumerate(struct.unpack('<%dI' % (L >> 2), r[:L & ~3])):
        if 0x08000000 <= w < 0x08000000 + L and not w & 3 and r[w - 0x08000000] in _HDRS:
            refs.setdefault(w - 0x08000000, []).append(4 * i)
    out = []
    for o in sorted(refs):
        x = ce_chain(r, o)
        if x:
            # ресурси вирівняні на 4, тож хвіст до наступної межі слова — теж місце цього блоку
            out.append([o, len(x[0]), min((x[1] + 3) & ~3, L - o), 'cech', {'layers': x[2], 'refs': refs[o]}])
    return out


class CEFmt(Fmt):
    """Ресурс Conspiracy: перенесення — з переписуванням 32-бітових вказівників."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return ce_pack(data, (e[4] or {})['layers'])

    def target_problem(self, dlg, tgt):
        if tgt & 3:
            return ('BIOS читає ці дані словами: адреса має бути кратна 4.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Невдала адреса', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for q in (entry[4] or {}).get('refs', ()):
            if q in ptrs:
                struct.pack_into('<I', app.rom, q, 0x08000000 + target)
                n += 1
        return n

    def reprobe(self, app, e):
        m = e[4] or {}
        q = m['refs'][0]
        p = struct.unpack_from('<I', app.rom, q)[0] - 0x08000000
        x = ce_chain(bytes(app.rom), p)
        return [p, len(x[0]), (x[1] + 3) & ~3, 'cech', dict(m, layers=x[2])] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ce_chain(bytes(app.rom), target)
        return [[target, len(x[0]), (x[1] + 3) & ~3, 'cech', dict(entry[4] or {}, layers=x[2])]] if x else []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_CE_SIG) >= 0


def scan_tables(rom, platform):
    return ce_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    x = ce_chain(bytes(rom), e[0])
    return (x[0], x[1]) if x else None


def pack(data, kind, meta):
    return ce_pack(data, (meta or {})['layers'])


def probe_block(rom, off, kind, max_size, strict):
    x = ce_chain(bytes(rom), off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'cech': CEFmt}
