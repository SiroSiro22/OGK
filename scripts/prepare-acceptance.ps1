param([string]$OutputDirectory='')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Missing .venv. Run scripts\setup.ps1 first.' }
if (-not $OutputDirectory) { $OutputDirectory=Join-Path $projectRoot ('.local\acceptance\'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')) }
if (Test-Path -LiteralPath $OutputDirectory) { throw 'Output directory exists. Choose a new directory to preserve earlier evidence.' }
$null=New-Item -ItemType Directory -Path $OutputDirectory
$outputFolder=(Resolve-Path -LiteralPath $OutputDirectory).Path
$env:PYTHONUTF8='1'
Push-Location -LiteralPath $projectRoot
try {
    & (Join-Path $PSScriptRoot 'check-lab.ps1') -OutputPath (Join-Path $outputFolder 'preflight.json')
    & $python -m server.app.acceptance --directory $outputFolder
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the acceptance record.' }
    Write-Output ('Evidence folder: '+$outputFolder)
    Write-Output 'All manual cases remain NOT_RUN. No lock, terminate, DNS, firewall or service changes were made.'
} finally {
    Pop-Location
}
