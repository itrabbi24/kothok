; Kothok installer (Inno Setup 6). Built by build-portable.ps1 -> dist\Kothok-Setup.exe
; Per-user install (no admin) into %LOCALAPPDATA%\Programs\Kothok - the folder stays writable,
; so the built-in auto updater keeps working exactly like in the portable version.
#ifndef MyVersion
  #define MyVersion "0.0.0"
#endif

[Setup]
AppId={{6F3C2B8E-4E1A-4D7B-9C55-2B7A1F0D6E41}
AppName=Kothok
AppVerName=Kothok {#MyVersion}
AppVersion={#MyVersion}
VersionInfoVersion={#MyVersion}
AppPublisher=rotexit.com
AppPublisherURL=https://rotexit.com
AppSupportURL=https://github.com/itrabbi24/kothok
AppUpdatesURL=https://github.com/itrabbi24/kothok/releases
DefaultDirName={localappdata}\Programs\Kothok
DefaultGroupName=Kothok
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Kothok-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\Kothok.exe
UninstallDisplayName=Kothok
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\Kothok_SingleInstance
CloseApplications=yes
LicenseFile=LICENSE

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start Kothok with Windows"; GroupDescription: "Startup:"

[Files]
Source: "dist\Kothok\*"; DestDir: "{app}"; Excludes: "config.json,app.log,history.json,typing_learned.json,_update"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Kothok"; Filename: "{app}\Kothok.exe"
Name: "{autodesktop}\Kothok"; Filename: "{app}\Kothok.exe"; Tasks: desktopicon

[Registry]
; same value the app's own "Start with Windows" switch writes
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Kothok"; \
    ValueData: """{app}\Kothok.exe"" --tray"; Tasks: autostart
; (uninstall removes the startup entry only if it points at this install - see [Code];
;  was: ValueType: none; Flags: uninsdeletevalue dontcreatekey, which also removed a portable copy's entry)

[Run]
Filename: "{app}\Kothok.exe"; Description: "Start Kothok now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_update"
Type: files; Name: "{app}\app.log"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Cmd: String;
begin
  if CurUninstallStep = usPostUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Kothok', Cmd) then
      if Pos(Lowercase(ExpandConstant('{app}')), Lowercase(Cmd)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Kothok');
end;
