"""Make sure config.json exists before the app reads it.

The release zip ships config.json next to CopyPasteRelay.exe. If someone runs the .exe on its own, the shipped default
(bundled inside the exe by PyInstaller) is copied next to it, so the app starts instead of crashing with an
unhandled exception. If no default is available either, ensure_config raises FileNotFoundError with a clear message."""
import os
import shutil
import sys


def ensure_config(path, bundle_dir=None):
    """Return True if the default was copied to `path`, False if `path` already exists."""
    if os.path.isfile(path):
        return False
    if bundle_dir is None:
        bundle_dir = getattr(sys, "_MEIPASS", None)
    src = os.path.join(bundle_dir, "config.json") if bundle_dir else None
    if not src or not os.path.isfile(src):
        raise FileNotFoundError(
            f"config.json was not found next to the app ({path}), and no built-in default is available. "
            "Extract the full release zip (CopyPasteRelay-<version>.zip) into one folder and run CopyPasteRelay.exe from there.")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    shutil.copyfile(src, path)
    return True
