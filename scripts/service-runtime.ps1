# Shared by the installer and the non-installing runtime verification command.
function New-OGKRuntime([string]$SourcePython,[string]$Destination,[string]$Requirements,[string]$PipConfig) {
    if (Test-Path -LiteralPath $Destination) { throw 'Runtime destination already exists; nothing was overwritten.' }
    $baseRoot= & $SourcePython -I -c 'import sys; print(sys.base_prefix)'
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $baseRoot 'python.exe'))) { throw 'Cannot locate base Python runtime.' }
    New-Item -ItemType Directory -Path $Destination | Out-Null
    foreach ($name in @('python.exe','pythonw.exe','DLLs','tcl')) { Copy-Item -LiteralPath (Join-Path $baseRoot $name) -Destination $Destination -Recurse }
    if (Test-Path -LiteralPath (Join-Path $baseRoot 'LICENSE.txt')) { Copy-Item -LiteralPath (Join-Path $baseRoot 'LICENSE.txt') -Destination $Destination }
    $runtimeLib=Join-Path $Destination 'Lib'
    New-Item -ItemType Directory -Path $runtimeLib | Out-Null
    Get-ChildItem -LiteralPath (Join-Path $baseRoot 'Lib') | Where-Object { $_.Name -ne 'site-packages' } | Copy-Item -Destination $runtimeLib -Recurse
    Get-ChildItem -LiteralPath $baseRoot -Filter '*.dll' | Copy-Item -Destination $Destination
    $python=Join-Path $Destination 'python.exe'
    # SCM must host the real interpreter, not a venv redirector that spawns a child.
    & $python -X utf8 -I -m ensurepip --upgrade
    if ($LASTEXITCODE -ne 0) { throw 'Runtime pip setup failed.' }
    $previousPipConfig=$env:PIP_CONFIG_FILE
    $env:PIP_CONFIG_FILE=$PipConfig
    try {
        & $python -X utf8 -I -m pip install --quiet --no-warn-script-location -r $Requirements
        if ($LASTEXITCODE -ne 0) { throw 'Runtime dependency installation failed.' }
    } finally { $env:PIP_CONFIG_FILE=$previousPipConfig }
    & $python -X utf8 -I (Join-Path $PSScriptRoot 'runtime-smoke.py')
    if ($LASTEXITCODE -ne 0) { throw 'Runtime native dependency verification failed.' }
}
