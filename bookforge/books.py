"""Book builders: turn a job spec into upload-ready files.

Output folder per book:
  KDP/   interior.pdf, cover.pdf, kindle.epub + kindle_cover.jpg (novels)
  Etsy/  printable PDFs (US Letter + A4) and listing images
  listing.txt / listing.json, front_cover.jpg, book.json (the spec)
"""
import json
import os
import random
import re
import shutil
import time

from PIL import Image, ImageOps
from reportlab.lib.utils import ImageReader

from . import coloring, cover, fonts, kdp, listing, lowcontent, novel, puzzles, typeset
from .llm import Cancelled, Ollama

BOOK_TYPES = {"coloring": "Coloring book", "puzzle": "Puzzle book", "lowcontent": "Journal / planner / log",
              "novel": "Novel"}

IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")

DEFAULT_QUOTES = [
    "Bloom where you are planted", "Breathe in calm, breathe out worry", "Small steps every day",
    "You are stronger than you think", "Choose joy", "Be kind to your mind", "Progress over perfection",
    "Let it be easy", "Good things take time", "Collect moments not things", "Stay wild at heart",
    "Do more of what makes you happy", "Today is a good day", "Grow through what you go through",
    "Find magic in the ordinary", "Slow down and enjoy the view", "Kindness is always in style",
    "Make today amazing", "Dream big start small", "Peace begins with a smile", "One day at a time",
    "Be the sunshine", "Hope is a beautiful thing", "Keep going you are doing great",
]


def slugify(t):
    t = re.sub(r"[^A-Za-z0-9 _-]", "", t).strip()
    t = re.sub(r"\s+", " ", t)
    return t[:80] or "Untitled"


class Ctx:
    def __init__(self, spec, settings, log=print, progress=lambda f, m="": None, cancel=lambda: False):
        self.spec = spec
        self.settings = settings
        self.log = log
        self._progress = progress
        self.cancel = cancel
        self.llm = None
        url = settings.get("ollama_url", "http://localhost:11434")
        model = spec.get("model") or settings.get("ollama_model") or "llama3.1:8b"
        ol = Ollama(url, model, float(settings.get("temperature", 0.8)), int(settings.get("num_ctx", 8192)),
                    cancel=cancel)
        if spec.get("use_ai", True) and ol.available():
            self.llm = ol
        self.out_root = settings.get("output_dir") or os.path.join(os.path.expanduser("~"), "Documents", "BookForge")

    def progress(self, f, msg=""):
        if self.cancel():
            raise Cancelled()
        self._progress(max(0.0, min(1.0, f)), msg)

    def out_dir(self, title):
        d = self.spec.get("out_dir")
        if not d:
            d = os.path.join(self.out_root, slugify(title))
            base, k = d, 2
            while os.path.exists(d) and not os.path.exists(os.path.join(d, "project.json")):
                d = f"{base} ({k})"
                k += 1
            self.spec["out_dir"] = d
        os.makedirs(os.path.join(d, "KDP"), exist_ok=True)
        if self.spec.get("etsy", True) and self.spec["type"] != "novel":
            os.makedirs(os.path.join(d, "Etsy"), exist_ok=True)
        with open(os.path.join(d, "book.json"), "w", encoding="utf-8") as f:
            json.dump(self.spec, f, indent=1)
        return d


# =====================================================================
def run_job(spec, settings, log=print, progress=lambda f, m="": None, cancel=lambda: False):
    fonts.register()
    spec = dict(spec)
    spec.setdefault("seed", random.randrange(10 ** 9))
    ctx = Ctx(spec, settings, log, progress, cancel)
    kind = spec.get("type")
    t0 = time.time()
    fn = {"coloring": build_coloring, "puzzle": build_puzzle, "lowcontent": build_lowcontent,
          "novel": build_novel}[kind]
    out = fn(ctx)
    log(f"Finished in {time.time() - t0:.0f}s -> {out}")
    return out


