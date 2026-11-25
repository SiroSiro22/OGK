$ErrorActionPreference='Stop'
$root=Join-Path $env:ProgramFiles 'OGKLab'
$python=Join-Path $root 'runtime\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Install OGK lab service first; see report\windows-service.md.' }
# -I ignores user PYTHONPATH; use an explicit protected launcher path.
& $python -X utf8 -I (Join-Path $root 'Agent\tray\service_launcher.py')
exit $LASTEXITCODE
