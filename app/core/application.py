"""Composition root: builds the Qt app, wires components, owns the lifecycle."""

import getpass
import logging
import signal
import sqlite3
from collections.abc import Callable
from dataclasses import asdict, replace

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QStyle, QSystemTrayIcon

from app.core.constants import (
    APP_ID,
    APP_NAME,
    CEFR_LEVELS,
    EMPTY_TEXT,
    FADE_MS,
    HISTORY_KEEP,
    INTERVAL_PRESETS,
    RECENT_WINDOW,
    STARTER_DB,
    UNRANKED,
)
from app.core.paths import database_path, resource_path, settings_path
from app.database.connection import connect, install_starter
from app.platform.windows_hotkeys import GlobalHotkeys
from app.repositories.history_repository import HistoryRepository
from app.repositories.study_repository import StudyRepository
from app.repositories.vocabulary_repository import VocabularyRepository
from app.services.rotation_service import RotationService
from app.services.settings_service import Settings, SettingsService
from app.services.speech_service import SpeechService
from app.services.vocabulary_service import VocabularyError, VocabularyService
from app.services.word_list_service import update_from_starter
from app.ui.dialogs.settings_dialog import SettingsDialog
from app.ui.dialogs.study_dialog import StudyDialog
from app.ui.dialogs.word_manager_dialog import WordManagerDialog
from app.ui.widgets.floating_widget import FloatingWidget

log = logging.getLogger(__name__)

_MAX_ERRORS_SHOWN = 10
_VOICE_SAMPLE = "Hello! This is how new words will sound."


_MSG_SHOW, _MSG_QUIT = b"show", b"quit"


def _acquire_single_instance(message: bytes = _MSG_SHOW) -> QLocalServer | None:
    """Return a listening server, or None if another instance already runs for this user
    (it is then sent `message`: show the widget, or quit)."""
    name = f"{APP_ID}-{getpass.getuser()}"
    probe = QLocalSocket()
    probe.connectToServer(name)
    if probe.waitForConnected(200):
        probe.write(message)
        probe.waitForBytesWritten(500)
        probe.disconnectFromServer()
        return None
    server = QLocalServer()
    if not server.listen(name):
        QLocalServer.removeServer(name)  # stale socket (non-Windows); no-op for Windows pipes
        if not server.listen(name):
            log.warning("Single-instance guard unavailable: %s", server.errorString())
    return server


def _import_csv_interactively(service: VocabularyService) -> bool:
    """Ask for a CSV, import it, report the outcome. Returns True if anything was imported."""
    path, _ = QFileDialog.getOpenFileName(None, "Import vocabulary CSV", "", "CSV files (*.csv);;All files (*)")
    if not path:
        return False
    try:
        result = service.import_csv(path)
    except (OSError, VocabularyError) as exc:
        QMessageBox.warning(None, "Import failed", str(exc))
        return False

    lines = [f"Added: {result.added}", f"Already present: {result.duplicates}"]
    if result.errors:
        lines.append(f"Skipped (invalid): {len(result.errors)}")
        lines += result.errors[:_MAX_ERRORS_SHOWN]
        if len(result.errors) > _MAX_ERRORS_SHOWN:
            lines.append(f"…and {len(result.errors) - _MAX_ERRORS_SHOWN} more")
    QMessageBox.information(None, "Import finished", "\n".join(lines))
    return result.added + result.duplicates > 0  # duplicates may have gained topics


def _interval_label(seconds: int) -> str:
    return f"{seconds // 60} min" if seconds >= 60 and seconds % 60 == 0 else f"{seconds} s"


def _empty_text(topic: str | None, cefr: str | None = None) -> str:
    scope = " · ".join(x for x in (topic, _level_label(cefr) if cefr else None) if x)
    return f"No words to learn in “{scope}”" if scope else EMPTY_TEXT


def _level_label(cefr: str | None) -> str:
    return {None: "All levels", UNRANKED: "Unranked"}.get(cefr, cefr)


