# Actual implementation boundaries

**Source of truth:** design decision detail in `design-spec/04_ARCHITECTURE.md` and ADRs, concrete Python code in `src/dictation4me/`. The specification's `R0-R6` roadmap is the target. Unimplemented/untested acceptance gates remain clearly labeled.

## Process model

- `dictation4me service run`: pure-Python per-user resident service; creates singleton lock + token-authenticated localhost JSON RPC, opens SQLite in WAL mode, initializes presets, recovers interrupted jobs, registers platform shortcut, and periodically expires completed temporary results. It imports no GUI toolkit.
- `dictation4me gui [--tab …] [--minimized]`: the Qt (PySide6) notebook. It starts a missing service (on Linux with `systemd-run --user` as its own transient unit `dictation4me-service-<hash>`, environment forwarded by name only; otherwise a detached process), then talks to it only through RPC — it never opens SQLite. A per-user `QLocalServer` (Unix socket in the runtime dir, named pipe on Windows) makes it single-instance: a second launch forwards `show:<tab>` and exits. The same process owns the tray icon; closing the window hides it to the tray, and quitting the GUI leaves the service running. Login autostart runs `gui --minimized`.
- `dictation4me live`: short-lived frameless Qt window started by the service while realtime dictation runs; it polls `live.get`, never takes focus, and exits once dictation is over.
- `dictation4me toggle`: sends a local `capture.toggle` command, launching the resident service on first use if required. This is also the KDE desktop custom-shortcut fallback.
- There is no ordinary remote listener and no HTTP server. Control endpoint is `127.0.0.1` with private token and strict message size. Neither SQLite nor the plaintext credentials are exposed through RPC.

## Data flow / invariants

1. New recording ID is persisted in SQLite before the microphone opens. PCM16 blocks are queued in bounded memory to a private `audio/spool/<id>.part`; writer flushes regularly. Stopping finalizes to `audio/<id>.wav` before any network call.
2. STT job is persisted (`queued` → `running` → `succeeded`/`failed`). An immutable `transcripts` row is created on success. Failed/cancelled jobs retain the recoverable WAV. A note-mode transcript is appended only by compare-and-swap at the captured `edit_seq`, otherwise stays available for manual append.
3. Quick text has an editable copy separate from `transcripts.original_text`. AI operations produce independent `ai_proposals` with source hash and job identity; none automatically replaces a user-edited note. Only explicitly accepted proposals create permanent revisions or new notes. Quick proposals are bound to the creating quick job.
4. `notes.draft` uses an `edit_seq` compare-and-swap and updates the FTS projection. `notes.checkpoint` creates an immutable named revision; accepting `current`/`alternative`/`new-note` follows the proposal rules.
5. Delivering a quick result **first inserts** a delivery-attempt ID and content hash, then performs clipboard ownership/readback and (when explicitly enabled) a simulated paste. Unknown paste outcomes are not automatically retried after restart.
6. `quick_items` and successful quick WAV data follow configurable retention; unresolved audio is not automatically deleted. SQLite backup uses its online-backup API; user-specified export archive is explicitly unencrypted.

## Qt UI (`src/dictation4me/ui/`)

- `app.py` (entry points, identity, single instance), `window.py` (top bar, pages, polling, error handling), `notes.py`, `pages.py` (Dictation, Recovery), `settings.py`, `tray.py`, `live.py`, `theme.py` (stylesheet and bundled SVG icons), `presentation.py` (pure state-to-text rules, no Qt), `client.py` (RPC client and thread-to-UI relay).
- All widgets are touched only on the UI thread. Status polling and slow RPCs (provider tests, paste permission) run on worker threads and deliver results through a queued Qt signal. User actions call the local RPC synchronously.
- The Markdown preview reuses `markdown.render` (escapes first) in a `QTextBrowser` with link opening disabled; no remote resources.
- Autosave: 650 ms debounce after typing; text stays in the editor and is marked "Not saved" until the service acknowledges the `edit_seq` CAS write. Closing with unsaved text asks before discarding.
- Every action runs through `MainWindow.run`: `AppError` becomes a toast; other exceptions log type and stack only (no values) to `state/gui.log`.
- Global shortcuts, clipboard and paste are **not** done with Qt; they stay in `desktop/` inside the service.

## Platform-specific risks isolated in `desktop/`

- KDE Wayland uses GlobalShortcuts portal, with manual KDE command shortcut fallback. The backend deliberately does not steal focus or require a hidden window. Clipboard uses `wl-copy`/`wl-paste`; optional uinput-based delivery is explicitly consented, not auto-authorized.
- Windows uses Win32 `RegisterHotKey`, clipboard owner and `SendInput`. GUI processes run under `pythonw.exe` and helpers are spawned detached (`procs.py`), so no console windows appear. Paste checks the captured original top-level foreground HWND; it cannot prove the original text control or caret is unchanged. It never bypasses elevated application security.
- X11 uses Xlib passive hotkey grabs and xclip/xdotool as a best-effort fallback, with separate acceptance requirement. macOS is not implemented.

## Failure model

All internal IPC calls use structured `AppError` codes. Remote error bodies and key values never enter the UI/CLI status text. SQLite owns authoritative saved content. Audio failures leave `.part` files recoverable when possible; jobs are marked interrupted at service restart and **not** replayed automatically. When a resident worker is finishing after shutdown, generation/closing guards prevent late results being applied as valid output.

**Unresolved:** real desktop qualification, packaging on target architectures, API compatibility with the specific configured model servers, shortcut conflicts and microphone latency. The local agent must record these results.
