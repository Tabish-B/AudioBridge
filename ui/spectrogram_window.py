"""A larger, linked window for close inspection of spectral views."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollBar,
    QVBoxLayout,
)

from .audio_plot import AudioPlot
from .widgets import clock


class SpectrogramWindow(QDialog):
    def __init__(self, preview, view, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AudioBridge · Spectral focus")
        self.resize(1100, 700)
        self.setMinimumSize(620, 420)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.title = QLabel(f"{preview['spectral_channel']} · {view}")
        toolbar.addWidget(self.title, 1)
        self.zoom = QComboBox()
        self.zoom.addItems(["Full recording", "30 s", "2 min", "10 min", "Custom"])
        toolbar.addWidget(self.zoom)
        self.zoom.currentIndexChanged.connect(self._set_zoom)
        for text, factor in [("+", 0.5), ("−", 2)]:
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, value=factor: self._zoom(value))
            toolbar.addWidget(button)
        layout.addLayout(toolbar)

        self.plot = AudioPlot()
        self.plot.view = view
        self.plot.set_preview(preview)
        self.plot.setMinimumHeight(240)
        self.plot.setToolTip(
            "Click to seek. Use the mouse wheel with Command/Ctrl to zoom in or out."
        )
        layout.addWidget(self.plot, 1)
        self.scroll = QScrollBar(Qt.Orientation.Horizontal)
        self.scroll.valueChanged.connect(self._scroll)
        layout.addWidget(self.scroll)
        self.readout = QLabel(
            "Move over the spectrogram to inspect time, frequency, and feature value."
        )
        self.readout.setWordWrap(True)
        layout.addWidget(self.readout)
        self.plot.spectral_cursor.connect(self._show_cursor)
        self.plot.seek.connect(self.parent()._seek)
        self.plot.zoom_requested.connect(self._zoom_at)
        self.window_seconds = None
        self._set_zoom()

    def set_position(self, milliseconds):
        self.plot.position = milliseconds
        self.plot.update()

    def _set_zoom(self, index=None):
        if self.zoom.currentIndex() != 4:
            self.window_seconds = [None, 30, 120, 600][self.zoom.currentIndex()]
        duration = self.plot.preview["seconds"]
        span = min(duration, self.window_seconds or duration)
        self.plot.window_seconds = span
        self.scroll.setRange(0, max(0, round((duration - span) * 1000)))
        self.scroll.setPageStep(max(1, round(span * 1000)))
        self.scroll.setSingleStep(max(1, round(span * 100)))
        self.scroll.setVisible(self.scroll.maximum() > 0)
        self.plot.offset = self.scroll.value() / 1000
        self.plot.update()

    def _scroll(self, value):
        self.plot.offset = value / 1000
        self.plot.update()

    def _zoom(self, factor, anchor=None):
        duration = self.plot.preview["seconds"]
        span = self.plot.visible_seconds()
        anchor = self.plot.offset + span / 2 if anchor is None else anchor
        fraction = (anchor - self.plot.offset) / span
        new_span = min(duration, max(0.01, span * factor))
        self.zoom.blockSignals(True)
        self.zoom.setCurrentIndex(0 if new_span >= duration else 4)
        self.zoom.blockSignals(False)
        self.window_seconds = None if new_span >= duration else new_span
        self._set_zoom()
        self.scroll.setValue(round(max(0, anchor - fraction * new_span) * 1000))

    def _zoom_at(self, factor, anchor):
        self._zoom(factor, anchor)

    def _show_cursor(self, time, axis_value, value):
        if self.plot.view == "MFCC":
            axis = f"Coefficient {axis_value:g}"
            unit = "coefficient"
        else:
            axis = f"{axis_value:,.1f} Hz"
            unit = "dBFS/Hz" if self.plot.view == "Spectrogram" else "dB (Mel)"
        self.readout.setText(
            f"{clock(time * 1000)} · {axis} · {value:.2f} {unit} · {self.plot.preview['spectral_channel']}"
        )
