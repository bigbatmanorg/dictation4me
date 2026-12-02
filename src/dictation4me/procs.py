"""Start helper processes without consoles or shared lifetimes (Linux and Windows)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def gui_python() -> str:
    """Interpreter for windowed processes: pythonw.exe on Windows avoids a console window."""
    if sys.platform == "win32":
        candidate = Path(sys.executable).with_name("pythonw.exe")
        if candidate.exists():
            return str(candidate)
    return sys.executable


def detached_kwargs() -> dict:
    """Popen options so the child outlives its parent and never opens a console."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                "close_fds": False}
    return {"start_new_session": True, "close_fds": True}


def spawn_gui(*args: str) -> subprocess.Popen:
    """Run ``python -m dictation4me <args>`` as an independent windowed process."""
    return subprocess.Popen([gui_python(), "-m", "dictation4me", *args], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **detached_kwargs())
