# 0033 · Contrato propuesto del adaptador sintético

**Estado: pendiente de aprobación de Miguel y Santiago en [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48).** Concreta el [ADR 0032](0032-founders-local-infrastructure.md) para una primera prueba local con fixtures. Conserva [`synthetic-mvp/v1`](../MVP_CONTRACT_FREEZE.md), el [contrato HTTP](../BACKEND.md) y SQLite v1. No aprueba [las interfaces generales](../INTERFACES.md) ni un caso de uso del motor real.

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

## Entrada propuesta: `synthetic-adapter-fixture/v1`

Un objeto JSON UTF-8 de hasta **64 KiB** antes del parser, con **1–256** registros de una sesión y un escenario. Límites propuestos para la prueba local. Campos desconocidos, claves repetidas, `null` donde no se admite, `NaN`/inf, decimales y booleanos en campos enteros se rechazan. Sin texto libre, rutas, URL, credenciales, imágenes ni datos de personas.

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

```json
{
  "schema_version": 1,
  "kind": "synthetic_adapter_fixture",
  "time_basis": "synthetic",
  "source_id": "synthetic-source",
  "session_id": "synthetic-session-a",
  "scenario_id": "contract",
  "end_ns": 6000000000,
  "records": [
    {"sequence": 0, "start_ns": 0, "end_ns": 1000000000, "status": "event"},
    {"sequence": 1, "start_ns": 1000000000, "end_ns": 2000000000, "status": "observation", "reason": "no_detections"},
    {"sequence": 2, "start_ns": 2000000000, "end_ns": 3000000000, "status": "skipped", "reason": "cadence_skip"},
    {"sequence": 3, "start_ns": 3000000000, "end_ns": 4000000000, "status": "gap", "reason": "capture_gap"},
    {"sequence": 4, "start_ns": 4000000000, "end_ns": 5000000000, "status": "error", "reason": "inference_failed"},
    {"sequence": 5, "start_ns": 5000000000, "end_ns": 6000000000, "status": "abstain", "reason": "insufficient_evidence"}
  ]
}
```

Ejemplos inválidos que sustituyen un registro del fixture: `{"sequence":3,"start_ns":3000000000,"end_ns":4000000000,"status":"gap"}` (falta `reason`) y `{"sequence":5,"start_ns":5000000000,"end_ns":6000000000,"status":"abstain","reason":"occlusion","uncertainty":"synthetic_uncertainty"}` (la abstención no admite incertidumbre de evento). En ambos casos se rechaza el documento completo antes del primer POST.

## Salida y arquitectura

1. **Productor de fixtures:** declara cobertura, intervalos y decisión explícita `event`; los demás resultados no se infieren del silencio. Santiago comprueba que las distinciones corresponden a su productor futuro. El fixture de esta propuesta es manual y no invoca el motor.
2. **Adaptador local:** lee con límites, valida el documento completo y prepara los mensajes de forma pura antes de cualquier HTTP. Conserva `start_ns` y `end_ns` exactos. Reutiliza la regla de `synthetic_events` para la identidad: `uuid5(NAMESPACE_URL, "sanvic/synthetic/v1/{source_id}/{session_id}/{scenario_id}/{sequence}").hex`. Orden, tiempos y motivo de incertidumbre no regeneran un ID ya emitido; la secuencia es parte de la identidad y no puede renumerarse tras publicar. Los IDs no admiten `/`. Reutilizar la lógica de identidad al implementar, sin usar el generador de intervalos regulares para intervalos arbitrarios. Validar cada cuerpo con `sanvic.alerts.decode_event()` antes de enviarlo.
3. **API existente en loopback:** un `POST /api/v1/events` por `event`. Roles, persistencia, revisión y consulta se mantienen en el backend/consola existentes. Sin endpoint de fixture, base adicional, cola durable, credencial de revisión en el adaptador ni acceso directo de éste a SQLite.

Salida para `sequence: 0` del ejemplo; coincide con el cuerpo existente de `synthetic_events` para esos IDs, secuencia e intervalo:

```json
{
  "schema_version": 1,
  "kind": "observable_event",
  "event_id": "8bcf2ce6d2515c44910ac9b72991f622",
  "source_id": "synthetic-source",
  "session_id": "synthetic-session-a",
  "taxonomy": "toy-events-v1",
  "event_type": "generic_test",
  "start_ns": 0,
  "end_ns": 1000000000,
  "evidence_frame_indexes": [],
  "confidence": {"kind": "unknown", "value": null},
  "uncertainty": ["none_known"],
  "extensions": {"sanvic.synthetic": {"scenario_id": "contract", "sequence": 0}}
}
```

Todos los campos del ejemplo son obligatorios **para este mapeo**. `extensions` sigue siendo opcional en el backend; aquí conserva la correlación sintética. La respuesta HTTP de éxito es la alerta existente (`201` o `200`), con `event_id`, `alert_id`, estado y revisión. Sus nanosegundos, cursores y secuencias se representan como cadenas decimales; no pasan por `Number` en el navegador.

