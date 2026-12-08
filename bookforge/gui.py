"""BookForge desktop app (PySide6)."""
import json
import os
import random
import subprocess
import sys
import tempfile
import traceback

from PySide6.QtCore import QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QSlider, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QTextEdit, QVBoxLayout, QWidget)

from . import (APP_NAME, __version__, activity, books, coloring, cover, fonts, icons, kdp, lowcontent, novel,
               preflight, puzzles, store, updater)
from .llm import Cancelled, Ollama

STYLE = """
QMainWindow, QWidget { background: #1f2229; color: #e8e8ea; font-size: 13px; }
QTabWidget::pane { border: 1px solid #343842; border-radius: 6px; }
QTabBar::tab { background: #2a2e37; padding: 8px 16px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }
QTabBar::tab:selected { background: #3b4252; color: #ffd479; }
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QTableWidget {
  background: #2a2e37; border: 1px solid #3b4050; border-radius: 5px; padding: 4px; selection-background-color: #5b6b8c; }
QPushButton { background: #3b4252; border: 1px solid #4c566a; border-radius: 6px; padding: 7px 14px; }
QPushButton:hover { background: #4c566a; }
QPushButton#primary { background: #d08b2c; color: #1b1b1b; font-weight: bold; border: none; }
QPushButton#primary:hover { background: #e8a53f; }
QProgressBar { background: #2a2e37; border: 1px solid #3b4050; border-radius: 5px; text-align: center; }
QProgressBar::chunk { background: #d08b2c; border-radius: 4px; }
QHeaderView::section { background: #2a2e37; padding: 5px; border: none; }
QLabel#h1 { font-size: 20px; font-weight: bold; color: #ffd479; }
QLabel#hint { color: #9aa0ac; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #6b7385; border-radius: 3px; background: #2a2e37; }
QCheckBox::indicator:checked { background: #d08b2c; border-color: #d08b2c; }
"""


def open_path(p):
    if not p or not os.path.exists(p):
        return
    if os.name == "nt":
        os.startfile(p)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


def pdf_pixmap(path, index, width):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(path)
    if index >= len(pdf):
        pdf.close()
        return None
    page = pdf[index]
    scale = width / page.get_width()
    img = page.render(scale=scale).to_pil().convert("RGB")
    pdf.close()
    q = QImage(img.tobytes(), img.width, img.height, img.width * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(q.copy())


# =====================================================================
# workers
# =====================================================================
class QueueWorker(QThread):
    job_progress = Signal(str, float, str)
    job_done = Signal(str, str, str)  # id, status, out/error
    log = Signal(str)

    def __init__(self, jobs, settings):
        super().__init__()
        self.jobs = jobs
        self.settings = settings
        self.stop_flag = False
        self.current = None

    def run(self):
        while not self.stop_flag:
            job = next((j for j in self.jobs if j["status"] == "pending"), None)
            if job is None:
                break
            self.current = job["id"]
            job["status"] = "running"
            jid = job["id"]
            title = job["spec"].get("title") or job["spec"].get("genre", "book")
            self.log.emit(f"▶ {title}")
            try:
                out = books.run_job(job["spec"], self.settings, log=lambda m: self.log.emit("   " + m),
                                    progress=lambda f, m="": self.job_progress.emit(jid, f, m),
                                    cancel=lambda: self.stop_flag)
                self.job_done.emit(jid, "done", out)
            except Cancelled:
                self.job_done.emit(jid, "pending", "Stopped - press Start to continue")
                break
            except Exception as e:
                self.log.emit(traceback.format_exc())
                self.job_done.emit(jid, "failed", str(e))
        self.current = None


class Call(QThread):
    """Runs a function off the UI thread."""
    ok = Signal(object)
    err = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.ok.emit(self.fn())
        except Exception as e:
            self.err.emit(str(e))


class UpdateWorker(QThread):
    checked = Signal(dict)
    downloaded = Signal(str)
    progress = Signal(float)
    failed = Signal(str)

    def __init__(self, info=None):
        super().__init__()
        self.info = info

    def run(self):
        try:
            if self.info is None:
                self.checked.emit(updater.check())
            else:
                self.downloaded.emit(updater.download(self.info, lambda f: self.progress.emit(f)))
        except Exception as e:
            self.failed.emit(str(e))


# =====================================================================
# form helpers
# =====================================================================
def combo(items, current=None):
    c = QComboBox()
    if isinstance(items, dict):
        for k, v in items.items():
            c.addItem(v, k)
    else:
        for it in items:
            c.addItem(it, it)
    if current is not None:
        i = c.findData(current)
        if i >= 0:
            c.setCurrentIndex(i)
    return c


def spin(lo, hi, val, step=1):
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(val)
    s.setSingleStep(step)
    return s


class PreviewPane(QWidget):
    """Shows a rendered page."""

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        self.img = QLabel("Preview")
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setMinimumSize(330, 420)
        self.img.setStyleSheet("background:#2a2e37;border-radius:8px;")
        self.btn = QPushButton("↻  New preview")
        v.addWidget(self.img, 1)
        v.addWidget(self.btn)

    def show_pdf(self, path, index=0):
        pm = pdf_pixmap(path, index, 600)
        if pm:
            self.img.setPixmap(pm.scaled(self.img.width() - 10, self.img.height() - 10, Qt.KeepAspectRatio,
                                         Qt.SmoothTransformation))


class BookForm(QWidget):
    """Base for the create tabs."""
    kind = ""
    add_jobs = Signal(list, bool)

    def __init__(self, main):
        super().__init__()
        self.main = main
        outer = QHBoxLayout(self)
        left = QWidget()
        self.form = QFormLayout(left)
        self.form.setLabelAlignment(Qt.AlignRight)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left)
        scroll.setFrameShape(QFrame.NoFrame)
        col = QVBoxLayout()
        col.addWidget(scroll, 1)
        row = QHBoxLayout()
        self.copies = spin(1, 100, 1)
        self.copies.setToolTip("Make a series: each copy gets new designs and 'Vol. N' in the title")
        row.addWidget(QLabel("Books:"))
        row.addWidget(self.copies)
        row.addStretch(1)
        b1 = QPushButton("Add to queue")
        b2 = QPushButton("⚡ Make now")
        b2.setObjectName("primary")
        b1.clicked.connect(lambda: self._emit(False))
        b2.clicked.connect(lambda: self._emit(True))
        row.addWidget(b1)
        row.addWidget(b2)
        col.addLayout(row)
        wrap = QWidget()
        wrap.setLayout(col)
        outer.addWidget(wrap, 3)
        self.preview = None

    def add_common(self, trim_default="8.5 x 11 in", paper_default="white", etsy=True):
        self.trim = combo(list(kdp.TRIMS), trim_default)
        self.paper = combo(list(kdp.PAPER), paper_default)
        self.form.addRow("Trim size", self.trim)
        self.form.addRow("Paper", self.paper)
        self.etsy = QCheckBox("Also make printable PDFs + listing images for Etsy / Gumroad")
        self.etsy.setChecked(bool(etsy))
        if etsy is not None:
            self.form.addRow("", self.etsy)

    def section(self, text):
        l = QLabel(text)
        l.setStyleSheet("color:#ffd479;font-weight:bold;margin-top:10px;")
        self.form.addRow(l)

    def add_look(self, badge_hint="e.g. 50 DESIGNS, LARGE PRINT"):
        self.section("Cover & extras")
        pal = {-1: "Auto (random per book)"}
        pal.update({i: n for i, n in enumerate(cover.PALETTE_NAMES)})
        self.palette = combo(pal, -1)
        self.form.addRow("Cover colors", self.palette)
        tf = {"": "Auto"}
        tf.update(cover.TITLE_FONTS)
        self.tfont = combo(tf, "")
        self.form.addRow("Title font", self.tfont)
        self.badge = QLineEdit()
        self.badge.setPlaceholderText(badge_hint + " (empty = automatic, '-' = none)")
        if self.kind != "novel":
            self.form.addRow("Cover badge", self.badge)
        self.author = QLineEdit()
        self.author.setPlaceholderText("Pen name for this book (empty = the one in Settings)")
        self.form.addRow("Author", self.author)
        self.blurb = QPlainTextEdit()
        self.blurb.setPlaceholderText("Back-cover text (empty = written automatically)")
        self.blurb.setMaximumHeight(80)
        self.form.addRow("Back cover", self.blurb)
        if self.kind != "novel":
            sz = QHBoxLayout()
            self.sizes = {}
            for k in kdp.PRINTABLE:
                cb = QCheckBox(k)
                cb.setChecked(True)
                self.sizes[k] = cb
                sz.addWidget(cb)
            sz.addStretch(1)
            szw = QWidget()
            szw.setLayout(sz)
            self.form.addRow("Printable sizes", szw)

    def look_spec(self):
        out = {"palette": self.palette.currentData(), "title_font": self.tfont.currentData(),
               "author": self.author.text().strip(), "blurb": self.blurb.toPlainText().strip()}
        b = self.badge.text().strip()
        if b == "-":
            out["badge"] = ""
        elif b:
            out["badge"] = b
        if hasattr(self, "sizes"):
            out["etsy_sizes"] = [k for k, cb in self.sizes.items() if cb.isChecked()]
        return out

    def title_rows(self, title_ph="Title"):
        self.title = QLineEdit()
        self.title.setPlaceholderText(title_ph)
        self.subtitle = QLineEdit()
        self.subtitle.setPlaceholderText("Subtitle (optional, good for keywords)")
        self.form.addRow("Title", self.title)
        self.form.addRow("Subtitle", self.subtitle)

    def spec(self):
        raise NotImplementedError

    def _emit(self, now):
        try:
            base = self.spec()
        except ValueError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        base.update(self.look_spec())
        n = self.copies.value()
        specs = []
        for k in range(n):
            s = dict(base)
            s["seed"] = random.randrange(10 ** 9)
            if n > 1 and s.get("title"):
                s["title"] = f"{s['title']} Vol. {k + 1}"
            specs.append(s)
        self.add_jobs.emit(specs, now)


