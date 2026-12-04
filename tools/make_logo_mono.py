"""Make the one-colour logo from the original artwork assets/relay_logo.jpg (same design and silhouette).

    python tools/make_logo_mono.py

Writes assets/logo_mono.png (white + alpha; CPR tints it with the text colour). tools/make_icons.py then makes the
icons from it. Developer tool: needs Pillow and NumPy, which CPR itself does not use."""
import os
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "assets", "relay_logo.jpg")
OUT = 512


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def main():
    im = np.asarray(Image.open(SRC).convert("RGB")).astype(float) / 255
    h, w, _ = im.shape; R = w / 2
    yy, xx = np.mgrid[0:h, 0:w]; r = np.hypot(xx - w / 2 + 0.5, yy - h / 2 + 0.5) / R          # 0 centre .. 1 edge
    red, blu = im[..., 0], im[..., 2]
    val = im.max(axis=2)
    sat = (val - im.min(axis=2)) / np.maximum(val, 1e-6)
    bright = smooth(val, 0.72, 0.85) * (1 - smooth(sat, 0.35, 0.5))   # near-white highlights on the gold and the icon
    warm = np.maximum(smooth(red - blu, -0.02, 0.08), bright)  # gold ring, spikes and the cream icon
    icon = warm * (1 - smooth(r, 0.47, 0.51))                 # the clipboard / document (inside the inner disc)
    gold = warm - icon
    cool = 1 - warm
    ring = cool * smooth(r, 0.84, 0.86) * (1 - smooth(r, 0.955, 0.975)) * smooth(val, 0.22, 0.30)   # thin steel outer ring
    ring = np.asarray(Image.fromarray((ring * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.5))).astype(float) / 255
    ring = smooth(ring, 0.2, 0.55)                            # one clean line instead of the brushed texture

    # mono: one colour (white), alpha = ring, spikes, icon and outer ring
    a_mono = smooth(np.clip(gold + icon + ring * cool, 0, 1), 0.35, 0.65)   # solid silhouette, no speckle
    mono = np.dstack([np.ones_like(im), a_mono])

    for name, arr in (("logo_mono.png", mono),):
        img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGBA").resize((OUT, OUT), Image.LANCZOS)
        img.save(os.path.join(HERE, "assets", name), optimize=True); print("wrote", name)


if __name__ == "__main__":
    main()
