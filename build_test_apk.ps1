# Make a TEST .apk to install on friends' Android phones (to find bugs and check layouts).
#
#   .\build_test_apk.ps1          build it for MIT, talking to this PC's server over your Wi-Fi
#   .\build_test_apk.ps1 bbc      the same for another college folder
#   .\build_test_apk.ps1 -Address 192.168.137.1    for another address of this PC. 192.168.137.1 is
#                                  this PC's own Mobile Hotspot: it stays the same in every place
#
# The file goes to releases\<code>\test\<code>-TEST-<PC address>.apk. Send it to your friends
# (WhatsApp as a document, Google Drive, USB cable...). It is a "profile" build: fast like the real
# app, but signed with the PC's test key and allowed to use plain http, so it is ONLY for testing:
# never upload it to the Play Store (use build_college.ps1 <code> -Release for that).
#
# For it to work: the phone must be on the SAME Wi-Fi as this PC, and the server must be running
# for the Wi-Fi (.\test_web.ps1 -NoBuild). The PC's address is built into the app: if the router
# gives the PC a new address, build the test .apk again.
param([string]$College = 'mit', [string]$Address = '')
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

# this PC's address on the Wi-Fi (or cable) network (same as test_web.ps1), unless one was given
if ($Address -and $Address -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { throw "-Address must look like 192.168.137.1 (you gave: $Address)" }
$ip = if ($Address) { $Address } else { Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.PrefixOrigin -in 'Dhcp', 'Manual' -and $_.IPAddress -notlike '169.254.*' -and $_.InterfaceAlias -notmatch 'vEthernet|WSL|Loopback|Bluetooth' } |
    Sort-Object { $_.InterfaceAlias -notmatch 'Wi-?Fi|WLAN' } |
    Select-Object -First 1 -ExpandProperty IPAddress }
if (-not $ip) { throw 'This PC is not on a Wi-Fi or cable network. Connect it, then run this again.' }

# the college's name, colour, icon, app ID, Firebase file (same as the real app)...
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
Push-Location (Join-Path $root 'backend')
try {
    & $python -m scripts.college_app (Join-Path $root "colleges\$College\college.json")
    if ($LASTEXITCODE -ne 0) { exit 1 }
} finally { Pop-Location }

# ...but the server = this PC on the Wi-Fi
$mobile = Join-Path $root 'mobile'
$defines = Get-Content (Join-Path $mobile 'college\defines.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$defines.API_BASE_URL = "http://${ip}:8000"
$defines | Add-Member -NotePropertyName TEST_BUILD -NotePropertyValue 'true' -Force
[IO.File]::WriteAllText((Join-Path $mobile 'college\apk-test-defines.json'), ($defines | ConvertTo-Json))

$flutter = 'flutter'
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) { $flutter = 'C:\src\flutter\bin\flutter.bat' }
Push-Location $mobile
try {
    & $flutter build apk --profile --dart-define-from-file=college/apk-test-defines.json
    if ($LASTEXITCODE -ne 0) { exit 1 }
} finally { Pop-Location }

$out = Join-Path $root "releases\$College\test"
New-Item -ItemType Directory -Force $out | Out-Null
$name = "$College-TEST-$($ip -replace '\.', '-').apk"
Copy-Item (Join-Path $mobile 'build\app\outputs\flutter-apk\app-profile.apk') (Join-Path $out $name) -Force

Write-Host ''
Write-Host '=============================================================='
Write-Host "  Test app:  releases\$College\test\$name"
Write-Host "  It talks to:  http://${ip}:8000   (this PC, same Wi-Fi only)"
Write-Host '  Start the server:  .\test_web.ps1 -NoBuild'
Write-Host '=============================================================='
