; Inno Setup script: dist\FloatingVocabulary\ -> dist\FloatingVocabulary-Setup.exe
; Built by build.bat (which passes /DAppVersion=...). Inno Setup: https://jrsoftware.org/isinfo.php
;
; No Python check is needed: the app folder already contains its own Python runtime (PyInstaller).
; Installs per user (no admin prompt) into %LOCALAPPDATA%\Programs\Floating Vocabulary.
; The user's words and progress live in %APPDATA%\FloatingVocabulary and survive upgrades and uninstall.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "Floating Vocabulary"
#define AppExe "FloatingVocabulary.exe"

[Setup]
; Never change AppId: it is how upgrades find the existing installation.
AppId={{8FBAB99A-856E-4064-9832-9E0133BE7668}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=FloatingVocabulary-Setup
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "startup"; Description: "Start {#AppName} when Windows starts"; GroupDescription: "Options:"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "dist\FloatingVocabulary\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Upgrades replace the whole program folder, so files dropped from a newer build don't linger.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName} now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\{#AppExe}"; Parameters: "--quit"; Flags: runhidden waituntilterminated; RunOnceId: "QuitApp"

[Code]
{ Ask a running copy to exit cleanly before its files are replaced (the app's own --quit). }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  if FileExists(ExpandConstant('{app}\{#AppExe}')) then
  begin
    Exec(ExpandConstant('{app}\{#AppExe}'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Sleep(1500);  { give the running copy time to save and close }
  end;
  Result := '';
end;
