param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Z2-9]{8}$')][string]$Code,[string]$ServerUrl='http://127.0.0.1:8000',[string]$TlsCaFile='',[string]$TlsPin='')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Missing .venv. Run scripts\setup.ps1 first.' }
$env:PYTHONUTF8='1'
$env:OGK_SERVER_URL=$ServerUrl
if ($TlsCaFile) { $env:OGK_TLS_CA_FILE=(Resolve-Path -LiteralPath $TlsCaFile).Path }
if ($TlsPin) { $env:OGK_TLS_CERT_SHA256=$TlsPin }
Push-Location -LiteralPath (Join-Path $projectRoot 'Agent')
try {
    & $python -m ogk_agent.main --pair-code $Code
    exit $LASTEXITCODE
} finally { Pop-Location }
