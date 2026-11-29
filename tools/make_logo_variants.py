"""Make the themed logo variants from assets/relay_logo.jpg (same design and silhouette, recoloured only).

    python tools/make_logo_variants.py

Writes assets/logo_dark.png (the original gold on navy, outside field faded out), assets/logo_light.png (navy ring and
icon with dark-gold accents on a transparent background) and assets/logo_mono.png (one colour, white + alpha; CPR tints
it with the text colour in high contrast). Needs Pillow and NumPy (both are CPR dependencies)."""
import os
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "assets", "relay_logo.jpg")
OUT = 512


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def hexrgb(h):
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def lerp(c0, c1, t):
    return hexrgb(c0)[None, None, :] * (1 - t[..., None]) + hexrgb(c1)[None, None, :] * t[..., None]


def main():
    im = np.asarray(Image.open(SRC).convert("RGB")).astype(float) / 255
    h, w, _ = im.shape; R = w / 2
    yy, xx = np.mgrid[0:h, 0:w]; r = np.hypot(xx - w / 2 + 0.5, yy - h / 2 + 0.5) / R          # 0 centre .. 1 edge
    red, grn, blu = im[..., 0], im[..., 1], im[..., 2]
    lum = 0.2126 * red + 0.7152 * grn + 0.0722 * blu
    val = im.max(axis=2)
    sat = (val - im.min(axis=2)) / np.maximum(val, 1e-6)
    bright = smooth(val, 0.72, 0.85) * (1 - smooth(sat, 0.35, 0.5))   # near-white highlights on the gold and the icon
    warm = np.maximum(smooth(red - blu, -0.02, 0.08), bright)  # gold ring, spikes and the cream icon
    icon = warm * (1 - smooth(r, 0.47, 0.51))                 # the clipboard / document (inside the inner disc)
    gold = warm - icon
    cool = 1 - warm
    disc = cool * (1 - smooth(r, 0.50, 0.53))                 # bright blue disc behind the icon
    ring = cool * smooth(r, 0.84, 0.86) * (1 - smooth(r, 0.955, 0.975)) * smooth(val, 0.22, 0.30)   # thin steel outer ring
    ring = np.asarray(Image.fromarray((ring * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.5))).astype(float) / 255
    ring = smooth(ring, 0.2, 0.55)                            # one clean line instead of the brushed texture
    inside = 1 - smooth(r, 0.93, 0.965)                       # the navy field inside the outer ring

    # dark: original colours; the field outside the outer ring fades out (no square or hard round edge)
    a_dark = np.clip(np.maximum.reduce([inside, warm, ring]), 0, 1)
    dark = np.dstack([im, a_dark])

    # light: navy ring and icon, dark-gold outer ring, faint navy tint in the disc, transparent field
    t = np.clip(lum, 0, 1) ** 1.1
    c_gold = lerp("#040E22", "#3A5A92", t)                    # ring + spikes in navy, shading kept
    c_icon = lerp("#0A1F44", "#1E3A6C", t)
    c_ring = lerp("#5E4718", "#A47F3A", np.clip(lum * 1.6, 0, 1))
    c_disc = hexrgb("#0A1F44")[None, None, :] * np.ones_like(im)
    a_disc = disc * 0.07
    a_light = np.clip(gold + icon + ring * cool + a_disc, 0, 1)
    num = c_gold * gold[..., None] + c_icon * icon[..., None] + c_ring * (ring * cool)[..., None] + c_disc * a_disc[..., None]
    light = np.dstack([num / np.maximum(a_light, 1e-6)[..., None], a_light])

    # mono: one colour (white), alpha = ring, spikes, icon and outer ring
    a_mono = smooth(np.clip(gold + icon + ring * cool, 0, 1), 0.35, 0.65)   # solid silhouette, no speckle
    mono = np.dstack([np.ones_like(im), a_mono])

    for name, arr in (("logo_dark.png", dark), ("logo_light.png", light), ("logo_mono.png", mono)):
        img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGBA").resize((OUT, OUT), Image.LANCZOS)
        img.save(os.path.join(HERE, "assets", name), optimize=True); print("wrote", name)


if __name__ == "__main__":
    main()
