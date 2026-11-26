param(
    [Parameter(Mandatory=$true)][string]$CasesCsv,
    [Parameter(Mandatory=$true)][string]$BaselineDns,
    [int]$ProxyPort=53,
    [int]$BaselinePort=53,
    [double]$TimeoutSeconds=1.0,
    [string]$OutputPath=''
)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Missing .venv. Run scripts\setup.ps1 first.' }
$casesPath=(Resolve-Path -LiteralPath $CasesCsv).Path
if (-not $OutputPath) { $OutputPath=Join-Path $projectRoot ('.local\acceptance\dns-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'.json') }
if (Test-Path -LiteralPath $OutputPath) { throw 'Output exists. Choose a new evidence file.' }
$outputFile=[IO.Path]::GetFullPath($OutputPath)
$folder=Split-Path -Parent $outputFile
if (-not (Test-Path -LiteralPath $folder)) { $null=New-Item -ItemType Directory -Path $folder }
$env:PYTHONUTF8='1'
$timeoutText=$TimeoutSeconds.ToString([Globalization.CultureInfo]::InvariantCulture)
Push-Location -LiteralPath $projectRoot
try {
    & $python -m server.app.dns_acceptance --cases $casesPath --baseline $BaselineDns --proxy-port $ProxyPort --baseline-port $BaselinePort --timeout $timeoutText --output $outputFile
    if ($LASTEXITCODE -ne 0) { throw ('DNS criteria were not met or measurement failed. Inspect evidence if present: '+$outputFile) }
    Write-Output ('DNS evidence: '+$outputFile)
    Write-Output 'Inspect dns_criteria_met and inconclusive counts. This is not browser or Windows acceptance.'
} finally {
    Pop-Location
}