Resultado local propuesto, uno por `sequence` de un fixture validado. No se expone un endpoint ni se retiene como auditoría de revisión:

| `result` | Campos adicionales obligatorios |
|---|---|
| `sent` | `http_status` entero `201` o `200`; `alert_id` de la respuesta válida, con el `event_id` esperado. |
| `not_sent` | `status` y `reason` originales (categorías distintas de `event`). |
| `delivery_failed` | `code`: `id_conflict`, `capacity`, `http_rejected` u `outcome_unknown`. No copiar cuerpos ni excepciones. |
| `not_attempted` | Sin campos adicionales; `event` posterior a un error que detuvo los envíos. |

Un rechazo de prevalidación devuelve solo `invalid_fixture` o `unsupported_version`, sin resultados de entrega.

### Entrega, permisos y conservación

- **Reintento:** `200` devuelve la misma alerta y su revisión actual; `409 id_conflict` detiene la entrega. Para `408`, `503` o fallo de transporte, hasta tres intentos totales con el mismo cuerpo, misma identidad, espera y plazos acotados (propuesta: 5 s por intento, esperas de 0,25 y 0,5 s, límite monotónico de 30 s por evento). Un timeout puede haber ocurrido después del commit. `507` detiene la ejecución para revisar capacidad. `400/401/403/413/415/422` u otra respuesta inesperada detienen la entrega sin reenvío automático. Nunca se cambia el ID para resolver un conflicto. Reintentar el POST no vuelve a ejecutar el productor.
- **Alcance del fallo:** prevalidación sin escrituras; cada POST se confirma por separado. Un fallo detiene los envíos siguientes, y no revierte eventos anteriores. Si no puede confirmarse una escritura (por ejemplo, se agotan reintentos de transporte o llega una respuesta de éxito malformada), indicar `outcome_unknown`, sin afirmar que no hubo escritura. No hay atomicidad de lote, garantía de entrega ni reenvío automático al arrancar.
- **Retención:** usar una SQLite desechable y evitar purgas/borrado concurrentes durante las pruebas de reintento. Edad desde admisión (valor por defecto: 7 días); la deduplicación dura mientras exista la fila. Tras borrado/purga un POST idéntico puede crear otra alerta. No reejecutar automáticamente un fixture fuera de una sesión de prueba con retención conocida; para una ejecución independiente usar otra sesión. No se guardan lápidas; la política de copias es independiente.
- **Acceso y auditoría:** el adaptador solo recibe una credencial `ingest` de la instancia; `reader`/`reviewer` consultan, `reviewer` decide con revisión esperada, `admin` lee auditoría y `eraser` purga. La entrada de auditoría de revisión proviene del principal autenticado, no del fixture; caduca con el evento. Los fallos y abstenciones se registran como resultados técnicos acotados de la prueba, sin cuerpos ni secretos, sin simular revisiones. Diagnóstico solo por CLI en esta fase.
- **Versiones:** validar primero `kind` y versión; rechazar desconocidas sin degradar ni escribir. `schema_version: 1` del fixture no equivale a API v1. Cambiar semántica, límites, identidad o campos requiere versión de fixture y ejemplos acordados; un nuevo adaptador debe conservar la traducción de los fixtures v1 si decide soportarlos. No se modifica la huella OpenAPI ni se cambia el significado de IDs ya emitidos; si una futura traducción los cambia, exige plan explícito de transición y comprobación de duplicados.

## Batería de aceptación

Cada fila parte del ejemplo válido y de una base vacía, salvo indicación. **Puerta A**: pruebas futuras de prevalidación/traducción del adaptador. **Puerta B**: HTTP/SQLite/consola existentes, reutilizando `tests/test_backend.py` y `frontend/tests/{backend.ts,console.spec.ts}`. Las mutaciones son vectores de prueba propuestos; pasar B sin A no valida el adaptador.

