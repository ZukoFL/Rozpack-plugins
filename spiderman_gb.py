"""Плагін Rozpack. The Amazing Spider-Man (Game Boy): тайли, стиснені по пів тайла з палітрою з 1–4 кольорів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'The Amazing Spider-Man (GB)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'smhp': 'Spider-Man: тайли з палітрою на пів тайла'}

# =====================================================================
#  Таблиця записів по 8 байтів [потік 2-бітних кодів][потік бітів][куди у VRAM][к-сть тайлів]
#  (знаходимо за кодом LD HL,таблиця / ADD HL,DE / LD DE,$C2B2 / LD B,8 / копіювання / JP розпаковувач).
#  Кожні пів тайла (4 рядки): 2-бітний режим. 0 — один колір (ще 2 біти);
#  1 — два кольори (2×2 біти), далі на кожен піксель біт вибору; 2 — три кольори, піксель: 0 — перший,
#  10 — другий, 11 — третій; 3 — 16 бітів на рядок без стиснення (старша площина, потім молодша).
#  Обидва потоки читаються старшим бітом уперед. Під час вставки потоки пишемо підряд
#  (2-бітний, потім бітовий) і виправляємо адреси й кількість тайлів у таблиці.
# =====================================================================
_SM_PAT = _re.compile(rb'\x87\x87\x87\x5f\x16\x00\x21(..)\x19\x11(..)\x06\x08\x2a\x12\x13\x05\x20\xfa\xc3(..)', _re.S)


def sm_decode(r, o2, o1, tiles):
    """o2, o1 — зсуви в ROM потоків 2-бітних кодів і бітів. Повертає (дані, кінець2, кінець1)."""
    st = [o2, 0x80, o1, 0x80]   # q2, a2, q1, a1
    def two():
        v = 0
        for _ in range(2):
            a = st[1]
            if a == 0x80:
                b = r[st[0]]; st[0] += 1
                a = (b << 1 | 1) & 0x1FF
            else:
                a <<= 1
            v = v << 1 | (a >> 8) & 1
            a &= 0xFF
            st[1] = a
        return v
    def one():
        a = st[3]
        if a == 0x80:
            b = r[st[2]]; st[2] += 1
            a = (b << 1 | 1) & 0x1FF
        else:
            a <<= 1
        c = (a >> 8) & 1
        st[3] = a & 0xFF
        return c
    out = bytearray()
    try:
        for _ in range(tiles * 2):
            m = two()
            if m == 0:
                v = two()
                lo = 0xFF if v & 1 else 0; hi = 0xFF if v & 2 else 0
                out += bytes((lo, hi)) * 4
            elif m in (1, 2):
                cs = [two() for _ in range(m + 1)]
                for _ in range(4):
                    lo = hi = 0
                    for _ in range(8):
                        if not one(): c = cs[0]
                        elif m == 1: c = cs[1]
                        else: c = cs[2] if one() else cs[1]
                        hi = hi << 1 | c >> 1; lo = lo << 1 | c & 1
                    out += bytes((lo, hi))
            else:
                for _ in range(4):
                    v = 0
                    for _ in range(16): v = v << 1 | one()
                    out += bytes((v & 0xFF, v >> 8))
    except IndexError:
        return None
    return bytes(out), st[0], st[2]


class _BW:
    def __init__(self, w):
        self.w = w
        self.out = bytearray()
        self.cur = 0
        self.n = 0

    def put(self, v):
        for k in range(self.w - 1, -1, -1):
            self.cur = self.cur << 1 | (v >> k & 1)
            self.n += 1
            if self.n == 8:
                self.out.append(self.cur)
                self.cur = 0
                self.n = 0

    def bytes(self):
        if self.n:
            return bytes(self.out) + bytes((self.cur << (8 - self.n),))
        return bytes(self.out)


def sm_encode(data):
    """→ (2-бітний потік, бітовий потік)."""
    d = bytes(data)
    b2 = _BW(2)
    b1 = _BW(1)
    for h in range(0, len(d), 8):
        rows = d[h:h + 8]
        px = []
        for y in range(4):
            lo, hi = rows[2 * y], rows[2 * y + 1]
            for x in range(7, -1, -1):
                px.append((hi >> x & 1) << 1 | (lo >> x & 1))
        cnt = {}
        for c in px:
            cnt[c] = cnt.get(c, 0) + 1
        cols = sorted(cnt, key=lambda c: (-cnt[c], c))
        if len(cols) == 1:
            b2.put(0)
            b2.put(cols[0])
        elif len(cols) == 2:
            b2.put(1)
            b2.put(cols[0])
            b2.put(cols[1])
            for c in px:
                b1.put(0 if c == cols[0] else 1)
        elif len(cols) == 3:
            b2.put(2)
            for c in cols:
                b2.put(c)
            for c in px:
                if c == cols[0]:
                    b1.put(0)
                else:
                    b1.put(1)
                    b1.put(0 if c == cols[1] else 1)
        else:
            b2.put(3)
            for y in range(4):
                lo, hi = rows[2 * y], rows[2 * y + 1]
                for x in range(7, -1, -1):
                    b1.put(hi >> x & 1)
                for x in range(7, -1, -1):
                    b1.put(lo >> x & 1)
    return b2.bytes(), b1.bytes()


def _sm_len2(r, q, halves):
    """Довжина 2-бітного потоку (у байтах) для заданої кількості половин тайлів."""
    nbits = 0
    for _ in range(halves):
        pos = q + nbits // 8
        m = r[pos] >> (6 - nbits % 8) & 3
        nbits += 2 + (2 if m == 0 else 2 * (m + 1) if m in (1, 2) else 0)
    return (nbits + 7) // 8


def _sm_table(r):
    for m in _SM_PAT.finditer(r):
        bk = m.start() // 0x4000
        if not bk:
            continue
        t = m.group(1)[0] | m.group(1)[1] << 8
        ent = m.group(3)[0] | m.group(3)[1] << 8
        if not (0x4000 <= t < ent < 0x8000):
            continue
        return bk, bk * 0x4000 + t - 0x4000, bk * 0x4000 + ent - 0x4000
    return None


def sm_scan(rom):
    r = bytes(rom)
    tb = _sm_table(r)
    if not tb:
        return []
    bk, t0, lim = tb
    base = bk * 0x4000
    recs = []
    for i in range((lim - t0) // 8):
        p = t0 + 8 * i
        p2, p1, dst, n = struct.unpack_from('<HHHH', r, p)
        if not (0x4000 <= p1 < 0x8000 and 0x4000 <= p2 < 0x8000 and 1 <= n <= 512):
            continue
        o2, o1 = base + p2 - 0x4000, base + p1 - 0x4000
        x = sm_decode(r, o2, o1, n)
        if not x or (x[1] - 1) // 0x4000 != bk or (x[2] - 1) // 0x4000 != bk:
            continue
        a1, e1, a2, e2 = o1, x[2], o2, x[1]
        if a1 < e2 and a2 < e1:
            continue           # потоки перекриваються — так переписати не вийде
        st, en = min(a1, a2), max(e1, e2)
        if en - st > (e1 - a1) + (e2 - a2) + 4:
            continue           # між потоками щось інше
        recs.append([st, len(x[0]), en - st, 'smhp', {'tab': p}])
    # блоки, що перекриваються, лишаємо лише перший
    out = []
    for e in sorted(recs):
        if out and e[0] < out[-1][0] + out[-1][2]:
            continue
        out.append(e)
    return out


class SMFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'таблиця гри зберігає адреси лише в межах банку з розпаковувачем'

    def update_tables(self, app, entry, blob, data_len):
        p = (entry[4] or {}).get('tab')
        if p is None:
            return
        n = data_len // 16
        l2 = _sm_len2(app.rom, entry[0], n * 2)
        a = (entry[0] & 0x3FFF) | 0x4000
        struct.pack_into('<HH', app.rom, p, a, a + l2)
        struct.pack_into('<H', app.rom, p + 6, n)

    def reprobe(self, app, e):
        p = (e[4] or {}).get('tab')
        if p is None:
            return None
        p2, p1, dst, n = struct.unpack_from('<HHHH', app.rom, p)
        base = (p // 0x4000) * 0x4000
        x = sm_decode(app.rom, base + p2 - 0x4000, base + p1 - 0x4000, n)
        if not x:
            return None
        en = max(x[1], x[2])
        return [e[0], len(x[0]), max(en - e[0], 1), e[3], e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and _sm_table(bytes(rom)) is not None


def scan_tables(rom, platform):
    return sm_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    p = (e[4] or {}).get('tab')
    p2, p1, dst, n = struct.unpack_from('<HHHH', rom, p)
    base = (p // 0x4000) * 0x4000
    x = sm_decode(rom, base + p2 - 0x4000, base + p1 - 0x4000, n)
    return (x[0], e[2]) if x else None


def pack(data, kind, meta):
    data = bytes(data)
    if not data or len(data) % 16 or len(data) > 512 * 16:
        raise ValueError('Розмір має бути кратним 16 байтам (цілі тайли), не більше 512 тайлів.')
    s2, s1 = sm_encode(data)
    return s2 + s1


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'smhp': SMFmt}
