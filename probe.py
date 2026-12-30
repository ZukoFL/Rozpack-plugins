# -*- coding: utf-8 -*-
"""Плагін Rozpack. Probe: архіви спрайтів Mortal Kombat II (Mega Drive); LZ з кільцем 128 байт (Alien 3, SNES); LZ з гамма-кодами (Stargate, SNES);
пакувальник «FIRE» (Alien 3, Bart vs. the Space Mutants, Mega Drive); LZSS Окумури (The Terminator, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
from collections import deque

API = 1
NAME = 'Probe'
PLATFORMS = ('md', 'snes')
ORDER = 73
FORMATS = {'mk2arc': 'Probe, архів спрайтів', 'prlz': 'Probe LZ (кільце 128 байт)', 'fire': 'Probe «FIRE» (Alien 3, Mega Drive)', 'prok': 'LZSS Окумури (The Terminator, Mega Drive)',
           'prsg': 'Probe LZ з гамма-кодами (Stargate, SNES)'}


# =====================================================================
#  Архів: [N (слово)] [N зсувів по 3 байти від початку архіву] [записи]. Запис розпаковується в 128 байт
#  (4 тайли) потоком слів: командне слово — це зсув в коді розпаковувача гри (jmp $28(a2,d0.l)), кожна
#  команда виконує до 6 дій над словами виводу:
#    L — слово з потоку; Z — нульове слово; R — повтор слова на дві позиції назад;
#    B — слово з потоку w: w < 0 — копія 2 слів з відстані −w байт; w > 0 — копія (w >> 8) слів
#        з відстані (молодший байт як число зі знаком); w = 0 — кінець запису.
#  Які дії виконує кожна команда, визначаємо з коду гри (символьним виконанням обробників).
#  Архіви знаходимо за будовою таблиці; на початок архіву вказують таблиці бійців.
# =====================================================================
_MK2_LOOP_RE = _re.compile(rb'\x45\xfa(..)\x4d\xfa(..)\x28\x4f\x30\x1b\x4e\xf2\x08\x28', _re.S)
MK2_ENTRY = 128


def _s16(v):
    return v - 0x10000 if v & 0x8000 else v


def _w(r, q):
    return (r[q] << 8) | r[q + 1]


class _Engine:
    """Таблиця команд, зібрана з коду розпаковувача в цьому ROM."""

    def __init__(self, rom):
        m = _MK2_LOOP_RE.search(bytes(rom[:min(len(rom), 0x80000)]))
        if not m:
            raise ValueError('немає розпаковувача')
        p = m.start()
        self.A2 = p + 2 + _s16(int.from_bytes(m.group(1), 'big'))
        self.A6 = p + 6 + _s16(int.from_bytes(m.group(2), 'big'))
        self.LOOP = p + 10
        self.BASE = self.A2 + 0x28
        self.rom = bytes(rom[:min(len(rom), self.BASE + 0x10000)])
        self.cmd = {}
        self.seqs = {}
        for c in range(0, 0x10000, 2):
            if self.BASE + c + 2 > len(self.rom):
                break
            a = self._sym(c)
            if a is not None:
                self.cmd[c] = a
                self.seqs.setdefault(a, c)
        self.prefixes = set()
        for s in self.seqs:
            for k in range(len(s) + 1):
                self.prefixes.add(s[:k])
        self.maxlen = max(len(s) for s in self.seqs)

    def _sym(self, c):
        r = self.rom
        pc = self.BASE + c
        acts = []
        stack = []
        for _ in range(64):
            if pc == self.LOOP:
                return tuple(acts)
            if pc + 6 > len(r):
                return None
            op = _w(r, pc)
            if op == 0x301B and _w(r, pc + 2) in (0x6A0A, 0x6A0C) and _w(r, pc + 4) == 0x4BF1:
                acts.append('B')
                q = pc + 12
                o2 = _w(r, q)
                if o2 == 0x6000:
                    pc = q + 2 + _s16(_w(r, q + 2))
                elif o2 == 0x4E75 and stack:
                    pc = stack.pop()
                else:
                    return None
                continue
            if op == 0x32DB:
                acts.append('L')
                pc += 2
            elif op == 0x22DB:
                acts += ['L', 'L']
                pc += 2
            elif op == 0x32C1:
                acts.append('Z')
                pc += 2
            elif op == 0x22C1:
                acts += ['Z', 'Z']
                pc += 2
            elif op == 0x32E9 and _w(r, pc + 2) == 0xFFFC:
                acts.append('R')
                pc += 4
            elif op == 0x4EEA:
                pc = self.A2 + _s16(_w(r, pc + 2))
            elif op == 0x4E92:
                stack.append(pc + 2)
                pc = self.A2
            elif op == 0x4E96:
                stack.append(pc + 2)
                pc = self.A6
            elif op == 0x4ED2:
                pc = self.A2
            elif op == 0x4ED6:
                pc = self.A6
            elif op == 0x487A:
                stack.append(pc + 2 + _s16(_w(r, pc + 2)))
                pc += 4
            elif op & 0xFF00 == 0x6000:
                d = op & 0xFF
                pc = pc + 2 + ((d - 0x100 if d & 0x80 else d) if d else _s16(_w(r, pc + 2)))
            else:
                return None
            if len(acts) > 8:
                return None
        return None

    # ----- розпаковка одного запису -----
    def decode(self, r, p, maxw=0x400):
        out = bytearray()
        n = len(r)
        try:
            while True:
                c = _w(r, p)
                p += 2
                acts = self.cmd.get(c)
                if acts is None:
                    return None
                for a in acts:
                    if a == 'L':
                        out += r[p:p + 2]
                        p += 2
                    elif a == 'Z':
                        out += b'\x00\x00'
                    elif a == 'R':
                        if len(out) < 4:
                            return None
                        out += out[-4:-2]
                    else:
                        w = _w(r, p)
                        p += 2
                        if w == 0:
                            return bytes(out), p
                        if w & 0x8000:
                            q = len(out) + w - 0x10000
                            k = 2
                        else:
                            lo = w & 0xFF
                            q = len(out) + (lo - 0x100 if lo & 0x80 else lo)
                            k = w >> 8
                        if q < 0:
                            return None
                        for _ in range(k):
                            if q + 2 > len(out):
                                return None
                            out += out[q:q + 2]
                            q += 2
                    if len(out) > maxw or p > n:
                        return None
        except IndexError:
            return None

    # ----- стискання одного запису -----
    def encode(self, data):
        if len(data) & 1:
            raise ValueError('Непарна довжина запису.')
        w = [_w(data, 2 * i) for i in range(len(data) // 2)]
        n = len(w)
        # найдовша копія (додатна форма: відстань ≤ 64 слова) і наявність 2-слівної (від'ємна форма)
        bl = [0] * n
        bd = [0] * n
        d2 = [0] * n
        for i in range(n):
            for d in range(1, i + 1):
                L = 0
                while i + L < n and L < 127 and w[i + L] == w[i + L - d]:
                    L += 1
                if d <= 64 and L > bl[i]:
                    bl[i], bd[i] = L, d
                if L >= 2 and not d2[i]:
                    d2[i] = d
        INF = 1 << 30
        K = self.maxlen
        # cost[i][k]: мінімум слів потоку від позиції i, коли в поточній команді вже k дій (0 — немає)
        cost = [[INF] * K for _ in range(n + 1)]
        how = [[None] * K for _ in range(n + 1)]
        cost[n][0] = 2                                   # нова команда + слово 0 (кінець)
        for k in range(1, K):
            cost[n][k] = 1                               # B-кінець у поточній команді
        for i in range(n - 1, -1, -1):
            ci = cost[i]
            hi = how[i]
            for k in range(K):
                start = 1 if k == 0 else 0
                nk = k + 1 if k + 1 < K else 0
                best = INF
                h = None
                v = start + 1 + cost[i + 1][nk]
                if v < best:
                    best, h = v, ('L',)
                if w[i] == 0:
                    v = start + cost[i + 1][nk]
                    if v < best:
                        best, h = v, ('Z',)
                if i >= 2 and w[i] == w[i - 2]:
                    v = start + cost[i + 1][nk]
                    if v < best:
                        best, h = v, ('R',)
                for L in range(1, bl[i] + 1):
                    v = start + 1 + cost[i + L][nk]
                    if v < best:
                        best, h = v, ('B', L, bd[i], 0)
                if d2[i] and i + 2 <= n:
                    v = start + 1 + cost[i + 2][nk]
                    if v < best:
                        best, h = v, ('B', 2, d2[i], 1)
                ci[k], hi[k] = best, h
        # відновлення: список дій із параметрами
        acts = []
        i, k = 0, 0
        while i < n:
            h = how[i][k]
            acts.append(h)
            i += 1 if h[0] in 'LZR' else h[1]
            k = k + 1 if k + 1 < K else 0
        # оптимальне розбиття дій на команди (мінімум командних слів); кінець (B зі словом 0)
        # можна додати до останньої команди, якщо така послідовність є
        m = len(acts)
        kinds = [x[0] for x in acts]
        bc = [INF] * (m + 1)
        bn = [None] * (m + 1)
        bc[m] = 1
        for j in range(m - 1, -1, -1):
            for e in range(j + 1, min(m, j + K) + 1):
                t = tuple(kinds[j:e])
                if e == m and t + ('B',) in self.prefixes and 1 < bc[j]:
                    bc[j], bn[j] = 1, (e, True)
                if t in self.seqs and 1 + bc[e] < bc[j]:
                    bc[j], bn[j] = 1 + bc[e], (e, False)
        if bc[0] >= INF:
            raise ValueError('не вдається скласти команди')
        pending = []
        j = 0
        ended = False
        while j < m:
            e, withend = bn[j]
            g = list(acts[j:e])
            if withend:
                g.append(('END',))
                ended = True
            pending.append(g)
            j = e
        if not ended:
            pending.append([('END',)])
        out = bytearray()
        pos = 0
        for g in pending:
            seq = tuple('B' if x[0] == 'END' else x[0] for x in g)
            c = self._find(seq)
            out += c.to_bytes(2, 'big')
            for x in g:
                if x[0] == 'L':
                    out += w[pos].to_bytes(2, 'big')
                    pos += 1
                elif x[0] in 'ZR':
                    pos += 1
                elif x[0] == 'END':
                    out += b'\x00\x00'
                else:
                    _b, L, d, neg = x
                    if neg:
                        out += ((-2 * d) & 0xFFFF).to_bytes(2, 'big')
                    else:
                        out += ((L << 8) | ((0x100 - 2 * d) & 0xFF)).to_bytes(2, 'big')
                    pos += L
        return bytes(out)

    def _split(self, g):
        res = []
        j = 0
        while j < len(g):
            for e in range(len(g), j, -1):
                if tuple(x[0] for x in g[j:e]) in self.seqs:
                    res.append(g[j:e])
                    j = e
                    break
            else:
                raise ValueError('немає команди для дії %r' % (g[j][0],))
        return res

    def _find(self, seq):
        c = self.seqs.get(seq)
        if c is not None:
            return c
        # команда, що починається з seq (решту дій гра не виконає — кінець)
        best = None
        for s, cc in self.seqs.items():
            if s[:len(seq)] == seq and (best is None or len(s) < len(best[0])):
                best = (s, cc)
        if best is None:
            raise ValueError('немає команди для %r' % (seq,))
        return best[1]


_ENG = {}


def _engine(rom):
    key = hash(bytes(rom[:0x80000]))
    e = _ENG.get(key)
    if e is None:
        e = _ENG[key] = _Engine(rom)
    return e


def mk2_offsets(rom, a0):
    N = (rom[a0] << 8) | rom[a0 + 1]
    return [int.from_bytes(rom[a0 + 3 * i + 2:a0 + 3 * i + 5], 'big') for i in range(N)]


def mk2_decompress(rom, a0, eng=None):
    eng = eng or _engine(rom)
    offs = mk2_offsets(rom, a0)
    out = bytearray()
    end = 0
    for o in offs:
        r = eng.decode(rom, a0 + o)
        if r is None or len(r[0]) != MK2_ENTRY:
            return None
        out += r[0]
        end = max(end, r[1] - a0)
    return bytes(out), end


def mk2_build(eng, data, old=None):
    """Архів із даних (кратних 128 байтам). old = (rom, a0) — незмінені записи беремо як були."""
    data = bytes(data)
    if not data or len(data) % MK2_ENTRY:
        raise ValueError('Розмір даних має бути кратним %d байтам (записи по 4 тайли).' % MK2_ENTRY)
    N = len(data) // MK2_ENTRY
    if N > 0xFFFF:
        raise ValueError('Забагато записів.')
    oldent = {}
    if old:
        rom, a0 = old
        for i, o in enumerate(mk2_offsets(rom, a0)):
            r = eng.decode(rom, a0 + o)
            if r and len(r[0]) == MK2_ENTRY:
                oldent[i] = (r[0], bytes(rom[a0 + o:r[1]]))
    blobs = []
    for i in range(N):
        chunk = data[i * MK2_ENTRY:(i + 1) * MK2_ENTRY]
        oe = oldent.get(i)
        if oe and oe[0] == chunk:
            blobs.append(oe[1])
        else:
            blobs.append(eng.encode(chunk))
    head = 2 + 3 * N
    head += head & 1
    out = bytearray(N.to_bytes(2, 'big'))
    pos = head
    for b in blobs:
        out += pos.to_bytes(3, 'big')
        pos += len(b)
    if pos > 0xFFFFFF:
        raise ValueError('Архів завеликий.')
    out += b'\x00' * (head - len(out))
    for b in blobs:
        out += b
    return bytes(out)


def mk2_scan(rom):
    rom = bytes(rom)
    n = len(rom)
    if not _MK2_LOOP_RE.search(rom[:min(n, 0x80000)]):
        return []
    eng = _engine(rom)
    res = []
    a0 = 0
    while a0 < n - 8:
        N = (rom[a0] << 8) | rom[a0 + 1]
        if 1 <= N <= 0x3000 and int.from_bytes(rom[a0 + 2:a0 + 5], 'big') in (2 + 3 * N, 3 + 3 * N):
            offs = mk2_offsets(rom, a0)
            if all(b > a for a, b in zip(offs, offs[1:])) and a0 + offs[-1] < n:
                ok = True
                for i in (0, N // 2, N - 1):
                    r = eng.decode(rom, a0 + offs[i])
                    if not r or len(r[0]) != MK2_ENTRY:
                        ok = False
                        break
                if ok:
                    r = mk2_decompress(rom, a0)
                    if r:
                        res.append([a0, len(r[0]), r[1], 'mk2arc', {'n': N}])
                        a0 += (r[1] + 1) & ~1
                        continue
        a0 += 2
    return res


class MK2Fmt(MDGameBigFmt):
    """Архів спрайтів: перестискаємо лише змінені записи, решта лишається байт у байт."""

    def blob(self, dlg, d, comp):
        key = ('mk2arc', len(d), hash(bytes(d)))
        if key not in dlg.cache:
            try:
                dlg.cache[key] = (mk2_build(_engine(dlg.app.rom), d, (bytes(dlg.app.rom), dlg.entry[0])), None)
            except ValueError as ex:
                dlg.cache[key] = (bytes(d), str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def pack_for(self, rom, e, data):
        return mk2_build(_engine(rom), data, (bytes(rom), e[0]))

    def meta_lines(self, app, e):
        if len(e) > 4 and isinstance(e[4], dict):
            return app.default_meta_lines(e) + ['записів у архіві: %d (по %d байт)' % (e[4]['n'], MK2_ENTRY)]
        return None


# =====================================================================
#  SNES: Alien 3. Потік без заголовка: c < $80 — c+1 байтів як є; c ≥ $80 — наступний байт m: 0 — кінець,
#  інакше m байтів з кільця 128 байт, з позиції (поточна + c) & $7F (тобто з відстані 1–128).
#  Потік може переходити в наступний банк ROM. Блоки вказано в скриптах гри: команди $8E/$91 [вказівник],
#  $93–$95 [вказівник на заголовок [ширина][висота] перед потоком] і таблиці [вказівник][00].
# =====================================================================
_PRLZ_SIG = bytes.fromhex('a00000bd0000302ee8d007')


def prlz_decode(rom, off, max_out=0x20000):
    """(дані, довжина_стисненого) або None. Копії — лише з уже розпакованого."""
    out = bytearray()
    p = off
    n = len(rom)
    try:
        while True:
            c = rom[p]
            p += 1
            if c < 0x80:
                k = c + 1
                if p + k > n:
                    return None
                out += rom[p:p + k]
                p += k
            else:
                m = rom[p]
                p += 1
                if not m:
                    return bytes(out), p - off
                d = (-c) & 0x7F or 0x80
                if d > len(out):
                    return None
                q = len(out) - d
                for _ in range(m):
                    out.append(out[q])
                    q += 1
            if len(out) > max_out:
                return None
    except IndexError:
        return None


def prlz_encode(data):
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('Порожні дані.')
    best = [(0, 0)] * n                    # (довжина, відстань) найдовшої копії у вікні 128
    heads = {}
    prev = [-1] * n
    rl = [1] * (n + 1)                    # довжина серії однакових байтів від позиції
    for i in range(n - 2, -1, -1):
        if data[i] == data[i + 1]:
            rl[i] = rl[i + 1] + 1
    for i in range(n - 1):
        key = data[i:i + 2]
        prev[i] = heads.get(key, -1)
        heads[key] = i
        s_ = prev[i]
        bl = bd = 0
        lim = min(255, n - i)
        if i and data[i - 1] == data[i] and rl[i] >= lim:
            best[i] = (lim, 1)            # серія: копія з відстані 1
            continue
        while s_ >= 0 and i - s_ <= 128:
            ln = 2
            while ln < lim and data[s_ + ln] == data[i + ln]:
                ln += 1
            if ln > bl:
                bl, bd = ln, i - s_
                if ln == lim:
                    break
            s_ = prev[s_]
        best[i] = (bl, bd)
    INF = 1 << 40
    cost = [INF] * (n + 1)
    how = [None] * (n + 1)
    cost[n] = 0
    from collections import deque
    dq = deque()                           # мінімум cost[t] + t для t у (i, i + 128]
    for i in range(n - 1, -1, -1):
        t = i + 1
        g = cost[t] + t
        while dq and cost[dq[-1]] + dq[-1] >= g:
            dq.pop()
        dq.append(t)
        while dq[0] > i + 128:
            dq.popleft()
        t = dq[0]
        cost[i], how[i] = 1 + cost[t] + t - i, ('L', t - i)
        bl, bd = best[i]
        for ln in range(bl, max(1, bl - 24), -1):     # копія коштує 2 байти за будь-якої довжини
            v = 2 + cost[i + ln]
            if v < cost[i]:
                cost[i], how[i] = v, ('C', ln, bd)
    out = bytearray()
    i = 0
    while i < n:
        h = how[i]
        if h[0] == 'L':
            out.append(h[1] - 1)
            out += data[i:i + h[1]]
            i += h[1]
        else:
            out += bytes((0x80 | ((-h[2]) & 0x7F), h[1]))
            i += h[1]
    return bytes(out + b'\x80\x00')


def _prlz_ptr(rom, i, nb, hdr):
    lo, hi, bk = rom[i], rom[i + 1], rom[i + 2]
    if hi < 0x80 or bk < 0x80 or (bk & 0x7F) >= nb:
        return None
    return hdr + (bk & 0x7F) * 0x8000 + ((lo | (hi << 8)) - 0x8000)


def prlz_scan(rom):
    """Записи [адреса, розмір, стиснено, 'prlz', meta]; meta {'hdr': (ширина, висота)} — блок із заголовком
    (адреса — початок заголовка, потік — через 4 байти)."""
    n = len(rom)
    if rom.find(_PRLZ_SIG, 0, min(n, 0x40000)) < 0:
        return []
    hdr = snes_copier_header(rom)
    nb = (n - hdr) // 0x8000
    dec = {}

    def D(s):
        if s not in dec:
            r = prlz_decode(rom, s)
            dec[s] = (len(r[0]), r[1]) if r and len(r[0]) >= 16 else None
        return dec[s]
    strong, weak, heads, runs = set(), set(), {}, []
    for i in range(hdr, n - 5):
        op = rom[i]
        if op in (0x93, 0x94, 0x95):
            t = _prlz_ptr(rom, i + 1, nb, hdr)
            if t is None or t + 8 > n:
                continue
            d = D(t + 4)
            w, h = rom[t] | (rom[t + 1] << 8), rom[t + 2] | (rom[t + 3] << 8)
            if d and w and h and d[0] in (w * h, 2 * w * h):
                strong.add(t + 4)
                heads[t + 4] = (w, h)
        elif op in (0x8E, 0x91):
            t = _prlz_ptr(rom, i + 1, nb, hdr)
            if t is not None and D(t):
                weak.add(t)
    i = hdr
    while i < n - 12:
        run = []
        j = i
        while j + 4 <= n and rom[j + 3] == 0:
            t = _prlz_ptr(rom, j, nb, hdr)
            if t is None or not D(t):
                break
            run.append(t)
            j += 4
        if len(run) >= 3:
            weak.update(run)
            runs.append(run)
            i = j
        else:
            i += 1
    # слабкі кандидати приймаємо, якщо вони стикуються з іншими блоками (ресурси лежать поспіль,
    # іноді через 4 байти заголовка) або стоять у рядку таблиці з уже прийнятими
    acc = set(strong)
    wend = {}
    for s_ in weak:
        wend.setdefault(s_ + dec[s_][1], []).append(s_)
    for s_ in weak:
        e = s_ + dec[s_][1]
        if (e in weak and e != s_) or e + 4 in weak or any(x != s_ for x in wend.get(s_, ())) or (s_ - 4) in wend:
            acc.add(s_)
    changed = True
    while changed:
        changed = False
        ends = {s_ + dec[s_][1] for s_ in acc}
        for s_ in list(weak - acc):
            e = s_ + dec[s_][1]
            if e in acc or e + 4 in acc or s_ in ends or s_ - 4 in ends:
                acc.add(s_)
                changed = True
        for run in runs:
            if sum(1 for x in run if x in acc) >= 2 and not all(x in acc for x in run):
                acc.update(run)
                changed = True
    res = []
    last = -1
    for s_ in sorted(acc, key=lambda x: (x, x not in strong)):
        if s_ < last:
            continue
        sz, cl = dec[s_]
        if s_ in heads:
            res.append([s_ - 4, sz, cl + 4, 'prlz', {'hdr': heads[s_]}])
        else:
            res.append([s_, sz, cl, 'prlz', None])
        last = s_ + cl
    return res


def prlz_unpack(rom, e):
    if len(e) > 4 and isinstance(e[4], dict) and e[4].get('hdr'):
        r = prlz_decode(rom, e[0] + 4)
        return (r[0], r[1] + 4) if r else None
    return prlz_decode(rom, e[0])


def prlz_pack(data, meta):
    s_ = prlz_encode(data)
    if isinstance(meta, dict) and meta.get('hdr'):
        w, h = meta['hdr']
        if len(data) not in (w * h, 2 * w * h):
            raise ValueError('Розмір даних має бути %d або %d байт (%d×%d).' % (w * h, 2 * w * h, w, h))
        return w.to_bytes(2, 'little') + h.to_bytes(2, 'little') + s_
    return s_


def prlz_refs(rom, off):
    """Позиції 3-байтових вказівників на off: у командах скриптів ($8E/$91/$93–$95) і в таблицях [вказівник][00]."""
    hdr = snes_copier_header(rom)
    a = off_to_lorom(off, hdr, True)
    pat = bytes((a & 0xFF, (a >> 8) & 0xFF, (a >> 16) | 0x80))
    res = []
    i = rom.find(pat)
    while i >= 0:
        if i >= 1 and (rom[i - 1] in (0x8E, 0x91, 0x93, 0x94, 0x95) or (i + 3 < len(rom) and rom[i + 3] == 0)):
            res.append(i)
        i = rom.find(pat, i + 1)
    return res


class ProbeSnesFmt(Fmt):
    """Probe LZ (Alien 3): вказівники — 3 байти в скриптах і таблицях гри; блок із заголовком переноситься
    разом із заголовком (розміри картинки не змінюються)."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        if app.platform != 'snes':
            return None
        return prlz_refs(app.rom, e[0])

    def repoint(self, app, entry, target, ptrs):
        hdr = snes_copier_header(app.rom)
        a = off_to_lorom(target, hdr, True)
        for p in ptrs:
            app.rom[p], app.rom[p + 1] = a & 0xFF, (a >> 8) & 0xFF
            app.rom[p + 2] = ((a >> 16) & 0x7F) | 0x80
        return len(ptrs)

    def reprobe(self, app, e):
        meta = e[4] if len(e) > 4 else None
        r = prlz_unpack(app.rom, [e[0], 0, 0, 'prlz', meta])
        return [e[0], len(r[0]), r[1], 'prlz', meta] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        off, clen = entry[0], entry[2]
        meta = entry[4] if len(entry) > 4 else None
        out = []
        r = prlz_unpack(app.rom, [target, 0, 0, 'prlz', meta])
        if r:
            out.append([target, len(r[0]), r[1], 'prlz', meta])
        if target != off and not (off < end and target < off + clen):
            r = prlz_unpack(app.rom, [off, 0, 0, 'prlz', meta])
            if r:
                out.append([off, len(r[0]), r[1], 'prlz', meta])
        return out


