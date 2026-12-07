"""Simple, original line-art pictures (closed shapes, easy to color) used for
maze themes, kids' coloring pages and decorations. Each icon fits a square of
size s centred on (cx, cy)."""
import math
import random

from . import art
from .art import Drawing, TAU, polar


def _rect(d, x0, y0, x1, y1, wm=1.0):
    d.line([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, wm)


def flower(d, cx, cy, s):
    r = s * 0.24
    hy = cy + s * 0.12
    d.line(art.cubic((cx, cy - s * 0.48), (cx - s * 0.05, cy - s * 0.2), (cx + s * 0.05, cy - s * 0.05), (cx, hy - r * 0.6)))
    d.line(art.petal(cx, cy - s * 0.3, 0, s * 0.22, math.pi * 0.85, 0.5), True)
    for k in range(6):
        d.line(art.petal(cx, hy, r * 0.45, r * 1.45, k * TAU / 6 + 0.3, 0.5), True)
    d.circle(cx, hy, r * 0.45)


def bee(d, cx, cy, s):
    d.line(art.ellipse_pts(cx - s * 0.1, cy + s * 0.22, s * 0.16, s * 0.24, -0.5), True)
    d.line(art.ellipse_pts(cx + s * 0.12, cy + s * 0.24, s * 0.16, s * 0.24, 0.5), True)
    body = art.ellipse_pts(cx, cy - s * 0.05, s * 0.34, s * 0.22)
    d.line(body, True)
    for dx in (-0.08, 0.06):
        x = cx + s * dx
        h = s * 0.22 * math.sqrt(max(0, 1 - (dx / 0.34) ** 2))
        d.line([(x, cy - s * 0.05 - h * 0.97), (x, cy - s * 0.05 + h * 0.97)])
    d.circle(cx + s * 0.38, cy, s * 0.13)
    d.dot(cx + s * 0.42, cy + s * 0.03, max(0.8, s * 0.02))
    d.line([(cx + s * 0.42, cy + s * 0.12), (cx + s * 0.48, cy + s * 0.28)])
    d.circle(cx + s * 0.49, cy + s * 0.3, s * 0.025)
    d.line([(cx - s * 0.34, cy - s * 0.05), (cx - s * 0.46, cy - s * 0.08)])


def butterfly(d, cx, cy, s):
    for side in (-1, 1):
        d.line(art.ellipse_pts(cx + side * s * 0.2, cy + s * 0.14, s * 0.2, s * 0.25, side * 0.5), True)
        d.line(art.ellipse_pts(cx + side * s * 0.16, cy - s * 0.18, s * 0.13, s * 0.16, -side * 0.4), True)
        d.circle(cx + side * s * 0.22, cy + s * 0.16, s * 0.07, 0.8)
        d.line(art.quad((cx, cy + s * 0.25), (cx + side * s * 0.05, cy + s * 0.42), (cx + side * s * 0.15, cy + s * 0.46)))
    d.line(art.ellipse_pts(cx, cy, s * 0.04, s * 0.26), True)


def sun(d, cx, cy, s):
    d.circle(cx, cy, s * 0.26)
    for k in range(10):
        a = k * TAU / 10
        d.line(art.petal(cx, cy, s * 0.31, s * 0.48, a, 0.18, 0.3), True)


def cloud(d, cx, cy, s):
    pts = []
    bumps = [(-0.28, 0.0, 0.16), (-0.1, 0.12, 0.2), (0.14, 0.1, 0.18), (0.3, -0.02, 0.14)]
    for bx, by, br in bumps:
        pts += art.arc_pts(cx + bx * s, cy + by * s, br * s, math.pi * 1.05, -0.05, 16)[::-1] if False else []
    # simple outline: arcs on top, flat bottom
    top = []
    top += art.arc_pts(cx - 0.28 * s, cy, 0.16 * s, math.pi, math.pi * 0.35, 12)
    top += art.arc_pts(cx - 0.08 * s, cy + 0.1 * s, 0.2 * s, math.pi * 0.85, math.pi * 0.15, 14)
    top += art.arc_pts(cx + 0.16 * s, cy + 0.06 * s, 0.18 * s, math.pi * 0.75, math.pi * 0.05, 12)
    top += art.arc_pts(cx + 0.3 * s, cy - 0.02 * s, 0.14 * s, math.pi * 0.5, -math.pi * 0.5, 12)
    top += [(cx - 0.28 * s, cy - 0.16 * s)]
    top += art.arc_pts(cx - 0.28 * s, cy, 0.16 * s, math.pi * 1.5, math.pi, 8)
    d.line(top, True)


def tree(d, cx, cy, s):
    _rect(d, cx - s * 0.07, cy - s * 0.48, cx + s * 0.07, cy - s * 0.12)
    for bx, by, br in ((0, 0.18, 0.24), (-0.2, 0.0, 0.17), (0.2, 0.0, 0.17)):
        pass
    pts = []
    pts += art.arc_pts(cx - s * 0.2, cy + s * 0.02, s * 0.16, math.pi * 1.4, math.pi * 0.55, 12)
    pts += art.arc_pts(cx, cy + s * 0.22, s * 0.22, math.pi * 1.0, 0.0, 16)
    pts += art.arc_pts(cx + s * 0.2, cy + s * 0.02, s * 0.16, math.pi * 0.45, -math.pi * 0.4, 12)
    d.line(pts, True)
    for ax, ay in ((-0.1, 0.12), (0.12, 0.2), (0.02, -0.02)):
        d.circle(cx + ax * s, cy + ay * s, s * 0.04, 0.8)


def pine(d, cx, cy, s):
    _rect(d, cx - s * 0.06, cy - s * 0.48, cx + s * 0.06, cy - s * 0.36)
    for k, (w, y0, y1) in enumerate(((0.4, -0.36, -0.02), (0.32, -0.12, 0.2), (0.24, 0.08, 0.42))):
        d.line([(cx - w * s, cy + y0 * s), (cx + w * s, cy + y0 * s), (cx, cy + y1 * s)], True)
    d.line(art.star_pts(cx, cy + s * 0.44, s * 0.08, s * 0.035, 5), True)


def house(d, cx, cy, s):
    _rect(d, cx - s * 0.32, cy - s * 0.45, cx + s * 0.32, cy + s * 0.05)
    d.line([(cx - s * 0.42, cy + s * 0.02), (cx, cy + s * 0.42), (cx + s * 0.42, cy + s * 0.02)], True)
    _rect(d, cx - s * 0.08, cy - s * 0.45, cx + s * 0.08, cy - s * 0.15)
    _rect(d, cx - s * 0.26, cy - s * 0.16, cx - s * 0.14, cy - s * 0.04, 0.8)
    _rect(d, cx + s * 0.14, cy - s * 0.16, cx + s * 0.26, cy - s * 0.04, 0.8)
    d.circle(cx, cy + s * 0.18, s * 0.06, 0.8)


def car(d, cx, cy, s):
    body = [(cx - s * 0.46, cy - s * 0.18), (cx + s * 0.46, cy - s * 0.18), (cx + s * 0.46, cy + s * 0.02),
            (cx + s * 0.3, cy + s * 0.06), (cx + s * 0.16, cy + s * 0.26), (cx - s * 0.2, cy + s * 0.26),
            (cx - s * 0.32, cy + s * 0.06), (cx - s * 0.46, cy + s * 0.04)]
    d.line(body, True)
    d.line([(cx - s * 0.16, cy + s * 0.07), (cx - s * 0.08, cy + s * 0.21), (cx + s * 0.13, cy + s * 0.21),
            (cx + s * 0.22, cy + s * 0.07)], True, 0.8)
    for wx in (-0.26, 0.26):
        d.circle(cx + wx * s, cy - s * 0.2, s * 0.11)
        d.circle(cx + wx * s, cy - s * 0.2, s * 0.04, 0.8)


def fish(d, cx, cy, s):
    body = art.ellipse_pts(cx - s * 0.05, cy, s * 0.34, s * 0.22)
    d.line(body, True)
    d.line([(cx + s * 0.26, cy), (cx + s * 0.48, cy + s * 0.2), (cx + s * 0.48, cy - s * 0.2)], True)
    d.circle(cx - s * 0.24, cy + s * 0.06, s * 0.04)
    d.line(art.arc_pts(cx - s * 0.12, cy, s * 0.14, -0.9, 0.9, 10), False, 0.8)
    d.line(art.petal(cx, cy + s * 0.2, 0, s * 0.15, 1.2, 0.5), True, 0.8)


def shell(d, cx, cy, s):
    base = (cx, cy - s * 0.34)
    n = 7
    pts = [base]
    for k in range(n + 1):
        a = math.pi * (0.08 + 0.84 * k / n)
        pts.append(polar(cx, cy - s * 0.12, s * 0.42, math.pi - a))
    d.line(art.arc_pts(cx, cy - s * 0.12, s * 0.42, math.pi * 0.92, math.pi * 0.08, 30) + [base], True)
    for k in range(1, n):
        a = math.pi * (0.08 + 0.84 * k / n)
        d.line([base, polar(cx, cy - s * 0.12, s * 0.42, math.pi - a)], False, 0.8)
    _rect(d, cx - s * 0.08, cy - s * 0.44, cx + s * 0.08, cy - s * 0.34, 0.8)


def starfish(d, cx, cy, s):
    d.line(art.star_pts(cx, cy, s * 0.46, s * 0.2, 5), True)
    for k in range(5):
        d.dot(*polar(cx, cy, s * 0.22, -math.pi / 2 + k * TAU / 5), max(0.8, s * 0.025))


def rocket(d, cx, cy, s):
    body = art.quad((cx - s * 0.13, cy - s * 0.25), (cx - s * 0.2, cy + s * 0.25), (cx, cy + s * 0.48), 12) + \
        art.quad((cx, cy + s * 0.48), (cx + s * 0.2, cy + s * 0.25), (cx + s * 0.13, cy - s * 0.25), 12)[1:]
    d.line(body, True)
    d.circle(cx, cy + s * 0.12, s * 0.07)
    for side in (-1, 1):
        d.line([(cx + side * s * 0.13, cy - s * 0.05), (cx + side * s * 0.28, cy - s * 0.28),
                (cx + side * s * 0.13, cy - s * 0.25)], True)
    d.line([(cx - s * 0.09, cy - s * 0.25), (cx, cy - s * 0.48), (cx + s * 0.09, cy - s * 0.25)], True)


def planet(d, cx, cy, s):
    d.circle(cx, cy, s * 0.26)
    ring = art.ellipse_pts(cx, cy, s * 0.48, s * 0.12, -0.35, 60)
    # only the front part of the ring (below the planet's middle)
    front = [p for p in ring if not (math.hypot(p[0] - cx, p[1] - cy) < s * 0.26 and p[1] > cy - 0.35 * (p[0] - cx))]
    d.line(ring, True, 0.9)
    d.line(art.arc_pts(cx - s * 0.06, cy + s * 0.08, s * 0.07, 0, TAU, 14), True, 0.7)


def moon(d, cx, cy, s):
    outer = art.arc_pts(cx, cy, s * 0.42, math.pi * 0.35, math.pi * 1.65, 40)
    inner = art.arc_pts(cx + s * 0.18, cy, s * 0.34, math.pi * 1.45, math.pi * 0.55, 30)
    d.line(outer + inner, True)


def star(d, cx, cy, s):
    d.line(art.star_pts(cx, cy, s * 0.48, s * 0.21, 5), True)


def heart(d, cx, cy, s):
    d.line(art.heart_pts(cx, cy, s * 0.45), True)


def gift(d, cx, cy, s):
    _rect(d, cx - s * 0.36, cy - s * 0.42, cx + s * 0.36, cy + s * 0.12)
    _rect(d, cx - s * 0.42, cy + s * 0.12, cx + s * 0.42, cy + s * 0.26)
    _rect(d, cx - s * 0.07, cy - s * 0.42, cx + s * 0.07, cy + s * 0.26, 0.8)
    for side in (-1, 1):
        d.line(art.ellipse_pts(cx + side * s * 0.14, cy + s * 0.36, s * 0.14, s * 0.08, side * 0.4), True)


def icecream(d, cx, cy, s):
    d.line([(cx - s * 0.2, cy), (cx + s * 0.2, cy), (cx, cy - s * 0.48)], True)
    d.line([(cx - s * 0.1, cy - s * 0.02), (cx + s * 0.05, cy - s * 0.3)], False, 0.7)
    d.line([(cx + s * 0.1, cy - s * 0.02), (cx - s * 0.05, cy - s * 0.3)], False, 0.7)
    d.circle(cx, cy + s * 0.16, s * 0.2)
    d.circle(cx, cy + s * 0.38, s * 0.07)


def cupcake(d, cx, cy, s):
    d.line([(cx - s * 0.3, cy), (cx + s * 0.3, cy), (cx + s * 0.22, cy - s * 0.42), (cx - s * 0.22, cy - s * 0.42)], True)
    for k in (-0.1, 0.1):
        d.line([(cx + k * s, cy), (cx + k * s * 0.8, cy - s * 0.42)], False, 0.7)
    top = art.arc_pts(cx, cy, s * 0.34, math.pi, 0, 24)
    d.line(top + [(cx - s * 0.34, cy)], True)
    d.circle(cx, cy + s * 0.4, s * 0.07)


def apple(d, cx, cy, s):
    pts = art.arc_pts(cx - s * 0.13, cy, s * 0.3, math.pi * 0.45, math.pi * 1.6, 24) + \
        art.arc_pts(cx + s * 0.13, cy, s * 0.3, math.pi * 1.4, math.pi * 2.55, 24)
    d.line(pts, True)
    d.line([(cx, cy + s * 0.24), (cx + s * 0.04, cy + s * 0.44)])
    d.line(art.petal(cx + s * 0.04, cy + s * 0.34, 0, s * 0.2, 0.4, 0.55), True, 0.8)


def snowflake(d, cx, cy, s):
    for k in range(6):
        a = k * TAU / 6
        p0, p1 = (cx, cy), polar(cx, cy, s * 0.46, a)
        d.line([p0, p1])
        for t in (0.55, 0.78):
            m = polar(cx, cy, s * 0.46 * t, a)
            for side in (-1, 1):
                d.line([m, polar(m[0], m[1], s * 0.13, a + side * 0.7)], False, 0.8)


def balloon(d, cx, cy, s):
    d.line(art.ellipse_pts(cx, cy + s * 0.12, s * 0.26, s * 0.32), True)
    d.line([(cx - s * 0.05, cy - s * 0.24), (cx + s * 0.05, cy - s * 0.24), (cx, cy - s * 0.19)], True)
    d.line(art.cubic((cx, cy - s * 0.24), (cx - s * 0.1, cy - s * 0.32), (cx + s * 0.1, cy - s * 0.4), (cx, cy - s * 0.48)))


def cat(d, cx, cy, s):
    """A friendly generic cat face."""
    head = art.ellipse_pts(cx, cy - s * 0.05, s * 0.36, s * 0.3)
    d.line(head, True)
    for side in (-1, 1):
        d.line([(cx + side * s * 0.12, cy + s * 0.22), (cx + side * s * 0.3, cy + s * 0.42),
                (cx + side * s * 0.33, cy + s * 0.1)], True)
        d.circle(cx + side * s * 0.13, cy + s * 0.02, s * 0.05)
        for k in (-1, 1):
            d.line([(cx + side * s * 0.12, cy - s * 0.12), (cx + side * s * 0.42, cy - s * 0.1 + k * s * 0.05)], False, 0.7)
    d.line([(cx - s * 0.04, cy - s * 0.08), (cx + s * 0.04, cy - s * 0.08), (cx, cy - s * 0.13)], True)
    d.line(art.arc_pts(cx - s * 0.05, cy - s * 0.13, s * 0.05, math.pi, TAU, 8))
    d.line(art.arc_pts(cx + s * 0.05, cy - s * 0.13, s * 0.05, math.pi, TAU, 8))


def dog(d, cx, cy, s):
    """A friendly generic puppy face."""
    d.line(art.ellipse_pts(cx, cy - s * 0.02, s * 0.3, s * 0.32), True)
    for side in (-1, 1):
        d.line(art.ellipse_pts(cx + side * s * 0.34, cy + s * 0.02, s * 0.1, s * 0.24, side * 0.3), True)
        d.circle(cx + side * s * 0.12, cy + s * 0.06, s * 0.045)
    d.line(art.ellipse_pts(cx, cy - s * 0.12, s * 0.08, s * 0.05), True)
    d.line(art.arc_pts(cx, cy - s * 0.2, s * 0.1, math.pi * 1.15, math.pi * 1.85, 10))


def bone(d, cx, cy, s):
    pts = []
    pts += art.arc_pts(cx - s * 0.34, cy + s * 0.08, s * 0.1, -0.3, math.pi * 1.1, 12)[::-1]
    d.circle(cx - s * 0.36, cy + s * 0.08, s * 0.1)
    d.circle(cx - s * 0.36, cy - s * 0.08, s * 0.1)
    d.circle(cx + s * 0.36, cy + s * 0.08, s * 0.1)
    d.circle(cx + s * 0.36, cy - s * 0.08, s * 0.1)
    _rect(d, cx - s * 0.32, cy - s * 0.07, cx + s * 0.32, cy + s * 0.07)


def treasure(d, cx, cy, s):
    _rect(d, cx - s * 0.4, cy - s * 0.36, cx + s * 0.4, cy + s * 0.06)
    lid = art.arc_pts(cx, cy + s * 0.06, s * 0.4, 0, math.pi, 24)
    d.line(lid, True)
    _rect(d, cx - s * 0.07, cy - s * 0.06, cx + s * 0.07, cy + s * 0.12, 0.8)
    d.line([(cx - s * 0.4, cy - s * 0.15), (cx + s * 0.4, cy - s * 0.15)], False, 0.8)


def ship(d, cx, cy, s):
    d.line([(cx - s * 0.46, cy - s * 0.12), (cx + s * 0.46, cy - s * 0.12), (cx + s * 0.32, cy - s * 0.38),
            (cx - s * 0.32, cy - s * 0.38)], True)
    d.line([(cx, cy - s * 0.12), (cx, cy + s * 0.46)])
    d.line([(cx + s * 0.03, cy - s * 0.04), (cx + s * 0.36, cy - s * 0.04), (cx + s * 0.03, cy + s * 0.4)], True)
    d.line([(cx - s * 0.03, cy + s * 0.04), (cx - s * 0.26, cy + s * 0.04), (cx - s * 0.03, cy + s * 0.34)], True)


ICONS = {
    "flower": flower, "bee": bee, "butterfly": butterfly, "sun": sun, "cloud": cloud, "tree": tree, "pine": pine,
    "house": house, "car": car, "fish": fish, "shell": shell, "starfish": starfish, "rocket": rocket,
    "planet": planet, "moon": moon, "star": star, "heart": heart, "gift": gift, "icecream": icecream,
    "cupcake": cupcake, "apple": apple, "snowflake": snowflake, "balloon": balloon, "cat": cat, "dog": dog,
    "bone": bone, "treasure": treasure, "ship": ship,
}

# maze themes: start picture, goal picture, decorations, prompt
THEMES = {
    "garden": ("bee", "flower", ["butterfly", "sun", "flower", "tree", "cloud"],
               "Help the bee find the flower!"),
    "space": ("rocket", "planet", ["star", "moon", "star", "planet"], "Fly the rocket to the planet!"),
    "ocean": ("fish", "shell", ["starfish", "fish", "shell"], "Help the fish swim home!"),
    "pets": ("dog", "bone", ["cat", "heart", "house", "bone"], "Help the puppy find the bone!"),
    "treats": ("heart", "icecream", ["cupcake", "apple", "icecream", "balloon"], "Find the way to the ice cream!"),
    "holiday": ("star", "gift", ["pine", "snowflake", "gift", "star"], "Bring the star to the gift!"),
    "road": ("car", "house", ["tree", "cloud", "sun", "pine"], "Drive the car home!"),
    "pirate": ("ship", "treasure", ["fish", "starfish", "cloud", "sun"], "Sail to the treasure!"),
}
THEME_NAMES = {"none": "No theme", "garden": "Garden (bee & flower)", "space": "Space (rocket & planet)",
               "ocean": "Ocean (fish & shell)", "pets": "Pets (puppy & bone)", "treats": "Treats (ice cream)",
               "holiday": "Holiday (star & gift)", "road": "Road trip (car & house)",
               "pirate": "Pirates (ship & treasure)", "mixed": "Mixed themes"}


def draw_icon(d, name, cx, cy, s):
    ICONS.get(name, star)(d, cx, cy, s)


def kids_objects_page(w, h, seed, detail=0.2):
    """Kids' coloring page: a few big friendly pictures."""
    from .coloring import pack_circles
    rng = random.Random(seed)
    d = Drawing(w, h)
    names = list(ICONS)
    r_max = min(w, h) * (0.25 if detail < 0.35 else 0.19)
    for (x, y, r) in pack_circles(w, h, rng, r_max, r_max * 0.5, tries=2500, margin=12):
        draw_icon(d, rng.choice(names), x, y, r * 2.0)
    return d
