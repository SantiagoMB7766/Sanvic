# DEC-M-ACCEL-280 r1 · adaptadores propuestos, sin activación

R3 de Miguel. Validar por módulos antes de adoptar. Se conservan formatos,
perfiles y evaluadores. No hay CLI de acceso, autoridad de producto ni cambios
en Studio. `python -m pytest -q tests/test_accel_*.py` usa datos generados.

## Custodia y evaluación de una toma DEV

[Revisión única](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7741619684)
y [solicitud de evaluación absoluta](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7743246586).
No esperar otro candidato para esta comparación. Una persona autorizada
comprueba el sello independiente de `SHA256.txt`, destinatario, alcance y
declaraciones. `tools.accel_reference.load_frozen` acepta un diccionario en
memoria con dicho fichero y los cuatro payloads que identifica, `expected`
externo y `custody=True` solo tras ese control. Nunca enviar sesiones de
trabajo, sal por separado, respuestas o hashes privados por GitHub.

El lector coteja compromiso, cierre, recibo, agenda y todas las celdas del
export actual. Solo admite el lote DEV único de diez segmentos sin rupturas
humanas interiores. Rechaza otros diseños. Conserva acciones completas por
marca, no por agrupación de clases; `slide`, `idle` y `reach` no son acciones
positivas. Excluye dudas, incompletas, costuras y cola de la exposición
revisada. Los PTS absolutos de los mapas **no prueban** ticks de origen.
Usar [#329](https://github.com/SantiagoMB7766/Sanvic/pull/329) para contrastar
estos últimos si existe recibo nativo, y verificar por separado soporte
documental, orientación, índices y disponibilidad de huellas. No imputar
huellas ausentes ni confundir ventanas disponibles y decisiones puntuadas.

Para `tools.accel_trace` hacen falta el ledger original autenticado y permiso
aplicable. Nunca reconstruirlo de métricas o de respuestas humanas.

1. El custodio verifica hashes y procedencia del candidato no lineal, receta,
   geometría, admisiones, entorno, código y perfil. Usar el sello del `Run` de
   [#325](https://github.com/SantiagoMB7766/Sanvic/pull/325) y la identidad
   efectiva del intento; si faltan, detener el enlace. Una evaluación DEV
   única no satisface la atestación `independent_review` del preflight final.
2. `Segment` corresponde a un mapa en orden del original: sesión del productor,
   aristas/estados de entrada **técnicos** y filas de `action_dino_lab` con EOF
   separado. Un ledger local conserva su formato y sello. Para un ledger
   histórico absoluto, cada segmento declara `historical_end_ns` desde el
   manifiesto autenticado. `project` compara índices globales y PTS originales,
   incluso las referencias anidadas y el EOF, sin aplicar otro offset. El sello
   histórico tiene su propio dominio e incluye todos los extremos exclusivos.
   Antes de reproducir una fila, `project` coteja el orden de entrada contra
   los índices del original. Tras cada tramo, el primer PTS sin consumir
   (o la duración al agotar la agenda) fija el extremo exclusivo absoluto.
   Esta igualdad en ns enteros evita tanto huecos artificiales como solapes;
   no añade tiempo observado ni rellena la costura.
   `evaluate_lab` conserva el ensayo local (`local-lab`). `evaluate_dev` solo
   admite el dominio absoluto: el custodio resuelve por sello de `Comparison`
   el `AttemptManifest` autenticado fuera del ledger (original, Run, intento,
   ledger y extremos). Cada fin debe coincidir con el manifiesto y con el
   primer PTS siguiente o la duración final de dev-unica-r1. El callback es
   una frontera de confianza; falta acreditar el registro real en custodia.
   `resolve` debe devolver `None` si el registro no acredita la procedencia
   absoluta, incluida la vinculación del intento a las filas originales.
   `authorized` consulta por separado la autorización vigente del plan exacto.
   Ni la referencia ni recalcular el sello del ledger conceden ese permiso.
   `ledger_seal` liga estos datos, la referencia y el perfil. Congelar por
   canal independiente antes de cotejar. `project` verifica cada decisión,
   pérdida, bloque, confirmación y cierre tras las puntuaciones. No reproduce
   extracción, trayectoria ni cabeza; no ejecuta el replay lineal reservado.
3. Las entradas `Projection.streams` conservan el reloj declarado. El modo
   histórico se usa para evaluar, sin entregar sus streams al adaptador local.
   Para el contrato local r1, `deliver` requiere identidad de clip y contexto aprobadas,
   duración local original y hashes efectivos. Terminar cada productor antes
   de iniciar otro. No deducir IDs, duración ni autorizaciones de la proyección.
   Contrastar las entregas originales con `audit_linked_delivery` de #325,
   incluida la revisión persistida y export de la misma versión. Una nueva
   entrega generada jamás acredita la [traza real I01](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7735020443).
4. `Comparison` liga sello externo de referencia, ledger, intento, cortes
   físicos independientes y parámetros explícitos. `evaluate_dev` requiere
   autorización **separada** y actual para su sello exacto, incluso al devolver
   resultados. Conserva una sola agrupación, reutiliza `partition_action_trial`,
   `evaluate_action_trials` y `evaluate_negative_exposure`. Informar por clase
   omisiones, falsos avisos, desconocidos, retardo causal incluyendo omisiones,
   cobertura y horas negativas. Los conteos de decisiones y las abstenciones
   de acciones confirmadas tienen denominadores distintos. Sin inferencia
   estadística desde un grupo, calibración o validación independiente de T01.

Vector mínimo sin ficheros privados (dos segmentos, PTS por encima de 2^53):

```sh
python -m pytest -q tests/test_accel_trace.py -k 'absolute_seam or order_before or local_nonzero or historical_comparison'
```

La frontera ±1 ns y la cola corta deben fallar aun con un sello coherente.
El control exacto admite solo la comparación autorizada; modificar la identidad
del original, Run, intento o ledger en custodia debe invalidarla. Un origen
local distinto de cero conserva los tiempos originales del ensayo.

## Imágenes y control independiente

[QA r2](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7743028156)
y [propuesta de sesión](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7743469163).
Custodio: autenticar primero inventario/decisiones, permisos individuales y
vocabulario. `accel_qa.predeclare` requiere `current` por tarea/copia, incluida
vigencia y privacidad. Sellar antes de respuestas. `accel_session.bind_aliases`
traduce por digest y dimensiones del B original, nunca por posición o título.
No revelar la muestra, créditos, objetivos ni el puente al anotador principal.

`check_editions` y `check_commitments` verifican la propuesta B voluntario
38 / A independiente 11 con registros de emisión autenticados y el vencimiento
mínimo vigente. No expiden, renuevan ni autorizan. El límite genérico de una
hora sigue en vigor. Para una eventual renovación B, conservar selección,
rol y clases; restaurar solo progreso del mismo revisor. Cada compromiso
auténtico cubre su propia selección. Falta aceptar y cotejar el procedimiento
de liberación de cierres con selecciones distintas. No presentar un
compromiso alternativo al visor ni entregar respuestas antes de ambos cierres.
Tras autenticar ambos cierres, declaraciones e independencia, `reconcile`
compara las filas ya verificadas del editor por alias, admite A o B principal,
marca dudas y discrepancias y cuenta grupos declarados sin resolverlas.
Un resultado sin diferencias no demuestra independencia o representatividad.

`accel_inputs.capture_validation` es **otro ámbito**: solo corpus de imágenes
preparado, exhaustivo, autorizado y aislado de validación tras C05 y el
preflight de #325. No aplicar a Y16 ni renombrar particiones. La función
`permitted` valida el sello de `Validation`, incluido el `Run` aprobado, los
hashes y ajustes, fábrica de confianza, condiciones, orden y BGR predeclarados.
Un detector por pasada; los recibos son argumentos `Receipt(**row)` de #325.
Cotejar ambos exports con `compare_validation`. Nunca extraer el plan del
resultado. Se mide `detect` (incluye pre/post), CPU y pared, y aparte la huella
y serialización (ns, rango más próximo superior p50/95/99). El temporizador
exterior del predictor incluye la instrumentación. No es latencia de producto.
Conservar versiones y hashes del informe y `export_seal` en custodia para
`model_card`; licencias, limitaciones y resultados requieren evidencia externa.

## Retirada, fallos y límites de operación

[DEC-M-R02-RETIRE r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7736116223)
en una base SQLite efímera **separada** de Jobs. `accel_retirement.Fixture`
requiere conexión exclusiva por hilo, reloj fiable y testigo externo actual
no reconstruible del diario. Crear solo al aprovisionar un laboratorio nuevo.
El custodio confirma cada sello fuera de la base después del commit y antes
del acuse. Entre ambos, un fallo bloquea: no recuperar el testigo de una copia
antigua ni reaprovisionar al reiniciar. La generación previa es condición
de escritura. `guard` sirve como `resource_check` en #325; `stop` antes de
interrumpir, `drained` solo con prueba de purga y cese, nueva concesión para
rollback elegible. Una retirada terminal excluye el hash de modelo incluso
renombrado. `record` serializa un recibo local frente a la barrera; no hace
atómica la entrega a HTTP ni sustituye el control de intentos de Jobs.
El sello externo cubre exclusivamente la fila de autoridad. Restaurar una
copia anterior con esa misma autoridad puede perder recibos y volver a
admitir un intento ya registrado. La unicidad solo se aplica a la base vigente.
Para garantizar deduplicación tras restauraciones se necesitaría una referencia
externa duradera de intentos y un protocolo de reconciliación con el proveedor.

Sin autoridad persistente de producción, uso en cámara o piloto. Para #56
faltan fuente, horario, concesión, retención y presupuesto aprobados por
responsables, mecanismo de parada y prueba de recuperación por host. Registrar
en custodia interrupción/causa, intervalo sin servicio, descartes, antigüedad,
CPU/RSS, alertas y revisiones vinculadas al mismo periodo. Detener ante retirada,
impedir publicación, drenar, verificar purga y documentar incidentes; reanudar
solo con concesión vigente. Faltan aceptación humana, límites de falsos avisos
y disponibilidad acordados. El laboratorio no acredita piloto ni capacidad.
