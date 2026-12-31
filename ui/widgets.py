"""Small shared widgets for the desktop workspace."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class InterfaceMark(QLabel):
    """Request fresh pixels when the window moves between displays."""

    def __init__(self, icon, size):
        super().__init__()
        self.icon = icon
        self.size_hint = QSize(size, size)
        self.ratio = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(self.size_hint)

    def paintEvent(self, event):
        ratio = self.devicePixelRatioF()
        if self.ratio != ratio:
            self.ratio = ratio
            self.setPixmap(self.icon.pixmap(self.size_hint, ratio))
        super().paintEvent(event)


def label(text, name=None):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, callback, name=None):
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if name:
        widget.setObjectName(name)
    widget.clicked.connect(callback)
    return widget


def card(name="card"):
    widget = QFrame()
    widget.setObjectName(name)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)
    return widget, layout


def clock(milliseconds):
    seconds = max(0, int(milliseconds / 1000))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


class FileQueue(QListWidget):
    def __init__(self):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.model().rowsInserted.connect(self.fit_rows)
        self.model().rowsRemoved.connect(self.fit_rows)
        self.model().modelReset.connect(self.fit_rows)
        self.fit_rows()

    def fit_rows(self, *_):
        self.setFixedHeight(min(180, max(54, self.count() * 38 + 8)))

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count() == 0:
            painter = QPainter(self.viewport())
            painter.setPen(QColor("#a1b1a8"))
            painter.drawText(
                self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, "No recordings in queue"
            )
            painter.end()

    def add_file(self, path):
        item = QListWidgetItem()
        item.setToolTip(str(path))
        item.setData(Qt.ItemDataRole.AccessibleTextRole, path.name)
        self.addItem(item)
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(10, 6, 10, 6)
        name = label(path.name)
        name.setToolTip(str(path))
        name.setMinimumWidth(0)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(name, 1)
        fmt = label(path.suffix[1:].upper(), "muted")
        fmt.setFixedWidth(55)
        layout.addWidget(fmt)
        state = label("Ready", "state")
        state.setFixedWidth(64)
        layout.addWidget(state)
        item.setSizeHint(row.sizeHint())
        self.setItemWidget(item, row)

    def set_status(self, index, text):
        self.itemWidget(self.item(index)).findChild(QLabel, "state").setText(text)

    def status(self, index):
        return self.itemWidget(self.item(index)).findChild(QLabel, "state").text()
