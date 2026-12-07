"""Procedural coloring-page designs. Every page is unique for its seed.

detail: 0.0 = kids (few, big shapes, thick lines) ... 1.0 = adult (intricate).
"""
import math
import random

from . import art
from .art import Drawing, TAU, polar

STYLES = {
    "kids_objects": "Kids: friendly pictures",
    "mandala": "Mandalas",
    "stained_glass": "Stained glass",
    "rose_window": "Rose windows",
    "patchwork": "Zen patterns (patchwork)",
    "floral": "Floral doodles",
    "geometric": "Geometric tiles",
    "kids_shapes": "Kids: big shapes",
    "mixed": "Mixed (all styles)",
}
MIXABLE = ["mandala", "stained_glass", "rose_window", "patchwork", "floral", "geometric"]


def line_width(detail):
    """Stroke width in points for a detail level."""
    return 3.2 - 2.2 * max(0.0, min(1.0, detail))


def make_dna(seed, style="mandala"):
    """A book's visual 'style DNA': which motifs, symmetries, layouts and
    proportions its pages draw from. Every page is still unique, but pages of
    one book (and books of one series) share a family look."""
    rng = random.Random(seed * 31 + 7)
    motifs = rng.sample(MOTIFS, rng.randint(6, 10))
    return {
        "motifs": motifs,
        "syms": sorted(rng.sample([6, 8, 10, 12, 14, 16, 18, 20, 24, 32], rng.randint(2, 4))),
        "centers": rng.sample(CENTERS, rng.randint(2, 4)),
        "layouts": rng.sample(LAYOUTS, rng.randint(1, 3)),
        "band": round(rng.uniform(0.75, 1.3), 2),
        "ring_chance": round(rng.uniform(0.35, 0.85), 2),
        "gap": round(rng.uniform(0.0, 1.6), 2),
        "double": round(rng.uniform(0.0, 0.5), 2),
        "corners": rng.choice(["mandalas", "mandalas", "petals", "plain"]),
        "styles": rng.sample(MIXABLE, rng.randint(2, 4)),
        "glass_cells": round(rng.uniform(0.7, 1.4), 2),
        "fills": rng.sample(FILLS, rng.randint(5, len(FILLS))),
        "flowers": rng.sample(FLOWER_KINDS, rng.randint(2, len(FLOWER_KINDS))),
        "tiles": rng.sample(["hex", "square", "triangle"], rng.randint(1, 3)),
    }


def mutate_dna(dna, seed, amount=0.3):
    """Close relative of a DNA for the next book in a series."""
    rng = random.Random(seed)
    new = json_copy(dna)
    fresh = make_dna(seed)
    for key in ("motifs", "fills", "flowers", "centers"):
        pool = [m for m in fresh[key] if m not in new[key]]
        for _ in range(max(1, int(len(new[key]) * amount))):
            if pool and new[key]:
                new[key][rng.randrange(len(new[key]))] = pool.pop()
        new[key] = list(dict.fromkeys(new[key]))
    if rng.random() < amount:
        new["syms"] = fresh["syms"]
    if rng.random() < amount:
        new["layouts"] = list(dict.fromkeys(new["layouts"] + fresh["layouts"][:1]))
    for key in ("band", "ring_chance", "gap", "double", "glass_cells"):
        new[key] = round(new[key] * rng.uniform(1 - amount / 2, 1 + amount / 2), 2)
    return new


def json_copy(x):
    import json
    return json.loads(json.dumps(x))


