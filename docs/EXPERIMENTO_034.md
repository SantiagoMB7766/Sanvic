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

## Resultados Windows

[Run 48172961539](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48172961539), OpenCV 4.14, un hilo, 154 pruebas focales, Ruff y pip check aprobados.

| Perfil | CPU mediana (ms) | Contornos observados |
| --- | ---: | --- |
| Estándar | 11,458 | 4 (2 personas, 2 distractores) |
| Rápido | 2,083 | 2 distractores |
| Equilibrado | 6,250 | 2 personas |

Reducción del 45,5 % frente al estándar en esta escena; aumento frente al rápido.
[Run 48173298860](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48173298860): YOLOX real verificado por hash, vídeo sintético STOP de 4 s y GUI simulada. Cada perfil renderizó 100 frames, realizó 4 inferencias y obtuvo 4 detecciones. Máximo tiempo por frame 0,5210/0,5224/0,5259 s (estándar/rápido/equilibrado), una ejecución por perfil. No es una comparación estadística ni una prueba de webcam física. Inferencia síncrona pendiente de optimización.
