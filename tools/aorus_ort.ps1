[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Trace,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{40}$')][string]$Revision,
    [switch]$Prepare
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
function Assert-NativeSuccess([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed ($LASTEXITCODE)" }
}
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$base = (Resolve-Path (Join-Path $Trace '.venv\Scripts\python.exe')).Path
$model = (Resolve-Path (Join-Path $Trace 'models\public\yolox_s.onnx')).Path
$hash = 'c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063'
if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash -ne $hash) { throw 'Wrong model' }
if ($env:PYTHONPATH -or $env:PYTHONHOME) { throw 'Start without PYTHONPATH/PYTHONHOME' }
Push-Location $root
try {
    $head = git rev-parse HEAD
    Assert-NativeSuccess 'Git revision'
    $changes = git status --porcelain --untracked-files=all
    Assert-NativeSuccess 'Git status'
    if ($head -ne $Revision -or $changes) { throw 'Expected pinned clean checkout' }
    & $base -c "import sys,struct,cv2,numpy; sys.exit(0 if sys.platform=='win32' and sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 and cv2.__version__=='4.14.0' and numpy.__version__=='2.5.5' else 1)"
    Assert-NativeSuccess 'Python / OpenCV / NumPy'
    & $base -m pip check
    Assert-NativeSuccess 'Base dependencies'
    $lab = Join-Path $env:LOCALAPPDATA 'Sanvic-ORT-122'
    $null = New-Item -ItemType Directory -Force -Path $lab
    $sandbox = Join-Path $lab 'env'
    $python = Join-Path $sandbox 'Scripts\python.exe'
    $hasOrt = & $base -c "import importlib.util; print(int(importlib.util.find_spec('onnxruntime') is not None))"
    Assert-NativeSuccess 'ORT inventory'
    if ($hasOrt -eq '1') {
        $python = $base
    } elseif ($Prepare -and !(Test-Path -LiteralPath $sandbox)) {
        & $base -m venv $sandbox
        Assert-NativeSuccess 'Create lab'
        $site = (Resolve-Path (Join-Path $Trace '.venv\Lib\site-packages')).Path
        & $python -c "import pathlib,sys,sysconfig; pathlib.Path(sysconfig.get_path('purelib'),'sanvic_base.pth').write_text(sys.argv[1]+'\n', encoding='locale')" $site
        Assert-NativeSuccess 'Reuse base packages'
        $wheel = 'https://files.pythonhosted.org/packages/48/9e/f95af15627c8b9f866f2e372e467a9f1e14e7ebec224ed4b8e71ce970c81/onnxruntime_gpu-1.22.0-cp312-cp312-win_amd64.whl#sha256=89cfd71e1ba17a4668e8770e344f22cde64bfd70b2ad3d03b8a390d4414b5995'
        & $python -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: --disable-pip-version-check $wheel
        Assert-NativeSuccess 'Install hashed ORT wheel and Python prerequisites'
    } elseif (!(Test-Path -LiteralPath $python)) {
        $python = $base
    }
    if ($python -ne $base) {
        $site = (Resolve-Path (Join-Path $Trace '.venv\Lib\site-packages')).Path
        $link = Join-Path $sandbox 'Lib\site-packages\sanvic_base.pth'
        if (!(Test-Path -LiteralPath $link) -or (Get-Content -LiteralPath $link -Raw).Trim() -ne $site) {
            throw 'The existing lab does not reference this Trace environment'
        }
    }
    & $python -m pip check
    Assert-NativeSuccess 'Lab dependencies'
    & $python -m tools.detector_ort_bench $model $Revision $lab
    Assert-NativeSuccess 'ORT diagnostic'
} finally {
    Pop-Location
}
