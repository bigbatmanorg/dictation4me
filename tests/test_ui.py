"""Qt notebook driven offscreen against an in-process engine.

These check wiring and behaviour of the real widgets. They are not native desktop
acceptance tests: focus, global shortcuts, paste, IME and screen readers need a
real session (see qualification/).
"""
from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from dictation4me.engine import Engine  # noqa: E402
from dictation4me.errors import AppError  # noqa: E402
from dictation4me.ui import presentation  # noqa: E402
from dictation4me.ui.app import create_application  # noqa: E402
from dictation4me.ui.widgets import combo_set  # noqa: E402
from dictation4me.ui.window import MainWindow  # noqa: E402


class EngineClient:
    """Routes RPC straight into an engine (same validation, no socket)."""

    def __init__(self, engine):
        self.engine = engine
        self.offline = False

    def call(self, rpc, /, _timeout=10, **params):
        if self.offline:
            raise AppError("SERVICE_UNAVAILABLE", "offline")
        return self.engine.handle(rpc, params)


@pytest.fixture(scope="session")
def qapp():
    return create_application(["dictation4me-test"])


@pytest.fixture
def ui(qapp, app_paths, monkeypatch):
    import dictation4me.desktop
    monkeypatch.setattr(dictation4me.desktop, "notify", lambda _: None)
    engine = Engine(app_paths)
    client = EngineClient(engine)
    window = MainWindow(client, app_paths, poll=False)
    window.confirm = lambda *a: True
    window.apply_status(engine.status())
    try:
        yield engine, window, client
    finally:
        window.hide_on_close = False
        window.close()
        window.deleteLater()
        QApplication.processEvents()
        engine.close()


def type_into(widget, text):
    widget.setFocus()
    widget.selectAll()
    QTest.keyClicks(widget, text)


def test_initial_notebook_is_writable_and_autosaves(ui):
    engine, win, _ = ui
    notes = win.notes
    assert notes.selected_note
    assert engine.store.integrity()["notes"] == 1
    notes.editor.setPlainText("My first saved idea — **important**")
    assert notes.dirty and notes.save_status.text() == "Saving…"
    QTest.qWait(900)  # the autosave timer fires on its own
    assert not notes.dirty
    note = engine.store.get_note(notes.selected_note)
    assert note["content_md"] == "My first saved idea — **important**"
    assert notes.note_seq == 1 and notes.save_status.text() == "Saved"
    notes.toggle_preview()
    assert notes.preview.isVisibleTo(win) and not notes.editor.isVisibleTo(win)
    assert "<strong>important</strong>" in notes.preview.toHtml() or "important" in notes.preview.toPlainText()


def test_metadata_and_list_navigation(ui):
    engine, win, _ = ui
    notes = win.notes
    original = notes.selected_note
    notes.new_note()
    another = notes.selected_note
    assert original != another
    type_into(notes.title, "Design & research")
    notes.title.editingFinished.emit()
    notes.tags.setText("architecture, local-first")
    notes.tags.editingFinished.emit()
    saved = engine.store.get_note(another)
    assert saved["title"] == "Design & research"
    assert saved["tags"] == ["architecture", "local-first"]
    item = next(notes.note_list.item(i) for i in range(notes.note_list.count())
                if notes.note_list.item(i).data(Qt.ItemDataRole.UserRole) == original)
    notes.note_list.itemClicked.emit(item)
    assert notes.selected_note == original
    titles = [notes.note_list.item(i).toolTip() for i in range(notes.note_list.count())]
    assert "Design & research" in titles


def test_unsaved_text_survives_failed_save(ui):
    engine, win, client = ui
    notes = win.notes
    notes.editor.setPlainText("keep me")
    client.offline = True
    assert notes.flush() is False
    assert notes.dirty and notes.editor.toPlainText() == "keep me"
    assert "Not saved" in notes.save_status.text()
    client.offline = False
    assert notes.flush() is True
    assert engine.store.get_note(notes.selected_note)["content_md"] == "keep me"


