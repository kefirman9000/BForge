"""Puzzle generators (word search, sudoku, mazes) and their drawing code."""
import random
import string

from reportlab.pdfbase.pdfmetrics import stringWidth

from . import fonts

# =====================================================================
# Word search
# =====================================================================
DIRS_EASY = [(1, 0), (0, -1)]
DIRS_MED = DIRS_EASY + [(1, -1), (1, 1)]
DIRS_HARD = DIRS_MED + [(-1, 0), (0, 1), (-1, 1), (-1, -1)]


def clean_word(w):
    return "".join(ch for ch in w.upper() if ch in string.ascii_uppercase)


def word_search(words, size, rng, difficulty="medium"):
    dirs = {"beginner": DIRS_EASY, "easy": DIRS_EASY, "medium": DIRS_MED}.get(difficulty, DIRS_HARD)
    words = [clean_word(w) for w in words]
    words = [w for w in dict.fromkeys(words) if 3 <= len(w) <= size]
    words.sort(key=len, reverse=True)
    grid = [[None] * size for _ in range(size)]
    placed = []
    for w in words:
        ok = False
        for _ in range(400):
            dx, dy = rng.choice(dirs)
            x = rng.randrange(size)
            y = rng.randrange(size)
            ex, ey = x + dx * (len(w) - 1), y + dy * (len(w) - 1)
            if not (0 <= ex < size and 0 <= ey < size):
                continue
            if all(grid[y + dy * i][x + dx * i] in (None, ch) for i, ch in enumerate(w)):
                for i, ch in enumerate(w):
                    grid[y + dy * i][x + dx * i] = ch
                placed.append((w, x, y, dx, dy))
                ok = True
                break
        if not ok:
            continue
    for y in range(size):
        for x in range(size):
            if grid[y][x] is None:
                grid[y][x] = rng.choice(string.ascii_uppercase)
    return grid, placed


def draw_word_search(c, box, title, grid, placed, answers=False, font_fam="Fira"):
    x0, y0, w, h = box
    n = len(grid)
    bold = fonts.bold(font_fam)
    reg = fonts.regular(font_fam)
    c.setFillColorRGB(0, 0, 0)
    ts = fonts.fit_size(title, bold, w, 26)
    c.setFont(bold, ts)
    c.drawCentredString(x0 + w / 2, y0 + h - ts, title)
    # word list area below grid
    words = sorted(p[0] for p in placed)
    cols = 3 if n >= 13 else 2
    rows = (len(words) + cols - 1) // cols
    list_h = rows * 16 + 10
    gsize = min(w, h - ts - 20 - list_h)
    cell = gsize / n
    gx = x0 + (w - gsize) / 2
    gy = y0 + h - ts - 14 - gsize
    c.setLineWidth(1.2)
    c.roundRect(gx - 6, gy - 6, gsize + 12, gsize + 12, 6, stroke=1, fill=0)
    fs = cell * 0.62
    c.setFont(bold, fs)
    for r in range(n):
        for col in range(n):
            cx = gx + col * cell + cell / 2
            cy = gy + gsize - r * cell - cell / 2 - fs * 0.35
            c.drawCentredString(cx, cy, grid[r][col])
    if answers:
        c.setLineWidth(max(0.8, cell * 0.05))
        c.setStrokeColorRGB(0.25, 0.25, 0.25)
        for (wd, x, y, dx, dy) in placed:
            ax = gx + x * cell + cell / 2
            ay = gy + gsize - y * cell - cell / 2
            bx = gx + (x + dx * (len(wd) - 1)) * cell + cell / 2
            by = gy + gsize - (y + dy * (len(wd) - 1)) * cell - cell / 2
            _capsule(c, ax, ay, bx, by, cell * 0.42)
        c.setStrokeColorRGB(0, 0, 0)
    # word list
    c.setFont(reg, 11)
    colw = w / cols
    for i, wd in enumerate(words):
        cx = x0 + (i // rows) * colw + 12
        cy = gy - 24 - (i % rows) * 16
        c.rect(cx, cy - 1, 8, 8, stroke=1, fill=0)
        c.drawString(cx + 14, cy, wd)


def _capsule(c, ax, ay, bx, by, r):
    import math
    a = math.atan2(by - ay, bx - ax)
    p = c.beginPath()
    n = 10
    pts = []
    for i in range(n + 1):
        t = a + math.pi / 2 + math.pi * i / n
        pts.append((ax + r * math.cos(t), ay + r * math.sin(t)))
    for i in range(n + 1):
        t = a - math.pi / 2 + math.pi * i / n
        pts.append((bx + r * math.cos(t), by + r * math.sin(t)))
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    c.drawPath(p, stroke=1, fill=0)


# =====================================================================
# Sudoku
# =====================================================================
def _candidates(g, i):
    r, c = divmod(i, 9)
    used = set(g[r * 9:(r + 1) * 9]) | set(g[c::9])
    br, bc = r // 3 * 3, c // 3 * 3
    for rr in range(br, br + 3):
        used |= set(g[rr * 9 + bc: rr * 9 + bc + 3])
    return [v for v in range(1, 10) if v not in used]


def _solve(g, rng=None, limit=2):
    """Counts solutions up to limit; fills g with the first one found."""
    count = 0
    first = None

    def rec():
        nonlocal count, first
        best, best_c = -1, None
        for i in range(81):
            if g[i] == 0:
                cand = _candidates(g, i)
                if not cand:
                    return
                if best_c is None or len(cand) < len(best_c):
                    best, best_c = i, cand
                    if len(cand) == 1:
                        break
        if best < 0:
            count += 1
            if first is None:
                first = g[:]
            return
        if rng:
            rng.shuffle(best_c)
        for v in best_c:
            g[best] = v
            rec()
            if count >= limit:
                g[best] = 0
                return
        g[best] = 0

    rec()
    return count, first


GIVENS = {"beginner": 46, "easy": 40, "medium": 32, "hard": 27, "expert": 24}


def sudoku(rng, difficulty="medium", givens=None):
    g = [0] * 81
    _, sol = _solve(g, rng, 1)
    puzzle = sol[:]
    order = list(range(81))
    rng.shuffle(order)
    target = givens or GIVENS.get(difficulty, 32)
    filled = 81
    for i in order:
        if filled <= target:
            break
        keep = puzzle[i]
        puzzle[i] = 0
        cnt, _ = _solve(puzzle[:], None, 2)
        if cnt != 1:
            puzzle[i] = keep
        else:
            filled -= 1
    return puzzle, sol


def draw_sudoku(c, x, y, size, puzzle, solution=None, label=None, font_fam="Fira"):
    cell = size / 9
    bold = fonts.bold(font_fam)
    reg = fonts.regular(font_fam)
    if label:
        c.setFont(bold, 12)
        c.drawString(x, y + size + 6, label)
    for i in range(10):
        c.setLineWidth(2.0 if i % 3 == 0 else 0.6)
        c.line(x + i * cell, y, x + i * cell, y + size)
        c.line(x, y + i * cell, x + size, y + i * cell)
    fs = cell * 0.58
    for i in range(81):
        r, col = divmod(i, 9)
        v = puzzle[i]
        cx = x + col * cell + cell / 2
        cy = y + size - r * cell - cell / 2 - fs * 0.35
        if v:
            c.setFont(bold, fs)
            c.setFillColorRGB(0, 0, 0)
            c.drawCentredString(cx, cy, str(v))
        elif solution:
            c.setFont(reg, fs)
            c.setFillColorRGB(0.45, 0.45, 0.45)
            c.drawCentredString(cx, cy, str(solution[i]))
    c.setFillColorRGB(0, 0, 0)


# =====================================================================
# Maze
# =====================================================================
def maze(cols, rows, rng):
    """Returns walls as a set of cell edges: cell (x,y) has dict of open dirs."""
    open_ = {(x, y): set() for x in range(cols) for y in range(rows)}
    stack = [(0, 0)]
    seen = {(0, 0)}
    while stack:
        x, y = stack[-1]
        nbrs = [(x + dx, y + dy, d, od) for dx, dy, d, od in
                ((1, 0, "E", "W"), (-1, 0, "W", "E"), (0, 1, "S", "N"), (0, -1, "N", "S"))
                if 0 <= x + dx < cols and 0 <= y + dy < rows and (x + dx, y + dy) not in seen]
        if not nbrs:
            stack.pop()
            continue
        nx, ny, d, od = rng.choice(nbrs)
        open_[(x, y)].add(d)
        open_[(nx, ny)].add(od)
        seen.add((nx, ny))
        stack.append((nx, ny))
    return open_


def maze_solution(open_, cols, rows):
    from collections import deque
    start, end = (0, 0), (cols - 1, rows - 1)
    prev = {start: None}
    q = deque([start])
    step = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}
    while q:
        cur = q.popleft()
        if cur == end:
            break
        for d in open_[cur]:
            nx, ny = cur[0] + step[d][0], cur[1] + step[d][1]
            if (nx, ny) not in prev:
                prev[(nx, ny)] = cur
                q.append((nx, ny))
    path = []
    cur = end
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return path[::-1]


