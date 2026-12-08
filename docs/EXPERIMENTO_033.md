# Experimento 033 — presupuesto rápido de contorno visual

8 de diciembre de 2026 · Santiago · #149/#150.

Santiago informó que la webcam Windows muestra la silueta pero pierde
fluidez. El cálculo de GrabCut y la inferencia son síncronos. El perfil
rápido reduce la dimensión máxima de la región de 96 a 64 px y el número
de intentos de cuatro a dos; el resto mantiene sus cajas. No modifica
el detector, las puntuaciones, la cadencia ni los contratos. La CLI
mantiene el estándar; solo la demo selecciona rápido por defecto.
La reducción del presupuesto máximo de píxeles de 36.864 a 8.192
(77,8%) no equivale a una reducción medida de latencia, memoria o energía.

Reproducción: desde raíz, `PYTHONPATH=. python docs/experiments/033-preview-fast.py`
(en PowerShell: `$env:PYTHONPATH='.'` y ejecutar el script con la venv).
Mismas escenas de una y cuatro elipses, siete repeticiones de 30
observaciones frescas, un hilo, orden alterno y calentamiento. CPU del
proceso, no captura, inferencia ni render. La IoU entre polígonos es
concordancia entre perfiles, no precisión frente a máscaras reales.
## Resultados de Windows

[Run 48166461929](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48166461929),
job 147832561002, candidato `d94d730`. Windows Server 2025,
Python 3.12.10, OpenCV 4.14.0, NumPy 2.5.5, un hilo, OpenCL desactivado.
148 pruebas focales y Ruff aprobados.

| Figuras | CPU estándar mediana (ms) | CPU rápida mediana (ms) | Reducción | Contornos estándar/rápido |
| --- | ---: | ---: | ---: | ---: |
| 1 | 3,646 | 1,563 | 57,1% | 1/1 |
| 4 | 13,542 | 2,604 | 80,8% | 4/2 |

IoU de los polígonos emparejados 0,961598. La segunda fila reduce también
el número de contornos; los restantes objetos conservan cajas. No mide
inferencia, FPS físicos, RSS ni energía. Las siete repeticiones se
conservan en el log. La PR #150 está integrada; #149 se cerró
administrativamente durante la pausa. Retest físico pendiente; no cerrar O03.
