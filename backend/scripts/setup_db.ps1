# One-time database setup for the MIT College backend.
# Creates the databases mit_college (app) and mit_college_test (automatic tests),
# and a MySQL user `mit_app` that the app uses instead of root.
# The mit_app password is read from backend\.env. You type the MySQL root password when asked.
#
# Run from the backend folder:   powershell -ExecutionPolicy Bypass -File .\scripts\setup_db.ps1
# Safe to run again: it only creates what is missing and re-syncs the mit_app password.

$ErrorActionPreference = 'Stop'
$mysql = 'C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe'
$envFile = Join-Path $PSScriptRoot '..\.env'

if (-not (Test-Path $mysql)) { throw "mysql.exe not found at $mysql" }
if (-not (Test-Path $envFile)) { throw ".env not found. Copy .env.example to .env first." }

# Read KEY=VALUE lines from .env
$cfg = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Z_]+)\s*=\s*(.*)\s*$') { $cfg[$Matches[1]] = $Matches[2] }
}
foreach ($k in 'MIT_DB_USER', 'MIT_DB_PASSWORD', 'MIT_DB_NAME', 'MIT_TEST_DB_NAME') {
    if (-not $cfg[$k]) { throw "$k is missing in .env" }
}
if ($cfg['MIT_DB_PASSWORD'] -notmatch '^[A-Za-z0-9_\-]+$') {
    throw "MIT_DB_PASSWORD may only contain letters, digits, _ and -"
}

$u  = $cfg['MIT_DB_USER']
$pw = $cfg['MIT_DB_PASSWORD']
$db = $cfg['MIT_DB_NAME']
$tdb = $cfg['MIT_TEST_DB_NAME']

$sql = @"
CREATE DATABASE IF NOT EXISTS ``$db`` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS ``$tdb`` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS '$u'@'localhost' IDENTIFIED BY '$pw';
CREATE USER IF NOT EXISTS '$u'@'127.0.0.1' IDENTIFIED BY '$pw';
ALTER USER '$u'@'localhost' IDENTIFIED BY '$pw';
ALTER USER '$u'@'127.0.0.1' IDENTIFIED BY '$pw';
GRANT ALL PRIVILEGES ON ``$db``.* TO '$u'@'localhost', '$u'@'127.0.0.1';
GRANT ALL PRIVILEGES ON ``$tdb``.* TO '$u'@'localhost', '$u'@'127.0.0.1';
SELECT 'Database setup finished' AS status;
"@

# Write the SQL to a temporary file (so the password never appears on a command line), run it, delete it.
$tmp = Join-Path $env:TEMP ("mit_setup_" + [guid]::NewGuid().ToString('N') + '.sql')
try {
    Set-Content -Path $tmp -Value $sql -Encoding ASCII
    Write-Host "Enter your MySQL ROOT password:"
    & $mysql -u root -p --table -e ("source " + ($tmp -replace '\\', '/'))
    if ($LASTEXITCODE -ne 0) { throw "mysql exited with code $LASTEXITCODE" }
}
finally {
    Remove-Item $tmp -ErrorAction SilentlyContinue
}
