# Operación de la consola sintética local

El gestor usa la API y el frontend de la consola existentes. Cada instancia tiene un directorio privado, dos puertos en `127.0.0.1`, una base SQLite propia y credenciales de desarrollo por rol. La instalación no requiere `sudo`, no configura servicios del sistema y no descarga pesos.

## Instalar y probar

En macOS o Linux, desde la raíz de un checkout de Sanvic, con **Python 3.12** y **Node.js 26.14.0 con npm** ya instalados desde una fuente oficial y en `PATH`:

```bash
python3.12 --version
node --version
npm --version
python3.12 -m sanvic.local_ops install
python3.12 -m sanvic.local_ops start
python3.12 -m sanvic.local_ops seed --count 8
python3.12 -m sanvic.local_ops status
```

Abre <http://127.0.0.1:15174>. En una terminal privada, `python3.12 -m sanvic.local_ops token reader` muestra la credencial para **Solo consulta**; `token reviewer` corresponde a **Revisión** y `token audit` a **Auditoría**. Pega la credencial directamente en el navegador; `token` es la única operación de consulta que la muestra. Si vence o se necesita rotar:

```bash
python3.12 -m sanvic.local_ops stop
python3.12 -m sanvic.local_ops renew
python3.12 -m sanvic.local_ops start
```

`install` usa `requirements-dev.lock` con hashes y solo wheels, y `npm ci` con `frontend/package-lock.json` y scripts de instalación de dependencias desactivados. Después ejecuta `pip check`, valida OpenAPI y compila el frontend en un directorio de trabajo aislado antes de publicar el build. La instalación requiere red para los paquetes; operar la demo no. Repetir `install` con la instancia detenida conserva SQLite y las credenciales vigentes. Si una ejecución falla, corrige el diagnóstico y repítela: los servicios no arrancan hasta que se complete la validación. El backend usa una instalación editable del checkout; reinstala después de actualizarlo para mantener sincronizado el build.

## Configuración

Por defecto, todo se guarda en `data/local-ops/`, ignorado por Git. Para una ubicación alternativa, pasa `--state-dir /ruta/privada` **antes** del subcomando en todas las llamadas. `init` crea `config.json` con los valores por defecto; puedes editarlo antes de `install` o con la instancia detenida. El gestor valida valores, tipos, puertos distintos y nombres de campos.

| Claves | Valores por defecto y límites |
|---|---|
| `backend_port`, `frontend_port` | `18000`, `15174`; enteros distintos entre 1024 y 65535. Solo IPv4 loopback. |
| `database` | `demo.sqlite3`; nombre de archivo dentro del directorio privado, sin rutas ni enlaces. Usar `--state-dir` para cambiar de ubicación. |
| `max_events`, `max_db_mib` | 10.000 eventos (1–100.000) y 32 MiB (1–1.024) de archivo SQLite principal. El límite no incluye journal, copias, RAM o tamaño de la instalación. |
| `retention_seconds`, `sweep_seconds` | 604.800 y 60 s; retención entre 1 s y 365 días, barrido entre 1 y 3.600 s. Política existente del backend. |
| `startup_seconds`, `restart_attempts` | 12 s (2–30) y un reintento (0–3) por arranque del supervisor. |
| `backup_keep`, `backup_max_mib`, `backup_max_age_days` | 10 copias (1–100), 64 MiB (1–1.024) y 30 días (1–3.650). La cuota cubre archivos de copia; los metadatos son pequeños. |
| `log_level`, `environment` | `info` o `warning` para los eventos de ciclo de vida; `environment` solo admite `synthetic`. |

El directorio es `0700`. Los tokens de 24 horas y verificadores están en archivos `0600`, separados de la configuración. Las generaciones antiguas quedan privadas e inactivas una vez arrancado el backend con la nueva. No reutilices el directorio de una demo previa para probar una configuración alternativa.

## Gestionar y diagnosticar