# =====================================================================
#  Alien 3 (Mega Drive): пакувальник «FIRE». Блок: 'FIRE' [L1 — довжина потоку разом із заголовком]
#  [L2 — розмір виводу]. Гра розпаковує на місці (буфер $FF5FB8) з кінця: потік читається байтами з
#  кінця назад, бітовий буфер (add.b d7,d7, маркерний біт) перемежовується з байтами літералів; вивід
#  будується з кінця. Команди: [серія літералів 1–1038] і за нею обов'язково збіг: копія L (2–340)
#  байтів, що лежать за щойно записаними на D байтів (без перекриття), RLE останнього байта, байти
#  0 / $FF / 2^k / повтор. Відстані — 4/8/12/16 бітів (бази 0, $10, $110, $1110).
#  Посилання: записи рівнів (лонги від початку запису рівня, перед блоком [w0 = розмір для VDP][L1]
#  або лише [L1]) і код LEA блок,A0 / LEA $FF5FB8,A1 (+ іноді MOVE.W #лонгів−1,D0).
#  Гра копіює L1 байтів (або L1/4 лонгів), тож L1 доповнюємо до кратного 4 нулями одразу за заголовком
#  (гра до них не доходить). Розмір даних не змінюється (буфер і довжина для VDP).
#  The Simpsons: Bart vs. the Space Mutants (MD): той самий «FIRE» (розпаковувач $005162); блоки — лише на місці.
# =====================================================================
_FIRE_SIG = _re.compile(rb'\x49\xe8\x00\x78\x2c\x4c\x61\x00..\x0c\x80FIRE|\x48\xe7\xff\xfe\x61.\x0c\x80FIRE', _re.S)
_FIRE_LVL = _re.compile(rb'\x41\xf9(....)\xd1\xf0\x00\x00\x22\x48', _re.S)
_FIRE_LEA = _re.compile(rb'\x41\xf9(....)\x43\xf9\x00\xff\x5f\xb8', _re.S)
_FD_T = ((4, 0), (8, 0x10), (12, 0x110), (16, 0x1110))
_FLIT = ((1, 1, 1), (2, 4, 3), (5, 7, 5), (8, 14, 8), (15, 1038, 18))   # (від, до, біти лічильника)
_FLT = ((4, 5), (6, 0x15), (8, 0x55))


