# PyInstaller build definition. Run build.bat (tests first, then this).
# One-folder build: starts faster than --onefile (no unpacking to %TEMP% on every launch)
# and triggers fewer antivirus false positives.

a = Analysis(
    ["main.py"],
    datas=[("data/sample_vocabulary.csv", "data")],  # read-only seed; user data goes to %APPDATA%
    excludes=["tkinter", "unittest", "pydoc", "pytest", "_pytest"],
)


def _needed(entry) -> bool:
    name = entry[0].replace("\\", "/")
    # opengl32sw.dll (~20 MB): software OpenGL fallback; the widget paints with the raster engine.
    # translations (~7 MB): Qt's own UI strings; this app's UI is English.
    return not (name.endswith("opengl32sw.dll") or name.startswith("PySide6/translations/"))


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
