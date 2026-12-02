<h1 align="center">Dictation4me</h1>

<p align="center"><b>Press a shortcut, speak, press again — your words are typed into any app.</b><br>
Live transcription, AI-assisted voice notes and a Qt notebook for KDE Plasma (Wayland), with Windows support in progress.<br>
Your own speech and AI servers. Your notes stay on your computer.</p>

<p align="center">
<a href="https://pypi.org/project/dictation4me/"><img alt="PyPI" src="https://img.shields.io/pypi/v/dictation4me"></a>
<a href="https://github.com/bigbatmanorg/dictation4me/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/bigbatmanorg/dictation4me"></a>
<a href="https://github.com/bigbatmanorg/dictation4me/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/bigbatmanorg/dictation4me/actions/workflows/ci.yml/badge.svg"></a>
<img alt="Python" src="https://img.shields.io/badge/python-3.12%2B-blue">
<img alt="License" src="https://img.shields.io/badge/license-MIT-green">
</p>

![Live dictation into any app](https://raw.githubusercontent.com/bigbatmanorg/dictation4me/main/docs/screenshots/live-window.png)

## Features

- 🎙️ **Two-press dictation anywhere.** Press **Ctrl+Alt+D**, speak, press again. The text is typed where your cursor is (or copied, if you prefer). It uses KDE's own permission system; nothing privileged is installed.
- ⚡ **Live transcription.** With a realtime model (e.g. Voxtral on vLLM) a small window shows your words as you speak. The recording is always saved, and the normal model takes over if the live stream fails.
- 📝 **Voice notes.** Record into a note and watch the words appear inside it.
- ✨ **AI rewrite with review.** Turn a rambling call transcript into a meeting summary, a polite email or a task list. You get a proposal and choose *Replace*, *Keep as version* or *New note*; every change is versioned.
- 🔌 **Bring your own servers.** Any OpenAI-compatible endpoint (LiteLLM, vLLM, LocalAI, OpenAI). Speech and AI are configured separately; keys live in the OS keyring.
- 🛟 **Nothing gets lost.** Failed recordings wait in Recovery with a "how to fix" hint. Errors everywhere tell you what to do, and `dictation4me doctor` checks your setup.
- 🧭 **Tray icon** with recording state. Closing the window keeps the app in the tray, and the background service keeps dictation working even when the window quits.

| Notes | AI rewrite proposal |
|---|---|
| ![Notes](https://raw.githubusercontent.com/bigbatmanorg/dictation4me/main/docs/screenshots/notes.png) | ![AI rewrite](https://raw.githubusercontent.com/bigbatmanorg/dictation4me/main/docs/screenshots/ai-rewrite.png) |
| **Voice note with live text** | **Settings** |
| ![Voice note](https://raw.githubusercontent.com/bigbatmanorg/dictation4me/main/docs/screenshots/voice-note-live.png) | ![Settings](https://raw.githubusercontent.com/bigbatmanorg/dictation4me/main/docs/screenshots/settings-dictation.png) |

## Install

**1. System packages** (Linux, once):

```sh
sudo apt install libportaudio2 pipewire-alsa wl-clipboard      # Debian / Ubuntu
sudo dnf install portaudio pipewire-alsa wl-clipboard          # Fedora
```

**2. Install from PyPI with [uv](https://docs.astral.sh/uv/getting-started/installation/)** (recommended):

```sh
uv tool install dictation4me
```

This puts the `dictation4me` command on your `PATH` in its own isolated environment. If the command is not found afterwards, run `uv tool update-shell` and open a new terminal.

**3. Register the app** (menu entry and autostart; KDE needs the menu entry to grant the shortcut and automatic pasting):

```sh
dictation4me init --autostart
dictation4me gui
```

**Update or remove:**

```sh
uv tool upgrade dictation4me && dictation4me service restart
dictation4me uninstall && uv tool uninstall dictation4me      # keeps your notes
```

<details>
<summary>Other ways to install</summary>

```sh
# A specific version from PyPI
uv tool install dictation4me==0.3.0

# Straight from GitHub (a release tag, or the latest main branch)
uv tool install git+https://github.com/bigbatmanorg/dictation4me@v0.3.0
uv tool install git+https://github.com/bigbatmanorg/dictation4me

# With pipx or pip instead of uv
pipx install dictation4me
python3 -m pip install --user dictation4me
```

Release wheels and checksums are also attached to every [GitHub release](https://github.com/bigbatmanorg/dictation4me/releases).
</details>

Requirements: Python 3.12+, glibc 2.39+ (Ubuntu 24.04+, Debian 13+, Fedora 40+), KDE Plasma 6 on Wayland recommended.

## Set up in two minutes

1. **Settings › Connections:** enter your speech-to-text server URL and model (e.g. `http://my-server:4000/v1`, `whisper-1`). For live text choose *Mode: Live while you speak* and a realtime model (e.g. `asr-realtime`). Add the AI server if you want rewrites. Paste the API key; it is stored in the system keyring.
2. Approve the shortcut in the KDE dialog (default **Ctrl+Alt+D**).
3. **Settings › Dictation › Behaviour:** *Stop, then type the text into the active app*, then click **Allow automatic pasting…** and approve once.
4. Click into any text field, press **Ctrl+Alt+D**, speak, press **Ctrl+Alt+D**.

Running LiteLLM + vLLM? There's a ready-made config in the [user guide appendix](https://github.com/bigbatmanorg/dictation4me/blob/main/docs/USER_GUIDE.md#appendix-litellm--vllm-server-example).

## Documentation

- 📖 **[User guide](https://github.com/bigbatmanorg/dictation4me/blob/main/docs/USER_GUIDE.md):** install, setup, daily use, every setting, CLI, privacy, troubleshooting
- 🎨 [Interface design](https://github.com/bigbatmanorg/dictation4me/blob/main/docs/ui-redesign/README.md) · [UX review](https://github.com/bigbatmanorg/dictation4me/blob/main/docs/UX_REVIEW.md) · [Architecture](https://github.com/bigbatmanorg/dictation4me/blob/main/docs/ARCHITECTURE_IMPLEMENTED.md)
- ✅ [Implementation status](https://github.com/bigbatmanorg/dictation4me/blob/main/docs/IMPLEMENTATION_STATUS.md) and [qualification evidence](https://github.com/bigbatmanorg/dictation4me/tree/main/qualification/runs)
- 📝 [Changelog](https://github.com/bigbatmanorg/dictation4me/blob/main/CHANGELOG.md)

## Quick reference

| | |
|---|---|
| Dictate into any app | **Ctrl+Alt+D**, speak, **Ctrl+Alt+D** |
| Start/stop from the window | the dictation chip in the top-right corner |
| Open the notebook | app menu, tray icon, or `dictation4me gui` |
| New note / save version / search | **Ctrl+N** / **Ctrl+S** / **Ctrl+K** |
| Something wrong? | `dictation4me doctor` |
| Shortcut from a script / custom key | `dictation4me toggle` |
| Back up | `dictation4me backup --output notes.zip` |

## Platform status

| | KDE Plasma 6 Wayland | Other Linux desktops / X11 | Windows 10/11 |
|---|---|---|---|
| Notebook, notes, AI, Recovery | ✅ verified | ✅ expected | ⚠️ tests pass, not yet verified on a desktop |
| Global shortcut | ✅ desktop portal | X11 key grab / `dictation4me toggle` | ⚠️ RegisterHotKey, not verified |
| Typing into the active app | ✅ Remote Control portal | X11: xdotool | ⚠️ SendInput, not verified |
| Live transcription + live window | ✅ | ✅ expected | ⚠️ untested |
| Installer | `uv tool install` | `uv tool install` | `uv tool install` (no .exe installer yet) |
| Tray icon | ✅ | ✅ (StatusNotifierItem) | ⚠️ Qt notification-area icon, not verified |

Not included: macOS, cloud sync, rich-text editing (Markdown with preview instead). Windows testers: see the [Windows checklist](https://github.com/bigbatmanorg/dictation4me/blob/main/docs/WINDOWS_TESTING.md).

## Development

```sh
git clone https://github.com/bigbatmanorg/dictation4me && cd dictation4me
uv sync --group dev
uv run ruff check src tests && uv run pytest -q
uv run dictation4me gui
```

The GUI is Qt Widgets (PySide6) in `src/dictation4me/ui/`; everything else (service, storage, audio, providers, desktop adapters) runs without Qt. Tests use isolated profiles (`DICTATION4ME_HOME`) and never touch your real shortcut, tray or keyring; the Qt tests run offscreen (`QT_QPA_PLATFORM=offscreen` is set automatically). Real-desktop behaviour is verified separately and recorded under [`qualification/runs/`](https://github.com/bigbatmanorg/dictation4me/tree/main/qualification/runs). Releases are published to PyPI from GitHub Actions with Trusted Publishing.

## License

MIT. See [LICENSE](https://github.com/bigbatmanorg/dictation4me/blob/main/LICENSE).
