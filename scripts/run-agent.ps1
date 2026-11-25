param([switch]$EnableWindowsEnforcement,[switch]$EnableApplicationEnforcement,[string]$ChildWindowsUser='',[switch]$EnableDnsProxy,[string]$DnsUpstream='',[ValidateRange(1,65535)][int]$DnsPort=53,[string]$ServerUrl='http://127.0.0.1:8000',[string]$TlsCaFile='',[string]$TlsPin='')
$ErrorActionPreference = "Stop"
$env:OGK_ENABLE_WINDOWS_ENFORCEMENT = "0"
if ($EnableWindowsEnforcement) { $env:OGK_ENABLE_WINDOWS_ENFORCEMENT = "1"; Write-Warning "Windows lock enabled on this authorized lab machine." }
$env:OGK_ENABLE_APPLICATION_ENFORCEMENT='0'
$env:OGK_ENABLE_DNS_PROXY='0'
if ($EnableDnsProxy) {
    if (-not $DnsUpstream) { throw 'Set -DnsUpstream to the approved lab DNS IPv4 address.' }
    $env:OGK_ENABLE_DNS_PROXY='1';$env:OGK_DNS_UPSTREAM=$DnsUpstream;$env:OGK_DNS_PORT="$DnsPort"
    Write-Warning "DNS lab proxy enabled on 127.0.0.1:$DnsPort. Adapter settings are not changed."
}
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
$env:OGK_SERVER_URL = $ServerUrl
if ($TlsCaFile) { $env:OGK_TLS_CA_FILE=(Resolve-Path -LiteralPath $TlsCaFile).Path }
if ($TlsPin) { $env:OGK_TLS_CERT_SHA256=$TlsPin }
$env:OGK_DEVICE_ID = "demo-device-001"
$env:OGK_DEVICE_TOKEN = "demo-device-token"
Push-Location -LiteralPath (Join-Path $projectRoot "agent")
try {
    & $python -m tray.main
    $agentExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $agentExitCode

