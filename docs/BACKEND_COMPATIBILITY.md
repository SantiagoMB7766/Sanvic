# Ensayo de compatibilidad de backend local (#103)

El ensayo ejecuta dos runtimes aprobados, en procesos separados, sobre la misma base sintética temporal. No acepta una ruta de SQLite ni abre, instala o actualiza una instancia existente. Nunca copia una base previa por encima de otra con escrituras nuevas. La base, las credenciales de prueba y sus copias de rechazo se eliminan al terminar.

## Reproducir

En cada checkout limpio, registra `git rev-parse HEAD` y prepara **su propio** entorno Python 3.12 con el lock de ese checkout. Un candidato local ya preparado en staging puede usarse si se registraron el commit y el SHA-256 aprobado del artefacto.

```bash
# En cada checkout y con un directorio de venv nuevo:
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
.venv/bin/python -m pip check

# Desde el checkout que contiene el ensayo:
python3.12 tools/backend_compatibility.py \
  --previous-python "$BASE/.venv/bin/python" \
  --candidate-python "$CANDIDATE/.venv/bin/python"
```

`BASE` y `CANDIDATE` son rutas absolutas. Para instalaciones offline, usa un wheelhouse previamente aprobado, `--no-index --find-links "$WHEELS"` y los mismos hashes. No pases ejecutables desconocidos; el ensayo importa y ejecuta el backend seleccionado. Registrar en la issue ambos SHAs, versiones, sistema operativo, intérpretes/locks y el JSON. La versión de paquete puede coincidir aun cuando cambie el commit.

| Fase | Criterio |
|---|---|
| Anterior → candidata | La anterior admite, revisa y deja auditoría; la candidata lee los mismos registros y escribe un segundo evento con su revisión. Se verifican autenticación, permisos e idempotencia. |
| Candidata → anterior | La anterior reabre la misma base, devuelve por API ambos eventos/revisiones y conserva su auditoría completa. No se repone un snapshot. |
| Retención | La candidata purga exactamente un evento y su auditoría al cruzar el umbral; la anterior conserva el superviviente y no resucita lo purgado. |
| Contrato y esquema | Se exige mismo OpenAPI canónico, identificador SQLite, `user_version` y huella de DDL. Integridad y claves foráneas se verifican en cada fase. Una migración que difiera de este perfil se rechaza, aunque arranque. |
| Rechazo explícito | Ambas versiones deben rechazar por incompatibilidad una copia con versión futura y una copia con identificador ajeno; se verifica que no cambian sus bytes. |

El proceso devuelve un código distinto de cero ante una fase fallida. Un éxito significa compatibilidad para el perfil sintético secuencial ensayado: no cubre clientes concurrentes durante el cambio, todos los tipos de datos, corrupción, fallos de energía ni migraciones reales. El ensayo usa ASGI en proceso (sin sockets); la consola y el proxy tienen pruebas separadas.

Comprobado en macOS ARM64, Python 3.12.15: `18f1cc2` frente a `8a9fab0`, dos entornos preparados por separado desde sus snapshots con dependencias fijadas. Ambas llevan `0.1.0a1`; conservaron las dos escrituras y auditorías antes de retención y una después. Mismo OpenAPI y esquema 1, integridad correcta y rechazo de las dos copias incompatibles.

## Pendiente de acuerdo

El rumbo general quedó aprobado en el [acuerdo conjunto del 8 de diciembre](decisions/0032-founders-local-infrastructure.md). El [laboratorio de transición](BACKEND_TRANSITION_LAB.md) implementa un ensayo acotado de esa fase, independiente de cualquier instalación persistente.

Para activar backend en una instalación debe acordarse con Santiago: pares de versiones admisibles; cambios permitidos en OpenAPI, retención y auditoría; bloqueo de nuevas escrituras y drenaje de transacciones; verificación de migraciones con fallos entre fases; y política cuando la versión anterior no entiende escrituras nuevas. Hasta entonces, rechazar la activación de candidatos sobre instalaciones existentes. Si se permite un esquema nuevo, acordar cómo conservar escrituras posteriores (por ejemplo, compatibilidad de doble lectura/escritura durante una transición o actualización correctiva hacia delante). Restaurar un snapshot anterior no es rollback seguro. Un arranque correcto no autoriza activación.
