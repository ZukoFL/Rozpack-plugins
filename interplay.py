# -*- coding: utf-8 -*-
"""Плагін Rozpack. Interplay: LZSS в архіві ресурсів (Rock n' Roll Racing, Boogerman, Mega Drive;
Rock n' Roll Racing і Boogerman, SNES).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Interplay'
PLATFORMS = ('md', 'snes')
ORDER = 60
FORMATS = {'rrlz': 'Interplay LZSS (архів)', 'rrsn': 'Interplay LZSS (SNES)', 'bmsn': 'Interplay LZSS (Boogerman, SNES)'}


# =====================================================================
#  Mega Drive: Rock n' Roll Racing (архів ресурсів). Таблиця довгих зсувів від бази архіву
#  (біт $20000000 — останній байт ресурсу є вирівнюванням), довжина ресурсу = різниця сусідніх зсувів.
#  Ресурс: [розмір (слово, молодший байт першим)][LZSS]: прапорці LSB-first, 1 — байт;
#  0 — 2 байти: позиція в кільці 4 КБ (12 біт), довжина = старші 4 біти + 3. Кільце — нулі, запис з 0.
#  Розпаковка йде до кінця ресурсу, тож розмір змінюється лише перебудовою всього архіву.
# =====================================================================
_RRLZ_SIG = bytes.fromhex('0807000866067eff1e185380e24f6422121814c1')

def rrlz_decode(src):
    ring = bytearray(0x1000)
    w = p = fl = 0
    out = bytearray()
    n = len(src)
    while p < n:
        if not fl & 0x100:
            fl = 0xFF00 | src[p]
            p += 1
        bit = fl & 1
        fl >>= 1
        if bit:
            if p >= n:
                return None
            c = src[p]
            p += 1
            out.append(c)
            ring[w] = c
            w = (w + 1) & 0xFFF
        else:
            if p + 2 > n:
                return None
            b0, b1 = src[p], src[p + 1]
            p += 2
            pos = b0 | ((b1 & 0xF) << 8)
            for k in range((b1 >> 4) + 3):
                c = ring[(pos + k) & 0xFFF]
                out.append(c)
                ring[w] = c
                w = (w + 1) & 0xFFF
        if len(out) > 0x20000:
            return None
    return bytes(out)

def rrlz_pack(data, zpre=0):
    """zpre — скільки нулів кільця «перед» даними можна використовувати як джерело (кільце спочатку нульове)."""
    data = b'\x00' * zpre + bytes(data)
    n = len(data)
    bl = [0] * n
    bd = [0] * n
    heads = {}
    for i in range(n):
        if i + 3 <= n:
            key = data[i:i + 3]
            lst = heads.get(key)
            if lst and i < zpre:
                pass
            elif lst:
                lim = min(18, n - i)
                cands = reversed(lst[-(1024 if zpre else 256):])
                if zpre >= 18 and key == b'\x00\x00\x00' and i - (zpre - 18) <= 4095:
                    cands = [zpre - 18] + list(cands)     # нулі кільця перед даними
                for s in cands:
                    if i - s > 4095:
                        break
                    L = 3
                    while L < lim and data[s + L] == data[i + L]:
                        L += 1
                    if L > bl[i]:
                        bl[i], bd[i] = L, i - s
                        if L == lim:
                            break
            else:
                lst = heads[key] = []
            lst.append(i)
            if len(lst) > (4096 if zpre else 1024):
                del lst[:len(lst) // 2]
    cost = [0] * (n + 1)
    how = [1] * (n + 1)
    for i in range(n - 1, zpre - 1, -1):
        c, h = 9 + cost[i + 1], 1
        for L in range(3, bl[i] + 1):
            v = 17 + cost[i + L]
            if v < c:
                c, h = v, L
        cost[i], how[i] = c, h
    out = bytearray()
    i = zpre
    while i < n:
        fpos = len(out)
        out.append(0)
        f = 0
        for b in range(8):
            if i >= n:
                break
            L = how[i]
            if L == 1:
                f |= 1 << b
                out.append(data[i])
            else:
                pos = (i - bd[i] - zpre) & 0xFFF
                out += bytes((pos & 0xFF, ((L - 3) << 4) | (pos >> 8)))
            i += L
        out[fpos] = f
    return bytes(out)

def rrlz_archive(rom):
    """[(база, [зсуви таблиці])] — архів знаходимо за кодом гри (LEA бази після множення індексу на 4)."""
    if rom.find(_RRLZ_SIG) < 0:
        return None
    n = len(rom)
    for m in _re.finditer(rb'\xd0\x40\xd0\x40\x41\xf9', rom[:0x10000]):
        base = int.from_bytes(rom[m.end():m.end() + 4], 'big')
        if not 0x200 <= base < n - 8:
            continue
        cnt = (int.from_bytes(rom[base:base + 4], 'big') & 0xFFFFFF) // 4
        if cnt < 2 or base + 4 * cnt > n:
            continue
        L = list(struct.unpack_from('>%dI' % cnt, rom, base))
        offs = [x & 0xFFFFFF for x in L]
        if offs != sorted(offs) or base + offs[-1] > n:
            continue
        return base, L
    return None

def rrlz_scan(rom):
    """Ресурси архіву, які розпаковуються. Записи: [початок, розмір, довжина, 'rrlz', ('rr', індекс)]."""
    arc = rrlz_archive(rom)
    if not arc:
        return []
    base, L = arc
    res = []
    for i in range(len(L) - 1):
        a = base + (L[i] & 0xFFFFFF)
        b = base + (L[i + 1] & 0xFFFFFF) - (1 if L[i] & 0x20000000 else 0)
        if b - a < 4:
            continue
        d = rrlz_decode(bytes(rom[a + 2:b]))
        if d and len(d) >= 32 and (rom[a] | (rom[a + 1] << 8)) in (len(d), 0):
            res.append([a, len(d), b - a, 'rrlz', ('rr', i)])
    return res

def rrlz_decompress(rom, e):
    arc = rrlz_archive(rom)
    if not arc:
        return None
    base, L = arc
    i = e[4][1]
    a = base + (L[i] & 0xFFFFFF)
    b = base + (L[i + 1] & 0xFFFFFF) - (1 if L[i] & 0x20000000 else 0)
    d = rrlz_decode(bytes(rom[a + 2:b]))
    return (d, b - a) if d is not None else None

def rrlz_rebuild(rom, idx, data, fit=None):
    """Новий архів (байти, зсув нового ресурсу від бази) з ресурсом idx, замінено на стиснені data.
    fit — розмір старого архіву: якщо новий більший, інші ресурси перепаковуються щільніше, доки не вміститься."""
    base, L = rrlz_archive(rom)
    cnt = len(L)
    res = []
    for i in range(cnt - 1):
        a = base + (L[i] & 0xFFFFFF)
        b = base + (L[i + 1] & 0xFFFFFF) - (1 if L[i] & 0x20000000 else 0)
        res.append(bytes(rom[a:b]))
    a = base + (L[idx] & 0xFFFFFF)
    hdr = rom[a] | (rom[a + 1] << 8)
    if len(data) > 0xFFFF:
        raise ValueError('Ресурс більший за 65 535 байт.')
    res[idx] = (len(data) if hdr else 0).to_bytes(2, 'little') + rrlz_pack(data)

    def total():
        return 4 * cnt + sum(len(c) + (len(c) & 1) for c in res)
    if fit is not None and total() > fit:
        for i in sorted(range(len(res)), key=lambda k: -len(res[k])):
            if i == idx or len(res[i]) < 4:
                continue
            d = rrlz_decode(res[i][2:])
            if d is None or (res[i][0] | (res[i][1] << 8)) not in (len(d), 0):
                continue
            c = res[i][:2] + rrlz_pack(d)
            if len(c) < len(res[i]):
                res[i] = c
                if total() <= fit:
                    break
    body = bytearray()
    tab = []
    off0 = 4 * cnt
    pos_new = 0
    for i, chunk in enumerate(res):
        o = off0 + len(body)
        if i == idx:
            pos_new = o
        flag = 0x20000000 if len(chunk) & 1 else 0
        tab.append(o | flag | (L[i] & 0xC0000000))
        body += chunk + (b'\x00' if len(chunk) & 1 else b'')
    tab.append((off0 + len(body)) | (L[-1] & 0xFF000000))
    return struct.pack('>%dI' % cnt, *tab) + bytes(body), pos_new

def rrlz_base_refs(rom, base):
    pat = base.to_bytes(4, 'big')
    res = []
    i = rom.find(pat)
    while i >= 0:
        if not i & 1:
            res.append(i)
        i = rom.find(pat, i + 1)
    return res

class InterplayArcFmt(MDGameFmt):
    """Interplay LZSS (Rock n' Roll Racing): довжину ресурсу задає таблиця архіву — архів перебудовується цілком."""

    def meta_lines(self, app, e):
        if len(e) > 4 and isinstance(e[4], tuple):
            return ['ресурс #%d архіву гри' % e[4][1]]
        return None

    def dialog_init(self, dlg):
        dlg.rr_base, rl = rrlz_archive(dlg.app.rom)
        dlg.rr_size = rl[-1] & 0xFFFFFF
        dlg.ptrs = rrlz_base_refs(dlg.app.rom, dlg.rr_base)

    def initial_target(self, dlg):
        return dlg.rr_base if len(dlg.blob()) <= dlg.rr_size else dlg.end_target()

    def end_target(self, dlg):
        n = len(dlg.app.rom)
        return unique_ptr_target(dlg.app.rom, ((n + 1) & ~1) + 0x20)

    def free_target(self, dlg):
        need = len(dlg.blob())
        fs = free_space_start(dlg.app.rom, need + dlg.slack())
        if fs is None:
            return None
        fs = unique_ptr_target(dlg.app.rom, fs)
        return fs if fs + need <= len(dlg.app.rom) else None

    def avail(self, dlg):
        return dlg.rr_size

    def blob(self, dlg, d, comp):
        key = ('rr', bytes(d))
        if key not in dlg.cache:
            try:
                bl, no = rrlz_rebuild(dlg.app.rom, dlg.meta[1], d, fit=dlg.rr_size)
                dlg.cache[key] = (bl, None, no)
            except ValueError as ex:
                dlg.cache[key] = (b'', str(ex), 0)
        blob, dlg.err, dlg.rr_newoff = dlg.cache[key]
        return blob

    def info_first(self, dlg, d, blob):
        return 'Нові дані: %s байт; новий архів ресурсів — %s байт.' % (fmt(len(d)), fmt(len(blob)))

    def place_lines(self, dlg, tgt, blob, lines):
        if tgt == dlg.entry[0]:
            return None
        warn = False
        lines.append('Архів ресурсів гри (%s, %s байт) буде перебудовано: довжину ресурсу задає таблиця, '
                     'тож решта ресурсів зсунеться.' % (hx(dlg.rr_base), fmt(dlg.rr_size)))
        if tgt == dlg.rr_base:
            if len(blob) > dlg.rr_size:
                lines.append('Новий архів на %s байт довший за старий і перезапише дані після нього. '
                             'Виберіть «У кінець ROM».' % fmt(len(blob) - dlg.rr_size))
                warn = True
            else:
                lines.append('Поміщається на старе місце архіву.')
        else:
            lines.append('Архів буде скопійовано сюди, адресу бази в коді гри буде переписано (%d).' % len(dlg.ptrs))
        return warn

    def before_apply(self, dlg, moved):
        dlg.app.rr_pending = (dlg.rr_base, dlg.rr_size, dlg.rr_newoff)

    def pack_for(self, rom, e, data):
        return NotImplemented      # вставка перебудовує весь архів ресурсів

    def apply(self, app, entry, blob, target, ptrs, compressed, data_len, mode2):
        pend = getattr(app, 'rr_pending', None)
        app.rr_pending = None
        if not pend or not blob:
            return True
        base, osize, newoff = pend
        end = target + len(blob)
        if end > len(app.rom):
            app.rom.extend(b'\xFF' * (app.grown_size(end) - len(app.rom)))
        app.rom[target:end] = blob
        if target == base and len(blob) < osize:
            app.rom[end:base + osize] = b'\xFF' * (base + osize - end)
        n_rp = 0
        if target != base:
            for p in ptrs:
                app.rom[p:p + 4] = target.to_bytes(4, 'big')
                n_rp += 1
        app.modified = True
        sel = target + newoff
        ents = merge_entries(app.rom, [e for e in app.entries if entry_fmt(e) != 'rrlz'], app.platform)
        app.new_offs.add(sel)
        app.fill_list(ents, select_off=sel)
        app.update_fileinfo()
        app.set_status('Архів ресурсів перебудовано за адресою %s (%s байт)%s. Збережіть ROM (Ctrl+S).'
                       % (hx(target), fmt(len(blob)), ', переписано вказівників на базу: %d' % n_rp if n_rp else ''))
        return True


# =====================================================================
#  SNES: Rock n' Roll Racing (Silicon & Synapse). Каталог ресурсів — 4-байтові записи [lo16][hi16]:
#  лінійний зсув від бази каталогу ($93:8000 LoROM) = hi·8000h + lo. Адресу бази бере код гри
#  (LDA #lo / STA $04 / LDA #банк / STA $06 / LDA [$04],Y …). Ресурс: [розмір, слово][LZSS як у MD];
#  розпаковка йде, доки не набереться розмір, тож ресурс можна перенести куди завгодно після бази
#  (через межі банків LoROM розпаковувач переходить сам).
# =====================================================================
_RRSN_DIR = _re.compile(rb'\xa9(..)\x85\x04\xa9(.)\x00\x85\x06\xb7\x04\x18\x69\1\xaa\xc8\xc8\xb7\x04\x69\2\x00', _re.S)


def rrsn_decode(rom, off, max_out=0x10000):
    n = len(rom)
    if off + 3 > n:
        return None
    size = rom[off] | (rom[off + 1] << 8)
    if not size or size > max_out:
        return None
    ring = bytearray(0x1000)
    w = 0
    p = off + 2
    fl = 0
    out = bytearray()
    try:
        while len(out) < size:
            if not fl & 0x100:
                fl = 0xFF00 | rom[p]
                p += 1
            bit = fl & 1
            fl >>= 1
            if bit:
                c = rom[p]
                p += 1
                out.append(c)
                ring[w] = c
                w = (w + 1) & 0xFFF
            else:
                b0, b1 = rom[p], rom[p + 1]
                p += 2
                pos = b0 | ((b1 & 0xF) << 8)
                for k in range(min((b1 >> 4) + 3, size - len(out))):
                    c = ring[(pos + k) & 0xFFF]
                    out.append(c)
                    ring[w] = c
                    w = (w + 1) & 0xFFF
    except IndexError:
        return None
    return bytes(out), p - off


def rrsn_base(rom):
    """Адреса бази каталогу ресурсів (з коду гри) або None."""
    hdr = snes_copier_header(rom)
    m = _RRSN_DIR.search(rom, hdr, min(len(rom), hdr + 0x10000))
    if not m:
        return None
    a = int.from_bytes(m.group(1), 'little')
    if a < 0x8000:
        return None
    base = hdr + (m.group(2)[0] & 0x7F) * 0x8000 + (a & 0x7FFF)
    return base if base + 8 <= len(rom) else None


def rrsn_dir(rom):
    """(база, позиція каталогу, кількість записів) або None."""
    hdr = snes_copier_header(rom)
    m = _RRSN_DIR.search(rom, hdr, min(len(rom), hdr + 0x10000))
    if not m:
        return None
    a = int.from_bytes(m.group(1), 'little')
    b = m.group(2)[0]
    if a < 0x8000:
        return None
    base = hdr + (b & 0x7F) * 0x8000 + (a & 0x7FFF)
    if base + 8 > len(rom):
        return None
    n = len(rom)
    lim = 0x10000
    cnt = 0
    while cnt < 4096 and 4 * cnt < lim and base + 4 * cnt + 4 <= n:
        lo, hi = struct.unpack_from('<HH', rom, base + 4 * cnt)
        v = hi * 0x8000 + lo
        if lo >= 0x8000 or v < 4 * (cnt + 1) or base + v + 3 > n or not rrsn_decode(rom, base + v):
            break
        lim = min(lim, v)
        cnt += 1
    if not cnt:
        return None
    return base, base, cnt


def rrsn_scan(rom):
    d = rrsn_dir(rom)
    if not d:
        return []
    base, tab, cnt = d
    res = []
    for i in range(cnt):
        lo, hi = struct.unpack_from('<HH', rom, tab + 4 * i)
        if lo >= 0x8000:
            continue
        o = base + hi * 0x8000 + lo
        r = rrsn_decode(rom, o)
        if r:
            res.append([o, len(r[0]), r[1], 'rrsn', (tab + 4 * i,)])
    res.sort()
    out = []
    end = -1
    for e in res:
        if out and e[0] == out[-1][0]:
            out[-1][4] = tuple(sorted(set(out[-1][4] + e[4])))
            continue
        if e[0] >= end:
            out.append(e)
            end = e[0] + e[2]
    return out


class InterplaySnesFmt(Fmt):
    """Rock n' Roll Racing (SNES): запис каталогу ресурсів — зсув від бази каталогу."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _refs(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], (tuple, list)) else ()

    def pointers(self, app, e):
        return sorted(self._refs(e))

    def _base(self, rom):
        return rrsn_base(rom) or 0

    def target_problem(self, dlg, tgt):
        b = self._base(dlg.app.rom)
        if tgt != dlg.entry[0] and tgt < b:
            return ('Каталог ресурсів зберігає зсув від своєї бази (%s): нове місце має бути не раніше за неї.' % hx(b), True)
        return None

    def go_check(self, dlg, tgt, blob):
        b = self._base(dlg.app.rom)
        if tgt != dlg.entry[0] and tgt < b:
            return ('Задалеко', 'Ресурс можна перенести лише за адресу %s або далі.' % hx(b))
        return None

    def free_target(self, dlg):
        b = self._base(dlg.app.rom)
        need = len(dlg.blob()) + dlg.slack()
        fs = free_space_start(dlg.app.rom, need)
        if fs is None or fs < b:
            return NotImplemented
        return fs

    def repoint(self, app, entry, target, ptrs):
        b = self._base(app.rom)
        v = target - b
        n = 0
        for p in self._refs(entry):
            if p in ptrs and v >= 0:
                struct.pack_into('<HH', app.rom, p, v & 0x7FFF, v >> 15)
                n += 1
        return n

    def reprobe(self, app, e):
        r = rrsn_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'rrsn', e[4] if len(e) > 4 else None] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        r = rrsn_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'rrsn', entry[4] if len(entry) > 4 else None]] if r else []


# =====================================================================
#  SNES: Boogerman (HiROM). Каталог ресурсів — 4-байтові записи [lo16][hi16] на початку банку
#  ($C5:0000): лінійний зсув від початку каталогу = hi·10000h + lo. Адресу каталогу бере код гри
#  (LDA #lo / STA $70 / LDA #банк / STA $72 / LDA [$70],Y / CLC / ADC #lo …). Ресурс — той самий
#  [розмір][LZSS], що й у Rock n' Roll Racing; розпаковувач сам переходить через межі банків.
# =====================================================================
_BMSN_DIR = _re.compile(rb'\xa9(..)\x8d\x70\x00\xa9(.)\x00\x8d\x72\x00\xb7\x70\x18\x69\1\xaa\xc8\xc8\xb7\x70\x69\2\x00', _re.S)


def bmsn_scan(rom):
    hdr = snes_copier_header(rom)
    n = len(rom)
    res = {}
    for m in _BMSN_DIR.finditer(rom, hdr, min(n, hdr + 0x10000)):
        base = hdr + ((m.group(2)[0] & 0x3F) << 16) + int.from_bytes(m.group(1), 'little')
        cnt = 0
        lim = 0x10000
        ents = []
        while cnt < 4096 and 4 * cnt < lim and base + 4 * cnt + 4 <= n:
            lo, hi = struct.unpack_from('<HH', rom, base + 4 * cnt)
            v = hi * 0x10000 + lo
            if v < 4 * (cnt + 1) or base + v + 3 > n:
                break
            r = rrsn_decode(rom, base + v)
            if not r:
                break
            ents.append((base + v, r, base + 4 * cnt))
            lim = min(lim, v)
            cnt += 1
        if cnt < 4:
            continue
        offs = sorted(set((o, o + r[1]) for o, r, p in ents))
        starts = set(o for o, e in offs)
        if sum(1 for o, e in offs if e in starts) * 2 < len(offs):
            continue                 # ресурси не йдуть поспіль — це не каталог LZSS
        for o, r, p in ents:
            if o in res:
                res[o][4]['refs'] = tuple(sorted(set(res[o][4]['refs'] + (p,))))
            else:
                res[o] = [o, len(r[0]), r[1], 'bmsn', {'refs': (p,), 'base': base}]
    out = []
    end = -1
    for o in sorted(res):
        if o >= end:
            out.append(res[o])
            end = o + res[o][2]
    return out


class BoogermanSnesFmt(Fmt):
    """Boogerman (SNES): запис каталогу — зсув від початку каталогу."""
    SNES_POINTERS = True
    WARN_BIGGER = True

    def _meta(self, e):
        return e[4] if len(e) > 4 and isinstance(e[4], dict) else {}

    def pointers(self, app, e):
        return sorted(self._meta(e).get('refs', ()))

    def target_problem(self, dlg, tgt):
        b = self._meta(dlg.entry).get('base', 0)
        if tgt != dlg.entry[0] and tgt < b:
            return ('Каталог ресурсів зберігає зсув від свого початку (%s): нове місце має бути не раніше.' % hx(b), True)
        return None

    def go_check(self, dlg, tgt, blob):
        b = self._meta(dlg.entry).get('base', 0)
        if tgt != dlg.entry[0] and tgt < b:
            return ('Задалеко', 'Ресурс можна перенести лише за адресу %s або далі.' % hx(b))
        return None

    def free_target(self, dlg):
        b = self._meta(dlg.entry).get('base', 0)
        need = len(dlg.blob()) + dlg.slack()
        fs = free_space_start(dlg.app.rom, need)
        if fs is None or fs < b:
            return NotImplemented
        return fs

    def repoint(self, app, entry, target, ptrs):
        v = target - self._meta(entry).get('base', 0)
        n = 0
        for p in self._meta(entry).get('refs', ()):
            if p in ptrs and v >= 0:
                struct.pack_into('<HH', app.rom, p, v & 0xFFFF, v >> 16)
                n += 1
        return n

    def reprobe(self, app, e):
        r = rrsn_decode(app.rom, e[0])
        return [e[0], len(r[0]), r[1], 'bmsn', e[4]] if r else None

    def reprobe_new(self, app, entry, target, end, compressed, data_len, ptrs, found):
        if any(f[0] == target for f in found):
            return []
        r = rrsn_decode(app.rom, target)
        return [[target, len(r[0]), r[1], 'bmsn', entry[4]]] if r else []


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    if platform == 'snes':
        return rrsn_dir(rom) is not None or _BMSN_DIR.search(rom, snes_copier_header(rom),
                                                             snes_copier_header(rom) + 0x10000) is not None
    return True


def scan_tables(rom, platform):
    if platform == 'snes':
        return rrsn_scan(rom) + bmsn_scan(rom)
    return rrlz_scan(rom) if platform == 'md' else []


def probe_block(rom, off, kind, max_size, strict):
    if kind in ('rrsn', 'bmsn'):
        r = rrsn_decode(rom, off, max(max_size, 0x10000))
        return (len(r[0]), r[1]) if r else None
    return None


def unpack(rom, e):
    if e[3] in ('rrsn', 'bmsn'):
        return rrsn_decode(rom, e[0])
    return rrlz_decompress(rom, e) if len(e) > 4 and isinstance(e[4], tuple) else None


def pack(data, kind, meta):
    if kind in ('rrsn', 'bmsn'):
        if not 0 < len(data) <= 0xFFFF:
            raise ValueError('Розмір ресурсу має бути від 1 до 65 535 байтів.')
        return len(data).to_bytes(2, 'little') + rrlz_pack(data, 4095)
    raise ValueError(kind)       # вставка перебудовує весь архів (див. InterplayArcFmt)


BEHAVIORS = {'rrlz': InterplayArcFmt, 'rrsn': InterplaySnesFmt, 'bmsn': BoogermanSnesFmt}
