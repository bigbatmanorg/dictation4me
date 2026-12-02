"""Main notebook window: top bar, pages, status polling and error handling."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..errors import AppError
from ..paths import Paths
from . import presentation as p
from .client import ServiceClient, background, log_exception
from .notes import NotesPage
from .pages import DictationPage, RecoveryPage
from .settings import SettingsPage
from .theme import app_icon, icon
from .widgets import LayoutButton, Toast, button, dot, hbox, label, set_prop

TABS = ("notes", "quick", "recovery", "settings")


class MainWindow(QMainWindow):
    view_changed = Signal(dict)  # the dictation presentation, for the tray
    live_mode_changed = Signal(dict)  # the stt settings, for the tray's live toggle

    def __init__(self, client: ServiceClient, paths: Paths, *, initial_tab: str = "notes", poll: bool = True):
        super().__init__()
        self.client = client
        self.paths = paths
        self.settings: dict = {}
        self.presets: list[dict] = []
        self.folders: list[dict] = []
        self.last_status: dict | None = None
        self.last_state = ""
        self.last_key: tuple | None = None
        self.last_hotkey: str | None = None
        self.last_recovery = -1
        self.active_key = "Ctrl+Alt+D"
        self.current_tab = "notes"
        self.loaded = False
        self.fetching = False
        self.quitting = False
        self.hide_on_close = False
        self.last_note_refresh = 0.0
        self.setWindowTitle("Dictation4me")
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.setMinimumSize(760, 500)
        self._build()
        self.view = p.status_view(None)
        self.initial_load()
        self.show_tab(initial_tab if initial_tab in TABS else "notes")
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        if poll:
            self.poll_timer.start(700)
            self.poll()

    # ── layout ────────────────────────────────────────────────
    def _build(self):
        central = QWidget()
        col = QVBoxLayout(central)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.setCentralWidget(central)

        top = QFrame()
        top.setObjectName("topbar")
        brand_icon = label()
        brand_icon.setPixmap(icon("mic", "#9db7ff").pixmap(18, 18))
        brand = label("Dictation4me", name="brand")
        self.tab_buttons: dict[str, object] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        bar = hbox(brand_icon, brand, spacing=8, margins=(16, 0, 12, 0))
        bar.addSpacing(18)
        for name, text in zip(TABS, ("Notes", "Dictation", "Recovery", "Settings"), strict=True):
            btn = button(text, "tab", checkable=True)
            btn.clicked.connect(self.safe(self.show_tab, name))
            group.addButton(btn)
            self.tab_buttons[name] = btn
            bar.addWidget(btn)
            if name == "recovery":
                self.recovery_badge = label("0", "badge")
                self.recovery_badge.hide()
                bar.addWidget(self.recovery_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        bar.addStretch(1)
        search_key = label("Ctrl+K", "kbd")
        search_text = label("Search")
        search_icon = label()
        search_icon.setPixmap(icon("search").pixmap(14, 14))
        self.btn_search = LayoutButton("pill", search_icon, search_text, search_key, tip="Search notes")
        self.btn_search.clicked.connect(self.safe(self.focus_search))
        bar.addWidget(self.btn_search)
        self.chip_dot = dot("offline")
        self.chip_state = label("Connecting…", name="chipState")
        self.chip_key = label("Ctrl+Alt+D", "kbd")
        self.btn_dictate = LayoutButton("chip", self.chip_dot, self.chip_state, self.chip_key,
                                        tip="Start or stop dictation")
        self.btn_dictate.clicked.connect(self.safe(self.dictation_action))
        bar.addSpacing(6)
        bar.addWidget(self.btn_dictate)
        top.setLayout(bar)
        top.setFixedHeight(46)
        col.addWidget(top)

        self.stack = QStackedWidget()
        self.notes = NotesPage(self)
        self.quick = DictationPage(self)
        self.recovery = RecoveryPage(self)
        self.settings_page = SettingsPage(self)
        self.pages = {"notes": self.notes, "quick": self.quick, "recovery": self.recovery,
                      "settings": self.settings_page}
        for page in self.pages.values():
            self.stack.addWidget(page)
        col.addWidget(self.stack, 1)

        self.service_dot = dot("offline")
        self.connection = label("Connecting…")
        status = QWidget()
        status.setLayout(hbox(self.service_dot, self.connection, spacing=6, margins=(6, 0, 0, 0)))
        self.statusBar().addWidget(status)
        self.statusBar().setSizeGripEnabled(False)
        self.toast = Toast(central)

        for keys, handler in (("Ctrl+N", self.shortcut_new), ("Ctrl+S", self.shortcut_save),
                              ("Ctrl+K", self.focus_search), ("Ctrl+F", self.focus_search)):
            QShortcut(QKeySequence(keys), self, activated=self.safe(handler))

    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if self.toast.isVisible():
            self.toast.place()

    # ── plumbing ──────────────────────────────────────────────
    def call(self, rpc: str, /, **params):
        return self.client.call(rpc, **params)

    def run(self, fn, *args):
        """Run a UI action; failures become a message, never a crash or a leaked value."""
        try:
            return fn(*args)
        except AppError as exc:
            self.notice(exc.describe(), is_error=True)
        except Exception:
            # UI exceptions cannot include raw provider URLs, credentials or note text.
            log_exception(self.paths)
            self.notice("Something went wrong; details are in state/gui.log", is_error=True)
        return None

    def safe(self, fn, *args):
        """Slot that ignores the signal's own arguments."""
        return lambda *_: self.run(fn, *args)

    def safe_text(self, fn):
        """Slot that passes the signal's arguments through."""
        return lambda *a: self.run(fn, *a)

    def notice(self, message: str, *, is_error: bool = False):
        self.toast.show_message(message, is_error=is_error)

    def confirm(self, title: str, text: str, action: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, title, text, parent=self)
        ok = box.addButton(action, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is ok

    @property
    def realtime(self) -> bool:
        return self.settings.get("stt", {}).get("engine") == "realtime"

    def preset_name(self, preset_id: str) -> str:
        return next((x["name"] for x in self.presets if x["id"] == preset_id), preset_id)

    # ── data shared by pages ──────────────────────────────────
    def initial_load(self) -> bool:
        """Load everything that needs the service; retried by the poller while it is offline."""
        try:
            self.refresh_presets()
            self.refresh_folders()
            self.settings_page.load()
            self.notes.refresh_notes()
            self.notes.ensure_note()
        except AppError:
            return False
        self.loaded = True
        if self.current_tab != "notes":
            self.show_tab(self.current_tab)
        return True

    def refresh_presets(self):
        self.presets = self.call("presets.list")
        self.notes.set_presets(self.presets)
        self.quick.set_presets(self.presets)
        self.settings_page.set_presets(self.presets)

    def refresh_folders(self):
        self.folders = self.call("folders.list")
        self.notes.set_folders(self.folders)

    def settings_loaded(self, settings: dict):
        self.settings = settings
        self.last_key = None  # the flow may have changed the state hints
        self.quick.render_live_mode(settings["stt"])
        self.live_mode_changed.emit(settings["stt"])

    def set_live_mode(self, on: bool):
        """Quick switch for live transcription; saved immediately, like the Settings page."""
        stt = self.settings.get("stt", {})
        if on and not stt.get("realtime_model"):
            self.quick.render_live_mode(stt)
            self.show_tab("settings")
            self.settings_page.show_section("stt")
            self.settings_page.stt_realtime_model.setFocus()
            return self.notice("Enter the live model your server offers (for example asr-realtime), then Save",
                               is_error=True)
        result = self.call("config.save", changes={"stt": {"engine": "realtime" if on else "batch"}}, secrets={})
        if self.settings_page.dirty:
            # Keep the user's unsaved edits on the Settings page; only mirror this one field.
            self.settings_page.loading = True
            from .widgets import combo_set
            combo_set(self.settings_page.stt_engine, "realtime" if on else "batch")
            self.settings_page.loading = False
            self.settings_loaded(result["settings"])
        else:
            self.settings_page.load()
        self.notice("Live transcription on — words appear while you speak" if on
                    else "Live transcription off — text appears when you stop")

    def hotkey_changed(self):
        self.last_hotkey = None  # re-render shortcut status and hints on the next poll

    def flush_all(self) -> bool:
        return self.notes.flush() and self.quick.flush()

    # ── navigation ────────────────────────────────────────────
    def show_tab(self, tab: str):
        if tab not in TABS or not self.flush_all():
            return
        self.current_tab = tab
        self.tab_buttons[tab].setChecked(True)
        self.stack.setCurrentWidget(self.pages[tab])
        if not self.loaded:
            return
        if tab == "quick":
            self.quick.refresh(force=True)
        elif tab == "recovery":
            self.recovery.refresh()
        elif tab == "settings" and not self.settings_page.dirty:
            self.settings_page.load()

    def focus_search(self):
        self.show_tab("notes")
        self.notes.focus_search()

    def shortcut_new(self):
        self.show_tab("notes")
        self.notes.new_note()

    def shortcut_save(self):
        if self.current_tab == "settings":
            self.settings_page.save()
        elif self.current_tab == "notes":
            self.notes.checkpoint()

    def dictation_action(self):
        action = self.view.get("action")
        if action == "start":
            if self.quick.flush():
                self.call("capture.start", mode="quick")
        elif action == "stop":
            self.call("capture.stop")
        elif action == "deliver":
            self.quick.deliver()
        elif action == "recovery":
            self.show_tab("recovery")
        self.poll()

    def activate(self, tab: str | None = None):
        """Bring the window forward (second launch, tray click)."""
        if tab:
            self.show_tab(tab)
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    # ── status polling ────────────────────────────────────────
    def poll(self):
        if self.fetching:
            return
        self.fetching = True
        want_live = self.last_state in p.LIVE_STATES and self.realtime

        def fetch():
            try:
                status = self.client.call("status", _timeout=3)
            except AppError:
                return None, None
            live = None
            if want_live and status["state"] in p.LIVE_STATES:
                try:
                    live = self.client.call("live.get", _timeout=2).get("text")
                except AppError:
                    pass
            return status, live

        def done(result, error):
            self.fetching = False
            status, live = result if error is None else (None, None)
            self.run(self.apply_status, status, live)
        background(fetch, done, name="dictation-ui-poll")
        # Poll faster while audio is being captured or transcribed so live text feels live.
        self.poll_timer.setInterval(250 if self.last_state in p.LIVE_STATES else 700)

    def apply_status(self, status: dict | None, live: str | None = None):
        self.last_status = status
        if status is None:
            self._render_view(p.status_view(None))
            self.connection.setText("Background service not running")
            set_prop(self.service_dot, "look", "offline")
            return
        if not self.loaded and not self.initial_load():
            return
        self.connection.setText("Background service running")
        set_prop(self.service_dot, "look", "idle")
        hotkey = status.get("hotkey") or ""
        if hotkey != self.last_hotkey:
            self.last_hotkey = hotkey
            self.active_key = p.shortcut_from_status(hotkey) or self.settings.get("quick", {}).get(
                "shortcut", "Ctrl+Alt+D")
            self.chip_key.setText(self.active_key)
            self.quick.set_key(self.active_key)
            self.settings_page.render_hotkey(hotkey)
            self.last_key = None  # hints embed the key
        count = int(status.get("recovery_count") or 0)
        if count != self.last_recovery:
            self.last_recovery = count
            self.recovery_badge.setText(str(count))
            self.recovery_badge.setVisible(count > 0)
            if self.current_tab == "recovery":
                self.recovery.refresh()
        flow = p.flow(self.settings["quick"]) if self.settings else "review"
        key = (status["state"], status.get("error"), status.get("delivery"), status.get("mode"), flow)
        if key != self.last_key:
            self.last_key = key
            self._render_view(p.status_view(status, flow_name=flow, key=self.active_key))
            if status["state"] == "IDLE" and self.notes.selected_note and self.current_tab == "notes":
                self.notes.refresh_recordings()
        self.notes.render_status(status)
        self.notes.render_live(status, live)
        if self.current_tab == "quick":
            if not self.quick.dirty:
                self.quick.refresh()
            if status["state"] == "RECORDING" and live:
                self.quick.show_live(live)
        self.notes.poll_job()
        self.quick.poll_job()
        if (self.current_tab == "notes" and not self.notes.dirty
                and time.monotonic() - self.last_note_refresh > 3):
            self.last_note_refresh = time.monotonic()
            self.notes.refresh_if_changed()

    def _render_view(self, view: dict):
        self.view = view
        self.last_state = view["state"]
        set_prop(self.chip_dot, "look", view["look"])
        self.chip_state.setText(view["title"])
        self.btn_dictate.setToolTip(f"{view['label']} — {view['hint']}")
        self.btn_dictate.setEnabled(view["action"] is not None)
        self.btn_dictate.updateGeometry()
        self.quick.render_view(view)
        self.view_changed.emit(view)

    # ── closing ───────────────────────────────────────────────
    def closeEvent(self, event):  # noqa: N802 - Qt API
        if not self.flush_all():
            answer = QMessageBox.question(
                self, "Unsaved text", "Your latest edit could not be saved. Close anyway and lose it?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Discard:
                event.ignore()
                return
        if self.hide_on_close and not self.quitting:
            # Classic tray app: the window hides; dictation keeps working in the background service.
            event.ignore()
            self.hide()
            return
        self.poll_timer.stop()
        event.accept()
