"""Fail if a Markdown file links to a local file that doesn't exist (exact, case-sensitive match).

Run:  python tests/check_links.py"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINK = re.compile(r"\]\(([^)\s#]+)(#[^)]*)?\)")


def exists_exact(path):
    """os.path.exists, but case-sensitive on every part (Windows and macOS file systems are not)."""
    parts = os.path.relpath(path, ROOT).split(os.sep)
    cur = ROOT
    for p in parts:
        if p in ("", "."):
            continue
        if p == "..":
            cur = os.path.dirname(cur); continue
        if not os.path.isdir(cur) or p not in os.listdir(cur):
            return False
        cur = os.path.join(cur, p)
    return True


bad = []
for dirpath, dirs, files in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in (".git", ".venv", "venv", "build", "dist", "node_modules")]
    for f in files:
        if not f.endswith(".md"):
            continue
        src = os.path.join(dirpath, f)
        for m in LINK.finditer(open(src, encoding="utf-8").read()):
            target = m.group(1)
            if re.match(r"^[a-z]+:", target) or target.startswith("mailto:"):
                continue
            full = os.path.normpath(os.path.join(dirpath, target))
            if not exists_exact(full):
                bad.append(f"{os.path.relpath(src, ROOT)} -> {target}")
for b in bad:
    print("BROKEN LINK", b)
print("links OK" if not bad else f"{len(bad)} broken link(s)")
sys.exit(1 if bad else 0)
