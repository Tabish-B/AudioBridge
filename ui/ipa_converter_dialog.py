"""Review Hindi IPA predictions and maintain a local dialect dictionary."""

import json
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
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
    completed = Signal()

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
        self.store = PronunciationStore()
        outer = QVBoxLayout(self)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)
        body = QWidget()
        self.stack.addWidget(body)
        layout = QVBoxLayout(body)
        layout.addWidget(
            QLabel(
                "Double-click Update IPA to correct a word. Clear the correction to use the original prediction."
            )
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
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["No.", "Block", "Devanagari", "Generated IPA", "Update IPA"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for col in (0, 1):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table.verticalHeader().hide()
        layout.addWidget(self.table, 1)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        actions = QHBoxLayout()
        self.dictionary_button = QPushButton("Edit dictionary…")
        self.dictionary_button.clicked.connect(self._edit_dictionary)
        if intervals:
            self.listen_button = QPushButton("Listen to block…")
            self.listen_button.clicked.connect(self._listen)
            actions.addWidget(self.listen_button)
        self.save_word = QPushButton("Save word")
        self.save_word.clicked.connect(self._save_word)
        report = QPushButton("Export review report…")
        report.clicked.connect(self._export_report)
        more = QPushButton("More")
        more.setCheckable(True)
        actions.addWidget(more)
        actions.addStretch()
        self.accept_button = QPushButton("Done")
        self.accept_button.clicked.connect(self._finish)
        self.accept_button.setObjectName("primary")
        actions.addWidget(self.accept_button)
        layout.addLayout(actions)
        advanced = QHBoxLayout()
        for button in (self.dictionary_button, self.save_word, report):
            advanced.addWidget(button)
        layout.addLayout(advanced)
        for widget in (self.profile, new_profile, self.dictionary_button, self.save_word, report):
            widget.hide()
            more.toggled.connect(widget.setVisible)
        self.profile.currentIndexChanged.connect(self._populate)
        self._populate()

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
                for col, text in enumerate((str(row + 1), str(block_index + 1), word, ipa)):
                    item = QTableWidgetItem(text)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(row, col, item)
                value = QTableWidgetItem("")
                value.setData(
                    Qt.ItemDataRole.UserRole,
                    (status, reason, ipa if status == "Needs review" else ""),
                )
                if status == "Needs review":
                    self.table.item(row, 2).setText(f"{word}  *")
                    value.setToolTip(reason)
                self.table.setItem(row, 4, value)
        self.message.setText(
            "* Enter or confirm the pronunciation in Update IPA before export."
            if any(
                self.table.item(i, 4).data(Qt.ItemDataRole.UserRole)[0] == "Needs review"
                for i in range(len(self.rows))
            )
            else ""
        )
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

    def _pronunciation(self, row):
        return self.table.item(row, 4).text().strip() or self.table.item(row, 3).text()

    def _export_report(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export review report", "ipa-review.json", "JSON files (*.json)"
        )
        if not path:
            return
        rows = []
        for row, (block, _, word) in enumerate(self.rows):
            cell = self.table.item(row, 4)
            status, reason, suggestion = cell.data(Qt.ItemDataRole.UserRole)
            rows.append(
                dict(
                    block=block + 1,
                    source=word,
                    ipa=self._pronunciation(row),
                    initial_status=status,
                    reason=reason,
                    suggestion=suggestion,
                )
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
        ipa = self._pronunciation(row)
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
        self.message.setText("Saved this pronunciation to the local dictionary.")

    def draft_parts(self):
        gaps = {}
        blocks = [list(parts) for parts in self.parts]
        missing = 0
        for row, (block, part, word) in enumerate(self.rows):
            update = self.table.item(row, 4)
            ipa = self._pronunciation(row)
            flagged = update.data(Qt.ItemDataRole.UserRole)[0] == "Needs review"
            if not ipa or "�" in ipa:
                missing += 1
                ipa = "…"
                gaps[block, part] = (row + 1, word)
            elif flagged and not update.text().strip():
                missing += 1
            blocks[block][part] = ipa
        return blocks, missing, gaps

    def draft(self):
        blocks, missing, _ = self.draft_parts()
        return ["".join(parts) for parts in blocks], missing

    def _finish(self):
        self.stop_playback()
        self.completed.emit()
