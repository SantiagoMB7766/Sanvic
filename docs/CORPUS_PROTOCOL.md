# Protocolo de preparación del primer corpus

Responsable: Santiago. Entregable parcial de #50, preparado el 7 de diciembre de 2026. La herramienta existente no demuestra que un corpus sea representativo. Este procedimiento no cambia los contratos de Miguel ni autoriza un piloto.

## Alcance y decisiones pendientes

Primero evaluar detección de objetos; la taxonomía de un evento físico y sus objetivos operativos se acuerdan en #48 antes de #52. Elegir clases y condiciones antes de ejecutar modelos. No convertir una caja `person` en una etiqueta de incidente. No descargar automáticamente imágenes, vídeos o pesos. No usar grabaciones de comercios sin una autorización concreta y trazable.

Distinguir tres conjuntos: fixtures sintéticos para regresión; corpus exploratorio autorizado para diseño/ajuste; test reservado para evaluación final. Mantener variantes, recortes y regrabaciones del mismo origen en el mismo grupo. Cambiarles el nombre o el hash no crea independencia. Si ya se han consultado predicciones del test para ajustar decisiones, reclasificarlo y preparar otro test.

## Expediente privado por fuente y sesión

Conservar fuera de Git la procedencia, versión, condiciones de licencia/uso aplicables, permiso y finalidad, acceso permitido, responsable, plazo de conservación y borrado. Registrar si se permite evaluación, entrenamiento, publicación y uso comercial por separado; una descarga pública no resuelve esas preguntas. Si un permiso es desconocido, la fuente no se incorpora todavía.

El inventario técnico v1 conserva exclusivamente los campos de [CORPUS.md](CORPUS.md). Mantener en un expediente privado separado resolución/FPS reales, duración decodificada, condiciones (luz, distancia, perspectiva, oclusión, compresión, desenfoque), relación entre sesiones, taxonomía y versión de anotación. No añadir campos al JSONL v1 sin acordar su evolución. Los hashes, rutas y grabaciones del corpus real tampoco se publican en issues.

## Preparación y anotación

El [primer corpus público](PUBLIC_CORPUS_001.md) ya dispone de medios y
expediente de licencia/procedencia. Son 16 fotos exploratorias en un único
grupo train; aún faltan cajas revisadas, particiones reservadas y amplitud de
contextos. No volver a describir la falta de cualquier medio autorizado como
el bloqueo actual; tampoco interpretar esa adquisición como cierre de #50.

1. Revisar los bytes locales autorizados y su SHA-256; registrar el orden real de decodificación utilizado al anotar. No fiarse únicamente de CAP_PROP_FRAME_COUNT. Los hashes del auditor son declarados y no verifican el medio. El nuevo [verificador explícito de bytes](CORPUS_MEDIA.md) permite comprobarlos con un índice privado, sin demostrar todavía alineación de decodificación.
2. Definir los grupos por origen/contexto, con revisión humana. Separar train cuando haya entrenamiento, validation para ajuste y test reservado. Registrar quién puede consultar test y cuándo se abre.
3. Anotar todos los fotogramas del ámbito que se evaluará, con el vocabulario COCO actual o una conversión revisada. Las cajas normalizadas deben corresponder al frame original decodificado. No usar las predicciones del modelo evaluado como verdad de referencia sin revisión independiente.
4. Fijar reglas para truncamiento, oclusión, objetos pequeños, casos ambiguos y objetos fuera de vocabulario. El formato v1 no tiene un campo ignore: si el ámbito no puede anotarse de forma válida, resolverlo antes del ensayo o definir otro protocolo. No usar `[]` para «no se sabe».
5. Revisar una muestra predeclarada por otra persona, registrar desacuerdos y corregir antes de congelar referencias. El tamaño de esa muestra y los criterios se fijan en el expediente del estudio.
6. Incluir sesiones completamente negativas respecto a las clases objetivo, distractores y condiciones difíciles. El auditor llama negativa solo a una sesión completamente anotada sin ninguna caja de ninguna clase; los negativos específicos de clase se revisan aparte.
7. Congelar manifiesto, referencias, grupos, protocolo y parámetros; registrar sus versiones y hashes localmente. Conservar todas las omisiones del muestreo durante la evaluación.

## Auditoría y comprobación estructural

