# -*- coding: utf-8 -*-
"""Плагін Rozpack. Helixe (GBA): The Incredibles — тайли з бітовою маскою повторів (фони рівнів і спрайти).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Helixe (GBA): The Incredibles'
PLATFORMS = ('gba',)
ORDER = 66
FORMATS = {'hxts': 'Helixe: тайлсет фону з таблицею зсувів (маска повторів)',
           'hxob': 'Helixe: банк тайлів спрайтів (маска повторів)'}

# =====================================================================
#  Кожен тайл стиснений окремо: [маска u32] (для 8bpp — дві маски) і далі байти. Біт маски (від старшого)
#  на кожен байт тайла: 1 — повторити попередній байт (на початку тайла попередній = 0), 0 — узяти новий байт.
#  Запис доповнюється байтами $EE до кратного 4. Декодер — у IWRAM (копіюється з ROM).
#
#  Тайлсет фону: структура рівня [дані][таблиця зсувів][…][карти…]; таблиця — u32 зсув/4 від початку даних
#  для кожного тайла (однакові тайли можуть посилатися на один запис); дані йдуть впритул до таблиці.
#  Кількість тайлів = (найближчий вказівник у структурі за таблицею − таблиця) / 4.
#
#  Банк спрайтів: кадри [id u16][розміри u16][база банку][вказівник на номери тайлів u16]; номер тайла =
#  зсув/4 від бази. Номери записані в багатьох кадрах, тож тайли банку лишаються на своїх місцях: змінений
#  тайл мусить уміститися у своє старе місце.
# =====================================================================

_SIG = bytes.fromhex('0440b0e10130d0540320a0e18440b0e10130d054032482e1')
_PAD = 0xEE


def _pc(m):
    return bin(m).count('1')


def hx_dec(r, o, bpp):
    """Тайл із запису на o: (байти тайла, кінець запису без доповнення)."""
    k = bpp // 4
    if o + 4 * k > len(r):
        return None
    ms = struct.unpack_from('<%dI' % k, r, o)
    o += 4 * k
    out = bytearray()
    p = 0
    for m in ms:
        for i in range(32):
            if not (m >> (31 - i)) & 1:
                if o >= len(r):
                    return None
                p = r[o]
                o += 1
            out.append(p)
    return bytes(out), o


def hx_len(r, o, bpp):
    """Довжина запису з доповненням."""
    if bpp == 8:
        m1, m2 = struct.unpack_from('<II', r, o)
        return (8 + 64 - _pc(m1) - _pc(m2) + 3) & ~3
    return (4 + 32 - _pc(struct.unpack_from('<I', r, o)[0]) + 3) & ~3


def hx_enc(t, bpp):
    ms = []
    d = bytearray()
    p = 0
    for h in range(bpp // 4):
        m = 0
        for i in range(32):
            b = t[h * 32 + i]
            if b == p:
                m |= 1 << (31 - i)
            else:
                d.append(b)
                p = b
        ms.append(m)
    b = struct.pack('<%dI' % len(ms), *ms) + bytes(d)
    return b + bytes([_PAD]) * (-len(b) & 3)


def _words(r):
    a = array('I')
    a.frombytes(r[:len(r) & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    return a


# ---------------------------------------------------------------- тайлсети фону

def _ts_check(r, B, T, n, bpp):
    """Довжина даних, якщо унікальні записи таблиці йдуть впритул від B (у грі — до самої таблиці T;
    після перенесення — будь-де за таблицею), інакше 0."""
    offs = struct.unpack_from('<%dI' % n, r, T)
    end = 0
    lim = T if B < T else len(r)
    for u in sorted(set(offs)):
        if u * 4 != end or B + end + 4 * (bpp // 4) > lim:
            return 0
        end += hx_len(r, B + end, bpp)
    if B + end > len(r) or B < T and B + end != T and r[B + end:T].strip(b'\xff'):
        return 0           # після вставки на місце коротшого блоку решта до таблиці заповнена $FF
    return end


def ts_scan(r, a):
    N = len(r)
    out = []
    for i in range(len(a) - 12):
        B, T = a[i], a[i + 1]
        if not (0x08000000 <= B < 0x08000000 + N and 0x08000000 <= T < 0x08000000 + N) or B & 3 or T & 3:
            continue
        B -= 0x08000000
        T -= 0x08000000
        if B == T or T + 4 > N or a[T >> 2] != 0 or B < T - 0x100000:
            continue
        nx = [v for v in a[i + 2:i + 12] if 0x08000000 + T < v < 0x08000000 + N]
        if not nx:
            continue
        n = (min(nx) - 0x08000000 - T) // 4
        if not 4 <= n <= 0x8000 or T + 4 * n > N:
            continue
        for bpp in (4, 8):
            ln = _ts_check(r, B, T, n, bpp)
            if ln:
                m = {'S': 4 * i, 'T': T, 'n': n, 'bpp': bpp}
                if B < T and ln < T - B:
                    m['room'] = T - B
                out.append([B, n * 8 * bpp, ln, 'hxts', m])
                break
    return out


def ts_unpack(r, e):
    m = e[4]
    offs = struct.unpack_from('<%dI' % m['n'], r, m['T'])
    d = bytearray()
    for u in offs:
        x = hx_dec(r, e[0] + u * 4, m['bpp'])
        if not x:
            return None
        d += x[0]
    return bytes(d)


_ORDERS = {}     # стиснений блок → таблиця зсувів (update_tables отримує лише блок)


def ts_pack(data, m):
    sz = 8 * m['bpp']
    if len(data) != m['n'] * sz:
        raise ValueError('Тайлсет має лишитися з %d тайлів (%d байтів).' % (m['n'], m['n'] * sz))
    blob = bytearray()
    seen = {}
    offs = []
    for i in range(m['n']):
        t = bytes(data[i * sz:(i + 1) * sz])
        if t not in seen:
            seen[t] = len(blob) // 4
            blob += hx_enc(t, m['bpp'])
        offs.append(seen[t])
    blob = bytes(blob)
    if len(_ORDERS) > 64:
        _ORDERS.clear()
    _ORDERS[blob] = offs
    return blob


class TsFmt(Fmt):
    """Тайлсет фону: дані можна переносити (вказівник у структурі рівня переписується), таблиця зсувів
    лишається на місці й переписується."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return [e[4]['S']]

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def room(self, app, entry):
        return max(entry[2], entry[4].get('room', 0))

    def pack_for(self, rom, e, data):
        return ts_pack(bytes(data), e[4])

    def update_tables(self, app, entry, blob, data_len):
        offs = _ORDERS.get(bytes(blob))
        if offs is None or len(offs) != entry[4]['n']:
            raise ValueError('Не знайдено порядку тайлів для таблиці зсувів.')
        struct.pack_into('<%dI' % len(offs), app.rom, entry[4]['T'], *offs)

    def repoint(self, app, entry, target, ptrs):
        if entry[4]['S'] in ptrs:
            struct.pack_into('<I', app.rom, entry[4]['S'], 0x08000000 + target)
            return 1
        return 0

    def reprobe(self, app, e):
        m = dict(e[4])
        B = struct.unpack_from('<I', app.rom, m['S'])[0] - 0x08000000
        if B != e[0]:
            return None
        ln = _ts_check(bytes(app.rom), B, m['T'], m['n'], m['bpp'])
        if not ln:
            return None
        if ln >= m.get('room', 0):
            m.pop('room', None)
        elif ln < e[2]:
            m['room'] = max(e[2], m.get('room', 0))
        return [B, e[1], ln, 'hxts', m]

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        m = dict(entry[4])
        m.pop('room', None)
        return [[target, entry[1], compressed, 'hxts', m]]


