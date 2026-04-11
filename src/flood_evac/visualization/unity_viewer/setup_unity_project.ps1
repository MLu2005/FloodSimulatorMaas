param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")
$projectRootPath = Resolve-Path $ProjectRoot

$assetsPath = Join-Path $projectRootPath "Assets"
$packagesPath = Join-Path $projectRootPath "Packages"
$projectSettingsPath = Join-Path $projectRootPath "ProjectSettings"

if (-not (Test-Path $assetsPath) -or -not (Test-Path $packagesPath) -or -not (Test-Path $projectSettingsPath)) {
    throw "Target path does not look like a Unity project. Expected Assets, Packages, and ProjectSettings under $projectRootPath"
}

$sourceScriptsRoot = Join-Path $PSScriptRoot "Assets\Scripts"
$targetScriptsRoot = Join-Path $assetsPath "Scripts"

New-Item -ItemType Directory -Force -Path $targetScriptsRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $assetsPath "Scenes") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $assetsPath "StreamingAssets") | Out-Null

Copy-Item -Path $sourceScriptsRoot -Destination $assetsPath -Recurse -Force

$manifestPathFile = Join-Path $assetsPath "StreamingAssets\presentation_manifest_path.txt"
$notesPath = Join-Path $assetsPath "StreamingAssets\presentation_manifest_path.example.txt"
$defaultPresentationManifest = Join-Path $repoRoot "outputs\presentations\visualization_demo_unity\presentation_manifest.json"
Set-Content -Path $manifestPathFile -Encoding UTF8 -Value $defaultPresentationManifest
Set-Content -Path $notesPath -Encoding UTF8 -Value $defaultPresentationManifest

Write-Host "[OK] Unity project scaffold copied to $projectRootPath"
Write-Host "[OK] Scripts copied to $targetScriptsRoot"
Write-Host "[OK] Presentation manifest path file written to $manifestPathFile"
Write-Host "[OK] Example presentation manifest path written to $notesPath"
