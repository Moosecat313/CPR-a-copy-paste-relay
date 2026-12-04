"""Make CPR's icons from the one-colour logo, in the 0.7 palette only (black and white; no gradients, no gold).

    python tools/make_icons.py            (developer tool: needs Pillow, which CPR itself does not use)

Writes
  assets/relay_icon.ico          exe, window, taskbar and Desktop shortcut icon: 16, 20, 24, 32, 40, 48, 64 and 256 px
  assets/icon_<n>.png            16, 32 and 48 px of the same, for the window icon where the .ico can't be used
  assets/logo_small_<n>.png      white + alpha masks of the small design (16-64); CPR tints them to the text colour for
                                 in-app logos of 48 px and less (header, run bar); larger ones use logo_mono.png

Sizes 16-64 are a hand-tuned, pixel-aligned design (ring, compass points, clipboard and page) because the ornate ring
of the full logo turns to grey mush below about 64 px. 256 is the full logo, thresholded to pure black and
white so it stays crisp. Every image is only black (#000000), white (#FFFFFF) and transparent, so it reads the same in
colour, in greyscale and in 1-bit monochrome.
"""
import os, sys
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(HERE, "assets")
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)
ICON_PNG = (16, 32, 48)                       # window icon where the .ico can't be used (not Windows)
MASKS = (16, 20, 24, 32, 40, 48, 64)
BLACK, WHITE, CLEAR = (0, 0, 0, 255), (255, 255, 255, 255), (0, 0, 0, 0)

# Hand-tuned layouts in pixels of each size (boxes are x0, y0, x1, y1, inclusive), all centred on the pixel grid:
# inset = how far the ring sits in from the edge (room for the compass points), ring = its width, diag = add the four
# small diagonal points, clip / tab = the clipboard behind, page = the page in front, fold = its folded corner,
# line = the page outline width, gap = the black gap that keeps the two documents apart.
LAYOUT = {
    16: dict(inset=0, ring=1, diag=False, clip=(4, 4, 8, 10), tab=(5, 3, 7, 3), page=(7, 6, 11, 11), fold=2, line=1, gap=1),
    20: dict(inset=2, ring=1, diag=False, clip=(5, 5, 10, 12), tab=(7, 4, 8, 4), page=(9, 8, 14, 14), fold=2, line=1, gap=1),
    24: dict(inset=2, ring=2, diag=False, clip=(6, 6, 12, 13), tab=(8, 5, 10, 5), page=(11, 9, 17, 16), fold=3, line=1, gap=1),
    32: dict(inset=3, ring=2, diag=False, clip=(9, 9, 16, 19), tab=(11, 7, 14, 8), page=(15, 14, 22, 23), fold=3, line=1, gap=1),
    40: dict(inset=4, ring=3, diag=False, clip=(11, 11, 20, 24), tab=(14, 9, 17, 10), page=(19, 17, 28, 28), fold=4, line=2, gap=2),
    48: dict(inset=5, ring=3, diag=True, clip=(13, 14, 24, 30), tab=(16, 11, 21, 13), page=(23, 22, 34, 34), fold=5, line=2, gap=2),
    64: dict(inset=6, ring=4, diag=True, clip=(18, 19, 32, 40), tab=(22, 15, 28, 18), page=(31, 29, 46, 46), fold=6, line=3, gap=2),
}


def _points(n, L, fg):
    """The compass points as a layer: one drawn at the top, then turned 90 degrees three times (exactly symmetric)."""
    lay = Image.new("RGBA", (n, n), CLEAR); d = ImageDraw.Draw(lay)
    p, r = L["inset"], L["ring"]
    if p:
        h = n // 2                               # the point is two pixels wide at the tip (n is even)
        d.polygon([(h - 1, 0), (h, 0), (h + p, p + r - 1), (h - 1 - p, p + r - 1)], fill=fg)
        if L["diag"]:
            q = max(2, p - 1); t = round(n * 0.146) + 1      # just inside the corner of the ring's bounding square
            d.polygon([(n - 1 - t, t), (n - 1 - t - q - r, t + 1), (n - 2 - t - 1, t + q + r)], fill=fg)
    out = lay.copy()
    for _ in range(3):
        lay = lay.transpose(Image.ROTATE_90); out.alpha_composite(lay)
    return out


def small(n, mask=False):
    """The simplified icon at n x n: a black disc, a white ring with compass points, the clipboard and the page.
    mask=True: only the white parts (white on transparent) for CPR to tint."""
    L = LAYOUT[n]; fg = WHITE; bg = CLEAR if mask else BLACK
    im = Image.new("RGBA", (n, n), CLEAR); d = ImageDraw.Draw(im)
    p, r = L["inset"], L["ring"]
    d.ellipse((0, 0, n - 1, n - 1), fill=bg)
    d.ellipse((p, p, n - 1 - p, n - 1 - p), fill=fg)                       # ring = white disc minus a black one:
    d.ellipse((p + r, p + r, n - 1 - p - r, n - 1 - p - r), fill=bg)        # an even width all the way round
    im.alpha_composite(_points(n, L, fg)); d = ImageDraw.Draw(im)
    d.rectangle(L["clip"], fill=fg); d.rectangle(L["tab"], fill=fg)
    g, w, f = L["gap"], L["line"], L["fold"]; X0, Y0, X1, Y1 = L["page"]
    d.rectangle((X0 - g, Y0 - g, X1 + g, Y1 + g), fill=bg)                 # keep the documents apart
    d.polygon([(X0, Y0), (X1 - f, Y0), (X1, Y0 + f), (X1, Y1), (X0, Y1)], fill=fg)
    d.polygon([(X0 + w, Y0 + w), (X1 - f, Y0 + w), (X1 - w, Y0 + f), (X1 - w, Y1 - w), (X0 + w, Y1 - w)], fill=bg)
    if n >= 32:                                                              # the fold, where there is room for it
        d.rectangle((X1 - f - w + 1, Y0, X1 - f, Y0 + f), fill=fg); d.rectangle((X1 - f, Y0 + f - w + 1, X1, Y0 + f), fill=fg)
    return im


def full(n):
    """The full logo at n x n, pure black and white on a black disc."""
    src = Image.open(os.path.join(ASSETS, "logo_mono.png")).convert("RGBA")
    a = src.getchannel("A").resize((n, n), Image.LANCZOS).point(lambda v: 255 if v >= 128 else 0)
    im = Image.new("RGBA", (n, n), CLEAR); d = ImageDraw.Draw(im)
    d.ellipse((0, 0, n - 1, n - 1), fill=BLACK)
    im.paste(Image.new("RGBA", (n, n), WHITE), (0, 0), a)
    return im


def icon(n):
    return small(n) if n in LAYOUT else full(n)


def main():
    ims = {n: icon(n) for n in SIZES}
    ims[256].save(os.path.join(ASSETS, "relay_icon.ico"), format="ICO", sizes=[(n, n) for n in SIZES],
                  append_images=[ims[n] for n in SIZES if n != 256])
    for n in ICON_PNG:
        ims[n].save(os.path.join(ASSETS, f"icon_{n}.png"))
    for n in MASKS:
        small(n, mask=True).save(os.path.join(ASSETS, f"logo_small_{n}.png"))
    print("wrote relay_icon.ico, icon_<n>.png, logo_small_<n>.png in", ASSETS)


if __name__ == "__main__":
    sys.exit(main())