def _author(spec, settings):
    return spec.get("author") or settings.get("author") or ""


def _cover_opts(s):
    """Shared cover customisation from the spec."""
    pal = s.get("palette")
    return {"palette": None if pal in (None, "", -1) else int(pal), "font_key": s.get("title_font") or None}


def _tfont(s):
    return cover.title_font(s.get("title_font"), fonts.HEAVY)


def _sizes(s):
    want = s.get("etsy_sizes") or list(kdp.PRINTABLE)
    return [k for k in kdp.PRINTABLE if k in want]



# ---------------------------------------------------------------------
class ImageArt:
    """Lets an imported picture stand in for a Drawing."""

    def __init__(self, path, threshold=False):
        im = Image.open(path)
        im = ImageOps.exif_transpose(im).convert("L")
        im = ImageOps.autocontrast(im, cutoff=1)
        if threshold:
            im = im.point(lambda v: 255 if v > 165 else 0)
        self.img = im
        self.w, self.h = im.size
        self.reader = ImageReader(im)

    def draw_pdf(self, c, x0, y0, scale=1.0, lw=1.0, color=None):
        c.drawImage(self.reader, x0, y0, self.w * scale, self.h * scale)


def _design(spec, i, w, h, images, quotes):
    """Drawing (or ImageArt) for design number i fitted to w x h."""
    seed = int(spec["seed"]) * 1009 + i * 7919
    style = spec.get("style", "mandala")
    detail = float(spec.get("detail", 0.7))
    if images:
        return images[i % len(images)]
    if style == "quotes":
        q = quotes[i % len(quotes)]
        return coloring.quote_page(w, h, q, seed, detail, fonts.HEAVY)
    return coloring.make_page(style, w, h, seed, detail, spec.get("symmetry") or None)


def _draw_design(c, art_obj, x, y, w, h, lw):
    s = min(w / art_obj.w, h / art_obj.h)
    art_obj.draw_pdf(c, x + (w - art_obj.w * s) / 2, y + (h - art_obj.h * s) / 2, s, lw)


def _load_images(spec):
    folder = spec.get("image_folder")
    if not folder or not os.path.isdir(folder):
        return []
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(IMG_EXT))
    return [ImageArt(os.path.join(folder, f), spec.get("threshold", False)) for f in files]


# =====================================================================
# Coloring
# =====================================================================
def _quotes(ctx, n):
    s = ctx.spec
    if s.get("quotes"):
        return [q for q in s["quotes"] if q.strip()]
    if ctx.llm:
        ctx.progress(0.02, "Writing quotes")
        try:
            data = ctx.llm.json(
                "You write short original uplifting quotes. Reply with JSON only.",
                f"Write {n} short, original, positive quotes (3 to 9 words each) for a coloring book about "
                f"'{s.get('theme') or s.get('title')}'. Do not quote famous people or song lyrics. "
                'Return JSON {"quotes": ["..."]}.')
            qs = [str(q).strip().strip('"') for q in data.get("quotes", []) if 2 < len(str(q)) < 70]
            if qs:
                return qs
        except Cancelled:
            raise
        except Exception as e:
            ctx.log(f"Quote generation failed, using built-in quotes ({e})")
    return DEFAULT_QUOTES


