"""Плагін Rozpack. GBA: Play Novel: Silent Hill — зображення сцен і кадри анімацій.

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'GBA: Play Novel: Silent Hill (зображення сцен і кадри анімацій)'
PLATFORMS = ('gba',)
ORDER = 80
FORMATS = {'shnimg': 'Play Novel SH: зображення сцени (тайли 8 біт, блоки з посиланнями назад)',
           'shnani': 'Play Novel SH: кадр анімації 15 біт (наступні кадри малюються поверх нього)'}

# =====================================================================
#  Графіка лежить в архівах [кількість N][N зсувів u32 від початку архіву]. Кожне зображення має
#  заголовок [тип][ширина][висота][8][8][n][1|2][0]; дані — блоки, перед кожним u16-код.
#  Тип 0x81 — зображення сцени: після заголовка палітра 0x200 байтів, далі тайли 8 біт (у VRAM),
#    блоки по n байтів: код 0 — n байтів як є, інакше — копія з відстані «код» байтів назад.
#    (205 зображень; палітра лишається як є, у розпакованих даних — лише тайли.)
#  Тип 3 — кадр анімації (бітмап 15 біт, 240×160): блоки по n півслів: код 0xFFFF — блок як є,
#    інакше — копія з позиції «код» півслів від початку буфера кадру. Кадри архіву розпаковуються
#    по черзі в той самий буфер, і посилання вперед (на ще не перезаписане місце) беруть пікселі
#    ПОПЕРЕДНЬОГО кадру — так закодовано все, що не змінилося. Тому розпакований кадр плагін збирає
#    з початку анімації, а новий кадр пакує самостійним (без посилань на попередній): він покажеться
#    правильно, але незмінні ділянки наступних кадрів братимуться вже з нового кадру.
#    (7 анімацій, 300 кадрів.)
#  Обидва типи можна переносити: плагін переписує зсув в архіві.
# =====================================================================

_CODES = (b'ASHJ',)


def _hdr(r, o):
    if o + 8 > len(r):
        return False
    t, w, h, a, b, k, f, z = r[o:o + 8]
    return t in (3, 0x81) and w and h and k and z == 0 and a == 8 and b == 8 and not (w * h) % k


def _clen(r, o):
    """Стиснений розмір без розпакування."""
    t, w, h, _, _, k = r[o:o + 6]
    if t == 0x81:
        bs, p, lit = k, o + 8 + 0x200, 0
    else:
        bs, p, lit = 2 * k, o + 8, 0xFFFF
    n = len(r)
    for _ in range(w * h // k):
        if p + 2 > n:
            return None
        c = r[p] | r[p + 1] << 8
        p += 2
        if c == lit:
            p += bs
    return p - o if p <= n else None


def _dec81(r, o):
    t, w, h, _, _, k = r[o:o + 6]
    p = o + 8 + 0x200
    out = bytearray()
    for _ in range(w * h // k):
        c = r[p] | r[p + 1] << 8
        p += 2
        if c == 0:
            out += r[p:p + k]
            p += k
        else:
            s = len(out) - c
            if s < 0:
                return None
            for i in range(k):
                out.append(out[s + i])
    return bytes(out), p - o


def _dec3(r, o, buf):
    """Кадр типу 3 поверх буфера buf (bytearray розміру кадру) → новий buf."""
    t, w, h, _, _, k = r[o:o + 6]
    bs = 2 * k
    p = o + 8
    L = 0
    for _ in range(w * h // k):
        c = r[p] | r[p + 1] << 8
        p += 2
        if c == 0xFFFF:
            buf[L:L + bs] = r[p:p + bs]
            p += bs
        else:
            s = c * 2
            for i in range(0, bs, 4):          # гра копіює по 4 байти
                buf[L + i:L + i + 4] = buf[s + i:s + i + 4]
        L += bs
    return buf


_CHAIN = {}     # кеш: (архів, номер, контрольна сума потоків кадрів 0..номер) → кадр


def _frame(r, T, idx):
    import zlib
    c = struct.unpack_from('<I', r, T)[0]
    offs = [(T + x) & 0xFFFFFFFF for x in struct.unpack_from('<%dI' % c, r, T + 4)]
    keys = []
    cum = 0
    for j in range(idx + 1):
        cl = _clen(r, offs[j])
        cum = zlib.crc32(r[offs[j]:offs[j] + cl], cum)
        keys.append((T, j, cum))
    w, h = r[offs[0] + 1], r[offs[0] + 2]
    buf = bytearray(w * h * 2)
    start = 0
    for j in range(idx, -1, -1):        # найближчий збережений кадр
        x = _CHAIN.get(keys[j])
        if x is not None and len(x) == len(buf):
            buf = bytearray(x)
            start = j + 1
            break
    for j in range(start, idx + 1):
        buf = _dec3(r, offs[j], buf)
    if len(_CHAIN) > 64:
        _CHAIN.clear()
    _CHAIN[keys[idx]] = bytes(buf)
    return bytes(buf)


def shn_scan(rom):
    r = bytes(rom)
    n = len(r)
    a = array('I')
    a.frombytes(r[:n & ~3])
    if sys.byteorder == 'big':
        a.byteswap()
    nw = len(a)
    found = {}
    for k in range(nw - 2):
        c = a[k]
        if not 1 <= c <= 4096 or k + 1 + c > nw:
            continue
        T = k * 4
        offs = a[k + 1:k + 1 + c]
        if not all(_hdr(r, (T + o) & 0xFFFFFFFF) for o in offs):
            continue
        for i, o in enumerate(offs):
            q = (T + o) & 0xFFFFFFFF
            if q in found:
                found[q][1].append(T + 4 + 4 * i)
                continue
            cl = _clen(r, q)
            if cl is None:
                continue
            found[q] = [(T, i), [T + 4 + 4 * i], cl]
    out = []
    for q in sorted(found):
        (T, i), slots, cl = found[q]
        t, w, h, _, _, kk = r[q:q + 6]
        if t == 0x81:
            out.append([q, w * h, cl, 'shnimg', {'tab': T, 'slots': slots, 'hdr': bytes(r[q:q + 0x208])}])
        else:
            out.append([q, w * h * 2, cl, 'shnani', {'tab': T, 'idx': i, 'slots': slots, 'hdr': bytes(r[q:q + 8])}])
    return out


class SHNFmt(Fmt):
    WARN_BIGGER = True

    def pointers(self, app, e):
        return list((e[4] or {}).get('slots', []))

    def dialog_pointers(self, dlg):
        return self.pointers(dlg.app, dlg.entry)

    def repoint(self, app, entry, target, ptrs):
        m = entry[4] or {}
        T = m.get('tab', 0)
        k = 0
        for p in ptrs:
            if p in m.get('slots', []):
                struct.pack_into('<I', app.rom, p, (target - T) & 0xFFFFFFFF)
                k += 1
        return k


def detect(rom, platform):
    return platform == 'gba' and bytes(rom[0xAC:0xB0]) in _CODES


def scan_tables(rom, platform):
    return shn_scan(rom) if detect(rom, platform) else []


def scan_full(rom, platform, opt):
    return []


def unpack(rom, e):
    r = bytes(rom)
    m = e[4] or {}
    if e[3] == 'shnimg':
        d = _dec81(r, e[0])
        return (d[0], max(d[1], e[2])) if d else None
    T = m.get('tab')
    idx = m.get('idx', 0)
    try:
        return _frame(r, T, idx), e[2]
    except (IndexError, struct.error):
        return None


def _enc(data, bs, absolute, maxd):
    """Блоки по bs байтів: для кожного — копія вже записаного (будь-яка парна позиція) або «як є».
    → список (код або None, блок)."""
    seen = {}
    res = []
    nxt = 0                 # наступна позиція вікна, яку ще не додано до словника
    n = len(data)
    for L in range(0, n, bs):
        while nxt + bs <= L:
            seen[data[nxt:nxt + bs]] = nxt
            nxt += 2
        blk = data[L:L + bs]
        s = seen.get(blk)
        if s is not None and (absolute or L - s <= maxd):
            res.append(s)
        else:
            res.append(None)
    return res


def pack(data, kind, meta):
    data = bytes(data)
    m = meta or {}
    hdr = m.get('hdr')
    if not hdr:
        raise ValueError('Немає заголовка зображення — проскануйте ROM ще раз.')
    t, w, h, _, _, k = hdr[:6]
    if kind == 'shnimg':
        if len(data) != w * h:
            raise ValueError('Розмір має бути рівно %d байтів (%d×%d, 8 біт).' % (w * h, w, h))
        out = bytearray(hdr[:0x208])
        for L, s in zip(range(0, len(data), k), _enc(data, k, False, 0xFFFE)):
            if s is None:
                out += b'\x00\x00' + data[L:L + k]
            else:
                out += struct.pack('<H', L - s)
        return bytes(out)
    bs = 2 * k
    if len(data) != w * h * 2:
        raise ValueError('Розмір має бути рівно %d байтів (%d×%d, 15 біт).' % (w * h * 2, w, h))
    out = bytearray(hdr[:8])
    for L, s in zip(range(0, len(data), bs), _enc(data, bs, True, 0)):
        if s is None or s // 2 >= 0xFFFF:
            out += b'\xff\xff' + data[L:L + bs]
        else:
            out += struct.pack('<H', s // 2)
    return bytes(out)


def probe_block(rom, off, kind, max_size, strict):
    r = bytes(rom)
    if not _hdr(r, off):
        return None
    cl = _clen(r, off)
    if cl is None:
        return None
    t, w, h = r[off:off + 3]
    return (w * h if t == 0x81 else w * h * 2), cl


BEHAVIORS = {'shnimg': SHNFmt, 'shnani': SHNFmt}
