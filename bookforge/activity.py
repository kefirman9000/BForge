"""Kids' activity pages: dot-to-dot, tracing, spot the difference, counting.
Pictures come from icons.py (BookForge's own drawings)."""
import math
import random

from reportlab.pdfbase.pdfmetrics import stringWidth

from . import art, fonts, icons
from .art import Drawing

ACTIVITIES = {"dots": "Dot-to-dot", "trace_letters": "Tracing letters A-Z", "trace_numbers": "Tracing numbers 0-10",
              "spot": "Spot the difference", "count": "Counting", "maze": "Mazes", "color": "Coloring pages"}

DOT_COUNTS = {"beginner": 12, "easy": 18, "medium": 30, "hard": 45, "expert": 60}
SPOT_COUNTS = {"beginner": 3, "easy": 5, "medium": 7, "hard": 9, "expert": 10}
COUNT_MAX = {"beginner": 5, "easy": 8, "medium": 10, "hard": 12, "expert": 15}

# icons whose outline makes a good dot-to-dot shape
DOT_ICONS = ["star", "heart", "fish", "house", "tree", "rocket", "balloon", "apple", "moon", "cloud", "pine",
             "shell", "icecream", "cupcake", "car", "gift", "butterfly", "starfish", "sun"]

LETTER_WORDS = {
    "A": ("apple", "Apple"), "B": ("balloon", "Balloon"), "C": ("cat", "Cat"), "D": ("dog", "Dog"),
    "E": (None, "Egg"), "F": ("fish", "Fish"), "G": ("gift", "Gift"), "H": ("house", "House"),
    "I": ("icecream", "Ice cream"), "J": (None, "Jam"), "K": (None, "Kite"), "L": (None, "Lemon"),
    "M": ("moon", "Moon"), "N": (None, "Nest"), "O": (None, "Owl"), "P": ("planet", "Planet"),
    "Q": (None, "Queen"), "R": ("rocket", "Rocket"), "S": ("star", "Star"), "T": ("tree", "Tree"),
    "U": (None, "Umbrella"), "V": (None, "Van"), "W": (None, "Whale"), "X": (None, "Fox"),
    "Y": (None, "Yo-yo"), "Z": (None, "Zebra"),
}
NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
COUNT_ICONS = ["star", "heart", "apple", "fish", "balloon", "sun", "flower", "car", "gift", "cupcake", "moon",
               "shell", "butterfly", "tree", "icecream"]


def _title(c, x, y_top, w, text, size=24):
    f = fonts.bold(fonts.KIDS)
    s = fonts.fit_size(text, f, w, size)
    c.setFont(f, s)
    c.drawCentredString(x + w / 2, y_top - s, text)
    return y_top - s - 10


# =====================================================================
# Dot-to-dot
# =====================================================================
def _resample(pts, n):
    pts = list(pts) + [pts[0]]
    seg = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum(seg)
    out, acc, i = [], 0.0, 0
    for k in range(n):
        target = total * k / n
        while i < len(seg) - 1 and acc + seg[i] < target:
            acc += seg[i]
            i += 1
        t = (target - acc) / seg[i] if seg[i] else 0
        p, q = pts[i], pts[i + 1]
        out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def dot_puzzle(name, size, n):
    """(dots, other_lines_drawing) for an icon drawn in a size x size box."""
    d = Drawing(size, size)
    icons.draw_icon(d, name, size / 2, size / 2, size * 0.95)
    lines = [(i, it) for i, it in enumerate(d.items) if it[0] == "line"]

    def length(pts):
        return sum(math.dist(pts[k], pts[k + 1]) for k in range(len(pts) - 1))
    best = max(lines, key=lambda it: length(it[1][1][0]) if it[1][1][1] else 0)
    idx = best[0]
    dots = _resample(best[1][1][0], n)
    # start at the top-most point, go clockwise
    start = max(range(n), key=lambda k: dots[k][1] - abs(dots[k][0] - size / 2) * 0.2)
    dots = dots[start:] + dots[:start]
    if art.poly_area(dots) > 0:
        dots = [dots[0]] + dots[1:][::-1]
    rest = Drawing(size, size)
    rest.items = [it for i, it in enumerate(d.items) if i != idx]
    return dots, rest


