# Experimento 005 — Ráfaga acotada al inicio de cambio visual

## Pregunta y método

Ensayo local del 6 de diciembre de 2026, base main `bad659c63bc82642a1c8866e0c6f8dbe26dcf5e1`, tarea #36. Se compara la nueva política opt-in con presupuestos fijos de 1 y 5 FPS sobre el corpus del experimento 003, manteniendo iguales anotaciones, modelo, motor y umbrales. El modo por defecto sigue siendo fijo de 1 FPS.

Corpus: cuatro variantes correlacionadas de un dibujo STOP (fondo, aparición breve, desplazamiento y estática), 50 frames de 640 × 640 por variante, 2 s a 25 FPS. Referencias por geometría, sin cajas del detector como verdad. Se evalúan los 200 frames y sus 105 instancias de señal por frame, incluidos todos los omitidos. La aparición breve ocupa [0.72,0.92) s, frames 18–22. No son cuatro muestras poblacionales independientes.

Tres repeticiones por configuración, con procesos nuevos por escena y orden rotado: 1/5/ráfaga, 5/ráfaga/1, ráfaga/1/5. Cada configuración ocupa cada posición una vez. No se ejecutó otra batería de CPU en paralelo; no se controla toda la carga del host. Las repeticiones temporales no añaden muestras independientes de calidad.

