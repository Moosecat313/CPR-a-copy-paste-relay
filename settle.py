"""Learn the settle wait (seconds CPR re-checks a finished-looking reply before taking it) per window, from the pauses
seen inside streaming replies. Never below the configured floor (waits.settle_s), never above waits.settle_max_s."""
import json
import os
import time


class GapWatch:
    """Pauses between text changes during one wait. The time before the first change is never counted: that is the
    wait for the reply to start, not a pause inside it."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.sig = None
        self.last_change = None
        self.max_gap = 0.0

    def feed(self, sig):
        """Feed a text signature; returns the gap since the previous change, or None."""
        if self.sig is None:
            self.sig = sig
            return None
        if sig == self.sig:
            return None
        now, gap = self.clock(), None
        if self.last_change is not None:
            gap = now - self.last_change
            self.max_gap = max(self.max_gap, gap)
        self.last_change, self.sig = now, sig
        return gap


class SettleTuner:
    """Observed pauses per window (profile:role:exe) and the settle wait learned from them."""

    def __init__(self, path, floor=1.0, ceiling=10.0, auto=True, keep=20, margin=1.25, extra=0.25, max_gap=30.0):
        self.path, self.floor, self.ceiling, self.auto = path, floor, ceiling, auto
        self.keep, self.margin, self.extra, self.max_gap = keep, margin, extra, max_gap
        self.data = _load(path) if path else {}

    @staticmethod
    def key(profile_id, role, exe):
        return f"{profile_id}:{role}:{os.path.basename(exe or '').lower()}"

    def observe(self, key, gap):
        """Record a pause; True if stored. Ignored when pinned (auto off), or the gap is not a plausible pause."""
        if not self.auto or gap is None or gap <= 0 or gap > self.max_gap:
            return False
        bucket = self.data.setdefault(key, [])
        bucket.append(round(gap, 3))
        del bucket[:-self.keep]
        return True

    def value(self, key):
        """The settle wait for key: the floor when pinned or nothing was seen yet, else the longest pause seen with a margin."""
        if not self.auto:
            return float(self.floor)
        gaps = self.data.get(key) or []
        if not gaps:
            return float(self.floor)
        v = max(gaps) * self.margin + self.extra
        return round(min(max(v, self.floor), max(self.ceiling, self.floor)), 2)

    def save(self):
        """Write via a temporary file and a rename; a write error never stops a run."""
        if not self.path:
            return
        tmp = self.path + ".tmp"
        try:
            folder = os.path.dirname(self.path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass


def _load(path):
    """{} for a missing, cut-off or unexpected file; keeps only lists of numbers."""
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        if isinstance(v, list):
            nums = [x for x in v if isinstance(x, (int, float)) and not isinstance(x, bool)]
            if nums:
                out[k] = nums
    return out