def fire_decode(r, o, check=False):
    """o — позиція 'FIRE'. (дані, L1) або None. check — перевірити, що розпаковка на місці
    не затирає ще не прочитані байти потоку."""
    try:
        if bytes(r[o:o + 4]) != b'FIRE':
            return None
        L1, L2 = struct.unpack('>II', bytes(r[o + 4:o + 12]))
        if not 12 < L1 < 0x10000 or not 0 < L2 < 0x10000 or o + L1 > len(r):
            return None
        out = bytearray(L2)
        st = [o + L1 - 1, r[o + L1 - 1]]
        p = L2

        def gb():
            d = st[1]
            c = d >> 7
            d = (d << 1) & 0xFF
            if not d:
                st[0] -= 1
                if st[0] < o + 12:
                    raise IndexError
                nb = r[st[0]]
                c = nb >> 7
                d = ((nb << 1) | 1) & 0xFF
            st[1] = d
            return c

        def gbits(nb):
            v = 0
            for _ in range(nb):
                v = (v << 1) | gb()
            return v

        def put(b):
            nonlocal p
            p -= 1
            if p < 0 or (check and 0x78 + p < st[0] - o):
                raise IndexError
            out[p] = b

        def dist(i):
            return gbits(_FD_T[i][0]) + _FD_T[i][1]

        def copy(L, D):
            s = p + D + L
            if s > L2:
                raise IndexError
            for _ in range(L):
                s -= 1
                put(out[s])
        while True:
            if gb():
                if not gb():
                    n = 1
                else:
                    n = None
                    for (a, b, cb), w in zip(_FLIT[1:], (2, 2, 3, 10)):
                        v = gbits(w)
                        if v != (1 << w) - 1 or w == 10:
                            n = v + a
                            break
                for _ in range(n):
                    st[0] -= 1
                    if st[0] < o + 12:
                        raise IndexError
                    put(r[st[0]])
            if p <= 0:
                break
            d1 = gbits(2)
            if d1 == 0:
                d1 = gbits(2)
                if d1 == 0:
                    D = dist(gbits(2))
                    if D:
                        if p >= L2:
                            raise IndexError
                        b = out[p]
                        for _ in range(D + 1):
                            put(b)
                else:
                    nb, base = _FLT[d1 - 1]
                    L = gbits(nb) + base
                    copy(L, dist(gbits(2)))
            elif d1 == 1:
                copy(2, gbits(8))
            elif d1 == 2:
                i = gbits(2)
                if i == 0:
                    put(0)
                else:
                    copy(3, dist(i - 1))
            else:
                if not gb():
                    put(1 << gbits(3))
                else:
                    five = gb()
                    i = gbits(2)
                    if i:
                        copy(5 if five else 4, dist(i - 1))
                    elif five:
                        put(0xFF)
                    else:
                        if p >= L2:
                            raise IndexError
                        put(out[p])
            if p <= 0:
                break
        return bytes(out), L1
    except IndexError:
        return None

