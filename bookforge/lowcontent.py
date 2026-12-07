"""Low-content interior page templates (journals, planners, logbooks)."""
from . import fonts

GRAY = (0.55, 0.55, 0.55)
LIGHT = (0.75, 0.75, 0.75)

TEMPLATES = {
    "lined_wide": "Lined journal (wide ruled)",
    "lined_college": "Lined journal (college ruled)",
    "dot_grid": "Dot grid notebook",
    "graph": "Graph paper notebook",
    "blank": "Blank sketchbook",
    "draw_write": "Draw & write story journal (kids)",
    "gratitude": "Gratitude journal",
    "daily_planner": "Daily planner (undated)",
    "weekly_planner": "Weekly planner (undated)",
    "habit_tracker": "Monthly habit tracker",
    "reading_log": "Reading log",
    "recipe": "Recipe book (blank recipes)",
    "workout_log": "Workout log",
    "budget": "Monthly budget planner",
}


def _label(c, x, y, text, size=10, fam="Fira", bold=False, color=(0.2, 0.2, 0.2)):
    c.setFillColorRGB(*color)
    c.setFont(fonts.bold(fam) if bold else fonts.regular(fam), size)
    c.drawString(x, y, text)
    c.setFillColorRGB(0, 0, 0)


def _hline(c, x0, x1, y, lw=0.5, color=GRAY):
    c.setStrokeColorRGB(*color)
    c.setLineWidth(lw)
    c.line(x0, y, x1, y)
    c.setStrokeColorRGB(0, 0, 0)


def _lines(c, x0, x1, y_top, y_bot, spacing, lw=0.5):
    y = y_top - spacing
    while y >= y_bot:
        _hline(c, x0, x1, y, lw)
        y -= spacing


def _box(c, x, y, w, h, lw=0.8, radius=6, color=(0.3, 0.3, 0.3)):
    c.setStrokeColorRGB(*color)
    c.setLineWidth(lw)
    c.roundRect(x, y, w, h, radius, stroke=1, fill=0)
    c.setStrokeColorRGB(0, 0, 0)


def _header(c, x, y, w, title, fam="Fira"):
    _label(c, x, y - 18, title.upper(), 15, fam, True, (0.1, 0.1, 0.1))
    _label(c, x + w - 150, y - 16, "DATE  ____________________", 9, fam, False, GRAY)
    return y - 30


