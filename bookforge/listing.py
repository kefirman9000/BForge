"""Store listing text (KDP + Etsy/Gumroad) and listing images."""
import json
import os
import re

from .llm import Cancelled

SYSTEM = ("You are an expert self-publishing marketer for Amazon KDP and Etsy. You write honest, specific, "
          "keyword-rich listings. Never claim awards or reviews, never mention other authors, brands or "
          "trademarks, never call the book AI-generated or mention AI. Reply only with JSON.")

KIND_WORDS = {
    "coloring": "coloring book",
    "puzzle": "puzzle book",
    "lowcontent": "journal / notebook",
    "novel": "novel",
    "activity": "kids activity book",
}


def _clip(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0]


def _clean_tag(t, n):
    t = re.sub(r"[^a-z0-9 ]", "", str(t).lower()).strip()
    return t[:n].strip()


def normalize(data, title, subtitle):
    out = {
        "title": _clip(data.get("title") or title, 200),
        "subtitle": _clip(data.get("subtitle") or subtitle, 200),
        "description": str(data.get("description") or "").strip()[:4000],
        "keywords": [],
        "categories": [str(c)[:120] for c in (data.get("categories") or [])][:3],
        "etsy_title": _clip(data.get("etsy_title") or title, 140),
        "etsy_tags": [],
        "etsy_description": str(data.get("etsy_description") or data.get("description") or "").strip()[:4000],
    }
    seen = set()
    for k in data.get("keywords") or []:
        k = _clip(re.sub(r"[^\w\s'-]", "", str(k)), 50).lower()
        if k and k not in seen:
            seen.add(k)
            out["keywords"].append(k)
    out["keywords"] = out["keywords"][:7]
    seen = set()
    for t in data.get("etsy_tags") or []:
        t = _clean_tag(t, 20)
        if t and t not in seen:
            seen.add(t)
            out["etsy_tags"].append(t)
    extra = ["printable pdf", "instant download", "digital download", "gift idea", "print at home",
             "us letter and a4", "activity pages", "relaxing activity", "screen free fun", "rainy day activity",
             "birthday gift", "holiday gift", "stocking stuffer", "kids activity", "adult activity"]
    for t in extra:
        if len(out["etsy_tags"]) >= 13:
            break
        if t not in out["etsy_tags"]:
            out["etsy_tags"].append(t)
    out["etsy_tags"] = out["etsy_tags"][:13]
    return out


def fallback(kind, title, subtitle, info):
    kw = KIND_WORDS.get(kind, "book")
    desc = (f"{title}{': ' + subtitle if subtitle else ''}.\n\n"
            f"{info.get('summary', '')}\n\n"
            f"Inside you'll find {info.get('contents', 'original pages')}.\n"
            f"Printed {info.get('size', '')}. A thoughtful gift for birthdays, holidays or just because.").strip()
    base = re.findall(r"[a-z]+", (title + " " + (subtitle or "")).lower())
    tags = [kw, f"{kw} for adults" if kind != "novel" else "fiction book", "gift idea", "printable pdf",
            "instant download"] + base[:8]
    return {"title": title, "subtitle": subtitle, "description": desc,
            "keywords": [kw, f"{kw} gift", f"{base[0] if base else ''} {kw}".strip(), "gift for women",
                         "gift for men", "relaxing activity", "birthday gift"],
            "categories": [], "etsy_title": f"{title} - Printable {kw.title()} PDF",
            "etsy_tags": tags, "etsy_description": desc}


def make_listing(llm, kind, title, subtitle, info):
    """info: dict with summary, contents, size, audience, pages."""
    if llm is not None:
        prompt = f"""Write the store listing for this {KIND_WORDS.get(kind, 'book')}.
Title: {title}
Subtitle: {subtitle}
Details: {json.dumps(info, ensure_ascii=False)}

Return JSON with:
"title" (keep the given title unless it can be clearly improved for search),
"subtitle" (keyword-rich, under 150 characters),
"description" (Amazon description, 150-250 words, short paragraphs, may use <b>, <br>, <ul><li> tags),
"keywords" (exactly 7 Amazon backend keyword phrases, each under 50 characters, no repeats of title words),
"categories" (3 suggested Amazon browse category paths),
"etsy_title" (under 140 characters, front-load the main search phrase),
"etsy_tags" (exactly 13 tags, each 20 characters or fewer),
"etsy_description" (120-200 words, mention it is a printable PDF download and what sizes are included)."""
        try:
            res = normalize(llm.json(SYSTEM, prompt), title, subtitle)
            fb = normalize(fallback(kind, title, subtitle, info), title, subtitle)
            for k in ("description", "keywords", "etsy_tags", "etsy_description"):
                if not res.get(k):
                    res[k] = fb[k]
            return res
        except Cancelled:
            raise
        except Exception:
            pass
    return normalize(fallback(kind, title, subtitle, info), title, subtitle)


