# Detección local de objetos

YOLOX-S sigue siendo el contrato por defecto al proporcionar un modelo. Hay un segundo adaptador opt-in, `--detector nanodet`, con otro archivo verificado, normalización y seis tensores DFL; su procedencia y uso están en [NANODET.md](NANODET.md). Ambos reutilizan los presupuestos, metadatos y exports descritos aquí. El [Experimento 009](EXPERIMENTO_009.md) compara coste/recall a configuración fija; no selecciona el modelo por defecto a partir de dibujos.

## Modelo admitido y procedencia

El primer adaptador admite exclusivamente el export raw de YOLOX-S publicado en OpenCV Zoo. No admite otros modelos con nombres parecidos, exports con NMS embebido o pesos privados. No se distribuye el archivo ONNX ni se descarga durante la ejecución o los tests normales.

| Campo | Valor |
| --- | --- |
| Identificador | opencv-zoo-yolox-s-2022nov |
| Archivo de origen | models/object_detection_yolox/object_detection_yolox_2022nov.onnx |
| Repositorio y revisión consultada | opencv/opencv_zoo, 48b10fa505aeb51fbd127fc60a5c660040e823b7 |
| Tamaño exacto | 35.858.002 bytes |
| SHA-256 | c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063 |
| Entrada de red | 1 × 3 × 640 × 640, float32, RGB en escala 0–255 |
| Salida admitida | 1 × 8400 × 85: geometría raw, objectness y 80 clases COCO |
| Ejecución | OpenCV DNN, backend OpenCV, destino CPU |

Fuentes primarias: [directorio y licencia declarada](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox/README.md), [referencia Python](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox/yolox.py), [preprocesado de la demo](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox/demo.py) y [puntero Git LFS con tamaño/hash](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox/object_detection_yolox_2022nov.onnx).

El README del directorio declara Apache-2.0 para todos sus archivos. Se conserva la licencia y atribución en [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md). Esa declaración se refiere al artefacto seleccionado; no se presupone que cualquier export o repositorio de YOLO use la misma licencia. No se ha realizado una revisión jurídica de todos los datos de entrenamiento.

## Obtener el archivo explícitamente

PowerShell:

```powershell
New-Item -ItemType Directory -Force models/public
Invoke-WebRequest -Uri "https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox/object_detection_yolox_2022nov.onnx" -OutFile "models/public/yolox_s.onnx"
Get-FileHash models/public/yolox_s.onnx -Algorithm SHA256
```

Linux/macOS:

```bash
mkdir -p models/public
curl --fail --location 'https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox/object_detection_yolox_2022nov.onnx' -o models/public/yolox_s.onnx
```

La descarga anterior es una acción manual explícita. El adaptador solo abre archivos locales, lee como máximo el tamaño permitido más un byte y verifica tamaño/hash antes de invocar el parser. El parser recibe los mismos bytes verificados, evitando reabrir una ruta que pudiera cambiar. No se debe cambiar el hash del código para aceptar un modelo diferente: implementar y probar su contrato por separado.

## Contrato de imagen, cajas y scores

Se reciben arrays BGR uint8 no vacíos. El letterbox conserva proporción dentro de 640 × 640, con imagen en la esquina superior izquierda y relleno 114. Solo el canvas reducido se convierte en float32. Se invierte el orden BGR→RGB y no se aplica normalización adicional.

El decodificador reconstruye centros y tamaños con strides 8, 16 y 32. Deshace las escalas horizontal/vertical reales del resize entero y devuelve cajas `(x1,y1,x2,y2)` recortadas a las dimensiones originales. Rechaza forma de salida incompatible, NaN/inf, scores fuera de [0,1] y geometría patológica antes de exponenciar.

El score devuelto es `objectness × máximo score de clase`. Se conserva una clase por candidato. No es una probabilidad calibrada de acierto y no expresa probabilidad de hurto, intención ni riesgo de una persona.

Por defecto se filtra con score >= 0.4, se conservan hasta 300 candidatos antes de NMS y se devuelven hasta 50 detecciones por fotograma. NMS es por clase: elimina una caja si su IoU con una caja de mayor score de la misma clase supera 0.5. Los empates de score respetan el orden del export. Las pruebas verifican geometría conocida, bordes, clipping, las tres escalas y supresión por clase.

## Presupuesto y retención

Por defecto, la CLI ofrece los fotogramas seleccionados por el motor a `DetectionSession`. El segmentador de actividad visual sigue recibiendo todos los fotogramas. El detector aplica además `--detection-fps` (1 por defecto); los seleccionados que llegan demasiado pronto se cuentan como `rate_limited_selected_frames`, sin ejecutar la red ni conservar imágenes.

El presupuesto usa tiempos de la fuente, no un deadline de CPU ni un limitador global de energía. Puede ejecutar menos veces que el máximo solicitado porque depende también del muestreo ligero. No es un sistema de colas, sincronización multicámara o control adaptativo de latencia. En archivos se usa la posición temporal del backend cuando es utilizable y se informa de las estimaciones. El índice de exportación sigue correspondiendo al orden decodificado.

