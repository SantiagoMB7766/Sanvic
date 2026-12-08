@echo off
setlocal DisableDelayedExpansion
set "PYTHON=%~dp0..\..\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo Missing Windows .venv; see docs/WEBCAM_DEMO.md.
    pause
    exit /b 1
)
"%PYTHON%" "%~dp0run_demo.py" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
