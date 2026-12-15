# Recepción y cotejo de revisiones de imágenes

`sanvic.review_intake` comprueba las propuestas exportadas por el revisor local
de imágenes de corpus 002 y reutiliza `review_agreement` para compararlas. Lee
JSONL local, sin abrir imágenes, modelos, predicciones ni conexiones de red.
Es un diagnóstico para el custodio; nunca crea referencias finales ni verifica
que quien envía una propuesta sea humano o independiente.

```bash
python -m sanvic.review_intake \
  --manifest /ruta/local/manifest.jsonl \
  --provenance /ruta/local/provenance.jsonl \
  --preliminary /ruta/local/preliminary-reference.jsonl \
  --review-a /ruta/local/revision-a.jsonl \
  --review-b /ruta/local/revision-b.jsonl \
  --min-iou 0.5 --report /ruta/local/recepcion-nueva.json
```

Los tres primeros archivos proceden de la versión original que conserva el
custodio. No reconstruirlos desde los hashes que declare el revisor. El mínimo
IoU es un parámetro explícito del diagnóstico, no un criterio oficial nuevo ni
una adjudicación. Elegirlo antes del cotejo; un emparejamiento no demuestra que
las cajas sean correctas, exhaustivas o exactamente iguales.

El informe añade una cola de conciliación exacta. Compara los conjuntos de
cajas con multiplicidad, sin depender de su orden ni del mínimo IoU. Una caja
que cambia dos píxeles sigue pendiente aunque el cotejador IoU la empareje.
Las imágenes dudosas o pendientes se conservan en esa cola aunque ambos
revisores hayan omitido la misma fila. `null` significa que no hay fila;
no se convierte en cero cajas. La cola contiene IDs, decisiones y conteos,
sin retener todas las cajas del corpus. Solo requiere dos frames a la vez,
además del inventario y los registros de diagnóstico acotados por sus lectores.

La herramienta comprueba los cierres de todos los flujos, los grupos y huellas
declarados con el auditor existente, las tres vinculaciones del export, la
partición, los índices y la lista ordenada de decisiones. Cada sesión debe
contener una imagen. Una decisión `reviewed` exige una fila; `uncertain` y
`pending` exigen que no exista, incluso si se pretendía exportarla vacía. Una
lista vacía solo cuenta como ausencia explícita dentro de una fila revisada.
Conserva las oportunidades pendientes y dudosas en el inventario y los
denominadores del cotejador, separadas de los negativos revisados.

El informe incluye conteos por decisión y por partición, cajas emparejadas y
sin pareja, filas presentes en una sola revisión y declaraciones de origen
experimental/no humano. Estas declaraciones no autentican personas ni
convierten una propuesta sin marca de IA en revisión humana verificada.
`usable_as_final_reference`, `independent_review_verified`, derechos y alineación
permanecen sin acreditar. No se copian al informe notas ni nombres de revisores.
El informe contiene IDs y hashes privados: conservarlo fuera de Git.

## Confirmación humana externa

Si el custodio recibe una confirmación humana fuera del export, puede pasar
`--receipt /ruta/local/recibo.jsonl`. El recibo es un único registro JSONL
con cierre estricto del archivo, por ejemplo:

```json
{"kind":"review_attribution_receipt","schema_version":1,"confirmations":[{"review":"b","review_sha256":"SHA256_DEL_EXPORT_ORIGINAL","reviewer_id":"reviewer-b","confirmed_by":"custodian","source_id":"statement-1","human_review_confirmed":true,"blind_review_confirmed":null}]}
```

Usar el SHA-256 completo de los bytes originales, no el del ZIP ni un marcador
del ejemplo. Se permiten una o dos confirmaciones, una por revisión. Los tres
identificadores siguen el formato pseudónimo del lector. El recibo se rechaza
si apunta a otros bytes, repite el lado, contiene campos ambiguos o deja datos
después del registro. `blind_review_confirmed` conserva `null` si no se declaró;
no inferirlo de una confirmación de autoría.

El programa registra las confirmaciones en `external_human_confirmations`
junto a las declaraciones históricas del export. Una marca antigua de IA no
borra la confirmación externa, y el recibo no reescribe los originales.
El contenido del recibo es una declaración aportada por el custodio: el parser
no autentica al firmante ni demuestra cegamiento, independencia, derechos o
exhaustividad. Esas comprobaciones y la adjudicación siguen fuera del programa.

Perfil limitado al export existente de imágenes, una partición por fichero y
vocabulario COCO del lector actual. No importar con él las 14 clases de Y16,
vídeo, múltiples frames por sesión o propuestas del visor MVP16: requieren su
taxonomía y vinculación propias, sin conversiones implícitas. No modifica
particiones, lectores v1, evaluadores temporales, V4 ni autorizaciones TEST.

Código de salida 0 significa recepción estructural válida, aunque haya dudas,
omisiones o discrepancias. Código 1 significa entrada inválida, destino ya
existente o fallo de E/S; no se publica un informe completo. Usa la publicación
exclusiva existente; las entradas deben ser snapshots locales de confianza
bajo custodia durante la lectura. No es una frontera frente a escritores
maliciosos concurrentes.

## Aplicación privada del 15 de diciembre

Santiago confirma expresamente que Miguel revisó personalmente las imágenes y
que el último ZIP es su entrega. Ya están recibidas ambas revisiones humanas.
El export de Miguel conserva sus marcas históricas de IA, que se mantienen
junto al recibo de confirmación, sin modificar los bytes. No se necesita otra
revisión completa de las seis imágenes por falta de un segundo humano.

Inventario: seis imágenes TRAIN; Santiago seis filas/cuatro cajas; Miguel
cuatro filas/una caja y dos dudosas sin fila. El cotejo diagnóstico IoU 0,5
conserva cuatro filas comunes, tres vacías explícitas y una caja emparejada.
La cola exacta identifica tres casos: una diferencia de dos píxeles en un borde
de caja y dos imágenes que Miguel conserva como dudosas. Tres imágenes tienen
coincidencia exacta de cajas vacías. Eso no adjudica automáticamente negativos
finales ni las otras tres imágenes. El recibo tampoco declara independencia a
ciegas que no se haya confirmado.

C03–C05 y T02–T04 permanecen pendientes. El porcentaje sigue en 8/25, 32 %.
Resolver únicamente los tres casos de la cola y documentar los controles
humanos antes de congelar referencias. El informe y la confirmación se guardan
en Drive privado; el código y esta documentación permanecen en GitHub.