def draw_maze(c, box, cols, rows, open_, title=None, solution=None, lw=1.6, font_fam="Fira"):
    x0, y0, w, h = box
    top = h
    if title:
        bold = fonts.bold(font_fam)
        ts = fonts.fit_size(title, bold, w, 24)
        c.setFont(bold, ts)
        c.drawCentredString(x0 + w / 2, y0 + h - ts, title)
        top = h - ts - 16
    cell = min(w / cols, (top - 20) / rows)
    mw, mh = cell * cols, cell * rows
    mx = x0 + (w - mw) / 2
    my = y0 + (top - mh) / 2
    c.setLineWidth(lw)
    c.setLineCap(1)
    for (x, y), dirs in open_.items():
        px = mx + x * cell
        py = my + mh - (y + 1) * cell
        if "N" not in dirs and not (x == 0 and y == 0):
            c.line(px, py + cell, px + cell, py + cell)
        if "W" not in dirs:
            c.line(px, py, px, py + cell)
        if y == rows - 1 and "S" not in dirs:
            c.line(px, py, px + cell, py)
        if x == cols - 1 and "E" not in dirs and not (y == rows - 1):
            c.line(px + cell, py, px + cell, py + cell)
    # start / finish markers
    c.setFont(fonts.bold(font_fam), max(8, min(14, cell * 0.6)))
    c.drawCentredString(mx + cell / 2, my + mh + 4, "START")
    c.drawCentredString(mx + mw + 0, my - 14, "FINISH")
    if solution:
        c.setStrokeColorRGB(0.45, 0.45, 0.45)
        c.setLineWidth(max(1.0, cell * 0.22))
        p = c.beginPath()
        for i, (x, y) in enumerate(solution):
            px = mx + x * cell + cell / 2
            py = my + mh - y * cell - cell / 2
            (p.moveTo if i == 0 else p.lineTo)(px, py)
        c.drawPath(p, stroke=1, fill=0)
        c.setStrokeColorRGB(0, 0, 0)


