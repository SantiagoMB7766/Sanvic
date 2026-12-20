# Flujo directo de cruce visual DEV

17/12/2026 · R2 offline. Conecta el tracker existente, la proyección nominal
de ROI y el consumidor temporal de #369 sin conservar una traza intermedia.
No usa referencias de clase/resultado como predictor. `VisualRoiProjection`
construye una sola vez por escena hasta cuatro modelos ideales de cámara,
escala de centros de píxel y dominio de alturas compatibles. Por observación
usa centro y cuatro vértices del ROI; para z entre 0 y la altura hipotética
máxima, los extremos en z son suficientes por afinidad. Reutiliza
`TopTransferModel.height_envelope` para el intervalo continuo de altura de
cámara, sin cuadrícula ni ajuste nuevo. No es una cota certificada ni huella.

`run_visual_crossing_lab` recibe fotogramas grises ya autorizados, agenda
nativa en ns, semilla explícita y comprobación de EOF del llamante.
Vincula sesión, índice, PTS, forma y segmento. Una pérdida geométrica o visual
produce muestra desconocida. No entrega resultado antes de comprobar cierre,
y libera tracker e iterador. El productor físico y el runtime no cambian.
No se retienen imágenes ni filas de metadatos: estado de imágenes acotado
por el tracker (un gris anterior, parche y banco de tres plantillas).
Agenda y brackets intermedios acotados por 4096 muestras. No nuevas
dependencias.

## Una pasada de los tres originales

SHA-256 y tamaño de cada MOV coinciden con recepción privada; tres JSON de
recepción, perfil de tracking y H multipunto cotejados con el expediente.
Semillas iniciales, reducción bilineal a ancho 1200 y AREA a 600, tracker
con perfil previo sin cambio. Familia nominal de ambas H, h 970–1030 mm,
cuerpo 16,5–17°, z 0–255 mm; eje 302,5 mm, extra 0, gap 80 ms, span 2 s
ya registrados antes de esta pasada. No seleccionar parámetros por resultado.
FFmpeg showinfo coteja todos los ticks 1/600 y su conversión racional
en ns, recuento y EOF nativo. A/B/C procesados una sola vez, sin escribir
fotogramas ni guardar trazas nuevas.

| Clip | PTS y EOF | Decisión visual | Observadas / total | Pared s | CPU propio s | CPU decodificador s |
| --- | --- | --- | --- | ---: | ---: | ---: |
| A | 277/277, sí | crossing | 277/277 | 4,489 | 4,108 | 8,034 |
| B | 97/97, sí | no_crossing | 97/97 | 1,412 | 1,277 | 2,430 |
| C | 240/240, sí | abstain | 122/240 | 4,063 | 3,887 | 6,405 |

Los tres informes son idénticos al replay de #369, incluido bracket A de
1,208333333 s, 28 intervalos ambiguos, exposición de pares y 118 pérdidas C.
No usar nombres/etiquetas como características: la comparación con referencias
declaradas se hizo después de predecir. 3/3 concordancias DEV de una escena
expuesta, no precisión/recall representativos ni test independiente.
La referencia de C es abstención esperada, no ausencia física de cruce.

Linux x86_64/Python 3.13.5/OpenCV 4.13.0/NumPy 2.3.5, un hilo OpenCV y
OpenCL desactivado, dos hilos FFmpeg de entrada. Pared acumulada 9,964 s
para 25,413 s entre primeros/últimos PTS (2,55x tiempo real descriptivo);
incluye decodificación, preproceso, tracker, proyección, decisión y cierre,
excluye descarga, SHA y construcción previa de geometría. Pico acumulado
RSS propio 130540 KiB, hijo 182168 KiB; no sumar como pico conjunto ni
atribuirlos a una optimización comparativa. Una pasada, no Aorus,
no rendimiento integral de producto ni ahorro energético.

32/32 focales (22 del consumidor anterior + 10 nuevas), 0,32 s, compileall.
Blobs locales exactos tracker e4eee73f, similitud 0c8087b2, cámara 5af1cde4,
brackets 2cce89fb; extracto de ObservationRef con validadores y stub de
PhysicalObservation no invocado. No checkout integral ni suite local completa;
CI requerida. No se toca el contrato compartido.

## Reproducción del flujo

Con los originales, T02_RECEPCION_20261216.json, T02_TRACKING_COMPARISON_20261216.json
y T02_MULTIPOINT_GEOMETRY_RESULT_20261217.json ya custodiados, usar el
lector de FFmpeg showinfo del driver T02_TRACKING_COMPARISON_DRIVER_20261216.py.
Conservar el SHA/tamaño, orientación, escala, semilla, agenda y verificación
EOF del mismo perfil. Sustituir su comparación NCC/track y escritura de
overlays por un generador que entregue `(ObservationRef(key, ns, index), gray)`
y un flag EOF que solo sea True tras código de retorno cero, agenda completa
y cierre de la cola de showinfo. No ejecutar el driver de comparación antiguo
completo para esta prueba. La composición exacta del nuevo flujo:

