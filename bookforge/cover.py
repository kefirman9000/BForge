"""Full-wrap KDP paperback covers (back + spine + front with bleed), the
front cover as an image (Kindle / listings) and printable-download covers."""
import colorsys
import math
import random

from reportlab.pdfgen import canvas as rl_canvas

from . import art, coloring, fonts, kdp
from .kdp import BLEED, PT

PALETTE_NAMES = ["Ocean blue", "Wine", "Forest teal", "Violet", "Sunset", "Midnight gold", "Sunshine",
                 "Sky", "Rose", "Olive"]
TITLE_FONTS = {"heavy": "Bold block", "condensed": "Tall condensed", "serif": "Elegant serif",
               "sans": "Clean sans", "kids": "Playful"}


def title_font(key, default):
    return {"heavy": fonts.HEAVY, "condensed": fonts.DISPLAY, "serif": fonts.bold(fonts.BODY),
            "sans": fonts.bold(fonts.SANS), "kids": fonts.bold(fonts.KIDS)}.get(key or "", default)


PALETTES = [
    # background, accent, text
    ((0.11, 0.30, 0.45), (0.98, 0.76, 0.33), (1, 1, 1)),
    ((0.55, 0.16, 0.28), (0.99, 0.85, 0.62), (1, 1, 1)),
    ((0.13, 0.42, 0.36), (0.97, 0.90, 0.62), (1, 1, 1)),
    ((0.33, 0.22, 0.52), (0.95, 0.70, 0.85), (1, 1, 1)),
    ((0.93, 0.55, 0.35), (0.20, 0.17, 0.30), (1, 1, 1)),
    ((0.10, 0.10, 0.14), (0.86, 0.68, 0.36), (1, 1, 1)),
    ((0.96, 0.82, 0.38), (0.25, 0.20, 0.35), (0.12, 0.10, 0.18)),
    ((0.42, 0.67, 0.80), (1.00, 0.95, 0.80), (1, 1, 1)),
    ((0.85, 0.40, 0.55), (1.00, 0.92, 0.70), (1, 1, 1)),
    ((0.22, 0.30, 0.22), (0.92, 0.83, 0.60), (1, 1, 1)),
]

GENRE_MOOD = {
    "mystery": "moon", "cozy mystery": "moon", "thriller": "city", "horror": "thorns", "romance": "bokeh",
    "paranormal romance": "moon", "fantasy": "mountains", "science fiction": "planet", "dystopian": "city",
    "historical fiction": "mountains", "literary fiction": "waves", "young adult": "bokeh",
    "middle grade adventure": "mountains", "children's chapter book": "bokeh", "western": "desert",
    "adventure": "mountains",
}
DARK_GENRES = {"mystery", "thriller", "horror", "dystopian", "science fiction", "paranormal romance"}


def _mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _shade(c, f):
    h, l, s = colorsys.rgb_to_hls(*c)
    return colorsys.hls_to_rgb(h, max(0, min(1, l * f)), s)


def _poly(c, pts, fill=True, stroke=False):
    p = c.beginPath()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    c.drawPath(p, stroke=1 if stroke else 0, fill=1 if fill else 0)


def _gradient(c, x, y, w, h, top, bottom, steps=60):
    for i in range(steps):
        t = i / (steps - 1)
        c.setFillColorRGB(*_mix(bottom, top, t))
        c.rect(x, y + h * i / steps, w, h / steps + 1, stroke=0, fill=1)


def _text_block(c, text, font, x, y_top, w, h, start, color, align="center", max_lines=4, leading=1.08,
                shadow=False):
    size, lines = fonts.fit_block(text, font, w, h, start, 10, leading, max_lines)
    c.setFont(font, size)
    yy = y_top - size * 0.85
    for ln in lines:
        if shadow:
            c.setFillColorRGB(0, 0, 0, alpha=0.45)
            off = max(1.5, size * 0.035)
            if align == "center":
                c.drawCentredString(x + w / 2 + off, yy - off, ln)
            else:
                c.drawString(x + off, yy - off, ln)
            c.setFillAlpha(1)
        c.setFillColorRGB(*color)
        if align == "center":
            c.drawCentredString(x + w / 2, yy, ln)
        else:
            c.drawString(x, yy, ln)
        yy -= size * leading
    return yy + size * leading - size * 0.85 - (size * 0.25)


