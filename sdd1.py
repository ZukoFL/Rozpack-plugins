# -*- coding: utf-8 -*-
"""Плагін Rozpack. Чип S-DD1 (SNES): стиснення графіки у Star Ocean (tri-Ace / Enix) і Street Fighter Alpha 2 (Capcom).
Колишня назва файлу — triace.py.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'S-DD1 (Star Ocean, Street Fighter Alpha 2)'
PLATFORMS = ('snes',)
ORDER = 77
FORMATS = {'sddb': 'S-DD1 (Star Ocean)', 'sdfr': 'S-DD1, спрайти (Star Ocean)',
           'sfab': 'S-DD1 (Street Fighter Alpha 2)'}


# =====================================================================
#  S-DD1 — чип картриджа, що розпаковує дані на льоту під час DMA.
#  Потік: старші 4 біти першого байта — тип площин (2 біти) і контекст (2 біти),
#  далі коди Голомба для бітів, які передбачає контекстна модель (алгоритм
#  Andreas Naive). Кінця в потоці немає: розмір задає DMA, тож він береться з коду
#  гри або з таблиць, і після вставки має лишитися тим самим.
#  Спрайти: кадр [к-сть][w][h] + записи [тип][x16][y16][адреса3] (+[довжина] для 16×16);
#  16×16 — два потоки по 64 байти (другий одразу за першим), 8×8 — один на 32 байти.
# =====================================================================
_EV = ((0,25,25),(0,2,1),(0,3,1),(0,4,2),(0,5,3),(1,6,4),(1,7,5),(1,8,6),(1,9,7),(2,10,8),(2,11,9),(2,12,10),(2,13,11),(3,14,12),(3,15,13),(3,16,14),(3,17,15),(4,18,16),(4,19,17),(5,20,18),(5,21,19),(6,22,20),(6,23,21),(7,24,22),(7,24,23),(0,26,1),(1,27,2),(2,28,4),(3,29,8),(4,30,12),(5,31,16),(6,32,18),(7,24,22))
_EVK = tuple(e[0] for e in _EV); _EVM = tuple(e[1] for e in _EV); _EVL = tuple(e[2] for e in _EV)
_RT = (128,64,96,32,112,48,80,16,120,56,88,24,104,40,72,8,124,60,92,28,108,44,76,12,116,52,84,20,100,36,68,4,126,62,94,30,110,46,78,14,118,54,86,22,102,38,70,6,122,58,90,26,106,42,74,10,114,50,82,18,98,34,66,2,127,63,95,31,111,47,79,15,119,55,87,23,103,39,71,7,123,59,91,27,107,43,75,11,115,51,83,19,99,35,67,3,125,61,93,29,109,45,77,13,117,53,85,21,101,37,69,5,121,57,89,25,105,41,73,9,113,49,81,17,97,33,65,1)
_CTX = {0x00: (0x1c0, 1), 0x10: (0x180, 1), 0x20: (0xc0, 1), 0x30: (0x180, 3)}


def _order(bt, n):
    seq = []
    if bt == 3:
        for j in range(n):
            for pl in range(8):
                seq.append((pl, j, pl))
        return seq
    i = plane = j = 0
    while j < n:
        for k in range(7, -1, -1):
            seq.append((plane, j, k))
            seq.append((plane + 1, j + 1 if j + 1 < n else None, k))
        j += 2
        if bt == 1:
            i = (i + 32) & 255
            if i == 0:
                plane = (plane + 2) & 7
        elif bt == 2:
            i = (i + 32) & 255
            if i == 0:
                plane ^= 2
    return seq


def sdd1_decode(r, p, n):
    """(дані, байтів потоку). Біти читаються старшим уперед, з 4-го біта першого байта."""
    h0 = r[p]
    bt = h0 >> 6
    hi, lo = _CTX[h0 & 0x30]
    L = len(r)
    bp = 4
    ctr = [0] * 8
    cs = [0] * 32
    mps = [0] * 32
    prev = [0] * 8
    out = bytearray(n)
    order = _order(bt, n)
    for pl, j, k in order:
        pv = prev[pl]
        c = ((pl & 1) << 4) | ((pv & hi) >> 5) | (pv & lo)
        st = cs[c]
        kk = _EVK[st]
        ct = ctr[kk]
        if not ct:
            q = p + (bp >> 3)
            b = (r[q] >> (7 - (bp & 7))) & 1 if q < L else 0
            bp += 1
            if not b:
                ct = 0x80 + (1 << kk)
            else:
                t = 0
                for _ in range(kk):
                    q = p + (bp >> 3)
                    t = (t << 1) | ((r[q] >> (7 - (bp & 7))) & 1 if q < L else 0)
                    bp += 1
                ct = _RT[(t << (7 - kk)) | (0x7f >> kk)]
        ct -= 1
        if ct == 0x80:
            ctr[kk] = 0
            cs[c] = _EVM[st]
            b = mps[c]
        elif ct == 0:
            ctr[kk] = 0
            cs[c] = _EVL[st]
            if st < 2:
                mps[c] ^= 1
                b = mps[c]
            else:
                b = mps[c] ^ 1
        else:
            ctr[kk] = ct
            b = mps[c]
        prev[pl] = ((pv << 1) | b) & 0xFFFF
        if b and j is not None:
            out[j] |= 1 << k
    return bytes(out), (bp + 7) >> 3


_RINV = [dict() for _ in range(8)]
for _k in range(8):
    for _t in range(128):
        if (_t | (0x7f >> _k)) == _t:
            _RINV[_k][_RT[_t]] = _t


def sdd1_encode(data, hdr):
    data = bytes(data)
    n = len(data)
    bt = hdr >> 6
    hi, lo = _CTX[hdr & 0x30]
    cs = [0] * 32
    mps = [0] * 32
    prev = [0] * 8
    words = []
    act = [-1] * 8
    cnt = [0] * 8
    for pl, j, k in _order(bt, n):
        b = (data[j] >> k) & 1 if j is not None else 0
        pv = prev[pl]
        c = ((pl & 1) << 4) | ((pv & hi) >> 5) | (pv & lo)
        st = cs[c]
        kk = _EVK[st]
        if act[kk] < 0:
            words.append([kk, None])
            act[kk] = len(words) - 1
            cnt[kk] = 0
        if b == mps[c]:
            cnt[kk] += 1
            if cnt[kk] == (1 << kk):
                words[act[kk]][1] = -1
                act[kk] = -1
                cs[c] = _EVM[st]
        else:
            words[act[kk]][1] = cnt[kk]
            act[kk] = -1
            cs[c] = _EVL[st]
            if st < 2:
                mps[c] ^= 1
        prev[pl] = ((pv << 1) | b) & 0xFFFF
    acc = hdr >> 4
    nb = 4
    out = bytearray()
    for kk, w in words:
        if w is None or w < 0:
            acc <<= 1
            nb += 1
        else:
            acc = (acc << (1 + kk)) | (1 << kk) | (_RINV[kk][w + 1] >> (7 - kk))
            nb += 1 + kk
        while nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 0xFF)
        acc &= (1 << nb) - 1
    if nb:
        out.append((acc << (8 - nb)) & 0xFF)
    return bytes(out)


_MMC0 = (0, 1, 2, 3)


def _s2o(bank, addr, mmc=_MMC0):
    if bank < 0xC0:
        return None
    return mmc[(bank >> 4) & 3] * 0x100000 + (bank & 0x0F) * 0x10000 + addr


def _o2s(off):
    return 0xC0 | ((off >> 20) << 4) | ((off >> 16) & 0x0F), off & 0xFFFF


def _w(r, o):
    return r[o] | r[o + 1] << 8


def _sx(v):
    return v - 65536 if v > 32767 else v


def _frame(r, p):
    c = r[p]
    if not 1 <= c <= 40:
        return None
    q = p + 3
    recs = []
    for _ in range(c):
        if q + 9 > len(r):
            return None
        t = r[q]
        if t > 1:
            return None
        x = _sx(_w(r, q + 1))
        y = _sx(_w(r, q + 3))
        if abs(x) > 128 or abs(y) > 128:
            return None
        o = _s2o(r[q + 7], _w(r, q + 5))
        if o is None or o >= len(r):
            return None
        if t:
            ln = r[q + 8]
            if not ln:
                return None
            recs.append((q, 1, o, ln))
            q += 9
        else:
            recs.append((q, 0, o, 0))
            q += 8
    return recs


_SIG_SDD1 = _re.compile(rb'\xa9\x01\x8d\x01\x48|\xa9\x01\x8f\x01\x48\x00')


def so_scan(rom):
    r = bytes(rom)
    if len(r) < 0x400000 or r[0x7FD5] & 0x0F not in (2, 5) or r[0x7FD6] not in (0x43, 0x45):
        return []
    if not r[0x7FC0:0x7FCA].upper().startswith(b'STAR OCEAN'):
        return []
    singles = {}          # off -> n

    def single(off, n):
        if off is not None and 0 < n <= 0x10000 and off < len(r):
            singles[off] = max(n, singles.get(off, 0))
    # 1) DMA з безпосередніми адресами в коді
    for m in _SIG_SDD1.finditer(r, 0, 0x400000):
        s = m.start()
        b0 = max(0, s - 0x80)
        seg = r[b0:s]
        mmc = list(_MMC0)
        for mm in _re.finditer(rb'\xa9(.)\x8d([\x04-\x07])\x48', r[max(0, s - 0x300):s], _re.S):
            mmc[mm.group(2)[0] - 4] = mm.group(1)[0] & 0x0F
        for mm in _re.finditer(rb'\xa2(..)\x8e\x02\x43\xa9(.)\x8d\x04\x43\xa2(..)\x8e\x05\x43', seg, _re.S):
            if len(seg) - mm.end() > 0x30 or not _w(seg, mm.start(3)):
                continue
            single(_s2o(mm.group(2)[0], _w(seg, mm.start(1)), mmc), _w(seg, mm.start(3)) or 0x10000)
    # 2) таблиці [адреса][банк][розмір] і [адреса][банк] (розмір у коді)
    for m in _re.finditer(rb'\xbf(..)(.)\x8d\x02\x43\xbf(..)\2\x8d\x05\x43(?:\xe2\x20)?\xbf(..)\2\x8d\x04\x43', r[:0x400000], _re.S):
        t = _s2o(m.group(2)[0], _w(r, m.start(1)))
        if t is None:
            continue
        for i in range(256):
            e = r[t + 5 * i:t + 5 * i + 5]
            if e == bytes(5):
                continue
            if len(e) < 5 or e[2] < 0xC0:
                break
            single(_s2o(e[2], _w(e, 0)), _w(e, 3))
    for m in _re.finditer(rb'\xbf(..)(.)\x8d\x02\x43(?:\xe2\x20)?\xbf(..)\2\x8d\x04\x43(?:\xa9.\x8d.\x43)?\xa2(..)\x8e\x05\x43', r[:0x400000], _re.S):
        t = _s2o(m.group(2)[0], _w(r, m.start(1)))
        if t is None or _w(r, m.start(3)) != _w(r, m.start(1)) + 2:
            continue
        for i in range(64):
            e = r[t + 3 * i:t + 3 * i + 3]
            if len(e) < 3 or e[2] < 0xC0:
                break
            single(_s2o(e[2], _w(e, 0)), _w(r, m.start(4)))
    # 3) таблиця з кроком 9: [адреса][банк]…, 0x200 байт
    for m in _re.finditer(rb'\xbf(..)(.)\x8d\x04\x43(?:\xc2\x20)?\xbf(..)\2\x8d\x02\x43\xa9(..)\x8d\x05\x43', r[:0x400000], _re.S):
        if _w(r, m.start(1)) != _w(r, m.start(3)) + 2 or b'\x0a\x0a\x0a\x6d' not in r[max(0, m.start() - 48):m.start()]:
            continue
        t = _s2o(m.group(2)[0], _w(r, m.start(3)))
        if t is None:
            continue
        for i in range(64):
            e = r[t + 9 * i:t + 9 * i + 3]
            if len(e) < 3 or e[2] < 0xC0:
                break
            single(_s2o(e[2], _w(e, 0)), _w(r, m.start(4)))
    # 4) списки анімації тайлів: таблиця слів у тому ж банку, елементи — адреси по 3 байти, 0x400
    for m in _re.finditer(rb'\xbf(..)(.)\x8d\xc7\x04\x8d\xca\x04', r[:0x400000], _re.S):
        tb = _s2o(m.group(2)[0], _w(r, m.start(1)))
        if tb is None:
            continue
        base = tb & ~0xFFFF
        first = min([_w(r, tb + 2 * i) for i in range(1, 8) if _w(r, tb + 2 * i)] or [0])
        cnt = (first - (tb & 0xFFFF)) // 2
        if not 1 < cnt < 128:
            continue
        ptrs = [_w(r, tb + 2 * i) for i in range(1, cnt)]
        ls = sorted(set(ptrs))
        for i, p in enumerate(ls):
            end = ls[i + 1] if i + 1 < len(ls) else p + 0x18
            for q in range(base + p, base + end, 3):
                o = _s2o(r[q + 2], _w(r, q))
                if o is not None and o < 0x400000:
                    single(o, 0x400)
    # 5) спрайти
    frames = []
    for p in range(0, min(len(r), 0x400000) - 16):
        if not 1 <= r[p] <= 40 or r[p + 3] > 1 or r[p + 10] < 0xC0:
            continue
        recs = _frame(r, p)
        if recs:
            frames.append(recs)
    cache = {}

    def piece(o, t, ln):
        k = (o, t, ln)
        if k not in cache:
            if t:
                d1, c1 = sdd1_decode(r, o, 64)
                if c1 not in (ln, ln - 1):
                    cache[k] = None
                else:
                    d2, c2 = sdd1_decode(r, o + ln, 64)
                    cache[k] = (t, ln, d1 + d2, ln + c2)
            else:
                d1, c1 = sdd1_decode(r, o, 32)
                cache[k] = (t, 0, d1, c1)
        return cache[k]
    pinfo = {}
    refs = {}
    for recs in frames:
        infos = [piece(o, t, ln) for q, t, o, ln in recs]
        if any(x is None for x in infos):
            continue
        if not any(t for q, t, o, ln in recs):
            # лише 8×8: шматки мають іти поспіль
            ok = all(recs[i + 1][2] - recs[i][2] in (infos[i][3], infos[i][3] + 1) for i in range(len(recs) - 1))
            if not ok or len(recs) < 2:
                continue
        if any(o in pinfo and pinfo[o][:2] != x[:2] for (q, t, o, ln), x in zip(recs, infos)):
            continue
        for (q, t, o, ln), x in zip(recs, infos):
            pinfo[o] = x
            refs.setdefault(o, set()).add(q)
    # шматки, що налазять один на одного, — відкидаємо пізніший
    last_end = -1
    for o in sorted(pinfo):
        if o < last_end:
            del pinfo[o]
            continue
        last_end = o + pinfo[o][3]
    starts = sorted(set(pinfo) | set(singles))
    res = []
    # серії шматків, що йдуть поспіль
    run = []

    def flush():
        if not run:
            return
        o0 = run[0]
        last = run[-1]
        end = last + pinfo[last][3]
        nxt = [s for s in starts[starts.index(last) + 1:starts.index(last) + 2]]
        if nxt and nxt[0] == end + 1:
            end += 1
        data = b''.join(pinfo[o][2] for o in run)
        meta = {'p': [(o - o0, pinfo[o][0], r[o] & 0xF0, (r[o + pinfo[o][1]] & 0xF0) if pinfo[o][0] else 0,
                       sorted(refs[o])) for o in run]}
        res.append([o0, len(data), end - o0, 'sdfr', meta])
        run.clear()
    for o in sorted(pinfo):
        if run:
            last = run[-1]
            e = last + pinfo[last][3]
            if o in (e, e + 1) and len(run) < 64:
                run.append(o)
                continue
            flush()
        run.append(o)
    flush()
    taken = [(e[0], e[0] + e[2]) for e in res]
    for o, n in sorted(singles.items()):
        if o in pinfo:
            continue
        d, c = sdd1_decode(r, o, n)
        i = starts.index(o)
        if i + 1 < len(starts) and starts[i + 1] - o in (c + 1,):
            c += 1
        if i + 1 < len(starts) and starts[i + 1] < o + c:
            continue                # налазить на інший блок — сумнівний
        res.append([o, n, c, 'sddb', {'h': r[o] & 0xF0}])
    res.sort()
    return res


# =====================================================================
#  Street Fighter Alpha 2: графіка персонажів — записи [к-сть·32 байти][адреса][банк][VRAM]
#  в одному банку (підпрограма ставить DB з LDA #банк / PHA / PLB). Записи без явної таблиці,
#  тож беруться всі схожі на запис і лишаються ті, чий потік закінчується рівно там, де
#  починається інший такий потік (потоки лежать впритул). Плюс потоки з безпосередніми
#  значеннями в коді (LDA #банк / STA $0307,y …). Розмір задає гра — він лишається тим самим.
# =====================================================================
_SFA_REC = _re.compile(rb'\xa9(.)\x48\xab\xc2\x21\x68.{0,96}?\xb9\x03\x00\x95\x07\xc2\x21\xb9\x00\x00'
                       rb'\x29\xff\x00\x0a\x0a\x0a\x0a\x0a\x95\x03', _re.S)
_SFA_Q = _re.compile(rb'\xa9(.)\x99([\x07\x0f\x17\x1f])\x03', _re.S)


def _sfa_bank(orig, off):
    """Байт банку для нового місця — зі збереженням стилю оригіналу ($8x–$Bx чи $Cx–$Fx)."""
    b = _o2s(off)[0]
    return b if orig & 0x40 else b & ~0x40


def _sfa_lsearch(r, o, q, mx=0x8000):
    """Розмір (кратний 32), з яким потік із o закінчується рівно перед q, або None."""
    tgt = q - o
    lo, hi = 1, mx // 32
    if sdd1_decode(r, o, hi * 32)[1] < tgt - 1:
        return None
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if sdd1_decode(r, o, mid * 32)[1] <= tgt:
            lo = mid
        else:
            hi = mid - 1
    return lo * 32 if sdd1_decode(r, o, lo * 32)[1] >= tgt - 1 else None


def sfa_scan(rom):
    r = bytes(rom)
    if len(r) < 0x400000 or r[0x7FD5] & 0x0F not in (2, 5) or r[0x7FD6] not in (0x43, 0x45):
        return []
    m = _SFA_REC.search(r, 0, 0x400000)
    if not m:
        return []
    bank = m.group(1)[0] | 0x40
    t0 = _s2o(bank, 0)
    if t0 is None:
        return []
    L = min(len(r), 0x400000)
    cand = {}
    refs = {}
    for i in range(t0, min(t0 + 0x10000, L) - 6):
        n = r[i]
        b = r[i + 3] | 0x40
        if not n or b < 0xC0 or b == bank:
            continue
        o = _s2o(b, r[i + 1] | r[i + 2] << 8)
        if o is None or o >= L:
            continue
        cand[o] = max(cand.get(o, 0), n * 32)
        refs.setdefault(o, []).append(('r', i))
    starts = set(cand)
    ss = sorted(starts)
    import bisect
    ends = {}
    for o, n in cand.items():
        ends[o] = o + sdd1_decode(r, o, n)[1]
    nxt = {}
    for o, e in ends.items():
        if e in starts and e != o:
            nxt[o] = e
        elif e + 1 in starts:
            nxt[o] = e + 1
    has_prev = set(nxt.values())
    good = set()
    for h in nxt:
        if h in has_prev:
            continue
        ch = [h]
        while ch[-1] in nxt and len(ch) < 100000:
            ch.append(nxt[ch[-1]])
        if len(ch) >= 3:            # кілька потоків впритул — не випадковість
            good.update(ch)
    for o, e in ends.items():       # перенесений потік у вільному місці (FF до й після)
        if (o not in good and o > 0 and r[o - 1] == 0xFF and r[o] != 0xFF
                and r[e:e + 8] == b'\xff' * 8 and r[o:e].count(0xFF) * 2 < e - o):
            good.add(o)
    singles = {o: cand[o] for o in good}
    srefs = {o: list(refs[o]) for o in good}
    # безпосередні значення в коді: черга DMA ($0300 + 8·k)
    for mq in _SFA_Q.finditer(r, 0, 0x40000):
        b = mq.group(1)[0] | 0x40
        if b < 0xC0:
            continue
        sl = mq.group(2)[0] - 7
        w0 = max(0, mq.start() - 60)
        w = r[w0:mq.start() + 60]
        sz = _re.search(rb'\xa9(..)\x99' + bytes((3 + sl,)) + rb'\x03', w, _re.S)
        ad = _re.search(rb'\xa9(..)\x99' + bytes((5 + sl,)) + rb'\x03', w, _re.S)
        if sz and ad:
            o = _s2o(b, _w(ad.group(1), 0))
            n = _w(sz.group(1), 0)
            if o is not None and o < L and 0 < n <= 0x8000:
                singles[o] = max(n, singles.get(o, 0))
                srefs.setdefault(o, []).append(('i', mq.start() + 1, w0 + ad.start() + 1))
    res = []
    ss = sorted(singles)
    end = 0
    for k, o in enumerate(ss):
        if o < end:
            continue
        n = singles[o]
        c = ends[o] - o if o in ends and cand.get(o) == n else sdd1_decode(r, o, n)[1]
        nx = ss[k + 1] if k + 1 < len(ss) else None
        if nx is not None and nx < o + c - 1:
            continue                # налазить на інший потік — сумнівний
        if o not in good and nx is not None and nx - o - c > 1 and nx - o <= 0x4000:
            # розмір із коду може бути меншим, ніж гра бере деінде: беремо повний,
            # якщо потік дотягує рівно до наступного
            l2 = _sfa_lsearch(r, o, nx)
            if not l2 or l2 < n:
                continue            # справжнього розміру не видно: гра може брати більше — не чіпаємо
            n = l2
            c = sdd1_decode(r, o, n)[1]
        res.append([o, n, c, 'sfab', {'h': r[o] & 0xF0, 'refs': tuple(srefs.get(o, ()))}])
        end = o + c
    return res


class SFAFmt(Fmt):
    """Street Fighter Alpha 2: розмір задає гра (лишається тим самим); адреси — у записах
    графіки та в коді, тож потік можна перенести у вільне місце (FF) того самого розміру банку."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4].get('refs', ()) if len(e) > 4 and isinstance(e[4], dict) else ()

    def pointers(self, app, e):
        return [x[1] for x in self._refs(e)]

    def bank_size(self, dlg):
        return 0x10000          # адреса джерела DMA 16-бітна: потік не може переходити банк

    def blob(self, dlg, d, comp):
        e = dlg.entry
        key = ('sdd1', bytes(d))
        if key not in dlg.cache:
            try:
                if len(d) != e[1]:
                    raise ValueError('Розмір цього блоку задає гра: потрібно рівно %d байт.' % e[1])
                dlg.cache[key] = (sdd1_encode(d, e[4]['h']), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def avail(self, dlg):
        # місце до наступного блоку або до кінця заповнення FF після блоку
        e = dlg.entry
        rom = dlg.app.rom
        j = e[0] + e[2]
        while j < len(rom) and rom[j] == 0xFF and (j >> 16) == (e[0] >> 16):
            j += 1
        return j - e[0]

    def free_target(self, dlg):
        need = len(dlg.blob()) + 10
        rom = dlg.app.rom
        i = 0x10000
        n = min(len(rom), 0x400000)
        while i < n:
            j = rom.find(b'\xff' * 256, i, n)       # лише довгі заповнення — це вільне місце
            if j < 0:
                return None
            k = j
            while k < n and rom[k] == 0xFF:
                k += 1
            # початок банку не беремо: перед потоком має лишитися байт FF
            a = j + 1
            if (a >> 16) != ((a + need) >> 16):
                a = ((a >> 16) + 1) << 16
                a += 1
            if a + need <= k:
                return a
            i = k + 1
        return None

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not self._refs(dlg.entry):
            return ('Адресу цього потоку не знайдено: замінити можна лише на тому ж місці.', True)
        if tgt + len(dlg.blob()) > 0x400000:
            return ('S-DD1 бачить лише перші 4 МБ ROM: потік має лежати у вільному місці (FF) всередині ROM.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        bk, ad = _o2s(target)
        n = 0
        for x in self._refs(entry):
            if x[1] not in ptrs:
                continue
            if x[0] == 'r':
                p = x[1]
                app.rom[p + 1] = ad & 0xFF
                app.rom[p + 2] = ad >> 8
                app.rom[p + 3] = _sfa_bank(app.rom[p + 3], target)
            else:
                app.rom[x[1]] = _sfa_bank(app.rom[x[1]], target)
                app.rom[x[2]] = ad & 0xFF
                app.rom[x[2] + 1] = ad >> 8
            n += 1
        return n

    def reprobe(self, app, e):
        d, c = sdd1_decode(app.rom, e[0], e[1])
        return [e[0], e[1], c, 'sfab', e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        d, c = sdd1_decode(app.rom, target, entry[1])
        return [[target, entry[1], c, 'sfab', entry[4]]]


def so_pack(data, kind, meta):
    data = bytes(data)
    if kind in ('sddb', 'sfab'):
        return sdd1_encode(data, meta['h'])
    out = bytearray()
    pos = 0
    for rel, t, h1, h2, _refs in meta['p']:
        if t:
            out += sdd1_encode(data[pos:pos + 64], h1)
            out += sdd1_encode(data[pos + 64:pos + 128], h2)
            pos += 128
        else:
            out += sdd1_encode(data[pos:pos + 32], h1)
            pos += 32
    return bytes(out)


def so_unpack(rom, e):
    meta = e[4]
    if e[3] in ('sddb', 'sfab'):
        d, c = sdd1_decode(rom, e[0], e[1])
        return d, c
    out = bytearray()
    for rel, t, h1, h2, _refs in meta['p']:
        q = _refs[0]
        o = _s2o(rom[q + 7], _w(rom, q + 5))
        if t:
            d1, c1 = sdd1_decode(rom, o, 64)
            ln = rom[_refs[0] + 8]
            d2, c2 = sdd1_decode(rom, o + ln, 64)
            out += d1 + d2
        else:
            out += sdd1_decode(rom, o, 32)[0]
    return bytes(out), e[2]


class SDD1Fmt(Fmt):
    """Star Ocean: розмір розпакованих даних задає DMA — він має лишитися тим самим; лише на місце."""
    SNES_POINTERS = False

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'його адресу записано в коді й таблицях гри.'

    def blob(self, dlg, d, comp):
        e = dlg.entry
        key = ('sdd1', bytes(d))
        if key not in dlg.cache:
            try:
                if len(d) != e[1]:
                    raise ValueError('Розмір цього блоку задає код гри: потрібно рівно %d байт.' % e[1])
                dlg.cache[key] = (so_pack(d, e[3], e[4]), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def update_tables(self, app, entry, blob, data_len):
        if entry[3] != 'sdfr':
            return
        rom = app.rom
        pos = entry[0]
        for rel, t, h1, h2, refs in entry[4]['p']:
            bank, addr = _o2s(pos)
            if t:
                c1 = sdd1_decode(rom, pos, 64)[1]
                if c1 > 255:
                    raise ValueError('Стиснений шматок спрайта довший за 255 байт.')
                c2 = sdd1_decode(rom, pos + c1, 64)[1]
                for q in refs:
                    rom[q + 5] = addr & 0xFF
                    rom[q + 6] = addr >> 8
                    rom[q + 7] = bank
                    rom[q + 8] = c1
                pos += c1 + c2
            else:
                c1 = sdd1_decode(rom, pos, 32)[1]
                for q in refs:
                    rom[q + 5] = addr & 0xFF
                    rom[q + 6] = addr >> 8
                    rom[q + 7] = bank
                pos += c1

    def reprobe(self, app, e):
        return e


def detect(rom, platform):
    r = rom
    return platform == 'snes' and len(r) >= 0x400000 and r[0x7FD6] in (0x43, 0x45) and r[0x7FD5] & 0x0F in (2, 5)


def scan_tables(rom, platform):
    if platform != 'snes':
        return []
    return so_scan(rom) or sfa_scan(rom)


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    if e[3] not in ('sddb', 'sdfr', 'sfab'):
        return None
    return so_unpack(rom, e)


def pack(data, kind, meta):
    return so_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'sddb': SDD1Fmt, 'sdfr': SDD1Fmt, 'sfab': SFAFmt}
