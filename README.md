# Floating Vocabulary Widget

A lightweight Windows desktop widget that shows an English word and its Vietnamese
meaning in a small floating, always-on-top window, so you learn vocabulary passively
while you work. Fully offline.

## Tech stack

Python 3.12+ (developed on 3.13) · PySide6 (Essentials + Addons for QtTextToSpeech) · SQLite · JSON settings · pytest · PyInstaller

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
- **Menu:** the ⚙ button at the top right, a right-click on the widget, or the tray icon:
  - *Next word*, *Mark as learned*, *Speak word*
  - *Change every* ▸ 10 s · 20 s · 30 s · 1 min · 2 min · 5 min (any 5–3600 s in Settings)
  - *Topic* ▸ All topics or a single topic
  - *Level (CEFR)* ▸ All levels, A1–C2, or Unranked (words without a CEFR level); combines with the topic
  - *Manage words…* — search, filter by topic / learned, add, edit, delete, mark learned / learning
  - *Import CSV…*, *Settings…*, *Click-through*, *Reset position*, *Exit*
- **Rotation:** a new random word at the chosen interval. Words shown recently (last 20, remembered across restarts) are not repeated; learned words are skipped.
- **Global hotkeys** (work from any app; change them in Settings):

  | Hotkey | Action |
  |---|---|
  | `Ctrl+Alt+N` | Next word |
  | `Ctrl+Alt+C` | Toggle click-through |
  | `Ctrl+Alt+H` | Show / hide the widget |
  | `Ctrl+Alt+S` | Speak the current word |
- **Pronunciation:** the IPA from the `pronunciation` column is shown under the word (smaller, dimmer); turn it off in Settings. Hover the widget for the full entry incl. example.
- **Speaker icon** 🔈 after the IPA (or after the word when there is no IPA): click it to hear the word. Clicking anywhere else on the widget still drags it.
- **Fixed width:** the widget is 460 px wide by default (Settings → Widget width, 280–1000 px); long text wraps inside it and only the height changes.
- **Speech:** *Speak word* / `Ctrl+Alt+S` reads the word aloud with the English voices built into Windows (offline). Settings → Speech: voice, speed, and *Speak each new word when it appears*. More voices: Windows Settings → Time & language → Speech.
- **Click-through:** mouse clicks pass to the window underneath and the ⚙ button hides. Turn it off from the tray icon menu or `Ctrl+Alt+C`.
- **Settings…:** interval, topic, background opacity, widget width, font, word/meaning size and colour, pronunciation line, voice / speed / auto-speak, always on top, click-through, hotkeys. The widget position is remembered automatically.
- **Hover** the text to see the full entry when a long meaning is cut off with “…”.
- Launching a second copy does not start another instance; it brings the existing widget back into view.

## Build and release

