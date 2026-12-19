# -*- coding: utf-8 -*-
"""Плагін Rozpack. Infogrames: заміна пар байтів (BPE) Asterix (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import Counter as _Counter

API = 1
NAME = 'Infogrames (Asterix, SNES)'
PLATFORMS = ('snes',)
ORDER = 72
FORMATS = {'igbp': 'Infogrames BPE (Asterix)'}


# =====================================================================
#  Asterix (SNES, LoROM): блок = [2 байти, розпаковувач їх пропускає] + частини
#  [n][ще (0/1)][к-сть байтів потоку (u16)] + n кодів + n лівих байтів + n правих байтів + потік.
#  n = 0 — потік як є. Інакше кожен байт потоку, що є кодом, розгортається в пару (рекурсивно);
#  код можна використати кілька разів: усередині запису i байт v розгортається найпізнішим записом
#  j < i (або ≤ i для старіших) з кодом v; на верхньому рівні — останнім записом. «Ще» = 1 —
#  далі наступна частина з новим словником. Розпаковане починається з 4 байтів заголовка (00 00 00 04
#  для тайлів). Блоки шукаємо за самим форматом (адреси передаються в стеку з різних місць коду):
#  потік має закінчуватися в межах банку, розпаковане — починатися з 00 00 00 04 (графіка); з перекритих
#  кандидатів беремо набір з найбільшим покриттям. Лише заміна на місці.
# =====================================================================
_IG_SIG = _re.compile(rb'\xa2\x01\x01\xa9\x00\x9d\x10\x01\xca\x10\xfa\xb7.\x85.\xc8\xb7.\x85.', _re.S)


def _ig_seg(r, y):
    n = r[y]
    more = r[y + 1]
    cnt = r[y + 2] | r[y + 3] << 8
    return n, more, cnt


def ig_decode(r, o, maxout=0x10000, need=None):
    """(дані, довжина блоку) або None. need — зупинитися після стількох байтів виводу."""
    y = o + 2
    out = bytearray()
    try:
        while True:
            n, more, cnt = _ig_seg(r, y)
            if more > 1:
                return None
            y += 4
            if n == 0:
                if y + cnt > len(r):
                    return None
                out += r[y:y + cnt]
                y += cnt
            else:
                A = [0] + list(r[y:y + n])
                y += n
                B = [0] + list(r[y:y + n])
                y += n
                C = [0] + list(r[y:y + n])
                y += n
                head = [0] * 256
                prev = [0] * (n + 1)
                for i in range(1, n + 1):
                    prev[i] = head[A[i]]
                    head[A[i]] = i

                def sub(v, ctx):
                    j = head[v]
                    if not j:
                        return 0
                    if j < ctx:
                        return j
                    x = prev[j]
                    while x:
                        if x <= ctx:
                            return x
                        x = prev[x]
                    return 0
                for _ in range(cnt):
                    b = r[y]
                    y += 1
                    k = head[b]
                    if not k:
                        out.append(b)
                    else:
                        st = [(C[k], k), (B[k], k)]
                        while st:
                            v, ctx = st.pop()
                            e = sub(v, ctx)
                            if e:
                                if len(st) > 600:
                                    return None
                                st.append((C[e], e))
                                st.append((B[e], e))
                            else:
                                out.append(v)
                                if len(out) > maxout:
                                    return None
                    if need and len(out) >= need:
                        return bytes(out), y - o
            if need and len(out) >= need:
                return bytes(out), y - o
            if not more:
                break
    except IndexError:
        return None
    return bytes(out), y - o


# ---------------------------------------------------------------------
#  Пакування: частини по 512 байтів і більше (вибір меж — динамічне програмування), у кожній —
#  жадібна заміна найчастішої пари на невикористаний байт (до 255 записів).
# ---------------------------------------------------------------------
def _ig_bpe(d, tie='first', maxn=255, minfreq=4):
    """Жадібна заміна найчастішої пари (точний підрахунок без перекриттів); з рівних —
    та, що трапляється першою (так робить оригінальний пакувальник) або останньою."""
    d = list(d)
    present = [0] * 256
    for v in d:
        present[v] += 1
    A = []
    B = []
    C = []
    while len(A) < maxn:
        free = [v for v in range(256) if present[v] == 0]
        if not free:
            break
        pc = _Counter(zip(d, d[1:]))
        if not pc:
            break
        top = pc.most_common(1)[0][1]
        if top < minfreq:
            break
        exact = {}
        for p, f in pc.items():
            if f < minfreq:
                continue
            if p[0] == p[1]:
                cnt = 0
                i = 0
                while i < len(d) - 1:
                    if d[i] == p[0] and d[i + 1] == p[1]:
                        cnt += 1
                        i += 2
                    else:
                        i += 1
                f = cnt
            exact[p] = f
        if not exact:
            break
        m = max(exact.values())
        if m < minfreq:
            break
        cands = {p for p, f in exact.items() if f == m}
        p = None
        if tie in ('first', 'last'):
            rng = range(len(d) - 1) if tie == 'first' else range(len(d) - 2, -1, -1)
            for i in rng:
                q = (d[i], d[i + 1])
                if q in cands:
                    p = q
                    break
        elif tie == 'lo':
            p = min(cands)
        elif tie == 'hi':
            p = max(cands)
        elif tie == 'lob':
            p = min(cands, key=lambda q: (q[1], q[0]))
        else:
            p = max(cands, key=lambda q: (q[1], q[0]))
        f = m
        c = free[0]
        a, b = p
        nd = []
        i = 0
        L = len(d)
        while i < L:
            if i < L - 1 and d[i] == a and d[i + 1] == b:
                nd.append(c)
                i += 2
            else:
                nd.append(d[i])
                i += 1
        present[a] -= f
        present[b] -= f
        present[c] += f
        d = nd
        A.append(c)
        B.append(a)
        C.append(b)
    return A, B, C, d


def _ig_part(data, ties=('first',)):
    best = bytes((0, 1)) + len(data).to_bytes(2, 'little') + bytes(data)
    for t in ties:
        A, B, C, d = _ig_bpe(data, t)
        if 3 * len(A) + len(d) < len(data):
            s = bytes((len(A), 1)) + len(d).to_bytes(2, 'little') + bytes(A) + bytes(B) + bytes(C) + bytes(d)
            if len(s) < len(best):
                best = s
    return best


def ig_encode(data, hdr2=b'\0\0'):
    """Найкоротший із кількох поділів на частини."""
    data = bytes(data)
    cands = [_ig_encode_dp(data, hdr2)]
    if len(data) <= 0x4000:
        cands.append(_ig_join(hdr2, [_ig_part(data, ('first', 'last', 'lo', 'hi', 'lob', 'hib'))]))
    cands.append(_ig_encode_dp(data, hdr2, 1024, 12288))
    if len(data) <= 0x1000:
        cands.append(_ig_encode_dp(data, hdr2, 128, 4096))
    return min(cands, key=len)


def _ig_join(hdr2, parts):
    out = bytearray(hdr2[:2].ljust(2, b'\0'))
    for k, s in enumerate(parts):
        s = bytearray(s)
        s[1] = 0 if k == len(parts) - 1 else 1
        out += s
    return bytes(out)


def _ig_encode_dp(data, hdr2=b'\0\0', step=512, maxseg=6144):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    pts = list(range(0, n, step)) + [n]
    INF = 1 << 60
    best = [INF] * len(pts)
    best[-1] = 0
    choice = [None] * len(pts)
    for i in range(len(pts) - 2, -1, -1):
        p = pts[i]
        for j in range(i + 1, len(pts)):
            e = pts[j]
            if e - p > maxseg and j > i + 1:
                break
            if e - p > 0xFFFF:
                break
            s = _ig_part(data[p:e])
            v = len(s) + best[j]
            if v < best[i]:
                best[i] = v
                choice[i] = (j, s)
    out = bytearray(hdr2[:2].ljust(2, b'\0'))
    parts = []
    i = 0
    while i < len(pts) - 1:
        j, s = choice[i]
        parts.append(s)
        i = j
    for k, s in enumerate(parts):
        s = bytearray(s)
        s[1] = 0 if k == len(parts) - 1 else 1
        out += s
    return bytes(out)


def ig_scan(rom):
    r = bytes(rom)
    if not _IG_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    full = []
    for o in range(hdr, len(r) - 8):
        if r[o + 3] > 1 or not r[o + 2]:
            continue                              # перша частина без словника — не відрізнити від сирих даних
        cnt = r[o + 4] | r[o + 5] << 8
        if not cnt:
            continue
        bank_end = hdr + ((o - hdr) // 0x8000 + 1) * 0x8000
        if o + 6 + 3 * r[o + 2] + cnt > bank_end:
            continue
        h = ig_decode(r, o, need=4)
        if not h or len(h[0]) < 4 or h[0][:4] != b'\0\0\0\x04':
            continue                              # заголовок розпакованої графіки: 00 00 00 04
        x = ig_decode(r, o)
        if not x or len(x[0]) < 64 or o + x[1] > bank_end:
            continue
        full.append((o, len(x[0]), x[1]))
    # найбільше покриття без перекриттів
    full.sort(key=lambda f: f[0] + f[2])
    ends = [f[0] + f[2] for f in full]
    import bisect
    best = [0] * (len(full) + 1)
    ch = [None] * (len(full) + 1)
    for i, f in enumerate(full):
        j = bisect.bisect_right(ends, f[0], 0, i)
        take = best[j] + f[2]
        if take > best[i]:
            best[i + 1] = take
            ch[i + 1] = (i, j)
        else:
            best[i + 1] = best[i]
    sel = []
    i = len(full)
    while i > 0:
        if ch[i]:
            sel.append(full[ch[i][0]])
            i = ch[i][1]
        else:
            i -= 1
    return [[o, n, c, 'igbp', {'h': r[o:o + 2].hex()}] for o, n, c in sorted(sel)]


class InfogramesFmt(Fmt):
    """Адреси блоків передаються з різних місць коду: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреси блоків записано в коді гри в різних місцях.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреси блоків записано в коді гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = ig_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'igbp', {'h': bytes(app.rom[e[0]:e[0] + 2]).hex()}] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and _IG_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return ig_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    return ig_decode(rom, e[0])


def pack(data, kind, meta):
    # перші 2 байти блоку розпаковувач пропускає — зберігаємо оригінальні
    h = bytes.fromhex(meta['h']) if isinstance(meta, dict) and meta.get('h') else b'\0\0'
    return ig_encode(data, h)


def probe_block(rom, off, kind, max_size, strict):
    x = ig_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'igbp': InfogramesFmt}