def write_listing(out_dir, listing, extra=""):
    with open(os.path.join(out_dir, "listing.json"), "w", encoding="utf-8") as f:
        json.dump(listing, f, indent=2, ensure_ascii=False)
    t = [
        "=== AMAZON KDP ===",
        f"Title: {listing['title']}",
        f"Subtitle: {listing['subtitle']}",
        "",
        "Description:",
        listing["description"],
        "",
        "Keywords (7 boxes):",
        *[f"  {i + 1}. {k}" for i, k in enumerate(listing["keywords"])],
        "",
        "Categories:",
        *[f"  - {c}" for c in listing["categories"]],
        "",
        "=== ETSY / GUMROAD ===",
        f"Title: {listing['etsy_title']}",
        f"Tags: {', '.join(listing['etsy_tags'])}",
        "",
        "Description:",
        listing["etsy_description"],
    ]
    if extra:
        t += ["", extra]
    with open(os.path.join(out_dir, "listing.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(t) + "\n")


def listing_images(out_dir, interior_pdf, front_jpg, title, page_indexes, accent=(30, 70, 110), prefix="listing"):
    """Etsy/Gumroad gallery images: cover + page collage + page close-up."""
    import pypdfium2 as pdfium
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    from .fonts import font_path, HEAVY

    W, H = 2000, 1500
    paths = []
    pdf = pdfium.PdfDocument(interior_pdf)
    page_imgs = []
    for i in page_indexes[:6]:
        if i < len(pdf):
            page_imgs.append(pdf[i].render(scale=1.6).to_pil().convert("RGB"))
    pdf.close()

    def shadowed(canvas, img, xy):
        sh = Image.new("RGBA", (img.width + 40, img.height + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(sh)
        d.rectangle((20, 20, img.width + 20, img.height + 20), fill=(0, 0, 0, 90))
        sh = sh.filter(ImageFilter.GaussianBlur(12))
        canvas.paste(sh, (xy[0] - 12, xy[1] - 6), sh)
        canvas.paste(img, xy)

    bg = tuple(int(min(255, a * 0.25 + 190)) for a in accent)
    # 1: cover + a page
    if front_jpg and os.path.exists(front_jpg):
        im = Image.new("RGB", (W, H), bg)
        cov = Image.open(front_jpg).convert("RGB")
        cov.thumbnail((900, 1300))
        shadowed(im, cov, (180, (H - cov.height) // 2))
        if page_imgs:
            p = page_imgs[0].copy()
            p.thumbnail((800, 1100))
            shadowed(im, p, (1100, (H - p.height) // 2 + 60))
        fp = os.path.join(out_dir, f"{prefix}_1.jpg")
        im.save(fp, quality=90)
        paths.append(fp)
    # 2: collage
    if len(page_imgs) >= 3:
        im = Image.new("RGB", (W, H), bg)
        n = min(len(page_imgs), 5)
        for k in range(n):
            p = page_imgs[k].copy()
            p.thumbnail((620, 860))
            x = 90 + k * (W - 180 - p.width) // max(1, n - 1)
            y = 380 + (60 if k % 2 else 0)
            shadowed(im, p.rotate((k - n // 2) * 3, expand=True, fillcolor=bg), (x, y))
        d = ImageDraw.Draw(im)
        try:
            f = ImageFont.truetype(font_path(HEAVY), 84)
        except Exception:
            f = ImageFont.load_default()
        t = title.upper()
        while d.textlength(t, font=f) > W - 160 and f.size > 30:
            f = ImageFont.truetype(font_path(HEAVY), f.size - 4)
        d.text(((W - d.textlength(t, font=f)) / 2, 120), t, font=f, fill=tuple(max(0, a - 60) for a in accent))
        fp = os.path.join(out_dir, f"{prefix}_2.jpg")
        im.save(fp, quality=90)
        paths.append(fp)
    # 3: close-up of one page
    if page_imgs:
        p = page_imgs[min(1, len(page_imgs) - 1)]
        crop = p.crop((p.width * 0.15, p.height * 0.2, p.width * 0.85, p.height * 0.725))
        crop = crop.resize((W, int(W * crop.height / crop.width)))
        im = Image.new("RGB", (W, H), "white")
        im.paste(crop, (0, (H - crop.height) // 2))
        fp = os.path.join(out_dir, f"{prefix}_3.jpg")
        im.save(fp, quality=90)
        paths.append(fp)
    return paths
