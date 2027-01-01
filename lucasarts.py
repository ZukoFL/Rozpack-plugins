# -*- coding: utf-8 -*-
"""Плагін Rozpack. LucasArts / Factor 5: «PH LZ» (Indiana Jones' Greatest Adventures, SNES);
LucasArts / Sculptured: LZSS (Super Star Wars: Return of the Jedi, SNES);
LucasArts: LZHUF (Zombies Ate My Neighbors, Mega Drive);
LucasArts: LZSS (Metal Warriors, Ghoul Patrol, SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = "LucasArts (Indiana Jones' Greatest Adventures, Super Star Wars, Zombies Ate My Neighbors, Metal Warriors, Ghoul Patrol)"
PLATFORMS = ('snes', 'md')
ORDER = 76
FORMATS = {'phlz': 'LucasArts PH LZ', 'sswlz': 'LucasArts LZSS (Super Star Wars)',
           'sswdr': 'LucasArts: графіка для DMA у VRAM (Super Star Wars)',
           'lalh': 'LucasArts LZHUF (Zombies Ate My Neighbors)', 'mwlz': 'LucasArts LZSS (Metal Warriors)'}


# =====================================================================
#  Блок: 'PH' + [u16 розмір] + пакети:
#     c < 80h        — c+1 байтів як є
#     c ≥ 80h, lo, hi — 256−c байтів (1–128) з вихідних даних від зсуву hi:lo (від початку виводу)
#  Ресурси: каталог груп (3-байтові адреси LoROM, адресу каталогу бере LDA $xx8001,X у коді гри);
#  у групі — таблиця 16-бітних зсувів, відрахованих від самого запису, банк — банк таблиці.
#  Частина блоків лежить усередині ресурсів-контейнерів (заставки) — їх можна міняти лише на місці.
# =====================================================================
_PH_SIG = _re.compile(rb'\xb7(.)\x29\xff\x00\x85(.)\xc8\xd0\x05\xa0\x00\x80\xe6.\xb7\1\x29\xff\x00\xeb\x05\2', _re.S)
_PH_DIR = _re.compile(rb'\x98\x0a\x18\x7f(...)\x85(.)\xbf(...)\x85.\xa7\2', _re.S)


def phlz_decompress(rom, off, max_out=0x10000):
    n = len(rom)
    if off + 5 > n or rom[off] != 0x50 or rom[off + 1] != 0x48:
        return None
    size = rom[off + 2] | (rom[off + 3] << 8)
    if not size or size > max_out:
        return None
    p = off + 4
    out = bytearray()
    try:
        while len(out) < size:
            c = rom[p]
            p += 1
            if c < 0x80:
                if p + c + 1 > n:
                    return None
                out += rom[p:p + c + 1]
                p += c + 1
            else:
                s = rom[p] | (rom[p + 1] << 8)
                p += 2
                for k in range(256 - c):
                    if s + k >= len(out):
                        return None
                    out.append(out[s + k])
    except IndexError:
        return None
    if len(out) != size:
        return None
    return bytes(out), p - off


def phlz_compress(data):
    data = bytes(data)
    n = len(data)
    if not n or n > 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[0] = 0
    heads = {}
    prev = [-1] * n
    for i in range(n):
        c0 = cost[i]
        if c0 < INF:
            for L in range(1, min(128, n - i) + 1):
                if c0 + 1 + L < cost[i + L]:
                    cost[i + L] = c0 + 1 + L
                    how[i + L] = ('l', 0, L)
            if i + 3 <= n:
                j = heads.get(data[i:i + 3], -1)
                best = bs = steps = 0
                lim = min(128, n - i)
                while j >= 0 and steps < 160:
                    m = 3
                    while m < lim and data[j + m] == data[i + m]:
                        m += 1
                    if m > best:
                        best, bs = m, j
                        if m == lim:
                            break
                    j = prev[j]
                    steps += 1
                for L in range(3, best + 1):
                    if c0 + 3 < cost[i + L]:
                        cost[i + L] = c0 + 3
                        how[i + L] = ('c', bs, L)
        if i + 3 <= n:
            k = data[i:i + 3]
            prev[i] = heads.get(k, -1)
            heads[k] = i
    toks = []
    i = n
    while i > 0:
        t, src, L = how[i]
        toks.append((t, src, L, i - L))
        i -= L
    out = bytearray(b'PH' + struct.pack('<H', n))
    for t, src, L, at in reversed(toks):
        if t == 'l':
            out.append(L - 1)
            out += data[at:at + L]
        else:
            out += bytes((256 - L, src & 0xFF, src >> 8))
    return bytes(out)


def phlz_dir(rom):
    """Список таблиць груп (зсуви) або []."""
    hdr = snes_copier_header(rom)
    lim = min(len(rom), hdr + 0x40000)
    if not _PH_SIG.search(rom, hdr, lim):
        return []
    m = _PH_DIR.search(rom, hdr, lim)
    if not m:
        return []
    a = int.from_bytes(m.group(1), 'little')
    base = hdr + ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)
    tabs = []
    g = 0
    while g < 512 and base + 3 * g + 3 <= len(rom):
        b = rom[base + 3 * g + 2]
        lo = rom[base + 3 * g] | (rom[base + 3 * g + 1] << 8)
        if not b & 0x80 or lo < 0x8000:
            break
        t = hdr + (b & 0x7F) * 0x8000 + (lo & 0x7FFF)
        if t >= len(rom):
            break
        tabs.append(t)
        g += 1
    return tabs


def phlz_res_refs(rom, tabs):
    """{ресурс: [позиції записів]} — записи груп."""
    refs = {}
    n = len(rom)
    for t in tabs:
        k = 0
        mn = t + 0x8000
        while t + 2 * k + 2 <= n and t + 2 * k < mn and k < 4096:
            e = t + 2 * k
            w = rom[e] | (rom[e + 1] << 8)
            la = (((e & 0x7FFF) | 0x8000) + w) & 0xFFFF
            if la < 0x8000:
                break
            tgt = (e & ~0x7FFF) | (la & 0x7FFF)
            if tgt <= e:
                break
            mn = min(mn, tgt)
            refs.setdefault(tgt, []).append(e)
            k += 1
    return refs


def phlz_scan(rom):
    tabs = phlz_dir(rom)
    if not tabs:
        return []
    refs = phlz_res_refs(rom, tabs)
    res = []
    last = -1
    for m in _re.finditer(rb'PH', rom):
        o = m.start()
        if o < last:
            continue
        r = phlz_decompress(rom, o)
        if not r or len(r[0]) < 16:
            continue
        if o not in refs and r[1] > len(r[0]) + len(r[0]) // 64 + 8:
            continue
        res.append([o, len(r[0]), r[1], 'phlz', tuple(refs.get(o, ()))])
        last = o + r[1]
    return res


class PHLZFmt(Fmt):
    """Indiana Jones' GA: зсуви в таблиці групи — лише в межах банку LoROM (32 КБ) цієї таблиці."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(self._refs(e))

    def _range(self, dlg):
        rs = self._refs(dlg.entry)
        if not rs:
            return dlg.entry[0], dlg.entry[0] + 1
        hdr = snes_copier_header(dlg.app.rom)
        bk = hdr + ((rs[0] - hdr) & ~0x7FFF)
        return bk, bk + 0x8000

    def free_target(self, dlg):
        lo, hi = self._range(dlg)
        need = len(dlg.blob())
        i = dlg.app.rom.find(b'\xff' * need, lo, min(hi, len(dlg.app.rom)))
        return i if i >= 0 else None

    def target_problem(self, dlg, tgt):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi:
            if not self._refs(dlg.entry):
                return ('Цей блок лежить усередині іншого ресурсу (контейнера), окремого вказівника на нього немає: '
                        'замінити можна лише на тому ж місці.', True)
            return ('Таблиця ресурсів гри зберігає 16-бітний зсув у межах банку: нове місце має бути в межах %s–%s.'
                    % (hx(lo), hx(hi - 1)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        lo, hi = self._range(dlg)
        if tgt != dlg.entry[0] and not lo <= tgt < hi:
            if not self._refs(dlg.entry):
                return ('Лише на місці', 'Блок лежить усередині іншого ресурсу без окремого вказівника: '
                        'вставте дані на його місце (стиснені мають бути не довші за %d байт).' % dlg.entry[2])
            return ('Задалеко', 'Блок можна перенести лише в межах %s–%s.' % (hx(lo), hx(hi - 1)))
        return None

    def repoint(self, app, entry, target, ptrs):
        n = 0
        for e in self._refs(entry):
            if e not in ptrs or (e ^ target) & ~0x7FFF:
                continue
            w = ((target & 0x7FFF) - (e & 0x7FFF)) & 0xFFFF
            app.rom[e], app.rom[e + 1] = w & 0xFF, w >> 8
            n += 1
        return n

    def reprobe(self, app, e):
        r = phlz_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'phlz', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = phlz_decompress(app.rom, target)
        return [[target, len(r[0]), r[1], 'phlz', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  Super Star Wars: Return of the Jedi: блок [розмір, слово][LZSS]: байт прапорців (молодший біт — перший,
#  1 = байт як є), посилання — 2 байти: відстань = b0 | (b1 >> 4) << 8 (1–4095, назад від кінця виводу),
#  довжина = (b1 & 0Fh) + 3; відстань 0 — кінець. Розпаковувач (JSR $885D у банку $81) читає джерело
#  16-бітним лічильником — блок не може перетинати межу банку LoROM.
#  Вказівники: таблиці ресурсів [lo16][банк | 40h] (біт 6 — «стиснено», гра знімає його AND #$BF)
#  і записи сценаріїв рівнів [банк | 80h][lo16]. Беремо лише ті, що стоять щільними групами в даних.
# =====================================================================
_SSW_SIG = _re.compile(rb'\xa7(.)\x85(.)\xe6\1\xa2\x08\x00\x46\2\x90\x0d\xa7\1\x87(.)\xe6\1\xe6\3\xca\xd0\xf1', _re.S)


def _ssw_has(rom):
    hdr = snes_copier_header(rom)
    return _SSW_SIG.search(bytes(rom[hdr:hdr + 0x40000])) is not None


def ssw_decode(rom, off, max_out=0x10000):
    n = len(rom)
    if off + 4 > n:
        return None
    size = rom[off] | (rom[off + 1] << 8)
    if not 16 <= size <= max_out:
        return None
    p = off + 2
    out = bytearray()
    try:
        while True:
            fl = rom[p]
            p += 1
            for k in range(8):
                if fl & 1:
                    out.append(rom[p])
                    p += 1
                else:
                    b0, b1 = rom[p], rom[p + 1]
                    d = b0 | ((b1 >> 4) << 8)
                    if not d:
                        return (bytes(out), p + 2 - off) if len(out) == size else None
                    if d > len(out):
                        return None
                    for j in range((b1 & 15) + 3):
                        out.append(out[-d])
                    p += 2
                fl >>= 1
                if len(out) > size:
                    return None
    except IndexError:
        return None


def ssw_encode(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                best = 0
                for s0 in reversed(lst):
                    if i - s0 > 4095:
                        break
                    L = 3
                    while L < lim and d[s0 + L] == d[i + L]:
                        L += 1
                    if L > best:
                        best, bd[i] = L, i - s0
                        if L == lim:
                            break
                bl[i] = best
                lst.append(i)
                if len(lst) > 8192:
                    del lst[:4096]
            else:
                heads[key] = [i]
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 17                          # кінцеве посилання
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v <= c:
                c, h = v, L
        cost[i] = c
        how[i] = h
    out = bytearray(struct.pack('<H', n))
    toks = []
    i = 0
    while i < n:
        L = how[i]
        if L == 1:
            toks.append((1, d[i:i + 1]))
        else:
            dd = bd[i]
            toks.append((0, bytes((dd & 0xFF, ((dd >> 8) << 4) | (L - 3)))))
        i += L
    toks.append((0, b'\x00\x00'))
    for g in range(0, len(toks), 8):
        grp = toks[g:g + 8]
        out.append(sum(t[0] << k for k, t in enumerate(grp)))
        for t in grp:
            out += t[1]
    return bytes(out)


def ssw_refs(rom, blocks):
    """{блок: [(позиція, вид)]} — вказівники в щільних групах поза стисненими блоками."""
    import bisect
    spans = sorted((o, o + c) for o, (u, c) in blocks.items())
    starts = [a for a, b in spans]

    def inside(p):
        k = bisect.bisect_right(starts, p) - 1
        return k >= 0 and p < spans[k][1]
    hdr = snes_copier_header(rom)
    cand = {'A': [], 'B': []}
    for p in range(hdr, len(rom) - 3):
        b = rom[p + 2]
        if rom[p + 1] >= 0x80 and b & 0x40:
            o = hdr + ((b & 0x3F) << 15) + ((rom[p] | (rom[p + 1] << 8)) & 0x7FFF)
            if o in blocks and not inside(p):
                cand['A'].append((p, o))
        b = rom[p]
        if b & 0xC0 == 0x80 and rom[p + 2] >= 0x80:
            o = hdr + ((b & 0x3F) << 15) + ((rom[p + 1] | (rom[p + 2] << 8)) & 0x7FFF)
            if o in blocks and not inside(p):
                cand['B'].append((p, o))
    refs = {}
    for f, L in cand.items():
        cl = []
        for x in L:
            if cl and x[0] - cl[-1][-1][0] <= 0x100:
                cl[-1].append(x)
            else:
                cl.append([x])
        for c in cl:
            if sum(1 for p, o in c if (o - hdr) & 0x7FFF) >= 3:
                for p, o in c:
                    refs.setdefault(o, []).append((p, f))
    return refs


_SSD_SIG = _re.compile(rb'\x85\x06\x85\x09\x86\x04\x5a\x8c\x16\x21\xa9\x18\x8d\x01\x43\x9c\x15\x21', _re.S)


def ssd_decode_at(r, h, start=None):
    """Super Star Wars, графіка просто у VRAM: заголовок h = [w0: адреса байтів як є в тому ж банку] +
    команди двох проходів (молодші, потім старші байти слів), кожен до 00. Команда: біт 7 — довжина
    13 бітів (молодший байт — наступний), інакше c & 1F; (c & 60): 00 — байти як є, 20 — один байт
    × довжина, 40 — нулі, 60 — FF. Повертає (дані, початок блоку, кінець блоку) або None."""
    try:
        w0 = r[h] | r[h + 1] << 8
        if w0 < 0x8000:
            return None
        lit = (h & ~0x7FFF) | (w0 & 0x7FFF)
        q = h + 2
        lp = lit
        outs = []
        for _pas in (0, 1):
            out = bytearray()
            while True:
                c = r[q]
                q += 1
                if not c:
                    break
                if c & 0x80:
                    n = ((c & 0x1F) << 8) | r[q]
                    q += 1
                else:
                    n = c & 0x1F
                if not n:
                    return None
                t = c & 0x60
                if t == 0:
                    if lp + n > len(r):
                        return None
                    out += r[lp:lp + n]
                    lp += n
                elif t == 0x20:
                    out += bytes((r[lp],)) * n
                    lp += 1
                elif t == 0x40:
                    out += bytes(n)
                else:
                    out += b'\xff' * n
                if len(out) > 0x8000:
                    return None
            outs.append(out)
        if len(outs[0]) != len(outs[1]) or not outs[0]:
            return None
        buf = bytearray(2 * len(outs[0]))
        buf[0::2] = outs[0]
        buf[1::2] = outs[1]
        if lp == h and lit < h:                      # байти як є перед заголовком (як в оригіналі)
            return bytes(buf), lit, q
        if lit == q:                                 # байти як є після команд (так пакує Rozpack)
            return bytes(buf), h, lp
        return None
    except IndexError:
        return None


def ssd_decode(rom, e):
    h = e[0] + ((e[4] or {}).get('h', 0) if isinstance(e[4], dict) else 0)
    x = ssd_decode_at(rom, h)
    return (x[0], x[2] - x[1]) if x and x[1] == e[0] else None


def _ssd_cmds(vals):
    """Команди одного проходу й байти для області «як є»."""
    n = len(vals)
    INF = 1 << 60
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        if vals[i + 1] == vals[i]:
            run[i] = run[i + 1] + 1
    best = [INF] * (n + 1)
    how = [None] * (n + 1)
    best[n] = 0
    suf = [INF] * (n + 2)                  # min (j + best[j]) для j ≥ i
    suf[n] = n
    for i in range(n - 1, -1, -1):
        b = INF
        h_ = None
        for k in range(1, min(31, n - i) + 1):
            v = 1 + k + best[i + k]
            if v < b:
                b, h_ = v, ('L', k)
        if n - i >= 32:
            j = None
            v = 2 - i + suf[i + 32] if i + 32 <= n else INF
            if v < b:
                # знайти j ≥ i + 32 з мінімальним j + best[j]
                for jj in range(i + 32, min(n, i + 8191) + 1):
                    if jj + best[jj] == suf[i + 32]:
                        j = jj
                        break
                if j is not None:
                    b, h_ = v, ('L', j - i)
        R = min(run[i], 8191)
        if R >= 2:
            ex = 0 if vals[i] in (0, 0xFF) else 1
            for L in set(list(range(2, min(R, 31) + 1)) + [R]):
                v = (1 if L <= 31 else 2) + ex + best[i + L]
                if v < b:
                    b, h_ = v, ('F', L)
        best[i], how[i] = b, h_
        suf[i] = min(i + b, suf[i + 1])
    cmds = bytearray()
    lits = bytearray()
    i = 0
    while i < n:
        t, k = how[i]
        if t == 'L':
            ty = 0
            lits += bytes(vals[i:i + k])
        else:
            v = vals[i]
            ty = 0x40 if v == 0 else 0x60 if v == 0xFF else 0x20
            if ty == 0x20:
                lits.append(v)
        if k <= 31:
            cmds.append(ty | k)
        else:
            cmds += bytes((0x80 | ty | (k >> 8), k & 0xFF))
        i += k
    cmds.append(0)
    return cmds, lits


def ssd_encode(data, meta):
    d = bytes(data)
    nn = (meta or {}).get('n') if isinstance(meta, dict) else None
    if nn is not None and len(d) != nn:
        raise ValueError('Розмір даних має лишитися %d байтів (так їх копіює гра у відеопам\'ять).' % nn)
    if not d or len(d) & 1:
        raise ValueError('Розмір даних має бути парним (слова відеопам\'яті).')
    c1, l1 = _ssd_cmds(list(d[0::2]))
    c2, l2 = _ssd_cmds(list(d[1::2]))
    # [w0][команди][байти як є]; w0 (адресу байтів як є) запише post_write, коли відома адреса блоку
    return b'\x00\x80' + bytes(c1) + bytes(c2) + bytes(l1) + bytes(l2)


def ssw_scan(rom):
    hdr = snes_copier_header(rom)
    if not _ssw_has(rom):
        return []
    blocks = {}
    i = hdr
    n = len(rom)
    while i < n - 4:
        size = rom[i] | (rom[i + 1] << 8)
        if size >= 16:
            r = ssw_decode(rom, i)
            if r and ((i - hdr) ^ (i - hdr + r[1] - 1)) >> 15 == 0:
                blocks[i] = (len(r[0]), r[1])
        i += 1
    rle = {}
    if _SSD_SIG.search(bytes(rom[hdr:hdr + 0x40000])):
        for h in range(hdr, n - 4):
            if rom[h + 1] < 0x80:
                continue
            x = ssd_decode_at(rom, h)
            if x and ((x[1] - hdr) ^ (x[2] - hdr - 1)) >> 15 == 0:
                rle[h] = x
    allb = dict(blocks)
    for h, x in rle.items():
        allb[h] = (len(x[0]), x[2] - h)
    refs = ssw_refs(rom, allb)
    spans = []
    for o, (u, c) in blocks.items():
        spans.append((o, o + c, 'sswlz', o, u))
    for h, x in rle.items():
        if refs.get(h):                          # лише з вказівниками (формат сам по собі слабко перевіряється)
            spans.append((x[1], x[2], 'sswdr', h, len(x[0])))
    spans.sort()
    res = []
    end = -1
    for s0, e0, k, h, u in spans:
        if s0 < end:
            continue
        if k == 'sswlz':
            res.append([s0, u, e0 - s0, 'sswlz', tuple(sorted(refs.get(s0, ())))])
        else:
            res.append([s0, u, e0 - s0, 'sswdr', {'h': h - s0, 'n': u, 'refs': tuple(sorted(refs.get(h, ())))}])
        end = e0
    return res


class SSWFmt(Fmt):
    """Super Star Wars: RotJ — вказівники знайдено під час сканування; блок у межах банку LoROM."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(p for p, k in self._refs(e))

    def bank_size(self, dlg):
        return 0x8000

    def _far(self, dlg, tgt):
        return tgt - snes_copier_header(dlg.app.rom) >= 0x200000

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt != dlg.entry[0] and self._far(dlg, tgt):
            return ('Вказівники гри мають лише 6 бітів на банк (решта — ознаки): '
                    'блок має лишитися в перших 2 МБ ROM.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Лише на місці', 'Вказівника на блок не знайдено: вставте дані на його місце '
                    '(стиснені мають бути не довші за %d байт).' % dlg.entry[2])
        if tgt != dlg.entry[0] and self._far(dlg, tgt):
            return ('Задалеко', 'Гра не адресує стиснені блоки за межею 2 МБ ROM.')
        return None

    def repoint(self, app, entry, target, ptrs):
        t = target - snes_copier_header(app.rom)
        lo = 0x8000 | (t & 0x7FFF)
        bk = t >> 15
        rom = app.rom
        n = 0
        for p, k in self._refs(entry):
            if p not in ptrs:
                continue
            if k == 'A':
                rom[p], rom[p + 1] = lo & 0xFF, lo >> 8
                rom[p + 2] = (rom[p + 2] & 0xC0) | bk
            else:
                rom[p] = (rom[p] & 0xC0) | bk
                rom[p + 1], rom[p + 2] = lo & 0xFF, lo >> 8
            n += 1
        return n

    def reprobe(self, app, e):
        r = ssw_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'sswlz', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = ssw_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'sswlz', entry[4] if len(entry) > 4 else None]] if r else []


class SSDFmt(SSWFmt):
    """Super Star Wars: графіка, яку гра копіює у VRAM командами DMA. Вказівник — на заголовок;
    Rozpack пакує [заголовок][команди][байти як є] і після запису оновлює адресу байтів як є та вказівники."""

    def _m(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def _refs(self, e):
        return tuple(self._m(e).get('refs', ()))

    def target_problem(self, dlg, tgt):
        if not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: заголовок не можна перемістити.', True)
        if self._far(dlg, tgt):
            return ('Вказівники гри мають лише 6 бітів на банк (решта — ознаки): '
                    'блок має лишитися в перших 2 МБ ROM.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if not self._refs(dlg.entry):
            return ('Не можна', 'Вказівника на блок не знайдено.')
        if self._far(dlg, tgt):
            return ('Задалеко', 'Гра не адресує блоки за межею 2 МБ ROM.')
        return None

    def post_write(self, app, entry, target, state):
        rom = app.rom
        x = None
        # заголовок — на початку вставленого блоку; знаходимо кінець команд і пишемо адресу байтів як є
        q = target + 2
        for _p in (0, 1):
            while True:
                c = rom[q]
                q += 1
                if not c:
                    break
                if c & 0x80:
                    q += 1
        lo = 0x8000 | ((q - snes_copier_header(rom)) & 0x7FFF)
        rom[target], rom[target + 1] = lo & 0xFF, lo >> 8
        # вказівники — на заголовок (навіть при заміні на місці: в оригіналі він стояв після байтів як є)
        self.repoint(app, entry, target, set(p for p, k in self._refs(entry)))

    def reprobe(self, app, e):
        x = ssd_decode(app.rom, e)
        return [e[0], len(x[0]), x[1], 'sswdr', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(self._m(entry))
        m['h'] = 0
        e = [target, entry[1], 0, 'sswdr', m]
        x = ssd_decode(app.rom, e)
        return [[target, len(x[0]), x[1], 'sswdr', m]] if x else []


# =====================================================================
#  Zombies Ate My Neighbors (Mega Drive): LZHUF (Окумура) — LZSS з кільцем 4 КБ (заповнене пробілами,
#  запис із $FC4), копії 3–60 байтів, символи кодуються адаптивним Хаффманом, зсув — 6 молодших
#  бітів як є + старші за таблицею. Блок: [розмір, слово BE] + потік бітів (старші першими).
#  Перебудова дерева (частота кореня $8000) у грі зламана: пакувальник не дає стільки символів.
#  Адреси блоків — у коді (LEA абсолютна адреса перед викликом розпаковувача, MOVE.W розміру)
#  і в описах рівнів (5 різних вказівників уперед, 2–4-й — стиснені блоки). Блоки можна переносити.
# =====================================================================
_LH_SIG = _re.compile(rb'\x3e\x18\x3c\x98\x3d\x7c\x00\x07\x00\x02\x3f\x07\x53\x47\x3c\x3c\x0f\xc4')
_LH_N, _LH_F, _LH_TH = 4096, 60, 2
_LH_NCH = 256 - _LH_TH + _LH_F
_LH_T = _LH_NCH * 2 - 1
_LH_R = _LH_T - 1


def _lh_tables():
    dc = [0] * 32 + [1] * 16 + [2] * 16 + [3] * 16
    for v in range(4, 12):
        dc += [v] * 8
    for v in range(12, 24):
        dc += [v] * 4
    for v in range(24, 48):
        dc += [v] * 2
    dc += list(range(48, 64))
    dl = [3] * 32 + [4] * 48 + [5] * 64 + [6] * 48 + [7] * 48 + [8] * 16
    pt = [None] * 4096
    for i0 in range(256):
        j = dl[i0] - 2
        for ex in range(1 << j):
            i = (i0 << j) | ex
            p = (dc[i0] << 6) | (i & 63)
            if pt[p] is None or pt[p][1] > 8 + j:
                pt[p] = (i, 8 + j)
    return dc, dl, pt


_LH_DC, _LH_DL, _LH_PT = _lh_tables()


class _LHModel(object):
    def __init__(self):
        T, NCH = _LH_T, _LH_NCH
        self.freq = f = [0] * (T + 1)
        self.son = s = [0] * T
        self.prnt = p = [0] * (T + NCH)
        for i in range(NCH):
            f[i] = 1
            s[i] = i + T
            p[i + T] = i
        i, j = 0, NCH
        while j <= _LH_R:
            f[j] = f[i] + f[i + 1]
            s[j] = i
            p[i] = p[i + 1] = j
            i += 2
            j += 1
        f[T] = 0xFFFF
        p[_LH_R] = 0

    def update(self, c):
        freq, son, prnt, T = self.freq, self.son, self.prnt, _LH_T
        c = prnt[c + T]
        while True:
            freq[c] = k = (freq[c] + 1) & 0xFFFF
            l = c + 1
            if k > freq[l]:
                l += 1
                while k > freq[l]:
                    l += 1
                l -= 1
                freq[c] = freq[l]
                freq[l] = k
                i = son[c]
                prnt[i] = l
                if i < T:
                    prnt[i + 1] = l
                j = son[l]
                son[l] = i
                prnt[j] = c
                if j < T:
                    prnt[j + 1] = c
                son[c] = j
                c = l
            c = prnt[c]
            if not c:
                break


def lh_decode(r, o, maxd=0xFFFF):
    """(дані, довжина блоку) або None."""
    return _lh_decode(r, o, maxd)[0]


_LH_CACHE = {}


def _lh_cached(r, o):
    """lh_decode із пам'яттю: після вставки блоку перевіряються лише змінені місця ROM."""
    c = _LH_CACHE.get(o)
    if c is not None and r[o:c[0]] == c[1]:
        return c[2]
    x, end = _lh_decode(r, o, 0xFFFF)
    if len(_LH_CACHE) > 20000:
        _LH_CACHE.clear()
    _LH_CACHE[o] = (end, bytes(r[o:end]), x)
    return x


def _lh_decode(r, o, maxd=0xFFFF):
    """((дані, довжина блоку) або None, кінець прочитаного)."""
    n = len(r)
    if o < 0 or o + 3 > n:
        return None, min(o + 3, n)
    size = r[o] << 8 | r[o + 1]
    if not 1 <= size <= maxd:
        return None, o + 2
    m = _LHModel()
    freq, son, upd = m.freq, m.son, m.update
    T, R = _LH_T, _LH_R
    st = [o + 2, 0, 0]                    # позиція, байт, лишилося бітів

    def bit():
        if not st[2]:
            if st[0] >= n:
                raise IndexError
            st[1] = r[st[0]]
            st[0] += 1
            st[2] = 8
        st[2] -= 1
        return (st[1] >> st[2]) & 1
    ring = bytearray(b' ' * (_LH_N - _LH_F)) + bytearray(_LH_F)
    rp = _LH_N - _LH_F
    out = bytearray()
    cnt = 0
    try:
        while len(out) < size:
            if freq[R] == 0x8000:
                return None, st[0]         # перебудова дерева: у грі зламана
            c = son[R]
            while c < T:
                c = son[c + bit()]
            c -= T
            upd(c)
            if c < 256:
                out.append(c)
                ring[rp] = c
                rp = (rp + 1) & 0xFFF
            else:
                i = 0
                for _ in range(8):
                    i = i << 1 | bit()
                cc = _LH_DC[i] << 6
                for _ in range(_LH_DL[i] - 2):
                    i = i << 1 | bit()
                s = (rp - (cc | (i & 63)) - 1) & 0xFFF
                for k in range(c - 255 + _LH_TH):
                    v = ring[(s + k) & 0xFFF]
                    out.append(v)
                    ring[rp] = v
                    rp = (rp + 1) & 0xFFF
    except IndexError:
        return None, n
    if len(out) != size:
        return None, st[0]
    return (bytes(out), st[0] - o), st[0]


def lh_encode(data):
    data = bytes(data)
    n = len(data)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65 535 байтів.')
    base = _LH_N - _LH_F
    buf = b' ' * base + data
    L = len(buf)
    head = {}
    prev = [-1] * L

    def ins(i):
        if i + 3 <= L:
            k = buf[i:i + 3]
            prev[i] = head.get(k, -1)
            head[k] = i

    def find(i):
        if i + 3 > L:
            return 0, 0
        best = bd = 0
        j = head.get(buf[i:i + 3], -1)
        lim = min(_LH_F, L - i)
        tries = 0
        while j >= 0 and i - j <= 4096 and tries < 512:
            if best == 0 or buf[j + best] == buf[i + best]:
                k = 0
                while k < lim and buf[j + k] == buf[i + k]:
                    k += 1
                if k > best:
                    best, bd = k, i - j
                    if k == lim:
                        break
            j = prev[j]
            tries += 1
        return best, bd
    for i in range(base):
        ins(i)
    toks = []
    i = base
    while i < L:
        ml, d = find(i)
        if ml >= 3:
            ins(i)
            if i + 1 < L:
                m2, _d2 = find(i + 1)
                if m2 > ml + 1:
                    toks.append(buf[i])
                    i += 1
                    continue
            toks.append((ml, d))
            for k in range(i + 1, i + ml):
                ins(k)
            i += ml
        else:
            ins(i)
            toks.append(buf[i])
            i += 1
    if len(toks) >= 0x8000 - _LH_NCH:
        raise ValueError('Дані надто погано стискаються: гра не розпакує стільки символів.')
    m = _LHModel()
    prnt, upd, T, R = m.prnt, m.update, _LH_T, _LH_R
    out = bytearray((n >> 8, n & 255))
    acc = nb = 0
    bits = []
    for t in toks:
        c = t if isinstance(t, int) else t[0] - _LH_TH + 255
        k = prnt[c + T]
        code = []
        while True:
            code.append(k & 1)
            k = prnt[k]
            if k == R:
                break
        bits.extend(reversed(code))
        upd(c)
        if not isinstance(t, int):
            v, w = _LH_PT[t[1] - 1]
            bits.extend((v >> s) & 1 for s in range(w - 1, -1, -1))
    bits.extend([0] * (-len(bits) % 8))
    for g in range(0, len(bits), 8):
        b = 0
        for x in bits[g:g + 8]:
            b = b << 1 | x
        out.append(b)
    return bytes(out)


def _lh_abs_refs(r, v):
    """Вказівники в коді: інструкція з абсолютною адресою-джерелом (LEA, MOVE.W …)."""
    a = v.to_bytes(4, 'big')
    res = []
    p = r.find(a, 2)
    while p >= 0:
        if not p & 1 and (r[p - 1] & 0x3F) == 0x39:
            res.append(p)
        p = r.find(a, p + 1)
    return res


def lh_scan(rom):
    r = bytes(rom)
    m = _LH_SIG.search(r)
    if not m:
        return []
    n = len(r)
    ent = r.rfind(b'\x4e\x75', 0, m.start()) + 2
    calls = []
    for mm in _re.finditer(rb'\x4e\xb9(....)|\x61\x00(..)', r, _re.S):
        p = mm.start()
        if mm.group(1):
            t = struct.unpack('>I', mm.group(1))[0]
        else:
            t = p + 2 + struct.unpack('>h', mm.group(2))[0]
        if t == ent:
            calls.append(p)

    def helper(t):
        return any(c - 0x30 <= t <= c for c in calls)
    cache = {}

    def dec(v):
        if v not in cache:
            x = _lh_cached(r, v)
            cache[v] = x if x and x[1] < len(x[0]) else None
        return cache[v]
    refs = {}
    for mm in _re.finditer(rb'\x41\xf9(....)', r, _re.S):
        v = struct.unpack('>I', mm.group(1))[0]
        if v >= n or v & 1 or mm.start() & 1:
            continue
        q = mm.end()
        for k in range(q, q + 14, 2):
            w = r[k:k + 2]
            if w == b'\x61\x00':
                t = k + 2 + struct.unpack('>h', r[k + 2:k + 4])[0]
            elif w == b'\x4e\xb9':
                t = struct.unpack('>I', r[k + 2:k + 6])[0]
            else:
                continue
            if helper(t) and dec(v):
                refs.setdefault(v, set()).add(mm.start() + 2)
            break
    for p in range(0, n - 20, 2):
        vs = struct.unpack_from('>5I', r, p)
        if any(v >= n or v & 1 or v <= p for v in vs) or len(set(vs)) != 5:
            continue                       # дані рівнів лежать після описів
        if all(dec(v) and not len(dec(v)[0]) & 1 for v in vs[1:4]):
            for k, v in enumerate(vs[1:4]):
                refs.setdefault(v, set()).add(p + 4 + 4 * k)
    res = []
    end = 0
    for v in sorted(refs):
        if v < end:
            continue
        x = dec(v)
        rf = refs[v] | set(_lh_abs_refs(r, v))
        res.append([v, len(x[0]), x[1], 'lalh', {'refs': tuple(sorted(rf))}])
        end = v + x[1]
    return res


class LucasLZHFmt(MDGameBigFmt):
    """Вказівники — у коді й описах рівнів; Rozpack переписує їх при перенесенні."""

    def pointers(self, app, e):
        m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
        a = e[0].to_bytes(4, 'big')
        return [p for p in m.get('refs', ()) if bytes(app.rom[p:p + 4]) == a]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Адреса блоку має бути парною.', True)
        if tgt != dlg.entry[0] and not self.pointers(dlg.app, dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def reprobe(self, app, e):
        x = lh_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'lalh', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = lh_decode(app.rom, target)
        if not x:
            return []
        m = dict(entry[4] or {})
        m['refs'] = tuple(ptrs or m.get('refs', ()))
        return [[target, len(x[0]), x[1], 'lalh', m]]


# =====================================================================
#  Підключення до Rozpack
# =====================================================================

# =====================================================================
#  Metal Warriors (SNES): LZSS ($80:A946) — [u16 к-сть стиснених байтів] + байт-прапорці (молодший біт першим):
#  1 — байт як є, 0 — 2 байти: адреса в кільці 4 КБ (заповнене 20h, запис з FEEh) і довжина 3–18.
#  Адреси: у скриптах завантаження (команда 21h: [адреса][банк][00][куди]), у записах рівнів (банк $9F)
#  і в коді (LDA #адреса / PHA / LDA #банк / … / JSL розпаковувач). Блоки лежать щільно один за одним.
# =====================================================================
_MW_SIG = _re.compile(rb'\xa9\x20\x20\x8f(..)([\x7e\x7f])\xa9\xed\x0f\xa2\1\xa0..\x54\2\2', _re.S)

def mw_decode(r, p, maxo=0x20000, strict=False):
    """(дані, кінець) або None. [u16 к-сть стиснених байтів] + LZSS (кільце 4 КБ, 20h, FEEh)."""
    try:
        n = r[p] | r[p + 1] << 8
        if n == 0: return None
        q = p + 2; end = q + n
        if end > len(r): return None
        ring = bytearray(b'\x20' * 4096); rp = 0xFEE
        out = bytearray()
        while q < end:
            f = r[q]; q += 1
            for k in range(8):
                if q >= end: break
                if f >> k & 1:
                    v = r[q]; q += 1
                    out.append(v); ring[rp] = v; rp = (rp + 1) & 0xFFF
                else:
                    if q + 1 >= end: return None
                    b0 = r[q]; b1 = r[q + 1]; q += 2
                    s = b0 | (b1 & 0xF0) << 4
                    if strict and len(out) < 4078 and (s - 0xFEE) % 4096 + (b1 & 15) + 3 > len(out):
                        return None             # копія з ще не записаної частини кільця
                    for t in range((b1 & 15) + 3):
                        v = ring[(s + t) & 0xFFF]
                        out.append(v); ring[rp] = v; rp = (rp + 1) & 0xFFF
                if len(out) > maxo: return None
        return bytes(out), end
    except IndexError:
        return None


def mw_encode(data):
    d = bytes(data); n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    P = 4078                                   # початок кільця заповнено пробілами (20h)
    V = b'\x20' * P + d
    head = {}
    best = [None] * n
    for k in range(P - 2):                      # пробіли — теж можливе джерело копії
        head.setdefault(V[k:k + 3], []).append(k)
    for i in range(n):
        ii = P + i
        lim = min(18, n - i)
        if lim >= 3:
            key = V[ii:ii + 3]
            lst = head.get(key)
            bl = 0; bj = 0
            if lst:
                cnt = 0
                for j in reversed(lst):
                    if ii - j > 4078: break
                    cnt += 1
                    if cnt > 256: break
                    if bl and (bl >= lim or V[j + bl] != V[ii + bl]): continue
                    L = 3
                    while L < lim and V[j + L] == V[ii + L]: L += 1
                    if L > bl:
                        bl, bj = L, j
                        if L == lim: break
            if bl >= 3: best[i] = (bl, bj)
        if ii + 3 <= len(V):
            head.setdefault(V[ii:ii + 3], []).append(ii)
    INF = 1 << 60
    cost = [INF] * (n + 1); how = [0] * (n + 1); cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]; h = 1
        if best[i]:
            for L in range(3, best[i][0] + 1):
                v = 17 + cost[i + L]
                if v < c: c, h = v, L
        cost[i] = c; how[i] = h
    out = bytearray(); i = 0
    while i < n:
        fp = len(out); out.append(0); f = 0
        for k in range(8):
            if i >= n: break
            L = how[i]
            if L == 1:
                f |= 1 << k; out.append(d[i]); i += 1
            else:
                j = best[i][1]                  # позиція у V → слот кільця
                s = (j - P + 0xFEE) & 0xFFF
                out += bytes((s & 255, ((s >> 8) << 4) | (L - 3)))
                i += L
        out[fp] = f
    if len(out) > 0xFFFF:
        raise ValueError('Стиснені дані задовгі.')
    return bytes((len(out) & 255, len(out) >> 8)) + bytes(out)



def _mw_off(a, b, hdr):
    return ((b & 0x7F) << 15 | (a & 0x7FFF)) + hdr if a >= 0x8000 else None


def mw_scan(rom):
    r = bytes(rom)
    sm = _MW_SIG.search(r, 0, min(len(r), 0x40000))
    if not sm:
        return []
    hdr = snes_copier_header(r)
    sig_a = ((sm.start() - hdr) >> 15) << 16 | 0x8000 | ((sm.start() - hdr) & 0x7FFF)
    cache = {}

    gp = sm.group(2) == b'\x7f'                  # Ghoul Patrol: кільце в $7F, блоки не лише з тайлами

    def ok(o):
        if o not in cache:
            x = mw_decode(r, o, 0x10000) if o is not None and o + 2 < len(r) else None
            cache[o] = x if x and len(x[0]) >= 32 and (gp or not len(x[0]) & 31) and \
                (x[1] - 1 - hdr) >> 15 == (o - hdr) >> 15 else None
        return cache[o]
    refs = {}
    strong = set()
    for m in _re.finditer(rb'\x21\x00(..)([\x80-\xbf])\x00', r, _re.S):     # скрипти: команда 21h
        o = _mw_off(m.group(1)[0] | m.group(1)[1] << 8, m.group(2)[0], hdr)
        if ok(o):
            refs.setdefault(o, []).append(('t', m.start() + 2, 0))
            strong.add(o)
    for m in _re.finditer(rb'\xa9(..)\x48\xa9([\x80-\xbf])\x00\xa2..\xa0..\x22(...)', r, _re.S):
        t = int.from_bytes(m.group(3), 'little') & 0x7FFFFF
        if not 0 <= (sig_a & 0x7FFFFF) - t <= 0x20:     # JSL саме на розпаковувач
            continue
        o = _mw_off(m.group(1)[0] | m.group(1)[1] << 8, m.group(2)[0], hdr)
        if ok(o):
            refs.setdefault(o, []).append(('c', m.start() + 1, m.start() + 5))
            strong.add(o)
    if gp:
        # Ghoul Patrol: таблиці 4-байтових адрес [адреса][банк][00] — беремо записи, що стоять поруч
        # з іншими такими ж записами, або адреси, які трапляються кілька разів
        cand = {}
        for m in _re.finditer(rb'(?=(..)([\x80-\x9f])\x00)', r, _re.S):
            o = _mw_off(m.group(1)[0] | m.group(1)[1] << 8, m.group(2)[0], hdr)
            if o is not None and ok(o):
                cand[m.start()] = o
        cnt = {}
        for p, o in cand.items():
            cnt[o] = cnt.get(o, 0) + 1
        for p, o in cand.items():
            if cnt[o] > 1 or p + 4 in cand or p - 4 in cand:
                refs.setdefault(o, []).append(('t', p, 0))
                strong.add(o)
    # записи рівнів у банку $9F: [адреса][банк][00]
    lo, hi = 0x1F * 0x8000 + hdr, 0x20 * 0x8000 + hdr
    for m in _re.finditer(rb'(?=(..)([\x80-\xbf])\x00)', r[lo:hi], _re.S):
        o = _mw_off(m.group(1)[0] | m.group(1)[1] << 8, m.group(2)[0], hdr)
        x = ok(o)
        if x and (o in strong or len(x[0]) >= 2048):
            refs.setdefault(o, []).append(('t', lo + m.start(), 0))
            strong.add(o)
    acc = set(strong)
    todo = list(acc)
    while todo:
        o = todo.pop()
        e = cache[o][1]
        if e not in acc and ok(e):
            acc.add(e)
            todo.append(e)
    res = []
    last = -1
    for o in sorted(acc):
        if o < last:
            continue
        x = cache[o]
        res.append([o, len(x[0]), x[1] - o, 'mwlz', {'refs': tuple(refs.get(o, ()))}])
        last = x[1]
    return res


class MWFmt(Fmt):
    """Metal Warriors: адреси блоків у скриптах, записах рівнів і коді; блок можна перенести в межах 32-КБ банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4]['refs'] if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def bank_size(self, dlg):
        return 0x8000

    def pack_for(self, rom, e, data):
        return mw_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Вказівника на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        o = target - snes_copier_header(app.rom)
        a = 0x8000 | (o & 0x7FFF)
        b = 0x80 | (o >> 15)
        n = 0
        for k, p, q in self._refs(entry):
            if p not in ptrs:
                continue
            app.rom[p] = a & 0xFF
            app.rom[p + 1] = a >> 8
            if k == 't':
                app.rom[p + 2] = b
            else:
                app.rom[q] = b
            n += 1
        return n

    def reprobe(self, app, e):
        x = mw_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1] - e[0], 'mwlz', e[4]] if x else None

    REPROBE_KEEP_OFF = False

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = mw_decode(app.rom, target)
        return [[target, len(x[0]), x[1] - target, 'mwlz', entry[4]]] if x else []


def detect(rom, platform):
    if platform == 'md':
        return _LH_SIG.search(bytes(rom)) is not None
    if platform != 'snes':
        return False
    hdr = snes_copier_header(rom)
    return bool(phlz_dir(rom)) or _ssw_has(rom) or _MW_SIG.search(bytes(rom), 0, min(len(rom), 0x40000)) is not None


def scan_tables(rom, platform):
    if platform == 'snes':
        return mw_scan(rom)
    return lh_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    if platform != 'snes':
        return []
    return phlz_scan(rom) or ssw_scan(rom)


def unpack(rom, e):
    if e[3] == 'mwlz':
        x = mw_decode(rom, e[0])
        return (x[0], x[1] - e[0]) if x else None
    if e[3] == 'lalh':
        return lh_decode(rom, e[0])
    if e[3] == 'sswlz':
        return ssw_decode(rom, e[0])
    if e[3] == 'sswdr':
        return ssd_decode(rom, e)
    return phlz_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'mwlz':
        return mw_encode(data)
    if kind == 'lalh':
        return lh_encode(data)
    if kind == 'sswlz':
        return ssw_encode(data)
    if kind == 'sswdr':
        return ssd_encode(data, meta)
    return phlz_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    if kind == 'mwlz':
        r = mw_decode(rom, off)
        return (len(r[0]), r[1] - off) if r else None
    if kind == 'lalh':
        r = lh_decode(rom, off)
        return (len(r[0]), r[1]) if r else None
    if kind == 'sswdr':
        return None
    r = ssw_decode(rom, off, max(max_size, 0x10000)) if kind == 'sswlz' else phlz_decompress(rom, off)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'phlz': PHLZFmt, 'sswlz': SSWFmt, 'sswdr': SSDFmt, 'lalh': LucasLZHFmt, 'mwlz': MWFmt}
