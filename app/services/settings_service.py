"""User settings persisted as JSON. Missing, corrupt or out-of-range values fall back to defaults."""

import json
import logging
import os
import re
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from app.core.constants import (
    BACKGROUND_OPACITY,
    CEFR_LEVELS,
    FONT_FAMILY,
    HOTKEY_CLICK_THROUGH,
    HOTKEY_NEXT,
    HOTKEY_SHOW_HIDE,
    HOTKEY_SPEAK,
    INTERVAL_RANGE,
    INTERVAL_SECONDS,
    MEANING_COLOR,
    MEANING_POINT_SIZE,
    UNRANKED,
    WIDGET_WIDTH,
    WIDGET_WIDTH_RANGE,
    WORD_COLOR,
    WORD_POINT_SIZE,
)

log = logging.getLogger(__name__)

FONT_SIZE_RANGE = (8, 72)
SPEECH_RATE_RANGE = (-10, 10)  # tenths: -10 = slowest, 0 = normal, 10 = fastest
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class Settings:
    interval_seconds: int = INTERVAL_SECONDS
    topic: str | None = None  # None = all topics
    cefr: str | None = None  # None = all levels; a CEFR_LEVELS value or UNRANKED
    background_opacity: int = BACKGROUND_OPACITY  # percent
    widget_width: int = WIDGET_WIDTH  # px; fixed, height follows the text
    font_family: str = FONT_FAMILY
    word_font_size: int = WORD_POINT_SIZE
    meaning_font_size: int = MEANING_POINT_SIZE
    word_color: str = WORD_COLOR
    meaning_color: str = MEANING_COLOR
    position: tuple[int, int] | None = None  # None = default corner
    always_on_top: bool = True
    click_through: bool = False
    hotkey_next: str = HOTKEY_NEXT  # "" disables a hotkey
    hotkey_click_through: str = HOTKEY_CLICK_THROUGH
    hotkey_show_hide: str = HOTKEY_SHOW_HIDE
    hotkey_speak: str = HOTKEY_SPEAK
    show_pronunciation: bool = True  # IPA line under the word
    speak_automatically: bool = False  # say each new word when it appears
    voice: str = ""  # installed English voice name; "" = Windows default
    speech_rate: int = 0  # see SPEECH_RATE_RANGE


def _clamp(value: int, bounds: tuple[int, int]) -> int:
    return max(bounds[0], min(bounds[1], value))


def validate(raw: dict) -> Settings:
    """Build Settings from untrusted data, field by field; bad fields get their default."""
    defaults = Settings()
    values = {}
    for f in fields(Settings):
        default = getattr(defaults, f.name)
        value = raw.get(f.name, default)
        if f.name == "position":
            ok = value is None or (
                isinstance(value, (list, tuple))
                and len(value) == 2
                and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
            )
            values[f.name] = tuple(value) if ok and value is not None else (None if ok else default)
        elif f.name == "cefr":
            values[f.name] = value if value in (*CEFR_LEVELS, UNRANKED) else None
        elif f.name == "topic":
            values[f.name] = value.strip() or None if isinstance(value, str) else None
        elif isinstance(default, bool):
            values[f.name] = value if isinstance(value, bool) else default
        elif isinstance(default, int):
            values[f.name] = value if isinstance(value, int) and not isinstance(value, bool) else default
        else:  # str
            values[f.name] = value if isinstance(value, str) else default

    values["interval_seconds"] = _clamp(values["interval_seconds"], INTERVAL_RANGE)
    values["background_opacity"] = _clamp(values["background_opacity"], (0, 100))
    values["word_font_size"] = _clamp(values["word_font_size"], FONT_SIZE_RANGE)
    values["meaning_font_size"] = _clamp(values["meaning_font_size"], FONT_SIZE_RANGE)
    values["widget_width"] = _clamp(values["widget_width"], WIDGET_WIDTH_RANGE)
    values["speech_rate"] = _clamp(values["speech_rate"], SPEECH_RATE_RANGE)
    for key in ("word_color", "meaning_color"):
        if not _COLOR.match(values[key]):
            values[key] = getattr(defaults, key)
    if not values["font_family"].strip():
        values["font_family"] = defaults.font_family
    return Settings(**values)


def load_settings(path: Path) -> Settings:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError) as exc:
        backup = path.with_name(path.name + ".bad")
        log.warning("Settings file %s is unreadable (%s); using defaults, kept a copy at %s", path, exc, backup)
        try:
            os.replace(path, backup)
        except OSError:
            log.exception("Could not back up %s", path)
        return Settings()
    if not isinstance(raw, dict):
        log.warning("Settings file %s has no JSON object; using defaults.", path)
        return Settings()
    return validate(raw)


def save_settings(path: Path, settings: Settings) -> None:
    """Atomic write: a crash mid-save never leaves a half-written settings file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


class SettingsService(QObject):
    changed = Signal(object, object)  # (old Settings, new Settings)

    def __init__(self, path: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._path = path
        self._settings = load_settings(path)

    @property
    def settings(self) -> Settings:
        return self._settings

    def update(self, **changes: object) -> Settings:
        """Apply changes (validated), persist, and emit `changed` if anything differs."""
        new = validate(asdict(replace(self._settings, **changes)))
        if new != self._settings:
            old, self._settings = self._settings, new
            try:
                save_settings(self._path, new)
            except OSError:
                log.exception("Could not save settings to %s", self._path)
            self.changed.emit(old, new)
        return new
