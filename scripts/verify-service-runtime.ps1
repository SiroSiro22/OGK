param([string]$Destination='')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'service-runtime.ps1')
if (-not $Destination) { $Destination=Join-Path $projectRoot ('.local\runtime-check-'+[Guid]::NewGuid().ToString('N')) }
New-OGKRuntime -SourcePython (Join-Path $projectRoot '.venv\Scripts\python.exe') -Destination $Destination -Requirements (Join-Path $projectRoot 'requirements.txt') -PipConfig (Join-Path $projectRoot 'pip.ini')
Write-Host "Runtime verified at $Destination. No service, ACL, DNS or firewall changes were made."
