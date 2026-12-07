"""Interior PDFs: page-by-page books (coloring, puzzles, journals) and
flowing-text novels with mirrored margins, running heads and recto chapter starts."""
import datetime
import re

from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (ActionFlowable, BaseDocTemplate, Flowable, Frame, PageBreak, PageTemplate,
                                Paragraph, Spacer)
from reportlab.pdfbase.pdfmetrics import stringWidth

from . import fonts, kdp
from .kdp import PT


# =====================================================================
# text helpers
# =====================================================================
def smart_quotes(t):
    t = re.sub(r'(^|[\s(\[{\u2014-])"', "\\1\u201c", t)
    t = t.replace('"', "\u201d")
    t = re.sub(r"(^|[\s(\[{\u2014-])'", "\\1\u2018", t)
    t = t.replace("'", "\u2019")
    t = t.replace("--", "\u2014").replace("...", "\u2026")
    return t


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def number_words(n):
    ones = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
           "sixteen seventeen eighteen nineteen".split()
    tens = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10] + ("-" + ones[n % 10] if n % 10 else "")
    return str(n)


# =====================================================================
# page-by-page books
# =====================================================================
class PageBook:
    """Collects page drawing functions, then renders with the right KDP
    gutter for the final page count. Each function: f(c, layout, page_no)."""

    def __init__(self, trim, printable=False, numbered=False):
        self.trim = trim
        self.printable = printable
        self.pages = []  # (fn, numbered)
        self.numbered = numbered

    def add(self, fn, numbered=None):
        self.pages.append((fn, self.numbered if numbered is None else numbered))

    def blank(self):
        self.add(lambda c, L, n: None, False)

    def ensure_recto(self):
        """Next page added will be a right-hand (odd) page."""
        if not self.printable and len(self.pages) % 2 == 1:
            self.blank()

    def count(self):
        n = len(self.pages)
        if not self.printable:
            n = max(n, kdp.MIN_PAGES)
            n += n % 2
        return n

    def layout(self):
        return kdp.interior_layout(self.trim, self.count(), printable=self.printable)

    def render(self, path, progress=None, title=""):
        L = self.layout()
        c = rl_canvas.Canvas(path, pagesize=(L.page_w, L.page_h))
        c.setTitle(title)
        c.setAuthor("")
        c.setCreator("BookForge")
        total = self.count()
        pages = list(self.pages)
        while len(pages) < total:
            pages.append((lambda c, L, n: None, False))
        for i, (fn, numbered) in enumerate(pages):
            n = i + 1
            fn(c, L, n)
            if numbered:
                c.setFont(fonts.regular(fonts.SANS), 9)
                c.setFillColorRGB(0.35, 0.35, 0.35)
                c.drawCentredString(L.page_w / 2, L.bottom * 0.45, str(n))
                c.setFillColorRGB(0, 0, 0)
            c.showPage()
            if progress and i % 5 == 0:
                progress(i / total)
        c.save()
        return total


# ---- standard front/back matter pages ---------------------------------
def title_page(title, subtitle, author, fam=fonts.BODY, title_font=None):
    def f(c, L, n):
        x, y, w, h = L.content_box(n)
        disp = title_font or fonts.HEAVY
        size, lines = fonts.fit_block(title.upper(), disp, w * 0.9, h * 0.3, 40, 16, 1.15, 4)
        yy = y + h * 0.68 + len(lines) * size * 0.6
        c.setFont(disp, size)
        for ln in lines:
            c.drawCentredString(x + w / 2, yy, ln)
            yy -= size * 1.15
        if subtitle:
            s2, l2 = fonts.fit_block(subtitle, fonts.italic(fam), w * 0.8, h * 0.12, 18, 10, 1.25, 3)
            c.setFont(fonts.italic(fam), s2)
            yy -= s2 * 0.6
            for ln in l2:
                c.drawCentredString(x + w / 2, yy, ln)
                yy -= s2 * 1.25
        c.setLineWidth(0.8)
        c.line(x + w / 2 - 40, yy - 4, x + w / 2 + 40, yy - 4)
        if author:
            c.setFont(fonts.regular(fam), 15)
            c.drawCentredString(x + w / 2, y + h * 0.12, author)
    return f