El comando de auditoría admite corpus parciales para prepararlos; exit 0 significa formato válido. El nuevo comando separado `sanvic.corpus_preflight` comprueba mínimos explícitos, sin cambiar esa API ni cargar vídeo/modelos:

```bash
python -m sanvic.corpus_preflight \
  --manifest /ruta/local/manifest.jsonl \
  --annotations /ruta/local/reference.jsonl \
  --class-id 0 \
  --partition validation --partition test \
  --min-groups 2 --min-positive-sessions 2 --min-negative-sessions 1 \
  --report reports/preflight-01.json
```

Crear antes `reports/` y elegir una salida nueva. En Windows, usar el Python del entorno y escribir el comando en una sola línea o con la continuación de PowerShell. `--class-id 0` ilustra la clase persona del vocabulario actual, sin asignar un caso de uso ni clasificar acciones. Repetir `--class-id` para cada clase objetivo y predeclararlas en el estudio.

Los valores por defecto son mínimos de integridad exploratoria: al menos dos grupos totales, dos sesiones con cada clase objetivo y una sesión totalmente negativa en cada partición requerida, con todas sus referencias presentes. No son un cálculo de tamaño muestral ni un criterio de lanzamiento; no prueban soporte independiente por clase. El plan de muestra definitivo depende del evento, su frecuencia y los objetivos acordados. El preflight conserva el informe completo del auditor y enumera comprobaciones manuales pendientes, incluso si pasa.

Códigos de salida: **0**, mínimos estructurales satisfechos; **1**, entrada inválida o fallo de E/S, sin evaluación publicada; **2**, corpus válido que incumple mínimos, con diagnóstico completo publicado. Nunca interpretar 0 como permiso de inferencia ni 2 como un archivo corrupto. Las salidas son exclusivas y se publican solo tras leer ambos cierres; se mantienen los límites de enlaces duros del escritor existente.

La auditoría retiene una referencia a la vez y hasta 10.000 grupos/huellas de sesiones, además de contadores por clase; el control nuevo solo añade una lista acotada de fallos por partición/clase. No se retienen imágenes. Esto no es un límite del RSS total del proceso.

## Soporte por grupo declarado

El [informe de soporte por grupo y clase](CORPUS_GROUP_SUPPORT.md) permite comprobar si el soporte procede de grupos distintos y separar negativos completos de referencias faltantes. No sustituye la revisión de independencia ni los criterios del preflight.

## Parentesco antes de congelar

En custodia, con el inventario v1 y un índice completo de la misma versión,
ejecutar antes de `check_corpus`:

```python
from tools.corpus_lineage import Origin, audit_lineage

# Adaptar registros de custodia, nunca inferir permisos a partir de los bytes.
index = tuple(Origin(**entry) for entry in private_records)
with manifest_path.open("rb") as stream:
    report = audit_lineage(stream, index)
report.require_isolated()
```

`key` es el ID de sesión en las filas `selected=True`; `group` y `sha256`
deben corresponder al grupo y al medio de esa sesión. Incluir también los
antecedentes no seleccionados con claves únicas. `related_sha256` enlaza
originales y derivados conocidos, `scene` reúne un mismo montaje acreditado.
Cada familia se construye transitivamente. Separar una familia entre grupos
seleccionados o particiones, o duplicar un medio, bloquea el paso.
`possible_groups` y distancia Hamming ≤3 sobre `dhash` opcional (16 dígitos
hexadecimales, mismo método de 64 bits en todo el índice) retienen la familia
para revisión; no demuestran identidad. Una pista a un grupo ausente también
retiene. No calcular huellas abriendo una reserva.

`exposed` indica exposición incompatible con reserva (`True`), ausencia
acreditada (`False`) o desconocida (`None`). Heredar el peor caso en toda
la familia. Una reserva con exposición o historial desconocido no pasa.
El límite de 10.000 registros incluye históricos; hasta 64 vínculos de cada
tipo por fila. Para distancia Hamming ≤3, al menos uno de cuatro bloques de 16 bits
coincide. El índice busca por esos bloques y verifica la distancia completa.
Agrupa firmas idénticas antes de comparar. Si algún bloque contiene más de
128 firmas previas, el índice secundario se construye bajo demanda. Para
distancia ≤3, al menos una de dos mitades de 32 bits difiere en como máximo
un bit: se consultan 33 claves por mitad y se verifica la distancia completa.
Se conservan los enlaces transitivos y las retenciones, sin aproximación.
Si también hay colisiones densas en una mitad, el peor caso sigue siendo
cuadrático. El índice adicional ocupa O(N) entradas y no abre medios.

