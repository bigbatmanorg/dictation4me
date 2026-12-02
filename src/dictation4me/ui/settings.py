"""Settings: one scrolling page with a section tree, saved explicitly with a save bar."""
from __future__ import annotations

import re
import sys
import time
import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..errors import HINTS, AppError
from . import presentation as p
from .client import background
from .widgets import Fold, button, combo_fill, combo_set, combo_value, hbox, label, set_prop

LINUX = sys.platform.startswith("linux")

# (key, label, indent)
SECTIONS = (("stt", "Speech-to-text", False), ("ai", "AI writing", False),
            ("shortcut", "Shortcut", False), ("behaviour", "Behaviour", False),
            ("microphone", "Microphone", False), ("presets", "AI presets", False),
            ("privacy", "Privacy & data", False))
KEY_SOURCES = (("none", "Not needed"), ("environment", "Environment variable"), ("keyring", "System keyring"))


def form() -> QFormLayout:
    layout = QFormLayout()
    layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    layout.setHorizontalSpacing(14)
    layout.setVerticalSpacing(8)
    layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return layout


def add(layout: QFormLayout, text: str, widget: QWidget) -> None:
    """Form row with a fixed-width label so every section lines up."""
    caption = label(text)
    caption.setFixedWidth(170)
    caption.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    layout.addRow(caption, widget)


def status_row(text_label, *buttons) -> QHBoxLayout:
    row = hbox(text_label, *buttons)
    row.setStretch(0, 1)
    return row


def combo(items) -> QComboBox:
    widget = QComboBox()
    for value, text in items:
        widget.addItem(text, value)
    return widget


class ProviderFields:
    def __init__(self, page: SettingsPage, section: str, url_hint: str, model_hint: str):
        self.section = section
        self.url = QLineEdit()
        self.url.setPlaceholderText(url_hint)
        self.model = QLineEdit()
        self.model.setPlaceholderText(model_hint)
        self.source = combo(KEY_SOURCES)
        self.ref = QLineEdit()
        self.ref.setPlaceholderText("OPENAI_API_KEY")
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.secret.setPlaceholderText("leave empty to keep the current key")
        self.path = QLineEdit()
        self.cred_status = label("Key status unknown", wrap=True)
        self.btn_import = button("Move key to keyring", "link")
        self.btn_import.hide()
        self.btn_import.clicked.connect(page.win.safe(page.import_key, section))


class SettingsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.settings: dict = {}
        self.loading = False
        self.dirty = False
        self.anchors: dict[str, QWidget] = {}
        self._build()

    # ── layout ────────────────────────────────────────────────
    def _build(self):
        w = self.win
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        main = QHBoxLayout()
        main.setSpacing(0)
        root.addLayout(main, 1)
        self.tree = QListWidget()
        self.tree.setObjectName("settingsTree")
        self.tree.setFixedWidth(190)
        for key, text, _ in SECTIONS:
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.tree.addItem(item)
        self.tree.itemClicked.connect(lambda item: self.show_section(item.data(Qt.ItemDataRole.UserRole)))
        main.addWidget(self.tree)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("pageBody")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(32, 20, 32, 40)
        column = QWidget()
        column.setMaximumWidth(760)
        col = QVBoxLayout(column)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        row = hbox(spacing=0)
        row.addWidget(column, 100)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        self.scroll.setWidget(body)
        main.addWidget(self.scroll, 1)
        col.addWidget(label("Settings", "h1"))

        # Speech-to-text
        self.stt = ProviderFields(self, "stt", "http://server:4000/v1", "whisper-1")
        self.stt_engine = combo((("batch", "After you stop — text appears when you finish"),
                                 ("realtime", "Live — words appear while you speak")))
        self.stt_realtime_model = QLineEdit()
        self.stt_realtime_model.setPlaceholderText("asr-realtime")
        self.stt_profile = combo((("minimal", "Basic"), ("openai-modern", "OpenAI JSON"),
                                  ("legacy-language", "With language hint")))
        self.stt_realtime_path = QLineEdit()
        self.live_hint = label("", "hint", wrap=True)
        self._section(col, "stt", "Speech-to-text")
        f = form()
        add(f, "Server URL", self.stt.url)
        add(f, "Model", self.stt.model)
        add(f, "Transcription", self.stt_engine)
        add(f, "Live model", self.stt_realtime_model)
        f.addRow("", self.live_hint)
        add(f, "API key", self.stt.source)
        add(f, "Variable / keyring name", self.stt.ref)
        add(f, "New key", self.stt.secret)
        col.addLayout(f)
        col.addLayout(status_row(self.stt.cred_status, self.stt.btn_import))
        adv = Fold("Advanced")
        inner = QWidget()
        af = form()
        add(af, "Endpoint path", self.stt.path)
        add(af, "Request format", self.stt_profile)
        add(af, "Realtime path", self.stt_realtime_path)
        inner.setLayout(af)
        adv.add(inner)
        col.addWidget(adv)
        self.btn_test_stt = button("Test with a WAV file…")
        self.btn_test_stt.clicked.connect(w.safe(self.test_stt))
        col.addLayout(hbox(self.btn_test_stt, None))

        # AI writing
        self.ai = ProviderFields(self, "ai", "http://server:4000/v1", "gpt-4o-mini")
        self._section(col, "ai", "AI writing")
        f = form()
        add(f, "Server URL", self.ai.url)
        add(f, "Model", self.ai.model)
        add(f, "API key", self.ai.source)
        add(f, "Variable / keyring name", self.ai.ref)
        add(f, "New key", self.ai.secret)
        col.addLayout(f)
        col.addLayout(status_row(self.ai.cred_status, self.ai.btn_import))
        adv = Fold("Advanced")
        inner = QWidget()
        af = form()
        add(af, "Endpoint path", self.ai.path)
        inner.setLayout(af)
        adv.add(inner)
        col.addWidget(adv)
        self.btn_test_ai = button("Test connection")
        self.btn_test_ai.clicked.connect(w.safe(self.test_ai))
        col.addLayout(hbox(self.btn_test_ai, None))
        self.remote_approved = QCheckBox("Allow sending audio and text to internet servers "
                                         "(home-network servers never need this)")
        col.addWidget(self.remote_approved)

        # Shortcut
        self._section(col, "shortcut", "Shortcut")
        self.hotkey_keycap = label("—", "kbd")
        self.hotkey_status = label("Checking…", "muted", wrap=True)
        shortcut_row = hbox(label("Active now"), self.hotkey_keycap, self.hotkey_status, spacing=8)
        shortcut_row.setStretch(2, 1)
        col.addLayout(shortcut_row)
        self.shortcut = QLineEdit()
        self.shortcut.setPlaceholderText("Ctrl+Alt+D")
        f = form()
        add(f, "Preferred shortcut", self.shortcut)
        col.addLayout(f)
        col.addWidget(label("On KDE you confirm the key once; afterwards change it in System Settings › Keyboard › "
                            "Shortcuts › Dictation4me." if LINUX else
                            "The shortcut works in every app except windows running as administrator.",
                            "hint", wrap=True))

        # Behaviour
        self._section(col, "behaviour", "Behaviour")
        self.flow = combo((("paste", "Stop, then type the text into the active app"),
                           ("copy", "Stop, then copy to the clipboard"),
                           ("review", "Stop; press again to copy (review first)")))
        self.paste_keys = combo((("Ctrl+V", "Ctrl+V"), ("Ctrl+Shift+V", "Ctrl+Shift+V (terminals)"),
                                 ("Shift+Insert", "Shift+Insert")))
        self.auto_preset = QComboBox()
        f = form()
        add(f, "Second press", self.flow)
        add(f, "Paste keys", self.paste_keys)
        add(f, "Automatic rewrite", self.auto_preset)
        col.addLayout(f)
        self.paste_box = QWidget()
        self.paste_status = label("Checking keyboard access…", wrap=True)
        self.btn_paste_setup = button("Allow automatic pasting…", "link")
        self.btn_paste_setup.clicked.connect(w.safe(self.setup_paste))
        self.paste_box.setLayout(status_row(self.paste_status, self.btn_paste_setup))
        col.addWidget(self.paste_box)
        self.live_window = QCheckBox("Show the live transcript window while dictating (live mode)")
        col.addWidget(self.live_window)
        self.unsafe_wayland = QCheckBox("Fall back to ydotool when the desktop portal is unavailable "
                                        "(needs ydotoold)")
        self.unsafe_wayland.setVisible(LINUX)
        col.addWidget(self.unsafe_wayland)

        # Microphone
        self._section(col, "microphone", "Microphone")
        self.audio_device = QComboBox()
        f = form()
        add(f, "Input device", self.audio_device)
        col.addLayout(f)

        # Presets (saved immediately, not part of the save bar)
        self._section(col, "presets", "AI presets")
        self.preset_choice = QComboBox()
        self.preset_choice.activated.connect(w.safe_text(lambda _i: self.load_preset_editor()))
        self.preset_name = QLineEdit()
        self.preset_name.setPlaceholderText("Polite email")
        self.preset_prompt = QPlainTextEdit()
        self.preset_prompt.setPlaceholderText("How should the text be rewritten?")
        self.preset_prompt.setFixedHeight(110)
        f = form()
        add(f, "Preset", self.preset_choice)
        add(f, "Name", self.preset_name)
        add(f, "Instruction", self.preset_prompt)
        col.addLayout(f)
        save_preset = button("Save preset", "primary")
        save_preset.clicked.connect(w.safe(self.save_preset))
        new_preset = button("New")
        new_preset.clicked.connect(w.safe(self.new_preset))
        delete_preset = button("Delete", "danger")
        delete_preset.clicked.connect(w.safe(self.delete_preset))
        col.addLayout(hbox(save_preset, new_preset, delete_preset, None))

        # Privacy
        self._section(col, "privacy", "Privacy & data")
        self.retention = combo((("24", "24 hours"), ("168", "7 days"), ("0", "until cleanup"), ("-1", "forever")))
        f = form()
        add(f, "Keep quick dictations", self.retention)
        col.addLayout(f)
        self.retain_audio = QCheckBox("Keep audio of successful quick dictations")
        col.addWidget(self.retain_audio)
        col.addWidget(label("Failed recordings stay in Recovery; notes are never deleted automatically.", "hint"))
        col.addSpacing(8)
        col.addWidget(label("About", "h3"))
        self.about = form()
        col.addLayout(self.about)

        # Save bar
        bar = QFrame()
        bar.setObjectName("savebar")
        self.feedback = label("", wrap=True)
        self.dirty_label = label("Unsaved changes", "reason")
        self.dirty_label.hide()
        self.btn_revert = button("Discard", "link")
        self.btn_revert.hide()
        self.btn_revert.clicked.connect(w.safe(self.revert))
        self.btn_save = button("Save", "primary")
        self.btn_save.clicked.connect(w.safe(self.save))
        bar.setLayout(hbox(self.feedback, None, self.dirty_label, self.btn_revert, self.btn_save,
                           spacing=10, margins=(16, 8, 16, 8)))
        root.addWidget(bar)

        self.stt_engine.currentIndexChanged.connect(lambda _i: self.update_live_hint())
        self.stt_realtime_model.textChanged.connect(lambda _t: self.update_live_hint())
        for widget in self._fields():
            if isinstance(widget, QLineEdit):
                widget.textEdited.connect(self.mark_dirty)
            elif isinstance(widget, QComboBox):
                widget.activated.connect(self.mark_dirty)
            elif isinstance(widget, QCheckBox):
                widget.clicked.connect(self.mark_dirty)

    def _section(self, layout: QVBoxLayout, key: str, title: str):
        layout.addSpacing(10)
        heading = label(title, "h2")
        self.anchors[key] = heading
        layout.addWidget(heading)

    def _fields(self):
        for prov in (self.stt, self.ai):
            yield from (prov.url, prov.model, prov.source, prov.ref, prov.secret, prov.path)
        yield from (self.stt_engine, self.stt_realtime_model, self.stt_profile, self.stt_realtime_path,
                    self.remote_approved, self.shortcut, self.flow, self.paste_keys, self.auto_preset,
                    self.live_window, self.unsafe_wayland, self.audio_device, self.retention, self.retain_audio)

    def update_live_hint(self):
        live = combo_value(self.stt_engine) == "realtime"
        model = self.stt_realtime_model.text().strip()
        self.stt_realtime_model.setEnabled(live)
        self.stt_realtime_path.setEnabled(live)
        if live and not model:
            text, status = "Enter the live (realtime) model your server offers, e.g. asr-realtime.", "bad"
        elif live:
            text, status = (f"Live mode on: while you speak, {model} streams your words to the live window. "
                            "The recording is still saved, and the normal model takes over if the stream "
                            "fails."), "ok"
        elif model:
            text, status = (f"Live mode is off, so {model} is not used. Choose “Live” above to see words "
                            "while you speak."), "bad"
        else:
            text, status = "Choose “Live” to see your words while you speak (needs a realtime model).", ""
        self.live_hint.setText(text)
        set_prop(self.live_hint, "status", status)

    def show_section(self, key: str):
        anchor = self.anchors.get(key)
        if anchor is None:
            return
        for i in range(self.tree.count()):
            if self.tree.item(i).data(Qt.ItemDataRole.UserRole) == key:
                self.tree.setCurrentRow(i)
        self.scroll.verticalScrollBar().setValue(max(0, anchor.mapTo(self.scroll.widget(), anchor.rect().topLeft()).y() - 12))

    # ── dirty tracking ────────────────────────────────────────
    def mark_dirty(self, *_):
        if self.loading or self.dirty:
            return
        self.dirty = True
        self.dirty_label.show()
        self.btn_revert.show()
        self.set_feedback("")

    def clear_dirty(self):
        self.dirty = False
        self.dirty_label.hide()
        self.btn_revert.hide()

    def set_feedback(self, message: str, *, is_error: bool = False):
        self.feedback.setText(message[:400])
        set_prop(self.feedback, "status", "error" if is_error else "")

    # ── load / save ───────────────────────────────────────────
    def set_presets(self, presets: list[dict]):
        combo_fill(self.preset_choice, [("", "New preset…")] + [(x["id"], x["name"]) for x in presets])
        combo_fill(self.auto_preset, [("", "Off (recommended)")] + [(x["id"], x["name"]) for x in presets])
        if self.settings:
            combo_set(self.auto_preset, self.settings["ai"]["automatic_quick_preset_id"])

    def load(self):
        self.settings = self.win.call("config.get")
        s = self.settings
        self.loading = True
        try:
            for prov in (self.stt, self.ai):
                cfg = s[prov.section]
                prov.url.setText(cfg["base_url"])
                prov.path.setText(cfg["path"])
                prov.model.setText(cfg["model"])
                combo_set(prov.source, cfg["key_source"])
                prov.ref.setText(cfg["key_reference"])
                prov.secret.clear()
            combo_set(self.stt_profile, s["stt"]["request_profile"])
            combo_set(self.stt_engine, s["stt"]["engine"])
            self.stt_realtime_model.setText(s["stt"]["realtime_model"])
            self.stt_realtime_path.setText(s["stt"]["realtime_path"])
            self.update_live_hint()
            self.live_window.setChecked(bool(s["quick"]["live_window"]))
            self.shortcut.setText(s["quick"]["shortcut"])
            combo_set(self.flow, p.flow(s["quick"]))
            combo_set(self.paste_keys, s["quick"]["paste_shortcut"])
            combo_set(self.auto_preset, s["ai"]["automatic_quick_preset_id"])
            combo_set(self.retention, str(s["quick"]["quick_text_retention_hours"]))
            self.unsafe_wayland.setChecked(bool(s["quick"]["paste_to_current_focus_unsafe_wayland"]))
            self.retain_audio.setChecked(s["quick"]["record_audio_success_retention"] == "keep")
            self.remote_approved.setChecked(bool(s["privacy"]["remote_provider_approved"]))
            try:
                devices = self.win.call("audio.devices")
            except AppError:
                devices = []
            combo_fill(self.audio_device, [("default", "System default")] +
                       [(str(d["id"]), d["name"]) for d in devices if d["name"] != "default"])
            combo_set(self.audio_device, str(s["audio"]["device"]))
        finally:
            self.loading = False
        self.win.settings_loaded(s)
        self.refresh_credentials()
        self.refresh_paste_status()
        self.render_about()
        self.clear_dirty()

    def refresh_credentials(self):
        try:
            status = self.win.call("credentials.status")
        except AppError:
            return
        for prov in (self.stt, self.ai):
            info = status[prov.section]
            if info["source"] == "none":
                text, ok = "No key is sent to this server.", True
            elif info["available"]:
                text, ok = "Key found: " + info["detail"].lower() + ".", True
            else:
                text, ok = ("Key not available to the background service: " + info["detail"] +
                            ". Fix: " + HINTS["SECRET"]), False
            if info["available"] and info["source"] == "environment":
                text += " It will be missing if the service starts at login — move it to the keyring."
                ok = False
            prov.cred_status.setText(text)
            set_prop(prov.cred_status, "status", "ok" if ok else "bad")
            prov.btn_import.setVisible(bool(info["can_import"]))

    def refresh_paste_status(self):
        pasting = self.settings["quick"]["output_mode"] == "attempt-paste"
        self.paste_box.setVisible(pasting)
        if not pasting:
            return
        try:
            info = self.win.call("paste.status")
        except AppError:
            return
        if not info["needs_permission"]:
            text, ok = "Pasting works without extra permission on this desktop.", True
        elif info["authorized"]:
            text, ok = "Keyboard access allowed — dictation is pasted automatically.", True
        else:
            text, ok = ("Not allowed yet. Click the button once and approve the KDE dialog, "
                        "so it never interrupts a dictation."), False
        if info.get("last_error") and not ok:
            text += " Last attempt: " + info["last_error"]
        self.paste_status.setText(text)
        set_prop(self.paste_status, "status", "ok" if ok else "bad")
        self.btn_paste_setup.setVisible(not ok)

    def render_hotkey(self, hotkey: str):
        self.hotkey_keycap.setText(p.shortcut_from_status(hotkey) or "Not active")
        self.hotkey_status.setText(p.describe_hotkey(hotkey))
        set_prop(self.hotkey_status, "status", "ok" if p.hotkey_healthy(hotkey) else "bad")

    def render_about(self):
        while self.about.rowCount():
            self.about.removeRow(0)
        status = self.win.last_status or {}
        for key, value in (("Version", status.get("version", "—")), ("Desktop", status.get("session", "—")),
                           ("Notes database", str(self.win.paths.database)),
                           ("Settings file", str(self.win.paths.config_file))):
            text = label(str(value), "muted", wrap=True)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            add(self.about, key, text)

    def revert(self):
        self.load()
        self.set_feedback("Changes discarded")

    def changes(self) -> tuple[dict, dict]:
        changes: dict = {}
        secrets: dict = {}
        for prov in (self.stt, self.ai):
            changes[prov.section] = {"base_url": prov.url.text().strip(), "path": prov.path.text().strip(),
                                     "model": prov.model.text().strip(), "key_source": combo_value(prov.source),
                                     "key_reference": prov.ref.text().strip()}
            if prov.secret.text():
                secrets[prov.section] = prov.secret.text()
        changes["stt"].update(request_profile=combo_value(self.stt_profile),
                              engine=combo_value(self.stt_engine) or "batch",
                              realtime_model=self.stt_realtime_model.text().strip(),
                              realtime_path=self.stt_realtime_path.text().strip() or "/realtime")
        changes["ai"]["automatic_quick_preset_id"] = combo_value(self.auto_preset)
        changes["audio"] = {"device": combo_value(self.audio_device) or "default"}
        changes["privacy"] = {"remote_provider_approved": self.remote_approved.isChecked()}
        changes["quick"] = {
            "record_audio_success_retention": "keep" if self.retain_audio.isChecked() else "delete_after_transcription",
            "shortcut": self.shortcut.text().strip(),
            **p.flow_settings(combo_value(self.flow)),
            "paste_shortcut": combo_value(self.paste_keys),
            "quick_text_retention_hours": int(combo_value(self.retention) or 24),
            "paste_to_current_focus_unsafe_wayland": self.unsafe_wayland.isChecked(),
            "live_window": self.live_window.isChecked()}
        return changes, secrets

    def save(self):
        changes, secrets = self.changes()
        try:
            result = self.win.call("config.save", changes=changes, secrets=secrets)
        except AppError as exc:
            # Nothing was written: the service validates the whole change set first.
            self.set_feedback(f"Not saved — {exc.describe()}", is_error=True)
            raise
        self.load()
        message = "Settings saved" + (" — shortcut updated" if result.get("shortcut_changed") else "")
        self.win.hotkey_changed()
        self.set_feedback(message + time.strftime(" at %H:%M"))
        self.win.notice(message)

    def import_key(self, section: str):
        self.win.call("credentials.import-env", provider=section)
        self.load()
        self.set_feedback("Key moved to the system keyring; it now works at login too")

    # ── long-running checks (off the UI thread) ───────────────
    def setup_paste(self):
        self.paste_status.setText("Waiting for you to approve the desktop dialog…")

        def done(_result, error):
            if isinstance(error, AppError):
                self.set_feedback(f"Keyboard access not granted: {error.describe()}", is_error=True)
            elif error is None:
                self.set_feedback("Automatic pasting is allowed")
            self.win.run(self.refresh_paste_status)
        background(lambda: self.win.call("paste.setup", _timeout=150), done, name="dictation-paste-setup")

    def test_ai(self):
        self.save()
        self.set_feedback("Testing the AI server…")

        def done(result, error):
            if error is None:
                self.set_feedback(f"AI server works — the model replied ({result.get('characters')} characters)")
            else:
                self.set_feedback(f"AI test failed: {_describe(error)}", is_error=True)
        background(lambda: self.win.call("provider.test-ai", _timeout=130), done, name="dictation-ai-test")

    def test_stt(self):
        self.save()
        # Explicit native picker; no file or recording is sent without this action.
        path, _ = QFileDialog.getOpenFileName(self, "Choose a short WAV recording to test", "",
                                              "WAV audio (*.wav)")
        if not path:
            return
        self.set_feedback("Testing speech-to-text…")

        def done(result, error):
            if error is None:
                self.set_feedback(f"Speech-to-text works — {result.get('characters')} characters transcribed")
            else:
                self.set_feedback(f"Speech-to-text test failed: {_describe(error)}", is_error=True)
        background(lambda: self.win.call("provider.test-stt", file=path, _timeout=130), done,
                   name="dictation-stt-test")

    # ── presets ───────────────────────────────────────────────
    def load_preset_editor(self):
        ident = combo_value(self.preset_choice)
        preset = next((x for x in self.win.presets if x["id"] == ident), None)
        self.preset_name.setText(preset["name"] if preset else "")
        self.preset_prompt.setPlainText(preset["instruction"] if preset else "")

    def new_preset(self):
        combo_set(self.preset_choice, "")
        self.preset_name.clear()
        self.preset_prompt.clear()
        self.preset_name.setFocus()

    def save_preset(self):
        name = self.preset_name.text().strip()
        instruction = self.preset_prompt.toPlainText().strip()
        if not name or not instruction:
            return self.win.notice("A preset needs a name and an instruction", is_error=True)
        ident = combo_value(self.preset_choice)
        if not ident:
            ident = (re.sub(r"[^a-z0-9-]", "-", name.lower().replace(" ", "-"))[:70].strip("-")
                     + "-" + uuid.uuid4().hex[:5])
        self.win.call("presets.save", preset={"id": ident, "name": name, "description": "Custom preset",
                                              "instruction": instruction, "preserve_language": True,
                                              "output_format": "markdown"})
        self.win.refresh_presets()
        combo_set(self.preset_choice, ident)
        self.win.notice(f"Preset “{name}” saved")

    def delete_preset(self):
        ident = combo_value(self.preset_choice)
        if ident:
            self.win.call("presets.delete", id=ident)
            self.win.refresh_presets()
            self.new_preset()
            self.win.notice("Preset deleted")


def _describe(error: BaseException) -> str:
    return error.describe() if isinstance(error, AppError) else "unexpected error (see state/gui.log)"
