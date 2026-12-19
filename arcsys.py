# -*- coding: utf-8 -*-
"""Плагін Rozpack. Arc System Works: тайлове стиснення (Battletoads, Mega Drive).

Інтерфейс плагінів описано в README.txt у цій теці."""
from rozpack_api import *    # усе ядро Rozpack: struct, _re, array, допоміжні функції, Fmt…

API = 1
NAME = 'Arc System Works'
PLATFORMS = ('md',)
ORDER = 67
FORMATS = {'arcbt': 'Arc System Works, тайли'}


# =====================================================================
#  Формат: [01 00] [кількість тайлів (слово LE)] [L (слово LE)] [дані тайлів…] [режими з src+L].
#  Режими — по 2 біти на тайл, від молодших бітів байта:
#    0 — порожній тайл; 1 — 32 байти як є;
#    2 — маска (4 байти LE, біт i — байт i тайла ненульовий), далі ненульові байти;
#    3 — як 2, а потім у кожній половині тайла (по 16 байт) слово j ^= слово j-1 (накопичувально).
#  Розпаковувач у ROM — 0x24CDA (виклик через 0x267E4: lea блок,a0 / jsr).
# =====================================================================
_ARCBT_SIG = bytes.fromhex('13e8000200ff000513e8000300ff0004')


def arcbt_decompress(rom, off, max_out=0x40000):
    n = len(rom)
    if off + 6 > n or rom[off] != 1 or rom[off + 1] != 0:
        return None
    cnt = rom[off + 2] | (rom[off + 3] << 8)
    L = rom[off + 4] | (rom[off + 5] << 8)
    if not cnt or cnt * 32 > max_out or L < 6 or L > 6 + cnt * 36 or off + L + (cnt + 3) // 4 > n:
        return None
    p = off + 6
    m = off + L
    out = bytearray()
    for t in range(cnt):
        code = (rom[m + (t >> 2)] >> (2 * (t & 3))) & 3
        if code == 0:
            out += bytes(32)
            continue
        if code == 1:
            if p + 32 > m:
                return None
            out += rom[p:p + 32]
            p += 32
            continue
        if p + 4 > m:
            return None
        mask = rom[p] | (rom[p + 1] << 8) | (rom[p + 2] << 16) | (rom[p + 3] << 24)
        p += 4
        k = bin(mask).count('1')
        if p + k > m:
            return None
        tl = bytearray(32)
        for i in range(32):
            if mask >> i & 1:
                tl[i] = rom[p]
                p += 1
        if code == 3:
            for h in (0, 16):
                for j in range(h + 2, h + 16):
                    tl[j] ^= tl[j - 2]
        out += tl
    if p != m:
        return None
    return bytes(out), L + (cnt + 3) // 4


def _arcbt_masked(tl):
    mask = 0
    nz = bytearray()
    for i, b in enumerate(tl):
        if b:
            mask |= 1 << i
            nz.append(b)
    return mask.to_bytes(4, 'little') + bytes(nz)


def arcbt_compress(data):
    data = bytes(data)
    if not data or len(data) % 32:
        raise ValueError('Розмір даних має бути кратним 32 байтам (цілі тайли).')
    cnt = len(data) // 32
    if cnt > 0xFFFF:
        raise ValueError('Забагато тайлів (не більше 65 535).')
    body = bytearray()
    modes = bytearray((cnt + 3) // 4)
    for t in range(cnt):
        tl = data[t * 32:t * 32 + 32]
        if not any(tl):
            code, chunk = 0, b''
        else:
            code, chunk = 1, tl
            m2 = _arcbt_masked(tl)
            if len(m2) < len(chunk):
                code, chunk = 2, m2
            x = bytearray(tl)
            for h in (0, 16):
                for j in range(h + 15, h + 1, -1):
                    x[j] ^= x[j - 2]
            m3 = _arcbt_masked(x)
            if len(m3) < len(chunk):
                code, chunk = 3, m3
        modes[t >> 2] |= code << (2 * (t & 3))
        body += chunk
    L = 6 + len(body)
    if L > 0xFFFF:
        raise ValueError('Стиснені тайли не вміщаються в 64 КБ — розбийте дані на менші блоки.')
    return b'\x01\x00' + cnt.to_bytes(2, 'little') + L.to_bytes(2, 'little') + bytes(body) + bytes(modes)


def arcbt_scan(rom):
    if rom.find(_ARCBT_SIG, 0, min(len(rom), 0x80000)) < 0:
        return []
    res = []
    i = rom.find(b'\x01\x00')
    while i >= 0:
        if not i & 1:
            r = arcbt_decompress(rom, i)
            if r and len(r[0]) >= 64:
                res.append([i, len(r[0]), r[1], 'arcbt', None])
        i = rom.find(b'\x01\x00', i + 1)
    return res


# =====================================================================
#  Підключення до Rozpack
# =====================================================================
def detect(rom, platform):
    return platform == 'md' and rom.find(_ARCBT_SIG, 0, min(len(rom), 0x80000)) >= 0


def scan_tables(rom, platform):
    return arcbt_scan(rom) if platform == 'md' else []


def unpack(rom, e):
    return arcbt_decompress(rom, e[0])


def pack(data, kind, meta):
    return arcbt_compress(data)


def probe_block(rom, off, kind, max_size, strict):
    r = arcbt_decompress(rom, off, max_size)
    return (len(r[0]), r[1]) if r else None


BEHAVIORS = {'arcbt': MDGameBigFmt}
