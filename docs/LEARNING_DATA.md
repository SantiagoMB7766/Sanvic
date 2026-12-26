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
