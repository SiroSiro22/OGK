$ErrorActionPreference='Stop'
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run in elevated PowerShell.' }
$service=Get-Service OGKLabAgent -ErrorAction SilentlyContinue
if ($service) {
    if ($service.Status -ne 'Stopped') { Stop-Service OGKLabAgent; $service.WaitForStatus('Stopped',[TimeSpan]::FromSeconds(30)) }
    & sc.exe delete OGKLabAgent
    if ($LASTEXITCODE -ne 0) { throw 'SCM removal failed.' }
}
Write-Host 'OGK service removed. ProgramData\OGKLab data/DPAPI keys and ProgramFiles\OGKLab runtime were preserved for review and recovery.'
Write-Host 'Restore any manually changed DNS adapter configuration before closing the lab.'
