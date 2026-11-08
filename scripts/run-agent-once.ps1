$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Chưa có .venv. Hãy chạy scripts\setup.ps1 trước." }
$env:OGK_SERVER_URL = "http://127.0.0.1:8000"
$env:OGK_DEVICE_ID = "demo-device-001"
$env:OGK_DEVICE_TOKEN = "demo-device-token"
Push-Location -LiteralPath (Join-Path $projectRoot "agent")
try {
    & $python -m ogk_agent.main --once
} finally {
    Pop-Location
}

