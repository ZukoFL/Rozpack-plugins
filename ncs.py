# -*- coding: utf-8 -*-
"""Плагін Rozpack. NCS (Masaya): LZ і маскові тайли Cybernator (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'NCS / Masaya (Cybernator)'
PLATFORMS = ('snes',)
ORDER = 72
FORMATS = {'nclz': 'NCS LZ (Cybernator)', 'nctm': 'NCS маскові тайли (Cybernator)'}


# =====================================================================
#  Cybernator (SNES, LoROM). Ресурс = [тип] + дані; молодші 4 біти типу — спосіб стиснення.
#  Тип x3 — LZ: [розмір розпакованого (u16)] + групи: байт прапорців (молодший біт першим),
#    1 — байт як є, 0 — 2 байти b0 b1: відстань назад = (b1 >> 4) << 8 | b0, довжина = (b1 & 15) + 3.
#  Тип x2 — тайли 4bpp: [розмір (u16, кратний 32)][режим m] (+ 8 байтів таблиці кольорів, якщо m & $80);
#    n = m & $7F (1, 2 або 4): кожен тайл — 32/(8n) байтів-масок (молодший біт першим), біт 1 — n байтів
#    з потоку, 0 — n нулів. Тайл зібрано площинами (0, 2, 1, 3 по 8 байтів); таблиця перекодовує
#    номери кольорів пікселів (16 півбайтів, старший — парний номер).
#  Посилання — таблиця 3-байтових адрес ресурсів (на байт типу); частина записів указує на сценарії
#    рівнів, де ресурси LZ (тип 03) ідуть один за одним, розділені короткими командами.
#  Після ресурсу гра читає наступний ресурс чи команду сценарію, тож новий потік робимо рівно
#  такої ж довжини (посилання розгортаємо в байти як є, нульові шматки тайлів пишемо явно).
#  Лише заміна на місці.
# =====================================================================
_NC_LZ_SIG = _re.compile(rb'\xa9\x07\x85\x0c\xb9\x00\x00\xc8\x4a\x85\x0e\x90.\x80.\xc6\x0c\x30.\x46\x0e', _re.S)


def nc_lz_decode(r, o, maxout=0x10000):
    """o — початок даних (після байта типу). (дані, довжина) або None."""
    try:
        n = r[o] | r[o + 1] << 8
        if n == 0 or n > maxout:
            return None
        y = o + 2
        out = bytearray()
        while True:
            f = r[y]
            y += 1
            for _b in range(8):
                if f & 1:
                    out.append(r[y])
                    y += 1
                    if len(out) >= n:
                        return bytes(out), y - o
                else:
                    b0, b1 = r[y], r[y + 1]
                    y += 2
                    d = ((b1 >> 4) << 8) | b0
                    if d == 0 or d > len(out):
                        return None
                    s = len(out) - d
                    for k in range((b1 & 15) + 3):
                        out.append(out[s + k])
                        if len(out) >= n:
                            return bytes(out), y - o
                f >>= 1
    except IndexError:
        return None


def nc_lz_encode(data, tie=False):
    data = bytes(data)
    n = len(data)
    if not 0 < n <= 0xFFFF:
        raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst:
                lim = min(18, n - i)
                for s in reversed(lst):
                    if i - s > 4095:
                        break
                    L = 3
                    while L < lim and data[s + L] == data[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, i - s
                        if L == lim:
                            break
                lst.append(i)
                if len(lst) > 8192:
                    del lst[:4096]
            else:
                heads[key] = [i]
    # точний розбір (вартість у бітах: байт як є — 9, посилання — 17)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = 9 + cost[i + 1]
        h = 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c or (tie and v == c):
                c, h = v, L
        # посилання в кінці може «перебрати» — розпаковувач зупиняється на потрібному розмірі
        cost[i] = c
        how[i] = h
    toks = []
    i = 0
    while i < n:
        L = how[i]
        toks.append((i, 1) if L == 1 else (i, L, bd[i]))
        i += L
    return _nc_lz_emit(data, toks), toks


def _nc_lz_size(toks):
    return 2 + sum(1 if len(t) == 2 else 2 for t in toks) + (len(toks) + 7) // 8


def _nc_lz_emit(data, toks):
    out = bytearray(struct.pack('<H', len(data)))
    for g in range(0, len(toks), 8):
        fpos = len(out)
        out.append(0)
        f = 0
        for b, t in enumerate(toks[g:g + 8]):
            if len(t) == 2:
                f |= 1 << b
                out.append(data[t[0]])
            else:
                d = t[2]
                out += bytes((d & 0xFF, (d >> 8) << 4 | (t[1] - 3)))
        if len(toks) - g < 8:
            f |= (0xFF << (len(toks) - g)) & 0xFF
        out[fpos] = f
    return bytes(out)


def nc_lz_encode_exact(data, size):
    """Потік рівно size байтів: після ресурсу гра читає наступний, тож кінець має лишитися на місці.
    Подовжуємо оптимальний розбір: посилання вкорочуємо (кожен байт — окремо як є) або ділимо на два."""
    data = bytes(data)
    for tie in (False, True):
        x = _nc_lz_exact(data, size, *nc_lz_encode(data, tie))
        if x:
            return x
    return None


def _nc_lz_exact(data, size, c, toks):
    if len(c) >= size:
        return c if len(c) == size else None
    need = size - len(c)
    K0 = len(toks)
    F0 = (K0 + 7) // 8
    refs = [i for i, t in enumerate(toks) if len(t) == 3]
    cap = sum(toks[i][1] - 3 for i in refs)
    for sp in range(0, 4):
        sp_refs = [i for i in refs if toks[i][1] >= 6][:sp]
        if len(sp_refs) < sp:
            break
        capx = cap - 3 * sp
        for x in range(0, min(need, capx) + 1):
            dB = x + 2 * sp
            dK = x + sp
            if dB + (K0 + dK + 7) // 8 - F0 == need:
                # застосовуємо: поділ, потім вкорочення
                new = []
                left = x
                for i, t in enumerate(toks):
                    if len(t) == 3 and i in sp_refs:
                        new.append((t[0], 3, t[2]))
                        t = (t[0] + 3, t[1] - 3, t[2])
                    if len(t) == 3 and left and t[1] > 3:
                        j = min(left, t[1] - 3)
                        left -= j
                        new.append((t[0], t[1] - j, t[2]))
                        new += [(t[0] + t[1] - j + q, 1) for q in range(j)]
                    else:
                        new.append(t)
                if left == 0 and _nc_lz_size(new) == size:
                    return _nc_lz_emit(data, new)
    return None


def nc_tm_decode(r, o, maxout=0x10000):
    try:
        size = r[o] | r[o + 1] << 8
        m = r[o + 2]
        if size == 0 or size % 32 or size > maxout:
            return None
        n = m & 0x7F
        if n not in (1, 2, 4):
            return None
        y = o + 3
        tab = None
        if m & 0x80:
            tab = []
            for k in range(8):
                tab += [r[y + k] >> 4, r[y + k] & 15]
            y += 8
        groups = 4 // n
        out = bytearray()
        for _t in range(size // 32):
            buf = bytearray()
            for _g in range(groups):
                mk = r[y]
                y += 1
                for _bit in range(8):
                    if mk & 1:
                        if y + n > len(r):
                            return None
                        buf += r[y:y + n]
                        y += n
                    else:
                        buf += bytes(n)
                    mk >>= 1
            if tab:
                buf = _nc_remap(buf, tab)
            for i in range(16):
                out.append(buf[i])
                out.append(buf[16 + i])
        return bytes(out), y - o
    except IndexError:
        return None


def _nc_remap(buf, tab):
    nb = bytearray(32)
    for row in range(8):
        p0, p2, p1, p3 = buf[row], buf[8 + row], buf[16 + row], buf[24 + row]
        q0 = q1 = q2 = q3 = 0
        for sh in range(8):
            idx = (p0 >> sh) & 1 | ((p1 >> sh) & 1) << 1 | ((p2 >> sh) & 1) << 2 | ((p3 >> sh) & 1) << 3
            v = tab[idx]
            q0 |= (v & 1) << sh
            q1 |= ((v >> 1) & 1) << sh
            q2 |= ((v >> 2) & 1) << sh
            q3 |= ((v >> 3) & 1) << sh
        nb[row], nb[8 + row], nb[16 + row], nb[24 + row] = q0, q2, q1, q3
    return nb


def _nc_tm_pack(data, n, tab, extra=0):
    """Потік для режиму n і таблиці tab (або None) чи None, якщо таблицею кольори не передати."""
    inv = None
    if tab:
        inv = {}
        for i in range(15, -1, -1):
            inv[tab[i]] = i                    # найменший номер; 0 — якщо можна
    out = bytearray(struct.pack('<H', len(data)))
    out.append(n | (0x80 if tab else 0))
    if tab:
        out += bytes((tab[2 * k] << 4 | tab[2 * k + 1]) for k in range(8))
    for t in range(0, len(data), 32):
        tile = data[t:t + 32]
        buf = bytearray(32)
        for i in range(16):
            buf[i] = tile[2 * i]
            buf[16 + i] = tile[2 * i + 1]
        if tab:
            if inv is None:
                return None
            # кольори → номери за оберненою таблицею (та сама перестановка бітів площин)
            itab = [0] * 16
            for v in range(16):
                if v in inv:
                    itab[v] = inv[v]
            used = set()
            for row in range(8):
                p0, p2, p1, p3 = buf[row], buf[8 + row], buf[16 + row], buf[24 + row]
                for sh in range(8):
                    used.add((p0 >> sh) & 1 | ((p1 >> sh) & 1) << 1 | ((p2 >> sh) & 1) << 2 | ((p3 >> sh) & 1) << 3)
            if any(v not in inv for v in used):
                return None
            buf = _nc_remap(buf, itab)
        for g in range(4 // n):
            mk = 0
            body = bytearray()
            for bit in range(8):
                ch = buf[(g * 8 + bit) * n:(g * 8 + bit + 1) * n]
                if any(ch) or extra > 0:
                    if not any(ch):
                        extra -= 1             # нульовий шматок явно — щоб вирівняти довжину
                    mk |= 1 << bit
                    body += ch
            out.append(mk)
            out += body
    return bytes(out)


def nc_tm_encode(data, tab=None):
    data = bytes(data)
    if not data or len(data) % 32 or len(data) > 0xFFFF:
        raise ValueError('Розмір даних має бути кратним 32 (тайли 4bpp) і меншим за 64 КБ.')
    best = None
    for t in ([None, tab] if tab else [None]):
        for n in (1, 2, 4):
            s = _nc_tm_pack(data, n, t)
            if s and (best is None or len(s) < len(best)):
                best = s
    return best


def nc_tm_encode_exact(data, size, tab=None):
    """Потік рівно size байтів (нульові шматки записуємо явно) або None."""
    data = bytes(data)
    for t in ([tab, None] if tab else [None]):
        for n in (1, 2, 4):
            s0 = _nc_tm_pack(data, n, t)
            if not s0 or len(s0) > size or (size - len(s0)) % n:
                continue
            if len(s0) == size:
                return s0
            x = _nc_tm_pack(data, n, t, (size - len(s0)) // n)
            if x and len(x) == size:
                return x
    return None


def _nc_lorom(r, x):
    hdr = snes_copier_header(r)
    if x & 0x8000 == 0 or (x >> 16) & 0x7F >= 0x7E:
        return None
    o = hdr + ((x >> 16) & 0x7F) * 0x8000 + (x & 0x7FFF)
    return o if o < len(r) else None


def nc_scan(rom):
    r = bytes(rom)
    if not _NC_LZ_SIG.search(r):
        return []
    hdr = snes_copier_header(r)
    nb = (len(r) - hdr) // 0x8000

    def bank_ok(o, ln):
        return (o - hdr) // 0x8000 == (o + ln - 1 - hdr) // 0x8000

    def res_at(t):
        """Ресурс на байті типу t: (кінд, початок даних, розпаковане, довжина) або None."""
        k = r[t] & 0x0F
        if k == 3:
            x = nc_lz_decode(r, t + 1)
            if x and len(x[0]) >= 32 and bank_ok(t + 1, x[1]):
                return ('nclz', t + 1, x[0], x[1])
        elif k == 2:
            x = nc_tm_decode(r, t + 1)
            if x and bank_ok(t + 1, x[1]):
                return ('nctm', t + 1, x[0], x[1])
        return None
    found = {}

    def add(x):
        kind, o, d, ln = x
        meta = {'c': ln}                          # після ресурсу гра читає наступний — довжину зберігаємо
        if kind == 'nctm' and r[o + 2] & 0x80:
            meta['tab'] = r[o + 3:o + 11].hex()
        found.setdefault(o, [o, len(d), ln, kind, meta])
    # таблиця адрес ресурсів: довгий ряд 3-байтових адрес, більшість яких веде на ресурси
    best = None
    for st in range(hdr, len(r) - 48):
        if r[st + 2] < 0x80 or r[st + 1] < 0x80:
            continue
        if best and st < best[1]:
            continue
        i = st
        hits = 0
        tot = 0
        while i + 3 <= len(r):
            x = r[i] | r[i + 1] << 8 | r[i + 2] << 16
            o = _nc_lorom(r, x)
            if o is None or (x >> 16) & 0x7F >= nb:
                break
            tot += 1
            if r[o] & 0x0F in (2, 3) and r[o] & 0xF0 in (0xA0, 0x00, 0x20, 0x80):
                hits += 1
            i += 3
        if tot >= 32 and hits * 2 >= tot:
            if best is None or tot > best[2]:
                best = (st, i, tot)
    if not best:
        return []
    for i in range(best[0], best[1], 3):
        o0 = _nc_lorom(r, r[i] | r[i + 1] << 8 | r[i + 2] << 16)
        x = res_at(o0)
        if x:
            add(x)
            continue
        # сценарій: перший ресурс LZ серед перших команд, далі — підряд через короткі команди
        j = None
        for k in range(24):
            if o0 + k < len(r) and r[o0 + k] & 0x0F == 3:
                x = res_at(o0 + k)
                if x:
                    j = x
                    break
        while j:
            add(j)
            e = j[1] + j[3]
            j = None
            for k in range(8):
                if e + k < len(r) and r[e + k] & 0x0F == 3:
                    x = res_at(e + k)
                    if x:
                        j = x
                        break
    res = []
    last = 0
    for o in sorted(found):
        if o >= last:
            res.append(found[o])
            last = o + found[o][2]
    return res


class NcsFmt(Fmt):
    """Адреси ресурсів — у таблиці й сценаріях рівнів: лише заміна на місці."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адреси ресурсів записано в таблиці гри та сценаріях рівнів.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адреси ресурсів записано в таблиці гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний блок, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = unpack(app.rom, e)
        if not x:
            return None
        m = dict(e[4]) if len(e) > 4 and isinstance(e[4], dict) else {}
        m.setdefault('c', x[1])
        return [e[0], len(x[0]), x[1], e[3], m]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and _NC_LZ_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return nc_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'nctm':
        return nc_tm_decode(rom, e[0])
    return nc_lz_decode(rom, e[0])


