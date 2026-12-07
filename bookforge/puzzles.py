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
    dirs = {"easy": DIRS_EASY, "medium": DIRS_MED}.get(difficulty, DIRS_HARD)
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


GIVENS = {"easy": 40, "medium": 32, "hard": 27}


def sudoku(rng, difficulty="medium"):
    g = [0] * 81
    _, sol = _solve(g, rng, 1)
    puzzle = sol[:]
    order = list(range(81))
    rng.shuffle(order)
    target = GIVENS.get(difficulty, 32)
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
