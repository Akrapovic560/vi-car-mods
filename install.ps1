<#
.SYNOPSIS
  Installe un vehicule GTA V dans GTA VI (VODKA) : convertit le mod, compile VODKA avec le remplacement
  de lectures, et pose le pack dans le dossier de VODKA, a cote des packs deja installes.
.EXAMPLE
  .\install.ps1 -Mod "$HOME\Downloads\BMW M3 G80.zip" -Model m3g80
.EXAMPLE
  .\install.ps1 -Mod "$HOME\Downloads\2025 Honda X-ADV 750.7z" -Model 25xadv750
.EXAMPLE
  .\install.ps1 -Remove 25xadv750
.EXAMPLE
  .\install.ps1 -Uninstall
#>
param(
    [string]$Mod,
    [string]$Model = "m3g80",
    # Vehicule du jeu dont l'apparence est remplacee : elegy (voitures) ou manchez (motos)
    [ValidateSet("", "elegy", "manchez")]
    [string]$Replace = "",
    [string]$Game = "C:\Grand Theft Auto VI\game",
    [string]$Vodka = "$env:LOCALAPPDATA\VODKA",
    [string]$Work = (Join-Path (Split-Path $PSScriptRoot) "car-work"),
    [string]$Remove,
    [switch]$Uninstall
)
$ErrorActionPreference = "Stop"
$VodkaTag = "v0.7.3"
$VidaCommit = "9c1761636fe0eac67819f17b96d95cebac822fcd"
$Known = @{ "m3g80" = "elegy"; "25xadv750" = "manchez" }
$exe = Join-Path $Vodka "vodka.exe"
$backup = Join-Path $Vodka "vodka.exe.original"
$cars = Join-Path $Vodka "cars"
$manifest = Join-Path $cars "patches.txt"

function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what a echoue (code $LASTEXITCODE)" } }

# Un seul manifeste pour l'emulateur : les lignes de chaque pack, chemins prefixes par son dossier
function Write-Manifest {
    $lines = @("# VI Car Mods : packs installes")
    $owner = @{}
    foreach ($dir in Get-ChildItem $cars -Directory | Sort-Object Name) {
        $own = Join-Path $dir.FullName "patches.txt"
        if (-not (Test-Path $own)) { continue }
        foreach ($line in Get-Content $own) {
            if ($line -match '^\s*#' -or -not $line.Trim()) { $lines += $line; continue }
            $f = $line -split "`t"
            if ($owner.ContainsKey($f[1])) { throw "$($dir.Name) et $($owner[$f[1]]) remplacent le meme bloc ($($f[1]))" }
            $owner[$f[1]] = $dir.Name
            $lines += (@($f[0], $f[1], $f[2], (Join-Path $dir.Name $f[3]))) -join "`t"
        }
    }
    [IO.File]::WriteAllText($manifest, ($lines -join "`n") + "`n")
}

# Installation de la v1.1 : le pack de la M3 directement dans cars\
function Move-OldPack {
    $car = Join-Path $cars "car"
    if ((Test-Path $car) -and (Test-Path $manifest)) {
        $old = Join-Path $cars "m3g80"
        New-Item -ItemType Directory -Force $old | Out-Null
        Move-Item $car $old
        Move-Item $manifest (Join-Path $old "patches.txt")
    }
}

if (-not (Test-Path $exe)) { throw "VODKA introuvable : $exe" }
if (Get-Process vodka -ErrorAction SilentlyContinue) { throw "Ferme le jeu avant de continuer." }

if ($Uninstall) {
    if (Test-Path $backup) { Move-Item $backup $exe -Force }
    if (Test-Path $cars) { Remove-Item $cars -Recurse -Force }
    Write-Host "VODKA d'origine remis, packs retires."
    return
}
if ($Remove) {
    Move-OldPack
    $dir = Join-Path $cars $Remove
    if (-not (Test-Path $dir)) { throw "Pas de pack $Remove dans $cars" }
    Remove-Item $dir -Recurse -Force
    Write-Manifest
    Write-Host "Pack $Remove retire."
    return
}
if (-not $Mod -or -not (Test-Path $Mod)) { throw "Indique le mod telecharge : -Mod <chemin>" }
$target = if ($Replace) { $Replace } elseif ($Known.ContainsKey($Model)) { $Known[$Model] } else {
    throw "Indique le vehicule du jeu a remplacer : -Replace elegy (voiture) ou -Replace manchez (moto)"
}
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
$level = Join-Path $Game "levels.rpf"
$tools = Join-Path $vida "tools"
if ($target -eq "elegy") {
    python -B (Join-Path $PSScriptRoot "convert\gta5_to_elegy.py") --mod $Mod --model $Model `
        --level $level --vida $tools --work $Work --out $pack
} else {
    python -B (Join-Path $PSScriptRoot "convert\gta5_to_manchez.py") --mod $Mod --model $Model `
        --level $level --vida $tools --out $pack
}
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

# 3. Installation, en gardant l'original et les autres packs
if (-not (Test-Path $backup)) { Copy-Item $exe $backup }
Copy-Item (Join-Path $source "target\release\vodka.exe") $exe -Force
New-Item -ItemType Directory -Force $cars | Out-Null
Move-OldPack
$dest = Join-Path $cars $Model
if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
Copy-Item $pack $dest -Recurse
Write-Manifest
Write-Host "Installe ($Model sur $target). Lance le jeu, puis le launcher de VI Car Mods, puis F3."
Write-Host "Pour retirer ce pack : .\install.ps1 -Remove $Model ; pour tout annuler : .\install.ps1 -Uninstall"
