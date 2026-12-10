"""Filesystem locations: per-user data folder, read-only resources next to the code."""

import os
import sys
from pathlib import Path

from app.core.constants import APP_ID, DB_FILENAME, DEV_DATA_DIR, SETTINGS_FILENAME


def app_data_dir() -> Path:
    r"""The OS's per-user app data folder, created on first use. Never the install directory.

    Windows: %APPDATA%\FloatingVocabulary
    macOS:   ~/Library/Application Support/FloatingVocabulary
    Linux:   $XDG_DATA_HOME/FloatingVocabulary (default ~/.local/share)
    """
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    path = base / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_data_dir() -> Path:
    """Where the database, settings and log live.
    From source: the project's data/ folder (easy to inspect while developing).
    Packaged app: app_data_dir(), because the install folder is usually read-only."""
    if getattr(sys, "frozen", False):
        return app_data_dir()
    return resource_path(DEV_DATA_DIR)


def database_path() -> Path:
    return user_data_dir() / DB_FILENAME


def settings_path() -> Path:
    return user_data_dir() / SETTINGS_FILENAME


def resource_path(relative: str) -> Path:
    """Bundled read-only file; works from source and from a PyInstaller build (sys._MEIPASS)."""
    base = getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])
    return Path(base) / relative
