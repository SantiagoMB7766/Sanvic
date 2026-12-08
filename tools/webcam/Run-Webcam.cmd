@echo off
setlocal DisableDelayedExpansion
set "PYTHON=%~dp0..\..\.venv\Scripts\python.exe"
if not exist "%~dp0run_demo.py" (
    echo Falta run_demo.py. Extrae TODO el ZIP de Sanvic, no solo este CMD.
    pause
    exit /b 1
)
if not exist "%PYTHON%" (
    echo Falta el entorno Windows. Ejecuta primero Prepare-Webcam.cmd de esta carpeta.
    pause
    exit /b 1
)
"%PYTHON%" "%~dp0run_demo.py" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
