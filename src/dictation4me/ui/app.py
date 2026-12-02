"""Qt application entry points: the notebook (single instance, tray) and the live window."""
from __future__ import annotations

import argparse
import hashlib
import os
import sys

from .. import APP_ID, __version__
from ..paths import Paths


def create_application(argv: list[str]):
    """QApplication with identity, theme and Windows taskbar grouping set up."""
    from PySide6.QtWidgets import QApplication

    from . import theme
    existing = QApplication.instance()
    if existing is not None:
        return existing
    QApplication.setApplicationName("Dictation4me")
    QApplication.setApplicationDisplayName("Dictation4me")
    QApplication.setApplicationVersion(__version__)
    QApplication.setOrganizationName("bigbatmanorg")
    # Wayland app_id: KDE matches the window to org.bigbatmanorg.dictation4me.desktop.
    QApplication.setDesktopFileName(APP_ID)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass
    app = QApplication(argv)
    theme.apply(app)
    app.setWindowIcon(theme.app_icon())
    return app


class SingleInstance:
    """Per-user local socket: a second launch forwards its request to the open window."""

    def __init__(self, paths: Paths):
        from PySide6.QtNetwork import QLocalServer
        digest = hashlib.sha256(str(paths.runtime).encode()).hexdigest()[:12]
        self.name = f"dictation4me-gui-{digest}"  # named pipe on Windows, socket in the temp dir
        if sys.platform != "win32":
            paths.init()
            socket = str(paths.runtime / "gui.sock")
            if len(socket.encode()) < 100:  # sun_path limit; deep custom homes use the short name
                self.name = socket
        self.server = QLocalServer()
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.handler = None

    def forward(self, message: str) -> bool:
        """True if another instance received the message (this process should exit)."""
        from PySide6.QtNetwork import QLocalSocket
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(500):
            return False
        socket.write(message.encode("utf-8") + b"\n")
        socket.waitForBytesWritten(1000)
        # Wait for the open window to confirm. Disconnecting right after writing can drop the
        # message on Windows named pipes; without a confirmation this launch opens a window itself.
        confirmed = socket.waitForReadyRead(2000) and bytes(socket.readLine()).strip() == b"ok"
        socket.disconnectFromServer()
        return confirmed

    def listen(self, handler) -> bool:
        from PySide6.QtNetwork import QLocalServer
        self.handler = handler
        if not self.server.listen(self.name):
            QLocalServer.removeServer(self.name)  # stale socket from a crashed instance
            if not self.server.listen(self.name):
                return False
        self.server.newConnection.connect(self._accept)
        return True

    def _accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()

            def read(sock=socket):
                if sock.canReadLine():
                    message = bytes(sock.readLine()).decode("utf-8", "replace").strip()[:64]
                    sock.write(b"ok\n")
                    sock.flush()
                    sock.disconnectFromServer()  # waits for the reply to be written
                    if self.handler:
                        self.handler(message)
            socket.readyRead.connect(read)
            if socket.bytesAvailable():
                read()


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="dictation4me gui")
    parser.add_argument("--tab", choices=["notes", "quick", "recovery", "settings"], default=None)
    parser.add_argument("--minimized", action="store_true", help="Start in the tray without a window")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, *, initial_tab: str | None = None, minimized: bool | None = None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    tab = initial_tab or args.tab
    minimized = args.minimized if minimized is None else minimized
    try:
        from PySide6.QtWidgets import QSystemTrayIcon
    except ImportError as exc:
        from ..errors import AppError
        raise AppError("GUI_UNAVAILABLE", "PySide6 is not installed") from exc

    paths = Paths.discover()
    app = create_application([sys.argv[0] if sys.argv else "dictation4me"])
    instance = SingleInstance(paths)
    if instance.forward("show:" + (tab or "") if not minimized else "noop"):
        return 0

    from ..cli import ensure_service
    from ..errors import AppError
    from .client import ServiceClient
    from .tray import Tray
    from .window import MainWindow
    try:
        ensure_service(paths)
    except AppError:
        pass  # the window shows "service not running" and keeps retrying
    window = MainWindow(ServiceClient(paths), paths, initial_tab=tab or "notes")
    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable() and not os.environ.get("DICTATION4ME_NO_TRAY"):
        tray = Tray(window)
        window.hide_on_close = True
    app.setQuitOnLastWindowClosed(tray is None)

    def message(text: str):
        if text.startswith("show:"):
            window.activate(text[5:] or None)
    instance.listen(message)
    app.aboutToQuit.connect(window.flush_all)
    if not minimized or tray is None:
        window.show()
    return app.exec()


def live_main() -> int:
    from .live import run
    return run(Paths.discover())


if __name__ == "__main__":
    raise SystemExit(main())
