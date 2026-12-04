"""Tiny PNG reader / writer (8-bit, non-interlaced) with zlib only, so CPR needs no imaging library.
Used for the optional button reference images (refs\\*.png), the OCR strip, the logo and screenshots."""
import struct, zlib

_SIG = b"\x89PNG\r\n\x1a\n"
_CH = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def _paeth(a, b, c):
    p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def read(path_or_bytes):
    """-> (width, height, rgba bytes). Supports grey, grey+alpha, RGB, RGBA and palette images at 8 bits."""
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else open(path_or_bytes, "rb").read()
    if data[:8] != _SIG:
        raise ValueError("not a PNG file")
    pos, idat, plte, trns, hdr = 8, b"", b"", b"", None
    while pos < len(data):
        n, typ = struct.unpack(">I4s", data[pos:pos + 8]); body = data[pos + 8:pos + 8 + n]; pos += 12 + n
        if typ == b"IHDR": hdr = struct.unpack(">IIBBBBB", body)
        elif typ == b"IDAT": idat += body
        elif typ == b"PLTE": plte = body
        elif typ == b"tRNS": trns = body
        elif typ == b"IEND": break
    w, h, depth, ctype, _, _, inter = hdr
    if depth != 8 or inter:
        raise ValueError("only 8-bit, non-interlaced PNG files are supported")
    ch = _CH[ctype]; stride = w * ch; raw = zlib.decompress(idat); out = bytearray(h * stride); prev = bytearray(stride); i = 0
    for y in range(h):
        f = raw[i]; line = bytearray(raw[i + 1:i + 1 + stride]); i += 1 + stride
        if f == 1:
            for x in range(ch, stride): line[x] = (line[x] + line[x - ch]) & 255
        elif f == 2:
            for x in range(stride): line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride): line[x] = (line[x] + ((line[x - ch] if x >= ch else 0) + prev[x]) // 2) & 255
        elif f == 4:
            for x in range(stride): line[x] = (line[x] + _paeth(line[x - ch] if x >= ch else 0, prev[x], prev[x - ch] if x >= ch else 0)) & 255
        out[y * stride:(y + 1) * stride] = line; prev = line
    rgba = bytearray(w * h * 4)
    if ctype == 6: rgba[:] = out
    elif ctype == 2:
        rgba[0::4], rgba[1::4], rgba[2::4] = out[0::3], out[1::3], out[2::3]; rgba[3::4] = b"\xff" * (w * h)
    elif ctype == 0:
        rgba[0::4] = rgba[1::4] = rgba[2::4] = out; rgba[3::4] = b"\xff" * (w * h)
    elif ctype == 4:
        rgba[0::4] = rgba[1::4] = rgba[2::4] = out[0::2]; rgba[3::4] = out[1::2]
    else:
        for k, idx in enumerate(out):
            rgba[k * 4:k * 4 + 3] = plte[idx * 3:idx * 3 + 3]; rgba[k * 4 + 3] = trns[idx] if idx < len(trns) else 255
    return w, h, bytes(rgba)


def encode(w, h, data, mode="RGBA"):
    """PNG bytes for raw pixels; mode is 'L', 'RGB' or 'RGBA' (rows top to bottom, no padding)."""
    ch, ctype = {"L": (1, 0), "RGB": (3, 2), "RGBA": (4, 6)}[mode]; stride = w * ch
    raw = b"".join(b"\x00" + bytes(data[y * stride:(y + 1) * stride]) for y in range(h))
    def chunk(t, b): return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xFFFFFFFF)
    return _SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def write(path, w, h, data, mode="RGBA"):
    with open(path, "wb") as f:
        f.write(encode(w, h, data, mode))
