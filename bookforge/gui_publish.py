"""Publish tab (schedule + KDP upload helper + Etsy drafts) and the Etsy
settings panel."""
import datetime
import os
import webbrowser

from PySide6.QtCore import QDate, Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDateEdit, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QScrollArea, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from . import APP_NAME, books, etsy, publish, store

TYPE_TAXONOMY_HINTS = {"coloring": ["Coloring"], "activity": ["Activity", "Coloring"], "puzzle": ["Puzzle"],
                       "lowcontent": ["Planner", "Journal"], "novel": ["Book"]}
DEFAULT_PRICE = {"coloring": 4.99, "activity": 4.99, "puzzle": 3.99, "lowcontent": 3.49, "novel": 2.99}


class Worker(QThread):
    ok = Signal(object)
    err = Signal(str)
    log = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.ok.emit(self.fn(self.log.emit))
        except Exception as e:
            self.err.emit(str(e))


def _copy_btn(text, status=None):
    b = QPushButton("Copy")
    b.setFixedWidth(64)

    def go():
        QApplication.clipboard().setText(text)
        b.setText("✓")
        if status:
            status("Copied to clipboard")
    b.clicked.connect(go)
    return b


class PublishTab(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("KDP titles per day:"))
        self.per_day = QSpinBox()
        self.per_day.setRange(1, 20)
        self.per_day.setValue(int(main.settings.get("kdp_per_day", 3)))
        self.per_day.setToolTip("KDP currently limits new titles to 3 per day. A novel's paperback and Kindle "
                                "eBook count as 2.")
        top.addWidget(self.per_day)
        top.addWidget(QLabel("starting"))
        self.start = QDateEdit(QDate.currentDate())
        self.start.setCalendarPopup(True)
        top.addWidget(self.start)
        self.warn_ok = QCheckBox("Include books with pre-flight warnings")
        self.warn_ok.setChecked(True)
        top.addWidget(self.warn_ok)
        b = QPushButton("\U0001F4C5 Plan schedule")
        b.setObjectName("primary")
        b.clicked.connect(self.plan)
        top.addWidget(b)
        top.addStretch(1)
        self.due = QLabel("")
        top.addWidget(self.due)
        v.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Book", "Pre-flight", "Date", "KDP status", "Etsy"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 5):
            self.table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.verticalHeader().hide()
        self.table.currentCellChanged.connect(lambda *a: self.show_book())
        lv.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, st in (("Mark uploaded", "uploaded"), ("Mark live", "live"), ("Unschedule", "ready"),
                         ("Don't publish", "skip")):
            bb = QPushButton(text)
            bb.clicked.connect(lambda _=False, st=st: self.set_status(st))
            row.addWidget(bb)
        lv.addLayout(row)
        split.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel("Pick a book to see its KDP upload steps.")
        self.head.setWordWrap(True)
        rv.addWidget(self.head)
        acts = QHBoxLayout()
        kb = QPushButton("\U0001F310 Open KDP Bookshelf")
        kb.clicked.connect(lambda: webbrowser.open(publish.KDP_BOOKSHELF))
        fb = QPushButton("\U0001F4C2 Book folder")
        fb.clicked.connect(lambda: self.main_open(""))
        acts.addWidget(kb)
        acts.addWidget(fb)
        acts.addStretch(1)
        acts.addWidget(QLabel("Etsy price $"))
        self.price = QDoubleSpinBox()
        self.price.setRange(0.2, 500)
        self.price.setDecimals(2)
        acts.addWidget(self.price)
        self.etsy_btn = QPushButton("\U0001F6CD Create Etsy draft")
        self.etsy_btn.clicked.connect(self.make_etsy)
        acts.addWidget(self.etsy_btn)
        rv.addLayout(acts)
        self.steps_area = QScrollArea()
        self.steps_area.setWidgetResizable(True)
        rv.addWidget(self.steps_area, 1)
        split.addWidget(right)
        split.setSizes([560, 700])
        v.addWidget(split, 1)
        self.refresh()

    # -------------------------------------------------------------
    def root(self):
        return self.main.settings.get("output_dir")

    def refresh(self):
        data = publish.load()
        dirs = publish.list_books(self.root())
        cur = self.current_dir()
        rows = []
        for d in dirs:
            rec = data.get(d, {"status": "ready"})
            rows.append((rec.get("date") or "9999", d, rec))
        rows.sort(key=lambda r: (r[2].get("status") == "live", r[0], r[1]))
        self.table.setRowCount(len(rows))
        today = datetime.date.today().isoformat()
        for r, (_, d, rec) in enumerate(rows):
            info = publish.book_info(d)
            icon = {"ok": "✅", "warn": "⚠️", "fail": "❌"}.get(info["preflight"], "•")
            cells = [info["name"], icon, rec.get("date", ""), publish.STATUS_LABEL.get(rec.get("status"), ""),
                     "draft" if rec.get("etsy_listing") else ""]
            for c, t in enumerate(cells):
                it = QTableWidgetItem(t)
                it.setData(Qt.UserRole, d)
                if rec.get("status") == "scheduled" and rec.get("date", "") <= today:
                    it.setForeground(QColor("#ffd479"))
                elif rec.get("status") == "live":
                    it.setForeground(QColor("#8fd18f"))
                self.table.setItem(r, c, it)
            if d == cur:
                self.table.selectRow(r)
        due = publish.summary_counts(self.root())["due_today"]
        self.due.setText(f"\U0001F4CC {due} book(s) to upload today" if due else "Nothing due today")

    def current_dir(self):
        it = self.table.item(self.table.currentRow(), 0) if self.table.currentRow() >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def main_open(self, rel):
        from .gui import open_path
        d = self.current_dir()
        if d:
            open_path(os.path.join(d, rel) if rel else d)

    def plan(self):
        self.main.settings["kdp_per_day"] = self.per_day.value()
        store.save_settings(self.main.settings)
        n = publish.plan(self.root(), self.per_day.value(), self.start.date().toPython(), self.warn_ok.isChecked())
        self.refresh()
        self.main.status.setText(f"Scheduled {n} book(s) at up to {self.per_day.value()} KDP titles per day")

    def set_status(self, st):
        d = self.current_dir()
        if d:
            publish.set_status(d, st)
            self.refresh()

    def show_book(self):
        d = self.current_dir()
        if not d:
            return
        info = publish.book_info(d)
        kind = info["spec"].get("type", "")
        self.price.setValue(float(self.main.settings.get(f"etsy_price_{kind}", DEFAULT_PRICE.get(kind, 3.99))))
        self.etsy_btn.setEnabled(kind != "novel" and os.path.isdir(os.path.join(d, "Etsy")))
        pf = {"ok": "✅ ready", "warn": "⚠️ ready with warnings", "fail": "❌ fix problems first",
              "unchecked": "not checked yet"}[info["preflight"]]
        self.head.setText(f"<b>{info['name']}</b> • {books.BOOK_TYPES.get(kind, kind)} • "
                          f"{info['pages']} pages • pre-flight: {pf}<br><span style='color:#9aa0ac'>Fill in "
                          f"KDP's form top to bottom - copy each value with its button.</span>")
        w = QWidget()
        lay = QVBoxLayout(w)
        for section, fields in publish.kdp_steps(d):
            g = QGroupBox(section)
            fl = QFormLayout(g)
            for label, value, copyable in fields:
                rw = QHBoxLayout()
                shown = value if len(value) < 160 else value[:157] + "…"
                lab = QLabel(shown)
                lab.setWordWrap(True)
                lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
                rw.addWidget(lab, 1)
                if copyable and value:
                    rw.addWidget(_copy_btn(value, self.main.status.setText))
                cw = QWidget()
                cw.setLayout(rw)
                fl.addRow(label, cw)
            lay.addWidget(g)
        lay.addStretch(1)
        self.steps_area.setWidget(w)

    # -------------------------------------------------------------
    def make_etsy(self):
        d = self.current_dir()
        if not d:
            return
        s = self.main.settings
        kind = publish.book_info(d)["spec"].get("type", "")
        tax = s.get(f"etsy_tax_{kind}") or s.get("etsy_tax_default")
        if not tax:
            QMessageBox.information(self, APP_NAME, "Pick an Etsy category for this kind of book first "
                                                    "(Settings → Etsy → Categories).")
            return
        s[f"etsy_price_{kind}"] = self.price.value()
        store.save_settings(s)
        price = self.price.value()
        self.etsy_btn.setEnabled(False)
        self.main.status.setText("Creating the Etsy draft…")

        def job(log):
            api = etsy.Etsy(s.get("etsy_key", ""), s.get("etsy_secret", ""))
            return api.create_draft(d, price, tax, log)
        self._w = Worker(job)
        self._w.log.connect(self.main.status.setText)
        self._w.ok.connect(lambda lid: self._etsy_done(d, lid))
        self._w.err.connect(self._etsy_err)
        self._w.start()

    def _etsy_done(self, d, lid):
        publish.set_etsy(d, lid)
        self.etsy_btn.setEnabled(True)
        self.refresh()
        self.main.status.setText("Etsy draft created")
        if QMessageBox.question(self, APP_NAME, "Draft listing created on Etsy with photos and download files.\n\n"
                                                "Open it to review and publish?") == QMessageBox.Yes:
            webbrowser.open(etsy.listing_url(lid))

    def _etsy_err(self, e):
        self.etsy_btn.setEnabled(True)
        self.main.status.setText("Etsy draft failed")
        QMessageBox.warning(self, APP_NAME, f"Couldn't create the Etsy draft:\n\n{e}")