def draw_dots_page(c, box, name, n, label, answers=False, small=False):
    x0, y0, w, h = box
    top = y0 + h
    if not small:
        top = _title(c, x0, top, w, label)
        c.setFont(fonts.regular(fonts.KIDS), 13)
        c.drawCentredString(x0 + w / 2, top - 6, "Connect the dots from 1 to %d, then color the picture!" % n)
        top -= 26
    else:
        c.setFont(fonts.bold(fonts.SANS), 10)
        c.drawCentredString(x0 + w / 2, top - 10, label)
        top -= 16
    size = min(w, top - y0) * 0.94
    ox, oy = x0 + (w - size) / 2, y0 + (top - y0 - size) / 2
    dots, rest = dot_puzzle(name, size, n)
    lw = max(1.0, size / 300)
    rest.draw_pdf(c, ox, oy, 1, lw * 1.2)
    if answers:
        c.setLineWidth(lw * 1.2)
        p = c.beginPath()
        p.moveTo(ox + dots[0][0], oy + dots[0][1])
        for (x, y) in dots[1:] + dots[:1]:
            p.lineTo(ox + x, oy + y)
        c.drawPath(p, stroke=1, fill=0)
        return
    fs = max(7, min(22, size / (n ** 0.5) / 3.6))
    c.setFont(fonts.regular(fonts.SANS), fs)
    cx, cy = ox + size / 2, oy + size / 2
    for k, (x, y) in enumerate(dots):
        px, py = ox + x, oy + y
        c.circle(px, py, max(1.6, fs * 0.22), stroke=0, fill=1)
        # number pushed outward from the centre
        ang = math.atan2(py - cy, px - cx)
        tx, ty = px + math.cos(ang) * fs * 0.9, py + math.sin(ang) * fs * 0.9 - fs * 0.35
        c.drawCentredString(tx, ty, str(k + 1))
    # mark the start
    c.setFont(fonts.bold(fonts.SANS), fs)


# =====================================================================
# Tracing
# =====================================================================
def _dashed_text(c, x, y, text, font, size, dash=(4, 3), lw=1.4, align="center"):
    t = c.beginText()
    t.setFont(font, size)
    w = stringWidth(text, font, size)
    t.setTextOrigin(x - (w / 2 if align == "center" else 0), y)
    t.setTextRenderMode(1)
    c.saveState()
    c.setDash(*dash)
    c.setLineWidth(lw)
    c.setStrokeColorRGB(0.35, 0.35, 0.35)
    t.textOut(text)
    c.drawText(t)
    c.restoreState()


def _guide_rows(c, x0, x1, y_base, h):
    """Handwriting guide: top line, dashed midline, baseline."""
    c.saveState()
    c.setStrokeColorRGB(0.55, 0.55, 0.55)
    c.setLineWidth(0.8)
    c.line(x0, y_base + h, x1, y_base + h)
    c.line(x0, y_base, x1, y_base)
    c.setDash(3, 3)
    c.line(x0, y_base + h / 2, x1, y_base + h / 2)
    c.restoreState()