| Caso | Entrada o secuencia | Resultado exigido |
|---|---|---|
| A/B · Válida | Fixture anterior. | Un POST con el cuerpo esperado, `201`, revisión `0`; cinco resultados no enviados, cada uno con su propia categoría. |
| A · Inválida o incompleta | `end_ns: true` en un registro; quitar `source_id`; repetir una clave; añadir `event_id` al fixture; cambiar la longitud total sin añadir el tramo. Cada mutación por separado. | Rechazo completo **antes del primer POST**, incluso con el error al final. |
| A/B · Identidad | Repetir `sequence: 0` en otro registro; en otro ensayo, conservar la identidad y cambiar `uncertainty` de la fila `0` a `synthetic_uncertainty` después de la primera admisión. | El primero se rechaza localmente; el segundo entrega el mismo `event_id` y obtiene `409 id_conflict`, sin nueva fila. Una sesión diferente genera otro ID. |
| A/B · Reintento | Enviar dos veces; repetir tras reinicio y tras la revisión; simular pérdida de la primera respuesta después de commit. | `201` y luego `200`, mismo `alert_id`, una fila, revisión actual; límite de reintentos respetado. Probar también el agotamiento, sin afirmar ausencia de escritura. |
| A · Hueco, omisión y fallo | Conservar las filas `gap`, `skipped`, `error`; cambiar el final del primer evento a `4000000000` para solaparlo con el hueco; separar un reset en otra sesión con origen cero. | Estados distintos sin nuevos POST; solape rechazado, sesiones separadas; no se rellenan intervalos ni se fabrican negativos. |
| A/B · Abstención | Conservar `abstain`; en otro ensayo declarar `event` con `synthetic_uncertainty`. | Abstención sin POST; el evento incierto se admite como evento sintético revisable. |
| A/B · Versión y precisión | Fixture con `schema_version: 2`; POST directo del ejemplo con versión de evento `2`; variante válida con fin `9007199254740993` como número entero (ajustar la cobertura de la traza o usar un solo registro). | Fixture sin HTTP, POST inválido `400`, y valor válido devuelto exactamente como cadena decimal. |
| A/B · Permisos y capacidad | Enviar sin credencial, con `reader`, con `ingest`; simular `503`, y llenar cuota para `507`. | `401`, `403`, admisión autorizada; reintento acotado solo para indisponibilidad según política y parada ante saturación. `ingest` no revisa ni lee auditoría. |
| B · Persistencia, frontend y auditoría | Consultar la alerta en el frontend, confirmar manualmente con `expected_revision: 0` (incluido un conflicto concurrente), reiniciar y consultar con `admin`. | El mismo ID pasa de pendiente a revisión `1`, queda una única decisión con actor autenticado y persiste tras reinicio. Comprobar purga/cascada y que una alerta purgada no garantice deduplicación. |

Los fixtures no sirven para medir eficacia del motor. Esa puerta exige referencias independientes, negativos, cobertura, omisiones, falsos avisos, latencia y abstención en un protocolo aprobado antes de evaluar #50–#52.

## Decisiones para los dos fundadores

| Decisión | Situación y problema | Alternativas; recomendación y motivo | Responsable y aceptación |
|---|---|---|---|
| D1 · Frontera | JSONL y episodios son señales; no declaran un evento de producto. | Usar export bruto, o fixture discriminado. **Fixture completo v1**: verifica transporte sin inferir semántica. El evento de producto se elige aparte, en #48/#52. | Santiago aporta casos; ambos aprueban. Una señal técnica o lista vacía nunca emite un evento. |
| D2 · Tiempo y cobertura | Segundos/índices no equivalen a ns ni a UTC; hay omisiones y resets. | Derivar tiempos vía FPS, o declarar reloj y cobertura. **Ns sintéticos enteros, huecos explícitos y nueva sesión**: no inventa tiempos. | Miguel captura y Santiago consumidor; ambos aprueban. Preservar precisión, rechazar cruces y demostrar reset. |
| D3 · Identidad y reintentos | Hay idempotencia por evento retenido; un timeout puede ocultar un commit. | ID aleatorio/derivado del contenido, o identidad fija de ámbito y secuencia. **Regla UUID existente, reintento acotado y sin replay durable**: conserva la deduplicación y detecta cambios. | Miguel entrega, Santiago garantiza estabilidad del productor. `201→200`, `409` ante cambio y caso de respuesta perdida. |
| D4 · Fallo, omisión y abstención | Inferencia vacía, fallo y abstención tienen significado distinto. | Convertir todos en alertas inciertas, o conservar estados separados. **Separar estados y admitir solo `event`**: conserva cobertura sin contaminar revisión. | Santiago define los motivos; Miguel verifica que no se envían. Cero altas para estados no publicables. |
| D5 · Permisos y conservación | Roles, retención y auditoría ya existen; exponer diagnóstico agregaría acceso. | Mantener el perfil y CLI, o añadir permisos/endpoints. **Reutilizar roles/TTL existentes y CLI**: evita otro plano de acceso; revisar política real más adelante. | Miguel demuestra roles, purga, actor y reinicio; ambos aprueban alcance. |
| D6 · Versiones y puerta de integración | Hay OpenAPI congelado, pero falta transición para el productor real. | Aceptar cambios tácitos, o rechazar versiones desconocidas y acordar transición. **Versiones independientes, fixture versionado y batería A/B**: prueba un cambio sin tocar consumidores. | Ambos aprueban cambios; Miguel verifica API y Santiago semántica. Batería completa, huella OpenAPI intacta y decisión registrada en #48. |

**Siguiente entrega tras aprobación:** Miguel implementa la prevalidación y traducción de fixtures con los validadores existentes; Santiago revisa los vectores y confirma las limitaciones de sus salidas. Ambos revisan la batería A/B y su evidencia en #48. La conexión del motor exige un acuerdo posterior sobre productor, tiempo y evento, y no sustituye la puerta de eficacia.
