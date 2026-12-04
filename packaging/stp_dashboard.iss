; Installeur STP Dashboard (Inno Setup 6). Construit par packaging/build_release.py
#ifndef AppVersion
  #define AppVersion "1.0.0-beta.3"
#endif
#ifdef TestBuild
  #define AppName "STP Dashboard TEST"
#else
  #define AppName "STP Dashboard"
#endif
#ifdef TestBuild
  #define AppGuid "B6E2C1A4-5D0F-4B7E-9A31-7C2F58D4E9FF"
#else
  #define AppGuid "B6E2C1A4-5D0F-4B7E-9A31-7C2F58D4E9A1"
#endif
#define Exe "STPDashboard.exe"
#ifndef OutSuffix
  #define OutSuffix ""
#endif

[Setup]
AppId={{{#AppGuid}}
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
InfoBeforeFile=..\PRIVACY.txt
InfoAfterFile=..\README-STP.txt
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
PrivilegesRequired=admin
; emplacement impose : dossier protege, modifiable seulement par un administrateur
DisableDirPage=yes
UsePreviousAppDir=no
CloseApplications=no
VersionInfoVersion=1.0.0.3
VersionInfoDescription={#AppName}
VersionInfoProductName=STP Dashboard
VersionInfoProductTextVersion={#AppVersion}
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
Name: "{autoprograms}\{#AppName} - Diagnostic capteurs"; Filename: "{localappdata}\STP Dashboard"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#Exe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
; ancienne installation « pour moi seul » : retire son lancement au demarrage
Filename: "{sys}\reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v ""{#AppName}"" /f"; Flags: runhidden runasoriginaluser
Filename: "{app}\{#Exe}"; Description: "Lancer {#AppName}"; Flags: nowait postinstall skipifsilent runasoriginaluser
; mise à jour demandée depuis le logiciel : il se relance seul
Filename: "{app}\{#Exe}"; Flags: nowait runasoriginaluser; Check: IsUpdate

[UninstallRun]
Filename: "{app}\{#Exe}"; Parameters: "--stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopEngine"
Filename: "{app}\{#Exe}"; Parameters: "--unregister-task"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveTask"

[Registry]
Root: HKLM; Subkey: "SOFTWARE\{#AppName}"; Flags: uninsdeletekey

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\STP Dashboard"

[Code]
const
  DriverVersion = '2.0.1.0';

var
  RebootNeeded: Boolean;

function IsUpdate: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then
      Result := True;
end;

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
      'La température du processeur affichera « -- » ; tout le reste fonctionne.', mbInformation, MB_OK, IDOK);
end;

function ServiceInstalled: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\LibreHardwareService');
end;

{ le service n'est retiré à la désinstallation que si c'est nous qui l'avons installé }
function ServiceIsOurs: Boolean;
var
  Value: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM, 'SOFTWARE\{#AppName}', 'SensorService', Value) and (Value = 1);
end;

procedure Hidden(FileName, Parameters: String);
var
  Code: Integer;
begin
  if Exec(FileName, Parameters, '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Log(FileName + ' ' + Parameters + ' : code ' + IntToStr(Code))
  else
    Log(FileName + ' : lancement impossible, ' + SysErrorMessage(Code));
end;

{ service qui lit les capteurs et les met à disposition sans droits administrateur }
procedure SetupSensorService;
var
  Existed: Boolean;
begin
  Existed := ServiceInstalled;
  if not Existed or ServiceIsOurs then begin
    WizardForm.StatusLabel.Caption := 'Installation du service des capteurs…';
    Hidden(ExpandConstant('{sys}\msiexec.exe'), ExpandConstant('/i "{app}\_internal\external\LibreHardwareService\LibreHardwareService.msi" /qn /norestart /log "{app}\service-install.log"'));
    if ServiceInstalled then
      RegWriteDWordValue(HKLM, 'SOFTWARE\{#AppName}', 'SensorService', 1);
  end;
  if ServiceInstalled then begin
    Hidden(ExpandConstant('{sys}\sc.exe'), 'config LibreHardwareService start= auto');
    Hidden(ExpandConstant('{sys}\sc.exe'), 'failure LibreHardwareService reset= 86400 actions= restart/5000/restart/30000/restart/60000');
    { redémarrage : le service doit voir le pilote qui vient d'être installé }
    Hidden(ExpandConstant('{sys}\net.exe'), 'stop LibreHardwareService');
    Hidden(ExpandConstant('{sys}\net.exe'), 'start LibreHardwareService');
  end else
    SuppressibleMsgBox('Le service des capteurs n''a pas pu être installé.' + #13#10 +
      'La température du processeur affichera « -- » ; tout le reste fonctionne.', mbInformation, MB_OK, IDOK);
end;

{ décidé au moment de la désinstallation : un « Check » de [UninstallRun] serait évalué pendant l'installation }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usUninstall) and ServiceIsOurs then
    Hidden(ExpandConstant('{sys}\msiexec.exe'), ExpandConstant('/x "{app}\_internal\external\LibreHardwareService\LibreHardwareService.msi" /qn /norestart'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Parameters: String;
begin
  if CurStep <> ssPostInstall then
    exit;
  SetupDriver;
  SetupSensorService;
  Parameters := '--register-task';
  if WizardIsTaskSelected('autostart') then
    Parameters := Parameters + ' --logon';
  WizardForm.StatusLabel.Caption := 'Création de la tâche planifiée…';
  if not Exec(ExpandConstant('{app}\{#Exe}'), Parameters, '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
    SuppressibleMsgBox('La tâche planifiée n''a pas pu être créée : le démarrage automatique peut manquer.', mbError, MB_OK, IDOK);
end;

function NeedRestart: Boolean;
begin
  Result := RebootNeeded;
end;

const
  OldKey = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#AppGuid}' + '}_is1';
  Settings = '"%LOCALAPPDATA%\{#AppName}"';
  Saved = '"%LOCALAPPDATA%\{#AppName}.sauvegarde"';
  SettingsDir = '"%LOCALAPPDATA%\{#AppName}\"';
  SavedDir = '"%LOCALAPPDATA%\{#AppName}.sauvegarde\"';

{ commande dans le compte demandé : celui de l'installeur (administrateur) ou celui de l'utilisateur }
function Command(Line: String; AsUser: Boolean): Boolean;
var
  Code: Integer;
begin
  if AsUser then
    Result := ExecAsOriginalUser(ExpandConstant('{cmd}'), '/c ' + Line, '', SW_HIDE, ewWaitUntilTerminated, Code)
  else
    Result := Exec(ExpandConstant('{cmd}'), '/c ' + Line, '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := Result and (Code = 0);
  Log(Line + ' : code ' + IntToStr(Code));
end;

function SaveSettings(AsUser: Boolean): Boolean;
begin
  Result := Command('if exist ' + SettingsDir + ' xcopy ' + Settings + ' ' + SavedDir + ' /e /i /h /y /q', AsUser);
end;

{ la copie de secours n'est effacée que si la remise en place a réussi }
procedure RestoreSettings(AsUser: Boolean);
begin
  Command('if exist ' + SavedDir + ' xcopy ' + Saved + ' ' + SettingsDir + ' /e /i /h /y /q && rmdir /s /q ' + Saved, AsUser);
end;

{ désinstalle une version précédente sans question ; False si elle est toujours là }
function RemoveOld(Root: Integer; AsUser: Boolean): Boolean;
var
  Uninstaller: String;
  Code, Tries: Integer;
  Started: Boolean;
begin
  Result := True;
  if not RegQueryStringValue(Root, OldKey, 'UninstallString', Uninstaller) then
    exit;
  Uninstaller := RemoveQuotes(Uninstaller);
  if not FileExists(Uninstaller) then
    exit;
  if AsUser then
    Started := ExecAsOriginalUser(Uninstaller, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code)
  else
    Started := Exec(Uninstaller, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Log('ancienne version ' + Uninstaller + ' : code ' + IntToStr(Code));
  Tries := 0;
  { le désinstalleur s'efface lui-même après coup : attendre sa disparition, sinon il pourrait effacer le nouveau }
  while Started and (RegKeyExists(Root, OldKey) or FileExists(Uninstaller)) and (Tries < 240) do begin
    Sleep(500);
    Tries := Tries + 1;
  end;
  if Started then
    Sleep(2000);
  Result := Started and not RegKeyExists(Root, OldKey);
end;

{ mise à jour : arrêter, mettre les réglages à l'abri, désinstaller l'ancienne version, remettre les réglages }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Removed: Boolean;
begin
  Result := '';
  if not RegKeyExists(HKLM, OldKey) and not RegKeyExists(HKCU, OldKey) then
    exit;
  WizardForm.PreparingLabel.Caption := 'Remplacement de l''ancienne version…';
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/end /tn "{#AppName} Capteurs"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if FileExists(ExpandConstant('{app}\{#Exe}')) then
    Exec(ExpandConstant('{app}\{#Exe}'), '--stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if not SaveSettings(False) or not SaveSettings(True) then begin
    Result := 'Vos réglages n''ont pas pu être mis à l''abri. Rien n''a été désinstallé. Fermez STP Dashboard puis relancez l''installation.';
    exit;
  end;
  Removed := RemoveOld(HKLM, False);
  Removed := RemoveOld(HKCU, True) and Removed;
  RestoreSettings(False);
  RestoreSettings(True);
  if not Removed then
    Result := 'L''ancienne version n''a pas pu être désinstallée. Désinstallez-la depuis « Applications installées », puis relancez cette installation.';
end;
