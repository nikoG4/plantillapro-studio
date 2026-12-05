# Historical CI entry point. Since beta.2 this packages the verified Qwen CPU engine, not BitNet.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path .).Path
$engine = New-Item -ItemType Directory -Force dist/PlantillaProStudio/trazalio/engine
$models = New-Item -ItemType Directory -Force dist/PlantillaProStudio/trazalio/models
$staging = Join-Path $env:RUNNER_TEMP 'trazalio-qwen-b10952'
if (Test-Path $staging) { throw 'Unexpected existing Qwen staging directory' }
New-Item -ItemType Directory $staging | Out-Null

function Get-VerifiedFile([string]$url, [string]$destination, [string]$sha) {
    curl.exe --fail --location --retry 2 --output $destination $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $url" }
    if ((Get-FileHash $destination -Algorithm SHA256).Hash.ToLower() -ne $sha) {
        throw "SHA-256 mismatch: $destination"
    }
}

$zipName = 'llama-b10952-bin-win-cpu-x64.zip'
$zip = Join-Path $staging $zipName
Get-VerifiedFile "https://github.com/ggml-org/llama.cpp/releases/download/b10952/$zipName" $zip '9500c38f614a2971fd7142b0a7ca270a29e0f703e5a5904c2ae9e9f9b739060f'
$expanded = Join-Path $staging 'engine'
Expand-Archive $zip -DestinationPath $expanded
$servers = @(Get-ChildItem $expanded -Recurse -File -Filter llama-server.exe)
if ($servers.Count -ne 1) { throw 'Expected one verified llama-server executable' }
$server = $servers[0]
Copy-Item $server.FullName $engine
Get-ChildItem $server.Directory.FullName -File -Filter *.dll | Copy-Item -Destination $engine
Get-ChildItem $server.Directory.FullName -File | Where-Object { $_.Name -match '^(LICENSE|NOTICE|COPYING)' } | Copy-Item -Destination $engine
curl.exe --fail --location --retry 2 --output "$($engine.FullName)/LICENSE-llama.cpp.txt" https://raw.githubusercontent.com/ggml-org/llama.cpp/b10952/LICENSE
if ($LASTEXITCODE -ne 0) { throw 'llama.cpp license download failed' }
if (-not (Select-String -Path "$($engine.FullName)/LICENSE-llama.cpp.txt" -SimpleMatch 'MIT License')) { throw 'llama.cpp license mismatch' }
"llama.cpp b10952; CPU x64 archive SHA-256: 9500c38f614a2971fd7142b0a7ca270a29e0f703e5a5904c2ae9e9f9b739060f" | Set-Content "$($engine.FullName)/UPSTREAM-COMMIT.txt"
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$vs = & $vswhere -latest -products * -property installationPath
if (-not $vs) { throw 'Visual Studio installation not found' }
$redist = Get-ChildItem "$vs/VC/Redist/MSVC" -Directory |
  Where-Object { $_.Name -match '^[0-9]+[.][0-9]+([.][0-9]+)*$' -and (Test-Path (Join-Path $_.FullName 'x64')) } |
  Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
if (-not $redist) { throw 'Versioned Visual C++ x64 redistributable directory not found' }
$crt = Get-ChildItem (Join-Path $redist.FullName 'x64') -Directory -Filter 'Microsoft.VC*.CRT' | Select-Object -First 1
if (-not $crt) { throw 'Visual C++ x64 CRT not found' }
$dlls = @(Get-ChildItem $crt.FullName -File -Filter *.dll)
if (-not $dlls.Count) { throw 'Visual C++ CRT files missing' }
$dlls | Copy-Item -Destination $engine -Force
Write-Host "Bundled CRT: $($crt.FullName)"

$modelName = 'qwen2.5-0.5b-instruct-q4_k_m.gguf'
$model = Join-Path $models.FullName $modelName
$upstreamModel = 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF'
Get-VerifiedFile "$upstreamModel/resolve/main/$modelName" $model '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'
curl.exe --fail --location --retry 2 --output "$($models.FullName)/LICENSE-Apache-2.0.txt" "$upstreamModel/raw/main/LICENSE"
if ($LASTEXITCODE -ne 0) { throw 'Model license download failed' }
if (-not (Select-String -Path "$($models.FullName)/LICENSE-Apache-2.0.txt" -SimpleMatch 'Apache License')) { throw 'Qwen license mismatch' }
curl.exe --fail --location --retry 2 --output "$($models.FullName)/MODEL-CARD.md" "$upstreamModel/raw/main/README.md"
if ($LASTEXITCODE -ne 0) { throw 'Model card download failed' }
# Keep the existing diagnostic artifact filename until the workflow label is migrated.
& "$($engine.FullName)/llama-server.exe" --help *> artifacts/bitnet-help.txt
if ($LASTEXITCODE -ne 0) { throw 'Packaged llama-server failed to launch' }
