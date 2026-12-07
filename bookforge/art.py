"""Vector line-art primitives. A Drawing is a list of polylines (plus a few
solid shapes and outlined text) in a W x H box with y pointing up. Every curve
is sampled to points so one renderer covers PDF pages and covers."""
import math

TAU = math.tau


class Drawing:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.items = []  # (kind, data, width_mult)

    # --- adding ---------------------------------------------------------
    def line(self, pts, closed=False, wm=1.0):
        if len(pts) >= 2:
            self.items.append(("line", (list(pts), closed), wm))

    def fill(self, pts, wm=1.0):
        if len(pts) >= 3:
            self.items.append(("fill", list(pts), wm))

    def circle(self, cx, cy, r, wm=1.0, n=None):
        self.line(circle_pts(cx, cy, r, n), True, wm)

    def dot(self, cx, cy, r):
        self.fill(circle_pts(cx, cy, r, 16))

    def text(self, x, y, s, font, size, outline=True, align="center", wm=1.0):
        self.items.append(("text", (x, y, s, font, size, outline, align), wm))

    def extend(self, other, dx=0, dy=0, s=1.0):
        for kind, data, wm in other.items:
            if kind == "line":
                pts, closed = data
                self.items.append((kind, ([(dx + x * s, dy + y * s) for x, y in pts], closed), wm))
            elif kind == "fill":
                self.items.append((kind, [(dx + x * s, dy + y * s) for x, y in data], wm))
            else:
                x, y, t, f, size, o, a = data
                self.items.append((kind, (dx + x * s, dy + y * s, t, f, size * s, o, a), wm))

    # --- rendering ------------------------------------------------------
    def draw_pdf(self, c, x0, y0, scale=1.0, lw=1.0, color=(0, 0, 0)):
        c.saveState()
        c.setLineJoin(1)
        c.setLineCap(1)
        c.setStrokeColorRGB(*color)
        c.setFillColorRGB(*color)
        for kind, data, wm in self.items:
            if kind == "line":
                pts, closed = data
                c.setLineWidth(lw * wm)
                p = c.beginPath()
                p.moveTo(x0 + pts[0][0] * scale, y0 + pts[0][1] * scale)
                for x, y in pts[1:]:
                    p.lineTo(x0 + x * scale, y0 + y * scale)
                if closed:
                    p.close()
                c.drawPath(p, stroke=1, fill=0)
            elif kind == "fill":
                p = c.beginPath()
                p.moveTo(x0 + data[0][0] * scale, y0 + data[0][1] * scale)
                for x, y in data[1:]:
                    p.lineTo(x0 + x * scale, y0 + y * scale)
                p.close()
                c.drawPath(p, stroke=0, fill=1)
            else:
                x, y, s, font, size, outline, align = data
                t = c.beginText()
                t.setFont(font, size * scale)
                from reportlab.pdfbase.pdfmetrics import stringWidth
                w = stringWidth(s, font, size * scale)
                px = x0 + x * scale - (w / 2 if align == "center" else 0)
                t.setTextOrigin(px, y0 + y * scale)
                if outline:
                    c.setLineWidth(lw * wm)
                    t.setTextRenderMode(1)
                t.textOut(s)
                c.drawText(t)
        c.restoreState()


# --- geometry helpers ---------------------------------------------------
def circle_pts(cx, cy, r, n=None):
    n = n or max(24, min(180, int(r * 1.2)))
    return [(cx + r * math.cos(TAU * i / n), cy + r * math.sin(TAU * i / n)) for i in range(n)]


def arc_pts(cx, cy, r, a0, a1, n=None):
    n = n or max(6, int(abs(a1 - a0) * r / 3) + 2)
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=48):
    out = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(n):
        a = TAU * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
    return out


def quad(p0, p1, p2, n=16):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
            for t in (i / n for i in range(n + 1))]


def cubic(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def polar(cx, cy, r, a):
    return cx + r * math.cos(a), cy + r * math.sin(a)


def petal(cx, cy, r0, r1, a, half_w, shape=0.5):
    """Closed petal from radius r0 to r1 along angle a, half-width in radians at
    its widest. shape moves the widest point (0..1)."""
    base_l = polar(cx, cy, r0, a - half_w * 0.15)
    base_r = polar(cx, cy, r0, a + half_w * 0.15)
    tip = polar(cx, cy, r1, a)
    rm = r0 + (r1 - r0) * shape
    cl = polar(cx, cy, rm * 1.05, a - half_w)
    cr = polar(cx, cy, rm * 1.05, a + half_w)
    left = quad(base_l, cl, tip, 14)
    right = quad(tip, cr, base_r, 14)
    return left + right[1:]


def teardrop(cx, cy, r0, r1, a, half_w):
    tip = polar(cx, cy, r1, a)
    base = polar(cx, cy, r0, a)
    rm = r0 + (r1 - r0) * 0.35
    rr = (r1 - r0) * 0.38
    ccx, ccy = polar(cx, cy, rm, a)
    rr = min(rr, rm * math.sin(half_w))
    return _tear(cx, cy, base, tip, ccx, ccy, rr, a)


def _tear(cx, cy, base, tip, ccx, ccy, rr, a):
    bottom = arc_pts(ccx, ccy, rr, a + math.pi / 2, a + 3 * math.pi / 2, 18)
    left_tan = bottom[-1]   # a + 3pi/2 side
    right_tan = bottom[0]   # a + pi/2 side
    c1 = polar(ccx, ccy, rr * 1.7, a + math.pi / 2 - 0.5)
    c2 = polar(ccx, ccy, rr * 1.7, a - math.pi / 2 + 0.5)
    up_r = quad(tip, c1, right_tan, 12)
    up_l = quad(left_tan, c2, tip, 12)
    return up_r + bottom[1:] + up_l[1:]


def rotate_pts(pts, cx, cy, a):
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca) for x, y in pts]