Modelo: YOLOX-S de OpenCV Zoo, SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`, 35.858.002 bytes, CPU, entrada 640 × 640, un hilo OpenCV y OpenCL desactivado. Entorno Linux x86_64 virtualizado, Python 3.12.16, NumPy 2.5.5 y OpenCV 4.14.0; no es el ordenador del usuario. Motor 2/10 FPS, cambio 0.004, quietud 1.5 s, preprocesado 320 × 320, JPEG 70 y búfer 10 s/8 MiB. Score 0.4, NMS/IoU de evaluación 0.5, máximo 50 objetos/frame y solo un frame retenido en el informe; el export sigue completo.

Referencia SHA-256: `57fcd2d07c21595541a84798969533ad24443dca9270d99a999d772a02d705a6`. Huella de código: `58a948ab7907e92d937bdf50cbbff54fc35b7dbf031e4e07edfd17a1ba767b94`, concatenando en orden ruta relativa `sanvic/*.py`, byte nulo, contenido y byte nulo. Se verifica antes/después, junto a fuente, pico, política, versiones y configuración. Los [datos completos](experiments/005-results.json) conservan tiempos, hashes, parámetros, sesiones e índices inferidos por repetición, sin imágenes, rutas privadas ni pesos.

## Política de ráfaga

Un cambio de fracción de movimiento inferior a 0.004 a mayor o igual abre una ventana semiabierta de 0.4 s. Se exige enfriamiento de 2 s entre aperturas; el movimiento persistente no la extiende. Huecos >1 s la cierran. Duplicados se ignoran y entradas inválidas no modifican estado.

Todos los intentos comparten un depósito de capacidad/inicio C=2 y reposición r=1/s, con pico de 5 FPS. El control de tiempo es sobre timestamps de observación, no sobre potencia o segundos de CPU. Para un controlador continuo, las admisiones por intervalo T están acotadas por C+rT, con redondeo de float y tolerancia de separación de 1 ns. Cada proceso/escena empieza con su propio depósito; no es una cota global del host ni de varias cámaras.

La base requiere un frame elegido para JPEG; la ráfaga puede admitir otro frame original. Su índice se conserva y no se interpolan cajas. Inferir no obliga a retener ese frame como JPEG: no se garantiza imagen de evidencia para todos los frames extra. Una admisión reserva un intento sin reembolso al fallar, y al terminar correctamente se verifica igualdad entre admisiones y forwards. La ráfaga desplaza el calendario de futuras inferencias base; sus contadores no equivalen a forwards adicionales frente a otro modo.

## Resultados de cobertura

Los conteos fueron idénticos en las tres repeticiones de cada configuración; no se suman los mismos objetos tres veces para estimar calidad.

| Configuración | Inferencias / 200 | TP | FP | FN | Precisión por frame | Recall por frame | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Fijo 1 FPS | 8 | 4 | 0 | 101 | 1.0 | 0.038095 | 0.073394 |
| Fijo 5 FPS | 25 | 14 | 0 | 91 | 1.0 | 0.133333 | 0.235294 |
| Base 1 + ráfaga | 10 | 6 | 0 | 99 | 1.0 | 0.057143 | 0.108108 |

| Variante | Inferidos 1 / 5 / ráfaga | TP 1 / 5 / ráfaga |
| --- | --- | --- |
| Fondo | 2 / 4 / 2 | 0 / 0 / 0 |
| Aparición breve | 2 / 8 / 3 | 0 / 1 / 1 |
| Desplazamiento | 2 / 9 / 3 | 2 / 9 / 3 |
| Estática | 2 / 4 / 2 | 2 / 4 / 2 |

En la aparición breve, 1 FPS infirió índices [0,27]; 5 FPS [0,13,18,24,30,36,42,48]; ráfaga [0,18,25]. Los dos últimos observaron el frame 18 y lo detectaron; el primero no observó ninguno mientras la señal estaba presente. En desplazamiento, la ráfaga infirió [0,5,30], incluyendo un frame que no estaba seleccionado para JPEG.

La ráfaga captó esa aparición con menos forwards que el modo 5, pero obtuvo menor recall global por frame. No tiene la misma cobertura global. En esta escena cambia la fase de futuras observaciones y puede omitir otras apariciones. La precisión 1.0 pertenece a pocas detecciones del mismo dibujo, no es precisión real del 100 %. Son métricas por instancia/frame; no cuentan acontecimientos, personas únicas ni alertas correctas. Detectar el frame del comienzo no demuestra latencia cero de entrega: falta el tiempo de inferencia/captura/alerta.

## Coste observado

Los valores suman cuatro escenas (8 s de vídeo). CPU/pared de procesamiento incluyen generación, motor, primer forward, pre/postprocesado y vaciado del export; excluyen carga/hash, arranque, serialización de métricas y publicación final. El tiempo de procesos del padre incluye esos costes de los cuatro procesos. Los tiempos internos de CLI se redondean a cuatro decimales antes de sumarse.

| Configuración | CPU mediana [mín, máx] s | Pared de procesamiento mediana [mín, máx] s | Pared de procesos mediana [mín, máx] s |
| --- | --- | --- | --- |
| Fijo 1 FPS | 4.0256 [3.6976, 4.0399] | 4.0274 [3.6979, 4.0491] | 4.9924 [4.8282, 5.0130] |
| Fijo 5 FPS | 10.7379 [10.3506, 11.0978] | 10.7592 [10.3605, 11.1108] | 11.7369 [11.3595, 12.1387] |
| Base 1 + ráfaga | 4.5849 [4.5787, 5.2358] | 4.5854 [4.5806, 5.2374] | 5.5607 [5.5170, 6.3275] |

En estas entradas la CPU mediana de la ráfaga fue aproximadamente 57.3 % menor que a 5 FPS y 13.9 % mayor que a 1 FPS. Son medianas/rangos descriptivos de tres repeticiones, no intervalos de confianza. No miden energía, RSS, capacidad multicámara ni funcionamiento en tiempo real. No se mezclan estos tiempos con los de experimentos históricos de otro código/protocolo.

## Reproducir y continuar

Con el archivo aprobado ya proporcionado y `reports/` creado, elegir un directorio nuevo:

```bash
python -m sanvic.cadence_experiment --model models/public/yolox_s.onnx --output-dir reports/burst-run --repeats 3 --include-burst
```

Sin `--include-burst` se conserva el ensayo de dos modos. Al incluirlo se agrupan estadísticas por `configuration` ("1", "5", "burst"), no solo por pico, porque 5 FPS y ráfaga comparten techo. Se producen comparaciones de 5 y ráfaga frente a 1, con export completo y todos los omitidos. Los informes finales se publican solo tras completar y validar el ensayo. Los archivos históricos no se reescriben.

Las pruebas abarcan presupuesto sostenido/subintervalos, separación, enfriamiento, duplicados, huecos, números no finitos/no representables y estado inalterado al rechazarlos; también integración en frames no JPEG, fallos sin publicación y agrupación/rotación de modos. Las pruebas sin pesos usan dobles; estos datos proceden del modelo real.

Se mantiene la opción desactivada por defecto. Siguiente entregable: barrido reproducible de fase/duración y fondo cambiante, primero con análisis de admisión sin red y después con un subconjunto neuronal, para localizar fallos con coste acotado. Definir presencia/latencia de observación separadas de recall por frame y latencia de alertas. Faltan corpus real representativo, incertidumbre válida, energía/RSS y validación en hardware del usuario.
