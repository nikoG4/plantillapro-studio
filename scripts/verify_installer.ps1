$ErrorActionPreference = 'Stop'
$setup = (Resolve-Path "artifacts/PlantillaProStudio-v1.1.0-beta.2-Setup-x64.exe").Path
$target = Join-Path $env:RUNNER_TEMP "PlantillaPro-Installer-Smoke"
$installLog = Join-Path (Resolve-Path artifacts).Path "installer-install.log"
$uninstallLog = Join-Path (Resolve-Path artifacts).Path "installer-uninstall.log"
if (Test-Path $target) { throw "Smoke install directory already exists" }

function Invoke-Checked([string]$exe, [string[]]$arguments, [int]$timeout = 600) {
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
$engine = Join-Path $target "trazalio/engine/llama-server.exe"
$model = Join-Path $target "trazalio/models/qwen2.5-0.5b-instruct-q4_k_m.gguf"
if (-not (Test-Path $engine) -or -not (Test-Path $model)) { throw "Bundled AI runtime missing" }
if ((Get-FileHash $model -Algorithm SHA256).Hash.ToLower() -ne '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db') { throw "Installed model hash mismatch" }
# Compare every installed runtime binary with the SHA-256 of the verified build input.
$packagedEngine = (Resolve-Path 'dist/PlantillaProStudio/trazalio/engine').Path
foreach ($file in (Get-ChildItem $packagedEngine -File | Where-Object { $_.Extension -in '.dll','.exe' })) {
    $installed = Join-Path (Split-Path $engine) $file.Name
    if (-not (Test-Path $installed)) { throw "Installed engine binary missing: $($file.Name)" }
    if ((Get-FileHash $file.FullName -Algorithm SHA256).Hash -ne (Get-FileHash $installed -Algorithm SHA256).Hash) {
        throw "Installed engine binary hash mismatch: $($file.Name)"
    }
}
foreach ($license in @('trazalio/engine/LICENSE-llama.cpp.txt','trazalio/models/LICENSE-Apache-2.0.txt','trazalio/models/MODEL-CARD.md')) {
    if (-not (Test-Path (Join-Path $target $license))) { throw "Missing upstream notice: $license" }
}
$proof = Join-Path $target "assistant-verification.txt"
try {
    Invoke-Checked $exe @('--assistant-smoke-test') 360
} finally {
    $diagnostic = Join-Path $target "assistant-inference-diagnostics.json"
    if (Test-Path $diagnostic) {
        Copy-Item $diagnostic artifacts/assistant-installed-inference.json -Force
        Get-Content $diagnostic | Write-Host
        Remove-Item $diagnostic
    }
    if (Test-Path $proof) {
        Copy-Item $proof artifacts/assistant-verification.txt -Force
        Get-Content $proof | Write-Host
    }
}
if (-not (Test-Path $proof)) { throw "Missing real assistant proof" }
Copy-Item $proof artifacts/assistant-verification.txt
Remove-Item $proof
Invoke-Checked $exe @('--installer-smoke-test') 60
$project = Join-Path $target "user-project.json"
Set-Content $project '{"test":"preserve unknown files"}'
$uninstaller = Join-Path $target "unins000.exe"
Invoke-Checked $uninstaller @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/LOG=`"$uninstallLog`"")
if (Test-Path $exe) { throw "Uninstall did not remove application" }
if (-not (Test-Path $project)) { throw "Uninstall removed user project" }
"Install, bundled Qwen model and engine hashes, licenses, real AVX2 assistant inference and field creation, modern QML startup, uninstall, user file preservation: PASS" | Set-Content artifacts/installer-verification.txt
