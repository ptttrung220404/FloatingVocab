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

Double-click `run.bat` (no console window), or from a terminal:

```powershell
.venv\Scripts\python main.py   # widget appears bottom-right of the primary screen
pytest              # automated tests
```

- **Move:** drag the widget with the left mouse button.
- **Menu:** the ⚙ button at the top right, a right-click on the widget, or the tray icon → *Next word* / *Import CSV…* / *Reset position* / *Exit*.
- **Hover** the text to see the full entry when a long meaning is cut off with “…”.
- Launching a second copy does not start another instance; it brings the existing widget back into view.

## Your data

SQLite database:

- Running from source (`run.bat`): `data\dictionary.db` in the project folder (git-ignored), easy to open in DB Browser for SQLite.
- Packaged `.exe` (Milestone 6): `%APPDATA%\FloatingVocabulary\dictionary.db`, because the install folder is usually read-only.

Tables: `vocabulary` (word, meaning, pronunciation, example, is_learned), `topic`, and
`vocabulary_topic` mapping words to topics — one word can have many topics.
`display_history` records shown words (used from Milestone 4). A brand-new database is
seeded with ~40 sample words from `data/sample_vocabulary.csv`.

## CSV import format

```csv
word,meaning,pronunciation,example,topics
resilient,"kiên cường, có khả năng phục hồi nhanh",/rɪˈzɪl.jənt/,Children are resilient.,Emotions
commute,đi lại hằng ngày,/kəˈmjuːt/,My commute takes an hour.,Work|Daily life
```

- `word` and `meaning` are required; the other columns are optional and may be in any order.
- Without a header row, columns are read in the order above.
- Encoding must be **UTF-8** (Excel: *Save As → CSV UTF-8*). Delimiter `,` `;` or tab.
- Quote a field that contains the delimiter: `"kiên cường, bền bỉ"`.
- `topics` (or `topic`) may hold several topics separated by `|`, e.g. `Work|Daily life`.
- Re-importing is safe: an entry with the same word (case-insensitive) and meaning is not duplicated, but it gains any new topics from the file.

## Project structure

```
main.py                         entry point
app/core/application.py         composition root, tray, lifecycle, single instance
app/core/constants.py           defaults
app/ui/widgets/floating_widget.py  frameless translucent always-on-top window
app/ui/widgets/vocabulary_view.py  word + meaning rendering, wrapping, fade transition
app/core/paths.py               database location, %APPDATA% data dir, bundled resource paths
app/models/vocabulary.py        Vocabulary dataclass
app/database/connection.py      SQLite connection, schema, versioning
app/repositories/vocabulary_repository.py  all SQL for vocabulary
app/services/vocabulary_service.py         validation, CRUD, topics, CSV import
data/sample_vocabulary.csv      seed data for a new database
tests/                          pytest suite
```

Later milestones add `rotation_service`, `history_repository`, `settings_service` and `platform/`.

## Status / development checklist

- [x] **M1 – Window foundation:** frameless, translucent, always-on-top, no taskbar entry, no focus stealing, native drag, off-screen recovery, tray + context menu, single instance
- [x] **M2 – Vocabulary display:** word + meaning, Segoe UI typography, wrap to 360px with elision after 2/3 lines, fade transition, size changes anchored to the nearest screen edge
- [x] **M3 – Data management:** SQLite in %APPDATA% with schema versioning, repository + service, CRUD with validation, learned flag, topics, CSV import (header/no header, `,`/`;`/tab, error report), sample seed, *Import CSV…* menu
  - Many-to-many topics (`topic` + `vocabulary_topic`, schema v2 with automatic migration), ⚙ menu button on the widget, database in `data/` when running from source
- [ ] M4 – Rotation engine (timer, manual next, no recent repeats, history)
- [ ] M5 – Settings & interaction (settings dialog, JSON persistence, global hotkeys, click-through, word manager)
- [ ] M6 – Testing & packaging (PyInstaller)

## Known limitations

- Widget position is not remembered across restarts yet (arrives with settings in M5); it starts bottom-right of the primary screen.
- Always-on-top cannot stay above exclusive-fullscreen games or UAC prompts (Windows behaviour).
- Words come from SQLite but are shown in order every 4 s; random no-repeat rotation and history arrive in M4.
- Add/edit/delete/mark learned exist in the service layer but have no UI until the word manager (M5); use CSV import meanwhile.
- Fonts, colours and sizes are constants in `app/core/constants.py` until the settings dialog (M5).
