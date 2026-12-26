# Ampliación del vocabulario y aprendizaje supervisado

Propuesta de Santiago para #50. Preparación offline, sin iniciar #51/#52,
sin descargar datos ni entrenar pesos en esta entrega.

## Fuentes candidatas y licencia

- [Open Images V6](https://storage.googleapis.com/openimages/web/download_v6.html):
  600 clases con cajas, además de etiquetas de imagen de alcance mayor. Las
  [anotaciones](https://storage.googleapis.com/openimages/web/factsfigures.html)
  se publican bajo CC BY 4.0; Google advierte que hay que verificar los derechos
  individuales de las imágenes. Conservar atribución, fuente, permiso y versión.
  No asumir que una clase sin caja está ausente ni convertir un grupo en una caja individual.
- [Grounding DINO](https://github.com/IDEA-Research/GroundingDINO): candidato de
  vocabulario abierto mediante texto; el repositorio declara Apache-2.0. Revisar
  por separado el checkpoint, datos, dependencias, licencia de distribución,
  export y coste medido. No se integra código ni se acepta un peso todavía.
- [YOLO-World](https://github.com/AILab-CVC/YOLO-World): candidato de vocabulario
  abierto; repositorio GPL-3.0. No integrar sin revisar obligaciones y artefactos
  exactos. El nombre YOLO no implica una licencia común.

## Seleccionar un subconjunto de datos sin descargar imágenes

Obtener explícitamente el CSV de cajas Open Images V6 de una partición elegida
y el fichero oficial de nombres de clases. Identificar los MIDs exactos de las
categorías objetivo. Ejemplo de sintaxis con MID ilustrativo:

```bash
python -m sanvic.open_images_candidates --boxes /privado/boxes.csv --label /m/04bcr3 --per-class 100 --output /privado/candidates.json
```

El selector procesa filas secuencialmente; mantiene hasta 1000 IDs por clase
(64 clases máximo) y una fila CSV de hasta 16384 bytes. Selecciona los menores
IDs hexadecimales únicos por clase, independientemente del orden de entrada.
Esto es una selección reproducible, no un muestreo estadístico representativo.
Los conteos elegibles son cajas, no número de imágenes distintas. Se excluyen
cajas de grupo, representación o interior, incluso si su flag es desconocido.
La oclusión y truncamiento se conservan. Se valida geometría y procedencia
de filas de clases solicitadas; no se audita el resto de anotaciones. Perfil
CSV de una fila física por caja, hasta 50 millones de filas configurable.
El informe privado no contiene URLs ni imágenes. No descarga, no prueba
derechos, no genera negativos o referencias completas. La partición del CSV
de origen se registra por el operador en el expediente privado. El resultado
exige destino nuevo y reutiliza publicación exclusiva existente.

Antes de obtener imágenes, revisar licencia, atribución, posibles datos
personales, grupos de origen, resolución y condiciones de uso; excluir las
que no cumplan. Completar anotaciones manualmente y verificar independencia
de train/validation/test. No usar estos IDs para afirmar calidad del detector.

## Enseñar objetos con ejemplos propios

Propuesta de flujo posterior: elegir categoría de objeto y dibujar caja sobre
un fotograma autorizado; registrar ejemplos diversos (objetos y fondos
distintos, distancias, oclusión, luz), negativos revisados y procedencia.
Reutilizar CVAT y el flujo de extracción offline; la interfaz/captura en
directo se coordinará con Miguel antes de tocar su código. Una etiqueta por
imagen no basta para supervisar localización; para nuevas clases se necesita
una taxonomía versionada separada de los IDs COCO actuales.

Entrenar una versión candidata offline, con datos anteriores y nuevos para
medir olvido de clases. Reservar test independiente. Comparar por clase
precisión/recall, cobertura, falsos avisos, CPU/RSS, latencia y estabilidad;
energía requiere instrumentación. Exportar a ONNX solo con contrato y revisión
de pesos nuevos, y mantener rollback. No autoactualizar pesos en producción
a partir de predicciones o de una corrección aislada.

El detector ligero sigue siendo la ruta de inferencia principal hasta tener
evidencia; un detector abierto podría emplearse para anotación asistida
offline o consultas acotadas si supera las pruebas de licencia y coste.
Ningún modelo conoce todos los objetos ni permite inferir culpabilidad a
partir de imágenes. Eventos físicos observables y revisión humana siguen
el acuerdo pendiente en #48/#52.

Progreso: 24% integrado, sin criterios nuevos. El selector solo prepara
candidatos de corpus; no se ha aplicado a CSV reales ni se ha entrenado un
modelo. Checkout local bloqueado por DNS; pruebas propuestas para CI.


## ShelfWise: acceso parcial explícito (26/12)

[SKUs on shelves PL](https://huggingface.co/datasets/shelfwise-by-form/SKUs_on_shelves_PL)
declara CC BY 4.0, 27.247 imágenes y anotaciones de SKU en formato COCO.
El fundador aprueba explorar esta alternativa; aún no hay admisión de
copias para entrenamiento. El ZIP de 11,4 GB no se descarga entero.
El visor del proveedor y la resolución del dominio fallaron en la primera
sesión. Una consulta posterior desde otro equipo permitió contrastar el
índice y la licencia declarada por imagen.

La herramienta aislada `tools.shelfwise_range` no descarga nada al
importarse. Requiere revisión completa de 40 caracteres, tamaño exacto
en bytes y ETag fuerte entre comillas, registrados independientemente.
La revisión completa publicada del README es
`38c0bf53dcc6cd7c0ea18559596eec0daea38fc5`. Conservar el tamaño exacto
y el ETag del ZIP en custodia. Para un expediente nuevo autorizado,
obtenerlos en un paso separado mediante una solicitud de un byte
(sin fallback a descarga completa):

```bash
python -m tools.shelfwise_range --revision 38c0bf53dcc6cd7c0ea18559596eec0daea38fc5 \
  --probe --output private/shelfwise-pin.json
```

Conservar ese recibo; no es una verificación criptográfica de todo el ZIP.
El siguiente comando es un ejemplo de parámetros, **no valores
verificados ni una ejecución automática**:

```bash
python -m tools.shelfwise_range --revision "$REVISION" --size "$SIZE" \
  --etag "$ETAG" --output private/shelfwise-index.json
```

Por defecto solo recupera el directorio ZIP: 32 MiB de presupuesto
acumulado, 128 solicitudes, máximo 16 MiB por lectura. Los límites
configurables no superan 128 MiB y 256 solicitudes. Se exige HTTP 206,
Content-Range, tamaño, ETag y codificación exactos; un 200, redirección
no autorizada, cambio de versión o presupuesto agotado falla sin leer
el cuerpo de esa respuesta. Se permiten hasta cuatro redirecciones HTTPS aprobadas por solicitud,
se cierran sin leer el cuerpo. El contador mide rangos lógicos, no saltos HTTP.
No hay reintentos, proxy ambiental, credenciales ni descarga completa alternativa. El servidor podría
no soportar estas condiciones; detenerse sin relajar controles.

Tras inspeccionar el índice y aprobar la copia concreta, `--member`
permite recuperar un miembro exacto a un archivo nuevo elegido por el
operador, no una ruta del ZIP. Solo ZIP almacenado/deflate, sin cifrado,
hasta 16 MiB descomprimidos y con comprobación CRC. Un JSON mayor no
cabe en este perfil y requiere otro plan. El informe de índice y el
SHA-256 del miembro no certifican el SHA del ZIP íntegro, procedencia,
licencia ni derechos de terceros. No ejecutar sobre fuentes privadas.
El acceso parcial no prueba independencia, exhaustividad ni pertinencia.

Antes de usar anotaciones, comprobar origen, licencia por versión,
personas ajenas, pertenencia a grupos y ausencia de solapamiento con
corpus previos. Los IDs SKU no son IDs COCO; `unknown_product` y
`unreadable` no son negativos de Bottle. Mantener el lote explorado en
TRAIN, fuera de TEST y sin promoción automática. Pruebas CI usan ZIP
fabricado y transporte en memoria, nunca acceso de red.

### Perfil BZIP2 para el archivo observado

El [contraste de la revisión](https://github.com/SantiagoMB7766/Sanvic/pull/508#issuecomment-8092617952)
encontró **27.244 JPEG**, tres menos que la ficha, y `annotations.json`.
Los 27.245 miembros usan el método 12 (BZIP2). La opción `--member`
anterior los rechaza. La [comprobación documental en custodia](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-8094178748)
vinculó las 27.244 filas a miembros del archivo y a la declaración CC BY
4.0 del proveedor. Hubo alertas geométricas en 4.712 imágenes. La [selección
de tres fotos](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-8094297540)
se preparó con un lector privado para revisión humana del alcance y posible
anotación. Sus 24 cajas SKU no se trasladaron a Bottle. No hay motivo para
repetir esa adquisición.

Para una operación nueva, `tools.shelfwise_bzip2` separa la lectura del
directorio y la de **un solo miembro aprobado**. Cada operación inicia
su propio lector de rangos de #508. El host registra y limita el acumulado
de operaciones, valida previamente el origen y conserva el índice asociado
a la revisión, tamaño y ETag. Un cambio de método, perfil o estructura
requiere una nueva revisión. Ejemplo de integración; las llamadas a
`inventory` y `open_member` implican red:

```python
from tools.shelfwise_bzip2 import Archive, inventory, open_member

# Fase documental: identidad del sondeo autenticada por el custodio.
source = Archive(revision, archive_size, etag)
entries = inventory(source)
# El custodio archiva el índice y decide por separado el alcance exacto.

# Fase de lectura: el host recupera la fila del índice ya autorizada.
item = custodian.resolve_member()
with open_member(item, current=custodian.current, scratch=private_directory) as (stream, sha):
    custodian.inspect_verified_stream(stream, sha)
```

`current(item)` debe comprobar contra el registro externo el miembro
completo, identidad del archivo, operador, finalidad, vigencia y retirada.
Solo `True` habilita continuar. Se consulta antes de iniciar la lectura,
entre bloques y antes de entregar el flujo. El host controla la revocación
durante el consumo, las copias retenidas y el directorio privado. Una
operación nativa o de red ya iniciada puede terminar antes de parar.

El índice exige entradas consecutivas, sin cifrado, descriptor de datos
ni extras locales; admite el desplazamiento ZIP64 del directorio. La
cabecera local debe coincidir con la fila. El presupuesto de transferencia
es `item.transfer_bytes` en `item.requests` rangos: cabecera y nombre
ASCII, luego bloques de hasta 1 MiB. Los JPEG numéricos admiten hasta
2 MiB comprimidos y 2 MiB expandidos, en memoria. Solo `annotations.json`
admite hasta 24 MiB comprimidos y 224 MiB expandidos (observados
23.177.473 y 223.141.102 bytes). Requiere un temporal en el directorio
privado elegido; se cierra al salir sin garantía de borrado seguro.
Verificar espacio y autorización para ese temporal antes de usarlo.
Se exige fin de un único flujo BZIP2, longitud exacta y CRC antes de
ofrecer el contenido con su SHA-256. No se decodifican imágenes ni se
interpretan etiquetas. El formato ZIP y el ETag no autentican derechos.

### Cotejo local de las tablas SKU

`tools.shelfwise_audit.audit_skus` recibe el flujo binario de `annotations.json`
desde el byte cero. En una operación autorizada, sustituir la llamada de
inspección del ejemplo anterior por:

```python
from tools.shelfwise_audit import audit_skus

# Dentro del contexto de open_member. El índice completo y el permiso
# para este uso proceden de la custodia, fuera del documento inspeccionado.
report = audit_skus(stream, entries, sha, current=custodian.current)
```

Entregar el índice de `inventory` íntegro, en orden físico, estable y
autenticado para la misma revisión. La función comprueba continuidad y
consistencia de las entradas recibidas. Solo el custodio puede acreditar
que no falta una sección del índice, que el SHA se obtuvo del miembro
autorizado y que se mantiene la autorización de lectura y tratamiento.
El informe contiene la huella del documento y recuentos. Conservarlo
en privado. No se leen imágenes ni se abren rutas indicadas en el JSON.

Perfil cerrado para este proveedor:

- Objeto UTF-8 con `images` y `categories` antes de `annotations`,
  `licenses` con una única declaración de CC BY 4.0 (ID 0), e `info`
  opcional de hasta ocho niveles bajo la raíz de ese campo. Sin otras
  tablas ni claves duplicadas. Cada fila o valor `info` admite 65.536
  caracteres como máximo, incluida su sintaxis. Enteros de hasta 24
  caracteres; decimales finitos de hasta 32 con exponente decimal efectivo
  entre −24 y 24. Las coordenadas se contrastan en decimal exacto.
- Una fila por JPEG, nombre único y licencia 0. Dimensiones enteras
  entre 1 y 65.535. IDs enteros únicos por tabla en `[0, 2⁶³)`; para
  anotaciones, en `[0, 3.000.000)`. Hasta 100.000 miembros y 100.000
  categorías. Se exigen las dos categorías auxiliares de `N/A`.
  Cada anotación debe enlazar una imagen y una categoría existentes.
- `invalid_boxes` cuenta rectángulos xywh sin área positiva o fuera del
  lienzo. `invalid_segmentations` cuenta filas con al menos un polígono
  de menos de tres pares, longitud impar o coordenadas inválidas o fuera
  de rango. Las alertas pueden coincidir; `images_with_alerts` cuenta
  cada imagen afectada una sola vez. No se comprueba topología, adecuación
  de la caja al producto ni exhaustividad. Los defectos de estructura,
  licencia o vínculo abortan el informe. Ni una segmentación vacía ni una
  imagen sin filas acreditan ausencia de botella.

Una pasada, bloques de hasta 64 KiB, sin almacenar las filas de anotación.
El estado crece con imágenes y categorías, más 3.000.000 bytes para los
IDs de anotación y la ventana de lectura. El flujo debe ser bloqueante
y entregar lecturas completas. `current` se consulta antes y después
de cada lectura y antes de devolver el resultado; una operación en curso
puede terminar. Se exige EOF, longitud, CRC y SHA-256 coincidentes. El host
cierra el flujo. Pruebas sin red: `python -m pytest -q tests/test_shelfwise_audit.py`.
El contraste de volumen usa datos fabricados. No se ha repetido el acceso
al JSON del proveedor con este módulo.

## Propuestas para el clasificador experimental Bottle 39

`tools.bottle_supervision.supervise` prepara el objetivo binario en memoria.
Se aplica a la agenda completa de **TRAIN** de un ajuste, tras comprobar en
custodia la adjudicación de cada caja, la cobertura de la foto, el parentesco,
las exclusiones y la autorización para aprender de ellas. Las claves `view`
y `family` son enteros locales de 0 a 2⁶³−1. Asignar una vista por imagen y
transformación; conservar la familia del original en todas sus variantes.
El programa comprueba unicidad de `view` dentro del lote. La independencia,
la identidad de los medios y el permiso efectivo requieren evidencia externa.
No pasar rechazos, retenciones, huecos, propuestas humanas sin adjudicar ni
cajas de productos comerciales como si fueran referencias Bottle.

```python
from sanvic.object_evaluation import Box, ObjectBox
from tools.bottle_supervision import TrainingFrame, supervise

visible = Box(0.1, 0.1, 0.3, 0.8)
other = Box(0.6, 0.1, 0.9, 0.9)
frame = TrainingFrame(view=0, family=0, partition="train", coverage="partial",
                      bottles=(ObjectBox(39, visible),), ignored=(),
                      proposals=(visible, other))
first, second = supervise((frame,))[0]
assert first.index == 0 and first.weight == 0.5
assert second.kind == "unreviewed" and second.weight == 0
```

Entregar tuplas de cajas `xyxy` normalizadas en el mismo lienzo. Para
`partial` se requieren positivas autorizadas individualmente. Una zona
ignorada que interseca la propuesta con área positiva veta su uso. Si la
propuesta toca el interior de **una sola** botella y alcanza IoU ≥0,50
según `box_iou`, recibe `positive` y el índice de esa referencia. Cualquier
otro solape de área positiva con botellas queda como `ambiguous`. La mera
tangencia de bordes se considera disjunta. Una propuesta disjunta solo
recibe `negative` en `exhaustive` (con botellas) o `absent` (ausencia
explícita de botella). Ambos estados requieren revisión completa y ninguna
zona ignorada. La negativa se refiere exclusivamente a la clase 39; puede
haber otros objetos. No usarla como fondo para aprender *objectness*.

Una fila de salida por propuesta, en el orden recibido. **Descartar antes
de calcular la pérdida** las de peso cero; así se evitan contribuciones de
desconocidos, ambigüedades y exclusiones incluso con características inválidas.
Cada signo recibe la mitad de la masa total. Dentro de cada signo se divide
por igual entre familias con soporte y luego entre sus vistas con soporte.
La parte positiva de la vista se divide entre las botellas representadas
y después entre sus propuestas. La parte negativa se divide entre sus
propuestas admitidas. La masa de un signo ausente queda sin asignar.
Conservar los pesos al formar minilotes. Registrar aparte las referencias
sin propuestas y los grupos sin soporte. Estos índices no definen el
emparejamiento uno a uno de la evaluación.

Límites: 4.096 vistas, 500 referencias y zonas ignoradas en conjunto por
vista, 8.400 propuestas por vista, 262.144 por ajuste y hasta 16.800.000
pares propuesta–referencia o zona. Si se exceden, detener el ajuste.
Pruebas fabricadas: `python -m pytest -q tests/test_bottle_supervision.py`.

### Cotejo de propuestas sobre píxeles enteros

Cuando las cajas proceden de una cuadrícula entera, usar
`tools.bottle_pixels.supervise_pixels` antes del ajuste. Conservar en custodia
las coordenadas originales `xyxy`, con el extremo derecho e inferior excluidos.
Normalizar cada entero con `/` por el tamaño de su eje en Python. Pasar una
pareja `(alto, ancho)` por vista en el orden de la agenda. Cada dimensión
debe estar entre 1 y 2³¹−1. El control reconstruye la cuadrícula y exige
igualdad al normalizar de nuevo. Una caja subpíxel que no coincide exactamente
se rechaza; no redondearla para hacerla pasar. La coincidencia con una rejilla
no acredita identidad, dimensiones reales ni origen de la anotación.

```python
from tools.bottle_pixels import supervise_pixels
from tools.bottle_supervision import TrainingFrame
from sanvic.object_evaluation import Box, ObjectBox

ref = ObjectBox(39, Box(1 / 3, 0, 1, 1))
view = TrainingFrame(0, 0, "train", "partial", (ref,), (),
                     (Box(1 / 3, 0, 2 / 3, 1),))
check = supervise_pixels((view,), ((1, 3),))
assert check.ties == ((0,),) and check.conflicts == ((0,),)
assert check.targets is None
```

En este ejemplo la propuesta cubre un píxel de dos. La división en binario
de las coordenadas hace que `box_iou` quede por debajo de 0,50. El cotejo usa
áreas enteras y compara el doble de la intersección con la unión. `ties`
registra igualdades exactas cuando hay una sola referencia solapada y ninguna
zona de exclusión. `conflicts` registra diferencias de decisión o índice de
referencia con `supervise`. Ambas tuplas contienen índices de propuestas desde
cero por vista, conservando el orden, las repeticiones y las vistas vacías.

Si existe alguna discrepancia, se retienen los objetivos y pesos de **todo**
el ajuste: un cambio de soporte puede redistribuir pesos entre familias.
Conservar los índices para revisión en custodia. No cambiar el corte, desplazar
una caja, eliminar filas ni recomponer los pesos por minilotes. En ausencia
de conflictos `targets` es la salida de `supervise` sin cambios. Rigen los
mismos límites, con un recorrido adicional acotado por el mismo número de
pares. Este diagnóstico carece de acceso a imágenes y no modifica la evaluación.
Pruebas: `python -m pytest -q tests/test_bottle_pixels.py`.

### Entrenar un clasificador experimental de propuestas

`tools.bottle_fit.fit_pixels` ajusta en memoria una regresión logística
binaria para ordenar propuestas. Usar una única agenda TRAIN completa con
cajas originalmente enteras. Congelar el significado, orden y escala de los
descriptores y la penalización antes de contrastar el resultado. Una propuesta
no generada no se puede recuperar cambiando su orden.

El custodio autentica la autorización para el ajuste, vincula el proveedor
a las vistas, propuestas y versiones exactas, y comprueba la vigencia durante
la operación. `active()` debe confirmar ese mismo alcance con `True`. La
función lo consulta antes y después del cotejo geométrico, antes y después de
pedir cada descriptor, durante la minimización y antes de devolver el resultado.
El proveedor debe comprobar el alcance dentro de sus propias lecturas. Una
clave local coincidente no demuestra que los datos suministrados sean auténticos.

Ejemplo **exclusivamente con dos propuestas inventadas**:

```python
from sanvic.object_evaluation import Box, ObjectBox
from tools.bottle_fit import Features, fit_pixels
from tools.bottle_supervision import TrainingFrame

left, right = Box(0, 0, 0.5, 1), Box(0.5, 0, 1, 1)
view = TrainingFrame(13, 1, "train", "exhaustive",
                     (ObjectBox(39, left),), (), (left, right))
samples = {(13, 0): Features(13, 0, (0.8,)), (13, 1): Features(13, 1, (-0.8,))}
result = fit_pixels(
    (view,), ((10, 20),), dimensions=1, penalty=0.01,
    features=lambda key, i: samples[key, i], active=lambda: True,
)
assert result.positives == result.negatives == 1
assert result.coefficients[0] > 0 and result.gradient_inf <= 1e-9
```

La función pide `Features(view, proposal, values)` en orden de entrada,
una vez por propuesta de peso positivo. `view` es la clave local de la
vista y `proposal` el índice original desde cero dentro de ella. `values`
es una tupla de 1 a 96 `float` de Python entre −1 y 1. Se rechazan conflictos
de `supervise_pixels`, falta de cualquiera de los signos o exceso de carga
antes de pedir el primer descriptor. Límites adicionales: 65.536 filas
activas y 1.048.576 elementos en la matriz incluyendo el intercepto.

Con `y` en {−1, +1} y `s = intercept + coefficients · values`, se minimiza
la suma de `weight * log(1 + exp(-y*s))` más `penalty/2` por la norma
cuadrática de todos los parámetros, incluido el intercepto. `penalty` es un
`float` entre 0,0001 y 1. Se usan los pesos originales de `supervise`. Newton
en doble precisión comienza en cero y admite hasta 32 pasos con búsqueda
por retroceso acotada. Si la norma máxima del gradiente no baja hasta 10⁻⁹
o se retira el acceso, se interrumpe sin devolver un ajuste parcial.

El objetivo y el gradiente describen la optimización en TRAIN. Los
coeficientes son derivados sujetos a custodia; no se guardan automáticamente.
El valor `s` sirve para ordenar. La calibración, la elección de umbral,
la evaluación independiente y la promoción exigen evidencia propia.
Pruebas: `python -m pytest -q tests/test_bottle_fit.py`.