def build_coloring(ctx):
    s = ctx.spec
    author = _author(s, ctx.settings)
    title = s.get("title") or "Coloring Book"
    subtitle = s.get("subtitle", "")
    out = ctx.out_dir(title)
    n = int(s.get("pages", 40))
    lw = coloring.line_width(float(s.get("detail", 0.7))) * float(s.get("line_weight", 1.0))
    images = _load_images(s)
    if images:
        n = len(images) if not s.get("pages") else n
        ctx.log(f"Using {len(images)} imported images")
    quotes = _quotes(ctx, n) if s.get("style") == "quotes" else []
    single = s.get("single_sided", True)

    border = s.get("border", False)

    def design_page(i):
        def f(c, L, pn):
            x, y, w, h = L.content_box(pn)
            if border:
                c.setLineWidth(max(1.5, lw * 1.4))
                c.roundRect(x, y, w, h, 14)
                x, y, w, h = x + 12, y + 12, w - 24, h - 24
            _draw_design(c, _design(s, i, w, h, images, quotes), x, y, w, h, lw)
        return f

    def make_book(trim, printable):
        b = typeset.PageBook(trim, printable=printable, numbered=s.get("page_numbers", False))
        b.add(typeset.title_page(title, subtitle, author, title_font=_tfont(s)), False)
        b.add(typeset.copyright_page(title, author, "coloring"), False)
        if not printable and s.get("belongs_to", True):
            b.add(typeset.belongs_to_page(), False)
            b.blank()
        if s.get("test_page", True):
            b.add(typeset.color_test_page())
            if not printable and single:
                b.blank()
        for i in range(n):
            if not printable and single:
                b.ensure_recto()
            b.add(design_page(i))
            if not printable and single:
                b.blank()
        if s.get("thank_you", True):
            b.ensure_recto() if not printable else None
            b.add(typeset.thank_you_page(author, "coloring book"), False)
        return b

    ctx.progress(0.05, "Drawing interior pages")
    book = make_book(s.get("trim", "8.5 x 11 in"), False)
    interior = os.path.join(out, "KDP", "interior.pdf")
    pages = book.render(interior, lambda f: ctx.progress(0.05 + 0.55 * f, "Drawing interior pages"), title)
    ctx.log(f"KDP interior: {pages} pages")
    L = book.layout()
    x, y, w, h = L.content_box(1)
    sample = _design(s, 0, w, h, images, quotes)
    ctx.progress(0.62, "Making the cover")
    blurb = s.get("blurb") or _default_blurb("coloring", s, n)
    cov_pdf = os.path.join(out, "KDP", "cover.pdf")
    geo = cover.build_cover(cov_pdf, "coloring", s.get("trim", "8.5 x 11 in"), pages, s.get("paper", "white"),
                            title, subtitle, author, blurb, s["seed"], sample_drawing=sample, sample_lw=lw,
                            style=s.get("style", "mandala") if s.get("style") not in ("quotes", "mixed") else "floral",
                            back_samples=[_design(s, k, w, h, images, quotes) for k in (1, 2, 3)],
                            badge=s.get("badge", ""), **_cover_opts(s))
    front = cover.front_image(cov_pdf, geo, os.path.join(out, "front_cover.jpg"))
    etsy_pdfs = []
    if s.get("etsy", True):
        for size in _sizes(s):
            ctx.progress(0.7, f"Printable PDF ({size})")
            pb = make_book(size, True)
            p = os.path.join(out, "Etsy", f"{slugify(title)} - {size}.pdf")
            pb.render(p, None, title)
            etsy_pdfs.append(p)
    _finish(ctx, out, "coloring", title, subtitle, author, interior, front, etsy_pdfs,
            {"summary": blurb, "contents": f"{n} single-sided designs" if single else f"{n} designs",
             "size": s.get("trim"), "pages": pages, "style": coloring.STYLES.get(s.get("style"), s.get("style")),
             "audience": "kids" if float(s.get("detail", 0.7)) < 0.35 else "adults and teens"},
            preview_pages=list(range(3 if s.get("test_page", True) else 2, 8)))
    return out


