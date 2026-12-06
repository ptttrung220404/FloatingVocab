"""Composition root: builds the Qt app, wires components, owns the lifecycle."""

import getpass
import logging
import signal
import sqlite3

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QStyle, QSystemTrayIcon

from app.core.constants import APP_ID, APP_NAME, SAMPLE_CSV
from app.core.paths import database_path, resource_path
from app.database.connection import connect
from app.repositories.vocabulary_repository import VocabularyRepository
from app.services.vocabulary_service import VocabularyError, VocabularyService
from app.ui.widgets.floating_widget import FloatingWidget

log = logging.getLogger(__name__)

_DEMO_INTERVAL_MS = 4000  # ponytail: becomes the rotation-interval setting in Milestones 4-5
_MAX_ERRORS_SHOWN = 10


def _acquire_single_instance() -> QLocalServer | None:
    """Return a listening server, or None if another instance already runs for this user."""
    name = f"{APP_ID}-{getpass.getuser()}"
    probe = QLocalSocket()
    probe.connectToServer(name)
    if probe.waitForConnected(200):
        probe.disconnectFromServer()
        return None
    server = QLocalServer()
    if not server.listen(name):
        QLocalServer.removeServer(name)  # stale socket (non-Windows); no-op for Windows pipes
        if not server.listen(name):
            log.warning("Single-instance guard unavailable: %s", server.errorString())
    return server


def _seed_if_new(service: VocabularyService) -> None:
    sample = resource_path(SAMPLE_CSV)
    try:
        result = service.import_csv(sample)
    except (OSError, VocabularyError):
        log.exception("Could not seed the new database from %s", sample)
        return
    log.info("Seeded new database with %d sample words.", result.added)


def _import_csv_interactively(service: VocabularyService) -> bool:
    """Ask for a CSV, import it, report the outcome. Returns True if any word was added."""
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
    return result.added > 0


def run(argv: list[str]) -> int:
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # the tray keeps the app alive

    server = _acquire_single_instance()
    if server is None:
        log.info("%s is already running.", APP_NAME)
        return 0

    db_path = database_path()
    try:
        conn, is_new_db = connect(db_path)
    except (sqlite3.DatabaseError, RuntimeError) as exc:
        log.exception("Cannot open %s", db_path)
        QMessageBox.critical(None, APP_NAME, f"Cannot open the vocabulary database:\n{db_path}\n\n{exc}")
        return 1
    service = VocabularyService(VocabularyRepository(conn))
    if is_new_db:
        _seed_if_new(service)

    widget = FloatingWidget()

    # ponytail: sequential walk over unlearned words; replaced by RotationService in Milestone 4
    position = 0

    def show_next() -> None:
        nonlocal position
        words = service.list_vocabulary(learned=False)
        widget.view.set_vocabulary(words[position % len(words)] if words else None)
        position += 1

    rotation_timer = QTimer(interval=_DEMO_INTERVAL_MS, timeout=show_next)

    def next_now() -> None:
        show_next()
        rotation_timer.start()  # restart so a manual "next" gets a full interval

    def import_csv() -> None:
        if _import_csv_interactively(service):
            next_now()

    next_action = QAction("Next word", widget, triggered=next_now)
    import_action = QAction("Import CSV…", widget, triggered=import_csv)
    reset_action = QAction("Reset position", widget, triggered=widget.move_to_default)
    exit_action = QAction("Exit", widget, triggered=app.quit)

    menu = QMenu()
    menu.addActions([next_action, import_action])
    menu.addSeparator()
    menu.addActions([reset_action, exit_action])

    # Same menu from the ⚙ button, a right-click on the widget, and the tray icon.
    widget.set_menu(menu)
    widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    widget.customContextMenuRequested.connect(lambda pos: menu.popup(widget.mapToGlobal(pos)))
    tray = QSystemTrayIcon(app.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation))
    tray.setToolTip(APP_NAME)
    tray.setContextMenu(menu)
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray.show()
    else:
        log.warning("System tray unavailable; use the widget's right-click menu to quit.")

    # A second launch brings the existing widget back into view.
    server.newConnection.connect(lambda: (widget.show(), widget.ensure_reachable()))

    # Ctrl+C in a terminal: Qt's loop blocks Python signal handlers, so wake it periodically.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wake = QTimer(interval=250, timeout=lambda: None)
    wake.start()

    show_next()
    rotation_timer.start()
    widget.move_to_default()
    widget.show()
    try:
        return app.exec()
    finally:
        tray.hide()  # removes the tray icon immediately instead of on mouse-over
        conn.close()
