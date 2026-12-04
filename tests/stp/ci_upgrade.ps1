# Essai reel sur une machine jetable (GitHub Actions ou Windows Sandbox), en administrateur :
# ancienne version -> reglages -> nouvelle version par-dessus -> desinstallation.
# NE PAS lancer sur un PC ou STP Dashboard est utilise.
param([Parameter(Mandatory)][string]$Old, [Parameter(Mandatory)][string]$New)
$ErrorActionPreference = 'Stop'
$logs = Join-Path (Get-Location) 'ci-logs'; New-Item -ItemType Directory -Force $logs | Out-Null
$app = "$env:ProgramFiles\STP Dashboard"
$data = "$env:LOCALAPPDATA\STP Dashboard"
$key = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{B6E2C1A4-5D0F-4B7E-9A31-7C2F58D4E9A1}_is1'
$script:failed = 0
function Test-Step($name, $ok, $detail = '') {
    if ($ok) { Write-Host "OK     $name $detail" } else { Write-Host "ECHEC  $name $detail"; $script:failed++ }
}
function Install($exe, $log) {
    $p = Start-Process $exe -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=autostart /LOG=`"$logs\$log`"" -PassThru
    if (-not $p.WaitForExit(600000)) { $p.Kill(); return -1 }
    return $p.ExitCode
}
function Task-Exists($name) { schtasks /query /tn $name 2>$null | Out-Null; return $LASTEXITCODE -eq 0 }

$code = Install $Old 'ancienne.log'
Test-Step 'ancienne version installee' ($code -in 0, 3010) "(code $code)"
$before = (Get-ItemProperty $key).DisplayVersion
New-Item -ItemType Directory -Force $data | Out-Null
# reglages valides (des reglages abimes seraient remis par defaut) avec un temoin
$config = "# reglage-temoin`r`n" + ([IO.File]::ReadAllText("$PWD\packaging\config.default.yaml") -replace 'THEME: \S+', 'THEME: STPD_3')
[IO.File]::WriteAllText("$data\config.yaml", $config)
Set-Content "$data\temoin.txt" 'garde-moi'
Set-Content "$app\_internal\residu.txt" 'ancien'

$code = Install $New 'nouvelle.log'
Start-Sleep 10
Test-Step 'nouvelle version installee par-dessus' ($code -in 0, 3010) "(code $code)"
$after = (Get-ItemProperty $key).DisplayVersion
Test-Step 'version remplacee' ($before -ne $after) "($before -> $after)"
Test-Step 'reglages conserves' ((Test-Path "$data\config.yaml") -and [IO.File]::ReadAllText("$data\config.yaml") -eq $config)
Test-Step 'autres fichiers utilisateur conserves' (Test-Path "$data\temoin.txt")
Test-Step 'copie de secours effacee' (-not (Test-Path "$data.sauvegarde"))
Test-Step 'ancienne version desinstallee proprement' (-not (Test-Path "$app\_internal\residu.txt"))
Test-Step 'tache de lancement presente' (Task-Exists 'STP Dashboard')
Test-Step 'ancienne tache capteurs supprimee' (-not (Task-Exists 'STP Dashboard Capteurs'))
$service = Get-Service LibreHardwareService -ErrorAction SilentlyContinue
Test-Step 'service des capteurs en marche' ($service.Status -eq 'Running') "($($service.Status))"

$code = Install $New 'reinstallation.log'
Start-Sleep 5
Test-Step 'reinstallation de la meme version' ($code -in 0, 3010 -and (Test-Path "$data\temoin.txt")) "(code $code)"
Test-Step 'service toujours en marche' ((Get-Service LibreHardwareService).Status -eq 'Running')

# mise a jour demandee depuis le logiciel : memes options que le bouton « Installer »
Get-Process STPDashboard -ErrorAction SilentlyContinue | Stop-Process -Force
$arguments = (python -c "import sys; sys.path.insert(0, '.'); from library import stp_update as u; print(u.INSTALL_ARGUMENTS)")
$p = Start-Process $New -ArgumentList "$arguments /LOG=`"$logs\mise-a-jour.log`"" -PassThru
$done = $p.WaitForExit(600000)
Start-Sleep 20
Test-Step 'mise a jour silencieuse' ($done -and $p.ExitCode -in 0, 3010) "(code $($p.ExitCode))"
Test-Step 'logiciel relance apres la mise a jour' ([bool](Get-Process STPDashboard -ErrorAction SilentlyContinue))
Test-Step 'lancement avec Windows conserve' ([bool]((schtasks /query /tn 'STP Dashboard' /xml) -match 'LogonTrigger'))
Test-Step 'reglages conserves apres la mise a jour' (Test-Path "$data\temoin.txt")
$p = Start-Process "$app\STPDashboard.exe" -ArgumentList '--check-update' -PassThru
$p.WaitForExit(60000) | Out-Null
Test-Step 'le programme installe interroge GitHub Releases' ($p.ExitCode -eq 0) "($(Get-Content "$data\update.txt" -ErrorAction SilentlyContinue))"

if (Test-Path tests\stp\ci_runtime.ps1) { & tests\stp\ci_runtime.ps1; $script:failed += $LASTEXITCODE }

$uninstaller = (Get-ItemProperty $key).UninstallString.Trim('"')
Test-Step 'desinstalleur present apres les remplacements' (Test-Path $uninstaller) "($(Split-Path $uninstaller -Leaf) ; $((Get-ChildItem $app -Filter unins*).Name -join ' '))"
$p = Start-Process $uninstaller -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -PassThru
$p.WaitForExit(300000) | Out-Null; Start-Sleep 15
Test-Step 'desinstallation complete' (-not (Test-Path $key) -and -not (Test-Path "$app\STPDashboard.exe"))
Test-Step 'service retire' (-not (Get-Service LibreHardwareService -ErrorAction SilentlyContinue))
Copy-Item "$app\service-install.log" $logs -ErrorAction SilentlyContinue
Write-Host "$script:failed echec(s)"
exit $script:failed
