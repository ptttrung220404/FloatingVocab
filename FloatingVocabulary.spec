# PyInstaller build definition. Run build.bat (Windows) or ./build.sh (macOS): tests first, then this.
# One-folder build: starts faster than --onefile (no unpacking to a temp folder on every launch)
# and triggers fewer antivirus false positives. PyInstaller cannot cross-compile: build the
# Windows app on Windows and the macOS app on a Mac.
import os
import sys

# The starter word list, built by build.bat / build.sh from the TOEIC pipeline. It is copied into
# the user's data folder on first run; the user's own database is never overwritten by updates.
STARTER = "build/release/vocabulary.db"
if not os.path.isfile(STARTER):
    raise SystemExit(f"{STARTER} is missing: run build.bat (or build.sh), which builds it first.")

a = Analysis(
    ["main.py"],
    datas=[(STARTER, "data")],  # -> data/vocabulary.db inside the app (app.core.constants.STARTER_DB)
    excludes=["tkinter", "unittest", "pydoc", "pytest", "_pytest"],
)

# Parts of PySide6 the app never uses. Qt loads these on demand, so dropping them is safe everywhere.
_UNNEEDED = [
    "opengl32sw",  # software OpenGL fallback (~20 MB); the widget paints with the raster engine
    "translations/",  # Qt's own UI translations (~7 MB); this app's UI is English
    "qtvirtualkeyboardplugin",  # on-screen keyboard input plugin (from PySide6-Addons)
    # FFmpeg media backend (~19 MB, video/audio-file codecs); speech only needs Qt Multimedia's
    # audio output, which the platform media plugin provides.
    "ffmpegmediaplugin", "avcodec", "avformat", "avutil", "swresample", "swscale",
    "qtexttospeech_mock",  # silent speech engine for tests only
]
if sys.platform == "win32":
    # Libraries only the virtual keyboard needed. Verified on Windows (a trimmed build still
    # speaks); macOS keeps its Qt frameworks because that build can only be checked on a Mac.
    _UNNEEDED += ["Qt6VirtualKeyboard.dll", "Qt6Quick.dll", "Qt6Qml", "Qt6OpenGL.dll", "Qt6MultimediaWidgets.dll"]


def _needed(entry) -> bool:
    name = entry[0].replace("\\", "/")
    return not ("PySide6" in name and any(part in name for part in _UNNEEDED))


a.binaries = [b for b in a.binaries if _needed(b)]
a.datas = [d for d in a.datas if _needed(d)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FloatingVocabulary",
    console=False,  # windowed: errors go to app.log in the user data folder
    upx=False,  # UPX-packed Qt DLLs are a common antivirus trigger
)
coll = COLLECT(exe, a.binaries, a.datas, name="FloatingVocabulary", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="FloatingVocabulary.app",
        bundle_identifier="app.floatingvocabulary",
        info_plist={
            "CFBundleDisplayName": "Floating Vocabulary",
            "CFBundleShortVersionString": "1.0.0",
            "LSUIElement": True,  # menu-bar app: no Dock icon, like the Windows tray app
            "NSHighResolutionCapable": True,
        },
    )
