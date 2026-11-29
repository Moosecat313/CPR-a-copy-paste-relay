"""Text checks that need no windows: what a relayed message may contain, and a short preview of it.

`sensitive_findings` flags text that looks like a secret (private key, password or token assignment, card number,
signed web token, cloud access key id). CPR stops before sending such text unless you allow it once."""
import re

PATTERNS = [
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a password or token", re.compile(r"(?i)\b(pass(word|wd)?|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret)\b\s*[:=]\s*['\"]?[^\s'\"]{6,}")),
    ("a signed web token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("a cloud access key id", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
]
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def _luhn(digits):
    s, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        s += d; alt = not alt
    return s % 10 == 0


def sensitive_findings(text):
    """List of plain-language kinds of secret found in text (empty list = nothing found)."""
    out = [label for label, rx in PATTERNS if rx.search(text or "")]
    for m in CARD.finditer(text or ""):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn(digits) and len(set(digits)) > 1:
            out.append("a payment card number"); break
    return out


def preview(text, n=300):
    """One-paragraph preview: whitespace collapsed, line breaks shown as \u23ce, cut at n characters."""
    t = re.sub(r"[ \t]+", " ", (text or "").strip()).replace("\r\n", "\n").replace("\n", " \u23ce ")
    return t[:n] + ("\u2026" if len(t) > n else "")


def is_wildcard(pattern):
    """True when a title pattern would match any window title (e.g. '', '.*', '^', '.?')."""
    try:
        rx = re.compile(pattern or "")
    except re.error:
        return False
    probes = ["", "x", "Some Window Title 123", "\u03a9 \u2014 zz"]
    return all(rx.search(p) for p in probes)
