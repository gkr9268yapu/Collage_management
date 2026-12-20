# Build (or run) the app for one college, from its config file colleges\<code>\college.json.
#
#   .\build_college.ps1 mit              run it on the emulator / connected phone (for testing)
#   .\build_college.ps1 mit -Release     make the signed release files, in releases\<code>\ :
#                                         .aab (for the Play Store) and .apk (to install directly)
#   .\build_college.ps1 mit -Release -BuildNumber 5   choose the build number yourself
#
# Steps: check college.json -> write the app's name, colour, server address, app ID and icon
# -> flutter run / flutter build. A release needs an https:// server address, the college's
# privacy_email in college.json, and the college's signing key (.\make_signing_key.ps1 <code>).
# Version: the name (1.0.0) is in mobile\pubspec.yaml; the build number must grow with every upload
# to the Play Store, so by default it is the date and hour (yyMMddHH, e.g. 26121720).
param(
    [Parameter(Mandatory = $true)][string]$College,
    [switch]$Release,
    [string]$Device = "",
    [int]$BuildNumber = 0
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$config = Join-Path $root "colleges\$College\college.json"
if (-not (Test-Path $config)) {
    $known = (Get-ChildItem (Join-Path $root 'colleges') -Directory | Where-Object { $_.Name -notlike '_*' }).Name -join ', '
    throw "No config file at colleges\$College\college.json. Colleges here: $known"
}

$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
$prepareArgs = @('-m', 'scripts.college_app', $config)
if ($Release) { $prepareArgs += '--release' }
Push-Location (Join-Path $root 'backend')
try {
    & $python @prepareArgs
    if ($LASTEXITCODE -ne 0) { exit 1 }
} finally { Pop-Location }

$flutter = 'flutter'
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) { $flutter = 'C:\src\flutter\bin\flutter.bat' }
Push-Location (Join-Path $root 'mobile')
try {
    if ($Release) {
        if ($BuildNumber -le 0) { $BuildNumber = [int](Get-Date -Format 'yyMMddHH') }
        $version = ((Get-Content pubspec.yaml | Select-String '^version:\s*([0-9.]+)').Matches[0].Groups[1].Value)
        $common = @('--release', '--dart-define-from-file=college/defines.json', "--build-number=$BuildNumber")
        & $flutter build appbundle @common
        if ($LASTEXITCODE -ne 0) { exit 1 }
        & $flutter build apk @common
        if ($LASTEXITCODE -ne 0) { exit 1 }
        $out = Join-Path $root "releases\$College"
        New-Item -ItemType Directory -Force $out | Out-Null
        $base = "$College-$version-build$BuildNumber"
        Copy-Item 'build\app\outputs\bundle\release\app-release.aab' (Join-Path $out "$base.aab") -Force
        Copy-Item 'build\app\outputs\flutter-apk\app-release.apk' (Join-Path $out "$base.apk") -Force
        Write-Host "`nRelease files (version $version, build $BuildNumber):"
        Write-Host "  releases\$College\$base.aab   upload this to the Play Store"
        Write-Host "  releases\$College\$base.apk   install directly on phones"
    } else {
        $runArgs = @('run', '--dart-define-from-file=college/defines.json')
        if ($Device) { $runArgs += @('-d', $Device) }
        & $flutter @runArgs
    }
} finally { Pop-Location }
