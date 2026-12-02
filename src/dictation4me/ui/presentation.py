"""Pure presentation rules shared by the Qt windows and tests. No Qt imports here."""
from __future__ import annotations

import re
import sys
from datetime import datetime

BUSY = ("FINALIZING", "TRANSCRIBING", "TRANSFORMING", "DELIVERING")
LIVE_STATES = ("RECORDING", "FINALIZING", "TRANSCRIBING")
KDE = sys.platform.startswith("linux")

# state -> (look, title, hint, primary action label, primary action)
PRESENTATION = {
    "IDLE": ("idle", "Ready", "Press {key} anywhere to start dictating.", "Start dictation", "start"),
    "CANCELLED": ("idle", "Ready", "Press {key} anywhere to start dictating.", "Start dictation", "start"),
    "RECORDING": ("recording", "Recording…", "Speak now. Press {key} again to stop.",
                  "Stop & transcribe", "stop"),
    "FINALIZING": ("busy", "Finishing…", "Saving the recording.", "Working…", None),
    "TRANSCRIBING": ("busy", "Transcribing…", "Turning your speech into text.", "Working…", None),
    "TRANSFORMING": ("busy", "Rewriting…", "Applying your automatic AI rewrite.", "Working…", None),
    "DELIVERING": ("busy", "Pasting…",
                   "Copying and pasting. The first time, approve KDE's 'Remote Control' dialog "
                   "(it can open behind this window)." if KDE else "Copying and pasting into the active app.",
                   "Working…", None),
    "READY": ("ready", "Text ready", "Press {key} (or the button) to copy it, then paste.",
              "Copy to clipboard", "deliver"),
    "RECOVERABLE_RESULT": ("idle", "Copied", "Paste it with Ctrl+V. Press {key} to dictate again.",
                           "Start dictation", "start"),
    "ERROR": ("error", "Needs attention", "The last recording failed. It is safe in Recovery.",
              "Open Recovery", "recovery"),
}

OFFLINE = {"look": "offline", "title": "Service stopped",
           "hint": "Reopen Dictation4me or run “dictation4me service start”.",
           "label": "Start dictation", "action": None, "state": "OFFLINE"}

REVISION_LABELS = {"initial": "Created", "manual": "Saved version", "transcript": "Dictation added",
                   "ai_accepted": "AI rewrite applied", "restore": "Restored", "import": "Imported"}

RECOVERY_REASONS = {
    "NO_SPEECH": "No speech detected", "PROVIDER_HTTP": "Server returned an error",
    "PROVIDER_AUTH": "API key rejected", "PROVIDER_NOT_FOUND": "Model or endpoint not found",
    "PROVIDER_RATE_LIMIT": "Server rate limit", "PROVIDER_OUTPUT": "Unexpected server reply",
    "PROVIDER_UNAVAILABLE": "Server unreachable", "SECRET": "API key unavailable",
    "MODEL_NOT_CONFIGURED": "No model configured", "CONSENT": "Remote server not approved",
    "AUDIO_EMPTY": "Recording was empty", "AUDIO_MISSING": "Audio file missing"}


def shortcut_from_status(hotkey: str) -> str | None:
    match = re.match(r"registered: ([^\s—]+)", hotkey or "")
    return match.group(1) if match else None


def hotkey_healthy(hotkey: str) -> bool:
    return (hotkey or "").startswith("registered") and "—" not in hotkey


def describe_hotkey(hotkey: str) -> str:
    hotkey = hotkey or ""
    if hotkey.startswith("registered"):
        if "—" in hotkey:
            return ("KDE kept a different key than your preferred one. Change it in "
                    "System Settings › Keyboard › Shortcuts › Dictation4me.")
        return "Working. Press it in any app to start or stop dictation."
    if hotkey.startswith("waiting"):
        return "Waiting for you to approve the shortcut in the KDE dialog."
    if not hotkey or hotkey == "not registered":
        return "Not registered yet."
    return hotkey[0].upper() + hotkey[1:]


def flow(quick: dict) -> str:
    """Second-press behaviour, from the two stored settings."""
    if not quick.get("auto_deliver"):
        return "review"
    return "paste" if quick.get("output_mode") == "attempt-paste" else "copy"


def flow_settings(value: str) -> dict:
    return {"paste": {"auto_deliver": True, "output_mode": "attempt-paste"},
            "copy": {"auto_deliver": True, "output_mode": "clipboard"}}.get(
                value, {"auto_deliver": False, "output_mode": "clipboard"})


def status_view(status: dict | None, *, flow_name: str = "review", key: str = "Ctrl+Alt+D") -> dict:
    """What the dictation chip, Dictation page and tray show for a service status."""
    if status is None:
        return dict(OFFLINE)
    state, error = status["state"], status.get("error") or ""
    delivery = status.get("delivery")
    look, title, hint, label, action = PRESENTATION.get(state, PRESENTATION["ERROR"])
    if state == "RECORDING" and status.get("mode") == "note":
        hint, label = "Recording into the open note. Press {key} or Stop when done.", "Stop & add to note"
    elif state == "RECORDING" and flow_name != "review":
        hint = ("Speak now. Press {key} again to stop — the text is typed into the active app."
                if flow_name == "paste" else "Speak now. Press {key} again to stop and copy the text.")
        label = "Stop & paste" if flow_name == "paste" else "Stop & copy"
    elif state == "RECOVERABLE_RESULT" and flow_name == "paste" and delivery == "sent":
        title, hint = "Pasted", "The text was sent to the active app. Press {key} to dictate again."
    elif state == "RECOVERABLE_RESULT" and flow_name == "paste":
        title, hint = "Copied", ("Automatic paste didn't work — paste with Ctrl+V. "
                                 "Settings › Dictation › Allow automatic pasting.")
    hint = hint.format(key=key)
    if error and state in ("IDLE", "ERROR"):
        hint = error
    elif error and state == "READY":
        hint += " (last copy failed: " + error + ")"
    return {"look": look, "title": title, "hint": hint, "label": label, "action": action,
            "state": state, "cancellable": state in ("RECORDING",) + BUSY}


def words(text: str) -> str:
    n = len(text.split())
    return f"{n} word" + ("" if n == 1 else "s")


def plain(markdown: str) -> str:
    """List excerpts read as prose: drop common Markdown markers."""
    text = re.sub(r"(?m)^\s{0,3}(#{1,6}\s+|>\s?|[-*+]\s+|\d+\.\s+)", "", markdown or "")
    text = re.sub(r"[*_`~]{1,3}|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", text)
    return re.sub(r"\s+", " ", text).strip()


def short_when(stamp: str) -> str:
    """List date: time for today, '17 Nov' otherwise (local time)."""
    try:
        moment = datetime.fromisoformat(stamp).astimezone()
    except (TypeError, ValueError):
        return ""
    if moment.date() == datetime.now().astimezone().date():
        return moment.strftime("%H:%M")
    return f"{moment.day} {moment.strftime('%b')}"


def when(stamp: str) -> str:
    return (stamp or "")[:16].replace("T", " ")
