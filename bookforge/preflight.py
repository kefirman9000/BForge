"""Pre-flight checker: inspects a finished book folder against KDP and Etsy
rules before you upload, and writes preflight.txt.

Each result is (level, area, message) with level "ok", "warn" or "fail".
"""
import json
import os
import re
import zipfile

from . import kdp

PT = 72.0

# KDP paperback max page counts (black ink): (white, cream). Large trims are lower.
LARGE_TRIMS = {"8.5 x 11 in": (590, 550), "8.25 x 11 in": (590, 550), "8.5 x 8.5 in": (590, 550)}
DEFAULT_MAX = (828, 776)

TRADEMARKS = ["disney", "marvel", "pokemon", "pokémon", "barbie", "lego", "minecraft", "harry potter", "star wars",
              "frozen", "bluey", "paw patrol", "peppa pig", "hello kitty", "sesame street", "spongebob", "pixar",
              "nintendo", "mario", "sonic", "fortnite", "roblox", "nfl", "nba", "mlb", "nhl", "taylor swift",
              "coca-cola", "mickey", "batman", "spider-man", "spiderman", "superman", "kindle unlimited",
              "amazon", "audible", "etsy bestseller", "barney", "cocomelon", "my little pony", "hot wheels",
              "transformers", "sanrio", "squishmallow", "stanley cup"]
BANNED_TITLE = [r"\bbest[- ]?sell(?:er|ing)\b", r"\bfree\b", r"\b#1\b", r"\bnumber one\b", r"\bon sale\b"]
GENERIC = ["notebook", "journal", "gift", "gifts", "book", "books", "planner"]


def _max_pages(trim, paper):
    w, c = LARGE_TRIMS.get(trim, DEFAULT_MAX)
    if paper == "color":
        return 600
    return c if paper == "cream" else w


def _fonts_embedded(reader):
    missing = set()
    for page in reader.pages:
        res = page.get("/Resources") or {}
        fonts = res.get("/Font") or {}
        try:
            fonts = fonts.get_object()
        except Exception:
            pass
        for _, ref in (fonts.items() if hasattr(fonts, "items") else []):
            f = ref.get_object()
            sub = f.get("/Subtype")
            if sub == "/Type3":
                continue
            desc = f.get("/FontDescriptor")
            if desc is None and "/DescendantFonts" in f:
                desc = f["/DescendantFonts"][0].get_object().get("/FontDescriptor")
            desc = desc.get_object() if desc is not None else None
            if desc is None or not any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3")):
                missing.add(str(f.get("/BaseFont", "?")))
    return missing