def copyright_page(title, author, kind="coloring", year=None):
    year = year or datetime.date.today().year
    lines = [f"{title}", f"Copyright \u00a9 {year} {author or 'the author'}. All rights reserved.", "",
             "No part of this book may be reproduced, stored or transmitted in any form or by any means",
             "without written permission from the publisher, except for brief quotations in reviews."]
    if kind == "novel":
        lines += ["", "This is a work of fiction. Names, characters, places and incidents are the products of",
                  "the author's imagination or are used fictitiously. Any resemblance to actual persons, living",
                  "or dead, or actual events is purely coincidental."]
    if kind == "coloring":
        lines += ["", "Coloring tip: place a sheet of card behind each page to stop markers bleeding through."]

    def f(c, L, n):
        x, y, w, h = L.content_box(n)
        size = 8.5
        c.setFont(fonts.regular(fonts.BODY), size)
        yy = y + 8 * size * 1.5 + len(lines) * size * 1.5
        for ln in lines:
            for sub in fonts.wrap(ln, fonts.regular(fonts.BODY), size, w) or [""]:
                c.drawString(x, yy, sub)
                yy -= size * 1.5
    return f


def belongs_to_page(fam=fonts.SANS):
    def f(c, L, n):
        x, y, w, h = L.content_box(n)
        c.setFont(fonts.HEAVY, 30)
        c.drawCentredString(x + w / 2, y + h * 0.62, "THIS BOOK")
        c.drawCentredString(x + w / 2, y + h * 0.62 - 38, "BELONGS TO")
        c.setLineWidth(1.4)
        c.roundRect(x + w * 0.1, y + h * 0.36, w * 0.8, 60, 14)
    return f


def color_test_page():
    def f(c, L, n):
        x, y, w, h = L.content_box(n)
        c.setFont(fonts.HEAVY, 22)
        c.drawCentredString(x + w / 2, y + h - 30, "COLOR TEST PAGE")
        c.setFont(fonts.regular(fonts.SANS), 10)
        c.drawCentredString(x + w / 2, y + h - 48, "Try your pens, markers and pencils here before you start.")
        cols, rows = 5, 6
        cw = w / cols
        rh = (h - 90) / rows
        c.setLineWidth(1)
        for r in range(rows):
            for k in range(cols):
                cx = x + k * cw + cw / 2
                cy = y + (rows - r - 1) * rh + rh / 2
                rr = min(cw, rh) * 0.38
                if (r + k) % 3 == 0:
                    c.circle(cx, cy, rr)
                elif (r + k) % 3 == 1:
                    c.roundRect(cx - rr, cy - rr, 2 * rr, 2 * rr, 8)
                else:
                    from .art import heart_pts
                    pts = heart_pts(cx, cy, rr * 0.95)
                    p = c.beginPath()
                    p.moveTo(*pts[0])
                    for q in pts[1:]:
                        p.lineTo(*q)
                    p.close()
                    c.drawPath(p)
    return f


def section_page(text, sub=""):
    def f(c, L, n):
        x, y, w, h = L.content_box(n)
        size, lines = fonts.fit_block(text.upper(), fonts.HEAVY, w * 0.85, h * 0.25, 34, 14, 1.15, 3)
        c.setFont(fonts.HEAVY, size)
        yy = y + h * 0.55 + len(lines) * size * 0.55
        for ln in lines:
            c.drawCentredString(x + w / 2, yy, ln)
            yy -= size * 1.15
        if sub:
            c.setFont(fonts.italic(fonts.BODY), 13)
            c.drawCentredString(x + w / 2, yy - 6, sub)
    return f


def thank_you_page(author, kind="book"):
    msg = (f"We hope you enjoyed this {kind}! If you did, a short review on the store where you bought it "
           f"helps other readers find it and means the world to independent creators.")

    def f(c, L, n):
        x, y, w, h = L.content_box(n)
        c.setFont(fonts.HEAVY, 28)
        c.drawCentredString(x + w / 2, y + h * 0.62, "THANK YOU!")
        fnt = fonts.regular(fonts.BODY)
        c.setFont(fnt, 13)
        yy = y + h * 0.62 - 36
        for ln in fonts.wrap(msg, fnt, 13, w * 0.8):
            c.drawCentredString(x + w / 2, yy, ln)
            yy -= 19
        if author:
            c.setFont(fonts.italic(fonts.BODY), 13)
            c.drawCentredString(x + w / 2, yy - 16, "\u2014 " + author)
    return f