# built-in themed word lists (used when no AI is available)
WORD_LISTS = {
    "Animals": "elephant giraffe zebra lion tiger monkey panda koala kangaroo dolphin whale penguin otter beaver "
               "rabbit squirrel hedgehog leopard cheetah rhino hippo camel llama parrot flamingo",
    "Fruits": "apple banana cherry grape lemon mango orange papaya peach pear plum kiwi melon lime apricot fig "
              "guava coconut berry raspberry strawberry blueberry pineapple",
    "Ocean": "wave coral reef shark whale tide shell crab starfish seaweed dolphin octopus squid lobster anchor "
             "harbor island current sailor beach",
    "Space": "planet comet galaxy orbit rocket meteor nebula star moon saturn jupiter mars venus mercury neptune "
             "uranus asteroid telescope astronaut gravity",
    "Garden": "flower tulip rose daisy lily seed soil spade rake hose bloom petal stem leaf root sprout compost "
              "shovel orchid sunflower violet",
    "Kitchen": "spoon fork knife plate bowl oven stove kettle whisk ladle pan pot spatula grater blender toaster "
               "napkin cup mug teapot",
    "Sports": "soccer tennis hockey golf rugby cricket boxing rowing skiing surfing cycling baseball football "
              "archery fencing karate judo volleyball badminton",
    "Weather": "rain snow sleet hail storm thunder lightning cloud sunshine breeze wind fog mist frost rainbow "
               "drizzle tornado blizzard humid forecast",
    "Music": "piano guitar violin drum flute trumpet harp cello melody rhythm tempo chord note scale choir "
             "concert banjo tuba clarinet saxophone",
    "Holidays": "candle gift party parade feast lantern ribbon wreath sparkle cookies music dance family friends "
                "travel picnic fireworks garland treats",
}


# =====================================================================
# Word scramble
# =====================================================================
def scramble(words, rng):
    out = []
    for w in words:
        w = clean_word(w)
        if len(w) < 3:
            continue
        letters = list(w)
        for _ in range(10):
            rng.shuffle(letters)
            if "".join(letters) != w:
                break
        out.append(("".join(letters), w))
    return out


def draw_scramble(c, box, title, pairs, answers=False, font_fam="Fira"):
    x0, y0, w, h = box
    bold, reg = fonts.bold(font_fam), fonts.regular(font_fam)
    ts = fonts.fit_size(title, bold, w, 24 if not answers else 14)
    c.setFont(bold, ts)
    c.drawCentredString(x0 + w / 2, y0 + h - ts, title)
    n = max(1, len(pairs))
    row = min(58 if not answers else 16, (h - ts - 30) / n)
    fs = min(24 if not answers else 9, row * 0.5)
    y = y0 + h - ts - 20 - row * 0.6
    for i, (sc, w_) in enumerate(pairs):
        c.setFont(bold, fs)
        c.drawString(x0 + 6, y, f"{i + 1}.   {'  '.join(sc)}")
        if answers:
            c.setFont(reg, fs)
            c.drawString(x0 + w * 0.55, y, w_)
        else:
            c.setLineWidth(0.6)
            c.line(x0 + w * 0.55, y - 2, x0 + w - 6, y - 2)
        y -= row


# =====================================================================
# Experience levels
# =====================================================================
LEVELS = {"beginner": "Beginner (ages 3-5)", "easy": "Easy (ages 6-8)", "medium": "Medium",
          "hard": "Hard", "expert": "Expert"}
LEVEL_SETTINGS = {
    #            maze cols, ws grid, ws dirs,  ws words, sudoku givens, crossword words, scramble len, maze line
    "beginner": dict(maze=6, grid=9, dirs="easy", words=6, givens=46, cross=6, scr=(3, 5), lw=4.0, rings=4),
    "easy": dict(maze=10, grid=12, dirs="easy", words=10, givens=40, cross=9, scr=(3, 6), lw=2.6, rings=6),
    "medium": dict(maze=18, grid=15, dirs="medium", words=15, givens=32, cross=13, scr=(4, 8), lw=1.8, rings=10),
    "hard": dict(maze=28, grid=17, dirs="hard", words=18, givens=27, cross=17, scr=(5, 10), lw=1.3, rings=15),
    "expert": dict(maze=40, grid=20, dirs="hard", words=22, givens=24, cross=20, scr=(6, 12), lw=1.0, rings=22),
}


def level(name):
    return LEVEL_SETTINGS.get(name, LEVEL_SETTINGS["medium"])


# =====================================================================
# Shaped grid mazes (always solvable: perfect maze over one connected region)
# =====================================================================
MAZE_SHAPES = {"rect": "Rectangle", "circle": "Round (circular rings)", "disc": "Circle (grid)",
               "heart": "Heart", "star": "Star", "hexagon": "Hexagon", "diamond": "Diamond",
               "triangle": "Triangle", "mixed": "Mixed shapes"}


def _shape_poly(shape):
    """Outline in a unit box (0..1, y up)."""
    from . import art
    import math as m
    if shape == "heart":
        return [((x + 0.5) * 1.0, (y + 0.48) * 1.0) for x, y in art.heart_pts(0, 0, 0.5, 120)]
    if shape == "star":
        return art.star_pts(0.5, 0.47, 0.53, 0.25, 5)
    if shape == "hexagon":
        return art.regular_poly(0.5, 0.5, 0.52, 6, m.pi / 6)
    if shape == "diamond":
        return [(0.5, 0.0), (1.0, 0.5), (0.5, 1.0), (0.0, 0.5)]
    if shape == "triangle":
        return [(0.0, 0.03), (1.0, 0.03), (0.5, 0.98)]
    if shape == "disc":
        return art.circle_pts(0.5, 0.5, 0.5, 90)
    return None


