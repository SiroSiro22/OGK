param([switch]$EnableWindowsEnforcement,[switch]$EnableApplicationEnforcement,[string]$ChildWindowsUser='')
$ErrorActionPreference = "Stop"
$env:OGK_ENABLE_WINDOWS_ENFORCEMENT = "0"
if ($EnableWindowsEnforcement) { $env:OGK_ENABLE_WINDOWS_ENFORCEMENT = "1"; Write-Warning "Windows lock enabled on this authorized lab machine." }
$env:OGK_ENABLE_APPLICATION_ENFORCEMENT='0'
if ($ChildWindowsUser) { $env:OGK_CHILD_WINDOWS_USER=$ChildWindowsUser }
if ($EnableApplicationEnforcement) {
    if (-not $env:OGK_CHILD_WINDOWS_USER) { throw 'Set -ChildWindowsUser to the authorized lab user (DOMAIN\name).' }
    $env:OGK_ENABLE_APPLICATION_ENFORCEMENT='1'
    Write-Warning 'Application termination enabled for the configured lab user after a visible 5-second notice.'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Missing .venv. Run scripts\setup.ps1 first." }
$env:OGK_SERVER_URL = "http://127.0.0.1:8000"
$env:OGK_DEVICE_ID = "demo-device-001"
$env:OGK_DEVICE_TOKEN = "demo-device-token"
Push-Location -LiteralPath (Join-Path $projectRoot "agent")
try {
    & $python -m tray.main
} finally {
    Pop-Location
}

