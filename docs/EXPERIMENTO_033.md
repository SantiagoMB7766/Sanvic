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
Las mediciones se publican en la PR; no atribuir mejora de webcam
física hasta que Santiago repita la prueba. No cerrar O03.