def shape_mask(shape, cols, rows):
    """Set of (x, y) cells (y=0 is the top row) inside the shape, largest
    4-connected region only."""
    from .art import point_in_poly
    poly = _shape_poly(shape)
    cells = set()
    for y in range(rows):
        for x in range(cols):
            if poly is None:
                cells.add((x, y))
                continue
            px, py = (x + 0.5) / cols, 1 - (y + 0.5) / rows
            if point_in_poly(px, py, poly):
                cells.add((x, y))
    # keep the largest connected region
    best, seen = set(), set()
    for c in cells:
        if c in seen:
            continue
        comp, stack = set(), [c]
        seen.add(c)
        while stack:
            cx, cy = stack.pop()
            comp.add((cx, cy))
            for n in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if n in cells and n not in seen:
                    seen.add(n)
                    stack.append(n)
        if len(comp) > len(best):
            best = comp
    return best


STEP = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}
OPP = {"E": "W", "W": "E", "N": "S", "S": "N"}


def shaped_maze(shape, cols, rows, rng):
    """Returns dict(cells, open, start, end, path). start opens to the top
    (N), end opens to the bottom (S)."""
    # pointy shapes need enough cells to read as the shape
    min_cols = {"star": 13, "triangle": 9, "heart": 8, "diamond": 7, "hexagon": 6, "disc": 6}.get(shape, 0)
    if cols < min_cols:
        rows = max(rows, int(rows * min_cols / cols))
        cols = min_cols
    cells = shape_mask(shape, cols, rows)
    if len(cells) < 4:
        cells = shape_mask("rect", cols, rows)
    top = min(y for x, y in cells)
    bot = max(y for x, y in cells)
    tops = sorted(x for x, y in cells if y == top)
    bots = sorted(x for x, y in cells if y == bot)
    start = (tops[len(tops) // 2], top) if shape != "rect" else (0, 0)
    end = (bots[len(bots) // 2], bot) if shape != "rect" else (cols - 1, rows - 1)
    open_ = {c: set() for c in cells}
    stack, seen = [start], {start}
    while stack:
        x, y = stack[-1]
        nbrs = [(x + dx, y + dy, d) for d, (dx, dy) in STEP.items()
                if (x + dx, y + dy) in cells and (x + dx, y + dy) not in seen]
        if not nbrs:
            stack.pop()
            continue
        nx, ny, d = rng.choice(nbrs)
        open_[(x, y)].add(d)
        open_[(nx, ny)].add(OPP[d])
        seen.add((nx, ny))
        stack.append((nx, ny))
    path = _bfs(open_, start, end)
    # every cell must be reachable and the goal must be reachable
    assert len(seen) == len(cells) and path and path[-1] == end, "maze not solvable"
    return {"cells": cells, "open": open_, "start": start, "end": end, "path": path, "cols": cols, "rows": rows,
            "shape": shape}


def _bfs(open_, start, end):
    from collections import deque
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if cur == end:
            break
        for d in open_[cur]:
            n = (cur[0] + STEP[d][0], cur[1] + STEP[d][1])
            if n not in prev:
                prev[n] = cur
                q.append(n)
    if end not in prev:
        return None
    out, cur = [], end
    while cur is not None:
        out.append(cur)
        cur = prev[cur]
    return out[::-1]


def draw_shaped_maze(c, x0, y0, w, h, mz, lw=1.6, solution=False):
    """Fits the maze into the box; returns (cell, mx, my, start_xy, end_xy) in points."""
    cols, rows = mz["cols"], mz["rows"]
    cell = min(w / cols, h / rows)
    mw, mh = cell * cols, cell * rows
    mx, my = x0 + (w - mw) / 2, y0 + (h - mh) / 2
    cells, open_ = mz["cells"], mz["open"]
    c.setLineWidth(lw)
    c.setLineCap(1)

    def px(x):
        return mx + x * cell

    def py(y):
        return my + mh - y * cell

    for (x, y) in cells:
        o = open_[(x, y)]
        # north
        if "N" not in o and not ((x, y) == mz["start"]):
            c.line(px(x), py(y), px(x + 1), py(y))
        if "W" not in o:
            c.line(px(x), py(y), px(x), py(y + 1))
        if (x + 1, y) not in cells:
            c.line(px(x + 1), py(y), px(x + 1), py(y + 1))
        if (x, y + 1) not in cells and (x, y) != mz["end"]:
            c.line(px(x), py(y + 1), px(x + 1), py(y + 1))
    s, e = mz["start"], mz["end"]
    sxy = (px(s[0] + 0.5), py(s[1]))
    exy = (px(e[0] + 0.5), py(e[1] + 1))
    if solution:
        c.saveState()
        c.setStrokeColorRGB(0.45, 0.45, 0.45)
        c.setLineWidth(max(1.0, cell * 0.25))
        p = c.beginPath()
        p.moveTo(sxy[0], sxy[1] + cell * 0.3)
        for (x, y) in mz["path"]:
            p.lineTo(px(x + 0.5), py(y + 0.5))
        p.lineTo(exy[0], exy[1] - cell * 0.3)
        c.drawPath(p, stroke=1, fill=0)
        c.restoreState()
    return cell, sxy, exy


# =====================================================================
# Circular (theta) maze: start on the rim, finish in the centre
# =====================================================================
def theta_maze(rings, rng):
    counts = [1]
    first = 6 if rings < 8 else 8
    for r in range(1, rings + 1):
        if r == 1:
            counts.append(first)
            continue
        prev = counts[-1]
        # split cells when they get twice as wide as they are deep
        counts.append(prev * 2 if (2 * 3.14159 * r) / prev > 1.9 else prev)
    cells = [(r, i) for r in range(rings + 1) for i in range(counts[r])]

    def parent(r, i):
        return (r - 1, i * counts[r - 1] // counts[r]) if r > 1 else (0, 0)

    def nbrs(r, i):
        out = []
        if r > 0:
            n = counts[r]
            if n > 1:
                out += [(r, (i + 1) % n), (r, (i - 1) % n)]
            out.append(parent(r, i))
        if r < rings:
            out += [(r + 1, j) for j in range(counts[r + 1]) if parent(r + 1, j) == (r, i)]
        return out

    links = {c: set() for c in cells}
    start = (rings, rng.randrange(counts[rings]))
    stack, seen = [start], {start}
    while stack:
        cur = stack[-1]
        cand = [n for n in nbrs(*cur) if n not in seen]
        if not cand:
            stack.pop()
            continue
        n = rng.choice(cand)
        links[cur].add(n)
        links[n].add(cur)
        seen.add(n)
        stack.append(n)
    # path start -> centre
    from collections import deque
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        for n in links[cur]:
            if n not in prev:
                prev[n] = cur
                q.append(n)
    assert len(seen) == len(cells) and (0, 0) in prev, "maze not solvable"
    path, cur = [], (0, 0)
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return {"rings": rings, "counts": counts, "links": links, "start": start, "path": path[::-1], "shape": "circle"}


def draw_theta_maze(c, cx, cy, R, mz, lw=1.6, solution=False):
    import math as m
    rings, counts, links = mz["rings"], mz["counts"], mz["links"]
    dr = R / (rings + 0.5)
    c.setLineWidth(lw)
    c.setLineCap(1)

    def rad(r):
        return dr * (r + 0.5) if r > 0 else 0

    def arc(r_, a0, a1):
        n = max(3, int(abs(a1 - a0) * r_ / 4))
        p = c.beginPath()
        for k in range(n + 1):
            a = a0 + (a1 - a0) * k / n
            (p.moveTo if k == 0 else p.lineTo)(cx + r_ * m.cos(a), cy + r_ * m.sin(a))
        c.drawPath(p, stroke=1, fill=0)

    for r in range(1, rings + 1):
        n = counts[r]
        for i in range(n):
            a0, a1 = m.tau * i / n, m.tau * (i + 1) / n
            inner = rad(r) - dr / 2 if r > 1 else dr * 0.5 + dr * 0.0
            r_in = dr * (r - 0.5) + dr * 0.5 if False else dr * r
            # inner wall unless linked to the parent cell
            par = (r - 1, i * counts[r - 1] // n) if r > 1 else (0, 0)
            if par not in links[(r, i)]:
                arc(dr * r, a0, a1)
            # radial wall on the a0 side unless linked to the previous cell
            prv = (r, (i - 1) % n)
            if prv not in links[(r, i)] and n > 1:
                c.line(cx + dr * r * m.cos(a0), cy + dr * r * m.sin(a0),
                       cx + dr * (r + 1) * m.cos(a0), cy + dr * (r + 1) * m.sin(a0))
    # outer rim with the entrance gap
    s_r, s_i = mz["start"]
    n = counts[rings]
    ga0, ga1 = m.tau * s_i / n, m.tau * (s_i + 1) / n
    arc(dr * (rings + 1), ga1, ga0 + m.tau)
    entry = ((ga0 + ga1) / 2)
    exy = (cx + dr * (rings + 1) * m.cos(entry), cy + dr * (rings + 1) * m.sin(entry))
    if solution:
        c.saveState()
        c.setStrokeColorRGB(0.45, 0.45, 0.45)
        c.setLineWidth(max(1.0, dr * 0.25))
        p = c.beginPath()
        p.moveTo(*exy)
        for (r, i) in mz["path"]:
            if r == 0:
                p.lineTo(cx, cy)
            else:
                a = m.tau * (i + 0.5) / counts[r]
                p.lineTo(cx + dr * (r + 0.5) * m.cos(a), cy + dr * (r + 0.5) * m.sin(a))
        c.drawPath(p, stroke=1, fill=0)
        c.restoreState()
    return dr, exy, (cx, cy), entry


# =====================================================================
# Crosswords (free-form "criss-cross" layout, every word crosses another)
# =====================================================================
def crossword(entries, rng, max_size=15, attempts=40):
    """entries: list of (word, clue). Returns dict or None."""
    pool = []
    seen = set()
    for w, clue in entries:
        cw = clean_word(w)
        if 3 <= len(cw) <= max_size and cw not in seen and clue:
            seen.add(cw)
            pool.append((cw, str(clue).strip()))
    best = None
    for _ in range(attempts):
        order = pool[:]
        rng.shuffle(order)
        order.sort(key=lambda e: -len(e[0]) + rng.random() * 3)
        res = _cross_try(order, rng, max_size)
        if res and not crossword_valid(res):
            res = None
        if res and (best is None or len(res["words"]) > len(best["words"]) or
                    (len(res["words"]) == len(best["words"]) and res["w"] * res["h"] < best["w"] * best["h"])):
            best = res
        if best and len(best["words"]) == len(pool):
            break
    return best


def crossword_valid(cw):
    """Every horizontal/vertical run of 2+ letters must be exactly one placed
    word, and every placed word must read correctly from the grid."""
    cells = cw["cells"]
    words = {(p["x"], p["y"], p["dir"]): p["word"] for p in cw["words"]}
    for p in cw["words"]:
        dx, dy = (1, 0) if p["dir"] == "A" else (0, 1)
        if "".join(cells.get((p["x"] + dx * i, p["y"] + dy * i), "?") for i in range(len(p["word"]))) != p["word"]:
            return False
    for d, (dx, dy) in (("A", (1, 0)), ("D", (0, 1))):
        for (x, y) in cells:
            if (x - dx, y - dy) in cells:
                continue
            run = ""
            while (x + dx * len(run), y + dy * len(run)) in cells:
                run += cells[(x + dx * len(run), y + dy * len(run))]
            if len(run) >= 2 and words.get((x, y, d)) != run:
                return False
    # all words connected
    seen, stack = set(), [next(iter(cells))]
    while stack:
        c = stack.pop()
        if c in seen:
            continue
        seen.add(c)
        stack += [n for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)) if n in cells]
    return len(seen) == len(cells)


def _cross_try(order, rng, max_size):
    grid = {}       # (x, y) -> letter
    dirs = {}       # (x, y) -> set of 'A'/'D'
    placed = []

    def bbox(extra=()):
        xs = [p[0] for p in list(grid) + list(extra)]
        ys = [p[1] for p in list(grid) + list(extra)]
        return min(xs), min(ys), max(xs), max(ys)

    def fits(word, x, y, d):
        dx, dy = (1, 0) if d == "A" else (0, 1)
        before = (x - dx, y - dy)
        after = (x + dx * len(word), y + dy * len(word))
        if before in grid or after in grid:
            return -1
        cross = 0
        cells = []
        for i, ch in enumerate(word):
            p = (x + dx * i, y + dy * i)
            cells.append(p)
            if p in grid:
                if grid[p] != ch or d in dirs[p]:
                    return -1
                cross += 1
            else:
                # no side-by-side neighbours for new letters
                for q in ((p[0] + dy, p[1] + dx), (p[0] - dy, p[1] - dx)):
                    if q in grid:
                        return -1
        if placed and cross == 0:
            return -1
        x0, y0, x1, y1 = bbox(cells) if grid else (x, y, cells[-1][0], cells[-1][1])
        if x1 - x0 + 1 > max_size or y1 - y0 + 1 > max_size:
            return -1
        return cross

    def put(word, clue, x, y, d):
        dx, dy = (1, 0) if d == "A" else (0, 1)
        for i, ch in enumerate(word):
            p = (x + dx * i, y + dy * i)
            grid[p] = ch
            dirs.setdefault(p, set()).add(d)
        placed.append({"word": word, "clue": clue, "x": x, "y": y, "dir": d})

    first = order[0]
    put(first[0], first[1], 0, 0, rng.choice("AD"))
    rest = order[1:]
    for _ in range(2):
        left = []
        for word, clue in rest:
            cands = []
            for (gx, gy), ch in list(grid.items()):
                for i, wc in enumerate(word):
                    if wc != ch:
                        continue
                    for d in "AD":
                        x, y = (gx - i, gy) if d == "A" else (gx, gy - i)
                        sc = fits(word, x, y, d)
                        if sc > 0:
                            cands.append((sc + rng.random() * 0.5, x, y, d))
            if cands:
                cands.sort(reverse=True)
                _, x, y, d = cands[0]
                put(word, clue, x, y, d)
            else:
                left.append((word, clue))
        rest = left
        if not rest:
            break
    if len(placed) < 3:
        return None
    x0, y0, x1, y1 = bbox()
    for p in placed:
        p["x"] -= x0
        p["y"] -= y0
    cells = {(x - x0, y - y0): ch for (x, y), ch in grid.items()}
    # numbering
    starts = {}
    for p in placed:
        starts.setdefault((p["x"], p["y"]), []).append(p)
    num = 0
    numbers = {}
    for (x, y) in sorted(starts, key=lambda q: (q[1], q[0])):
        num += 1
        numbers[(x, y)] = num
        for p in starts[(x, y)]:
            p["num"] = num
    return {"cells": cells, "words": placed, "numbers": numbers, "w": x1 - x0 + 1, "h": y1 - y0 + 1}


def draw_crossword(c, box, title, cw, answers=False, font_fam="Fira", clues=True):
    x0, y0, w, h = box
    bold, reg = fonts.bold(font_fam), fonts.regular(font_fam)
    top = y0 + h
    if title:
        ts = fonts.fit_size(title, bold, w, 22 if not answers else 12)
        c.setFont(bold, ts)
        c.drawCentredString(x0 + w / 2, top - ts, title)
        top -= ts + 10
    across = sorted([p for p in cw["words"] if p["dir"] == "A"], key=lambda p: p["num"])
    down = sorted([p for p in cw["words"] if p["dir"] == "D"], key=lambda p: p["num"])
    grid_h = (top - y0) * (0.58 if clues else 1.0)
    cell = min(w / cw["w"], grid_h / cw["h"], 34)
    gw, gh = cell * cw["w"], cell * cw["h"]
    gx = x0 + (w - gw) / 2
    gy = top - gh
    c.setLineWidth(max(0.6, cell * 0.04))
    for (x, y), ch in cw["cells"].items():
        cx, cy = gx + x * cell, gy + gh - (y + 1) * cell
        c.rect(cx, cy, cell, cell, stroke=1, fill=0)
        n = cw["numbers"].get((x, y))
        if n:
            c.setFont(reg, max(4, cell * 0.28))
            c.drawString(cx + cell * 0.08, cy + cell * 0.68, str(n))
        if answers:
            c.setFont(bold, cell * 0.55)
            c.drawCentredString(cx + cell / 2, cy + cell * 0.22, ch)
    if not clues:
        return
    # clue columns
    col_w = (w - 16) / 2
    area_top = gy - 16
    lines_a = [("ACROSS", True)] + [(f"{p['num']}. {p['clue']} ({len(p['word'])})", False) for p in across]
    lines_d = [("DOWN", True)] + [(f"{p['num']}. {p['clue']} ({len(p['word'])})", False) for p in down]
    size = 11
    while size > 6:
        wa = sum(len(fonts.wrap(t, reg, size, col_w)) for t, _ in lines_a)
        wd = sum(len(fonts.wrap(t, reg, size, col_w)) for t, _ in lines_d)
        if max(wa, wd) * size * 1.25 <= area_top - y0:
            break
        size -= 0.5
    for k, lines in enumerate((lines_a, lines_d)):
        yy = area_top
        cx = x0 + k * (col_w + 16)
        for t, head in lines:
            if head:
                c.setFont(bold, size + 1)
                c.drawString(cx, yy - size, t)
                yy -= (size + 1) * 1.5
                continue
            c.setFont(reg, size)
            for ln in fonts.wrap(t, reg, size, col_w):
                c.drawString(cx, yy - size, ln)
                yy -= size * 1.25


CLUE_BANK = {
    "Animals": [("lion", "Big cat known as king of the jungle"), ("zebra", "Striped horse-like animal"),
                ("giraffe", "Animal with the longest neck"), ("panda", "Black-and-white bamboo eater"),
                ("eagle", "Large bird of prey"), ("otter", "River mammal that floats on its back"),
                ("camel", "Desert animal with humps"), ("koala", "Australian tree-hugger"),
                ("whale", "Largest animal in the ocean"), ("rabbit", "Hopping pet with long ears"),
                ("owl", "Night bird that hoots"), ("frog", "Green jumper that croaks"),
                ("turtle", "Slow reptile with a shell"), ("tiger", "Striped big cat"),
                ("penguin", "Bird that cannot fly but swims well"), ("monkey", "Banana-loving climber"),
                ("horse", "Animal you can ride in a saddle"), ("bear", "Large animal that hibernates"),
                ("snake", "Legless reptile"), ("parrot", "Colorful bird that can talk")],
    "Food": [("apple", "Fruit that keeps the doctor away"), ("bread", "Baked loaf"), ("cheese", "Dairy food on pizza"),
             ("pasta", "Spaghetti or penne"), ("honey", "Sweet food made by bees"), ("carrot", "Orange root vegetable"),
             ("lemon", "Sour yellow fruit"), ("soup", "Food served in a bowl with a spoon"),
             ("pizza", "Round pie with toppings"), ("rice", "Grain often served with curry"),
             ("salad", "Bowl of mixed greens"), ("cookie", "Small sweet baked treat"),
             ("banana", "Long yellow fruit"), ("butter", "Spread for toast"), ("pepper", "Spice paired with salt"),
             ("grape", "Fruit that grows in bunches"), ("onion", "Vegetable that can make you cry"),
             ("waffle", "Breakfast with little squares"), ("melon", "Large juicy fruit"), ("egg", "Laid by a hen")],
    "Nature": [("river", "Flowing body of fresh water"), ("forest", "Large area full of trees"),
               ("mountain", "Very tall landform"), ("ocean", "Huge body of salt water"), ("desert", "Dry sandy place"),
               ("rain", "Water falling from clouds"), ("snow", "Cold white flakes"), ("leaf", "Green part of a tree"),
               ("rainbow", "Arc of colors after rain"), ("island", "Land surrounded by water"),
               ("valley", "Low land between hills"), ("cloud", "Fluffy shape in the sky"), ("thunder", "Boom in a storm"),
               ("lake", "Inland body of water"), ("flower", "Blossom on a plant"), ("moon", "Earth's natural satellite"),
               ("sunset", "End of the day in the sky"), ("breeze", "Gentle wind"), ("pebble", "Small smooth stone"),
               ("meadow", "Grassy field")],
    "Home": [("table", "Furniture you eat at"), ("chair", "Seat with a back"), ("lamp", "Gives light at night"),
             ("window", "Glass in a wall"), ("door", "You open it to enter"), ("pillow", "Soft thing for your head"),
             ("blanket", "Keeps you warm in bed"), ("kitchen", "Room for cooking"), ("garden", "Place to grow plants"),
             ("stairs", "Steps between floors"), ("mirror", "Shows your reflection"), ("clock", "Tells the time"),
             ("sofa", "Comfy couch"), ("oven", "Used for baking"), ("towel", "Dries you after a bath"),
             ("roof", "Top of a house"), ("carpet", "Covers the floor"), ("shelf", "Holds books"),
             ("key", "Opens a lock"), ("bed", "Where you sleep")],
    "Sports": [("soccer", "Game played with a round ball and goals"), ("tennis", "Racket sport with a net"),
               ("golf", "Sport with clubs and holes"), ("hockey", "Played on ice with sticks"),
               ("swim", "Move through water"), ("goal", "Score in soccer"), ("coach", "Team trainer"),
               ("medal", "Prize for winners"), ("race", "Contest of speed"), ("team", "Group of players"),
               ("bat", "Used to hit a baseball"), ("skate", "Glide on ice"), ("bike", "Two-wheeled ride"),
               ("ski", "Glide down snowy slopes"), ("jump", "Leap into the air"), ("ball", "Round thing you kick"),
               ("referee", "Official who enforces rules"), ("stadium", "Big sports arena"),
               ("trophy", "Cup for champions"), ("score", "Points in a game")],
    "Travel": [("map", "Shows the way"), ("ticket", "Pass for a train or plane"), ("hotel", "Place to stay"),
               ("passport", "Document for crossing borders"), ("airport", "Where planes take off"),
               ("suitcase", "Bag for packing clothes"), ("beach", "Sandy shore"), ("camera", "Takes photos"),
               ("train", "Rides on rails"), ("compass", "Points north"), ("tour", "Guided trip"),
               ("cruise", "Vacation on a ship"), ("tent", "Shelter for camping"), ("road", "Cars drive on it"),
               ("visa", "Permit to enter a country"), ("guide", "Shows you around"), ("island", "Land in the sea"),
               ("journey", "A long trip"), ("souvenir", "Keepsake from a trip"), ("pilot", "Flies the plane")],
}


def draw_maze_page(c, box, mz, title, theme=None, lw=1.6, solution=False, decorate=True, seed=0, small=False):
    """A full maze page: title + prompt, the maze, start/goal pictures and
    optional decorations to color in."""
    import math as m
    import random as _r
    from . import icons
    from .art import Drawing
    rng = _r.Random(seed)
    x0, y0, w, h = box
    bold = fonts.bold("Fira")
    th = icons.THEMES.get(theme) if theme else None
    top = y0 + h
    if title:
        ts = fonts.fit_size(title, bold, w, 22 if not small else 11)
        c.setFont(bold, ts)
        c.drawCentredString(x0 + w / 2, top - ts, title)
        top -= ts + 6
    if th and not small:
        c.setFont(fonts.italic("Crimson"), 14)
        c.drawCentredString(x0 + w / 2, top - 13, th[3])
        top -= 22
    icon_s = 0 if small else min(w, h) * ((0.17 if lw >= 2.5 else 0.13) if th else 0.0)
    pad = icon_s * 0.9 if th else (0 if small else 16)
    mx0, my0, mw, mh = x0, y0 + pad, w, top - y0 - 2 * pad
    pics = Drawing(w, h)
    taken = []
    if mz["shape"] == "circle":
        R = min(mw, mh) / 2 * 0.97
        cx, cy = mx0 + mw / 2, my0 + mh / 2
        dr, exy, cxy, ang = draw_theta_maze(c, cx, cy, R, mz, lw, solution)
        if th:
            sx, sy = cx + (R + icon_s * 0.55) * m.cos(ang), cy + (R + icon_s * 0.55) * m.sin(ang)
            sx = min(max(sx, x0 + icon_s / 2), x0 + w - icon_s / 2)
            sy = min(max(sy, y0 + icon_s / 2), top - icon_s / 2)
            icons.draw_icon(pics, th[0], sx - x0, sy - y0, icon_s)
            taken.append((sx, sy))
            if dr * 1.3 > 14:
                icons.draw_icon(pics, th[1], cx - x0, cy - y0, dr * 1.4)
        elif not small:
            c.setFont(bold, 9)
            c.drawCentredString(exy[0], exy[1] + (6 if exy[1] > cy else -14), "START")
        corners = [(x0 + icon_s * 0.6, y0 + icon_s * 0.6), (x0 + w - icon_s * 0.6, y0 + icon_s * 0.6),
                   (x0 + icon_s * 0.6, top - icon_s * 0.6), (x0 + w - icon_s * 0.6, top - icon_s * 0.6)]
        free = [p for p in corners if m.hypot(p[0] - cx, p[1] - cy) > R + icon_s * 0.75]
    else:
        cell, sxy, exy = draw_shaped_maze(c, mx0, my0, mw, mh, mz, lw, solution)
        if th:
            icons.draw_icon(pics, th[0], sxy[0] - x0, sxy[1] + icon_s * 0.55 - y0, icon_s)
            icons.draw_icon(pics, th[1], exy[0] - x0, exy[1] - icon_s * 0.55 - y0, icon_s)
            taken += [(sxy[0], sxy[1] + icon_s * 0.55), (exy[0], exy[1] - icon_s * 0.55)]
        elif not small:
            c.setFont(bold, 10)
            c.drawCentredString(sxy[0], sxy[1] + 4, "START")
            c.drawCentredString(exy[0], exy[1] - 13, "FINISH")
        cols, rows = mz["cols"], mz["rows"]
        gw, gh = cell * cols, cell * rows
        gx, gy = mx0 + (mw - gw) / 2, my0 + (mh - gh) / 2
        free = []
        if mz["shape"] != "rect":
            for fx, fy in ((0.12, 0.12), (0.88, 0.12), (0.12, 0.88), (0.88, 0.88)):
                ccx, ccy = int(fx * cols), int((1 - fy) * rows)
                near = [(ccx + dx, ccy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
                if not any(n in mz["cells"] for n in near):
                    free.append((gx + fx * gw, gy + fy * gh))
    if decorate and th and not small:
        for (fx, fy) in free:
            if any(m.hypot(fx - tx, fy - ty) < icon_s * 1.15 for tx, ty in taken):
                continue
            icons.draw_icon(pics, rng.choice(th[2]), fx - x0, fy - y0, icon_s * 0.95)
    pics.draw_pdf(c, x0, y0, 1, max(1.2, lw * 0.9))