# =====================================================================
class EtsySettings(QGroupBox):
    def __init__(self, main):
        super().__init__("Etsy (optional - one-click draft listings)")
        self.main = main
        s = main.settings
        f = QFormLayout(self)
        steps = QLabel(
            "One-time setup: 1) Create an app at <a href='https://www.etsy.com/developers/your-apps'>"
            "etsy.com/developers/your-apps</a>. 2) Add this callback URL to the app: "
            f"<b>{etsy.callback_url()}</b> 3) Paste the app's keystring and shared secret below, save, then press "
            "Connect Etsy. New Etsy apps can take a little while to be approved.")
        steps.setWordWrap(True)
        steps.setOpenExternalLinks(True)
        steps.setObjectName("hint")
        f.addRow(steps)
        cb_row = QHBoxLayout()
        cb_row.addWidget(QLabel(etsy.callback_url()))
        cb_row.addWidget(_copy_btn(etsy.callback_url(), lambda m: main.status.setText(m)))
        cb_row.addStretch(1)
        cbw = QWidget()
        cbw.setLayout(cb_row)
        f.addRow("Callback URL", cbw)
        self.key = QLineEdit(s.get("etsy_key", ""))
        self.secret = QLineEdit(s.get("etsy_secret", ""))
        self.secret.setEchoMode(QLineEdit.Password)
        f.addRow("App keystring", self.key)
        f.addRow("Shared secret", self.secret)
        crow = QHBoxLayout()
        self.state = QLabel("Connected" if etsy.load_tokens() else "Not connected")
        cbtn = QPushButton("\U0001F517 Connect Etsy")
        cbtn.clicked.connect(self.connect_etsy)
        dbtn = QPushButton("Disconnect")
        dbtn.clicked.connect(self.disconnect)
        crow.addWidget(cbtn)
        crow.addWidget(dbtn)
        crow.addWidget(self.state, 1)
        cw = QWidget()
        cw.setLayout(crow)
        f.addRow("", cw)
        self.tax = {}
        for kind, label in books.BOOK_TYPES.items():
            if kind == "novel":
                continue
            rw = QHBoxLayout()
            c = QComboBox()
            cur = s.get(f"etsy_tax_{kind}")
            if cur:
                c.addItem(s.get(f"etsy_tax_{kind}_label", str(cur)), cur)
            else:
                c.addItem("(not set)", None)
            b = QPushButton("Find…")
            b.clicked.connect(lambda _=False, k=kind, c=c: self.find_tax(k, c))
            rw.addWidget(c, 1)
            rw.addWidget(b)
            ww = QWidget()
            ww.setLayout(rw)
            self.tax[kind] = c
            f.addRow(f"Category: {label}", ww)

    def save_into(self, settings):
        settings["etsy_key"] = self.key.text().strip()
        settings["etsy_secret"] = self.secret.text().strip()
        for kind, c in self.tax.items():
            if c.currentData():
                settings[f"etsy_tax_{kind}"] = c.currentData()
                settings[f"etsy_tax_{kind}_label"] = c.currentText()

    def connect_etsy(self):
        key = self.key.text().strip()
        if not key or not self.secret.text().strip():
            QMessageBox.information(self, APP_NAME, "Paste your Etsy app keystring and shared secret first.")
            return
        self.save_into(self.main.settings)
        store.save_settings(self.main.settings)
        url, pending = etsy.start_auth(key)
        webbrowser.open(url)
        code, ok = QInputDialog.getText(self, APP_NAME, "Approve BookForge on the Etsy page that just opened.\n"
                                                        "Then paste the code from the BookForge page here:")
        if not ok or not code.strip():
            return
        try:
            etsy.finish_auth(key, pending, code)
            api = etsy.Etsy(key, self.secret.text().strip())
            api.shop_id()
            name = api.shop_name()
            self.state.setText(f"Connected{(' to ' + name) if name else ''}")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't connect to Etsy:\n\n{e}")

    def disconnect(self):
        etsy.disconnect()
        self.state.setText("Not connected")

    def find_tax(self, kind, combo):
        try:
            api = etsy.Etsy(self.key.text().strip(), self.secret.text().strip())
        except Exception as e:
            QMessageBox.information(self, APP_NAME, str(e))
            return
        word, ok = QInputDialog.getText(self, APP_NAME, "Search Etsy categories for:",
                                        text=TYPE_TAXONOMY_HINTS.get(kind, ["Book"])[0])
        if not ok or not word.strip():
            return
        try:
            res = api.search_taxonomy([word.strip()])
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't load Etsy categories:\n\n{e}")
            return
        if not res:
            QMessageBox.information(self, APP_NAME, "No categories matched - try another word (e.g. 'Book', 'Printable').")
            return
        items = [p for _, p in res][:60]
        choice, ok = QInputDialog.getItem(self, APP_NAME, "Pick the category:", items, 0, False)
        if ok:
            tid = dict((p, i) for i, p in res)[choice]
            combo.clear()
            combo.addItem(choice, tid)
