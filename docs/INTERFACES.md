# Contratos de comunicación — propuesta v1

**Estado: las siete decisiones generales se aprobaron el 8 de diciembre de 2026 en [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7524233721); sus parámetros operativos y el productor real siguen pendientes.** El [ADR 0034](decisions/0034-real-producer-temporal-contract.md) registra origen, unidades, conversión, empates, reset, cobertura, formato, identidad y permisos, y su implementación en `sanvic/temporal.py`. Se aprobaron por separado el [perfil v1 de alertas sintéticas (#53)](decisions/0019-synthetic-alerts.md) y el [contrato HTTP local y persistente (#54)](BACKEND.md) para probar exclusivamente ese perfil. Los ejemplos de abajo ilustran la propuesta general. Actualmente la fuente entrega `(timestamp_s, ndarray BGR)`, los detectores devuelven cajas en píxeles y la exportación usa [JSONL de objetos](ANOTACIONES.md). Una futura adaptación convertirá explícitamente esos formatos, sin cambiar sus consumidores en silencio.

El [reparto aprobado](TEAM.md) no altera el estado de los contratos pendientes.
El [ADR 0033](decisions/0033-synthetic-adapter-contract-proposal.md) aprueba
D1–D6 exclusivamente para el adaptador de fixtures sintéticos. La activación
del productor real y sus parámetros operativos se deciden por separado.

El [perfil congelable del MVP sintético](MVP_CONTRACT_FREEZE.md) registra las referencias ya verificables y los permisos propuestos para diagnóstico web.

## Reglas comunes

- Todo mensaje serializable lleva `schema_version` entero y un `kind` conocido. En v1, validar campos requeridos, tipos, rangos, enumeraciones, duplicados y referencias antes de procesar. Rechazar desconocidos salvo `extensions` opcional con claves de espacio de nombres; ninguna extensión altera la validez base. Cambios incompatibles requieren nueva versión y ejemplo de migración. Adiciones compatibles van en `extensions` hasta acordar su incorporación al esquema principal.
- Metadatos JSON UTF-8 sin `NaN`/inf, imágenes, rutas ni URLs; propuesta de límite inicial **64 KiB** por mensaje y **300 cajas** por inferencia, con límites operativos revisables. IDs técnicos opacos de hasta 64 caracteres ASCII `[A-Za-z0-9._-]`, sin espacios, con inicial alfanumérica. Identificar fuentes y sesiones, nunca personas.
- Los IDs de evento y alerta son estables en reintentos. Un consumidor rechaza la reutilización del mismo ID con contenido incompatible; valida transiciones y conserva la revisión humana. Solo se correlaciona dentro de la sesión y fuente declaradas, salvo un contrato posterior explícito.
- El productor mantiene el orden de observación por sesión; el consumidor trata huecos y reinicios como tales. Acotar colas localmente y contabilizar descartes. Los mensajes de transporte no crean garantía de entrega ni de tiempo de respuesta.

## Tipos y condiciones de validación

| Mensaje | Campos y condiciones de v1 |
|---|---|
| `frame_metadata` | Identidad por `session_id`, `source_id`, `frame_index` entero no negativo e índice creciente dentro de la sesión. `width`, `height` positivos y `pixel_format=BGR8`; `nominal_fps` positivo finito o `null`, solo descriptivo. El frame en memoria es `uint8 [alto, ancho, 3]`, de solo lectura por contrato y de uso síncrono; un consumidor que retenga datos debe hacer su copia dentro de un límite acordado. JSON transporta únicamente metadatos. |
| Timestamps | `timestamp_ns` es entero no negativo relativo a la sesión y no decreciente. `time_basis` vale `video_position`, `capture_monotonic` o `synthetic`; `time_quality` vale `reported`, `estimated` o `generated`. El fallback estimado de archivo conserva la base `video_position`; documentar el error. El índice resuelve empates. Abrir nueva sesión ante un reset no recuperable, sin interpolar evidencia. No comparar relojes de sesiones/dispositivos ni convertir tiempo de vídeo en tiempo de pared. Duraciones operativas se miden localmente con reloj monotónico. |
| `inference` | `frame_ref` apunta a un frame de la misma sesión, `pipeline_id` identifica la configuración de inferencia, `vocabulary` fija nombres y versión de categorías sin asumir COCO. `status` es `ok`, `skipped` o `error`. Solo `ok` trae `detections` (puede ser `[]`); omisión o fallo usan `null` y un `reason_code` fijo. `duration_ns` mide cómputo y se informa cuando existe. |
| Detección | `class_id` es un código de un vocabulario versionado y aprobado; `box_xyxy` normalizada, finita, `0 ≤ x1 < x2 ≤ 1` y `0 ≤ y1 < y2 ≤ 1`, esquina superior izquierda como origen. `confidence.kind` es `uncalibrated_score`, `calibrated_probability` o `unknown`. `value` está en `[0,1]`, o `null` para `unknown`; una probabilidad requiere `calibration_id` trazable al método y la partición de evaluación. |
| `observable_event` | `event_id`, `session_id`, `source_id`, `taxonomy`, `event_type`, intervalo `[start_ns,end_ns)` estrictamente positivo en la base de la sesión y `evidence_frame_indexes` ordenados, únicos y acotados, sin imágenes. `confidence` indica calidad y `uncertainty` lista códigos controlados (`occlusion`, `capture_gap`, `domain_shift`, `insufficient_evidence`, `none_known` sin combinarlo con otros). Una observación insuficiente, con posible abstención aguas arriba, no debe convertirse por defecto en alerta. |
| `alert` | `alert_id`, `event_id`, `state=pending_review/confirmed_observation/dismissed`, `revision` desde cero y `review` nulo mientras está pendiente. Solo un revisor autorizado decide; guardar identificador técnico de auditoría local, `reason_code` controlado y revisión realizada. Exigir número de revisión anterior en actualizaciones concurrentes. Confirmar una observación no atribuye intención o culpabilidad ni dispara sanciones. |
| `error` | `stage=capture/preprocess/inference/events/alerts/persistence`, `code` de catálogo, `retryable` explícito, `source_id` y `session_id` cuando se conozcan (`null` si no). Códigos sintéticos iniciales: `read_timeout`, `decode_failed`, `invalid_message`, `inference_failed`, `queue_full`, `storage_unavailable`. Sin mensajes nativos crudos, credenciales ni datos de entrada. |
| `camera_state` | `source_id`, `session_id` o `null`, `state=starting/online/degraded/reconnecting/offline/stopped`, `sequence` creciente por fuente durante un proceso, motivo de catálogo o `null`. Reconexión con cambio de sesión invalida comparaciones temporales con la anterior. |
| `metrics` | Ventana de reloj monotónico **de un proceso** en nanosegundos, `run_id`, `source_id` o `null` para métrica del proceso, contadores no negativos y `scope` explícito. Distinguir descarte en captura, admisión, procesamiento e inferencia. RSS pico es de proceso, payload JPEG es del flujo y latencia de alertas solo se registra si existe el tramo medido. Para percentiles informar el número de muestras y usar `null` si no hay. No sumar p95 ni usar una latencia condicionada a aciertos sin declarar omisiones. |

El contrato temporal aprobado se implementa en `sanvic/temporal.py`: nanosegundos enteros `0..2**63-1` relativos al origen de sesión, bases `capture_monotonic`/`video_position`/`synthetic`, calidades `reported`/`estimated`/`generated`, resolución efectiva declarada, conversión exacta con empate al par, orden estable por `(timestamp_ns, frame_index)`, reset que invalida la sesión anterior y cobertura con huecos explícitos. El reloj de pared del backend no se compara con los relojes de sesión. `max_gap_ns` y la semántica del evento de producto requieren acuerdo operativo; el módulo no fija valores por defecto.

El catálogo de tipos de eventos y códigos de error de producto se aprobará junto al primer caso de uso. No se admiten identificadores biométricos, características sensibles, historiales personales entre cámaras ni reglas de sanción. Referencias a evidencias, si se autorizan, requieren controles de acceso, retención y auditoría; no forman parte del mensaje básico.

## Ejemplos JSON sintéticos

```json
[
  {"schema_version":1,"kind":"frame_metadata","session_id":"synthetic-01","source_id":"local-demo","frame_index":5,"timestamp_ns":200000000,"time_basis":"synthetic","time_quality":"generated","width":640,"height":480,"pixel_format":"BGR8","nominal_fps":25},
  {"schema_version":1,"kind":"inference","frame_ref":{"session_id":"synthetic-01","source_id":"local-demo","frame_index":5},"pipeline_id":"simulation-v1","vocabulary":"toy-v1","status":"ok","detections":[{"class_id":"box","box_xyxy":[0.1,0.2,0.3,0.4],"confidence":{"kind":"uncalibrated_score","value":0.81}}],"duration_ns":900000},
  {"schema_version":1,"kind":"frame_metadata","session_id":"synthetic-01","source_id":"local-demo","frame_index":6,"timestamp_ns":240000000,"time_basis":"synthetic","time_quality":"generated","width":640,"height":480,"pixel_format":"BGR8","nominal_fps":25},
  {"schema_version":1,"kind":"inference","frame_ref":{"session_id":"synthetic-01","source_id":"local-demo","frame_index":6},"pipeline_id":"simulation-v1","vocabulary":"toy-v1","status":"skipped","detections":null,"duration_ns":null,"reason_code":"cadence_limit"},
  {"schema_version":1,"kind":"observable_event","event_id":"ev-demo-1","session_id":"synthetic-01","source_id":"local-demo","taxonomy":"toy-events-v1","event_type":"box_enters_marked_zone","start_ns":160000000,"end_ns":240000000,"evidence_frame_indexes":[5],"confidence":{"kind":"unknown","value":null},"uncertainty":["none_known"]},
  {"schema_version":1,"kind":"alert","alert_id":"alert-demo-1","event_id":"ev-demo-1","state":"pending_review","revision":0,"review":null},
  {"schema_version":1,"kind":"alert","alert_id":"alert-demo-1","event_id":"ev-demo-1","state":"confirmed_observation","revision":1,"review":{"audit_ref":"review-demo-1","reason_code":"visible_example"}},
  {"schema_version":1,"kind":"error","source_id":"local-demo","session_id":"synthetic-01","stage":"capture","code":"read_timeout","retryable":true},
  {"schema_version":1,"kind":"camera_state","source_id":"local-demo","session_id":"synthetic-01","sequence":4,"state":"reconnecting","reason_code":"read_timeout"},
  {"schema_version":1,"kind":"metrics","run_id":"run-demo-1","source_id":"local-demo","scope":"flow","window_start_ns":0,"window_end_ns":1000000000,"frames_received":25,"frames_dropped_capture":0,"frames_dropped_processing":0,"inferences_skipped":24,"frames_inferred":1,"peak_jpeg_payload_bytes":4096,"alert_delivery_p95_ns":null,"alert_delivery_samples":0}
]
```

### Interfaces Python orientativas

```python
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

# Los alias documentan el límite; al implementar, usar tipos validados por kind.
FrameMetadata = Mapping[str, object]
Inference = Mapping[str, object]
ObservableEvent = Mapping[str, object]
Alert = Mapping[str, object]
CameraState = Mapping[str, object]

@dataclass(frozen=True)
class Frame:
    metadata: FrameMetadata
    pixels: NDArray[np.uint8]  # Préstamo síncrono; el consumidor no modifica.

class FrameSource(Protocol):
    def frames(self) -> Iterator[Frame]: ...
    def state(self) -> CameraState: ...
    def close(self) -> None: ...

class InferenceEngine(Protocol):
    def infer(self, frame: Frame) -> Inference: ...

class EventProcessor(Protocol):
    # Los metadatos coinciden con frame_ref y dan la base temporal al procesador.
    def observe(
        self, metadata: FrameMetadata, observation: Inference
    ) -> tuple[ObservableEvent, ...]: ...
    def on_source_state(self, state: CameraState) -> None: ...

class ReviewQueue(Protocol):
    def submit(self, event: ObservableEvent) -> Alert: ...
    def review(
        self, alert_id: str, expected_revision: int, decision: str, audit_ref: str
    ) -> Alert: ...
```

El contrato de prueba cubre versión desconocida, cajas inválidas, omitido frente a vacío, relojes reiniciados, huecos, repetición incompatible de IDs, actualización concurrente, abstención y cola llena. Miguel puede alimentar `submit` con eventos sintéticos válidos; Santiago puede emitir eventos contra el mismo contrato sin levantar API, persistencia ni frontend. Las pruebas compartidas verifican serialización y semántica, además de sintaxis.
