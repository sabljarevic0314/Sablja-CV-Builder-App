; Inno Setup script for Sablja CV Builder. Build with build.ps1 (or: ISCC.exe /DAppVersion=1.0.0 installer\setup.iss).
#define AppName "Sablja CV Builder"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppExe "SabljaCVBuilder.exe"

[Setup]
AppId={{B3D84F1E-6C2A-4A57-9E0D-2F7A41C95B63}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Sablja
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SabljaCVBuilder-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\build\app\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; after an update the app starts itself again (see cvbuilder\updater.py)
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: Relaunch

; Your CVs live in %LOCALAPPDATA%\Sablja CV Builder and are kept on uninstall.

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;
