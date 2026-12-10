"""Cross-platform behaviour that can be simulated on any OS (the real macOS run is manual)."""

import importlib
import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

import app.core.paths as paths
import app.platform.windows_hotkeys as hotkeys_module
from app.services.settings_service import Settings
from app.ui.dialogs.settings_dialog import SettingsDialog
from app.ui.widgets.floating_widget import FloatingWidget

qapp = QApplication.instance() or QApplication([])


@pytest.mark.parametrize(
    "platform, env, expected",
    [
        ("win32", {"APPDATA": "{tmp}/Roaming"}, "{tmp}/Roaming/FloatingVocabulary"),
        ("darwin", {}, "{home}/Library/Application Support/FloatingVocabulary"),
        ("linux", {"XDG_DATA_HOME": "{tmp}/xdg"}, "{tmp}/xdg/FloatingVocabulary"),
        ("linux", {}, "{home}/.local/share/FloatingVocabulary"),
    ],
)
def test_app_data_dir_follows_os_convention(monkeypatch, tmp_path, platform, env, expected):
    home = tmp_path / "home"
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(Path, "home", lambda: home)
    for key in ("APPDATA", "XDG_DATA_HOME"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value.format(tmp=tmp_path))
    result = paths.app_data_dir()
    assert result == Path(expected.format(tmp=tmp_path, home=home))
    assert result.is_dir()


def test_hotkeys_module_imports_without_wintypes(monkeypatch):
    """On macOS/Linux `ctypes.wintypes` may be unimportable; the module must still load."""
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "ctypes.wintypes", None)  # makes `import ctypes.wintypes` fail
    try:
        reloaded = importlib.reload(hotkeys_module)
        hotkeys = reloaded.GlobalHotkeys()
        assert not hotkeys.supported
        assert reloaded.parse_hotkey("Ctrl+Alt+N") is not None  # parsing is platform-neutral
        assert hotkeys.register("Ctrl+Alt+N", lambda: None)  # returns a reason, does not raise
        assert hotkeys.register("", lambda: None) is None  # disabled hotkey is fine everywhere
        hotkeys.unregister_all()
    finally:
        monkeypatch.undo()
        importlib.reload(hotkeys_module)


def test_settings_dialog_disables_hotkeys_where_unsupported():
    original = Settings(hotkey_next="Ctrl+Alt+P")
    dialog = SettingsDialog(original, [], [], None, hotkeys_supported=False)
    assert not dialog.hotkey_next.isEnabled()
    assert dialog.result_settings() == original  # saved hotkeys are kept, not wiped


def test_widget_stays_visible_when_app_is_inactive_on_macos():
    from PySide6.QtCore import Qt

    assert FloatingWidget().testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
