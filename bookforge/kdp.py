"""Print specs for Amazon KDP paperbacks and printable (Etsy/Gumroad) PDFs.

All sizes in inches unless a name ends in _pt. 72 pt = 1 in.
"""
from dataclasses import dataclass

PT = 72.0
BLEED = 0.125

# name -> (width, height) in inches
TRIMS = {
    "8.5 x 11 in": (8.5, 11.0),
    "8.25 x 11 in": (8.25, 11.0),
    "8 x 10 in": (8.0, 10.0),
    "8.5 x 8.5 in": (8.5, 8.5),
    "7 x 10 in": (7.0, 10.0),
    "6 x 9 in": (6.0, 9.0),
    "5.5 x 8.5 in": (5.5, 8.5),
    "5 x 8 in": (5.0, 8.0),
}
# printable downloads (no gutter needed, both sizes are shipped)
PRINTABLE = {
    "US Letter": (8.5, 11.0),
    "A4": (8.27, 11.69),
}

# inches of spine per page
PAPER = {
    "white": 0.002252,
    "cream": 0.0025,
    "color": 0.002347,
}

MIN_PAGES = 24
MAX_PAGES = 828
SPINE_TEXT_MIN_PAGES = 80  # KDP: spine text only on books with more than 79 pages


def inside_margin(pages):
    """KDP minimum gutter (inside margin) for a page count."""
    if pages <= 150:
        return 0.375
    if pages <= 300:
        return 0.5
    if pages <= 500:
        return 0.625
    if pages <= 700:
        return 0.75
    return 0.875


def spine_width(pages, paper="white"):
    return pages * PAPER.get(paper, PAPER["white"])


@dataclass
class Layout:
    """Interior page geometry in points. Pages are mirrored: odd pages (recto)
    have the gutter on the left, even pages (verso) on the right."""
    page_w: float
    page_h: float
    gutter: float
    outer: float
    top: float
    bottom: float
    mirrored: bool = True

    def margins(self, page_no):
        """(left, right) for a 1-based page number."""
        if not self.mirrored:
            m = (self.gutter + self.outer) / 2
            return m, m
        if page_no % 2 == 1:
            return self.gutter, self.outer
        return self.outer, self.gutter

    def content_box(self, page_no):
        l, r = self.margins(page_no)
        return l, self.bottom, self.page_w - l - r, self.page_h - self.top - self.bottom


def interior_layout(trim, pages, extra_outer=0.25, extra_inside=0.125, top=0.6, bottom=0.6,
                    printable=False):
    """Safe interior layout. KDP minimum outside margin is 0.25 in; we add a
    comfortable extra so nothing important sits near the trim."""
    w, h = TRIMS.get(trim) or PRINTABLE.get(trim) or (8.5, 11.0)
    if printable:
        m = 0.5
        return Layout(w * PT, h * PT, m * PT, m * PT, m * PT, m * PT, mirrored=False)
    gutter = inside_margin(pages) + extra_inside
    outer = 0.25 + extra_outer
    return Layout(w * PT, h * PT, gutter * PT, outer * PT, top * PT, bottom * PT)


def cover_size(trim, pages, paper="white"):
    """Full-wrap paperback cover (with bleed) in points, plus spine width in points."""
    w, h = TRIMS.get(trim, (8.5, 11.0))
    spine = spine_width(pages, paper)
    total_w = BLEED + w + spine + w + BLEED
    total_h = BLEED + h + BLEED
    return total_w * PT, total_h * PT, spine * PT
