"""Folder-level ELAN annotation coverage, with explicit tier classification."""

import csv
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from converter.eaf_statistics import CATEGORIES, scan_folder, summarize
from converter.tier_names import ALIASES, normalized

from .resources import set_action_icon
from .widgets import card, label


def duration(ms):
    seconds, millis = divmod(int(ms), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def suggested_category(name):
    lower = normalized(name)
    if lower in ALIASES[0]:
        return "Orthographic"
    if lower in ALIASES[2]:
        return "Nonstandard Devanagari"
    if any(
        term in lower
        for term in ("nonstandard", "non-standard", "non standard", "nonstandard devanagari")
    ):
        return "Nonstandard Devanagari"
    if "ipa" in lower or "phonetic" in lower:
        return "IPA"
    if "orthograph" in lower:
        return "Orthographic"
    return "Ignore"


class ScanSignals(QObject):
    finished = Signal(object, object)


class ScanTask(QRunnable):
    def __init__(self, folder, recursive):
        super().__init__()
        self.folder = folder
        self.recursive = recursive
        self.signals = ScanSignals()

    def run(self):
        try:
            self.signals.finished.emit(scan_folder(self.folder, self.recursive), None)
        except (OSError, ValueError) as exc:
            self.signals.finished.emit(None, str(exc))


class ELANStatisticsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.files = []
        self.rows = []
        self.totals = None
        self.task = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        source_card, source_layout = card()
        source_layout.addWidget(label("Source folder", "heading"))
        folder_row = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Folder containing ELAN .eaf files")
        folder_row.addWidget(self.folder, 1)
        browse = QPushButton("Browse…")
        set_action_icon(browse, "action-folder")
        browse.clicked.connect(self._browse)
        folder_row.addWidget(browse)
        source_layout.addLayout(folder_row)
        self.recursive = QCheckBox("Include subfolders")
        self.recursive.setChecked(True)
        source_layout.addWidget(self.recursive)
        self.scan = QPushButton("Scan ELAN folder")
        self.scan.setObjectName("primary")
        set_action_icon(self.scan, "action-folder")
        self.scan.clicked.connect(self._scan)
        scan_row = QHBoxLayout()
        scan_row.addWidget(self.scan)
        scan_row.addStretch()
        source_layout.addLayout(scan_row)
        self.status = QLabel("Choose a folder to begin.")
        self.status.setWordWrap(True)
        source_layout.addWidget(self.status)
        layout.addWidget(source_card)
        self.mapping_card, mapping_layout = card()
        mapping_layout.addWidget(label("Tier categories", "heading"))
        note = QLabel(
            "Assign each tier name to a category. Suggestions use tier names only. "
            "Coverage counts overlapping intervals once per category."
        )
        note.setWordWrap(True)
        mapping_layout.addWidget(note)
        self.mapping = QTableWidget(0, 2)
        self.mapping.setHorizontalHeaderLabels(["Tier ID", "Category"])
        self.mapping.horizontalHeader().setStretchLastSection(True)
        self.mapping.setMaximumHeight(200)
        mapping_layout.addWidget(self.mapping)
        self.calculate = QPushButton("Calculate durations")
        self.calculate.setEnabled(False)
        self.calculate.clicked.connect(self._calculate)
        self.calculate.setObjectName("primary")
        set_action_icon(self.calculate, "nav-stats")
        calculate_row = QHBoxLayout()
        calculate_row.addWidget(self.calculate)
        calculate_row.addStretch()
        mapping_layout.addLayout(calculate_row)
        layout.addWidget(self.mapping_card)
        self.mapping_card.hide()
        self.results_card, results_layout = card()
        results_layout.addWidget(label("Duration summary", "heading"))
        self.summary = QTableWidget(0, 5)
        self.summary.setHorizontalHeaderLabels(
            ["Category", "Tiers", "Annotations", "Covered time", "Summed time"]
        )
        self.summary.horizontalHeader().setStretchLastSection(True)
        self.summary.setMaximumHeight(180)
        results_layout.addWidget(self.summary)
        self.details = QTableWidget(0, 5)
        self.details.setHorizontalHeaderLabels(
            ["File", "Timeline end", *[f"{c} coverage" for c in CATEGORIES]]
        )
        self.details.horizontalHeader().setStretchLastSection(True)
        results_layout.addWidget(label("Files", "heading"))
        self.details.setMinimumHeight(170)
        results_layout.addWidget(self.details, 1)
        self.export = QPushButton("Export detailed CSV…")
        set_action_icon(self.export, "action-export")
        self.export.setEnabled(False)
        self.export.clicked.connect(self._export)
        export_row = QHBoxLayout()
        export_row.addWidget(self.export)
        export_row.addStretch()
        results_layout.addLayout(export_row)
        layout.addWidget(self.results_card)
        self.results_card.hide()
        layout.addStretch()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "Choose ELAN folder", self.folder.text())
        if path:
            self.folder.setText(path)

    def _scan(self):
        folder = self.folder.text().strip()
        if not Path(folder).is_dir() or not folder:
            self.status.setText("Choose an existing folder.")
            return
        self.scan.setEnabled(False)
        self.calculate.setEnabled(False)
        self.export.setEnabled(False)
        self.status.setText("Scanning ELAN files…")
        self.task = ScanTask(folder, self.recursive.isChecked())
        self.task.signals.finished.connect(self._scanned)
        QThreadPool.globalInstance().start(self.task)

    def _scanned(self, files, error):
        self.scan.setEnabled(True)
        if error:
            self.status.setText(error)
            return
        self.files = files
        self.mapping_card.setVisible(bool(files))
        self.results_card.hide()
        self.rows = []
        self.totals = None
        self.summary.setRowCount(0)
        self.details.setRowCount(0)
        tiers = sorted({tier for file in files for tier in file["tiers"]})
        self.mapping.setRowCount(len(tiers))
        for row, tier in enumerate(tiers):
            self.mapping.setItem(row, 0, QTableWidgetItem(tier))
            combo = QComboBox()
            combo.addItems(["Ignore", *CATEGORIES])
            combo.setCurrentText(suggested_category(tier))
            combo.currentIndexChanged.connect(self._invalidate)
            self.mapping.setCellWidget(row, 1, combo)
        errors = sum(bool(file.get("error")) for file in files)
        self.status.setText(
            f"Found {len(files)} EAF files · {len(tiers)} tier names · {errors} unreadable files. "
            "Check the category assignments, then calculate."
        )
        self.calculate.setEnabled(bool(files))

    def _invalidate(self, *_):
        self.export.setEnabled(False)
        self.totals = None
        self.results_card.hide()

    def _calculate(self):
        mapping = {
            self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 1).currentText()
            for row in range(self.mapping.rowCount())
        }
        self.rows, self.totals = summarize(self.files, mapping)
        self.results_card.show()
        self.summary.setRowCount(len(CATEGORIES))
        for row, category in enumerate(CATEGORIES):
            metric = self.totals[category]
            values = [
                category,
                str(metric["tiers"]),
                str(metric["annotations"]),
                duration(metric["coverage_ms"]),
                duration(metric["sum_ms"]),
            ]
            for col, value in enumerate(values):
                self.summary.setItem(row, col, QTableWidgetItem(value))
        self.details.setRowCount(len(self.rows))
        for row, item in enumerate(self.rows):
            values = [
                Path(item["path"]).name,
                duration(item["timeline_end_ms"]),
                *[duration(item["metrics"][c]["coverage_ms"]) for c in CATEGORIES],
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(item["error"] or "\n".join(item["warnings"]) or item["path"])
                self.details.setItem(row, col, cell)
        errors = sum(bool(row["error"]) for row in self.rows)
        warnings = sum(bool(row["warnings"]) for row in self.rows)
        self.status.setText(
            f"Calculated {len(self.rows)} files · {errors} unreadable · {warnings} with timing warnings. "
            "Only nonempty annotations contribute duration."
        )
        self.export.setEnabled(True)

    def _export(self):
        if self.totals is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export ELAN statistics", "elan-statistics.csv", "CSV files (*.csv)"
        )
        if not path:
            return
        fields = ["file", "timeline_end_ms", "error", "warnings"]
        fields += [
            f"{category} {metric}"
            for category in CATEGORIES
            for metric in ("tiers", "annotations", "coverage_ms", "sum_ms")
        ]
        try:
            with Path(path).open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(fields)
                for row in self.rows:
                    writer.writerow(
                        [
                            row["path"],
                            row["timeline_end_ms"],
                            row["error"],
                            " | ".join(row["warnings"]),
                            *[
                                row["metrics"][c][m]
                                for c in CATEGORIES
                                for m in ("tiers", "annotations", "coverage_ms", "sum_ms")
                            ],
                        ]
                    )
                writer.writerow(
                    [
                        "TOTAL",
                        "",
                        "",
                        "",
                        *[
                            self.totals[c][m]
                            for c in CATEGORIES
                            for m in ("tiers", "annotations", "coverage_ms", "sum_ms")
                        ],
                    ]
                )
            self.status.setText(f"Exported {Path(path).name}.")
        except OSError as exc:
            self.status.setText(str(exc))
