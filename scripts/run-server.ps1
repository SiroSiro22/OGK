$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Chưa có .venv. Hãy chạy scripts\setup.ps1 trước." }
Push-Location -LiteralPath $projectRoot
try {
    & $python -m uvicorn server.app.main:app --host 127.0.0.1 --port 8000 --reload
} finally {
    Pop-Location
}

