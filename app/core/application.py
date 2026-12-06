"""Composition root: builds the Qt app, wires components, owns the lifecycle."""

import getpass
import logging
import signal

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

from app.core.constants import APP_ID, APP_NAME
from app.ui.widgets.floating_widget import FloatingWidget

log = logging.getLogger(__name__)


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


def run(argv: list[str]) -> int:
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # the tray keeps the app alive

    server = _acquire_single_instance()
    if server is None:
        log.info("%s is already running.", APP_NAME)
        return 0

    widget = FloatingWidget()

    reset_action = QAction("Reset position", widget, triggered=widget.move_to_default)
    quit_action = QAction("Quit", widget, triggered=app.quit)
    actions = [reset_action, quit_action]

    # Right-click on the widget shows the same menu as the tray.
    widget.addActions(actions)
    widget.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)

    menu = QMenu()
    menu.addActions(actions)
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

    widget.move_to_default()
    widget.show()
    code = app.exec()
    tray.hide()  # removes the tray icon immediately instead of on mouse-over
    return code
