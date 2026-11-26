param([ValidatePattern('^([A-Z2-9]{8})?$')][string]$PairCode='')
$ErrorActionPreference='Stop'
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run in elevated PowerShell.' }
$service=Get-Service OGKLabAgent -ErrorAction Stop
if ($service.Status -ne 'Stopped') { throw 'Stop OGKLabAgent before changing the pairing code.' }
$dataRoot=Join-Path $env:ProgramData 'OGKLab'
$config=Join-Path $dataRoot 'service.json'
if ((Get-Item -LiteralPath $dataRoot).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Service data root must not be a reparse point.' }
$acl=Get-Acl -LiteralPath $dataRoot
if (-not $acl.AreAccessRulesProtected) { throw 'Review service data ACL before updating credentials.' }
foreach ($rule in $acl.Access) {
    if ($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value -notin @('S-1-5-18','S-1-5-32-544')) { throw 'Service data must be accessible only to SYSTEM and Administrators.' }
}
$projectRoot=Split-Path -Parent $PSScriptRoot
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run scripts\setup.ps1 first.' }
if (-not $PairCode) { $PairCode=(Read-Host 'Fresh 8-character code from the parent dashboard').Trim().ToUpperInvariant() }
if ($PairCode -notmatch '^[A-Z2-9]{8}$') { throw 'Invalid pairing code format.' }
$service.Refresh()
if ($service.Status -ne 'Stopped') { throw 'Service started during preparation. Stop it and retry.' }
$PairCode | & $python -X utf8 -I (Join-Path $projectRoot 'Agent\ogk_agent\service_config.py') --config $config
if ($LASTEXITCODE -ne 0) { throw 'Pairing configuration was not updated.' }
Write-Host 'Open the lab tray, then Start-Service OGKLabAgent. The service is still stopped.'
