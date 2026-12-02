# Windows qualification checklist

Dictation4me 0.4 targets Windows 10/11 x64 with the same code as Linux: the Qt notebook (`ui/`), the resident service, and the Win32 adapters in `desktop/windows.py` (`RegisterHotKey`, clipboard, `SendInput`). CI runs the unit and offscreen Qt tests on `windows-2022`, but nothing below has been run on a real Windows desktop yet. Record results in `qualification/runs/<date>-windows/REPORT.md` as PASS / FAIL / BLOCKED / NOT RUN.

A virtual machine is fine for most checks. Microphone checks need audio passthrough (VirtualBox/VMware/Hyper-V enhanced session) or a USB headset passed to the VM.

## 1. Install

Use a normal (not administrator) account.

```powershell
winget install astral-sh.uv
uv tool install dictation4me          # or: uv tool install path\to\dictation4me-0.4.0-py3-none-any.whl
dictation4me init --autostart
dictation4me doctor
```

Expect: `doctor` lists `pyside6`, an audio input count above 0, `keyring_available: true`. A Start Menu entry "Dictation4me" with the app icon exists, and `Startup\Dictation4me Service.lnk` runs `pythonw.exe -m dictation4me gui --minimized`.

## 2. Checks

| # | Check | Expect |
|---|---|---|
| 1 | Start Menu → Dictation4me | Window opens, **no console window** appears (also none for the service). Taskbar shows the Dictation4me icon, not Python's. |
| 2 | Close the window | It hides to the notification area; the tray icon remains. Dictation still works. |
| 3 | Start Menu again while it runs | The existing window comes forward; no second window, no second tray icon. |
| 4 | Tray icon: left click, right-click menu | Opens window; menu has Start dictation, "Quit window (keep dictation running)", "Quit and stop dictation". |
| 5 | Settings › Connections: server URL, model, key in **System keyring** | Saved; key status "Stored in the OS keyring"; `%APPDATA%\Dictation4me\config.toml` has no key. |
| 6 | Test with a WAV file… / Test connection | Native file dialog opens; both report success. |
| 7 | Focus Notepad, press **Ctrl+Alt+D**, speak, press again | Tray icon turns red while recording; live window appears **without taking focus from Notepad**; text arrives. |
| 8 | Second press with "Stop, then type the text into the active app" | Text is pasted into Notepad; status shows "Pasted". |
| 9 | Same, into an elevated (Run as administrator) Notepad | Paste is refused (UIPI); text stays on the clipboard; status says to paste with Ctrl+V. |
| 10 | Shortcut already taken by another app | Settings › Shortcut shows a clear "not registered" message. |
| 11 | Unplug or disable the microphone, then dictate | Clear error; nothing is lost; recovery count is correct. |
| 12 | Network off, dictate | Recording kept in Recovery; Try again works once the network is back. |
| 13 | Notes: type, wait 1 s, kill `pythonw.exe` (GUI) in Task Manager, reopen | Text is there (autosave). |
| 14 | Kill the service process while idle, open the window | "Background service not running" in the status bar; reopening Dictation4me restarts it. |
| 15 | Sign out and in | Tray icon returns (autostart); shortcut works without opening the window. |
| 16 | 125 % and 150 % display scaling | Crisp text and icons, nothing clipped. |
| 17 | Narrator on the main window | Tabs, buttons and fields are announced with names. |
| 18 | IME (e.g. Japanese) in the note editor | Composition works, text saved. |
| 19 | `dictation4me uninstall` | Shortcuts removed; notes kept. |

## 3. Known Windows specifics in the code

- Windowed processes (notebook, live window, Start Menu/Startup shortcuts) use `pythonw.exe`; the service is started with `DETACHED_PROCESS`. See `procs.py`.
- The taskbar identity is `org.bigbatmanorg.dictation4me` (`SetCurrentProcessExplicitAppUserModelID`).
- Single instance uses a per-user named pipe (`QLocalServer` with `UserAccessOption`).
- Paste checks the foreground window captured at the first press; it cannot prove the caret is still in the same text field.
- Notifications on Windows are a beep only; the tray icon carries the state.
