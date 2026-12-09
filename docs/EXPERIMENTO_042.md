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

Pruebas: `python -m pytest -q tests/test_preview_latency_experiment.py`. La prueba sin modelo usa la CLI real y la fuente sintética; no demuestra rendimiento neuronal. Resultados del perfil con los dos pesos aprobados a continuación.

## Resultados — 9 de diciembre de 2026

[Run 48264200695, job 148165344343](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48264200695), receta aislada `d596058`, checkout exacto `6de6a2fef758cc16870520c2bfedec1f4483e9d8`. Linux x86_64, CPython 3.12.16, OpenCV 4.14.0, NumPy 2.5.5, 1 hilo OpenCV solicitado y reportado, OpenCL desactivado; entorno fijado por lock. SHA-256 de ambos ONNX comprobados antes de cargar; 12 pruebas focales, pip check, Ruff y CLI sintética correctos. La primera receta no llegó a ejecutar jobs por un error YAML al usar una opción con dos puntos; se corrigió en la rama runner, nunca en main. No se integra ese workflow.

Tres procesos por condición, orden alterno, STOP de 4 s: 100 frames en cada proceso, cuatro inferencias en cada proceso con red, cuatro detecciones por proceso YOLOX y cero con NanoDet. Valores de latencia: mediana de la estadística por proceso, en ms.

| Condición | p95 todos | p99 todos | p50 inferidos | p95 no inferidos | CPU de CLI (s) | RSS pico (rango, MiB) | Detecciones por proceso |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Sin modelo | 1,130 | 2,489 | — | 1,130 | 0,2547 | 111,96–112,04 | 0 |
| YOLOX cajas | 1,033 | 471,870 | 470,368 | 0,849 | 2,0884 | 375,64–375,77 | 4 |
| YOLOX equilibrado | 1,077 | 474,240 | 473,336 | 1,033 | 2,1016 | 376,71–376,78 | 4 |
| NanoDet equilibrado | 0,934 | 74,785 | 74,571 | 0,755 | 0,4745 | 145,84–145,94 | 0 |

| Mediana de p50 sobre frames inferidos (ms) | YOLOX cajas | YOLOX equilibrado | NanoDet equilibrado |
| --- | ---: | ---: | ---: |
| Detector inclusivo | 469,247 | 469,376 | 73,598 |
| Preparación | 3,266 | 3,962 | 3,287 |
| Decodificación | 1,336 | 1,352 | 0,789 |
| Residual del detector (no forward puro) | 464,478 | 464,072 | 69,425 |
| Overlay inclusivo | 0,183 | 3,080 | 0,090 |

La red y las operaciones nativas no desglosadas dominan la latencia en los frames admitidos. Un p95 global de ~1 ms es compatible con p99 de ~474 ms porque solo 4% de frames pasan por la red. No confundir esas estadísticas ni sumar medianas de fases inclusivas. NanoDet es más barato en esta escena pero no produjo detecciones; no sustituir YOLOX ni atribuirle equivalencia de calidad. La GUI simulada y la generación sintética no miden captura, pantalla, FPS físico ni latencia sensor-pantalla. Tampoco es una medida de energía ni de RSS de cada componente.

Siguiente paso: proponer a Miguel una arquitectura de presentación no bloqueante con cola de trabajo acotada y semántica explícita de omisiones/antigüedad, o medir perfiles de ejecución nativa/hilos antes de cambiar el runtime. Mantener el contrato actual y el modelo por defecto hasta acuerdo y evaluación representativa. Validación física y O03 pendientes.
