# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for CopyPasteRelay (GUI, onefile, windowed). Build:
    .venv\\Scripts\\pyinstaller --noconfirm --clean CopyPasteRelay.spec
Output: dist\\CopyPasteRelay.exe. config.json / refs\\ / logs\\ are read from the project folder at runtime;
profiles\\ is read from the project folder too; the logo (relay_logo.jpg) and its icon/header files are bundled inside the exe."""
import os
import winrt
from PyInstaller.utils.hooks import collect_all

# Paths are resolved from this file / the installed packages, so the build works from any checkout (and in CI).
ROOT = os.path.abspath(SPECPATH)
WINRT_HOOKS = [os.path.join(p, "__pyinstaller") for p in winrt.__path__]

datas = [("assets\\relay_icon.ico", "assets"), ("assets\\relay_logo_header.png", "assets"), ("assets\\relay_logo.jpg", "assets"),
         ("assets\\tokens.json", "assets"), ("assets\\logo_light.png", "assets"), ("assets\\logo_dark.png", "assets"),
         ("assets\\logo_mono.png", "assets")]
binaries, hiddenimports = [], [
    "detect", "uia", "profiles", "relay", "gui", "theme", "hud", "dialogs", "hotkeys", "guards", "messages", "version",
    "win32gui", "win32con", "win32process", "win32ui", "win32clipboard",
    "win32api", "pywintypes", "pythoncom", "win32timezone",
    "comtypes", "pywinauto", "cv2", "numpy", "PIL",
    "winrt", "winrt.windows.media.ocr", "winrt.windows.graphics.imaging",
    "winrt.windows.storage.streams", "winrt.windows.globalization",
    "winrt.windows.foundation", "winrt.windows.foundation.collections",
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
]
for pkg in ("winrt", "pywinauto", "comtypes", "cv2"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h

a = Analysis(
    ["relay.py"],
    pathex=[ROOT],
    binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    hookspath=WINRT_HOOKS,
    hooksconfig={}, runtime_hooks=[],
    excludes=["tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
              "PySide6.QtSvg", "PySide6.QtOpenGL", "PySide6.QtDBus", "PySide6.QtTest", "PySide6.QtSql",
              "PySide6.QtPrintSupport", "PySide6.QtXml", "PySide6.QtConcurrent"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="CopyPasteRelay", debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False,
    icon="assets\\relay_icon.ico",
)
