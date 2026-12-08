"""Publishing tracker: a schedule that respects KDP's daily new-title limit,
per-book upload status, and the field-by-field KDP upload guide."""
import datetime
import json
import os

from . import kdp, store

STATUSES = ["ready", "scheduled", "uploaded", "live", "skip"]
STATUS_LABEL = {"ready": "Ready", "scheduled": "Scheduled", "uploaded": "Uploaded (in review)", "live": "Live",
                "skip": "Don't publish"}


def _path():
    return os.path.join(store.app_dir(), "publish.json")


def load():
    try:
        with open(_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save(data):
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, _path())


def book_info(d):
    info = {"dir": d, "name": os.path.basename(d)}
    for fn, key in (("book.json", "spec"), ("listing.json", "listing")):
        try:
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                info[key] = json.load(f)
        except Exception:
            info[key] = {}
    try:
        with open(os.path.join(d, "preflight.txt"), encoding="utf-8") as f:
            first = f.readline()
        info["preflight"] = "fail" if "❌" in first else ("warn" if "⚠" in first else "ok")
    except OSError:
        info["preflight"] = "unchecked"
    try:
        from pypdf import PdfReader
        info["pages"] = len(PdfReader(os.path.join(d, "KDP", "interior.pdf")).pages)
    except Exception:
        info["pages"] = 0
    return info


def list_books(root):
    if not root or not os.path.isdir(root):
        return []
    out = []
    for n in os.listdir(root):
        d = os.path.join(root, n)
        if os.path.exists(os.path.join(d, "KDP", "interior.pdf")):
            out.append(d)
    out.sort(key=os.path.getmtime)
    return out


def titles_needed(info):
    """KDP title creations this book uses (paperback, plus the Kindle eBook for novels)."""
    return 2 if info.get("spec", {}).get("type") == "novel" else 1


def plan(root, per_day=3, start=None, include_warnings=True):
    """Gives every ready, unscheduled book a date, filling at most `per_day`
    KDP title creations per day (already scheduled/uploaded days count)."""
    data = load()
    start = start or datetime.date.today()
    used = {}
    for d, rec in data.items():
        if rec.get("date") and rec.get("status") in ("scheduled", "uploaded", "live"):
            used[rec["date"]] = used.get(rec["date"], 0) + rec.get("titles", 1)
    added = 0
    for d in list_books(root):
        rec = data.setdefault(d, {"status": "ready"})
        if rec.get("status") not in ("ready",) or rec.get("date"):
            continue
        info = book_info(d)
        if info["preflight"] == "fail" or (info["preflight"] == "warn" and not include_warnings):
            continue
        need = titles_needed(info)
        day = start
        while used.get(day.isoformat(), 0) + need > per_day:
            day += datetime.timedelta(days=1)
        rec.update(status="scheduled", date=day.isoformat(), titles=need)
        used[day.isoformat()] = used.get(day.isoformat(), 0) + need
        added += 1
    save(data)
    return added


def set_status(d, status, date=None):
    data = load()
    rec = data.setdefault(d, {"status": "ready"})
    rec["status"] = status
    if status == "ready":
        rec.pop("date", None)
    if date:
        rec["date"] = date
    if status in ("uploaded", "live") and not rec.get("date"):
        rec["date"] = datetime.date.today().isoformat()
    save(data)


def set_etsy(d, listing_id):
    data = load()
    data.setdefault(d, {"status": "ready"})["etsy_listing"] = listing_id
    save(data)


# ---------------------------------------------------------------------
# KDP upload guide
# ---------------------------------------------------------------------
def _age_range(spec):
    lvl = spec.get("difficulty", "")
    return {"beginner": ("3", "5"), "easy": ("6", "8")}.get(lvl)