Contraste aislado, Python 3.13.5 en Linux, firmas generadas (no corpus real):
24 secuencias mezcladas cotejadas con búsqueda exhaustiva y 43.744 máscaras
de distancia 1–3 verificadas por la propiedad de las dos mitades. En 1.292
firmas uniformes, 54 candidatos en ambos índices; en 1.292 con un bloque
común, 833.986 frente a 8.483; en 10.000 con un bloque común, 49.995.000
frente a 22.790. Medianas de CPU de 3 pares en este último caso:
6.244 frente a 154 ms, alternando orden. En firmas uniformes el banco
introdujo un sobrecoste de unos 0,15 ms (1.292) y 2,34 ms (10.000).
Con dos palabras constantes en la misma mitad no disminuyó el número
de candidatos (control de 2.000 firmas). Sin estimación de RAM real ni
del tiempo integral de auditoría. El banco aislado no sustituye CI ni
acredita procedencia, exposición o representatividad.

Los miembros de `families` son privados. Comprobar `manifest_sha256` contra
la auditoría posterior y conservar el sello del índice aparte. No detecta
relaciones omitidas ni valida permisos, vigencia o referencias.

### Auditoría de desarrollo en custodia

Con manifiesto v1 acotado e inmutable, referencias selladas y autorización
externa, ejecutar en el entorno privado:

```python
from tools.corpus_lineage import audit_development

result = audit_development(
    manifest_bytes, reference_stream, index, targets=(39,),
    annotation_sha256=sealed_reference_sha256, authorize=resolve_permission,
)
```

El operador debe tener permiso previo para abrir los flujos. El resolutor
de confianza recibe el origen seleccionado y las huellas del manifiesto y
referencias, en ese orden. Comprueba sobre el expediente autenticado el
índice, la copia, destinatario, finalidad, vigencia y revocación. Solo acepta
`True` explícito antes de leer referencias y al devolver los agregados.
Usar un flujo desde el byte cero. Se excluye toda partición test.

`audit` contiene la auditoría v1 y `groups` el soporte de las clases
`targets`, acumulado durante la misma lectura de referencias. Una omisión
bloquea el resultado. Una lista vacía solo cuenta como negativo estructural.
La calidad de la revisión, distractores, condiciones físicas, independencia
y correspondencia con los medios requieren evidencia aparte.

**Corte de preparación del 21/12, #280.** Sobre MAN37-G, sin abrir medios,
se cruzaron 224 entradas con 1.078 registros de spatial_pool por grupo,
original, variante, copia de anotación y posibles enlaces declarados.
Se obtuvieron 1.254 familias. Los 48 pares de huellas compartidas afectan
solo a inventario fuera de selección. Una alerta externa por crédito con
cuatro destinos sigue retenida. Las 34 candidatas train y cuatro validation
quedan separadas en este cruce parcial. Falta documentar el permiso de
evaluación y la referencia final de las 38 en esta versión. No convertir
las 581 pendientes en reserva ni extrapolar el resultado a escenas o
similitudes perceptuales no incluidas. C03–C05 siguen abiertos.

El [registro de exclusiones EXC21](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7896791063)
complementa ese cruce. En custodia, recuperar `Sanvic_C04-EXC21-r1.json`
junto a REF20 y M17. Fuera de QA11, comparar por huella de copia, original
y grupo. Para las diferencias D usar el alias de B cotejado con r2, nunca
el identificador de tarea. Nueve filas reúnen 35 diferencias y otras dos
se retienen sin fila D. Excluir las once del resumen y las 27 de evaluación.
Las 16 restantes son primarias sin contraste. Las once conciliadas de REF20
se conservan aparte. El resumen conjunto de 27 grupos tiene 17 con botella
y diez con distractores sin botella. No hay un vacío global acreditado.

### Permisos revocables y retenciones DEV

Para un expediente con autoridad revocable usar el adaptador de custodia
en lugar de invocar directamente la auditoría anterior. Un permiso de
anotación no acredita el propósito `dev_reference_audit`.

```python
from tools.corpus_authority import audit_authorized_dev

report = audit_authorized_dev(
    manifest_bytes, reference_stream, recipient=authenticated_operator,
    resolve=resolve_current_record, current=is_revision_active, clock=utc_seconds,
)
```

