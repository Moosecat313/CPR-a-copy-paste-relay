# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for CopyPasteRelay (GUI, onefile, windowed). Build:
    .venv\\Scripts\\pyinstaller --noconfirm --clean CopyPasteRelay.spec
Output: dist\\CopyPasteRelay.exe. config.json / refs\\ / profiles\\ / logs\\ / docs\\ are read from the project folder at
runtime; the mono logo and the design tokens are bundled inside the exe.
0.7: the UI is tkinter (ships with Python) and detection is pure Python + ctypes, so Qt, OpenCV, NumPy and Pillow are
excluded. 0.8.1: UI Automation goes through comtypes and the rest through ctypes, so pywin32 (and its MFC runtime) and
pywinauto are gone; unused standard-library parts and Tcl/Tk data are left out (see below).
0.9.1: the optional bundled OCR engine (tesserocr, Apache 2.0 engine + MIT binding) and its English language file are
bundled; it runs fully offline and is used only when config.json sets ocr.engine to "bundled" (or "auto" without the
Windows OCR). Its DLLs go to tesserocr.libs\ inside the bundle, where the package looks for them.
UPX is off: packed exes are flagged by some antivirus products more often."""
import glob
import os
import winrt
import tesserocr
import comtypes.client
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(SPECPATH)
comtypes.client.GetModule("UIAutomationCore.dll")   # generate the UI Automation wrapper now so it is bundled
WINRT_HOOKS = [os.path.join(p, "__pyinstaller") for p in winrt.__path__]

datas = [("config.json", "."), ("assets\\tokens.json", "assets"), ("assets\\logo_mono.png", "assets"), ("assets\\relay_icon.ico", "assets"),
         ("assets\\logo_small_*.png", "assets"), ("assets\\icon_*.png", "assets"),
         ("ocrdata\\eng.traineddata", "ocrdata"), ("ocrdata\\LICENSE", "ocrdata")]
OCR_LIBS = os.path.join(os.path.dirname(os.path.dirname(tesserocr.__file__)), "tesserocr.libs")
binaries, hiddenimports = [], [
    "detect", "uia", "profiles", "relay", "gui", "theme", "hud", "dialogs", "picker", "pngio", "hotkeys", "guards", "messages", "version",
    "ocrengine", "spotocr", "turns", "settle", "tesserocr",
    "tkinter", "tkinter.ttk", "tkinter.font", "tkinter.filedialog",
    "comtypes", "comtypes.client", "comtypes.gen.UIAutomationClient",
    "winrt", "winrt.windows.media.ocr", "winrt.windows.graphics.imaging",
    "winrt.windows.storage.streams",
    "winrt.windows.foundation", "winrt.windows.foundation.collections",
]
for pkg in ("winrt", "comtypes"):
    d, b, h = collect_all(pkg, filter_submodules=lambda m: ".test" not in m)
    datas += d; binaries += b; hiddenimports += h
binaries += [(f, "tesserocr.libs") for f in glob.glob(os.path.join(OCR_LIBS, "*.dll"))]

a = Analysis(
    ["relay.py"],
    pathex=[ROOT],
    binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    hookspath=WINRT_HOOKS,
    hooksconfig={}, runtime_hooks=[],
    excludes=["PySide6", "shiboken6", "PyQt5", "PyQt6", "cv2", "numpy", "PIL", "matplotlib", "scipy", "pandas",
              "IPython", "jupyter", "pytest", "comtypes.test", "lib2to3", "pydoc_data", "tkinter.test", "idlelib", "turtledemo", "turtle",
              # 0.8.1: standard-library parts CPR never loads (no network, no archives, no mail). ssl/_hashlib/lzma/bz2 are
              # optional imports with fallbacks (asyncio, hashlib, zipfile), so OpenSSL (libcrypto/libssl) drops out too
              "ssl", "_ssl", "_hashlib", "email", "http", "urllib.request", "urllib.error", "urllib.response", "urllib.robotparser",
              "xmlrpc", "ftplib", "netrc", "mimetypes", "lzma", "_lzma", "bz2", "_bz2", "tarfile", "statistics",
              "_pydatetime", "pydoc", "doctest", "unittest", "getpass", "csv", "sqlite3", "unicodedata", "importlib.metadata",
              "calendar", "xml", "pyexpat", "_elementtree", "multiprocessing", "difflib",
              # pywin32 / pywinauto are no longer used (in case they are installed in the build environment)
              "pywinauto", "win32com", "win32api", "win32con", "win32gui", "win32ui", "win32clipboard", "win32process",
              "win32timezone", "pywintypes", "pythoncom", "pythonwin", "win32", "win32comext", "six",
              # 0.8.1: OCR needs only Media.Ocr, Graphics.Imaging, Storage.Streams and Foundation(.Collections)
              "winrt.windows.globalization",
              # 0.8.1: modules nothing in CPR loads (mail, tracing, COM servers and shell links)
              "smtplib", "tracemalloc", "py_compile", "getopt", "quopri", "comtypes.server", "comtypes.shelllink",
              "comtypes.persist", "comtypes.viewobject"],
    noarchive=False,
)
# 0.8.1: Tcl/Tk data the UI never uses: time-zone tables and clock messages (CPR never calls Tcl's clock), Tk demo images,
# Tcl's test/http/platform packages, and the multi-byte encodings that are never a Windows system code page (the cp*
# tables, cp932/936/949/950 included, and all single-byte ones stay). msgcat, ttk, Tk's scripts and messages stay.
TCL_DROP_DIRS = ("_tcl_data/tzdata/", "_tcl_data/msgs/", "_tcl_data/http1.0/", "_tcl_data/opt0.4/", "_tk_data/images/",
                 "tcl8/8.4/", "tcl8/8.6/http")
TCL_DROP_ENC = {"big5", "cns11643", "euc-cn", "euc-jp", "euc-kr", "gb12345", "gb1988", "gb2312", "gb2312-raw", "iso2022",
                "iso2022-jp", "iso2022-kr", "jis0201", "jis0208", "jis0212", "ksc5601", "macJapan", "shiftjis"}


def _keep_data(dest):
    d = dest.replace("\\", "/")
    if d.startswith(TCL_DROP_DIRS) or d.startswith("tcl8/8.5/tcltest"):
        return False
    if d.startswith("_tcl_data/encoding/") and d.rsplit("/", 1)[-1][:-4] in TCL_DROP_ENC:
        return False
    return True


def _keep_extra(dest):
    """Type stubs, package metadata and comtypes' own test files are never read at run time."""
    d = dest.replace("\\", "/")
    return not (d.endswith(".pyi") or ".dist-info/" in d or d.startswith("comtypes/test/"))


def _keep_bin(dest):
    """Windows 10/11 (CPR's stated requirement) ship the Universal C Runtime, so its redistributable copies are left out."""
    d = dest.replace("\\", "/").lower()
    return not (d == "ucrtbase.dll" or (d.startswith("api-ms-win-") and d.endswith(".dll")))


a.datas = [e for e in a.datas if _keep_data(e[0]) and _keep_extra(e[0])]
a.binaries = [e for e in a.binaries if _keep_bin(e[0])]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="CopyPasteRelay", debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False,
    icon="assets\\relay_icon.ico",
)
