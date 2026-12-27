# -*- coding: utf-8 -*-
"""Плагін Rozpack. Game Arts / Media Rings: Хаффман поверх LZ77 BIOS (Lunar Legend, GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Game Arts (Lunar Legend, GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'gahl': 'Game Arts: Хаффман BIOS поверх LZ77 BIOS'}


# =====================================================================
#  Графіка Lunar Legend: потік Хаффмана BIOS (SWI 13h), що розпаковується в буфер EWRAM,
#  а з нього — LZ77 BIOS (SWI 12h, просто у VRAM). На ресурси вказують таблиці
#  32-бітових вказівників. Rozpack показує кінцеві дані; пакує LZ77 (безпечним для VRAM,
#  оптимальним розбором), потім Хаффманом із тією ж розрядністю, що в оригіналі.
# =====================================================================
_GA_CODES = (b'ALNE', b'ALNP', b'ALNJ', b'ALNF', b'ALND')
_BUF = 0x20000          # буфер гри для проміжного потоку LZ77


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


def _lz_opt(d, mind=2, depth=4096):
    """Оптимальний LZ77 BIOS, безпечний для VRAM (відстань ≥ 2), без вирівнювання в кінці."""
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


def ga_chain(rom, off):
    """(дані, довжина у ROM) або None."""
    if off + 8 > len(rom) or rom[off] not in (0x24, 0x28):
        return None
    h = _huff(rom, off, _BUF)
    if not h or h[0][:1] != b'\x10':
        return None
    p = probe(h[0], 0)
    if not p or not p[1] <= len(h[0]) <= p[1] + 4:
        return None
    return decompress(h[0], 0), h[1]


def ga_pack(data, bits):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані')
    z = _lz_opt(d, mind=2)
    z += bytes(-len(z) % 4)
    if len(z) > _BUF:
        raise ValueError('Проміжний потік LZ77 (%d байтів) не вміститься в буфер гри' % len(z))
    out = huff_compress(z, bits)
    return out + bytes(-len(out) % 4)


def ga_scan(rom):
    r = bytes(rom)
    if bytes(r[0xAC:0xB0]) not in _GA_CODES:
        return []
    L = len(r)
    refs = {}
    for i, w in enumerate(struct.unpack('<%dI' % (L >> 2), r[:L & ~3])):
        if 0x08000000 <= w < 0x08000000 + L and not w & 3 and r[w - 0x08000000] in (0x24, 0x28):
            refs.setdefault(w - 0x08000000, []).append(4 * i)
    out = []
    for o in sorted(refs):
        x = ga_chain(r, o)
        if x:
            out.append([o, len(x[0]), min((x[1] + 3) & ~3, L - o), 'gahl', {'bits': r[o] & 15, 'refs': refs[o]}])
    return out


class GAFmt(Fmt):
    """Перенесення — з переписуванням 32-бітових вказівників."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return ga_pack(data, (e[4] or {}).get('bits', 8))

    def rom_limit(self, dlg):
        r = dlg.app.rom
        if len(r) <= 0x1000000 and bytes(r).find(b'EEPROM_V') >= 0:
            return 0x1000000, '16 МБ (вище — адреси збережень EEPROM)'
        return None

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
        p = struct.unpack_from('<I', app.rom, m['refs'][0])[0] - 0x08000000
        x = ga_chain(bytes(app.rom), p)
        return [p, len(x[0]), (x[1] + 3) & ~3, 'gahl', dict(m)] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = ga_chain(bytes(app.rom), target)
        return [[target, len(x[0]), (x[1] + 3) & ~3, 'gahl', dict(entry[4] or {})]] if x else []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _GA_CODES


def scan_tables(rom, platform):
    return ga_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return ga_chain(bytes(rom), e[0])


def pack(data, kind, meta):
    return ga_pack(data, (meta or {}).get('bits', 8))


def probe_block(rom, off, kind, max_size, strict):
    x = ga_chain(bytes(rom), off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'gahl': GAFmt}