```python
import numpy as np
from sanvic.offline_visual_roi import VisualRoiProjection
from tools.visual_crossing_lab import run_visual_crossing_lab

# receipt, track, multi: JSON privados previamente verificados; key y name
# identifican el clip, sin transmitir su referencia al predictor.
meta = receipt["timeline"][name]
h, w, _ = meta["candidate_working_bgr_shape_hw3"]
v = round(h / 2)
nominal = receipt["nominal_geometry"][key]
projection = VisualRoiProjection(
    (np.array(nominal["H_px_to_nominal_mm"]),
     np.array(multi["views"][key]["fit_all_H"])),
    native_size=tuple(nominal["size_oriented_px"]),
    grid_size=(600, v), point_height_mm=255.,
    camera_height_mm=(970., 1030.), body_degrees=(16.5, 17.))
x0, y0, x1, y1 = track["profile"]["seeds_preview_900"][key]
seed = (round(x0*600/900), round(y0*v/round(h*900/w/2)*.5),
        round(x1*600/900), round(y1*v/round(h*900/w/2)*.5))
report = run_visual_crossing_lab(
    key, frames(), expected_ns=tuple(meta["pts_ns_nearest_even"]),
    source_closed=lambda: status["eof"], seed_box=seed, projection=projection,
    boundary_mm=302.5, uncertainty_mm=0, max_span_ns=2_000_000_000)
```

El fundador reafirma que el cruce grabado es positivo y no hay más
mediciones/cámaras que pedir. Aceptarlo como referencia DEV declarada, sin
confundirlo con la inferencia. Siguiente trabajo: cotejar alcance de T01
con REQ-S-T02-OBSERVABLE-INTERVAL-r1 y preparar decisión técnica de
admisibilidad del flujo visual (no regrabar ni repetir ensayos por rutina).
T02 permanece pendiente, 8/25, hasta resolver alcance R3. TEST/V4/M2
intactos, no consumidor de producto ni activación.

## Composición optativa con detector de objetos (20/12)

El mismo flujo admite BGR uint8 y un `ObjectDetector` explícito, por ejemplo
`YoloXDetector` o `NanoDetDetector` con export local ya autorizado. Pasar
`detector=detector` a `run_visual_crossing_lab` y entregar BGR en la misma
rejilla de la proyección; no cambiar el resto de parámetros del perfil.
El modo gris original sigue siendo el predeterminado.

Cada fotograma observado requiere una única detección Bottle COCO (índice 39),
con caja válida que contenga los cuatro vértices del ancla observada. No se usa
el score como probabilidad, ni una caja como contorno, huella o identidad.
No se fabrica una máscara o posición con la caja. Cero o varias detecciones,
discrepancia o pérdida visual interrumpen la continuidad; tras una semilla
válida, la recuperación por el banco inmutable inicia otro segmento. Sin
semilla inicial no hay resembrado tardío. El consumidor temporal conserva
abstención, PTS, cobertura y comprobación EOF. El adaptador no carga ni
posee el modelo, no guarda detecciones o fotogramas y no activa runtime.

Pruebas de composición con detecciones fabricadas: paridad de cruce y negativo
con modo gris cuando hay soporte, veto ante pérdida, múltiples Bottle,
clase incompatible, caja discrepante y geometría inválida, sin puente sobre
una pérdida ni resembrado tardío. No son resultados de inferencia neuronal ni
comparación de calidad o coste sobre DEV. El detector se invoca por fotograma
hasta perder la semilla inicial; el coste adicional requiere medición real.
No cambiar TEST, V4, M2, T02 ni atribuir física por apariencia.

## Comparación pareada sobre la misma decodificación (20/12)

`compare_visual_crossing_lab` recibe exactamente el perfil anterior, un
`ObjectDetector` explícito y un único iterable BGR. Los dos BottleTracker
son independientes; comparten únicamente los píxeles grises recién
convertidos, la proyección fija y el código de observación. Conserva hasta
4096 muestras temporales por brazo (no imágenes ni detecciones históricas).
Consume y valida todos los PTS, verifica el cierre del llamante una vez y usa el
mismo consumidor de decisión para cada brazo. Sin cierre, ambos se abstienen.
Un error de formato, agenda o detector impide publicar un informe parcial.

