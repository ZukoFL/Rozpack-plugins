"""Плагін Rozpack. Capcom: Gyakuten Saiban (Ace Attorney, GBA) — фони сцен шматками LZ77.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Gyakuten Saiban (GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'gslz': 'Gyakuten Saiban: шматок фону (LZ77 BIOS) за таблицею зсувів зображення'}

# =====================================================================
#  Фони сцен (суд, офіс, місця подій) і великі зображення: заголовок із 10 зсувів (32 біти) від його
#  початку — перший (0x28) веде на палітру (32 або 512 байтів), за якою йде перший шматок, решта дев'ять —
#  на наступні шматки. Шматок — LZ77 BIOS (гра розпаковує SWI 11 у WRAM). Прямих вказівників на шматки
#  немає, тож стандартний пошук їх не бачить.
#  Плагін показує шматки як 'gslz'. Для шматків 2–10 переписує зсув у заголовку, тож їх можна
#  переносити (адреса має бути після заголовка); перший шматок (одразу за палітрою) — лише на місці.
#  Ще плагін додає звичайні блоки 'lz77' з вказівником, розмір яких не кратний 32 (карти, 14 блоків).
# =====================================================================


def _probe(r, o):
    if o + 4 > len(r) or r[o] != 0x10:
        return None
    b = bios_probe(r, o, 0x40000, strict=True)
    return b if b and b[2] == 'lz77' else None


def gs_scan(rom):
    r = bytes(rom)
    n = len(r)
    blocks = {}
    p = r.find(b'\x28\x00\x00\x00')
    while p >= 0:
        if not p & 3 and p + 40 <= n:
            offs = struct.unpack_from('<10I', r, p)
            # зсуви зазвичай ростуть, але після перенесення шматка в кінець ROM — ні
            if all(0x28 < o < n - p for o in offs[1:]):
                bs = [_probe(r, p + o) for o in offs[1:]]
                if sum(1 for b in bs if b) >= 8:
                    for k, b in enumerate(bs):
                        if b:
                            blocks[p + offs[k + 1]] = (b, p, k + 1)
                    for pal in (0x20, 0x200):
                        q = p + 0x28 + pal
                        b = _probe(r, q)
                        if b and q + b[1] <= p + min(offs[1:]):
                            blocks[q] = (b, p, None)
        p = r.find(b'\x28\x00\x00\x00', p + 1)
    out = []
    last = -1
    for q in sorted(blocks):
        b, h, k = blocks[q]
        if q < last:
            continue
        last = q + b[1]
        cl = b[1]
        e = (cl + 3) & ~3
        if q + e <= n and not any(r[q + cl:q + e]):
            cl = e
        out.append([q, b[0], cl, 'gslz', {'n': b[0], 'h': h, 'k': k}])
    # звичайні блоки з вказівником, розмір не кратний 32
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    for t in sorted({w - 0x08000000 for w in a if 0x08000000 <= w < 0x08000000 + n and not w & 3}):
        if t in blocks or r[t] != 0x10:
            continue
        sz = r[t + 1] | r[t + 2] << 8 | r[t + 3] << 16
        if sz % 32 and sz >= 16:
            b = _probe(r, t)
            if b:
                out.append([t, b[0], b[1], 'lz77', None])
    return out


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


class GSFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return (dlg.entry[4] or {}).get('k') is None

    def in_place_why(self, dlg):
        return 'перший шматок лежить одразу за палітрою зображення, зсуву на нього немає'

    def pointers(self, app, e):
        m = e[4] or {}
        return [m['h'] + 4 * m['k']] if m.get('k') else []

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt != dlg.entry[0] and m.get('k') and tgt <= m['h']:
            return ('Шматок задано зсувом від заголовка зображення: оберіть адресу після 0x%X.' % m['h'], True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Не можна вставити', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        if not m.get('k') or target <= m['h']:
            return 0
        struct.pack_into('<I', app.rom, m['h'] + 4 * m['k'], target - m['h'])
        return 1


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xA0:0xA8]) == b'GYAKUTEN'


def scan_tables(rom, platform):
    return gs_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    b = bios_probe(bytes(rom[e[0]:e[0] + 0x40010]), 0, 0x40000, strict=False)
    if not b or b[2] != 'lz77':
        return None
    d = decompress(rom, e[0])
    if isinstance(d, tuple):
        d = d[0]
    return bytes(d[:b[0]]), max(b[1], e[2] if len(e) > 2 and e[2] else 0)


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір має бути рівно %d байтів.' % n)
    return _lz_opt(data, 1)          # гра розпаковує у WRAM: повтори з відстані 1 дозволені


def probe_block(rom, off, kind, max_size, strict):
    b = bios_probe(bytes(rom[off:off + 0x40010]), 0, 0x40000, strict=False)
    return (b[0], b[1]) if b and b[2] == 'lz77' else None


BEHAVIORS = {'gslz': GSFmt}
