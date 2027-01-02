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
decodificador. El perfil debe cotejarse en custodia. Las pruebas
con dobles cubren agenda nativa, orientación, hash, fallo de cierre y enlace
con el comparador. No son una ejecución de PyAV o de ONNX reales.

## Entrega real de observaciones

El [contrato de entrega](decisions/VISUAL_DELIVERY.md) añade al comparador
un observador opcional y un consumidor local independiente de Studio. La CLI
anterior sigue devolviendo solo su informe. Ejemplo de la interfaz completa
con un custodio que serializa retirada y entrega, un archivo previamente
admitido y una conexión SQLite privada dedicada:

```python
from tools.visual_delivery import capture, deliver, verify

raw, report = capture(directory, profile, detector, open_video,
                      attempt=attempt, revision=revision, decoder_version=version,
                      witness_sink=save_separately, native_sink=retain_native_values)
witness = load_separately(attempt)
with inventory_gate():
    created = deliver(db, raw, profile, witness, permitted=current_permission)
    received, = db.execute("SELECT payload FROM visual_v1 WHERE attempt=?", (attempt,)).fetchone()
    closure = verify(received, profile, witness)
```

`inventory_gate`, los dos canales de custodia y el permiso pertenecen al
llamante. Antes de abrir y releer se exige autorización vigente. El testigo
debe proceder del productor, nunca de `received`. Los ejemplos ejecutables
en `tests/test_visual_delivery.py` incluyen pérdida inicial, reintento,
revocación tras insertar, conflicto de intento, EOF incompleto y alteración
de PTS, píxeles, contexto, muestras, cajas, scores, duración y razón.

### Cotejo del 20/12

[Perfil fijado antes de inferir](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7892760142),
commit `9ba433a1bb1ef9ab02a85baf18121f74802af94c`. Una sesión DEV real de
Santiago, tres clips correlacionados. Originales cotejados con la recepción
por tamaño y SHA, geometría ligada a esa recepción y las tres agendas
nativas completas, incluido el salto de un tick en B. Semilla inicial
expuesta. Sin referencias como entrada. Mac arm64, Python 3.12.15,
NumPy 2.5.5, OpenCV 4.14.0, regiones paralelas desactivadas
(`setNumThreads(0)` en GCD, lectura 1), OpenCL inactivo. PyAV 19.1.0 en
proceso aparte para aislar las bibliotecas nativas. Un descriptor ya
verificado; cada BGR nativo cotejado en el transporte antes de rotar.
YOLOX-S verificado en CPU bajo la autoridad local de #445, umbral 0,4,
NMS 0,5, top 300 y máximo 50 detecciones.

| Clip | PTS / llamadas | Una botella | Intervalos híbridos | Tramos | Gris / híbrido |
|---|---:|---:|---:|---:|---|
| A | 277 / 277 | 277 | 277 | 1 | cruce visual / cruce visual |
| B | 97 / 97 | 96 | 96 | 2 | lado constante / abstención |
| C | 240 / 240 | 176 | 120 | 2 | abstención / abstención |

Hubo 17 respuestas vacías y cero llamadas omitidas. En A, las 277
observaciones enlazadas sostuvieron el cambio visual de lado. En B, la
pérdida separó dos tramos de 33 y 63 cuadros. En C ambos tramos terminaron
por pérdida. En total tres interrupciones y dos cierres al final de la
fuente. La detección única no garantiza una proyección visual válida.
**Abstención física en los tres clips** por falta de soporte externo.

Contraste independiente de la implementación mediante biblioteca estándar:
recalcular reloj racional desde recepción, comparar las salidas originales
del detector con las muestras previas a serialización, reagrupar índices
de pares enlazados en recorridos máximos, contar cambios de signo entre
lados definidos y reconstruir cobertura, causas, extremos y decisiones.
Recrear cabecera, filas y cierre canónicos, confrontarlos byte a byte con
los tres exports y los BLOB tras cerrar y reabrir SQLite. Recalcular los
614 recibos de inferencia, su cadena y el ancla externa. Cero diferencias.
Tres altas y tres reintentos idénticos sin duplicación. Código de contraste,
plan, registros y testigos permanecen en custodia privada.