# ---------------------------------------------------------------------
def _novel_art(c, x, y, w, h, genre, pal, rng):
    g = (genre or "").lower()
    mood = GENRE_MOOD.get(g, rng.choice(["moon", "mountains", "waves", "bokeh"]))
    dark = g in DARK_GENRES
    bg, acc, _ = pal
    top = _shade(bg, 0.45 if dark else 0.8)
    bottom = _shade(bg, 1.35 if not dark else 0.9)
    _gradient(c, x, y, w, h, top, bottom)
    if mood in ("moon", "planet", "mountains", "desert", "city"):
        for _ in range(int(w * h / 900)):
            sx, sy = rng.uniform(x, x + w), rng.uniform(y + h * 0.45, y + h)
            c.setFillColorRGB(1, 1, 1, alpha=rng.uniform(0.2, 0.8))
            c.circle(sx, sy, rng.uniform(0.3, 1.2), stroke=0, fill=1)
    if mood == "moon":
        mx, my, mr = x + w * rng.choice([0.28, 0.72]), y + h * 0.5, w * 0.15
        for k in range(6, 0, -1):
            c.setFillColorRGB(*acc, alpha=0.05)
            c.circle(mx, my, mr * (1 + k * 0.12), stroke=0, fill=1)
        c.setFillAlpha(1)
        c.setFillColorRGB(*_mix(acc, (1, 1, 1), 0.5))
        c.circle(mx, my, mr, stroke=0, fill=1)
        for k in range(4):
            c.setFillColorRGB(*_shade(bg, 0.35 + 0.15 * k), alpha=0.85)
            pts = [(x, y)]
            base = y + h * (0.32 - k * 0.07)
            for i in range(41):
                xx = x + w * i / 40
                pts.append((xx, base + h * 0.05 * math.sin(i * 0.5 + k * 2 + rng.random()) +
                            (h * 0.12 if (i // (6 + k)) % 3 == 0 and k == 1 else 0)))
            pts.append((x + w, y))
            _poly(c, pts)
    elif mood == "city":
        c.setFillColorRGB(*acc, alpha=0.18)
        c.circle(x + w * 0.5, y + h * 0.45, w * 0.45, stroke=0, fill=1)
        for k in range(3):
            c.setFillColorRGB(*_shade(bg, 0.25 + 0.2 * k))
            xx = x
            while xx < x + w:
                bw = rng.uniform(w * 0.05, w * 0.13)
                bh = rng.uniform(h * 0.15, h * (0.48 - k * 0.1))
                c.rect(xx, y, bw, bh, stroke=0, fill=1)
                if k == 2:
                    c.setFillColorRGB(*acc, alpha=0.6)
                    for wy in range(int(bh / 10)):
                        for wx in range(int(bw / 8)):
                            if rng.random() < 0.25:
                                c.rect(xx + 3 + wx * 8, y + 6 + wy * 10, 3, 4, stroke=0, fill=1)
                    c.setFillColorRGB(*_shade(bg, 0.25 + 0.2 * k))
                xx += bw + rng.uniform(0, 4)
    elif mood in ("mountains", "desert"):
        c.setFillColorRGB(*_mix(acc, (1, 1, 1), 0.3), alpha=0.9)
        c.circle(x + w * rng.uniform(0.25, 0.75), y + h * 0.6, w * 0.12, stroke=0, fill=1)
        for k in range(5):
            col = _mix(_shade(bg, 0.5), _shade(bg, 1.25), 1 - k / 5) if mood == "mountains" \
                else _mix(acc, _shade(bg, 0.5), k / 5)
            c.setFillColorRGB(*col)
            pts = [(x, y)]
            base = y + h * (0.5 - k * 0.09)
            n = 6 + k * 2
            for i in range(n + 1):
                xx = x + w * i / n
                peak = base + (rng.uniform(h * 0.04, h * 0.14) if i % 2 else 0)
                pts.append((xx, peak))
            pts.append((x + w, y))
            _poly(c, pts)
    elif mood == "planet":
        px, py, pr = x + w * 0.62, y + h * 0.58, w * 0.3
        c.setFillColorRGB(*_mix(acc, bg, 0.3))
        c.circle(px, py, pr, stroke=0, fill=1)
        c.setStrokeColorRGB(*_mix(acc, (1, 1, 1), 0.5))
        c.setLineWidth(3)
        ring = art.ellipse_pts(px, py, pr * 1.7, pr * 0.35, -0.35, 90)
        _poly(c, ring, fill=False, stroke=True)
        c.setFillColorRGB(*_shade(bg, 0.4))
        pts = [(x, y)] + [(x + w * i / 30, y + h * 0.18 + h * 0.03 * math.sin(i * 0.7)) for i in range(31)] + [(x + w, y)]
        _poly(c, pts)
    elif mood == "waves":
        for k in range(9):
            c.setFillColorRGB(*_mix(_shade(bg, 1.3), _shade(bg, 0.6), k / 9), alpha=0.9)
            base = y + h * (0.55 - k * 0.06)
            pts = [(x, y)] + [(x + w * i / 60, base + h * 0.025 * math.sin(i * 0.35 + k * 1.3)) for i in range(61)] + [(x + w, y)]
            _poly(c, pts)
    elif mood == "thorns":
        c.setStrokeColorRGB(*acc)
        c.setFillColorRGB(*acc)
        for _ in range(9):
            c.setLineWidth(rng.uniform(1, 3))
            sx = rng.uniform(x, x + w)
            pts = [(sx, y)]
            yy, xx = y, sx
            while yy < y + h * 0.55:
                yy += h * 0.03
                xx += rng.uniform(-12, 12)
                pts.append((xx, yy))
                if rng.random() < 0.4:
                    s = rng.choice([-1, 1])
                    _poly(c, [(xx, yy), (xx + s * 9, yy + 4), (xx, yy + 3)])
            p = c.beginPath()
            p.moveTo(*pts[0])
            for q in pts[1:]:
                p.lineTo(*q)
            c.drawPath(p, stroke=1, fill=0)
    else:  # bokeh
        for _ in range(26):
            c.setFillColorRGB(*_mix(acc, (1, 1, 1), rng.random() * 0.5), alpha=rng.uniform(0.08, 0.3))
            c.circle(rng.uniform(x, x + w), rng.uniform(y + h * 0.25, y + h), rng.uniform(w * 0.03, w * 0.14),
                     stroke=0, fill=1)
    c.setFillAlpha(1)
    c.setStrokeAlpha(1)


def _pattern_bg(c, x, y, w, h, pal, rng, seed, style="mandala"):
    bg, acc, _ = pal
    c.setFillColorRGB(*bg)
    c.rect(x, y, w, h, stroke=0, fill=1)
    d = coloring.make_page(style if style != "kids_shapes" else "floral", w, h, seed, 0.55)
    d.draw_pdf(c, x, y, 1, 1.2, _mix(bg, (1, 1, 1), 0.18))


# ---------------------------------------------------------------------
def build_cover(path, kind, trim, pages, paper, title, subtitle, author, blurb, seed, genre="",
                sample_drawing=None, sample_lw=1.0, style="mandala", palette=None, badge="",
                back_samples=None, font_key=None):
    """Writes a full-wrap cover PDF. Returns dict with geometry (points)."""
    fonts.register()
    rng = random.Random(seed)
    pal = PALETTES[palette % len(PALETTES)] if palette is not None else rng.choice(PALETTES)
    bg, acc, txt = pal
    W, H, spine = kdp.cover_size(trim, pages, paper)
    tw, th = kdp.TRIMS.get(trim, (8.5, 11))
    tw, th = tw * PT, th * PT
    b = BLEED * PT
    c = rl_canvas.Canvas(path, pagesize=(W, H))
    c.setTitle(title + " - cover")
    c.setCreator("BookForge")
    back_x = 0
    spine_x = b + tw
    front_x = b + tw + spine
    safe = 0.375 * PT  # keep text 3/8 in from the trim

    # ----- background (whole wrap) -----
    if kind == "novel":
        g = (genre or "").lower()
        dark = g in DARK_GENRES
        c.setFillColorRGB(*_shade(bg, 0.45 if dark else 0.85))
        c.rect(0, 0, W, H, stroke=0, fill=1)
        _novel_art(c, front_x, 0, tw + b, H, genre, pal, rng)
        txt = (1, 1, 1)
    else:
        _pattern_bg(c, 0, 0, W, H, pal, rng, seed, style if kind == "coloring" else "geometric")

    # ----- front -----
    fx = front_x + safe
    fw = tw - 2 * safe + (0 if True else 0)
    ftop = H - b - safe
    if kind == "coloring" and sample_drawing is not None:
        # title band + white card with a real page from the book
        band_h = th * 0.30
        c.setFillColorRGB(*bg)
        c.roundRect(front_x + safe * 0.6, ftop - band_h + safe * 0.3, tw - safe * 1.2, band_h, 14, stroke=0, fill=1)
        yy = _text_block(c, title.upper(), title_font(font_key, fonts.HEAVY), fx, ftop, fw, band_h * 0.62, 54, txt,
                         max_lines=3)
        if subtitle:
            _text_block(c, subtitle, fonts.bold(fonts.SANS), fx, yy - 6, fw, band_h * 0.3, 20, acc, max_lines=2)
        card_top = ftop - band_h - 6
        card_bot = b + safe + 34
        card_w = tw - 2 * safe
        card_h = card_top - card_bot
        c.setFillColorRGB(1, 1, 1)
        c.setStrokeColorRGB(*acc)
        c.setLineWidth(5)
        c.roundRect(fx, card_bot, card_w, card_h, 18, stroke=1, fill=1)
        dw, dh = sample_drawing.w, sample_drawing.h
        s = min((card_w - 28) / dw, (card_h - 28) / dh)
        sample_drawing.draw_pdf(c, fx + (card_w - dw * s) / 2, card_bot + (card_h - dh * s) / 2, s, sample_lw)
        if author:
            c.setFillColorRGB(*txt)
            c.setFont(fonts.bold(fonts.SANS), fonts.fit_size(author, fonts.bold(fonts.SANS), fw, 16))
            c.drawCentredString(front_x + tw / 2, b + safe + 8, author)
    elif kind == "novel":
        yy = _text_block(c, title.upper(), title_font(font_key, fonts.DISPLAY), fx, ftop - th * 0.04, fw, th * 0.34, 96, txt,
                         max_lines=4, leading=1.0, shadow=True)
        if subtitle and subtitle.lower() != "a novel":
            _text_block(c, subtitle, fonts.italic(fonts.BODY), fx, yy - 8, fw, th * 0.08, 22, acc, max_lines=2)
        elif subtitle:
            c.setFillColorRGB(*acc)
            c.setFont(fonts.italic(fonts.BODY), 18)
            c.drawCentredString(front_x + tw / 2, yy - 24, subtitle)
        if author:
            name = author.upper()
            c.setFillColorRGB(*txt)
            sz = fonts.fit_size(name, fonts.bold(fonts.SANS), fw, 26)
            c.setFont(fonts.bold(fonts.SANS), sz)
            c.drawCentredString(front_x + tw / 2, b + safe + 14, name)
    else:
        panel_h = th * 0.42
        py = b + (th - panel_h) / 2 + th * 0.04
        c.setFillColorRGB(1, 1, 1)
        c.setStrokeColorRGB(*acc)
        c.setLineWidth(6)
        c.roundRect(fx, py, fw, panel_h, 20, stroke=1, fill=1)
        yy = _text_block(c, title.upper(), title_font(font_key, fonts.HEAVY), fx + 16, py + panel_h - 26, fw - 32, panel_h * 0.55, 54,
                         _shade(bg, 0.7), max_lines=4)
        if subtitle:
            _text_block(c, subtitle, fonts.regular(fonts.SANS), fx + 20, yy - 10, fw - 40, panel_h * 0.3, 20,
                        (0.2, 0.2, 0.2), max_lines=3)
        if author:
            c.setFillColorRGB(*txt)
            c.setFont(fonts.bold(fonts.SANS), fonts.fit_size(author, fonts.bold(fonts.SANS), fw, 18))
            c.drawCentredString(front_x + tw / 2, b + safe + 10, author)

    if badge and kind != "novel":
        br = min(tw, th) * 0.13
        bxc, byc = front_x + tw - safe - br * 0.6, b + th * 0.2
        c.setFillColorRGB(*acc)
        c.circle(bxc, byc, br, stroke=0, fill=1)
        c.setFillColorRGB(*_shade(bg, 0.6))
        parts = badge.upper().split()
        top_t, rest = parts[0], " ".join(parts[1:])
        s1 = fonts.fit_size(top_t, fonts.HEAVY, br * 1.5, br * 0.7)
        c.setFont(fonts.HEAVY, s1)
        c.drawCentredString(bxc, byc + (2 if rest else -s1 * 0.35), top_t)
        if rest:
            s2 = fonts.fit_size(rest, fonts.bold(fonts.SANS), br * 1.5, br * 0.32)
            c.setFont(fonts.bold(fonts.SANS), s2)
            c.drawCentredString(bxc, byc - s2 * 1.2, rest)

    # ----- back -----
    bx = b + safe
    bw = tw - 2 * safe
    if blurb:
        box_bot = H * 0.30 if not back_samples else H * 0.52
        c.setFillColorRGB(*(_shade(bg, 0.55) if kind != "novel" else (0, 0, 0)), alpha=0.55)
        c.roundRect(bx - 10, box_bot, bw + 20, H - b - safe - box_bot + 10, 12, stroke=0, fill=1)
        c.setFillAlpha(1)
        fnt = fonts.regular(fonts.BODY)
        size = 13 if tw > 6.5 * PT else 11.5
        while size > 8:
            lines = []
            for para in blurb.split("\n"):
                lines += fonts.wrap(para, fnt, size, bw - 10) + [""]
            if len(lines) * size * 1.4 < (H - b - safe) - box_bot - 10:
                break
            size -= 0.5
        c.setFillColorRGB(1, 1, 1)
        c.setFont(fnt, size)
        yy = H - b - safe - size * 1.2
        for ln in lines:
            c.drawString(bx, yy, ln)
            yy -= size * 1.4
    if back_samples:
        k = len(back_samples)
        gap = 10
        cw = (bw - gap * (k - 1)) / k
        ch = min(cw * 1.3, H * 0.52 - b - 1.6 * PT - 24)
        cy = H * 0.52 - 14 - ch
        for i, d in enumerate(back_samples):
            cx = bx + i * (cw + gap)
            c.setFillColorRGB(1, 1, 1)
            c.setStrokeColorRGB(*acc)
            c.setLineWidth(2)
            c.roundRect(cx, cy, cw, ch, 8, stroke=1, fill=1)
            sc = min((cw - 10) / d.w, (ch - 10) / d.h)
            d.draw_pdf(c, cx + (cw - d.w * sc) / 2, cy + (ch - d.h * sc) / 2, sc, max(0.25, sample_lw * sc))
    # barcode clear area (KDP prints the barcode here)
    c.setFillColorRGB(1, 1, 1)
    c.rect(b + tw - 0.25 * PT - 2.0 * PT, b + 0.25 * PT, 2.0 * PT, 1.2 * PT, stroke=0, fill=1)

    # ----- spine -----
    if pages >= kdp.SPINE_TEXT_MIN_PAGES and spine > 0.2 * PT:
        c.setFillColorRGB(*(_shade(bg, 0.6)))
        c.rect(spine_x, 0, spine, H, stroke=0, fill=1)
        c.saveState()
        c.translate(spine_x + spine / 2, H / 2)
        c.rotate(-90)
        avail = spine - 0.125 * PT * 2
        size = min(avail * 0.8, 20)
        label = title.upper()
        c.setFillColorRGB(1, 1, 1)
        f1 = fonts.HEAVY
        s1 = fonts.fit_size(label, f1, H * 0.55, size)
        c.setFont(f1, s1)
        c.drawCentredString(-H * 0.06, -s1 * 0.35, label)
        if author:
            f2 = fonts.regular(fonts.SANS)
            s2 = min(s1 * 0.8, fonts.fit_size(author, f2, H * 0.25, size))
            c.setFont(f2, s2)
            c.drawCentredString(H * 0.34, -s2 * 0.35, author)
        c.restoreState()
    c.save()
    return {"W": W, "H": H, "spine": spine, "front_x": front_x, "trim_w": tw, "trim_h": th, "bleed": b}


def front_image(cover_pdf, geo, out_jpg, width_px=1600):
    """Crops the front panel (no bleed) out of the wrap cover."""
    import pypdfium2 as pdfium
    scale = width_px / geo["trim_w"]
    pdf = pdfium.PdfDocument(cover_pdf)
    img = pdf[0].render(scale=scale).to_pil().convert("RGB")
    x0 = int(geo["front_x"] * scale)
    top = int(geo["bleed"] * scale)
    crop = img.crop((x0, top, x0 + width_px, top + int(geo["trim_h"] * scale)))
    crop.save(out_jpg, quality=92)
    pdf.close()
    return out_jpg


def kindle_cover(front_jpg, out_jpg, w=1600, h=2560):
    """KDP's ideal 1.6:1 ebook cover: the front cover centred on a soft,
    blurred extension of itself (no empty bars)."""
    from PIL import Image, ImageFilter
    im = Image.open(front_jpg).convert("RGB")
    bg = im.resize((w, h)).filter(ImageFilter.GaussianBlur(40))
    s = min(w / im.width, h / im.height)
    fg = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    bg.save(out_jpg, quality=92)
    return out_jpg