def draw_trace_page(c, box, glyph, word=None, icon=None, lower=None):
    x0, y0, w, h = box
    f = fonts.bold(fonts.KIDS)
    top = y0 + h
    big = min(w * 0.42, h * 0.32)
    text = glyph + (lower or "")
    avail = w * (0.52 if icon or word else 0.95)
    size = min(big, avail / max(1e-6, stringWidth(text, f, 1.0)))
    cx = x0 + (w * 0.28 if icon or word else w / 2)
    cx = max(cx, x0 + stringWidth(text, f, size) / 2 + 4)
    _dashed_text(c, cx, top - big * 0.95, text, f, size, (6, 4), 2.0)
    if icon:
        d = Drawing(w, h)
        icons.draw_icon(d, icon, w * 0.78, (top - big * 0.55) - y0, big * 0.9)
        d.draw_pdf(c, x0, y0, 1, 2.0)
    if word:
        c.setFont(fonts.bold(fonts.KIDS), 20)
        c.drawCentredString(x0 + w * 0.78 if icon else x0 + w / 2, top - big * 1.15 - 4, word)
    # practice rows
    row_h = min(60, (top - big * 1.3 - y0) / 4.6)
    y = top - big * 1.3 - row_h * 1.25
    seq = [glyph] if not lower else [glyph, lower]
    rows = 0
    while y > y0 + 4 and rows < 6:
        _guide_rows(c, x0, x0 + w, y, row_h)
        g = seq[rows % len(seq)]
        gw = stringWidth(g, f, row_h * 1.35) + row_h * 0.6
        k = 0
        while x0 + 6 + (k + 1) * gw < x0 + w:
            _dashed_text(c, x0 + 6 + k * gw, y + 1, g, f, row_h * 1.35, (3, 2.5), 1.1, align="left")
            k += 1
        y -= row_h * 1.55
        rows += 1


# =====================================================================
# Spot the difference
# =====================================================================
def scene(w, h, rng, names, n_items):
    from .coloring import pack_circles
    pts = pack_circles(w, h, rng, min(w, h) * 0.2, min(w, h) * 0.09, tries=1500, margin=6)
    rng.shuffle(pts)
    return [[rng.choice(names), x, y, r * 1.8] for x, y, r in pts[:n_items]]


def make_differences(items, rng, k, w, h, names):
    """Returns (changed_items, list of difference centres)."""
    new = [list(it) for it in items]
    diffs = []
    idxs = list(range(len(new)))
    rng.shuffle(idxs)
    removed = set()
    for j in idxs[:k]:
        kind = rng.choice(["remove", "swap", "shrink"])
        it = new[j]
        if kind == "remove":
            removed.add(j)
        elif kind == "swap":
            it[0] = rng.choice([nm for nm in names if nm != it[0]] or names)
        else:
            it[3] *= 0.62
        diffs.append((it[1], it[2], it[3] * 0.6))
    return [it for j, it in enumerate(new) if j not in removed], diffs


def _draw_scene(c, items, ox, oy, lw):
    d = Drawing(1, 1)
    for nm, x, y, s in items:
        icons.draw_icon(d, nm, x, y, s)
    d.draw_pdf(c, ox, oy, 1, lw)


def draw_spot_page(c, box, title, items_a, items_b, diffs, sw, sh, k, answers=False, small=False):
    x0, y0, w, h = box
    top = y0 + h
    if not small:
        top = _title(c, x0, top, w, title)
        c.setFont(fonts.regular(fonts.KIDS), 13)
        c.drawCentredString(x0 + w / 2, top - 6, f"Can you find {k} differences between the two pictures?")
        top -= 24
    else:
        c.setFont(fonts.bold(fonts.SANS), 10)
        c.drawCentredString(x0 + w / 2, top - 10, title)
        top -= 16
    gap = 14
    bottom = y0 + (22 if not small else 0)
    ph = (top - bottom - gap) / 2
    s = min(w / sw, ph / sh)
    pw, phh = sw * s, sh * s
    px = x0 + (w - pw) / 2
    for i, items in enumerate((items_a, items_b)):
        py = top - (i + 1) * ph - i * gap + (ph - phh) / 2
        c.setLineWidth(1.6)
        c.roundRect(px, py, pw, phh, 10)
        c.saveState()
        c.translate(px, py)
        c.scale(s, s)
        _draw_scene(c, items, 0, 0, 1.6 / s if not small else 1.0 / s)
        if answers and i == 1:
            c.setStrokeColorRGB(0.4, 0.4, 0.4)
            c.setLineWidth(2.5 / s)
            for (dx, dy, r) in diffs:
                c.circle(dx, dy, r * 1.1)
        c.restoreState()
    if not small:
        c.setFont(fonts.regular(fonts.KIDS), 12)
        f = fonts.regular(fonts.KIDS)
        lw_ = stringWidth("Found:", f, 12) + 8 + k * 20
        sx = x0 + (w - lw_) / 2
        c.drawString(sx, y0 + 4, "Found:")
        c.setLineWidth(1)
        for i in range(k):
            c.circle(sx + stringWidth("Found:", f, 12) + 16 + i * 20, y0 + 8, 6)