El custodio proporciona tres funciones de confianza. Nunca cargarlas del lote.

- `resolve()` devuelve un `DevAuthority` autenticado fuera del proceso de
  selección. El sello de la revisión debe vincular destinatario, finalidad,
  intervalo UTC, manifiesto, referencias, clases, índice completo con
  históricos y las listas de permisos y exclusiones. Incluir **exactamente**
  las huellas de las copias seleccionadas en `permitted_copies`. Una licencia
  de otra versión no las cubre. Incluir todas las retenciones vigentes en
  `withheld_copies` y los enlaces original–derivado en `related_sha256`.
  Una huella retenida sin anclar o una familia seleccionada que la contenga
  bloquea la lectura, incluso por intermediarios descartados.
- `current(record_sha256)` solo devuelve True si sigue activa esa revisión
  íntegra para el operador actual. Sustitución o retirada invalida la revisión.
  Usar una consulta local de coste constante, sin reconstruir el índice.
- `clock()` entrega segundos UTC enteros. El inicio es inclusivo y el fin
  exclusivo. Se rechazan retrocesos. Se comprueba antes y después de cada
  lectura lógica y antes de devolver el resultado. Una lectura ya iniciada
  puede terminar. El adaptador no interrumpe el sistema operativo ni controla
  la precarga del flujo.

Este módulo no emite permisos ni autentica por sí mismo el expediente.
Requiere autorización previa para abrir el flujo. En la comprobación de
EXC21 se usaron solo metadatos de las 27 filas externas a QA11 y flujos
ficticios. Tanto por original como por copia se rechazaron la falta de
permiso y el conflicto simulado con una exclusión antes de leer un byte.
No se crea una concesión real ni se valida el corpus definitivo.

## Cierre de #50 y dependencia de #51

Para cerrar #50 se necesitan el corpus real autorizado, revisión de procedencia/grupos y anotaciones, auditoría aplicada y expediente de soporte/condiciones. Un protocolo o un preflight que pasa con fixtures no completa la issue. Sin esos datos pueden desarrollarse pruebas y controles independientes, pero no publicarse métricas representativas ni decidir el modelo final.

Después, #51 compara ambos modelos con los mismos frames y admisiones, pesos/configuración identificados, repeticiones aisladas, omisiones incluidas y test sin ajuste. El experimento actual `model_comparison.py` está fijado a escenas sintéticas: no acepta arbitrariamente un corpus externo; habrá que preparar el adaptador del estudio tras cerrar el protocolo y reutilizar las herramientas de evaluación existentes.

## Preparación de nuevas categorías

Ver [LEARNING_DATA.md](LEARNING_DATA.md) para el selector offline de candidatos Open Images y el protocolo propuesto de aprendizaje supervisado. No sustituye autorización, referencias completas ni la auditoría de #50.


## Guion de adquisición exploratoria propia — DEC-M-CORPUS-OWN r1

