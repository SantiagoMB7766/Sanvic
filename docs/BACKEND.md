# Backend local de alertas sintéticas · API v1

## Ejecutar en macOS/Linux

Desde la raíz del repositorio, con Python 3.12:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
umask 077
mkdir -p data/backend-local
.venv/bin/python -m sanvic.backend provision --credentials data/backend-local/credentials.json \
  --identity simulator:ingest --identity demo-review:reviewer \
  --identity demo-audit:admin --identity demo-erase:eraser
.venv/bin/python -m sanvic.backend serve --db data/backend-local/synthetic.db \
  --credentials data/backend-local/credentials.json
```

`provision` imprime los tokens una sola vez (salida deliberada del comando, no log del servidor); el archivo nuevo contiene solo verificadores SHA-256 de tokens aleatorios de 256 bits, roles y vencimientos. No redirigir los tokens a un archivo compartido, al repositorio ni a logs. El comando no sobrescribe un fichero existente. Por defecto, los tokens caducan en 24 horas. Para revocar o rotar, provisionar un fichero nuevo sin la credencial antigua y reiniciar usando ese fichero. Las credenciales se cargan al inicio; la expiración se comprueba por petición. Mantener el directorio privado, usar permisos de usuario equivalentes en Windows y tratar los verificadores como configuración privada.

El arranque recomendado fija `127.0.0.1:8000`, un proceso, sin proxy ni log de acceso. `--port` cambia el puerto. Se exige `Host` local. El JSON OpenAPI se genera en `/api/v1/openapi.json`, sin Swagger UI ni recursos externos:

```bash
curl -sf http://127.0.0.1:8000/api/v1/health
curl -sf http://127.0.0.1:8000/api/v1/openapi.json > /dev/null
```

Los tokens bearer son reutilizables hasta vencer o revocarse. El sistema solo autentica identidades técnicas provisionadas, en un ámbito local compartido. No proporciona cuentas personales, aislamiento entre organizaciones ni sesiones del navegador. Antes de habilitar red remota se necesita diseñar TLS, aprovisionamiento y revocación operativos, protección del cliente y controles de acceso del despliegue. Usar exclusivamente eventos sintéticos.

El extra opcional `backend` añade FastAPI (MIT; HTTP/OpenAPI), Pydantic (MIT; validación y DTO) y Uvicorn sin extras (BSD-3-Clause; servidor loopback). SQLite viene con Python. El extra de pruebas usa el cliente ASGI de Starlette con HTTPX2 (BSD-3-Clause en Python 3.11+, HTTPX compatible para 3.10). El lock fija versiones y hashes; la CI audita también las dependencias transitivas.

## Operaciones y permisos

| Operación bajo `/api/v1` | Rol habilitado | Resultado |
|---|---|---|
| `GET /health`, `GET /openapi.json` | Local, sin token | Salud del almacén y esquema OpenAPI. |
| `POST /events` | `ingest` | `201` nuevo; `200` reintento equivalente; `409 id_conflict` con contenido distinto. |
| `GET /alerts`, `GET /alerts/{id}` | `reader`, `reviewer` | Página por secuencia de admisión, o alerta individual; `state=pending_review` filtra pendientes. |
| `POST /alerts/{id}/review` | `reviewer` | Confirmar/descartar con revisión esperada; `200` también para un reintento idéntico del mismo principal; `409 revision_conflict` para otra decisión de una alerta ya finalizada. |
| `GET /audit` | `admin` | Página de decisiones con actor autenticado, orden de commit y timestamp de pared. No expone tokens. |
| `POST /retention/purge` | `eraser` | Elimina los registros elegibles y devuelve el número de eventos y revisiones eliminados. |
| `DELETE /alerts/{id}` | `eraser` | Elimina la alerta, evento y revisión; repetir la petición devuelve contadores cero. |

`Authorization: Bearer …` para rutas protegidas. Ingesta y revisión aceptan `application/json` sin comprimir, con máximo 64 KiB antes de decodificar y 5 s para recibir el cuerpo en la aplicación. La API acepta un solo mensaje sintético #53 por POST de ingesta, con `start_ns` y `end_ns` enteros. Las **respuestas** codifican nanosegundos, secuencias y cursores como cadenas decimales para que JavaScript no pierda precisión. Intervalo de evento y reloj UTC de auditoría/admisión tienen bases distintas.

`limit` de 1 a 100 (25 por defecto), `cursor` devuelto como `next_cursor` o `null` al terminar. No se garantiza una instantánea entre páginas bajo escrituras o purgas concurrentes. Los errores de aplicación usan `{"schema_version":1,"kind":"error","code":"…","retryable":false}`. Códigos HTTP: `400` entrada inválida, `401` sin credencial válida, `403` sin permiso, `404` recurso ausente, `405` método no permitido, `408` plazo, `409` conflicto, `413` tamaño, `415` formato, `422` parámetros, `503` indisponibilidad y `507` capacidad. Los rechazos previos al adaptador (p. ej. límite de concurrencia de Uvicorn) los emite el servidor. No registrar cuerpos, cabeceras ni tokens.

### Ejemplo de ingesta, revisión y consulta

Con el servidor iniciado, este ejemplo genera una nueva sesión sintética y solicita los tres tokens sin eco ni argumentos de proceso. Los resultados impresos son metadatos sintéticos:

```bash
.venv/bin/python - <<'PY'
import json
from getpass import getpass
from urllib.request import Request, urlopen
from uuid import uuid4

