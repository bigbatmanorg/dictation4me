# ADR-009: Qt Widgets (PySide6) for the notebook, tray and live window

**Status:** accepted (2026-12-02). Supersedes [ADR-005](005-nativehtmlkit.md).

**Decision:** The GUI is a Qt Widgets application written with PySide6 (`PySide6-Essentials`), in `src/dictation4me/ui/`. It stays a thin client of the resident service over the existing local RPC (ADR-001). The notebook process also owns the tray icon (`QSystemTrayIcon`); closing the window hides it to the tray, and login autostart runs `dictation4me gui --minimized`. The live transcript window is a separate short-lived Qt process started by the service. Markdown stays a plain-text source editor with the existing escaped HTML preview, shown in a `QTextBrowser` with link opening disabled.

**Not moved to Qt:** microphone capture (stays on `sounddevice`/PortAudio with the durable disk spool), global shortcuts, clipboard and paste (stay in `desktop/`: KDE portals, `wl-copy`, Win32). Qt cannot register global shortcuts or inject keys, and its clipboard is unreliable from a background process on Wayland. The service, engine, storage and CLI must not import Qt.

**Reason:** NativeHTMLKit 0.1.x shipped wheels only for Linux x86-64 (glibc ≥ 2.39) and Windows x64, offered no tray, no reliable always-on-top live window, and left IME, accessibility and HiDPI unverified. Qt is mature on both target platforms, provides these natively, and the rewrite only touched the GUI layer (about a third of the source).

**Consequences:** larger install (~100 MB for Qt). The 0.3 visual design is rebuilt with a Qt stylesheet. The service's D-Bus StatusNotifierItem tray (`desktop/tray.py`) is removed; without the notebook process there is no tray icon, but dictation still works. Windows-specific process handling (no console windows, AppUserModelID, named-pipe single instance) lives in `procs.py` and `ui/app.py`.
