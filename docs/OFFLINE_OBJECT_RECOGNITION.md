# Reconocimiento experimental por ejemplos

La herramienta local aprende etiquetas de objetos inanimados a partir de
recortes autorizados. Usa `ObjectPrototypes` y no necesita COCO. Los modos
de ejemplos y lotes construyen prototipos en memoria; el modo `catalog`
permite guardar y recuperar sus sumas y recuentos. El detector, la
asociación geométrica, el seguimiento y los formatos compartidos siguen
independientes. No se guardan imágenes ni embeddings individuales.

## Probar

Con el entorno de Sanvic instalado, preparar recortes locales PNG/JPEG de
objetos individuales y proporcionar el ONNX exacto. El modelo no se descarga
al ejecutar la herramienta. Se verifica tamaño (10.178.712 bytes) y SHA-256
antes de cargarlo; usar el [export de ONNX Model Zoo, revisión `0149c155`](https://huggingface.co/onnxmodelzoo/mobilenetv3_small_100_Opset17/tree/0149c155d0512cb0f19173d797db03003e8537fc),
archivo `mobilenetv3_small_100_Opset17.onnx`. SHA-256 esperado:
`6bfccfd39c49295c353ee96da83eaa47b1a4f2fbbfc300f39779ca8dee9c73b7`.

Desde la raíz del checkout (una línea en PowerShell):

```bash
python -m tools.recognition_lab --weights /ruta/local/mobilenetv3_small_100_Opset17.onnx \
  --example botella=/ruta/local/botella-a.png --example botella=/ruta/local/botella-b.png \
  --example taza=/ruta/local/taza.png --example reloj=/ruta/local/reloj.png \
  --image /ruta/local/consulta.png --compare /ruta/local/botella-a.png \
  --min-similarity 0.30 --min-margin 0.08
```

`label` es la categoría aceptada o `null`; `candidate` puede conservar la
mejor categoría única incluso al abstenerse. La similitud coseno y el margen
no son probabilidades. `pair_similarity` compara los dos recortes si se
proporcionó `--compare`; no identifica una instancia ni acredita continuidad.
Los umbrales son obligatorios y los del ejemplo son de demostración. La
CLI acepta hasta 64 ejemplos y archivos locales regulares de hasta 8 MiB.
Usar entradas de confianza: el límite de píxeles se comprueba después de
decodificar y no constituye un límite de memoria del decodificador nativo.
Se ignora la orientación EXIF; preparar los recortes en la orientación deseada.
Una abstención ante una imagen válida (por similitud, margen, empate o
falta de detalle) devuelve estado 0. Una consulta inválida devuelve JSON
con `reason: "invalid_image"` y estado 2. Un fallo de modelo, ejemplos o
comparación solicitada produce un error de CLI sin resultado parcial.

### Evaluar un lote local

Preparar un CSV UTF-8 junto a los recortes, con rutas relativas a la carpeta
del CSV. `group` debe incluir todas las vistas de una instancia y los orígenes
o sesiones relacionados; usar el grupo más amplio si la independencia es
dudosa. `unknown` marca explícitamente un distractor fuera del catálogo.

```csv
id,split,group,label,path
b1,example,mesa_a,botella,recortes/botella-a.png
t1,example,mesa_a,taza,recortes/taza-a.png
b2,query,mesa_b,botella,recortes/botella-b.jpg
n1,query,mesa_b,unknown,recortes/lata-b.jpg
```

```bash
python -m tools.recognition_lab --weights /ruta/local/mobilenetv3_small_100_Opset17.onnx \
  --batch /ruta/local/lote.csv --min-similarity 0.30 --min-margin 0.08
```

El JSON incluye etiqueta esperada, candidata y aceptada, coseno, margen,
motivo y resultado por consulta; además, soporte por categoría, grupos,
matriz de confusión, cobertura sobre todas las consultas y precisión entre
aceptadas (`null` si no hubo ninguna). Los recuentos omiten las celdas con
cero. Una consulta inválida aparece aparte y devuelve 2; no se cuenta como
rechazo correcto. Un ejemplo inválido invalida el lote. Se rechazan IDs,
rutas y bytes duplicados, grupos que cruzan los dos lados y rutas que salen
de la carpeta del CSV; esto no detecta variantes visuales ni certifica que
los grupos sean independientes. Límites: 64 ejemplos y 512 consultas. El
informe sale por stdout: guardar los CSV y JSON en un directorio privado.
Separar los CSV de desarrollo y validation; el test reservado no se abre
para elegir ejemplos, umbrales o modelos.

### Diagnosticar los detectores sin repetir inferencia

Sobre referencias **revisadas y exhaustivas para la clase objetivo** y
exports JSONL completos, ejecutar una vez por detector. Usar cero o una caja
objetivo por imagen en la referencia; una fila vacía declara ausencia
verificada de esa clase. Conservar todas las clases en las predicciones.

```bash
python -m tools.recognition_diagnosis --class-id 39 --min-iou 0.5 \
  --score-threshold 0.4 --annotations /ruta/local/bottle-reviewed.jsonl \
  --predictions /ruta/local/yolox.jsonl
```

Separa falta de export, ausencia de cajas por encima del score, cajas sin
solape, solape insuficiente y confusión entre cajas bien localizadas. Elige
por IoU, luego score y orden del export, sin usar la clase; registra si también
hay una caja admisible de la clase correcta. Un solape bajo puede corresponder
a otro objeto: es una señal espacial, no prueba de una detección del blanco.
Los frames sin referencia quedan sin puntuar. El informe no sustituye al
[comparador por grupos](COMPARE_GROUPED_OBJECTS.md) ni calcula mAP.

## Modelo y frontera de integración

MobileNetV3-Small se eligió por disponibilidad de un export FP32 para CPU
y por reutilizar OpenCV DNN sin instalar PyTorch ni otro runtime. ONNX Model
Zoo declara Apache-2.0 para el export y
[timm declara Apache-2.0 para el checkpoint de ImageNet-1k `76b303e`](https://huggingface.co/timm/mobilenetv3_small_100.lamb_in1k/tree/76b303ec28c466e9df37f4745dfb7aef20ab87ae);
los pesos y sesgos de la proyección y del clasificador coincidieron
exactamente entre ambos. Esto no resuelve derechos sobre los datos de
preentrenamiento ni autoriza su redistribución o uso comercial. DINOv2-S/14
es una segunda opción de calidad (384 dimensiones, ~88 MB en el
[checkpoint general](https://huggingface.co/facebook/dinov2-small/tree/ed25f3a31f01632728cabb09d1542f84ab7b0056),
Apache-2.0 declarada); no se descargó ni se midió. Windows no se ha probado.

`MobileNetEmbedding.extract(crop_bgr)` recibe un arreglo `uint8` de tres
canales. Conserva la proporción usando bicúbica, RGB y la normalización de
ImageNet, con relleno cero en el espacio normalizado a 224×224; esta receta
difiere del recorte central del clasificador de timm. Devuelve 1.024 valores
finitos de norma L2 unitaria del nodo anterior a los logits. Valida forma,
tipo y norma de la salida. Los recortes uniformes o que no preservan 16
píxeles en ambos ejes se abstienen. Un recorte ambiguo todavía puede
obtener un coseno alto: los umbrales deben contrastarse con distractores.

Un futuro adaptador puede pasar un recorte BGR del detector a `extract`
y luego a `recognize`, con prototipos construidos en el mismo espacio.
Usar una instancia serialmente. El resultado representa una hipótesis
semántica, separada de identidad, geometría y seguimiento.

## Resultados de desarrollo

Cuatro fotografías de [BeerBB-1K](CORPUS_BOTTLE_REVIEW.md) (CC BY-SA 4.0,
revisión fija y cajas de origen; las cuatro del mismo grupo conservador)
aportaron dos ejemplos y dos consultas de botella. Del
[corpus público 002](../examples/public-corpus-002/README.md) se usó un
recorte preliminar de taza y uno de reloj como ejemplos, y fotos de
ladrillo, césped y grava como desconocidos de desarrollo. Una taza y un
reloj dibujados completaron las consultas. Sin revisión humana independiente
de esas referencias ni test reservado.

| Consultas | Candidata correcta | Aceptadas al 0,60/0,08 inicial | Aceptadas al 0,30/0,08 posterior |
|---|---:|---:|---:|
| Botella real | 2/2 | 0/2 | 2/2 |
| Taza y reloj dibujados | 2/2 | 0/2 | 0/2 |
| Texturas desconocidas | — | 0/3 | 0/3 |

El segundo punto se eligió **después** de observar el mismo lote; solo
demuestra el recorrido. Similitudes de las dos consultas de botella:
0,369 y 0,473. Una comparación entre dos recortes de botellas dio 0,410,
frente a 0,086 entre una botella y grava. No se estimó generalización,
precisión comercial, rechazo de distractores difíciles ni calibración en ese
primer ensayo.

Apple M3 ARM64/macOS 27.2.1, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14.0.
Tres procesos: 30 extracciones calientes por proceso (preparación y red,
sin decodificación), medianas 4,78–4,80 ms de pared; 300 consultas directas a
`ObjectPrototypes.predict` por proceso, ~0,010 ms. Carga 16,37–26,25 ms;
primera extracción 7,42–14,19 ms. RSS pico de proceso 125,5–127,6 MiB.
OpenCL apagado; se pidió un hilo y OpenCV informó 8. Cinco repeticiones de
extracción por proceso idénticas bit a bit; mismos resultados en los tres
procesos. Ensayo de desarrollo de la misma receta, sin medir energía ni
presupuesto del motor completo.

Para comprobar la red exacta de forma opt-in, sin descargar pesos en CI:

```bash
SANVIC_RECOGNITION_MODEL=/ruta/local/mobilenetv3_small_100_Opset17.onnx \
  python -m pytest -q tests/test_offline_object_recognition.py
```

### Catálogo persistente

[DEC-M-RECOGNITION-CATALOG r1](https://github.com/SantiagoMB7766/Sanvic/commit/e9ae36ead89fed3a1655958c7028dba88cd92996)
añade un modo local experimental para macOS y Linux. Desde la raíz del
repositorio y con el entorno de Sanvic activo, indica los pesos ONNX
aprobados y tres recortes PNG/JPEG locales de objetos inanimados:

```bash
MODEL=/ruta/local/mobilenetv3_small_100_Opset17.onnx
EXAMPLE=/ruta/local/botella-ejemplo.jpg
MORE=/ruta/local/otra-botella.jpg
QUERY=/ruta/local/botella-consulta.jpg
DIR=$(mktemp -d "$HOME/sanvic-recognition.XXXXXX")
CAT="$DIR/objetos.json"

python -m tools.recognition_lab catalog --file "$CAT" create
python -m tools.recognition_lab catalog --file "$CAT" add --revision 0 \
  --weights "$MODEL" --example "botella=$EXAMPLE"
python -m tools.recognition_lab catalog --file "$CAT" list
python -m tools.recognition_lab catalog --file "$CAT" add --revision 1 \
  --weights "$MODEL" --example "botella=$MORE"
python -m tools.recognition_lab catalog --file "$CAT" classify \
  --weights "$MODEL" --image "$QUERY" --min-similarity 0.30 --min-margin 0.08
python -m tools.recognition_lab catalog --file "$CAT" delete --revision 2 botella
python -m tools.recognition_lab catalog --file "$CAT" recover --output "$DIR/recuperado.json"
python -m tools.recognition_lab catalog --file "$DIR/recuperado.json" list
```

Cada invocación usa un proceso nuevo. `add` acepta varios `--example
ETIQUETA=ARCHIVO` en una única transacción; cada etiqueta nueva se crea al
darle su primer ejemplo. Consulta `list` para obtener la revisión de la
siguiente mutación. Usa instancias y vistas distintas: el catálogo no
guarda identidades de ejemplo para detectar duplicados entre sesiones.
Los umbrales del ejemplo son diagnósticos; la consulta puede abstenerse.

El JSON guarda solo identificación y compatibilidad del extractor, revisión,
etiqueta, recuento y suma float64 original (hasta 64 categorías, 64 ejemplos
por categoría, 1.024 valores por suma y 2 MiB por archivo). No guarda fotos,
rutas, ejemplos únicos ni probabilidades. La suma no se renormaliza al
restaurarla; una suma cancelada se conserva y no puntúa mientras su norma
sea ≤ `1e-12 × count`. Se tolera redondeo de hasta `1e-12 × count` en la
cota superior de la norma.

Usa un directorio privado propio (modo `0700`) en un sistema de archivos
local que soporte `flock`, reemplazo atómico y `fsync`. El bloqueo se
mantiene hasta el final de la transacción; no borres `.recognition.lock`
ni edites o muevas los archivos manualmente mientras se usan. El temporal
privado se sincroniza antes de publicar y luego se sincroniza el
directorio. Ante error de finalización tras publicar, comprueba la revisión
antes de reintentar. Las pruebas inyectan fallos; no reproducen un corte
eléctrico real. Una terminación brusca puede dejar un temporal privado
inactivo; no se usa como revisión ni como copia de recuperación. Los
temporales pueden acumularse con interrupciones repetidas: r1 no aplica
una cuota de almacenamiento conjunta ni los limpia automáticamente.

`recover` valida `objetos.json.previous` y escribe una copia con otro
nombre en el mismo directorio, sin alterar el original ni la copia
anterior. La lectura ordinaria rechaza los archivos inválidos. Borrar una
etiqueta afecta al catálogo activo; la copia anterior puede conservarla y
una recuperación explícita puede reintroducirla.
La validación de la copia comprueba su formato y extractor; no acredita
que pertenezca a la historia del catálogo activo. La recuperación de r1
presupone un directorio privado que conserva la copia publicada por el
propio catálogo, sin sustituciones manuales por copias de otro origen.

### SEM-01: recortes reales de desarrollo

Se reutilizaron cuatro fotos BeerBB (CC BY-SA 4.0, cajas fuente, un grupo;
cantidad de instancias físicas no certificada) y los recortes de taza (CC0)
y reloj (dominio público declarado) del 002, en dos grupos de procedencia.
Se añadieron 12 vistas de seis instancias de los archivos Berkeley RGB
[YCB](https://ycb-benchmarks.s3.amazonaws.com/index.html), Calli et al.,
CC BY 4.0 (solo seis prefijos HTTP acotados, 48 MiB transferidos, miembros y
huellas registrados localmente). Cuatro recortes de dos fotogramas de
[KITchen, revisión `2f635db`](https://github.com/KITchen-Dataset/KITchen/tree/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6)
venían del visor `train` (Younes y Asfour, CC BY-SA 4.0 explícita para las
imágenes; blobs fuente cotejados). Se separó YCB por origen de KITchen y
se mantuvieron juntas todas las vistas de cada instancia. Se revisó
visualmente cada recorte antes de ejecutar el clasificador. Son etiquetas
de recorte de desarrollo, no referencias exhaustivas de escena ni revisión
humana independiente. No se usaron Open Images, COCO ni el corpus 001 sin
referencias. No hay validation ni se abrió test.

Las 16 consultas corresponden a diez objetos seleccionados en dos grupos:
cuatro vistas de dos botellas plásticas, dos de una taza, y diez consultas
de siete distractores (tres tipos de lata, copa, dos vasos sin asa y cartón
con tapón). Se aprendieron botella, taza y reloj; reloj tuvo cero consultas.
Con margen 0,08, las etiquetas y recortes permanecieron fijos:

| Catálogo / coseno mínimo | Ejemplos / grupos | Aciertos / 6 conocidos | Rechazos correctos / 10 desconocidos | Falsas aceptaciones | Cobertura | Precisión aceptadas |
|---|---:|---:|---:|---:|---:|---:|
| Original / 0,60 | 4 / 3 | 0 | 10 | 0 | 0/16 | — |
| Original / 0,30 | 4 / 3 | 3 | 10 | 0 | 3/16 | 3/3 |
| Dos fotos BeerBB extra / 0,60 | 6 / 3 | 0 | 10 | 0 | 0/16 | — |
| Dos fotos BeerBB extra / 0,30 | 6 / 3 | 2 | 9 | 1 | 3/16 | 2/3 |
| Sustituir una BeerBB por PET de otra fuente / 0,30 | 4 / 4 | 3 | 10 | 0 | 3/16 | 3/3 |

La sustitución fue un contraste exploratorio posterior en las mismas
consultas. Usó [*Plastic Water Bottle.jpg*](https://commons.wikimedia.org/wiki/File:Plastic_Water_Bottle.jpg)
de Kykywinks, obra propia CC BY-SA 4.0, original cotejado con el SHA-1 de
Commons. Aumentó el coseno en 3/4 vistas de botella, sin recuperar la cuarta.
Las cuatro botellas originales dieron cosenos 0,280–0,377 y las dos
vistas de taza 0,188–0,253; el candidato original era correcto en 6/6.
Esto explica por qué 0,60 rechazó incluso los recortes válidos aquí: el
coseno de un extractor ImageNet genérico y una media por categoría no
alcanza ese valor con este cambio de forma/material/vista y apoyo escaso.
El experimento no aísla la causa ni calibra el coseno como probabilidad.

Matriz a 0,30, por filas esperadas: original y sustitución
`botella→botella 3, abstención 1; taza→abstención 2; unknown→abstención 10`;
ampliado `botella→botella 2, abstención 2; taza→abstención 2;
unknown→botella 1, abstención 9`. Sin otro error en consultas aceptadas.
Con la ampliación, una lata de tomate llegó a 0,309 y una vista de taza
pasó a candidata botella pero se abstuvo. A 0,60 las 16 consultas se
abstuvieron. No hay evidencia para cambiar el algoritmo, instalar otro
extractor o escoger umbrales definitivos. Las primeras cuatro condiciones
reusaron 22 embeddings en un proceso local (mediana caliente 5,34 ms de
extracción, sin decode, macOS ARM64/Python 3.12.15/OpenCV 4.14.0; ocho
hilos reportados). No es un perfil de latencia de alertas ni de producción.

**Detectores:** el [diagnóstico histórico](CORPUS_BOTTLE_REVIEW.md#diagnóstico-de-desarrollo)
con IoU 0,5 y score 0,4 conserva 10/10 admisiones; YOLOX-S `4/0/0` y
NanoDet `2/0/2` TP/FP/FN de Bottle. Los exports sin proyección no quedaron
disponibles: los 2 FN podrían ser ausencia, mala localización o clase
incorrecta. No se repitieron forwards de detectores. Una reclasificación
puede aportar si hay cajas aptas con clase errónea; un clasificador de
recortes no recupera por sí solo un objeto sin caja. Comparar ambos en
las mismas cajas, con referencias revisadas y distractores, antes de
promover el laboratorio.

Para el contraste está preparado un lote local de 12 originales YCB de
seis instancias, con hoja ciega sin cajas ni etiquetas propuestas. Antes
de inferir, completar la revisión humana de escena (cajas exhaustivas de
Bottle, distractores, casos dudosos y decisión de admisión) y congelar la
referencia. Sobre las mismas imágenes, conservar exports completos de
ambos detectores y emparejar cajas sin exigir clase. Para cada caja de
referencia revisada, conservar la etiqueta de la detección emparejada y el
resultado del clasificador sobre ese recorte de referencia, con apoyo de
instancias de otro grupo. Medir aparte la reclasificación sobre el recorte
exacto de la caja del detector, cuando exista; incluir distractores
revisados. Usar `recognition_diagnosis` solo en escenas admitidas con cero
o una botella; separar las demás y no declararlas negativas. Reportar
cajas ausentes o insuficientes, errores de clase y abstenciones; un acierto
sobre una caja de referencia no acredita que el detector la localizara.
