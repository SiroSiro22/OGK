param(
    [Parameter(Mandatory=$true)][string]$ChildWindowsUser,
    [ValidatePattern('^([A-Z2-9]{8})?$')][string]$PairCode='',
    [string]$ServerUrl='http://127.0.0.1:8000',
    [string]$TlsCaFile='',
    [string]$TlsPin='',
    [ValidateRange(1024,65535)][int]$IpcPort=18765,
    [switch]$EnableWindowsEnforcement,
    [switch]$EnableApplicationEnforcement,
    [switch]$EnableDnsProxy,
    [string]$DnsUpstream=''
)
$ErrorActionPreference='Stop'
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run this installer in an elevated PowerShell on the authorized lab machine.' }
$projectRoot=Split-Path -Parent $PSScriptRoot
$sourcePython=Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $sourcePython)) { throw 'Run scripts\setup.ps1 first.' }
$targetAccount=New-Object Security.Principal.NTAccount($ChildWindowsUser)
$targetSid=$targetAccount.Translate([Security.Principal.SecurityIdentifier])
if ($targetSid.Value -in @('S-1-5-18','S-1-5-19','S-1-5-20')) { throw 'Select a non-administrator interactive lab account.' }
$admins=Get-LocalGroupMember -SID 'S-1-5-32-544'
if ($admins | Where-Object { $_.SID.Value -eq $targetSid.Value }) { throw 'The child account must not belong to Administrators.' }
$uri=[Uri]$ServerUrl
if ($uri.Scheme -notin @('http','https') -or $uri.UserInfo -or $uri.AbsolutePath -ne '/' -or $uri.Query -or $uri.Fragment) { throw 'Use a bare HTTP(S) server URL.' }
if ($uri.Scheme -eq 'http' -and $uri.Host -notin @('127.0.0.1','localhost','::1')) { throw 'LAN requires HTTPS.' }
if ($uri.Scheme -eq 'https' -and $TlsPin -notmatch '^[a-fA-F0-9]{64}$') { throw 'HTTPS requires the verified SHA-256 pin.' }
if ($EnableDnsProxy -and -not $DnsUpstream) { throw 'Set -DnsUpstream to the approved IPv4 resolver.' }
$resolvedCa=''
if ($TlsCaFile) {
    $resolvedCa=(Resolve-Path -LiteralPath $TlsCaFile).Path
    if (-not (Test-Path -LiteralPath $resolvedCa -PathType Leaf)) { throw 'TLS CA must be a certificate file.' }
}
if ($EnableDnsProxy) {
    $upstreamAddress=$null
    if (-not [Net.IPAddress]::TryParse($DnsUpstream,[ref]$upstreamAddress) -or $upstreamAddress.AddressFamily -ne [Net.Sockets.AddressFamily]::InterNetwork -or [Net.IPAddress]::IsLoopback($upstreamAddress) -or $upstreamAddress.Equals([Net.IPAddress]::Any)) { throw 'DNS upstream must be a non-loopback IPv4 address.' }
}
$codeRoot=Join-Path $env:ProgramFiles 'OGKLab'
$dataRoot=Join-Path $env:ProgramData 'OGKLab'
# Never merge an existing installation, replace DPAPI keys or reuse user cache.
if ((Test-Path -LiteralPath $codeRoot) -or (Test-Path -LiteralPath $dataRoot) -or (Get-Service OGKLabAgent -ErrorAction SilentlyContinue)) { throw 'OGKLab already exists. Follow report\windows-service.md for maintenance; no files were overwritten.' }
$portProbe=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$IpcPort)
try { $portProbe.Start() } catch { throw 'IPC port is unavailable. Choose a free -IpcPort before installing.' } finally { $portProbe.Stop() }
function Set-OGKAcl([string]$Path,[bool]$UiRead=$false,[bool]$AllUsersRead=$false) {
    $acl=Get-Acl -LiteralPath $Path
    $acl.SetAccessRuleProtection($true,$false)
    foreach ($rule in @($acl.Access)) { [void]$acl.RemoveAccessRuleSpecific($rule) }
    $inherit=[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit'
    foreach ($sidText in @('S-1-5-18','S-1-5-32-544')) {
        $sid=New-Object Security.Principal.SecurityIdentifier($sidText)
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($sid,'FullControl',$inherit,'None','Allow')))
    }
    if ($UiRead) { $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($targetSid,'ReadAndExecute',$inherit,'None','Allow'))) }
    if ($AllUsersRead) {
        $sid=New-Object Security.Principal.SecurityIdentifier('S-1-5-32-545')
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($sid,'ReadAndExecute',$inherit,'None','Allow')))
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}
New-Item -ItemType Directory -Path $codeRoot,$dataRoot | Out-Null
Set-OGKAcl $codeRoot $false $true
Set-OGKAcl $dataRoot
$uiRoot=Join-Path $dataRoot 'ui'
New-Item -ItemType Directory -Path $uiRoot | Out-Null
Set-OGKAcl $uiRoot $true
$runtime=Join-Path $codeRoot 'runtime'
Copy-Item -LiteralPath (Join-Path $projectRoot 'requirements.txt') -Destination $codeRoot
. (Join-Path $PSScriptRoot 'service-runtime.ps1')
New-OGKRuntime -SourcePython $sourcePython -Destination $runtime -Requirements (Join-Path $codeRoot 'requirements.txt') -PipConfig (Join-Path $projectRoot 'pip.ini')
$servicePython=Join-Path $runtime 'python.exe'
$agentRoot=Join-Path $codeRoot 'Agent'
New-Item -ItemType Directory -Path $agentRoot | Out-Null
foreach ($name in @('ogk_agent','tray')) { Copy-Item -LiteralPath (Join-Path $projectRoot "Agent\$name") -Destination $agentRoot -Recurse }
Copy-Item -LiteralPath (Join-Path $projectRoot 'shared') -Destination $codeRoot -Recurse
$ca=''
if ($resolvedCa) { $ca=Join-Path $dataRoot 'server.crt'; Copy-Item -LiteralPath $resolvedCa -Destination $ca }
$random=New-Object byte[] 48
$rng=[Security.Cryptography.RandomNumberGenerator]::Create()
try { $rng.GetBytes($random) } finally { $rng.Dispose() }
$ipcToken=[Convert]::ToBase64String($random)
if (-not $PairCode) {
    Write-Host 'Runtime is ready. Create a fresh pairing code on the parent dashboard now (10-minute validity).'
    do {
        $PairCode=(Read-Host 'New 8-character pairing code').Trim().ToUpperInvariant()
        if ($PairCode -notmatch '^[A-Z2-9]{8}$') { Write-Warning 'Enter exactly 8 letters/digits from the dashboard.' }
    } while ($PairCode -notmatch '^[A-Z2-9]{8}$')
}
$PairCode=$PairCode.ToUpperInvariant()
$settings=@{server_url=$ServerUrl;tls_ca_file=$ca;tls_pin=$TlsPin;child_windows_user=$ChildWindowsUser;ipc_token=$ipcToken;port=$IpcPort;pair_code=$PairCode;enforcement_enabled=[bool]$EnableWindowsEnforcement;application_enforcement=[bool]$EnableApplicationEnforcement;dns_enabled=[bool]$EnableDnsProxy;dns_upstream=$DnsUpstream}
$settings | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $dataRoot 'service.json') -Encoding UTF8
@{server_url=$ServerUrl;token=$ipcToken;port=$IpcPort} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $uiRoot 'client.json') -Encoding UTF8
@'
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'Agent'))
from ogk_agent.windows_service import main
main()
'@ | Set-Content -LiteralPath (Join-Path $codeRoot 'service-host.py') -Encoding ASCII
$binary='"'+$servicePython+'" -X utf8 -I "'+(Join-Path $codeRoot 'service-host.py')+'"'
New-Service -Name OGKLabAgent -BinaryPathName $binary -StartupType Manual -DisplayName 'OGK Lab Agent (visible tray required)' -Description 'Visible OGK lab agent. No collection without the interactive tray. Removable using uninstall-service.ps1.' | Out-Null
& sc.exe failure OGKLabAgent reset= 86400 actions= restart/60000/restart/60000/none/0
if ($LASTEXITCODE -ne 0) { throw 'SCM recovery configuration failed.' }
& sc.exe failureflag OGKLabAgent 1
if ($LASTEXITCODE -ne 0) { throw 'SCM failure flag configuration failed.' }
Write-Host 'Installed, NOT started. Open run-service-ui.ps1 as the child lab account, then Start-Service OGKLabAgent as administrator.'
Write-Host 'Do not run the foreground Agent at the same time. See report\windows-service.md.'
