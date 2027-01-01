# Cotejo offline de evidencia · #280

Propuesta aislada para revisión R3. Desde el checkout con los extras de
[desarrollo](../SECURITY.md):

```sh
python -m tools.support_audit
python -m tools.support_audit I01 I02 R01 R02 --json
python -m pytest -q tests/test_support_*.py
```

`support_audit` lee los 25 `items` de `SANTIAGO_PROGRESS.json` y añade rutas
y sugerencias operativas. La existencia de una ruta no demuestra conformidad.
El resto son **funciones locales** con entradas explícitas en memoria o flujos
ya aislados. No hay endpoints ni selección de paquetes, acceso a TEST,
activación de modelos o cambios del registro. Las pruebas son ejemplos de
llamada con entradas mínimas, nunca evidencia de eficacia.

## I01/I02: qué se conserva

El [perfil real de observaciones](decisions/VISUAL_DELIVERY.md) dispone
de un [contraste completo](OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones)
de productor, consumidor y export en #446. Los 614 recibos y los cinco
tramos pertenecen a una sesión DEV, sin referencias como entradas. Para
verificar compatibilidad sin medios: `python -m pytest -q tests/test_visual_delivery.py`.
El contrato de acciones de la tabla siguiente es otra vía. No proyectar una
observación visual a una acción ni usar el control de formato para inferir
eficacia o aceptación de extremo a extremo.

| Frontera | Conservado / cotejo | Límite |
|---|---|---|
| Admisión → lector | `OriginalTimeline`, `SegmentMap`, orientación r2, índice original y PTS enteros; `check_dev_clock` coteja propiedad, reloj, mapa, exposición y acciones | La autorización, la matriz de orientación y los bytes se verifican en custodia. Ni FPS ni ns reconstruyen ticks nativos. |
| Extractor → cabeza | `Worker.recipe` liga extractor, adaptador, cabeza y código; `verify_package` comprueba tres recursos. `audit_segment` contrasta el digest completo previo a proyectar | No hay tensor en el diario. DINO aislado, C14 y compatibilidad estructural no prueban V4 integral. |
| Cabeza → productor | `witnessed` reproduce decisiones, bloque, scores, primer PTS, confirmación, última admisión, cierre y EOF del dibujo; `deliver` repite las muestras de acción v1 | Los scores no son probabilidades calibradas. `Sample.scores=None` significa fondo observado; ausencia exige interrupción explícita. |
| Productor → SQLite/API #285 | `audit_delivery` compara evidencia, índices, abstenciones, códigos 200/201, JSON estricto, registro releído y DTO completo incluyendo revisión y ns decimales | `event_id` no liga por sí solo contexto, duración, confirmación o razón. `ActionEvent` v1 solo admite cierres lift/place, no abstenciones ni cruce. |
| SQLite → Studio Jobs #321 | `audit_job` coteja concesión, trabajo, intento actual, receta, original, recibos EOF, cronología, pérdidas, acciones y veredictos de un trabajo en reposo | Es otro diario. Conservar instantáneas de filas y recibos del mismo intento fuera de la vista. Un prefijo pausado no es una ejecución completa. |
| Reproducción → pantalla | `snapshot` verifica imagen al releer. `audit_segment` compara digest del JPEG, caja y rastro en lienzo 640 (original 180×320, padding 70, escala 2), confirmación global y tick racional | El hash del JPEG no prueba procedencia visual. Player redondea scores para mostrar y usa PTS exactos; nunca recuperar datos del texto de pantalla. |
| Exportación | JSONL de objetos conserva claves, cajas y scores; `support_objects` exige además recibos nativos | El DTO de acciones no lleva job/intento, sesión/fuente originales, resolución, caja, seguimiento, incertidumbre ni evidencia de omisiones. Los resúmenes no son export íntegro. |

