# -*- coding: utf-8 -*-
"""Плагін Rozpack. Treasure: Treasure LZ і Treasure Tiles (Gunstar Heroes та ін., Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Treasure'
PLATFORMS = ('md',)
ORDER = 55
FORMATS = {'tlz': 'Treasure LZ', 'tbit': 'Treasure Tiles'}


# =====================================================================
#  Mega Drive, Treasure (Gunstar Heroes та ін.): два власні формати.
#  Treasure LZ — u16 довжина стиснених даних, далі команди: 1lllllDD dd — копія (l+2) байт з
#  відстані DDdd+1 (до 1024); 001n — байт ×(n+2); 010n — пара ×(n+2); 011n v — (v, байт)×(n+2);
#  000n — n+1 байт як є.
#  Treasure Tiles — байт (тайлів-1), далі бітовий потік (старший біт першим) по пікселях:
#  5 біт (колір, прапорець позначок), позначки «цей колір знову з позиції +6..+10»,
#  довжина повтору кодом Еліаса-гамма. Звірено з розпаковувачем гри піксель у піксель.
# =====================================================================
_TLZ_SIG = _re.compile(rb'\x1a\x19\x6b\x00..\x08\x05\x00\x05\x66\x00', _re.S)

_TBIT_SIG = _re.compile(rb'\x02\x47\x00\x1f\xe2\x4f\x65\x00', _re.S)

def tlz_decompress(r, off, max_out=0x20000):
    """Treasure LZ: u16 BE compressed length, then tokens until src+2+len."""
    n=len(r)
    if off+2>n: return None
    L=(r[off]<<8)|r[off+1]
    p=off+2; end=p+L
    if end>n or L==0: return None
    out=bytearray()
    try:
        while p<end:
            b=r[p]; p+=1
            if b&0x80:
                ln=((b>>2)&0x1F)+2
                d=(((b<<8)|r[p])&0x3FF)+1; p+=1
                st=len(out)-d
                if st<0: return None
                for k in range(ln): out.append(out[st+k])
            elif b&0x60==0x20:
                c=(b&0x1F)+2; v=r[p]; p+=1; out+=bytes((v,))*c
            elif b&0x60==0x40:
                c=(b&0x1F)+2; v=r[p:p+2]; p+=2; out+=bytes(v)*c
            elif b&0x60==0x60:
                c=(b&0x1F)+2; v=r[p]; p+=1
                for k in range(c): out.append(v); out.append(r[p]); p+=1
            else:
                c=(b&0x1F)+1; out+=r[p:p+c]; p+=c
            if len(out)>max_out: return None
    except IndexError:
        return None
    if p!=end: return None
    return bytes(out), L+2

class _TreBR:
    def __init__(s,r,p): s.r=r; s.p=p; s.bit=0
    def get(s,k):
        v=0
        for _ in range(k):
            byte=s.r[s.p]
            v=(v<<1)|((byte>>(7-s.bit))&1)
            s.bit+=1
            if s.bit==8: s.bit=0; s.p+=1
        return v

def tbit_decompress(r, off, max_tiles=0x100):
    """Treasure tile codec: byte N-1 tiles; MSB-first bitstream from off+1."""
    if off>=len(r): return None
    nt=r[off]+1
    br=_TreBR(r,off+1)
    buf=[0]*256      # $B400.. words (with room for overshoot / marks)
    out=bytearray()
    try:
        for t in range(nt):
            pos=0
            while pos<64:
                v=br.get(5); color=v>>1
                buf[pos]=color; pos+=1
                d5=color|0x8000; d4=color
                if v&1:
                    d6=0
                    while True:
                        x=br.get(2)
                        if x:
                            d6+=x+6
                        else:
                            if br.get(1)==0: break
                            d6 += 10 if br.get(1) else 6
                        q=pos-1+d6
                        if q<len(buf): buf[q]=d5
                        else: return None
                k=0
                while True:
                    k+=1
                    if br.get(1)==0: break
                    if k>16: return None
                val=br.get(k)
                run=(1<<k)+val-2
                for _ in range(run):
                    if pos>=len(buf): return None
                    w=buf[pos]
                    if w&0x8000: d4=w&0xFF
                    buf[pos]=d4; pos+=1
            if pos>64: return None
            for i in range(0,64,2):
                out.append(((buf[i]&15)<<4)|(buf[i+1]&15))
    except IndexError:
        return None
    clen=(br.p-off)+(1 if br.bit else 0)
    return bytes(out), clen

def _tlz_body(src):
    src=bytes(src); n=len(src); rfind=src.rfind
    INF=1<<60
    # longest backref (len<=33, dist<=1024)
    ml=[0]*n; md=[0]*n; prev=0
    for i in range(1,n):
        m=min(33,n-i)
        if m<2: break
        lo=max(0,i-1024); ln=max(2,prev-1)
        if ln>m: ln=m
        j=rfind(src[i:i+ln],lo,i-1+ln)
        if j<0 and ln>2:
            ln=2; j=rfind(src[i:i+ln],lo,i-1+ln)
        bj=-1
        while j>=0:
            bj=j
            if ln>=m: ln+=1; break
            ln+=1; j=rfind(src[i:i+ln],lo,i-1+ln)
        if bj>=0: ml[i]=ln-1; md[i]=i-bj; prev=ln-1
        else: prev=0
    rb=[1]*n; wf=[0]*n; il=[0]*n
    for i in range(n-2,-1,-1):
        if src[i+1]==src[i]: rb[i]=rb[i+1]+1
    for i in range(n):
        # word fill: number of whole repeated pairs
        c=0
        while i+2*c+1<n and c<33 and src[i+2*c]==src[i] and src[i+2*c+1]==src[i+1]: c+=1
        wf[i]=c
        c=0
        while i+2*c+1<n and c<33 and src[i+2*c]==src[i]: c+=1
        il[i]=c
    f=[INF]*(n+1); g=[INF]*(n+1); fch=[None]*(n+1); gch=[None]*(n+1)
    f[n]=g[n]=0
    for i in range(n-1,-1,-1):
        best=(INF,None)
        for l in range(2,ml[i]+1):
            v=2+f[i+l]
            if v<best[0]: best=(v,('R',l))
        for c in range(2,min(33,rb[i])+1):
            v=2+f[i+c]
            if v<best[0]: best=(v,('F',c))
        for c in range(2,wf[i]+1):
            v=3+f[i+2*c]
            if v<best[0]: best=(v,('W',c))
        for c in range(2,il[i]+1):
            v=2+c+f[i+2*c]
            if v<best[0]: best=(v,('I',c))
        g[i],gch[i]=best
        fb=best
        for c in range(1,min(32,n-i)+1):
            v=1+c+(g[i+c] if c<32 else f[i+c])
            if v<fb[0]: fb=(v,('L',c))
        f[i],fch[i]=fb
    out=bytearray(); i=0; need_g=False
    while i<n:
        t,c=(gch[i] if need_g else fch[i]); need_g=False
        if t=='L': out.append(c-1); out+=src[i:i+c]; i+=c; need_g = c<32 and i<n
        elif t=='F': out+=bytes((0x20|(c-2),src[i])); i+=c
        elif t=='W': out+=bytes((0x40|(c-2),src[i],src[i+1])); i+=2*c
        elif t=='I':
            out+=bytes((0x60|(c-2),src[i]))
            for k in range(c): out.append(src[i+2*k+1])
            i+=2*c
        else:
            d=md[i]-1; out+=bytes((0x80|((c-2)<<2)|(d>>8), d&255)); i+=c
    return bytes(out)


# Alien Soldier розпаковує у відеопам'ять шматками по 1 КБ через буфер: команда не може перетинати
# межу шматка, а повтор — сягати в попередній шматок. Такий потік однаково читають усі розпаковувачі.
_TLZ_CHUNK_SIG = _re.compile(rb'\x38\x0a\x06\x44\x04\x00\x61\x00..\xb3\xcc', _re.S)
_TLZ_CHUNK = [False]


def tlz_compress(src, chunk=None):
    src = bytes(src)
    if chunk is None:
        chunk = _TLZ_CHUNK[0]
    if chunk:
        out = b''.join(_tlz_body(src[i:i + 1024]) for i in range(0, len(src), 1024))
    else:
        out = _tlz_body(src)
    if len(out) > 0xFFFF:
        raise ValueError('Treasure LZ: стиснені дані довші за 65 535 байт.')
    return bytes(((len(out) >> 8), len(out) & 255)) + out

class _TreBW:
    def __init__(s): s.out=bytearray(); s.acc=0; s.n=0
    def put(s,v,k):
        for i in range(k-1,-1,-1):
            s.acc=(s.acc<<1)|((v>>i)&1); s.n+=1
            if s.n==8: s.out.append(s.acc); s.acc=0; s.n=0
    def done(s):
        if s.n: s.out.append(s.acc<<(8-s.n)); s.acc=0; s.n=0
        return bytes(s.out)

def _tre_gamma(bw, run):
    x=run+2; k=x.bit_length()-1
    bw.put((1<<(k-1))-1 if k>1 else 0, k-1); bw.put(0,1)   # k-1 одиниць, потім 0
    bw.put(x-(1<<k), k)

def _tre_mark_bits(d):
    return 2 if 7 <= d <= 9 else 4

def _tre_plan_chain(px, pos, c, marks, mode):
    """Список позначок для токена кольору c на pos. mode 0 — без позначок, 1 — лише початки відрізків,
    2 — з «проміжними» позначками на пікселях того ж кольору."""
    if mode == 0:
        return []
    starts = [q for q in range(pos + 2, 64) if px[q] == c and px[q - 1] != c and q not in marks]
    chain = []
    last = pos
    for s in starts:
        if s - last < 6:
            continue
        if mode == 2:
            # проміжні стрибки по пікселях кольору c, поки ціль далі ніж на 10
            ok = True
            while s - last > 10:
                cand = [h for h in range(last + 6, min(last + 10, s - 6) + 1) if px[h] == c and h not in marks]
                if not cand:
                    ok = False
                    break
                h = cand[-1]
                chain.append(h)
                last = h
            if not ok:
                break
        elif s - last > 10:
            break
        chain.append(s)
        last = s
    return chain

def _tre_gamma_bits(run):
    k = (run + 2).bit_length() - 1
    return 2 * k

def _tre_chain_bits(chain, pos):
    b = 0; last = pos
    for q in chain:
        b += _tre_mark_bits(q - last); last = q
    return b + 3 if chain else 0

def _tre_step(px, pos, marks, chain):
    """Виконує один токен; повертає (нова позиція, біти)."""
    c = px[pos]
    bits = 5 + _tre_chain_bits(chain, pos)
    for q in chain: marks[q] = c
    pos += 1; cur = c; run = 0
    while pos < 64:
        if pos in marks:
            if px[pos] != marks[pos]: break
            cur = marks[pos]
        elif px[pos] != cur: break
        run += 1; pos += 1
    return pos, bits + _tre_gamma_bits(run)

def _tre_options(px, pos, marks):
    c = px[pos]
    opts = [[]]
    for mode in (1, 2):
        ch = _tre_plan_chain(px, pos, c, marks, mode)
        for k in range(1, len(ch) + 1):
            if ch[:k] not in opts: opts.append(ch[:k])
    return opts

def _tre_finish(px, pos, marks, mode=1):
    bits = 0
    while pos < 64:
        ch = _tre_plan_chain(px, pos, px[pos], marks, mode)
        pos, b = _tre_step(px, pos, marks, ch); bits += b
    return bits

def _tre_encode_tile(px):
    """Жадібний пошук із переглядом уперед: для кожного токена — найкращий набір позначок."""
    seq = []; marks = {}; pos = 0
    while pos < 64:
        best = None
        for ch in _tre_options(px, pos, marks):
            for mode in (0, 1, 2):
                m2 = dict(marks)
                p2, b = _tre_step(px, pos, m2, ch)
                tot = b + _tre_finish(px, p2, m2, mode)
                if best is None or tot < best[0]: best = (tot, ch)
        ch = best[1]
        seq.append((pos, ch))
        pos, _ = _tre_step(px, pos, marks, ch)
    return seq

def _tre_emit_tile(px, seq, bw):
    marks = {}
    for pos0, ch in seq:
        c = px[pos0]
        bw.put((c << 1) | (1 if ch else 0), 5)
        if ch:
            last = pos0
            for q in ch:
                d = q - last
                if 7 <= d <= 9: bw.put(d - 6, 2)
                elif d == 6: bw.put(0, 2); bw.put(1, 1); bw.put(0, 1)
                else: bw.put(0, 2); bw.put(1, 1); bw.put(1, 1)
                marks[q] = c; last = q
            bw.put(0, 2); bw.put(0, 1)
        pos = pos0 + 1; cur = c; run = 0
        while pos < 64:
            if pos in marks:
                if px[pos] != marks[pos]: break
                cur = marks[pos]
            elif px[pos] != cur: break
            run += 1; pos += 1
        _tre_gamma(bw, run)

def tbit_compress(src):
    data = bytes(src)
    if len(data) % 32: data += bytes(32 - len(data) % 32)
    nt = len(data) // 32
    if nt == 0 or nt > 256: raise ValueError('Treasure Tiles: від 1 до 256 тайлів у блоці.')
    bw = _TreBW(); bw.put(nt - 1, 8)
    for t in range(nt):
        px = []
        for b in data[t * 32:(t + 1) * 32]: px += [b >> 4, b & 15]
        _tre_emit_tile(px, _tre_encode_tile(px), bw)
    return bw.done()

def tlz_probe(rom, off, max_size=0x10000):
    """Сувора перевірка для скану: справжній пакувальник не ставить поспіль короткі серії літералів."""
    if off & 1:
        return None
    r = tlz_decompress(rom, off, max_size)
    if not r:
        return None
    L = r[1] - 2
    p = off + 2
    end = p + L
    prev_short_lit = False
    ll = 0
    while p < end:
        b = rom[p]
        p += 1
        if b & 0x80:
            p += 1
            prev_short_lit = False
        elif b & 0x60 == 0x20:
            p += 1
            prev_short_lit = False
        elif b & 0x60 == 0x40:
            p += 2
            prev_short_lit = False
        elif b & 0x60 == 0x60:
            p += 1 + (b & 0x1F) + 2
            prev_short_lit = False
        else:
            if prev_short_lit:
                ll += 1
            p += (b & 0x1F) + 1
            prev_short_lit = (b & 0x1F) + 1 < 32
    if ll > 1:
        return None
    return len(r[0]), r[1]

def tbit_probe(rom, off, max_size=0x10000):
    """Сувора перевірка Treasure Tiles: позначки лише в межах тайла, без «зайвих» токенів того ж кольору,
    невикористані біти останнього байта — нулі."""
    if off & 1 or off >= len(rom):
        return None
    nt = rom[off] + 1
    if nt * 32 > max_size:
        return None
    br = _TreBR(rom, off + 1)
    try:
        for _t in range(nt):
            pos = 0
            prevcol = None
            prevplain = False
            marks = set()
            while pos < 64:
                v = br.get(5)
                col = v >> 1
                if prevplain and col == prevcol and pos not in marks:
                    return None
                pos += 1
                hasm = v & 1
                if hasm:
                    d6 = 0
                    nm = 0
                    while True:
                        x = br.get(2)
                        if x:
                            d6 += x + 6
                        else:
                            if br.get(1) == 0:
                                break
                            d6 += 10 if br.get(1) else 6
                        q = pos - 1 + d6
                        if q >= 64:
                            return None
                        marks.add(q)
                        nm += 1
                    if nm == 0:
                        return None
                k = 0
                while True:
                    k += 1
                    if br.get(1) == 0:
                        break
                    if k > 7:
                        return None
                val = br.get(k)
                run = (1 << k) + val - 2
                hit = any(p in marks for p in range(pos, pos + run))
                pos += run
                if pos > 64:
                    return None
                prevcol = col
                prevplain = not hasm and not hit
    except IndexError:
        return None
    if br.bit and (rom[br.p] & ((1 << (8 - br.bit)) - 1)):
        return None
    clen = br.p - off + (1 if br.bit else 0)
    if nt == 1 and clen < 12:
        return None
    return nt * 32, clen

TREASURE_FORMATS = ('tlz', 'tbit')

# Alien Soldier рахує контрольну суму сталою кількістю слів від $200 (MOVEA.L #$200,A0 / MOVE.W #n,D0),
# а Rozpack — по всьому файлу: блок за цією межею (у розширеному ROM) зламає перевірку.
_TRE_SUM = _re.compile(rb'\x20\x7c\x00\x00\x02\x00\x30\x3c(..)\x72\x00(?:\xd2\x58){128}\x51\xc8', _re.S)


def _tre_sum_end(rom):
    m = _TRE_SUM.search(bytes(rom[:0x1000]))
    return 0x200 + (int.from_bytes(m.group(1), 'big') + 1) * 256 if m else None

class TreasureFmt(Fmt):
    """Treasure LZ / Tiles: розпаковувач читає дані словами — лише парна адреса."""
    MD_ODD_NOTE = True

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса непарна — розпаковувач Treasure читає дані словами, гра зависне. Потрібна парна адреса.', True)
        end = _tre_sum_end(dlg.app.rom)
        if end and tgt != dlg.entry[0] and tgt + len(dlg.blob()) > end:
            return ('Гра перевіряє контрольну суму лише перших %d КБ ROM (стала в коді): блок за цією межею '
                    'зламає перевірку і гра не запуститься. Оберіть вільне місце всередині ROM або замініть на місці.'
                    % (end // 1024), True)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt & 1:
            return ('Непарна адреса', 'Формати Treasure мають лежати за парною адресою.')
        end = _tre_sum_end(dlg.app.rom)
        if end and tgt != dlg.entry[0] and tgt + len(blob) > end:
            return ('За межею контрольної суми', 'Гра перевіряє контрольну суму лише перших %d КБ ROM: '
                    'блок за цією межею не дасть грі запуститися.' % (end // 1024))
        return None


# =====================================================================
#  Списки завантаження (Alien Soldier та ін.): записи по 8 байтів [слово прапорців 0–7][лонг джерела]
#  [слово адреси], кінець — слово зі старшим бітом. Біт 1 — стиснено (біт 2: Treasure LZ, інакше
#  Treasure Tiles), біт 0 — у відеопам'ять (інакше в RAM $FFxxxx). Так знаходяться й блоки, які
#  перебір відкидає (інший пакувальник ставить поспіль короткі серії літералів).
# =====================================================================
_TRE_LIST_SIG = _re.compile(rb'\x30\x18\x6b\x00..\x08\xc0\x00\x0f\x31\xc0..\x22\x58\x08\x00\x00\x00', _re.S)


def tre_list_scan(rom):
    r = bytes(rom)
    n = len(r)
    if not _TRE_LIST_SIG.search(r, 0, min(n, 0x100000)):
        return []
    W = lambda i: (r[i] << 8) | r[i + 1]
    found = {}

    def ent(i):
        if i + 8 > n:
            return None
        f = W(i)
        if f > 7:
            return None
        s = struct.unpack_from('>I', r, i + 2)[0]
        d = W(i + 6)
        if s >= n or s & 1 or s < 0x200 or d & 1:
            return None
        return f, s
    i = 0
    while i < n - 10:
        j = i
        ents = []
        while True:
            e = ent(j)
            if not e:
                break
            ents.append(e)
            j += 8
        if not ents or j + 2 > n or not W(j) & 0x8000:
            i += 2
            continue
        good = []
        for f, s in ents:
            if not f & 2:
                continue
            if f & 4:
                x = tlz_decompress(r, s)
                if not x or len(x[0]) < 16:
                    good = None
                    break
                good.append([s, len(x[0]), x[1], 'tlz', {'chunk': True} if _TLZ_CHUNK_SIG.search(r, 0, min(n, 0x100000)) else None])
            else:
                x = tbit_probe(r, s)
                if not x:
                    good = None
                    break
                good.append([s, x[0], x[1], 'tbit', None])
        if good is None:
            i += 2
            continue
        for e in good:
            found.setdefault(e[0], e)
        i = j + 2
    res = []
    end = -1
    for o in sorted(found):
        if o >= end:
            res.append(found[o])
            end = o + found[o][2]
    return res


def detect(rom, platform):
    return platform == 'md'


def scan_tables(rom, platform):
    if platform != 'md':
        return []
    _TLZ_CHUNK[0] = bool(_TLZ_CHUNK_SIG.search(bytes(rom[:min(len(rom), 0x100000)])))
    return tre_list_scan(rom)


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
# Mega Drive: шукаються перебором зсувів разом із вбудованими форматами; їх можна вимкнути у фільтрах
MD_PROBES = ('tlz', 'tbit')


def md_probe_on(rom, kind):
    """Чи шукати формат у цьому ROM: лише якщо в коді гри є його розпаковувач."""
    head = bytes(rom[:min(len(rom), 0x100000)])
    _TLZ_CHUNK[0] = bool(_TLZ_CHUNK_SIG.search(head))
    return bool((_TLZ_SIG if kind == 'tlz' else _TBIT_SIG).search(head))


def unpack(rom, e):
    return tlz_decompress(rom, e[0]) if e[3] == 'tlz' else tbit_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'tlz':
        return tlz_compress(data, meta.get('chunk') if isinstance(meta, dict) else None)
    return tbit_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'tlz':
        if strict:
            return tlz_probe(rom, off, max_size)
        r = tlz_decompress(rom, off, max_size)
    else:
        if strict:
            return tbit_probe(rom, off, max_size)
        r = tbit_decompress(rom, off)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'tlz': TreasureFmt, 'tbit': TreasureFmt}
