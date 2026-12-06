@echo off
rem Runs the tests, then builds dist\FloatingVocabulary\FloatingVocabulary.exe
cd /d "%~dp0"
".venv\Scripts\python" -m pytest -q || (echo Tests failed, build aborted. & exit /b 1)
".venv\Scripts\python" -m PyInstaller --noconfirm --clean FloatingVocabulary.spec || exit /b 1
echo.
echo Built: dist\FloatingVocabulary\FloatingVocabulary.exe
