@echo off
setlocal DisableDelayedExpansion
title Sanvic - Webcam con cajas estables
set "SANVIC_PREVIEW_ROOT=%~dp0"
powershell.exe -NoLogo -NoProfile -Command "& { $ErrorActionPreference = 'Stop'; try { $root = $env:SANVIC_PREVIEW_ROOT; $base = Join-Path $env:LOCALAPPDATA 'Sanvic'; $cache = Join-Path $base 'webcam-preparada.txt'; if (!(Test-Path -LiteralPath $cache -PathType Leaf)) { throw 'No encuentro la preparacion anterior. Ejecuta primero el lanzador original que ya te funcionaba.' }; $previous = (Get-Content -LiteralPath $cache -Raw).Trim(); if (!$previous) { throw 'La ruta de la preparacion anterior esta vacia.' }; $python = Join-Path $previous '.venv\Scripts\python.exe'; $model = Join-Path $previous 'models\public\yolox_s.onnx'; $launcher = Join-Path $root 'runtime\launch_webcam.py'; if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'No encuentro el Python de la preparacion anterior. Abre primero el lanzador original.' }; if (!(Test-Path -LiteralPath $model -PathType Leaf)) { throw 'No encuentro el modelo local de la preparacion anterior.' }; if (!(Test-Path -LiteralPath $launcher -PathType Leaf)) { throw 'Extrae TODO el ZIP en una carpeta antes de abrir Probar-Sanvic.cmd.' }; Write-Host 'Abriendo Sanvic con cajas estables. Pulsa Q en la imagen para cerrar.'; Write-Host 'La IA mantiene el limite de una inferencia por segundo. No se graban imagenes.'; & $python $launcher --source webcam --model $model --seconds 3600 --preview --preview-hold-seconds 1.5; if ($LASTEXITCODE -ne 0) { throw 'Sanvic termino con un error. Copia las ultimas lineas de esta ventana.' }; } catch { Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red; exit 1; } }"
set "SANVIC_RESULT=%ERRORLEVEL%"
echo.
echo Sanvic ha terminado. Si hubo un error, copia las ultimas lineas.
pause
exit /b %SANVIC_RESULT%
