@echo off
setlocal DisableDelayedExpansion
title Sanvic - Preparar webcam
pushd "%~dp0..\.."
if errorlevel 1 exit /b 1
if not exist "requirements-dev.lock" goto missing
if not exist "pyproject.toml" goto missing
if not exist "tools\webcam\run_demo.py" goto missing
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
)
set "PYTHON=%CD%\.venv\Scripts\python.exe"
"%PYTHON%" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)"
if errorlevel 1 (
    echo Se requiere Python 3.12. Usa una carpeta nueva si tu entorno es de otra version.
    goto failed
)
echo Instalando dependencias fijadas del repositorio...
"%PYTHON%" -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
if errorlevel 1 goto failed
"%PYTHON%" -m pip install --no-build-isolation --no-deps -e ".[test,quality,backend]"
if errorlevel 1 goto failed
"%PYTHON%" -m pip check
if errorlevel 1 goto failed
echo Preparando modelo local YOLOX-S y verificando SHA-256...
powershell.exe -NoLogo -NoProfile -Command "& { $ErrorActionPreference = 'Stop'; $p = Join-Path (Get-Location).Path 'models\public\yolox_s.onnx'; $expected = 'c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063'; if (Test-Path -LiteralPath $p) { if ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -ne $expected) { throw 'El modelo existente no coincide; no se ha sobrescrito.' }; return }; New-Item -ItemType Directory -Force (Split-Path -Parent $p) | Out-Null; $tmp = $p + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'; try { Invoke-WebRequest -UseBasicParsing -Uri 'https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox/object_detection_yolox_2022nov.onnx' -OutFile $tmp; if ((Get-FileHash -LiteralPath $tmp -Algorithm SHA256).Hash -ne $expected) { throw 'Hash del modelo descargado incorrecto.' }; Move-Item -LiteralPath $tmp -Destination $p -ErrorAction Stop } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue } } }"
if errorlevel 1 goto failed
"%PYTHON%" tools\webcam\run_demo.py --help
if errorlevel 1 goto failed
"%PYTHON%" -c "import cv2, numpy, sanvic.cli"
if errorlevel 1 goto failed
echo.
echo Preparacion terminada. Abre Run-Webcam.cmd para probar la camara.
set "RESULT=0"
goto finish
:missing
echo Faltan archivos del repositorio. Extrae TODO el ZIP, no solo el CMD.
:failed
echo No se ha completado la preparacion. Revisa el error anterior.
set "RESULT=1"
:finish
popd
if /i not "%~1"=="--no-pause" pause
exit /b %RESULT%
