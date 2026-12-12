import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import spotocr, turns, settle, tempfile

ok = True


def check(label, cond):
    global ok
    if not cond:
        ok = False
    print("PASS " + label if cond else "FAIL " + label)


class Img:
    def __init__(self, w, h, buf):
        self.w, self.h, self.buf = w, h, buf

    def crop(self, x0, y0, x1, y1):
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w, x1)
        y1 = min(self.h, y1)
        if x0 >= x1 or y0 >= y1:
            return Img(0, 0, b"")
        cw = x1 - x0
        ch = y1 - y0
        buf = bytearray()
        for y in range(y0, y1):
            for x in range(x0, x1):
                off = (y * self.w + x) * 4
                buf.extend(self.buf[off:off + 4])
        return Img(cw, ch, bytes(buf))


def canvas(w, h, rows):
    buf = bytearray(w * h * 4)
    for i in range(w * h):
        buf[i * 4] = 255
        buf[i * 4 + 1] = 255
        buf[i * 4 + 2] = 255
        buf[i * 4 + 3] = 255
    for y0, y1 in rows:
        for y in range(y0, y1):
            for x in range(5, w - 5):
                off = (y * w + x) * 4
                buf[off] = 0
                buf[off + 1] = 0
                buf[off + 2] = 0
                buf[off + 3] = 255
    return Img(w, h, bytes(buf))


class FakeOcr:
    def __init__(self):
        self.seen = []

    def __call__(self, img):
        self.seen.append(img.h)
        return [("line", 0, img.h)]


# Test 1: bands returns 2 bands with correct ranges
img = canvas(100, 60, [(5, 10), (30, 36)])
bands = spotocr.bands(img)
check("1a: bands count", len(bands) == 2)
check("1b: first band start", bands[0][0] <= 5)
check("1c: first band end", bands[0][1] >= 10)
check("1d: second band start", bands[1][0] <= 30)
check("1e: second band end", bands[1][1] >= 36)

# Test 2: all-white image and empty image
img_white = canvas(100, 60, [])
check("2a: white image bands", spotocr.bands(img_white) == [])
check("2b: empty signature", spotocr.region_signature(Img(0, 0, b"")) == "empty")

# Test 3: row_is_blank
img = canvas(100, 60, [(5, 10)])
check("3a: blank row", spotocr.row_is_blank(img, 0) is True)
check("3b: painted row", spotocr.row_is_blank(img, 7) is False)

# Test 4: SpotReader with FakeOcr
fake = FakeOcr()
reader = spotocr.SpotReader(fake)
img = canvas(100, 60, [(5, 10), (30, 36)])
reader.read(img)
check("4a: first read calls", len(fake.seen) == 1)
reader.read(img)
check("4b: second read no calls", len(fake.seen) == 1)
check("4c: stats reused", reader.stats["reused"] == 2)
img3 = canvas(100, 60, [(5, 10), (30, 36), (50, 57)])  # a new band (a band identical to a cached one is reused)
reader.read(img3)
check("4d: third read one call", len(fake.seen) == 2)
check("4e: crop height", fake.seen[1] < 20)

# Test 5: region_signature
img1 = canvas(100, 60, [(5, 10), (30, 36)])
img2 = canvas(100, 60, [(5, 10), (30, 36)])
img3 = canvas(100, 60, [(5, 10), (30, 36), (50, 57)])  # a new band (a band identical to a cached one is reused)
check("5a: sig differs", spotocr.region_signature(img1) != spotocr.region_signature(img3))
check("5b: sig equal", spotocr.region_signature(img1) == spotocr.region_signature(img2))

# Test 6: TurnGate begin/end
t = [0.0]
clock = lambda: t[0]
g = turns.TurnGate(1.5, clock)
g.begin("a", "b")
try:
    g.begin("a", "b")
    check("6a: double begin", False)
except turns.TurnError:
    check("6a: double begin", True)
g.end()
g.sent("b", "d1", sig=None)
try:
    g.begin("a", "b")
    check("6b: begin after sent", False)
except turns.TurnError:
    check("6b: begin after sent", True)
try:
    g.begin("b", "a")
    check("6c: begin b", True)
except turns.TurnError:
    check("6c: begin b", False)

