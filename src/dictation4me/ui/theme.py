"""Dark, flat, compact look (the 0.3 design) for Qt Widgets, plus bundled vector icons.

Icons are drawn from inline SVG paths so the app looks the same on Windows, which
has no freedesktop icon theme.
"""
from __future__ import annotations

from importlib.resources import files

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

C = {
    "bg": "#171a22", "bar": "#13151c", "raise": "#1d212b", "field": "#12141b",
    "hair": "rgba(157,183,255,33)", "hair_strong": "rgba(157,183,255,66)",
    "text": "#d6dbe6", "text2": "#aab3c5", "text3": "#7d879b",
    "h1": "#9db7ff", "h2": "#7fd3c7", "h3": "#c3a6ff", "link": "#7cc4ff",
    "amber": "#ffb86b", "strong": "#ffc98a", "green": "#a8e6a1", "red": "#ff7b7b",
    "select": "#2a3550",
}

# State colours used by the dictation dot, live window and tray badge.
LOOK = {"idle": C["green"], "recording": C["red"], "busy": C["amber"], "ready": C["link"],
        "error": C["red"], "offline": C["text3"]}

ICONS = {
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v4"/>',
    "search": '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "folder-plus": '<path d="M3 7h6l2 2h10v10H3z M12 12v5M9.5 14.5h5"/>',
    "star": '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
    "more": '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.7 2.7L16.5 9.5"/>',
    "dot": '<circle cx="12" cy="12" r="5"/>',
    "stop": '<rect x="7" y="7" width="10" height="10" rx="1.5"/>',
    "chevron-left": '<path d="m15 6-6 6 6 6"/>',
    "chevron-right": '<path d="m9 6 6 6-6 6"/>',
}


def _svg(body: str, color: str, fill: str = "none", width: float = 1.8) -> bytes:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{fill}" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
            f'stroke-linejoin="round">{body}</svg>').encode()


def _render(data: bytes, size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(data)).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def icon(name: str, color: str | None = None, *, fill: str = "none") -> QIcon:
    result = QIcon()
    data = _svg(ICONS[name], color or C["text2"], fill)
    for size in (16, 20, 24, 32, 48):
        result.addPixmap(_render(data, size))
    return result


def app_icon_path():
    return files("dictation4me").joinpath("assets/dictation4me.svg")


def app_icon() -> QIcon:
    return QIcon(str(app_icon_path()))


def state_icon(look: str) -> QIcon:
    """Application icon with a coloured state badge, for the tray."""
    base = QSvgRenderer(QByteArray(app_icon_path().read_bytes()))
    result = QIcon()
    for size in (16, 22, 24, 32, 48, 64):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        base.render(painter, QRectF(0, 0, size, size))
        if look != "idle":
            radius = size * .22
            painter.setPen(QColor(C["bar"]))
            painter.setBrush(QColor(LOOK.get(look, C["text3"])))
            painter.drawEllipse(QRectF(size - 2 * radius - 1, size - 2 * radius - 1, 2 * radius, 2 * radius))
        painter.end()
        result.addPixmap(pixmap)
    return result


