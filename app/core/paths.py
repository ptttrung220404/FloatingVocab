"""Filesystem locations: user data in %APPDATA%, read-only resources next to the code."""

import os
import sys
from pathlib import Path

from app.core.constants import APP_ID, DB_FILENAME, DEV_DB_PATH


def app_data_dir() -> Path:
    """%APPDATA%\\FloatingVocabulary, created on first use. Never the install directory."""
    path = Path(os.environ.get("APPDATA") or Path.home()) / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    """From source: the project's data/dictionary.db (easy to inspect while developing).
    Packaged .exe: %APPDATA%, because the install folder is usually read-only."""
    if getattr(sys, "frozen", False):
        return app_data_dir() / DB_FILENAME
    return resource_path(DEV_DB_PATH)


def resource_path(relative: str) -> Path:
    """Bundled read-only file; works from source and from a PyInstaller build (sys._MEIPASS)."""
    base = getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])
    return Path(base) / relative
