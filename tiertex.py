# -*- coding: utf-8 -*-
"""Плагін Rozpack. Tiertex: код Хаффмана Indiana Jones and the Last Crusade (Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…
import heapq

API = 1
NAME = 'Tiertex (Indiana Jones and the Last Crusade, MD)'
PLATFORMS = ('md',)
ORDER = 80
FORMATS = {'tthf': 'Tiertex Хаффман (Indiana Jones and the Last Crusade)'}


# =====================================================================
#  Блок: [64 байти — форма дерева: біти в прямому обході, 1 — вузол, 0 — листок, молодший біт першим]
#  [256 байтів — символи листків по порядку (усі 256 значень)][кількість N (довге)][те саме N]
#  [бітовий потік, молодший біт першим: 0 — ліва гілка, 1 — права]. Гра розпаковує N+1 символів,
#  але бере лише N байтів (у VRAM пише словами — останній непарний байт не потрапляє).
#  Вказівники — LEA у коді гри і таблиця довгих адрес; Rozpack переписує всі, тож блок можна переносити.
# =====================================================================
_TT_SIG = bytes.fromhex('5247 0c470008 6d04 7e00 181d 0f04 66000008 421a 14db 4e75'.replace(' ', ''))


def _tree(r, o):
    """Дерево з форми й таблиці символів: вузол — [ліва, права], листок — байт."""
    pos = 0
    sym = 0
    root = None
    stack = []
    while True:
        if pos >= 512:
            return None
        b = r[o + (pos >> 3)] >> (pos & 7) & 1
        pos += 1
        if b:
            node = [None, None]
        else:
            if sym >= 256:
                return None
            node = r[o + 0x40 + sym]
            sym += 1
        if stack:
            par = stack[-1]
            if par[0] is None:
                par[0] = node
            else:
                par[1] = node
                stack.pop()
        else:
            root = node
        if b:
            stack.append(node)
        if not stack:
            return root, sym


def tt_decode(r, o, maxn=0x20000):
    if o + 0x148 > len(r):
        return None
    cnt = int.from_bytes(r[o + 0x140:o + 0x144], 'big')
    if cnt != int.from_bytes(r[o + 0x144:o + 0x148], 'big') or not 0 < cnt <= maxn:
        return None
    x = _tree(r, o)
    if not x or x[1] != 256 or not isinstance(x[0], list):
        return None
    t = x[0]
    out = bytearray()
    q = o + 0x148
    n = len(r)
    b = 0
    nb = 0
    for _ in range(cnt + 1):
        nd = t
        while isinstance(nd, list):
            if not nb:
                if q >= n:
                    return None
                b = r[q]
                q += 1
                nb = 8
            nd = nd[b & 1]
            b >>= 1
            nb -= 1
        out.append(nd)
    return bytes(out[:cnt]), q - o


def tt_encode(data):
    d = bytes(data)
    if not d:
        raise ValueError('Порожні дані')
    syms = d + d[-1:]                      # гра розпаковує N+1 символів
    freq = [0] * 256
    for c in syms:
        freq[c] += 1
    heap = [(freq[s], s, s) for s in range(256)]
    heapq.heapify(heap)
    uid = 256
    while len(heap) > 1:
        f1, _a, n1 = heapq.heappop(heap)
        f2, _b, n2 = heapq.heappop(heap)
        heapq.heappush(heap, (f1 + f2, uid, (n1, n2)))
        uid += 1
    root = heap[0][2]
    shape = []
    leaves = []
    codes = {}
    st = [(root, ())]
    while st:
        nd, path = st.pop()
        if isinstance(nd, tuple):
            shape.append(1)
            st.append((nd[1], path + (1,)))
            st.append((nd[0], path + (0,)))
        else:
            shape.append(0)
            leaves.append(nd)
            codes[nd] = path
    hdr = bytearray(0x40)
    for i, b in enumerate(shape):
        if b:
            hdr[i >> 3] |= 1 << (i & 7)
    out = bytearray(hdr) + bytes(leaves) + len(d).to_bytes(4, 'big') * 2
    acc = 0
    k = 0
    for c in syms:
        for b in codes[c]:
            if b:
                acc |= 1 << k
            k += 1
            if k == 8:
                out.append(acc)
                acc = 0
                k = 0
    if k:
        out.append(acc)
    return bytes(out)


def tt_scan(rom):
    r = bytes(rom)
    if r.find(_TT_SIG, 0, min(len(r), 0x40000)) < 0:
        return []
    res = []
    end = 0
    n = len(r)
    for p in range(0, n - 0x148, 2):
        if p < end:
            continue
        if r[p + 0x140:p + 0x144] != r[p + 0x144:p + 0x148] or r[p + 0x140:p + 0x142] != b'\0\0':
            continue
        if len(set(r[p + 0x40:p + 0x140])) != 256:
            continue
        x = tt_decode(r, p)
        if not x:
            continue
        refs = []
        pat = p.to_bytes(4, 'big')
        j = r.find(pat)
        while j >= 0:
            if not j & 1:
                refs.append(j)
            j = r.find(pat, j + 1)
        res.append([p, len(x[0]), x[1], 'tthf', {'refs': tuple(refs)}])
        end = p + x[1]
    return res


class TiertexFmt(Fmt):
    """Indiana Jones (MD): блок за вказівниками в коді й таблиці — можна переносити."""
    MD_LIMIT = True
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list(e[4].get('refs', ()))

    def pack_for(self, rom, e, data):
        return tt_encode(data)

    def target_problem(self, dlg, tgt):
        if tgt != dlg.entry[0] and not dlg.entry[4].get('refs'):
            return ('На цей блок не знайдено вказівників — замінити можна лише на місці.', True)
        if tgt & 1:
            return ('Блок має лежати за парною адресою.', True)
        return None

    def repoint(self, app, entry, target, ptrs):
        for p in ptrs:
            app.rom[p:p + 4] = target.to_bytes(4, 'big')
        return len(ptrs)

    def reprobe(self, app, e):
        x = tt_decode(app.rom, e[0])
        return [e[0], len(x[0]), x[1], 'tthf', e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        x = tt_decode(app.rom, target)
        return [[target, len(x[0]), x[1], 'tthf', entry[4]]] if x else []


def detect(rom, platform):
    return platform == 'md' and bytes(rom).find(_TT_SIG, 0, min(len(rom), 0x40000)) >= 0


def scan_tables(rom, platform):
    return tt_scan(rom) if platform == 'md' else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    return tt_decode(bytes(rom), e[0])


def pack(data, kind, meta):
    return tt_encode(data)


def probe_block(rom, off, kind, max_size, strict):
    x = tt_decode(bytes(rom), off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'tthf': TiertexFmt}