```bash
python3.12 -m sanvic.local_ops diagnose
python3.12 -m sanvic.local_ops restart
python3.12 -m sanvic.local_ops stop
```

El gestor rechaza puertos ocupados y arranques concurrentes. La parada se comunica al supervisor mediante el directorio privado: **nunca se envían señales a PID leídos de disco**. Cada guardián solo termina su propio proceso hijo, incluso si se cierra la conexión con el supervisor. Si un servicio termina después de estar listo, el supervisor cierra el otro y reintenta el par según el presupuesto configurado. Un fallo de arranque, una configuración inválida o un puerto ocupado requieren intervención; si un proceso sigue vivo pero no responde, `diagnose` lo muestra y se puede solicitar un `restart`. El gestor no se registra para arrancar al reiniciar el equipo.

`diagnose` comprueba HTTP directo y a través del proxy del frontend, SQLite en modo lectura (`quick_check`), disco libre, tiempo desde el arranque del par, versiones instaladas y los últimos 20 eventos del supervisor. RSS, porcentaje de CPU y tiempo acumulado vienen de `ps`; `null` significa que la cifra no está disponible. Las estadísticas de servicios y guardianes se presentan por separado. Los mensajes de ciclo de vida son códigos acotados, sin cuerpos de peticiones, credenciales ni salida cruda de los procesos. No se envían métricas fuera del equipo.

## Copias de seguridad y restauración

Las copias usan `sqlite3.Connection.backup()` sobre la base sintética de la instancia. Se guardan en `data/local-ops/backups/` (directorio `0700`, archivos `0600`) con metadatos separados: fecha UTC, SHA-256, tamaño, versión de esquema, identificador de aplicación y conteos de eventos, revisiones y auditoría. Las credenciales viven fuera de la copia y no se incluyen.

```bash
python3.12 -m sanvic.local_ops backup --label antes-de-una-prueba
python3.12 -m sanvic.local_ops backups
python3.12 -m sanvic.local_ops backup-verify backup-20261207T193000Z-a1b2c3d4.sqlite3
```

`backup` puede ejecutarse con los servicios activos porque SQLite garantiza una instantánea consistente; la escritura de la copia sí requiere que el proceso padre mantenga el bloqueo de control. La retención elimina copias por antigüedad y por número, y rechaza crear una copia que no quepa en `backup_max_mib`. La eliminación local no se presenta como borrado físico irreversible: SSD, copias del sistema y journal pueden conservar bytes.

La restauración exige los servicios detenidos y valida nombre, metadatos, tamaño, SHA-256, `quick_check`, esquema y conteos antes de tocar el destino. Después copia a un temporal privado, aplica migraciones, purga eventos fuera de `retention_seconds` y solo entonces sustituye el destino de forma atómica. Un fallo de validación no modifica una base existente.

```bash
# Restaurar sobre la base de la instancia (requiere parada y confirmación explícita)
python3.12 -m sanvic.local_ops stop
python3.12 -m sanvic.local_ops restore backup-20261207T193000Z-a1b2c3d4.sqlite3 --replace
python3.12 -m sanvic.local_ops start

# Restaurar en una ubicación independiente sin tocar la base de la instancia
python3.12 -m sanvic.local_ops restore backup-20261207T193000Z-a1b2c3d4.sqlite3 \
  --to /ruta/privada/restaurada.sqlite3
```

La publicación sin `--replace` rechaza incluso un destino creado durante la restauración. `--replace` solo admite la base de la instancia; para un destino externo, elige un nombre nuevo en un directorio propio no escribible por terceros. No abras ese destino con otro programa mientras se publica. Si existen archivos auxiliares de SQLite (`-wal`, `-shm`, `-journal`) en el destino, el gestor se detiene y los conserva para que se pueda cerrar y recuperar la base antes de reintentar. Durante la restauración se mantiene el bloqueo que impide arrancar el supervisor. Los temporales obsoletos se limpian en la siguiente operación para el mismo almacén o destino.

