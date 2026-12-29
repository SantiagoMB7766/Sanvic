# C05 · Cotejo por imagen antes de congelar

`tools.corpus_binding.audit_binding` comprueba en custodia una selección
DEV de imágenes PNG/JPEG, con una sesión v1 por imagen. Permite detectar,
por ejemplo, un intercambio de clases entre dos cajas que conserva las
claves y los totales por clase, incluso si se recalculan las huellas globales.
Solo admite `train` y `validation`. Una selección con `test` se rechaza
antes de leer referencias o medios. No hay opción para abrir la reserva.

## Preparación independiente

1. Verificar previamente identidad del operador, permisos efectivos por copia,
   finalidad, vigencia, retenciones, adjudicación y versión de las referencias.
   Conservar los expedientes, imágenes, rutas y huellas fuera de Git. Aplicar
   el [protocolo de custodia y linaje](CORPUS_PROTOCOL.md#parentesco-antes-de-congelar).
   El permiso `dev_reference_audit` cubre las referencias. La lectura y
   decodificación de las copias requieren además autorización específica.
2. Preparar el [manifiesto](CORPUS.md), el [índice privado](CORPUS_MEDIA.md)
   y las [referencias](ANOTACIONES.md) v1. Mantener el índice `Origin`
   completo, con históricos, exposiciones y retenciones, aunque solo se
   seleccionen algunas copias. Anclar cada original al `sha256` de su fila
   o incluirlo explícitamente en `related_sha256` si es un derivado.
   No se buscan ni abren originales adicionales.
3. En el expediente revisado, fijar un `CopyEvidence` por sesión en orden
   de manifiesto. `session_id` y `version` son IDs técnicos v1 de 1–64
   caracteres. La versión identifica la revisión exacta de la copia.
   Conservar ancho y alto enteros y los siguientes SHA-256 hexadecimales
   en minúsculas:

   | Campo | Material cotejado por el custodio |
   | --- | --- |
   | `original_sha256` | Bytes del original vinculado |
   | `pixels_sha256` | Bytes BGR `uint8` de la copia, filas contiguas, sin cabecera ni autorrotación EXIF |
   | `geometry_sha256` | Registro de dimensiones originales, orientación, transformación, marco de coordenadas y recorte o cuadro de origen si procede |
   | `permission_sha256` | Expediente de permiso para la copia, operador, finalidad y plazo |
   | `recipe_sha256` | Receta versionada de preparación y decodificación, conversión y vocabulario aplicables |
   | `exposure_sha256` | Registro de exposición y acceso, incluida la incertidumbre declarada en `Origin.exposed` |

4. Calcular `row_commitment(session, origin, evidence, reference_sha256)`
   **desde el expediente de referencia independiente**, antes de recibir
   el candidato. `session` es `CorpusSession`; `origin`, el `Origin`
   seleccionado de esa sesión. `reference_sha256` cubre la línea JSONL
   exacta del cuadro 0, incluido el salto de línea. Cambiar orden de cajas,
   espacios o terminador exige revisar el cambio. La fórmula es
   `fingerprint(["corpus-binding-v1", asdict(session), asdict(origin), asdict(evidence), reference_sha256])`
   con `tools.mvp16.fingerprint`. Incluye copia, grupo, partición y vínculos.
   El orden de los registros del índice histórico puede variar; el orden de
   los enlaces dentro de cada fila forma parte del compromiso.
5. Custodiar y autenticar por separado `BindingCommitment(authority,
   media_index_sha256, rows)`: `authority` es el
   [DevAuthority vigente](CORPUS_PROTOCOL.md#permisos-revocables-y-retenciones-dev),
   `media_index_sha256` identifica el índice completo y `rows` es la tupla
   de compromisos en orden de sesión. La revisión externa debe vincular
   todo ese contenido, incluido el historial y los sellos de archivos
   completos. Regenerar `rows` desde el lote recibido invalidaría el contraste.

## Uso en el proceso local autorizado

El anfitrión aporta las funciones de confianza. `resolve()` recupera el
compromiso autenticado. `current(record_sha256)` comprueba que la revisión
sigue activa; `clock()` da segundos UTC enteros, sin retrocesos, con fin
exclusivo. `media_authorized(compromiso, operador, raíz)` debe verificar
el permiso adicional vigente para **toda** la selección y la raíz local
concreta. Solo se acepta `True` explícito. Usar comprobaciones locales de
vigencia de coste constante. No cargar funciones ni permisos del candidato.

```python
from tools.corpus_binding import CopyEvidence, audit_binding

# Los registros candidatos proceden de una lectura independiente de la entrega.
evidence = tuple(CopyEvidence(**row) for row in candidate_records)
report = audit_binding(
    manifest_bytes, authorized_reference_stream, media_index_bytes, trusted_root,
    evidence, recipient=authenticated_operator, resolve=resolve_commitment,
    current=is_revision_active, clock=utc_seconds, media_authorized=check_media_scope,
)
```

Para construir `candidate_records`, recalcular las huellas desde los
documentos efectivamente entregados en custodia. El módulo compara las
huellas que recibe y no abre esos documentos. Entregar inventarios acotados
e inmutables (`bytes`), una raíz `Path`
local estable y el flujo binario autorizado desde el byte cero. El control
reutiliza `image_sessions`, `audit_authorized_dev` y su auditoría de corpus,
soporte y linaje. Conserva una huella por línea durante esa misma lectura.
Solo tras validar cierres, orden y cobertura completa se asignan las líneas
a las sesiones. Un hueco bloquea; `[]` conserva el significado de la
referencia revisada dentro de su vocabulario.

Tras cotejar cada fila, `verify_media` verifica índice y archivos. Al releer
para decodificar se comprueba de nuevo el SHA-256 de los bytes exactos.
Se cotejan dimensiones y píxeles BGR y se retienen duplicados exactos de
igual geometría incluso entre codificaciones distintas. Se comprueba
vigencia entre archivos y antes de devolver resultados. Una operación de
E/S o decodificación iniciada puede terminar. Usar copias de confianza:
hasta 1.000 imágenes, 16 MiB por archivo y 256 MiB en cada una de las dos
pasadas, 20 millones de píxeles por imagen. Para PNG se comprueba también
IHDR antes de decodificar. El control de dimensiones no limita la memoria
interna del decodificador JPEG.

El resultado privado conserva `audit`, `targets`, `groups`, `coverage` y
`media` con sus significados originales; `rows_bound` cuenta los cotejos
completos. Ante error se propaga la excepción sin entregar un informe parcial.
Proteger también las excepciones de E/S, que pueden incluir rutas. El custodio
sigue siendo responsable de autenticar los documentos y acreditar derechos,
exhaustividad e independencia. El control no ejecuta inferencia ni cierra
C05. Siguen pendientes la evidencia de C03/C04, la reserva y la auditoría
final según el protocolo.

Prueba reproducible con imágenes generadas y custodia simulada:

```bash
.venv/bin/python -m pytest -q tests/test_corpus_binding.py
```


### Vinculación prospectiva DEV

Para un expediente `validation` separado de desarrollo, pasar
`prospective=True` a `audit_binding`. Se aplican primero las restricciones
de familia y exposición de DEC-S-NEURAL6-EVAL r1, después la auditoría
guardada de referencias y los compromisos de filas, y únicamente con la
autorización de medios se leen y cotejan píxeles. La opción no concede
permisos, no permite TEST y no verifica por sí sola el historial ni la
independencia. La salida adicional es un contador de familias declaradas
no expuestas; los indicadores de derechos, revisión e independencia
conservan sus límites. Mantener el informe y las huellas en custodia.
