"""In-workspace trial for reviewing Devanagari and creating IPA tiers."""

import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from converter.eaf_alignment import add_reference_tier, read_timed_tiers, save_eaf
from converter.tier_names import source_index

from .ipa_converter_dialog import IPAReviewPanel
from .resources import set_action_icon
from .widgets import card, label


class IPAPreview(QTextEdit):
    """Show gap details directly inside the preview without waiting for a native tooltip."""

    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.hint = QLabel(self.viewport())
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hint.setStyleSheet(
            "background:#26352c;color:#f3f7ef;border:1px solid #728a73;border-radius:6px;padding:8px;"
        )
        self.hint.hide()
        self.textChanged.connect(self.hint.hide)
        self.verticalScrollBar().valueChanged.connect(self.hint.hide)
        self.horizontalScrollBar().valueChanged.connect(self.hint.hide)

    def viewportEvent(self, event):
        if hasattr(self, "hint"):
            if event.type() in (QEvent.Type.MouseMove, QEvent.Type.HoverMove):
                self._show_gap(event.position().toPoint())
            elif event.type() in (QEvent.Type.Leave, QEvent.Type.Hide, QEvent.Type.Resize):
                self.hint.hide()
            elif event.type() == QEvent.Type.ToolTip:
                self._show_gap(event.pos())
                return True
        return super().viewportEvent(event)

    def _show_gap(self, pos):
        cursor = self.cursorForPosition(pos)
        # Qt returns the nearest caret, which can be on either side of the marker.
        for direction in (
            QTextCursor.MoveOperation.NextCharacter,
            QTextCursor.MoveOperation.PreviousCharacter,
        ):
            span = QTextCursor(cursor)
            if not span.movePosition(direction, QTextCursor.MoveMode.KeepAnchor):
                continue
            if span.selectedText() != "…":
                continue
            bounds = self.cursorRect(cursor).united(self.cursorRect(span))
            if not bounds.adjusted(-2, 0, 2, 0).contains(pos):
                continue
            span.setPosition(span.selectionEnd())
            tip = span.charFormat().toolTip()
            if not tip:
                continue
            self.hint.setText(tip)
            self.hint.adjustSize()
            x = max(0, min(bounds.left(), self.viewport().width() - self.hint.width()))
            y = bounds.bottom() + 5
            if y + self.hint.height() > self.viewport().height():
                y = max(0, bounds.top() - self.hint.height() - 5)
            self.hint.move(x, y)
            self.hint.raise_()
            self.hint.show()
            return
        self.hint.hide()


class IPATrialPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.source_path = None
        self.tiers = []
        self.review = None
        self.blocks = None
        self.stack = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.addWidget(self.stack)
        setup = QWidget()
        outer_setup = QVBoxLayout(setup)
        self.stack.addWidget(setup)
        input_card, card_layout = card()
        outer_setup.addWidget(input_card)
        header = QHBoxLayout()
        self.toggle = QToolButton()
        self.toggle.setCheckable(True)
        self.toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.toggle.setAccessibleName("Expand source transcription")
        self.toggle.hide()
        header.addWidget(self.toggle)
        header.addWidget(label("Source transcription", "heading"), 1)
        self.load = QPushButton("Open ELAN file…")
        set_action_icon(self.load, "action-folder")
        self.load.clicked.connect(self._load)
        header.addWidget(self.load)
        card_layout.addLayout(header)
        self.summary = label("", "muted")
        self.summary.setWordWrap(True)
        self.summary.hide()
        card_layout.addWidget(self.summary)
        self.details = QWidget()
        card_layout.addWidget(self.details)
        layout = QVBoxLayout(self.details)
        layout.setContentsMargins(0, 0, 0, 0)
        self.toggle.toggled.connect(self._expand_source)
        self.instructions = label(
            "Open an ELAN file to generate IPA automatically, or paste Devanagari below.", "muted"
        )
        self.instructions.setWordWrap(True)
        layout.addWidget(self.instructions)
        self.source = QTextEdit()
        self.source.setPlaceholderText("Enter Devanagari text…")
        self.source.setMinimumHeight(85)
        self.clear = QPushButton("Use text input")
        self.clear.clicked.connect(self._text_mode)
        self.clear.hide()
        self.tier = QComboBox()
        self.tier.hide()
        controls = QHBoxLayout()
        controls.addWidget(self.tier, 1)
        controls.addWidget(self.clear)
        layout.addLayout(controls)
        layout.addWidget(self.source)
        self.tier.currentIndexChanged.connect(self._show_tier)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.generate = QPushButton("Generate IPA")
        self.generate.setObjectName("primary")
        set_action_icon(self.generate, "nav-trial")
        self.generate.clicked.connect(self._review)
        review_row = QHBoxLayout()
        review_row.addWidget(self.generate)
        review_row.addStretch()
        layout.addLayout(review_row)
        result_card, result_layout = card()
        self.result_card = result_card
        outer_setup.addWidget(result_card, 2)
        result_card.hide()
        result_layout.addWidget(label("IPA preview", "heading"))
        self.output = IPAPreview()
        self.output.setMinimumHeight(135)
        result_layout.addWidget(self.output)
        self.tier_name = QLineEdit("IPA")
        self.options = QPushButton("Tier settings")
        self.options.setCheckable(True)
        result_layout.addWidget(self.options)
        self.options.toggled.connect(self.tier_name.setVisible)
        self.options.toggled.connect(lambda checked: self.placement.setVisible(checked))
        self.tier_name.setToolTip("Name of the new IPA tier")
        result_layout.addWidget(self.tier_name)
        self.placement = QComboBox()
        self.placement.addItem("After source tier", "after_source")
        self.placement.addItem("At end of tier list", "end")
        result_layout.addWidget(self.placement)
        self.result_message = QLabel()
        self.result_message.setWordWrap(True)
        result_layout.addWidget(self.result_message)
        result_actions = QHBoxLayout()
        self.edit = QPushButton("Review words")
        set_action_icon(self.edit, "action-edit")
        self.edit.clicked.connect(lambda: self.stack.setCurrentWidget(self.review))
        result_actions.addWidget(self.edit)
        self.copy = QPushButton("Copy IPA")
        set_action_icon(self.copy, "action-copy")
        self.copy.clicked.connect(
            lambda: QApplication.clipboard().setText(self.output.toPlainText())
        )
        result_actions.addWidget(self.copy)
        self.save = QPushButton("Export")
        self.save.setObjectName("primary")
        set_action_icon(self.save, "action-export")
        self.save.clicked.connect(self._save)
        result_actions.addWidget(self.save)
        result_actions.addStretch()
        result_layout.addLayout(result_actions)

        self.source.textChanged.connect(self._invalidate)

    def _expand_source(self, expanded):
        self.details.setVisible(expanded)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        action = "Collapse source transcription" if expanded else "Expand source transcription"
        self.toggle.setAccessibleName(action)
        self.toggle.setToolTip(action)

    def _text_mode(self):
        self._invalidate()
        self.source_path = None
        self.tiers = []
        self.tier.hide()
        self.clear.hide()
        self.source.setReadOnly(False)
        self.source.clear()
        self.feedback.setText("Text input")

    def _load(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open ELAN transcription", "", "ELAN files (*.eaf)"
        )
        if not path:
            return
        try:
            _, root, tiers = read_timed_tiers(path)
            if not tiers:
                raise ValueError("No timed source tiers found.")
        except (OSError, ValueError, ET.ParseError) as exc:
            self.toggle.setChecked(True)
            self.feedback.show()
            self.feedback.setText(str(exc))
            return
        self._invalidate()
        self.source_path = Path(path)
        self.tiers = tiers
        self.tier.blockSignals(True)
        self.tier.clear()
        self.tier.addItems([tier["id"] for tier in tiers])
        names = {t.get("TIER_ID") for t in root if t.get("TIER_ID")}
        name = "IPA"
        suffix = 2
        while name in names:
            name = f"IPA {suffix}"
            suffix += 1
        self.tier_name.setText(name)
        self.tier.setCurrentIndex(source_index(tiers))
        self.tier.blockSignals(False)
        self.tier.show()
        self.clear.show()
        self.source.setReadOnly(True)
        self._show_tier()
        self._review()

    def _show_tier(self, *_):
        if not self.tiers:
            return
        from converter.eaf_alignment import join_source_annotations

        self._invalidate()
        tier = self.tiers[self.tier.currentIndex()]
        self.source.setPlainText(join_source_annotations(tier["annotations"]))
        self.feedback.setText(f"{self.source_path.name} · {len(tier['annotations'])} timed blocks")

    def _review(self):
        self._invalidate()
        if self.source_path:
            annotations = self.tiers[self.tier.currentIndex()]["annotations"]
            blocks = [item["text"] for item in annotations]
            intervals = [(item["start"], item["end"]) for item in annotations]
        else:
            blocks = [self.source.toPlainText()]
            intervals = None
        if not any(block.strip() for block in blocks):
            self.feedback.setText("Enter text or open a timed ELAN tier first.")
            return
        try:
            self.review = IPAReviewPanel(blocks, self, intervals)
        except (OSError, ValueError) as exc:
            self.toggle.setChecked(True)
            self.feedback.show()
            self.feedback.setText(str(exc))
            return
        self.review.completed.connect(self._preview)
        self.stack.addWidget(self.review)
        self.options.setChecked(False)
        self.options.setVisible(bool(self.source_path))
        self.tier_name.hide()
        self.placement.hide()
        self.save.setText("Export new EAF…" if self.source_path else "Export text…")
        self._preview()

    def _preview(self):
        parts, missing, gaps = self.review.draft_parts()
        blocks = ["".join(block) for block in parts]
        self.blocks = blocks
        self.output.clear()
        cursor = QTextCursor(self.output.document())
        plain = QTextCharFormat()
        cursor.beginEditBlock()
        for block, words in enumerate(parts):
            if block:
                cursor.insertBlock()
            start = 0
            for index, _ in enumerate(words):
                gap = gaps.get((block, index))
                if gap is None:
                    continue
                serial, word = gap
                cursor.insertText("".join(words[start:index]), plain)
                marker = QTextCharFormat()
                marker.setForeground(QColor("#ffcd79"))
                marker.setBackground(QColor("#49351c"))
                marker.setToolTip(
                    f'<b style="color:#ffcd79;font-size:16pt">{escape(word)}</b>'
                    f"<br>Block {block + 1} · Word No. {serial}"
                )
                cursor.insertText("…", marker)
                start = index + 1
            cursor.insertText("".join(words[start:]), plain)
        cursor.endEditBlock()
        self.output.moveCursor(QTextCursor.MoveOperation.Start)
        ready = bool(self.review.rows) and not missing
        self.save.setEnabled(ready)
        self.copy.setEnabled(bool(self.output.toPlainText()))
        if not self.review.rows:
            message = "No words found. Choose another source."
        elif missing:
            message = f"Check {missing} words in Review words before export. The draft includes predictions. Hover over … to see the source word and its location."
        else:
            message = "Draft IPA. Check dialect pronunciations against the recording."
        self.result_message.setText(message)
        self.summary.setText(
            f"{self.source_path.name} · {self.tier.currentText()} · {len(blocks)} blocks"
            if self.source_path
            else "Devanagari text"
        )
        self.stack.setCurrentIndex(0)
        self.instructions.hide()
        self.feedback.hide()
        self.summary.show()
        self.toggle.show()
        self.toggle.setChecked(False)
        self._expand_source(False)
        self.result_card.show()
        self.generate.hide()

    def _invalidate(self):
        self.blocks = None
        self.result_card.hide()
        self.summary.hide()
        self.toggle.hide()
        self.details.show()
        self.instructions.show()
        self.feedback.show()
        self.generate.show()
        if self.review:
            self.review.stop_playback()
            self.stack.removeWidget(self.review)
            self.review.deleteLater()
            self.review = None
        self.stack.setCurrentIndex(0)

    def _save(self):
        if self.blocks is None or not self.save.isEnabled():
            return
        if not self.source_path:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export IPA", "transcription.txt", "Text files (*.txt)"
            )
            if path:
                try:
                    Path(path).write_text(self.output.toPlainText(), encoding="utf-8")
                    self.result_message.setText("Text exported.")
                except OSError as exc:
                    self.result_message.setText(str(exc))
            return
        name = self.tier_name.text().strip()
        if not name:
            self.result_message.setText("Enter a tier name.")
            return
        try:
            tree, root, tiers = read_timed_tiers(self.source_path)
            selected = self.tiers[self.tier.currentIndex()]
            source = next(tier for tier in tiers if tier["id"] == selected["id"])
            if source["annotations"] != selected["annotations"]:
                raise ValueError("The source file changed. Reopen it and review again.")
            tree = add_reference_tier(
                tree, root, source, self.blocks, name, self.placement.currentData()
            )
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Export new ELAN file",
                str(self.source_path.with_name(self.source_path.stem + "_IPA.eaf")),
                "ELAN files (*.eaf)",
            )
            if path:
                destination = Path(path)
                if destination.suffix.lower() != ".eaf":
                    destination = destination.with_suffix(".eaf")
                if destination.resolve() == self.source_path.resolve() or (
                    destination.exists() and destination.samefile(self.source_path)
                ):
                    raise ValueError("Choose a different filename to preserve the original EAF.")
                save_eaf(tree, destination)
                self.result_message.setText(f"Saved {destination.name}.")
        except (OSError, ValueError, StopIteration, ET.ParseError) as exc:
            self.result_message.setText(str(exc) or "Source tier no longer exists.")
