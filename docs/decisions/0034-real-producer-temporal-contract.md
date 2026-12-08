# 0034 · Contrato temporal del productor real

**Estado: APROBADO por Miguel y Santiago el 8 de diciembre de 2026.** Miguel
comunicó expresamente que ambos fundadores adoptan las siete recomendaciones
de la [matriz de #48](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7524233721)
para el contrato de integración pendiente. El acuerdo se suma a D1–D6 del
[laboratorio sintético](0033-synthetic-adapter-contract-proposal.md) y no las
sustituye. No autoriza productor real, cámaras, datos personales, piloto ni
distribución.

**Implementado en esta línea:** las decisiones 1–4 en `sanvic/temporal.py` y
sus vectores; las decisiones 5–7 se apoyan en el adaptador
`sanvic/synthetic_adapter.py`, la API v1 y la matriz de roles ya existentes.
**Pendiente de validación independiente:** reproducción de Santiago de las
puertas A/B sobre el SHA exacto. **Pendiente de decisión operativa:** umbrales
concretos (`max_gap_ns` de cada productor), taxonomía/evento de producto,
retención, diagnóstico web, activación real y piloto.

## Decisiones aprobadas y estado

| # | Decisión aprobada | Estado técnico | Evidencia |
|---|---|---|---|
| 1 | Origen, calidad y unidad | **IMPLEMENTADO** en `temporal.py`; sin conectar fuentes reales | `SessionClock`, bases `capture_monotonic`/`video_position`/`synthetic`, calidades `reported`/`estimated`/`generated`, `resolution_ns` declarada y reloj de pared separado |
| 2 | Conversiones y redondeos | **IMPLEMENTADO** | `ns_from_seconds`, `ns_from_fraction`, empate al par sobre el valor almacenado y cadenas decimales canónicas |
| 3 | Empates, reinicios y cancelaciones | **IMPLEMENTADO** | `stable_order`, `SessionTimeline`, rechazo de retroceso, reset invalidante y motivo de cierre |
| 4 | Cobertura, huecos y abstención | **IMPLEMENTADO** | intervalos `[inicio, fin)`, huecos abiertos censurados, empates sin cobertura ficticia y solo `event` emite |
| 5 | Formatos de comunicación | **IMPLEMENTADO** en el perfil sintético existente; contrato general del motor sigue pendiente | `synthetic-adapter-fixture/v1`, OpenAPI v1, `decode_event`, consola sintética |
| 6 | Compatibilidad, identidad y reintentos | **IMPLEMENTADO** en el adaptador/API existentes | UUID5 de ámbito y secuencia, `201→200`, `409 id_conflict`, reintentos acotados y `outcome_unknown` |
| 7 | Permisos, retención y diagnóstico | **IMPLEMENTADO** en el backend existente; política operativa pendiente | rol `ingest`, roles separados, auditoría atribuida y diagnóstico por CLI |

Una recomendación de IA no equivale a aprobación humana; la aprobación consta
en #48 y este ADR solo la registra. La revisión de código de Santiago es
independiente de la aprobación del contrato.

## 1. Origen, calidad y unidad

- Los tiempos de sesión son enteros en `[0, 2**63 - 1]` nanosegundos. El
  origen de cada sesión es `0`.
- Captura en vivo: base `capture_monotonic` y referencia `monotonic_ns`.
  `SessionClock.relative_from_monotonic(origin_ns, now_ns)` resta el origen
  de la sesión; no se compara con el reloj de pared ni con otra sesión.
- Archivo de vídeo: base `video_position`. La posición reportada por el
  backend se normaliza contra la primera posición conocida. Si falta, se
  conserva la base y se declara `estimated`; no se deduce precisión del FPS
  nominal.
- `resolution_ns` declara la resolución efectiva del productor. No es una
  promesa de precisión física: un entero en nanosegundos puede representar
  una muestra de 40 ms.
- El reloj de pared del backend (`backend_wall_clock_ns`) sirve para
  admisión, revisión y auditoría. Es independiente del tiempo de captura y
  no mide latencia del motor.
- Se rechazan bases, calidades, resoluciones o identificadores inválidos. No
  se mezclan sesiones ni se comparan relojes de dispositivos distintos.

## 2. Conversión y redondeo

La conversión parte del valor ya almacenado, una sola vez:

```python
numerator, denominator = stored_seconds.as_integer_ratio()
ns = round_half_to_even(numerator * 1_000_000_000, denominator)
```

No se multiplica por `1e9` en coma flotante ni se redondea dos veces. Los
enteros de segundos se convierten con aritmética entera. Se rechazan
booleanos, decimales, cadenas, negativos, `NaN`, infinito y overflow.

Vectores compartidos, verificados contra la representación binaria exacta:

| Entrada | Resultado |
|---|---|
| `0.0` | `0` |
| `5e-10` | `1` |
| `1.5e-9` | `1` |
| `1/1024` | `976562` |
| `3/1024` | `2929688` |
| `9007199.254740993` | `9007199254740993` |

La frontera JavaScript usa cadenas decimales canónicas (`0` o sin ceros a la
izquierda, hasta `2**63 - 1`) y rechaza `+1`, `01`, `1.0`, espacios, signos y
dígitos no ASCII. La API ya devuelve nanosegundos, cursores y secuencias como
cadenas.

## 3. Empates, retrocesos, reset y cancelación

- El orden estable dentro de una sesión es `(timestamp_ns, frame_index)`.
- Un empate temporal con índices crecientes conserva ambos registros y su
  estado. No se añade `+1 ns` y no se suma cobertura ficticia.
- Un retroceso de tiempo exige una sesión nueva (`session_reset_required`).
  El estado anterior se invalida y no se reutiliza entre sesiones.
- `SessionTimeline.reset` devuelve una línea temporal nueva y deja la anterior
  cerrada; no permite seguir observando la sesión vieja.
- El cierre por fuente, cancelación o interrupción registra el motivo y un
  hueco final censurado. No se inventa un final conocido.
- `event_interval(inicio, fin)` devuelve `None` si el intervalo está
  colapsado. Un intervalo colapsado no genera evento.

## 4. Cobertura, huecos y abstención

- La cobertura conocida se representa con intervalos semiabiertos positivos
  `[inicio, fin)`. Los empates no alargan el intervalo.
- Si la separación entre observaciones supera `max_gap_ns`, se cierra el
  tramo anterior en la última observación conocida y se declara un hueco
  explícito. La igualdad exacta con el umbral no es hueco; un nanosegundo más
  sí.
- Un hueco abierto o un cierre de fuente queda censurado (`end_ns=None`).
  No se rellena hasta la siguiente observación ni se interpreta como negativo.
- `CoverageReport.covered_ns` suma solo intervalos positivos. Las omisiones,
  errores y abstenciones no añaden cobertura ni alertas.
- Solo el estado explícito `event` emite. `observation`, `skipped`, `gap`,
  `error` y `abstain` conservan su categoría y no se convierten en alertas ni
  en negativos.

`max_gap_ns` es un parámetro obligatorio de cada línea temporal. Los
fundadores no han fijado un valor operativo por defecto; el módulo no lo
inventa.

## 5. Formato de comunicación

Se mantiene el perfil ya aprobado:

- Entrada del adaptador: `synthetic-adapter-fixture/v1`, JSON UTF-8 de hasta
  64 KiB, 1–256 registros y `time_basis: "synthetic"`.
- Evento: `observable_event` del perfil `synthetic-mvp/v1`; solo `event`
  genera un cuerpo HTTP.
- API: OpenAPI v1 sin cambios de huella; respuestas con nanosegundos como
  cadenas, cursores y secuencias.
- Fotograma/inferencia: la propuesta general de `docs/INTERFACES.md` sigue
  siendo el contrato de referencia; BGR es un préstamo síncrono de solo
  lectura y `frame_ref` identifica sesión, fuente e índice. No se traducen
  cajas, scores o listas vacías a alertas.
- Errores: catálogo acotado existente (`invalid_message`, `id_conflict`,
  `revision_conflict`, `queue_full`, `storage_unavailable`, etc.), sin
  cuerpos, rutas ni secretos.
- Trazabilidad y revisión humana: `alert_id`, `event_id`, actor autenticado,
  revisión esperada, decisión y motivo controlado. Confirmar una observación
  no atribuye intención ni culpabilidad.

No se añade endpoint, esquema ni migración en esta decisión.

## 6. Compatibilidad, identidad y reintentos

Se conservan las garantías D3/D6 del adaptador y del backend:

- Identidad separada de fuente, sesión y evento. El `event_id` sintético se
  deriva por UUID5 de fuente/sesión/escenario/secuencia.
- Reintento con el mismo cuerpo e identidad: hasta tres intentos para `408`,
  `503` o fallo de transporte; `200` devuelve la misma alerta; `409` por
  reutilización con contenido distinto.
- Si un intento pudo confirmar y no hay confirmación válida, se conserva
  `outcome_unknown`; un rechazo posterior no demuestra que no hubo commit.
- La deduplicación dura mientras exista la fila; no hay replay durable ni
  garantía tras purga.
- Una versión desconocida se rechaza antes de la primera escritura. No se
  introducen migraciones incompatibles ni se cambia el significado de IDs ya
  emitidos.

## 7. Permisos, retención y diagnóstico

- El adaptador usa solo el rol `ingest` por loopback.
- `reader` consulta, `reviewer` consulta y decide, `admin` lee auditoría,
  `eraser` borra. La auditoría se atribuye al principal autenticado.
- El diagnóstico sigue por CLI. No se crea un endpoint web de diagnóstico sin
  contrato de permisos, minimización, frescura y auditoría.
- Se conserva la retención vigente del backend. Los plazos operativos, la
  retención de copias y la restauración requieren decisión de los fundadores;
  este ADR no fija TTL nuevos.

## Vectores y pruebas locales

`tests/test_temporal.py` cubre 60 casos: los seis vectores de conversión,
cero, límites `2**53`/`2**63-1`, overflow, negativos, `NaN`/infinito,
representaciones no canónicas, calidad/origen, reloj de pared, empates,
retrocesos, reset, cancelación, huecos abiertos y cerrados, umbral exacto,
intervalos colapsados, separación de sesiones y rechazo de solapes. Además
comprueba que intervalos y huecos cerrados particionan la cobertura sin
intersecciones ni omisiones silenciosas, que solo hay una cola censurada
coherente con `last_ns` y el motivo de cierre, que un informe vacío no puede
tener cobertura y que la cobertura de inferencia se declara aparte y debe
caer dentro de la captura.

La batería de aceptación A/B y el recorrido HTTP/SQLite/consola se mantienen
en el [ADR 0033](0033-synthetic-adapter-contract-proposal.md). La ejecución
independiente de Santiago sigue pendiente; las pruebas de Miguel no la
sustituyen.

### Revisión cruzada incorporada (2026-12-08)

Santiago revisó `b721f69` y dejó tres contraejemplos de `CoverageReport` en
[#141](https://github.com/SantiagoMB7766/Sanvic/pull/141#issuecomment-7525306583).
Se corrigieron y se añadieron pruebas de regresión:

- Intersección entre intervalo y hueco: ahora intervalos y huecos cerrados
  deben particionar `[first_ns, last_ns]` sin solapes ni omisiones silenciosas.
- Varias colas censuradas: se exige una sola, al final, con
  `start_ns == last_ns` y el mismo motivo que el cierre.
- Informe con `observations == 0` pero cobertura: se rechaza; un informe vacío
  no declara intervalos, huecos ni cobertura de inferencia.

También se separó la cobertura de captura de la de inferencia.
`SessionTimeline.observe` acepta `status` como metadato y solo registra
cobertura de captura. La cobertura de inferencia se declara explícitamente con
`SessionTimeline.observe_inference(start_ns, end_ns)` y debe caer dentro de la
captura conocida. Así, usar `observe` para `skipped`, `error` o `abstain` no
implica que se haya inferido nada. El presupuesto/streaming de listas en
sesiones largas sigue siendo un límite declarado, no resuelto por este ADR.
La inclusión de cobertura de inferencia se recorre con índice monotónico
O(n+m) desde [#148](https://github.com/SantiagoMB7766/Sanvic/pull/148), sin
cambiar el contrato ni el almacenamiento O(n+m).

### Resultados locales verificables

Ejecutados en macOS ARM64 con el entorno `[test,quality]` del proyecto:

| Comprobación | SHA / base | Resultado |
|---|---|---|
| Pytest completo | `b721f69` | 1.513 aprobadas, 4 omitidas |
| Pytest completo tras integrar `main` `37878aa` (#147) y #148 | `0a03055` | 1.602 aprobadas, 4 omitidas |
| Pytest dirigido temporal + contrato | `0a03055` | 78 aprobadas |
| Ruff `sanvic tests` | `0a03055` | sin diagnósticos |
| CLI `python -m sanvic.cli --seconds 12` | `0a03055` | salida válida, sin error |
| Mypy 1.19.0 sobre `sanvic` | `main` `37878aa` frente a `0a03055` | 97 frente a 97 errores; `sanvic/temporal.py` limpio |
| CI Linux/macOS/CodeQL de #141 | `0a03055` | se comprueba en el head final |

La cifra de Mypy es preexistente y no crece con este cambio; el proyecto no
fija Mypy como puerta obligatoria en CI. El frontend no se ejecutó en este
entorno por ausencia de Node; su CI se consulta por separado.

**Reproducción independiente (Santiago, Linux x86_64/CPython 3.13.5):**
216/216 pruebas focales sobre archivos completos y hashes exactos
(`test_temporal.py` 60 + 13 nuevas, `test_temporal_contract.py` 5,
`test_synthetic_adapter.py` 66 y `test_alerts.py` 72) en 0,85 s, sin stubs.
Cubre los vectores temporales y las correcciones de cobertura. **No cubre**
`tests/test_backend.py`, OpenAPI/puerta B con SQLite, navegador ni lock
completo; esas partes siguen pendientes.

### Revisión de la integración de #145

`main` `f102183` (#145) se revisó antes de fusionarlo en esta rama: media
ponderada estable de presencia, atajo de revisión vacía, precondiciones de
referencias/`score_floor` y mapa `sha256` del empaquetador. No toca
`sanvic/temporal.py` ni los blobs del adaptador/vector, y la suite completa y
Mypy 97→97 lo confirman. Esta revisión no sustituye la revisión de Santiago
sobre su propia PR.

## Parámetros operativos que siguen sin decidir

- `max_gap_ns` por fuente y por caso de uso.
- `resolution_ns` declarada por cámara/archivo concreto.
- Taxonomía y evento observable del primer caso de uso.
- Umbrales de calidad, cobertura, falsos avisos, omisiones y latencia de #50–#52.
- TTL de eventos, auditoría y copias; restauración y borrado operativo.
- Acceso web a diagnóstico, roles y minimización.
- Activación de un productor real, cámaras, datos personales y piloto #56.