def test_configure_provider_without_secret(ui):
    engine, win, _ = ui
    win.show_tab("settings")
    page = win.settings_page
    type_into(page.stt.model, "test-speech-model")
    type_into(page.ai.model, "test-writing-model")
    type_into(page.ai.url, "http://localhost:4000/v1")
    assert page.dirty and page.dirty_label.isVisibleTo(win)
    page.btn_save.click()
    assert engine.settings["stt"]["model"] == "test-speech-model"
    assert engine.settings["ai"]["model"] == "test-writing-model"
    assert "test-writing-model" in win.paths.config_file.read_text("utf-8")
    assert "Settings saved" in win.toast.text()
    assert not page.dirty


def test_settings_revert_and_section_jump(ui):
    engine, win, _ = ui
    win.show_tab("settings")
    page = win.settings_page
    type_into(page.ai.model, "m2")
    assert page.dirty
    page.btn_revert.click()
    assert page.ai.model.text() == "" and not page.dirty
    page.show_section("behaviour")
    assert page.tree.currentItem().data(Qt.ItemDataRole.UserRole) == "behaviour"


def test_invalid_settings_show_inline_error(ui):
    engine, win, _ = ui
    win.show_tab("settings")
    page = win.settings_page
    type_into(page.shortcut, "Hyper+L")
    page.btn_save.click()
    assert page.feedback.text().startswith("Not saved")
    assert engine.settings["quick"]["shortcut"] == "Ctrl+Alt+D"


def test_flow_setting_round_trip(ui):
    engine, win, _ = ui
    win.show_tab("settings")
    page = win.settings_page
    combo_set(page.flow, "paste")
    page.save()
    assert engine.settings["quick"]["auto_deliver"] is True
    assert engine.settings["quick"]["output_mode"] == "attempt-paste"
    assert page.paste_box.isVisibleTo(win)


def test_delete_note_requires_trash_and_confirmation(ui):
    engine, win, _ = ui
    notes = win.notes
    ident = notes.selected_note
    notes.ask_delete(ident)
    assert engine.store.get_note(ident)  # not in Trash yet
    notes.change_flag("trashed")
    assert notes.trash_banner.isVisibleTo(win)
    win.confirm = lambda *a: False
    notes.ask_delete(ident)
    assert engine.store.get_note(ident)
    win.confirm = lambda *a: True
    notes.ask_delete(ident)
    assert notes.selected_note != ident
    assert engine.store.integrity()["foreign_keys"] == 0


def test_keyboard_shortcuts(ui):
    engine, win, _ = ui
    win.show()
    win.activateWindow()
    previous = win.notes.selected_note
    win.shortcut_new()
    assert win.notes.selected_note != previous
    win.notes.editor.setPlainText("Edited from shortcut")
    win.shortcut_save()
    assert engine.store.get_note(win.notes.selected_note)["content_md"] == "Edited from shortcut"
    win.show_tab("quick")
    win.focus_search()
    assert win.current_tab == "notes"


def test_dictation_chip_and_page_follow_service_state(ui):
    engine, win, _ = ui
    assert win.chip_state.text() == "Ready"
    assert win.chip_dot.property("look") == "idle"
    status = dict(engine.status(), state="RECORDING", mode="quick")
    win.apply_status(status)
    assert win.quick.btn_primary.text() == "Stop & transcribe"
    assert win.quick.status_line.property("look") == "recording"
    assert not win.quick.btn_cancel.isHidden()
    win.apply_status(dict(status, state="TRANSCRIBING"))
    assert not win.quick.btn_primary.isEnabled()
    win.apply_status(dict(status, state="READY"))
    assert win.quick.btn_primary.text() == "Copy to clipboard" and win.quick.btn_primary.isEnabled()
    win.apply_status(None)
    assert win.chip_dot.property("look") == "offline"
    assert "not running" in win.connection.text()


def test_failed_paste_is_not_reported_as_pasted(ui):
    engine, win, _ = ui
    win.settings["quick"].update(auto_deliver=True, output_mode="attempt-paste")
    base = dict(engine.status(), state="RECOVERABLE_RESULT")
    win.apply_status(dict(base, delivery="blocked"))
    assert win.chip_state.text() == "Copied"
    assert "Ctrl+V" in win.quick.detail.text()
    win.apply_status(dict(base, delivery="sent"))
    assert win.chip_state.text() == "Pasted"


