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
    "$env:USERPROFILE\AppData\Local\Programs\Python\Python313\python.exe",
    "$env:ProgramFiles\Python311\python.exe",
    "$env:ProgramFiles\Python312\python.exe",
    "$env:ProgramFiles\Python313\python.exe"
)
$pythonOnPath=Get-Command python.exe -ErrorAction SilentlyContinue
if ($pythonOnPath -and $pythonOnPath.Source -notmatch '\\WindowsApps\\') { $candidates+=@($pythonOnPath.Source) }
$basePython=$null
foreach ($candidate in $candidates | Select-Object -Unique) {
    if (-not (Test-Path -LiteralPath $candidate)) { continue }
    try {
        $probe=& $candidate -I -c 'import sys; print(int(sys.version_info >= (3,11) and sys.maxsize > 2**32))' 2>$null
        if ($LASTEXITCODE -eq 0 -and $probe -eq '1') { $basePython=$candidate;break }
    } catch { continue }
}
if (-not $basePython) {
    throw "Python 3.11+ x64 was not found. Install 64-bit Python from python.org with pip."
}

if (-not (Test-Path -LiteralPath $venvPython)) {
    & $basePython -m venv (Join-Path $projectRoot ".venv")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $venvPython -m pip install -r (Join-Path $projectRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "OGK setup complete." -ForegroundColor Green
Write-Host "Start server: powershell -ExecutionPolicy Bypass -File .\scripts\run-server.ps1"

