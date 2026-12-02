"""Small reusable widgets and helpers for the notebook."""
from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


def set_prop(widget: QWidget, name: str, value) -> None:
    """Set a dynamic property used by the stylesheet and re-polish the widget."""
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def label(text: str = "", role: str | None = None, *, wrap: bool = False, name: str | None = None) -> QLabel:
    result = QLabel(text)
    if role:
        result.setProperty("role", role)
    if name:
        result.setObjectName(name)
    result.setWordWrap(wrap)
    result.setTextFormat(Qt.TextFormat.PlainText)
    return result


def button(text: str = "", variant: str | None = None, *, tip: str | None = None, icon=None,
           checkable: bool = False, name: str | None = None) -> QPushButton:
    result = QPushButton(text)
    if variant:
        result.setProperty("variant", variant)
    if tip:
        result.setToolTip(tip)
    if icon is not None:
        result.setIcon(icon)
    if name:
        result.setObjectName(name)
    result.setCheckable(checkable)
    result.setCursor(Qt.CursorShape.PointingHandCursor)
    return result


def dot(look: str = "offline") -> QLabel:
    result = QLabel()
    result.setObjectName("dot")
    result.setProperty("look", look)
    return result


def hbox(*items, spacing: int = 6, margins=(0, 0, 0, 0)) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    layout.setContentsMargins(*margins)
    for item in items:
        if item is None:
            layout.addStretch(1)
        elif isinstance(item, QWidget):
            layout.addWidget(item)
        else:
            layout.addLayout(item)
    return layout


def combo_fill(combo: QComboBox, items: Iterable[tuple[str, str]]) -> None:
    """Replace items, keeping the current value when it still exists. Emits nothing."""
    current = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    for value, text in items:
        combo.addItem(text, value)
    index = combo.findData(current)
    combo.setCurrentIndex(index if index >= 0 else 0)
    combo.blockSignals(False)


def combo_set(combo: QComboBox, value) -> None:
    index = combo.findData(value)
    if index < 0 and value is not None:
        index = combo.findData(str(value))
    combo.setCurrentIndex(max(index, 0))


def combo_value(combo: QComboBox) -> str:
    value = combo.currentData()
    return "" if value is None else str(value)


class LayoutButton(QPushButton):
    """Push button whose content is a layout of labels (keycaps, dots, badges)."""

    def __init__(self, variant: str, *widgets: QWidget, tip: str | None = None):
        super().__init__()
        self.setProperty("variant", variant)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tip:
            self.setToolTip(tip)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 2, 6, 2)
        layout.setSpacing(7)
        for widget in widgets:
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(widget)

    def sizeHint(self):  # noqa: N802 - Qt API
        hint = self.layout().sizeHint()
        hint.setHeight(max(hint.height(), 28))
        return hint

    def minimumSizeHint(self):  # noqa: N802 - Qt API
        return self.sizeHint()


class Fold(QWidget):
    """Collapsible section (a <details> equivalent)."""

    def __init__(self, title: str, *, expanded: bool = False):
        super().__init__()
        self.header = QToolButton()
        self.header.setObjectName("fold")
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.body = QWidget()
        self.body.setVisible(expanded)
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 4, 0, 0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.body)
        self.header.toggled.connect(self._toggled)
        self.set_title(title)
        self._toggled(expanded)

    def set_title(self, title: str) -> None:
        self.header.setText(title)

    def _toggled(self, on: bool) -> None:
        self.header.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.body.setVisible(on)

    def add(self, widget: QWidget) -> QWidget:
        self.body_layout.addWidget(widget)
        return widget


Action = tuple[str, Callable[[], object], str | None]


class Rows(QWidget):
    """A compact list of 'text  [button] [button]' rows, rebuilt on demand."""

    def __init__(self, empty: str = ""):
        super().__init__()
        self.empty = empty
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(0)
        self.count = 0
        self.set_rows([])

    def set_rows(self, rows: list[tuple[str, list[Action]]], empty: str | None = None) -> None:
        while self.layout_.count():
            item = self.layout_.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()  # detach now; deletion is deferred
                widget.setParent(None)
                widget.deleteLater()
        self.count = len(rows)
        if not rows:
            self.layout_.addWidget(label(empty if empty is not None else self.empty, "muted", wrap=True))
            return
        for text, actions in rows:
            row = QFrame()
            row.setObjectName("row")
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 4, 0, 4)
            line.setSpacing(4)
            caption = label(text, wrap=True)
            caption.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            line.addWidget(caption, 1)
            for text_, callback, variant in actions:
                widget = button(text_, variant or "link")
                widget.clicked.connect(lambda _=False, cb=callback: cb())
                line.addWidget(widget)
            self.layout_.addWidget(row)


class Toast(QLabel):
    """Transient bottom-centre message. Never contains note text or keys."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setMaximumWidth(560)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, message: str, *, is_error: bool = False) -> None:
        self.setText(message[:280])
        set_prop(self, "error", "true" if is_error else "false")
        width = self.fontMetrics().horizontalAdvance(self.text()) + 40
        self.setFixedWidth(min(max(width, 160), 560))
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self.timer.start(8000 if is_error else 3500)

    def place(self) -> None:
        parent = self.parentWidget()
        if parent:
            self.adjustSize()
            self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 40)
