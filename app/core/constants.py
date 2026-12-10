"""Application-wide constants. Values marked (default) are user-tunable via Settings."""

import sys

APP_NAME = "Floating Vocabulary"
APP_ID = "FloatingVocabulary"  # single-instance pipe name and %APPDATA% folder name
DB_FILENAME = "dictionary.db"
SETTINGS_FILENAME = "settings.json"
LOG_FILENAME = "app.log"
LOG_MAX_BYTES = 512 * 1024
LOG_BACKUPS = 2
DEV_DATA_DIR = "data"  # holds the database and settings when running from source
STARTER_DB = "data/vocabulary.db"  # word list bundled in the release; copied for the user on first run

SCREEN_MARGIN = 24  # px gap between the widget and the screen edge at the default position
MIN_REACHABLE = 40  # px of the widget that must stay on some screen so it can be grabbed again
CORNER_RADIUS = 10
BACKGROUND_OPACITY = 55  # (default) % opacity of the backdrop that keeps text readable on any wallpaper
CONTENT_MARGINS = (16, 10, 8, 12)  # left, top, right, bottom (right is smaller: the ⚙ button pads it)
MENU_BUTTON_SPACING = 6  # px between the text and the ⚙ button
MENU_BUTTON_STYLE = """
QToolButton { border: none; background: transparent; padding: 0 2px;
              font-family: "Segoe UI Symbol"; font-size: 12pt; color: rgba(255, 255, 255, 110); }
QToolButton:hover { color: rgba(255, 255, 255, 235); }
QToolButton::menu-indicator { image: none; width: 0; }
"""

# Typography: a system font that ships with the OS and covers Vietnamese diacritics (default)
FONT_FAMILY = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(sys.platform, "Noto Sans")
WORD_POINT_SIZE = 18  # (default)
MEANING_POINT_SIZE = 13  # (default)
WORD_COLOR = "#ffffff"  # (default)
MEANING_COLOR = "#d8d8d8"  # (default)
LINE_GAP = 2  # px between word block and meaning block
MAX_TEXT_WIDTH = 360  # px (logical); initial text column width before the widget width is applied
WIDGET_WIDTH = 460  # (default) px, fixed total widget width; height follows the text
WIDGET_WIDTH_RANGE = (280, 1000)
SPEAKER_GAP = 8  # px between the IPA (or word) and the speaker icon
SPEAKER_ALPHA = 0.6  # speaker icon opacity when not hovered
CONFUSION_COLOR = "#ffb84d"  # amber "!" next to words that are easily confused with others
MAX_WORD_LINES = 2
MAX_MEANING_LINES = 3  # beyond this the text is elided with "…"
PRONUNCIATION_SIZE_DELTA = 2  # IPA is drawn this many pt smaller than the meaning
PRONUNCIATION_ALPHA = 0.7  # ...in the meaning colour at this opacity
EMPTY_TEXT = "No words to show — import a CSV"

FADE_MS = 350  # duration of a full fade out or fade in

# Rotation
INTERVAL_SECONDS = 30  # (default) time each word stays on screen
INTERVAL_PRESETS = (10, 20, 30, 60, 120, 300)  # seconds, offered in the ⚙ menu
INTERVAL_RANGE = (5, 3600)  # seconds, allowed in the settings dialog
CEFR_LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")  # level filter in the menu
UNRANKED = "unranked"  # level filter value: words without a CEFR level
RECENT_WINDOW = 20  # a word is not repeated until this many others were shown (capped at count-1)
HISTORY_KEEP = 1000  # display_history rows kept; older ones are pruned

# Global hotkeys (defaults)
HOTKEY_NEXT = "Ctrl+Alt+N"
HOTKEY_CLICK_THROUGH = "Ctrl+Alt+C"
HOTKEY_SHOW_HIDE = "Ctrl+Alt+H"
HOTKEY_SPEAK = "Ctrl+Alt+S"

SPEECH_LANGUAGE = "en_US"  # preferred voice locale; any English voice is used as a fallback

POSITION_SAVE_DELAY_MS = 800  # save the widget position this long after it stops moving