No usar `synthetic-mvp/v1` (#53/#66, ADR 0033–34) para etiquetar reales.
En la vía de acciones no hay una traza neuronal real previamente autorizada
con todos los testigos. No reconstruir `result`/`eof` desde el resumen. En #285 el adaptador
generado omite calentamiento y reduce los scores antes de `deliver`; conservar
las filas nativas separadas. [r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7660303035)
se limita a acciones experimentales y no interviene en la entrega de #446.

## Secuencia de custodia y reproducibilidad

1. Verificar fuera del proceso elegibilidad, aislamiento, recursos, medio y
   referencias independientes. Suministrar a `support_provenance.preflight`
   la proyección lógica de [custodia v4/1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7733825550)
   y la lista independiente de segmentos. `0` acredita integridad, `2`
   incompleto, `1` discrepancia. Desconocido o `1` numérico no sirve como
   `True`. La matriz proyecta descriptor e integral **por separado**.
2. `Run` indexa sellos externos. Cotejar plan congelado, observado y
   `approved_seal` independiente; `inventory_seal` consume solo el inventario
   verificado, no comprueba pesos privados. Usar `tools.mvp16.fingerprint`
   para JSON canónico y SHA-256 de bytes para archivos. `Run.differences`
   identifica deriva. Una coincidencia no autentica al custodio ni garantiza
   reproducción numérica. Ningún sello privado se publica.
3. Un preflight sin errores **no autoriza ejecución**. Solo el custodio,
   con permiso específico vigente, podrá iniciar el productor acordado.
   Recoger entrada, evidencia completa y salidas con sellos externos antes
   de asociarlas a referencias. Mantener separado el productor de referencias.
4. #285: `expected_input = fingerprint([asdict(profile), muestras])`, donde
   cada muestra es `asdict(sample)` o una interrupción literal; cotejar en
   `audit_delivery` contra una lectura completa de la misma revisión. Cuando
   exista `Run` admisible, `audit_linked_delivery` comprueba además el sello
   independiente `fingerprint([run.seal, session, job, attempt, fingerprint(native_rows),
   expected_input, evidence, responses])` de esa revisión y orden. El custodio
   conserva las filas y el vínculo bajo igual finalidad, permiso y retirada;
   `permitted(run.seal, job, attempt)` verifica vigencia antes y después. No
   autentica la inferencia ni valida por sí mismo la transformación de filas.
   No inventar un `Run`, referencias ni un intento para un replay histórico.
   #321:
   pasar a `audit_job` conexión ya abierta, vista `jobs[i]`, filas originales
   tras unir EOF y recibos independientes por offset. Contrasta las posiciones
   reales de SQLite con el prefijo, sin reparar. Un intento reanudado puede
   heredar partes: la tabla no guarda el intento de origen por parte. No
   atribuir el prefijo al último intento. No admite vídeos externos.
5. Para DEV compatible con v1, `action_trial` proyecta **solo** cierres
   verificados de un original en PTS absolutos. `reference_seal` liga referencias
   completas y exposición. `check_dev_clock` recibe sellos independientes por
   clip (`fingerprint(asdict(segment))`), conserva omisiones y rechaza puentes
   entre segmentos. Los extremos de `observed` y las acciones deben ser PTS
   originales; confirmación anterior al fin exclusivo. No cuantizar `reviewed`.
   `replay_dino_clip` y `assemble_dino_original_trial` requieren
   `test`; no cambiar etiquetas para usarlos. Aplicar `partition_action_trial`
   con cortes independientes, `evaluate_action_trials` y `evaluate_negative_exposure`.
   Guardar informes, entorno y denominadores en custodia. `model_card` genera
   un borrador privado con ausencias explícitas, resultados autorizados del
   mismo run y soporte indefinido en 0/0. Metadatos de licencia, origen y
   resultados son responsabilidad de quien aporta la evidencia.

## R01: entregas de archivo DEV

`tools.release_trace.archive_trace` coteja una entrega ya admitida con
el `DevLink` del inventario de ingeniería. El custodio debe verificar el
diario y el ancla, aportar por separado el testigo y el sello esperado y
comprobar la autorización de lectura al entrar y al salir. El vínculo
incluye revisión upstream, licencia, export, adaptador, revisión de código,
receta, dominio, huella de entrega y, en Core ML, conversión. El sello no
autentica por sí mismo la licencia, la procedencia ni la autorización.

Solo se acepta el recibo final `delivery:<intento>` y su BLOB canónico.
Se reconstruyen ambos brazos y la agenda de medio, rejilla, PTS y
píxeles. Distinguir `omitted` (sin llamada) de `empty` (llamada sin
detecciones). Conservar los vínculos y las huellas en custodia privada.
Prueba portable: `python -m pytest -q tests/test_release_trace.py`.

[Contraste del 21/12](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7911605385):
282 entregas, seis revisiones y 23 recetas, pero solo tres agendas de un
grupo DEV. 57 393 cuadros con repeticiones: 55 560 llamadas, 1536 de ellas
vacías, y 1833 omisiones históricas de NanoDet. `final_evaluation` queda
nulo. R01 requiere ligar el modelo y punto operativo finales al corpus
definitivo, sus particiones y referencias, la evaluación y sus límites.
No fabricar un `Run` final a partir de este cotejo.

### Acuses individuales de archivo

Para un dominio DEV de **un solo archivo** con plan incremental Core ML,
`tools.release_trace.frame_receipt_trace` comprueba además cada inferencia
y cada entrega individual contra el archivo confirmado. El custodio debe
comprobar antes la integridad del diario completo y su ancla independiente
en un estado estable, verificar la ficha y recuperar el plan concedido.
Usar una conexión privada de solo lectura y conservar la misma instantánea.
No usar una cadena calculada solo desde las filas como `anchored_chain`.

```python
rows = db.execute(
    "SELECT r.attempt, generation, result, payload FROM receipts r "
    "LEFT JOIN local_delivery USING(attempt) ORDER BY r.rowid"
)
audit = frame_receipt_trace(
    link, approved_seal=inventory_seal, approved_plan=granted_plan,
    anchored_chain=verified_record.chain, journal=rows, permitted=can_read,
    payload=confirmed_archive, profile=profile, witness=witness, receipt=final_receipt,
)
```

Incluir la última entrega, sin filtrar ni reordenar un prefijo. Se recorren
`2n+1` recibos y se exige fin de secuencia. No completar por deducción
la cola de una ejecución interrumpida. El control de permiso se repite
antes de consumir cada fila y tras la comprobación de fin. No sustituye
el permiso de inferencia, la procedencia de la licencia ni la referencia
de evaluación.

Contraste [ACUSES21](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7913402039):
33 archivos del banco CADENCIA21 y nueve del
[ensayo de rejilla](ARCHIVE_COST.md#rejilla-preparada), tres agendas de un grupo
repetidas catorce veces. 8596 entregas individuales, 238 llamadas vacías,
cero omisiones, 17 234 recibos con los cierres. Mismos conteos por reconstrucción independiente
desde SQLite. No son muestras nuevas para medir eficacia.

## M01–02, T02–04 y O02

[O02](DETECTORES.md) usa un margen predeclarado de cero para una
optimización exacta del mismo adaptador. La igualdad completa de las filas
y cierres en la carga de O01 no estima precisión absoluta ni concede margen
alguno para cambiar de modelo o perfil con pérdida.

- Imágenes: `verified_detectors` verifica los exports públicos exactos sin
  llamar a OpenCV DNN. `object_preflight` exige validación aislada, C05,
  atestaciones y `CorpusRequirements` predeclarados. `compare_validation`
  contrasta recibos previos al preprocesamiento por modelo con ambos JSONL,
  y reutiliza `compare_grouped_objects`, `ObjectEvaluator` y el remuestreo
  agrupado. `Run.groups` y `reference` son hashes del manifiesto y anotaciones;
  para `prepared_image_partition_v1`, `source` liga `[media_index_sha256,
  image_provenance_sha256]`, `environment` liga el objeto environment.
  `protocol` liga `[asdict(requirements), seed, resamples, min_iou, score_threshold]`.
  Cada export se sella como `fingerprint([run.seal, sha256_del_jsonl])`.
  `admissions` es SHA-256 de líneas `canonical(vars(receipt))` + LF en orden.
  Foto independiente sin PTS: `None`. Sin recibos nativos, usar solo el
  diagnóstico de claves existente.
- Condiciones: etiquetas técnicas predeclaradas por el custodio (p. ej.
  oclusión, visibilidad parcial, desenfoque, orientación, escala, cercanía,
  distractores, iluminación, fondo, perspectiva, pérdida). Pueden solaparse:
  no sumar estratos. Una omisión mantiene los FN, una fila vacía es presente.
  No incluir referencias parciales como exhaustivas. Para desconocidos usar
  `corpus_group_support`; no convertir una abstención en negativo correcto.
- Perfiles: `compare_profiles` exige una única diferencia de perfil, mismo
  candidato, recursos, receta, host, referencias y ledger nativo (`canonical`
  de `[session,index,pts_ns,pixels,admitted]` + LF). `protocol` liga
  `[cuts_by_session,iou_numerator,iou_denominator,max_transition_gap_ns]`.
  Contrastar scores sin redondeo, decisiones, abstenciones y eventos; #304
  conserva cobertura asimétrica, duplicados, omisiones, negativos y retardo.
  Las trazas y trials deben estar autenticadas por perfil antes del cotejo.
  [Sin margen aprobado por perfil](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7734134244).
- Cruce Bottle39: usar por separado `assess_physical` y `crossing_support`
  sobre ventanas independientes. Informar `unassigned_ns` incluso para una
  sesión totalmente ausente; la cobertura de `metrics` usa solo las ventanas
  aportadas. No decidir aceptación si falta agenda. Distinguir ambigüedad,
  censura, tiempo negativo evaluable y desconocido. Retardo en PTS no mide
  latencia de notificación. Ver [objetivos y muestra propuesta](SANTIAGO.md#acuerdo-t01--dec-m-event-acceptance-r1-9-de-diciembre-de-2026).
  Una toma DEV (~100,68 s), aunque toda fuera negativa, aportaría menos
  de 0,028 h y un grupo; diez segmentos no son diez grupos.

## R02, O01/O03 e I03

Para [O03](O03.md#resultados-del-archivo) verificar la identidad del
motor y la procedencia de los ZIP antes de usar `python -m tools.o03_audit`.
La comparación de archivo usa una ronda común en M3 y las dos campañas
x64 completas. La duración en M3 procede del [original DEV](DETECTOR_SOAK.md#archivo-sostenido-en-el-m3).
Las pruebas de adaptador y los dibujos no validan por sí mismos el piloto.

Para el [cierre R02](R02_WINDOWS.md#cierre-en-mac-cpu) rige la entrega de
archivo con `Authority` y `run_local_archive`. Las pruebas de Jobs e IPC
de esta tabla son antecedentes de otros consumidores.

| Caso | Cobertura y límite |
|---|---|
| Inicio, corrupción, rollback, incompatibilidad | #58, Linux/Windows 48417106094/48417288633: dos exports al inicio, no cambio en caliente. |
| Pausa/cancelación, permiso y fuente | #321: cancelar conserva prefijo; retirar concesión elimina evidencia del trabajo. No existe fuente física en este host. |
| Retirada de modelo/sustitución | `CandidateHost` aislado: un directorio dedicado por candidato y loop; `retire` cierra la publicación antes del primer await, detiene reproducción, retira permisos, recoge el hijo y purga. No registrar en Studio. Reinicio exige consultar de nuevo la autoridad externa. Sin selección automática, caché compartida ni rollback en caliente. |
| Retirada explícita tras reapertura | Incluso sin comando previo, `retire` exige que todos los trabajos vivos sean de la receta aprobada antes de cambiar estado, permisos o evidencias. No exige que los recursos sigan disponibles para retirar. La comprobación no distingue dos modelos que reutilicen la misma receta ni sustituye una autoridad durable. Se conserva la limpieza ordinaria del host por vencimiento o pérdida de permisos. |
| Reapertura y recursos | `approved_recipe` debe coincidir con todos los trabajos vivos; un diario ajeno se rechaza sin retirarlos. El custodio aporta `resource_check(model, recipe)` local, acotado y vigente antes y después de cada operación, incluida lectura. Un rechazo retira el host desechable. Durante trabajo activo notificar `retire` explícitamente. No hay autoridad durable interna ni sustitución automática. |
| Primera concesión IPC | `start` devuelve el turno antes de conocer la receta efectiva del hijo. Un trigger temporal de la conexión del padre comprueba esa receta y vuelve a consultar `resource_check` dentro de la transacción, antes de insertar el trabajo, crear la marca o contestar. El callback debe ser síncrono, sin reentrar en el diario. Si se rechaza, queda el nonce consumido sin trabajo y el supervisor indica fallo; no retira otros trabajos. No modifica el esquema persistente ni comprueba cada operación del hijo. |
| Permisos IPC posteriores | Tras la concesión y al reanudar, el padre consulta también la autoridad antes de responder al hijo. Si ya no es válida, deniega la respuesta e inicia la retirada del candidato sin esperar dentro del canal que debe cerrar. El host espera el drenaje antes de soltar el diario. El callback se ejecuta con frecuencia, incluso mientras el hijo escribe: usar una consulta local acotada e independiente de Jobs. |

Con `python -m pytest -q tests/test_support_retirement.py`, el doble obtiene
un primer permiso válido y pierde la autoridad antes del siguiente, tanto en
`start` como en `resume`. No hay otro comando ni aviso de retirada. Se exige
que no reciba ese segundo permiso, no queden marcas ni trabajos vivos y no
se puedan listar al reabrir sin autorización. Mantener el aviso explícito
`retire` para interrumpir incluso sin tráfico IPC. La consulta no es atómica
con el commit del hijo ni con una publicación externa: esta última necesita
su propia comprobación de autorización en el punto de publicación.

`measure` usa spawn, una fábrica de confianza como gestor de contexto,
un paso por cuadro y `stages[nombre].run(...)` para etapas seriales.
Usar desde un `main` protegido. Un solo proceso de trabajo, sin nietos;
`Budget` limita duración, CPU acumulada, RSS pico, disco libre, muestreo,
silencio y cuadros. CPU/RSS se comprueban entre pasos; un bloqueo se corta
por tiempo. El coste de sondeo aparece en `checkpoint_wall_ns`, no incluye
toda la instrumentación. Las etapas no llamadas son nulas y no se suman a
`frame`. Guardar identidad, geometría, host, perfil, versiones, concurrencia
y repeticiones por separado; `cost_delta` contrasta un par, no incertidumbre.

Reutilizar [Studio](STUDIO.md) M3 CPU/MPS (40 cuadros, primera y tres
calientes, 35,50/49,13 FPS sin HTTP/JPEG), [MVP16](MVP16.md) M3 (3×96,
solo extractor, máximo 1,07e-6; diario 600/1500 con carga concurrente) y
[Aorus](AORUS_STAGE_COMPARE.md) Windows 11/Python 3.12.10 (120 cuadros,
57,296 s pared, 56,203 s CPU, 312500224 B pico). No comparar esos alcances
entre sí ni sumar máximos RSS. [O01 en Mac CPU](ARCHIVE_COST.md) usa
`tools.archive_cost` sobre el custodio #452 y contabilidad separada
del lector. Conservar la referencia para comparar sobre la misma agenda.

`aggregate_crossings` solo exporta conteos y exposición de cohorte completa
con permiso y mínimo de grupos explícitos. No garantiza anonimato de grupos
pequeños. Antes de piloto faltan configuración y fuente autorizadas, horario,
política de retención/divulgación, registro de incidencias, disponibilidad,
revisiones y coste vinculados al mismo periodo. Conservarlos en custodia;
el [diagnóstico de operaciones](DIAGNOSTIC_EXPORT.md) no acredita piloto.

## Ficha privada de la evaluación temporal de desarrollo

`tools.support_provenance.temporal_model_card` enlaza el evaluador
[multibotella](OFFLINE_MULTI_CROSSING_EVALUATION.md) con `model_card`.
Solo admite DEV. El custodio debe verificar por separado procedencia,
licencias, permisos, pesos, instalación y correspondencia con los píxeles.
No publicar los identificadores, las huellas ni la ficha privada.

Para esta función se congelan los datos en orden de sesión. Con
`H = tools.mvp16.fingerprint` y `D = dataclasses.asdict`, calcular fuera
del proceso que presenta los resultados los siguientes compromisos.

1. Antes de medir, fijar `Run.reference = H([H(D(t.plan)) for t in trials])`
   y `Run.groups = H([[t.plan.initial.session_id, t.plan.windows[0].group] for t in trials])`.
   Conservar el sello de Run. El protocolo debe fijar la tolerancia antes
   de ver salidas y la versión del evaluador debe corresponder al código usado.
2. En la entrega, para cada sesión conservar
   `H([H(D(row)) for row in t.predictions])`. Las predicciones son tuplas,
   incluso si están vacías. La custodia independiente fija `approved_input`
   como `H([run.seal, tolerance_ns, lista_de_huellas_por_sesión])`.
   Generar el sello desde el mismo envío que se pretende auditar impediría
   detectar sustituciones.
3. Pasar ambos sellos, las sesiones, los metadatos de la ficha y una función
   `permitted(run_seal, approved_input)` que compruebe el permiso actual
   del par. Se consulta al entrar, antes de puntuar y antes de devolver la
   ficha. Una retirada invalida la salida. Los datos ya deben estar en memoria.

La ficha conserva recuentos y denominadores. El retardo medio superior solo
incluye aciertos y debe leerse junto con las omisiones. Los falsos avisos
por ventana negativa pueden superar uno. El tiempo evaluable se expresa en
objeto-nanosegundos, no en tiempo de cámara. Para cotejar el resultado
completo, comparar `H([approved_input, D(report)])` con `result`, usando
el informe recalculado por `evaluate_multi_crossing_sessions`. Así quedan
vinculadas también las familias y las distribuciones de retardos. Una sesión
sin salidas sigue en la agenda. No convertir tramos de la misma sesión en
familias independientes. Este borrador no cierra R01, T03 ni T04.

Prueba reproducible con referencias y predicciones generadas en memoria:
`python -m pytest -q tests/test_support_provenance.py`.
