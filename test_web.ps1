# Test the app on several screens at once: this PC's browser, your iPhone, friends' phones...
# (the web TEST version; the real apps for colleges are built with build_college.ps1).
#
#   .\test_web.ps1            build the web version for MIT, then start the server for your Wi-Fi
#   .\test_web.ps1 -NoBuild   start the server only (the web version was built before)
#
# It starts two things: the college PORTAL (the website, /portal/) and the app's web test version (/app/).
# Then open an address it prints on any phone or computer on the SAME Wi-Fi. Each browser window logs in by itself, e.g. admin in Chrome on the PC, a student in
# Safari on the iPhone, another student in a private (incognito) window. The Android emulator keeps
# working as before (and is the one that gets push notifications; the web version has none).
#
# The first time, Windows asks whether Python may use the network: allow it on PRIVATE networks only.
# Stop with Ctrl+C. Only for testing at home: never on a public Wi-Fi.
param([string]$College = 'mit', [switch]$NoBuild)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

# this PC's address on the Wi-Fi (or cable) network
$ip = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.PrefixOrigin -in 'Dhcp', 'Manual' -and $_.IPAddress -notlike '169.254.*' -and $_.InterfaceAlias -notmatch 'vEthernet|WSL|Loopback|Bluetooth' } |
    Sort-Object { $_.InterfaceAlias -notmatch 'Wi-?Fi|WLAN' } |
    Select-Object -First 1 -ExpandProperty IPAddress
if (-not $ip) { throw 'This PC is not on a Wi-Fi or cable network. Connect it, then run this again.' }

if (-not $NoBuild) {
    # the college portal (needs Node.js: https://nodejs.org)
    Push-Location (Join-Path $root 'portal')
    try {
        if (-not (Test-Path 'node_modules')) { npm.cmd install --no-audit --no-fund; if ($LASTEXITCODE -ne 0) { exit 1 } }
        npm.cmd run build
        if ($LASTEXITCODE -ne 0) { exit 1 }
    } finally { Pop-Location }

    # the college's name, colour... (same as the real app), but the server = wherever the page came from
    $python = Join-Path $root 'backend\.venv\Scripts\python.exe'
    Push-Location (Join-Path $root 'backend')
    try {
        & $python -m scripts.college_app (Join-Path $root "colleges\$College\college.json")
        if ($LASTEXITCODE -ne 0) { exit 1 }
    } finally { Pop-Location }
    $mobile = Join-Path $root 'mobile'
    $defines = Get-Content (Join-Path $mobile 'college\defines.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $defines.API_BASE_URL = 'same-origin'
    $defines | Add-Member -NotePropertyName TEST_BUILD -NotePropertyValue 'true' -Force
    [IO.File]::WriteAllText((Join-Path $mobile 'college\web-defines.json'), ($defines | ConvertTo-Json))

    $flutter = 'flutter'
    if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) { $flutter = 'C:\src\flutter\bin\flutter.bat' }
    Push-Location $mobile
    try {
        & $flutter build web --release --base-href /app/ --dart-define-from-file=college/web-defines.json
        if ($LASTEXITCODE -ne 0) { exit 1 }
    } finally { Pop-Location }
}

Write-Host ''
Write-Host '=============================================================='
Write-Host "  Open on any phone or computer on this Wi-Fi:"
Write-Host "      The portal (website):   http://${ip}:8000/portal/"
Write-Host "      The app (web test):     http://${ip}:8000/app/"
Write-Host "  On this PC also:  http://localhost:8000/portal/"
Write-Host '  (Android emulator: the app as usual)      Stop: Ctrl+C'
Write-Host '=============================================================='
Write-Host ''
$env:MIT_COLLEGE_DIR = Join-Path $root "colleges\$College"   # the portal's name, colour and pictures
Push-Location (Join-Path $root 'backend')
try {
    & .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
} finally { Pop-Location }
