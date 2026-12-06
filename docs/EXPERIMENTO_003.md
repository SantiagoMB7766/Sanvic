# Experimento 003 — Cadencia, omisiones y coste

## Pregunta y método

Medir qué observaciones se pierden al limitar la red a 1 inferencia/s de presupuesto frente a 5, conservando el mismo motor ligero. Ensayo del 6 de diciembre de 2026, base main `84c6b72c180651fa984e6fd3117442d54fe7fdbe`, tarea #32. Se ejecutó el módulo reproducible `sanvic.cadence_experiment` con el modelo local aprobado. No se descargaron pesos ni se cambiaron valores por defecto.

Cuatro variantes del mismo dibujo de STOP: fondo vacío, aparición breve, desplazamiento horizontal sinusoidal de hasta 64 píxeles y señal estática. Cada variante dura 2 s a 25 FPS, 640 × 640. Hay 200 frames anotados, incluidos los vacíos, y 105 instancias de señal por frame (50 estáticas, 50 desplazadas y 5 breves). Son variantes correlacionadas de una familia de dibujo, no cuatro muestras poblacionales independientes.

Las cajas se calculan desde los vértices del octágono y su contorno de 10 píxeles, sin consultar predicciones. Cubren la cara de la señal y excluyen el poste. La caja estática semiabierta es (148,108,492,452) en píxeles. La aparición breve ocupa los frames 18–22, intervalo [0.72,0.92) s. Las pruebas comparan estas referencias contra límites de píxeles rojos/blancos renderizados.

Se exportaron todas las inferencias, aunque el informe visual retuviese solo la última. Se concatenaron los exports completos por sesión y se evaluaron todas las anotaciones, con predicciones vacías en frames omitidos. Se utilizó el comparador de informes existente, partición declarada `test`, score 0.4 e IoU 0.5. Esa etiqueta de partición no acredita un test representativo ni ausencia de contaminación del preentrenamiento.

Tres repeticiones por modo, con procesos nuevos por escena. Orden de modos: 1/5, 5/1, 1/5; dentro de cada modo, background/brief/moving/static. El orden alternado reduce un sesgo sistemático de arranque, sin eliminar cachés del sistema ni variaciones de carga. No se ejecutó otra batería de pruebas de CPU en paralelo; no se controla toda la carga del host.

## Configuración y trazabilidad