from sanvic.synthetic_alerts import synthetic_events

def call(path, token, body=None):
    headers = {"Authorization": f"Bearer {token}"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    with urlopen(Request("http://127.0.0.1:8000/api/v1" + path, body, headers), timeout=10) as response:
        return json.load(response)

event = next(synthetic_events(1, session_id=f"synthetic-{uuid4().hex}", uncertain_every=1))
alert = call("/events", getpass("Token simulator: "), event)
decision = {"expected_revision": alert["revision"], "decision": "confirmed_observation",
            "reason_code": "visible_example"}
result = call(f"/alerts/{alert['alert_id']}/review", getpass("Token demo-review: "),
              json.dumps(decision).encode())
print(result["state"], result["revision"])  # confirmed_observation 1
audit = call("/audit?limit=1", getpass("Token demo-audit: "))
print(json.dumps(audit, indent=2))
PY
```

El adaptador sintético solo confirma un `200` o `201` si `alert_id` tiene
los 32 dígitos hexadecimales en minúsculas que exigen detalle y revisión.
Un identificador técnico genérico como `test-alert` no sirve para esas rutas.
Ante un éxito malformado informa `outcome_unknown`: consultar el estado
antes de reintentar con la misma identidad, pues la escritura pudo completarse.

Un `503` tampoco descarta una escritura: SQLite puede confirmar la alerta
y fallar al cerrar la conexión. El adaptador conserva la incertidumbre
durante los reintentos previstos en el [ADR 0033](decisions/0033-synthetic-adapter-contract-proposal.md).
Si no recibe confirmación válida para ese evento, devuelve `outcome_unknown`
incluso tras un rechazo posterior. Un `408` de esta API local ocurre al
leer el cuerpo antes de la ingesta y por sí solo no implica esa ambigüedad.
Un resultado incierto no autoriza reenvíos adicionales.

### Cotejar una alerta sintética antes de revisar

En un fixture, cada evento tiene una identidad diferente. Si dos acuses
devuelven el mismo ID de alerta, el adaptador marca **ambos** como
`delivery_failed / outcome_unknown`: no puede elegir qué asociación es
correcta. Conserva los demás resultados anteriores, informa de las
omisiones y detiene los siguientes POST. No revierte ninguna escritura.

Entre envíos independientes no hay registro compartido en el adaptador:
`sent` confirma la respuesta HTTP, no la identidad del detalle actual.
Un lector autorizado puede verificarla con el fixture original, el
resultado individual y los bytes del `GET /alerts/{id}` de esa misma
instancia. Consultar solo IDs de alerta válidos y exigir respuesta JSON
200 acotada a 64 KiB. No entregar la credencial de lectura al adaptador.

```python
from sanvic.synthetic_adapter import pending_review_id

# Tras recuperar el detalle por separado, con permiso de lectura.
alert_id = pending_review_id(fixture_bytes, result, detail_bytes)
if alert_id is None:
    raise ValueError("No hay una alerta pendiente vinculada a este evento")
```

La función pura coteja la secuencia, el ID de alerta, la identidad y los
campos del evento, incluidos intervalo e incertidumbre. Exige estado
pendiente y revisión cero. Un fixture inválido provoca `FixtureError`.
Ante discrepancia, error de lectura, purga o ausencia, detener la revisión.
Un resultado positivo solo describe la instantánea consultada. La decisión
sigue siendo humana, con `reviewer` y revisión esperada; volver a consultar
si el estado cambia. [Contrato D1–D6](decisions/0033-synthetic-adapter-contract-proposal.md).

Una decisión válida devuelve `state: "confirmed_observation"`, `revision: 1` y `review: {"reason_code":"visible_example","reviewed_at_ns":"…"}`. Una entrada de auditoría añade `actor: "demo-review"`, `previous_state: "pending_review"` y secuencia. Un descarte usa `dismissed` con `insufficient_evidence` o `test_discard`. Confirmar significa confirmar la observación sintética revisada.

## Inventario, límites y borrado verificable

- **`events`**: secuencia de admisión, `event_id` único, `alert_id` único, campos normalizados del evento validado, timestamp de sistema. Una fila representa evento y alerta. El ID de alerta se conserva en reintentos y reinicios durante la retención.
- **`reviews`**: secuencia de decisión, referencia única a la fila del evento, actor técnico, motivo, estado final y timestamp. La ausencia de fila significa pendiente/revisión `0`; la presencia significa finalizada/revisión `1`. `ON DELETE CASCADE` elimina el registro asociado. El actor procede de la credencial, no del cuerpo HTTP.
- **Versionado SQLite**: `application_id` propio y `user_version=1`. Migraciones aplicadas transaccionalmente; una base ajena o de versión desconocida se rechaza. SQLite usa journal de rollback por defecto. El backend no guarda imágenes, grabaciones, texto libre ni tokens en la base.

`--max-events` (10.000 por defecto) incluye pendientes y revisadas; `--max-db-mib` (32) limita páginas del archivo principal, no los archivos temporales, journal, copias ni el RSS. Al alcanzar un límite se rechazan altas nuevas de forma explícita; reintentos equivalentes en la capacidad de eventos siguen siendo posibles. Si el archivo llega al límite físico de páginas, una revisión que necesite páginas adicionales puede fallar sin efectos parciales.

La retención corre desde el momento de admisión, para pendientes y finalizadas (`--retention-seconds`, 7 días por defecto). La purga se ejecuta al arrancar, periódicamente (`--sweep-seconds`, 60 por defecto) o mediante el rol `eraser`. La edad determina elegibilidad; la eliminación efectiva ocurre en un barrido exitoso. La transacción comprueba ausencia de filas objetivo y que no queden referencias huérfanas. Su comprobante devuelve contadores y tiempo de verificación, sin IDs. No se conserva una lápida: tras purgar, el mismo `event_id` genera una nueva alerta, con ID distinto; una revisión retrasada para la alerta anterior devuelve `404`. Ajustar la retención a la ventana de reintentos que se quiera conservar.

Borrado lógico no equivale a borrado físico irreversible. SQLite solicita `secure_delete` en escrituras, pero journals, WAL si se habilita externamente, snapshots, medios y copias pueden conservar bytes o datos anteriores. Mantener el presupuesto y la caducidad de copias por separado; una restauración puede reintroducir registros. El comprobante no certifica el estado de otros archivos o medios.

Para contrastar dos versiones sin tocar una instalación, usa el [ensayo desechable de compatibilidad](BACKEND_COMPATIBILITY.md).

Para [#55](https://github.com/SantiagoMB7766/Sanvic/issues/55) se requiere integrar este backend, autorizar la fase y acordar cómo el cliente manejará credenciales, errores, cursores y refresco de alertas. Implementación de la interfaz y conexión a eventos reales quedan fuera del prototipo.