def test_scope_buttons_and_recovery_empty_state(ui):
    engine, win, _ = ui
    win.notes.scope_buttons["trash"].click()
    assert win.notes.scope == "trash"
    assert win.notes.note_list.item(0).text() == "Trash is empty."
    win.show_tab("recovery")
    assert win.recovery.count == 0


@pytest.mark.parametrize("action", ["current", "alternative", "new-note"])
def test_ai_proposal_actions(ui, action):
    engine, win, _ = ui
    notes = win.notes
    engine.ai = lambda src, cfg, preset: "REWRITTEN " + src
    notes.editor.setPlainText("hello world")
    assert notes.flush()
    original = notes.selected_note
    combo_set(notes.preset_select, win.presets[0]["id"])
    notes.btn_transform.click()
    for _ in range(200):
        notes.poll_job()
        if not notes.pending_job:
            break
        time.sleep(.01)
    assert notes.selected_proposal and notes.rail.isVisibleTo(win)
    {"current": notes.btn_accept_current, "alternative": notes.btn_accept_alternative,
     "new-note": notes.btn_accept_new}[action].click()
    assert "went wrong" not in win.toast.text()
    if action == "current":
        assert engine.store.get_note(original)["content_md"] == "REWRITTEN hello world"
        assert notes.editor.toPlainText() == "REWRITTEN hello world"
    elif action == "alternative":
        assert engine.store.get_note(original)["content_md"] == "hello world"
    else:
        assert notes.selected_note != original
        assert engine.store.get_note(notes.selected_note)["content_md"] == "REWRITTEN hello world"


def test_voice_note_live_strip(ui):
    engine, win, _ = ui
    win.settings["stt"]["engine"] = "realtime"
    status = dict(engine.status(), state="RECORDING", mode="note")
    win.notes.render_status(status)
    win.notes.render_live(status, " hello  live words")
    assert win.notes.live.isVisibleTo(win)
    assert win.notes.live_text.text() == "hello live words"
    assert win.notes.btn_stop.isVisibleTo(win) and not win.notes.btn_record.isVisibleTo(win)
    win.notes.render_live(dict(status, state="TRANSCRIBING"), None)
    assert win.notes.live_state.text() == "Finishing…"
    win.notes.render_live(dict(status, state="IDLE", mode=None), None)
    assert not win.notes.live.isVisibleTo(win)


def test_quick_dictation_from_button_to_note(qapp, app_paths, monkeypatch):
    from test_engine import FakeDesktop, FakeRecorder

    import dictation4me.desktop
    monkeypatch.setattr(dictation4me.desktop, "notify", lambda _: None)
    backend = FakeDesktop()
    engine = Engine(app_paths, recorder_type=FakeRecorder,
                    stt=lambda path, cfg: {"text": "Spoken text", "language": "en"},
                    clipboard_factory=lambda: backend)
    win = MainWindow(EngineClient(engine), app_paths, initial_tab="quick", poll=False)

    def settle(state):
        for _ in range(300):
            if engine.status()["state"] == state:
                break
            time.sleep(.01)
        win.apply_status(engine.status())
    try:
        win.apply_status(engine.status())
        win.quick.btn_primary.click()          # start
        settle("RECORDING")
        assert win.chip_state.text() == "Recording…"
        win.quick.btn_primary.click()          # stop & transcribe
        settle("READY")
        assert win.quick.editor.toPlainText() == "Spoken text"
        win.quick.editor.setPlainText("Spoken text, fixed")
        win.quick.btn_primary.click()          # copy to clipboard (flushes the edit first)
        assert backend.content == "Spoken text, fixed"
        win.quick.btn_promote.click()
        assert win.current_tab == "notes"
        assert engine.store.get_note(win.notes.selected_note)["content_md"] == "Spoken text, fixed"
    finally:
        win.close()
        engine.close()


def test_window_starts_offline_and_recovers(qapp, app_paths, monkeypatch):
    import dictation4me.desktop
    monkeypatch.setattr(dictation4me.desktop, "notify", lambda _: None)
    engine = Engine(app_paths)
    client = EngineClient(engine)
    client.offline = True
    window = MainWindow(client, app_paths, poll=False)
    try:
        assert not window.loaded
        window.apply_status(None)
        assert window.chip_state.text() == "Service stopped"
        client.offline = False
        window.apply_status(engine.status())
        assert window.loaded and window.notes.selected_note
    finally:
        window.close()
        engine.close()


