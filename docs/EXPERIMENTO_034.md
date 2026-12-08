# Experimento 034 — perfil visual balanceado

Corrección de estabilización tras segunda prueba física: el usuario informó
menor lag y escasez de siluetas con 64 px. El perfil balanceado prioriza
personas (96 px) sin superar dos intentos por inferencia; otros objetos
usan 64 px o cajas. No altera modelo, clases, scores ni cadencia. El
presupuesto máximo de píxeles es 18.432 frente a 36.864 estándar; no
implica la misma reducción de CPU o FPS. Sigue siendo GrabCut, no una
máscara neuronal.

Reproducir con el lock y `python docs/experiments/034-preview-balanced.py`
desde el checkout instalado. Escena sintética de dos distractores y dos
figuras; siete repeticiones de 30 llamadas, un hilo, orden alterno.
Comparar índices con contorno y CPU del cálculo, no rendimiento de
captura, detección, precisión humana ni energía. Las medidas se conservan
en la PR/runner. Prueba física de la revisión pendiente.
