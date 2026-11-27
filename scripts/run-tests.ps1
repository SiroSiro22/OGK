$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Missing .venv. Run scripts\setup.ps1 first." }
Push-Location -LiteralPath $projectRoot
try {
    & $python -m pytest -q
    $testExitCode = $LASTEXITCODE
    if ($testExitCode -eq 0) {
        $node = Get-Command node -ErrorAction SilentlyContinue
        if ($node) {
            & $node.Source --test tests/countdown.test.cjs
            $testExitCode = $LASTEXITCODE
        } else {
            Write-Host 'JavaScript countdown tests skipped: optional Node.js 18+ is not installed.'
        }
    }
} finally {
    Pop-Location
}
exit $testExitCode

