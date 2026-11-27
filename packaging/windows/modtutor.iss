; Inno Setup recipe for the Mod Tutor Windows installer.
; Built by the release workflow:  ISCC /DAppVersion=1.0.0 packaging\windows\modtutor.iss
; Expects PyInstaller's dist\ModTutor folder. Installs for the current user (no admin
; prompt) unless the user picks "all users".

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{F9A169D5-1067-462A-A1C7-56F81E6EDD92}
AppName=Mod Tutor
AppVersion={#AppVersion}
AppVerName=Mod Tutor {#AppVersion}
AppPublisher=Nerdy Pappy
AppPublisherURL=https://modtutor.net
AppSupportURL=https://modtutor.net
DefaultDirName={autopf}\Mod Tutor
DefaultGroupName=Mod Tutor
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist
OutputBaseFilename=ModTutor-Setup-{#AppVersion}
SetupIconFile=modtutor.ico
UninstallDisplayIcon={app}\ModTutor.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Put a Mod Tutor icon on the desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\ModTutor\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\..\NOTICE"; DestDir: "{app}"; DestName: "NOTICE.txt"
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"

[Icons]
Name: "{group}\Mod Tutor"; Filename: "{app}\ModTutor.exe"
Name: "{autodesktop}\Mod Tutor"; Filename: "{app}\ModTutor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ModTutor.exe"; Description: "Start Mod Tutor now"; Flags: nowait postinstall skipifsilent

; Your projects, sticker shelf and settings live in your own folders and are kept
; when Mod Tutor is uninstalled or updated.