# ---------------------------------------------------------------- банки спрайтів

def _ob_walk(r, B, lim):
    bd = {}
    o = 0
    while o < lim and B + o + 4 <= len(r):
        ln = hx_len(r, B + o, 4)
        bd[o >> 2] = ln
        o += ln
    return bd


def ob_scan(r, a, skip):
    N = len(r)
    S = {}
    for i in range(1, len(a) - 1):
        B = a[i]
        if not 0x08000000 <= B < 0x08000000 + N or B & 3:
            continue
        P = a[i + 1]
        if not 0x08000000 <= P < 0x08000000 + N or P & 1 or r[4 * i - 3] not in (0x80, 0x81):
            continue
        S.setdefault(B - 0x08000000, []).append((4 * i, P - 0x08000000))
    S = {B: L for B, L in S.items() if len(L) >= 3}
    marks = set(skip)
    for B, L in S.items():
        marks.add(B)
        for o, P in L:
            marks.add(o - 4)
            marks.add(P)
    marks = sorted(marks)
    import bisect
    out = []
    for B in sorted(S):
        k = bisect.bisect_right(marks, B)
        nxt = marks[k] if k < len(marks) else N
        bd = _ob_walk(r, B, min(nxt - B, 0x40000))
        good = tot = 0
        mx = 0
        for o, P in S[B]:
            for j in range(64):
                if P + 2 * j + 2 > N:
                    break
                v = r[P + 2 * j] | r[P + 2 * j + 1] << 8
                if not v:
                    continue
                if j < 16:
                    tot += 1
                if v not in bd:
                    break
                if j < 16:
                    good += 1
                mx = max(mx, v)
        if not mx or good < 0.9 * tot:
            continue
        end = 4 * mx + bd[mx]
        n = sum(1 for x in bd if x <= mx)
        if n < 8 or B + end > nxt:
            continue
        out.append([B, n * 32, end, 'hxob', {'n': n}])
    return out


