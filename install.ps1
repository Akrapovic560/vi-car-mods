<#
.SYNOPSIS
  Installe une voiture GTA V dans GTA VI (VODKA) : convertit le mod, compile VODKA avec le remplacement
  de lectures, et pose le tout dans le dossier de VODKA.
.EXAMPLE
  .\install.ps1 -Mod "$HOME\Downloads\BMW M3 G80.zip" -Model m3g80
.EXAMPLE
  .\install.ps1 -Uninstall
#>
param(
    [string]$Mod,
    [string]$Model = "m3g80",
    [string]$Game = "C:\Grand Theft Auto VI\game",
    [string]$Vodka = "$env:LOCALAPPDATA\VODKA",
    [string]$Work = (Join-Path (Split-Path $PSScriptRoot) "car-work"),
    [switch]$Uninstall
)
$ErrorActionPreference = "Stop"
$VodkaTag = "v0.7.3"
$VidaCommit = "9c1761636fe0eac67819f17b96d95cebac822fcd"
$exe = Join-Path $Vodka "vodka.exe"
$backup = Join-Path $Vodka "vodka.exe.original"
$cars = Join-Path $Vodka "cars"

function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what a echoue (code $LASTEXITCODE)" } }
if (-not (Test-Path $exe)) { throw "VODKA introuvable : $exe" }
if (Get-Process vodka -ErrorAction SilentlyContinue) { throw "Ferme le jeu avant de continuer." }

if ($Uninstall) {
    if (Test-Path $backup) { Move-Item $backup $exe -Force }
    if (Test-Path $cars) { Remove-Item $cars -Recurse -Force }
    Write-Host "VODKA d'origine remis, pack retire."
    return
}
if (-not $Mod -or -not (Test-Path $Mod)) { throw "Indique le zip du mod : -Mod <chemin>" }
foreach ($tool in "git", "cargo", "python") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool est necessaire" }
}
New-Item -ItemType Directory -Force $Work | Out-Null

# 1. Conversion du mod
python -m pip install -q numpy fast-simplification pillow; Assert-Ok "pip"
$vida = Join-Path $Work "VIda-R34"
if (-not (Test-Path $vida)) { git clone -q https://github.com/Zelbrad/VIda-R34 $vida; Assert-Ok "git clone VIda-R34" }
git -C $vida checkout -q $VidaCommit; Assert-Ok "La version attendue de VIda-R34"
$pack = Join-Path $Work "packs\$Model"
python -B (Join-Path $PSScriptRoot "convert\gta5_to_elegy.py") --mod $Mod --model $Model `
    --level (Join-Path $Game "levels.rpf") --vida (Join-Path $vida "tools") --work $Work --out $pack
Assert-Ok "La conversion"

# 2. VODKA avec le remplacement de lectures
$source = Join-Path $Work "vodka"
if (-not (Test-Path $source)) {
    git clone -q --depth 1 --branch $VodkaTag https://github.com/skuza-oss/vodka $source; Assert-Ok "git clone VODKA"
}
$diff = Join-Path $PSScriptRoot "vodka\rpf-patch.diff"
if (-not (Select-String -Quiet -SimpleMatch "mod rpf_patch" (Join-Path $source "crates\larp-hle\src\modules\dstorage.rs"))) {
    git -C $source apply --ignore-whitespace $diff; Assert-Ok "Le correctif VODKA"
}
if (-not $env:DXC) {
    $dxc = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\dxc.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName | Select-Object -Last 1
    if ($dxc) { $env:DXC = $dxc.FullName }
}
Push-Location $source
try {
    $env:RUSTFLAGS = "-C target-cpu=x86-64-v3"
    cargo build --release -p larp --bin vodka; Assert-Ok "La compilation de VODKA"
} finally { Pop-Location; Remove-Item Env:RUSTFLAGS -ErrorAction SilentlyContinue }

# 3. Installation, en gardant l'original
if (-not (Test-Path $backup)) { Copy-Item $exe $backup }
Copy-Item (Join-Path $source "target\release\vodka.exe") $exe -Force
if (Test-Path $cars) { Remove-Item $cars -Recurse -Force }
Copy-Item $pack $cars -Recurse
Write-Host "Installe. Lance le jeu, puis le launcher de VI Car Mods, puis F3."
Write-Host "Pour revenir en arriere : .\install.ps1 -Uninstall"
