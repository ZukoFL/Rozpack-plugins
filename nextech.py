# -*- coding: utf-8 -*-
"""Плагін Rozpack. Nextech: LZSS Окумури в архівах Crusader of Centy (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Nextech (Crusader of Centy)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'ntlz': 'Nextech LZSS (Crusader of Centy)'}

# =====================================================================
#  Блок: [стиснутий розмір u32 LE][розпакований розмір u32 LE] + LZSS Окумури (прапорці молодшим бітом,
#  1 — байт як є; копія — 2 байти: позиція 12 біт, довжина 3–18; кільце 4 КБ заповнене заздалегідь:
#  0…255 по 13 разів, 0…255, 255…0, 128 нулів, 110 пробілів; запис з $FEE — як у Magical Pop'n). Якщо
#  розміри однакові — дані лежать без стиснення. Розпаковувачі $363D8 (у VRAM) і $366C0 (у RAM).
#  Адреси: архіви [таблиця u32 BE зсувів від початку архіву][блоки] (перший зсув = розмір таблиці;
#  код: LEA архів,A1 / ADDA.L n(A1),A1) і прямі LEA блок,A1. Блок можна переносити (Rozpack перепише
#  зсув чи адресу), але лише в межах ROM до початку SRAM збережень ($200000). Розпаковувач у VRAM
#  виконує всю останню групу операцій і пише «зайві» байти за блоком (їх видно у вікні діалогу), тому
#  пакувальник відтворює їх так само, як в оригіналі (див. nt_encode).
# =====================================================================
_NT_DEC = bytes.fromhex('48e7c08041f900ffe8007000720c10c051c9fffc520066f4')


def _nt_ring():
    r = bytearray()
    for b in range(256):
        r += bytes((b,)) * 13
    r += bytes(range(256)) + bytes(range(255, -1, -1)) + bytes(128) + b'\x20' * 110
    return r + bytes(0x12)


_NT_RING = bytes(_nt_ring())


def _nt_lz(r, p, maxout=0x20000):
    try:
        if r[p + 2] or r[p + 3] or r[p + 6] or r[p + 7]:
            return None
        size = r[p + 4] | r[p + 5] << 8
        if not size or size > maxout:
            return None
        ring = bytearray(_NT_RING)
        w = 0xFEE
        q = p + 8
        out = bytearray()
        fl = fc = 0
        while len(out) < size:
            if not fc:
                fl = r[q]
                q += 1
                fc = 8
            fc -= 1
            bit = fl & 1
            fl >>= 1
            if bit:
                v = r[q]
                q += 1
                out.append(v)
                ring[w] = v
                w = (w + 1) & 0xFFF
            else:
                lo = r[q]
                hi = r[q + 1]
                q += 2
                pos = lo | (hi & 0xF0) << 4
                for i in range((hi & 15) + 3):
                    if len(out) >= size:
                        break
                    v = ring[(pos + i) & 0xFFF]
                    out.append(v)
                    ring[w] = v
                    w = (w + 1) & 0xFFF
        return bytes(out), q - p
    except IndexError:
        return None


def _nt_lzenc(data, ops_mod=None):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    # віртуальний потік: початкове кільце (позиції $FEE…$FFF, потім 0…$FED), далі дані
    V = _NT_RING[0xFEE:] + _NT_RING[:0xFEE] + d
    B = 4096
    head = {}
    prev = [-1] * len(V)
    for j in range(B):
        k = V[j:j + 3]
        prev[j] = head.get(k, -1)
        head[k] = j
    best = [None] * n
    for i in range(n):
        a = B + i
        bl = 0
        bj = -1
        if i + 2 < n:
            maxl = min(18, n - i)
            j = head.get(V[a:a + 3], -1)
            tries = 4096
            while j >= 0 and a - j <= 4096 and tries:
                tries -= 1
                if bl < maxl and V[j + bl] == V[a + bl]:
                    l = 0
                    while l < maxl and V[j + l] == V[a + l]:
                        l += 1
                    if l > bl:
                        bl, bj = l, j
                        if l == maxl:
                            break
                j = prev[j]
        best[i] = (bl, bj) if bl >= 3 else None
        k = V[a:a + 3]
        if len(k) == 3:
            prev[a] = head.get(k, -1)
            head[k] = a
    # оптимальний розбір; з ops_mod — ще й з потрібною к-стю операцій за модулем 8 (див. nt_encode)
    INF = 1 << 40
    M = 8 if ops_mod is not None else 1
    cost = [[INF] * M for _ in range(n + 1)]
    chs = [[0] * M for _ in range(n + 1)]
    cost[n][0] = 0
    for i in range(n - 1, -1, -1):
        ci = cost[i]
        hi_ = chs[i]
        bl = best[i][0] if best[i] else 0
        for m in range(M):
            pm = (m - 1) % M
            c = cost[i + 1][pm] + 9
            k = 0
            for l in range(3, bl + 1):
                v = cost[i + l][pm] + 17
                if v < c:
                    c = v
                    k = l
            ci[m] = c
            hi_[m] = k
    m = (ops_mod % 8) if ops_mod is not None else 0
    if cost[0][m] >= INF:
        m = min(range(M), key=lambda x: cost[0][x])
    ch = [0] * (n + 1)
    i = 0
    while i < n:
        k = chs[i][m]
        ch[i] = k
        i += k or 1
        m = (m - 1) % M
    body = bytearray()
    i = 0
    fpos = -1
    fc = 8
    while i < n:
        if fc == 8:
            fpos = len(body)
            body.append(0)
            fc = 0
        l = ch[i]
        if l:
            pos = (best[i][1] + 0xFEE) & 0xFFF
            body.append(pos & 0xFF)
            body.append((pos >> 4) & 0xF0 | (l - 3))
            i += l
        else:
            body[fpos] |= 1 << fc
            body.append(d[i])
            i += 1
        fc += 1
    return struct.pack('<II', len(body), n) + bytes(body)



def nt_decode(r, p):
    """(дані, довжина блоку) для стисненого блоку з точним збігом розміру, інакше None."""
    if p + 8 > len(r) or r[p + 2] | r[p + 3] | r[p + 6] | r[p + 7]:
        return None
    cs = r[p] | r[p + 1] << 8
    us = r[p + 4] | r[p + 5] << 8
    if not 4 <= cs < us or us < 16:
        return None
    x = _nt_lz(r, p)
    if not x or x[1] != cs + 8:
        return None
    return x


def nt_tail(r, p):
    """Опис кінця оригінального блоку: (к-сть операцій в останній групі 1–8, біти невикористаних
    операцій, байти за потоком, які ці операції прочитають) або None."""
    try:
        cs = r[p] | r[p + 1] << 8
        size = r[p + 4] | r[p + 5] << 8
        q = p + 8
        out = 0
        last = q
        used = 0
        while out < size:
            last = q
            fl = r[q]
            q += 1
            used = 0
            for j in range(8):
                if out >= size:
                    break
                used += 1
                if fl >> j & 1:
                    q += 1
                    out += 1
                else:
                    out += (r[q + 1] & 15) + 3
                    q += 2
        if q != p + 8 + cs:
            return None
        u = r[last] >> used if used < 8 else 0
        need = sum(1 if u >> j & 1 else 2 for j in range(8 - used)) if used < 8 else 0
        return used, u, bytes(r[q:q + need])
    except IndexError:
        return None


def nt_encode(data, tail=None, room=None):
    """Розпаковувач у VRAM перевіряє кінець потоку лише після групи з 8 операцій, тож решту операцій
    останнього байта прапорців він теж виконує й пише «зайві» байти у відеопам'ять за блоком (у грі їх
    видно, напр. у першому рядку вікна діалогу). Щоб вони лишилися тими ж, розбір підбирається з тією
    самою к-стю операцій в останній групі, що в оригіналу, невикористані біти прапорців копіюються, а
    байти, які ці операції прочитають, кладуться одразу за потоком (поза стисненим розміром), скільки
    вміщається в room (решту — за перенесеним блоком, див. NTFmt._pad_after)."""
    d = bytes(data)
    used = tail[0] if tail else None
    b = bytearray(_nt_lzenc(d, None if used is None else used % 8))
    if len(b) - 8 >= len(d):
        raise ValueError('Ці дані не стискаються: гра вважає блок з однаковими розмірами нестисненим, '
                         'а Rozpack показує лише стиснені блоки. Спростіть зображення.')
    if tail and used < 8:
        # останній байт прапорців
        q = 8
        out = 0
        last = 8
        cnt = 0
        while out < len(d):
            last = q
            fl = b[q]
            q += 1
            cnt = 0
            for j in range(8):
                if out >= len(d):
                    break
                cnt += 1
                if fl >> j & 1:
                    q += 1
                    out += 1
                else:
                    out += (b[q + 1] & 15) + 3
                    q += 2
        if cnt == used:
            b[last] |= (tail[1] << used) & 0xFF
            pad = tail[2]
            if room is not None:
                pad = pad[:max(0, room - len(b))]
            b += pad
    return bytes(b)


def nt_scan(rom):
    r = bytes(rom)
    if r.find(_NT_DEC) < 0:
        return []
    n = len(r)
    blocks = {}

    def blk(p):
        if p not in blocks:
            blocks[p] = nt_decode(r, p)
        return blocks[p]
    refs = {}
    def raw(p):
        return (p + 8 <= n and not r[p + 2] | r[p + 3] | r[p + 6] | r[p + 7]
                and 0 < (r[p] | r[p + 1] << 8) == (r[p + 4] | r[p + 5] << 8))
    # заголовки, схожі на блок (стиснений чи ні): швидкий фільтр для пошуку архівів
    hz = bytearray(n + 8)
    for m in _re.finditer(rb'(?=[\s\S]{2}\x00\x00[\s\S]{2}\x00\x00)', r):
        p = m.start()
        cs = r[p] | r[p + 1] << 8
        us = r[p + 4] | r[p + 5] << 8
        if 4 <= cs <= us and us >= 16 and p + 8 + cs <= n:
            hz[p] = 1
    M = 0xFFFFFFFF
    nn = (n - 8) & ~1
    va = struct.unpack('>%dI' % ((n - 4) // 4), r[:(n - 4) // 4 * 4])
    vb = struct.unpack('>%dI' % ((n - 6) // 4), r[2:2 + (n - 6) // 4 * 4])

    def u32(i):
        return va[i >> 2] if not i & 2 else vb[i >> 2]
    cands = []
    for T in range(0, nn - 12, 2):
        q0 = (T + u32(T)) & M
        q1 = (T + u32(T + 4)) & M
        h = (q0 < n and hz[q0]) + (q1 < n and hz[q1])
        if h == 2:
            cands.append(T)
        elif h == 1:
            q2 = (T + u32(T + 8)) & M
            if q2 < n and hz[q2]:
                cands.append(T)
    # архів — щонайменше два стиснені блоки за зсувами (між ними — нестиснені блоки чи інші дані, до 2 поспіль);
    # порядок зсувів не перевіряємо: після перенесення блоку він змінюється
    for T in cands:
        good = []
        k = 0
        miss = 0
        while T + 4 * k + 4 <= n and miss < 3:
            o = r[T + 4 * k] << 24 | r[T + 4 * k + 1] << 16 | r[T + 4 * k + 2] << 8 | r[T + 4 * k + 3]
            q = (T + o) & 0xFFFFFFFF          # зсув може бути й «від'ємним» (блок перенесено нижче архіву)
            if not o or q >= n:
                break
            if hz[q] and blk(q):
                good.append((k, q))
                miss = 0
            elif not raw(q):
                miss += 1
            k += 1
        if len({q for _i, q in good}) >= 2:     # щонайменше два різні блоки
            for i, q in good:
                refs.setdefault(q, []).append(('a', T + 4 * i, T))
    # прямі адреси: LEA блок,A1
    for m in _re.finditer(rb'\x43\xf9(....)', r, _re.S):
        p = int.from_bytes(m.group(1), 'big')
        if p < n and blk(p):
            refs.setdefault(p, []).append(('l', m.start() + 2))
    out = []
    end = -1
    for p in sorted(refs):
        if p < end:
            continue
        x = blk(p)
        out.append([p, len(x[0]), x[1], 'ntlz', {'refs': tuple(refs[p])}])
        end = p + x[1]
    return out


class NTFmt(MDGameFmt):
    """Адреса блоку — зсув в архіві або адреса в коді: блок можна переносити."""
    WARN_BIGGER = True
    SLACK = 16       # за перенесеним блоком — місце для «зайвих» байтів останньої групи (див. nt_encode)

    def pointers(self, app, e):
        return [x[1] for x in e[4]['refs']]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        t = nt_tail(bytes(rom), e[0])
        if not hasattr(self, '_tail'):
            self._tail = {}
        self._tail[e[0]] = t
        return nt_encode(data, t, e[2])

    def rom_limit(self, dlg):
        r = dlg.app.rom
        if bytes(r[0x1B0:0x1B2]) == b'RA':
            a = int.from_bytes(bytes(r[0x1B4:0x1B8]), 'big')
            if a < 0x400000:
                return a & ~1, 'початок SRAM збережень'
        return 0x400000, '4 МБ (Mega Drive без маппера)'

    def _pad_after(self, app, entry, target):
        """Після перенесення кладемо за потоком байти для «зайвих» операцій останньої групи (див.
        nt_encode), якщо їх не вмістилося в блок, — лише у вільне місце ($FF)."""
        t = getattr(self, '_tail', {}).get(entry[0])
        r = app.rom
        if not t or t[0] >= 8:
            return
        x = nt_decode(bytes(r[target:target + 0x10010]), 0)
        if not x:
            return
        a = target + x[1]
        pad = t[2]
        cur = bytes(r[a:a + len(pad)])
        same = 0
        while same < len(cur) and same < len(pad) and cur[same] == pad[same]:
            same += 1
        if a + len(pad) <= len(r) and all(c == 0xFF for c in cur[same:]):
            r[a + same:a + len(pad)] = pad[same:]

    def repoint(self, app, entry, target, ptrs):
        if target != entry[0]:
            self._pad_after(app, entry, target)
        k = 0
        for x in entry[4]['refs']:
            if x[1] not in ptrs:
                continue
            v = target if x[0] == 'l' else (target - x[2]) & 0xFFFFFFFF
            struct.pack_into('>I', app.rom, x[1], v)
            k += 1
        return k

    def reprobe(self, app, e):
        x = nt_decode(bytes(app.rom), e[0])
        return [e[0], len(x[0]), x[1], 'ntlz', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = nt_decode(bytes(app.rom), target)
        return [[target, len(x[0]), x[1], 'ntlz', dict(entry[4])]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_NT_DEC) >= 0


def scan_tables(rom, platform):
    return nt_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return nt_decode(bytes(rom), e[0])


def pack(data, kind, meta):
    return nt_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = nt_decode(bytes(rom), off)
    return [off, len(x[0]), x[1], 'ntlz', {'refs': ()}] if x else None


BEHAVIORS = {'ntlz': NTFmt}
