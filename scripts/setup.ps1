$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
$env:PIP_CONFIG_FILE = Join-Path $projectRoot "pip.ini"

$candidates = @(
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "$env:USERPROFILE\AppData\Local\Programs\Python\Python311\python.exe",
    "$env:USERPROFILE\AppData\Local\Programs\Python\Python312\python.exe",
    "$env:USERPROFILE\AppData\Local\Programs\Python\Python313\python.exe"
)
$basePython = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $basePython) {
    throw "Không tìm thấy Python 3.11+. Hãy cài Python từ python.org và bật pip."
}

if (-not (Test-Path -LiteralPath $venvPython)) {
    & $basePython -m venv (Join-Path $projectRoot ".venv")
}
& $venvPython -m pip install -r (Join-Path $projectRoot "requirements.txt")
Write-Host "Đã cài xong môi trường OGK." -ForegroundColor Green
Write-Host "Chạy server: powershell -ExecutionPolicy Bypass -File .\scripts\run-server.ps1"