`--max-object-frames` conserva los últimos N fotogramas inferidos como metadatos (64 por defecto, 1–4096). `--max-detections` limita detecciones por fotograma (50 por defecto, 1–300). Los contadores agregados cubren todas las inferencias; `retained_frames` y `evicted_frames` declaran truncamiento. No calcular métricas del experimento completo sobre una cola truncada.

Los tiempos de inferencia incluyen preprocesado, red y postprocesado. El tiempo de carga/hash se registra por separado y queda fuera de `wall_seconds` del procesamiento. `python_peak_traced_bytes` se mide después de cargar el modelo cuando la CLI inicia el perfil (`python_trace_scope=run`); si conserva uno externo (`caller_trace`), el pico pertenece a ese perfil. No mide la memoria nativa de la red ni RSS. Los límites de metadatos y JPEG no limitan esas otras memorias. Por defecto la CLI solicita un hilo a OpenCV, desactiva OpenCL e informa del valor devuelto por el backend. Esto no limita otros runtimes o bibliotecas del proceso.

## Ráfaga experimental con límites

```bash
python -m sanvic.cli --source synthetic_object_brief --seconds 2 --model models/public/yolox_s.onnx --detection-burst
```

Esta opción exige un modelo y `--detection-fps <=5`. La base sigue siendo 1 FPS por defecto, con pico de 5 FPS. Se abre una ventana de 0.4 s al pasar la fracción de cambio de menor a mayor o igual que 0.004, y se exige enfriamiento de 2 s antes de otra apertura. Movimiento sostenido no extiende la ventana. Abrirla no garantiza inferencia: pueden impedirla el presupuesto o la separación mínima. Huecos >1 s la cierran; no se acumula un historial de frames. No es reconocimiento de un acontecimiento semántico.

Base y ráfaga comparten dos créditos iniciales/máximos, repuestos a la frecuencia base. Cada intento consume uno y se exige separación de al menos 1/pico, con tolerancia de 1 ns. El depósito impone N <= C+rT por intervalo, sujeto a redondeo de float y al inicio de cada controlador. La cota es por flujo y timestamps de observación; reiniciar un controlador crea un presupuesto inicial nuevo. No es un límite global de energía/CPU ni una garantía de latencia real.

La ráfaga observa todos los frames y puede inferir en uno que no haya sido elegido para JPEG. Conserva su índice original en el export y no elimina los FN de frames omitidos. Inferir no obliga a almacenar la imagen: no se garantiza JPEG de evidencia para cada inferencia extra. El contador `sampled_frames` sigue describiendo JPEG seleccionado, no todos los forwards.

`object_detection.max_inference_fps` declara el pico efectivo; `inference_policy.settings` registra base, pico, capacidad, ventana, enfriamiento, umbral y hueco. Los contadores declaran admisiones base/ráfaga y rechazos por presupuesto/separación/enfriamiento. Una admisión reserva un intento incluso si el detector falla; una ejecución fallida no publica el informe final. Admisiones y forwards se contrastan al terminar correctamente. `burst_admissions` no significa ese número de forwards extra frente a la base: las ráfagas también desplazan futuras inferencias normales.

En este modo, los descartes del controlador están en `inference_policy.counters`; `rate_limited_selected_frames` solo cuenta rechazos del límite posterior de `DetectionSession`. No se debe sumar ese contador a los forwards y esperar obtener el número de JPEG seleccionados cuando hay ráfaga.

El ensayo [005](EXPERIMENTO_005.md) captó un frame de una aparición de 0.2 s con menor CPU que mantener el presupuesto 5 FPS, pero con menor recall global por frame. La opción sigue desactivada por defecto. Falta ampliar fases/duraciones, movimiento persistente/fondo cambiante y datos representativos.

## Prueba local opcional

```bash
SANVIC_TEST_MODEL=models/public/yolox_s.onnx .venv/bin/python -m pytest -q
.venv/bin/python -m sanvic.cli --source synthetic_stop_sign --model models/public/yolox_s.onnx --seconds 2
```

En PowerShell, establecer `$env:SANVIC_TEST_MODEL = 'models/public/yolox_s.onnx'` y usar el Python del entorno. Sin esa variable, la prueba del modelo real se omite de forma explícita; CI no descarga pesos. Las otras pruebas usan salidas raw matemáticas y dobles de prueba, sin atribuirles validación neuronal.

La demo STOP positiva corresponde a YOLOX-S. El evaluador por clase, informes/comparador, barrido de presencia, corpus agrupado y comparación aislada de modelos ya están implementados. Ver [Experimento 002](EXPERIMENTO_002.md), [003](EXPERIMENTO_003.md), [005](EXPERIMENTO_005.md), [007](EXPERIMENTO_007.md), [008](EXPERIMENTO_008.md) y [009](EXPERIMENTO_009.md). Falta ampliar a anotaciones independientes sobre escenas representativas antes de variar valores por defecto o validar incidentes.