Acuerdo de preparación: [#50](https://github.com/SantiagoMB7766/Sanvic/issues/50#issuecomment-7568413909) y conformidad de Santiago en coordinación `d2eb827`. El lote de 24 clips es **solo train exploratorio**, no test, no una muestra representativa y no una autorización de captura. Antes de grabar, confirmar y documentar privadamente lugar, responsable, permiso, finalidad, personas con acceso, plazo y procedimiento de borrado. Usar únicamente una mesa y objetos propios inanimados, sin personas visibles, audio, pantallas, documentos, reflejos identificables o información privada. Desactivar micrófono; si no es posible evitar personas/audio, no adquirir ese clip. Custodia local cifrada fuera de Git; no publicar originales, rutas, hashes privados ni anotaciones privadas.

### Sesiones y escenas

Propuesta de guion: 4 montajes de 6 clips de 15–30 s cada uno, variando iluminación, distancia y perspectiva entre montajes y manteniendo cámara fija dentro de cada clip. Si los montajes comparten origen, sesión, material o variantes correlacionadas, agruparlos de forma conservadora; cuatro montajes no acreditan cuatro grupos independientes. Marcar visualmente un límite en la mesa antes de comenzar y mover objetos desde fuera del encuadre (por ejemplo mediante un mecanismo sencillo), sin introducir personas en imagen. No fingir acciones delictivas ni conductas humanas.

| Clip de cada montaje | Escena | Revisión prevista, no etiqueta final |
| --- | --- | --- |
| A | Botella quieta, con objetos distractores | Presencia, sin cruce |
| B | Botella visible en movimiento a través del límite | Candidato positivo temporal |
| C | Botella en movimiento sin atravesar el límite | Negativo temporal conocido si toda la trayectoria es visible |
| D | Sin botellas, con cajas, latas o vasos | Negativo de objeto si revisión completa lo confirma |
| E | Distractor atraviesa el límite sin botella | Negativo de Bottle y del evento específico si revisión completa lo confirma |
| F | Botella parcialmente oculta, a distancia o con luz difícil; visibilidad variable | Caso difícil o desconocido, nunca negativo automático |

Repetir A–F en los cuatro montajes. Guardar originales, no recortar ni convertir antes de registrar procedencia y orden decodificado. No usar estos clips como test. Preparar nuevos grupos para validation y test, con acceso y congelación documentados antes de evaluar, sin reaprovechar variantes de train. El objetivo temporal final propuesto en #52 (60 positivos, 60 negativos, 30 ambiguos, ≥10 grupos y ≥10 h negativas conocidas) es distinto de este lote inicial; no se presenta como potencia estadística demostrada.

### Hoja privada de adquisición y revisión

Registrar por sesión: identificador técnico, grupo y relaciones de origen, permiso/expediente, montaje, escena A–F, fecha de adquisición, cámara fija y límite marcado, ausencia de audio/personas, condiciones difíciles, resolución y duración decodificadas, huella local y ubicación privada del original. No incorporar estos campos al esquema JSONL v1.

Registrar por frame revisado: sesión e índice decodificado, todas las instancias visibles Bottle 39 con caja xyxy normalizada, estado conocido/desconocido y motivos (oclusiones, desenfoque, ambigüedad, fuera de campo), revisión y discrepancias. Una lista vacía significa ausencia conocida tras revisión completa, no ausencia de inferencia. Registrar para el evento, cuando proceda: intervalo de referencia, cruce/no cruce/desconocido, evidencia positiva de asociación continua, huecos, censura y abstención obligatoria. No atribuir intención. No fijar todavía tolerancia temporal, presupuesto de host ni umbral de hueco operativo; declararlos antes del ensayo definitivo conforme #52 y ADR0034.

Según [DEC-M-UNICA20 r1](decisions/SHARED_OPS.md#control-individual-del-corpus), una persona autorizada puede anotar y revisar por completo cada partición autorizada, incluido el lote público de 16 candidatos y QA11. Resolver discrepancias antes de congelar y registrar exposición y modalidad. La revisión ciega por otra persona es opcional. Para alegar independencia hay que demostrarla. La IA comprueba estructura y no firma como humano. TEST permanece cerrado. Una prueba de webcam que solo genera un JSON de métricas no es un corpus anotado.


## Reserva prospectiva DEV para NEURAL6 (DEC-S-NEURAL6-EVAL r1)

El modo opt-in `prospective=True` de `audit_authorized_dev` (y de
`audit_binding`) reutiliza el índice autorizado, linaje transitivo,
exclusiones, referencias selladas y controles de acceso por lectura.
Solo admite una selección no vacía de familias declaradas no expuestas
en `validation`. Retiene parentescos no resueltos, familiares expuestos
o de exposición desconocida y exclusiones incluso en registros no
seleccionados. Rechaza antes de leer referencias; la vinculación de
imágenes conserva además el control de medios por copia. TEST no se abre.
El modo DEV previo permanece compatible y no se convierte en evaluación
independiente.

El contador `prospective_lineage.declared_unexposed_families` describe
exclusivamente el índice aportado; `group_independence_verified` sigue
siendo falso. No acredita completitud del inventario de exclusiones,
derechos, preentrenamiento desconocido, representatividad, independencia
real ni promoción. El custodio debe cotejar origen/contexto, autor,
grabación, local/estante, variantes, tiempo y sesiones, así como derechos
y exposición; inmovilizar candidato, receta, agenda, puntos de corte y
presupuestos antes de la evaluación. No compartir casos ni referencias
con desarrollo. Faltan material prospectivo autorizado y relevo privado
de candidatos de Miguel; no ejecutar con datos reales por este cambio.
