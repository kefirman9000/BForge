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

from .art import Drawing
from reportlab.lib.utils import ImageReader

from . import coloring, cover, fonts, icons, kdp, listing, lowcontent, novel, puzzles, typeset
from .llm import Cancelled, Ollama

BOOK_TYPES = {"coloring": "Coloring book", "activity": "Kids activity book", "puzzle": "Puzzle book",
              "lowcontent": "Journal / planner / log",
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
    rng = random.Random(spec["seed"])
    # record the defaults each builder uses, so book.json always says what was made
    spec.setdefault("trim", "6 x 9 in" if spec.get("type") in ("lowcontent", "novel") else "8.5 x 11 in")
    spec.setdefault("paper", "cream" if spec.get("type") == "novel" else "white")
    # lock in the random choices so the book (and its series) can be recreated
    if spec.get("palette") in (None, "", -1):
        spec["palette"] = rng.randrange(len(cover.PALETTES))
    if spec.get("type") == "coloring" and not spec.get("dna"):
        spec["dna"] = coloring.make_dna(spec["seed"])
    ctx = Ctx(spec, settings, log, progress, cancel)
    kind = spec.get("type")
    t0 = time.time()
    fn = {"coloring": build_coloring, "activity": build_activity, "puzzle": build_puzzle,
          "lowcontent": build_lowcontent,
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
    if style == "kids_objects":
        return icons.kids_objects_page(w, h, seed, detail)
    return coloring.make_page(style, w, h, seed, detail, spec.get("symmetry") or None, spec.get("dna"))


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
    content_calls = getattr(ctx.llm, "calls", 0) if ctx.llm else 0
    ctx.progress(0.86, "Writing the listing")
    lst = listing.make_listing(ctx.llm, kind, title, subtitle, info)
    lst["title"] = title  # keep the user's title on the files that match the cover
    listing.write_listing(out, lst, extra=_upload_notes(kind, info))
    # remember what AI wrote, for KDP's AI-content question
    ctx.spec["ai"] = {"text": bool(content_calls) or kind == "novel", "images": False,
                      "listing": bool(ctx.llm) and getattr(ctx.llm, "calls", 0) > content_calls}
    try:
        with open(os.path.join(out, "book.json"), "w", encoding="utf-8") as f:
            json.dump(ctx.spec, f, indent=1)
    except OSError:
        pass
    if ctx.spec.get("etsy", True) and etsy_pdfs:
        ctx.progress(0.92, "Listing images")
        try:
            listing.listing_images(os.path.join(out, "Etsy"), etsy_pdfs[0] if etsy_pdfs else interior, front,
                                   title, preview_pages or [0])
        except Exception as e:
            ctx.log(f"Listing images skipped: {e}")
    ctx.progress(0.96, "Pre-flight check")
    try:
        from . import preflight
        res = preflight.check(out, ctx.out_root)
        lvl, msg = preflight.summary(res)
        ctx.log(f"Pre-flight: {preflight.ICON[lvl]} {msg} (see preflight.txt)")
        for level, area, m in res:
            if level == "fail":
                ctx.log(f"   \u274c {area}: {m}")
    except Exception as e:
        ctx.log(f"Pre-flight check skipped: {e}")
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
def _ai_list(ctx, count, label, prompt_fn, key, ok):
    """Asks the model for `count` items in batches of up to 10."""
    got = []
    if not ctx.llm:
        return got
    ctx.progress(0.02, f"Choosing {label}")
    try:
        while len(got) < count:
            need = min(10, count - len(got))
            data = ctx.llm.json(f"You create {label} for puzzle books. Reply with JSON only.",
                                prompt_fn(need, [g.get("theme") for g in got][-30:]))
            batch = [p for p in data.get(key, []) if isinstance(p, dict) and ok(p)]
            if not batch:
                break
            got += batch
    except Cancelled:
        raise
    except Exception as e:
        ctx.log(f"AI {label} failed, using built-in lists ({e})")
    return got[:count]


def _word_themes(ctx, count, nwords=16):
    s = ctx.spec
    if s.get("word_lists"):
        lists = s["word_lists"]
        if isinstance(lists, str):
            lists = parse_word_lists(lists)
        if lists:
            return [lists[i % len(lists)] for i in range(count)]
    topic = s.get("theme") or s.get("title")
    themes = _ai_list(
        ctx, count, "word lists",
        lambda need, avoid: (f"Create {need} different word search puzzles for a book about '{topic}' for "
                             f"{puzzles.LEVELS.get(s.get('difficulty'), 'adult')} solvers. Each puzzle has a short "
                             f"theme title and {nwords} single words (3-12 letters, no spaces, family friendly, no "
                             f"brand names). Avoid these themes: {avoid}. "
                             'Return JSON {"puzzles": [{"theme": "...", "words": ["..."]}]}.'),
        "puzzles", lambda p: p.get("words"))
    if len(themes) < count:
        base = [{"theme": k, "words": v.split()} for k, v in puzzles.WORD_LISTS.items()]
        rng = random.Random(s["seed"])
        while len(themes) < count:
            t = dict(rng.choice(base))
            w = t["words"][:]
            rng.shuffle(w)
            themes.append({"theme": t["theme"], "words": w[:nwords]})
    return themes[:count]


def parse_clues(text):
    """Lines 'word: clue' (or 'word - clue'); a line 'Theme:' alone starts a new group."""
    groups, cur = [], {"theme": "Crossword", "entries": []}
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        m = re.match(r"^\s*([A-Za-z]+)\s*[:=\-–]\s*(.+)$", ln)
        if m and " " not in m.group(1):
            cur["entries"].append((m.group(1), m.group(2).strip()))
        elif ln.endswith(":"):
            if cur["entries"]:
                groups.append(cur)
            cur = {"theme": ln[:-1].strip(), "entries": []}
    if cur["entries"]:
        groups.append(cur)
    return groups


def _crossword_sets(ctx, count, nwords):
    s = ctx.spec
    if s.get("clues"):
        groups = parse_clues(s["clues"])
        if groups:
            rng = random.Random(s["seed"] + 5)
            pool = [e for g in groups for e in g["entries"]]
            if len(groups) >= count or len(pool) < nwords * 1.3:
                return [{"theme": groups[i % len(groups)]["theme"], "entries": groups[i % len(groups)]["entries"]}
                        for i in range(count)]
            return [{"theme": groups[0]["theme"], "entries": rng.sample(pool, min(len(pool), nwords + 4))}
                    for _ in range(count)]
    topic = s.get("theme") or s.get("title")
    lvl = puzzles.LEVELS.get(s.get("difficulty"), "adult")
    sets = _ai_list(
        ctx, count, "crossword clues",
        lambda need, avoid: (f"Create {need} crossword puzzles for a book about '{topic}', for {lvl} solvers. "
                             f"Each has a theme title and {nwords + 4} entries: a single word (3-12 letters, no "
                             f"spaces or hyphens) and a short, fair, factual clue that does not contain the word. "
                             f"Avoid these themes: {avoid}. "
                             'Return JSON {"puzzles": [{"theme": "...", "entries": [{"word": "...", "clue": "..."}]}]}.'),
        "puzzles", lambda p: p.get("entries"))
    out = [{"theme": p.get("theme", "Crossword"),
            "entries": [(e.get("word", ""), e.get("clue", "")) for e in p["entries"] if isinstance(e, dict)]}
           for p in sets]
    rng = random.Random(s["seed"] + 9)
    bank = list(puzzles.CLUE_BANK.items())
    while len(out) < count:
        th, ents = rng.choice(bank)
        out.append({"theme": th, "entries": rng.sample(ents, min(len(ents), nwords + 4))})
    return out[:count]


TYPE_WORDS = {"wordsearch": "word searches", "sudoku": "sudoku puzzles", "maze": "mazes",
              "scramble": "word scrambles", "crossword": "crosswords"}
TYPE_LABEL = {"wordsearch": "Word Search", "sudoku": "Sudoku", "maze": "Maze", "scramble": "Word Scramble",
              "crossword": "Crossword"}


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


def _cycle(value, options, i, rng):
    if value == "mixed":
        return options[i % len(options)] if rng is None else rng.choice(options)
    return value


def build_puzzle(ctx):
    s = ctx.spec
    author = _author(s, ctx.settings)
    title = s.get("title") or "Puzzle Book"
    subtitle = s.get("subtitle", "")
    out = ctx.out_dir(title)
    n = int(s.get("count", 50))
    ptype = s.get("puzzle_type", "wordsearch")
    diff = s.get("difficulty", "medium")
    lvl = puzzles.level(diff)
    lvl_name = puzzles.LEVELS.get(diff, diff.title())
    rng = random.Random(s["seed"])
    large = s.get("large_print", True)
    items = []  # (kind, data)
    kinds = ["wordsearch", "sudoku", "maze", "scramble", "crossword"] if ptype == "mixed" else \
        (ptype if isinstance(ptype, list) else [ptype])
    per = {k: n // len(kinds) + (1 if i < n % len(kinds) else 0) for i, k in enumerate(kinds)}
    if "wordsearch" in per:
        size = int(s.get("grid_size") or lvl["grid"])
        nwords = int(s.get("words_per_puzzle") or lvl["words"])
        for t in _word_themes(ctx, per["wordsearch"], nwords):
            g, placed = puzzles.word_search(list(t["words"])[:nwords], size, rng, lvl["dirs"])
            items.append(("wordsearch", (str(t["theme"]).title(), g, placed)))
    if "sudoku" in per:
        for i in range(per["sudoku"]):
            ctx.progress(0.05 + 0.2 * i / max(1, per["sudoku"]), f"Generating sudoku {i + 1}")
            items.append(("sudoku", puzzles.sudoku(rng, givens=lvl["givens"])))
    if "maze" in per:
        shapes = [k for k in puzzles.MAZE_SHAPES if k != "mixed"]
        themes = [k for k in icons.THEMES]
        shape_opt = s.get("maze_shape", "rect")
        theme_opt = s.get("maze_theme", "none")
        size_opt = int(s.get("maze_size") or 0)
        for i in range(per["maze"]):
            ctx.progress(0.25 + 0.05 * i / max(1, per["maze"]), f"Generating maze {i + 1}")
            shape = shapes[(i + rng.randrange(len(shapes))) % len(shapes)] if shape_opt == "mixed" else shape_opt
            theme = themes[i % len(themes)] if theme_opt == "mixed" else (None if theme_opt == "none" else theme_opt)
            cols = size_opt or lvl["maze"]
            if shape == "circle":
                mz = puzzles.theta_maze(max(3, size_opt // 2 if size_opt else lvl["rings"]), rng)
            else:
                rows = int(cols * 1.3) if shape == "rect" else cols
                mz = puzzles.shaped_maze(shape, cols, rows, rng)
            items.append(("maze", (mz, theme)))
    if "scramble" in per:
        lo, hi = lvl["scr"]
        for t in _word_themes(ctx, per["scramble"], 16):
            ws = [w for w in t["words"] if lo <= len(puzzles.clean_word(w)) <= hi] or t["words"]
            items.append(("scramble", (str(t["theme"]).title(), puzzles.scramble(list(ws)[:12], rng))))
    if "crossword" in per:
        nwords = lvl["cross"]
        max_size = {"beginner": 9, "easy": 11, "medium": 15, "hard": 17, "expert": 19}.get(diff, 15)
        for i, cs in enumerate(_crossword_sets(ctx, per["crossword"], nwords)):
            ctx.progress(0.3 + 0.05 * i / max(1, per["crossword"]), f"Building crossword {i + 1}")
            cw = puzzles.crossword(cs["entries"][:nwords + 4], rng, max_size)
            if cw:
                cw["words"] = cw["words"][:]  # keep all placed words
                items.append(("crossword", (str(cs["theme"]).title(), cw)))
    if s.get("shuffle_types") and len(kinds) > 1:
        rng.shuffle(items)
    numbered = [(i + 1, k, d) for i, (k, d) in enumerate(items)]
    maze_lw = lvl["lw"] * float(s.get("line_weight", 1.0))

    def puzzle_pages(b):
        sud_per_page = int(s.get("sudoku_per_page") or (1 if large else 2))
        k = 0
        while k < len(numbered):
            no, kind, data = numbered[k]
            if kind == "sudoku":
                group = []
                while k < len(numbered) and numbered[k][1] == "sudoku" and len(group) < sud_per_page:
                    group.append((numbered[k][0], numbered[k][2]))
                    k += 1

                def f(c, L, pn, group=group):
                    x, y, w, h = L.content_box(pn)
                    cols_ = 2 if len(group) > 2 else 1
                    rows_ = -(-len(group) // cols_)
                    cw, slot = w / cols_, h / rows_
                    for j, (no_, (puz, sol)) in enumerate(group):
                        size = min(cw - 12, slot - 40)
                        gx = x + (j % cols_) * cw + (cw - size) / 2
                        gy = y + h - (j // cols_ + 1) * slot + (slot - size) / 2 - 8
                        puzzles.draw_sudoku(c, gx, gy, size, puz, None, f"Sudoku #{no_}  •  {lvl_name}")
                b.add(f, True)
                continue
            if kind == "wordsearch":
                theme, g, placed = data

                def f(c, L, pn, no=no, theme=theme, g=g, placed=placed):
                    puzzles.draw_word_search(c, L.content_box(pn), f"#{no}  {theme}", g, placed)
            elif kind == "scramble":
                theme, pairs = data

                def f(c, L, pn, no=no, theme=theme, pairs=pairs):
                    puzzles.draw_scramble(c, L.content_box(pn), f"#{no}  Unscramble: {theme}", pairs)
            elif kind == "crossword":
                theme, cw = data

                def f(c, L, pn, no=no, theme=theme, cw=cw):
                    puzzles.draw_crossword(c, L.content_box(pn), f"Crossword #{no}  •  {theme}", cw)
            else:
                mz, theme = data

                def f(c, L, pn, no=no, mz=mz, theme=theme):
                    puzzles.draw_maze_page(c, L.content_box(pn), mz, f"Maze #{no}", theme, maze_lw,
                                           decorate=s.get("maze_decorations", True), seed=s["seed"] + no)
            b.add(f, True)
            k += 1

    def answer_pages(b):
        if not s.get("solutions", True) or not numbered:
            return
        b.ensure_recto() if not b.printable else None
        b.add(typeset.section_page("Solutions"))
        order = [k for k in ("wordsearch", "crossword", "scramble", "sudoku", "maze") if k in kinds]
        for kind in order:
            sols = [t for t in numbered if t[1] == kind]
            per_page = 6 if kind == "sudoku" else 4
            for start in range(0, len(sols), per_page):
                chunk = sols[start:start + per_page]

                def f(c, L, pn, chunk=chunk, kind=kind):
                    x, y, w, h = L.content_box(pn)
                    cols = 2
                    rows = 3 if kind == "sudoku" else 2
                    cw, ch = w / cols, h / rows
                    for j, (no, _, data) in enumerate(chunk):
                        bx = x + (j % cols) * cw
                        by = y + h - (j // cols + 1) * ch
                        box = (bx + 6, by + 6, cw - 12, ch - 12)
                        if kind == "wordsearch":
                            theme, g, placed = data
                            puzzles.draw_word_search(c, box, f"#{no}", g, placed, answers=True)
                        elif kind == "scramble":
                            theme, pairs = data
                            puzzles.draw_scramble(c, box, f"#{no}  {theme}", pairs, answers=True)
                        elif kind == "crossword":
                            theme, cw_ = data
                            puzzles.draw_crossword(c, box, f"#{no}  {theme}", cw_, answers=True, clues=False)
                        elif kind == "sudoku":
                            puz, sol = data
                            size = min(cw, ch) - 34
                            puzzles.draw_sudoku(c, bx + (cw - size) / 2, by + 10, size, puz, sol, f"#{no}")
                        else:
                            mz, theme = data
                            puzzles.draw_maze_page(c, box, mz, f"#{no}", None, 0.7, solution=True,
                                                   decorate=False, small=True)
                b.add(f, True)

    def make_book(trim, printable):
        b = typeset.PageBook(trim, printable=printable)
        b.add(typeset.title_page(title, subtitle, author, title_font=_tfont(s)))
        b.add(typeset.copyright_page(title, author, "puzzle"))
        puzzle_pages(b)
        answer_pages(b)
        if s.get("thank_you", True):
            b.add(typeset.thank_you_page(author, "puzzle book"))
        return b

    ctx.progress(0.4, "Laying out puzzles")
    book = make_book(s.get("trim", "8.5 x 11 in"), False)
    interior = os.path.join(out, "KDP", "interior.pdf")
    pages = book.render(interior, lambda f: ctx.progress(0.4 + 0.2 * f, "Laying out puzzles"), title)
    ctx.log(f"KDP interior: {pages} pages, {len(items)} puzzles ({lvl_name})")
    ctx.progress(0.62, "Making the cover")
    blurb = s.get("blurb") or _default_blurb("puzzle", s, len(items)).replace("puzzles", _type_words(kinds), 1)
    if diff in ("beginner", "easy"):
        blurb = blurb.replace("Sharpen your mind with", "Have fun with")
    if not s.get("solutions", True):
        blurb = blurb.replace(" Full solutions are included at the back of the book.", "")
    cov_pdf = os.path.join(out, "KDP", "cover.pdf")
    sample = None
    first_maze = next((d for k, d in items if k == "maze"), None)
    default_badge = lvl_name.split(" (")[1].rstrip(")").title() if "(" in lvl_name else \
        ("Large print" if large else f"{len(items)} puzzles")
    geo = cover.build_cover(cov_pdf, "puzzle", s.get("trim", "8.5 x 11 in"), pages, s.get("paper", "white"),
                            title, subtitle, author, blurb, s["seed"],
                            badge=s.get("badge", default_badge), **_cover_opts(s))
    front = cover.front_image(cov_pdf, geo, os.path.join(out, "front_cover.jpg"))
    etsy = []
    if s.get("etsy", True):
        for size in _sizes(s):
            pb = make_book(size, True)
            p = os.path.join(out, "Etsy", f"{slugify(title)} - {size}.pdf")
            pb.render(p, None, title)
            etsy.append(p)
    _finish(ctx, out, "puzzle", title, subtitle, author, interior, front, etsy,
            {"summary": blurb, "contents": f"{len(items)} {_type_words(kinds)} ({lvl_name})" +
             (" with solutions" if s.get("solutions", True) else ""), "size": s.get("trim"),
             "pages": pages, "large_print": large, "level": lvl_name}, preview_pages=[2, 3, 4, 5, 6])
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
    if s.get("series_chain") and not s.get("series_context"):
        s["series_context"] = series_context(s["series_chain"])
    out = ctx.out_dir(s.get("title") or (s.get("series") or {}).get("name") or s.get("genre", "Novel"))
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
    kc = cover.kindle_cover(front, os.path.join(out, "KDP", "kindle_cover.jpg"))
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
# Series: new books that share the look and settings of an existing one
# =====================================================================
def _next_title(title, n):
    m = re.match(r"^(.*?)(?:,?\s*(?:Vol\.?|Volume|Book)\s*(\d+))?\s*$", title or "", re.I)
    base = (m.group(1) if m else title).strip() or "Untitled"
    return base, f"{base} Vol. {n}"


def next_in_series(book_dir, count=1, keep_colors=False, variation=0.3):
    """Specs for the next `count` books in the series of the book in book_dir."""
    with open(os.path.join(book_dir, "book.json"), encoding="utf-8") as f:
        prev = json.load(f)
    series = prev.get("series") or {}
    start = int(series.get("number") or 1) + 1
    out = []
    dna = prev.get("dna")
    for k in range(count):
        n = start + k
        s = {key: v for key, v in prev.items() if key not in ("out_dir", "seed", "_fake_llm")}
        s["seed"] = random.randrange(10 ** 9)
        if prev["type"] == "novel":
            base = series.get("name") or prev.get("title")
            if not base and os.path.exists(os.path.join(book_dir, "project.json")):
                base = (novel.load(os.path.join(book_dir, "project.json")).get("bible") or {}).get("title")
            base = (base or "Series") + " series"
            s["title"] = ""
            s["series_from"] = book_dir if k == 0 else ""
            s["series_chain"] = series.get("chain", []) + [book_dir]
            s["premise"] = ""
        else:
            base, s["title"] = _next_title(series.get("name") or prev.get("title"), n)
            if dna:
                s["dna"] = coloring.mutate_dna(dna, s["seed"], variation)
        s["series"] = {"name": base, "number": n, "chain": series.get("chain", []) + [book_dir]}
        if not keep_colors and prev.get("palette") not in (None, "", -1):
            s["palette"] = (int(prev["palette"]) + k + 1) % len(cover.PALETTES)
        out.append(s)
    return out


def series_context(book_dirs):
    """Text describing earlier books of a novel series for the planner."""
    parts = []
    for i, d in enumerate(book_dirs):
        p = os.path.join(d, "project.json")
        if not os.path.exists(p):
            continue
        st = novel.load(p)
        b = st.get("bible") or {}
        chars = "; ".join(f"{c.get('name')} ({c.get('role')}): {c.get('description')}" for c in b.get("characters", []))
        summ = " ".join(c.get("summary", "") for c in st.get("chapters", []))[-2500:]
        parts.append(f"BOOK {i + 1}: {b.get('title')}\nSetting: {b.get('setting')}\nCharacters: {chars}\n"
                     f"Style: {b.get('style')}\nWhat happened: {summ}")
    return "\n\n".join(parts)


# =====================================================================
# Idea generator for the queue
# =====================================================================
def generate_ideas(llm, kind, count, niche=""):
    what = {"coloring": "coloring books (pattern based: mandalas, florals, geometric, stained glass, quotes)",
            "puzzle": "puzzle books (word search, sudoku, mazes, crosswords)",
            "activity": "kids activity books (dot-to-dot, tracing, mazes, spot the difference, counting)",
            "lowcontent": "low-content journals, planners and logbooks",
            "novel": "novels"}[kind]
    prompt = f"""Suggest {count} profitable, specific book ideas for {what} to sell on Amazon KDP and Etsy.
{('Niche / audience focus: ' + niche) if niche else 'Pick underserved niches with clear buyers (gift occasions, hobbies, professions, seasons).'}
No trademarks, brands, celebrities or franchises.
Return JSON {{"ideas": [{{"title": "...", "subtitle": "...", "theme": "...", "notes": "who buys it and why"}}]}}"""
    data = llm.json("You are a self-publishing market researcher. Reply with JSON only.", prompt)
    return [i for i in data.get("ideas", []) if isinstance(i, dict) and i.get("title")][:count]


# =====================================================================
# Kids' activity books
# =====================================================================
def build_activity(ctx):
    from . import activity as A
    s = ctx.spec
    author = _author(s, ctx.settings)
    title = s.get("title") or "My Activity Book"
    subtitle = s.get("subtitle", "")
    out = ctx.out_dir(title)
    n = int(s.get("pages", 40))
    lvl_key = s.get("difficulty", "easy")
    lvl = puzzles.level(lvl_key)
    lvl_name = puzzles.LEVELS.get(lvl_key, lvl_key)
    kinds = s.get("activities") or ["dots", "trace_letters", "spot", "count", "maze", "color"]
    rng = random.Random(s["seed"])
    theme_opt = s.get("maze_theme", "mixed")
    themes = list(icons.THEMES)
    theme_icons = sorted({nm for t in themes for nm in (icons.THEMES[t][0], icons.THEMES[t][1], *icons.THEMES[t][2])})

    # build the page list: tracing runs in order (A-Z / 0-10), the rest rotate
    pages = []
    if "trace_letters" in kinds:
        letters = [chr(ord("A") + i) for i in range(26)]
        pages += [("trace", L_) for L_ in letters]
    if "trace_numbers" in kinds:
        pages += [("trace_num", str(i)) for i in range(11)]
    others = [k for k in kinds if k not in ("trace_letters", "trace_numbers")]
    if s.get("tracing_first", True):
        tracing, pages = pages, []
    else:
        tracing = []
    budget = max(0, n - len(pages) - len(tracing))
    for i in range(budget if others else 0):
        pages.append((others[i % len(others)], None))
    if not s.get("group_types", False):
        rng.shuffle(pages)
    pages = tracing + pages
    items = []  # (no, kind, data)
    for no, (kind, arg) in enumerate(pages, 1):
        if kind == "dots":
            items.append((no, kind, (rng.choice(A.DOT_ICONS), A.DOT_COUNTS.get(lvl_key, 18))))
        elif kind == "spot":
            names = rng.sample(theme_icons, 6)
            k = A.SPOT_COUNTS.get(lvl_key, 5)
            sc = A.scene(500, 300, rng, names, max(k + 5, 10))
            b, diffs = A.make_differences(sc, rng, k, 500, 300, names)
            items.append((no, kind, (sc, b, diffs, len(diffs))))
        elif kind == "count":
            items.append((no, kind, A.counting(rng, lvl_key)))
        elif kind == "maze":
            shape = rng.choice([k_ for k_ in puzzles.MAZE_SHAPES if k_ not in ("mixed",)])
            th = rng.choice(themes) if theme_opt == "mixed" else (None if theme_opt == "none" else theme_opt)
            if shape == "circle":
                mz = puzzles.theta_maze(lvl["rings"], rng)
            else:
                cols = lvl["maze"]
                mz = puzzles.shaped_maze(shape, cols, cols if shape != "rect" else int(cols * 1.3), rng)
            items.append((no, kind, (mz, th)))
        elif kind == "color":
            items.append((no, kind, rng.randrange(10 ** 9)))
        else:
            items.append((no, kind, arg))

    def page_fn(no, kind, data):
        def f(c, L, pn):
            box = L.content_box(pn)
            if kind == "dots":
                A.draw_dots_page(c, box, data[0], data[1], f"Dot-to-dot #{no}")
            elif kind == "spot":
                sc, b, diffs, k = data
                A.draw_spot_page(c, box, f"Spot the difference #{no}", sc, b, diffs, 500, 300, k)
            elif kind == "count":
                A.draw_count_page(c, box, f"Let's count! #{no}", data, s["seed"] + no)
            elif kind == "maze":
                mz, th = data
                puzzles.draw_maze_page(c, box, mz, f"Maze #{no}", th, lvl["lw"], seed=s["seed"] + no)
            elif kind == "color":
                x, y, w, h = box
                d = icons.kids_objects_page(w, h, data, 0.15 if lvl_key in ("beginner", "easy") else 0.4)
                d.draw_pdf(c, x, y, 1, 2.6 if lvl_key in ("beginner", "easy") else 1.6)
            elif kind == "trace":
                icon, word = A.LETTER_WORDS.get(data, (None, None))
                A.draw_trace_page(c, box, data, word, icon, data.lower())
            elif kind == "trace_num":
                x, y, w, h = box
                A.draw_trace_page(c, box, data, A.NUMBER_WORDS[int(data)], None)
                # count-along dots for small numbers
                if 0 < int(data) <= 10:
                    d = Drawing(w, h)
                    for i in range(int(data)):
                        icons.draw_icon(d, "star", w * 0.62 + (i % 5) * w * 0.075, h * 0.93 - (i // 5) * w * 0.075,
                                        w * 0.065)
                    d.draw_pdf(c, x, y, 1, 1.4)
        return f

    def answers(b):
        sols = [t for t in items if t[1] in ("dots", "spot", "count", "maze")]
        if not sols or not s.get("solutions", True):
            return
        b.ensure_recto() if not b.printable else None
        b.add(typeset.section_page("Answers"))
        for start in range(0, len(sols), 4):
            chunk = sols[start:start + 4]

            def f(c, L, pn, chunk=chunk):
                x, y, w, h = L.content_box(pn)
                cw, ch = w / 2, h / 2
                for j, (no, kind, data) in enumerate(chunk):
                    box = (x + (j % 2) * cw + 6, y + h - (j // 2 + 1) * ch + 6, cw - 12, ch - 12)
                    if kind == "dots":
                        A.draw_dots_page(c, box, data[0], data[1], f"#{no}", answers=True, small=True)
                    elif kind == "spot":
                        sc, b_, diffs, k = data
                        A.draw_spot_page(c, box, f"#{no}", sc, b_, diffs, 500, 300, k, answers=True, small=True)
                    elif kind == "count":
                        A.draw_count_page(c, box, f"#{no}", data, s["seed"] + no, answers=True, small=True)
                    else:
                        mz, th = data
                        puzzles.draw_maze_page(c, box, mz, f"#{no}", None, 0.7, solution=True, decorate=False,
                                               small=True)
            b.add(f, True)

    def make_book(trim, printable):
        b = typeset.PageBook(trim, printable=printable)
        b.add(typeset.title_page(title, subtitle, author, title_font=_tfont(s) if s.get("title_font") else
                                 fonts.bold(fonts.KIDS)))
        b.add(typeset.copyright_page(title, author, "activity"))
        if not printable and s.get("belongs_to", True):
            b.add(typeset.belongs_to_page())
        for no, kind, data in items:
            b.add(page_fn(no, kind, data), True)
        answers(b)
        if s.get("thank_you", True):
            b.add(typeset.thank_you_page(author, "activity book"))
        return b

    ctx.progress(0.3, "Drawing activity pages")
    book = make_book(s.get("trim", "8.5 x 11 in"), False)
    interior = os.path.join(out, "KDP", "interior.pdf")
    pages_n = book.render(interior, lambda f: ctx.progress(0.3 + 0.3 * f, "Drawing activity pages"), title)
    ctx.log(f"KDP interior: {pages_n} pages, {len(items)} activities ({lvl_name})")
    names = [A.ACTIVITIES[k] .lower() for k in kinds if k in A.ACTIVITIES]
    blurb = s.get("blurb") or (
        f"Hours of screen-free fun! {title} is packed with {len(items)} activities: "
        f"{', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]}. "
        f"Big, clear pages made for {lvl_name.split('(')[-1].rstrip(')') if '(' in lvl_name else 'young learners'}, "
        f"with answers at the back.\n\nPerfect for road trips, rainy days, classrooms and gifts.")
    ctx.progress(0.62, "Making the cover")
    cov_pdf = os.path.join(out, "KDP", "cover.pdf")
    sample = icons.kids_objects_page(400, 520, s["seed"], 0.15)
    badge = lvl_name.split("(")[-1].rstrip(")").title() if "(" in lvl_name else ""
    geo = cover.build_cover(cov_pdf, "coloring", s.get("trim", "8.5 x 11 in"), pages_n, s.get("paper", "white"),
                            title, subtitle, author, blurb, s["seed"], sample_drawing=sample, sample_lw=2.4,
                            style="floral", badge=s.get("badge", badge),
                            back_samples=[icons.kids_objects_page(400, 520, s["seed"] + k, 0.15) for k in (1, 2, 3)],
                            font_key=s.get("title_font") or "kids", palette=_cover_opts(s)["palette"])
    front = cover.front_image(cov_pdf, geo, os.path.join(out, "front_cover.jpg"))
    etsy = []
    if s.get("etsy", True):
        for size in _sizes(s):
            pb = make_book(size, True)
            p = os.path.join(out, "Etsy", f"{slugify(title)} - {size}.pdf")
            pb.render(p, None, title)
            etsy.append(p)
    _finish(ctx, out, "activity", title, subtitle, author, interior, front, etsy,
            {"summary": blurb, "contents": f"{len(items)} kids activities: {', '.join(names)} ({lvl_name})",
             "size": s.get("trim"), "pages": pages_n, "audience": lvl_name}, preview_pages=[2, 3, 4, 5, 6])
    return out