class ColoringForm(BookForm):
    kind = "coloring"

    def __init__(self, main):
        super().__init__(main)
        self.title_rows("e.g. Calm Mandalas")
        styles = dict(coloring.STYLES)
        styles["quotes"] = "Quote pages (lettering + florals)"
        self.style = combo(styles, "mandala")
        self.form.addRow("Style", self.style)
        self.theme = QLineEdit()
        self.theme.setPlaceholderText("Theme for AI text (e.g. self-care, Christmas, cats)")
        self.form.addRow("Theme", self.theme)
        self.detail = QSlider(Qt.Horizontal)
        self.detail.setRange(0, 100)
        self.detail.setValue(75)
        dl = QHBoxLayout()
        dl.addWidget(QLabel("Kids"))
        dl.addWidget(self.detail)
        dl.addWidget(QLabel("Adults"))
        dw = QWidget()
        dw.setLayout(dl)
        self.form.addRow("Detail", dw)
        self.pages = spin(5, 200, 50)
        self.form.addRow("Designs", self.pages)
        self.single = QCheckBox("Single-sided designs (blank backs, no bleed-through)")
        self.single.setChecked(True)
        self.form.addRow("", self.single)
        self.test = QCheckBox("Color test page")
        self.test.setChecked(True)
        self.form.addRow("", self.test)
        self.quotes = QPlainTextEdit()
        self.quotes.setPlaceholderText("Quote pages: one quote per line (leave empty to let the AI write them)")
        self.quotes.setMaximumHeight(90)
        self.form.addRow("Quotes", self.quotes)
        irow = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Optional: folder of your own line-art images (PNG/JPG)")
        b = QPushButton("Browse…")
        b.clicked.connect(self._pick)
        irow.addWidget(self.folder)
        irow.addWidget(b)
        iw = QWidget()
        iw.setLayout(irow)
        self.form.addRow("Images", iw)
        self.threshold = QCheckBox("Clean images to pure black && white")
        self.form.addRow("", self.threshold)
        self.section("Pages")
        self.sym = combo({0: "Auto", 6: "6-fold", 8: "8-fold", 10: "10-fold", 12: "12-fold", 16: "16-fold",
                          20: "20-fold", 24: "24-fold"}, 0)
        self.form.addRow("Mandala symmetry", self.sym)
        self.lw = QDoubleSpinBox()
        self.lw.setRange(0.4, 3.0)
        self.lw.setSingleStep(0.1)
        self.lw.setValue(1.0)
        self.lw.setSuffix(" x")
        self.form.addRow("Line thickness", self.lw)
        self.border = QCheckBox("Frame around each design")
        self.form.addRow("", self.border)
        self.pnum = QCheckBox("Page numbers")
        self.form.addRow("", self.pnum)
        self.belongs = QCheckBox("'This book belongs to' page")
        self.belongs.setChecked(True)
        self.form.addRow("", self.belongs)
        self.thanks = QCheckBox("Thank-you / review page at the end")
        self.thanks.setChecked(True)
        self.form.addRow("", self.thanks)
        self.add_common("8.5 x 11 in")
        self.add_look("e.g. 50 DESIGNS")
        self.sym.currentIndexChanged.connect(self.refresh_preview)
        self.lw.valueChanged.connect(lambda *_: self._lw_timer.start(400))
        self.border.toggled.connect(self.refresh_preview)
        self._lw_timer = QTimer(self)
        self._lw_timer.setSingleShot(True)
        self._lw_timer.timeout.connect(self.refresh_preview)
        self.preview = PreviewPane()
        self.layout().addWidget(self.preview, 2)
        self.dna = coloring.make_dna(random.randrange(10 ** 9))
        look = QPushButton("\U0001F3B2  New look (style DNA)")
        look.setToolTip("Every book has a 'style DNA' (motifs, symmetries, layouts). Pages vary, but share "
                        "this family look. Press for a different look.")
        look.clicked.connect(self.new_look)
        self.preview.layout().addWidget(look)
        self.preview.btn.clicked.connect(self.refresh_preview)
        self.style.currentIndexChanged.connect(self.refresh_preview)
        self.detail.sliderReleased.connect(self.refresh_preview)
        QTimer.singleShot(300, self.refresh_preview)

    def new_look(self):
        self.dna = coloring.make_dna(random.randrange(10 ** 9))
        self.refresh_preview()

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Folder of line-art images")
        if d:
            self.folder.setText(d)

    def refresh_preview(self):
        from reportlab.pdfgen import canvas
        fonts.register()
        p = os.path.join(tempfile.gettempdir(), "bookforge_preview.pdf")
        w, h = 7.25 * 72, 9.7 * 72
        c = canvas.Canvas(p, pagesize=(8.5 * 72, 11 * 72))
        det = self.detail.value() / 100
        style = self.style.currentData()
        seed = random.randrange(10 ** 9)
        x0, y0 = 0.625 * 72, 0.65 * 72
        lw = coloring.line_width(det) * (self.lw.value() if hasattr(self, "lw") else 1.0)
        if getattr(self, "border", None) is not None and self.border.isChecked():
            c.setLineWidth(max(1.5, lw * 1.4))
            c.roundRect(x0, y0, w, h, 14)
            x0, y0, w, h = x0 + 12, y0 + 12, w - 24, h - 24
        if style == "quotes":
            q = (self.quotes.toPlainText().strip().splitlines() or books.DEFAULT_QUOTES)
            d = coloring.quote_page(w, h, random.choice(q), seed, det, fonts.HEAVY)
        else:
            sym = self.sym.currentData() if hasattr(self, "sym") else 0
            if style == "kids_objects":
                d = icons.kids_objects_page(w, h, seed, det)
            else:
                d = coloring.make_page(style, w, h, seed, det, sym or None, getattr(self, "dna", None))
        d.draw_pdf(c, x0, y0, 1, lw)
        c.save()
        self.preview.show_pdf(p)

    def spec(self):
        if not self.title.text().strip():
            raise ValueError("Give the book a title.")
        return {"type": "coloring", "title": self.title.text().strip(), "subtitle": self.subtitle.text().strip(),
                "style": self.style.currentData(), "theme": self.theme.text().strip(),
                "detail": self.detail.value() / 100, "pages": self.pages.value(),
                "single_sided": self.single.isChecked(), "test_page": self.test.isChecked(),
                "quotes": [q.strip() for q in self.quotes.toPlainText().splitlines() if q.strip()],
                "image_folder": self.folder.text().strip(), "threshold": self.threshold.isChecked(),
                "dna": self.dna if self.copies.value() == 1 else None,
                "symmetry": self.sym.currentData() or None, "line_weight": self.lw.value(),
                "border": self.border.isChecked(), "page_numbers": self.pnum.isChecked(),
                "belongs_to": self.belongs.isChecked(), "thank_you": self.thanks.isChecked(),
                "trim": self.trim.currentData(), "paper": self.paper.currentData(), "etsy": self.etsy.isChecked()}


