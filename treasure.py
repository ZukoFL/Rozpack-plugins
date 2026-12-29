# -*- coding: utf-8 -*-
"""Плагін Rozpack. Treasure: Treasure LZ і Treasure Tiles (Gunstar Heroes та ін., Mega Drive);
LZ шматками до 2 КБ (Advance Guardian Heroes, Astro Boy: Omega Factor, GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import deque as _deque

API = 1
NAME = 'Treasure'
PLATFORMS = ('md', 'gba')
ORDER = 55
FORMATS = {'tlz': 'Treasure LZ', 'tbit': 'Treasure Tiles',
           'aghz': 'Treasure LZ шматками до 2 КБ (Advance Guardian Heroes, Astro Boy, GBA)'}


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
#  перебір відкидає (інший пакувальник ставить поспіль короткі серії літералів). Так само в Light Crusader.
# =====================================================================
_TRE_LIST_SIG = _re.compile(rb'\x30\x18\x6b\x00..\x08\xc0\x00\x0f\x31\xc0..\x22\x58\x08\x00\x00\x00', _re.S)
# Light Crusader: той самий список, обробник за таблицею переходів (move.w (a0)+,d0 / bmi / lsl #2 / jsr)
_TRE_LIST_SIG2 = _re.compile(rb'\x30\x18\x6b\x00..\xe5\x48\x22\x7b\x00.\x4e\x91\x60', _re.S)


def tre_list_scan(rom):
    r = bytes(rom)
    n = len(r)
    if not (_TRE_LIST_SIG.search(r, 0, min(n, 0x100000)) or _TRE_LIST_SIG2.search(r, 0, min(n, 0x100000))):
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
                if not x:
                    good = None
                    break
                if len(x[0]) < 16:
                    continue                 # крихітні дані (кілька байтів у RAM) — не графіка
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


# =====================================================================
#  GBA: Advance Guardian Heroes і Astro Boy: Omega Factor. Тайли спрайтів і фонів стиснені власним LZ
#  (розпаковувач Advance Guardian Heroes — 0x080D6C30, Astro Boy — 0x080C53D0).
#  Потік — послідовність шматків; кожен розпаковується в буфер на 2 КБ і закінчується байтом 0.
#  Команда c:  1ccccc ll — повтор: відстань c+1 (1…32), довжина l+1 (1…4);
#              01 + 14 біт — відстань (біти 4–13)+1 (1…1024), довжина (біти 0–3)+2 (2…17);
#              001 + 13 біт — відстань (біти 9–12)+1 (1…16), довжина (біти 0–8)+2 (2…513);
#              000ccccc — c байтів як є (c = 0 — кінець шматка).
#  На потік указує вказівник в описі набору графіки, а за 12 чи 16 байтів перед вказівником лежить
#  довжина стисненого потоку — гра розпаковує, поки її не вичерпає. Плагін переписує і вказівник,
#  і довжину, тож блок можна переносити. Межі шматків зберігаються як в оригіналі.
#  Фони (шматки різного розміру, на один потік указують кілька описів) гра бере ще й за таблицею
#  зсувів шматків, тож для них плагін зберігає стиснений розмір кожного шматка точно (дозаповнює
#  менш вигідним кодуванням) — лише заміна на місці.
# =====================================================================
_AGH_CODES = (b'BGCE', b'BGCP', b'BGCJ')
# цикл розпаковувача (Thumb) — однаковий в обох іграх
_AGH_SIG = bytes.fromhex('3178013680200840002835d0880863461840441c03273940')


def ag_chunk(r, p, lim=0x800):
    """Один шматок: (дані, нова позиція) або None."""
    out = bytearray()
    try:
        while True:
            c = r[p]
            p += 1
            if c & 0x80:
                d = ((c >> 2) & 31) + 1
                l = (c & 3) + 1
            elif c & 0x40:
                v = (c << 8) | r[p]
                p += 1
                d = ((v >> 4) & 0x3FF) + 1
                l = (v & 15) + 2
            elif c & 0x20:
                v = (c << 8) | r[p]
                p += 1
                d = ((v >> 9) & 15) + 1
                l = (v & 0x1FF) + 2
            elif c:
                out += r[p:p + c]
                p += c
                if len(out) > lim:
                    return None
                continue
            else:
                return bytes(out), p
            if d > len(out):
                return None
            for _ in range(l):
                out.append(out[-d])
            if len(out) > lim:
                return None
    except IndexError:
        return None


def ag_stream(r, t, L, zs=None):
    """Шматки потоку довжиною рівно L байтів: список даних або None (zs — сюди стиснені розміри)."""
    p = t
    cs = []
    while p - t < L:
        x = ag_chunk(r, p)
        if not x:
            return None
        cs.append(x[0])
        if zs is not None:
            zs.append(x[1] - p)
        p = x[1]
    return cs if p - t == L else None


def ag_len(r, t, k):
    """Довжина потоку з k шматків."""
    p = t
    for _ in range(k):
        x = ag_chunk(r, p)
        if not x:
            return None
        p = x[1]
    return p - t


def _enc_chunk(d):
    n = len(d)
    S = [0] * n
    SD = [0] * n
    M = [0] * n
    MD = [0] * n
    G = [0] * n
    GD = [0] * n
    head = {}
    prev = [-1] * n
    for i in range(n):
        lim = min(513, n - i)
        for dd in range(1, min(32, i) + 1):
            j = i - dd
            if d[j] != d[i]:
                continue
            l = 1
            while l < lim and d[j + l] == d[i + l]:
                l += 1
            if dd <= 16 and l > G[i]:
                G[i], GD[i] = l, dd
            if l > S[i]:
                S[i], SD[i] = l, dd
            if l >= 2 and l > M[i]:
                M[i], MD[i] = min(l, 17), dd
        if i + 1 < n:
            k = d[i:i + 2]
            j = head.get(k, -1)
            cnt = 0
            while j >= 0 and i - j <= 1024 and cnt < 256:
                if i - j > 32:
                    l = 2
                    lm = min(17, n - i)
                    while l < lm and d[j + l] == d[i + l]:
                        l += 1
                    if l > M[i]:
                        M[i], MD[i] = l, i - j
                    if l == lm:
                        break
                j = prev[j]
                cnt += 1
            prev[i] = head.get(k, -1)
            head[k] = i
    cost = [0] * (n + 1)
    ch = [None] * n
    dq = _deque()
    for i in range(n - 1, -1, -1):
        j = i + 1
        v = cost[j] + j
        while dq and dq[-1][0] >= v:
            dq.pop()
        dq.append((v, j))
        while dq[0][1] > i + 31:
            dq.popleft()
        best = 1 - i + dq[0][0]
        b = ('l', dq[0][1] - i)
        for l in range(1, min(S[i], 4) + 1):
            v = 1 + cost[i + l]
            if v < best:
                best, b = v, ('s', l, SD[i])
        for l in range(2, min(M[i], 17) + 1):
            v = 2 + cost[i + l]
            if v < best:
                best, b = v, ('m', l, MD[i])
        for l in range(18, G[i] + 1):
            v = 2 + cost[i + l]
            if v < best:
                best, b = v, ('g', l, GD[i])
        cost[i] = best
        ch[i] = b
    toks = []
    i = 0
    while i < n:
        c = ch[i]
        toks.append(c)
        i += c[1]
    return toks


def _tsize(t):
    return 1 + t[1] if t[0] == 'l' else (1 if t[0] == 's' else 2)


def _ser(d, toks):
    out = bytearray()
    i = 0
    for c in toks:
        if c[0] == 'l':
            k = c[1]
            out.append(k)
            out += d[i:i + k]
        elif c[0] == 's':
            out.append(0x80 | ((c[2] - 1) << 2) | (c[1] - 1))
        elif c[0] == 'm':
            v = 0x4000 | ((c[2] - 1) << 4) | (c[1] - 2)
            out += bytes((v >> 8, v & 255))
        else:
            v = 0x2000 | ((c[2] - 1) << 9) | (c[1] - 2)
            out += bytes((v >> 8, v & 255))
        i += c[1]
    out.append(0)
    return bytes(out)


def _lits(k):
    out = []
    while k:
        q = min(k, 31)
        out.append(('l', q))
        k -= q
    return out


def _grow(toks, need):
    """Збільшити закодований шматок рівно на need байтів (не змінюючи даних) або None."""
    toks = list(toks)
    while need > 0:
        done = False
        for j, t in enumerate(toks):                       # +1: розділити літерали або короткий повтор
            if t[0] == 'l' and t[1] >= 2:
                toks[j:j + 1] = [('l', 1), ('l', t[1] - 1)]
                done = True
                break
            if t[0] == 's' and t[1] >= 2:
                toks[j:j + 1] = [('s', 1, t[2]), ('s', t[1] - 1, t[2])]
                done = True
                break
        if done:
            need -= 1
            continue
        best = None                                        # повтор → літерали (приріст ≤ need)
        for j, t in enumerate(toks):
            if t[0] in 'smg':
                dlt = sum(_tsize(x) for x in _lits(t[1])) - _tsize(t)
                if 0 < dlt <= need and (best is None or dlt > best[1]):
                    best = (j, dlt)
        if best is None:
            return None
        j, dlt = best
        toks[j:j + 1] = _lits(toks[j][1])
        need -= dlt
    return toks


def _enc_chunk_exact(d, size):
    toks = _enc_chunk(d)
    cur = sum(_tsize(t) for t in toks) + 1
    if cur > size:
        return None
    if cur < size:
        toks = _grow(toks, size - cur)
        if toks is None:
            return None
    return _ser(d, toks)


def ag_compress(data, sizes=None, exact=None):
    """exact — стиснені розміри шматків, які треба зберегти точно (потоки з таблицею зсувів шматків)."""
    d = bytes(data)
    if not sizes or sum(sizes) != len(d):
        sizes = [0x800] * (len(d) // 0x800) + ([len(d) % 0x800] if len(d) % 0x800 else [])
        exact = None
    out = bytearray()
    p = 0
    for k, s in enumerate(sizes):
        c = d[p:p + s]
        if exact:
            z = _enc_chunk_exact(c, exact[k])
            if z is None:
                raise ValueError('Шматок %d (байти 0x%X–0x%X) стискається гірше за оригінал (%d байтів), а його '
                                 'зсув записано в таблиці гри: змініть менше даних у цьому шматку.'
                                 % (k + 1, p, p + s - 1, exact[k]))
            out += z
        else:
            out += _ser(c, _enc_chunk(c))
        p += s
    return bytes(out)


def ag_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    found = {}
    for i, w in enumerate(a):
        if not 0x08000000 <= w < 0x08000000 + n or i < 4:
            continue
        t = w - 0x08000000
        for back in (4, 3):
            L = a[i - back]
            if not 16 <= L < 0x80000:
                continue
            if t in found and found[t][0] == L:
                found[t][2].append((i * 4, back))
                break
            zs = []
            cs = ag_stream(r, t, L, zs)
            if cs and sum(len(c) for c in cs):
                found[t] = [L, cs, [(i * 4, back)], zs]
                break
    out = []
    for t in sorted(found):
        L, cs, sl, zs = found[t]
        tot = sum(len(c) for c in cs)
        m = {'n': tot, 'cs': [len(c) for c in cs], 'slots': [q for q, _b in sl], 'lens': [q - 4 * b for q, b in sl]}
        # фони: шматки різного розміру, а гра бере їх і за таблицею зсувів — зберігаємо розміри точно
        if len(sl) > 1 or any(len(c) != 0x800 for c in cs[:-1]):
            m['fix'] = zs
        out.append([t, tot, L, 'aghz', m])
    res = []
    for e in out:
        if res and res[-1][0] + res[-1][2] > e[0]:
            continue
        res.append(e)
    return res


class AGFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return bool((dlg.entry[4] or {}).get('fix'))

    def in_place_why(self, dlg):
        return 'на шматки цього фону вказує ще й таблиця зсувів гри, тож розміри шматків мають лишитися точно тими самими'

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def update_table_entry(self, app, entry, target, data_len, mode2):
        m = entry[4] or {}
        if 'slots' not in m:
            return None
        if m.get('fix'):
            return ''
        L = ag_len(app.rom, target, len(m.get('cs', [])))
        if L is None:
            return None
        for q, lq in zip(m['slots'], m['lens']):
            struct.pack_into('<I', app.rom, q, 0x08000000 + target)
            struct.pack_into('<I', app.rom, lq, L)
        if target == entry[0]:
            return ', оновлено довжину в описі'
        return ', переписано вказівників і довжин: %d' % len(m['slots'])



def _agh_on(rom):
    r = bytes(rom)
    return bytes(r[0xAC:0xB0]) in _AGH_CODES or r.find(_AGH_SIG, 0, min(len(r), 0x400000)) >= 0


def detect(rom, platform):
    return platform == 'md' or (platform == 'gba' and _agh_on(rom))


def scan_tables(rom, platform):
    if platform == 'gba':
        return ag_scan(rom) if _agh_on(rom) else []
    if platform != 'md':
        return []
    _TLZ_CHUNK[0] = bool(_TLZ_CHUNK_SIG.search(bytes(rom[:min(len(rom), 0x100000)])))
    return tre_list_scan(rom)


def scan_full(rom, platform, opt):
    return []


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


def _len_of(rom, e):
    m = e[4] or {}
    lens = m.get('lens')
    if lens:
        return struct.unpack_from('<I', rom, lens[0])[0]
    return e[2]


def unpack(rom, e):
    if e[3] == 'aghz':
        L = _len_of(rom, e)
        cs = ag_stream(rom, e[0], L)
        if not cs:
            return None
        return b''.join(cs), max(L, e[2] if len(e) > 2 and e[2] else 0)
    return tlz_decompress(rom, e[0]) if e[3] == 'tlz' else tbit_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'aghz':
        data = bytes(data)
        m = meta or {}
        n = m.get('n')
        if n is not None and len(data) != n:
            raise ValueError('Розмір має бути рівно %d байтів.' % n)
        return ag_compress(data, m.get('cs'), m.get('fix'))
    if kind == 'tlz':
        return tlz_compress(data, meta.get('chunk') if isinstance(meta, dict) else None)
    return tbit_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'aghz':
        p = off
        tot = 0
        while True:
            x = ag_chunk(rom, p)
            if not x:
                break
            tot += len(x[0])
            p = x[1]
            if len(x[0]) < 0x800 or p - off >= max_size:
                break
        return (tot, p - off) if tot else None
    if kind == 'tlz':
        if strict:
            return tlz_probe(rom, off, max_size)
        r = tlz_decompress(rom, off, max_size)
    else:
        if strict:
            return tbit_probe(rom, off, max_size)
        r = tbit_decompress(rom, off)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'tlz': TreasureFmt, 'tbit': TreasureFmt, 'aghz': AGFmt}