def _default_blurb(kind, s, n):
    theme = s.get("theme") or s.get("title", "")
    if kind == "coloring":
        lvl = "big, bold designs perfect for little hands" if float(s.get("detail", 0.7)) < 0.35 else \
            "intricate, original designs to help you relax and unwind"
        return (f"Slow down and enjoy {n} {lvl}. Every page in {s.get('title')} is printed on one side "
                f"only, so markers and gel pens won't ruin the next design.\n\nInside you'll find {theme.lower()} "
                f"pages ranging from calm and simple to wonderfully detailed. A thoughtful gift for any "
                f"occasion.")
    if kind == "puzzle":
        return (f"Sharpen your mind with {n} brand-new puzzles in large, easy-to-read print. Full solutions "
                f"are included at the back of the book.\n\nPerfect for travel, quiet evenings and gifts.")
    return (f"{s.get('title')} gives you {n} thoughtfully designed pages to plan, record and reflect. "
            f"A clean, practical layout that makes it easy to build the habit.\n\nA perfect gift for any occasion.")


def _finish(ctx, out, kind, title, subtitle, author, interior, front, etsy_pdfs, info, preview_pages):
    ctx.progress(0.86, "Writing the listing")
    lst = listing.make_listing(ctx.llm, kind, title, subtitle, info)
    lst["title"] = title  # keep the user's title on the files that match the cover
    listing.write_listing(out, lst, extra=_upload_notes(kind, info))
    if ctx.spec.get("etsy", True) and etsy_pdfs:
        ctx.progress(0.92, "Listing images")
        try:
            listing.listing_images(os.path.join(out, "Etsy"), etsy_pdfs[0] if etsy_pdfs else interior, front,
                                   title, preview_pages or [0])
        except Exception as e:
            ctx.log(f"Listing images skipped: {e}")
    ctx.progress(1.0, "Done")


def _upload_notes(kind, info):
    lines = ["=== UPLOAD CHECKLIST ===",
             "KDP paperback: upload KDP/interior.pdf as the manuscript and KDP/cover.pdf as the cover",
             f"  (trim {info.get('size')}, no bleed, {info.get('pages')} pages; pick the same paper type you "
             f"chose here so the spine width matches).",
             "Use KDP's Previewer before publishing. Mark 'AI-generated content' honestly in the KDP form if asked."]
    if kind == "novel":
        lines.append("Kindle eBook: upload KDP/kindle.epub and KDP/kindle_cover.jpg.")
    else:
        lines.append("Etsy/Gumroad: upload the PDFs in Etsy/ as the digital files and the listing images.")
    return "\n".join(lines)


# =====================================================================
# Puzzle books
# =====================================================================
def _word_themes(ctx, count):
    s = ctx.spec
    if s.get("word_lists"):
        lists = s["word_lists"]
        if isinstance(lists, str):
            lists = parse_word_lists(lists)
        if lists:
            return [lists[i % len(lists)] for i in range(count)]
    themes = []
    if ctx.llm:
        ctx.progress(0.02, "Choosing puzzle words")
        try:
            while len(themes) < count:
                need = min(12, count - len(themes))
                data = ctx.llm.json(
                    "You create word lists for word search puzzles. Reply with JSON only.",
                    f"Create {need} different word search puzzles for a book about '{s.get('theme') or s.get('title')}'. "
                    f"Each puzzle has a short theme title and 16 single words (4-12 letters, no spaces, family "
                    f"friendly, no brand names). Avoid these themes: {[t['theme'] for t in themes][-30:]}. "
                    'Return JSON {"puzzles": [{"theme": "...", "words": ["..."]}]}.')
                got = [p for p in data.get("puzzles", []) if isinstance(p, dict) and p.get("words")]
                if not got:
                    break
                themes += got
        except Cancelled:
            raise
        except Exception as e:
            ctx.log(f"Word list generation failed, using built-in lists ({e})")
    if len(themes) < count:
        base = [{"theme": k, "words": v.split()} for k, v in puzzles.WORD_LISTS.items()]
        rng = random.Random(s["seed"])
        while len(themes) < count:
            t = dict(rng.choice(base))
            w = t["words"][:]
            rng.shuffle(w)
            themes.append({"theme": t["theme"], "words": w[:16]})
    return themes[:count]