# =====================================================================
# novels
# =====================================================================
class _Marker(Flowable):
    """Zero-size flowable that records the page it lands on."""

    def __init__(self, kind, data=None):
        super().__init__()
        self.kind, self.data = kind, data
        self.width = self.height = 0

    def wrap(self, aw, ah):
        return 0, 0

    def draw(self):
        doc = self.canv._doctemplate
        pg = self.canv.getPageNumber()
        if self.kind == "nohead":
            doc.no_head.add(pg)
        elif self.kind == "chapter":
            doc.no_head.add(pg)
            doc.chapter_pages.append((self.data, pg))
        elif self.kind == "body_start":
            doc.body_start = pg


class RectoBreak(ActionFlowable):
    """Page break that always continues on a right-hand (odd) page."""

    def apply(self, doc):
        doc.handle_pageBreak()
        if doc.page % 2 == 1:  # just finished an odd page -> next is even -> leave it blank
            doc.blank_pages.add(doc.page + 1)
            doc._hanging.append(PageBreak())


class NovelDoc(BaseDocTemplate):
    def __init__(self, path, layout, title, author, **kw):
        self.L = layout
        super().__init__(path, pagesize=(layout.page_w, layout.page_h), leftMargin=0, rightMargin=0,
                         topMargin=0, bottomMargin=0, title=title, author=author, creator="BookForge", **kw)
        self.book_title, self.book_author = title, author
        self.no_head = set()
        self.blank_pages = set()
        self.chapter_pages = []
        self.body_start = 10 ** 9
        self._emptyPagesAllowed = 50
        L = layout
        fr = Frame(L.gutter, L.bottom, L.page_w - L.gutter - L.outer, L.page_h - L.top - L.bottom,
                   leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="r")
        fl = Frame(L.outer, L.bottom, L.page_w - L.gutter - L.outer, L.page_h - L.top - L.bottom,
                   leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="l")
        self.addPageTemplates([
            PageTemplate("R", [fr], onPageEnd=self._decorate, autoNextPageTemplate="L"),
            PageTemplate("L", [fl], onPageEnd=self._decorate, autoNextPageTemplate="R"),
        ])

    def _decorate(self, c, doc):
        n = c.getPageNumber()
        if n < self.body_start or n in self.no_head or n in self.blank_pages:
            return
        L = self.L
        c.saveState()
        c.setFillColorRGB(0.25, 0.25, 0.25)
        sz = 8.5
        c.setFont(fonts.regular(fonts.BODY), sz)
        head = (self.book_title if n % 2 == 1 else self.book_author or self.book_title).upper()
        head = " ".join(head)  # letter-spaced small caps look
        left, right = L.margins(n)
        cx = left + (L.page_w - left - right) / 2
        c.drawCentredString(cx, L.page_h - L.top + 18, head[:90])
        c.setFont(fonts.regular(fonts.BODY), 10)
        c.drawCentredString(cx, L.bottom - 26, str(n))
        c.restoreState()


def novel_styles(trim):
    w = kdp.TRIMS.get(trim, (6, 9))[0]
    size = 10.5 if w <= 5.25 else (11 if w <= 6.5 else 12)
    body = ParagraphStyle("body", fontName=fonts.regular(fonts.BODY), fontSize=size, leading=size * 1.36,
                          alignment=TA_JUSTIFY, firstLineIndent=size * 1.6, hyphenationLang="en_US",
                          embeddedHyphenation=1, uriWasteReduce=0.3)
    first = ParagraphStyle("first", parent=body, firstLineIndent=0)
    num = ParagraphStyle("num", fontName=fonts.regular(fonts.SANS), fontSize=size * 0.85, leading=size * 1.2,
                         alignment=TA_CENTER, textColor=(0.3, 0.3, 0.3))
    ctitle = ParagraphStyle("ctitle", fontName=fonts.italic(fonts.BODY), fontSize=size * 1.9,
                            leading=size * 2.3, alignment=TA_CENTER, spaceAfter=size * 2.5)
    brk = ParagraphStyle("brk", parent=body, alignment=TA_CENTER, firstLineIndent=0, spaceBefore=size * 0.6,
                         spaceAfter=size * 0.6)
    tpt = ParagraphStyle("tpt", fontName=fonts.HEAVY, fontSize=size * 2.6, leading=size * 3.1, alignment=TA_CENTER)
    tps = ParagraphStyle("tps", fontName=fonts.italic(fonts.BODY), fontSize=size * 1.4, leading=size * 1.8,
                         alignment=TA_CENTER)
    tpa = ParagraphStyle("tpa", fontName=fonts.regular(fonts.BODY), fontSize=size * 1.4, leading=size * 1.8,
                         alignment=TA_CENTER)
    small = ParagraphStyle("small", fontName=fonts.regular(fonts.BODY), fontSize=size * 0.78,
                           leading=size * 1.1)
    return dict(body=body, first=first, num=num, ctitle=ctitle, brk=brk, tpt=tpt, tps=tps, tpa=tpa, small=small)


