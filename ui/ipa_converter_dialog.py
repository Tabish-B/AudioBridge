"""Review Hindi IPA predictions and maintain a local dialect dictionary."""

import json
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from converter.devanagari_ipa import (
    PronunciationStore,
    convert_word,
    is_review_token,
    is_word,
    tokenize,
)


class IPAReviewPanel(QWidget):
    completed = Signal(object)
    cancelled = Signal()

    def __init__(self, blocks, parent=None, intervals=None):
        super().__init__(parent)
        self.intervals = intervals
        self.play_end = None
        self.pending_start = None
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.positionChanged.connect(self._play_position)
        self.player.mediaStatusChanged.connect(self._media_status)
        self.player.errorOccurred.connect(lambda error, message: self.message.setText(message))
        self.parts = [tokenize(block) for block in blocks]
        self.rows = []
        self.output_blocks = None
        self.store = PronunciationStore()
        outer = QVBoxLayout(self)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)
        body = QWidget()
        self.stack.addWidget(body)
        layout = QVBoxLayout(body)
        layout.addWidget(
            QLabel("Choose a pronunciation profile. Review each prediction against the recording.")
        )
        self.profile = QComboBox()
        self.profile.addItems(self.store.profiles())
        profile_row = QHBoxLayout()
        profile_row.addWidget(self.profile, 1)
        new_profile = QPushButton("New dialect profile…")
        new_profile.clicked.connect(self._new_profile)
        profile_row.addWidget(new_profile)
        layout.addLayout(profile_row)
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText("New dialect profile name")
        self.profile_name.hide()
        layout.addWidget(self.profile_name)
        self.profile_create = QPushButton("Create profile")
        self.profile_create.clicked.connect(self._create_profile)
        self.profile_create.hide()
        layout.addWidget(self.profile_create)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            [
                "Block",
                "Source",
                "Enter / review IPA",
                "Status",
                "Reviewed",
                "Reason",
                "Suggested IPA",
            ]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(1, 180)
        self.table.setColumnWidth(2, 240)
        self.table.setColumnWidth(3, 115)
        self.table.setColumnWidth(5, 260)
        self.table.setColumnWidth(6, 180)
        layout.addWidget(self.table, 1)
        self.message = QLabel(
            "For flagged items, enter the correct IPA in the editable column. Suggestions are for reference. Check Reviewed after verification."
        )
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        actions = QGridLayout()
        self.dictionary_button = QPushButton("Edit dictionary…")
        self.dictionary_button.clicked.connect(self._edit_dictionary)
        actions.addWidget(self.dictionary_button, 0, 0)
        if intervals:
            self.listen_button = QPushButton("Listen to block…")
            self.listen_button.clicked.connect(self._listen)
            actions.addWidget(self.listen_button, 0, 1)
        self.save_word = QPushButton("Save selected pronunciation to dictionary")
        self.save_word.clicked.connect(self._save_word)
        actions.addWidget(self.save_word, 0, 2)
        self.accept_button = QPushButton("Use reviewed IPA")
        self.accept_button.clicked.connect(self._finish)
        self.accept_button.setObjectName("primary")
        actions.addWidget(self.accept_button, 1, 2)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self._cancel)
        actions.addWidget(cancel, 1, 1)
        layout.addLayout(actions)
        report = QPushButton("Export review report…")
        report.clicked.connect(self._export_report)
        layout.addWidget(report)
        self.profile.currentIndexChanged.connect(self._populate)
        self._populate()
        self.table.cellChanged.connect(self._edited)

    def _edited(self, row, column):
        if column != 2:
            return
        self.table.blockSignals(True)
        try:
            self.table.item(row, 3).setText("Needs review")
            self.table.item(row, 4).setCheckState(Qt.CheckState.Unchecked)
        finally:
            self.table.blockSignals(False)

    def _populate(self):
        self.rows = []
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        profile = self.profile.currentText()
        for block_index, parts in enumerate(self.parts):
            for part_index, word in enumerate(parts):
                if not is_review_token(word):
                    continue
                ipa, status, reason = convert_word(word, profile, self.store)
                row = len(self.rows)
                self.rows.append((block_index, part_index, word))
                self.table.insertRow(row)
                suggestion = ipa if status == "Needs review" else ""
                editable = "" if status == "Needs review" else ipa
                for col, value in enumerate(
                    (str(block_index + 1), word, editable, status, "", reason, suggestion)
                ):
                    item = QTableWidgetItem(value)
                    if col != 2:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    if col == 3:
                        item.setToolTip(reason)
                    if col == 4:
                        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                        item.setCheckState(
                            Qt.CheckState.Checked
                            if status == "Verified"
                            else Qt.CheckState.Unchecked
                        )
                    self.table.setItem(row, col, item)
        self.table.blockSignals(False)

    def _new_profile(self):
        self.profile_name.show()
        self.profile_create.show()
        self.profile_name.setFocus()

    def _create_profile(self):
        name = self.profile_name.text().strip()
        if not name or name.startswith("_") or name in self.store.profiles():
            self.message.setText(
                "Choose a unique profile name that does not start with an underscore."
            )
            return
        data = dict(self.store.entries)
        data[name] = {}
        try:
            self.store.replace(data)
        except (ValueError, OSError) as exc:
            self.message.setText(str(exc))
            return
        self.profile.addItem(name)
        self.profile.setCurrentText(name)
        self.profile_name.clear()
        self.profile_name.hide()
        self.profile_create.hide()

    def _edit_dictionary(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        help_text = QLabel(
            "Edit JSON profiles as word → list of IPA alternatives. Optional _mappings contains "
            "profile → consonants or nukta → base letter → IPA. Custom mappings use Hindi schwa rules."
        )
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        editor = QTextEdit()
        editor.setPlainText(json.dumps(self.store.entries, ensure_ascii=False, indent=2))
        layout.addWidget(editor)
        feedback = QLabel()
        layout.addWidget(feedback)
        actions = QHBoxLayout()
        save = QPushButton("Save dictionary")

        def commit():
            try:
                self.store.replace(json.loads(editor.toPlainText()))
            except (ValueError, OSError) as exc:
                feedback.setText(str(exc))
                return
            current = self.profile.currentText()
            self.profile.blockSignals(True)
            self.profile.clear()
            self.profile.addItems(self.store.profiles())
            self.profile.setCurrentText(current)
            self.profile.blockSignals(False)
            self._populate()
            self._close_dictionary(page)

        save.clicked.connect(commit)
        actions.addWidget(save)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(lambda: self._close_dictionary(page))
        actions.addWidget(cancel)
        layout.addLayout(actions)
        self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)

    def _close_dictionary(self, page):
        self.stack.setCurrentIndex(0)
        self.stack.removeWidget(page)
        page.deleteLater()

    def _listen(self):
        row = self.table.currentRow()
        if row < 0:
            self.message.setText("Select a word in the block you want to listen to.")
            return
        if self.player.source().isEmpty():
            path, _ = QFileDialog.getOpenFileName(self, "Select the corresponding recording")
            if not path:
                return
            start, end = self.intervals[self.rows[row][0]]
            self.pending_start = start
            self.play_end = end
            self.player.setSource(QUrl.fromLocalFile(path))
            return
        start, end = self.intervals[self.rows[row][0]]
        self.play_end = end
        self.player.setPosition(start)
        self.player.play()

    def _media_status(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self.pending_start is not None:
            start, self.pending_start = self.pending_start, None
            self.player.setPosition(start)
            self.player.play()

    def _play_position(self, position):
        if self.play_end is not None and position >= self.play_end:
            self.play_end = None
            self.player.stop()

    def stop_playback(self):
        self.pending_start = None
        self.play_end = None
        self.player.stop()
        self.player.setSource(QUrl())

    def _cancel(self):
        self.stop_playback()
        self.cancelled.emit()

    def _export_report(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export review report", "ipa-review.json", "JSON files (*.json)"
        )
        if not path:
            return
        rows = []
        for row, (block, _, word) in enumerate(self.rows):
            rows.append(
                {
                    "block": block + 1,
                    "source": word,
                    "ipa": self.table.item(row, 2).text(),
                    "status": self.table.item(row, 3).text(),
                    "reviewed": self.table.item(row, 4).checkState() == Qt.CheckState.Checked,
                    "reason": self.table.item(row, 5).text(),
                    "suggestion": self.table.item(row, 6).text(),
                }
            )
        try:
            Path(path).write_text(
                json.dumps(
                    {"profile": self.profile.currentText(), "words": rows},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            QMessageBox.warning(self, "Could not export report", str(exc))

    def _save_word(self):
        row = self.table.currentRow()
        if row < 0:
            self.message.setText("Select a word first.")
            return
        ipa = self.table.item(row, 2).text()
        if not is_word(self.rows[row][2]):
            self.message.setText(
                "Only Devanagari words can be saved to the pronunciation dictionary."
            )
            return
        try:
            self.store.save(self.profile.currentText(), self.rows[row][2], ipa)
        except (ValueError, OSError) as exc:
            self.message.setText(str(exc))
            return
        self.table.item(row, 3).setText("Verified")
        self.table.item(row, 4).setCheckState(Qt.CheckState.Checked)
        self.message.setText("Saved this pronunciation to the local dictionary.")

    def _finish(self):
        blocks = [list(parts) for parts in self.parts]
        for row, (block, part, _) in enumerate(self.rows):
            ipa = self.table.item(row, 2).text().strip()
            reviewed = self.table.item(row, 4).checkState() == Qt.CheckState.Checked
            if not ipa or "�" in ipa or not reviewed:
                self.message.setText(
                    f"Enter the correct IPA and confirm row {row + 1} before continuing."
                )
                self.table.selectRow(row)
                return
            blocks[block][part] = ipa
        if not self.rows:
            self.message.setText("No Devanagari words found.")
            return
        self.output_blocks = ["".join(parts) for parts in blocks]
        self.stop_playback()
        self.completed.emit(self.output_blocks)
