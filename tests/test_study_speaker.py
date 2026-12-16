"""Speaker buttons on the Confusing words flashcards."""

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QToolButton

from app.database.connection import connect
from app.repositories.study_repository import StudyGroup, StudyRepository
from app.ui.dialogs.study_dialog import FlashcardView, StudyDialog, spoken_form

qapp = QApplication.instance() or QApplication([])

CARD = StudyGroup(
    "sound", "access / assess", "detail",
    items=[
        {"word": "access", "ipa": "/ˈækses/", "meaning": "truy cập"},
        {"word": "assess (v)", "ipa": "/əˈses/", "meaning": "đánh giá"},
        {"word": "excess", "ipa": "", "meaning": "sự dư thừa"},  # no IPA
    ],
)


def speakers(view: FlashcardView) -> list[QToolButton]:
    return view.findChildren(QToolButton, "speak")


def test_spoken_form_drops_part_of_speech():
    assert spoken_form("alternative (n/adj)") == "alternative"
    assert spoken_form("look forward to") == "look forward to"
    assert spoken_form("a number of + N số nhiều") == "a number of"


def test_each_word_box_has_a_speaker_that_says_its_word():
    said = []
    view = FlashcardView(said.append)
    view.set_cards([CARD])
    buttons = speakers(view)
    assert len(buttons) == 3  # one per word, also for the word without IPA
    for button in buttons:
        button.click()
    assert said == ["access", "assess", "excess"]
    assert [b.toolTip() for b in buttons] == ["Listen: access", "Listen: assess", "Listen: excess"]


def test_speaker_sits_on_the_ipa_line():
    view = FlashcardView(lambda _: None)
    view.set_cards([CARD])
    box = speakers(view)[0].parentWidget()  # the word box (A)
    ipa = next(lbl for lbl in box.findChildren(QLabel, "ipa") if lbl.text() == "/ˈækses/")
    view.resize(800, 400)
    view.show()
    qapp.processEvents()
    assert abs(ipa.geometry().center().y() - speakers(view)[0].geometry().center().y()) <= 6
    view.hide()


def test_no_speaker_without_speech():
    view = FlashcardView()
    view.set_cards([CARD])
    assert speakers(view) == []
    assert len(view.findChildren(QLabel, "ipa")) == 2  # IPA still shown


def test_buttons_do_not_steal_space_from_the_card():
    view = FlashcardView(lambda _: None)
    view.set_cards([CARD])
    view.show()
    view.setFocus()
    speakers(view)[0].click()
    QTest.keyClick(view, Qt.Key.Key_Space)
    assert view.flipped  # Space still flips after using a speaker
    assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for b in speakers(view))
    view.hide()


def test_study_dialog_passes_speech_to_the_cards():
    conn, _ = connect(":memory:")
    repo = StudyRepository(conn)
    repo.replace_all([CARD])
    said = []
    dialog = StudyDialog(repo, speak=said.append)
    dialog.mode.setChecked(True)  # flashcards
    speakers(dialog.cards)[1].click()
    assert said == ["assess"]
    conn.close()


# --- IPA for card words that have none in the study data ---------------------

from app.models.vocabulary import Vocabulary  # noqa: E402
from app.repositories.vocabulary_repository import VocabularyRepository  # noqa: E402


def test_missing_ipa_is_filled_from_the_word_list():
    conn, _ = connect(":memory:")
    words = VocabularyRepository(conn)
    for word, pos, ipa in [("record", "n", "/ˈrekərd/"), ("record", "v", "/rɪˈkɔːrd/"),
                           ("Regional", "adj", "/ˈriːdʒənl/"), ("access", "n", "/ˈækses/")]:
        words.add(Vocabulary(word, f"nghĩa {pos}", pronunciation=ipa, part_of_speech=pos))
    repo = StudyRepository(conn)
    repo.replace_all([StudyGroup("family", "record", "d", items=[
        {"word": "record (v)", "ipa": "", "meaning": "ghi lại"},
        {"word": "record (n)", "ipa": "", "meaning": "hồ sơ"},
        {"word": "regional (adj)", "ipa": "", "meaning": "thuộc vùng"},  # case-insensitive match
        {"word": "regionally (adv)", "ipa": "", "meaning": "theo vùng"},  # not in the word list
        {"word": "access", "ipa": "/custom/", "meaning": "truy cập"},  # existing IPA is kept
        {"word": "adviser/access (n)", "ipa": "", "meaning": "x"},  # spelling variants: any known one
    ])])
    ipas = [item["ipa"] for item in repo.search()[0].items]
    assert ipas == ["/rɪˈkɔːrd/", "/ˈrekərd/", "/ˈriːdʒənl/", "", "/custom/", "/ˈækses/"]
    conn.close()