TYPE_WORDS = {"wordsearch": "word searches", "sudoku": "sudoku puzzles", "maze": "mazes",
              "scramble": "word scrambles"}


def _type_words(kinds):
    names = [TYPE_WORDS.get(k, k) for k in kinds]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def parse_word_lists(text):
    """Lines like  'Garden: rose, tulip, daisy'  -> [{theme, words}]"""
    out = []
    for ln in text.splitlines():
        if ":" in ln:
            theme, ws = ln.split(":", 1)
        else:
            theme, ws = "Words", ln
        words = [w.strip() for w in re.split(r"[,;\s]+", ws) if w.strip()]
        if len(words) >= 3:
            out.append({"theme": theme.strip() or "Words", "words": words})
    return out


def build_puzzle(ctx):
    s = ctx.spec
    author = _author(s, ctx.settings)
    title = s.get("title") or "Puzzle Book"
    subtitle = s.get("subtitle", "")
    out = ctx.out_dir(title)
    n = int(s.get("count", 50))
    ptype = s.get("puzzle_type", "wordsearch")
    diff = s.get("difficulty", "medium")
    rng = random.Random(s["seed"])
    large = s.get("large_print", True)
    items = []  # (kind, data)
    kinds = ["wordsearch", "sudoku", "maze", "scramble"] if ptype == "mixed" else \
        (ptype if isinstance(ptype, list) else [ptype])
    per = {k: n // len(kinds) + (1 if i < n % len(kinds) else 0) for i, k in enumerate(kinds)}
    if "wordsearch" in per:
        size = int(s.get("grid_size") or {"easy": 12, "medium": 15, "hard": 17}.get(diff, 15))
        nwords = int(s.get("words_per_puzzle") or 16)
        for t in _word_themes(ctx, per["wordsearch"]):
            g, placed = puzzles.word_search(list(t["words"])[:nwords], size, rng, diff)
            items.append(("wordsearch", (str(t["theme"]).title(), g, placed)))
    if "sudoku" in per:
        for i in range(per["sudoku"]):
            ctx.progress(0.05 + 0.2 * i / max(1, per["sudoku"]), f"Generating sudoku {i + 1}")
            items.append(("sudoku", puzzles.sudoku(rng, diff)))
    if "maze" in per:
        cols = int(s.get("maze_size") or {"easy": 12, "medium": 20, "hard": 30}.get(diff, 20))
        for i in range(per["maze"]):
            rows = int(cols * 1.3)
            m = puzzles.maze(cols, rows, rng)
            items.append(("maze", (cols, rows, m, puzzles.maze_solution(m, cols, rows))))
    if "scramble" in per:
        for t in _word_themes(ctx, per["scramble"]):
            items.append(("scramble", (str(t["theme"]).title(), puzzles.scramble(list(t["words"])[:12], rng))))
    if s.get("shuffle_types") and len(kinds) > 1:
        rng.shuffle(items)

    def puzzle_pages(b):
        sud_per_page = int(s.get("sudoku_per_page") or (1 if large else 2))
        k = 0
        num = 0
        while k < len(items):
            kind, data = items[k]
            if kind == "sudoku":
                group = []
                while k < len(items) and items[k][0] == "sudoku" and len(group) < sud_per_page:
                    num += 1
                    group.append((num, items[k][1]))
                    k += 1

                def f(c, L, pn, group=group):
                    x, y, w, h = L.content_box(pn)
                    cols_ = 2 if len(group) > 2 else 1
                    rows_ = -(-len(group) // cols_)
                    cw, slot = w / cols_, h / rows_
                    for j, (no, (puz, sol)) in enumerate(group):
                        size = min(cw - 12, slot - 40)
                        gx = x + (j % cols_) * cw + (cw - size) / 2
                        gy = y + h - (j // cols_ + 1) * slot + (slot - size) / 2 - 8
                        puzzles.draw_sudoku(c, gx, gy, size, puz, None, f"Puzzle #{no}  •  {diff.title()}")
                b.add(f, True)
                continue
            num += 1
            if kind == "wordsearch":
                theme, g, placed = data

                def f(c, L, pn, no=num, theme=theme, g=g, placed=placed):
                    puzzles.draw_word_search(c, L.content_box(pn), f"#{no}  {theme}", g, placed)
            elif kind == "scramble":
                theme, pairs = data

                def f(c, L, pn, no=num, theme=theme, pairs=pairs):
                    puzzles.draw_scramble(c, L.content_box(pn), f"#{no}  Unscramble: {theme}", pairs)
            else:
                cols, rows, m, sol = data

                def f(c, L, pn, no=num, cols=cols, rows=rows, m=m):
                    puzzles.draw_maze(c, L.content_box(pn), cols, rows, m, f"Maze #{no}")
            b.add(f, True)
            k += 1

    def answer_pages(b):
        if not s.get("solutions", True):
            return
        b.ensure_recto() if not b.printable else None
        b.add(typeset.section_page("Solutions"))
        per_page = 4
        num = 0
        sols = []
        for kind, data in items:
            num += 1
            sols.append((num, kind, data))
        for start in range(0, len(sols), per_page if sols and sols[0][1] != "sudoku" else 6):
            chunk = sols[start:start + (per_page if sols[start][1] != "sudoku" else 6)]

            def f(c, L, pn, chunk=chunk):
                x, y, w, h = L.content_box(pn)
                n_ = len(chunk)
                cols = 2
                rows = 2 if chunk[0][1] != "sudoku" else 3
                cw, ch = w / cols, h / rows
                for j, (no, kind, data) in enumerate(chunk):
                    bx = x + (j % cols) * cw
                    by = y + h - (j // cols + 1) * ch
                    box = (bx + 6, by + 6, cw - 12, ch - 12)
                    if kind == "wordsearch":
                        theme, g, placed = data
                        puzzles.draw_word_search(c, box, f"#{no}", g, placed, answers=True)
                    elif kind == "scramble":
                        theme, pairs = data
                        puzzles.draw_scramble(c, box, f"#{no}  {theme}", pairs, answers=True)
                    elif kind == "sudoku":
                        puz, sol = data
                        size = min(cw, ch) - 34
                        puzzles.draw_sudoku(c, bx + (cw - size) / 2, by + 10, size, puz, sol, f"#{no}")
                    else:
                        cols_, rows_, m, sol = data
                        puzzles.draw_maze(c, box, cols_, rows_, m, f"#{no}", sol, lw=0.8)
            b.add(f, True)

    def make_book(trim, printable):
        b = typeset.PageBook(trim, printable=printable)
        b.add(typeset.title_page(title, subtitle, author, title_font=_tfont(s)))
        b.add(typeset.copyright_page(title, author, "puzzle"))
        puzzle_pages(b)
        answer_pages(b)
        b.add(typeset.thank_you_page(author, "puzzle book"))
        return b

    ctx.progress(0.3, "Laying out puzzles")
    book = make_book(s.get("trim", "8.5 x 11 in"), False)
    interior = os.path.join(out, "KDP", "interior.pdf")
    pages = book.render(interior, lambda f: ctx.progress(0.3 + 0.3 * f, "Laying out puzzles"), title)
    ctx.log(f"KDP interior: {pages} pages")
    ctx.progress(0.62, "Making the cover")
    blurb = s.get("blurb") or _default_blurb("puzzle", s, n).replace("puzzles", _type_words(kinds), 1)
    if not s.get("solutions", True):
        blurb = blurb.replace(" Full solutions are included at the back of the book.", "")
    cov_pdf = os.path.join(out, "KDP", "cover.pdf")
    geo = cover.build_cover(cov_pdf, "puzzle", s.get("trim", "8.5 x 11 in"), pages, s.get("paper", "white"),
                            title, subtitle, author, blurb, s["seed"],
                            badge=s.get("badge", "Large print" if large else f"{n} puzzles"), **_cover_opts(s))
    front = cover.front_image(cov_pdf, geo, os.path.join(out, "front_cover.jpg"))
    etsy = []
    if s.get("etsy", True):
        for size in _sizes(s):
            pb = make_book(size, True)
            p = os.path.join(out, "Etsy", f"{slugify(title)} - {size}.pdf")
            pb.render(p, None, title)
            etsy.append(p)
    _finish(ctx, out, "puzzle", title, subtitle, author, interior, front, etsy,
            {"summary": blurb, "contents": f"{n} {_type_words(kinds)} ({diff})" + (" with solutions" if s.get("solutions", True) else ""), "size": s.get("trim"),
             "pages": pages, "large_print": large}, preview_pages=[2, 3, 4, 5, 6])
    return out


# =====================================================================
# Low-content
# =====================================================================
def build_lowcontent(ctx):
    s = ctx.spec
    author = _author(s, ctx.settings)
    tpl = s.get("template", "lined_wide")
    title = s.get("title") or lowcontent.TEMPLATES.get(tpl, "Journal")
    subtitle = s.get("subtitle", "")
    out = ctx.out_dir(title)
    n = int(s.get("pages", 110))

    def make_book(trim, printable):
        b = typeset.PageBook(trim, printable=printable)
        b.add(typeset.title_page(title, subtitle, author, title_font=_tfont(s)))
        b.add(typeset.copyright_page(title, author, "journal"))
        if s.get("belongs_to", True) and not printable:
            b.add(typeset.belongs_to_page())
            b.blank()
        count = n if not printable else min(n, int(s.get("printable_pages", 30)))
        for i in range(count):
            b.add(lambda c, L, pn, i=i: lowcontent.draw(c, tpl, L.content_box(pn), i, title=title),
                  s.get("page_numbers", False))
        return b

    ctx.progress(0.1, "Drawing pages")
    book = make_book(s.get("trim", "6 x 9 in"), False)
    interior = os.path.join(out, "KDP", "interior.pdf")
    pages = book.render(interior, lambda f: ctx.progress(0.1 + 0.5 * f, "Drawing pages"), title)
    ctx.log(f"KDP interior: {pages} pages")
    ctx.progress(0.62, "Making the cover")
    blurb = s.get("blurb") or _default_blurb("lowcontent", s, n)
    cov_pdf = os.path.join(out, "KDP", "cover.pdf")
    geo = cover.build_cover(cov_pdf, "lowcontent", s.get("trim", "6 x 9 in"), pages, s.get("paper", "white"),
                            title, subtitle, author, blurb, s["seed"],
                            badge=s.get("badge", f"{n} pages"), **_cover_opts(s))
    front = cover.front_image(cov_pdf, geo, os.path.join(out, "front_cover.jpg"))
    etsy = []
    if s.get("etsy", True):
        for size in _sizes(s):
            pb = make_book(size, True)
            p = os.path.join(out, "Etsy", f"{slugify(title)} - {size}.pdf")
            pb.render(p, None, title)
            etsy.append(p)
    _finish(ctx, out, "lowcontent", title, subtitle, author, interior, front, etsy,
            {"summary": blurb, "contents": f"{n} {lowcontent.TEMPLATES.get(tpl, tpl).lower()} pages",
             "size": s.get("trim"), "pages": pages}, preview_pages=[2, 3, 4, 5])
    return out


# =====================================================================
# Novels
# =====================================================================
def build_novel(ctx):
    s = ctx.spec
    if ctx.llm is None and not s.get("_fake_llm"):
        raise RuntimeError("Novels need Ollama. Start Ollama and pick a model in Settings, then press Start again.")
    if s.get("_fake_llm"):
        from .llm import FakeLLM
        ctx.llm = FakeLLM()
    author = _author(s, ctx.settings)
    out = ctx.out_dir(s.get("title") or s.get("genre", "Novel"))
    state_path = os.path.join(out, "project.json")
    if not os.path.exists(state_path):
        novel.save({"spec": s, "chapters": []}, state_path)
    else:
        st = novel.load(state_path)
        st["spec"].update({k: v for k, v in s.items() if k not in ("out_dir",)})
        novel.save(st, state_path)
        ctx.log("Resuming saved manuscript")
    w = novel.NovelWriter(ctx.llm, state_path, ctx.log,
                          lambda f, m="": ctx.progress(0.8 * f, m))
    state = w.run()
    title = state["bible"].get("title") or s.get("title") or "Untitled"
    subtitle = s.get("subtitle") or state["bible"].get("subtitle", "")
    trim = s.get("trim", "6 x 9 in")
    ctx.progress(0.82, "Typesetting the paperback")
    interior = os.path.join(out, "KDP", "interior.pdf")
    pages, _ = typeset.build_novel_pdf(interior, state, trim, author, dedication=s.get("dedication", ""),
                                       numbered_chapters=s.get("numbered_chapters", True))
    ctx.log(f"Paperback interior: {pages} pages, {sum(novel.words(c['text']) for c in state['chapters'])} words")
    ctx.progress(0.88, "Making the cover")
    cov_pdf = os.path.join(out, "KDP", "cover.pdf")
    geo = cover.build_cover(cov_pdf, "novel", trim, max(pages, kdp.MIN_PAGES), s.get("paper", "cream"), title,
                            subtitle, author, s.get("blurb") or state.get("blurb", ""), s["seed"],
                            genre=s.get("genre", ""), **_cover_opts(s))
    front = cover.front_image(cov_pdf, geo, os.path.join(out, "front_cover.jpg"))
    kc = cover.front_image(cov_pdf, geo, os.path.join(out, "KDP", "kindle_cover.jpg"), 1600)
    from .epub import build_epub
    build_epub(os.path.join(out, "KDP", "kindle.epub"), state, author, kc,
               numbered_chapters=s.get("numbered_chapters", True))
    with open(os.path.join(out, "manuscript.txt"), "w", encoding="utf-8") as f:
        for i, ch in enumerate(state["chapters"]):
            f.write(f"CHAPTER {i + 1}: {ch['title']}\n\n{ch['text']}\n\n\n")
    _finish(ctx, out, "novel", title, subtitle, author, interior, front, [],
            {"summary": state.get("blurb", ""), "genre": s.get("genre"), "size": trim, "pages": pages,
             "logline": state["bible"].get("logline")}, preview_pages=[])
    if not s.get("title"):
        target = os.path.join(os.path.dirname(out), slugify(title))
        if not os.path.exists(target):
            try:
                os.rename(out, target)
                out = target
            except OSError:
                pass
    return out


# =====================================================================
# Idea generator for the queue
# =====================================================================
def generate_ideas(llm, kind, count, niche=""):
    what = {"coloring": "coloring books (pattern based: mandalas, florals, geometric, stained glass, quotes)",
            "puzzle": "puzzle books (word search, sudoku, mazes)",
            "lowcontent": "low-content journals, planners and logbooks",
            "novel": "novels"}[kind]
    prompt = f"""Suggest {count} profitable, specific book ideas for {what} to sell on Amazon KDP and Etsy.
{('Niche / audience focus: ' + niche) if niche else 'Pick underserved niches with clear buyers (gift occasions, hobbies, professions, seasons).'}
No trademarks, brands, celebrities or franchises.
Return JSON {{"ideas": [{{"title": "...", "subtitle": "...", "theme": "...", "notes": "who buys it and why"}}]}}"""
    data = llm.json("You are a self-publishing market researcher. Reply with JSON only.", prompt)
    return [i for i in data.get("ideas", []) if isinstance(i, dict) and i.get("title")][:count]
