# Run 2026-12-02 — Qt (PySide6) rewrite of the GUI

Replacement of the NativeHTMLKit notebook (`gui.py`, `assets/notebook.*`, `assets/live.*`) and the service's D-Bus tray (`desktop/tray.py`) with a Qt Widgets package (`src/dictation4me/ui/`). The service, engine, storage, audio, providers and desktop adapters are unchanged apart from process spawning (`procs.py`).

Environment: developer workstation, Debian 13 (trixie), KDE Plasma 6.3.6 Wayland, Python 3.13.5, PySide6-Essentials 6.12.1. Commit: working tree on top of `b6e95aa` (before the 0.4.0 commit). Isolated profile (`DICTATION4ME_HOME`), `DICTATION4ME_NO_HOTKEY=1` so the user's real global shortcut was never touched. Provider: the user's home-network OpenAI-compatible server (`whisper-1`, `brain`), key passed to the service by environment variable only, never written to disk.

| Check | Result | Evidence |
|---|---|---|
| `pytest -q` (includes 21 offscreen Qt tests against an in-process engine) | PASS (113) | local run |
| `ruff check src tests` | PASS | local run |
| Service, engine and CLI import without loading Qt | PASS | `import dictation4me.engine, .cli, .service` → no `PySide6` module loaded |
| Wheel build and clean-venv install; window loads from the installed wheel; `doctor` reports PySide6 | PASS | `uv build`, fresh venv |
| Real window on KDE Wayland: Notes, AI panel, Dictation, Recovery, Settings | PASS | `notes.png`, `notes-ai.png`, `dictation.png`, `recovery.png`, `settings.png`, `settings-behaviour.png` |
| Tray icon registers as a StatusNotifierItem | PASS | `RegisteredStatusNotifierItems` listed the new item |
| Second `dictation4me gui --tab settings` forwards to the open window and exits | PASS (after fix) | first attempt FAILED: socket path over the 108-byte limit in a deep profile; fixed with a short-name fallback and regression test |
| Recording with the real PipeWire microphone via `dictation4me toggle` | PASS | state RECORDING → TRANSCRIBING; silent capture correctly ended in Recovery |
| Live transcript window appears above other windows while recording | PASS | full-desktop capture (not committed: it showed unrelated windows) |
| Live window exits when dictation ends | PASS (after fix) | first attempt FAILED: Qt does not quit on closing a Tool window; now calls `QApplication.quit()` |
| Settings saved through the window, key status shown, values in `config.toml`, no secret in the file | PASS | e2e script |
| Real speech-to-text (`provider.test-stt` with an ALSA spoken sample) | PASS | 14 characters transcribed |
| AI connection test button (runs off the UI thread) | PASS | "AI server works" |
| AI rewrite of a note ("Make concise"), proposal shown, kept as a version | PASS | `e2e-ai-proposal.png` |
| Recovery: cards render; Try again re-sends to the real server | PASS | `recovery.png`; silent audio → NO_SPEECH |
| Live transcription in real use (installed copy, `asr-realtime`, owner speaking) | PASS | live text streamed while speaking; owner confirmed the live window stayed visible on top |
| Live mode switch on the Dictation page and in the tray; Settings hint when the live model is set but live mode is off | PASS (after fix) | first attempt FAILED: PySide6 delivered `clicked()` without its bool; regression test added |
| Long live dictation (owner report: live text stopped after ~150 characters) | FAILED, then fixed; owner re-test PASS (34 s, 361 characters, live model kept up; stall fallback not triggered in real use) | two causes. (1) The live window's label clipped overflowing lines, hiding the newest words; now an end-scrolled text view (regression test). (2) In a real 23 s dictation the server stopped sending text and its final result held only those 150 characters, ending mid-sentence. Not reproducible with recorded samples (45 s continuous and with 2.5 s pauses both complete), so likely server-side. The app now notices speech continuing 6 s past the last text, marks the live window "Live text paused", and takes the final text from the normal model on the saved recording (regression tests with a scripted server; no false stall on a healthy 45 s real-server stream). A content-free summary line per dictation goes to `service.log`. |
| Live window does not take keyboard focus from the target app | NOT RUN | needs a manual check with a text editor focused |
| Global shortcut, automatic paste, clipboard into another app (unchanged code) | NOT RUN in this run | covered by the 2026-11-17 runs; re-check after the GUI change |
| Login autostart in the tray (`gui --minimized`) | NOT RUN | |
| Screen reader, IME, 125/150 % scaling | NOT RUN | |
| X11 session | NOT RUN | |
| Windows 10/11 x64 | NOT RUN | checklist in `docs/WINDOWS_TESTING.md` |

Findings fixed during the run, besides the two above: recovery badge stretched to the bar height, toast wrapping too narrowly, list excerpt not updated after autosave, stale rows painted for a frame after refresh, folder filter truncated, settings labels misaligned between sections.

Note: Qt logs `Could not register app ID … App info not found` when the desktop file is not installed (isolated profiles skip launchers). After `dictation4me init` the file exists and the portal registration succeeds.