def pack(data, kind, meta):
    if kind == 'nctm':
        tab = None
        if isinstance(meta, dict) and meta.get('tab'):
            b = bytes.fromhex(meta['tab'])
            tab = []
            for x in b:
                tab += [x >> 4, x & 15]
        c = nc_tm_encode(data, tab)
        if c and isinstance(meta, dict) and meta.get('c', 0) > len(c):
            x = nc_tm_encode_exact(data, meta['c'], tab)
            if x:
                return x
            raise ValueError('Не вдалося зробити стиснений потік рівно %d байтів (вийшло %d): після ресурсу гра '
                             'читає наступний, тож довжина має збігтися.' % (meta['c'], len(c)))
        return c
    c, _t = nc_lz_encode(data)
    if isinstance(meta, dict) and meta.get('c', 0) > len(c):
        x = nc_lz_encode_exact(data, meta['c'])
        if x:
            return x
        raise ValueError('Не вдалося зробити стиснений потік рівно %d байтів (вийшло %d): після ресурсу гра '
                         'читає наступний, тож довжина має збігтися. Спробуйте трохи змінити дані.'
                         % (meta['c'], len(c)))
    return c


def probe_block(rom, off, kind, max_size, strict):
    x = nc_tm_decode(rom, off) if kind == 'nctm' else nc_lz_decode(rom, off)
    return (len(x[0]), x[1]) if x else None


BEHAVIORS = {'nclz': NcsFmt, 'nctm': NcsFmt}