_FD_T = ((4, 0), (8, 0x10), (12, 0x110), (16, 0x1110))
_FLIT = ((1, 1, 1), (2, 4, 3), (5, 7, 5), (8, 14, 8), (15, 1038, 18))   # (від, до, біти лічильника)


def _fd_tier(D, maxi):
    for t in range(maxi):
        if D - _FD_T[t][1] < (1 << _FD_T[t][0]):
            return t
    return -1


def _tok_len(tk):
    k = tk[0]
    if k in 'zfpr':
        return 1
    if k == 'R':
        return tk[1] + 1
    return tk[1]


def fire_parse(R, chain=96):
    n = len(R)
    INF = 1 << 60
    dp = [INF] * (n + 1); bp = [None] * (n + 1)
    dpl = [INF] * (n + 1); bpl = [0] * (n + 1)
    dp[0] = 0
    dqs = [deque() for _ in _FLIT]
    heads = {}
    run = [0] * (n + 1)
    for i in range(n - 1, 0, -1):
        run[i] = run[i + 1] + 1 if R[i] == R[i - 1] else 0
    for i in range(n + 1):
        if i:
            best = INF
            for t, (a, b, cb) in enumerate(_FLIT):
                dq = dqs[t]
                k = i - a
                if k >= 0 and dp[k] < INF:
                    v = dp[k] - 8 * k
                    while dq and dq[-1][0] >= v:
                        dq.pop()
                    dq.append((v, k))
                while dq and dq[0][1] < i - b:
                    dq.popleft()
                if dq:
                    c = dq[0][0] + 8 * i + 1 + cb
                    if c < best:
                        best = c; bpl[i] = dq[0][1]
            dpl[i] = best
        if i == n:
            break
        if dpl[i] < dp[i] + 1:
            base, bs = dpl[i], 1
        else:
            base, bs = dp[i] + 1, 0
        if base >= INF:
            continue
        cand = []
        x = R[i]
        if x == 0:
            cand.append((1, 4, ('z',)))
        elif x == 0xFF:
            cand.append((1, 6, ('f',)))
        elif x & (x - 1) == 0:
            cand.append((1, 6, ('p', x.bit_length() - 1)))
        if i and R[i - 1] == x:
            cand.append((1, 6, ('r',)))
            rl = run[i]
            top = min(rl, 0x1110 + 0xFFFF + 1)
            cs = set(range(2, min(top, 48) + 1))
            cs.add(top)
            for c in (17, 272, 0x1111):
                if c <= top:
                    cs.add(c)
            for c in cs:
                t = _fd_tier(c - 1, 4)
                cand.append((c, 6 + _FD_T[t][0], ('R', c - 1, t)))
        if i + 2 <= n:
            lst = heads.get(R[i:i + 2])
            if lst:
                bestL = 1
                lim = min(340, n - i)
                for j in reversed(lst[-chain:]):
                    o = i - j
                    m = min(lim, o)
                    if m <= bestL:
                        continue
                    L = 2
                    while L < m and R[j + L] == R[i + L]:
                        L += 1
                    if L <= bestL:
                        continue
                    for LL in range(bestL + 1, L + 1):
                        D = o - LL
                        if LL == 2:
                            if D < 256:
                                cand.append((2, 10, ('c', 2, D, 0)))
                            continue
                        if LL <= 5:
                            t = _fd_tier(D, 3)
                            if t >= 0:
                                cand.append((LL, (4 if LL == 3 else 6) + _FD_T[t][0], ('s', LL, D, t)))
                        if LL >= 5:
                            t = _fd_tier(D, 4)
                            if t >= 0:
                                lb = 4 if LL <= 20 else 6 if LL <= 84 else 8
                                cand.append((LL, 6 + lb + _FD_T[t][0], ('l', LL, D, t)))
                    bestL = L
                    if L == lim:
                        break
        for L, c, tk in cand:
            c += base
            if c < dp[i + L]:
                dp[i + L] = c; bp[i + L] = (bs, tk)
        if i >= 1:
            heads.setdefault(R[i - 1:i + 1], []).append(i - 1)
    toks = []
    j = n
    st = 1 if dpl[n] < dp[n] else 0
    while j > 0:
        if st:
            k = bpl[j]
            toks.append(('L', j - k)); j = k; st = 0
        else:
            st, tk = bp[j]
            toks.append(tk); j -= _tok_len(tk)
    toks.reverse()
    return toks


