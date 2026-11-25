param([string]$HostAddress='127.0.0.1',[ValidateRange(1,65535)][int]$Port=8000,[string]$TlsCert='',[string]$TlsKey='',[switch]$AllowLan)
$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Missing .venv. Run scripts\setup.ps1 first." }
Push-Location -LiteralPath $projectRoot
try {
    $arguments=@('-m','uvicorn','server.app.main:app','--host',$HostAddress,'--port',"$Port",'--no-proxy-headers')
    if ($TlsCert -or $TlsKey) {
        if (-not $TlsCert -or -not $TlsKey) { throw 'Both -TlsCert and -TlsKey are required.' }
        $certPath=(Resolve-Path -LiteralPath $TlsCert).Path
        $keyPath=(Resolve-Path -LiteralPath $TlsKey).Path
        $tlsVersion=& $python -c 'import ssl; print(int(ssl.PROTOCOL_TLS_SERVER))'
        $arguments+=@('--ssl-certfile',$certPath,'--ssl-keyfile',$keyPath,'--ssl-version',"$tlsVersion")
    }
    if ($AllowLan) {
        if (-not $TlsCert) { throw 'LAN requires TLS certificate/key.' }
        $env:OGK_LOOPBACK_ONLY='0'
        $env:OGK_REQUIRE_ENROLLED_DEVICES='1'
    } else {
        if ($HostAddress -notin @('127.0.0.1','localhost','::1')) { throw 'Use -AllowLan with TLS for non-loopback binding.' }
        $env:OGK_LOOPBACK_ONLY='1'
        $env:OGK_REQUIRE_ENROLLED_DEVICES='0'
    }
    & $python @arguments
    exit $LASTEXITCODE
} finally {
    Pop-Location
}