def ob_unpack(r, e):
    d = bytearray()
    o = e[0]
    for _ in range(e[4]['n']):
        x = hx_dec(r, o, 4)
        if not x:
            return None
        d += x[0]
        o += hx_len(r, o, 4)
    return bytes(d)


def ob_pack(rom, e, data):
    n = e[4]['n']
    if len(data) != n * 32:
        raise ValueError('Банк має лишитися з %d тайлів (%d байтів): тайли шукаються за місцем у ромі.' % (n, n * 32))
    out = bytearray()
    o = e[0]
    bad = []
    for i in range(n):
        ln = hx_len(rom, o, 4)
        t = bytes(data[i * 32:(i + 1) * 32])
        if hx_dec(rom, o, 4)[0] == t:
            out += rom[o:o + ln]
        else:
            b = hx_enc(t, 4)
            if len(b) > ln:
                bad.append(i)
            out += b + bytes([_PAD]) * (ln - len(b))
        o += ln
    if bad:
        raise ValueError('Тайли %s завеликі для своїх місць (кожен тайл банку мусить лишитися на своєму місці: '
                         'менше різних сусідніх пікселів — менший запис).'
                         % ', '.join(str(x) for x in bad[:12]) + (' …' if len(bad) > 12 else ''))
    return bytes(out)


class ObFmt(Fmt):
    """Банк тайлів спрайтів: номери тайлів (зсуви) записані в кадрах, тож лише заміна на місці,
    і кожен змінений тайл мусить уміститися у своє старе місце."""
    WARN_BIGGER = True

    def pointers(self, app, e):
        return []

    def dialog_pointers(self, dlg):
        return []

    def in_place(self, dlg):
        return True

    def in_place_why(self, dlg):
        return 'тайли банку шукаються за місцем у ромі'

    def in_place_err(self, dlg):
        return 'тайли банку шукаються за місцем у ромі (номери тайлів записані в кадрах спрайтів).'

    def blob(self, dlg, d, comp):
        key = ('hxob', dlg.entry[0], bytes(d))
        if key not in dlg.cache:
            try:
                dlg.cache[key] = (ob_pack(dlg.app.rom, dlg.entry, bytes(d)), None)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex))
        blob, dlg.err = dlg.cache[key]
        return blob

    def pack_for(self, rom, e, data):
        return ob_pack(rom, e, bytes(data))

    def go_check(self, dlg, tgt, blob):
        if tgt != dlg.entry[0]:
            return ('Не можна вставити', 'Банк спрайтів можна замінити лише на місці: ' + self.in_place_err(dlg))
        if not blob:
            return ('Не поміщається', dlg.err or 'Тайли не вміщаються у свої місця.')
        return None

    def reprobe(self, app, e):
        return list(e) if ob_unpack(app.rom, e) else None


# ---------------------------------------------------------------- інтерфейс плагіна

def detect(rom, platform):
    return platform == 'gba' and bytes(rom).find(_SIG) >= 0


def scan_tables(rom, platform):
    if platform != 'gba':
        return []
    r = bytes(rom)
    if r.find(_SIG) < 0:
        return []
    a = _words(r)
    ts = ts_scan(r, a)
    skip = set()
    for e in ts:
        skip.add(e[0])
        skip.add(e[4]['S'])
    ob = ob_scan(r, a, skip)
    out = ts + [e for e in ob if not any(t[0] < e[0] + e[2] and e[0] < t[0] + t[2] for t in ts)]
    return sorted(out, key=lambda e: e[0])


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = bytes(rom)
    d = ts_unpack(r, e) if e[3] == 'hxts' else ob_unpack(r, e)
    return (d, e[2]) if d else None


def pack(data, kind, meta):
    if kind == 'hxts':
        return ts_pack(bytes(data), meta)
    raise ValueError('Банк спрайтів пакується лише на місці.')


def probe_block(rom, off, kind, max_size, strict):
    return None


BEHAVIORS = {'hxts': TsFmt, 'hxob': ObFmt}
