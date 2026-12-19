# Rebuilds every Blender asset the website loads, in order.
#   powershell -ExecutionPolicy Bypass -File blender/tools/build_all.ps1 [-Render] [-Impostors]
# -Render     also writes the preview PNGs in blender/build
# -Impostors  re-renders the tree impostor textures (otherwise reused when present)
param([switch]$Render, [switch]$Impostors)
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$scripts = Join-Path $root "blender\scripts"

$blender = (Get-Command blender -ErrorAction SilentlyContinue).Source
if (-not $blender) {
    $blender = Get-ChildItem "C:\Program Files\Blender Foundation" -Recurse -Filter blender.exe -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
}
if (-not $blender) { throw "Blender not found. Install it (winget install BlenderFoundation.Blender) or add it to PATH." }
Write-Host "Blender: $blender"

if (-not (Test-Path (Join-Path $root "blender\assets\models\mountainside"))) {
    Write-Host "Downloading CC0 assets..."
    & (Join-Path $PSScriptRoot "fetch_assets.ps1")
}

function Invoke-Stage($name, [string[]]$extra) {
    Write-Host "`n=== $name ==="
    $cliArgs = @("--background", "--python-exit-code", "1", "--python", (Join-Path $scripts $name))
    if ($extra) { $cliArgs += @("--") + $extra }
    & $blender @cliArgs
    if ($LASTEXITCODE -ne 0) { throw "$name failed (exit $LASTEXITCODE)" }
}

$noRender = if ($Render) { @() } else { @("--no-render") }
$impDir = Join-Path $root "blender\build\impostors"
if ($Impostors -or -not (Test-Path (Join-Path $impDir "island_tree_02_0.png"))) {
    Invoke-Stage "00_impostors.py" @()
}
Invoke-Stage "01_environment.py" $noRender
Invoke-Stage "02_typography.py" $noRender
Invoke-Stage "03_character.py" $noRender
Invoke-Stage "04_landscape.py" $noRender
Invoke-Stage "05_birds.py" $noRender
Write-Host "`nDone. Assets are in public/models."
