"""Small always-on-top live transcript window, started by the service while dictating.

It must never take keyboard focus: the dictated text is pasted into whatever app
the user was typing in.
"""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFrame, QPlainTextEdit, QVBoxLayout, QWidget

from ..errors import AppError
from ..paths import Paths
from .client import ServiceClient, background
from .widgets import dot, hbox, label, set_prop

ACTIVE = ("RECORDING", "FINALIZING", "TRANSCRIBING", "TRANSFORMING")


class LiveWindow(QWidget):
    def __init__(self, client: ServiceClient):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.client = client
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle("Dictation4me — live")
        self.resize(560, 140)
        self.setMinimumSize(320, 100)
        panel = QFrame()
        panel.setObjectName("livePanel")
        panel.setStyleSheet("#livePanel { border: 1px solid rgba(157,183,255,66); border-radius: 10px; }")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)
        col = QVBoxLayout(panel)
        col.setContentsMargins(16, 12, 16, 14)
        self.dot = dot("recording")
        self.state = label("Listening", name="chipState")
        self.hint = label("", "muted")
        col.addLayout(hbox(self.dot, self.state, None, self.hint, spacing=8))
        # A QLabel clips overflowing lines at the bottom, hiding the newest words. A read-only
        # text view scrolled to the end keeps them visible; older lines move off the top.
        self.text = QPlainTextEdit()
        self.text.setObjectName("liveText")
        self.text.setReadOnly(True)
        self.text.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.text.setFrameShape(QFrame.Shape.NoFrame)
        self.text.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setStyleSheet("#liveText { background: transparent; border: none; padding: 0; }")
        self.text.setPlaceholderText("Your words appear here.")
        self.text.viewport().setAutoFillBackground(False)
        col.addWidget(self.text, 1)
        self.last = None
        self.gone_since: float | None = None
        self.fetching = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(150)

    def place(self):
        """Bottom centre of the screen (compositors may ignore this on Wayland)."""
        screen = QGuiApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.move(area.x() + (area.width() - self.width()) // 2, area.y() + area.height() - self.height() - 48)

    def poll(self):
        if self.fetching:
            return
        self.fetching = True

        def fetch():
            try:
                return self.client.call("live.get", _timeout=2)
            except AppError:
                return {"state": "OFFLINE", "text": "", "error": "", "shortcut": "", "flow": "review"}
        background(fetch, self.render, name="dictation-live")

    def render(self, info, _error=None):
        self.fetching = False
        info = info or {"state": "OFFLINE"}
        state = info.get("state")
        if state not in ACTIVE:
            self.gone_since = self.gone_since or time.monotonic()
            if time.monotonic() - self.gone_since > 1.0:
                self.timer.stop()
                self.close()
                # Tool windows do not count for quitOnLastWindowClosed; end the process explicitly.
                QApplication.quit()
            return
        self.gone_since = None
        text = " ".join((info.get("text") or "").split())
        key = info.get("shortcut") or "the shortcut"
        if state == "RECORDING":
            title, look = "Listening", "recording"
            action = {"paste": "stop and paste", "copy": "stop and copy"}.get(info.get("flow"), "stop")
            hint = f"Press {key} to {action}"
        else:
            title, look, hint = "Finishing…", "busy", "Almost done"
        if info.get("stalled") and state == "RECORDING":
            title, look = "Live text paused", "busy"
            hint = "Keep talking — the full recording is transcribed when you stop"
        if info.get("error"):
            title, look, hint = "Live text unavailable", "error", "The recording is still saved"
        current = (title, hint, text)
        if current == self.last:
            return
        self.last = current
        set_prop(self.dot, "look", look)
        self.state.setText(title)
        self.hint.setText(hint)
        if text:
            self.text.setPlainText(("…" + text[-1500:]) if len(text) > 1500 else text)
            bar = self.text.verticalScrollBar()
            bar.setValue(bar.maximum())


def run(paths: Paths) -> int:
    from .app import create_application
    app = create_application(["dictation4me-live"])
    window = LiveWindow(ServiceClient(paths))
    window.place()
    window.show()
    app.setQuitOnLastWindowClosed(True)
    return app.exec() if isinstance(app, QApplication) else 0
