"""The GUI's only way to the resident service, plus a thread-to-UI result relay."""
from __future__ import annotations

import sys
import threading
import time
import traceback

from PySide6.QtCore import QObject, Signal

from ..ipc import invoke
from ..paths import Paths


class ServiceClient:
    """Thin JSON-RPC client. The GUI never opens SQLite or provider connections itself."""

    def __init__(self, paths: Paths):
        self.paths = paths

    def call(self, rpc: str, /, _timeout: float = 10, **params):
        # Positional-only: RPC parameters may themselves be named "rpc" or "action".
        return invoke(self.paths, rpc, params, timeout=_timeout)


class _Relay(QObject):
    done = Signal(object, object, object)

    def __init__(self):
        super().__init__()
        self.done.connect(self._deliver)

    @staticmethod
    def _deliver(callback, result, error):
        callback(result, error)


_relay: _Relay | None = None


def background(work, callback, *, name: str = "dictation-ui-task") -> threading.Thread:
    """Run ``work()`` off the UI thread; ``callback(result, error)`` runs on the UI thread.

    Must first be called from the UI thread (creates the relay there).
    """
    global _relay
    if _relay is None:
        _relay = _Relay()
    relay = _relay

    def run():
        try:
            result = work()
        except BaseException as exc:  # delivered, never swallowed silently
            relay.done.emit(callback, None, exc)
        else:
            relay.done.emit(callback, result, None)

    thread = threading.Thread(target=run, daemon=True, name=name)
    thread.start()
    return thread


def log_exception(paths: Paths) -> None:
    """Exception type and stack only (no locals, values or message text)."""
    try:
        kind, _value, tb = sys.exc_info()
        frames = "".join(traceback.format_tb(tb)) if tb else ""
        paths.state.mkdir(parents=True, exist_ok=True)
        with (paths.state / "gui.log").open("a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {kind.__name__ if kind else '?'}\n{frames}\n")
    except OSError:
        pass