def run(argv: list[str]) -> int:
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # the tray keeps the app alive

    if "--quit" in argv:  # ask a running instance to exit cleanly; never starts the app
        if _acquire_single_instance(_MSG_QUIT) is None:
            log.info("Asked the running instance to quit.")
        return 0

    server = _acquire_single_instance()
    if server is None:
        log.info("%s is already running.", APP_NAME)
        return 0
    log.info("Starting %s", APP_NAME)

    db_path = database_path()
    try:
        if install_starter(db_path, resource_path(STARTER_DB)):
            log.info("First run: installed the bundled word list into %s", db_path)
    except OSError:
        log.exception("Could not install the bundled word list; starting with an empty database")
    try:
        conn, _ = connect(db_path)
    except (sqlite3.DatabaseError, RuntimeError) as exc:
        log.exception("Cannot open %s", db_path)
        QMessageBox.critical(None, APP_NAME, f"Cannot open the vocabulary database:\n{db_path}\n\n{exc}")
        return 1
    try:  # a newer release brings a newer word list: merge it, keeping the user's progress
        word_list_update = update_from_starter(conn, resource_path(STARTER_DB), db_path.with_name(db_path.name + ".bak"))
    except (sqlite3.Error, OSError):
        log.exception("Word list update failed; continuing with the current words")
        word_list_update = None

    # --- services -----------------------------------------------------------
    vocabulary_repo = VocabularyRepository(conn)
    service = VocabularyService(vocabulary_repo)
    study_repo = StudyRepository(conn)
    settings_service = SettingsService(settings_path())
    s = settings_service.settings
    rotation = RotationService(
        vocabulary_repo, HistoryRepository(conn, keep=HISTORY_KEEP), s.interval_seconds * 1000, RECENT_WINDOW
    )
    rotation.set_topic(s.topic)
    rotation.set_cefr(s.cefr)
    speech = SpeechService()

    def apply_speech(st: Settings) -> None:
        speech.set_voice(st.voice)
        speech.set_rate(st.speech_rate / 10)

    apply_speech(s)

    def speak_current() -> None:
        if rotation.current is not None:
            speech.speak(rotation.current.word)

    # --- widget -------------------------------------------------------------
    widget = FloatingWidget()
    view = widget.view

    def apply_appearance(st: Settings) -> None:
        view.set_style(st.font_family, st.word_font_size, st.meaning_font_size, st.word_color, st.meaning_color)
        view.set_empty_text(_empty_text(st.topic, st.cefr))
        view.set_show_pronunciation(st.show_pronunciation)
        widget.set_background_opacity(st.background_opacity)
        widget.set_width(st.widget_width)
        view.set_speaker_visible(speech.available and not st.click_through)
        widget.set_always_on_top(st.always_on_top)
        widget.set_click_through(st.click_through)

    apply_appearance(s)

    # --- menu ---------------------------------------------------------------
    menu = QMenu()
    modal_actions: list[QAction] = []

    def run_modal(fn: Callable[[], None]) -> Callable[[], None]:
        """Disable dialog-opening actions while one dialog is open (no stacked duplicates)."""

        def wrapper() -> None:
            for action in modal_actions:
                action.setEnabled(False)
            try:
                fn()
            finally:
                for action in modal_actions:
                    action.setEnabled(True)

        return wrapper

    def mark_learned() -> None:
        current = rotation.current
        if current is None:
            return
        try:
            service.set_learned(current.id)
        except VocabularyError:
            log.warning("Word %s vanished before it could be marked learned.", current.id)
        rotation.next()

    def import_csv() -> None:
        if _import_csv_interactively(service):
            rotation.next()

    def manage_words() -> None:
        dialog = WordManagerDialog(service)
        dialog.exec()
        if dialog.modified:
            rotation.next()  # the shown word may have been edited, deleted or marked learned

    def open_study(search: str = "") -> None:
        StudyDialog(study_repo, search, speak=speech.speak if speech.available else None).exec()

    def open_settings() -> None:
        def preview(voice: str, rate: int) -> None:
            speech.set_voice(voice)
            speech.set_rate(rate / 10)
            speech.speak(_VOICE_SAMPLE)

        dialog = SettingsDialog(
            settings_service.settings, service.topics(), speech.voice_names(), preview, hotkeys.supported
        )
        accepted = dialog.exec()
        apply_speech(settings_service.settings)  # undo any voice preview
        if accepted:
            settings_service.update(**asdict(dialog.result_settings()))

    menu.addAction("Next word", rotation.next)
    learned_action = menu.addAction("Mark as learned", mark_learned)
    speak_action = menu.addAction("Speak word", speak_current)
    speak_action.setEnabled(speech.available)
    if not speech.available:
        speak_action.setToolTip("No English voice available")
    menu.addSeparator()

    interval_menu = menu.addMenu("Change every")
    interval_group = QActionGroup(interval_menu)
    for seconds in INTERVAL_PRESETS:
        action = interval_menu.addAction(_interval_label(seconds))
        action.setCheckable(True)
        action.setData(seconds)
        interval_group.addAction(action)
        action.triggered.connect(lambda _=False, sec=seconds: settings_service.update(interval_seconds=sec))

    topic_menu = menu.addMenu("Topic")

    def rebuild_topic_menu() -> None:
        """Topics can change any time (import, word manager), so build the list on open."""
        topic_menu.clear()
        group = QActionGroup(topic_menu)
        current = settings_service.settings.topic
        for label, value in [("All topics", None), *((t, t) for t in service.topics())]:
            action = topic_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(value == current)
            group.addAction(action)
            action.triggered.connect(lambda _=False, v=value: settings_service.update(topic=v))
            if value is None:
                topic_menu.addSeparator()

    topic_menu.aboutToShow.connect(rebuild_topic_menu)
    rebuild_topic_menu()

    level_menu = menu.addMenu("Level (CEFR)")
    level_group = QActionGroup(level_menu)
    for value in (None, *CEFR_LEVELS, UNRANKED):
        if value in ("A1", UNRANKED):
            level_menu.addSeparator()
        action = level_menu.addAction(_level_label(value))
        action.setCheckable(True)
        action.setData(value)
        level_group.addAction(action)
        action.triggered.connect(lambda _=False, v=value: settings_service.update(cefr=v))
    menu.addSeparator()

    manage_action = menu.addAction("Manage words…", run_modal(manage_words))
    study_action = menu.addAction("Confusing words…", run_modal(open_study))
    view.set_confusion_lookup(study_repo.confused_with)
    # the "!" next to a word opens the browser filtered to it (ignored while another dialog is open)
    view.confusion_requested.connect(lambda word: study_action.isEnabled() and run_modal(lambda: open_study(word))())
    import_action = menu.addAction("Import CSV…", run_modal(import_csv))
    settings_action = menu.addAction("Settings…", run_modal(open_settings))
    modal_actions += [manage_action, study_action, import_action, settings_action]
    menu.addSeparator()

    click_through_action = menu.addAction("Click-through")
    click_through_action.setCheckable(True)
    click_through_action.toggled.connect(lambda on: settings_service.update(click_through=on))
    menu.addAction("Reset position", widget.move_to_default)
    menu.addAction("Exit", app.quit)

    def sync_menu_checks(st: Settings) -> None:
        for action in interval_group.actions():
            action.setChecked(action.data() == st.interval_seconds)
        for action in level_group.actions():
            action.setChecked(action.data() == st.cefr)
        click_through_action.blockSignals(True)
        click_through_action.setChecked(st.click_through)
        click_through_action.blockSignals(False)

    sync_menu_checks(s)

    # Same menu from the ⚙ button, a right-click on the widget, and the tray icon.
    widget.set_menu(menu)
    widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    widget.customContextMenuRequested.connect(lambda pos: menu.popup(widget.mapToGlobal(pos)))
    tray = QSystemTrayIcon(app.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation))
    tray.setToolTip(APP_NAME)
    tray.setContextMenu(menu)
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray.show()
        if word_list_update and word_list_update.changed:
            tray.showMessage(APP_NAME, word_list_update.summary())
    else:
        log.warning("System tray unavailable; use the widget's right-click menu to quit.")

    # --- global hotkeys -----------------------------------------------------
    hotkeys = GlobalHotkeys()

    def toggle_click_through() -> None:
        settings_service.update(click_through=not settings_service.settings.click_through)

    def toggle_visible() -> None:
        widget.setVisible(not widget.isVisible())
        if widget.isVisible():
            widget.ensure_reachable()

    def register_hotkeys(st: Settings) -> None:
        if not hotkeys.supported:
            return  # e.g. macOS: no global hotkeys yet; the menu offers every action
        hotkeys.unregister_all()
        problems = [
            problem
            for text, callback in (
                (st.hotkey_next, rotation.next),
                (st.hotkey_click_through, toggle_click_through),
                (st.hotkey_show_hide, toggle_visible),
                (st.hotkey_speak if speech.available else "", speak_current),
            )
            if (problem := hotkeys.register(text, callback))
        ]
        if problems:
            log.warning("Hotkeys not registered: %s", problems)
            tray.showMessage(APP_NAME, "Some hotkeys are unavailable:\n" + "\n".join(problems))

    register_hotkeys(s)

    # --- settings changes ---------------------------------------------------
    def on_settings_changed(old: Settings, new: Settings) -> None:
        if replace(old, position=new.position) == new:
            return  # only the saved position moved; nothing to apply
        if new.interval_seconds != old.interval_seconds:
            rotation.set_interval(new.interval_seconds * 1000)
        apply_appearance(new)
        apply_speech(new)
        sync_menu_checks(new)
        if (new.hotkey_next, new.hotkey_click_through, new.hotkey_show_hide, new.hotkey_speak) != (
            old.hotkey_next,
            old.hotkey_click_through,
            old.hotkey_show_hide,
            old.hotkey_speak,
        ):
            register_hotkeys(new)
        if (new.topic, new.cefr) != (old.topic, old.cefr):
            rotation.set_topic(new.topic)
            rotation.set_cefr(new.cefr)
            rotation.next()

    settings_service.changed.connect(on_settings_changed)
    widget.position_changed.connect(lambda p: settings_service.update(position=(p.x(), p.y())))

    rotation.vocabulary_changed.connect(view.set_vocabulary)
    rotation.vocabulary_changed.connect(lambda vocab: learned_action.setEnabled(vocab is not None))
    rotation.vocabulary_changed.connect(lambda vocab: speak_action.setEnabled(speech.available and vocab is not None))

    def auto_speak(vocab: object) -> None:
        if vocab is not None and settings_service.settings.speak_automatically and widget.isVisible():
            # Wait for the fade-out so the voice matches the word on screen.
            QTimer.singleShot(FADE_MS, speak_current)

    rotation.vocabulary_changed.connect(auto_speak)
    # Speaker icon: say the word that is on screen (rotation may already be fading to the next one).
    view.speak_requested.connect(lambda: view.shown is not None and speech.speak(view.shown.word))

    def on_instance_message() -> None:
        """A second launch brings the widget back into view; `--quit` exits cleanly."""
        while (sock := server.nextPendingConnection()) is not None:
            sock.waitForReadyRead(200)
            message = bytes(sock.readAll().data())
            sock.disconnectFromServer()
            if message == _MSG_QUIT:
                log.info("Quit requested by another process.")
                app.quit()
            else:
                widget.show()
                widget.ensure_reachable()

    server.newConnection.connect(on_instance_message)

    # Ctrl+C in a terminal: Qt's loop blocks Python signal handlers, so wake it periodically.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wake = QTimer(interval=250, timeout=lambda: None)
    wake.start()

    # --- start --------------------------------------------------------------
    rotation.start()  # lays out the first word, so the widget knows its size
    if s.position is not None:
        widget.adjustSize()
        widget.move(QPoint(*s.position))
        widget.ensure_reachable()  # saved monitor may be gone
    else:
        widget.move_to_default()
    widget.show()
    try:
        return app.exec()
    finally:
        log.info("Shutting down")
        hotkeys.unregister_all()
        tray.hide()  # removes the tray icon immediately instead of on mouse-over
        conn.close()
