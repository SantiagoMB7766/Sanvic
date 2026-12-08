# 0033 · Contrato aprobado del adaptador sintético

**Estado: aprobado el 8 de diciembre de 2026.** Miguel comunicó expresamente que ambos fundadores adoptan las seis alternativas de la columna «Recomendación» D1–D6 de la [propuesta en `345348f`](https://github.com/SantiagoMB7766/Sanvic/blob/345348f/docs/decisions/0033-synthetic-adapter-contract-proposal.md); consta en [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7522518537). Concreta el [ADR 0032](0032-founders-local-infrastructure.md) solo para el laboratorio de fixtures. Conserva [`synthetic-mvp/v1`](../MVP_CONTRACT_FREEZE.md), el [contrato HTTP](../BACKEND.md) y SQLite v1. Las [interfaces generales](../INTERFACES.md), productor real, cámaras reales, datos personales, piloto y despliegue comercial requieren autorización independiente.

## Compatibilidad actual

| Dato | Lo que existe | Traducción o información pendiente |
|---|---|---|
| Entrada y observación | Captura entrega `(timestamp_s, ndarray BGR)`; detección en memoria devuelve cajas en píxeles, clase y score. El [JSONL v1](../ANOTACIONES.md) exporta cajas normalizadas, `session_id`, `frame_index` y objetos de los frames **inferidos**, incluso con `objects: []`. | El backend ingiere un **intervalo** sintético, sin píxeles, cajas, score, identidad de modelo o referencias a frames. Ninguna caja ni lista vacía se traduce a evento. Falta un productor de intervalos con semántica y fuentes acordadas. |
| IDs | JSONL alinea por sesión e índice de frame; no incluye `source_id` o `event_id` por fila. SQLite exige un `event_id` único en toda la base y asigna su propio `alert_id`. | Los IDs de sesión pueden ser compatibles en sintaxis, pero el perfil exige prefijo `synthetic-` para fuente/sesión. Usar IDs sintéticos dedicados y derivar la identidad del evento de su ámbito y secuencia estables; nunca reutilizar `frame_index` como `event_id`. |
| Relojes | Captura y [episodios](../EPISODIOS.md) usan segundos relativos; según la fuente, posición de vídeo reportada/estimada, tiempo sintético o reloj de captura. El JSONL por frame carece de timestamp. El informe de episodios tiene intervalos en segundos, motivos `quiet`, `observation_gap`, `stream_end` y cola acotada. | El fixture declara un reloj generado y valores exactos en ns. No se convierte un índice vía FPS nominal. Para un productor real queda por fijar origen, calidad, conversión/redondeo de segundos a ns (incluidos empates e intervalos colapsados) y reset de sesión. El backend usa UTC de pared para admisión/revisión, y secuencias para ordenar; esos tiempos no miden latencia del motor. |
| Huecos y omisiones | La [captura supervisada](0017-supervised-capture.md) registra huecos/loss con fin posiblemente desconocido. [Presencia](../PRESENCIA.md) puede censurar intervalos por hueco. Una fila JSONL ausente no especifica si hubo cadencia, fallo, pérdida o final de captura; `objects: []` es una inferencia ejecutada sin detecciones, no una etiqueta de fondo. | En el fixture, `gap` y `skipped` son explícitos y no crean alertas ni negativos. Un hueco abierto real o fin censurado no puede completarse a partir del informe; no se sintetiza un cierre. |
| Error y abstención | La captura tiene códigos de fallo propios. El [pronóstico escalar experimental](../EXPERIMENTO_017.md) puede abstenerse según horizonte/soporte/residuos; no emite eventos. Los scores de objetos no son probabilidades calibradas. | Separar fallo técnico, abstención deliberada ante evidencia insuficiente y respuesta HTTP. `synthetic_uncertainty` significa que **sí** existe un evento del simulador para revisión; no representa abstención. No hay un sobre común de errores o abstenciones del motor actual. |
| Validación e idempotencia | El lector JSONL valida esquema, orden, unicidad y pie completo; no deduplica alertas. `decode_event` valida el perfil sintético; SQLite compara el evento validado dentro de la transacción y conserva la alerta actual durante la retención. | La identidad estable y la validación del fixture son responsabilidad de la traducción. No hay deduplicación entre sesiones de captura implícita, entrega exactamente una vez ni protección después de la purga. |

[PR #130](https://github.com/SantiagoMB7766/Sanvic/pull/130) añadió preparación offline de medios/CVAT. [#128](https://github.com/SantiagoMB7766/Sanvic/issues/128) cerró con 16 fotos en un grupo `train`, 16 huecos de anotación y cero negativos completos. Eso no añade un emisor de eventos ni satisface la evaluación reservada de [#50](https://github.com/SantiagoMB7766/Sanvic/issues/50) → [#51](https://github.com/SantiagoMB7766/Sanvic/issues/51) → [#52](https://github.com/SantiagoMB7766/Sanvic/issues/52).

## Entrada: `synthetic-adapter-fixture/v1`

Un objeto JSON UTF-8 de hasta **64 KiB** antes del parser, con **1–256** registros de una sesión y un escenario. Campos desconocidos, claves repetidas, `null` donde no se admite, `NaN`/inf, decimales y booleanos en campos enteros se rechazan. Sin texto libre, rutas, URL, credenciales, imágenes ni datos de personas.

| Campo obligatorio del objeto | Tipo y regla |
|---|---|
| `schema_version`, `kind`, `time_basis` | Entero `1` y cadenas literales `synthetic_adapter_fixture`, `synthetic`. Calidad generada implícita en esta versión. |
| `source_id`, `session_id`, `scenario_id` | ID de 1–64 caracteres ASCII `[A-Za-z0-9._-]`, inicial alfanumérica. Los dos primeros requieren prefijo `synthetic-` y sufijo no vacío. Una nueva sesión de simulación usa otro `session_id`; reintentar conserva los tres IDs. |
| `end_ns` | Entero positivo ≤ `2**63 - 1`; límite exclusivo declarado de la sesión simulada. |
| `records` | Lista no vacía, con `sequence`, `start_ns`, `end_ns`, `status` por registro. Los tres números son enteros no negativos ≤ `2**63 - 1`. `sequence` empieza en 0 y aumenta exactamente en 1; los tiempos forman intervalos `[start_ns,end_ns)` de duración positiva, contiguos desde 0 hasta el límite declarado. Los segmentos sin información se declaran de forma explícita. |

| `status` | Campos específicos permitidos | Resultado de traducción |
|---|---|---|
| `event` | `uncertainty` opcional: `none_known` (por defecto) o `synthetic_uncertainty`. Sin `reason`. | Un único evento del simulador apto para revisión. |
| `observation` | `reason` obligatorio: `no_detections` o `signal_only`. | Observación técnica sin decisión de emitir evento. |
| `gap` | `reason: "capture_gap"` obligatorio. | Tramo sin cobertura conocida; no se rellena ni se une con el tramo siguiente. |
| `skipped` | `reason: "cadence_skip"` obligatorio. | Inferencia no realizada; no se contabiliza como observación. |
| `error` | `reason` obligatorio: `capture_failed` o `inference_failed`. | Fallo técnico de la simulación; no habilita por sí solo un reintento HTTP. |
| `abstain` | `reason` obligatorio: `insufficient_evidence` u `occlusion`. | Decisión explícita de no emitir; conserva la omisión a efectos de evaluación. |

Solo `event` se traduce a ingesta. Los demás estados conservan su categoría por separado. Un reset requiere otro fixture con nueva sesión y origen cero. Esta entrada describe una traza **sintética completa**; rechaza prefijos, solapes y huecos implícitos. No es un contrato de streaming ni una restricción nueva del motor.

### Ejemplo de entrada válida

El [vector compartido](examples/synthetic-adapter-v1.json) contiene dos objetos: `fixture` es la entrada completa y `expected_event` es el único cuerpo HTTP esperado. Por ejemplo, la secuencia `0` declara un evento en `[0,1000000000)` ns y la secuencia `3` declara un hueco en `[3000000000,4000000000)` ns. El contenedor con ambos objetos es solo un artefacto de prueba; no se envía al adaptador ni al backend.

Ejemplos inválidos que sustituyen un registro del fixture: `{"sequence":3,"start_ns":3000000000,"end_ns":4000000000,"status":"gap"}` (falta `reason`) y `{"sequence":5,"start_ns":5000000000,"end_ns":6000000000,"status":"abstain","reason":"occlusion","uncertainty":"synthetic_uncertainty"}` (la abstención no admite incertidumbre de evento). En ambos casos se rechaza el documento completo antes del primer POST.

## Salida y arquitectura

1. **Productor de fixtures:** declara cobertura, intervalos y decisión explícita `event`; los demás resultados no se infieren del silencio. Santiago puede revisar estas distinciones con los vectores sintéticos. El fixture compartido es manual y no invoca el motor.
2. **Adaptador local:** lee con límites, valida el documento completo y prepara los mensajes de forma pura antes de cualquier HTTP. Conserva `start_ns` y `end_ns` exactos. Reutiliza la regla de `synthetic_events` para la identidad: `uuid5(NAMESPACE_URL, "sanvic/synthetic/v1/{source_id}/{session_id}/{scenario_id}/{sequence}").hex`. Orden, tiempos y motivo de incertidumbre no regeneran un ID ya emitido; la secuencia es parte de la identidad y no puede renumerarse tras publicar. Los IDs no admiten `/`. Reutilizar la lógica de identidad al implementar, sin usar el generador de intervalos regulares para intervalos arbitrarios. Validar cada cuerpo con `sanvic.alerts.decode_event()` antes de enviarlo.
3. **API existente en loopback:** un `POST /api/v1/events` por `event`. Roles, persistencia, revisión y consulta se mantienen en el backend/consola existentes. Sin endpoint de fixture, base adicional, cola durable, credencial de revisión en el adaptador ni acceso directo de éste a SQLite.

La salida `expected_event` para `sequence: 0` coincide con `synthetic_events` para esos IDs e intervalo. Es `observable_event` de taxonomía `toy-events-v1` y tipo `generic_test`, con `event_id: "8bcf2ce6d2515c44910ac9b72991f622"`, sin evidencia de vídeo y con confianza desconocida.

Todos los campos del ejemplo son obligatorios **para este mapeo**. `extensions` sigue siendo opcional en el backend; aquí conserva la correlación sintética. La respuesta HTTP de éxito es la alerta existente (`201` o `200`), con `event_id`, `alert_id`, estado y revisión. Sus nanosegundos, cursores y secuencias se representan como cadenas decimales; no pasan por `Number` en el navegador.

Resultado local, uno por `sequence` de un fixture validado. No se expone un endpoint ni se retiene como auditoría de revisión:

| `result` | Campos adicionales obligatorios |
|---|---|
| `sent` | `http_status` entero `201` o `200`; `alert_id` de la respuesta válida, con el `event_id` esperado. |
| `not_sent` | `status` y `reason` originales (categorías distintas de `event`). |
| `delivery_failed` | `code`: `id_conflict`, `capacity`, `http_rejected` u `outcome_unknown`. No copiar cuerpos ni excepciones. |
| `not_attempted` | Sin campos adicionales; `event` posterior a un error que detuvo los envíos. |

Un rechazo de prevalidación devuelve solo `invalid_fixture` o `unsupported_version`, sin resultados de entrega.

### Entrega, permisos y conservación

- **Reintento:** `200` devuelve la misma alerta y su revisión actual; `409 id_conflict` detiene la entrega. Para `408`, `503` o fallo de transporte, hasta tres intentos totales con el mismo cuerpo, misma identidad, 5 s por intento, esperas de 0,25 y 0,5 s y límite monotónico de 30 s por evento. Un timeout puede haber ocurrido después del commit. `507` detiene la ejecución para revisar capacidad. `400/401/403/413/415/422` u otra respuesta inesperada detienen la entrega sin reenvío automático. Nunca se cambia el ID para resolver un conflicto. Reintentar el POST no vuelve a ejecutar el productor.
- **Alcance del fallo:** prevalidación sin escrituras; cada POST se confirma por separado. Un fallo detiene los envíos siguientes y no revierte eventos anteriores. Si un intento pudo haber hecho commit y no se obtiene confirmación válida para el mismo evento, indicar `outcome_unknown`, aunque un intento posterior devuelva `401`, `507` u otro rechazo. Un éxito malformado también deja el resultado incierto. El rechazo posterior detiene los envíos, pero no demuestra que el anterior no escribió. No hay atomicidad de lote, garantía de entrega ni reenvío automático al arrancar.
- **Retención:** usar una SQLite desechable y evitar purgas/borrado concurrentes durante las pruebas de reintento. Edad desde admisión (valor por defecto: 7 días); la deduplicación dura mientras exista la fila. Tras borrado/purga un POST idéntico puede crear otra alerta. No reejecutar automáticamente un fixture fuera de una sesión de prueba con retención conocida; para una ejecución independiente usar otra sesión. No se guardan lápidas; la política de copias es independiente.
- **Acceso y auditoría:** el adaptador solo recibe una credencial `ingest` de la instancia; `reader`/`reviewer` consultan, `reviewer` decide con revisión esperada, `admin` lee auditoría y `eraser` purga. La entrada de auditoría de revisión proviene del principal autenticado, no del fixture; caduca con el evento. Los fallos y abstenciones se registran como resultados técnicos acotados de la prueba, sin cuerpos ni secretos, sin simular revisiones. Diagnóstico solo por CLI en esta fase.
- **Versiones:** validar primero `kind` y versión; rechazar desconocidas sin degradar ni escribir. `schema_version: 1` del fixture no equivale a API v1. Cambiar semántica, límites, identidad o campos requiere versión de fixture y ejemplos acordados; un nuevo adaptador debe conservar la traducción de los fixtures v1 si decide soportarlos. No se modifica la huella OpenAPI ni se cambia el significado de IDs ya emitidos; si una futura traducción los cambia, exige plan explícito de transición y comprobación de duplicados.

## Batería de aceptación

Cada fila parte del ejemplo válido y de una base vacía, salvo indicación.
**Puerta A**: `tests/test_synthetic_adapter.py` valida prevalidación, traducción y política de transporte.
**Puerta B**: `tests/test_backend.py` cubre compatibilidad OpenAPI, permisos, commit con respuesta perdida, concurrencia, retención y purga; el caso `fixture compartido por el adaptador` en `frontend/tests/console.spec.ts` pasa el objeto `fixture` a la CLI y prueba admisión, permisos, revisión manual y auditoría tras el reinicio. `expected_event` sirve como oráculo de prueba.

| Caso | Entrada o secuencia | Resultado exigido |
|---|---|---|
| A/B · Válida | Fixture anterior. | Un POST con el cuerpo esperado, `201`, revisión `0`; cinco resultados no enviados, cada uno con su propia categoría. |
| A · Inválida o incompleta | `end_ns: true` en un registro; quitar `source_id`; repetir una clave; añadir `event_id` al fixture; cambiar la longitud total sin añadir el tramo. Cada mutación por separado. | Rechazo completo **antes del primer POST**, incluso con el error al final. |
| A/B · Identidad | Repetir `sequence: 0` en otro registro; en otro ensayo, conservar la identidad y cambiar `uncertainty` de la fila `0` a `synthetic_uncertainty` después de la primera admisión. | El primero se rechaza localmente; el segundo entrega el mismo `event_id` y obtiene `409 id_conflict`, sin nueva fila. Una sesión diferente genera otro ID. |
| A/B · Reintento | Enviar dos veces; repetir tras reinicio y tras la revisión; simular pérdida de la primera respuesta después de commit, y en otro caso responder `401` al reintento. | `201` y luego `200` al repetir una admisión conocida; mismo `alert_id`, una fila y revisión actual. Respetar el límite de reintentos; si nunca se confirma el primer commit, `outcome_unknown`, incluso ante el `401` posterior. |
| A · Hueco, omisión y fallo | Conservar las filas `gap`, `skipped`, `error`; cambiar el final del primer evento a `4000000000` para solaparlo con el hueco; separar un reset en otra sesión con origen cero. | Estados distintos sin nuevos POST; solape rechazado, sesiones separadas; no se rellenan intervalos ni se fabrican negativos. |
| A/B · Abstención | Conservar `abstain`; en otro ensayo declarar `event` con `synthetic_uncertainty`. | Abstención sin POST; el evento incierto se admite como evento sintético revisable. |
| A/B · Versión y precisión | Fixture con `schema_version: 2`; POST directo del ejemplo con versión de evento `2`; variante válida con fin `9007199254740993` como número entero (ajustar la cobertura de la traza o usar un solo registro). | Fixture sin HTTP, POST inválido `400`, y valor válido devuelto exactamente como cadena decimal. |
| A/B · Permisos y capacidad | Enviar sin credencial, con `reader`, con `ingest`; simular `503`, y llenar cuota para `507`. | `401`, `403`, admisión autorizada; reintento acotado solo para indisponibilidad según política y parada ante saturación. `ingest` no revisa ni lee auditoría. |
| B · Persistencia, frontend y auditoría | Consultar la alerta en el frontend, confirmar manualmente con `expected_revision: 0` (incluido un conflicto concurrente), reiniciar y consultar con `admin`. | El mismo ID pasa de pendiente a revisión `1`, queda una única decisión con actor autenticado y persiste tras reinicio. Comprobar purga/cascada y que una alerta purgada no garantice deduplicación. |

Los fixtures no sirven para medir eficacia del motor. Esa puerta exige referencias independientes, negativos, cobertura, omisiones, falsos avisos, latencia y abstención en un protocolo aprobado antes de evaluar #50–#52.

## Ejecución local

En una instancia desechable del [backend local](../BACKEND.md), provisionar una
credencial de rol `ingest` e introducirla mediante `SANVIC_INGEST_TOKEN` en el
entorno del proceso. Ejecutar con el puerto de esa instancia, por ejemplo `18080`.
El destino está fijado a `127.0.0.1`; el cliente no usa proxies ni sigue redirecciones.

```bash
python -m sanvic.synthetic_adapter --port 18080 fixture.json
```

La CLI recibe el objeto `fixture` solo (un archivo o `-` para stdin). Los
nanosegundos son enteros JSON; para preparar variantes por encima de `2**53`,
usar un lector/escritor con enteros exactos. La salida contiene `results` y
una fila por secuencia, o solo `code` si se rechaza la prevalidación. Código de
salida: 0 si se procesó la traza sin fallo de entrega, 1 si se detuvo un envío,
2 si se rechazaron la entrada o la configuración. Los errores de transporte
tras iniciar un POST se consideran ambiguos hasta recibir una confirmación
válida. Un `outcome_unknown` requiere comprobar la instancia y su ventana de
retención antes de decidir un reenvío manual.

Pruebas reproducibles (entorno Python y herramientas de [frontend](../FRONTEND.md) preparados):

```bash
python -m pytest -q tests/test_synthetic_adapter.py tests/test_backend.py tests/test_alerts.py
(cd frontend && npm run contract -- --check && npm run test:e2e -- --grep 'fixture compartido por el adaptador')
```

## Decisiones para los dos fundadores

**Aprobadas:** las seis recomendaciones de la tabla para el fixture y su adaptador, con el alcance indicado arriba. La revisión de la PR y las puertas A/B se registran por separado del acuerdo.

| Decisión | Situación actual | Alternativas | Recomendación | Justificación | Riesgos | Trabajo que desbloquea | Criterio de aceptación |
|---|---|---|---|---|---|---|---|
| D1 · Frontera | JSONL y episodios son señales, sin declaración de evento. | Export bruto; fixture discriminado. | Adoptar `synthetic-adapter-fixture/v1` completo; exigir `event` explícito. | Permite probar integración sin atribuir semántica. | Confundir señal con evento de producto. | Santiago revisa el vector; Miguel implementa el mapeo. | Una señal o lista vacía nunca emite un evento. |
| D2 · Reloj y cobertura | Segundos/índices del motor y UTC de backend tienen bases distintas. | Tiempo por FPS; reloj explícito. | Usar ns enteros sintéticos, huecos explícitos y nueva sesión al reset. | Conserva precisión y cobertura sin interpolar evidencia. | Pérdida de precisión en JS; intervalos que ocultan omisiones. | Casos temporales de ambos y base para futura traducción de reloj real. | Precisión encima de `2**53`, rechazo de solape y reset reproducible. |
| D3 · Identidad y reintentos | API deduplica mientras existe la fila; el commit puede preceder al timeout. | ID nuevo por envío; ID estable y reintento acotado. | Reutilizar UUID de ámbito/secuencia, tres intentos como máximo y sin replay durable. | Se reutiliza la garantía de SQLite y se detectan cambios de contenido. | Un borrado permite readmisión; un rechazo posterior no descarta un commit previo. | Miguel implementa entrega; Santiago garantiza identidad estable del productor futuro. | `201→200`, `409` ante cambio y preservación de `outcome_unknown`. |
| D4 · Fallo, omisión y abstención | Una inferencia vacía, un fallo y una abstención significan cosas distintas. | Alertas inciertas para todo; categorías separadas. | Conservar estado y motivo; admitir solo `event`. | Preserva denominadores y evita contaminar la revisión. | Interpretar ausencia de alerta como negativo observado. | Santiago fija motivos; Miguel verifica que no se envían. | Cero POST para `observation`, `skipped`, `gap`, `error` o `abstain`. |
| D5 · Permisos y conservación | Roles, retención y auditoría ya existen. | Conservar perfil/CLI; añadir permisos o endpoint de diagnóstico. | Solo `ingest` para el adaptador; mantener roles, retención del backend y CLI. | Limita acceso y reutiliza la auditoría autenticada. | Exposición de credenciales; confundir auditoría ligada al evento con registro permanente. | Miguel verifica permisos, retención y reinicio en base desechable. | Rechazos por rol, revisión única con actor autenticado y purga en cascada. |
| D6 · Versiones | HTTP/OpenAPI v1 existentes; aún no hay acuerdo del productor real. | Compatibilidad tácita; versiones independientes con rechazo explícito. | Rechazar versiones desconocidas antes del POST; exigir A/B y transición explícita para cambios. | Evita cambios silenciosos de semántica y duplicación. | Dos alertas para un evento al cambiar su identidad entre versiones. | Ambos pueden revisar compatibilidad sin tocar consumidores. | Batería A/B superada, huella OpenAPI intacta y decisión registrada en #48. |

## Hoja de ruta y condiciones del MVP

1. **En paralelo ahora:** Santiago puede avanzar las anotaciones y grupos en #50 a partir de #128, que ya está cerrada. La evaluación reservada requiere los permisos y criterios de datos acordados.
2. **Integración sintética:** revisar la implementación y reproducir A (forma, intervalos, identidad, no envíos y transporte) y B (persistencia, consulta, revisión y auditoría). Santiago puede revisar los vectores sintéticos; la conexión del motor requiere un acuerdo independiente.
3. **Vía de eficacia:** #50 (referencias independientes, grupos y cohorte reservada) → #51 (comparación con criterios previos) → #52 (evento observable, falsos avisos, omisiones, cobertura, latencia y abstención). Ambos deben acordar el productor real, su reloj y el caso de uso. El MVP integrado exige evidencia técnica con ese contrato y resultados de #52 dentro de los criterios acordados. El piloto [#56](https://github.com/SantiagoMB7766/Sanvic/issues/56) requiere autorización específica; [#57](https://github.com/SantiagoMB7766/Sanvic/issues/57) depende de la evidencia de #56 para capacidad de despliegue.
