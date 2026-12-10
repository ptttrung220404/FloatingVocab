# PyInstaller build definition. Run build.bat (tests first, then this).
# One-folder build: starts faster than --onefile (no unpacking to %TEMP% on every launch)
# and triggers fewer antivirus false positives.

a = Analysis(
    ["main.py"],
    datas=[("data/sample_vocabulary.csv", "data")],  # read-only seed; user data goes to %APPDATA%
    excludes=["tkinter", "unittest", "pydoc", "pytest", "_pytest"],
)


_UNNEEDED = (
    # Software OpenGL fallback (~20 MB): the widget paints with the raster engine.
    "opengl32sw.dll",
    # Qt's own UI translations (~7 MB): this app's UI is English.
    "PySide6/translations/",
    # Pulled in by PySide6-Addons but unused: the on-screen virtual keyboard plugin and the
    # Qt Quick/QML/OpenGL stack it needs (~14 MB) ...
    "qtvirtualkeyboardplugin.dll", "Qt6VirtualKeyboard.dll", "Qt6Quick.dll", "Qt6Qml", "Qt6OpenGL.dll",
    # ... and the FFmpeg media backend (~19 MB, video/audio-file codecs). Speech only needs
    # Qt Multimedia's audio output, which the Windows media plugin provides.
    "ffmpegmediaplugin.dll", "avcodec-", "avformat-", "avutil-", "swresample-", "swscale-",
    "Qt6MultimediaWidgets.dll",
    "qtexttospeech_mock.dll",  # silent engine for tests only
)


def _needed(entry) -> bool:
    name = entry[0].replace("\\", "/")
    return not any(part in name for part in _UNNEEDED)


a.binaries = [b for b in a.binaries if _needed(b)]
a.datas = [d for d in a.datas if _needed(d)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FloatingVocabulary",
    console=False,  # windowed: errors go to %APPDATA%\FloatingVocabulary\app.log
    upx=False,  # UPX-packed Qt DLLs are a common antivirus trigger
)
coll = COLLECT(exe, a.binaries, a.datas, name="FloatingVocabulary", upx=False)
