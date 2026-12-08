# Run from any location with the repository's Windows virtual environment.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = Join-Path $root '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-Error 'Missing Windows .venv; see docs/WEBCAM_DEMO.md.'
    exit 1
}
& $python (Join-Path $PSScriptRoot 'run_demo.py') @args
exit $LASTEXITCODE
