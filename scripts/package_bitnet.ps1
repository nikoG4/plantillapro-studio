$ErrorActionPreference = 'Stop'
$root = (Resolve-Path .).Path
$upstream = Join-Path $root 'upstream'
$engine = New-Item -ItemType Directory -Force dist/PlantillaProStudio/trazalio/engine
$models = New-Item -ItemType Directory -Force dist/PlantillaProStudio/trazalio/models
Push-Location $upstream
try {
  python utils/codegen_tl2.py --model bitnet_b1_58-3B --BM 160,320,320 --BK 96,96,96 --bm 32,32,32
  if ($LASTEXITCODE -ne 0) { throw 'Kernel generation failed' }
  cmake -S . -B build -G "Visual Studio 17 2022" -A x64 -T ClangCL -DBUILD_SHARED_LIBS=OFF -DBITNET_X86_TL2=OFF -DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON -DGGML_AVX512=OFF -DGGML_AVX_VNNI=OFF -DGGML_OPENMP=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_EXAMPLES=ON -DLLAMA_BUILD_COMMON=ON -DLLAMA_BUILD_TESTS=OFF
  if ($LASTEXITCODE -ne 0) { throw 'BitNet configuration failed' }
  cmake --build build --config Release --target llama-cli --parallel 2
  if ($LASTEXITCODE -ne 0) { throw 'BitNet compilation failed' }
} finally { Pop-Location }
$bin = Join-Path $upstream 'build/bin/Release'
Copy-Item "$bin/llama-cli.exe" $engine
Get-ChildItem $bin -Filter *.dll | Copy-Item -Destination $engine
Copy-Item "$upstream/LICENSE" "$engine/LICENSE-BitNet.txt"
Copy-Item "$upstream/3rdparty/llama.cpp/LICENSE" "$engine/LICENSE-llama.cpp.txt"
git -C $upstream rev-parse HEAD | Set-Content "$engine/UPSTREAM-COMMIT.txt"
git -C $upstream submodule status --recursive | Add-Content "$engine/UPSTREAM-COMMIT.txt"
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$vs = & $vswhere -latest -products * -property installationPath
if ($vs) {
  $redist = Get-ChildItem "$vs/VC/Redist/MSVC" -Directory |
    Where-Object { $_.Name -match '^\d+\.\d+(\.\d+)*
}
$model = Join-Path $models.FullName 'ggml-model-i2_s.gguf'
curl.exe --fail --location --retry 3 --output $model https://huggingface.co/microsoft/bitnet-b1.58-2B-4T-gguf/resolve/main/ggml-model-i2_s.gguf
if ($LASTEXITCODE -ne 0) { throw 'Model download failed' }
if ((Get-FileHash $model -Algorithm SHA256).Hash.ToLower() -ne '4221b252fdd5fd25e15847adfeb5ee88886506ba50b8a34548374492884c2162') { throw 'Unexpected model digest' }
# Preserve upstream MIT notice for redistribution of the model.
curl.exe --fail --location --retry 3 --output "$($models.FullName)/MODEL-CARD.md" https://huggingface.co/microsoft/bitnet-b1.58-2B-4T-gguf/raw/main/README.md
if ($LASTEXITCODE -ne 0) { throw 'Model card download failed' }
Copy-Item "$upstream/LICENSE" "$($models.FullName)/LICENSE-MIT.txt"
& "$engine/llama-cli.exe" --help *> artifacts/bitnet-help.txt
if ($LASTEXITCODE -ne 0) { throw 'Packaged BitNet failed to launch' }
 -and (Test-Path (Join-Path $_.FullName 'x64')) } |
    Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
  if (-not $redist) { throw 'Versioned Visual C++ x64 redistributable directory not found' }
  $crt = Get-ChildItem (Join-Path $redist.FullName 'x64') -Directory -Filter 'Microsoft.VC*.CRT' | Select-Object -First 1
  if (-not $crt) { throw 'Visual C++ x64 CRT not found' }
  $dlls = @(Get-ChildItem $crt.FullName -File -Filter *.dll)
  if (-not $dlls.Count) { throw 'Visual C++ CRT files missing' }
  $dlls | Copy-Item -Destination $engine -Force
  Write-Host "Bundled CRT: $($crt.FullName)"
}
$model = Join-Path $models.FullName 'ggml-model-i2_s.gguf'
curl.exe --fail --location --retry 3 --output $model https://huggingface.co/microsoft/bitnet-b1.58-2B-4T-gguf/resolve/main/ggml-model-i2_s.gguf
if ($LASTEXITCODE -ne 0) { throw 'Model download failed' }
if ((Get-FileHash $model -Algorithm SHA256).Hash.ToLower() -ne '4221b252fdd5fd25e15847adfeb5ee88886506ba50b8a34548374492884c2162') { throw 'Unexpected model digest' }
# Preserve upstream MIT notice for redistribution of the model.
curl.exe --fail --location --retry 3 --output "$($models.FullName)/MODEL-CARD.md" https://huggingface.co/microsoft/bitnet-b1.58-2B-4T-gguf/raw/main/README.md
if ($LASTEXITCODE -ne 0) { throw 'Model card download failed' }
Copy-Item "$upstream/LICENSE" "$($models.FullName)/LICENSE-MIT.txt"
& "$engine/llama-cli.exe" --help *> artifacts/bitnet-help.txt
if ($LASTEXITCODE -ne 0) { throw 'Packaged BitNet failed to launch' }