def ai_answers(spec):
    """What to answer in KDP's AI-generated content question."""
    ai = spec.get("ai") or {}
    text = ai.get("text", spec.get("type") == "novel")
    lines = [f"Text: {'YES - AI-generated' if text else 'No'}"]
    if text:
        what = {"novel": "the story text, written by your local model",
                "coloring": "the quotes on the pages", "puzzle": "puzzle words and clues",
                "activity": "some page text"}.get(spec.get("type"), "some text")
        lines[0] += f": {what}"
    lines.append("Images: No (BookForge draws pages and covers with its own code, not an AI image model)")
    lines.append("Translations: No")
    if ai.get("listing"):
        lines.append("Note: the description/keywords were drafted by AI - KDP's question is about the book's content, "
                     "but review that text before using it.")
    return lines


def kdp_steps(d):
    """[(section, [(label, value, copyable)])] for the upload helper."""
    info = book_info(d)
    s, L = info["spec"], info["listing"]
    kind = s.get("type", "")
    pages = info["pages"]
    author = s.get("author") or store.load_settings().get("author", "")
    series = s.get("series") or {}
    steps = []
    det = [("Language", "English", False),
           ("Book title", L.get("title") or s.get("title", ""), True),
           ("Subtitle", L.get("subtitle") or s.get("subtitle", ""), True)]
    if series.get("name"):
        det += [("Series name", series["name"].replace(" series", ""), True),
                ("Series number", str(series.get("number", "")), True)]
    det += [("Author (pen name)", author, True),
            ("Description", L.get("description", ""), True),
            ("Publishing rights", "I own the copyright and I hold the necessary publishing rights", False)]
    ages = _age_range(s)
    det.append(("Sexually explicit content", "No", False))
    if ages:
        det.append(("Reading age", f"{ages[0]} to {ages[1]} years", False))
    det.append(("Primary marketplace", "Amazon.com", False))
    for i, c in enumerate(L.get("categories", [])[:3], 1):
        det.append((f"Category idea {i}", c, True))
    for i, k in enumerate((L.get("keywords") or [])[:7], 1):
        det.append((f"Keyword box {i}", k, True))
    if kind == "lowcontent":
        det.append(("Low-content book", "Tick 'This is a low-content book' (journals/planners don't need an ISBN)", False))
    steps.append(("1. Paperback details", det))

    finish = "Glossy" if kind in ("activity",) or (kind == "puzzle" and s.get("difficulty") in ("beginner", "easy")) else "Matte"
    content = [("ISBN", "Get a free KDP ISBN" if kind != "lowcontent" else "Free KDP ISBN, or skip if low-content", False),
               ("Ink and paper", f"Black & white interior with {s.get('paper', 'white')} paper", False),
               ("Trim size", s.get("trim", ""), False),
               ("Bleed", "No bleed", False),
               ("Cover finish", f"{finish} (suggested)", False),
               ("Manuscript file", os.path.join(d, "KDP", "interior.pdf"), True),
               ("Cover", "Choose 'Upload a cover you already have' (print-ready PDF)", False),
               ("Cover file", os.path.join(d, "KDP", "cover.pdf"), True)]
    content += [("AI-generated content", a, False) for a in ai_answers(s)]
    content.append(("Book preview", f"Launch the Previewer, check the {pages} pages, then Approve", False))
    steps.append(("2. Paperback content", content))
    steps.append(("3. Paperback pricing", [
        ("Territories", "All territories (worldwide rights)", False),
        ("Price", "Use KDP's printing-cost estimate on this page; aim for at least $2-3 royalty per sale", False),
        ("Expanded distribution", "Optional - lower royalty, reaches bookstores/libraries", False)]))
    if kind == "novel":
        steps.append(("4. Kindle eBook (separate title, same details)", [
            ("eBook manuscript", os.path.join(d, "KDP", "kindle.epub"), True),
            ("eBook cover", os.path.join(d, "KDP", "kindle_cover.jpg"), True),
            ("DRM", "Your choice (either is fine)", False),
            ("Link", "After both are live, KDP links the paperback and eBook automatically "
                     "(same title and author)", False)]))
    return steps


KDP_BOOKSHELF = "https://kdp.amazon.com/en_US/bookshelf"


def summary_counts(root):
    data = load()
    today = datetime.date.today().isoformat()
    due = [d for d, r in data.items() if r.get("status") == "scheduled" and r.get("date", "") <= today]
    return {"due_today": len([d for d in due if os.path.isdir(d)])}