# Test 7: cooling
t = [0.0]
clock = lambda: t[0]
g = turns.TurnGate(1.5, clock)
g.begin("a", "b")
g.end()
g.sent("b", "d1", sig=None)
check("7a: cooling right after", g.cooling("b") == 1.5)
t[0] = 2.0
check("7b: cooling after time", g.cooling("b") == 0.0)
t[0] = 0.5
check("7c: reply_seen during cooling", g.reply_seen("b", "busy", "s") is False)
t[0] = 2.0
check("7d: reply_seen after cooling", g.reply_seen("b", "busy", "s") is True)

# Test 8: echo
t = [0.0]
clock = lambda: t[0]
g = turns.TurnGate(1.5, clock)
g.sent("b", "d1")
t[0] = 2.0  # cooled down
g.rebase("b", "sig0")
check("8a: echo own digest", g.reply_seen("b", "done", "sig1", digest="d1") is False)
check("8b: echo other digest", g.reply_seen("b", "done", "sig1", digest="d2") is True)
check("8c: echo sig0", g.reply_seen("b", "done", "sig0") is False)

# Test 9: release
t = [0.0]
clock = lambda: t[0]
g = turns.TurnGate(1.5, clock)
g.begin("a", "b")
g.end()
g.sent("b", "d1", sig=None)
g.release("b")
try:
    g.begin("a", "b")
    check("9: release", True)
except turns.TurnError:
    check("9: release", False)

# Test 10: GapWatch
t = [0.0]
clock = lambda: t[0]
gw = settle.GapWatch(clock)
check("10a: feed x t=0", gw.feed("x") is None)
t[0] = 1.0
check("10b: feed x t=1", gw.feed("x") is None)
t[0] = 2.0
check("10c: feed y t=2", gw.feed("y") is None)
t[0] = 5.0
check("10d: feed z t=5", gw.feed("z") == 3.0)
check("10e: max_gap", gw.max_gap == 3.0)

# Test 11: SettleTuner
with tempfile.TemporaryDirectory() as tmpdir:
    path = os.path.join(tmpdir, "settle.json")
    st = settle.SettleTuner(path, floor=1.0, ceiling=10.0)
    check("11a: initial value", st.value("k") == 1.0)
    st.observe("k", 2.0)
    check("11b: after observe", st.value("k") == 2.75)
    check("11c: observe too long", st.observe("k", 100) is False)
    st.observe("k", 0.2)
    check("11d: max stays", st.value("k") == 2.75)
    st.observe("k", 29.0)
    check("11e: ceiling", st.value("k") == 10.0)
    st.save()
    st2 = settle.SettleTuner(path, floor=1.0, ceiling=10.0)
    check("11f: load saved", st2.value("k") == 10.0)

# Test 12: auto=False and floor
t = [0.0]
clock = lambda: t[0]
st = settle.SettleTuner(None, floor=1.0, ceiling=10.0, auto=False)
check("12a: auto=False initial", st.value("k") == 1.0)
check("12b: auto=False observe", st.observe("k", 5.0) is False)
check("12c: auto=False value", st.value("k") == 1.0)
st = settle.SettleTuner(None, floor=1.0, ceiling=10.0)
st.observe("k", 0.1)
check("12d: floor never undercut", st.value("k") == 1.0)

# Test 13: damaged file
with tempfile.TemporaryDirectory() as tmpdir:
    path = os.path.join(tmpdir, "settle.json")
    with open(path, "w") as f:
        f.write("{not json")
    st = settle.SettleTuner(path, floor=1.0, ceiling=10.0)
    check("13: damaged file", st.value("k") == 1.0)

# Test 14: a panel with side margins of another colour still splits into bands (empty rows match the most common row)
def margined(w, h, rows):
    im = canvas(w, h, rows); b = bytearray(im.buf)
    for y in range(h):
        for x in list(range(0, 4)) + list(range(w - 4, w)):
            o = (y * w + x) * 4; b[o:o + 3] = bytes((200, 200, 200))
    return Img(w, h, bytes(b))
mg = margined(100, 80, [(10, 16), (40, 46)])
check("14a: margins do not merge the bands", len(spotocr.bands(mg)) == 2)
check("14b: empty margined rows are blank", spotocr.blank_rows(mg)[0] is True and spotocr.blank_rows(mg)[12] is False)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
