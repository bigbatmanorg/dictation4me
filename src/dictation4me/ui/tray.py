"""Tray icon for the notebook process (StatusNotifierItem on KDE, notification area on Windows)."""
from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..errors import AppError
from .theme import state_icon

TRAY_TITLES = {"recording": "Recording…", "busy": "Working…", "ready": "Text ready — press the shortcut",
               "error": "Needs attention — open Recovery", "offline": "Background service not running"}


class Tray(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.look = None
        self.icons = {}
        self.icon = QSystemTrayIcon(state_icon("offline"), window)
        self.icon.setToolTip("Dictation4me")
        menu = QMenu()
        self.menu = menu
        self.act_open = menu.addAction("Open Dictation4me", lambda: window.activate())
        self.act_toggle = menu.addAction("Start dictation", window.safe(window.dictation_action))
        self.act_live = menu.addAction("Live transcription")
        self.act_live.setCheckable(True)
        self.act_live.triggered.connect(lambda *_: window.run(window.set_live_mode, self.act_live.isChecked()))
        window.live_mode_changed.connect(self.update_live)
        if window.settings:
            self.update_live(window.settings["stt"])
        menu.addSeparator()
        menu.addAction("Quit window (keep dictation running)", self.quit_gui)
        menu.addAction("Quit and stop dictation", self.quit_all)
        self.icon.setContextMenu(menu)
        self.icon.activated.connect(self._activated)
        window.view_changed.connect(self.update)
        self.icon.show()

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.window.isVisible() and self.window.isActiveWindow():
                self.window.close()  # hides to the tray
            else:
                self.window.activate()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self.window.run(self.window.dictation_action)

    def update(self, view: dict):
        look = view["look"]
        if look != self.look:
            self.look = look
            if look not in self.icons:
                self.icons[look] = state_icon(look)
            self.icon.setIcon(self.icons[look])
        title = TRAY_TITLES.get(look, "Ready to dictate")
        self.icon.setToolTip(f"Dictation4me — {title}")
        self.act_toggle.setText(view["label"])
        self.act_toggle.setEnabled(view["action"] is not None)

    def update_live(self, stt: dict):
        self.act_live.setChecked(stt.get("engine") == "realtime" and bool(stt.get("realtime_model")))

    def quit_gui(self):
        self.window.quitting = True
        if self.window.close():
            self.icon.hide()
            QApplication.quit()
        else:
            self.window.quitting = False

    def quit_all(self):
        try:
            self.window.call("service.stop")
        except AppError:
            pass
        self.quit_gui()
