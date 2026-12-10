from PySide6.QtWidgets import QApplication

from app.database.connection import connect
from app.repositories.study_repository import StudyGroup, StudyRepository
from app.ui.dialogs.study_dialog import StudyDialog

qapp = QApplication.instance() or QApplication([])


def make_repo():
    conn, _ = connect(":memory:")
    repo = StudyRepository(conn)
    added = repo.replace_all([
        StudyGroup("sound", "appointment / apartment", "cuộc hẹn vs căn hộ", "Near Homophones"),
        StudyGroup("sound", "Appointment / Apartment", "duplicate title, skipped"),
        StudyGroup("meaning", "latest / last", "mới nhất vs cuối cùng"),
        StudyGroup("family", "region", "region, regional, regionally"),
    ])
    assert added == 3
    return repo


def test_search_by_kind_and_text():
    repo = make_repo()
    assert [g.title for g in repo.search()] == ["appointment / apartment", "latest / last", "region"]
    assert [g.title for g in repo.search("family")] == ["region"]
    assert [g.title for g in repo.search(None, "căn hộ")] == ["appointment / apartment"]
    assert repo.search("meaning", "căn hộ") == []
    assert repo.replace_all([]) == 0 and repo.search() == []


def test_dialog_filters_and_shows_detail():
    dialog = StudyDialog(make_repo())
    assert dialog.list.count() == 3
    dialog.kind.setCurrentIndex(dialog.kind.findData("sound"))
    assert dialog.list.count() == 1
    assert "căn hộ" in dialog.detail.toPlainText() and "Near Homophones" in dialog.detail.toPlainText()
    dialog.search.setText("zzz")
    assert dialog.list.count() == 0 and dialog.detail.toPlainText() == ""


def test_confused_with_matches_whole_words_only():
    repo = make_repo()
    assert repo.confused_with("Apartment") == ["appointment"]
    assert repo.confused_with("last") == ["latest"]
    assert repo.confused_with("apart") == []  # not a substring match
    assert repo.confused_with("region") == []  # word families are not "confusing"


def test_flashcards_show_words_as_columns_and_flip():
    from PySide6.QtWidgets import QLabel
    conn, _ = connect(":memory:")
    repo = StudyRepository(conn)
    repo.replace_all([
        StudyGroup("sound", "appointment / apartment", "detail", tip="có POINT", items=[
            {"word": "appointment", "ipa": "/əˈpɔɪnt/", "meaning": "cuộc hẹn"},
            {"word": "apartment", "ipa": "/əˈpɑːrt/", "meaning": "căn hộ"}]),
        StudyGroup("meaning", "latest / last", "detail"),  # no items: falls back to the title words
    ])
    dialog = StudyDialog(repo)
    dialog.mode.setChecked(True)
    cards = dialog.cards
    texts = lambda: [w.text() for w in cards.findChildren(QLabel) if w.objectName() in ("letter", "word", "meaning")]  # noqa: E731
    qapp.processEvents()
    assert texts()[:6] == ["A", "appointment", "?", "B", "apartment", "?"]
    cards.toggle()
    qapp.processEvents()
    assert "cuộc hẹn" in texts() and "căn hộ" in texts() and "có POINT" in cards.back.text()
    cards.go(1)
    qapp.processEvents()
    assert not cards.flipped and "latest" in texts() and "last" in texts()
    dialog.search.setText("zzz")
    assert cards.cards == [] and not cards.next.isEnabled()
