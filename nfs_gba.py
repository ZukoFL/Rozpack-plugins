"""Плагін Rozpack. GBA: Need for Speed (Carbon: Own the City, Most Wanted) — стиснені зображення за таблицями записів.
Раніше називався nfs_carbon_gba.py.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: Need for Speed — Carbon: Own the City, Most Wanted (стиснені зображення)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'nfslz': 'NFS Carbon / Most Wanted: LZSS із кільцем 4 КБ, заповненим 0xFF (зображення)'}

# =====================================================================
#  Обидві гри (рушій EA) працюють у бітмап-режимі 4 (8 біт на піксель): повноекранні картинки (заставки, меню, сюжетні
#  кадри), фони трас, текстури машин тощо. Стиснені зображення розпаковує власна процедура в IWRAM:
#  заголовок [0x10][розмір 24 біти], далі як LZ77 BIOS (прапорці від старшого біта, 1 — повтор:
#  довжина (b1>>4)+3, відстань ((b1&15)<<8|b2)+1), але через кільце 4096 байтів, заздалегідь
#  заповнене 0xFF, тож повтор може брати байти «до початку» даних (тоді це 0xFF). Ядро такі блоки
#  не приймає за LZ77 BIOS. Розпаковане = ширина × висота (Most Wanted) або ще 8 байтів заголовка
#  зображення попереду (Carbon).
#  Записи зображень — по 36 байтів у таблицях: [+0 номер | 0x400000 = стиснене][+4][+8 зсув від бази
#  банку][+12 висота<<16 | ширина][+16 0x01000000][+20 1][+24 0]… Базу банку плагін визначає сам за
#  заголовками стиснених записів. Блок можна переносити: плагін переписує зсуви в усіх записах.
#  Кодувальник гри зазвичай обриває потік, і кінець зображення береться з початку НАСТУПНОГО блоку,
#  тому блок, від якого залежить попередній, не можна замінити на місці — лише перенести (старі байти
#  лишаються). Власне пакування дає повний потік, без такої залежності.
#  Пакування: звичайне LZ77 ядра; якщо воно довше за оригінал — власний оптимальний розбір, який
#  теж уміє посилатися на 0xFF «до початку» (так блок частіше вміщається на старе місце).
# =====================================================================

_SIG = bytes.fromhex('f0472de908d04de20070a0e101a0a0e10250a0e10060a0e3')   # початок процедури розпакування
_FLAG = 0x400000


def _dec(r, o, maxout=0x80000):
    """→ (дані, стиснений розмір) або None. Кільце 4 КБ із 0xFF, як у грі."""
    n = len(r)
    if o + 4 > n or r[o] != 0x10:
        return None
    size = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
    if not 0 < size <= maxout:
        return None
    out = bytearray()
    p = o + 4
    try:
        while len(out) < size:
            f = r[p]
            p += 1
            for b in range(8):
                if len(out) >= size:
                    break
                if f & (0x80 >> b):
                    b1 = r[p]
                    b2 = r[p + 1]
                    p += 2
                    d = ((b1 & 15) << 8 | b2) + 1
                    for _ in range((b1 >> 4) + 3):
                        k = len(out) - d
                        out.append(out[k] if k >= 0 else 0xFF)
                else:
                    out.append(r[p])
                    p += 1
    except IndexError:
        return None
    return bytes(out[:size]), p - o


def nfs_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    nw = len(a)
    recs = [k * 4 for k in range(nw - 9) if a[k + 4] == 0x1000000 and a[k + 5] == 1 and a[k + 6] == 0]
    S = set(recs)
    blocks = {}
    for t0 in recs:
        if t0 - 36 in S:
            continue
        tab = [t0]
        while tab[-1] + 36 in S:
            tab.append(tab[-1] + 36)
        comp = []
        for q in tab:
            k = q // 4
            wh = a[k + 3]
            sz = (wh & 0xFFFF) * (wh >> 16)
            if a[k] & _FLAG and not a[k] & ~(_FLAG | 0xFFFF) and sz + 8 < 1 << 24:
                comp.append((q, a[k + 2], sz))
        if not comp:
            continue
        # база банку: найчастіший зсув, за яким стоять правильні заголовки
        cnt = {}
        for q, off, sz0 in comp[:6]:
            for sz in (sz0 + 8, sz0):
                pat = bytes([0x10, sz & 255, sz >> 8 & 255, sz >> 16])
                for m in _re.finditer(_re.escape(pat), r):
                    if m.start() >= off and not (m.start() - off) & 3:     # база вирівняна на 4
                        cnt[m.start() - off] = cnt.get(m.start() - off, 0) + 1
        if not cnt:
            continue
        B = max(cnt, key=cnt.get)
        for q, off, sz0 in comp:
            o = B + off
            if o + 4 > n or r[o] != 0x10:
                continue
            sz = r[o + 1] | r[o + 2] << 8 | r[o + 3] << 16
            if sz not in (sz0 + 8, sz0):
                continue
            x = blocks.get(o)
            if x is None:
                d = _dec(r, o)
                if not d or len(d[0]) != sz:
                    continue
                x = blocks[o] = [sz, d[1], B, []]
            if x[2] == B:
                x[3].append(q + 8)
    out = []
    offs = sorted(blocks)
    for i, o in enumerate(offs):
        sz, cl, B, slots = blocks[o]
        # кодувальник гри зазвичай обриває потік раніше, і останні байти зображення розпаковуються з
        # початку наступного блоку — тож місце блоку закінчується там, де починається наступний,
        # а перші dep байтів блоку потрібні ще й попередньому зображенню
        if i + 1 < len(offs) and offs[i + 1] < o + cl:
            cl = offs[i + 1] - o
        dep = 0
        if i:
            p = offs[i - 1]
            dep = max(0, p + blocks[p][1] - o)
        out.append([o, sz, cl, 'nfslz', {'base': B, 'slots': slots, 'room': cl, 'dep': dep}])
    return out


class NFSFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        dep = (e[4] or {}).get('dep', 0)
        if tgt == e[0] and dep and bytes(blob[:dep]) != bytes(dlg.app.rom[e[0]:e[0] + dep]):
            return ('Не можна замінити на місці',
                    'Попереднє зображення дочитує свої останні пікселі з перших %d байтів цього блоку '
                    '(так стиснула гра), тож заміна на місці зіпсує його. Перенесіть блок у кінець ROM '
                    'або на вільне місце: старі байти залишаться, і попереднє зображення не зміниться.' % dep)
        return None

    def target_problem(self, dlg, tgt):
        B = (dlg.entry[4] or {}).get('base', 0)
        if tgt < B:
            return 'Блок можна перенести лише за адресу %06X (базу банку зображень): зсув у записі не може бути від\'ємним.' % B
        return None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        B = m.get('base', 0)
        k = 0
        for p in ptrs:
            if p in m.get('slots', []):
                struct.pack_into('<I', app.rom, p, (target - B) & 0xFFFFFFFF)
                k += 1
        return k


def detect(rom, platform):
    return platform == 'gba' and _SIG in bytes(rom)


def scan_tables(rom, platform):
    return nfs_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    d = _dec(bytes(rom[e[0]:e[0] + 0x90000]), 0)
    if not d:
        return None
    return d[0], max(d[1], e[2] if len(e) > 2 and e[2] else 0)


_PRE = 18     # скільки байтів 0xFF «до початку» бачить кодувальник (у грі їх 4078)


def _matches(d, depth):
    """Для кожної позиції — список (довжина, відстань) зі зростанням довжини; d уже з префіксом 0xFF."""
    n = len(d)
    head = {}
    prev = [-1] * n
    M = [None] * n
    for i in range(n):
        if i + 3 <= n:
            k = d[i:i + 3]
            if i >= _PRE:
                j = head.get(k, -1)
                bl, cnt, lst = 2, 0, None
                lim = min(18, n - i)
                while j >= 0 and i - j <= 4096 and cnt < depth:
                    if bl < lim and d[j + bl] == d[i + bl]:
                        l = 3
                        while l < lim and d[j + l] == d[i + l]:
                            l += 1
                        if l > bl:
                            bl = l
                            if lst is None:
                                lst = []
                            lst.append((l, i - j))
                            if l == lim:
                                break
                    j = prev[j]
                    cnt += 1
                M[i] = lst
            prev[i] = head.get(k, -1)
            head[k] = i
    return M


def _opt(data, depth):
    """Оптимальний розбір (ціна в бітах: літерал 9, повтор 17) з урахуванням кільця 0xFF."""
    d = b'\xff' * _PRE + data
    n = len(d)
    M = _matches(d, depth)
    cost = [0] * (n + 1)
    ch = [None] * n
    for i in range(n - 1, _PRE - 1, -1):
        best = 9 + cost[i + 1]
        b = None
        lst = M[i]
        if lst:
            lo = 3
            for L, dd in lst:
                for l in range(lo, L + 1):
                    v = 17 + cost[i + l]
                    if v < best:
                        best, b = v, (l, dd)
                lo = L + 1
        cost[i] = best
        ch[i] = b
    m = len(data)
    out = bytearray((0x10, m & 255, m >> 8 & 255, m >> 16 & 255))
    i = _PRE
    while i < n:
        fp = len(out)
        out.append(0)
        f = 0
        for k in range(8):
            if i >= n:
                break
            c = ch[i]
            if c is None:
                out.append(d[i])
                i += 1
            else:
                l, dd = c
                x = dd - 1
                f |= 0x80 >> k
                out.append(((l - 3) << 4) | (x >> 8))
                out.append(x & 255)
                i += l
        out[fp] = f
    return bytes(out)


def pack(data, kind, meta):
    data = bytes(data)
    if len(data) >= 1 << 24:
        raise ValueError('Забагато даних для заголовка (максимум 16 МБ).')
    room = (meta or {}).get('room')
    best = compress(data, False)
    if room is None or len(best) > room:
        for depth in (256, 4096):
            z = _opt(data, depth)
            if len(z) < len(best):
                best = z
            if room is None or len(best) <= room:
                break
    return best


def probe_block(rom, off, kind, max_size, strict):
    d = _dec(bytes(rom[off:off + 0x90000]), 0)
    return (len(d[0]), d[1]) if d else None


BEHAVIORS = {'nfslz': NFSFmt}
