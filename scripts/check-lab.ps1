param([string]$OutputPath='')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$checks=[ordered]@{}
$checks.python=if (Test-Path -LiteralPath $python) { (& $python -I -c 'import platform; print(platform.python_version())') } else { 'not-installed' }
$memory=Get-CimInstance Win32_OperatingSystem
$checks.windows_caption=[string]$memory.Caption
$checks.windows_version=[string]$memory.Version
$checks.os_64bit=[Environment]::Is64BitOperatingSystem
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
$checks.current_process_elevated=$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$checks.ram_total_gb=[Math]::Round($memory.TotalVisibleMemorySize/1MB,2)
$checks.ram_available_gb=[Math]::Round($memory.FreePhysicalMemory/1MB,2)
$service=Get-Service OGKLabAgent -ErrorAction SilentlyContinue
$checks.service_status=if ($service) { [string]$service.Status } else { 'not-installed' }
$writeMask=[Security.AccessControl.FileSystemRights]::WriteData -bor [Security.AccessControl.FileSystemRights]::AppendData -bor [Security.AccessControl.FileSystemRights]::WriteAttributes -bor [Security.AccessControl.FileSystemRights]::WriteExtendedAttributes -bor [Security.AccessControl.FileSystemRights]::Delete -bor [Security.AccessControl.FileSystemRights]::ChangePermissions -bor [Security.AccessControl.FileSystemRights]::TakeOwnership
foreach ($entry in @(@('service_code',(Join-Path $env:ProgramFiles 'OGKLab')),@('service_data',(Join-Path $env:ProgramData 'OGKLab')))) {
    $name=$entry[0];$path=$entry[1]
    if (-not (Test-Path -LiteralPath $path)) { $checks[$name+'_acl']='not-installed';continue }
    try {
        $acl=Get-Acl -LiteralPath $path
        $unexpected=@($acl.Access | Where-Object {
            $_.AccessControlType -eq 'Allow' -and ($_.FileSystemRights -band $writeMask) -ne 0 -and $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value -notin @('S-1-5-18','S-1-5-32-544')
        })
        $checks[$name+'_acl']=if ($acl.AreAccessRulesProtected -and $unexpected.Count -eq 0) { 'expected-writers-only' } else { 'REVIEW-REQUIRED' }
    } catch { $checks[$name+'_acl']='not-readable-run-check-as-administrator' }
}
$checks.real_windows_acceptance='NOT-MEASURED: use report/test-plan.md; this check does not lock, terminate or change DNS.'
$json=$checks | ConvertTo-Json
if ($OutputPath) { $json | Set-Content -LiteralPath $OutputPath -Encoding UTF8 }
Write-Output $json