def star_pts(cx, cy, r_out, r_in, n, rot=-math.pi / 2):
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        pts.append(polar(cx, cy, r, rot + math.pi * i / n))
    return pts


def heart_pts(cx, cy, s, n=60):
    pts = []
    for i in range(n):
        t = TAU * i / n
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s / 17, cy + y * s / 17))
    return pts


def regular_poly(cx, cy, r, n, rot=0.0):
    return [polar(cx, cy, r, rot + TAU * i / n) for i in range(n)]


def inset_poly(pts, d):
    """Shrink a convex polygon toward its centroid by distance-ish d (simple
    scale about the centroid — good enough for line art)."""
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    rad = min(math.hypot(x - cx, y - cy) for x, y in pts)
    if rad <= d + 1:
        return None
    k = (rad - d) / rad
    return [(cx + (x - cx) * k, cy + (y - cy) * k) for x, y in pts]


def round_poly(pts, r_frac=0.25, n=6):
    """Rounds the corners of a polygon (stained glass look)."""
    out = []
    m = len(pts)
    for i in range(m):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % m]
        a = (p1[0] + (p0[0] - p1[0]) * r_frac, p1[1] + (p0[1] - p1[1]) * r_frac)
        b = (p1[0] + (p2[0] - p1[0]) * r_frac, p1[1] + (p2[1] - p1[1]) * r_frac)
        out += quad(a, p1, b, n)
    return out


# --- clipping -------------------------------------------------------------
def clip_segment(p, q, xmin, ymin, xmax, ymax):
    """Liang-Barsky. Returns clipped (p, q) or None."""
    x0, y0 = p
    dx, dy = q[0] - x0, q[1] - y0
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if pp == 0:
            if qq < 0:
                return None
        else:
            t = qq / pp
            if pp < 0:
                if t > t1:
                    return None
                t0 = max(t0, t)
            else:
                if t < t0:
                    return None
                t1 = min(t1, t)
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, box, closed=False):
    """Clips a polyline to a rectangle; returns a list of polylines."""
    xmin, ymin, xmax, ymax = box
    if closed:
        pts = list(pts) + [pts[0]]
    out, cur = [], []
    for i in range(len(pts) - 1):
        seg = clip_segment(pts[i], pts[i + 1], xmin, ymin, xmax, ymax)
        if seg is None:
            if len(cur) > 1:
                out.append(cur)
            cur = []
            continue
        a, b = seg
        if not cur:
            cur = [a, b]
        elif abs(cur[-1][0] - a[0]) < 1e-6 and abs(cur[-1][1] - a[1]) < 1e-6:
            cur.append(b)
        else:
            if len(cur) > 1:
                out.append(cur)
            cur = [a, b]
        if b != pts[i + 1]:
            out.append(cur)
            cur = []
    if len(cur) > 1:
        out.append(cur)
    return out


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def clip_convex(subject, a, b):
    """Sutherland-Hodgman: keep the side of line a->b where cross >= 0."""
    def side(p):
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    out = []
    n = len(subject)
    for i in range(n):
        cur, prev = subject[i], subject[i - 1]
        sc, sp = side(cur), side(prev)
        if sc >= 0:
            if sp < 0:
                out.append(_inter(prev, cur, sp, sc))
            out.append(cur)
        elif sp >= 0:
            out.append(_inter(prev, cur, sp, sc))
    return out


def _inter(p, q, sp, sq):
    t = sp / (sp - sq)
    return p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t


def voronoi_cells(points, box):
    """Bounded Voronoi cells by half-plane clipping (fine for < 200 points)."""
    xmin, ymin, xmax, ymax = box
    rect = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
    cells = []
    for i, p in enumerate(points):
        cell = rect[:]
        for j, q in enumerate(points):
            if i == j or not cell:
                continue
            mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            dx, dy = q[0] - p[0], q[1] - p[1]
            # keep points closer to p: line through m, perpendicular to pq
            a = (mx, my)
            b = (mx - dy, my + dx)
            cell = clip_convex(cell, a, b)
        cells.append(cell)
    return cells


def poly_area(pts):
    return 0.5 * sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in range(len(pts)))


def centroid(pts):
    a = poly_area(pts)
    if abs(a) < 1e-9:
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    cx = cy = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        f = x0 * y1 - x1 * y0
        cx += (x0 + x1) * f
        cy += (y0 + y1) * f
    return cx / (6 * a), cy / (6 * a)
