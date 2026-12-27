# -*- coding: utf-8 -*-
"""Плагін Rozpack. Mass Media: архів BOLT зі стисненням LZ (Pac-Man Collection, GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Mass Media (Pac-Man Collection, GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'mmbl': 'Mass Media: файл архіву BOLT, стиснений байтовим LZ'}


# =====================================================================
#  Архів BOLT: заголовок 'BOLT' (16 байтів), далі — записи каталогів
#  по 16 байтів [прапорці][?][?][кількість файлів][розмір][зсув від початку архіву][—].
#  Записи файлів теж по 16 байтів: [прапорці][фільтр][?][кодек][розмір розпакованого]
#  [зсув від початку архіву][—]. Біт 3 прапорців — файл лежить як є; інакше він стиснений.
#  Стиснення байтове: 00–7F — повтор (довжина = біти 4–6 + 2, відстань = біти 0–3 + 1),
#  80–8F — літерали (молодші 4 біти + 1), 90–9F/A0–BF/C0–FF — префікси, що додають старші
#  біти довжини/відстані (і кожен префікс ще додає 1 до довжини повтору).
#  Стиснена довжина ніде не записана, а розпакований розмір є в записі файлу: тому
#  розмір даних міняти не можна. При перенесенні Rozpack переписує зсув у записі файлу.
# =====================================================================
_MM_SIG = bytes.fromhex('514608680278141c01300860100600281fdbd8007021114009094018604431014b461a4089184e1ca91b')


def bolt_dec(r,p,size):
    out=bytearray(); q=p; r3=r6=ip=0; n=len(r)
    while len(out)<size:
        if q>=n: return None
        b=r[q]; q+=1
        if b<0x80:
            L=(r3<<3)+((b>>4)&7)+ip+2
            D=(r6<<4)+(b&15)+1
            if D>len(out): return None
            for _ in range(L): out.append(out[-D])
            r3=r6=ip=0
        elif b<=0x8f:
            c=(r3<<4)+(b&15)+1
            if q+c>n: return None
            out+=r[q:q+c]; q+=c; r3=0; ip=0
        elif b<=0x9f:
            r3=b&3; r6=(b>>2)&3; ip+=1
        elif b<=0xbf:
            r3=(r3<<5)+(b&31); ip+=1
        else:
            r6=(r6<<6)+(b&63); ip+=1
    if len(out)!=size: return None
    return bytes(out), q-p
def _menc(L, D):
    """байти префіксів+команди для збігу (L,D) або None"""
    d1 = D - 1
    for k in range(0, 8):
        Lp = L - 2 - k
        if Lp < 0: return None
        r3, lo3 = Lp >> 3, Lp & 7
        r6, lo4 = d1 >> 4, d1 & 15
        if k == 0:
            if r3 == 0 and r6 == 0: return bytes((lo3 << 4 | lo4,))
            continue
        for use9 in (0, 1):
            for nA in range(0, k - use9 + 1):
                nC = k - use9 - nA
                ba = 4 if use9 else 1
                if r3 >= ba << (5 * nA) or r6 >= ba << (6 * nC): continue
                out = bytearray()
                if use9:
                    out.append(0x90 | (r6 >> (6 * nC)) << 2 | (r3 >> (5 * nA)))
                for j in range(nA - 1, -1, -1): out.append(0xa0 | (r3 >> (5 * j)) & 31)
                for j in range(nC - 1, -1, -1): out.append(0xc0 | (r6 >> (6 * j)) & 63)
                out.append(lo3 << 4 | lo4)
                return bytes(out)
    return None

def _lenc(c):
    c1 = c - 1; r3 = c1 >> 4; out = bytearray()
    if r3:
        a = []
        while r3: a.append(r3 & 31); r3 >>= 5
        for x in reversed(a): out.append(0xa0 | x)
    out.append(0x80 | (c1 & 15))
    return bytes(out)

def bolt_enc(d, depth=256):
    d = bytes(d); n = len(d)
    INF = 1 << 60
    # кандидати збігів
    head = {}; prev = [-1] * n; M = [None] * n
    for i in range(n):
        if i + 2 <= n:
            k = d[i:i+2]; j = head.get(k, -1); bl = 1; cnt = 0; lst = []
            while j >= 0 and cnt < depth:
                if d[j+bl:j+bl+1] == d[i+bl:i+bl+1] if i+bl < n else False:
                    l = 2
                    while i + l < n and d[j+l] == d[i+l]: l += 1
                    if l > bl:
                        bl = l; lst.append((l, i - j))
                        if i + l == n: break
                j = prev[j]; cnt += 1
            M[i] = lst; prev[i] = head.get(k, -1); head[k] = i
    cost = [INF] * (n + 1); ch = [None] * (n + 1); cost[n] = 0
    lit = [INF] * (n + 1); lch = [None] * (n + 1); lit[n] = 0
    for i in range(n - 1, -1, -1):
        mb = INF; mbc = None
        lo = 2
        for L, D in (M[i] or ()):
            if L - lo <= 40: ls = range(lo, L + 1)
            else:
                ls = set(range(lo, lo + 33)); ls.add(L); x = L
                while x > lo + 32: ls.add(x); x = x * 7 // 8
            for l in ls:
                e = _menc(l, D)
                if e is None: continue
                v = len(e) + cost[i + l]
                if v < mb: mb, mbc = v, ('M', l, D, e)
            lo = L + 1
        best, b = mb, mbc
        for c in range(1, min(n - i, 16) + 1):
            v = 1 + c + cost[i + c]
            if v < best: best, b = v, ('L', c)
        v = 3 + lit[i + 1]
        if v < best: best, b = v, ('LL',)
        cost[i] = best; ch[i] = b
        v = 1 + lit[i + 1]
        if v < mb: lit[i], lch[i] = v, ('l',)
        else: lit[i], lch[i] = mb, mbc
    ops = []; i = 0
    while i < n:
        c = ch[i]
        if c[0] == 'LL':
            j = i + 1
            while j < n and lch[j][0] == 'l': j += 1
            ops.append(('L', j - i)); i = j
            if i < n: c = lch[i]; ops.append(c); i += c[1]
        else: ops.append(c); i += c[1]
    out = bytearray(); i = 0; k = 0
    while k < len(ops):
        c = ops[k]
        if c[0] == 'L':
            t = 0
            while k < len(ops) and ops[k][0] == 'L': t += ops[k][1]; k += 1
            j = i + t
            while i < j:
                c = min(j - i, 16384)
                out += _lenc(c); out += d[i:i+c]; i += c
        else: out += c[3]; i += c[1]; k += 1
    return bytes(out)


def mm_dirs(r, B):
    """Записи каталогів: таблиця закінчується там, де починаються дані першого каталогу."""
    L = len(r)
    out = []
    q = B + 16
    lim = L
    while q + 16 <= min(lim, L) and len(out) < 256:
        cnt = r[q + 3] or 256
        off = struct.unpack_from('<I', r, q + 8)[0]
        if off < 32 or B + off + 16 * cnt > L or off & 3:
            return None
        out.append((cnt, B + off))
        lim = min(lim, B + off)
        q += 16
    return out if out and q == lim else None


def mm_archive(r):
    """(база, [(запис, прапорці, розмір, зсув у ROM), …], [початки таблиць]) або None."""
    L = len(r)
    for m in _re.finditer(b'BOLT', r):
        B = m.start()
        dirs = mm_dirs(r, B)
        if not dirs:
            continue
        files = []
        ok = True
        for cnt, t in dirs:
            for k in range(cnt):
                fr = t + 16 * k
                us, fo = struct.unpack_from('<II', r, fr + 4)
                if B + fo > L or not (r[fr] & 8 or 0 < us < 0x40000):
                    ok = False
                    break
                files.append((fr, r[fr], us, B + fo))
            if not ok:
                break
        if ok and files:
            return B, files, [t for c, t in dirs]
    return None


def mm_scan(rom):
    r = bytes(rom)
    if r.find(_MM_SIG) < 0:
        return []
    a = mm_archive(r)
    if not a:
        return []
    B, files, tabs = a
    starts = sorted(set(f[3] for f in files) | set(tabs))
    out = []
    for fr, fl, us, fo in files:
        if fl & 8:
            continue
        x = bolt_dec(r, fo, us)
        if not x:
            continue
        nx = [s for s in starts if s > fo]
        room = min(nx[0] if nx else len(r), len(r)) - fo
        out.append([fo, us, x[1], 'mmbl', {'rec': fr, 'base': B, 'room': max(room, x[1])}])
    return out


class MMFmt(Fmt):
    """Файл архіву BOLT: перенесення — з переписуванням зсуву в записі файлу."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [(e[4] or {})['rec'] + 8]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        if len(data) != e[1]:
            raise ValueError('Розмір розпакованих даних має лишитися %d байтів (його записано в архіві гри)' % e[1])
        return bolt_enc(data)

    def room(self, app, entry):
        return max(entry[2], (entry[4] or {}).get('room', entry[2]))

    def target_problem(self, dlg, tgt):
        if tgt < (dlg.entry[4] or {})['base']:
            return ('Зсув рахується від початку архіву BOLT: дані мають лежати після нього.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Невдала адреса', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        q = m['rec'] + 8
        if q in ptrs:
            struct.pack_into('<I', app.rom, q, target - m['base'])
            return 1
        return 0

    def _at(self, app, m, p, us):
        x = bolt_dec(bytes(app.rom), p, us)
        return [p, us, x[1], 'mmbl', dict(m, room=x[1])] if x else None

    def reprobe(self, app, e):
        m = e[4] or {}
        p = m['base'] + struct.unpack_from('<I', app.rom, m['rec'] + 8)[0]
        us = struct.unpack_from('<I', app.rom, m['rec'] + 4)[0]
        x = self._at(app, m, p, us)
        if x and p == e[0]:
            x[4]['room'] = max(x[2], m.get('room', 0))
        return x

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._at(app, entry[4] or {}, target, entry[1])
        return [x] if x else []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_MM_SIG) >= 0


def scan_tables(rom, platform):
    return mm_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return bolt_dec(bytes(rom), e[0], e[1])


def pack(data, kind, meta):
    return bolt_enc(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'mmbl': MMFmt}
