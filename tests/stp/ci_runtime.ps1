# Appele par ci_upgrade.ps1 (machine jetable, logiciel installe) : compte standard, absence de capteur,
# arret et relance du service, aucun chemin personnel. Le code de sortie est le nombre d'echecs.
$ErrorActionPreference = 'Stop'
$app = "$env:ProgramFiles\STP Dashboard"
$failed = 0
function Test-Step($name, $ok, $detail = '') {
    if ($ok) { Write-Host "OK     $name $detail" } else { Write-Host "ECHEC  $name $detail"; $script:failed++ }
}
Get-Process STPDashboard -ErrorAction SilentlyContinue | Stop-Process -Force

$user = 'stpstandard'
$password = ConvertTo-SecureString ("Aa1!" + [guid]::NewGuid().ToString('N').Substring(0, 16)) -AsPlainText -Force
New-LocalUser $user -Password $password | Out-Null
Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $user
$credential = New-Object pscredential("$env:COMPUTERNAME\$user", $password)
$profileData = "C:\Users\$user\AppData\Local\STP Dashboard"
function Start-AsUser($arguments) {
    Start-Process "$app\STPDashboard.exe" -ArgumentList $arguments -Credential $credential -LoadUserProfile -UseNewEnvironment -WorkingDirectory $app -PassThru
}
function Read-Sensors {
    Remove-Item "$profileData\sensors.txt" -ErrorAction SilentlyContinue
    $p = Start-AsUser '--check-sensors'
    $p.WaitForExit(120000) | Out-Null
    $values = @{}
    Get-Content "$profileData\sensors.txt" | ForEach-Object { $k, $v = $_ -split '=', 2; $values[$k] = $v }
    return $values
}

try {
    $s = Read-Sensors
    Test-Step 'compte standard : le programme se lance sans droits administrateur' ($s.admin -eq '0') "(releve : $($s.status), temperature $($s.temperature))"
    Test-Step 'compte standard : la memoire partagee du service est lisible' ($s.status -notin 'service', 'erreur', 'perime') "($($s.status) $($s.error))"
    Test-Step 'capteur absent (machine virtuelle) ou lu : jamais d''erreur' (($s.status -eq 'ok') -or ($s.temperature -eq 'nan'))

    Stop-Service LibreHardwareService -Force; Start-Sleep 3
    $s = Read-Sensors
    Test-Step 'service arrete : -- sans plantage' ($s.status -eq 'service' -and $s.temperature -eq 'nan') "($($s.status))"
    $engine = Start-AsUser '--engine'
    Start-Sleep 45
    Test-Step 'compte standard, sans ecran ni capteur : l''affichage reste en marche' (-not $engine.HasExited)
    $log = Get-Content "$profileData\log.log" -Raw -ErrorAction SilentlyContinue
    Test-Step 'aucune erreur fatale au journal' ($log -and $log -notmatch 'Fatal error|Traceback')
    Get-Process STPDashboard -ErrorAction SilentlyContinue | Stop-Process -Force

    Start-Service LibreHardwareService; Start-Sleep 8
    $s = Read-Sensors
    Test-Step 'service relance : la lecture reprend' ($s.status -notin 'service', 'erreur', 'perime') "($($s.status))"
    Test-Step 'service en demarrage automatique (apres redemarrage)' ((Get-Service LibreHardwareService).StartType -eq 'Automatic')

    $hits = Get-ChildItem $app -Recurse -File -Include *.yaml, *.txt, *.py, *.json | Select-String -SimpleMatch 'C:\Users\', 'D:\- ' -List |
        Where-Object { $_.Path -notmatch '\\(licenses|Source)\\' }
    Test-Step 'aucun chemin personnel dans le programme installe' (-not $hits) "$(($hits | Select-Object -First 3).Path -join ' ; ')"
} catch {
    Test-Step 'essais en compte standard' $false $_.Exception.Message
}
exit $failed