| Elemento | Valor |
| --- | --- |
| Entorno | Linux x86_64 virtualizado del ejecutor; no es el ordenador del usuario |
| CPU informada | AMD EPYC 9V74 80-Core Processor; 9 CPU lógicas/afinidad visibles, cuota efectiva no verificada |
| Versiones | Python 3.12.16; NumPy 2.5.5; OpenCV 4.14.0; Sanvic 0.1.0a1 |
| Detector | YOLOX-S de OpenCV Zoo, CPU, entrada 640 × 640; 1 hilo OpenCV y OpenCL desactivado |
| Modelo | 35.858.002 bytes; SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063` |
| Motor ligero | Idle/activo 2/10 FPS, umbral de cambio 0.004, quietud 1.5 s, 320 × 320, JPEG 70, búfer 10 s / 8 MiB |
| Decodificación | Score 0.4, NMS IoU 0.5, preselección 300, hasta 50 objetos/frame |
| Retención de informe | 1 frame inferido; export JSONL completo independiente |

SHA-256 de referencia: `57fcd2d07c21595541a84798969533ad24443dca9270d99a999d772a02d705a6`. Huella de código: `c2382b5fc1dd1b13a52bb25e23d198d6af18c7e3977bc5743d05b5ec603f1736`, calculada concatenando, en orden, ruta relativa `sanvic/*.py`, byte nulo, contenido y byte nulo. El controlador comprueba la huella al principio y al final, y valida fuente/presupuesto devueltos por los procesos y consistencia de versiones/configuración.

[003-results.json](experiments/003-results.json) conserva el informe del ensayo final más las filas por sesión de cada repetición. Incluye tiempos individuales, configuración, hashes y comparaciones; no imágenes, pesos ni rutas privadas. Hubo un ensayo preliminar antes de añadir la comprobación de fuente/presupuesto; los números siguientes corresponden exclusivamente a la repetición final del experimento completo con la huella indicada.

## Observaciones de objetos

Los conteos fueron idénticos en las tres repeticiones de cada modo. No se suman los mismos objetos tres veces para estimar calidad.

| Presupuesto | Frames inferidos / 200 | TP | FP | FN | Precisión por frame | Recall por frame | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 FPS | 8 | 4 | 0 | 101 | 1.0 | 0.038095 | 0.073394 |
| 5 FPS | 25 | 14 | 0 | 91 | 1.0 | 0.133333 | 0.235294 |

| Variante | Inferidos 1 / 5 FPS | TP 1 / 5 FPS | FN 1 / 5 FPS |
| --- | --- | --- | --- |
| Fondo | 2 / 4 | 0 / 0 | 0 / 0 |
| Aparición breve | 2 / 8 | 0 / 1 | 5 / 4 |
| Desplazamiento | 2 / 9 | 2 / 9 | 48 / 41 |
| Estática | 2 / 4 | 2 / 4 | 48 / 46 |

Con presupuesto 1 FPS no se ejecutó la red mientras la señal breve estaba presente. Con 5 FPS se detectó en uno de esos frames. Es una observación reproducible de esta fase/duración; no una estimación de recall de eventos rápidos en cámaras reales.

El modo 5 no fuerza 5 inferencias/s en quietud: la selección ligera limita las variantes estática/fondo a cuatro inferencias en dos segundos. El presupuesto neuronal es un máximo adicional sobre las muestras del motor.

La precisión 1.0 describe las pocas detecciones del mismo dibujo en estas escenas. No demuestra una precisión real del 100 %. Los FN de una señal estática repetida miden cobertura por frame; ver la señal dos veces no implica haber omitido 48 acontecimientos distintos. Hace falta evaluar también presencia observable y latencia con una definición temporal propia antes de juzgar la utilidad de alertas.

## Coste observado

Cada valor suma las cuatro escenas (8 s de vídeo). Pared y CPU del motor incluyen primer forward, generación/procesado de frames y escritura del export, pero excluyen importaciones y carga/hash del modelo. El tiempo de proceso medido por el padre incluye esos costes, la serialización y el arranque de los cuatro procesos. Los tiempos internos de CLI se redondean a cuatro decimales antes de sumarse.

| Presupuesto | CPU mediana [mín, máx] s | Pared del motor mediana [mín, máx] s | Pared de procesos mediana [mín, máx] s |
| --- | --- | --- | --- |
| 1 FPS | 3.9562 [3.8828, 4.4392] | 3.9579 [3.8921, 4.4448] | 5.0077 [4.7760, 5.7161] |
| 5 FPS | 10.7760 [10.5599, 10.9502] | 10.7870 [10.5666, 10.9663] | 11.7596 [11.5858, 11.9593] |

Son medianas/rangos descriptivos de tres repeticiones, no intervalos de confianza. Pasar de 8 a 25 forwards elevó la CPU mediana aproximadamente 2.72 veces y captó la aparición breve. No se ha medido energía ni RSS de la red, no se ha comparado un modelo menor ni se ha probado funcionamiento en tiempo real o multicámara.

## Reproducir y continuar

Proporcionar explícitamente el modelo documentado en DETECTORES.md y crear `reports/`. El directorio de cada experimento debe ser nuevo:

```bash
python -m sanvic.cadence_experiment --model models/public/yolox_s.onnx --output-dir reports/cadence-run --repeats 3
```

Se generan referencias, métricas/exports por escena, informes completos por sesión, diferencias por repetición y `experiment.json`. No se publica ese último archivo si hay fallos; quedan diagnósticos parciales en el directorio, sin tratarlos como resultados completos. Cada proceso tiene un timeout de 120 s; el número de repeticiones se limita a 1–5. Las pruebas normales usan dobles y no descargan pesos; el ensayo observado anterior se ejecutó con el modelo real.

Se mantiene el presupuesto por defecto de 1 FPS. Siguiente entregable: ensayar una ráfaga neuronal acotada al inicio de cambio visual, con límite total y enfriamiento, comparada con estos presupuestos sobre los mismos frames. Antes de adoptarla, medir omisiones y coste también con movimiento persistente/fondo cambiante y ampliar fases/duraciones. No se han implementado aún esa ráfaga, métricas temporales específicas, incertidumbre agrupada ni validación sobre corpus real representativo.

Validación de esta entrega: 410 pruebas locales aprobadas con el modelo proporcionado; CLI sintética de 12 s, Ruff E9/F y auditoría estricta de dependencias aprobados. Las pruebas sin pesos usan dobles y omiten expresamente la integración neuronal opt-in. El ensayo numérico archivado se ejecutó por separado con el modelo real.
