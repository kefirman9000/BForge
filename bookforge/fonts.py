"""Registers the bundled open-licence (OFL) fonts with ReportLab so every
PDF embeds its fonts, which KDP requires."""
import os
import sys

from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

_DONE = False

FAMILIES = {
    # family: (regular, italic, bold, bolditalic)
    "Crimson": ("CrimsonText-Regular", "CrimsonText-Italic", "CrimsonText-Bold", "CrimsonText-BoldItalic"),
    "Cardo": ("Cardo-Regular", "Cardo-Italic", "Cardo-Bold", "Cardo-Bold"),
    "Fira": ("FiraSans-Regular", "FiraSans-Italic", "FiraSans-Bold", "FiraSans-Bold"),
    "Comic": ("ComicRelief-Regular", "ComicRelief-Regular", "ComicRelief-Bold", "ComicRelief-Bold"),
}
SINGLES = ["Anton-Regular", "ArchivoBlack-Regular", "FiraSans-Light"]

# friendly names used in the app
BODY = "Crimson"
SANS = "Fira"
DISPLAY = "Anton-Regular"
HEAVY = "ArchivoBlack-Regular"
KIDS = "Comic"


def font_dir():
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", "fonts")


def font_path(name):
    return os.path.join(font_dir(), name + ".ttf")


def register():
    global _DONE
    if _DONE:
        return
    for fam, files in FAMILIES.items():
        names = []
        for i, f in enumerate(files):
            n = f if f not in names else f
            try:
                pdfmetrics.getFont(f)
            except KeyError:
                pdfmetrics.registerFont(TTFont(f, font_path(f)))
            names.append(n)
        r, i, b, bi = files
        pdfmetrics.registerFontFamily(fam, normal=r, italic=i, bold=b, boldItalic=bi)
        addMapping(fam, 0, 0, r)
        addMapping(fam, 0, 1, i)
        addMapping(fam, 1, 0, b)
        addMapping(fam, 1, 1, bi)
    # make an embedded font the canvas default so no page ever references
    # the non-embedded built-in Helvetica (KDP requires embedded fonts)
    from reportlab import rl_config
    rl_config.canvas_basefontname = "FiraSans-Regular"
    for f in SINGLES:
        try:
            pdfmetrics.getFont(f)
        except KeyError:
            pdfmetrics.registerFont(TTFont(f, font_path(f)))
    _DONE = True


def regular(fam):
    return FAMILIES[fam][0] if fam in FAMILIES else fam


def bold(fam):
    return FAMILIES[fam][2] if fam in FAMILIES else fam


def italic(fam):
    return FAMILIES[fam][1] if fam in FAMILIES else fam


def fit_size(text, font, max_w, start, minimum=6):
    """Largest size <= start at which text fits max_w."""
    s = start
    while s > minimum and pdfmetrics.stringWidth(text, font, s) > max_w:
        s -= 0.5
    return s


def wrap(text, font, size, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if pdfmetrics.stringWidth(t, font, size) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_block(text, font, max_w, max_h, start, minimum=8, leading=1.08, max_lines=4):
    """Largest size so text wraps into <= max_lines lines inside max_w x max_h."""
    s = start
    while s > minimum:
        lines = wrap(text, font, s, max_w)
        if len(lines) <= max_lines and len(lines) * s * leading <= max_h and \
                all(pdfmetrics.stringWidth(l, font, s) <= max_w for l in lines):
            return s, lines
        s -= 1
    return minimum, wrap(text, font, minimum, max_w)
