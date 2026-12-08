# Barrera durable de escrituras — laboratorio sintético (#103)

Perfil opt-in desechable, compatible con el supervisor: el flag `synthetic_maintenance` se vuelve a pasar al reiniciar el backend. La salud HTTP sigue accesible durante mantenimiento; las mutaciones, incluido el barrido periódico de retención, reciben el error de almacenamiento transitorio existente o se posponen. No cambia OpenAPI. El perfil exige SQLite Sanvic v1 ya inicializada; el backend en este modo no realiza migraciones ni purga automática de arranque. La purga periódica se reanuda con las escrituras.

Sobre **una instalación desechable detenida** que ya haya completado `install`, edita `config.json` para habilitar `synthetic_maintenance: true`. No retires el flag ni el directorio de mantenimiento mientras se use el perfil.

```bash
ops() { python3.12 -m sanvic.local_ops --state-dir "$state" "$@"; }
ops maintenance init                  # inicializa en pausa
ops maintenance drain
ops maintenance verify
ops maintenance resume
ops start
ops maintenance pause                 # nuevas transacciones de escritura ya no se admiten
ops maintenance drain                 # repetir si hay una transacción admitida todavía activa
ops maintenance status
ops maintenance verify
ops maintenance resume                # exige repetir la comprobación bajo exclusión
ops stop
```

Cada transacción que escribe adquiere un bloqueo compartido estable, relee el estado bajo el bloqueo y lo conserva hasta cerrar la conexión. El controlador publica la pausa antes del drenaje. Drenar exige exclusión y no espera indefinidamente; si una transacción admitida sigue viva, devuelve error y conserva la pausa. Esto no garantiza admitir una petición HTTP que aún no haya entrado en su transacción. Estado, huella de esquema e historial técnico acotado se publican juntos mediante `fsync`, reemplazo atómico y `fsync` del directorio. La CLI conserva la configuración y no usa PIDs. Un reinicio o un `SIGKILL` del controlador deja la última fase publicada; un estado inválido/ausente falla cerrado y no se reconstruye automáticamente. No se repone ningún snapshot para recuperar.

La verificación comprueba integridad, claves foráneas, ID, versión y huella de DDL. Solo se permite reabrir tras `verified` y repetir la verificación. Si el esquema no coincide o el estado es ambiguo, parar, conservar la evidencia y no forzar reanudación. El perfil impide reinstalar o sustituir la SQLite gestionada desde la CLI; el historial no es resistente a un operador que modifica sus archivos. No es un control para procesos externos que abran SQLite directamente ni para arrancar un backend antiguo sin el flag. La matriz de runtimes debe seguir verificándose; aquí no se activa una versión distinta automáticamente.

```bash
python -m pytest -q tests/test_local_ops.py -k durable_admission
```
