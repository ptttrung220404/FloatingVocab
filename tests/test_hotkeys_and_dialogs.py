import pytest
from PySide6.QtWidgets import QApplication

from app.database.connection import connect
from app.models.vocabulary import Vocabulary
from app.platform.windows_hotkeys import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, parse_hotkey
from app.repositories.vocabulary_repository import VocabularyRepository
from app.services.settings_service import Settings
from app.services.vocabulary_service import VocabularyService
from app.ui.dialogs.settings_dialog import SettingsDialog
from app.ui.dialogs.word_manager_dialog import WordManagerDialog

qapp = QApplication.instance() or QApplication([])


# --- hotkey parsing ---------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Ctrl+Alt+N", (MOD_CONTROL | MOD_ALT, ord("N"))),
        ("Ctrl+Shift+5", (MOD_CONTROL | MOD_SHIFT, ord("5"))),
        ("Alt+F9", (MOD_ALT, 0x78)),
        ("Meta+Right", (MOD_WIN, 0x27)),
        ("Ctrl+Space", (MOD_CONTROL, 0x20)),
    ],
)
def test_parse_supported_hotkeys(text, expected):
    assert parse_hotkey(text) == expected


@pytest.mark.parametrize("text", ["N", "Shift+N", "", "Ctrl+Alt+N, Ctrl+X", "Ctrl+Alt+@@"])
def test_parse_rejects_unsafe_or_unsupported(text):
    assert parse_hotkey(text) is None


# --- dialogs ----------------------------------------------------------------


@pytest.fixture
def service():
    conn, _ = connect(":memory:")
    svc = VocabularyService(VocabularyRepository(conn))
    svc.add(Vocabulary("commute", "đi làm hằng ngày", topics=["Work", "Daily life"]))
    svc.add(Vocabulary("deadline", "hạn chót", topics=["Work"]))
    svc.add(Vocabulary("luggage", "hành lý", topics=["Travel"]))
    yield svc
    conn.close()


def test_settings_dialog_roundtrip_unchanged():
    original = Settings(interval_seconds=20, topic="Work", position=(5, 6), word_color="#ff0000")
    dialog = SettingsDialog(original, ["Travel", "Work"])
    assert dialog.result_settings() == original


def test_settings_dialog_edits_and_restore_defaults():
    dialog = SettingsDialog(Settings(position=(5, 6)), ["Work"])
    dialog.interval.setValue(10)
    dialog.topic.setCurrentText("Work")
    result = dialog.result_settings()
    assert (result.interval_seconds, result.topic) == (10, "Work")

    dialog._load(Settings(position=(5, 6)))  # what "Restore defaults" does
    assert dialog.result_settings() == Settings(position=(5, 6))


def test_word_manager_filters(service):
    dialog = WordManagerDialog(service)
    assert dialog.table.rowCount() == 3
    dialog.topic.setCurrentText("Work")
    assert dialog.table.rowCount() == 2
    dialog.search.setText("HẠN")  # case-insensitive, Vietnamese
    assert dialog.table.rowCount() == 1
    assert dialog.table.item(0, 0).text() == "deadline"
    assert dialog.table.item(0, 3).text() == "Work"


def test_word_manager_toggle_learned_marks_modified(service):
    dialog = WordManagerDialog(service)
    dialog.table.selectRow(0)
    dialog._toggle_learned()
    assert dialog.modified
    assert len(service.list_vocabulary(learned=True)) == 1
    dialog.learned.setCurrentText("Learned")
    assert dialog.table.rowCount() == 1


def test_word_manager_sorted_a_to_z(service):
    dialog = WordManagerDialog(service)
    assert [dialog.table.item(r, 0).text() for r in range(3)] == ["commute", "deadline", "luggage"]
