"""Review and export IPA blocks aligned to an ELAN transcription tier."""

from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from converter.eaf_alignment import (
    add_reference_tier,
    join_source_annotations,
    read_timed_tiers,
    save_eaf,
    split_ipa_by_reference,
)


class IPAAlignmentDialog(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create a time-linked IPA tier")
        self.resize(1050, 760)
        self.source_path = Path(path)
        self.tree, self.root, self.tiers = read_timed_tiers(path)
        if not self.tiers:
            raise ValueError("No alignable, time-based annotations were found in this EAF file.")
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(f"Source EAF: {self.source_path.name} · Original file will be preserved")
        )
        layout.addWidget(QLabel("Timed source tier"))
        self.source_tier = QComboBox()
        self.source_tier.addItems(
            [f"{tier['id']} · {len(tier['annotations'])} blocks" for tier in self.tiers]
        )
        self.source_tier.currentIndexChanged.connect(self._tier_changed)
        source_row = QHBoxLayout()
        source_row.addWidget(self.source_tier, 1)
        self.copy_source_button = QPushButton("Copy all source text")
        self.copy_source_button.setToolTip(
            "Copy the selected tier’s annotation text as one space-separated transcription."
        )
        self.copy_source_button.clicked.connect(self._copy_source_text)
        source_row.addWidget(self.copy_source_button)
        layout.addLayout(source_row)
        layout.addWidget(
            QLabel(
                "Paste the complete IPA transcription. AudioBridge distributes its words across the timed blocks using each source block’s word count; review every row before saving."
            )
        )
        self.ipa_input = QTextEdit()
        self.ipa_input.setPlaceholderText("Paste the full IPA transcription here…")
        self.ipa_input.setMaximumHeight(110)
        layout.addWidget(self.ipa_input)
        controls = QHBoxLayout()
        self.preview_button = QPushButton("Distribute IPA into blocks")
        self.preview_button.clicked.connect(self._preview)
        controls.addWidget(self.preview_button)
        controls.addWidget(QLabel("Output tier name"))
        existing_tiers = {tier.get("TIER_ID") for tier in self.root if tier.tag == "TIER"}
        suggested_tier = "IPA"
        suffix = 2
        while suggested_tier in existing_tiers:
            suggested_tier = f"IPA {suffix}"
            suffix += 1
        self.tier_name = QLineEdit(suggested_tier)
        self.tier_name.setMaximumWidth(200)
        controls.addWidget(self.tier_name)
        controls.addStretch()
        layout.addLayout(controls)
        placement = QHBoxLayout()
        placement.addWidget(QLabel("Place IPA tier"))
        self.tier_placement = QComboBox()
        self.tier_placement.addItem("Immediately after the selected source tier", "after_source")
        self.tier_placement.addItem("At the end of the tier list", "end")
        placement.addWidget(self.tier_placement, 1)
        layout.addLayout(placement)
        self.status = QLabel(
            "Choose the timed source tier, paste IPA, and review the proposed split."
        )
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            ["Time (s)", "Source annotation", "IPA block · editable"]
        )
        self.table.setColumnWidth(0, 115)
        self.table.setColumnWidth(1, 360)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        actions.addStretch()
        self.save_button = QPushButton("Save new EAF…")
        self.save_button.clicked.connect(self._save)
        self.save_button.setEnabled(False)
        actions.addWidget(self.save_button)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)

    def _selected_tier(self):
        return self.tiers[self.source_tier.currentIndex()]

    def _tier_changed(self):
        self.table.setRowCount(0)
        self.save_button.setEnabled(False)
        self.status.setText("Tier changed. Distribute IPA again to review blocks for this tier.")

    def _copy_source_text(self):
        annotations = self._selected_tier()["annotations"]
        text = join_source_annotations(annotations)
        if not text:
            self.status.setText("The selected tier has no annotation text to copy.")
            return
        QApplication.clipboard().setText(text)
        self.status.setText(
            f"Copied all text from {len(annotations)} timed source blocks to the clipboard."
        )

    def _preview(self):
        try:
            source = self._selected_tier()["annotations"]
            blocks = split_ipa_by_reference(self.ipa_input.toPlainText(), source)
        except (ValueError, IndexError) as exc:
            QMessageBox.warning(self, "Cannot distribute IPA", str(exc))
            return
        self.table.setRowCount(len(source))
        for row, (annotation, block) in enumerate(zip(source, blocks)):
            self.table.setItem(
                row,
                0,
                QTableWidgetItem(
                    f"{annotation['start'] / 1000:.3f}–{annotation['end'] / 1000:.3f}"
                ),
            )
            self.table.setItem(row, 1, QTableWidgetItem(annotation["text"].strip()))
            self.table.setItem(row, 2, QTableWidgetItem(block))
        ipa_words = len(self.ipa_input.toPlainText().split())
        source_words = sum(max(1, len(item["text"].split())) for item in source)
        note = "Review and edit the IPA column. Saving creates a new child tier; source timing remains linked to each Devanagari annotation."
        if ipa_words != source_words:
            note += f" Word counts differ (IPA {ipa_words}; source {source_words}), so some proposed boundaries may need adjustment."
        self.status.setText(note)
        self.save_button.setEnabled(True)

    def _save(self):
        if self.table.rowCount() != len(self._selected_tier()["annotations"]):
            QMessageBox.information(
                self, "Preview the alignment", "Distribute IPA into blocks before saving."
            )
            return
        blocks = [
            self.table.item(row, 2).text() if self.table.item(row, 2) else ""
            for row in range(self.table.rowCount())
        ]
        tier_name = self.tier_name.text().strip()
        if not tier_name:
            QMessageBox.warning(self, "Tier name required", "Enter a name for the IPA tier.")
            return
        try:
            tree, root, tiers = read_timed_tiers(self.source_path)
            source = next(tier for tier in tiers if tier["id"] == self._selected_tier()["id"])
            tree = add_reference_tier(
                tree,
                root,
                source,
                blocks,
                tier_name,
                self.tier_placement.currentData(),
            )
        except (ValueError, StopIteration) as exc:
            QMessageBox.warning(self, "Cannot create IPA tier", str(exc))
            return
        suggested = self.source_path.with_name(self.source_path.stem + "_IPA.eaf")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save aligned ELAN file", str(suggested), "ELAN files (*.eaf)"
        )
        if not path:
            return
        destination = Path(path)
        if destination.suffix.lower() != ".eaf":
            destination = destination.with_suffix(".eaf")
        try:
            save_eaf(tree, destination)
        except (OSError, FileExistsError) as exc:
            QMessageBox.warning(self, "Could not save ELAN file", str(exc))
            return
        self.status.setText(f"Saved {destination.name}. The source EAF was not changed.")
        self.save_button.setEnabled(False)
