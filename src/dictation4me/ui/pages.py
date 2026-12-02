"""Dictation (last quick result) and Recovery pages."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..errors import HINTS, AppError
from . import presentation as p
from .theme import C, icon
from .widgets import button, combo_fill, combo_value, dot, hbox, label, set_prop


def article(title: str, lead: str) -> tuple[QScrollArea, QVBoxLayout, object]:
    """Centred, width-limited scrolling page (like a docs article)."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    body = QWidget()
    body.setObjectName("pageBody")
    outer = QVBoxLayout(body)
    outer.setContentsMargins(32, 24, 32, 32)
    column = QWidget()
    column.setMaximumWidth(780)
    layout = QVBoxLayout(column)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    heading = hbox(label(title, "h1"), None)
    layout.addLayout(heading)
    lead_label = label(lead, "lead", wrap=True)
    layout.addWidget(lead_label)
    layout.addSpacing(6)
    row = hbox(spacing=0)
    row.addStretch(1)
    row.addWidget(column, 100)
    row.addStretch(1)
    outer.addLayout(row)
    outer.addStretch(1)
    scroll.setWidget(body)
    return scroll, layout, (heading, lead_label)


class DictationPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.quick_id: str | None = None
        self.text_last: str | None = None
        self.dirty = False
        self.loading = False
        self.proposal_id: str | None = None
        self.pending_job: str | None = None
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(650)
        self.save_timer.timeout.connect(win.safe(self.flush))
        scroll, layout, (_heading, self.lead) = article(
            "Dictation", "Press Ctrl+Alt+D in any app, speak, press again. The last result stays here so you "
                         "can fix it, copy it or keep it as a note.")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self.status_line = QFrame()
        self.status_line.setObjectName("statusLine")
        self.dot = dot("idle")
        self.title = label("Ready", name="chipState")
        self.state_tag = label("Idle", "tag")
        self.state_tag.hide()
        self.detail = label("Press the shortcut anywhere.", "muted", wrap=True)
        self.detail.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.btn_cancel = button("Cancel", "link")
        self.btn_cancel.clicked.connect(win.safe(self.cancel))
        self.btn_cancel.hide()
        self.btn_primary = button("Start dictation", "primary")
        self.btn_primary.clicked.connect(win.safe(win.dictation_action))
        self.status_line.setLayout(hbox(self.dot, self.title, self.state_tag, self.detail, self.btn_cancel,
                                        self.btn_primary, spacing=10, margins=(14, 10, 10, 10)))
        layout.addWidget(self.status_line)
        self.live_toggle = QCheckBox("Live transcription — see your words while you speak")
        # clicked() may arrive without its bool in PySide; read the state instead.
        self.live_toggle.clicked.connect(lambda *_: win.run(win.set_live_mode, self.live_toggle.isChecked()))
        self.live_info = label("", "hint")
        layout.addLayout(hbox(self.live_toggle, self.live_info, None, spacing=10))
        layout.addSpacing(10)

        self.feedback = label("Edits save automatically.", "muted")
        layout.addLayout(hbox(label("Last result", "h2"), self.feedback, None, spacing=10))
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Your last dictation appears here.")
        self.editor.setMinimumHeight(140)
        self.editor.textChanged.connect(self._changed)
        layout.addWidget(self.editor)
        self.btn_copy = button("Copy again")
        self.btn_copy.clicked.connect(win.safe(self.copy))
        self.btn_promote = button("Save as note")
        self.btn_promote.clicked.connect(win.safe(self.promote))
        layout.addLayout(hbox(self.btn_copy, self.btn_promote, None))
        layout.addSpacing(10)

        layout.addWidget(label("Rewrite with AI", "h2"))
        self.preset = QComboBox()
        self.preset.setMinimumWidth(240)
        self.btn_transform = button("Rewrite", "primary")
        self.btn_transform.clicked.connect(win.safe(self.transform))
        layout.addLayout(hbox(self.preset, self.btn_transform, None))
        self.ai_text = QPlainTextEdit()
        self.ai_text.setReadOnly(True)
        self.ai_text.setMinimumHeight(110)
        self.ai_text.setPlaceholderText("The original transcript is kept; accepting replaces only the text above.")
        layout.addWidget(self.ai_text)
        self.btn_accept = button("Use this text")
        self.btn_accept.clicked.connect(win.safe(self.accept_ai))
        layout.addLayout(hbox(self.btn_accept, None))

    def set_key(self, key: str):
        self.lead.setText(f"Press {key} in any app, speak, press again. The last result stays here so you can "
                          "fix it, copy it or keep it as a note.")

    def render_live_mode(self, stt: dict):
        live = stt.get("engine") == "realtime"
        model = stt.get("realtime_model") or ""
        self.live_toggle.setChecked(live and bool(model))
        if live and model:
            self.live_info.setText(f"Using {model}; a small window shows the text")
        elif model:
            self.live_info.setText(f"Off — {model} is set up and ready")
        else:
            self.live_info.setText("Needs a live model: Settings › Speech-to-text")

    def set_presets(self, presets: list[dict]):
        combo_fill(self.preset, [("", "Choose an instruction…")] + [(x["id"], x["name"]) for x in presets])

    def render_view(self, view: dict):
        set_prop(self.status_line, "look", view["look"])
        set_prop(self.dot, "look", view["look"])
        self.title.setText(view["title"])
        self.detail.setText(view["hint"])
        self.state_tag.setText(view["state"].replace("_", " ").title())
        self.state_tag.setVisible(view["look"] not in ("idle", "offline"))
        self.btn_primary.setText(view["label"])
        self.btn_primary.setEnabled(view["action"] is not None)
        self.btn_cancel.setVisible(bool(view.get("cancellable")))

    def show_live(self, text: str):
        tail = " ".join(text.split())[-220:]
        if tail:
            self.detail.setText("“" + tail + "”")

    # ── editing ───────────────────────────────────────────────
    def _changed(self):
        if self.loading:
            return
        self.dirty = True
        self.feedback.setText("Saving…")
        self.save_timer.start()

    def flush(self) -> bool:
        self.save_timer.stop()
        if not self.dirty or not self.quick_id:
            return True
        text = self.editor.toPlainText()
        try:
            self.win.call("quick.edit", id=self.quick_id, text=text)
        except AppError as exc:
            self.win.notice(f"Could not save your edit ({exc.code})", is_error=True)
            return False
        self.dirty = False
        self.text_last = text
        self.feedback.setText("Edits saved.")
        return True

    def refresh(self, *, force: bool = False):
        q = self.win.call("quick.get")
        has_text = bool(q and q.get("edited_text"))
        for widget in (self.btn_copy, self.btn_promote, self.btn_transform):
            widget.setEnabled(has_text)
        if not q:
            if force and not self.dirty:
                self._set_text("")
            return
        if (force or self.quick_id != q["id"] or self.text_last != q["edited_text"]) and not self.dirty:
            self.quick_id = q["id"]
            self.text_last = q["edited_text"]
            self._set_text(q["edited_text"] or "")

    def _set_text(self, text: str):
        self.loading = True
        try:
            self.editor.setPlainText(text)
        finally:
            self.loading = False

    def copy(self):
        if self.flush():
            self.win.call("quick.copy")
            self.win.notice("Copied to the clipboard")

    def deliver(self):
        if self.flush():
            result = self.win.call("quick.deliver")
            sent = result["paste_status"] == "sent"
            self.win.notice("Copied — paste keys sent" if sent else "Copied to the clipboard — paste with Ctrl+V")

    def promote(self):
        if self.flush() and self.quick_id:
            note = self.win.call("quick.save-note", id=self.quick_id)
            self.win.show_tab("notes")
            self.win.notes.load_note(note["id"])
            self.win.notice("Saved as a note")

    def cancel(self):
        self.win.call("capture.cancel")
        self.win.notice("Cancelled. Any audio is kept in Recovery.")

    def transform(self):
        if not self.flush() or not self.quick_id:
            return self.win.notice("There is no dictation to rewrite yet")
        preset = combo_value(self.preset)
        if not preset:
            return self.win.notice("Choose an instruction first")
        result = self.win.call("ai.quick", quick_id=self.quick_id, preset_id=preset)
        self.pending_job = result["job_id"]
        self.win.notice("AI rewrite started")

    def poll_job(self):
        if not self.pending_job:
            return
        result = self.win.call("ai.job", id=self.pending_job)
        state = result["job"]["status"]
        if state in ("queued", "running"):
            return
        self.pending_job = None
        if state != "succeeded" or not result.get("proposal"):
            code = result["job"].get("error_code") or "unknown error"
            self.win.notice(f"AI rewrite failed ({code}). Fix: " + HINTS.get(code, "check Settings › Connections"),
                            is_error=True)
            return
        self.proposal_id = result["proposal"]["id"]
        self.ai_text.setPlainText(result["proposal"]["proposed_content_md"])
        self.win.notice("AI proposal ready")

    def accept_ai(self):
        if not self.quick_id or not self.proposal_id or not self.flush():
            return
        self.win.call("ai.accept-quick", quick_id=self.quick_id, id=self.proposal_id)
        self.proposal_id = None
        self.ai_text.setPlainText("")
        self.refresh(force=True)
        self.win.notice("Rewritten text applied; the original transcript is kept")


class RecoveryPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        scroll, layout, (heading, _lead) = article(
            "Recovery", "Recordings that could not be transcribed wait here until you try again or discard them. "
                        "Nothing is deleted automatically.")
        refresh = button("Refresh", "link")
        refresh.clicked.connect(win.safe(self.refresh))
        heading.insertWidget(1, refresh)
        self.items = QVBoxLayout()
        self.items.setSpacing(8)
        layout.addLayout(self.items)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.count = 0

    def refresh(self):
        records = self.win.call("recordings.recovery")
        while self.items.count():
            item = self.items.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()  # detach now; deletion is deferred
                widget.setParent(None)
                widget.deleteLater()
        self.count = len(records)
        for r in records:
            self.items.addWidget(self._card(r))
        if not records:
            empty = QWidget()
            col = QVBoxLayout(empty)
            col.setContentsMargins(0, 30, 0, 30)
            mark = label()
            mark.setPixmap(icon("check", C["green"]).pixmap(36, 36))
            col.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
            col.addWidget(label("Nothing to recover", "h3"), 0, Qt.AlignmentFlag.AlignHCenter)
            hint = label("If a recording ever fails to transcribe, it is kept here so you can try again later.",
                         "muted", wrap=True)
            hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            col.addWidget(hint)
            self.items.addWidget(empty)

    def _card(self, r: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        info = QVBoxLayout()
        info.setSpacing(2)
        code = r["error_code"] or ""
        reason = p.RECOVERY_REASONS.get(code, code.replace("_", " ").capitalize() or "Not transcribed yet")
        info.addWidget(label("Quick dictation" if r["mode"] == "quick" else "Voice note", "h3"))
        info.addWidget(label(f"{p.when(r['created_at'])} · {(r['size_bytes'] or 0) / 1024:.0f} KB", "muted"))
        info.addWidget(label(reason, "reason"))
        if code in HINTS:
            info.addWidget(label("How to fix: " + HINTS[code], "hint", wrap=True))
        ident = r["id"]
        if r["file_relpath"]:
            action = button("Try again", "primary")
            action.clicked.connect(self.win.safe(self.retry, ident))
        else:
            action = button("Repair audio")
            action.clicked.connect(self.win.safe(self.salvage, ident))
        discard = button("Discard", "danger")
        discard.clicked.connect(self.win.safe(self.discard, ident))
        row = hbox(spacing=8, margins=(14, 10, 12, 10))
        row.addLayout(info, 1)
        row.addWidget(action, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(discard, 0, Qt.AlignmentFlag.AlignTop)
        card.setLayout(row)
        return card

    def retry(self, ident: str):
        self.win.call("recordings.retry", id=ident)
        self.win.notice("Trying again…")
        self.refresh()

    def salvage(self, ident: str):
        self.win.call("recordings.salvage", id=ident)
        self.win.notice("Audio repaired — you can try transcribing it again")
        self.refresh()

    def discard(self, ident: str):
        if not self.win.confirm("Discard this recording?",
                                "The audio is deleted and cannot be transcribed again. This cannot be undone.",
                                "Discard"):
            return
        self.win.call("recordings.delete", id=ident)
        self.refresh()
        self.win.notice("Recording discarded")