def test_close_hides_to_tray_and_flushes(ui):
    engine, win, _ = ui
    win.hide_on_close = True
    win.show()
    win.notes.editor.setPlainText("saved on close")
    win.close()
    assert not win.isVisible()
    assert engine.store.get_note(win.notes.selected_note)["content_md"] == "saved on close"


def test_presentation_rules():
    assert presentation.shortcut_from_status("registered: Ctrl+Alt+D") == "Ctrl+Alt+D"
    assert presentation.status_view(None)["action"] is None
    view = presentation.status_view({"state": "RECORDING", "mode": "quick"}, flow_name="paste", key="F9")
    assert view["label"] == "Stop & paste" and "F9" in view["hint"]
    assert presentation.plain("# Title\n- **bold** [link](x)") == "Title bold link"
    assert presentation.words("one") == "1 word"


def test_second_launch_is_forwarded_even_from_a_deep_profile(qapp, tmp_path, monkeypatch):
    import subprocess
    import sys

    from dictation4me.paths import Paths
    from dictation4me.ui.app import SingleInstance
    deep = tmp_path / ("very-long-folder-name-" * 5) / "profile"
    monkeypatch.setenv("DICTATION4ME_HOME", str(deep))
    paths = Paths.discover()
    received = []
    first = SingleInstance(paths)
    assert first.listen(received.append)
    # A real second launch is another process (also: PySide keeps the GIL in blocking waits).
    code = ("import sys; from dictation4me.paths import Paths; from dictation4me.ui.app import SingleInstance;"
            "from PySide6.QtCore import QCoreApplication; app = QCoreApplication([]);"
            "sys.exit(0 if SingleInstance(Paths.discover()).forward('show:settings') else 3)")
    second = subprocess.Popen([sys.executable, "-c", code], env={**os.environ, "DICTATION4ME_HOME": str(deep)})
    for _ in range(1500):
        QApplication.processEvents()
        if second.poll() is not None and received:
            break
        time.sleep(.01)
    assert received == ["show:settings"]
    assert second.wait(10) == 0  # the second launch exits only after the window confirmed
    first.server.close()


def test_live_transcription_switch(ui):
    engine, win, _ = ui
    quick = win.quick
    # No live model yet: the switch does not turn on and Settings opens at the field.
    quick.live_toggle.click()
    assert not quick.live_toggle.isChecked()
    assert engine.settings["stt"]["engine"] == "batch"
    assert win.current_tab == "settings"
    page = win.settings_page
    page.stt_realtime_model.setText("asr-realtime")
    assert "Live mode is off" in page.live_hint.text()
    page.save()
    win.show_tab("quick")
    assert "ready" in quick.live_info.text()
    quick.live_toggle.click()
    assert engine.settings["stt"]["engine"] == "realtime"
    assert quick.live_toggle.isChecked() and win.realtime
    assert "Live mode on" in page.live_hint.text()
    from dictation4me.ui.widgets import combo_value
    assert combo_value(page.stt_engine) == "realtime"
    quick.live_toggle.click()
    assert engine.settings["stt"]["engine"] == "batch"


def test_error_description_has_single_full_stop():
    from dictation4me.errors import Busy
    assert ".. " not in Busy().describe()


def test_live_window_keeps_newest_words_in_view(qapp):
    from dictation4me.ui.live import LiveWindow

    class NoService:
        def call(self, *a, **k):
            raise AppError("SERVICE_UNAVAILABLE", "offline")
    window = LiveWindow(NoService())
    window.timer.stop()
    window.show()
    QApplication.processEvents()
    long_text = " ".join(f"word{i}" for i in range(150)) + " NEWEST"
    window.render({"state": "RECORDING", "text": long_text, "shortcut": "F9", "flow": "review"})
    QApplication.processEvents()
    bar = window.text.verticalScrollBar()
    assert bar.maximum() > 0 and bar.value() == bar.maximum()  # scrolled to the newest words
    assert window.text.toPlainText().endswith("NEWEST")
    window.render({"state": "RECORDING", "text": long_text + " more", "stalled": True, "shortcut": "F9"})
    assert window.state.text() == "Live text paused"
    window.timer.stop()
    window.hide()