El gestor se probó con el frontend real en macOS Apple Silicon. La instalación completa, arranque, ingesta, diagnóstico y parada también se verificaron en Linux el 7 de diciembre de 2026 (contenedor `python:3.12-bookworm`, ARM64, Node.js 26.14.0, npm 11.21.3, Python 3.12.16, SQLite 3.40.1; sin `sudo` en el host). Linux es un objetivo del gestor POSIX; los tests del supervisor usan el backend real y un sustituto mínimo del frontend. La instalación y el ciclo de vida en Windows requieren una validación y un gestor compatibles con esa plataforma; los comandos de operación de esta página no se aplican allí.

## Medición reproducible

Para compartir un resumen técnico local con campos acotados, consulta [Diagnóstico exportable](DIAGNOSTIC_EXPORT.md).

Con la instancia detenida, el siguiente comando arranca un par nuevo por ensayo, usa bases y credenciales desechables, alterna el orden de cargas y no modifica la base de la demo:

```bash
python3.12 -m sanvic.local_ops stop
python3.12 -m sanvic.local_ops benchmark --counts 0 100 1000 --repetitions 3 --samples 20
```

El JSON incluye tiempo desde la solicitud de arranque hasta la verificación de ambos servicios, RSS/CPU de los procesos, bytes del archivo principal de SQLite y latencias p50/p95 de `GET /api/v1/health` directo y `GET /api/v1/alerts?limit=25` por el proxy. Las peticiones se hacen en serie, con conexión nueva, tras admitir los eventos. Una muestra de RSS no es pico ni memoria exclusiva, y el porcentaje de `ps` depende del sistema. El ensayo no mide cámara, decodificación, inferencia, navegador, concurrencia ni energía. Las magnitudes sirven como referencia local de infraestructura, no para dimensionar un piloto o estimar reconocimiento de incidentes.

### Referencia del 7 de diciembre de 2026

Apple M3 (16 GiB), macOS 27.2.1 arm64, Python 3.12.15, Node 26.14.0, Vite 8.4.1, Uvicorn 0.56.0 y SQLite 3.53.1. Configuración de fábrica, reintentos deshabilitados durante la medición. Tres procesos nuevos por carga y por servicio, 20 peticiones por ruta y repetición. La tabla presenta la mediana de las tres mediciones de cada métrica; el intervalo de arranque es mínimo–máximo.

| Eventos | Arranque, s (intervalo) | RSS backend / frontend, MiB | CPU acumulada backend / frontend, s | SQLite, KiB | Salud directa p50 / p95, ms | Alertas vía proxy p50 / p95, ms |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0,418 (0,417–0,419) | 52,2 / 120,7 | 0,21 / 0,18 | 32 | 1,51 / 1,98 | 2,25 / 2,97 |
| 100 | 0,420 (0,415–0,420) | 52,6 / 121,9 | 0,31 / 0,18 | 72 | 1,09 / 1,26 | 2,31 / 2,82 |
| 1.000 | 0,417 (0,416–0,422) | 52,8 / 122,0 | 1,15 / 0,18 | 500 | 1,09 / 1,18 | 2,27 / 3,35 |

El tiempo CPU acumulado incluye arranque e ingesta. Los tres procesos de gestión sumaron alrededor de 75 MiB de RSS declarado por `ps`, con posibles páginas compartidas, y ~0,10 s de CPU acumulada por ensayo. La instalación medida ocupó unos 449 MiB asignados (`du -sm`: 252 del entorno Python y 197 del frontend y su árbol npm), fuera de SQLite. La carga eleva almacenamiento y CPU de ingesta; las latencias de una página de hasta 25 alertas quedaron en el mismo orden de magnitud. Las tres repeticiones describen la dispersión de este equipo, no acreditan una diferencia de latencia entre cargas.
