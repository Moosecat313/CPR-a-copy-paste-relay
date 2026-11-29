"""Dev aid: draw every themed logo variant side by side on its own surface (the real rendering CPR uses).

    python tools/logo_sheet.py out.png"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication
import theme


def main(out):
    app = QApplication.instance() or QApplication(sys.argv[:1]); theme.apply_theme(app, "system")
    tk = theme.tokens(); hcp = tk["color"].get("highContrastPreview", {})
    tiles = [("Light", "light", False, tk["color"]["light"]["base"], tk["color"]["light"]["text"], None),
             ("Dark", "dark", False, tk["color"]["dark"]["base"], tk["color"]["dark"]["text"], None),
             ("Run bar (Light and Dark)", "dark", True, tk["runBar"]["bg"], tk["runBar"]["text"], None),
             ("High contrast (dark)", "hc", False, hcp.get("Window", "#000000"), hcp.get("WindowText", "#FFFFFF"), hcp.get("WindowText", "#FFFFFF")),
             ("High contrast (light)", "hc", False, "#FFFFFF", "#000000", "#000000")]
    W, H, L = 300, 340, 200
    img = QImage(W * len(tiles), H, QImage.Format_ARGB32); img.fill(QColor("#808080"))
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    for i, (name, mode, brand, bg, fg, tint) in enumerate(tiles):
        x = i * W; p.fillRect(x, 0, W, H, QColor(bg))
        p.drawPixmap(x + (W - L) // 2, 30, theme.logo_pixmap(L, mode, brand, color=tint))
        for j, n in enumerate((48, 32, 16)):
            p.drawPixmap(x + 70 + j * 60 + (48 - n) // 2, 245 + (48 - n) // 2, theme.logo_pixmap(n, mode, brand, color=tint))
        f = theme.type_font("body"); p.setFont(f); p.setPen(QColor(fg))
        p.drawText(QRectF(x, H - 40, W, 30), Qt.AlignCenter, name)
    p.end(); img.save(out); print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "hs_logo_variants.png")