# =====================================================================
# Counting
# =====================================================================
def counting(rng, level, names_pool=COUNT_ICONS):
    mx = COUNT_MAX.get(level, 8)
    kinds = rng.sample(names_pool, 3 if mx <= 5 else 4)
    counts = {k: rng.randint(1, mx) for k in kinds}
    return counts


def draw_count_page(c, box, title, counts, seed, answers=False, small=False):
    from .coloring import pack_circles
    rng = random.Random(seed)
    x0, y0, w, h = box
    top = y0 + h
    if not small:
        top = _title(c, x0, top, w, title)
        c.setFont(fonts.regular(fonts.KIDS), 13)
        c.drawCentredString(x0 + w / 2, top - 6, "Count each picture and write the number!")
        top -= 24
    else:
        c.setFont(fonts.bold(fonts.SANS), 10)
        c.drawCentredString(x0 + w / 2, top - 10, title)
        top -= 16
    total = sum(counts.values())
    area_h = (top - y0) * (0.66 if not small else 0.62)
    names = [nm for nm, n in counts.items() for _ in range(n)]
    rng.shuffle(names)
    r = math.sqrt(w * area_h / max(1, total) / 4.2)
    spots = pack_circles(w, area_h, rng, r, r * 0.6, tries=4000, margin=4)
    if len(spots) < total:  # fall back to a grid
        cols = int(math.ceil(math.sqrt(total * w / area_h)))
        rows = int(math.ceil(total / cols))
        spots = [((i % cols + 0.5) * w / cols, area_h - (i // cols + 0.5) * area_h / rows,
                  min(w / cols, area_h / rows) * 0.42) for i in range(total)]
    d = Drawing(w, h)
    ay = top - area_h
    c.setLineWidth(1.4)
    c.roundRect(x0, ay, w, area_h, 12)
    for nm, (x, y, rr) in zip(names, spots):
        icons.draw_icon(d, nm, x, y, rr * 1.7)
    d.draw_pdf(c, x0, ay, 1, 1.6 if not small else 0.8)
    # answer rows
    rows = list(counts.items())
    rh = (ay - y0 - 10) / len(rows)
    for i, (nm, n) in enumerate(rows):
        cy = ay - 10 - (i + 0.5) * rh
        dd = Drawing(w, h)
        icons.draw_icon(dd, nm, w * 0.25, cy - y0, min(rh * 0.8, 46))
        dd.draw_pdf(c, x0, y0, 1, 1.5 if not small else 0.8)
        c.setFont(fonts.bold(fonts.KIDS), min(22, rh * 0.5))
        c.drawString(x0 + w * 0.38, cy - min(22, rh * 0.5) * 0.35, "=")
        c.setLineWidth(1.2)
        c.roundRect(x0 + w * 0.46, cy - rh * 0.32, min(80, w * 0.2), rh * 0.64, 8)
        if answers:
            c.drawCentredString(x0 + w * 0.46 + min(80, w * 0.2) / 2, cy - min(22, rh * 0.5) * 0.35, str(n))
