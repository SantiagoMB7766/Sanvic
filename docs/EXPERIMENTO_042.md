# Experimento 042 — perfil por etapas de la demo sintética

Objetivo: localizar el coste de los fotogramas con y sin inferencia antes de proponer cambios de ejecución. El [Exp.034](EXPERIMENTO_034.md) observó picos de unos 0,52 s por frame con YOLOX y GUI simulada, una única ejecución por perfil. Este experimento instrumenta la CLI real en un proceso desechable, sin modificarla. No abre la cámara ni guarda imágenes.

## Reproducción

Instalar con el lock y preparar explícitamente el export local verificado según [DETECTORES](DETECTORES.md) y [NANODET](NANODET.md). Desde la raíz, en procesos separados:

```bash
python docs/experiments/042-preview-latency.py --seconds 4
python docs/experiments/042-preview-latency.py --seconds 4 --model models/public/yolox_s.onnx --profile boxes
python docs/experiments/042-preview-latency.py --seconds 4 --model models/public/yolox_s.onnx --profile balanced
python docs/experiments/042-preview-latency.py --seconds 4 --model models/public/nanodet_m.onnx --detector nanodet --profile balanced
```

Predeclarar tres repeticiones por condición, orden alterno, mismo host, escena, cadencia de la CLI y un hilo OpenCV. Registrar JSON por proceso y comparar mediana de los p95/p99 y máximos por proceso, no juntar frames correlacionados como ensayos independientes. No cambiar modelo por una escena sintética. Se admite opcionalmente 2/4 hilos como experimento separado, sin cambiar defaults.

## Alcance de las medidas

- Fuente STOP sintética (generación, no lectura de cámara), GUI simulada sin latencia física de pantalla. El total por frame abarca desde la obtención de la siguiente entrada hasta la llamada simulada a waitKey; excluye parte de la contabilidad final de la CLI.
- Grupos separados para frames inferidos/no inferidos. Cuantiles de rango más cercano, número de muestras explícito; los tiempos de etapas ausentes no se imputan a cero. La primera inferencia fría está incluida; el tiempo de carga del modelo se registra aparte. Con muestras pequeñas p99 puede ser el máximo.
- Etapas inclusivas (session contiene detector, overlay contiene contours, detector contiene prepare/decode); no sumarlas. detector_other es un residual que incluye validación, setInput, forward nativo y sobrecoste de instrumentación, no un tiempo de forward medido directamente.
- Las métricas CPU/RSS del proceso y carga son las de la CLI; el pico RSS puede incluir fases anteriores. El reloj incluye instrumentación, no equivale a energía, FPS físicos, latencia sensor-pantalla o calidad real. Recuentos de instrumentación contrastados con CLI.

Pruebas: `python -m pytest -q tests/test_preview_latency_experiment.py`. La prueba sin modelo usa la CLI real y la fuente sintética; no demuestra rendimiento neuronal. Resultados de perfil con pesos aprobados pendientes hasta ejecutar la receta y conservar evidencia.
