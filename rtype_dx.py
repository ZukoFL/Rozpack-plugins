"""Плагін Rozpack. R-Type DX (Game Boy Color): тайли, стиснені масками нульових байтів.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'R-Type DX (GBC)'
PLATFORMS = ('gb',)
ORDER = 80
FORMATS = {'rtzm': 'R-Type DX: тайли з масками нулів'}

# =====================================================================
#  На кожен тайл — дві маски (по біту на байт, молодший першим): 1 — байт 0, 0 — байт з потоку.
#  Кількість тайлів задає код гри (LD B,n перед CALL $1573 / $1562, або покроково
#  через $D4DD по B тайлів за кадр), тому блоки знаходяться розбором цих викликів.
#  Якщо в потоці останніх тайлів трапляються «літеральні» нулі (кодувальник гри їх ніколи
#  не пише), то лічильник у коді більший за дані: такі тайли до блоку не входять.
#  Лише заміна на місці з тією самою кількістю тайлів.
# =====================================================================
_RT_SIG = bytes.fromhex('4f0608fa83d4cb0938012acd0e1312130520f0c9')


def rt_decode(r, q, ntiles):
    out = bytearray()
    try:
        for _ in range(ntiles):
            m1, m2 = r[q], r[q + 1]
            q += 2
            for m in (m1, m2):
                for k in range(8):
                    if m >> k & 1:
                        out.append(0)
                    else:
                        out.append(r[q])
                        q += 1
    except IndexError:
        return None
    return bytes(out), q


def rt_encode(data):
    d = bytes(data)
    out = bytearray()
    for t in range(0, len(d), 16):
        tl = d[t:t + 16]
        for h in (tl[:8], tl[8:]):
            m = 0
            for k in range(8):
                if h[k] == 0:
                    m |= 1 << k
            out.append(m)
        # обидві маски на початку тайла, потім ненульові байти
        out += bytes(b for b in tl if b)
    return bytes(out)


def _rt_good_tiles(r, q, n):
    """Скільки тайлів поспіль без літеральних нулів (справжні дані)."""
    good = 0
    try:
        for t in range(n):
            m1, m2 = r[q], r[q + 1]
            q += 2
            bad = False
            for m in (m1, m2):
                for k in range(8):
                    if not m >> k & 1:
                        if r[q] == 0:
                            bad = True
                        q += 1
            if bad:
                break
            good += 1
    except IndexError:
        pass
    return good


def _rt_calls(r):
    """(банк, адреса, тайлів) з викликів у коді."""
    import re
    res = []
    for ent in (0x1573, 0x1562):
        for m in re.finditer(re.escape(bytes((0xCD, ent & 0xFF, ent >> 8))), r):
            p = m.start()
            cb = p // 0x4000
            st = max(p - 14, cb * 0x4000)
            w = r[st:p]
            B = BK = None
            hls = []
            i = 0
            while i < len(w):
                op = w[i]
                if op == 0x06 and i + 1 < len(w):
                    B = w[i + 1]
                    hls = []
                    i += 2
                elif op == 0x21 and i + 2 < len(w):
                    hls.append(w[i + 1] | w[i + 2] << 8)
                    i += 3
                elif op in (0x11, 0x01, 0xEA, 0xFA, 0xCD, 0xC3, 0xC2, 0xCA) and i + 2 < len(w):
                    if op == 0xCD and i + 2 < len(w) and w[i + 1:i + 3] == b'\x1d\x12' and BK is not None:
                        BK = (BK + 8) & 0xFF
                    i += 3
                elif op == 0x3E and i + 1 < len(w):
                    BK = w[i + 1]
                    i += 2
                else:
                    i += 1
            if B is None or not hls:
                continue
            if ent == 0x1562:
                bank = BK
            else:
                bank = BK if (BK is not None and b'\xcd\x1d\x12' in w) else (cb or None)
            if not bank:
                continue
            for hl in hls:
                if 0x4000 <= hl < 0x8000:
                    res.append((bank, hl, B or 256))
    # покрокове розпакування: LD HL,адреса / → $D4DD, B тайлів за крок, CP кроки-1
    for m in re.finditer(rb'\xfe(.)(?:\xc2..|\x20.)\x21(..)\x7d\xea\xdd\xd4', r, re.S):
        p = m.start()
        cb = p // 0x4000
        w = r[max(p - 20, cb * 0x4000):p]
        j = w.rfind(b'\x06')
        if j < 0 or j + 1 >= len(w) or not cb:
            continue
        hl = m.group(2)[0] | m.group(2)[1] << 8
        if 0x4000 <= hl < 0x8000:
            res.append((cb, hl, (m.group(1)[0] + 1) * w[j + 1]))
    return res


def rt_scan(rom):
    r = bytes(rom)
    if r.find(_RT_SIG, 0, 0x4000) < 0:
        return []
    found = {}
    for bank, hl, n in _rt_calls(r):
        o = bank * 0x4000 + hl - 0x4000
        if o >= len(r):
            continue
        k = _rt_good_tiles(r, o, n)
        if k < 1:
            continue
        x = rt_decode(r, o, k)
        if not x or (x[1] - 1) // 0x4000 != o // 0x4000:
            continue
        if o not in found or found[o][0] < k:
            found[o] = (k, x[1] - o)
    # вкладені блоки: якщо інший виклик починається на межі тайла більшого блоку й не виходить за нього,
    # це частина того самого потоку
    order = sorted(found, key=lambda o: -found[o][1])
    keep = {}
    for o in order:
        k, c = found[o]
        nested = False
        for p2, (k2, c2) in keep.items():
            if p2 < o and o + c <= p2 + c2:
                q = p2
                while q < o:
                    q = rt_decode(r, q, 1)[1]
                if q == o:
                    nested = True
                    break
        if not nested:
            keep[o] = (k, c)
    out = []
    for o in sorted(keep):
        k, c = keep[o]
        if out and o < out[-1][0] + out[-1][2]:
            # перекриття не на межі тайла: попередній блок насправді коротший
            prev = out[-1]
            q = prev[0]
            kk = 0
            while kk < prev[4]['n']:
                x = rt_decode(r, q, 1)
                if x[1] > o:
                    break
                q = x[1]
                kk += 1
            if kk:
                prev[1], prev[2], prev[4] = kk * 16, q - prev[0], {'n': kk}
            else:
                out.pop()
        out.append([o, k * 16, c, 'rtzm', {'n': k}])
    return out


class RTFmt(Fmt):
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'адреса й кількість тайлів зашиті в код гри'

    def reprobe(self, app, e):
        n = (e[4] or {}).get('n', e[1] // 16)
        x = rt_decode(app.rom, e[0], n)
        return [e[0], n * 16, x[1] - e[0], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'gb' and bytes(rom).find(_RT_SIG, 0, 0x4000) >= 0


def scan_tables(rom, platform):
    return rt_scan(rom) if platform == 'gb' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    n = (e[4] or {}).get('n', e[1] // 16)
    x = rt_decode(rom, e[0], n)
    return (x[0], x[1] - e[0]) if x else None


def pack(data, kind, meta):
    data = bytes(data)
    n = (meta or {}).get('n')
    if n is not None and len(data) != n * 16:
        raise ValueError('Потрібно рівно %d тайлів (%d байтів): кількість задана в коді гри.' % (n, n * 16))
    if len(data) % 16:
        raise ValueError('Розмір має бути кратним 16 байтам.')
    return rt_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'rtzm': RTFmt}