```python
from sanvic.detection import YoloXDetector
from tools.visual_crossing_lab import compare_visual_crossing_lab

# Usar únicamente el export local autorizado y el lector BGR nativo del
# perfil ya admitido, sin referencias de resultados como entradas.
detector = YoloXDetector(model_path)
report = compare_visual_crossing_lab(
    key, bgr_frames(), expected_ns=tuple(meta["pts_ns_nearest_even"]),
    source_closed=lambda: status["eof"], seed_box=seed, projection=projection,
    boundary_mm=302.5, uncertainty_mm=0, max_span_ns=2_000_000_000,
    detector=detector,
)
# Conservar metadata del modelo junto al informe en custodia privada.
# Comparar con referencias de desarrollo solo después del informe.
```

El informe incluye ambas decisiones, cobertura y omisiones, cuatro conteos
pareados de presencia de intervalo, coincidencia de resultado, llamadas al
detector y pared/CPU de conversión, pasos por brazo e inferencia. El tiempo
híbrido incluye detector (no sumar dos veces); el total incluye lectura,
evaluación y liberación del flujo, no carga de modelo ni construcción del
perfil. p95 solo con al menos 20 llamadas, rango más próximo superior. RSS
es pico de proceso acumulado, no memoria incremental ni separada por brazo.
No se mide GPU ni latencia de alertas. Orden gris/híbrido fijo, no ensayo
aislado ni ABBA; no inferir ahorros absolutos. Guardar informe con perfil y
metadatos del detector en custodia, comparar referencias por separado.

Las pruebas comprueban paridad exacta con las ejecuciones separadas, pérdida
selectiva sin alterar el otro brazo, falta de semilla neuronal, EOF falso,
PTS incorrecto y caja inválida. Usan dobles, no inferencia neuronal ni
medios privados. No cambia el modo original, T01/T02, TEST/V4/M2 o permisos.

## Ejecutable local sobre el expediente existente (20/12)

`python -m tools.visual_crossing_execute` conecta el comparador con los
originales ya custodiados y los adaptadores YOLOX-S/NanoDet existentes. No
concede admisión ni acceso: ejecutar únicamente tras confirmar la finalidad
DEV y los permisos efectivos del archivo y del modelo. Requiere PyAV local
opcional, instalado previamente en el entorno autorizado; no cambia el lock
ni descarga dependencias, pesos o archivos. El directorio indicado debe
contener el MOV seleccionado y estos tres archivos existentes:

- `T02_RECEPCION_20261216.json`
- `T02_TRACKING_COMPARISON_20261216.json`
- `T02_MULTIPOINT_GEOMETRY_RESULT_20261217.json`

Solo se extraen la identidad de bytes, agenda, forma, rotación, semilla y
familia nominal de cámara ya fijadas. Los resultados históricos y las
referencias no se entregan al predictor. El lector comprueba tamaño/SHA-256
sobre el descriptor local abierto y controla su identidad/estado antes y
después de decodificar. Esto presupone un archivo estable en custodia, no
constituye un mecanismo de autorización ni una protección ante un adversario
que escriba concurrentemente. El perfil exige los ticks nativos y la base
1/600 completos, el redondeo racional a ns, una única pista de vídeo,
dimensiones nativas, orientación horaria declarada y dos escalas. Rechaza
truncamiento, cuadros extra o PTS discrepantes; solo emite un informe tras
exhaustión correcta y cierre del decodificador y archivo.

Ejemplo desde la raíz de un checkout verificado, con PyAV ya disponible:

```powershell
.\.venv\Scripts\python.exe -m tools.visual_crossing_execute --directory "C:\ruta\privada\T02" --clip A --detector yolox-s --model models/public/yolox_s.onnx --report "C:\ruta\privada\T02\hybrid-A-yolox.json"
```

Usar un nombre de informe nuevo; cambiar `--clip B` o `--clip C` únicamente
si procede el contraste adicional. Para NanoDet usar `--detector nanodet`
y su export local verificado. El informe queda local: incluye SHA del vídeo
y de los tres metadatos, revisión Git, entorno/decoder, modelo, conteos y
métricas pareadas, memoria antes/después de carga y tras ejecución. No
retiene ni exporta fotogramas, detecciones por cuadro o referencias.
Comparar resultados con referencias por separado tras fijar el informe.

**Límite importante:** PyAV convierte BGR en rejilla codificada y OpenCV
rota/reescala; FFmpeg histórico escalaba antes de convertir BGR. No se
presume igualdad de píxeles ni equivalencia con resultados históricos. Los
dos brazos de este ejecutable reciben los mismos nuevos píxeles; no se
adopta una modificación de baseline ni se certifica física. El cierre es
exhaustión de PyAV con agenda completa, no una prueba independiente del
decodificador. El perfil debe cotejarse en custodia y la ejecución real
queda pendiente hasta disponer de modelo y entorno admisibles. Las pruebas
con dobles cubren agenda nativa, orientación, hash, fallo de cierre y enlace
con el comparador. No son una ejecución de PyAV o de ONNX reales.
