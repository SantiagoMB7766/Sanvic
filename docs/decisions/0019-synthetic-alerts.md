# 0019 · Alertas sintéticas con revisión manual

**Alcance aprobado:** [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7489298130) y [#53](https://github.com/SantiagoMB7766/Sanvic/issues/53#issuecomment-7489298062). Se implementa el perfil local sintético, con independencia del núcleo de vídeo y de los modelos.

## Entrada y simulación

`sanvic.synthetic_alerts.synthetic_events(count, ...)` produce un iterador de mensajes JSON UTF-8 (`bytes`), sin E/S ni acumulación. `sanvic.alerts.decode_event()` valida cada mensaje antes de entregar un valor inmutable. El límite es 64 KiB antes de decodificar. Campos del perfil:

| Campos | Regla |
|---|---|
| `schema_version`, `kind`, `taxonomy`, `event_type` | `1`, `observable_event`, `toy-events-v1`, `generic_test`, respectivamente. |
| `event_id`, `source_id`, `session_id` | 1–64 caracteres ASCII `[A-Za-z0-9._-]` con inicial alfanumérica. Fuente y sesión empiezan por `synthetic-` seguido de al menos un carácter. El `event_id` identifica un único evento en toda la cola, aunque cambie la fuente o sesión. |
| `start_ns`, `end_ns` | Intervalo semiabierto `[start_ns,end_ns)`, relativo a la sesión sintética: `0 ≤ start_ns < end_ns ≤ 2⁶³−1`. |
| `evidence_frame_indexes`, `confidence`, `uncertainty` | `[]`, `{"kind":"unknown","value":null}` y exactamente uno de `["none_known"]` o `["synthetic_uncertainty"]`. Son datos del simulador, sin calibración ni evidencia de vídeo. |
| `extensions` | Opcional. Admite solo `sanvic.synthetic`, con `scenario_id` técnico y `sequence` entera entre `0` y `2⁶³−1`. |

Se rechazan campos desconocidos, versiones ajenas al perfil, claves duplicadas, UTF-8/JSON inválido, booleanos en campos enteros, números no enteros/no finitos y valores fuera de rango. Las marcas temporales solo describen el evento: la cola usa el orden de admisión, admite entregas desordenadas y no reconstruye huecos.

El simulador genera IDs deterministas a partir de fuente, sesión, escenario y secuencia, con intervalos contiguos configurables mediante `step_ns`. `uncertain_every=N` marca cada enésimo evento; cero lo desactiva. Para ejecuciones independientes en una misma cola, cambiar la sesión o el escenario. Cambiar tiempo o incertidumbre conservando la identidad de un evento provoca conflicto.

## Admisión, revisión y errores

`ReviewQueue` es un componente Python síncrono; sus operaciones comparten un bloqueo en memoria. `submit(bytes)` valida antes de admitir y devuelve un `Alert` inmutable. `event_id` y `alert_id` ocupan espacios de nombres distintos y comparten el token en la relación uno a uno. `pending()` entrega una instantánea en orden de admisión. La equivalencia de un reintento se comprueba sobre datos validados; por ejemplo, el espaciado y el orden de claves JSON no cambian la identidad. Repetir un evento admitido devuelve la alerta **actual**, incluso si ya fue revisada.

```python
from sanvic.alerts import ReviewQueue
from sanvic.synthetic_alerts import synthetic_events

queue = ReviewQueue(capacity=4)
first, second = synthetic_events(2, uncertain_every=2)
queue.submit(first)
queue.submit(second)
alert = queue.pending()[0]
# Ejecutar esta llamada solo tras una decisión manual.
queue.review(alert.alert_id, alert.revision, "confirmed_observation", "review-demo", "visible_example")
assert queue.submit(first).state == "confirmed_observation"
assert len(queue.audit_log()) == 1
```

La alerta empieza en `pending_review`, revisión `0`. Solo una revisión explícita la lleva a `confirmed_observation` (`visible_example`) o `dismissed` (`insufficient_evidence`, `test_discard`), revisión `1`. Confirmar describe una decisión sobre un ejemplo. La orden exige la revisión esperada y una referencia técnica de auditoría local, `audit_ref`. Repetir exactamente la orden aceptada devuelve el mismo resultado. Otra orden no puede reemplazar la decisión.

El registro conserva alerta, estado anterior y final, revisión, referencia, motivo, timestamp UTC en ns desde la época Unix y secuencia de decisión. `audit_log()` devuelve instantáneas inmutables en orden de decisión incluso si el reloj de pared retrocede. Se admite un reloj de prueba síncrono, rápido y no reentrante. El llamante local es de confianza: `audit_ref` documenta la decisión, sin autenticarla.

| `AlertError.code` | Resultado |
|---|---|
| `invalid_message`, `invalid_review` | Entrada fuera de contrato. |
| `id_conflict` | El ID ya está admitido con otro contenido. |
| `revision_conflict`, `alert_not_found` | Revisión obsoleta/incorrecta o alerta inexistente. |
| `queue_full` | Rechazo de un evento nuevo; el mismo proceso no recupera capacidad. |
| `processing_error` | El reloj de revisión falló o devolvió un valor inválido; se puede reintentar sin efectos parciales. |

## Capacidad y continuidad

`capacity` (256 por defecto) incluye pendientes y finalizadas. Solo se conserva un registro de alerta y como máximo una decisión por evento admitido; revisar una alerta no libera capacidad. Las entradas nuevas rechazadas no se guardan y una cola llena sigue aceptando reintentos y revisiones de lo ya admitido. Las instantáneas de consulta tienen como máximo `capacity` elementos. El límite cubre registros del componente, no el RSS del proceso, las copias retenidas por los llamantes ni la cantidad de llamadas simultáneas. El adaptador futuro deberá limitar las solicitudes y cuerpos antes de construir el `bytes` de entrada.

Al recrear la cola o reiniciar el proceso se pierden alertas, deduplicación y auditoría. El registro no es durable ni resistente a manipulaciones del proceso y no hay garantía de entrega. Después de integrar #53 y autorizar [#54](https://github.com/SantiagoMB7766/Sanvic/issues/54), acordar la API versionada, la autorización de revisores y un almacenamiento que conserve identidad, decisión y auditoría atómicamente entre reintentos y reinicios, con retención y borrado verificables. La integración con eventos reales queda condicionada a [#52](https://github.com/SantiagoMB7766/Sanvic/issues/52).

`tests/test_alerts.py` comprueba validación, reintentos, concurrencia, saturación, fallos sin efectos parciales, auditoría y reproducibilidad. El flujo sintético funciona con la biblioteca estándar de Python; no cambia CLI, captura, detectores ni formatos JSONL vigentes.