def make_page(style, w, h, seed, detail=0.7, sym=None, dna=None):
    rng = random.Random(seed)
    dna = dna or make_dna(seed // 1009 if seed > 10000 else seed, style)
    if style == "mixed":
        style = rng.choice(dna.get("styles") or MIXABLE)
    fn = {
        "mandala": mandala_page,
        "stained_glass": stained_glass,
        "rose_window": rose_window,
        "patchwork": patchwork,
        "floral": floral,
        "geometric": geometric,
        "kids_shapes": kids_shapes,
        "kids_objects": lambda w, h, r, det: __import__("bookforge.icons", fromlist=["x"]).kids_objects_page(w, h, r.random() * 1e9, det),
    }.get(style, mandala_page)
    if fn is mandala_page:
        return mandala_page(w, h, rng, detail, sym, dna)
    if fn in (stained_glass, patchwork, floral, geometric):
        return fn(w, h, rng, detail, dna=dna)
    return fn(w, h, rng, detail)


# =====================================================================
# Mandala
# =====================================================================
MOTIFS = ["petals", "scallops", "dots", "zigzag", "teardrops", "lattice", "leaves", "spikes", "beads",
          "arches", "waves", "crescents", "rays", "stars", "flowers", "loops", "checker", "double_petals",
          "hearts", "triangles"]
KIDS_MOTIFS = ("petals", "scallops", "dots", "zigzag", "leaves", "arches", "hearts", "stars", "flowers")
CENTERS = ["star", "flower", "dots", "spiral", "polygon", "rings"]
LAYOUTS = ["single", "single", "cluster", "offset", "quad", "frame"]
FLOWER_KINDS = ["daisy", "rose", "layered", "sun", "spiral"]


def mandala(d, cx, cy, R, rng, detail, sym=None, dna=None, band_mult=1.0):
    dna = dna or {}
    syms = dna.get("syms") or [8, 10, 12, 16, 20, 24]
    if detail < 0.35:
        syms = [x for x in syms if x <= 12] or [6, 8, 10]
    sym = sym or rng.choice(syms)
    if R < 90:
        sym = min(sym, 8)
        detail = min(detail, 0.3)
    elif R < 170:
        sym = min(sym, 12)
        detail = min(detail, 0.55)
    # centre
    r = R * rng.uniform(0.06, 0.14)
    center(d, cx, cy, r, rng.choice(dna.get("centers") or CENTERS), sym, detail)
    last = None
    band_scale = (1.6 - 0.8 * detail) * dna.get("band", 1.0) * band_mult * (1 + max(0.0, (220 - R) / 220))
    motifs = dna.get("motifs") or MOTIFS
    if detail < 0.35:
        motifs = [m for m in motifs if m in KIDS_MOTIFS] or list(KIDS_MOTIFS)
    # occasional wide "hero" band per mandala
    hero = rng.random() < 0.5
    rot = rng.random() * TAU / sym
    while r < R * 0.985:
        t = max(R * rng.uniform(0.06, 0.14) * band_scale, 9.0 + 6 * (1 - detail))
        if hero and r > R * 0.35:
            t *= 1.7
            hero = False
        if r + t > R:
            t = R - r
        if t < max(R * 0.035, 7.0):
            break
        choices = [m for m in motifs if m != last] or motifs
        kind = rng.choice(choices)
        last = kind
        mult = rng.choice([1, 1, 2]) if detail > 0.4 else 1
        if kind == "double_petals" and rng.random() > dna.get("double", 0.3) + 0.3:
            kind = "petals"
        ring_motif(d, cx, cy, r, r + t, sym * mult, kind, rng, detail, rot if rng.random() < 0.5 else 0.0)
        r += t
        if rng.random() < dna.get("ring_chance", 0.6) or kind in ("dots", "zigzag", "lattice", "beads", "checker"):
            d.circle(cx, cy, r)
            gap = R * rng.uniform(0.0, 0.025) * (0.5 + detail) * dna.get("gap", 1.0)
            if gap > R * 0.012 and r + gap < R:
                r += gap
                d.circle(cx, cy, r)
    return d


def center(d, cx, cy, r, kind, sym, detail):
    d.circle(cx, cy, r)
    if detail <= 0.3:
        d.circle(cx, cy, r * 0.45)
        return
    n = max(5, sym // 2)
    if kind == "star":
        d.line(art.star_pts(cx, cy, r * 0.85, r * 0.45, n), True)
        d.circle(cx, cy, r * 0.25)
    elif kind == "flower":
        for k in range(n):
            d.line(art.petal(cx, cy, r * 0.22, r * 0.88, k * TAU / n, TAU / n * 0.45), True)
        d.circle(cx, cy, r * 0.22)
    elif kind == "dots":
        d.circle(cx, cy, r * 0.3)
        for k in range(n):
            x, y = polar(cx, cy, r * 0.65, k * TAU / n)
            d.circle(x, y, min(r * 0.2, r * 0.65 * math.sin(math.pi / n) * 0.8))
    elif kind == "spiral":
        for k in range(3):
            d.line([polar(cx, cy, r * 0.9 * t / 30, k * TAU / 3 + t * 0.2) for t in range(31)])
    elif kind == "polygon":
        d.line(art.regular_poly(cx, cy, r * 0.85, n, 0), True)
        d.line(art.regular_poly(cx, cy, r * 0.5, n, math.pi / n), True)
    else:
        for f in (0.7, 0.45, 0.2):
            d.circle(cx, cy, r * f)


def ring_motif(d, cx, cy, r0, r1, M, kind, rng, detail, rot=0.0):
    t = r1 - r0
    step = TAU / M
    off = rng.choice([0, step / 2]) + rot
    if kind == "petals":
        for k in range(M):
            a = off + k * step
            d.line(art.petal(cx, cy, r0, r1, a, step * 0.48, rng.uniform(0.4, 0.6)), True)
            if detail > 0.45 and t > 14:
                d.line(art.petal(cx, cy, r0 + t * 0.12, r1 - t * 0.3, a, step * 0.26), True, 0.8)
    elif kind == "leaves":
        for k in range(M):
            a = off + k * step
            d.line(art.petal(cx, cy, r0, r1, a, step * 0.45, 0.5), True)
            d.line([polar(cx, cy, r0 + t * 0.08, a), polar(cx, cy, r1 - t * 0.12, a)], False, 0.8)
            if detail > 0.6 and t > 18:
                for j in range(1, 3):
                    rr = r0 + t * (0.25 + 0.22 * j)
                    for s in (-1, 1):
                        d.line([polar(cx, cy, rr, a), polar(cx, cy, rr + t * 0.12, a + s * step * 0.18)], False, 0.7)
    elif kind == "spikes":
        for k in range(M * 2):
            a = off + k * step / 2
            d.line(art.petal(cx, cy, r0, r1, a, step * 0.23, 0.3), True)
    elif kind == "scallops":
        d.circle(cx, cy, r0)
        for k in range(M):
            a0, a1 = off + k * step, off + (k + 1) * step
            p0, p2 = polar(cx, cy, r0, a0), polar(cx, cy, r0, a1)
            p1 = polar(cx, cy, r0 + t * 2.0, (a0 + a1) / 2)
            d.line(art.quad(p0, p1, p2, 20))
            if detail > 0.35:
                mx, my = polar(cx, cy, r0 + t * 0.42, (a0 + a1) / 2)
                rr = min(t * 0.2, r0 * math.sin(step / 2) * 0.5)
                if rr > 1.5:
                    d.circle(mx, my, rr, 0.8)
    elif kind == "arches":
        for k in range(M):
            a0, a1 = off + k * step, off + (k + 1) * step
            for f in ((1.0, 1.0), (0.62, 0.7)) if detail > 0.3 else ((1.0, 1.0),):
                mid = (a0 + a1) / 2
                h = (a1 - a0) / 2 * f[0]
                p0, p2 = polar(cx, cy, r0, mid - h), polar(cx, cy, r0, mid + h)
                d.line(art.cubic(p0, polar(cx, cy, r0 + t * 1.25 * f[1], mid - h),
                                 polar(cx, cy, r0 + t * 1.25 * f[1], mid + h), p2, 20))
    elif kind == "dots":
        d.circle(cx, cy, r0)
        rr = min(t * 0.36, (r0 + t / 2) * math.sin(step / 2) * 0.8)
        for k in range(M):
            x, y = polar(cx, cy, r0 + t / 2, off + k * step)
            d.circle(x, y, rr)
            if detail > 0.55 and rr > 5:
                d.circle(x, y, rr * 0.45, 0.8)
    elif kind == "beads":
        d.circle(cx, cy, r0)
        n = M * 2
        rr = min(t * 0.3, (r0 + t / 2) * math.sin(math.pi / n) * 0.85)
        for k in range(n):
            x, y = polar(cx, cy, r0 + t / 2, off + k * TAU / n)
            if k % 2 == 0:
                d.circle(x, y, rr)
            else:
                d.dot(x, y, max(0.9, rr * 0.3))
    elif kind == "zigzag":
        d.circle(cx, cy, r0)
        pts = []
        for k in range(M * 2):
            pts.append(polar(cx, cy, r0 if k % 2 == 0 else r1, off + k * step / 2))
        d.line(pts, True)
        if detail > 0.5:
            pts = [polar(cx, cy, r0 + t * 0.35 if k % 2 == 0 else r1 - t * 0.05, off + k * step / 2)
                   for k in range(M * 2)]
            d.line(pts, True, 0.7)
    elif kind == "teardrops":
        for k in range(M):
            d.line(art.teardrop(cx, cy, r0 + t * 0.05, r1, off + k * step, step * 0.45), True)
    elif kind == "lattice":
        d.circle(cx, cy, r0)
        n = M * 2
        s = TAU / n
        for k in range(n):
            a = off + k * s
            d.line([polar(cx, cy, r0, a), polar(cx, cy, r1, a + s)])
            d.line([polar(cx, cy, r0, a + s), polar(cx, cy, r1, a)])
    elif kind == "waves":
        d.circle(cx, cy, r0)
        amp = t * 0.22
        for f in ((0.35, 0), (0.65, math.pi)) if detail > 0.4 else ((0.5, 0),):
            rr = r0 + t * f[0]
            n = max(90, M * 12)
            d.line([polar(cx, cy, rr + amp * math.sin(M * TAU * i / n + f[1]), TAU * i / n) for i in range(n)], True)
    elif kind == "crescents":
        for k in range(M):
            a = off + k * step
            x, y = polar(cx, cy, r0 + t * 0.5, a)
            rr = min(t * 0.42, (r0 + t / 2) * math.sin(step / 2) * 0.9)
            d.line(art.arc_pts(x, y, rr, a + math.pi * 0.5, a + math.pi * 1.5, 14) +
                   art.arc_pts(x - rr * 0.35 * math.cos(a), y - rr * 0.35 * math.sin(a), rr * 0.8,
                               a + math.pi * 1.4, a + math.pi * 0.6, 12), True)
    elif kind == "rays":
        d.circle(cx, cy, r0)
        for k in range(M * 2):
            a = off + k * step / 2
            d.line([polar(cx, cy, r0, a), polar(cx, cy, r1 - (t * 0.25 if k % 2 else 0), a)], False, 0.8)
    elif kind == "stars":
        rr = min(t * 0.45, (r0 + t / 2) * math.sin(step / 2) * 0.9)
        for k in range(M):
            x, y = polar(cx, cy, r0 + t / 2, off + k * step)
            d.line(art.star_pts(x, y, rr, rr * 0.45, 5, off + k * step), True)
    elif kind == "flowers":
        rr = min(t * 0.45, (r0 + t / 2) * math.sin(step / 2) * 0.9)
        for k in range(M):
            x, y = polar(cx, cy, r0 + t / 2, off + k * step)
            for j in range(5):
                d.line(art.petal(x, y, rr * 0.25, rr, j * TAU / 5 + off + k * step, 0.55), True, 0.8)
            d.circle(x, y, rr * 0.25, 0.8)
    elif kind == "loops":
        n = M * 2
        rr = (r0 + t / 2) * math.sin(math.pi / n) * 1.35
        rr = min(rr, t * 0.5)
        for k in range(n):
            x, y = polar(cx, cy, r0 + t / 2, off + k * TAU / n)
            d.circle(x, y, rr, 0.85)
    elif kind == "checker":
        mid = r0 + t / 2
        d.circle(cx, cy, r0)
        d.circle(cx, cy, mid)
        n = M * 2
        for k in range(n):
            a = off + k * TAU / n
            if k % 2:
                d.line([polar(cx, cy, r0, a), polar(cx, cy, mid, a)])
            else:
                d.line([polar(cx, cy, mid, a), polar(cx, cy, r1, a)])
    elif kind == "double_petals":
        for k in range(M):
            a = off + k * step
            d.line(art.petal(cx, cy, r0, r1, a, step * 0.48, 0.55), True)
            d.line(art.petal(cx, cy, r0, r0 + t * 0.62, a + step / 2, step * 0.3, 0.5), True, 0.85)
    elif kind == "hearts":
        rr = min(t * 0.5, (r0 + t / 2) * math.sin(step / 2) * 0.95)
        for k in range(M):
            a = off + k * step
            x, y = polar(cx, cy, r0 + t / 2, a)
            d.line(art.rotate_pts(art.heart_pts(x, y, rr), x, y, a - math.pi / 2), True)
    elif kind == "triangles":
        d.circle(cx, cy, r0)
        for k in range(M):
            a = off + k * step
            pts = [polar(cx, cy, r0, a - step * 0.45), polar(cx, cy, r1, a), polar(cx, cy, r0, a + step * 0.45)]
            d.line(pts, True)
            if detail > 0.5 and t > 14:
                d.line([polar(cx, cy, r0 + t * 0.15, a - step * 0.22), polar(cx, cy, r1 - t * 0.3, a),
                        polar(cx, cy, r0 + t * 0.15, a + step * 0.22)], True, 0.75)


def mandala_page(w, h, rng, detail, sym=None, dna=None):
    dna = dna or {}
    d = Drawing(w, h)
    layout = rng.choice(dna.get("layouts") or ["single"])
    if detail < 0.35 and layout in ("cluster", "offset"):
        layout = "single"
    if layout == "quad":
        rr = min(w / 2, h / 2) / 2 * 0.95 if detail < 0.35 else min(w, h) / 4 * 0.96
        cols, rows = 2, max(2, int(h // (2 * rr)))
        for i in range(cols):
            for j in range(rows):
                x = w * (i + 0.5) / cols
                y = h * (j + 0.5) / rows
                mandala(d, x, y, min(w / cols, h / rows) / 2 * 0.95, random.Random(rng.random()), detail, sym, dna)
        return d
    if layout == "offset":
        # a huge mandala centred on a corner or edge, cropped by the page
        cx, cy = rng.choice([(0, 0), (w, 0), (0, h), (w, h), (w / 2, 0), (0, h / 2)])
        R = math.hypot(w, h) * rng.uniform(0.55, 0.78)
        sub = Drawing(w, h)
        mandala(sub, cx, cy, R, rng, detail, sym, dna, band_mult=0.55)
        for kind, data, wm in sub.items:
            if kind == "line":
                pts, closed = data
                for seg in art.clip_polyline(pts, (0, 0, w, h), closed):
                    d.line(seg, False, wm)
            elif kind == "fill" and all(0 <= x <= w and 0 <= y <= h for x, y in data):
                d.fill(data, wm)
        d.line([(0, 0), (w, 0), (w, h), (0, h)], True, 1.3)
        return d
    if layout == "cluster":
        R = min(w, h) / 2 * rng.uniform(0.62, 0.75)
        cx = w / 2 + rng.uniform(-1, 1) * (w / 2 - R) * 0.9
        cy = h / 2 + rng.uniform(-1, 1) * (h / 2 - R) * 0.9
        mandala(d, cx, cy, R, rng, detail, sym, dna)

        def reject(x, y, r):
            return math.hypot(x - cx, y - cy) < R + r + 6
        for (x, y, r) in pack_circles(w, h, rng, min(w, h) * 0.2, 30, tries=1200, reject=reject, margin=6):
            mandala(d, x, y, r, random.Random(rng.random()), detail * 0.85, None, dna)
        return d
    cx, cy = w / 2, h / 2
    R = min(w, h) / 2 * 0.98
    mandala(d, cx, cy, R, rng, detail, sym, dna)
    if layout == "frame" and detail > 0.35:
        # decorative border band around the page
        band = min(w, h) * 0.06
        d.line([(0, 0), (w, 0), (w, h), (0, h)], True, 1.3)
        d.line([(band, band), (w - band, band), (w - band, h - band), (band, h - band)], True, 1.0)
        per = 2 * (w + h)
        n = int(per / (band * 1.1))
        for k in range(n):
            t = k / n * per
            if t < w:
                x, y = t, band / 2
            elif t < w + h:
                x, y = w - band / 2, t - w
            elif t < 2 * w + h:
                x, y = w - (t - w - h), h - band / 2
            else:
                x, y = band / 2, h - (t - 2 * w - h)
            if band < x < w - band or band < y < h - band:
                d.circle(x, y, band * 0.32, 0.8)
        return d
    if detail > 0.45 and dna.get("corners", "mandalas") != "plain":
        _fill_around(d, w, h, cx, cy, R, rng, detail, dna)
    return d


def _fill_around(d, w, h, cx, cy, R, rng, detail, dna=None):
    """Quarter mandalas in the corners and small ones in empty bands, kept
    clear of the main circle of radius R."""
    dist = math.hypot(w / 2, h / 2)
    rc = (dist - R) * 0.95
    if rc > 30:
        sym = rng.choice([8, 12, 16])
        sub = Drawing(w, h)
        for (x, y) in ((0, 0), (w, 0), (0, h), (w, h)):
            mandala(sub, x, y, rc, random.Random(rng.random()), detail * 0.8, sym, dna)
        for kind, data, wm in sub.items:
            if kind == "line":
                pts, closed = data
                for seg in art.clip_polyline(pts, (0, 0, w, h), closed):
                    if all(math.hypot(px - cx, py - cy) > R + 3 for px, py in seg):
                        d.line(seg, False, wm)
    band = (h - 2 * R) / 2
    if band > 70:
        for y in (band / 2, h - band / 2):
            rr = band * 0.42
            n = max(1, int((w - 2 * rc) / (rr * 2.4)))
            for i in range(n):
                x = rc + (w - 2 * rc) * (i + 0.5) / n
                if math.hypot(x - cx, y - cy) - rr > R + 4 and rr > 28:
                    mandala(d, x, y, rr, random.Random(rng.random()), detail * 0.5, None, dna)


# =====================================================================
# Stained glass / rose window
# =====================================================================
def _lloyd(points, box, iters=2):
    for _ in range(iters):
        cells = art.voronoi_cells(points, box)
        points = [art.centroid(c) if len(c) >= 3 else p for c, p in zip(cells, points)]
    return points


def _glass_cells(d, cells, rng, detail, round_frac=0.22):
    for c in cells:
        if len(c) < 3:
            continue
        poly = art.round_poly(c, round_frac, 5) if round_frac else c
        d.line(poly, True)
        if detail > 0.5 and rng.random() < 0.45:
            inner = art.inset_poly(c, 7 + 6 * (1 - detail))
            if inner and len(inner) >= 3:
                d.line(art.round_poly(inner, 0.3, 5), True, 0.75)
        elif detail > 0.4 and rng.random() < 0.25:
            x, y = art.centroid(c)
            rad = min(math.hypot(px - x, py - y) for px, py in c)
            if rad > 9:
                d.circle(x, y, rad * 0.35, 0.75)


def stained_glass(w, h, rng, detail, dna=None):
    d = Drawing(w, h)
    box = (0, 0, w, h)
    n = int((18 + 70 * detail) * (dna or {}).get("glass_cells", 1.0) * rng.uniform(0.8, 1.2))
    pts = [(rng.uniform(0, w), rng.uniform(0, h)) for _ in range(n)]
    pts = _lloyd(pts, box, 2)
    d.line([(0, 0), (w, 0), (w, h), (0, h)], True, 1.4)
    _glass_cells(d, art.voronoi_cells(pts, box), rng, detail)
    return d


def rose_window(w, h, rng, detail):
    d = Drawing(w, h)
    cx, cy = w / 2, h / 2
    R = min(w, h) / 2 * 0.97
    rings = 3 + int(3 * detail)
    pts = [(cx, cy)]
    sym = rng.choice([6, 8, 10, 12])
    for i in range(1, rings + 1):
        rr = R * (i / (rings + 0.6))
        n = sym * (1 if i < 2 else rng.choice([1, 2, 2]))
        off = rng.random() * TAU / n
        pts += [polar(cx, cy, rr, off + TAU * k / n) for k in range(n)]
    # bounded to a big circle: clip each cell against a polygonal circle
    circ = art.circle_pts(cx, cy, R, 120)
    box = (cx - R, cy - R, cx + R, cy + R)
    cells = art.voronoi_cells(pts, box)
    clipped = []
    for c in cells:
        for i in range(len(circ)):
            if not c:
                break
            c = art.clip_convex(c, circ[i], circ[(i + 1) % len(circ)])
        if c:
            clipped.append(c)
    d.circle(cx, cy, R, 1.4)
    _glass_cells(d, clipped, rng, detail, 0.18)
    if detail > 0.4:
        _fill_around(d, w, h, cx, cy, R + 2, rng, detail)
    return d


# =====================================================================
# Patchwork (zen patterns)
# =====================================================================
FILLS = ["stripes", "circles", "waves", "scales", "squares", "target", "chevrons", "spiral", "diamonds",
         "flowers", "bricks"]


def _split(rect, rng, min_size, depth=0):
    x, y, w, h = rect
    if depth > 1 and (w < min_size * 2 and h < min_size * 2 or rng.random() < 0.18 * depth):
        return [rect]
    if w < min_size * 2 and h < min_size * 2:
        return [rect]
    vertical = w > h if abs(w - h) > min(w, h) * 0.3 else rng.random() < 0.5
    if vertical and w >= min_size * 2:
        cut = rng.uniform(min_size, w - min_size)
        return _split((x, y, cut, h), rng, min_size, depth + 1) + _split((x + cut, y, w - cut, h), rng, min_size, depth + 1)
    if h >= min_size * 2:
        cut = rng.uniform(min_size, h - min_size)
        return _split((x, y, w, cut), rng, min_size, depth + 1) + _split((x, y + cut, w, h - cut), rng, min_size, depth + 1)
    return [rect]


def _add_clipped(d, pts, box, closed=False, wm=1.0):
    for seg in art.clip_polyline(pts, box, closed):
        d.line(seg, False, wm)


def fill_pattern(d, box, kind, rng, detail):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    s = (8 + 14 * (1 - detail)) * rng.uniform(0.9, 1.6)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    diag = math.hypot(w, h)
    if kind == "stripes":
        a = rng.choice([0, math.pi / 4, math.pi / 2, -math.pi / 4])
        ca, sa = math.cos(a), math.sin(a)
        k = -diag / 2
        while k < diag / 2:
            px, py = cx - sa * k, cy + ca * k
            _add_clipped(d, [(px - ca * diag, py - sa * diag), (px + ca * diag, py + sa * diag)], box)
            k += s
    elif kind == "circles":
        r = s * 0.38
        yy, row = y0 + s / 2, 0
        while yy < y1:
            xx = x0 + s / 2 + (s / 2 if row % 2 else 0)
            while xx < x1:
                if xx - r > x0 and xx + r < x1 and yy - r > y0 and yy + r < y1:
                    d.circle(xx, yy, r, 0.8)
                xx += s
            yy += s * 0.87
            row += 1
    elif kind == "waves":
        amp = s * 0.3
        yy = y0
        while yy < y1 + amp:
            pts = [(x0 + i * 2, yy + amp * math.sin((x0 + i * 2) / s * 2.2)) for i in range(int(w / 2) + 2)]
            _add_clipped(d, pts, box)
            yy += s * 0.7
    elif kind == "scales":
        r = s * 0.6
        row = 0
        yy = y1
        while yy > y0 - r:
            xx = x0 - r + (r if row % 2 else 0)
            while xx < x1 + r:
                _add_clipped(d, art.arc_pts(xx, yy, r, math.pi, TAU, 16), box, False, 0.85)
                xx += 2 * r
            yy -= r * 0.75
            row += 1
    elif kind == "squares":
        k = 0
        while True:
            m = k * s * 0.55
            if m * 2 >= min(w, h) - 2:
                break
            d.line([(x0 + m, y0 + m), (x1 - m, y0 + m), (x1 - m, y1 - m), (x0 + m, y1 - m)], True, 0.85)
            k += 1
    elif kind == "target":
        ox, oy = rng.choice([(cx, cy), (x0, y0), (x1, y1), (x0, y1)])
        r = s * 0.6
        while r < diag:
            _add_clipped(d, art.circle_pts(ox, oy, r), box, True, 0.85)
            r += s * 0.6
    elif kind == "chevrons":
        yy = y0
        while yy < y1 + s:
            pts = []
            xx, up = x0 - s, True
            while xx < x1 + s:
                pts.append((xx, yy + (s * 0.5 if up else 0)))
                xx += s * 0.6
                up = not up
            _add_clipped(d, pts, box)
            yy += s * 0.6
    elif kind == "spiral":
        pts = []
        a = 0.0
        while True:
            r = s * 0.13 * a
            if r > diag / 2:
                break
            pts.append(polar(cx, cy, r, a))
            a += 0.12
        _add_clipped(d, pts, box)
    elif kind == "diamonds":
        for sign in (1, -1):
            k = -diag
            while k < diag:
                _add_clipped(d, [(x0 + k, y0 if sign > 0 else y1), (x0 + k + diag, y0 + diag if sign > 0 else y1 - diag)], box, False, 0.85)
                k += s * 1.2
    elif kind == "flowers":
        st = s * 1.4
        yy, row = y0 + st / 2, 0
        while yy < y1:
            xx = x0 + st / 2 + (st / 2 if row % 2 else 0)
            while xx < x1:
                r = st * 0.42
                if xx - r > x0 and xx + r < x1 and yy - r > y0 and yy + r < y1:
                    for k in range(5):
                        d.line(art.petal(xx, yy, r * 0.2, r, k * TAU / 5 + row, 0.55), True, 0.75)
                    d.circle(xx, yy, r * 0.2, 0.75)
                xx += st
            yy += st * 0.87
            row += 1
    elif kind == "bricks":
        row = 0
        yy = y0
        bh = s * 0.7
        while yy < y1:
            _add_clipped(d, [(x0, yy), (x1, yy)], box, False, 0.85)
            xx = x0 + (s if row % 2 else 0)
            while xx < x1:
                _add_clipped(d, [(xx, yy), (xx, min(y1, yy + bh))], box, False, 0.85)
                xx += s * 2
            yy += bh
            row += 1


def patchwork(w, h, rng, detail, dna=None):
    fills = (dna or {}).get("fills") or FILLS
    d = Drawing(w, h)
    min_size = min(w, h) * (0.12 + 0.18 * (1 - detail))
    cells = _split((0, 0, w, h), rng, min_size)
    gap = 3 + 3 * (1 - detail)
    last = None
    for (x, y, cw, ch) in cells:
        d.line([(x, y), (x + cw, y), (x + cw, y + ch), (x, y + ch)], True, 1.3)
        if cw < gap * 4 or ch < gap * 4:
            continue
        inner = (x + gap, y + gap, x + cw - gap, y + ch - gap)
        d.line([(inner[0], inner[1]), (inner[2], inner[1]), (inner[2], inner[3]), (inner[0], inner[3])], True, 0.9)
        kind = rng.choice([k for k in fills if k != last] or fills)
        last = kind
        fill_pattern(d, inner, kind, rng, detail)
    return d


# =====================================================================
# Floral doodles (circle packing)
# =====================================================================
def pack_circles(w, h, rng, r_max, r_min, tries=2500, reject=None, margin=2.0):
    circles = []
    r = r_max
    while r >= r_min:
        for _ in range(int(tries / 10)):
            x = rng.uniform(r, w - r)
            y = rng.uniform(r, h - r)
            rr = r * rng.uniform(0.75, 1.0)
            if reject and reject(x, y, rr):
                continue
            if all(math.hypot(x - a, y - b) > rr + c + margin for a, b, c in circles):
                circles.append((x, y, rr))
        r *= 0.8
    return circles


def flower(d, x, y, r, rng, detail, kinds=None):
    kinds = kinds or FLOWER_KINDS
    kind = rng.choice(kinds if detail > 0.3 else ([k for k in kinds if k in ("daisy", "sun")] or ["daisy", "sun"]))
    if kind == "daisy":
        n = rng.choice([5, 6, 8, 10, 12])
        for k in range(n):
            d.line(art.petal(x, y, r * 0.28, r, k * TAU / n, TAU / n * 0.47), True)
        d.circle(x, y, r * 0.28)
        if detail > 0.5:
            for k in range(7):
                ang = k * TAU / 7
                d.dot(x + r * 0.15 * math.cos(ang), y + r * 0.15 * math.sin(ang), max(0.8, r * 0.025))
    elif kind == "layered":
        n = rng.choice([6, 8])
        off = TAU / n / 2
        for k in range(n):
            d.line(art.petal(x, y, r * 0.3, r, k * TAU / n, TAU / n * 0.48), True)
        for k in range(n):
            d.line(art.petal(x, y, r * 0.22, r * 0.66, off + k * TAU / n, TAU / n * 0.4), True, 0.85)
        d.circle(x, y, r * 0.22)
    elif kind == "sun":
        n = rng.choice([12, 16, 20])
        d.circle(x, y, r * 0.5)
        d.circle(x, y, r * 0.3)
        for k in range(n):
            d.line(art.petal(x, y, r * 0.5, r, k * TAU / n, TAU / n * 0.45, 0.35), True, 0.9)
    elif kind == "rose":
        pts = []
        a = 0.0
        while a < TAU * 3.2:
            rr = r * (0.08 + 0.92 * a / (TAU * 3.2))
            wob = 1 + 0.08 * math.sin(a * 5)
            pts.append(polar(x, y, rr * wob, a))
            a += 0.08
        d.line(pts)
        d.circle(x, y, r)
    else:  # spiral
        n = 3
        for k in range(n):
            pts = [polar(x, y, r * t / 40, k * TAU / n + t * 0.16) for t in range(41)]
            d.line(pts)
        d.circle(x, y, r)


def leaf(d, x, y, r, rng):
    a = rng.uniform(0, TAU)
    d.line(art.petal(x - r * math.cos(a) * 0.9, y - r * math.sin(a) * 0.9, 0, r * 1.8, a, 0.5), True)
    p0 = (x - r * math.cos(a) * 0.9, y - r * math.sin(a) * 0.9)
    d.line([p0, (p0[0] + r * 1.5 * math.cos(a), p0[1] + r * 1.5 * math.sin(a))], False, 0.75)


def floral(w, h, rng, detail, reject=None, frame=True, dna=None):
    d = Drawing(w, h)
    r_max = min(w, h) * (0.16 + 0.12 * (1 - detail))
    r_min = r_max * (0.12 if detail > 0.5 else 0.35)
    for (x, y, r) in pack_circles(w, h, rng, r_max, r_min, reject=reject):
        if r > r_max * 0.3:
            flower(d, x, y, r, rng, detail, (dna or {}).get("flowers"))
        elif r > r_max * 0.18:
            leaf(d, x, y, r * 0.6, rng)
        elif detail > 0.5:
            d.circle(x, y, r * 0.5, 0.8)
    if frame:
        d.line([(0, 0), (w, 0), (w, h), (0, h)], True, 1.3)
    return d


# =====================================================================
# Geometric tiles
# =====================================================================
def geometric(w, h, rng, detail, dna=None):
    d = Drawing(w, h)
    box = (0, 0, w, h)
    s = min(w, h) * (0.07 + 0.09 * (1 - detail)) * rng.uniform(0.9, 1.25)
    tile = rng.choice((dna or {}).get("tiles") or ["hex", "square", "triangle"])
    inner = rng.choice(["star", "flower", "nested", "circle"])

    def deco(cx, cy, r, n, rot):
        if inner == "star":
            d_pts = art.star_pts(cx, cy, r * 0.8, r * 0.38, n, rot)
            _add_clipped(d, d_pts, box, True, 0.85)
        elif inner == "flower":
            for k in range(n):
                _add_clipped(d, art.petal(cx, cy, r * 0.12, r * 0.78, rot + k * TAU / n, TAU / n * 0.42), box, True, 0.8)
        elif inner == "nested":
            _add_clipped(d, art.regular_poly(cx, cy, r * 0.62, n, rot + math.pi / n), box, True, 0.85)
            if detail > 0.5:
                _add_clipped(d, art.regular_poly(cx, cy, r * 0.32, n, rot), box, True, 0.8)
        else:
            _add_clipped(d, art.circle_pts(cx, cy, r * 0.6), box, True, 0.85)
            if detail > 0.5:
                _add_clipped(d, art.circle_pts(cx, cy, r * 0.3), box, True, 0.8)

    if tile == "hex":
        dx, dy = s * math.sqrt(3), s * 1.5
        row = 0
        y = 0.0
        while y < h + s:
            x = (dx / 2 if row % 2 else 0)
            while x < w + s:
                _add_clipped(d, art.regular_poly(x, y, s, 6, math.pi / 6), box, True)
                deco(x, y, s * 0.86, 6, math.pi / 6)
                x += dx
            y += dy
            row += 1
    elif tile == "square":
        y = 0.0
        while y < h:
            x = 0.0
            while x < w:
                _add_clipped(d, [(x, y), (x + s * 1.6, y), (x + s * 1.6, y + s * 1.6), (x, y + s * 1.6)], box, True)
                deco(x + s * 0.8, y + s * 0.8, s * 0.8, rng.choice([4, 8]) if detail > 0.6 else 4, math.pi / 4)
                x += s * 1.6
            y += s * 1.6
    else:
        side = s * 2
        th = side * math.sqrt(3) / 2
        row = 0
        y = 0.0
        while y < h:
            x = -side / 2 * (row % 2)
            while x < w + side:
                up = [(x, y), (x + side, y), (x + side / 2, y + th)]
                dn = [(x + side / 2, y + th), (x + side, y), (x + side * 1.5, y + th)]
                for tri in (up, dn):
                    _add_clipped(d, tri, box, True)
                    cx = sum(p[0] for p in tri) / 3
                    cy = sum(p[1] for p in tri) / 3
                    rot = math.pi / 2 if tri is up else -math.pi / 2
                    if inner in ("nested", "circle"):
                        _add_clipped(d, art.inset_poly(tri, th * 0.18) or tri, box, True, 0.85)
                    else:
                        deco(cx, cy, th * 0.33, 3, rot)
                x += side
            y += th
            row += 1
    d.line([(0, 0), (w, 0), (w, h), (0, h)], True, 1.4)
    return d


# =====================================================================
# Kids
# =====================================================================
def kids_shapes(w, h, rng, detail):
    d = Drawing(w, h)
    r_max = min(w, h) * 0.27
    for (x, y, r) in pack_circles(w, h, rng, r_max, r_max * 0.4, tries=1500, margin=8):
        kind = rng.choice(["star", "heart", "flower", "balloon", "circle", "poly"])
        if kind == "star":
            d.line(art.star_pts(x, y, r, r * 0.45, rng.choice([5, 5, 6])), True)
        elif kind == "heart":
            d.line(art.heart_pts(x, y, r * 0.95), True)
        elif kind == "flower":
            for k in range(5):
                d.line(art.petal(x, y, r * 0.3, r, k * TAU / 5, 0.6), True)
            d.circle(x, y, r * 0.3)
        elif kind == "balloon":
            d.line(art.ellipse_pts(x, y + r * 0.2, r * 0.6, r * 0.75), True)
            d.line(art.cubic((x, y - r * 0.55), (x - r * 0.2, y - r * 0.7), (x + r * 0.2, y - r * 0.85), (x, y - r)), False)
        elif kind == "circle":
            d.circle(x, y, r * 0.9)
            d.circle(x, y, r * 0.5)
        else:
            n = rng.choice([3, 4, 6])
            d.line(art.regular_poly(x, y, r * 0.95, n, rng.random()), True)
    return d


# =====================================================================
# Quote pages
# =====================================================================
def quote_page(w, h, quote, seed, detail, font):
    """Big outlined lettering in the middle and a floral/pattern frame around."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from .fonts import wrap
    rng = random.Random(seed)
    tw, th = w * 0.82, h * 0.5
    size = 64
    while size > 18:
        lines = wrap(quote.upper(), font, size, tw)
        if len(lines) * size * 1.12 <= th and all(stringWidth(l, font, size) <= tw for l in lines):
            break
        size -= 2
    lines = wrap(quote.upper(), font, size, tw)
    block_h = len(lines) * size * 1.12
    bx0, bx1 = (w - tw) / 2 - 10, (w + tw) / 2 + 10
    by0, by1 = (h - block_h) / 2 - 16, (h + block_h) / 2 + 10

    def reject(x, y, r):
        return x + r > bx0 and x - r < bx1 and y + r > by0 and y - r < by1

    d = floral(w, h, rng, detail, reject=reject, frame=True)
    y = (h + block_h) / 2 - size * 0.9
    for ln in lines:
        d.text(w / 2, y, ln, font, size, outline=True, wm=1.0)
        y -= size * 1.12
    return d
