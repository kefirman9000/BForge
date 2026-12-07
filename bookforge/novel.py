"""Novel writing pipeline on a local model. Every step is saved to
project.json so a stopped or crashed run continues where it left off."""
import json
import os
import re

from .llm import Cancelled

GENRES = ["Mystery", "Thriller", "Romance", "Cozy mystery", "Fantasy", "Science fiction", "Horror",
          "Historical fiction", "Literary fiction", "Young adult", "Middle grade adventure",
          "Children's chapter book", "Western", "Adventure", "Paranormal romance", "Dystopian"]

SYSTEM_PLANNER = ("You are an experienced fiction editor and story architect. You plan original, commercially "
                  "appealing novels with clear stakes, rising tension, satisfying arcs and a strong ending. "
                  "Never copy existing books, characters or franchises. Reply only with the JSON asked for.")

SYSTEM_WRITER = ("You are an accomplished novelist writing an original book. Write immersive prose: concrete "
                 "sensory detail, natural dialogue, distinct character voices, varied sentence rhythm, scenes "
                 "rather than summaries. Avoid clichés and purple prose, and avoid repeating phrases. Never add "
                 "headings, chapter numbers, notes, word counts or commentary - output only the story text.")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(state, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def _bible_text(b):
    chars = "; ".join(f"{c.get('name')} ({c.get('role')}): {c.get('description')}" for c in b.get("characters", []))
    return (f"Title: {b.get('title')}\nLogline: {b.get('logline')}\nSetting: {b.get('setting')}\n"
            f"Themes: {', '.join(b.get('themes') or [])}\nStyle: {b.get('style')}\nCharacters: {chars}")


def clean_prose(text):
    lines = []
    for ln in text.replace("\r", "").split("\n"):
        s = ln.strip()
        low = s.lower()
        if not s:
            lines.append("")
            continue
        if s.startswith("#") or re.match(r"^(\*\*)?(chapter|part|scene)\s+[\w\d]+[:.\s-]", low) and len(s) < 80:
            continue
        if re.match(r"^(here is|here's|sure[,!]|certainly|i hope|note:|\(word count|word count|---|\*\*\*$|end of chapter)", low):
            continue
        s = s.replace("**", "").replace("__", "")
        s = re.sub(r"^\*(.+)\*$", r"\1", s)
        lines.append(s)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def words(text):
    return len(text.split())


def series_note(spec):
    ctx = spec.get("series_context")
    if not ctx:
        return ""
    n = (spec.get("series") or {}).get("number", 2)
    return (f"\nThis is book {n} of a series. Keep the same world, tone and main characters (they may grow and "
            f"change), reference earlier events naturally, but tell a NEW self-contained story with a new "
            f"central problem, and a different title from earlier books. Earlier books:\n{ctx}\n")


def default_chapters(target_words):
    return max(3, min(60, round(target_words / 2500)))


class NovelWriter:
    def __init__(self, llm, state_path, log=print, progress=lambda f, m="": None):
        self.llm = llm
        self.path = state_path
        self.log = log
        self.progress = progress
        self.state = load(state_path)

    def save(self):
        save(self.state, self.path)

    # -----------------------------------------------------------------
    def run(self):
        s = self.state
        spec = s["spec"]
        n_ch = int(spec.get("chapters") or default_chapters(int(spec.get("target_words", 30000))))
        if not s.get("bible"):
            self.progress(0.01, "Planning the story")
            s["bible"] = self.make_bible(spec)
            self.save()
            self.log(f"Story bible ready: {s['bible'].get('title')}")
        if not s.get("outline"):
            self.progress(0.03, "Outlining chapters")
            s["outline"] = self.make_outline(spec, s["bible"], n_ch)
            self.save()
            self.log(f"Outline ready: {len(s['outline'])} chapters")
        s.setdefault("chapters", [])
        total = len(s["outline"])
        per_ch = int(spec.get("target_words", 30000)) / total
        for i in range(len(s["chapters"]), total):
            self.progress(0.05 + 0.88 * i / total, f"Writing chapter {i + 1} of {total}")
            text = self.write_chapter(i, per_ch)
            summary = self.summarize(i, text)
            s["chapters"].append({"title": s["outline"][i].get("title") or f"Chapter {i + 1}",
                                  "text": text, "summary": summary})
            self.save()
            self.log(f"Chapter {i + 1}/{total} done ({words(text)} words)")
        if not s.get("blurb"):
            self.progress(0.95, "Writing the back-cover blurb")
            s["blurb"] = self.make_blurb()
            self.save()
        self.progress(1.0, "Manuscript complete")
        return s

    # -----------------------------------------------------------------
    def make_bible(self, spec):
        premise = spec.get("premise") or "Invent a fresh, high-concept premise that fits the genre."
        prompt = f"""Create a story bible for an original {spec.get('genre', 'fiction')} novel.
Audience: {spec.get('audience', 'adults')}. Tone: {spec.get('tone', 'engaging')}.
Point of view: {spec.get('pov', 'third person limited')}, {spec.get('tense', 'past')} tense.
Length: about {spec.get('target_words', 30000)} words.
Premise / ideas from the author: {premise}
{('Working title: ' + spec['title']) if spec.get('title') else 'Invent a memorable, marketable title.'}
{series_note(spec)}

Return JSON with keys: "title", "subtitle" (short, can be "A Novel"), "logline" (one sentence),
"setting", "themes" (list), "style" (prose style notes), "characters" (list of objects with
"name", "role", "description", "goal", "flaw"), "ending" (how the story resolves)."""
        b = self.llm.json(SYSTEM_PLANNER, prompt)
        if spec.get("title"):
            b["title"] = spec["title"]
        b.setdefault("title", "Untitled")
        b.setdefault("characters", [])
        return b

    def make_outline(self, spec, bible, n):
        prompt = f"""Story bible:
{_bible_text(bible)}
Ending: {bible.get('ending', '')}

Write a chapter-by-chapter outline with exactly {n} chapters for this {spec.get('genre', '')} novel.
Use classic structure: hook, inciting incident by chapter {max(1, n // 8)}, rising complications,
midpoint twist, dark moment near chapter {max(2, int(n * 0.8))}, climax and resolution in the final chapters.
Return JSON: {{"chapters": [{{"title": "evocative chapter title", "summary": "2-3 sentences",
"beats": ["3 to 5 concrete scene beats"]}}]}}"""
        best = []
        for _ in range(3):
            data = self.llm.json(SYSTEM_PLANNER, prompt)
            ch = data.get("chapters") if isinstance(data, dict) else data
            ch = [c for c in (ch or []) if isinstance(c, dict)]
            if len(ch) > len(best):
                best = ch
            if len(best) >= n * 0.8:
                break
        if not best:
            raise RuntimeError("The model could not produce an outline.")
        return best[:n]

    def write_chapter(self, i, target):
        s = self.state
        bible, outline = s["bible"], s["outline"]
        ch = outline[i]
        beats = ch.get("beats") or [ch.get("summary", "")]
        parts = max(1, min(len(beats), round(target / 1100)))
        # contiguous beat groups, one per part
        size = -(-len(beats) // parts)
        groups = [beats[k:k + size] for k in range(0, len(beats), size)]
        parts = len(groups)
        story_so_far = "\n".join(f"Ch {k + 1}: {c['summary']}" for k, c in enumerate(s["chapters"][-10:],
                                                                                         start=max(0, len(s["chapters"]) - 10)))
        prev_tail = " ".join(s["chapters"][-1]["text"].split()[-220:]) if s["chapters"] else ""
        plan = "\n".join(f"{k + 1}. {c.get('title')}: {c.get('summary')}" for k, c in enumerate(outline))
        text = ""
        per_part = int(target / parts)
        for p, g in enumerate(groups):
            tail = " ".join(text.split()[-220:]) if text else prev_tail
            last = p == parts - 1
            prompt = f"""STORY BIBLE
{_bible_text(bible)}

FULL OUTLINE
{plan}

STORY SO FAR
{story_so_far or '(this is the opening of the book)'}

{'THE TEXT SO FAR ENDS WITH:' if tail else ''}
{tail}

NOW WRITE: Chapter {i + 1}, "{ch.get('title')}" - part {p + 1} of {parts}.
Chapter summary: {ch.get('summary')}
Cover these beats in this part: {'; '.join(map(str, g))}
Write about {per_part} words of finished prose in {self.state['spec'].get('pov', 'third person')} and
{self.state['spec'].get('tense', 'past')} tense. Continue seamlessly from the text above.
{'End the chapter on a strong closing line or hook.' if last else 'Stop at a natural scene beat; the chapter continues afterwards.'}"""
            chunk = clean_prose(self.llm.chat(SYSTEM_WRITER, prompt, max_tokens=int(per_part * 2.2) + 400))
            if words(chunk) < per_part * 0.5:
                more = clean_prose(self.llm.chat(SYSTEM_WRITER, prompt + "\n\nThe passage so far:\n" + chunk +
                                                 "\n\nContinue the passage from exactly where it stops.",
                                                 max_tokens=int(per_part * 2) + 300))
                chunk = (chunk + "\n\n" + more).strip()
            text = (text + "\n\n" + chunk).strip()
        return text

    def summarize(self, i, text):
        prompt = ("Summarize this chapter in 3-4 sentences for continuity notes: key events, decisions, "
                  "new facts, where characters end up. Return JSON {\"summary\": \"...\"}.\n\n" +
                  " ".join(text.split()[:3500]))
        try:
            data = self.llm.json(SYSTEM_PLANNER, prompt, temperature=0.3)
            return str(data.get("summary") or "")[:1200]
        except Cancelled:
            raise
        except Exception:
            return self.state["outline"][i].get("summary", "")

    def make_blurb(self):
        b = self.state["bible"]
        prompt = f"""{_bible_text(b)}
Write a gripping back-cover blurb (120-170 words) for this novel. No spoilers about the ending,
end with a hook line. Return JSON {{"blurb": "..."}}."""
        try:
            return self.llm.json(SYSTEM_PLANNER, prompt).get("blurb", b.get("logline", ""))
        except Cancelled:
            raise
        except Exception:
            return b.get("logline", "")