def draw(c, template, box, page_index, fam="Fira", title=""):
    x, y, w, h = box
    top = y + h
    if template in ("lined_wide", "lined_college"):
        sp = 25.2 if template == "lined_wide" else 20.5
        _label(c, x, top - 12, "DATE  ____________________", 9, fam, False, GRAY)
        _lines(c, x, x + w, top - 18, y, sp)
    elif template == "dot_grid":
        sp = 0.2 * 72
        c.setFillColorRGB(*GRAY)
        yy = top - 4
        while yy > y:
            xx = x + (w % sp) / 2
            while xx <= x + w:
                c.circle(xx, yy, 0.55, stroke=0, fill=1)
                xx += sp
            yy -= sp
        c.setFillColorRGB(0, 0, 0)
    elif template == "graph":
        sp = 0.25 * 72
        nx, ny = int(w // sp), int(h // sp)
        gx = x + (w - nx * sp) / 2
        gy = y + (h - ny * sp) / 2
        c.setStrokeColorRGB(*LIGHT)
        for i in range(nx + 1):
            c.setLineWidth(0.7 if i % 4 == 0 else 0.35)
            c.line(gx + i * sp, gy, gx + i * sp, gy + ny * sp)
        for j in range(ny + 1):
            c.setLineWidth(0.7 if j % 4 == 0 else 0.35)
            c.line(gx, gy + j * sp, gx + nx * sp, gy + j * sp)
        c.setStrokeColorRGB(0, 0, 0)
    elif template == "blank":
        _box(c, x, y, w, h, 0.6, 4, LIGHT)
    elif template == "draw_write":
        _label(c, x, top - 14, "MY STORY", 13, fam, True)
        _label(c, x + w - 150, top - 14, "DATE  ______________", 9, fam, False, GRAY)
        pic_h = h * 0.52
        _box(c, x, top - 26 - pic_h, w, pic_h, 1.2, 10)
        yy = top - 40 - pic_h
        sp = 36
        while yy - sp > y:
            yy -= sp
            _hline(c, x, x + w, yy, 0.8, (0.3, 0.3, 0.3))
            c.setDash(3, 3)
            _hline(c, x, x + w, yy + sp / 2, 0.5, LIGHT)
            c.setDash()
    elif template == "gratitude":
        yy = _header(c, x, top, w, "Today I am grateful for", fam)
        for i in range(3):
            _label(c, x, yy - 18, f"{i + 1}.", 12, fam, True)
            _lines(c, x + 18, x + w, yy - 4, yy - 48, 22)
            yy -= 56
        for sec in ("What made today great", "One kind thing I did", "Tomorrow I look forward to"):
            _label(c, x, yy - 14, sec.upper(), 10, fam, True, (0.25, 0.25, 0.25))
            n = 3 if h > 500 else 2
            _lines(c, x, x + w, yy - 16, yy - 16 - n * 22, 22)
            yy -= 30 + n * 22
            if yy < y + 30:
                break
        if yy > y + 60:
            _label(c, x, yy - 14, "MY MOOD TODAY", 10, fam, True, (0.25, 0.25, 0.25))
            for i in range(5):
                c.circle(x + 20 + i * 44, yy - 40, 14, stroke=1, fill=0)
    elif template == "daily_planner":
        yy = _header(c, x, top, w, "Daily plan", fam)
        col = w * 0.58
        _label(c, x, yy - 12, "SCHEDULE", 10, fam, True)
        hours = ["6", "7", "8", "9", "10", "11", "12", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
        sp = (yy - 20 - y) / len(hours)
        for i, hr in enumerate(hours):
            ly = yy - 20 - (i + 1) * sp
            _label(c, x, ly + 4, hr, 9, fam, False, GRAY)
            _hline(c, x + 18, x + col - 12, ly)
        rx = x + col + 6
        rw = w - col - 6
        _label(c, rx, yy - 12, "TOP PRIORITIES", 10, fam, True)
        ty = yy - 20
        for i in range(3):
            c.rect(rx, ty - 16, 9, 9)
            _hline(c, rx + 14, rx + rw, ty - 16)
            ty -= 22
        _label(c, rx, ty - 14, "TO DO", 10, fam, True)
        ty -= 20
        for i in range(8):
            c.rect(rx, ty - 16, 9, 9)
            _hline(c, rx + 14, rx + rw, ty - 16)
            ty -= 22
        _label(c, rx, ty - 14, "NOTES", 10, fam, True)
        _box(c, rx, y, rw, ty - 22 - y, 0.6, 6, LIGHT)
    elif template == "weekly_planner":
        _label(c, x, top - 18, "WEEK OF  ____________________", 13, fam, True)
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Notes"]
        days = days[:4] if page_index % 2 == 0 else days[4:]
        bh = (h - 30) / 4
        for i, dname in enumerate(days):
            by = top - 30 - (i + 1) * bh
            _box(c, x, by + 4, w, bh - 8, 0.8, 6)
            _label(c, x + 8, by + bh - 20, dname.upper(), 10, fam, True)
            _lines(c, x + 8, x + w - 8, by + bh - 24, by + 10, 18)
    elif template == "habit_tracker":
        _label(c, x, top - 18, "HABIT TRACKER     MONTH  _______________", 13, fam, True)
        rows, days = 14, 31
        lab_w = w * 0.26
        cw = (w - lab_w) / days
        rh = min(26, (h - 60) / rows)
        gy = top - 44
        c.setFont(fonts.regular(fam), 6.5)
        for dnum in range(days):
            c.drawCentredString(x + lab_w + dnum * cw + cw / 2, gy + 4, str(dnum + 1))
        for r in range(rows):
            ry = gy - (r + 1) * rh
            _hline(c, x, x + lab_w - 4, ry + 3)
            for dnum in range(days):
                c.setStrokeColorRGB(*GRAY)
                c.setLineWidth(0.4)
                c.rect(x + lab_w + dnum * cw + 0.8, ry + 2, cw - 1.6, rh - 4)
        c.setStrokeColorRGB(0, 0, 0)
    elif template == "reading_log":
        _label(c, x, top - 18, "READING LOG", 15, fam, True)
        entry_h = (h - 30) / 2
        for e in range(2):
            ey = top - 30 - e * entry_h
            _box(c, x, ey - entry_h + 6, w, entry_h - 10, 0.8, 8)
            ix = x + 10
            iw = w - 20
            fields = ["Title", "Author", "Genre", "Started", "Finished"]
            fy = ey - 22
            for f in fields:
                _label(c, ix, fy, f.upper(), 9, fam, True)
                _hline(c, ix + 60, ix + iw, fy - 2)
                fy -= 20
            _label(c, ix, fy, "RATING", 9, fam, True)
            from .art import star_pts
            for s in range(5):
                pts = star_pts(ix + 72 + s * 22, fy + 3, 8, 3.5, 5)
                p = c.beginPath()
                p.moveTo(*pts[0])
                for q in pts[1:]:
                    p.lineTo(*q)
                p.close()
                c.setLineWidth(0.7)
                c.drawPath(p)
            fy -= 22
            _label(c, ix, fy, "THOUGHTS & FAVORITE MOMENTS", 9, fam, True)
            _lines(c, ix, ix + iw, fy - 2, ey - entry_h + 14, 19)
    elif template == "recipe":
        _label(c, x, top - 18, "RECIPE", 15, fam, True)
        _hline(c, x + 64, x + w, top - 18, 0.6)
        yy = top - 40
        third = w / 3
        for i, f in enumerate(("SERVES", "PREP", "COOK")):
            _label(c, x + i * third, yy, f, 9, fam, True)
            _hline(c, x + i * third + 44, x + (i + 1) * third - 10, yy - 2)
        yy -= 24
        col = w * 0.38
        _label(c, x, yy, "INGREDIENTS", 10, fam, True)
        _label(c, x + col + 12, yy, "DIRECTIONS", 10, fam, True)
        bottom = y + h * 0.16
        _lines(c, x, x + col, yy - 4, bottom, 20)
        _lines(c, x + col + 12, x + w, yy - 4, bottom, 20)
        _label(c, x, bottom - 16, "NOTES", 10, fam, True)
        _box(c, x, y, w, bottom - 22 - y, 0.6, 6, LIGHT)
    elif template == "workout_log":
        yy = _header(c, x, top, w, "Workout", fam)
        cols = ["EXERCISE", "SETS", "REPS", "WEIGHT", "NOTES"]
        widths = [0.34, 0.11, 0.11, 0.14, 0.30]
        cx = x
        for name, f in zip(cols, widths):
            _label(c, cx + 2, yy - 14, name, 8.5, fam, True)
            cx += w * f
        rh = 24
        rows = int((yy - 20 - y - 90) / rh)
        ty = yy - 20
        for r in range(rows):
            _hline(c, x, x + w, ty - rh)
            ty -= rh
        cx = x
        c.setStrokeColorRGB(*LIGHT)
        for f in widths[:-1]:
            cx += w * f
            c.line(cx, yy - 20, cx, ty)
        c.setStrokeColorRGB(0, 0, 0)
        _label(c, x, ty - 18, "CARDIO / NOTES", 9, fam, True)
        _box(c, x, y, w, ty - 26 - y, 0.6, 6, LIGHT)
    elif template == "budget":
        _label(c, x, top - 18, "MONTHLY BUDGET     MONTH  _______________", 13, fam, True)
        half = (h - 40) / 2
        for i, sec in enumerate(("INCOME", "EXPENSES")):
            sy = top - 34 - i * half
            _label(c, x, sy - 12, sec, 10, fam, True)
            _label(c, x + w * 0.6, sy - 12, "BUDGET", 9, fam, True, GRAY)
            _label(c, x + w * 0.8, sy - 12, "ACTUAL", 9, fam, True, GRAY)
            _lines(c, x, x + w, sy - 16, sy - half + 24, 19)
            _label(c, x, sy - half + 10, "TOTAL", 10, fam, True)
            _hline(c, x + w * 0.6, x + w, sy - half + 8, 0.8, (0.2, 0.2, 0.2))
