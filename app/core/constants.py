"""Application-wide constants and defaults.

User-tunable values move to SettingsService in Milestone 5; these stay as the defaults.
"""

APP_NAME = "Floating Vocabulary"
APP_ID = "FloatingVocabulary"  # single-instance pipe name and %APPDATA% folder name
DB_FILENAME = "dictionary.db"
DEV_DB_PATH = "data/dictionary.db"  # used when running from source (project folder)
SAMPLE_CSV = "data/sample_vocabulary.csv"  # seeds a brand-new database

SCREEN_MARGIN = 24  # px gap between the widget and the screen edge at the default position
MIN_REACHABLE = 40  # px of the widget that must stay on some screen so it can be grabbed again
CORNER_RADIUS = 10
BACKDROP_ALPHA = 140  # 0-255; semi-transparent backdrop keeps text readable on any wallpaper
CONTENT_MARGINS = (16, 10, 8, 12)  # left, top, right, bottom (right is smaller: the ⚙ button pads it)
MENU_BUTTON_SPACING = 6  # px between the text and the ⚙ button
MENU_BUTTON_STYLE = """
QToolButton { border: none; background: transparent; padding: 0 2px;
              font-family: "Segoe UI Symbol"; font-size: 12pt; color: rgba(255, 255, 255, 110); }
QToolButton:hover { color: rgba(255, 255, 255, 235); }
QToolButton::menu-indicator { image: none; width: 0; }
"""

# Typography (Segoe UI ships with Windows and covers Vietnamese diacritics)
FONT_FAMILY = "Segoe UI"
WORD_POINT_SIZE = 18
MEANING_POINT_SIZE = 13
WORD_COLOR = "#ffffff"
MEANING_COLOR = "#d8d8d8"
LINE_GAP = 2  # px between word block and meaning block
MAX_TEXT_WIDTH = 360  # px (logical); longer text wraps
MAX_WORD_LINES = 2
MAX_MEANING_LINES = 3  # beyond this the text is elided with "…"
EMPTY_TEXT = "No vocabulary yet"

FADE_MS = 350  # duration of a full fade out or fade in