Pared del comparador A/B/C: 66,71 / 23,35 / 58,60 s. CPU del padre:
65,91 / 22,98 / 57,83 s; pico acumulado del padre 495.714.304 B. Incluye
instrumentación, transporte y el coste de revalidar el export y los recibos
por llamada. Excluye carga inicial, CPU y memoria del hijo y persistencia
final. Una sola pasada; no es una comparación de rendimiento, validación
independiente de eficacia ni aceptación de un host de destino.

## Revisión local de una entrega ya verificada

En el host autorizado, usar una conexión SQLite dedicada sin transacción
abierta, preferiblemente de solo lectura, y el perfil y testigo externos
conservados en custodia. El permiso de revisión vigente debe corresponder
al intento, copia, operación y destinatario. No reconstruir el testigo desde
la propia fila. La autorización de entrega no concede acceso a la vista.

```python
from tools.visual_review_screen import review_html

html = review_html(db, profile, witness, permitted=can_review, start=0, count=64)
```

La función devuelve HTML en memoria. El host debe controlar la sesión,
revocación, retirada de la vista y ausencia de caché. No guardar la página
ni exponerla por red. El documento no puede revocarse por sí solo.
Para obtener solo la proyección estructurada, usar
`tools.visual_review.review_page` con los mismos argumentos. El índice
inicial empieza en cero y `next_start` indica la página siguiente o None.
Cada petición verifica de nuevo el clip entero contra el testigo.

La pantalla conserva el reloj exacto, distingue omisión de llamada vacía
y muestra únicamente propuestas Bottle. No hay vídeo, inferencia, escritura
de decisiones ni ruta de Studio. La geometría es nominal y la decisión
física permanece en abstención. La vista no acredita I02.

Pruebas con entregas generadas en `tests/test_visual_review_repo.py`.
Los casos de navegación usan Playwright y Chromium locales si están
disponibles, sin descargar un navegador durante las pruebas.

### Revisión opcional dentro de Studio

El host de confianza puede pasar `visual_review=binding` a
`tools.studio.attach` al montar la aplicación. La identidad debe estar
previamente acreditada en las credenciales de ese host. El lanzador normal
no concede acceso. No se puede combinar con los modos de importación,
experimentos o trabajos generados. No reutilizar credenciales de demo
para material privado.

```python
from tools.studio_visual_review import VisualReview

binding = VisualReview(
    database=archive_path, profile=profile, witness=witness,
    reviewer=principal, expires=deadline_monotonic, permitted=can_review,
)
```

El custodio fija una ruta absoluta local de confianza, perfil, testigo
externo de la entrega, principal con rol reviewer y plazo monotónico.
`can_review` debe comprobar la autorización vigente para esa copia,
operación y destinatario sin bloquear, admitir llamadas desde distintos
hilos y devolver False de forma permanente al revocarse. Para renovar,
crear un nuevo vínculo en otro arranque. No se admite una ruta o selección
de archivo enviada por navegador.

Desde Analizar vídeo, abrir Revisar observaciones verificadas. La aplicación
consume la proyección estructurada de la misma entrega, sin insertar HTML.
Las páginas contienen hasta 32 cuadros. Se revalida el clip completo en
una conexión SQLite de solo lectura y se vuelve a comprobar el permiso
antes de responder. Los valores espaciales mostrados son aproximaciones
a dos decimales. Los ticks y ns se conservan como cadenas exactas.

La pantalla consulta el permiso antes de mostrar la página y dos segundos
después de cada respuesta. El plazo por comprobación es de dos segundos.
Al ocultar la pestaña, salir de la vista, fallar la consulta o perder
acceso se desmontan las observaciones. Es retirada cooperativa, sin garantía
de plazo si el navegador suspende JavaScript. No recupera datos ya vistos
ni impide capturas. No hay persistencia de revisiones, inferencia ni
resultado físico. No se activa un piloto.

