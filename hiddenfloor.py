# -*- coding: utf-8 -*-
"""Плагін Rozpack. Hidden Floor: архіви ресурсів Back to Stone (GBA).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Hidden Floor (Back to Stone, GBA)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'hfbs': 'Hidden Floor LZ (Back to Stone)'}


# =====================================================================
#  Потік: [N (LE-слово)] і далі командні байти. Біти 8..0 «вікна» (біт 8 — молодший біт
#  попереднього командного байта, спершу 0) задають три групи дій, що перекриваються бітами:
#    C = T[біти 8..5], B = T[біти 5..2], A = T2[біти 2..0].
#  Дії: l — літерал(и) з потоку, d — копія з новою відстанню (байт потоку + 1), p — копія
#  з попередньою відстанню. Розпаковувач у IWRAM (копія з ROM) виконує цілі команди, доки
#  не набере N байтів; частина ресурсів має ще 4 байти «понад» N, і гра ними користується
#  (наприклад, карта титульного екрана), тож вони — частина даних, а кодер закінчує точно.
#  Архів: таблиця 32-бітових зміщень від початку таблиці (перший запис 0). Головний архів
#  має перед потоком 4-байтовий заголовок ресурсу (b3 ≥ 2 — стиснений), другий — ні.
#  Розмір нестисненого ресурсу гра бере як різницю сусідніх зміщень, тому нестиснені
#  ресурси прямо перед стисненим переносяться разом із ним. Rozpack переписує зміщення
#  в таблиці, тож блоки можна переносити.
# =====================================================================
_K = 12     # станів на вузол (однакової ціни, різні відстані)
_MD = 12    # варіантів відстані для копії
_RC = 16    # наскільки далеко дивитися, чи відстань ще знадобиться
_SLACK = 0  # стани, дорожчі за найкращий більше ніж на стільки, відкидаються
_HF_SIG = bytes.fromhex('4346f8b4028802305218904600' + '24e2433c23')

_T = (((0, 3),), ((0, 2), (1, 2)), ((0, 1), (1, 2)), ((0, 1), (1, 3)), ((1, 2), (0, 1)),
      ((1, 2), (1, 2)), ((1, 3),), ((1, 4),), ((0, 2),), ((0, 1), (1, 2)), ((1, 2),), ((1, 3),),
      ((2, 1), (0, 1)), ((2, 1), (1, 2)), ((2, 2),), ((2, 3),))
_T2 = (((0, 2),), ((0, 1), (1, 2)), ((1, 2),), ((1, 3),), ((0, 1),), ((1, 2),), ((2, 1),), ((2, 2),))


def hf_decode(r, p, maxn=0x10000):
    """(дані, довжина потоку) або None."""
    n0 = len(r)
    if p + 3 > n0:
        return None
    n = r[p] | r[p + 1] << 8
    if not n:
        return None
    q = p + 2
    out = bytearray()
    dist = 0
    r4 = 0
    T, T2 = _T, _T2
    while len(out) < n:
        if q >= n0:
            return None
        b = r[q]
        q += 1
        r4 = (r4 << 8 | b) & 0x1FF
        for ops in (T[r4 >> 5 & 15], T[b >> 2 & 15], T2[b & 7]):
            for k, c in ops:
                if k == 0:
                    if q + c > n0:
                        return None
                    out += r[q:q + c]
                    q += c
                else:
                    if k == 1:
                        if q >= n0:
                            return None
                        dist = r[q] + 1
                        q += 1
                    if not dist or dist > len(out):
                        return None        # гра читала б пам'ять перед буфером
                    for _ in range(c):
                        out.append(out[-dist])
    return bytes(out), q - p


def _opts(table, idx):
    return [(i, table[i]) for i in idx]


def hf_encode(data, ov=0):
    """ov — скільки останніх байтів даних розпаковувач дописує «понад» N із заголовка
    (у грі ці байти теж ідуть у справу, тож відтворюємо їх точно)."""
    d = bytes(data)
    n = len(d)
    nh = n - ov
    if not 0 < nh < 0x10000:
        raise ValueError('Розмір даних має бути від %d до %d байтів' % (ov + 1, ov + 0xFFFF))
    # для кожної позиції — найближчі відстані для копій довжиною 2..4
    best = [None] * n
    last = {}
    for i in range(n):
        m = {}
        if i + 2 <= n:
            key = d[i:i + 2]
            lst = last.get(key)
            if lst:
                cands = []
                for j in reversed(lst):
                    dd = i - j
                    if dd > 256:
                        break
                    L = 2
                    while L < 12 and i + L < n and d[i + L] == d[i + L - dd]:
                        L += 1
                    cands.append((-L, dd))
                cands.sort()
                for c in (2, 3, 4):
                    v = [dd for nl, dd in cands if -nl >= c][:_MD]
                    if v:
                        m[c] = v
                if len(lst) > 96:
                    del lst[:len(lst) - 96]
                lst.append(i)
            else:
                last[key] = [i]
        best[i] = m
    # динамічне програмування по групах: вузол (позиція, фаза C/B/A, обмежувальний біт),
    # у вузлі — до двох станів (ціна, відстань, зворотне посилання) з різними відстанями
    END = n + 12
    TABS = (_T, _T, _T2)
    nodes = [dict() for _ in range(END + 1)]
    nodes[0][(0, 0)] = [(0, 0, None)]

    def step(ops, pos, dist, bs=b''):
        """Усі варіанти (нова позиція, відстань, байти потоку) для групи дій."""
        if not ops:
            yield pos, dist, bs
            return
        k, c = ops[0]
        rest = ops[1:]
        if pos >= n:
            if k == 0:
                yield from step(rest, pos + c, dist, bs + bytes(c))
            elif k == 1:
                yield from step(rest, pos + c, 1, bs + b'\0')
            elif dist and dist <= pos:
                yield from step(rest, pos + c, dist, bs)
            return
        if k == 0:
            lit = d[pos:pos + c]
            if pos + c > n:
                lit += bytes(pos + c - n)
            yield from step(rest, pos + c, dist, bs + lit)
        elif k == 1:
            if pos + c > n:
                return
            for dd in best[pos].get(c, ()):
                yield from step(rest, pos + c, dd, bs + bytes((dd - 1,)))
        else:
            if not dist or dist > pos or pos + c > n:
                return
            for t in range(c):
                if d[pos + t] != d[pos + t - dist]:
                    return
            yield from step(rest, pos + c, dist, bs)

    def _run(pos, dist):
        if not dist or dist > pos:
            return 0
        k = 0
        while k < _RC and pos + k < n and d[pos + k] == d[pos + k - dist]:
            k += 1
        return k

    final = None
    for pos in range(END + 1):
        nd = nodes[pos]
        if not nd:
            continue
        for (ph, bit), sts in sorted(nd.items()):
            if ph == 0 and pos >= nh:
                # тут розпаковувач зупиняється: точно в кінці даних — ідеально,
                # далі — лише якщо інакше ніяк (зайві нулі за буфером)
                if pos >= n:
                    k = (pos - n, sts[0][0])
                    if final is None or k < final[0]:
                        final = (k, sts[0])
                continue
            tab = TABS[ph]
            if ph == 2:
                idxs = range(bit << 2, (bit << 2) + 4)
            else:
                idxs = range(bit << 3, (bit << 3) + 8)
            nph = (ph + 1) % 3
            for st in sts:
                cost, dist, _bp = st
                for i in idxs:
                    for npos, ndist, bs in step(tab[i], pos, dist):
                        if npos > END:
                            continue
                        ncost = cost + len(bs) + (1 if ph == 0 else 0)
                        key = (nph, i & 1)
                        lst = nodes[npos].get(key)
                        new = (ncost, ndist, (pos, ph, bit, st, i, bs))
                        if lst is None:
                            nodes[npos][key] = [new]
                            continue
                        if ncost > lst[0][0] + _SLACK:
                            continue
                        for j, o in enumerate(lst):
                            if o[1] == ndist:
                                if ncost < o[0]:
                                    lst[j] = new
                                    break
                                new = None
                                break
                        else:
                            lst.append(new)
                        if new is None:
                            continue
                        lst.sort(key=lambda t: (t[0], -_run(npos, t[1])))
                        lim = lst[0][0] + _SLACK
                        while lst[-1][0] > lim or len(lst) > _K:
                            lst.pop()
    if final is None:
        raise ValueError('Не вдалося стиснути дані')
    # відновлення шляху
    groups = []
    st = final[1]
    while st[2] is not None:
        ppos, ph, bit, pst, i, bs = st[2]
        groups.append((ph, i, bs))
        st = pst
    groups.reverse()
    out = bytearray((nh & 0xFF, nh >> 8))
    for k in range(0, len(groups), 3):
        (_, ci, b1), (_, bi, b2), (_, ai, b3) = groups[k:k + 3]
        out.append((ci & 7) << 5 | (bi & 7) << 2 | ai)
        out += b1 + b2 + b3
    return bytes(out)


# ---------------------------------------------------------------------
#  Архіви
# ---------------------------------------------------------------------
def _arch_kind(r, B, offs):
    """'h' — ресурси з 4-байтовим заголовком, 'd' — голі потоки, None — не архів."""
    h = dd = 0
    for o in offs:
        e = B + o
        if e + 6 > len(r):
            return None
        if r[e + 3] < 2:
            h += 1           # нестиснений ресурс (лише в архіві із заголовками)
            continue
        if r[e + 3] <= 3 and hf_decode(r, e + 4):
            h += 1
        elif hf_decode(r, e):
            dd += 1
        else:
            return None
    if dd and not h:
        return 'd'
    if h and not dd:
        return 'h'
    return None


def hf_archives(r):
    """[(база таблиці, кількість записів, вид)] — спершу найбільші; вкладені відкидаються."""
    L = len(r)
    cand = []
    for B in range(0, L - 16, 4):
        if r[B:B + 4] != b'\0\0\0\0':
            continue
        f = struct.unpack_from('<I', r, B + 4)[0]
        if f < 8 or f & 3 or f > 0x40000 or B + f > L:
            continue
        N = f // 4
        offs = struct.unpack_from('<%dI' % N, r, B)
        if any(offs[i] > offs[i + 1] for i in range(1, N - 1)) or B + offs[-1] + 6 > L:
            continue
        if len(set(offs[1:])) != N - 1:
            continue
        cand.append((B, N, offs))
    cand.sort(key=lambda t: -t[1])
    res = []
    spans = []
    for B, N, offs in cand:
        if any(a <= B < b for a, b in spans):
            continue
        k = _arch_kind(r, B, offs[1:])
        if not k:
            continue
        res.append((B, N, k))
        spans.append((B, B + offs[-1] + 4))
    return res


def hf_scan(rom):
    r = bytes(rom)
    if r.find(_HF_SIG) < 0:
        return []
    out = []
    for B, N, k in hf_archives(r):
        offs = struct.unpack_from('<%dI' % N, r, B)
        order = sorted(range(1, N), key=lambda i: offs[i])
        for j, i in enumerate(order):
            e = B + offs[i]
            nxt = B + offs[order[j + 1]] if j + 1 < len(order) else None
            if k == 'h':
                if r[e + 3] < 2:
                    continue
                x = hf_decode(r, e + 4)
                hl = 4
            else:
                x = hf_decode(r, e)
                hl = 0
            if not x:
                continue
            # Нестиснені ресурси прямо перед цим: гра рахує їхній розмір як різницю сусідніх
            # зміщень у таблиці, тож при перенесенні вони мають їхати разом із цим ресурсом.
            pre = []
            jj = j - 1
            while k == 'h' and jj >= 0 and r[B + offs[order[jj]] + 3] < 2:
                pre.append(order[jj])
                jj -= 1
            pre.reverse()
            start = B + offs[pre[0]] if pre else e
            clen = hl + x[1]
            if nxt is None:                    # останній ресурс архіву: місце — лише його власне
                nxt = e + clen
            clen = min(clen, nxt - e) + (e - start)
            m = {'tab': B, 'idx': i, 'head': r[e:e + hl].hex(), 'room': nxt - start,
                 'ov': len(x[0]) - (r[e + hl] | r[e + hl + 1] << 8)}
            if pre:
                m['pre'] = e - start
                m['pidx'] = tuple((q, offs[q] + B - start) for q in pre)
            out.append([start, len(x[0]), clen, 'hfbs', m])
    return out


def _skip(m):
    return m.get('pre', 0) + len(m.get('head', '')) // 2


def hf_unpack(rom, e):
    x = hf_decode(bytes(rom), e[0] + _skip(e[4] or {}))
    return (x[0], e[2]) if x else None


def hf_pack(data, kind, meta, rom=None, off=0):
    """Потік із заголовком ресурсу; з rom і off — ще й нестиснені ресурси, що стоять перед ним."""
    m = meta or {}
    pre = m.get('pre', 0)
    if pre and rom is None:
        raise ValueError('Перед ресурсом лежать нестиснені — потрібен ROM')
    return (bytes(rom[off:off + pre]) if pre else b'') + bytes.fromhex(m.get('head', '')) + hf_encode(data, m.get('ov', 0))


class HFFmt(Fmt):
    """Ресурс архіву Back to Stone: перенесення — зі зміною зміщення в таблиці архіву."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        m = e[4] or {}
        return [m['tab'] + 4 * q for q, _rel in m.get('pidx', ())] + [m['tab'] + 4 * m['idx']]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        return hf_pack(data, e[3], e[4], rom, e[0])

    def blob(self, dlg, d, comp):
        if comp != 4:
            return None
        e = dlg.entry
        key = ('hfbs', bytes(d))
        c = getattr(dlg, '_hf_cache', None)
        if c is None or c[0] != key:
            try:
                c = (key, hf_pack(d, e[3], e[4], dlg.app.rom, e[0]), None)
            except ValueError as ex:
                c = (key, bytes(d), str(ex))
            dlg._hf_cache = c
        dlg.err = c[2]
        return c[1]

    def meta_lines(self, app, e):
        m = e[4] or {}
        if not m.get('pre'):
            return None
        return ['Перед ресурсом %d нестиснених (%d байтів) — переносяться разом із ним.'
                % (len(m['pidx']), m['pre'])]

    def room(self, app, entry):
        return max(entry[2], (entry[4] or {}).get('room', 0))

    def target_problem(self, dlg, tgt):
        m = dlg.entry[4] or {}
        if tgt & 3:
            return ('Ресурс має починатися з адреси, кратної 4 (гра читає заголовок словом).', True)
        if tgt <= m.get('tab', 0):
            return ('Ресурс можна перенести лише за адресу після початку таблиці архіву (%06X): '
                    'зміщення в таблиці не може бути від\'ємним.' % m['tab'], True)
        return None

    def go_check(self, dlg, tgt, blob):
        p = self.target_problem(dlg, tgt)
        return ('Невдала адреса', p[0]) if p else None

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        n = 0
        for q, rel in tuple(m.get('pidx', ())) + ((m['idx'], m.get('pre', 0)),):
            p = m['tab'] + 4 * q
            if p in ptrs:
                struct.pack_into('<I', app.rom, p, target + rel - m['tab'])
                n += 1
        return n

    def _probe(self, rom, off, m):
        hl = len(m.get('head', '')) // 2
        pre = m.get('pre', 0)
        x = hf_decode(bytes(rom), off + pre + hl)
        if not x:
            return None
        return [off, len(x[0]), pre + hl + x[1], 'hfbs',
                dict(m, head=bytes(rom[off + pre:off + pre + hl]).hex())]

    def reprobe(self, app, e):
        m = e[4] or {}
        off = m['tab'] + struct.unpack_from('<I', app.rom, m['tab'] + 4 * m['idx'])[0] - m.get('pre', 0)
        return self._probe(app.rom, off, m)

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = self._probe(app.rom, target, entry[4] or {})
        return [x] if x else []


def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_HF_SIG) >= 0


def scan_tables(rom, platform):
    return hf_scan(rom) if platform == 'gba' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return hf_unpack(rom, e)


def pack(data, kind, meta):
    return hf_pack(data, kind, meta)


def probe_block(rom, off, kind, max_size, strict):
    x = hf_decode(bytes(rom), off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'hfbs': HFFmt}