def paragraphs(text):
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    return paras


def build_novel_pdf(path, state, trim, author, numbered_chapters=True, dedication=""):
    fonts.register()
    bible = state["bible"]
    title = bible.get("title", "Untitled")
    subtitle = bible.get("subtitle", "")
    total_words = sum(len(c["text"].split()) for c in state["chapters"])
    st = novel_styles(trim)
    w, h = kdp.TRIMS.get(trim, (6, 9))
    words_per_page = 300 * (w * h) / 54
    est = int(total_words / words_per_page * 1.12) + 6 + 2 * len(state["chapters"]) // 3
    pages = est
    for _ in range(3):
        L = kdp.interior_layout(trim, pages, extra_outer=0.25, extra_inside=0.125, top=0.75, bottom=0.75)
        doc = NovelDoc(path, L, title, author)
        story = []
        # title page (1) + copyright (2)
        story += [_Marker("nohead"), Spacer(1, L.page_h * 0.22), Paragraph(esc(title.upper()), st["tpt"])]
        if subtitle:
            story += [Spacer(1, 10), Paragraph(esc(subtitle), st["tps"])]
        story += [Spacer(1, L.page_h * 0.25), Paragraph(esc(author or ""), st["tpa"]), PageBreak()]
        year = datetime.date.today().year
        cp = (f"{esc(title)}<br/>Copyright \u00a9 {year} {esc(author or 'the author')}. All rights reserved.<br/><br/>"
              "No part of this book may be reproduced in any form without written permission from the "
              "author, except for brief quotations in reviews.<br/><br/>This is a work of fiction. Names, "
              "characters, places and incidents are the products of the author's imagination or are used "
              "fictitiously. Any resemblance to actual persons, living or dead, or events is coincidental.")
        story += [_Marker("nohead"), Spacer(1, L.page_h * 0.45), Paragraph(cp, st["small"])]
        if dedication:
            story += [RectoBreak(), _Marker("nohead"), Spacer(1, L.page_h * 0.25),
                      Paragraph("<i>" + esc(dedication) + "</i>", st["tps"])]
        for i, ch in enumerate(state["chapters"]):
            story.append(RectoBreak())
            if i == 0:
                story.append(_Marker("body_start"))
            story.append(_Marker("chapter", ch["title"]))
            story.append(Spacer(1, L.page_h * 0.16))
            if numbered_chapters:
                label = "&nbsp;&nbsp;&nbsp;".join(" ".join(wd) for wd in ("CHAPTER " + number_words(i + 1).upper()).split())
                story.append(Paragraph(label, st["num"]))
                story.append(Spacer(1, 8))
            story.append(Paragraph(esc(smart_quotes(ch["title"])), st["ctitle"]))
            first = True
            for p in paragraphs(ch["text"]):
                if re.fullmatch(r"[*#~\s\u2022.-]{3,}", p):
                    story.append(Paragraph("*&nbsp;&nbsp;&nbsp;*&nbsp;&nbsp;&nbsp;*", st["brk"]))
                    first = True
                    continue
                story.append(Paragraph(esc(smart_quotes(p)), st["first"] if first else st["body"]))
                first = False
        doc.build(story)
        real = doc.page
        if kdp.inside_margin(real) == kdp.inside_margin(pages):
            break
        pages = real
    # KDP prefers an even count; add a blank page at the end if needed
    while real % 2 or real < kdp.MIN_PAGES:
        _append_blank(path, L)
        real += 1
    return real, doc.chapter_pages


def _append_blank(path, L):
    from pypdf import PdfReader, PdfWriter
    r = PdfReader(path)
    wtr = PdfWriter(clone_from=r)
    wtr.add_blank_page(L.page_w, L.page_h)
    with open(path, "wb") as f:
        wtr.write(f)