Pruebas de servidor en `tests/test_studio_visual_review.py` y de navegación
en `frontend/tests/visual-review.spec.ts`. Esta última usa páginas simuladas
para probar el cambio de página y la retirada del permiso.

La trayectoria híbrida se limita a la página abierta. El eje horizontal
usa diferencias de tiempos nativos y el vertical ajusta las cotas nominales
a esa página. Solo se unen muestras consecutivas del mismo tramo certificado
por la proyección visual. El sombreado entre muestras es una guía de lectura.
Las cruces indican falta de seguimiento, incluso si hay detecciones.

Los hitos recorren inicios y finales de tramo, muestras aisladas y comienzos
de hueco en la página. Los números de cuadro se muestran desde uno. El cierre
puede conocerse después del último cuadro con soporte. El balance se refiere
al vídeo entero y conserva por separado los dos métodos. Un cruce visual
condicional no acredita una acción física.

### Lectura directa del diario del detector

Después de que `run_local_archive` confirme la entrega, el custodio puede
enlazar el diario de la misma autoridad a la [vista de Studio](#revisión-opcional-dentro-de-studio).
El host mantiene el testigo de la entrega separado del diario. No obtiene
el testigo del archivo que quiere comprobar.

```python
from tools.studio_visual_review import VisualReview

binding = VisualReview(
    database=authority.journal, authority=authority, grant=grant,
    profile=profile, witness=witness, reviewer=principal,
    expires=deadline_monotonic, permitted=can_review,
)
# Pasar visual_review=binding a tools.studio.attach en el host privado.
```

El permiso de captura no basta para revisar. El host debe autorizar
la verificación local del diario completo y la consulta de esa entrega
por el destinatario. No dar acceso al archivo SQLite al navegador.
El diario y su ancla deben estar en rutas locales estables de confianza.
No usar esta modalidad si el alcance impide comprobar el diario completo.

Las consultas de estado comprueban el ancla, la generación y el plazo.
Cada página verifica también la cadena de recibos y los archivos entregados
en una misma transacción de lectura. El coste crece con el historial
del diario (hasta 4096 recibos y 64 MiB de entregas). Se vuelve a validar
la entrega con su testigo externo y se proyectan hasta 32 cuadros. El host
comprueba el permiso de nuevo antes de responder. Una base ocupada puede
interrumpir la consulta. No hay reintento contra una copia menos restringida.

Para mostrar contacto o regiones parciales, pasar también `contact` y
`partial` conservados por los observadores autorizados del mismo intento.
Los diagnósticos no se reconstruyen a partir de las cajas tras un reinicio.
La pantalla no escribe adjudicaciones, no reproduce el vídeo privado y no
convierte candidatos en eventos físicos.

```sh
python -m pytest -q -rs tests/test_studio_visual_review.py
```

El ensayo con PyAV 19.1.0 escribe y decodifica un MOV generado de seis
cuadros con reloj 1/600. Simula el detector y los testigos de contacto.
Comprueba dos candidatos, el número de llamadas y la lectura tras retirar
el archivo generado. No verifica los pesos, la calibración ni el formato
de un móvil concreto. Antes de usar una grabación externa hay que comprobar
su perfil real. No modificar PTS o declarar un giro inexistente para que encaje.

### Móvil horizontal y anotación asistida

Antes de medir la escena, el host autorizado puede llamar a
`probe_mobile_source(original, expected_sha256=source_sha256, permitted=can_prepare)`.
Devuelve metadatos de compatibilidad (tamaño, huella, resolución, PTS nativos,
base temporal y tiempos relativos), sin guardar píxeles, inferir ni conceder
permiso. El perfil posterior vuelve a verificar el original; no reutiliza la
comprobación anterior como autorización. Un resultado compatible no implica
que la escena permita calibración o evaluación física.

El host obtiene la huella de la ficha de admisión por copia y comprueba
en cada llamada la vigencia del permiso para esa operación. El diagnóstico
decodifica el vídeo completo. Para esta ruta se admiten hasta 256 MiB,
una pista horizontal sin giro de hasta 1280 × 720, entre 2 y 1024 cuadros
y hasta 30 s del primer al último PTS. Conservar aparte los incompatibles.

```python
from tools.visual_crossing_execute import probe_mobile_source
from sanvic.offline_bottle_tracking import TrackingProfile

source = probe_mobile_source(original, expected_sha256=source_sha256, permitted=can_prepare)
gaps = source.gaps(max_interval_ns=TrackingProfile().max_gap_ns)
```

Cada par de PTS delimita un intervalo superior al límite. Comparar en la
escala nativa evita redondear los extremos. No se imputan cuadros perdidos.
Preparar por separado las tomas disponibles de levantamiento y depósito,
deslizamiento y oclusión parcial. Registrar la visibilidad de la base y
los límites temporales inciertos antes de consultar el detector. Si la base
no se ve, conservar la incertidumbre aunque se siga viendo la botella.

Tras confirmar la entrega, usar el testigo custodiado fuera del diario y
el permiso de lectura correspondiente.

```python
from tools.visual_delivery import mobile_coverage

coverage = mobile_coverage(payload, profile, witness, permitted=can_review)
```

El informe vuelve a verificar la entrega sin ejecutar el modelo. En
`intervals` cada par adyacente tiene una categoría. Si supera el máximo
del seguimiento se registra en `clock_gap`. En el resto, se exige un mismo
segmento en ambos extremos para cada método. Los totales de `ticks`
(both, baseline_only, hybrid_only, neither y clock_gap) suman `span_ticks`.
Dividir por `ticks_per_second` para obtener segundos. Se excluye la cola
posterior al último PTS. Una respuesta vacía figura en `empty_pts` y una
llamada omitida en `skipped_pts`. La cobertura de una pista no acredita
que la asociación sea correcta. El dictamen físico sigue en abstención.

Usar solo en el host privado con el original y la geometría admitidos.
La semilla se expresa en píxeles de la rejilla del detector. Las homografías
parten del plano de píxeles del original. No trasladar una calibración anterior.

```python
import av
from dataclasses import replace
from tools.visual_crossing_execute import mobile_profile
from tools.visual_audit import ReviewAudit

profile = mobile_profile(
    original, clip=session_id, expected_sha256=source_sha256, permitted=can_prepare,
    seed_box=grid_seed, grid_size=grid, homographies=measured_matrices,
    point_height_mm=point_height, camera_height_mm=height_range,
    body_degrees=tilt_range,
)
# Pasar profile, av.open y av.__version__ al flujo run_local_archive.
# Después de la entrega confirmada, usar el binding del diario descrito arriba.
audit = ReviewAudit(private_path, custody_key, can_store_review)
# Solo al crear el historial, con una ruta nueva y una clave privada de 32 bytes.
audit.provision(binding.reviewer, binding.witness, allowed=can_review)
binding = replace(binding, audit=audit)
# Entregar este binding al host mediante visual_review=binding.
```

Al reiniciar, abrir el mismo archivo con la misma clave sin repetir
`provision`. Tras verificar permisos y testigo, el custodio puede consultar
`audit.history(binding, allowed=can_review)` y contrastar el último recibo
con su copia externa. Guardar la clave fuera del archivo, de Git y del navegador.

En Studio, abrir **Revisar observaciones verificadas** y seleccionar el cuadro.
Marcar **Propuesta coherente**, **Requiere revisión** o **Evidencia insuficiente**.
Comprobar el número de revisión guardado. Una corrección conserva el historial.
Si la propuesta no se puede valorar, no deducir una ausencia. Para revisar
cajas sobre imágenes autorizadas sigue correspondiendo AutoLabel.

```sh
python -m pytest -q -rs tests/test_visual_mobile.py tests/test_visual_audit.py tests/test_studio_visual_review.py
```

El ensayo de integración incluye un MP4 generado a 90 kHz, seguimiento,
contacto simulado, entrega en diario, consulta autenticada, anotación
y reapertura. El ensayo usa un doble del detector. No valida pesos ni
geometría física. Véanse los [límites de la revisión](decisions/VISUAL_DELIVERY.md#registro-de-revisiones).
