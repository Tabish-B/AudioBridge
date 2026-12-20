"""In-workspace trial for reviewing Devanagari and creating IPA tiers."""

import xml.etree.ElementTree as ET
from pathlib import Path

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
    QVBoxLayout,
    QWidget,
)

from converter.eaf_alignment import add_reference_tier, read_timed_tiers, save_eaf

from .ipa_converter_dialog import IPAReviewPanel
from .widgets import card, label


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
        input_card, layout = card()
        outer_setup.addWidget(input_card, 1)
        outer_setup.addStretch()
        self.stack.addWidget(setup)
        layout.addWidget(label("Source transcription", "heading"))
        layout.addWidget(
            QLabel("Choose text or an ELAN file. Review takes place here in the workspace.")
        )
        self.source = QTextEdit()
        self.source.setPlaceholderText("Enter Devanagari text…")
        self.source.setMinimumHeight(180)
        actions = QHBoxLayout()
        load = QPushButton("Open ELAN file…")
        load.clicked.connect(self._load)
        actions.addWidget(load)
        self.clear = QPushButton("Use text input")
        self.clear.clicked.connect(self._text_mode)
        actions.addWidget(self.clear)
        self.clear.hide()
        actions.addStretch()
        layout.addLayout(actions)
        self.tier = QComboBox()
        self.tier.hide()
        layout.addWidget(self.tier)
        layout.addWidget(self.source)
        self.tier.currentIndexChanged.connect(self._show_tier)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.generate = QPushButton("Review IPA in workspace")
        self.generate.setObjectName("primary")
        self.generate.clicked.connect(self._review)
        review_row = QHBoxLayout()
        review_row.addWidget(self.generate)
        review_row.addStretch()
        layout.addLayout(review_row)
        result = QWidget()
        result_outer = QVBoxLayout(result)
        result_card, result_layout = card()
        result_outer.addWidget(result_card, 1)
        result_layout.addWidget(label("Reviewed transcription", "heading"))
        self.stack.addWidget(result)
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        result_layout.addWidget(self.output)
        self.tier_name = QLineEdit("IPA")
        result_layout.addWidget(QLabel("ELAN output tier name"))
        result_layout.addWidget(self.tier_name)
        self.placement = QComboBox()
        self.placement.addItem("After source tier", "after_source")
        self.placement.addItem("At end of tier list", "end")
        result_layout.addWidget(self.placement)
        self.result_message = QLabel()
        result_layout.addWidget(self.result_message)
        result_actions = QHBoxLayout()
        self.copy = QPushButton("Copy IPA")
        self.copy.clicked.connect(
            lambda: QApplication.clipboard().setText(self.output.toPlainText())
        )
        result_actions.addWidget(self.copy)
        self.save = QPushButton("Export")
        self.save.clicked.connect(self._save)
        result_actions.addWidget(self.save)
        back = QPushButton("Back to input")
        back.clicked.connect(self._back)
        result_actions.addWidget(back)
        result_actions.addStretch()
        result_layout.addLayout(result_actions)

    def _text_mode(self):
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
            _, _, tiers = read_timed_tiers(path)
            if not tiers:
                raise ValueError("No timed source tiers found.")
        except (OSError, ValueError, ET.ParseError) as exc:
            self.feedback.setText(str(exc))
            return
        self.source_path = Path(path)
        self.tiers = tiers
        self.tier.blockSignals(True)
        self.tier.clear()
        self.tier.addItems([tier["id"] for tier in tiers])
        self.tier.blockSignals(False)
        self.tier.show()
        self.clear.show()
        self.source.setReadOnly(True)
        self._show_tier()

    def _show_tier(self, *_):
        if not self.tiers:
            return
        from converter.eaf_alignment import join_source_annotations

        tier = self.tiers[self.tier.currentIndex()]
        self.source.setPlainText(join_source_annotations(tier["annotations"]))
        self.feedback.setText(f"{self.source_path.name} · {len(tier['annotations'])} timed blocks")

    def _review(self):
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
            self.feedback.setText(str(exc))
            return
        self.review.completed.connect(self._complete)
        self.review.cancelled.connect(self._back)
        self.stack.addWidget(self.review)
        self.stack.setCurrentWidget(self.review)

    def _complete(self, blocks):
        self.blocks = blocks
        self.output.setPlainText(" ".join(blocks) if self.source_path else blocks[0])
        self.copy.setVisible(not self.source_path)
        self.tier_name.setVisible(bool(self.source_path))
        self.placement.setVisible(bool(self.source_path))
        self.save.setText("Export new EAF…" if self.source_path else "Export text…")
        self.result_message.setText("Original source files remain unchanged.")
        self.stack.setCurrentIndex(2)

    def _back(self):
        if self.review:
            self.review.stop_playback()
            self.stack.removeWidget(self.review)
            self.review.deleteLater()
            self.review = None
        self.stack.setCurrentIndex(0)

    def _save(self):
        if self.blocks is None:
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
                save_eaf(tree, destination)
                self.result_message.setText(f"Saved {destination.name}.")
        except (OSError, ValueError, StopIteration, ET.ParseError) as exc:
            self.result_message.setText(str(exc) or "Source tier no longer exists.")
