"""Draw every size in assets/relay_icon.ico in colour, greyscale and 1-bit monochrome, at actual size and enlarged.

    python tools/icon_sheet.py [out.png]       (developer tool: needs Pillow)
"""
import os, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICO = os.path.join(HERE, "assets", "relay_icon.ico")


def frames():
    ico = Image.open(ICO); out = {}
    for size in sorted(ico.info["sizes"]):
        ico.size = size; out[size[0]] = ico.copy().convert("RGBA")
    return out


def on(bg, im):
    o = Image.new("RGBA", im.size, bg); o.alpha_composite(im); return o


def variants(im):
    """colour on a light and a dark taskbar, greyscale (Rec. 601 luma), 1-bit (threshold at 50 %)."""
    light, dark = on((243, 243, 243, 255), im), on((32, 32, 32, 255), im)
    grey = light.convert("L").convert("RGBA")
    mono = light.convert("L").point(lambda v: 255 if v >= 128 else 0).convert("1").convert("RGBA")
    return [("colour, light", light), ("colour, dark", dark), ("greyscale", grey), ("1-bit", mono)]


def main(out):
    fr = frames(); sizes = [n for n in fr if n <= 64]
    try: font = ImageFont.truetype("DejaVuSans.ttf", 13); big = ImageFont.truetype("DejaVuSans-Bold.ttf", 16)
    except OSError: font = big = ImageFont.load_default()
    zoom = {16: 8, 20: 8, 24: 8, 32: 6, 40: 4, 48: 4, 64: 3}
    col, left, rowh = 216, 130, 300
    W = left + col * len(sizes) + 290; H = 60 + rowh * 4
    sheet = Image.new("RGBA", (W, H), (255, 255, 255, 255)); d = ImageDraw.Draw(sheet)
    d.text((16, 16), "CPR 0.7 icons (assets/relay_icon.ico): each size at actual size and enlarged, in colour, greyscale and 1-bit",
           fill="black", font=big)
    for r in range(4):
        y = 60 + r * rowh
        d.line((16, y - 8, W - 16, y - 8), fill=(160, 160, 160, 255))
        for c, n in enumerate(sizes):
            name, im = variants(fr[n])[r]; z = zoom.get(n, 2); x = left + c * col
            if c == 0: d.text((16, y + 40), name, fill="black", font=big)
            d.text((x, y), f"{n} px  (x1 and x{z})", fill="black", font=font)
            sheet.alpha_composite(im, (x, y + 22))
            sheet.alpha_composite(im.resize((n * z, n * z), Image.NEAREST), (x, y + 22 + n + 8))
        name, im = variants(fr[256])[r]; x = left + len(sizes) * col
        d.text((x, y), "256 px (x1)", fill="black", font=font)
        sheet.alpha_composite(im, (x, y + 22))
    sheet.convert("RGB").save(out)
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "lw_icons.png")
