"""Word manager: browse, search, add, edit, delete words and their topics."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.vocabulary import Vocabulary
from app.services.vocabulary_service import VocabularyError, VocabularyService, normalize_topics

ALL_TOPICS = "All topics"
LEARNED_FILTERS = {"All words": None, "Learning": False, "Learned": True}
COLUMNS = ("Word", "Meaning", "Pronunciation", "Topics", "Learned")


class WordFormDialog(QDialog):
    """Add or edit one word. Stays open and shows the problem if saving fails."""

    def __init__(self, service: VocabularyService, vocab: Vocabulary | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit word" if vocab else "Add word")
        self.setMinimumWidth(460)
        self._service = service
        self._vocab = vocab or Vocabulary("", "")
        self.saved: Vocabulary | None = None

        self.word = QLineEdit(self._vocab.word)
        self.meaning = QLineEdit(self._vocab.meaning)
        self.pronunciation = QLineEdit(self._vocab.pronunciation or "")
        self.pronunciation.setPlaceholderText("/ˈeg.zɑːm.pəl/")
        self.example = QLineEdit(self._vocab.example or "")
        self.topics = QLineEdit(" | ".join(self._vocab.topics))
        existing = service.topics()
        self.topics.setPlaceholderText("Work | Daily life")
        self.topics.setToolTip("Separate several topics with |")
        self.learned = QCheckBox("Learned (excluded from rotation)")
        self.learned.setChecked(self._vocab.is_learned)

        form = QFormLayout()
        form.addRow("Word *", self.word)
        form.addRow("Meaning *", self.meaning)
        form.addRow("Pronunciation", self.pronunciation)
        form.addRow("Example", self.example)
        form.addRow("Topics", self.topics)
        form.addRow("", self.learned)
        hint = QLabel("Existing topics: " + (", ".join(existing) or "none yet"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        form.addRow("", hint)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def accept(self) -> None:
        vocab = Vocabulary(
            word=self.word.text(),
            meaning=self.meaning.text(),
            pronunciation=self.pronunciation.text(),
            example=self.example.text(),
            topics=normalize_topics(self.topics.text()),
            is_learned=self.learned.isChecked(),
            id=self._vocab.id,
        )
        try:
            self.saved = self._service.update(vocab) if vocab.id else self._service.add(vocab)
        except VocabularyError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))
            return
        super().accept()


class WordManagerDialog(QDialog):
    def __init__(self, service: VocabularyService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Manage words")
        self.resize(820, 520)
        self._service = service
        self.modified = False  # lets the caller refresh the widget after edits

        self.search = QLineEdit(placeholderText="Search word or meaning…", clearButtonEnabled=True)
        self.topic = QComboBox()
        self.learned = QComboBox()
        self.learned.addItems(LEARNED_FILTERS)
        self.count = QLabel()

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(2, 120)
        self.table.setColumnWidth(3, 150)
        self.table.setColumnWidth(4, 70)
        header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)  # A→Z by word until the user clicks a header

        add = QPushButton("Add…")
        self.edit = QPushButton("Edit…")
        self.toggle_learned = QPushButton("Mark learned")
        self.delete = QPushButton("Delete")
        self.reset_learned = QPushButton("Reset all learned…")
        self.reset_learned.setToolTip("Mark every learned word as learning again, so it returns to rotation")
        close = QPushButton("Close")

        filters = QHBoxLayout()
        filters.addWidget(self.search, 2)
        filters.addWidget(self.topic, 1)
        filters.addWidget(self.learned, 1)
        actions = QHBoxLayout()
        for button in (add, self.edit, self.toggle_learned, self.delete):
            actions.addWidget(button)
        actions.addSpacing(16)
        actions.addWidget(self.reset_learned)
        actions.addStretch()
        actions.addWidget(self.count)
        actions.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(self.table)
        layout.addLayout(actions)

        self.search.textChanged.connect(self.refresh)
        self.topic.currentIndexChanged.connect(self.refresh)
        self.learned.currentIndexChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.itemDoubleClicked.connect(lambda _: self._edit())
        add.clicked.connect(self._add)
        self.edit.clicked.connect(self._edit)
        self.toggle_learned.clicked.connect(self._toggle_learned)
        self.delete.clicked.connect(self._delete)
        self.reset_learned.clicked.connect(self._reset_learned)
        close.clicked.connect(self.accept)

        self._reload_topics()
        self.refresh()

    # --- data ---------------------------------------------------------------

    def _reload_topics(self) -> None:
        current = self.topic.currentText()
        self.topic.blockSignals(True)
        self.topic.clear()
        self.topic.addItem(ALL_TOPICS)
        self.topic.addItems(self._service.topics())
        self.topic.setCurrentIndex(max(self.topic.findText(current), 0))
        self.topic.blockSignals(False)

    def refresh(self) -> None:
        topic = None if self.topic.currentIndex() <= 0 else self.topic.currentText()
        words = self._service.list_vocabulary(topic=topic, learned=LEARNED_FILTERS[self.learned.currentText()])
        needle = self.search.text().strip().casefold()
        if needle:
            words = [v for v in words if needle in v.word.casefold() or needle in v.meaning.casefold()]

        selected = self._selected()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(words))
        for row, v in enumerate(words):
            cells = (v.word, v.meaning, v.pronunciation or "", ", ".join(v.topics), "✓" if v.is_learned else "")
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, v.id)
                self.table.setItem(row, col, item)
        self.table.setSortingEnabled(True)
        self.count.setText(f"{len(words)} words")
        if selected:
            self._select(selected.id)
        self._update_buttons()

    def _selected(self) -> Vocabulary | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        vocab_id = self.table.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole)
        return self._service.get(vocab_id)

    def _select(self, vocab_id: int) -> None:
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).data(Qt.ItemDataRole.UserRole) == vocab_id:
                self.table.selectRow(row)
                return

    def _update_buttons(self) -> None:
        vocab = self._selected()
        for button in (self.edit, self.toggle_learned, self.delete):
            button.setEnabled(vocab is not None)
        self.toggle_learned.setText("Mark learning" if vocab and vocab.is_learned else "Mark learned")
        self.reset_learned.setEnabled(self._service.learned_count() > 0)

    def _changed(self, select_id: int | None = None) -> None:
        self.modified = True
        self._reload_topics()
        self.refresh()
        if select_id is not None:
            self._select(select_id)

    # --- actions ------------------------------------------------------------

    def _add(self) -> None:
        form = WordFormDialog(self._service, None, self)
        if form.exec() and form.saved:
            self._changed(form.saved.id)

    def _edit(self) -> None:
        vocab = self._selected()
        if vocab is None:
            return
        form = WordFormDialog(self._service, vocab, self)
        if form.exec():
            self._changed(vocab.id)

    def _toggle_learned(self) -> None:
        vocab = self._selected()
        if vocab is None:
            return
        try:
            self._service.set_learned(vocab.id, not vocab.is_learned)
        except VocabularyError as exc:
            QMessageBox.warning(self, "Cannot update", str(exc))
        self._changed(vocab.id)

    def _reset_learned(self) -> None:
        count = self._service.learned_count()
        if count == 0:
            return
        answer = QMessageBox.question(
            self,
            "Reset all learned",
            f"Mark all {count} learned words as learning again?\nThey will return to the rotation.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._service.reset_learned()
        self._changed()

    def _delete(self) -> None:
        vocab = self._selected()
        if vocab is None:
            return
        answer = QMessageBox.question(self, "Delete word", f"Delete “{vocab.word}” — {vocab.meaning}?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete(vocab.id)
        except VocabularyError as exc:
            QMessageBox.warning(self, "Cannot delete", str(exc))
        self._changed()
