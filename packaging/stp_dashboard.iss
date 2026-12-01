; Installeur STP Dashboard (Inno Setup 6). Construit par packaging/build_release.py
#ifndef AppVersion
  #define AppVersion "1.0.0-beta.1"
#endif
#ifdef TestBuild
  #define AppName "STP Dashboard TEST"
#else
  #define AppName "STP Dashboard"
#endif
#define Exe "STPDashboard.exe"
#ifndef OutSuffix
  #define OutSuffix ""
#endif

[Setup]
#ifdef TestBuild
AppId={{B6E2C1A4-5D0F-4B7E-9A31-7C2F58D4E9FF}
#else
AppId={{B6E2C1A4-5D0F-4B7E-9A31-7C2F58D4E9A1}
#endif
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=STP Dashboard
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputBaseFilename=STP-Dashboard-{#AppVersion}-Setup{#OutSuffix}
SetupIconFile=..\res\icons\stp-dashboard\choix\8 Maximum.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#AppName}
LicenseFile=..\LICENSE
InfoAfterFile=..\README-STP.txt
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=no
VersionInfoVersion=1.0.0.1
VersionInfoDescription={#AppName}
DisableWelcomePage=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; Flags: unchecked
Name: "autostart"; Description: "Démarrer {#AppName} avec Windows"
Name: "pawnio"; Description: "Installer le pilote PawnIO (nécessaire à la température du processeur)"; Check: IsAdminInstallMode and not PawnIOInstalled

[Files]
Source: "..\build\pyi\dist\STPDashboard\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\build\Source\*"; DestDir: "{app}\Source"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#Exe}"; WorkingDir: "{app}"
Name: "{autoprograms}\{#AppName} - Licence et composants tiers"; Filename: "{app}\THIRD-PARTY.txt"
Name: "{autoprograms}\{#AppName} - Code source"; Filename: "{app}\Source"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#Exe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
; sans droits administrateur : démarrage par la clé Run de l'utilisateur (avec droits : tâche planifiée)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#Exe}"" --engine"; Flags: uninsdeletevalue; Tasks: autostart; Check: not IsAdminInstallMode

[Run]
Filename: "{app}\{#Exe}"; Parameters: "--register-task --logon"; Flags: runhidden waituntilterminated; Tasks: autostart; Check: IsAdminInstallMode; StatusMsg: "Création de la tâche de démarrage…"
Filename: "{app}\{#Exe}"; Parameters: "--register-task"; Flags: runhidden waituntilterminated; Tasks: not autostart; Check: IsAdminInstallMode
Filename: "{app}\external\PawnIO\PawnIO_setup.exe"; Tasks: pawnio; Flags: waituntilterminated; StatusMsg: "Installation du pilote PawnIO…"
Filename: "{app}\{#Exe}"; Description: "Lancer {#AppName}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\{#Exe}"; Parameters: "--stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopEngine"
Filename: "{app}\{#Exe}"; Parameters: "--unregister-task"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveTask"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\STP Dashboard"

[Code]
function PawnIOInstalled: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\PawnIO');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { mise à jour : arrêter l'ancienne version avant de remplacer ses fichiers }
  if FileExists(ExpandConstant('{app}\{#Exe}')) then
    Exec(ExpandConstant('{app}\{#Exe}'), '--stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
