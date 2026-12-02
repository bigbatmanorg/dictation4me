"""Notes page: list, Markdown editor with autosave, voice notes, AI rewrite and versions."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..errors import HINTS
from ..markdown import render
from . import presentation as p
from .theme import PREVIEW_CSS, icon
from .widgets import (
    Fold,
    Rows,
    button,
    combo_fill,
    combo_set,
    combo_value,
    dot,
    hbox,
    label,
    set_prop,
)

PAGE_SIZE = 40
SCOPES = ("active", "archive", "trash")


class NoteEntry(QWidget):
    def __init__(self, note: dict, selected: bool):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 12, 8)
        layout.setSpacing(2)
        title = label(note["title"] or "Untitled", name="entryTitle")
        title.setProperty("selected", "true" if selected else "false")
        title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top = hbox(spacing=5)
        if note["pinned"]:
            top.addWidget(label("★", name="entryPin"))
        top.addWidget(title, 1)
        top.addWidget(label(p.short_when(note["updated_at"]), name="entryWhen"))
        layout.addLayout(top)
        excerpt = label(p.plain(note["excerpt"] or "")[:160] or "Empty note", name="entryExcerpt")
        excerpt.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(excerpt)


class NotesPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.selected_note: str | None = None
        self.note_seq = 0
        self.dirty = False
        self.loading = False
        self.scope = "active"
        self.folder = ""
        self.search = ""
        self.page = 0
        self.list_count = 0
        self.preview_on = False
        self.selected_proposal: str | None = None
        self.pending_job: str | None = None
        self.live_on = False
        self.live_last: str | None = None
        self.note_recording = False
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(650)
        self.save_timer.timeout.connect(win.safe(self.flush))
        self._build()

    # ── layout ────────────────────────────────────────────────
    def _build(self):
        w = self.win
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(1)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(splitter)

        # List pane
        pane = QFrame()
        pane.setObjectName("listPane")
        pane.setMinimumWidth(220)
        col = QVBoxLayout(pane)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        head = QVBoxLayout()
        head.setContentsMargins(10, 10, 10, 6)
        head.setSpacing(6)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search notes")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search_input.textChanged.connect(w.safe_text(self._search_changed))
        self.btn_new = button("", "primary", tip="New note (Ctrl+N)", icon=icon("plus", "#7cc4ff"))
        self.btn_new.clicked.connect(w.safe(self.new_note))
        head.addLayout(hbox(self.search_input, self.btn_new))
        self.scope_buttons = {}
        scopes = hbox(spacing=2)
        for scope, text in zip(SCOPES, ("Notes", "Archive", "Trash"), strict=True):
            btn = button(text, "scope", checkable=True)
            btn.setAutoExclusive(True)
            btn.clicked.connect(w.safe(self.set_scope, scope))
            self.scope_buttons[scope] = btn
            scopes.addWidget(btn)
        self.scope_buttons["active"].setChecked(True)
        self.folder_filter = QComboBox()
        self.folder_filter.setToolTip("Folder")
        self.folder_filter.activated.connect(w.safe_text(self._folder_changed))
        self.btn_folder = QToolButton()
        self.btn_folder.setIcon(icon("folder-plus"))
        self.btn_folder.setToolTip("New folder")
        self.btn_folder.clicked.connect(w.safe(self.ask_folder))
        scopes.addStretch(1)
        head.addLayout(scopes)
        self.folder_filter.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        folders = hbox(self.folder_filter, self.btn_folder)
        folders.setStretch(0, 1)
        head.addLayout(folders)
        col.addLayout(head)
        self.note_list = QListWidget()
        self.note_list.setObjectName("noteList")
        self.note_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.note_list.itemClicked.connect(lambda item: w.run(self.load_note, item.data(Qt.ItemDataRole.UserRole)))
        self.note_list.currentItemChanged.connect(self._current_changed)
        col.addWidget(self.note_list, 1)
        foot = QFrame()
        foot.setObjectName("listFoot")
        self.footer_count = label("0 notes", "muted")
        self.btn_prev = button("‹", "link", tip="Previous page")
        self.btn_next = button("›", "link", tip="Next page")
        self.page_label = label("Page 1", "muted")
        self.btn_prev.clicked.connect(w.safe(self.turn_page, -1))
        self.btn_next.clicked.connect(w.safe(self.turn_page, 1))
        self.pager = QWidget()
        self.pager.setLayout(hbox(self.btn_prev, self.page_label, self.btn_next, spacing=2))
        foot.setLayout(hbox(self.footer_count, None, self.pager, margins=(12, 4, 8, 4)))
        col.addWidget(foot)
        splitter.addWidget(pane)

        # Document pane
        doc_pane = QWidget()
        dcol = QVBoxLayout(doc_pane)
        dcol.setContentsMargins(0, 0, 0, 0)
        dcol.setSpacing(0)
        self.trash_banner = QFrame()
        self.trash_banner.setObjectName("banner")
        btn_restore = button("Restore", "link")
        btn_restore.clicked.connect(w.safe(self.change_flag, "trashed"))
        btn_purge = button("Delete forever…", "link")
        set_prop(btn_purge, "variant", "link")
        btn_purge.setStyleSheet("color: #ff7b7b;")
        btn_purge.clicked.connect(w.safe(lambda: self.ask_delete(self.selected_note)))
        self.trash_banner.setLayout(hbox(label("This note is in Trash."), btn_restore, btn_purge, None,
                                         margins=(16, 6, 16, 6)))
        self.trash_banner.hide()
        dcol.addWidget(self.trash_banner)

        bar = QFrame()
        bar.setObjectName("docBar")
        self.crumb = label("Notes", "crumb")
        self.btn_record = button("Record", "record", tip="Dictate into this note",
                                 icon=icon("dot", "#ff7b7b", fill="#ff7b7b"))
        self.btn_record.clicked.connect(w.safe(self.record_note))
        self.btn_stop = button("Stop", "record", tip="Stop and add the text to this note",
                               icon=icon("stop", "#ff7b7b", fill="#ff7b7b"))
        self.btn_stop.setProperty("on", "true")
        self.btn_stop.clicked.connect(w.safe(self.stop_recording))
        self.btn_stop.hide()
        self.btn_preview = button("Preview", "tool", tip="Markdown preview", checkable=True)
        self.btn_preview.clicked.connect(w.safe(self.toggle_preview))
        self.btn_ai = button("AI", "tool", tip="AI rewrite, versions and history", checkable=True)
        self.btn_ai.clicked.connect(w.safe(lambda: self.show_ai(self.btn_ai.isChecked())))
        self.btn_pin = button("", "tool", tip="Pin", icon=icon("star"), checkable=True)
        self.btn_pin.clicked.connect(w.safe(self.change_flag, "pinned"))
        self.btn_more = QToolButton()
        self.btn_more.setIcon(icon("more"))
        self.btn_more.setToolTip("More")
        self.btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.btn_more)
        menu.addAction("Copy text", w.safe(self.copy_note))
        menu.addAction("Save version\tCtrl+S", w.safe(self.checkpoint))
        menu.addSeparator()
        self.act_archive = menu.addAction("Archive", w.safe(self.change_flag, "archived"))
        self.act_trash = menu.addAction("Move to Trash", w.safe(self.change_flag, "trashed"))
        self.btn_more.setMenu(menu)
        bar.setLayout(hbox(self.crumb, None, self.btn_record, self.btn_stop, self.btn_preview, self.btn_ai,
                           self.btn_pin, self.btn_more, spacing=4, margins=(20, 6, 12, 6)))
        dcol.addWidget(bar)

        body = QWidget()
        centre = QHBoxLayout(body)
        centre.setContentsMargins(24, 18, 24, 10)
        doc = QWidget()
        doc.setMaximumWidth(780)
        dlay = QVBoxLayout(doc)
        dlay.setContentsMargins(0, 0, 0, 0)
        dlay.setSpacing(6)
        self.title = QLineEdit()
        self.title.setObjectName("noteTitle")
        self.title.setPlaceholderText("Untitled")
        self.title.setMaxLength(500)
        self.title.editingFinished.connect(w.safe(self.save_metadata))
        dlay.addWidget(self.title)
        self.note_folder = QComboBox()
        self.note_folder.setObjectName("noteFolder")
        self.note_folder.setToolTip("Folder")
        self.note_folder.activated.connect(w.safe_text(lambda _i: self.save_metadata()))
        self.tags = QLineEdit()
        self.tags.setObjectName("noteTags")
        self.tags.setPlaceholderText("add tags, separated by commas")
        self.tags.editingFinished.connect(w.safe(self.save_metadata))
        dlay.addLayout(hbox(self.note_folder, label("·", "muted"), self.tags, spacing=6))
        rule = QFrame()
        rule.setObjectName("metaRule")
        dlay.addWidget(rule)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("noteEditor")
        self.editor.setPlaceholderText("Write, or press Record and speak. Markdown works.")
        self.editor.textChanged.connect(self._editor_changed)
        dlay.addWidget(self.editor, 1)
        self.preview = QTextBrowser()
        self.preview.setObjectName("notePreview")
        self.preview.setOpenLinks(False)
        self.preview.setOpenExternalLinks(False)
        self.preview.document().setDefaultStyleSheet(PREVIEW_CSS)
        self.preview.hide()
        dlay.addWidget(self.preview, 1)

        self.live = QFrame()
        self.live.setObjectName("liveStrip")
        lv = QVBoxLayout(self.live)
        lv.setContentsMargins(12, 8, 12, 10)
        self.live_dot = dot("recording")
        self.live_state = label("Listening", name="chipState")
        self.live_hint = label("Press Stop when you are done", "muted")
        lv.addLayout(hbox(self.live_dot, self.live_state, self.live_hint, None, spacing=8))
        self.live_text = label("Your words appear here.", "muted", wrap=True)
        self.live_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lv.addWidget(self.live_text)
        self.live.hide()
        dlay.addWidget(self.live)

        self.recordings_fold = Fold("Recordings  0")
        self.recordings = self.recordings_fold.add(Rows("No recordings. Press Record to dictate into this note."))
        dlay.addWidget(self.recordings_fold)
        centre.addStretch(1)
        centre.addWidget(doc, 100)
        centre.addStretch(1)
        dcol.addWidget(body, 1)

        foot = QFrame()
        foot.setObjectName("docFoot")
        self.wordcount = label("0 words", "muted")
        self.save_status = label("Saved", "muted")
        foot.setLayout(hbox(self.wordcount, None, self.save_status, margins=(20, 4, 16, 4)))
        dcol.addWidget(foot)
        splitter.addWidget(doc_pane)

        # AI rail
        self.rail = QFrame()
        self.rail.setObjectName("rail")
        self.rail.setMinimumWidth(280)
        rail_scroll = QScrollArea()
        rail_scroll.setWidgetResizable(True)
        rail_scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: #13151c; }")
        inner = QWidget()
        rl = QVBoxLayout(inner)
        rl.setContentsMargins(14, 10, 14, 14)
        rl.setSpacing(8)
        close = QToolButton()
        close.setIcon(icon("close"))
        close.setToolTip("Close")
        close.clicked.connect(lambda: self.show_ai(False))
        rl.addLayout(hbox(label("AI rewrite", "h3"), None, close))
        self.preset_select = QComboBox()
        self.preset_select.setToolTip("Instruction")
        self.btn_transform = button("Run", "primary")
        self.btn_transform.clicked.connect(w.safe(self.transform_note))
        rl.addLayout(hbox(self.preset_select, self.btn_transform))
        self.preset_select.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.proposal_meta = label("Your note changes only when you accept a proposal.", "hint", wrap=True)
        rl.addWidget(self.proposal_meta)
        self.proposal = QPlainTextEdit()
        self.proposal.setReadOnly(True)
        self.proposal.setPlaceholderText("Proposal")
        self.proposal.setMinimumHeight(160)
        rl.addWidget(self.proposal, 1)
        self.btn_accept_current = button("Replace note", "primary")
        self.btn_accept_current.clicked.connect(w.safe(self.accept_proposal, "current"))
        self.btn_accept_alternative = button("Keep as version")
        self.btn_accept_alternative.clicked.connect(w.safe(self.accept_proposal, "alternative"))
        self.btn_accept_new = button("New note")
        self.btn_accept_new.clicked.connect(w.safe(self.accept_proposal, "new-note"))
        self.btn_discard = button("Discard", "link")
        self.btn_discard.clicked.connect(w.safe(self.discard_proposal))
        rl.addLayout(hbox(self.btn_accept_current, self.btn_accept_alternative, spacing=4))
        rl.addLayout(hbox(self.btn_accept_new, None, self.btn_discard, spacing=4))
        rl.addSpacing(8)
        rl.addWidget(label("VERSIONS", "h4"))
        self.revisions = Rows("No versions yet")
        rl.addWidget(self.revisions)
        history = Fold("AI history")
        self.proposals = history.add(Rows("No AI rewrites yet"))
        rl.addWidget(history)
        rl.addStretch(1)
        rail_scroll.setWidget(inner)
        QVBoxLayout(self.rail).setContentsMargins(0, 0, 0, 0)
        self.rail.layout().addWidget(rail_scroll)
        self.rail.hide()
        splitter.addWidget(self.rail)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([280, 900, 320])

    # ── list ──────────────────────────────────────────────────
    def _search_changed(self, text: str):
        self.search = text[:200]
        self.page = 0
        self.refresh_notes()

    def _folder_changed(self, _index: int):
        self.folder = combo_value(self.folder_filter)
        self.page = 0
        self.refresh_notes()

    def _current_changed(self, current, _previous):
        # Keyboard navigation in the list opens the note; mouse clicks go through itemClicked.
        if current is not None and not self.note_list.signalsBlocked() and QApplication.mouseButtons() == Qt.MouseButton.NoButton:
            ident = current.data(Qt.ItemDataRole.UserRole)
            if ident and ident != self.selected_note:
                self.win.run(self.load_note, ident)

    def refresh_notes(self):
        items = self.win.call("notes.list", search=self.search, scope=self.scope,
                              folder_id=self.folder or None, limit=PAGE_SIZE + 1, offset=self.page * PAGE_SIZE)
        self.list_count = len(items)
        visible = items[:PAGE_SIZE]
        self.note_list.blockSignals(True)
        self.note_list.clear()
        for note in visible:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, note["id"])
            item.setToolTip(note["title"] or "Untitled")
            entry = NoteEntry(note, note["id"] == self.selected_note)
            item.setSizeHint(entry.sizeHint())
            self.note_list.addItem(item)
            self.note_list.setItemWidget(item, entry)
            if note["id"] == self.selected_note:
                self.note_list.setCurrentItem(item)
        if not visible:
            empty = {"active": "No notes here yet. Press + to write one.",
                     "archive": "Nothing archived.", "trash": "Trash is empty."}[self.scope]
            if self.search:
                empty = "No notes match your search."
            item = QListWidgetItem(empty)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.note_list.addItem(item)
        self.note_list.blockSignals(False)
        self.page_label.setText(f"Page {self.page + 1}")
        self.pager.setVisible(not (self.page == 0 and self.list_count <= PAGE_SIZE))
        what = {"active": "notes", "archive": "archived", "trash": "in Trash"}[self.scope]
        self.footer_count.setText(f"{len(visible)} {what}")

    def set_scope(self, scope: str):
        if scope not in SCOPES:
            return
        self.scope = scope
        self.page = 0
        self.scope_buttons[scope].setChecked(True)
        self.refresh_notes()

    def turn_page(self, direction: int):
        if direction > 0 and self.list_count <= PAGE_SIZE:
            return
        self.page = max(0, self.page + direction)
        self.refresh_notes()

    def set_folders(self, folders: list[dict]):
        combo_fill(self.folder_filter, [("", "All folders")] + [(f["id"], f["name"]) for f in folders])
        combo_fill(self.note_folder, [("", "No folder")] + [(f["id"], f["name"]) for f in folders])

    def ask_folder(self):
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:")
        if ok:
            self.create_folder(name)

    def create_folder(self, name: str):
        name = name.strip()
        if not name:
            return
        self.win.call("folders.create", name=name)
        self.win.refresh_folders()
        if self.selected_note:
            note = self.win.call("notes.get", id=self.selected_note)
            combo_set(self.note_folder, note["folder_id"] or "")
        self.win.notice(f"Folder “{name}” created")

    # ── note lifecycle / autosave ─────────────────────────────
    def _editor_changed(self):
        if self.loading or not self.selected_note:
            return
        self.dirty = True
        self.save_status.setText("Saving…")
        set_prop(self.save_status, "status", "")
        self.save_timer.start()

    def flush(self) -> bool:
        """Autosave only after the service acknowledges the commit. Keep dirty text on failure."""
        from ..errors import AppError
        self.save_timer.stop()
        if not self.dirty or not self.selected_note:
            return True
        source = self.editor.toPlainText()
        try:
            answer = self.win.call("notes.draft", id=self.selected_note, text=source, base_edit_seq=self.note_seq)
        except AppError as exc:
            self.save_status.setText("Not saved — your text is still here")
            set_prop(self.save_status, "status", "error")
            self.win.notice(f"Saving failed — your text is kept in the editor. {exc.describe()}", is_error=True)
            return False
        self.note_seq = answer["edit_seq"]
        self.dirty = False
        self.save_status.setText("Saved")
        set_prop(self.save_status, "status", "")
        self.wordcount.setText(p.words(source))
        self.refresh_notes()  # the list excerpt and order follow the saved text
        return True

    def ensure_note(self):
        """First launch is immediately writable: never show an unbound editor."""
        if self.selected_note:
            return
        notes = self.win.call("notes.list", limit=1)
        if notes:
            self.load_note(notes[0]["id"])
        else:
            self.load_note(self.win.call("notes.create", title="Untitled")["id"])

    def new_note(self):
        if not self.flush():
            return
        note = self.win.call("notes.create", title="Untitled")
        if self.scope != "active":
            self.set_scope("active")
        self.load_note(note["id"])
        self.title.setFocus()

    def load_note(self, note_id: str):
        if not note_id or not self.flush():
            return
        n = self.win.call("notes.get", id=note_id)
        self.selected_note = n["id"]
        self.note_seq = n["edit_seq"]
        self.loading = True
        try:
            self.title.setText("" if n["title"] == "Untitled" else n["title"])
            self.editor.setPlainText(n["content_md"])
            self.tags.setText(", ".join(n["tags"]))
            combo_set(self.note_folder, n["folder_id"] or "")
        finally:
            self.loading = False
        self.dirty = False
        self._render_crumb(n)
        self.wordcount.setText(p.words(n["content_md"]))
        self.save_status.setText("Saved")
        set_prop(self.save_status, "status", "")
        self.btn_pin.setChecked(bool(n["pinned"]))
        self.btn_pin.setToolTip("Unpin" if n["pinned"] else "Pin")
        self.act_archive.setText("Unarchive" if n["archived_at"] else "Archive")
        self.trash_banner.setVisible(bool(n["trashed_at"]))
        self.act_trash.setVisible(not n["trashed_at"])
        if self.preview_on:
            self.preview.setHtml(render(n["content_md"]))
        self.refresh_notes()
        self.refresh_revisions()
        self.refresh_recordings()
        self.proposal.setPlainText("")
        self.proposal_meta.setText("Your note changes only when you accept a proposal.")
        self.selected_proposal = None

    def _render_crumb(self, note: dict):
        folder = next((f["name"] for f in self.win.folders if f["id"] == note["folder_id"]), None)
        place = "Trash" if note.get("trashed_at") else "Archive" if note.get("archived_at") else "Notes"
        self.crumb.setText(" › ".join(x for x in (place, folder) if x))

    def reload_current(self):
        if self.selected_note:
            self.dirty = False  # only after an acknowledged persisted operation
            self.load_note(self.selected_note)

    def refresh_if_changed(self):
        if not self.selected_note or self.dirty:
            return
        n = self.win.call("notes.get", id=self.selected_note)
        if n["edit_seq"] != self.note_seq and not self.dirty:
            self.load_note(self.selected_note)

    def save_metadata(self):
        if self.loading or not self.selected_note or not self.flush():
            return
        title = self.title.text()[:500].strip() or "Untitled"
        tags = [x.strip() for x in self.tags.text().split(",") if x.strip()]
        self.win.call("notes.fields", id=self.selected_note,
                      fields={"title": title, "folder_id": combo_value(self.note_folder) or None, "tags": tags})
        self._render_crumb(self.win.call("notes.get", id=self.selected_note))
        self.refresh_notes()

    def change_flag(self, flag: str):
        if not self.selected_note or not self.flush():
            return
        n = self.win.call("notes.get", id=self.selected_note)
        value = bool(n["pinned"]) if flag == "pinned" else bool(n[flag + "_at"])
        self.win.call("notes.fields", id=self.selected_note, fields={flag: not value})
        self.reload_current()
        messages = {("pinned", False): "Pinned", ("pinned", True): "Unpinned",
                    ("archived", False): "Moved to Archive", ("archived", True): "Restored from Archive",
                    ("trashed", False): "Moved to Trash — restore it from the Trash list",
                    ("trashed", True): "Restored from Trash"}
        self.win.notice(messages[(flag, value)])

    def ask_delete(self, ident: str | None):
        if not ident or not self.flush():
            return
        if not self.win.call("notes.get", id=ident)["trashed_at"]:
            return self.win.notice("Move the note to Trash before deleting it permanently", is_error=True)
        if not self.win.confirm("Delete this note forever?",
                                "The note, all its versions and attached recordings are erased. "
                                "This cannot be undone.", "Delete forever"):
            return
        self.win.call("notes.purge", id=ident)
        self.selected_note = None
        self.note_seq = 0
        self.dirty = False
        first = self.win.call("notes.list", scope=self.scope, limit=1)
        if not first:
            self.set_scope("active")
            first = self.win.call("notes.list", scope="active", limit=1)
        if first:
            self.load_note(first[0]["id"])
        else:
            self.new_note()
        self.win.notice("Note deleted permanently")

    def checkpoint(self):
        if self.selected_note and self.flush():
            result = self.win.call("notes.checkpoint", id=self.selected_note)
            self.refresh_revisions()
            self.win.notice("Version saved" if result["created"] else "No changes since the last version")

    def toggle_preview(self):
        self.preview_on = not self.preview_on
        if self.preview_on:
            self.preview.setHtml(render(self.editor.toPlainText()))
        self.preview.setVisible(self.preview_on)
        self.editor.setVisible(not self.preview_on)
        self.btn_preview.setChecked(self.preview_on)
        self.btn_preview.setText("Edit" if self.preview_on else "Preview")

    def show_ai(self, on: bool):
        self.rail.setVisible(on)
        self.btn_ai.setChecked(on)

    def copy_note(self):
        if self.selected_note:
            QApplication.clipboard().setText(self.editor.toPlainText())
            self.win.notice("Note text copied")

    def focus_search(self):
        self.search_input.setFocus()
        self.search_input.selectAll()

    # ── versions, proposals, recordings ───────────────────────
    def refresh_revisions(self):
        if not self.selected_note:
            return
        rows = []
        for rev in self.win.call("notes.revisions", id=self.selected_note):
            text = f"{p.REVISION_LABELS.get(rev['kind'], rev['kind'].title())} · {p.when(rev['created_at'])}"
            rows.append((text, [("View", self.win.safe(self.view_revision, rev["id"]), "link"),
                                ("Restore", self.win.safe(self.restore_revision, rev["id"]), "link")]))
        self.revisions.set_rows(rows)
        proposals = self.win.call("ai.proposals", note_id=self.selected_note)
        self.proposals.set_rows([(f"{self.win.preset_name(x['preset_id'])} · {x['status']}",
                                  [("View", self.win.safe(self.select_proposal, x["id"]), "link")])
                                 for x in proposals])

    def view_revision(self, revision_id: str):
        rev = self.win.call("notes.revision", id=revision_id)
        if rev["note_id"] != self.selected_note:
            return
        self.selected_proposal = None
        self.show_ai(True)
        self.proposal.setPlainText(rev["content_md"])
        self.proposal_meta.setText("Viewing an older version. Use Restore in Versions to bring it back.")

    def restore_revision(self, revision_id: str):
        if self.selected_note and self.flush():
            self.win.call("notes.restore", note_id=self.selected_note, revision_id=revision_id,
                          base_edit_seq=self.note_seq)
            self.reload_current()
            self.win.notice("Older version restored (saved as a new version)")

    def refresh_recordings(self):
        if not self.selected_note:
            return
        rows = []
        for r in self.win.call("recordings.note", note_id=self.selected_note):
            actions = []
            if r["file_relpath"]:
                actions.append(("Play", self.win.safe(self.play_recording, r["id"]), "link"))
            if r["original_text"]:
                actions.append(("Add text to note", self.win.safe(self.append_recording, r["id"]), "link"))
            rows.append((f"{p.when(r['created_at'])} · {int(r['duration_ms'] or 0) // 1000}s · {r['status']}",
                         actions))
        self.recordings.set_rows(rows)
        self.recordings_fold.set_title(f"Recordings  {len(rows)}")

    def play_recording(self, recording_id: str):
        self.win.call("recordings.play", id=recording_id)
        self.win.notice("Playing recording…")

    def append_recording(self, recording_id: str):
        if self.flush():
            self.win.call("recordings.append", id=recording_id)
            self.reload_current()

    # ── AI ────────────────────────────────────────────────────
    def set_presets(self, presets: list[dict]):
        combo_fill(self.preset_select, [("", "Choose an instruction…")] + [(x["id"], x["name"]) for x in presets])

    def transform_note(self):
        if not self.selected_note or not self.flush():
            return
        preset_id = combo_value(self.preset_select)
        if not preset_id:
            return self.win.notice("Choose an instruction first")
        result = self.win.call("ai.note", note_id=self.selected_note, preset_id=preset_id)
        self.pending_job = result["job_id"]
        self.proposal_meta.setText("Working on it… you can keep editing.")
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
            self.proposal_meta.setText(f"The AI rewrite failed ({code}).")
            self.win.notice(f"AI rewrite failed ({code}). Fix: " + HINTS.get(code, "check Settings › Connections"),
                            is_error=True)
            return
        proposal = result["proposal"]
        self.selected_proposal = proposal["id"]
        self.proposal.setPlainText(proposal["proposed_content_md"])
        self.proposal_meta.setText(f"Proposal from “{self.win.preset_name(proposal['preset_id'])}”. "
                                   "Review it, then choose what to do.")
        self.refresh_revisions()
        self.show_ai(True)

    def select_proposal(self, proposal_id: str):
        proposal = self.win.call("ai.proposal", id=proposal_id)
        self.selected_proposal = proposal["id"] if proposal["status"] == "pending" else None
        self.proposal.setPlainText(proposal["proposed_content_md"])
        self.proposal_meta.setText(f"“{self.win.preset_name(proposal['preset_id'])}” · {proposal['status']}")

    def accept_proposal(self, action: str):
        if not self.selected_proposal or not self.flush():
            return self.win.notice("There is no pending proposal to apply")
        result = self.win.call("ai.accept", id=self.selected_proposal, action=action)
        self.selected_proposal = None
        if action == "current" and result["note_id"] == self.selected_note:
            self.reload_current()
        elif action == "new-note":
            self.load_note(result["note_id"])
        self.refresh_revisions()
        self.win.notice({"current": "Note replaced with the proposal (previous text kept as a version)",
                         "alternative": "Proposal kept as a version",
                         "new-note": "Proposal saved as a new note"}[action])

    def discard_proposal(self):
        if self.selected_proposal:
            self.win.call("ai.discard", id=self.selected_proposal)
            self.selected_proposal = None
            self.proposal.setPlainText("")
            self.proposal_meta.setText("Proposal discarded.")
            self.refresh_revisions()

    # ── voice notes ───────────────────────────────────────────
    def record_note(self):
        if self.selected_note and self.flush():
            self.win.call("capture.start", mode="note", note_id=self.selected_note)
            self.win.notice("Recording into this note — press Stop when done")

    def stop_recording(self):
        self.win.call("capture.stop")
        self.win.notice("Transcribing… the text is added to the note when ready")
        self.refresh_recordings()

    def render_status(self, status: dict):
        recording = status["state"] == "RECORDING" and status.get("mode") == "note"
        if recording != self.note_recording:
            self.note_recording = recording
            self.btn_stop.setVisible(recording)
            self.btn_record.setVisible(not recording)

    def render_live(self, status: dict, live_text: str | None):
        """Inline live transcript while a voice note is recorded into the open note."""
        active = status.get("mode") == "note" and status["state"] in p.LIVE_STATES
        if not active:
            if self.live_on:
                self.live_on = False
                self.live.hide()
                if self.selected_note and not self.dirty:
                    self.refresh_if_changed()
                    self.refresh_recordings()
            return
        if not self.live_on:
            self.live_on = True
            self.live_last = None
            self.live.show()
            set_prop(self.live_text, "role", "muted")
            self.live_text.setText("Start speaking — your words appear here and are added to the note when "
                                   "you stop." if self.win.realtime else
                                   "Recording… the text is added to the note after you press Stop.")
        recording = status["state"] == "RECORDING"
        set_prop(self.live, "busy", "false" if recording else "true")
        set_prop(self.live_dot, "look", "recording" if recording else "busy")
        self.live_state.setText("Listening" if recording else "Finishing…")
        self.live_hint.setText("Press Stop when you are done" if recording else "Adding the text to your note")
        text = " ".join((live_text or "").split())
        if text and text != self.live_last:
            self.live_last = text
            set_prop(self.live_text, "role", "")
            self.live_text.setText(text)
