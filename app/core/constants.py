"""Application-wide constants and defaults.

User-tunable values move to SettingsService in Milestone 5; these stay as the defaults.
"""

APP_NAME = "Floating Vocabulary"
APP_ID = "FloatingVocabulary"  # single-instance pipe name, later the %APPDATA% folder name

SCREEN_MARGIN = 24  # px gap between the widget and the screen edge at the default position
MIN_REACHABLE = 40  # px of the widget that must stay on some screen so it can be grabbed again
CORNER_RADIUS = 10
BACKDROP_ALPHA = 140  # 0-255; semi-transparent backdrop keeps text readable on any wallpaper
