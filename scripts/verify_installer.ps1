$ErrorActionPreference = 'Stop'
$setup = (Resolve-Path "artifacts/PlantillaProStudio-v1.1.0-beta.1-Setup-x64.exe").Path
$target = Join-Path $env:RUNNER_TEMP "PlantillaPro-Installer-Smoke"
$installLog = Join-Path (Resolve-Path artifacts).Path "installer-install.log"
$uninstallLog = Join-Path (Resolve-Path artifacts).Path "installer-uninstall.log"
if (Test-Path $target) { throw "Smoke install directory already exists" }

function Invoke-Checked([string]$exe, [string[]]$arguments, [int]$timeout = 180) {
    $p = Start-Process -FilePath $exe -ArgumentList $arguments -PassThru
    if (-not $p.WaitForExit($timeout * 1000)) {
        Stop-Process -Id $p.Id -Force
        throw "Process timed out: $exe"
    }
    if ($p.ExitCode -ne 0) { throw "Process failed: $exe ($($p.ExitCode))" }
}

Invoke-Checked $setup @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/DIR=`"$target`"","/LOG=`"$installLog`"")
$exe = Join-Path $target "PlantillaProStudio.exe"
if (-not (Test-Path $exe)) { throw "Installed executable missing" }
if (-not (Test-Path (Join-Path $target "_internal/app/qml/PolishedMain.qml"))) { throw "Installed modern UI missing" }
if (Test-Path (Join-Path $target "trazalio")) { throw "Experimental runtime included" }
Invoke-Checked $exe @('--installer-smoke-test') 60
$project = Join-Path $target "user-project.json"
Set-Content $project '{"test":"preserve unknown files"}'
$uninstaller = Join-Path $target "unins000.exe"
Invoke-Checked $uninstaller @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/LOG=`"$uninstallLog`"")
if (Test-Path $exe) { throw "Uninstall did not remove application" }
if (-not (Test-Path $project)) { throw "Uninstall removed user project" }
"Install, modern QML startup, uninstall, user file preservation: PASS" | Set-Content artifacts/installer-verification.txt
