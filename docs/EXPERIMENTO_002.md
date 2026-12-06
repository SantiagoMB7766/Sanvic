# Experimento 002 — Inferencia local y presupuesto neuronal

## Pregunta y alcance

Comprobar el recorrido real del adaptador ONNX y medir cuánto cambia el coste de procesar la misma escena al limitar la frecuencia neuronal independientemente del muestreo JPEG. No se evalúa detección de hurtos ni precisión sobre un conjunto anotado.

Ensayo local del 6 de diciembre de 2026. Código de la tarea #20, base main cc294f495b535240e944f7158c79cdf680027251. Huella SHA-256 de los módulos `sanvic/*.py` ordenados, concatenando ruta relativa, byte nulo, contenido y byte nulo: `b9aec4b9cd935be142a020540690ff45385d692b5543320690275129c6f2aae6`.

## Configuración y entorno

| Elemento | Valor observado |
| --- | --- |
| Sistema | Linux x86_64, entorno virtualizado del ejecutor; no es el ordenador del usuario |
| CPU informada | AMD EPYC 9V74 80-Core Processor; 9 CPU lógicas visibles y en afinidad, cuota efectiva no verificada |
| Python | 3.12.16 |
| NumPy | 2.5.5 |
| OpenCV | cv2 4.14.0, distribución opencv-python 4.14.0.94 |
| Backend | OpenCV DNN CPU, 1 hilo OpenCV y OpenCL desactivado |
| Modelo | YOLOX-S de OpenCV Zoo, 35.858.002 bytes, SHA-256 c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063 |
| Preprocesado de red | 640 × 640, RGB sin normalización, letterbox superior izquierdo 114 |
| Entrada | Rectángulo sintético determinista, 12 s a 25 FPS, 300 fotogramas |
| Motor ligero | Defaults: muestreo 2/10 FPS, umbral 0.004, quietud 1.5 s, preprocesado 320 × 320, JPEG 70 y búfer de 10 s / 8 MiB |
| Detector | Score 0.4, NMS por clase IoU 0.5, preselección 300 y máximo 50 objetos/fotograma |
| Retención de objetos | Últimos 4 fotogramas inferidos |
| Repeticiones | 3 por modo, procesos nuevos, orden alternado; sin warm-up previo |

El modo con presupuesto 60 FPS no alcanza 60 inferencias/s: recibe las 58 muestras elegidas por el motor 2/10 FPS. El modo 1 FPS añade el límite temporal independiente. Ambos procesan las mismas 300 entradas y conservan las mismas 58 muestras JPEG. No se fija la carga de todo el sistema; el primer ensayo compartió brevemente el entorno con comprobaciones auxiliares.

## Resultados de la escena de rectángulo

Tiempos de procesamiento en segundos. La carga/hash del modelo, el arranque/importaciones y la serialización final quedan fuera de `wall_seconds`; el primer forward sin warm-up sí está dentro. La mediana y el rango son descriptivos, no intervalos de confianza.

| Modo | Inferencias | Seleccionados omitidos por presupuesto | Tiempo pared mediana [mín, máx] | CPU mediana [mín, máx] |
| --- | --- | --- | --- | --- |
| Presupuesto 60 FPS | 58 en cada ensayo | 0 | 23.7809 [23.3373, 24.6461] | 23.7623 [23.3186, 24.6162] |
| Presupuesto 1 FPS | 11 en cada ensayo | 47 | 4.6588 [4.5533, 4.7258] | 4.6561 [4.5529, 4.7148] |

Ensayos individuales, en el orden ejecutado:

| Repetición | Presupuesto | Pared | CPU | Carga/hash del modelo |
| --- | --- | --- | --- | --- |
| 1 | 60 | 24.6461 | 24.6162 | 0.3169654570 |
| 1 | 1 | 4.7258 | 4.7148 | 0.1700857010 |
| 2 | 1 | 4.6588 | 4.6561 | 0.1516230300 |
| 2 | 60 | 23.7809 | 23.7623 | 0.1001461440 |
| 3 | 60 | 23.3373 | 23.3186 | 0.1249563730 |
| 3 | 1 | 4.5533 | 4.5529 | 0.1406670740 |

Ambos modos devolvieron cero objetos en esta escena al umbral 0.4. El modo 60 retuvo 4 registros y descartó 54; el modo 1 retuvo 4 y descartó 7. Los contadores agregados incluyen todas las inferencias, no solo esos registros finales.

La reducción de coste se explica por pasar de 58 a 11 ejecuciones de la red. Esta escena sin objetos anotados no permite medir recall ni demostrar que la frecuencia menor conserve eventos relevantes. El hecho de procesarla en menos de 12 s con presupuesto 1 FPS no prueba funcionamiento en tiempo real con una cámara, entrega de alertas o carga concurrente.

## Demo positiva separada

`synthetic_stop_sign` dibuja una señal STOP determinista con OpenCV, sin personas ni fotografías externas. En una ejecución de 2 s se procesaron 50 fotogramas, se seleccionaron 4 para JPEG y se ejecutaron 2 inferencias con presupuesto 1 FPS. Se registraron dos detecciones de clase COCO 11, `stop sign`; corresponden a la misma señal observada dos veces.

Score observado: 0.9841226339. Caja del último fotograma en píxeles originales: aproximadamente (152.62,108.64,491.28,450.30). El score no representa una precisión del 98.4 %. Tiempo de procesamiento de esa ejecución: 0.9311 s de pared, 0.9308 s CPU; carga/hash aparte: 0.1214 s.

## Reproducir

Obtener explícitamente el archivo verificado según [DETECTORES.md](DETECTORES.md). Los comandos siguientes no descargan pesos:

```bash
.venv/bin/python -m sanvic.cli --seconds 12 --model models/public/yolox_s.onnx --detection-fps 60 --opencv-threads 1 --max-object-frames 4
.venv/bin/python -m sanvic.cli --seconds 12 --model models/public/yolox_s.onnx --detection-fps 1 --opencv-threads 1 --max-object-frames 4
.venv/bin/python -m sanvic.cli --source synthetic_stop_sign --seconds 2 --model models/public/yolox_s.onnx --detection-fps 1 --opencv-threads 1
```

Ejecutar cada comando como proceso nuevo. Para repetir el diseño de seis ensayos: modos 60/1, después 1/60 y después 60/1; guardar cada JSON bajo `reports/`, calcular medianas/rangos por modo y registrar hardware, versiones, configuración y carga de sistema. En PowerShell usar el Python del entorno virtual. Para comprobar el modelo real con pytest, establecer explícitamente `SANVIC_TEST_MODEL` como indica DETECTORES.md.

## Validación y límites pendientes

192 pruebas locales aprobadas con el modelo proporcionado. Sin pesos: 191 aprobadas y una prueba opt-in omitida. Los tests contrastan geometría conocida, NMS por clase, límites, hashes, entradas inválidas, liberación de captura y frecuencia de inferencia. Las salidas construidas matemáticamente y los dobles de prueba no son validaciones del detector aprendido; la prueba con pesos comprueba además la demo positiva y un fotograma negro.

No se han medido RSS de la red, energía, precisión/recall de objetos sobre corpus anotado, rendimiento Windows, condiciones de tienda o cámaras concurrentes. La frecuencia térmica/cuotas del ejecutor no se controlaron. Antes de optimizar o generalizar estos resultados, añadir anotaciones por clase, separar ajuste/test por escena y comparar los errores que introduce cada presupuesto neuronal. El siguiente entregable es el evaluador de cajas por clase descrito en README.
