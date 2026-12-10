@echo off
rem Builds a release you can share: tests, the starter word list, the app, a zip and an installer.
rem   Word list source: %TOEIC_OUTPUT% (default D:\Document\TOEIC\_output).
rem   Output: dist\FloatingVocabulary\, dist\FloatingVocabulary-windows.zip
rem           and dist\FloatingVocabulary-Setup.exe (needs Inno Setup: winget install JRSoftware.InnoSetup)
setlocal
cd /d "%~dp0"
if not defined TOEIC_OUTPUT set "TOEIC_OUTPUT=D:\Document\TOEIC\_output"
set "STARTER=build\release\vocabulary.db"

".venv\Scripts\python" -m pytest -q || (echo Tests failed, build aborted. & exit /b 1)

rem Fresh word list: words, topics and study groups only - no history, no learned marks.
if exist "%TOEIC_OUTPUT%\" (
    if not exist build\release mkdir build\release
    if exist "%STARTER%" del "%STARTER%"
    ".venv\Scripts\python" tools\import_toeic.py "%TOEIC_OUTPUT%" "%STARTER%" || (echo Word list build failed, build aborted. & exit /b 1)
) else if exist "%STARTER%" (
    echo %TOEIC_OUTPUT% not found: reusing the existing %STARTER%.
) else (
    echo %TOEIC_OUTPUT% not found and no %STARTER%: cannot build a release without words.
    exit /b 1
)

".venv\Scripts\python" -m PyInstaller --noconfirm --clean FloatingVocabulary.spec || exit /b 1
powershell -NoProfile -Command "Compress-Archive -Path dist\FloatingVocabulary -DestinationPath dist\FloatingVocabulary-windows.zip -Force" || exit /b 1

rem Installer (optional): Inno Setup's compiler, wherever winget or the setup put it.
set "ISCC="
for %%P in ("%LOCALAPPDATA%\Programs\Inno Setup 6" "%ProgramFiles(x86)%\Inno Setup 6" "%ProgramFiles%\Inno Setup 6") do (
    if not defined ISCC if exist "%%~P\ISCC.exe" set "ISCC=%%~P\ISCC.exe"
)
rem (computed outside the block below: cmd expands %VAR% in a block before the block runs)
for /f %%V in ('powershell -NoProfile -Command "Get-Date -Format yyyy.M.d.HHmm"') do set "APP_VERSION=%%V"
if defined ISCC (
    "%ISCC%" /Q /DAppVersion=%APP_VERSION% installer.iss || (echo Installer build failed. & exit /b 1)
) else (
    echo Inno Setup not found - skipped the installer. Install it with: winget install JRSoftware.InnoSetup
)

echo.
echo Built: dist\FloatingVocabulary\FloatingVocabulary.exe
echo Share: dist\FloatingVocabulary-windows.zip
if defined ISCC echo Share: dist\FloatingVocabulary-Setup.exe
