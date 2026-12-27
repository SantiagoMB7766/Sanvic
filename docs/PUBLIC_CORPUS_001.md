# Primer corpus público de objetos — preparación y procedencia

8 de diciembre de 2026 · Santiago · #128, continuación de #50.

## Fuente admitida y límites

El usuario eligió expresamente un corpus público con licencia revisada.
Se seleccionaron 16 fotografías de fruta de los propios autores de
[Fruits-360, revisión ffda2d14eada57a0c5537700190b309cfea2e120](https://github.com/Horea94/Fruit-Images-Dataset/tree/ffda2d14eada57a0c5537700190b309cfea2e120).
Se cotejaron 18 blobs del autor: 16 fotografías, LICENSE y readme.md.
La revisión publica [licencia MIT](https://github.com/Horea94/Fruit-Images-Dataset/blob/ffda2d14eada57a0c5537700190b309cfea2e120/LICENSE)
y describe la captura por los autores. El expediente externo conserva esos
archivos exactos, la selección, procedencia, atribuciones, permisos declarados
y verificación de bytes. No se generaliza esta licencia a los repositorios
actuales de Fruits-360 ni a otros exports, fuentes o imágenes.

La admisión se basa en la publicación y licencia de los autores, no en que
la descarga sea pública. MIT exige conservar aviso y licencia; no proporciona
garantías sobre titularidad o derechos de terceros. La revisión técnica no
equivale a una opinión jurídica, un permiso de vigilancia o un lanzamiento.
Se descartaron para esta línea las fuentes con restricción no comercial:
[MVTec D2S](https://www.mvtec.com/research-teaching/datasets/mvtec-d2s) y
[Washington RGB-D](https://rgbd-dataset.cs.washington.edu/dataset.html).
Open Images requiere además comprobar derechos por imagen, trabajo aún pendiente.

Atribución: Horea Muresan, Mihai Oltean, *Fruit recognition from images using
deep learning*, Acta Univ. Sapientiae, Informatica 10(1), 26–42, 2018.
El corpus y su expediente se conservan fuera de Git como
`Sanvic_corpus_publico_Fruits360_01.tar`; aquí no se publican fotos, selección
individual ni huellas del corpus. El paquete contiene originales, PNG,
manifiestos, índices y auditorías; no es una entrega de código.

## Estado real

| Concepto | Estado comprobado |
| --- | --- |
| Medios | 16 fotos; 56.562.105 bytes originales, sin modificación. |
| Preparación | 30.922.685 bytes PNG; máximo 1280 píxeles por lado. |
| Origen | 18/18 blobs del autor cotejados con la revisión fijada. |
| Particiones | Un único grupo conservador, todas las fotos en train. Validation y test vacíos. |
| Referencias | 16 imágenes sin anotar; cero negativos completos. |
| Inferencia | Ninguna predicción usada para preparar etiquetas. |
| Generalización | Sin test reservado, exclusión demostrada de preentrenamientos ni evaluación representativa. |

Se inspeccionó visualmente el contenido de las 16 fotos; no se observaron
personas identificables. Hay primeros planos, fondos, objetos de fondo y
oclusiones; varias vistas comparten frutos y montaje. Una foto no es una
sesión independiente por tener otro nombre. Por precaución se conserva todo
en un grupo, sin repartir variantes entre particiones. La selección es
exploratoria: no representa una cámara de comercio ni acontecimientos.

El auditor aplicado confirma 16 sesiones de un fotograma, un grupo train,
16 huecos de anotación y cero sesiones negativas. El preflight falla por
referencias y soportes ausentes; ese diagnóstico es el resultado correcto.
Los indicadores automáticos de derechos e independencia siguen en falso:
contrastar bytes no certifica decisiones manuales de licencia o muestreo.

## Preparación reproducible de fotografías locales

`sanvic.prepare_image_corpus` recibe el manifiesto y el índice v1 existentes.
Cada entrada declara una imagen de un solo fotograma. Rechaza duplicados,
grupos entre particiones, sesiones extra, cierres inválidos, rutas fuera de
la raíz y bytes distintos de los declarados antes de llamar al decodificador.
La herramienta no inicia descargas ni inferencia y exige una carpeta nueva.

```bash
python -m sanvic.prepare_image_corpus \
  --manifest /ruta/privada/source-manifest.jsonl \
  --media-index /ruta/privada/source-media-index.jsonl \
  --source-root /ruta/privada/source --output /ruta/privada/prepared
```

PNG canónicos `images/frame_000000000000.png`, etc.; manifiesto preparado,
índice de medios y procedencia conservan la correspondencia con los originales.
Se ignora orientación EXIF expresamente. Por defecto, si se supera el lado
máximo, se reduce con INTER_AREA. Se anota sobre los PNG resultantes.
No se arrastran metadatos de los JPEG al PNG.
El orden de la colección no tiene significado temporal. No usarlo para
medir presencia, trayectorias, cadencia de vídeo o latencia de incidentes.

La CLI solicita un hilo a OpenCV por defecto (`--opencv-threads 1`, admite
1–64). El informe registra el número reportado por OpenCV. Es una solicitud
al pool de esa biblioteca, no un límite duro de todos los hilos nativos.
La función reutilizable no modifica la configuración global de su llamante.
El ensayo 020 compara esta política con los nueve hilos observados en el
primer borrador: menos CPU acumulada y RSS, con mayor tiempo de espera.

Límites por defecto: 1.000 imágenes, 16 MiB por archivo fuente, 256 MiB de
fuentes, 512 MiB de PNG, 20 millones de píxeles decodificados por foto y
1280 píxeles por lado preparado. Bytes comprobados antes del parser;
píxeles después de decodificar. No son un límite de memoria nativa o de
tiempo del decodificador. Se procesa una imagen cada vez y se liberan sus
buffers antes de la siguiente. La carpeta debe ser privada y estable;
no se ofrece aislamiento de un sistema de archivos hostil. Un error
manejado elimina la salida creada; un cierre abrupto puede dejarla incompleta.

### Conservar los píxeles de una revisión a resolución nativa

Cuando las cajas se trazaron sobre una fotografía ya orientada, preparar
esa misma vista con `--native-png` y declarar el mayor lado autorizado en
píxeles. En este modo, superar `--max-side` detiene la preparación completa.
Sin un valor explícito, el límite sigue siendo 1280. Ejemplo para un lote
con lado máximo de 4032:

```bash
python -m sanvic.prepare_image_corpus \
  --manifest /ruta/privada/source-manifest.jsonl \
  --media-index /ruta/privada/source-media-index.jsonl \
  --source-root /ruta/privada/source --output /ruta/privada/native \
  --native-png --max-side 4032
```

La API equivalente es `prepare_images(..., native_png=True, max_side=4032)`.
Se codifica el BGR de 8 bits con compresión PNG 3 y se vuelve a decodificar
en memoria para cotejar dimensiones y cada canal de cada píxel. Solo esta
modalidad añade `native_bgr_verified` y `png_compression` a `preparation.json`.
Hay que presupuestar una segunda decodificación y espacio para otra imagen.
Los límites de la [inferencia de imágenes](IMAGE_CORPUS_INFERENCE.md)
se aplican también a la preparación nativa: 20 millones de píxeles por
imagen, 16 MiB por PNG de salida y 256 MiB en total. Se respetan los topes
menores del operador. Los presupuestos de los archivos fuente se comprueban
aparte. Una foto que cabe en JPEG puede superar el límite como PNG.

La igualdad se refiere al BGR obtenido con la orientación EXIF ignorada.
El archivo codificado puede cambiar de huella. Conservar ambas identidades
y cotejar el BGR con la vista revisada mediante los [compromisos de
custodia](CORPUS_BINDING.md). Antes de cambiar la preparación de un lote
ya vinculado se necesita una nueva revisión de sus derivados y permisos.
Ante un exceso de tamaño, conservar el hueco y el original en custodia.
Esta opción no acredita anotaciones, autoriza accesos ni ejecuta modelos.

## Una tarea CVAT, sesiones separadas

Anotar los PNG en una tarea CVAT for images 1.1, sin volteo, con rectángulos
del perfil existente. Exportar solo las imágenes revisadas, ordenadas por
nombre canónico; incluir una imagen vacía únicamente si fue revisada como
negativa. Conservar exactamente el manifiesto que acompañaba esos PNG.

```bash
python -m sanvic.cvat_collection --xml /ruta/privada/reviewed.xml \
  --manifest /ruta/privada/prepared/manifest.jsonl \
  --provenance /ruta/privada/prepared/provenance.jsonl \
  --output /ruta/privada/reviewed.jsonl --label banana=46 --label apple=47 --reviewed
```

Los dos mapeos ilustran clases objetivo, no una taxonomía exhaustiva de estas
fotos. Antes de evaluar se deben etiquetar también otras clases COCO visibles
que entren en el protocolo, resolver ambigüedades y completar la revisión
independiente. Los nombres de archivo no son referencias de clase.

El importador reutiliza `convert_images` y `FrameReader`: valida el XML en
un archivo temporal y convierte el índice del nombre a la sesión correspondiente,
siempre con `frame_index=0`. El ID interno de CVAT no determina esa relación.
No modifica JSONL v1 ni el importador de clips. Conserva imágenes omitidas
como huecos; el manifiesto utilizado se identifica en la metadata privada.
`--reviewed` es una declaración del operador, no una revisión automatizada.
Un cambio de orden exige regenerar las correspondencias y revisar de nuevo.

Usar `--provenance` con el fichero generado por la preparación original.
Se comprueban cabecera, filas completas ordenadas, sesión, huella PNG,
dimensiones y cierre; los tamaños declarados en CVAT deben coincidir con
los PNG declarados, incluso para imágenes vacías revisadas. Si no se aporta
el fichero, se conserva la importación antigua sin ese control. El informe
y la metadata privada identifican el control y la huella de la procedencia.
Esto no vuelve a leer los PNG, no demuestra alineación de contenido ni
verifica los hashes de fuentes originales: mantener la comprobación de
bytes y la revisión manual. El importador de clips mantiene su uso previo.

`unreviewed-reference.jsonl` contiene cero filas, no una fila vacía por imagen.
Después de importar, aplicar `corpus_audit`, `corpus_preflight` y `corpus_media`
con los PNG y su índice. No inferir antes de congelar las referencias y
revisar procedencia, grupos y cobertura según [CORPUS_PROTOCOL.md](CORPUS_PROTOCOL.md).

## Continuidad de la revisión: siguiente sesión

La adquisición ya terminó. Recuperar el TAR externo exacto de #128;
no descargar una selección aproximada ni reconstruirla por nombres de clase.
Si no está accesible, registrar el bloqueo en #50 y recuperar el archivo antes
de anotar. Mantener el original y una copia de trabajo privada; inspeccionar
las rutas del TAR antes de extraer y rechazar miembros que salgan de la raíz,
enlaces y archivos especiales. No subir el paquete, rutas privadas, XML o
referencias a Git.

Sobre la carpeta preparada original, que contiene `manifest.jsonl`,
`media-index.jsonl`, `images/` y `provenance.jsonl`:

1. Verificar bytes y comprobar que el expediente coincide con la revisión de
   origen y las 16 imágenes. Conservar los informes previos; las salidas
   siguientes deben usar nombres nuevos en un directorio privado existente.
2. Fijar por escrito el alcance y mapa de clases antes de inferir. Revisar
   imagen por imagen sobre los PNG canónicos (sin autoetiquetado del modelo
   evaluado). Registrar casos ocluidos, truncados, pequeños y ambiguos conforme
   a CORPUS_PROTOCOL.md; dejar sin exportar lo que no se pueda revisar.
3. Propuesta para este lote exploratorio de 16 fotos: segunda revisión
   independiente de las 16, antes de ver predicciones. Registrar diferencias
   de clase, caja, objetos omitidos, falsas cajas y decisión de adjudicación.
   Si no hay segundo revisor, conservar el resultado como preliminar, sin
   declarar referencias finales ni usar `--reviewed` indebidamente.
4. Exportar CVAT for images 1.1 en orden/nombre canónico y contrastar
   dimensiones de cada imagen con el PNG. Importar con el manifiesto original,
   su `provenance.jsonl` y un mapeo completo de etiquetas, usando el comando de la sección anterior.
   Una fila vacía requiere revisión explícita; una foto sin revisión es un hueco.
5. Conservar XML, mapa, registro de desacuerdos y referencia adjudicada fuera
   de Git. Aplicar los comandos siguientes antes de inferir.

Ejemplo (sustituir las rutas por las del expediente privado;
`prepared` es la raíz que contiene las imágenes, no `prepared/images`):

```bash
python -m sanvic.corpus_media \
  --manifest prepared/manifest.jsonl --media-index prepared/media-index.jsonl \
  --media-root prepared --report reports/media-check-02.json
python -m sanvic.corpus_audit \
  --manifest prepared/manifest.jsonl --annotations reviewed.jsonl \
  --report reports/corpus-audit-02.json
```

Crear previamente `reports/` fuera de Git. Comparar el `manifest_sha256` de
ambos informes. El objetivo del lote revisado es 16 sesiones de un frame
y 16 referencias explícitas si se logra resolver todo; no convertir las
omitidas en negativos ni forzar ese número si quedan casos pendientes.
Comprobar soporte por clase y las negativas completas realmente observadas.
Usar después `corpus_preflight` con clases y mínimos predeclarados del
estudio, siguiendo CORPUS_PROTOCOL.md. Aunque se revisen las 16 fotos,
validation/test permanecen vacíos y el único grupo train no satisface la
separación requerida: no iniciar la comparación representativa #51.

Ampliar con medios autorizados de orígenes y condiciones diferentes,
conservar variantes relacionadas juntas y fijar grupos/particiones antes de
evaluar. No dividir el lote actual para aparentar independencia.

## Cotejo de las dos revisiones

Una vez obtenidas ambas exportaciones de referencia por separado, usar
el [comparador de revisiones](REVIEW_AGREEMENT.md) sobre el mismo
manifiesto preparado. Fijar IoU de cotejo antes de comparar; los frames
no revisados no se convierten en negativos. Adjudicar las discrepancias
sobre los PNG, registrar también la revisión de coincidencias según
el protocolo y preservar las dos entradas originales. No importar
el diagnóstico como anotación ni asumir que coincidencia implica verdad.
Si faltan revisores o datos, no declarar C04 completado.

## Progreso y siguiente entregable

La adquisición, persistencia y expediente completaron C02 con [#130](https://github.com/SantiagoMB7766/Sanvic/pull/130), integrada en main `266b1f1` el 8 de diciembre. Estado integrado: F01–F05 y C01–C02, **28/100**, 0 puntos preparados y 72 pendientes (antes de #130: 24/100). CI posterior al merge: 48071322392 y 48071322017, ambas aprobadas.

C03 no se completa: faltan particiones reservadas y revisión de alineación
con referencias. C04 requiere anotaciones y su control de calidad; C05 exige
la auditoría final de un corpus adecuado y cierre de #50. No se completan
M01–M03, criterios de eventos, integración operativa o rendimiento representativo.
La mejora de consumo del preparador y sus límites se registran en
[EXPERIMENTO_020.md](EXPERIMENTO_020.md), sin atribuirlos a inferencia neuronal.
