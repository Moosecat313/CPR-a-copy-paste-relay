"""Spot OCR: re-read only the parts of a reply area that changed.
The area is cut into horizontal bands of non-blank rows (text lines or blocks). Each band is fingerprinted; a band seen
before reuses its cached OCR lines, and only runs of new or changed bands are read again (one OCR call per run)."""
import collections
import hashlib


def row_is_blank(img, y, tol=12):
    """True when row y has no colour variation above tol (background only)."""
    if img.w == 0:
        return True
    row = img.buf[y * img.w * 4:(y + 1) * img.w * 4]
    for c in (0, 1, 2):
        s = row[c::4]
        if max(s) - min(s) > tol:
            return False
    return True


def blank_rows(img, tol=12):
    """[bool] per row: True when the row holds only background. A row is background when it is one flat colour, or when it
    matches the most common row of the picture (a window with side margins or a panel has the same margins on every empty row)."""
    w4 = img.w * 4
    rows = [img.buf[y * w4:(y + 1) * w4] for y in range(img.h)]
    counts = collections.Counter(rows)
    ref, n = counts.most_common(1)[0] if rows else (None, 0)
    if n < max(3, img.h // 10):
        ref = None
    out = []
    for y, row in enumerate(rows):
        if ref is not None and (row == ref or not any(abs(a - b) > tol for a, b in zip(row, ref))):
            out.append(True)
        else:
            out.append(row_is_blank(img, y, tol))
    return out


def bands(img, tol=12, min_gap=2, pad=4):
    """Horizontal bands of non-blank rows: [(y0, y1)] half-open, top to bottom, padded and merged."""
    if img.w == 0 or img.h == 0:
        return []
    blank = blank_rows(img, tol)
    raw, in_band, start, gap = [], False, 0, 0
    for y in range(img.h):
        if not blank[y]:
            if not in_band:
                start, in_band = y, True
            gap = 0
        elif in_band:
            gap += 1
            if gap >= min_gap:
                raw.append((start, y - gap + 1))
                in_band, gap = False, 0
    if in_band:
        raw.append((start, img.h))
    merged = []
    for y0, y1 in ((max(0, a - pad), min(img.h, b + pad)) for a, b in raw):
        if merged and y0 <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], y1))
        else:
            merged.append((y0, y1))
    return merged


def band_key(img, y0, y1):
    """Content fingerprint of rows y0..y1 (not for security)."""
    h = hashlib.blake2b(digest_size=16, usedforsecurity=False)
    h.update(str(img.w).encode()); h.update(b"x"); h.update(str(y1 - y0).encode())
    h.update(img.buf[y0 * img.w * 4:y1 * img.w * 4])
    return h.hexdigest()


def region_signature(img):
    """Cheap frame-diff signature: changes whenever any pixel of the area changes."""
    if img.w == 0 or img.h == 0:
        return "empty"
    h = hashlib.blake2b(digest_size=16, usedforsecurity=False)
    h.update(f"{img.w}x{img.h}".encode()); h.update(img.buf)
    return h.hexdigest()


class SpotReader:
    """OCR that caches its result per band, so an unchanged band is never read twice.
    ocr: callable(img) -> [(text, y_top, y_bottom)] in that image's pixels."""

    def __init__(self, ocr, max_cache=256, tol=12):
        self.ocr, self.max_cache, self.tol = ocr, max_cache, tol
        self.cache = collections.OrderedDict()
        self.stats = dict(calls=0, bands=0, reused=0)

    def read(self, img):
        """[(text, y0, y1)] in img coordinates, sorted by y0."""
        bs = bands(img, self.tol)
        self.stats["bands"] += len(bs)
        keys = [band_key(img, y0, y1) for y0, y1 in bs]
        have = {}
        for k in keys:
            if k in self.cache:
                self.stats["reused"] += 1
                self.cache.move_to_end(k)
                have[k] = self.cache[k]
        runs, start = [], None
        for i, k in enumerate(keys):
            if k not in have and start is None:
                start = i
            elif k in have and start is not None:
                runs.append((start, i)); start = None
        if start is not None:
            runs.append((start, len(bs)))
        for a, b in runs:
            ry0, ry1 = bs[a][0], bs[b - 1][1]
            lines = self.ocr(img.crop(0, ry0, img.w, ry1))
            self.stats["calls"] += 1
            per = [[] for _ in range(a, b)]
            for text, top, bottom in lines:
                centre = ry0 + (top + bottom) / 2
                best = min(range(a, b), key=lambda i: 0 if bs[i][0] <= centre < bs[i][1] else min(abs(centre - bs[i][0]), abs(centre - bs[i][1])))
                per[best - a].append((text, ry0 + top - bs[best][0], ry0 + bottom - bs[best][0]))
            for i in range(a, b):
                have[keys[i]] = self.cache[keys[i]] = per[i - a]
        out = [(t, y0 + r0, y0 + r1) for (y0, _), k in zip(bs, keys) for t, r0, r1 in have[k]]
        while len(self.cache) > self.max_cache:
            self.cache.popitem(last=False)
        return sorted(out, key=lambda t: t[1])

    def text(self, img):
        return "\n".join(t for t, _, _ in self.read(img) if t.strip())

    def reset(self):
        self.cache.clear()
        self.stats = dict(calls=0, bands=0, reused=0)
