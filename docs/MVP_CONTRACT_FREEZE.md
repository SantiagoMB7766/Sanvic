# Perfil congelable del MVP sintético (#48)

Referencia de ensayo **`synthetic-mvp/v1`**: OpenAPI v1 canónico (JSON con claves ordenadas, sangría 2, sin `NaN` y con LF final), SHA-256 `411cf3873b3e4b9924352c99e275c7ace3a5c847619afe928938ec4da6818793`. `tests/test_backend.py -k synthetic_mvp_v1` fija la referencia y el perfil de permisos en ejecución. Se propone revisar explícitamente cualquier cambio a ese ejemplo antes de actualizar la referencia. Para el estado de aceptación y dependencias, véase [preparación técnica](INFRASTRUCTURE_READINESS.md).

Los fundadores aprobaron congelar versiones, entradas, salidas y permisos. Esta ficha propone el perímetro concreto de verificación. Usa los contratos existentes; no publica un esquema nuevo ni convierte las interfaces de Santiago en contratos aprobados.

| Frontera | Referencia y comportamiento | Responsable |
|---|---|---|
| Fuentes/visión | [Captura supervisada](CAPTURE_RESILIENCE_AUDIT.md), [JSONL de objetos](ANOTACIONES.md) y [propuesta v1](INTERFACES.md). Los hoy implementados se conservan; adaptar explícitamente relojes, huecos, cajas y omisiones antes de emitir un evento observable. | Captura: Miguel; visión y semántica: Santiago; adaptador: acuerdo conjunto. |
| Ingesta y persistencia | [Perfil de evento sintético](decisions/0019-synthetic-alerts.md) y [API v1](BACKEND.md): JSON con versión y tipo; ns exactos (enteros JSON en la solicitud de ingesta, cadenas decimales en la respuesta), IDs técnicos opacos, reintento idempotente y conflicto al reutilizar ID con otro contenido. SQLite identificada y versionada; admitir y revisar en transacciones diferenciadas. | Miguel. |
| HTTP y consola | OpenAPI generado y bindings versionados; errores acotados, sin excepción nativa; `401` para ausencia/credencial inválida, `403` para rol insuficiente, `409` para conflicto, `507` para capacidad. Los errores y el orden de paginación forman parte de la comprobación de contrato. | Miguel, con revisión de cambios compartidos. |
| Permisos | Ingesta exclusiva para productor; lector consulta; revisor consulta y decide con revisión esperada; auditor lee auditoría; rol de borrado separado. Identidad de auditoría derivada de la credencial, sin texto libre. | Miguel. |
| Retención y auditoría | Admisión como origen de edad, purga en arranque/barrido/autorización explícita, cascada de revisiones y auditoría ligada al evento. Copias con política independiente; restauración vuelve a aplicar el límite de retención. | Miguel; política y presupuesto a aprobar. |
| Compatibilidad | Comparar OpenAPI, DDL, permisos, retención y auditoría en ambas direcciones; cambios incompatibles requieren versión y transición acordadas. Contraste actual con `npm run contract -- --check`, pruebas de backend y [ensayo entre runtimes](BACKEND_COMPATIBILITY.md). | Miguel y Santiago para criterios de cambio. |

## Diagnóstico web: contrato propuesto

Mantener CLI local hasta aprobar un acceso técnico de solo lectura y versionado. Proponer un permiso separado `diagnostics:read`, para operadores técnicos asignados explícitamente; roles de consulta, revisión, auditoría de eventos e ingesta no lo heredan. Un futuro recurso devolvería `schema_version`, `kind`, estado por servicio, instante y resultado de la comprobación, versiones instaladas, estado SQLite, estado técnico y cantidad de copias, y códigos acotados de fallos. Valores sin observación: `null`; estados atrasados se marcan. Sin credenciales, cuerpos, identificadores, rutas, PIDs, nombres de copias, métricas personales ni escritura. Acordar identidad, frescura, disponibilidad cuando se caiga el backend, auditoría del acceso, retención de métricas y pruebas `401`/`403` y de no exposición antes de habilitar endpoints.

## Criterios medibles para siguientes ensayos

- Antes de ejecutar, fijar versiones, perfil de carga, presupuesto de CPU/RSS/disco, duración, ventanas de observación y método. Medir lecturas/escrituras esperadas y realizadas, desglose de estados HTTP y transporte, p50/p95/p99 con número de muestras, RSS inicio/pico/fin, CPU acumulada, crecimiento SQLite y espacio libre. Informar reinicios, ticks omitidos e interferencias.
- Para aprobar un ciclo sintético deben conservarse exactamente las escrituras confirmadas y sus revisiones, no reaparecer los registros vencidos, no quedar referencias huérfanas ni procesos propios, y liberarse puertos. Registrar fallo ante respuesta inesperada, exposición de secreto, destino sobrescrito o rollback que pierda datos.
- La eficacia semántica requiere definir con Santiago cobertura, falsos positivos, omisiones, caso de uso y latencia representativa **antes** de medir sobre corpus autorizado. Los umbrales y el piloto no quedan fijados por esta ficha.