One-time on the build PC: `winget install JRSoftware.InnoSetup` (installer compiler; your friend doesn't need it).
Close the app first (Windows locks the files of a running `dist\FloatingVocabulary\`), then:

```bat
build.bat
```

1. Runs the test suite.
2. Builds the **word list** `build\release\vocabulary.db` with `tools\import_toeic.py` from the TOEIC pipeline
   (`D:\Document\TOEIC\_output`, or set `TOEIC_OUTPUT`): words, topics and study groups only — no history, no
   learned marks. Every entry gets a stable `uid` from the pipeline keys and the list gets a version (build time).
   If the pipeline folder is missing, an existing `vocabulary.db` is reused; with neither, the build stops.
3. PyInstaller (`FloatingVocabulary.spec`, which bundles the word list) → `dist\FloatingVocabulary\`.
4. **`dist\FloatingVocabulary-Setup.exe`** (~24 MB, `installer.iss`) — the file to send — and
   `dist\FloatingVocabulary-windows.zip` (~32 MB) as a no-install alternative.

**Sharing:** attach `FloatingVocabulary-Setup.exe` to a GitHub Release (*Releases → Draft a new release*; don't commit
it — `build/` and `dist/` are git-ignored), or send it directly. Windows SmartScreen may warn once because it is
unsigned: *More info → Run anyway*.

**The installer** needs no admin rights and no Python (the app carries its own runtime). It installs to
`%LOCALAPPDATA%\Programs\Floating Vocabulary`, adds a Start-menu shortcut, optionally a desktop shortcut and
*Start with Windows*, closes a running copy before upgrading, and uninstalls from *Settings → Apps*.
Uninstalling keeps the user's words and progress in `%APPDATA%\FloatingVocabulary\`.

### Releasing new words

Update the TOEIC pipeline, run `build.bat`, send the new `Setup.exe`. Your friend runs it over the old install; on the
next start the app sees the newer word list and **merges** it into their database:

| In the new list | In your friend's database |
|---|---|
| new entry | added |
| changed entry (meaning, IPA, example, topics…) | updated in place — **learned mark and history kept** |
| entry you removed | removed (with its history) |
| — | words your friend added themselves are never touched |
| study groups | replaced |

A backup `dictionary.db.bak` is written first; a tray message reports “Word list updated: N new, N updated,
N removed.” Entries are matched by `uid` (`w:<lemma>:<sense>` / `p:<phrase key>`), so keep those keys stable in the
pipeline. Installs from before uids (the first zip release) are matched once by word + meaning; an entry whose
meaning also changed in that same release is added as a new word next to the old one.

- `FloatingVocabulary.exe --quit` asks a running copy to exit cleanly.
- `run.bat` (from source) keeps using `data\dictionary.db`, separate from the packaged app.

## macOS

The app runs on macOS from source; the same code is used, with these differences:

```sh
./run.sh      # first run creates .venv (needs Python 3.12+) and installs requirements
./build.sh    # tests, word list, dist/FloatingVocabulary.app + dist/FloatingVocabulary-macos.zip (build on a Mac)
              # word list: copy build/release/vocabulary.db from a Windows build, or set TOEIC_OUTPUT
```

- Data (packaged app): `~/Library/Application Support/FloatingVocabulary/`; from source it is `data/` as on Windows.
- The ⚙ menu also appears under the menu-bar icon. The packaged `.app` has no Dock icon (`LSUIElement`);
  when started with `./run.sh` a Python icon shows in the Dock.
- **Global hotkeys are Windows-only for now** — use the ⚙ / menu-bar menu (the hotkey fields in Settings are disabled).
- Speech uses the macOS voices (System Settings → Accessibility → Spoken Content).
- Default font is Helvetica Neue (Vietnamese-capable); change it in Settings.
- The `.app` is unsigned: the first time, right-click it → *Open* (Gatekeeper). Signing/notarisation needs an Apple Developer account.
- Not yet verified on a real Mac — please check: the widget stays visible after clicking another app,
  dragging, click-through, speech, and restart persistence.

## Your data

`dictionary.db` (SQLite) and `settings.json` live in:

- Running from source (`run.bat`): the project's `data\` folder (both git-ignored); open the database in DB Browser for SQLite.
- Packaged `.exe` (Milestone 6): `%APPDATA%\FloatingVocabulary\`, because the install folder is usually read-only.

An unreadable `settings.json` is renamed to `settings.json.bad` and defaults are used; invalid single values fall back to their default.
`app.log` (same folder, rotated at 512 KB) records startup, shutdown, warnings and any unexpected error — check it first if something misbehaves.

Tables: `vocabulary` (word, meaning, pronunciation, example, is_learned, plus part_of_speech, cefr, example_vi,
kind, relevance, notes, occurrences, source), `topic`, and
`vocabulary_topic` mapping words to topics — one word can have many topics.
`study_group` holds reference groups (kind `sound` / `meaning` / `family`: similar-sounding words,
confusing meanings, word families), browsed via *Confusing words…* in the menu —
as a list, or as A/B **Flashcards** (Space flips, ←/→ move, Shuffle).
A word that belongs to a sound/meaning group shows an amber **!** next to it: hover for the words it is
confused with, click to open the browser filtered to it.
`display_history` records shown words (last 1000 kept) so rotation avoids recent repeats. A brand-new database is empty.
Load the TOEIC dataset (built in `D:\Document\TOEIC\_output`) with
`python tools/import_toeic.py [OUTPUT_DIR] [DB_PATH]` — it replaces all words, topics, history and study groups.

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
main.py                         entry point, file logging, uncaught-exception logging
FloatingVocabulary.spec         PyInstaller build definition (used by build.bat)
build.bat / run.bat             Windows: build the .exe / run from source without a console
build.sh / run.sh               macOS: build the .app / run from source
app/core/application.py         composition root, tray, lifecycle, single instance
app/core/constants.py           defaults
app/ui/widgets/floating_widget.py  frameless translucent always-on-top window
app/ui/widgets/vocabulary_view.py  word + meaning rendering, wrapping, fade transition
app/core/paths.py               database location, %APPDATA% data dir, bundled resource paths
app/models/vocabulary.py        Vocabulary dataclass
app/database/connection.py      SQLite connection, schema, versioning
app/repositories/vocabulary_repository.py  all SQL for vocabulary
app/services/vocabulary_service.py         validation, CRUD, topics, CSV import
app/services/rotation_service.py           next-word selection + QTimer, emits vocabulary_changed
app/repositories/history_repository.py     display history (record, recent, prune)
app/services/settings_service.py           Settings dataclass, validated JSON load / atomic save
app/services/speech_service.py             text-to-speech with installed Windows voices (QtTextToSpeech)
app/platform/windows_hotkeys.py            global hotkeys (Win32 RegisterHotKey); reports unsupported elsewhere
app/ui/dialogs/settings_dialog.py          Settings dialog
app/ui/dialogs/word_manager_dialog.py      word manager + add/edit form
app/ui/dialogs/study_dialog.py             confusing words / word families browser
app/repositories/study_repository.py       all SQL for study_group
tools/import_toeic.py           load the TOEIC dataset into the database
tests/                          pytest suite
```

## Status / development checklist

- [x] **M1 – Window foundation:** frameless, translucent, always-on-top, no taskbar entry, no focus stealing, native drag, off-screen recovery, tray + context menu, single instance
- [x] **M2 – Vocabulary display:** word + meaning, Segoe UI typography, wrap to 360px with elision after 2/3 lines, fade transition, size changes anchored to the nearest screen edge
- [x] **M3 – Data management:** SQLite in %APPDATA% with schema versioning, repository + service, CRUD with validation, learned flag, topics, CSV import (header/no header, `,`/`;`/tab, error report), *Import CSV…* menu
  - Many-to-many topics (`topic` + `vocabulary_topic`, schema v2 with automatic migration), ⚙ menu button on the widget, database in `data/` when running from source
- [x] **M4 – Rotation engine:** RotationService (random, no repeats within the last 20 shown, learned words skipped, empty-state), persisted + pruned display history, QTimer interval with manual *Next word* restarting the countdown, *Mark as learned*
- [x] **M5 – Settings & interaction:** SettingsService (validated JSON, atomic save, corrupt-file backup), settings dialog, interval + topic quick menus, remembered position, global hotkeys, click-through toggle, background opacity / font / colours, always-on-top toggle, word manager
- [x] **M6 – Testing & packaging:** 83 automated tests, PyInstaller one-folder build (68 MB, unused Qt OpenGL/translations stripped), file logging, `--quit`, verified exe startup/shutdown, persistence, CPU and memory

## Verification

Automated: `pytest` (107 tests — services, repositories, migrations, CSV import, rotation incl. timer,
settings validation, hotkey parsing, dialogs, view wrapping/fade, window geometry).

Measured on the packaged exe (Windows 11, 5 s rotation, 2-minute soak): startup to running < 0.5 s,
average CPU 0.1 %, private memory flat at ~30 MB (no growth), clean exit code 0 via `--quit`,
database and settings persist across restarts, second launch refused, global hotkey works.

Manual checklist (desktop behaviour that cannot be unit-tested):

- [ ] Widget is transparent around the rounded backdrop and stays above a maximised window
- [ ] Dragging works, including onto a second monitor and across monitors with different scaling
- [ ] Unplugging the monitor the widget is on brings it back to a visible screen
- [ ] Click-through: clicks reach the app underneath; `Ctrl+Alt+C` / tray menu turns it off
- [ ] Hotkeys work while another app has focus; the widget never steals focus or typing
- [ ] Position, interval, topic and appearance survive a restart
- [ ] Exit from the ⚙ menu removes the widget and the tray icon

## Known limitations

- Always-on-top cannot stay above exclusive-fullscreen games or UAC prompts (Windows behaviour).
- No installer or start-with-Windows option; the exe is unsigned, so Windows SmartScreen may warn on first run ("More info → Run anyway"). The exe uses the default icon.
- Speech reads the English word only, and only voices installed in Windows are available (David, Zira, Mark by default).
- Topic selection is one topic or all; several topics at once is not supported yet.
- Hotkeys need Ctrl, Alt or Win plus a letter, digit, F-key, arrow, Space or navigation key. A hotkey already taken by another app is reported via a tray notification.
- Topics can be added or reassigned per word, but not renamed or deleted from the UI (use DB Browser).
