# Floating Vocabulary Widget

A lightweight Windows desktop widget that shows an English word and its Vietnamese
meaning in a small floating, always-on-top window, so you learn vocabulary passively
while you work. Fully offline.

## Tech stack

Python 3.12+ (developed on 3.13) · PySide6 · SQLite · JSON settings · pytest · PyInstaller

## Setup

```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

```powershell
python main.py      # widget appears bottom-right of the primary screen
pytest              # automated tests
```

- **Move:** drag the widget with the left mouse button.
- **Menu:** right-click the widget, or use the tray icon → *Reset position* / *Quit*.
- Launching a second copy does not start another instance; it brings the existing widget back into view.

## Project structure

```
main.py                         entry point
app/core/application.py         composition root, tray, lifecycle, single instance
app/core/constants.py           defaults
app/ui/widgets/floating_widget.py  frameless translucent always-on-top window
tests/                          pytest suite
```

Later milestones add `services/`, `repositories/`, `models/`, `database/` and `platform/`
(see the plan in the development checklist below).

## Status / development checklist

- [x] **M1 – Window foundation:** frameless, translucent, always-on-top, no taskbar entry, no focus stealing, native drag, off-screen recovery, tray + context menu, single instance
- [ ] M2 – Vocabulary display (word + meaning, typography, long text, fade transition)
- [ ] M3 – Data management (SQLite, repositories, CRUD, CSV import, topics)
- [ ] M4 – Rotation engine (timer, manual next, no recent repeats, history)
- [ ] M5 – Settings & interaction (settings dialog, JSON persistence, global hotkeys, click-through, word manager)
- [ ] M6 – Testing & packaging (PyInstaller)

## Known limitations

- Widget position is not remembered across restarts yet (arrives with settings in M5); it starts bottom-right of the primary screen.
- Always-on-top cannot stay above exclusive-fullscreen games or UAC prompts (Windows behaviour).
- Placeholder text only until M2.