def fire_emit(R, toks):
    """Байти потоку в порядку читання (гра читає їх із кінця)."""
    rd = [0]
    s = [0, 7, 7]      # слот, вільних бітів, позиція наступного біта

    def bit(b):
        if not s[1]:
            rd.append(0); s[0] = len(rd) - 1; s[1] = 8; s[2] = 7
        rd[s[0]] |= (b & 1) << s[2]
        s[2] -= 1; s[1] -= 1

    def bits(v, nb):
        for k in range(nb - 1, -1, -1):
            bit(v >> k)

    def dist(D, t):
        bits(D - _FD_T[t][1], _FD_T[t][0])
    rd[0] = 1          # маркер у першому байті
    i = 0
    after_lit = False
    for tk in toks:
        k = tk[0]
        if k == 'L':
            nl = tk[1]
            bit(1)
            if nl == 1:
                bit(0)
            else:
                bit(1)
                if nl <= 4: bits(nl - 2, 2)
                elif nl <= 7: bits(3, 2); bits(nl - 5, 2)
                elif nl <= 14: bits(15, 4); bits(nl - 8, 3)
                else: bits(15, 4); bits(7, 3); bits(nl - 15, 10)
            rd.extend(R[i:i + nl])
            i += nl
            after_lit = True
            continue
        if not after_lit:
            bit(0)
        after_lit = False
        if k == 'z': bits(0b1000, 4)
        elif k == 'p': bits(0b110, 3); bits(tk[1], 3)
        elif k == 'r': bits(0b11100, 5); bits(0, 1)
        elif k == 'f': bits(0b11110, 5); bits(0, 1)
        elif k == 'R': bits(0, 4); bits(tk[2], 2); dist(tk[1], tk[2])
        elif k == 'c': bits(1, 2); bits(tk[2], 8)
        elif k == 's':
            _, L, D, t = tk
            if L == 3: bits(2, 2)
            else: bits(0b1110 | (L == 5), 4)
            bits(t + 1, 2); dist(D, t)
        else:
            _, L, D, t = tk
            bits(0, 2)
            if L <= 20: bits(1, 2); bits(L - 5, 4)
            elif L <= 84: bits(2, 2); bits(L - 0x15, 6)
            else: bits(3, 2); bits(L - 0x55, 8)
            bits(t, 2); dist(D, t)
        i += _tok_len(tk)
    return rd




def fire_encode(data):
    d = bytes(data)
    if not 0 < len(d) < 0x10000:
        raise ValueError('Розмір даних: 1–65535 байтів.')
    R = d[::-1]
    rd = fire_emit(R, fire_parse(R))
    pad = (-(12 + len(rd))) % 4
    L1 = 12 + pad + len(rd)
    if L1 >= 0x10000:
        raise ValueError('Стиснений потік задовгий (понад 64 КБ).')
    blob = b'FIRE' + struct.pack('>II', L1, len(d)) + bytes(pad) + bytes(rd[::-1])
    x = fire_decode(blob, 0, True)
    if not x or x[0] != d:
        raise ValueError('Ці дані не вдається стиснути так, щоб гра розпакувала їх на місці '
                         '(стиснений потік надто великий).')
    return blob


def _fire_hdr(r, f):
    """Довжина зовнішнього заголовка перед 'FIRE' за самим блоком (без посилань)."""
    L1 = struct.unpack('>I', bytes(r[f + 4:f + 8]))[0]
    if f >= 2 and r[f - 2] << 8 | r[f - 1] == L1:
        return 2
    return 0


def fire_scan(rom):
    r = bytes(rom)
    if not _FIRE_SIG.search(r, 0, min(len(r), 0x100000)):
        return []
    L = lambda i: struct.unpack('>I', r[i:i + 4])[0]
    blocks = {}        # позиція 'FIRE' → [h, refs, imm, w0]
    ok = {}

    def good(f):
        if f not in ok:
            ok[f] = fire_decode(r, f) if 0 <= f and f + 12 <= len(r) else None
        return ok[f]
    # 1) записи рівнів: LEA T,A0 / ADDA.L (A0,D0.W),A0 / MOVEA.L A0,A1
    for m in _FIRE_LVL.finditer(r):
        T = struct.unpack('>I', m.group(1))[0]
        if T & 1 or T + 8 > len(r):
            continue
        lo = len(r)
        k = 1
        while T + 4 * k + 4 <= min(lo, len(r)) and k < 256:
            v = L(T + 4 * k)
            A0 = T + v
            if v & 1 or not 4 * k < v or A0 + 16 + 60 > len(r):
                break
            lo = min(lo, A0)
            for j in range(15):
                p = A0 + 16 + 4 * j
                t = (A0 + L(p)) & 0xFFFFFFFF
                if t & 1 or t + 6 > len(r):
                    continue
                for h in (4, 2):
                    if r[t + h:t + h + 4] == b'FIRE' and good(t + h) \
                            and r[t + h - 2] << 8 | r[t + h - 1] == good(t + h)[1]:
                        b = blocks.setdefault(t + h, [h, [], [], None])
                        if b[0] != h:
                            break
                        b[1].append((p, A0))
                        if h == 4:
                            b[3] = r[t] << 8 | r[t + 1]
                        break
            k += 1
    # 2) код: LEA блок,A0 / LEA $FF5FB8,A1 [/ MOVE.W #n,D0 / MOVE.L (A0)+,(A1)+]
    for m in _FIRE_LEA.finditer(r):
        if m.start() & 1:
            continue
        f = struct.unpack('>I', m.group(1))[0]
        if f & 1 or not good(f):
            continue
        b = blocks.setdefault(f, [0, [], [], None])
        if b[0]:
            continue
        b[1].append((m.start() + 2, 0))
        q = m.end()
        if r[q:q + 2] == b'\x30\x3c' and r[q + 4:q + 6] == b'\x22\xd8':
            b[2].append(q + 2)
    # 3) решта блоків 'FIRE' (без посилань — лише на місці)
    i = r.find(b'FIRE')
    while i >= 0:
        if i not in blocks and not i & 1 and good(i) and i + good(i)[1] <= len(r):
            blocks[i] = [_fire_hdr(r, i), [], [], None]
        i = r.find(b'FIRE', i + 1)
    res = []
    end = -1
    for f in sorted(blocks):
        h, refs, imm, w0 = blocks[f]
        x = good(f)
        o = f - h
        if o < end:
            continue
        res.append([o, len(x[0]), h + x[1], 'fire', {'h': h, 'w0': w0, 'n': len(x[0]),
                                                     'refs': sorted(set(refs)), 'imm': imm}])
        end = f + x[1]
    return res


def fire_unpack(rom, e):
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else None
    h = m['h'] if m else (0 if bytes(rom[e[0]:e[0] + 4]) == b'FIRE' else
                          2 if bytes(rom[e[0] + 2:e[0] + 6]) == b'FIRE' else 4)
    x = fire_decode(rom, e[0] + h)
    return (x[0], h + x[1]) if x else None