class ActivityForm(BookForm):
    kind = "activity"

    def __init__(self, main):
        super().__init__(main)
        self.title_rows("e.g. Big Preschool Activity Book")
        arow = QVBoxLayout()
        self.acts = {}
        for k, label in activity.ACTIVITIES.items():
            cb = QCheckBox(label)
            cb.setChecked(k != "trace_numbers")
            self.acts[k] = cb
            arow.addWidget(cb)
        aw = QWidget()
        aw.setLayout(arow)
        self.form.addRow("Activities", aw)
        self.level = combo(puzzles.LEVELS, "easy")
        self.form.addRow("Experience level", self.level)
        self.pages = spin(10, 300, 60)
        self.form.addRow("Activity pages", self.pages)
        hint = QLabel("Tracing adds one page per letter (26) or number (11); the rest of the pages rotate "
                      "through the other activities. Answers for dot-to-dots, spot the difference, counting "
                      "and mazes go at the back.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        self.form.addRow("", hint)
        self.mtheme = combo(icons.THEME_NAMES, "mixed")
        self.form.addRow("Maze theme", self.mtheme)
        self.tfirst = QCheckBox("Tracing pages first (in order), then the other activities")
        self.tfirst.setChecked(True)
        self.form.addRow("", self.tfirst)
        self.group = QCheckBox("Group activities by type instead of mixing them")
        self.form.addRow("", self.group)
        self.solutions = QCheckBox("Answer pages at the back")
        self.solutions.setChecked(True)
        self.form.addRow("", self.solutions)
        self.add_common("8.5 x 11 in")
        self.add_look("e.g. AGES 4-8")

    def spec(self):
        if not self.title.text().strip():
            raise ValueError("Give the book a title.")
        acts = [k for k, cb in self.acts.items() if cb.isChecked()]
        if not acts:
            raise ValueError("Tick at least one activity.")
        return {"type": "activity", "title": self.title.text().strip(), "subtitle": self.subtitle.text().strip(),
                "activities": acts, "difficulty": self.level.currentData(), "pages": self.pages.value(),
                "maze_theme": self.mtheme.currentData(), "tracing_first": self.tfirst.isChecked(),
                "group_types": self.group.isChecked(), "solutions": self.solutions.isChecked(),
                "trim": self.trim.currentData(), "paper": self.paper.currentData(), "etsy": self.etsy.isChecked()}


class PuzzleForm(BookForm):
    kind = "puzzle"

    def __init__(self, main):
        super().__init__(main)
        self.title_rows("e.g. Large Print Word Search for Seniors")
        prow = QHBoxLayout()
        self.ptypes = {}
        for k, label in (("wordsearch", "Word search"), ("sudoku", "Sudoku"), ("maze", "Mazes"),
                         ("scramble", "Word scramble"), ("crossword", "Crossword")):
            cb = QCheckBox(label)
            cb.setChecked(k == "wordsearch")
            self.ptypes[k] = cb
            prow.addWidget(cb)
        prow.addStretch(1)
        pw = QWidget()
        pw.setLayout(prow)
        self.form.addRow("Puzzle types", pw)
        hint = QLabel("Tick one type for a single-type book (e.g. only Mazes), or several to mix them.")
        hint.setObjectName("hint")
        self.form.addRow("", hint)
        self.theme = QLineEdit()
        self.theme.setPlaceholderText("Theme for word lists (e.g. gardening, travel, Bible, nurses)")
        self.form.addRow("Theme", self.theme)
        self.count = spin(5, 300, 60)
        self.form.addRow("How many", self.count)
        self.diff = combo(puzzles.LEVELS, "medium")
        self.form.addRow("Experience level", self.diff)
        self.large = QCheckBox("Large print")
        self.large.setChecked(True)
        self.form.addRow("", self.large)
        self.section("Puzzle settings")
        self.grid = spin(0, 25, 0)
        self.grid.setSpecialValueText("Auto")
        self.form.addRow("Word search grid", self.grid)
        self.nwords = spin(0, 30, 0)
        self.nwords.setSpecialValueText("Auto (from level)")
        self.form.addRow("Words per puzzle", self.nwords)
        self.section("Mazes")
        self.mshape = combo(puzzles.MAZE_SHAPES, "rect")
        self.form.addRow("Maze shape", self.mshape)
        self.mtheme = combo(icons.THEME_NAMES, "none")
        self.form.addRow("Maze theme", self.mtheme)
        self.mdeco = QCheckBox("Pictures to color around the maze (themes only)")
        self.mdeco.setChecked(True)
        self.form.addRow("", self.mdeco)
        self.msize = spin(0, 60, 0)
        self.msize.setSpecialValueText("Auto (from level)")
        self.msize.setSuffix(" cells wide")
        self.form.addRow("Maze size", self.msize)
        mh = QLabel("Every maze is a 'perfect' maze: one route from start to finish, checked by the generator, "
                    "with the solution drawn at the back.")
        mh.setWordWrap(True)
        mh.setObjectName("hint")
        self.form.addRow("", mh)
        self.section("Crosswords")
        self.clues = QPlainTextEdit()
        self.clues.setPlaceholderText("Your own clues (optional), one per line:\nPets:\ncat: Says meow\n"
                                      "dog: Barks at the mail carrier\n(empty = AI or built-in clue lists)")
        self.clues.setMaximumHeight(100)
        self.form.addRow("Clues", self.clues)
        self.section("Word puzzles")
        self.sper = combo({0: "Auto", 1: "1 (big)", 2: "2", 4: "4"}, 0)
        self.form.addRow("Sudoku per page", self.sper)
        self.solutions = QCheckBox("Include solutions at the back")
        self.solutions.setChecked(True)
        self.form.addRow("", self.solutions)
        self.shuffle = QCheckBox("Mix puzzle types through the book (instead of grouped)")
        self.form.addRow("", self.shuffle)
        self.wordlists = QPlainTextEdit()
        self.wordlists.setPlaceholderText("Your own word lists, one puzzle per line:\n"
                                          "Garden: rose, tulip, daisy, shovel, seed\n"
                                          "Beach: sand, wave, shell, towel, sunscreen\n(empty = AI or built-in lists)")
        self.wordlists.setMaximumHeight(100)
        self.form.addRow("Word lists", self.wordlists)
        self.add_common("8.5 x 11 in")
        self.add_look("e.g. LARGE PRINT")

    def spec(self):
        if not self.title.text().strip():
            raise ValueError("Give the book a title.")
        types = [k for k, cb in self.ptypes.items() if cb.isChecked()]
        if not types:
            raise ValueError("Tick at least one puzzle type.")
        return {"type": "puzzle", "title": self.title.text().strip(), "subtitle": self.subtitle.text().strip(),
                "puzzle_type": types, "theme": self.theme.text().strip(),
                "count": self.count.value(), "difficulty": self.diff.currentData(),
                "large_print": self.large.isChecked(), "grid_size": self.grid.value() or None,
                "words_per_puzzle": self.nwords.value() or None, "maze_size": self.msize.value() or None,
                "maze_shape": self.mshape.currentData(), "maze_theme": self.mtheme.currentData(),
                "maze_decorations": self.mdeco.isChecked(), "clues": self.clues.toPlainText().strip(),
                "sudoku_per_page": self.sper.currentData() or None, "solutions": self.solutions.isChecked(),
                "shuffle_types": self.shuffle.isChecked(), "word_lists": self.wordlists.toPlainText().strip(),
                "trim": self.trim.currentData(), "paper": self.paper.currentData(), "etsy": self.etsy.isChecked()}


class LowContentForm(BookForm):
    kind = "lowcontent"

    def __init__(self, main):
        super().__init__(main)
        self.title_rows("e.g. 5-Minute Gratitude Journal")
        self.tpl = combo(lowcontent.TEMPLATES, "gratitude")
        self.form.addRow("Page type", self.tpl)
        self.pages = spin(24, 800, 120)
        self.form.addRow("Interior pages", self.pages)
        self.numbers = QCheckBox("Page numbers")
        self.form.addRow("", self.numbers)
        self.belongs = QCheckBox("'This book belongs to' page")
        self.belongs.setChecked(True)
        self.form.addRow("", self.belongs)
        self.add_common("6 x 9 in")
        self.add_look("e.g. 120 PAGES")
        self.preview = PreviewPane()
        self.layout().addWidget(self.preview, 2)
        self.preview.btn.setText("↻  Preview page")
        self.preview.btn.clicked.connect(self.refresh_preview)
        self.tpl.currentIndexChanged.connect(self.refresh_preview)
        self.trim.currentIndexChanged.connect(self.refresh_preview)
        QTimer.singleShot(400, self.refresh_preview)

    def refresh_preview(self):
        from reportlab.pdfgen import canvas
        fonts.register()
        L = kdp.interior_layout(self.trim.currentData(), 120)
        p = os.path.join(tempfile.gettempdir(), "bookforge_preview_lc.pdf")
        c = canvas.Canvas(p, pagesize=(L.page_w, L.page_h))
        lowcontent.draw(c, self.tpl.currentData(), L.content_box(1), 0)
        c.save()
        self.preview.show_pdf(p)

    def spec(self):
        return {"type": "lowcontent", "title": self.title.text().strip() or self.tpl.currentText(),
                "subtitle": self.subtitle.text().strip(), "template": self.tpl.currentData(),
                "pages": self.pages.value(), "page_numbers": self.numbers.isChecked(),
                "belongs_to": self.belongs.isChecked(), "trim": self.trim.currentData(),
                "paper": self.paper.currentData(), "etsy": self.etsy.isChecked()}


class NovelForm(BookForm):
    kind = "novel"

    def __init__(self, main):
        super().__init__(main)
        hint = QLabel("Novels are written by your local Ollama model, chapter by chapter. Progress is saved "
                      "after every chapter, so you can stop and continue later. A 30,000-word book takes "
                      "roughly 1-4 hours depending on your GPU and model.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        self.form.addRow(hint)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Leave empty and the AI invents one")
        self.form.addRow("Title", self.title)
        self.genre = combo(novel.GENRES, "Mystery")
        self.genre.setEditable(True)
        self.form.addRow("Genre", self.genre)
        self.premise = QPlainTextEdit()
        self.premise.setPlaceholderText("Premise, characters, setting, twists you want... (optional)")
        self.premise.setMaximumHeight(110)
        self.form.addRow("Premise", self.premise)
        self.audience = combo(["Adults", "Young adults (13-18)", "Middle grade (8-12)", "Children (6-9)"], "Adults")
        self.form.addRow("Audience", self.audience)
        self.tone = QLineEdit("gripping, atmospheric")
        self.form.addRow("Tone", self.tone)
        self.pov = combo(["third person limited", "first person", "third person omniscient"])
        self.form.addRow("Point of view", self.pov)
        self.tense = combo(["past", "present"])
        self.form.addRow("Tense", self.tense)
        self.words = spin(3000, 150000, 30000, 1000)
        self.form.addRow("Target words", self.words)
        self.chapters = spin(0, 80, 0)
        self.chapters.setSpecialValueText("Auto")
        self.form.addRow("Chapters", self.chapters)
        self.dedication = QLineEdit()
        self.dedication.setPlaceholderText("Optional dedication")
        self.form.addRow("Dedication", self.dedication)
        self.numbered = QCheckBox("'Chapter One' labels above chapter titles")
        self.numbered.setChecked(True)
        self.form.addRow("", self.numbered)
        self.add_common("6 x 9 in", "cream", etsy=None)
        self.add_look()
        self.etsy.setChecked(False)
        self.etsy.hide()

    def spec(self):
        return {"type": "novel", "title": self.title.text().strip(), "subtitle": "", "genre": self.genre.currentText(),
                "premise": self.premise.toPlainText().strip(), "audience": self.audience.currentText(),
                "tone": self.tone.text().strip(), "pov": self.pov.currentText(), "tense": self.tense.currentText(),
                "target_words": self.words.value(), "chapters": self.chapters.value() or None,
                "dedication": self.dedication.text().strip(), "trim": self.trim.currentData(),
                "numbered_chapters": self.numbered.isChecked(),
                "paper": self.paper.currentData(), "etsy": False}


# =====================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1250, 820)
        self.settings = store.load_settings()
        self.jobs = store.load_queue()
        self.worker = None
        fonts.register()

        root = QWidget()
        v = QVBoxLayout(root)
        top = QHBoxLayout()
        h1 = QLabel("\U0001F4DA  BookForge")
        h1.setObjectName("h1")
        top.addWidget(h1)
        top.addStretch(1)
        self.ai_status = QLabel("AI: checking…")
        top.addWidget(self.ai_status)
        self.model = QComboBox()
        self.model.setMinimumWidth(200)
        self.model.currentIndexChanged.connect(self._model_changed)
        top.addWidget(self.model)
        rb = QPushButton("↻")
        rb.setToolTip("Re-check Ollama")
        rb.clicked.connect(self.check_ai)
        top.addWidget(rb)
        self.btn_update = QPushButton("⟳ Check for Updates")
        self.btn_update.clicked.connect(lambda: self.check_updates(False))
        top.addWidget(self.btn_update)
        v.addLayout(top)

        self.tabs = QTabWidget()
        self.forms = [ColoringForm(self), ActivityForm(self), PuzzleForm(self), LowContentForm(self), NovelForm(self)]
        for f, name in zip(self.forms, ["\U0001F3A8 Coloring", "\U0001F388 Activity", "\U0001F9E9 Puzzles",
                                        "\U0001F4D3 Journals && Planners", "\U0001F4D6 Novel"]):
            f.add_jobs.connect(self.add_jobs)
            self.tabs.addTab(f, name)
        self.queue_tab = self._queue_tab()
        self.tabs.addTab(self.queue_tab, "⚙ Queue")
        self.library = self._library_tab()
        self.tabs.addTab(self.library, "\U0001F4E6 Library")
        from .gui_publish import PublishTab
        self.publish_tab = PublishTab(self)
        self.tabs.addTab(self.publish_tab, "\U0001F680 Publish")
        self.tabs.addTab(self._settings_tab(), "Settings")
        self.tabs.currentChanged.connect(self._tab_changed)
        v.addWidget(self.tabs, 1)

        bottom = QHBoxLayout()
        self.status = QLabel("Ready")
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(320)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.progress)
        v.addLayout(bottom)
        self.setCentralWidget(root)
        self.refresh_queue()
        QTimer.singleShot(200, self.check_ai)
        QTimer.singleShot(1500, lambda: self.check_updates(True))

    # ------------------------------------------------------------ AI
    def ollama(self):
        return Ollama(self.settings.get("ollama_url"), self.settings.get("ollama_model") or "llama3.1:8b",
                      float(self.settings.get("temperature", 0.8)), int(self.settings.get("num_ctx", 8192)))

    def check_ai(self):
        self._ai = Call(lambda: self.ollama().models())
        self._ai.ok.connect(self._ai_result)
        self._ai.start()

    def _ai_result(self, models):
        self.model.blockSignals(True)
        self.model.clear()
        if models is None:
            self.ai_status.setText("AI: ⚪ Ollama not running (text uses templates)")
            self.ai_status.setStyleSheet("color:#e0a060")
        elif not models:
            self.ai_status.setText("AI: Ollama running, no models - run 'ollama pull llama3.1'")
            self.ai_status.setStyleSheet("color:#e0a060")
        else:
            self.ai_status.setText("AI: \U0001F7E2 Ollama")
            self.ai_status.setStyleSheet("color:#8fd18f")
            self.model.addItems(models)
            cur = self.settings.get("ollama_model")
            if cur in models:
                self.model.setCurrentText(cur)
            else:
                self.settings["ollama_model"] = models[0]
                store.save_settings(self.settings)
        self.model.blockSignals(False)

    def _model_changed(self):
        if self.model.currentText():
            self.settings["ollama_model"] = self.model.currentText()
            store.save_settings(self.settings)

    # ------------------------------------------------------------ queue
    def _queue_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        ideas = QHBoxLayout()
        ideas.addWidget(QLabel("AI ideas:"))
        self.idea_kind = combo(books.BOOK_TYPES, "coloring")
        self.idea_count = spin(1, 30, 5)
        self.idea_niche = QLineEdit()
        self.idea_niche.setPlaceholderText("Niche focus (optional): e.g. nurses, cat lovers, Halloween, seniors")
        b = QPushButton("\U0001F4A1 Fill queue with ideas")
        b.clicked.connect(self.make_ideas)
        for x in (self.idea_kind, self.idea_count, self.idea_niche, b):
            ideas.addWidget(x)
        v.addLayout(ideas)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Type", "Title", "Status", "Progress"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.verticalHeader().hide()
        self.table.cellDoubleClicked.connect(self._open_job)
        v.addWidget(self.table, 2)
        row = QHBoxLayout()
        self.btn_start = QPushButton("▶ Start")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self.start_queue)
        self.btn_stop = QPushButton("⏹ Stop")
        self.btn_stop.clicked.connect(self.stop_queue)
        up = QPushButton("↑ Move up")
        up.clicked.connect(self.move_up)
        rm = QPushButton("Remove")
        rm.clicked.connect(self.remove_jobs)
        retry = QPushButton("Retry")
        retry.clicked.connect(self.retry_jobs)
        clr = QPushButton("Clear finished")
        clr.clicked.connect(self.clear_done)
        for x in (self.btn_start, self.btn_stop, up, rm, retry, clr):
            row.addWidget(x)
        row.addStretch(1)
        v.addLayout(row)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setFont(QFont("Consolas", 9))
        v.addWidget(self.logbox, 1)
        return w

    def add_jobs(self, specs, now):
        for s in specs:
            self.jobs.append(store.new_job(s))
        store.save_queue(self.jobs)
        self.refresh_queue()
        self.status.setText(f"Added {len(specs)} book(s) to the queue")
        if now:
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.queue_tab))
            self.start_queue()

    def refresh_queue(self):
        self.table.setRowCount(len(self.jobs))
        for r, j in enumerate(self.jobs):
            s = j["spec"]
            title = s.get("title") or f"({s.get('genre', '')} novel - title by AI)"
            status = j["status"]
            if j.get("message") and status in ("running", "failed", "pending"):
                status = f"{status} — {j['message']}"
            for c, t in enumerate([books.BOOK_TYPES.get(s["type"], s["type"]), title, status,
                                   f"{int(j.get('progress', 0) * 100)}%"]):
                it = QTableWidgetItem(t)
                if j["status"] == "done":
                    it.setForeground(QColor("#8fd18f"))
                elif j["status"] == "failed":
                    it.setForeground(QColor("#ef7d7d"))
                elif j["status"] == "running":
                    it.setForeground(QColor("#ffd479"))
                self.table.setItem(r, c, it)

    def _row(self, jid):
        for r, j in enumerate(self.jobs):
            if j["id"] == jid:
                return r, j
        return -1, None

    def start_queue(self):
        if self.worker and self.worker.isRunning():
            return
        if not any(j["status"] == "pending" for j in self.jobs):
            self.status.setText("Nothing pending in the queue")
            return
        self.worker = QueueWorker(self.jobs, dict(self.settings))
        self.worker.job_progress.connect(self._on_progress)
        self.worker.job_done.connect(self._on_done)
        self.worker.log.connect(self._log)
        self.worker.finished.connect(self._on_worker_end)
        self.btn_start.setEnabled(False)
        self.worker.start()

    def stop_queue(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop_flag = True
            self.status.setText("Stopping after the current step…")

    def _on_progress(self, jid, f, msg):
        r, j = self._row(jid)
        if j:
            j["progress"], j["message"] = f, msg
            self.progress.setValue(int(f * 100))
            self.status.setText(f"{j['spec'].get('title') or 'Novel'}: {msg}")
            self.table.setItem(r, 2, QTableWidgetItem(f"running — {msg}"))
            self.table.setItem(r, 3, QTableWidgetItem(f"{int(f * 100)}%"))

    def _on_done(self, jid, status, info):
        r, j = self._row(jid)
        if not j:
            return
        j["status"] = status
        if status == "done":
            j["out"], j["message"], j["progress"] = info, "", 1.0
            self._log(f"✔ saved to {info}")
        else:
            j["message"] = info
            if status == "failed":
                self._log(f"✖ {info}")
        store.save_queue(self.jobs)
        self.refresh_queue()

    def _on_worker_end(self):
        self.btn_start.setEnabled(True)
        store.save_queue(self.jobs)
        self.refresh_queue()
        done = sum(1 for j in self.jobs if j["status"] == "done")
        self.status.setText(f"Queue idle — {done} book(s) finished")

    def _log(self, m):
        self.logbox.appendPlainText(m)

    def _selected(self):
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def _busy(self, j):
        return self.worker and self.worker.isRunning() and self.worker.current == j["id"]

    def move_up(self):
        for r in self._selected():
            if r > 0:
                self.jobs[r - 1], self.jobs[r] = self.jobs[r], self.jobs[r - 1]
        store.save_queue(self.jobs)
        self.refresh_queue()

    def remove_jobs(self):
        rows = self._selected()
        self.jobs[:] = [j for r, j in enumerate(self.jobs) if r not in rows or self._busy(j)]
        store.save_queue(self.jobs)
        self.refresh_queue()

    def retry_jobs(self):
        for r in self._selected():
            if self.jobs[r]["status"] in ("failed", "done"):
                self.jobs[r]["status"] = "pending"
                self.jobs[r]["message"] = ""
        store.save_queue(self.jobs)
        self.refresh_queue()

    def clear_done(self):
        self.jobs[:] = [j for j in self.jobs if j["status"] != "done"]
        store.save_queue(self.jobs)
        self.refresh_queue()

    def _open_job(self, r, c):
        j = self.jobs[r]
        open_path(j.get("out") or j["spec"].get("out_dir"))

    def make_ideas(self):
        kind = self.idea_kind.currentData()
        n = self.idea_count.value()
        niche = self.idea_niche.text().strip()
        llm = self.ollama()
        self.status.setText("Asking the AI for book ideas…")
        self._ideas = Call(lambda: books.generate_ideas(llm, kind, n, niche))
        self._ideas.ok.connect(lambda ideas: self._ideas_ready(kind, ideas))
        self._ideas.err.connect(lambda e: QMessageBox.warning(self, APP_NAME, f"Couldn't get ideas:\n{e}"))
        self._ideas.start()

    def _ideas_ready(self, kind, ideas):
        form = {f.kind: f for f in self.forms}[kind]
        try:
            base = form.spec()
        except ValueError:
            form.title.setText("x")
            base = form.spec()
            form.title.setText("")
        specs = []
        for idea in ideas:
            s = dict(base)
            s["seed"] = random.randrange(10 ** 9)
            s["title"] = str(idea.get("title", ""))[:120]
            s["subtitle"] = str(idea.get("subtitle", ""))[:200]
            s["theme"] = str(idea.get("theme", ""))
            if kind == "coloring" and s.get("style") != "quotes":
                th = s["theme"].lower()
                for key in ("mandala", "stained", "floral", "geometric", "pattern", "kids", "quote"):
                    if key in th:
                        s["style"] = {"stained": "stained_glass", "pattern": "patchwork",
                                      "kids": "kids_shapes", "quote": "quotes"}.get(key, key)
                        break
                else:
                    s["style"] = "mixed"
            if kind == "novel":
                s["premise"] = f"{idea.get('theme', '')}. {idea.get('notes', '')}"
                s["title"] = idea.get("title", "")
            specs.append(s)
        self.add_jobs(specs, False)
        for s in specs:
            self._log(f"\U0001F4A1 {s['title']} — {s.get('subtitle', '')}")

    # ------------------------------------------------------------ library
    def _library_tab(self):
        w = QWidget()
        h = QHBoxLayout(w)
        self.lib_list = QListWidget()
        self.lib_list.setIconSize(QSize(96, 128))
        self.lib_list.currentItemChanged.connect(self._lib_select)
        h.addWidget(self.lib_list, 2)
        right = QVBoxLayout()
        self.lib_info = QLabel("Finished books appear here.")
        self.lib_info.setWordWrap(True)
        right.addWidget(self.lib_info)
        self.lib_pages = QHBoxLayout()
        self.lib_imgs = [QLabel() for _ in range(3)]
        for l in self.lib_imgs:
            l.setMinimumSize(200, 260)
            l.setAlignment(Qt.AlignCenter)
            l.setStyleSheet("background:#2a2e37;border-radius:6px;")
            self.lib_pages.addWidget(l)
        right.addLayout(self.lib_pages)
        btns = QHBoxLayout()
        for text, fn in (("Open folder", lambda: self._lib_open("")), ("Interior PDF", lambda: self._lib_open("KDP/interior.pdf")),
                         ("Cover PDF", lambda: self._lib_open("KDP/cover.pdf")), ("Listing text", lambda: self._lib_open("listing.txt")),
                         ("Copy description", self._copy_desc), ("\u2714 Pre-flight check", self._preflight)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        right.addLayout(btns)
        srow = QHBoxLayout()
        srow.addWidget(QLabel("Series:"))
        self.ser_count = spin(1, 50, 1)
        srow.addWidget(self.ser_count)
        srow.addWidget(QLabel("more book(s)"))
        self.ser_sim = combo({0.15: "Very similar", 0.3: "Similar", 0.6: "Loosely related"}, 0.3)
        srow.addWidget(self.ser_sim)
        self.ser_colors = QCheckBox("Same cover colors")
        srow.addWidget(self.ser_colors)
        sb = QPushButton("\u2795 Make next in series")
        sb.setObjectName("primary")
        sb.setToolTip("New books that reuse this book's settings and style DNA with fresh pages. "
                      "Novels continue with the same characters and world in a new story.")
        sb.clicked.connect(self._make_series)
        srow.addWidget(sb)
        srow.addStretch(1)
        right.addLayout(srow)
        self.lib_listing = QTextEdit()
        self.lib_listing.setReadOnly(True)
        right.addWidget(self.lib_listing, 1)
        rw = QWidget()
        rw.setLayout(right)
        h.addWidget(rw, 5)
        return w

    def refresh_library(self):
        root = self.settings.get("output_dir")
        self.lib_list.clear()
        if not root or not os.path.isdir(root):
            return
        dirs = [os.path.join(root, d) for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))]
        dirs.sort(key=lambda d: os.path.getmtime(d), reverse=True)
        for d in dirs:
            if not os.path.exists(os.path.join(d, "KDP", "interior.pdf")):
                continue
            status = ""
            try:
                with open(os.path.join(d, "preflight.txt"), encoding="utf-8") as f:
                    first = f.readline()
                status = next((ic for ic in preflight.ICON.values() if ic in first), "")
            except OSError:
                pass
            it = QListWidgetItem((status + "  " if status else "") + os.path.basename(d))
            fc = os.path.join(d, "front_cover.jpg")
            if os.path.exists(fc):
                it.setIcon(QIcon(QPixmap(fc).scaled(96, 128, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
            it.setData(Qt.UserRole, d)
            self.lib_list.addItem(it)

    def _lib_dir(self):
        it = self.lib_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _lib_select(self, *a):
        d = self._lib_dir()
        if not d:
            return
        interior = os.path.join(d, "KDP", "interior.pdf")
        try:
            import pypdfium2 as pdfium
            n = len(pdfium.PdfDocument(interior))
        except Exception:
            n = "?"
        spec = {}
        try:
            with open(os.path.join(d, "book.json"), encoding="utf-8") as f:
                spec = json.load(f)
        except Exception:
            pass
        self.lib_info.setText(f"<b>{os.path.basename(d)}</b><br>{books.BOOK_TYPES.get(spec.get('type'), '')} • "
                              f"{spec.get('trim', '')} • {n} pages<br><span style='color:#9aa0ac'>{d}</span>")
        fc = os.path.join(d, "front_cover.jpg")
        imgs = [QPixmap(fc)] if os.path.exists(fc) else []
        for idx in (4, 6):
            try:
                pm = pdf_pixmap(interior, idx, 400)
                if pm:
                    imgs.append(pm)
            except Exception:
                pass
        for l, pm in zip(self.lib_imgs, imgs + [None] * 3):
            if pm:
                l.setPixmap(pm.scaled(200, 260, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                l.clear()
        text = ""
        for name in ("preflight.txt", "listing.txt"):
            try:
                with open(os.path.join(d, name), encoding="utf-8") as f:
                    text += f.read() + "\n"
            except Exception:
                pass
        self.lib_listing.setPlainText(text)

    def _preflight(self):
        d = self._lib_dir()
        if not d:
            return
        self.status.setText("Running pre-flight check\u2026")
        root = self.settings.get("output_dir")
        self._pf = Call(lambda: preflight.check(d, root))
        self._pf.ok.connect(lambda r: (self._lib_select(), self.status.setText(
            "Pre-flight: " + preflight.summary(r)[1])))
        self._pf.err.connect(lambda e: QMessageBox.warning(self, APP_NAME, f"Pre-flight failed:\n{e}"))
        self._pf.start()

    def _make_series(self):
        d = self._lib_dir()
        if not d:
            return
        try:
            specs = books.next_in_series(d, self.ser_count.value(), self.ser_colors.isChecked(),
                                         self.ser_sim.currentData())
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't read this book's settings:\n{e}")
            return
        self.add_jobs(specs, False)
        self._log(f"\u2795 {len(specs)} book(s) added to the series of {os.path.basename(d)}")
        self.tabs.setCurrentIndex(self.tabs.indexOf(self.queue_tab))

    def _lib_open(self, rel):
        d = self._lib_dir()
        if d:
            open_path(os.path.join(d, rel) if rel else d)

    def _copy_desc(self):
        d = self._lib_dir()
        if not d:
            return
        try:
            with open(os.path.join(d, "listing.json"), encoding="utf-8") as f:
                QApplication.clipboard().setText(json.load(f).get("description", ""))
            self.status.setText("Description copied")
        except Exception:
            pass

    # ------------------------------------------------------------ settings
    def _tab_changed(self, i):
        w = self.tabs.widget(i)
        if w is self.library:
            self.refresh_library()
        elif w is getattr(self, "publish_tab", None):
            self.publish_tab.refresh()

    def _settings_tab(self):
        from .gui_publish import EtsySettings
        outer = QScrollArea()
        outer.setWidgetResizable(True)
        outer.setFrameShape(QFrame.NoFrame)
        w = QWidget()
        outer.setWidget(w)
        f = QFormLayout(w)
        self.s_author = QLineEdit(self.settings.get("author", ""))
        self.s_author.setPlaceholderText("Pen name printed on covers and title pages")
        f.addRow("Author / pen name", self.s_author)
        orow = QHBoxLayout()
        self.s_out = QLineEdit(self.settings.get("output_dir", ""))
        b = QPushButton("Browse…")
        b.clicked.connect(lambda: self.s_out.setText(QFileDialog.getExistingDirectory(self, "Output folder") or self.s_out.text()))
        orow.addWidget(self.s_out)
        orow.addWidget(b)
        ow = QWidget()
        ow.setLayout(orow)
        f.addRow("Output folder", ow)
        self.s_url = QLineEdit(self.settings.get("ollama_url", ""))
        f.addRow("Ollama URL", self.s_url)
        self.s_temp = QDoubleSpinBox()
        self.s_temp.setRange(0.1, 1.5)
        self.s_temp.setSingleStep(0.05)
        self.s_temp.setValue(float(self.settings.get("temperature", 0.8)))
        f.addRow("Creativity (temperature)", self.s_temp)
        self.s_ctx = spin(2048, 131072, int(self.settings.get("num_ctx", 8192)), 1024)
        f.addRow("Context size (tokens)", self.s_ctx)
        tip = QLabel("Tip: for novels use a 12-14B+ model if your GPU allows (e.g. 'ollama pull qwen2.5:14b' or "
                     "'mistral-nemo'); 7-8B models work but write flatter prose. Bigger context = better "
                     "continuity but more VRAM.")
        tip.setWordWrap(True)
        tip.setObjectName("hint")
        f.addRow(tip)
        self.etsy_box = EtsySettings(self)
        f.addRow(self.etsy_box)
        sb = QPushButton("Save settings")
        sb.setObjectName("primary")
        sb.clicked.connect(self.save_settings)
        f.addRow("", sb)
        return outer

    def save_settings(self):
        self.settings.update({"author": self.s_author.text().strip(), "output_dir": self.s_out.text().strip(),
                              "ollama_url": self.s_url.text().strip() or "http://localhost:11434",
                              "temperature": self.s_temp.value(), "num_ctx": self.s_ctx.value()})
        self.etsy_box.save_into(self.settings)
        store.save_settings(self.settings)
        self.status.setText("Settings saved")
        self.check_ai()

    # ------------------------------------------------------------ updates
    def check_updates(self, silent=False):
        self.btn_update.setEnabled(False)
        self._upd = UpdateWorker()
        self._upd.checked.connect(lambda info: self._update_info(info, silent))
        self._upd.failed.connect(lambda e: None if silent else QMessageBox.warning(self, APP_NAME, f"Update check failed:\n{e}"))
        self._upd.finished.connect(lambda: self.btn_update.setEnabled(True))
        self._upd.start()

    def _update_info(self, info, silent):
        if not info["available"]:
            if not silent:
                QMessageBox.information(self, APP_NAME, f"You have the latest version ({__version__}).")
            return
        self.btn_update.setText(f"⬆ Update to {info['latest']}")
        if silent:
            return
        if not updater.is_frozen() or os.name != "nt" or not info["asset_url"]:
            QMessageBox.information(self, APP_NAME, f"Version {info['latest']} is available:\n{info['url']}")
            return
        if QMessageBox.question(self, APP_NAME, f"Install {info['latest']} now? BookForge will restart.") != QMessageBox.Yes:
            return
        if self.worker and self.worker.isRunning():
            self.stop_queue()
            self.worker.wait(15000)
        self._dl = UpdateWorker(info)
        self._dl.progress.connect(lambda f: (self.progress.setValue(int(f * 100)), self.status.setText("Downloading update…")))
        self._dl.downloaded.connect(self._install_update)
        self._dl.failed.connect(lambda e: QMessageBox.warning(self, APP_NAME, f"Download failed:\n{e}"))
        self._dl.start()

    def _install_update(self, zip_path):
        self.status.setText("Installing update - BookForge will restart…")
        try:
            updater.install_and_restart(zip_path)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Update failed:\n{e}")
            return
        QApplication.quit()

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            self.worker.stop_flag = True
            self.worker.wait(20000)
        store.save_queue(self.jobs)
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(STYLE)
    icon = os.path.join(fonts.font_dir(), "..", "icon.ico")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
