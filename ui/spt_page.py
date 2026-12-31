"""Sidebar workspace for batch Supplementary Preservation Transcription export."""

import re
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from converter.spt import (
    DEFAULT_CREDITS,
    SPEAKER_LABEL,
    export_sample,
    read_participants,
    read_tiers,
    register_fonts,
)
from converter.tier_names import ALIASES, normalized

from .resources import set_action_icon
from .widgets import card, label


def tier_kind(name):
    text = name.casefold().replace("_", " ").replace("-", " ")
    if any(word in text for word in ("dialect", "nonstandard", "non standard")):
        return 2
    if re.search(r"\bipa\b", text):
        return 1
    if any(word in text for word in ("devanagari", "orthographic", "orthography")):
        return 0
    return None


def speaker_number(text):
    match = re.search(
        r"(?<![a-z0-9])(?:p0?([12])|speaker[ _-]*0?([12])|participant[ _-]*0?([12]))(?![a-z0-9])",
        text.casefold(),
    )
    return int(next(value for value in match.groups() if value)) if match else None


def suggested_tiers(names, participants):
    groups = [[None, None, None], [None, None, None]]
    for name in names:
        kind = tier_kind(name)
        speaker = speaker_number(name) or speaker_number(participants.get(name, ""))
        if kind is not None and speaker:
            groups[speaker - 1][kind] = name
    return groups if all(group[0] and group[1] for group in groups) else None


class ExportSignals(QObject):
    progress = Signal(int, str)
    finished = Signal(object)


class ExportTask(QRunnable):
    def __init__(
        self, paths, destination, tiers, credits, formats, sentence_marks, watermark, ipa_marks
    ):
        super().__init__()
        self.paths, self.destination = paths, destination
        self.tiers, self.credits, self.formats = tiers, credits, formats
        self.sentence_marks, self.watermark = sentence_marks, watermark
        self.ipa_marks = ipa_marks
        self.signals = ExportSignals()

    def run(self):
        results = []
        for index, path in enumerate(self.paths, 1):
            try:
                outputs = export_sample(
                    path,
                    self.destination,
                    self.tiers,
                    self.credits,
                    self.formats,
                    self.sentence_marks,
                    self.watermark,
                    self.ipa_marks,
                )
                results.append((str(path), "Saved", ", ".join(p.name for p in outputs)))
            except Exception as exc:
                results.append((str(path), "Failed", str(exc)))
            self.signals.progress.emit(index, Path(path).name)
        self.signals.finished.emit(results)


class SPTPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.paths = []
        self.task = None
        self.credit_fields = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        source_card, source_layout = card()
        source_layout.addWidget(label("EAF samples", "heading"))
        source_layout.addWidget(label("Select individual files or scan a folder.", "muted"))
        source_actions = QHBoxLayout()
        files = QPushButton("Select EAF files…")
        set_action_icon(files, "nav-spt")
        files.clicked.connect(self._files)
        folder = QPushButton("Select folder…")
        set_action_icon(folder, "action-folder")
        folder.clicked.connect(self._folder)
        source_actions.addWidget(files)
        source_actions.addWidget(folder)
        source_actions.addStretch()
        source_layout.addLayout(source_actions)
        self.samples = QTableWidget(0, 3)
        self.samples.setHorizontalHeaderLabels(["Sample", "Tiers", "Status"])
        self.samples.horizontalHeader().setStretchLastSection(True)
        self.samples.setMaximumHeight(190)
        source_layout.addWidget(self.samples)
        layout.addWidget(source_card)

        self.tier_card, tier_layout = card()
        tier_layout.addWidget(label("Transcription tiers", "heading"))
        hint = label(
            "Choose the layout and match tiers across the selected files. Dialect text is optional.",
            "muted",
        )
        hint.setWordWrap(True)
        tier_layout.addWidget(hint)
        self.mode = QComboBox()
        self.mode.addItems(
            ["Monologue", "Dialogue · separate tiers", "Dialogue · P1: / P2: labels"]
        )
        tier_layout.addWidget(self.mode)
        self.label_hint = label(
            "For shared tiers, prefix each turn with P1: or P2: in every selected tier.", "muted"
        )
        self.label_hint.setWordWrap(True)
        self.label_hint.hide()
        tier_layout.addWidget(self.label_hint)
        self.tiers = []
        self.second_tiers = []
        self.speaker_groups = []
        for speaker, combos in (("P1", self.tiers), ("P2", self.second_tiers)):
            group = QWidget()
            group_layout = QVBoxLayout(group)
            group_layout.setContentsMargins(0, 0, 0, 0)
            group_layout.addWidget(label(speaker, "heading"))
            form = QFormLayout()
            for title in ("Standard Devanagari", "IPA", "Nonstandard / dialect notes"):
                combo = QComboBox()
                combos.append(combo)
                form.addRow(title, combo)
            group_layout.addLayout(form)
            tier_layout.addWidget(group)
            self.speaker_groups.append(group)
        self.mode.currentIndexChanged.connect(self._change_mode)
        self._change_mode(0)
        self.tier_card.hide()
        layout.addWidget(self.tier_card)

        credits_card, credits_layout = card()
        credits_layout.addWidget(label("Project credits", "heading"))
        self.edit_credits = QPushButton("Edit project details…")
        set_action_icon(self.edit_credits, "action-edit")
        self.edit_credits.setCheckable(True)
        self.edit_credits.toggled.connect(self._toggle_credits)
        credit_actions = QHBoxLayout()
        credit_actions.addWidget(self.edit_credits)
        credit_actions.addStretch()
        credits_layout.addLayout(credit_actions)
        self.credit_body = QWidget()
        credit_form = QFormLayout(self.credit_body)
        for key, title in (
            ("project", "Project"),
            ("institution", "Institution"),
            ("funder", "Funding"),
            ("pi", "Principal Investigator"),
            ("pa", "Project Associate"),
            ("jrf", "Junior Research Fellow"),
        ):
            field = QLineEdit(DEFAULT_CREDITS[key])
            self.credit_fields[key] = field
            credit_form.addRow(title, field)
        for key, title in (("university_logo", "University logo"), ("funder_logo", "Funder logo")):
            row = QHBoxLayout()
            field = QLineEdit()
            field.setPlaceholderText("Bundled logo")
            self.credit_fields[key] = field
            browse = QPushButton("Browse…")
            browse.clicked.connect(lambda checked=False, target=field: self._logo(target))
            row.addWidget(field, 1)
            row.addWidget(browse)
            credit_form.addRow(title, row)
        self.credit_body.hide()
        credits_layout.addWidget(self.credit_body)
        layout.addWidget(credits_card)

        output_card, output = card()
        output.addWidget(label("Export SPTs", "heading"))
        row = QHBoxLayout()
        self.destination = QLineEdit()
        self.destination.setPlaceholderText("Output folder")
        row.addWidget(self.destination, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._destination)
        row.addWidget(browse)
        output.addLayout(row)
        formats = QHBoxLayout()
        self.docx = QCheckBox("DOCX")
        self.pdf = QCheckBox("PDF")
        self.docx.setChecked(True)
        self.pdf.setChecked(True)
        formats.addWidget(self.docx)
        formats.addWidget(self.pdf)
        formats.addStretch()
        output.addLayout(formats)
        self.sentence_marks = QCheckBox("Add । to unpunctuated standard blocks")
        self.sentence_marks.setChecked(True)
        self.watermark = QCheckBox("Include a faint university watermark")
        self.watermark.setChecked(True)
        self.ipa_marks = QCheckBox("Add IPA group marks (editorial)")
        self.ipa_marks.setChecked(True)
        output.addWidget(self.sentence_marks)
        output.addWidget(self.watermark)
        output.addWidget(self.ipa_marks)
        self.export_button = QPushButton("Export SPTs")
        self.export_button.setObjectName("primary")
        set_action_icon(self.export_button, "action-export")
        self.export_button.clicked.connect(self._export)
        self.export_button.setEnabled(False)
        actions = QHBoxLayout()
        actions.addWidget(self.export_button)
        actions.addStretch()
        output.addLayout(actions)
        self.status = QLabel(
            "Select EAF samples to begin. Existing output files are never overwritten."
        )
        self.status.setWordWrap(True)
        output.addWidget(self.status)
        layout.addWidget(output_card)
        layout.addStretch()

    def _toggle_credits(self, visible):
        self.credit_body.setVisible(visible)
        self.edit_credits.setText("Hide project details" if visible else "Edit project details…")

    def _change_mode(self, index):
        self.speaker_groups[0].setVisible(True)
        self.speaker_groups[0].layout().itemAt(0).widget().setVisible(index == 1)
        self.speaker_groups[1].setVisible(index == 1)
        self.label_hint.setVisible(index == 2)

    def _logo(self, field):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose logo", "", "Images (*.png *.jpg *.jpeg)"
        )
        if path:
            field.setText(path)

    def _files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Select ELAN files", "", "ELAN files (*.eaf)")
        if paths:
            self._load(paths)

    def _folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select ELAN folder")
        if folder:
            self._load(
                sorted(
                    p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() == ".eaf"
                )
            )

    def _destination(self):
        path = QFileDialog.getExistingDirectory(self, "Choose output folder")
        if path:
            self.destination.setText(path)

    def _load(self, paths):
        self.paths = []
        names = set()
        self.samples.setRowCount(0)
        for path in paths:
            path = Path(path)
            try:
                tiers = read_tiers(path)
                names.update(tiers)
                status = "Ready"
                count = str(len(tiers))
                self.paths.append(path)
            except Exception as exc:
                status, count = str(exc), "—"
            row = self.samples.rowCount()
            self.samples.insertRow(row)
            for col, value in enumerate((path.name, count, status)):
                item = QTableWidgetItem(value)
                item.setToolTip(str(path) if col == 0 else status)
                self.samples.setItem(row, col, item)
        names = sorted(names)
        defaults = ALIASES
        groups = suggested_tiers(names, read_participants(self.paths[0])) if self.paths else None
        labeled = False
        if self.paths:
            first = read_tiers(self.paths[0])
            for name, items in first.items():
                if tier_kind(name) == 0:
                    labels = {
                        int(next(value for value in match.groups() if value))
                        for item in items
                        for match in SPEAKER_LABEL.finditer(item["text"])
                    }
                    labeled = labels == {1, 2}
                    if labeled:
                        break
        self.mode.setCurrentIndex(1 if groups else 2 if labeled else 0)
        for index, combo in enumerate(self.tiers + self.second_tiers):
            candidates = defaults[index % 3]
            combo.clear()
            combo.addItem("None (optional)" if index % 3 == 2 else "Select tier", None)
            for name in names:
                combo.addItem(name, name)
            match = (
                groups[index // 3][index % 3]
                if groups
                else next(
                    (
                        name
                        for candidate in candidates
                        for name in names
                        if normalized(name) == candidate
                    ),
                    None,
                )
            )
            if match:
                combo.setCurrentText(match)
        self.tier_card.setVisible(bool(names))
        self.export_button.setEnabled(bool(self.paths))
        self.status.setText(
            f"Loaded {len(self.paths)} readable EAF files. Check tier assignments before exporting."
        )
        if self.paths and not self.destination.text():
            self.destination.setText(str(self.paths[0].parent / "SPT"))

    def _export(self):
        tiers = [combo.currentData() for combo in self.tiers]
        if self.mode.currentIndex() == 1:
            tiers = [tiers, [combo.currentData() for combo in self.second_tiers]]
        groups = tiers if self.mode.currentIndex() == 1 else [tiers]
        if self.mode.currentIndex() == 2:
            tiers = {"labeled": tiers}
        formats = tuple(
            fmt for fmt, check in (("docx", self.docx), ("pdf", self.pdf)) if check.isChecked()
        )
        selected = [name for group in groups for name in group if name]
        if any(not group[0] or not group[1] for group in groups) or len(set(selected)) != len(
            selected
        ):
            self.status.setText("Select distinct standard and IPA tiers for each speaker.")
            return
        if not self.destination.text().strip() or not formats:
            self.status.setText("Choose an output folder and at least one format.")
            return
        credits = {key: field.text().strip() for key, field in self.credit_fields.items()}
        if any(not credits[key] for key in DEFAULT_CREDITS):
            self.status.setText("Complete the project credits before exporting.")
            return
        if any(
            credits[key] and not Path(credits[key]).is_file()
            for key in ("university_logo", "funder_logo")
        ):
            self.status.setText("A selected logo file could not be found.")
            return
        if "pdf" in formats:
            try:
                register_fonts()
            except ValueError as exc:
                self.status.setText(str(exc))
                return
        self.export_button.setEnabled(False)
        self.task = ExportTask(
            self.paths,
            self.destination.text().strip(),
            tiers,
            credits,
            formats,
            self.sentence_marks.isChecked(),
            self.watermark.isChecked(),
            self.ipa_marks.isChecked(),
        )
        self.task.signals.progress.connect(
            lambda n, name: self.status.setText(f"Processed {n}: {name}")
        )
        self.task.signals.finished.connect(self._finished)
        QThreadPool.globalInstance().start(self.task)

    def _finished(self, results):
        saved = sum(status == "Saved" for _, status, _ in results)
        self.status.setText(f"Exported {saved} of {len(results)} samples.")
        self.samples.setRowCount(len(results))
        for row, (path, status, detail) in enumerate(results):
            for col, value in enumerate((Path(path).name, status, detail)):
                self.samples.setItem(row, col, QTableWidgetItem(value))
        self.export_button.setEnabled(bool(self.paths))
        self.task = None
