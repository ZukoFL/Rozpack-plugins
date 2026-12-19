# -*- coding: utf-8 -*-
"""Плагін Rozpack. Nintendo (формати окремих ігор): Super Mario Kart, Nintendo LZ2 у варіанті Zelda: A Link to the Past,
Nintendo RLE (Wario Land II/3), тайлсети Wario Land, рівні Super Mario Land 2. Поширені Nintendo LZ2/LZ5 вбудовані в Rozpack.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Nintendo (ігри)'
PLATFORMS = ('snes', 'gb')
ORDER = 40
FORMATS = {'smk': 'Nintendo LZ (SNES)', 'lz2z': 'Nintendo LZ2 (LE)', 'nrle': 'Nintendo RLE (GB)', 'wl1t': 'Nintendo RLE тайлсетів (GB)', 'sml2': 'Nintendo RLE рівнів (GB)', 'dk94': 'Nintendo LZSS (Donkey Kong, GB)', 'gwlz': 'Nintendo LZSS (Game & Watch Gallery 1–3)'}


# =====================================================================
#  SNES: Super Mario Kart (C4:DF48). Команда = 3 старші біти, довжина = 5 молодших + 1
#  (E0: довга форма, 10 біт довжини): 00 байти як є, 20 заповнення, 40 два байти по черзі,
#  60 зростаючі байти, 80/A0 копія з адреси від початку виводу (A0 — з інверсією),
#  C0/E0 копія на 1–255 байт назад (E0 — з інверсією), FF — кінець. Блок — у межах банку.
#  Посилання: LDY #адреса / LDA #банк / LDX #куди / JSL і таблиці по 3 байти.
# =====================================================================
_SMK_SIG = _re.compile(rb'\xc9\xff\xf0.\x29\xe0\xc9\xe0\xd0.\xa5.\x0a\x0a\x0a\x29\xe0', _re.S)

_SMK_ENTRY = _re.compile(rb'\x86\x0e\x84\x10\x8b\xe2\x20\x48\xc2\x20\xab\x20..\xab\x6b', _re.S)

def smk_decompress(rom, off, max_out=0x10000):
    """Super Mario Kart (C4:DF48). Повертає (дані, стиснений_розмір) або None."""
    n = len(rom)
    bank_end = (off | 0xFFFF) + 1
    p = off
    out = bytearray()
    try:
        while True:
            if p >= bank_end:
                return None
            b = rom[p]
            p += 1
            if b == 0xFF:
                return bytes(out), p - off
            if b & 0xE0 == 0xE0:
                cmd = (b << 3) & 0xE0
                ln = (((b & 3) << 8) | rom[p]) + 1
                p += 1
            else:
                cmd = b & 0xE0
                ln = (b & 0x1F) + 1
            if cmd == 0x00:
                out += rom[p:p + ln]
                if p + ln > bank_end:
                    return None
                p += ln
            elif cmd == 0x20:
                out += bytes((rom[p],)) * ln
                p += 1
            elif cmd == 0x40:
                a, c = rom[p], rom[p + 1]
                p += 2
                out += (bytes((a, c)) * ((ln + 1) // 2))[:ln]
            elif cmd == 0x60:
                v = rom[p]
                p += 1
                out += bytes(((v + i) & 0xFF) for i in range(ln))
            else:
                inv = 0xFF if cmd & 0x20 else 0
                if cmd < 0xC0:
                    s = rom[p] | (rom[p + 1] << 8)
                    p += 2
                else:
                    s = len(out) - rom[p]
                    p += 1
                if s < 0 or s >= len(out):
                    return None
                for i in range(ln):
                    if s + i >= len(out):
                        return None
                    out.append(out[s + i] ^ inv)
            if len(out) > max_out:
                return None
    except IndexError:
        return None

def _smk_lcp(data, j, i, lim):
    if data[j:j + lim] == data[i:i + lim]:
        return lim
    lo, hi = 0, lim
    while hi - lo > 1:
        m = (lo + hi) >> 1
        if data[j + lo:j + m] == data[i + lo:i + m]:
            lo = m
        else:
            hi = m
    return lo

def smk_compress(data):
    data = bytes(data)
    n = len(data)
    MAXL = 1024
    INF = 1 << 60
    cost = [INF] * (n + 1)
    back = [None] * (n + 1)
    cost[0] = 0
    head = {}
    prev = [-1] * n
    run = [0] * (n + 1)          # довжина серії однакових байтів від i
    for i in range(n - 1, -1, -1):
        run[i] = run[i + 1] + 1 if i + 1 < n and data[i + 1] == data[i] else 1
    carry = None

    def hc(k):
        return 1 if k <= 32 else 2
    for i in range(n):
        c0 = cost[i]
        if c0 < INF:
            def relax(k, c, ch):
                if c0 + c < cost[i + k]:
                    cost[i + k] = c0 + c
                    back[i + k] = (k, ch)
            for k in range(1, min(32, n - i) + 1):
                relax(k, 1 + k, ('raw',))
            if n - i > 32:
                k = min(MAXL, n - i)
                relax(k, 2 + k, ('raw',))
            r = min(run[i], MAXL)
            if r >= 2:
                for k in {2, min(r, 32), r}:
                    if k >= 2:
                        relax(k, hc(k) + 1, ('fill',))
            if i + 2 < n:
                a, b = data[i], data[i + 1]
                k = 2
                while i + k < n and k < MAXL and data[i + k] == (a if k % 2 == 0 else b):
                    k += 1
                if k >= 3:
                    for kk in {3, min(k, 32), k}:
                        relax(kk, hc(kk) + 2, ('word',))
                k = 1
                while i + k < n and k < MAXL and data[i + k] == (data[i] + k) & 0xFF:
                    k += 1
                if k >= 3:
                    for kk in {3, min(k, 32), k}:
                        relax(kk, hc(kk) + 1, ('inc',))
            # копії
            cands = []
            if carry and carry[1] - 1 >= 40:
                carry = (carry[0] + 1, carry[1] - 1)
                cands = [carry]
            elif i + 3 <= n:
                j = head.get(data[i:i + 3], -1)
                lim = min(MAXL, n - i)
                bl = 2
                tries = 0
                while j >= 0 and tries < 48:
                    if bl < lim and data[j + bl] == data[i + bl]:
                        l = _smk_lcp(data, j, i, lim)
                        if l > bl:
                            cands.append((j, l))
                            bl = l
                            if l == lim:
                                break
                    elif i - j <= 255 and bl >= 3:
                        pass
                    j = prev[j]
                    tries += 1
                carry = cands[-1] if cands else None
            for j, l in cands:
                rel = i - j <= 255
                base = 1 if rel else 2
                ks = range(3, l + 1) if l <= 36 else list(range(3, 34)) + [l]
                for k in ks:
                    relax(k, hc(k) + base, ('rel', i - j) if rel else ('abs', j))
        if i + 3 <= n:
            key = data[i:i + 3]
            prev[i] = head.get(key, -1)
            head[key] = i
    ops = []
    i = n
    while i > 0:
        k, ch = back[i]
        ops.append((i - k, k, ch))
        i -= k
    ops.reverse()
    out = bytearray()

    def hdr(cmd, k):
        if k <= 32:
            out.append(cmd | (k - 1))
        else:
            out.append(0xE0 | (cmd >> 3) | ((k - 1) >> 8))
            out.append((k - 1) & 0xFF)
    for pos, k, ch in ops:
        t = ch[0]
        if t == 'raw':
            hdr(0x00, k)
            out += data[pos:pos + k]
        elif t == 'fill':
            hdr(0x20, k)
            out.append(data[pos])
        elif t == 'word':
            hdr(0x40, k)
            out += data[pos:pos + 2]
        elif t == 'inc':
            hdr(0x60, k)
            out.append(data[pos])
        elif t == 'abs':
            hdr(0x80, k)
            out += bytes((ch[1] & 0xFF, ch[1] >> 8))
        else:
            hdr(0xC0, k)
            out.append(ch[1])
    out.append(0xFF)
    return bytes(out)

_SMK_CACHE = [None, None]

def smk_refs(rom):
    """[(молодший байт адреси, байт банку, блок, вид)]; C — код, T — таблиця."""
    if not _SMK_SIG.search(rom):
        return []
    key = (len(rom), zlib.crc32(rom))
    if _SMK_CACHE[0] == key:
        return list(_SMK_CACHE[1])
    hdr = snes_copier_header(rom)
    hi = snes_is_hirom(rom)
    n = len(rom)
    entries = []
    for m in _SMK_ENTRY.finditer(rom):
        a = m.start() - hdr
        bk = (a >> 16) if hi else (a // 0x8000)
        ad = (a & 0xFFFF) if hi else 0x8000 + a % 0x8000
        entries.append((ad, bk & 0x3F))
    out = []
    if not entries:
        _SMK_CACHE[:] = [key, out]
        return []
    jsl = b'(?:' + b'|'.join(_re.escape(bytes((0x22, ad & 0xFF, ad >> 8))) + b'[' + bytes((bk, bk | 0x40, bk | 0x80, bk | 0xC0)) + b']'
                             for ad, bk in entries) + b')'

    def tgt(bk, lo, hi_):
        o = lorom_to_off(lo | (hi_ << 8) | (bk << 16), hdr, hi)
        return o if o is not None and o < n else None
    memo = {}

    def ok(o):
        if o not in memo:
            r = smk_decompress(rom, o)
            memo[o] = len(r[0]) if r else -1
        return memo[o] >= 16
    for m in _re.finditer(rb'\xa0(..)\xa9(.)\x00\xa2..' + jsl, rom, _re.S):
        o = tgt(m.group(2)[0], m.group(1)[0], m.group(1)[1])
        if o is not None and ok(o):
            out.append((m.start() + 1, m.start() + 4, o, 'C'))
    for m in _re.finditer(rb'\xa9(.)\x00\xa0(..)\xa2..' + jsl, rom, _re.S):
        o = tgt(m.group(1)[0], m.group(2)[0], m.group(2)[1])
        if o is not None and ok(o):
            out.append((m.start() + 4, m.start() + 1, o, 'C'))
    tabs = set()
    for m in _re.finditer(rb'\xbc(..)\xbd(..)\x29\xff\x00\xa2..' + jsl, rom, _re.S):
        a = m.group(1)[0] | (m.group(1)[1] << 8)
        b = m.group(2)[0] | (m.group(2)[1] << 8)
        if b == a + 2:
            cb = (m.start() - hdr) >> 16 if hi else (m.start() - hdr) // 0x8000
            t = tgt(cb, a & 0xFF, a >> 8)
            if t is not None:
                tabs.add(t)
    for m in _re.finditer(rb'\xbf(..)(.)\xa8\xbf(..)\2\x29\xff\x00\xa2..' + jsl, rom, _re.S):
        a = m.group(1)[0] | (m.group(1)[1] << 8)
        b = m.group(3)[0] | (m.group(3)[1] << 8)
        if b == a + 2:
            t = tgt(m.group(2)[0], a & 0xFF, a >> 8)
            if t is not None:
                tabs.add(t)
    for t in sorted(tabs):
        q = t
        while q + 3 <= n:
            o = tgt(rom[q + 2], rom[q], rom[q + 1])
            if o is None or not ok(o):
                break
            out.append((q, q + 2, o, 'T'))
            q += 3
    _SMK_CACHE[:] = [key, out]
    return list(out)

def smk_scan(rom):
    res = {}
    for _lo, _bk, o, _k in smk_refs(rom):
        if o not in res:
            r = smk_decompress(rom, o)
            if r:
                res[o] = [o, len(r[0]), r[1], 'smk', None]
    return sorted(res.values(), key=lambda e: e[0])

# =====================================================================
#  Game Boy Color: Nintendo RLE (Wario Land 3). Команди до байта 00: 01–7F n v — n разів байт v;
#  80–FF — (c & 7F) байтів як є. Адресу блоку задано в коді: LD HL,адреса / LD BC,куди / CALL розпаковувач,
#  банк — той самий, де код, тож переносити блок можна лише в межах свого банку.
# =====================================================================
_NRLE_SIG = bytes.fromhex('2aa7281acb7f200b572a5f7b02031520fa18ede67f572a02031520fa18e2c9')

def nrle_stream(rom, p, max_out=0x10000):
    out = bytearray()
    n = len(rom)
    try:
        while True:
            c = rom[p]
            p += 1
            if c == 0:
                break
            if c < 0x80:
                out += bytes((rom[p],)) * c
                p += 1
            else:
                k = c & 0x7F
                if p + k > n:
                    return None
                out += rom[p:p + k]
                p += k
            if len(out) > max_out:
                return None
    except IndexError:
        return None
    return bytes(out), p

def nrle_decompress(rom, off, max_out=0x10000):
    r = nrle_stream(rom, off, max_out)
    return (r[0], r[1] - off) if r else None

def nrle_pack(data):
    data = bytes(data)
    n = len(data)
    run = [1] * (n + 1)
    for i in range(n - 2, -1, -1):
        run[i] = run[i + 1] + 1 if data[i] == data[i + 1] else 1
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 1
    for i in range(n - 1, -1, -1):
        b, h = INF, None
        for k in range(1, min(127, n - i) + 1):
            v = 1 + k + cost[i + k]
            if v < b:
                b, h = v, ('l', k)
        for k in range(2, min(127, run[i]) + 1):
            v = 2 + cost[i + k]
            if v < b:
                b, h = v, ('r', k)
        cost[i], how[i] = b, h
    out = bytearray()
    i = 0
    while i < n:
        op, k = how[i]
        if op == 'l':
            out.append(0x80 | k)
            out += data[i:i + k]
        else:
            out += bytes((k, data[i]))
        i += k
    out.append(0)
    return bytes(out)

def nrle_compress(data):
    if not data:
        raise ValueError('Порожні дані.')
    return nrle_pack(data)

_NRLE_SIG1 = bytes.fromhex('2ab7c8cb7f200b572a5f7b02031520fa18eee67f572a02031520fa18e3')   # Wario Land (GB)

_NRLE_SIG2 = _re.compile(rb'\x2a[\xa7\xb7]\xc8\xcb\x7f\x20\x0b\x57\x2a\x5f\x7b\x02\x03\x15\x20\xfa\x18\xee'
                         rb'\xe6\x7f\x57\x2a\x02\x03\x15\x20\xfa\x18\xe3')     # Wario Land, Tetris DX

def nrle_entries(rom):
    """{адреса входу: обгортка з банком в A?} — сам розпаковувач, входи з вибором банку VRAM
    (XOR A / LD A,1; LDH ($4F),A перед ним) і обгортки, що вмикають банк ROM з A (Tetris DX)."""
    ents = {}
    i = rom.find(_NRLE_SIG)
    if 0 <= i < 0x4000:
        ents[i] = False
    for m in _NRLE_SIG2.finditer(rom, 0, 0x4000):
        b = m.start()
        ents[b] = False
        if rom[b - 4:b] == b'\x3e\x01\xe0\x4f':
            ents[b - 4] = False
            if rom[b - 9:b - 6] == b'\xaf\xe0\x4f' and rom[b - 6] == 0x18:
                ents[b - 9] = False
    for m in _re.finditer(rb'\xe0\xfe\xf0\xfd\xf5\xf0\xfe\xe0\xfd\xea\x00\x21\xcd(..)', rom[:0x4000], _re.S):
        if int.from_bytes(m.group(1), 'little') in ents:
            ents[m.start()] = True
    return ents

def nrle_sites(rom):
    """{файлова адреса блоку: [позиції операнда LD HL,…]} за викликами розпаковувача."""
    rom = bytes(rom)
    ents = nrle_entries(rom)
    if not ents:
        return {}
    res = {}
    for m in _re.finditer(rb'(\x3e.)?\x21(..)\x01..[\xcd\xc3](..)', rom, _re.S):
        t = int.from_bytes(m.group(3), 'little')
        if t not in ents:
            continue
        p = m.start(2) - 1
        hl = int.from_bytes(m.group(2), 'little')
        if ents[t]:
            if not m.group(1):
                continue
            bank = m.group(1)[1]
        else:
            bank = p // 0x4000
        if hl < 0x4000:
            src = hl
        elif hl < 0x8000 and bank:
            src = bank * 0x4000 + hl - 0x4000
        else:
            continue
        res.setdefault(src, []).append(p + 1)
    return res

_NRLE_BODY = _NRLE_SIG[:-1]

def nrle_banked_scan(rom):
    """Wario Land II: той самий RLE, але обгортка сама вмикає банк зі змінної в RAM
    (LD A,банк / LD (змінна),A / CALL обгортка). Адреси беремо з усіх 16-бітних операндів у банках
    з викликами, лишаємо потоки, що дають ціле число по $200 байт (тайли, карти 32×32),
    і йдемо ланцюжком: блоки лежать один за одним. Записи — без вказівників, лише на місце."""
    rom_b = bytes(rom)
    i = rom_b.find(_NRLE_BODY)
    if i < 11 or i >= 0x4000 or rom_b[i + len(_NRLE_BODY)] == 0xC9 or rom_b[i - 3:i] != b'\xea\x00\x21' \
            or rom_b[i - 8] != 0xFA:
        return []
    ent = i - 11
    var = rom_b[i - 7:i - 5]
    call = ent.to_bytes(2, 'little')
    banks = {}
    for m in _re.finditer(rb'[\xcd\xc3]' + _re.escape(call), rom_b):
        banks.setdefault(m.start() // 0x4000, set())
    for m in _re.finditer(rb'\x3e(.)\xea' + _re.escape(var), rom_b, _re.S):
        banks.setdefault(m.start() // 0x4000, set()).add(m.group(1)[0])
    nb = len(rom_b) // 0x4000
    acc = {}

    def ok(src):
        r = nrle_decompress(rom_b, src, 0x8000)
        return r if r and len(r[0]) >= 0x200 and len(r[0]) % 0x200 == 0 else None

    for cb, bs in banks.items():
        bs = {b for b in bs | {cb} if 0 < b < nb}
        seg = rom_b[cb * 0x4000:(cb + 1) * 0x4000]
        for m in _re.finditer(rb'[\x21\x01\x11](.)([\x40-\x7f])', seg, _re.S):
            hl = m.group(1)[0] | m.group(2)[0] << 8
            for b in bs:
                src = b * 0x4000 + hl - 0x4000
                if src not in acc:
                    r = ok(src)
                    if r:
                        acc[src] = r
    q = list(acc)
    while q:
        e = q.pop()
        e += acc[e][1]
        if e not in acc:
            r = ok(e)
            if r:
                acc[e] = r
                q.append(e)
    res = []
    last = 0
    for src in sorted(acc):
        if src < last:
            continue
        d, clen = acc[src]
        res.append([src, len(d), clen, 'nrle', None])
        last = src + clen
    return res

def nrle_scan(rom):
    if bytes(rom).find(_NRLE_SIG) < 0:
        banked = nrle_banked_scan(rom)
        if banked or not _NRLE_SIG2.search(bytes(rom), 0, 0x4000):
            return banked
    res = []
    for src, ps in sorted(nrle_sites(rom).items()):
        r = nrle_decompress(rom, src)
        if r and len(r[0]) >= 16:
            res.append([src, len(r[0]), r[1], 'nrle', tuple(ps)])
    return res

def nrle_bank_free(rom, off, need):
    """Вільне місце (FF) у тому ж банку, де блок, — інший банк код гри не побачить."""
    b = off // 0x4000
    lo, hi = b * 0x4000, (b + 1) * 0x4000
    best = None
    for m in _re.finditer(rb'\xff{16,}', bytes(rom[lo:hi])):
        s = lo + m.start() + 2           # відступ: попередній блок може закінчуватися на FF
        if lo + m.end() - s >= need and (best is None or m.end() - m.start() > best[1]):
            best = (s, m.end() - m.start())
    return best[0] if best else None

# =====================================================================
#  Game Boy: RLE рівнів (Super Mario Land 2). Розпаковується рівно 12 КБ ($B000–$DFFF):
#  00–7F — байт як є; 80–FF — байт (c & 7F), далі кількість повторів n; повтор обривається
#  на межі 256 байт. Значення в даних — лише 00–7F. Адреси рівнів — таблиця слів у кожному банку рівнів.
# =====================================================================
_SML2_SIG = bytes.fromhex('1a13cb7f2007227db7281818f3e67f22')

def sml2_stream(rom, p, size=0x3000):
    o = bytearray()
    q = p
    try:
        while len(o) < size:
            a = rom[q]
            q += 1
            o.append(a & 0x7F)
            if not a & 0x80 or len(o) % 256 == 0:
                continue
            n = rom[q] or 256
            q += 1
            for _ in range(n):
                o.append(a & 0x7F)
                if len(o) % 256 == 0:
                    break
        return bytes(o[:size]), q
    except IndexError:
        return None

def sml2_decompress(rom, off):
    r = sml2_stream(rom, off)
    return (r[0], r[1] - off) if r else None

def sml2_scan(rom):
    """Записи [адреса, 12288, стиснено, 'sml2', None]: рівні з таблиць, що йдуть ланцюжком один за одним."""
    rom = bytes(rom)
    if rom.find(_SML2_SIG) < 0:
        return []
    m = _re.search(rb'\x21(..)\xfa..\xe6\x0f\xcb\x27\x5f\x16\x00\x19\x2a\x5f\x7e\x57', rom[:0x4000], _re.S)
    if not m:
        return []
    tab = int.from_bytes(m.group(1), 'little')
    if not 0x4000 <= tab < 0x7FE0:
        return []
    res = []
    for b in range(1, len(rom) // 0x4000):
        t = b * 0x4000 + tab - 0x4000
        ws = sorted({rom[t + 2 * i] | rom[t + 2 * i + 1] << 8 for i in range(16)})
        ws = [w for w in ws if tab < w < 0x8000]
        ends = {}
        for w in ws:
            r = sml2_stream(rom, b * 0x4000 + w - 0x4000)
            if r and (r[1] - 1) // 0x4000 == b:
                ends[w] = r[1] - b * 0x4000 + 0x4000
        def meets(a, w2):
            # потік закінчується там, де починається наступний (або далі лише FF після вставки Rozpack)
            e = ends.get(a)
            return e is not None and e <= w2 and all(x == 0xFF for x in rom[b * 0x4000 + e - 0x4000:b * 0x4000 + w2 - 0x4000])

        chain = [w for i, w in enumerate(ws) if w in ends and
                 ((i + 1 < len(ws) and meets(w, ws[i + 1])) or (i > 0 and meets(ws[i - 1], w)))]
        for w in chain:
            p = b * 0x4000 + w - 0x4000
            res.append([p, 0x3000, ends[w] - w, 'sml2', None])
    return res

def sml2_compress(data):
    d = bytes(data)
    if len(d) != 0x3000:
        raise ValueError('Гра розпаковує рівень рівно в 12288 байт — потрібні дані саме такого розміру.')
    if any(x > 0x7F for x in d):
        raise ValueError('У рівні можуть бути лише значення 00–7F (старший біт — ознака повтору).')
    out = bytearray()
    i = 0
    while i < len(d):
        rem = 256 - i % 256
        k = 1
        while k < rem and i + k < len(d) and d[i + k] == d[i]:
            k += 1
        if k >= 2:
            out += bytes((0x80 | d[i], k - 1))
        else:
            out.append(d[i])
        i += k
    return bytes(out)

# =====================================================================
#  Game Boy: тайлсети Wario Land (Super Mario Land 3). Той самий Nintendo RLE (01–7F n v, 80–FF — байти як є),
#  але розпаковується рівно 6 КБ тайлів $8000–$97FF двома площинами: спершу всі парні байти, далі непарні.
#  Адреса — LD HL,дані / CALL розпаковувач у тому ж банку. Дані в Rozpack — звичайні тайли 2bpp.
# =====================================================================
_WL1T_SIG = bytes.fromhex('0100802ab7c8cb7f2018572a5f7b02030378fe98')

# варіанти розпаковувача (Wario Land II для GB): LD BC,початок / … / CP кінець — інші адреси й розміри
_WL1T_RE = rb'\x01\x00(.)\x2a\xb7\xc8\xcb\x7f\x20\x18\x57\x2a\x5f\x7b\x02\x03\x03\x78\xfe(.)'

def wl1t_stream(rom, p, size=0x1800):
    seq = bytearray()
    q = p
    try:
        while len(seq) < size:
            c = rom[q]
            q += 1
            if c == 0:
                return None
            if c < 0x80:
                seq += bytes((rom[q],)) * c
                q += 1
            else:
                k = c & 0x7F
                if q + k > len(rom):
                    return None
                seq += rom[q:q + k]
                q += k
    except IndexError:
        return None
    seq = seq[:size]
    out = bytearray(size)
    out[0::2] = seq[:size // 2]
    out[1::2] = seq[size // 2:]
    return bytes(out), q

def wl1t_decompress(rom, e):
    off = e[0] if isinstance(e, (list, tuple)) else e
    size = e[4]['size'] if isinstance(e, (list, tuple)) and len(e) > 4 and isinstance(e[4], dict) else 0x1800
    r = wl1t_stream(rom, off, size)
    return (r[0], r[1] - off) if r else None

def wl1t_scan(rom):
    rom = bytes(rom)
    res = {}
    for v in _re.finditer(_WL1T_RE, rom[:0x4000], _re.S):
        i = v.start()
        size = (v.group(2)[0] - v.group(1)[0]) * 0x100
        if not 0 < size <= 0x2000:
            continue
        # точки входу: сам розпаковувач, обгортки в банку 0, що одразу переходять до нього (CALL/JP на
        # початку), і обгортки, що вмикають сталий банк (LDH A,(A4) / PUSH AF / LD A,банк / … / CALL)
        ent = {i: None}
        for m in _re.finditer(rb'[\xcd\xc3]' + _re.escape(i.to_bytes(2, 'little')), rom[:0x4000]):
            ent.setdefault(m.start(), None)
            w = rom.rfind(b'\xf0\xa4\xf5', max(0, m.start() - 12), m.start())
            if w < 0:
                continue
            bk = _re.search(rb'\x3e(.)\xe0\xa4', rom[w:m.start()], _re.S)
            if bk:
                ent[w] = bk.group(1)[0]
            elif rom[w + 3] == 0x78:          # LD A,B — банк передають у B
                ent[w] = 'b'
        for t, fixed in ent.items():
            call = rb'[\xcd\xc3]' + _re.escape(t.to_bytes(2, 'little'))
            sites = []
            if fixed == 'b':
                for m in _re.finditer(rb'\x21(..)\x06(.)' + call, rom, _re.S):
                    sites.append((m.group(2)[0], m.group(1)))
                for m in _re.finditer(rb'\x06(.)\x21(..)' + call, rom, _re.S):
                    sites.append((m.group(1)[0], m.group(2)))
            else:
                found_sites = [(m.start(), m.group(1)) for m in _re.finditer(rb'\x21(..)' + call, rom, _re.S)]
                for m in _re.finditer(rb'\x21(..)\x18(.)', rom, _re.S):
                    j = m.end() + (m.group(2)[0] ^ 0x80) - 0x80
                    if rom[j] in (0xCD, 0xC3) and rom[j + 1:j + 3] == t.to_bytes(2, 'little'):
                        found_sites.append((m.start(), m.group(1)))
                for pos, op in found_sites:
                    b = fixed if fixed is not None else pos // 0x4000
                    if not b:
                        # код у банку 0: банк вмикають кількома командами вище (LD A,банк / LDH (A4),A)
                        bk = list(_re.finditer(rb'\x3e(.)\xe0\xa4', rom[max(0, pos - 12):pos], _re.S))
                        b = bk[-1].group(1)[0] if bk else 0
                    sites.append((b, op))
            for b, op in sites:
                a = int.from_bytes(op, 'little')
                if not b or not 0x4000 <= a < 0x8000:
                    continue
                src = b * 0x4000 + a - 0x4000
                if src in res or src >= len(rom):
                    continue
                r = wl1t_stream(rom, src, size)
                if r and (r[1] - 1) // 0x4000 == b:
                    res[src] = [src, size, r[1] - src, 'wl1t', {'size': size}]
    return [res[k] for k in sorted(res)]

def wl1t_compress(data, meta=None):
    d = bytes(data)
    size = meta['size'] if isinstance(meta, dict) else 0x1800
    if len(d) != size:
        raise ValueError('Гра розпаковує цей блок рівно в %d байт — потрібні дані саме такого розміру.' % size)
    return nrle_pack(d[0::2] + d[1::2])[:-1]   # кінцевий 00 гра не читає

class SMKFmt(Fmt):
    """Nintendo (Super Mario Kart): блок у межах банку, адреса — у коді з окремим байтом банку."""
    SNES_POINTERS = True

    def bank_size(self, dlg):
        return 0x10000 if snes_is_hirom(dlg.app.rom) else 0x8000

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        return sorted({lo for lo, _bk, o, _k in smk_refs(app.rom) if o == e[0]})

    def repoint(self, app, entry, target, ptrs):
        return snes_repoint_banked(app, target, ptrs, {x[0]: x[1] for x in smk_refs(app.rom)})

    def reprobe(self, app, e):
        r = smk_decompress(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'smk', None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        def one(o_):
            r = smk_decompress(app.rom, o_)
            return [o_, len(r[0]), r[1], 'smk', None] if r else None
        return reprobe_olds(entry, target, end, one)

class NintendoRLEFmt(Fmt):
    """Nintendo RLE (Wario Land): у межах свого банку, вказівник — 16-бітна адреса."""

    def in_place(self, dlg):
        return not isinstance(dlg.meta, tuple)

    def dialog_pointers(self, dlg):
        return list(dlg.meta) if isinstance(dlg.meta, tuple) else []

    def end_target(self, dlg):
        t = nrle_bank_free(dlg.app.rom, dlg.entry[0], len(dlg.blob()))
        return t if t is not None else dlg.entry[0]

    def free_target(self, dlg):
        return nrle_bank_free(dlg.app.rom, dlg.entry[0], len(dlg.blob()))

    def target_problem(self, dlg, tgt):
        off = dlg.entry[0]
        if tgt != off and tgt // 0x4000 != off // 0x4000:
            return ('Адреса в іншому банку ROM: код гри вибирає банк сам і там блок не побачить. '
                    'Потрібне місце в банку %02X (%s–%s).' % (off // 0x4000, hx(off // 0x4000 * 0x4000), hx(off // 0x4000 * 0x4000 + 0x3FFF)), True)
        return None

    def go_check(self, dlg, tgt, blob):
        off = dlg.entry[0]
        if tgt != off and tgt // 0x4000 != off // 0x4000:
            return ('Інший банк', 'Блок можна перенести лише в межах його банку ROM (%02X).' % (off // 0x4000))
        return None

    def repoint(self, app, entry, target, ptrs):
        rp = 0
        a = target if target < 0x4000 else 0x4000 + target % 0x4000
        for p in ptrs:
            app.rom[p], app.rom[p + 1] = a & 0xFF, a >> 8
            rp += 1
        return rp



# =====================================================================
#  Game Boy: Donkey Kong (1994). LZSS: байт прапорців (молодший біт першим), 1 — байт як є,
#  0 — два байти c, b: копія (b & 15) + 3 байтів із відстані c | (b >> 4) << 8 назад. Розміру в потоці
#  немає (його дає код, запис або перші 2 байти блоку); гра перевіряє кінець лише після цілої команди.
#  Джерела адрес: записи завантаження по 7 байтів [банк][джерело][куди][розмір | $8000], код
#  (LD HL/LD BC перед CALL розпаковувача), таблиці етапів (карта рівня після заголовка й двох RLE-частин),
#  таблиця об'єктів (кількість тайлів і адреса; адреси від $7E00 — через таблицю варіантів).
#  Вставка лише на місце оригіналу, розмір даних фіксований.
# =====================================================================
_DK94_SIG = bytes.fromhex('e52109c8792278227b2272110000e12a470e08')


def dk94_decode(rom, p, size, strict=True):
    try:
        out = bytearray()
        q = p
        while True:
            fl = rom[q]
            q += 1
            for k in range(8):
                if fl >> k & 1:
                    out.append(rom[q])
                    q += 1
                else:
                    c, b = rom[q], rom[q + 1]
                    q += 2
                    off = c | (b >> 4) << 8
                    s = len(out) - off
                    if strict and (not off or s < 0):
                        return None
                    for j in range((b & 15) + 3):
                        out.append(out[s + j] if 0 <= s + j < len(out) else 0)
                    if strict and len(out) > size:
                        return None            # гра не зупинилася б: копія перескакує кінець
                if len(out) >= size:
                    return bytes(out[:size]), q
    except IndexError:
        return None


def dk94_encode(data, cuts=()):
    """LZSS; копії не перетинають межі cuts (гра розпаковує й коротші префікси цього блоку)."""
    d = bytes(data)
    n = len(d)
    if not n:
        raise ValueError('Порожні дані.')
    stops = sorted(set(c for c in cuts if 0 < c < n))
    nxt = [n] * (n + 1)
    j = 0
    for i in range(n):
        while j < len(stops) and stops[j] <= i:
            j += 1
        nxt[i] = stops[j] if j < len(stops) else n
    chains = {}
    best = [(0, 0)] * n
    for i in range(n):
        if i + 3 <= n:
            key = d[i:i + 3]
            lst = chains.get(key)
            bl = bo = 0
            if lst:
                lim = min(18, nxt[i] - i)
                for jj in reversed(lst[-256:]):
                    off = i - jj
                    if off > 4095:
                        break
                    L = 0
                    while L < lim and d[jj + L] == d[i + L]:
                        L += 1
                    if L > bl:
                        bl, bo = L, off
                        if L == lim:
                            break
            best[i] = (bl, bo)
            chains.setdefault(key, []).append(i)
    INF = 1 << 30
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        h = 0
        bl, bo = best[i]
        for L in range(3, bl + 1):
            if cost[i + L] + 17 < c:
                c, h = cost[i + L] + 17, L
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = 0
    k = 8
    fpos = 0
    while i < n:
        if k == 8:
            fpos = len(out)
            out.append(0)
            k = 0
        L = how[i]
        if not L:
            out[fpos] |= 1 << k
            out.append(d[i])
            i += 1
        else:
            off = best[i][1]
            out += bytes((off & 0xFF, (off >> 8) << 4 | (L - 3)))
            i += L
        k += 1
    return bytes(out)


def dk94_scan(rom):
    r = bytes(rom)
    if r.find(_DK94_SIG) < 0:
        return []
    nb = len(r) // 0x4000

    def F(bk, a):
        return bk * 0x4000 + a - 0x4000

    found = {}

    def add(o, n, why):
        if not 0 < n <= 0x2000 or not 0x4000 <= o < len(r):
            return
        x = dk94_decode(r, o, n)
        # записи шукаємо перебором: випадкові байти теж «розпаковуються», тож для них потрібен
        # розмір, кратний тайлу (16 байтів), і потік не довший за дані більш як на прапорці
        if x and (x[1] - 1) // 0x4000 == o // 0x4000 and (why != 'rec' or (not n % 16 and x[1] - o <= n + n // 8 + 1)):
            e = found.setdefault(o, [set(), set()])
            e[0].add(n)
            e[1].add(why)

    # записи завантаження
    for i in range(len(r) - 7):
        b, sl, sh, dl, dh, zl, zh = r[i:i + 7]
        if not (0 < b < nb and 0x40 <= sh < 0x80 and (0x80 <= dh < 0xA0 or 0xC0 <= dh < 0xE0) and zh & 0x80):
            continue
        src = F(b, sl | sh << 8)
        n = zl | (zh & 0x7F) << 8
        if n:
            add(src, n, 'rec')
        elif src + 2 <= len(r):
            add(src + 2, r[src] | r[src + 1] << 8, 'rec')
    # код: LD HL / LD BC перед викликом, банк — останній LD A,n / RST $10 вище
    dec = r.find(_DK94_SIG)
    for op, tgt in ((0x7F, dec), (0x7B, dec - 4)):
        sig = bytes((0xCD, tgt & 0xFF, tgt >> 8))
        a = r.find(sig, 0, 0x4000)
        while a >= 0:
            win = r[max(0, a - 16):a]
            hl = bc = None
            for k in range(len(win) - 2):
                if win[k] == 0x21:
                    hl = win[k + 1] | win[k + 2] << 8
                if win[k] == 0x01:
                    bc = win[k + 1] | win[k + 2] << 8
            k = r.rfind(b'\xd7', max(0, a - 0x80), a)
            bk = r[k - 1] if k > 1 and r[k - 2] == 0x3E else None
            if hl and bk and 0x4000 <= hl < 0x8000:
                o = F(bk, hl)
                if op == 0x7B:
                    add(o + 2, r[o] | r[o + 1] << 8, 'code')
                elif bc:
                    add(o, bc, 'code')
            a = r.find(sig, a + 1, 0x4000)
    # етапи
    m = _re.search(rb'\x21\x00\x40\x16\x00\xfa..\x5f\x19\x19\x2a\x66\x6f\xcd(..)', r[:0x4000], _re.S)
    if m:
        f = m.group(1)[0] | m.group(1)[1] << 8
        mm = _re.match(rb'\x7b\xfe(.)\xd8\x3e(.)\xd7\x7b\xfe(.)\xd8\x3e(.)\xd7', r[f:f + 14], _re.S)
        k = r.rfind(b'\xd7', max(0, m.start() - 0x40), m.start())
        if mm and k > 1 and r[k - 2] == 0x3E:
            t1, b1, t2, b2 = (mm.group(i)[0] for i in range(1, 5))
            for bk, lo, hi in ((r[k - 1], 0, t1), (b1, t1, t2), (b2, t2, 0x100)):
                for st in range(lo, hi):
                    v = r[F(bk, 0x4000) + 2 * st] | r[F(bk, 0x4000) + 2 * st + 1] << 8
                    if not 0x4000 <= v < 0x8000:
                        break
                    p = F(bk, v)
                    big = r[p]
                    q = p + 5
                    try:
                        for raw, tot in ((0x11, 0x90), (0, 0x40)):
                            if not r[q]:
                                q += 1
                                continue
                            q += raw
                            left = tot
                            while left > 0:
                                x = r[q]
                                q += 1
                                if not x & 0x7F:
                                    break
                                left -= x & 0x7F
                                if x & 0x80:
                                    q += x & 0x7F
                        add(q, 0x380 if big else 0x240, 'stage')
                    except IndexError:
                        pass
    # об'єкти
    m = _re.search(rb'\x21(..)\x11..\x06\x00\x1a\xb7', r[:0x4000], _re.S)
    mb = _re.search(rb'\x3e(.)\xd7\x7c\xfe(.)\x38.\x2a', r[:0x4000], _re.S)
    mt = _re.search(rb'\x3e(.)\xb8\x30.\x3e(.)\xd7\x3e(.)\xb8\x30.\x3e(.)\xd7', r[:0x4000], _re.S)
    if m and mb and mt:
        T = F(1, m.group(1)[0] | m.group(1)[1] << 8)
        b0, hmin = mb.group(1)[0], mb.group(2)[0]
        l1, b1, l2, b2 = (mt.group(i)[0] for i in range(1, 5))
        for ob in range(256):
            v = r[T + 2 * ob] | r[T + 2 * ob + 1] << 8
            if not 0x4000 <= v < 0x8000:
                continue
            rec = F(1, v)
            bank = b0 if ob <= l1 else (b1 if ob <= l2 else b2)
            opts = [(c, r[rec + 6] | r[rec + 7] << 8) for c in (r[rec + 2], r[rec + 3]) if c]
            if r[rec + 10] in (5, 6, 8) and r[rec + 3]:
                opts.append((r[rec + 3], r[rec + 11] | r[rec + 12] << 8))
            for cnt, pp in opts:
                if not 0x4000 <= pp < 0x8000:
                    continue
                if pp >> 8 < hmin:
                    if cnt * 16 >= 0x40:                # менше — гра копіює тайли як є
                        add(F(bank, pp), cnt * 16, 'obj')
                    continue
                e = F(b0, pp)
                bk2, bp = r[e], r[e + 1] | r[e + 2] << 8
                if not (0 < bk2 < nb and 0x4000 <= bp < 0x8000) or cnt * 16 < 0x40:
                    continue
                base = F(bk2, bp)
                first = r[base] | r[base + 1] << 8
                for j in range(min(first // 2, 64)):
                    add(base + (r[base + 2 * j] | r[base + 2 * j + 1] << 8), cnt * 16, 'obj')
    res = []
    taken = []
    for o in sorted(found, key=lambda o: (-max(found[o][0]), o)):
        sizes, why = found[o]
        n = max(sizes)
        x = dk94_decode(r, o, n)
        if not x:
            continue
        a, b = o, x[1]
        if any(a < y and xx < b for xx, y in taken):
            continue
        taken.append((a, b))
        res.append([o, n, b - o, 'dk94', {'n': n, 'cuts': tuple(sorted(sizes - {n}))}])
    res.sort(key=lambda e: e[0])
    return res


class DK94Fmt(Fmt):
    """Donkey Kong (GB): адреси записані в багатьох місцях — вставка лише на місце."""
    WARN_BIGGER = True

    def in_place_err(self, dlg):
        return 'на нього вказують записи завантаження, таблиці етапів і об\'єктів та код гри.'

# =====================================================================
#  Game Boy Color: Game & Watch Gallery 2. LZSS: [розмір (слово LE)] + байт прапорців (молодший біт
#  першим), 1 — байт як є, 0 — [c][b]: довжина (c & 15) + 3, відстань b << 4 | c >> 4 назад; до початку
#  виводу — нулі. Кінець перевіряється після цілої команди.
#  Адреси: код (LD HL / LD C,банк / LD DE / CALL), записи завантаження по 7 байтів [джерело][банк][куди]
#  [розмір із бітом 7], таблиці [адреса][банк]. Вставка лише на місце, розмір даних фіксований.
#  Той самий формат — у Game & Watch Gallery 3.
#  І в першій Game & Watch Gallery (GB): там поле розміру в записах завантаження неточне.
# =====================================================================
_GW_SIG = _re.compile(rb'\x2a\x4f\xe6\x0f(?:\x3c\x3c\x3c|\xc6\x03)\xe0[\xc0\xbd]\x2a\x47')
_GW_ENT = bytes.fromhex('fa0040f579ea0021')      # LD A,($4000); PUSH AF; LD A,C; LD ($2100),A


def _gw_entry(r):
    m = _GW_SIG.search(r, 0, 0x4000)
    if not m:
        return None
    e = r.rfind(_GW_ENT, max(0, m.start() - 0x80), m.start())
    return e if e >= 0 else None


def gw_decode(r,o,strict=False):
    try:
        n=r[o]|r[o+1]<<8
        if not 0<n<=0x4000: return None
        q=o+2;out=bytearray()
        while len(out)<n:
            fl=r[q];q+=1
            for k in range(8):
                if fl>>k&1: out.append(r[q]);q+=1
                else:
                    c,b=r[q],r[q+1];q+=2
                    d=(b<<4)|(c>>4);L=(c&15)+3
                    s=len(out)-d
                    if strict and (d==0 or s<0): return None
                    if d==0: return None
                    for j in range(L): out.append(out[s+j] if s+j>=0 else 0)
                if len(out)>=n: break
        if len(out)!=n: return None
        return bytes(out),q-o
    except IndexError: return None


def gw_encode(data):
    d=bytes(data);n=len(d)
    if not 0 < n <= 0x4000:
        raise ValueError('Розмір даних — від 1 до 16 384 байтів.')
    Z=4096;buf=bytes(Z)+d
    heads={};bl=[0]*n;bd=[0]*n
    # index zero-prefix positions lazily: insert all prefix triples (only zeros key)
    zkey=b'\x00\x00\x00'
    heads[zkey]=list(range(Z-4095,Z-2))
    for p in (Z-2,Z-1):
        heads.setdefault(buf[p:p+3],[]).append(p)
    for i in range(n):
        p=Z+i
        if i+3<=n:
            key=buf[p:p+3];lst=heads.get(key)
            if lst:
                lim=min(18,n-i);b0=0;d0=0
                for s in reversed(lst[-1024:]):
                    dist=p-s
                    if dist>4095: break
                    L=0
                    while L<lim and buf[s+L]==buf[p+L]: L+=1
                    if L>b0: b0,d0=L,dist
                    if L==lim: break
                bl[i],bd[i]=b0,d0
            heads.setdefault(key,[]).append(p)
            if len(heads[key])>1200: del heads[key][:600]
    INF=1<<30;cost=[INF]*(n+1);how=[0]*(n+1);cost[n]=0
    for i in range(n-1,-1,-1):
        c=cost[i+1]+9;h=0
        for L in range(3,bl[i]+1):
            if cost[i+L]+17<c: c,h=cost[i+L]+17,L
        cost[i]=c;how[i]=h
    out=bytearray((n&0xFF,n>>8));i=0;k=8;fp=0
    while i<n:
        if k==8: fp=len(out);out.append(0);k=0
        L=how[i]
        if not L: out[fp]|=1<<k;out.append(d[i]);i+=1
        else:
            dist=bd[i];out+=bytes((((dist&15)<<4)|(L-3),dist>>4));i+=L
        k+=1
    return bytes(out)


def gw_scan(rom):
    r = bytes(rom)
    ent = _gw_entry(r)
    if ent is None:
        return []
    nb = len(r) // 0x4000

    def F(b, a):
        return b * 0x4000 + a - 0x4000
    found = {}
    gb1 = r[0x143] < 0x80                     # перша Game & Watch Gallery (не GBC)

    def add(o, ref):
        if o in found:
            found[o][1].add(ref)
            return
        x = gw_decode(r, o)
        if x and x[1] < len(x[0]) + len(x[0]) // 8 + 4 and (o + x[1] - 1) // 0x4000 == o // 0x4000:
            found[o] = [x, {ref}]
    call = bytes((0xCD, ent & 0xFF, ent >> 8))
    for m in _re.finditer(rb'\x21(..)\x0e(.)\x11..' + _re.escape(call), r, _re.S):
        h = m.group(1)[0] | m.group(1)[1] << 8
        bk = m.group(2)[0]
        if 0x4000 <= h < 0x8000 and 0 < bk < nb:
            add(F(bk, h), m.start())
    # LD HL / LD C, потім JR до спільного LD DE + CALL
    for m in _re.finditer(rb'\x21(..)\x0e(.)\x18(.)', r, _re.S):
        t = m.end() + ((m.group(3)[0] ^ 0x80) - 0x80)
        if r[t:t + 1] != b'\x11' or r[t + 3:t + 6] != call:
            continue
        h = m.group(1)[0] | m.group(1)[1] << 8
        bk = m.group(2)[0]
        if 0x4000 <= h < 0x8000 and 0 < bk < nb:
            add(F(bk, h), m.start())
    for i in range(len(r) - 7):
        sl, sh, bk, dl, dh, a, b = r[i:i + 7]
        if not (0x40 <= sh < 0x80 and 0 < bk < nb and (0x80 <= dh < 0xA0 or 0xC0 <= dh < 0xE0)):
            continue
        if not (a | b) & 0x80:
            continue
        o = F(bk, sl | sh << 8)
        x = gw_decode(r, o)
        if not x:
            continue
        n = len(x[0])
        if b & 0x80:                              # [розмір LE | $8000]
            ok = -64 <= ((b & 0x7F) << 8 | a) - n <= 0x400
            if not ok and gb1 and 0x80 <= dh < 0xA0:  # G&W Gallery (GB): поле розміру неточне
                ok = -0x1000 <= ((b & 0x7F) << 8 | a) - n <= 0x400
        else:                                     # [ширина | $80][висота] — карта
            ok = dh in (0x98, 0x9C) and (-0x200 if gb1 else 0) <= (a & 0x7F) * b - n <= 0x200
        if ok:
            add(o, i)
    for i in range(len(r) - 9):
        os_ = []
        for k in range(3):
            lo, hi, bk = r[i + 3 * k:i + 3 * k + 3]
            if not (0x40 <= hi < 0x80 and 0 < bk < nb):
                break
            os_.append(F(bk, lo | hi << 8))
        if len(os_) == 3 and all(gw_decode(r, o) for o in os_):
            for o in os_:
                add(o, i)
    res = []
    end = 0
    for o in sorted(found):
        x = found[o][0]
        if o < end:
            continue
        res.append([o, len(x[0]), x[1], 'gwlz', {'n': len(x[0])}])
        end = o + x[1]
    return res


class GWFmt(Fmt):
    """G&W Gallery 2: адреси в коді, записах і таблицях — лише заміна на місці."""
    WARN_BIGGER = True

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'На блок вказують код, записи завантаження й таблиці гри: '
                    'його можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = gw_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'gwlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []

# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def scan_full(rom, platform, opt):
    if platform == 'snes':
        # LZ2 у варіанті Zelda: той самий алгоритм із ядра, але відстані молодшим байтом першим
        return smk_scan(rom) + lz2_scan(rom, zelda=True)
    return []


def scan_tables(rom, platform):
    if platform == 'gb':
        return nrle_scan(rom) + sml2_scan(rom) + wl1t_scan(rom) + dk94_scan(rom) + gw_scan(rom)
    return []


def unpack(rom, e):
    f = e[3]
    if f == 'smk':
        return smk_decompress(rom, e[0])
    if f == 'lz2z':
        return lz2_decompress(rom, e[0], le=True)
    if f == 'nrle':
        return nrle_decompress(rom, e[0])
    if f == 'wl1t':
        return wl1t_decompress(rom, e)
    if f == 'sml2':
        return sml2_decompress(rom, e[0])
    if f == 'dk94':
        n = e[4]['n'] if len(e) > 4 and isinstance(e[4], dict) else e[1]
        r = dk94_decode(rom, e[0], n, False)
        return (r[0], r[1] - e[0]) if r else None
    if f == 'gwlz':
        return gw_decode(rom, e[0])
    return None


def pack(data, kind, meta):
    if kind == 'smk':
        return smk_compress(data)
    if kind == 'lz2z':
        return lz2_compress(data, le=True)
    if kind == 'nrle':
        return nrle_compress(data)
    if kind == 'wl1t':
        return wl1t_compress(data, meta)
    if kind == 'sml2':
        return sml2_compress(data)
    if kind == 'dk94':
        d = bytes(data)
        n = meta.get('n') if isinstance(meta, dict) else None
        if n:
            d = d[:n] + bytes(max(0, n - len(d)))
        return dk94_encode(d, meta.get('cuts', ()) if isinstance(meta, dict) else ())
    if kind == 'gwlz':
        n = meta.get('n') if isinstance(meta, dict) else None
        if n and len(data) != n:
            raise ValueError('Розмір даних має лишитися %d байтів (його записано в таблицях гри).' % n)
        return gw_encode(data)
    raise ValueError(kind)


BEHAVIORS = {'smk': SMKFmt, 'nrle': NintendoRLEFmt, 'lz2z': LZ2Fmt, 'dk94': DK94Fmt, 'gwlz': GWFmt}
