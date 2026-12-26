# -*- coding: utf-8 -*-
"""Плагін Rozpack. Webfoot Technologies: ланцюжки BIOS-стиснень (Dragon Ball Z: The Legacy of Goku, GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Webfoot (Dragon Ball Z: The Legacy of Goku, GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'wfch': 'Webfoot: ланцюжок BIOS-стиснень (Хаффман → LZ77 → RLE → дельта-фільтр)'}


# =====================================================================
#  Ресурс описують записи [вказівник на дані][байт прапорців]. Функція гри по черзі
#  викликає BIOS: біт 4 — Хаффман, біт 3 — LZ77, біт 2 — RLE, біт 1 — 16-бітний дельта-фільтр,
#  біт 0 — 8-бітний; вихід кожного кроку йде в один із двох буферів у EWRAM (по 9600h байтів)
#  і стає входом наступного. Найчастіше — Хаффман поверх LZ77 (і ще RLE). Rozpack показує
#  кінцеві дані, а пакує в зворотному порядку тими самими кроками. Записів-вказівників може
#  бути кілька; при перенесенні Rozpack переписує всі.
# =====================================================================
_WF_SIG = bytes.fromhex('f8b50d1c0024c9062e4f04d53e680124311c13df301c290707d5a1000134e4077e58e40f311c11df')
_STEPS = ((4, 'h'), (3, 'l'), (2, 'r'), (1, 'd16'), (0, 'd8'))
_BUF = 0x9600          # розмір буфера гри для кожного проміжного кроку


def _unfilt(d, w):
    if len(d) < 4 or d[0] != (0x80 | w):
        return None
    n = d[1] | d[2] << 8 | d[3] << 16
    if len(d) < 4 + n or n % w:
        return None
    out = bytearray()
    a = 0
    if w == 1:
        for i in range(n):
            a = (a + d[4 + i]) & 255
            out.append(a)
    else:
        for i in range(0, n, 2):
            a = (a + (d[4 + i] | d[5 + i] << 8)) & 0xFFFF
            out += bytes((a & 255, a >> 8))
    return bytes(out), 4 + n


def _filt(d, w):
    n = len(d)
    out = bytearray((0x80 | w, n & 255, n >> 8 & 255, n >> 16 & 255))
    a = 0
    if w == 1:
        for c in d:
            out.append((c - a) & 255)
            a = c
    else:
        for i in range(0, n, 2):
            v = d[i] | d[i + 1] << 8
            x = (v - a) & 0xFFFF
            out += bytes((x & 255, x >> 8))
            a = v
    return bytes(out)


def _layer(buf, off, fn):
    if fn == 'h':
        return huff_decompress(buf, off)
    if fn == 'l':
        p = probe(buf, off)
        return (decompress(buf, off), p[1]) if p else None
    if fn == 'r':
        return rle_decompress(buf, off, strict=True)
    return _unfilt(bytes(buf[off:off + 0x40004]), 2 if fn == 'd16' else 1)


def wf_chain(rom, p, flags, steps=None):
    """(дані, довжина у ROM) або None; steps — список для довжин проміжних кроків."""
    buf, off, clen = rom, p, None
    for bit, fn in _STEPS:
        if not flags >> bit & 1:
            continue
        try:
            x = _layer(buf, off, fn)
        except (IndexError, ValueError):
            return None
        if not x or x[0] is None:
            return None
        if clen is None:
            clen = x[1]
        buf, off = x[0], 0
        if steps is not None:
            steps.append(len(buf))
    if clen is None:
        return None
    return bytes(buf), clen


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


def wf_pack(data, flags, hbits=8):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані')
    for bit, fn in reversed(_STEPS):
        if not flags >> bit & 1:
            continue
        if (len(d) + 3) & ~3 > _BUF + 4:
            raise ValueError('Проміжні дані (%d байтів) не вмістяться в буфер гри (%d байтів)'
                             % (len(d), _BUF))
        if fn == 'd8':
            d = _filt(d, 1)
        elif fn == 'd16':
            if len(d) & 1:
                raise ValueError('16-бітний фільтр: потрібна парна довжина даних')
            d = _filt(d, 2)
        elif fn == 'r':
            d = rle_compress(d)
        elif fn == 'l':
            d = _lz_opt(d, mind=1)
        else:
            d = huff_compress(d, hbits)
    while len(d) & 3:
        d += b'\0'
    return d


def wf_scan(rom):
    r = bytes(rom)
    if r.find(_WF_SIG) < 0:
        return []
    L = len(r)
    found = {}
    for q in range(0, L - 8, 4):
        w = r[q] | r[q + 1] << 8 | r[q + 2] << 16 | r[q + 3] << 24
        if not 0x08000000 <= w < 0x08000000 + L:
            continue
        p = w - 0x08000000
        f = r[q + 4]
        if not 1 <= f < 32 or f & 3 == 3 or p & 3:
            continue
        hb = r[p]
        exp = 0x20 if f & 16 else 0x10 if f & 8 else 0x30 if f & 4 else 0x80
        if hb & 0xF0 != exp:
            continue
        if f == 16 and not huff_decompress(r, p, strict=True):
            continue            # самотній Хаффман — лише суворо перевірений
        if p in found:
            if found[p][4]['f'] == f:
                found[p][4]['refs'].append(q)
            continue
        x = wf_chain(r, p, f)
        if x:
            found[p] = [p, len(x[0]), x[1], 'wfch',
                        {'f': f, 'refs': [q], 'hb': (r[p] & 15) if f & 16 else 8}]
    return list(found.values())


def wf_unpack(rom, e):
    return wf_chain(bytes(rom), e[0], (e[4] or {}).get('f', 0))


class WFFmt(Fmt):
    """Ресурс Webfoot: перенесення — з переписуванням вказівників у записах."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('refs', ()))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        m = e[4] or {}
        return wf_pack(data, m['f'], m.get('hb', 8))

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
        x = wf_chain(bytes(app.rom), p, m['f'])
        return [p, len(x[0]), x[1], 'wfch', dict(m)] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = entry[4] or {}
        x = wf_chain(bytes(app.rom), target, m['f'])
        return [[target, len(x[0]), x[1], 'wfch', dict(m)]] if x else []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_WF_SIG) >= 0


def scan_tables(rom, platform):
    return wf_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return wf_unpack(rom, e)


def pack(data, kind, meta):
    m = meta or {}
    return wf_pack(data, m.get('f', 0), m.get('hb', 8))


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'wfch': WFFmt}
