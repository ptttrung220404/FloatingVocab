import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from app.database.connection import connect
from app.models.vocabulary import Vocabulary
from app.repositories.vocabulary_repository import VocabularyRepository
from app.services.vocabulary_service import VocabularyService
from app.ui.dialogs.word_manager_dialog import WordManagerDialog

qapp = QApplication.instance() or QApplication([])


@pytest.fixture
def service():
    conn, _ = connect(":memory:")
    svc = VocabularyService(VocabularyRepository(conn))
    for i, word in enumerate(("cat", "dog", "bird")):
        v = svc.add(Vocabulary(word, f"nghĩa {i}"))
        if word != "bird":
            svc.set_learned(v.id)
    yield svc
    conn.close()


def test_service_resets_all_learned(service):
    assert service.learned_count() == 2
    assert service.reset_learned() == 2
    assert service.learned_count() == 0
    assert len(service.list_vocabulary(learned=False)) == 3
    assert service.reset_learned() == 0  # nothing left to reset


def answer(monkeypatch, button):
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: asked.append(args[2]) or button)
    return asked


def test_dialog_reset_after_confirmation(service, monkeypatch):
    dialog = WordManagerDialog(service)
    assert dialog.reset_learned.isEnabled()
    asked = answer(monkeypatch, QMessageBox.StandardButton.Yes)
    dialog.reset_learned.click()
    assert "all 2 learned words" in asked[0]
    assert service.learned_count() == 0
    assert dialog.modified  # the app moves the widget on to a fresh word
    assert not dialog.reset_learned.isEnabled()
    assert all(dialog.table.item(r, 4).text() == "" for r in range(dialog.table.rowCount()))


def test_dialog_reset_cancelled_changes_nothing(service, monkeypatch):
    dialog = WordManagerDialog(service)
    answer(monkeypatch, QMessageBox.StandardButton.No)
    dialog.reset_learned.click()
    assert service.learned_count() == 2
    assert not dialog.modified


def test_button_disabled_when_nothing_learned(service):
    service.reset_learned()
    assert not WordManagerDialog(service).reset_learned.isEnabled()
