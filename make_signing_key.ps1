# Make the signing key for ONE college's app (once per college). Run it yourself:
#
#   .\make_signing_key.ps1 mit
#
# What it makes, OUTSIDE this project (so it never ends up in git or a zip of the project):
#   %USERPROFILE%\college-keys\<code>\upload-key.jks     the key itself
#   %USERPROFILE%\college-keys\<code>\key.properties     where the key is + its password (for the build)
# (another folder: set the MIT_KEYS_DIR environment variable first)
#
# Every update of this college's app must be signed with the SAME key. So right after making it:
#   - copy the whole folder to a USB stick or cloud drive you trust, and
#   - save the password in your password manager.
# With Google Play App Signing (see docs/STORE_CHECKLIST.md) a lost key can be replaced by asking
# Google, but it takes days. Without the Play Store (APK only) a lost key cannot be replaced.
param([Parameter(Mandatory = $true)][string]$College)
$ErrorActionPreference = 'Stop'

$config = Join-Path $PSScriptRoot "colleges\$College\college.json"
if (-not (Test-Path $config)) { throw "No config file at colleges\$College\college.json" }
$name = (Get-Content $config -Raw -Encoding UTF8 | ConvertFrom-Json).college.name

$keysRoot = $env:MIT_KEYS_DIR
if (-not $keysRoot) { $keysRoot = Join-Path $env:USERPROFILE 'college-keys' }
$folder = Join-Path $keysRoot $College
$store = Join-Path $folder 'upload-key.jks'
if (Test-Path $store) {
    throw "A key already exists for $College ($store). It is kept: making a new one would stop updates of the app."
}

$keytool = 'C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe'
if (-not (Test-Path $keytool)) {
    $found = Get-Command keytool -ErrorAction SilentlyContinue
    if (-not $found) { throw 'keytool not found. Install Android Studio (it includes Java and keytool).' }
    $keytool = $found.Source
}

Write-Host "Signing key for: $name ($College)"
Write-Host 'Choose a password (at least 8 characters). Nothing shows while you type.'
function Read-Secret([string]$prompt) {
    $secure = Read-Host -Prompt $prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
$first = Read-Secret 'Password'
$second = Read-Secret 'Same password again'
if ($first -ne $second) { throw 'The two passwords are different. Nothing was made; run it again.' }
if ($first.Length -lt 8) { throw 'The password is shorter than 8 characters. Nothing was made; run it again.' }
if ($first -match '[\\\r\n]') { throw 'Please use a password without \ or line breaks. Nothing was made.' }

New-Item -ItemType Directory -Force $folder | Out-Null
$env:MIT_KEY_PASSWORD = $first
try {
    # PKCS12 key store: one password for the store and the key. Valid for about 27 years.
    & $keytool -genkeypair -keystore $store -storetype PKCS12 -alias upload -keyalg RSA -keysize 2048 `
        -validity 10000 -dname "CN=$name, O=$name" -storepass:env MIT_KEY_PASSWORD -keypass:env MIT_KEY_PASSWORD
    if ($LASTEXITCODE -ne 0) { throw 'keytool could not make the key (see the message above).' }
} finally {
    Remove-Item Env:\MIT_KEY_PASSWORD -ErrorAction SilentlyContinue
}

$storePath = $store -replace '\\', '/'
$lines = @(
    '# Made by make_signing_key.ps1. SECRET: keep it out of git, email and chat.',
    "storeFile=$storePath",
    "storePassword=$first",
    'keyAlias=upload',
    "keyPassword=$first"
)
[IO.File]::WriteAllLines((Join-Path $folder 'key.properties'), $lines)
$first = $null; $second = $null

Write-Host ''
Write-Host "Done. The key is in $folder"
Write-Host 'Now: copy that folder somewhere safe (USB stick / cloud drive) and save the password in your password manager.'
Write-Host "Then build the release app:  .\build_college.ps1 $College -Release"
