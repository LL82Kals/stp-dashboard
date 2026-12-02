; Installeur STP Dashboard (Inno Setup 6). Construit par packaging/build_release.py
#ifndef AppVersion
  #define AppVersion "1.0.0-beta.2"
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
; emplacement impose : le releve des capteurs (compte systeme) ne doit venir que d'un dossier protege
DisableDirPage=yes
UsePreviousAppDir=no
CloseApplications=no
VersionInfoVersion=1.0.0.2
VersionInfoDescription={#AppName}
DisableWelcomePage=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; Flags: unchecked
Name: "autostart"; Description: "Démarrer {#AppName} avec Windows"

[Files]
Source: "..\build\pyi\dist\STPDashboard\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\build\Source\*"; DestDir: "{app}\Source"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#Exe}"; WorkingDir: "{app}"
Name: "{autoprograms}\{#AppName} - Licence et composants tiers"; Filename: "{app}\THIRD-PARTY.txt"
Name: "{autoprograms}\{#AppName} - Code source"; Filename: "{app}\Source"
Name: "{autoprograms}\{#AppName} - Diagnostic capteurs"; Filename: "{app}\data"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#Exe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Dirs]
Name: "{app}\data"

[Run]
; ancienne installation « pour moi seul » : retire son lancement au demarrage
Filename: "{sys}\reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v ""{#AppName}"" /f"; Flags: runhidden runasoriginaluser
Filename: "{app}\{#Exe}"; Description: "Lancer {#AppName}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\{#Exe}"; Parameters: "--stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopEngine"
Filename: "{app}\{#Exe}"; Parameters: "--unregister-task"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveTask"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\STP Dashboard"

[Code]
const
  DriverVersion = '2.0.1.0';

var
  RebootNeeded: Boolean;

function PawnIOInstalled: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\PawnIO');
end;

function PawnIOOutdated: Boolean;
var
  Text: String;
  Found, Wanted: Int64;
begin
  Result := RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO', 'DisplayVersion', Text)
    and StrToVersion(Text, Found) and StrToVersion(DriverVersion, Wanted) and (ComparePackedVersion(Found, Wanted) < 0);
end;

procedure RunDriverSetup(Parameters: String);
var
  Code: Integer;
begin
  if not Exec(ExpandConstant('{app}\_internal\external\PawnIO\PawnIO_setup.exe'), Parameters, '', SW_HIDE,
              ewWaitUntilTerminated, Code) then
    Log('PawnIO : lancement impossible, ' + SysErrorMessage(Code))
  else begin
    Log('PawnIO ' + Parameters + ' : code ' + IntToStr(Code));
    if Code = 3010 then
      RebootNeeded := True;
  end;
end;

{ pilote de lecture des capteurs : installe ou mis a jour sans question }
procedure SetupDriver;
begin
  if PawnIOInstalled and not PawnIOOutdated then
    exit;
  WizardForm.StatusLabel.Caption := 'Installation du lecteur de capteurs…';
  if PawnIOInstalled then
    RunDriverSetup('-uninstall -silent');
  RunDriverSetup('-install -silent');
  if not PawnIOInstalled and not RebootNeeded then
    SuppressibleMsgBox('Le lecteur de capteurs n''a pas pu être installé (antivirus ou protection de Windows).' + #13#10 +
      'La température du processeur affichera « N/D » ; tout le reste fonctionne.', mbInformation, MB_OK, IDOK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Parameters: String;
begin
  if CurStep <> ssPostInstall then
    exit;
  SetupDriver;
  Parameters := '--register-task';
  if WizardIsTaskSelected('autostart') then
    Parameters := Parameters + ' --logon';
  WizardForm.StatusLabel.Caption := 'Création des tâches planifiées…';
  if not Exec(ExpandConstant('{app}\{#Exe}'), Parameters, '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
    SuppressibleMsgBox('Une tâche planifiée n''a pas pu être créée : la température du processeur ou le démarrage ' +
      'automatique peuvent manquer.', mbError, MB_OK, IDOK);
end;

function NeedRestart: Boolean;
begin
  Result := RebootNeeded;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { mise à jour : arrêter l'ancienne version avant de remplacer ses fichiers }
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/end /tn "{#AppName} Capteurs"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if FileExists(ExpandConstant('{app}\{#Exe}')) then
    Exec(ExpandConstant('{app}\{#Exe}'), '--stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