def _ink_in(img, box):
    """Fraction of dark pixels inside box (x0, y0, x1, y1) in image pixels."""
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.width, x1), min(img.height, y1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    crop = img.crop((x0, y0, x1, y1)).convert("L")
    hist = crop.histogram()
    dark = sum(hist[:200])
    return dark / max(1, (x1 - x0) * (y1 - y0))


def _ahash(img, n=16):
    g = img.convert("L").resize((n, n))
    px = list(g.getdata())
    avg = sum(px) / len(px)
    return "".join("1" if p < avg else "0" for p in px)


def _hamming(a, b):
    return sum(x != y for x, y in zip(a, b))


def check(book_dir, out_root=None):
    import pypdfium2 as pdfium
    from pypdf import PdfReader
    R = []

    def add(level, area, msg):
        R.append((level, area, msg))

    spec = {}
    try:
        with open(os.path.join(book_dir, "book.json"), encoding="utf-8") as f:
            spec = json.load(f)
    except Exception:
        add("warn", "Book", "book.json missing - can't compare against the book's settings")
    kind = spec.get("type", "")
    trim = spec.get("trim", "8.5 x 11 in" if kind != "novel" else "6 x 9 in")
    paper = spec.get("paper", "white")
    tw, th = kdp.TRIMS.get(trim, (8.5, 11))

    # ---------------- interior ----------------
    interior = os.path.join(book_dir, "KDP", "interior.pdf")
    pages = 0
    if not os.path.exists(interior):
        add("fail", "Interior", "KDP/interior.pdf is missing")
    else:
        reader = PdfReader(interior)
        pages = len(reader.pages)
        mx = _max_pages(trim, paper)
        if pages < kdp.MIN_PAGES:
            add("fail", "Interior", f"{pages} pages - KDP paperbacks need at least {kdp.MIN_PAGES}")
        elif pages > mx:
            add("fail", "Interior", f"{pages} pages - the maximum for {trim} on {paper} paper is {mx}")
        else:
            add("ok", "Interior", f"{pages} pages (allowed {kdp.MIN_PAGES}-{mx} for {trim}, {paper} paper)")
        if pages % 2:
            add("warn", "Interior", "Odd page count - KDP will add a blank page at the end")
        bad = [i + 1 for i, p in enumerate(reader.pages)
               if abs(float(p.mediabox.width) - tw * PT) > 0.6 or abs(float(p.mediabox.height) - th * PT) > 0.6]
        if bad:
            add("fail", "Interior", f"{len(bad)} page(s) are not {trim} (first: page {bad[0]})")
        else:
            add("ok", "Interior", f"Every page is exactly {trim} (no bleed)")
        miss = _fonts_embedded(reader)
        if miss:
            add("fail", "Interior", "Fonts not embedded: " + ", ".join(sorted(miss)[:5]))
        else:
            add("ok", "Interior", "All fonts are embedded")
        # margins: no ink in the outside 0.25 in or inside the minimum gutter
        pdf = pdfium.PdfDocument(interior)
        scale = 40 / 72
        gutter_in = kdp.inside_margin(pages)
        offenders = []
        sample = range(len(pdf)) if len(pdf) <= 160 else range(0, len(pdf), max(1, len(pdf) // 160))
        hashes = []
        for i in sample:
            img = pdf[i].render(scale=scale).to_pil()
            W, H = img.size
            o = 0.25 * 40
            g = gutter_in * 40
            left, right = (g, o) if (i + 1) % 2 == 1 else (o, g)
            strips = [(0, 0, left - 1, H), (W - right + 1, 0, W, H), (0, 0, W, o - 1), (0, H - o + 1, W, H)]
            if max(_ink_in(img, s_) for s_ in strips) > 0.002:
                offenders.append(i + 1)
            if 2 <= i <= 14 and _ink_in(img, (0, 0, W, H)) > 0.03:
                hashes.append(_ahash(img))
        pdf.close()
        if offenders:
            add("fail", "Interior", f"Content too close to the edge or gutter on {len(offenders)} page(s): "
                                    f"{', '.join(map(str, offenders[:8]))}{'...' if len(offenders) > 8 else ''}")
        else:
            add("ok", "Interior", f"Margins safe (0.25 in outside, {gutter_in} in gutter)")
        try:
            with open(os.path.join(book_dir, "pagehash.json"), "w") as f:
                json.dump(hashes, f)
        except OSError:
            pass

    # ---------------- cover ----------------
    cov = os.path.join(book_dir, "KDP", "cover.pdf")
    if not os.path.exists(cov):
        add("fail", "Cover", "KDP/cover.pdf is missing")
    elif pages:
        reader = PdfReader(cov)
        p0 = reader.pages[0]
        cw, ch = float(p0.mediabox.width), float(p0.mediabox.height)
        ew, eh, spine = kdp.cover_size(trim, max(pages + pages % 2, kdp.MIN_PAGES), paper)
        if abs(cw - ew) > 0.72 or abs(ch - eh) > 0.72:
            add("fail", "Cover", f"Cover is {cw / PT:.3f} x {ch / PT:.3f} in but {pages} pages on {paper} paper needs "
                                 f"{ew / PT:.3f} x {eh / PT:.3f} in (spine {spine / PT:.3f} in). Rebuild the book.")
        else:
            add("ok", "Cover", f"Size {cw / PT:.3f} x {ch / PT:.3f} in matches the spine for {pages} pages")
        miss = _fonts_embedded(reader)
        add("fail" if miss else "ok", "Cover", ("Fonts not embedded: " + ", ".join(sorted(miss))) if miss
            else "All cover fonts are embedded")
        pdf = pdfium.PdfDocument(cov)
        page = pdf[0]
        s = 30 / 72
        img = page.render(scale=s).to_pil()
        b = kdp.BLEED * PT
        # barcode area: bottom-right of the back cover
        bx1 = (b + tw * PT - 0.25 * PT) * s
        bx0 = bx1 - 2.0 * PT * s
        by1 = img.height - (b + 0.25 * PT) * s
        by0 = by1 - 1.2 * PT * s
        crop = img.crop((int(bx0) + 2, int(by0) + 2, int(bx1) - 2, int(by1) - 2)).convert("L")
        avg = sum(crop.getdata()) / max(1, crop.width * crop.height)
        add("ok" if avg > 245 else "warn", "Cover",
            "Barcode area (2 x 1.2 in, back cover bottom-right) is clear" if avg > 245
            else "Something is printed in the barcode area - KDP will cover it with the barcode")
        # spine text only on books with 80+ pages
        sx0 = b + tw * PT
        tp = page.get_textpage()
        spine_text = tp.get_text_bounded(left=sx0 + 1, bottom=0, right=sx0 + spine - 1, top=ch).strip()
        if pages < kdp.SPINE_TEXT_MIN_PAGES and spine_text:
            add("fail", "Cover", f"Spine text on a {pages}-page book - KDP only allows it from 80 pages")
        elif spine_text:
            add("ok", "Cover", "Spine text present (allowed at this page count)")
        pdf.close()

    # ---------------- Kindle (novels) ----------------
    epub = os.path.join(book_dir, "KDP", "kindle.epub")
    if kind == "novel":
        if not os.path.exists(epub):
            add("fail", "Kindle", "KDP/kindle.epub is missing")
        else:
            try:
                z = zipfile.ZipFile(epub)
                first = z.infolist()[0]
                good = first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED and \
                    z.read("mimetype") == b"application/epub+zip" and "META-INF/container.xml" in z.namelist()
                add("ok" if good else "fail", "Kindle", "EPUB structure is valid" if good
                    else "EPUB structure is broken (mimetype/container)")
            except Exception as e:
                add("fail", "Kindle", f"EPUB can't be opened: {e}")
        kc = os.path.join(book_dir, "KDP", "kindle_cover.jpg")
        if os.path.exists(kc):
            from PIL import Image
            with Image.open(kc) as im:
                w, h = im.size
            if w < 625 or h < 1000:
                add("fail", "Kindle", f"Kindle cover {w}x{h} px is below KDP's minimum 625 x 1000")
            elif abs(h / w - 1.6) > 0.05:
                add("warn", "Kindle", f"Kindle cover is {w}x{h} px; KDP's ideal is 1600 x 2560 (1.6:1) - fine, "
                                      f"but it will show with bars on some devices")
            else:
                add("ok", "Kindle", f"Kindle cover {w}x{h} px")

    # ---------------- listing ----------------
    lst = {}
    try:
        with open(os.path.join(book_dir, "listing.json"), encoding="utf-8") as f:
            lst = json.load(f)
    except Exception:
        add("warn", "Listing", "listing.json missing")
    if lst:
        t, st = lst.get("title", ""), lst.get("subtitle", "")
        n = len(t) + len(st)
        add("fail" if n > 200 else "ok", "Listing", f"Title + subtitle: {n}/200 characters")
        txt = " ".join([t, st]).lower()
        for pat in BANNED_TITLE:
            if re.search(pat, txt):
                add("fail", "Listing", f"Title/subtitle uses a phrase KDP doesn't allow: '{re.search(pat, txt).group(0)}'")
        reps = [g for g in GENERIC if len(re.findall(r"\b%s\b" % g, txt)) > 1]
        if reps:
            add("warn", "Listing", f"Repeats generic words ({', '.join(reps)}) - KDP flags keyword stuffing in titles")
        everything = " ".join([t, st, lst.get("description", ""), " ".join(lst.get("keywords", [])),
                               lst.get("etsy_title", ""), " ".join(lst.get("etsy_tags", []))]).lower()
        tms = [tm for tm in TRADEMARKS if re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(tm), everything)]
        if tms:
            add("fail", "Listing", "Possible trademarks in the listing: " + ", ".join(tms))
        else:
            add("ok", "Listing", "No common trademarks found in title, description or keywords")
        d = lst.get("description", "")
        add("fail" if len(d) > 4000 else ("warn" if len(d) < 150 else "ok"), "Listing",
            f"Description: {len(d)}/4000 characters" + (" - quite short, consider expanding" if len(d) < 150 else ""))
        kw = lst.get("keywords", [])
        long_kw = [k for k in kw if len(k) > 50]
        if long_kw:
            add("fail", "Listing", f"{len(long_kw)} KDP keyword(s) over 50 characters")
        add("ok" if len(kw) == 7 else "warn", "Listing", f"{len(kw)}/7 KDP keyword boxes filled")
        if kind != "novel" and spec.get("etsy", True):
            et = lst.get("etsy_title", "")
            add("fail" if len(et) > 140 else "ok", "Etsy", f"Etsy title: {len(et)}/140 characters")
            tags = lst.get("etsy_tags", [])
            bad_tags = [x for x in tags if len(x) > 20]
            if bad_tags or len(set(tags)) != len(tags):
                add("fail", "Etsy", "Etsy tags must be unique and 20 characters or fewer")
            add("ok" if len(tags) == 13 else "warn", "Etsy", f"{len(tags)}/13 Etsy tags")

    # ---------------- Etsy files ----------------
    edir = os.path.join(book_dir, "Etsy")
    if kind != "novel" and os.path.isdir(edir):
        files = [f for f in os.listdir(edir) if f.lower().endswith(".pdf")]
        if len(files) > 5:
            add("fail", "Etsy", f"{len(files)} download files - Etsy allows 5 per listing")
        for f in files:
            size = os.path.getsize(os.path.join(edir, f)) / 1e6
            if size > 20:
                add("fail", "Etsy", f"{f} is {size:.1f} MB - Etsy's limit is 20 MB per file")
            if len(f) > 70:
                add("fail", "Etsy", f"File name too long for Etsy ({len(f)}/70): {f}")
        if files and not any(lv == "fail" and ar == "Etsy" for lv, ar, _ in R):
            add("ok", "Etsy", f"{len(files)} download file(s), all under 20 MB")

    # ---------------- duplicates ----------------
    root = out_root or os.path.dirname(book_dir)
    my_title = (lst.get("title") or spec.get("title") or "").strip().lower()
    my_hash = []
    try:
        with open(os.path.join(book_dir, "pagehash.json")) as f:
            my_hash = json.load(f)
    except Exception:
        pass
    for other in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        od = os.path.join(root, other)
        if od == book_dir or not os.path.isdir(od):
            continue
        try:
            with open(os.path.join(od, "listing.json"), encoding="utf-8") as f:
                ot = json.load(f).get("title", "").strip().lower()
        except Exception:
            ot = ""
        if ot and ot == my_title:
            add("fail", "Duplicates", f"Same title as '{other}' - give each book a unique title")
        try:
            with open(os.path.join(od, "pagehash.json")) as f:
                oh = json.load(f)
            with open(os.path.join(od, "book.json"), encoding="utf-8") as f:
                if json.load(f).get("type") != kind:
                    continue
        except Exception:
            continue
        same = sum(1 for a in my_hash if any(_hamming(a, b_) < 12 for b_ in oh))
        if my_hash and same >= max(3, len(my_hash) // 2):
            add("warn", "Duplicates", f"{same} pages look nearly identical to '{other}' - KDP can reject "
                                      f"near-duplicate books")
    if not any(a == "Duplicates" for _, a, _ in R):
        add("ok", "Duplicates", "No duplicate titles or look-alike pages among your other books")

    add("warn", "Reminder", "When publishing, answer KDP's AI-content question honestly "
                            "(generated text/images count as AI-generated)")
    write_report(book_dir, R)
    return R


ICON = {"ok": "✅", "warn": "⚠️", "fail": "❌"}


def summary(results):
    f = sum(1 for r in results if r[0] == "fail")
    w = sum(1 for r in results if r[0] == "warn" and r[1] != "Reminder")
    if f:
        return "fail", f"{f} problem(s) to fix" + (f", {w} warning(s)" if w else "")
    if w:
        return "warn", f"Ready, with {w} warning(s)"
    return "ok", "Ready to upload"


def format_report(results):
    lvl, msg = summary(results)
    lines = [f"PRE-FLIGHT: {ICON[lvl]} {msg}", ""]
    area = None
    for level, ar, m in results:
        if ar != area:
            lines.append(f"[{ar}]")
            area = ar
        lines.append(f"  {ICON[level]} {m}")
    return "\n".join(lines)


def write_report(book_dir, results):
    with open(os.path.join(book_dir, "preflight.txt"), "w", encoding="utf-8") as f:
        f.write(format_report(results) + "\n")
