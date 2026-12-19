# -*- coding: utf-8 -*-
"""Плагін Rozpack. LZ файлів Hagane: The City of Sorrow (SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Hagane (SNES)'
PLATFORMS = ('snes',)
ORDER = 72
FORMATS = {'hgnz': 'Hagane LZ (файл)', 'hgna': 'Hagane LZ (тайли архіву рівня)'}


# =====================================================================
#  Hagane (SNES, HiROM). Файли — у таблиці записів [банк − $C7][адреса (2)][розмір (2)]; гра копіює
#  файл у WRAM ($7F) і розпаковує там. Два різновиди LZ (прапорці молодшим бітом уперед, 1 — посилання):
#    файл [00][розмір розпакованого (2)][розмір файлу (2)] + потік: посилання — слово w,
#      відстань назад w & $FFF, довжина (w >> 12) + 3;
#    архів рівня [0E 01 …]: слово +4 — кількість тайлів, слово +$12 — зсув потоку тайлів (до кінця
#      файлу): посилання b0 b1, відстань b0 | (b1 >> 4) << 8, довжина (b1 & 15) + 3.
#  Лише заміна на місці (у межах старого файлу).
# =====================================================================
_HG_SIG = _re.compile(rb'\xa9\x54\x85\x4a\xa9\x6b\x85\x4d\xa9\x7f\x85\x4b\xbd(..)\x18\x69(.)\x85\x4c', _re.S)


def hg_decode(r, o, n, var):
    out = bytearray()
    q = o
    fl = 0xFF
    try:
        while len(out) < n:
            if fl == 0xFF:
                fl = r[q] | 0xFF00
                q += 1
            bit = fl & 1
            fl >>= 1
            if not bit:
                out.append(r[q])
                q += 1
            else:
                b0, b1 = r[q], r[q + 1]
                q += 2
                if var == 1:
                    d = b0 | (b1 & 15) << 8
                    L = (b1 >> 4) + 3
                else:
                    d = b0 | (b1 >> 4) << 8
                    L = (b1 & 15) + 3
                if d == 0 or d > len(out):
                    return None
                s = len(out) - d
                for k in range(L):
                    out.append(out[s + k])
    except IndexError:
        return None
    return bytes(out[:n]), q - o


def hg_encode(data, var):
    data = bytes(data)
    n = len(data)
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
    INF = 1 << 60
    cost = [INF] * (n + 1)
    how = [1] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = 0
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                out.append(data[i])
            else:
                f |= 1 << b
                d = bd[i]
                if var == 1:
                    out += bytes((d & 0xFF, (L - 3) << 4 | d >> 8))
                else:
                    out += bytes((d & 0xFF, (d >> 8) << 4 | (L - 3)))
            i += L
        out[fpos] = f
    return bytes(out)


def _hg_files(r):
    m = _HG_SIG.search(r)
    if not m:
        return []
    tab = int.from_bytes(m.group(1), 'little')
    base = m.group(2)[0]
    t = (m.start() & ~0xFFFF) + tab            # таблиця — у банку коду
    files = []
    bad = 0
    for i in range(4096):
        p = t + 5 * i
        if p + 5 > len(r):
            break
        rec = r[p:p + 5]
        if rec == bytes(5):
            continue
        bank = (rec[0] + base) & 0xFF
        a = rec[1] | rec[2] << 8
        n = rec[3] | rec[4] << 8
        o = (bank & 0x3F) * 0x10000 + a
        if bank < 0xC0 or not n or o + n > len(r):
            bad += 1
            if bad > 2:
                break
            continue
        files.append((o, n))
    return files


def hg_scan(rom):
    r = bytes(rom)
    found = {}
    for o, n in _hg_files(r):
        if r[o] == 0 and n >= 6:
            sz = r[o + 1] | r[o + 2] << 8
            if r[o + 3] | r[o + 4] << 8 != n or not sz:
                continue
            x = hg_decode(r, o + 5, sz, 1)
            if x and x[1] + 5 <= n + 1:
                found[o] = [o, sz, n, 'hgnz', {'file': n}]
        elif r[o] == 0x0E and n >= 0x20:
            cnt = r[o + 4] | r[o + 5] << 8
            off = r[o + 0x12] | r[o + 0x13] << 8
            if not cnt or not 0x14 <= off < n:
                continue
            x = hg_decode(r, o + off, cnt * 32, 2)
            if x and off + x[1] <= n:
                found[o + off] = [o + off, cnt * 32, n - off, 'hgna', {'file': n, 'arc': o, 'cnt': cnt}]
    res = []
    last = 0
    for o in sorted(found):
        if o >= last:
            res.append(found[o])
            last = o + found[o][2]
    return res


class HaganeFmt(Fmt):
    """Файл копіюється за адресою з таблиці: лише заміна на місці, у межах старого файлу."""
    WARN_BIGGER = True

    def in_place(self, dlg):
        return True

    def in_place_err(self, dlg):
        return 'адресу й розмір файлу записано в таблиці файлів гри.'

    def go_check(self, dlg, tgt, blob):
        e = dlg.entry
        if tgt != e[0]:
            return ('Не можна перенести', 'Адресу файлу записано в таблиці гри: блок можна замінити лише на тому ж місці.')
        if len(blob) > e[2]:
            return ('Не поміщається', 'Стиснені дані на %d байт довші за оригінальний файл, а перенести його не можна.'
                    % (len(blob) - e[2]))
        return None

    def reprobe(self, app, e):
        x = unpack(app.rom, e)
        return [e[0], len(x[0]), e[2], e[3], e[4]] if x else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        return []


def detect(rom, platform):
    return platform == 'snes' and _HG_SIG.search(bytes(rom)) is not None


def scan_tables(rom, platform):
    return hg_scan(rom) if platform == 'snes' else []


def unpack(rom, e):
    if e[3] == 'hgnz':
        sz = rom[e[0] + 1] | rom[e[0] + 2] << 8
        x = hg_decode(rom, e[0] + 5, sz, 1)
        return (x[0], x[1] + 5) if x else None
    m = e[4] if len(e) > 4 and isinstance(e[4], dict) else {}
    arc = m.get('arc')
    if arc is None:
        return None
    cnt = rom[arc + 4] | rom[arc + 5] << 8
    return hg_decode(rom, e[0], cnt * 32, 2)


def pack(data, kind, meta):
    data = bytes(data)
    if kind == 'hgnz':
        if not 0 < len(data) <= 0xFFFF:
            raise ValueError('Розмір даних має бути від 1 до 65535 байтів.')
        s = hg_encode(data, 1)
        n = 5 + len(s)
        if isinstance(meta, dict) and meta.get('file', 0) >= n:
            n = meta['file']               # розмір у заголовку = розміру в таблиці файлів (його й копіює гра)
        return bytes((0,)) + struct.pack('<HH', len(data), n) + s
    if len(data) % 32 or not data:
        raise ValueError('Розмір тайлів архіву має бути кратним 32 байтам (кількість тайлів записано в заголовку).')
    if isinstance(meta, dict) and meta.get('cnt') and meta['cnt'] != len(data) // 32:
        raise ValueError('Кількість тайлів (%d) записано в заголовку архіву: дані мають бути рівно %d байтів.'
                         % (meta['cnt'], meta['cnt'] * 32))
    return hg_encode(data, 2)


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'hgnz': HaganeFmt, 'hgna': HaganeFmt}