def stylesheet() -> str:
    s = """
QWidget { color: @text; font-size: 10pt; }
QMainWindow, QDialog, #page, #pageBody, #livePanel { background: @bg; }
QScrollArea { background: @bg; border: none; }
QScrollArea > QWidget > QWidget#pageBody { background: @bg; }
QToolTip { background: @raise; color: @text; border: 1px solid @hair_strong; padding: 3px 6px; }

#topbar { background: @bar; border-bottom: 1px solid @hair; }
#brand { color: @text; font-weight: 600; font-size: 10.5pt; }
#listPane { background: @bar; border-right: 1px solid @hair; }
#rail { background: @bar; border-left: 1px solid @hair; }
#docBar, #docFoot { border-bottom: 1px solid @hair; }
#docFoot { border-bottom: none; border-top: 1px solid @hair; }
#listFoot { border-top: 1px solid @hair; }
#banner { background: rgba(255,123,123,30); border-bottom: 1px solid rgba(255,123,123,80); }
#savebar { background: @bar; border-top: 1px solid @hair; }
#settingsTree { background: @bar; border: none; border-right: 1px solid @hair; outline: 0; padding: 8px 0; }
#settingsTree::item { padding: 5px 14px; color: @text2; border: none; }
#settingsTree::item:selected { color: @h1; background: @raise; }
#settingsTree::item:hover { color: @amber; }

QPushButton { border: 1px solid @hair_strong; border-radius: 6px; padding: 4px 11px;
              background: transparent; color: @text; min-height: 18px; }
QPushButton:hover { border-color: @amber; color: #ffffff; }
QPushButton:pressed { background: @raise; }
QPushButton:disabled { color: @text3; border-color: @hair; }
QPushButton:focus { outline: none; border-color: @link; }
QPushButton[variant="primary"] { border-color: rgba(124,196,255,140); background: rgba(124,196,255,30);
                                 color: @link; font-weight: 600; }
QPushButton[variant="primary"]:hover { border-color: @amber; color: @amber; }
QPushButton[variant="primary"]:disabled { color: @text3; border-color: @hair; background: transparent; }
QPushButton[variant="link"] { border: none; padding: 2px 4px; color: @link; background: transparent; }
QPushButton[variant="link"]:hover { color: @amber; }
QPushButton[variant="danger"] { color: @red; }
QPushButton[variant="danger"]:hover { border-color: @red; color: @red; }
QPushButton[variant="tool"] { border: 1px solid transparent; padding: 3px 8px; color: @text2; }
QPushButton[variant="tool"]:hover { border-color: @hair_strong; color: #ffffff; }
QPushButton[variant="tool"]:checked { color: @h1; background: @raise; border-color: @hair_strong; }
QPushButton[variant="record"] { border: 1px solid transparent; padding: 3px 8px; color: @text2; }
QPushButton[variant="record"]:hover { border-color: @red; color: #ffffff; }
QPushButton[variant="record"][on="true"] { color: @red; border-color: rgba(255,123,123,120);
                                           background: rgba(255,123,123,25); }
QPushButton[variant="tab"] { border: none; border-bottom: 2px solid transparent; border-radius: 0;
                             padding: 10px 10px 8px 10px; color: @text2; }
QPushButton[variant="tab"]:hover { color: #ffffff; }
QPushButton[variant="tab"]:checked { color: @h1; border-bottom-color: @h1; }
QPushButton[variant="scope"] { border: none; padding: 2px 4px; color: @text3; }
QPushButton[variant="scope"]:hover { color: @amber; }
QPushButton[variant="scope"]:checked { color: @h2; text-decoration: underline; }
QPushButton[variant="chip"] { border-radius: 14px; padding: 3px 6px 3px 10px; background: @raise; }
QPushButton[variant="pill"] { border-radius: 6px; padding: 3px 6px 3px 8px; color: @text3; background: @field; }
QToolButton { border: 1px solid transparent; border-radius: 6px; padding: 3px; color: @text2; }
QToolButton:hover { border-color: @hair_strong; }
QToolButton::menu-indicator { image: none; width: 0; }
QToolButton#fold { border: none; color: @h2; font-weight: 600; padding: 2px 0; }

QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox {
    background: @field; border: 1px solid @hair_strong; border-radius: 6px; padding: 4px 6px;
    selection-background-color: @select; selection-color: #ffffff; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus { border-color: @link; }
QLineEdit:disabled, QComboBox:disabled { color: @text3; }
QComboBox { padding-right: 18px; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background: @raise; border: 1px solid @hair_strong;
                              selection-background-color: @select; outline: 0; }
QPlainTextEdit[readOnly="true"] { color: @text2; }

#noteTitle { font-size: 18pt; font-weight: 700; color: @h1; border: none; background: transparent; padding: 0; }
#noteTags, #noteFolder { border: none; background: transparent; color: @h2; padding: 2px 0; }
#noteTags { color: @text2; }
#noteEditor, #notePreview { border: none; background: transparent; font-size: 11pt; padding: 0; }
#notePreview { color: @text; }
#metaRule { background: @hair; max-height: 1px; min-height: 1px; }

QListWidget#noteList { background: @bar; border: none; outline: 0; }
QListWidget#noteList::item { border-bottom: 1px solid @hair; padding: 0; }
QListWidget#noteList::item:selected { background: @raise; border-left: 2px solid @h1; }
QListWidget#noteList::item:hover:!selected { background: rgba(157,183,255,10); }
#entryTitle { font-weight: 600; color: @text; }
#entryTitle[selected="true"] { color: @h1; }
#entryWhen, #entryExcerpt { color: @text3; font-size: 9pt; }
#entryPin { color: @amber; }

QLabel[role="h1"] { color: @h1; font-size: 16pt; font-weight: 700; }
QLabel[role="h2"] { color: @h2; font-size: 12pt; font-weight: 600; padding-bottom: 3px;
                    border-bottom: 1px solid rgba(127,211,199,56); }
QLabel[role="h3"] { color: @h3; font-weight: 600; }
QLabel[role="h4"] { color: @h2; font-size: 8.5pt; font-weight: 600; letter-spacing: 1px; }
QLabel[role="lead"] { color: @text2; }
QLabel[role="muted"] { color: @text3; }
QLabel[role="hint"] { color: @text3; font-size: 9pt; }
QLabel[role="crumb"] { color: @text3; }
QLabel[role="kbd"] { font-family: "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", monospace;
                     font-size: 8pt; border: 1px solid @hair_strong; border-radius: 4px;
                     padding: 0 4px; background: @raise; color: @text2; }
QLabel[role="tag"] { color: @amber; border: 1px solid rgba(255,184,107,90); border-radius: 4px;
                     padding: 0 5px; font-size: 8.5pt; }
QLabel[role="badge"] { color: @bar; background: @amber; border-radius: 7px; padding: 0 5px;
                       font-size: 8pt; font-weight: 700; }
QLabel[role="reason"] { color: @amber; }
QLabel[status="ok"] { color: @green; }
QLabel[status="bad"] { color: @amber; }
QLabel[status="error"] { color: @red; }
QLabel#chipState { font-weight: 600; }

QLabel#dot { min-width: 8px; max-width: 8px; min-height: 8px; max-height: 8px; border-radius: 4px;
             background: @text3; }
QLabel#dot[look="idle"] { background: @green; }
QLabel#dot[look="recording"] { background: @red; }
QLabel#dot[look="busy"] { background: @amber; }
QLabel#dot[look="ready"] { background: @link; }
QLabel#dot[look="error"] { background: @red; }

#statusLine, #liveStrip, #card { background: @raise; border: 1px solid @hair; border-radius: 8px; }
#statusLine[look="recording"], #liveStrip { border-color: rgba(255,123,123,110); }
#statusLine[look="ready"] { border-color: rgba(124,196,255,120); }
#statusLine[look="error"] { border-color: rgba(255,123,123,110); }
#liveStrip[busy="true"] { border-color: rgba(255,184,107,110); }
#row { border-bottom: 1px solid @hair; }

#toast { background: @raise; border: 1px solid @hair_strong; border-radius: 8px; padding: 8px 14px; }
#toast[error="true"] { border-color: @red; color: @red; }

QStatusBar { background: @bar; border-top: 1px solid @hair; color: @text3; }
QStatusBar QLabel { color: @text3; font-size: 9pt; }
QSplitter::handle { background: @hair; }
QMenu { background: @raise; border: 1px solid @hair_strong; padding: 4px; }
QMenu::item { padding: 5px 18px; border-radius: 4px; }
QMenu::item:selected { background: rgba(124,196,255,30); color: #ffffff; }
QMenu::separator { height: 1px; background: @hair; margin: 4px 6px; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 0; }
QScrollBar::handle:vertical { background: @hair_strong; border-radius: 4px; min-height: 28px; margin: 2px; }
QScrollBar:horizontal { height: 10px; background: transparent; margin: 0; }
QScrollBar::handle:horizontal { background: @hair_strong; border-radius: 4px; min-width: 28px; margin: 2px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QCheckBox { spacing: 8px; }
QMessageBox QLabel { color: @text; }
"""
    for key in sorted(C, key=len, reverse=True):
        s = s.replace("@" + key, C[key])
    return s


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: C["bg"], QPalette.ColorRole.WindowText: C["text"],
        QPalette.ColorRole.Base: C["field"], QPalette.ColorRole.AlternateBase: C["raise"],
        QPalette.ColorRole.Text: C["text"], QPalette.ColorRole.Button: C["raise"],
        QPalette.ColorRole.ButtonText: C["text"], QPalette.ColorRole.Highlight: C["select"],
        QPalette.ColorRole.HighlightedText: "#ffffff", QPalette.ColorRole.ToolTipBase: C["raise"],
        QPalette.ColorRole.ToolTipText: C["text"], QPalette.ColorRole.PlaceholderText: C["text3"],
        QPalette.ColorRole.Link: C["link"],
    }
    for role, value in roles.items():
        palette.setColor(role, QColor(value))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(C["text3"]))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(C["text3"]))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet())


PREVIEW_CSS = f"""
h1 {{ color: {C['h1']}; font-size: 17pt; }}
h2 {{ color: {C['h2']}; font-size: 13pt; }}
h3 {{ color: {C['h3']}; font-size: 11pt; }}
strong {{ color: {C['strong']}; }}
em {{ color: {C['green']}; font-style: normal; }}
code {{ color: #ffa3c4; background: #262038; }}
pre {{ background: {C['field']}; }}
"""