def fire_pack(data, meta):
    m = meta if isinstance(meta, dict) else {}
    n = m.get('n')
    if n is not None and len(data) != n:
        raise ValueError('Розмір даних має лишитися %d байтів (буфер гри й довжина для відеопам\'яті).' % n)
    s = fire_encode(data)
    L1 = len(s)
    h = m.get('h', 0)
    if h == 4:
        return struct.pack('>HH', m.get('w0') if m.get('w0') is not None else len(data), L1) + s
    if h == 2:
        return struct.pack('>H', L1) + s
    return s


class FireFmt(Fmt):
    """Alien 3 (Mega Drive): блок можна переносити — переписуються записи рівнів і код LEA."""
    MD_LIMIT = True

    def pointers(self, app, e):
        return [p for p, _ in e[4]['refs']]

    def target_problem(self, dlg, tgt):
        if tgt & 1:
            return ('Блок має починатися з парної адреси.', True)
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Посилань на блок не знайдено: замінити можна лише на тому ж місці.', True)
        return None

    def go_check(self, dlg, tgt, blob):
        if tgt & 1:
            return ('Непарна адреса', 'Блок має починатися з парної адреси.')
        if tgt != dlg.entry[0] and not dlg.entry[4]['refs']:
            return ('Не можна перенести', 'Посилань на блок не знайдено: замінити можна лише на тому ж місці.')
        return None

    def update_tables(self, app, entry, blob, data_len):
        m = entry[4]
        L1 = len(blob) - m['h']
        for q in m.get('imm', ()):
            struct.pack_into('>H', app.rom, q, L1 // 4 - 1)

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for p, base in entry[4]['refs']:
            if p in ptrs:
                struct.pack_into('>I', app.rom, p, (target - base) & 0xFFFFFFFF)
                k += 1
        return k


# =====================================================================
#  Stargate (SNES, LoROM): 'prsg'. Блок: [розмір u16][зсув потоку бітів u16 — від цього поля] [байти літер]
#  [потік бітів: 16-бітні слова, старший байт і старший біт першими]. Початок — серія літер; після серії
#  завжди копія; після копії біт: 1 — серія літер, 0 — ще копія. Довжини — гамма-код (1, далі пари
#  «1 + біт», кінець — 0): серія — n байтів з області літер, копія — n + 2 байти. Джерело копії —
#  абсолютна позиція в уже розпакованому, записана стількома бітами, скільки займає поточна довжина виводу.
#  Розпаковувач $80C2BE/$80C2F3. Блоки шукаємо за будовою (області літер і бітів мають зійтися точно);
#  дрібні блоки (< 256 байтів) — лише з 3-байтовим вказівником. Заміна — на місці або за вказівником.
# =====================================================================
_SG_DEC = bytes.fromhex('a49cc8c8849c981867 9c8599c8c8849c64a5'.replace(' ', ''))


def sg_gamma_len(v):
    return 2 * (v.bit_length() - 1) + 1


def sgate_decode(r, p, maxout=0x10000):
    try:
        size = r[p] | r[p + 1] << 8
        if not size or size > maxout:
            return None
        bq = p + 2 + (r[p + 2] | r[p + 3] << 8)
        lq = p + 4
        if bq < lq or bq > len(r):
            return None
        q = bq
        w = 0
        nb = 0
        out = bytearray()
        lit = True
        lim = size + 0x100
        while True:
            # гамма-код
            if not nb:
                w = r[q] << 8 | r[q + 1]
                q += 2
                nb = 16
            if lit:
                v = 1
            else:
                pos = len(out)
                v = 0
                for _ in range(pos.bit_length()):
                    if not nb:
                        w = r[q] << 8 | r[q + 1]
                        q += 2
                        nb = 16
                    nb -= 1
                    v = v * 2 + (w >> nb & 1)
                if v >= pos:
                    return None
                src = v
                v = 1
            while True:
                if not nb:
                    w = r[q] << 8 | r[q + 1]
                    q += 2
                    nb = 16
                nb -= 1
                if not w >> nb & 1:
                    break
                if not nb:
                    w = r[q] << 8 | r[q + 1]
                    q += 2
                    nb = 16
                nb -= 1
                v = v * 2 + (w >> nb & 1)
                if v > lim:
                    return None
            if lit:
                if lq + v > bq or len(out) + v > lim:
                    return None
                out += r[lq:lq + v]
                lq += v
            else:
                L = v + 2
                if len(out) + L > lim:
                    return None
                for i in range(L):
                    out.append(out[src + i])
            if len(out) >= size:
                break
            if lit:
                lit = False
            else:
                if not nb:
                    w = r[q] << 8 | r[q + 1]
                    q += 2
                    nb = 16
                nb -= 1
                lit = bool(w >> nb & 1)
        if lq != bq:
            return None
        end = q - (1 if nb >= 8 else 0)
        return bytes(out[:size]), max(lq, end) - p
    except IndexError:
        return None


def _sg_parse(data):
    d = bytes(data)
    n = len(d)
    if not 1 <= n <= 0xFFFF:
        raise ValueError('Розмір має бути від 1 до 65535 байтів.')
    MAXL = 0xFFFF
    head = {}
    prev = [-1] * n
    best = [0] * n
    bpos = [0] * n
    for i in range(n):
        bl = bj = 0
        if i + 2 < n:
            j = head.get(d[i:i + 3], -1)
            tries = 512
            maxl = min(MAXL, n - i)
            while j >= 0 and tries:
                tries -= 1
                if bl < maxl and d[j + bl] == d[i + bl]:
                    l = 0
                    while l < maxl and d[j + l] == d[i + l]:
                        l += 1
                    if l > bl:
                        bl, bj = l, j
                        if l == maxl:
                            break
                j = prev[j]
        if bl >= 3:
            best[i] = bl
            bpos[i] = bj
        if i + 2 < n:
            k = d[i:i + 3]
            prev[i] = head.get(k, -1)
            head[k] = i
    nxt = [n] * (n + 2)        # найближча позиція з можливою копією
    for i in range(n - 1, -1, -1):
        nxt[i] = i if best[i] else nxt[i + 1]
    INF = 1 << 60
    CL = [INF] * (n + 1)       # далі після серії літер (обов'язкова копія)
    CM = [INF] * (n + 1)       # далі після копії
    CL[n] = CM[n] = 0
    chL = [0] * (n + 1)
    chM = [0] * (n + 1)
    G = sg_gamma_len
    for i in range(n - 1, -1, -1):
        if best[i]:
            pb = i.bit_length()
            bc = INF
            bL = 0
            for L in (range(3, best[i] + 1) if best[i] <= 300 else list(range(3, 301)) + [best[i]]):
                c = pb + G(L - 2) + CM[i + L]
                if c < bc:
                    bc = c
                    bL = L
            CL[i] = bc
            chL[i] = bL
        bc = 1 + CL[i] if CL[i] < INF else INF
        ch = 0
        ks = list(range(1, min(256, n - i) + 1))
        far = nxt[i + 1] - i
        if far > 256:
            ks.append(far)
        for k in ks:
            c = 1 + G(k) + 8 * k + CL[i + k]
            if c < bc:
                bc = c
                ch = k
        CM[i] = bc
        chM[i] = ch
    bc = INF
    k0 = 0
    ks = list(range(1, min(256, n) + 1))
    if nxt[1] > 256:
        ks.append(nxt[1])
    for k in ks:
        c = G(k) + 8 * k + CL[k]
        if c < bc:
            bc = c
            k0 = k
    if bc >= INF:
        raise ValueError('Не вдалося стиснути дані.')

    toks = [('L', 0, k0)]
    i = k0
    after_lit = True
    while i < n:
        if after_lit:
            L = chL[i]
            toks.append(('M', bpos[i], L))
            i += L
            after_lit = False
        else:
            k = chM[i]
            if not k:
                after_lit = True
            else:
                toks.append(('L', i, k))
                i += k
                after_lit = True
    return toks


def _sg_gb(v):
    o = []
    for c in bin(v)[3:]:
        o += [1, int(c)]
    o.append(0)
    return o


def _sg_emit(d, toks):
    """Байти блоку з послідовності команд [('L', початок, n) | ('M', джерело, довжина)]."""
    bits = []
    lits = bytearray()
    pos = 0
    prev = None
    for t in toks:
        if t[0] == 'L':
            if prev is not None:
                bits.append(1)
            bits += _sg_gb(t[2])
            lits += d[t[1]:t[1] + t[2]]
            pos += t[2]
        else:
            if prev == 'M':
                bits.append(0)
            nb = pos.bit_length()
            bits += [(t[1] >> (nb - 1 - k)) & 1 for k in range(nb)]
            bits += _sg_gb(t[2] - 2)
            pos += t[2]
        prev = t[0]
    nbits = len(bits)
    while len(bits) % 16:
        bits.append(0)
    bs = bytearray()
    for t in range(0, len(bits), 16):
        w = 0
        for b in bits[t:t + 16]:
            w = w * 2 + b
        bs += bytes((w >> 8, w & 0xFF))
    n = len(d)
    boff = 2 + len(lits)
    blob = bytes((n & 0xFF, n >> 8, boff & 0xFF, boff >> 8)) + bytes(lits) + bytes(bs)
    eff = 4 + len(lits) + (nbits + 7) // 8      # де розпаковувач закінчить читання
    return blob, eff


def _sg_tail(d, toks, s):
    """Команди до позиції s, а решта даних — однією серією літер."""
    out = []
    pos = 0
    for t in toks:
        ln = t[2]
        if pos + ln <= s:
            out.append(t)
            pos += ln
            continue
        if t[0] == 'M' and s - pos >= 3:
            out.append(('M', t[1], s - pos))
            pos = s
        elif t[0] == 'L' and s > pos:
            out.append(('L', t[1], s - pos))
            pos = s
        break
    if pos < len(d):
        if out and out[-1][0] == 'L':
            a = out.pop()
            out.append(('L', a[1], len(d) - a[1]))
        else:
            out.append(('L', pos, len(d) - pos))
    return out


def _sg_len(d, toks):
    """Довжина блоку (до кінця читання) для послідовності команд."""
    bits = 0
    lits = 0
    pos = 0
    prev = None
    G = sg_gamma_len
    for t in toks:
        if t[0] == 'L':
            bits += (prev is not None) + G(t[2])
            lits += t[2]
        else:
            bits += (prev == 'M') + pos.bit_length() + G(t[2] - 2)
        pos += t[2]
        prev = t[0]
    return 4 + lits + (bits + 7) // 8


def sgate_encode(data, target=None):
    """target — точна довжина блоку (кінець читання): ланцюжки блоків гра читає один за одним."""
    d = bytes(data)
    n = len(d)
    toks = _sg_parse(d)
    eff = _sg_len(d, toks)
    if target is None or eff >= target:
        b, e = _sg_emit(d, toks)
        return b[:e]
    # хвіст даних — серією літер: довжина росте приблизно на байт за крок
    near = []
    # префіксні суми бітів і літер для швидкого підрахунку довжини «команди до s + хвіст літерами»
    starts = []
    pb = [0]
    pl = [0]
    pos = 0
    prev = None
    G = sg_gamma_len
    for t in toks:
        starts.append(pos)
        if t[0] == 'L':
            bb = (prev is not None) + G(t[2])
            pl.append(pl[-1] + t[2])
        else:
            bb = (prev == 'M') + pos.bit_length() + G(t[2] - 2)
            pl.append(pl[-1])
        pb.append(pb[-1] + bb)
        pos += t[2]
        prev = t[0]
    import bisect as _bs

    def fast_len(s):
        k = _bs.bisect_right(starts, s) - 1          # команда, що містить s
        t = toks[k]
        st = starts[k]
        bits = pb[k]
        lits = pl[k]
        prv = toks[k - 1][0] if k else None
        if s == st:
            last = prv
        elif t[0] == 'M' and s - st >= 3:
            bits += (prv == 'M') + st.bit_length() + G(s - st - 2)
            last = 'M'
        elif t[0] == 'L':
            # серія літер продовжується до кінця
            bits += (prv is not None) + G(n - st)
            return 4 + lits + (n - st) + (bits + 7) // 8, True
        else:
            return None, False
        if last == 'L':
            # злиття з попередньою серією: перераховуємо її
            pt = toks[k - 1]
            bits -= G(pt[2])
            bits += G(n - starts[k - 1])
            return 4 + lits - pt[2] + (n - starts[k - 1]) + (bits + 7) // 8, True
        if last is None:
            return None, False
        bits += 1 + G(n - s)
        return 4 + lits + (n - s) + (bits + 7) // 8, True

    for s in range(n - 1, 0, -1):
        e2, ok = fast_len(s)
        if not ok:
            continue
        t2 = _sg_tail(d, toks, s) if e2 == target or target - 4 <= e2 < target else None
        if t2 is not None and t2[0][0] != 'L':
            continue
        if t2 is not None:
            e2 = _sg_len(d, t2)
        if e2 == target:
            b, e = _sg_emit(d, t2)
            return b[:e]
        if target - 4 <= e2 < target:
            near.append(t2)
        if e2 > target + 8:
            break
    if not near:
        near = [toks]
    # не влучили: ділимо одну-дві копії на дві (кожен поділ додає 10–20 бітів)
    for t2 in near[-12:]:
        ms = [k for k, t in enumerate(t2) if t[0] == 'M' and t[2] >= 6][-40:]
        for k in ms:
            t = t2[k]
            for h in (3, t[2] // 2):
                t3 = t2[:k] + [('M', t[1], h), ('M', t[1] + h, t[2] - h)] + t2[k + 1:]
                e3 = _sg_len(d, t3)
                if e3 == target:
                    b, e = _sg_emit(d, t3)
                    return b[:e]
                if e3 < target:
                    for k2 in ms:
                        if k2 >= k:
                            continue
                        u = t3[k2]
                        t4 = t3[:k2] + [('M', u[1], 3), ('M', u[1] + 3, u[2] - 3)] + t3[k2 + 1:]
                        if _sg_len(d, t4) == target:
                            b, e = _sg_emit(d, t4)
                            return b[:e]
    raise ValueError('Не вдалося підібрати стиснення точно під довжину оригіналу (%d байтів).' % target)


def sgate_scan(rom):
    r = bytes(rom)
    if snes_is_hirom(r):
        return []
    hdr = snes_copier_header(r)
    b = r[hdr:] if hdr else r
    if b.find(_SG_DEC, 0, min(len(b), 0x20000)) < 0:
        return []
    n = len(b)
    hits = []
    p = 0
    while p < n - 4:
        size = b[p] | b[p + 1] << 8
        boff = b[p + 2] | b[p + 3] << 8
        if 16 <= size and 3 <= boff < size and p + 2 + boff < n:
            x = sgate_decode(b, p)
            if x and x[1] < size and (p >> 15) == ((p + x[1] - 1) >> 15):
                hits.append([p, len(x[0]), x[1]])
                p += x[1]
                continue
        p += 1
    # дрібні «блоки» без сусідів-блоків — найчастіше випадкові збіги
    S = {o for o, _s, _c in hits}
    E = {o + c for o, _s, c in hits}
    return [[hdr + o, s, c, 'prsg', {'n': s, 'clen': c}] for o, s, c in hits
            if s >= 256 or o in E or o + c in S]


class ProbeSGFmt(Fmt):
    """Stargate: блоки гра часто читає ланцюжком (наступний — одразу за кінцем попереднього), тож заміна
    лише на місці й з точною довжиною оригіналу (Rozpack підбирає стиснення під неї)."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'гра читає блоки ланцюжком: наступний починається одразу за кінцем цього.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Гра читає ці блоки ланцюжком — блок можна замінити лише на тому ж місці.')
        if len(blob) != e[2]:
            return ('Не поміщається', 'Стиснені дані мають довжину %d байтів, а потрібно рівно %d (як в оригіналі).'
                    % (len(blob), e[2]))
        return None

    def blob(self, dlg, d, comp):
        return sgate_encode(d, dlg.entry[2])

    def pack_for(self, rom, e, data):
        return sgate_encode(data, e[2])

    def reprobe(self, app, e):
        x = sgate_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'prsg', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================

# =====================================================================
#  The Terminator (Mega Drive, Probe): LZSS Окумури. Кільце 4 КБ з нулями, запис з $FEE; байт прапорців,
#  молодший біт першим: 1 — байт як є, 0 — пара b0 b1: позиція в кільці b0 | (b1 & $F0) << 4, довжина
#  (b1 & $F) + 3. Кінця немає: розпаковувач ($0FF922) читає рівно стільки байтів, скільки передано в D0.
#  Посилання: таблиця рівнів [адреса][довжина] (LEA $2446,A0 / MOVEA.L (A0,D1),A1 / MOVE.L 4(A0,D1),D0)
#  і код LEA блок,A1 / LEA $FF1A88,A2 / MOVE.L #довжина,D0. Rozpack переписує адресу й довжину;
#  розмір розпакованих даних лишається тим самим.
# =====================================================================
_OK_SIG = bytes.fromhex('47f900ff0000d089284041d3303c0fed421851c8fffc363c0fee')
_OK_LEA = _re.compile(rb'\x43\xf9(....)\x45\xf9\x00\xff\x1a\x88\x20\x3c(....)\x61\x00', _re.S)
_OK_TAB = _re.compile(rb'\x41\xf8(..)\x22\x70\x10\x00\x20\x30\x10\x04', _re.S)


def ok_decode(r, o, n):
    if o < 0 or n <= 0 or o + n > len(r):
        return None
    ring = bytearray(0x1000)
    rp = 0xFEE
    out = bytearray()
    q = o
    end = o + n
    flags = 0
    while True:
        flags >>= 1
        if not flags & 0x100:
            if q >= end:
                break
            flags = r[q] | 0xFF00
            q += 1
        if flags & 1:
            if q >= end:
                break
            b = r[q]
            q += 1
            out.append(b)
            ring[rp] = b
            rp = (rp + 1) & 0xFFF
        else:
            if q + 1 >= end:
                break
            b0, b1 = r[q], r[q + 1]
            q += 2
            p = b0 | (b1 & 0xF0) << 4
            for k in range((b1 & 15) + 3):
                b = ring[(p + k) & 0xFFF]
                out.append(b)
                ring[rp] = b
                rp = (rp + 1) & 0xFFF
        if len(out) > 0x20000:
            return None
    return bytes(out)


def ok_encode(data):
    """Оптимальний розбір; кільце спершу заповнене нулями — на них теж можна посилатися."""
    Z = 0xFEE
    D = bytes(Z) + bytes(data)
    N = len(D)
    heads = {}
    best = [None] * N
    for i in range(N):
        if i >= Z:
            lim = min(18, N - i)
            if lim >= 3:
                lst = heads.get(D[i:i + 3], ())
                bl = 2
                bp = 0
                for j in range(len(lst) - 1, max(-1, len(lst) - 768), -1):
                    p = lst[j]
                    if i - p > 4078:
                        break
                    if bl >= lim:
                        break
                    if D[p + bl] != D[i + bl]:
                        continue
                    L = 3
                    while L < lim and D[p + L] == D[i + L]:
                        L += 1
                    if L > bl:
                        bl, bp = L, p
                if bl >= 3:
                    best[i] = (bl, bp)
        if i + 3 <= N:
            heads.setdefault(D[i:i + 3], []).append(i)
    INF = 1 << 60
    cost = [INF] * (N + 1)
    how = [0] * (N + 1)
    cost[N] = 0
    for i in range(N - 1, Z - 1, -1):
        c = 9 + cost[i + 1]
        h = 0
        if best[i]:
            L, p = best[i]
            for m in range(3, L + 1):
                v = 17 + cost[i + m]
                if v < c:
                    c, h = v, m
        cost[i] = c
        how[i] = h
    out = bytearray()
    i = Z
    fp = -1
    nb = 8
    while i < N:
        if nb == 8:
            fp = len(out)
            out.append(0)
            nb = 0
        m = how[i]
        if not m:
            out[fp] |= 1 << nb
            out.append(D[i])
            i += 1
        else:
            pos = best[i][1] & 0xFFF
            out += bytes((pos & 0xFF, (pos >> 4) & 0xF0 | (m - 3)))
            i += m
        nb += 1
    return bytes(out)


def ok_scan(rom):
    r = bytes(rom)
    if r.find(_OK_SIG) < 0:
        return []
    refs = {}
    for m in _OK_LEA.finditer(r):
        if m.start() & 1:
            continue
        a = int.from_bytes(m.group(1), 'big')
        nn = int.from_bytes(m.group(2), 'big')
        refs.setdefault(a, [nn, []])[1].append(('c', m.start() + 2, m.start() + 14))
    for m in _OK_TAB.finditer(r):
        T = int.from_bytes(m.group(1), 'big')
        for i in range(64):
            p = T + 8 * i
            if p + 8 > len(r):
                break
            a = int.from_bytes(r[p:p + 4], 'big')
            nn = int.from_bytes(r[p + 4:p + 8], 'big')
            if not (0x200 <= a < len(r) and 0 < nn < 0x10000 and a + nn <= len(r)):
                break
            refs.setdefault(a, [nn, []])[1].append(('t', p, p + 4))
    res = []
    for a in sorted(refs):
        nn, rf = refs[a]
        x = ok_decode(r, a, nn)
        if not x or len(x) < 64:
            continue
        res.append([a, len(x), nn, 'prok', {'n': len(x), 'refs': tuple(rf)}])
    out = []
    end = -1
    for e in res:
        if e[0] < end:
            continue
        out.append(e)
        end = e[0] + e[2]
    return out


class OkFmt(Fmt):
    """The Terminator: адреса й довжина блоку — у таблиці рівнів чи в коді; блок можна переносити."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [x[1] for x in e[4]['refs']]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def pack_for(self, rom, e, data):
        x = ok_decode(bytes(rom), e[0], e[2])
        if x == bytes(data):
            return bytes(rom[e[0]:e[0] + e[2]])
        return pack(data, 'prok', e[4])

    def repoint(self, app, entry, target, ptrs):
        k = 0
        for x in entry[4]['refs']:
            if x[1] in ptrs:
                struct.pack_into('>I', app.rom, x[1], target)
                k += 1
        return k

    def update_tables(self, app, entry, blob, data_len):
        for x in entry[4]['refs']:
            struct.pack_into('>I', app.rom, x[2], len(blob))

    def reprobe(self, app, e):
        x = e[4]['refs'][0]
        nn = struct.unpack('>I', bytes(app.rom[x[2]:x[2] + 4]))[0]
        d = ok_decode(app.rom, e[0], nn)
        if d is None or len(d) != e[4]['n']:
            return None
        return [e[0], e[1], nn, 'prok', e[4]]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        nn = end - target
        d = ok_decode(app.rom, target, nn)
        return [[target, entry[1], nn, 'prok', entry[4]]] if d is not None and len(d) == entry[4]['n'] else []


def detect(rom, platform):
    if platform == 'snes':
        return rom.find(_PRLZ_SIG, 0, min(len(rom), 0x40000)) >= 0 or bytes(rom).find(_SG_DEC, 0, 0x20200) >= 0
    if platform != 'md':
        return False
    r = bytes(rom[:min(len(rom), 0x100000)])
    return bool(_MK2_LOOP_RE.search(r[:0x80000]) or _FIRE_SIG.search(r)) or bytes(rom).find(_OK_SIG) >= 0


def scan_tables(rom, platform):
    if platform == 'snes':
        return sgate_scan(rom)
    return (mk2_scan(rom) + fire_scan(rom) + ok_scan(rom)) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return prlz_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'prsg':
        return sgate_decode(rom, e[0])
    if e[3] == 'prlz':
        return prlz_unpack(rom, e)
    if e[3] == 'fire':
        return fire_unpack(rom, e)
    if e[3] == 'prok':
        d = ok_decode(bytes(rom), e[0], e[2])
        return (d, e[2]) if d is not None else None
    return mk2_decompress(rom, e[0])


def pack(data, kind, meta):
    if kind == 'prsg':
        nn = (meta or {}).get('n')
        if nn is not None and len(data) != nn:
            raise ValueError('Розмір має бути рівно %d байтів (стільки чекає гра).' % nn)
        return sgate_encode(data, (meta or {}).get('clen'))
    if kind == 'prlz':
        return prlz_pack(data, meta)
    if kind == 'fire':
        return fire_pack(data, meta)
    if kind == 'prok':
        nn = (meta or {}).get('n')
        if nn is not None and len(data) != nn:
            raise ValueError('Розмір має бути рівно %d байтів.' % nn)
        return ok_encode(data)
    if not _ENG:
        raise ValueError('Спершу відкрийте ROM Mortal Kombat II.')
    eng = next(iter(_ENG.values()))
    return mk2_build(eng, data)


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('prsg', 'prok'):
        return None
    if kind == 'prlz':
        r = prlz_decode(rom, off, max(max_size, 0x20000))
        return (len(r[0]), r[1]) if r else None
    if kind == 'fire':
        r = fire_unpack(rom, [off, 0, 0, kind])
        return (len(r[0]), r[1]) if r else None
    r = mk2_decompress(rom, off)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'mk2arc': MK2Fmt, 'prlz': ProbeSnesFmt, 'fire': FireFmt, 'prsg': ProbeSGFmt, 'prok': OkFmt}
