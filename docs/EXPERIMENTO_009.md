# Experimento 009 — comparación aislada YOLOX-S / NanoDet

Ejecutado el 7 de diciembre de 2026. Objetivo: añadir un modelo menor verificable y medir el compromiso entre coste y calidad con entradas idénticas. No selecciona un modelo para vigilancia ni estima calidad general sobre vídeo real.

## Protocolo previo

Registrado en [issue #44](https://github.com/SantiagoMB7766/Sanvic/issues/44) antes de ejecutar. Grupos0/3/5 del corpus `drawn_validation_v1`, patrones negative/single/repeat, IDs ordenados: 9 casos de 100 frames a 25FPS, 900 frames anotados por proceso. Grupo0 es validation (300 frames); grupos3/5 son test (600). Son transformaciones relacionadas del mismo dibujo, ya utilizado en estudios anteriores; no constituyen test independiente de selección de modelos. Las cajas proceden de geometría del renderizador, nunca de predicciones.

Se mantienen motor raw, reset por hueco1s y admisión fija de máximo5FPS; mismos frames, imágenes/timestamps, referencias, admisiones y configuración por modelo. Score0.4, IoU evaluación0.5, NMS0.5, máximo50 cajas/top300. Los scores no están calibrados entre redes; se compara un punto operativo predefinido, no su mejor curva posible. Sin ajustar parámetros tras mirar test.

Tres repeticiones por modelo, orden YOLOX/Nano, Nano/YOLOX, YOLOX/Nano; un proceso nuevo y una carga por modelo/repetición. Un warmup cero640×640 se mide aparte. Presupuesto máximo200 intentos por proceso incluyendo warmup, timeout300s, un hilo OpenCV y variables BLAS/OMP/MKL a1, OpenCL desactivado. No se comparten forwards entre redes ni repeticiones. Pesos locales aprobados; no hay descargas durante el ensayo. La licencia/contrato exactos de NanoDet se verificaron antes de su descarga explícita de desarrollo; ver [NANODET.md](NANODET.md).

Se miden CPU/pared de carga, warmup, inferencia (preprocesado+forward+postprocesado) y pipeline completo (incluye render/hash/evaluación). Pared de proceso incluye además arranque. RSS es el pico nativo de vida del proceso aislado, incluido intérprete, bytes del modelo, DNN, frames y buffers; no es asignación exclusiva del modelo, payload ni un límite de memoria. No se midió energía. Solo se conserva vídeo durante el procesamiento de cada frame y los buffers acotados del motor.

## Resultados

Cada proceso realizó 153 forwards del corpus y1 warmup: 154/200 intentos; total924 intentos entre seis procesos. Ambos modelos recibieron exactamente las mismas admisiones. En cada modelo las tres repeticiones conservaron conteos, presencia y hashes de exports idénticos. El padre releyó/evaluó JSONL completos, cotejó métricas con el worker y comparó informes compatibles por partición; ningún fotograma omitido desaparece del denominador.

Medianas de tres procesos, para el corpus completo:

| Medida | YOLOX-S | NanoDet FP32 |
| --- | ---: | ---: |
| Archivo de pesos, bytes | 35.858.002 | 3.800.954 |
| CPU inferencia, s | 60.1796 | 10.1520 |
| Pared inferencia, s | 60.2017 | 10.1624 |
| CPU pipeline completo, s | 61.3402 | 11.3161 |
| Pared pipeline completo, s | 61.3622 | 11.3265 |
| RSS pico de proceso, MiB | 325.15 | 94.91 |
| TP / FP / FN por frame, 900 frames | 11 / 0 / 55 | 0 / 0 / 66 |
| Recall de cajas por frame | 0.1667 | 0 |
| Presencias con al menos un TP | 9/9 | 0/9 |

CPU de inferencia observada: YOLOX 59.7776–60.2347s; NanoDet 10.0216–10.2079s. RSS: YOLOX 340.930.560–341.045.248 bytes; NanoDet 99.467.264–99.557.376 bytes. Reducciones de mediana del83.13% y70.81%, respectivamente, para este hardware/entrada/punto operativo; no son ahorro energético ni garantía en otro equipo.

| Partición | Frames / cajas anotadas | YOLOX TP / FN | NanoDet TP / FN | Presencias observadas YOLOX / NanoDet |
| --- | ---: | ---: | ---: | ---: |
| validation | 300 / 18 | 3 / 15 | 0 / 18 | 3/3 / 0/3 |
| test | 600 / 48 | 8 / 40 | 0 / 48 | 6/6 / 0/6 |

Los dos modelos tienen0 FP aquí; precision YOLOX=1 solo describe estos11 aciertos. La precisión de NanoDet es indefinida (`null`) porque no emite cajas a este umbral; no es0 ni1. Su diferencia de precisión también queda `null`. El recall de presencia no es recall por frame: YOLOX observa todos los9 tramos, pero omite55 de66 cajas anotadas. Su primera detección tarda de media0.0933s de vídeo (máximo0.2s), condicionada a esos aciertos; NanoDet omite todos y su latencia queda indefinida. Esto no mide una alerta entregada al usuario.

## Reproducir e inspeccionar

Proporcionar ambos archivos aprobados según [DETECTORES.md](DETECTORES.md) y [NANODET.md](NANODET.md). Crear `reports/`, elegir un directorio nuevo:

```bash
python -m sanvic.model_comparison --output-dir reports/models-new --yolox models/public/yolox_s.onnx --nanodet models/public/nanodet_m.onnx --repetitions 3 --max-forwards 200
```

El padre escribe referencias all/validation/test, cada worker métricas y predicciones all/validation/test, y los informes por sesión de ambas particiones. Solo tras validar todo publica `experiment.json` y anuncia éxito. Un error puede dejar workers completos para diagnóstico, sin informe global completo; no hay transacción multidestino ante fallos de E/S. Los archivos existentes se rechazan. El timeout no constituye aislamiento de código nativo ni presupuesto de energía.

Datos numéricos, seis mediciones, metadatos/contratos, casos/índices, presencia, hashes y predicciones de una repetición por modelo en [009-results.json](experiments/009-results.json). Se compactan repeticiones con predicciones idénticas, sin repetirlas como nuevos datos de calidad. La huella del informe original permite cotejar su derivación. Código ejecutado, SHA-256 de los módulos `sanvic/*.py` ordenados según `_code_sha256`: `8cdfe76aba14e4f374233b198b11ca71ee62a29d756d8f27464bb915cb59d03d`.

Entorno: Linux x86_64, AMD EPYC 9V74, Python3.12.16, NumPy2.5.5, OpenCV4.14.0; versiones exactas registradas en el artefacto. Los tiempos dependen del host compartido; tres repeticiones muestran dispersión observada, no un intervalo de confianza poblacional. El ensayo no mide consumo energético, Windows, aceleradores, despliegue multicámara ni la máquina del usuario.

## Decisión y siguiente trabajo

NanoDet queda como opción experimental: su menor coste no compensa la pérdida total de detecciones en este punto operativo sintético. Se conserva YOLOX-S por defecto. El resultado no demuestra que NanoDet sea peor en escenas reales ni descarta otro umbral escogido en validación independiente; tampoco convierte este dibujo en una prueba de calidad general de YOLOX.

Siguiente entregable: auditoría local de un corpus externo anotado, con manifiesto de grupos/particiones, cobertura y soporte por clase antes de inferir, referencias independientes y rechazo de particiones incompatibles. Preparar después recreaciones consentidas y contextos diversos; no seguir afinando sobre este mismo test. La comprensión semántica y las incidencias con revisión humana siguen sin validar.
