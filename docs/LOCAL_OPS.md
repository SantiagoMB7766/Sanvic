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
| `watchdog`, `health_interval_seconds`, `health_failures`, `health_grace_seconds` | Activado, 15 s (1–300), 3 fallos consecutivos (1–10) y 30 s de gracia tras estar listo (0–300). `watchdog: false` lo desactiva. |
| `backup_keep`, `backup_max_mib`, `backup_max_age_days` | 10 copias (1–100), 64 MiB (1–1.024) y 30 días (1–3.650). La cuota cubre archivos de copia; los metadatos son pequeños. |
| `log_level`, `environment` | `info` o `warning` para los eventos de ciclo de vida; `environment` solo admite `synthetic`. |

El directorio es `0700`. Los tokens de 24 horas y verificadores están en archivos `0600`, separados de la configuración. Las generaciones antiguas quedan privadas e inactivas una vez arrancado el backend con la nueva. No reutilices el directorio de una demo previa para probar una configuración alternativa.

Los archivos de estado se escriben en un temporal privado y se sustituyen de forma atómica. La lectura abre el archivo sin seguir enlaces ni bloquearse ante tipos especiales, valida propietario, modo, tipo regular y un único enlace sobre el mismo descriptor y lee de él. Si un reemplazo retira el inodo entre la apertura y la comprobación, el lector cierra el descriptor y repite hasta un total de cinco aperturas, con 1, 2, 4 y 8 ms de espera solicitada. Los archivos con enlaces múltiples o permisos incorrectos se rechazan inmediatamente.

Si se agotan esas aperturas, `status` y `diagnose` indican que se puede repetir la consulta: no anuncian una instancia detenida. Durante el arranque, solo esta contención se vuelve a consultar dentro del plazo existente; al vencer o ante un error inseguro se solicita la parada. El supervisor lee el historial inicial bajo su bloqueo exclusivo antes de crear guardianes; después, la parada y los guardianes se rigen por el bloqueo, la solicitud de parada y sus tuberías, sin depender de una lectura de `status.json`.

## Gestionar y diagnosticar

El [ensayo de barrera durable](DURABLE_ADMISSION.md) usa exclusivamente el perfil sintético desechable opt-in.

```bash
python3.12 -m sanvic.local_ops diagnose
python3.12 -m sanvic.local_ops restart
python3.12 -m sanvic.local_ops stop
```

El gestor rechaza puertos ocupados y arranques concurrentes. La parada se comunica al supervisor mediante el directorio privado: **nunca se envían señales a PID leídos de disco**. Cada guardián solo termina su propio proceso hijo, incluso si se cierra la conexión con el supervisor. Si un servicio termina después de estar listo, el supervisor cierra el otro y reintenta el par según el presupuesto configurado. Un fallo de arranque, una configuración inválida o un puerto ocupado requieren intervención. El gestor no se registra para arrancar al reiniciar el equipo.

`diagnose` comprueba HTTP directo y a través del proxy del frontend, SQLite en modo lectura (`quick_check`), disco libre, tiempo desde el arranque del par, versiones instaladas y los últimos 20 eventos del supervisor. RSS, porcentaje de CPU y tiempo acumulado vienen de `ps`; `null` significa que la cifra no está disponible. Las estadísticas de servicios y guardianes se presentan por separado. Los mensajes de ciclo de vida son códigos acotados, sin cuerpos de peticiones, credenciales ni salida cruda de los procesos. No se envían métricas fuera del equipo.

### Vigilancia y recuperación

Tras alcanzar el estado listo, el supervisor comprueba cada `health_interval_seconds` la salud directa del backend y la del frontend a través de su proxy. No declara sano un servicio solo porque su PID exista: exige una respuesta HTTP válida. Las comprobaciones empiezan después de `health_grace_seconds` y cualquier respuesta correcta reinicia el contador de fallos.

Tras `health_failures` comprobaciones consecutivas fallidas, el supervisor registra un código acotado (`unresponsive_backend`, `unresponsive_frontend` o `unresponsive_pair`), cierra el par mediante sus propios guardianes y reintenta el arranque con espera exponencial (0,5 s, 1 s, 2 s con el presupuesto actual). Si el backend falla, se comprueba la página del frontend sin su proxy para atribuir el fallo. El presupuesto `restart_attempts` limita los reintentos: al agotarse queda en `failed`. La base SQLite se conserva; el backend vuelve a hacer su inicialización normal, sin reaplicar migraciones ya instaladas.

La vigilancia está activada por defecto. Con los servicios detenidos, `watchdog: false` en `config.json` la desactiva para depurar. `diagnose` muestra `enabled`, `interval_seconds` y el número de `consecutive_failures` en la última comprobación. La muerte del supervisor cierra las tuberías y los guardianes recogen sus hijos. En Linux, cada hijo directo arma `PR_SET_PDEATHSIG` antes de ejecutar el servicio y comprueba que no se ha reasignado su padre. El kernel lo termina incluso si el guardián muere abruptamente. El contrato solo cubre los hijos directos Python/Node sin cambios de credenciales de ejecución, no descendientes arbitrarios. En macOS no hay garantía equivalente: si un guardián muere por señal y los puertos siguen ocupados, la instancia queda en `failed` con `guard_lost_ports_occupied`; la ocupación no identifica al proceso y no se envía ninguna señal.

## Retención, desinstalación y datos

El backend elimina eventos y revisiones fuera de `retention_seconds` según `sweep_seconds`; el límite `max_events` rechaza altas adicionales con `HTTP 507` hasta que el barrido libere espacio. Los archivos de copia, si se usan, siguen su propia retención por número, antigüedad y cuota. La eliminación lógica y el borrado de archivos locales no garantizan un borrado físico irreversible: el sistema de archivos, el SSD, los journals y las copias externas pueden conservar bytes. No se afirma lo contrario.

El gestor no instala servicios del sistema, tareas de arranque ni `sudo`. Para desinstalar la instancia sintética, detén los servicios y elimina su directorio privado:

```bash
python3.12 -m sanvic.local_ops stop
rm -rf data/local-ops          # o la ruta indicada con --state-dir
```

Eliminar el directorio borra configuración, credenciales, SQLite, frontend instalado y entorno de la instancia. No borra el checkout, el entorno de desarrollo del repositorio ni bases de demostración creadas fuera de esa ruta. Antes de borrar, comprueba la ruta y conserva una copia si la necesitas; la operación no se puede deshacer desde el gestor.

## Copias de seguridad y restauración

Para ensayos exclusivos con datos desechables, consulta el [laboratorio de copias cifradas](AGE_BACKUP_LAB.md).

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

Para compartir un resumen técnico local con campos acotados, consulta [Diagnóstico exportable](DIAGNOSTIC_EXPORT.md).

## Medición reproducible

Para registrar la evolución de salud, CPU/RSS y SQLite bajo carga sintética prolongada, consulta el [ensayo local de estabilidad](LOCAL_SOAK.md).

Con la instancia detenida, el siguiente comando arranca un par nuevo por ensayo, usa bases y credenciales desechables, alterna el orden de cargas y no modifica la base de la demo:

```bash
python3.12 -m sanvic.local_ops stop
python3.12 -m sanvic.local_ops benchmark --counts 0 100 1000 --repetitions 3 --samples 20
```

El JSON incluye tiempo desde la solicitud de arranque hasta la verificación de ambos servicios, RSS/CPU de los procesos, bytes del archivo principal de SQLite y latencias p50/p95 de `GET /api/v1/health` directo y `GET /api/v1/alerts?limit=25` por el proxy. Las peticiones se hacen en serie, con conexión nueva, tras admitir los eventos. Una muestra de RSS no es pico ni memoria exclusiva, y el porcentaje de `ps` depende del sistema. El ensayo no mide cámara, decodificación, inferencia, navegador ni energía; para concurrencia y escrituras simultáneas se usa `loadtest`. Las magnitudes sirven como referencia local de infraestructura, no para dimensionar un piloto o estimar reconocimiento de incidentes.

### Referencia del 7 de diciembre de 2026

Apple M3 (16 GiB), macOS 27.2.1 arm64, Python 3.12.15, Node 26.14.0, Vite 8.4.1, Uvicorn 0.56.0 y SQLite 3.53.1. Configuración de fábrica, reintentos deshabilitados durante la medición. Tres procesos nuevos por carga y por servicio, 20 peticiones por ruta y repetición. La tabla presenta la mediana de las tres mediciones de cada métrica; el intervalo de arranque es mínimo–máximo.

| Eventos | Arranque, s (intervalo) | RSS backend / frontend, MiB | CPU acumulada backend / frontend, s | SQLite, KiB | Salud directa p50 / p95, ms | Alertas vía proxy p50 / p95, ms |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0,418 (0,417–0,419) | 52,2 / 120,7 | 0,21 / 0,18 | 32 | 1,51 / 1,98 | 2,25 / 2,97 |
| 100 | 0,420 (0,415–0,420) | 52,6 / 121,9 | 0,31 / 0,18 | 72 | 1,09 / 1,26 | 2,31 / 2,82 |
| 1.000 | 0,417 (0,416–0,422) | 52,8 / 122,0 | 1,15 / 0,18 | 500 | 1,09 / 1,18 | 2,27 / 3,35 |

El tiempo CPU acumulado incluye arranque e ingesta. Los tres procesos de gestión sumaron alrededor de 75 MiB de RSS declarado por `ps`, con posibles páginas compartidas, y ~0,10 s de CPU acumulada por ensayo. La instalación medida ocupó unos 449 MiB asignados (`du -sm`: 252 del entorno Python y 197 del frontend y su árbol npm), fuera de SQLite. La carga eleva almacenamiento y CPU de ingesta; las latencias de una página de hasta 25 alertas quedaron en el mismo orden de magnitud. Las tres repeticiones describen la dispersión de este equipo, no acreditan una diferencia de latencia entre cargas.

## Carga concurrente

`loadtest` mide admisión, lectura y escritura simultáneas sobre instancias sintéticas desechables. Cada ensayo crea su propia configuración, credenciales y SQLite dentro del directorio privado, arranca un backend aislado y lo termina al acabar; la base de la demo no se modifica. Requiere una instalación completa y los servicios detenidos:

```bash
python3.12 -m sanvic.local_ops stop
python3.12 -m sanvic.local_ops loadtest --counts 100 1000 10000 \
  --concurrency 1 4 8 --write-events 200 --read-requests 100 --repetitions 3
```

Admite hasta cinco cargas de 0 a 10.000 eventos (acotadas por `max_events` y 20.000), concurrencia 1–16, 1–2.000 escrituras por ensayo, 1–5.000 lecturas y 1–3 repeticiones. La ingesta usa como máximo cuatro trabajadores. Para cada carga publica p50/p95/p99/máximo y req/s de ingesta, lecturas en cada nivel de concurrencia, un duplicado concurrente (espera `200`), un conflicto de contenido (`409`) y, si se alcanza `max_events`, una sonda de saturación (`507`). Añade CPU y RSS de `ps`, bytes y conteos de SQLite con `quick_check`, y comprobaciones de recuperación (salud y alertas) antes de cerrar el proceso. La serie de escritura concurrente repite el ensayo para cada nivel.

Cada trabajador reutiliza una conexión HTTP persistente. Abrir una conexión por petición medía también el agotamiento de puertos efímeros del equipo: en macOS llegó a producir errores de transporte locales con 10.000 altas. Los errores de transporte y los estados inesperados se cuentan y se publican; no se reintentan en silencio. La medición no incluye TLS, navegador, cámara, decodificación, inferencia, frontend ni otros equipos. Una muestra de RSS no es pico ni memoria exclusiva; la resolución de CPU de `ps` es de 10 ms. Los resultados describen una configuración local y no acreditan capacidad de despliegue.

### Referencia concurrente del 7 de diciembre de 2026

Apple M3 (16 GiB), macOS 27.2.1 arm64, Python 3.12.15, SQLite 3.53.1, FastAPI 0.165.2, Uvicorn 0.56.0, sanvic-edge 0.1.0a1. Configuración de fábrica (`max_events` 10.000, `max_db_mib` 32), backend sobre el entorno editable del repositorio y tres repeticiones por celda; la tabla muestra la mediana. No hubo errores de transporte ni estados inesperados en ninguna repetición.

| Eventos | Ingesta, req/s | Ingesta p50 / p95 / p99, ms | Lectura c=1 p50 / p95 / p99 | Lectura c=4 | Lectura c=8 | RSS tras ingesta, MiB | SQLite, KiB |
|---:|---:|---|---|---|---|---:|---:|
| 100 | 1162 | 1,22 / 5,59 / 24,21 | 0,79 / 0,91 / 1,10 | 2,72 / 3,44 / 4,74 | 8,91 / 11,81 / 13,74 | 52,8 | 72 |
| 1000 | 1265 | 1,25 / 6,22 / 27,40 | 0,79 / 0,88 / 0,94 | 2,72 / 3,39 / 4,78 | 8,99 / 11,73 / 12,67 | 53,2 | 500 |
| 10000 | 1201 | 1,27 / 8,18 / 36,22 | 0,79 / 0,89 / 0,93 | 2,75 / 3,44 / 4,58 | 9,10 / 12,38 / 12,72 | 54,1 | 4732 |

| Concurrencia | Escritura p50 / p95 / p99, ms | req/s | CPU, s |
|---:|---|---:|---:|
| 1 | 0,97 / 1,16 / 1,35 | 997 | 0,15 |
| 4 | 1,27 / 7,49 / 22,45 | 1210 | 0,16 |
| 8 | 1,27 / 15,34 / 64,30 | 1228 | 0,17 |

Las 600 altas de cada nivel de escritura (200 por repetición) devolvieron `201`. El duplicado concurrente devolvió `200` en las cuatro peticiones y el conflicto de contenido `409`; con 10.000 eventos la sonda adicional devolvió `507` en las tres repeticiones. La CPU de ingesta pasó de 0,08 s (100 eventos) a 0,83 s (1.000) y 8,54 s (10.000), con RSS de 53–54 MiB. La recuperación posterior respondió en 2,3–3,4 ms con `quick_check` correcto. Las lecturas en serie y con cuatro conexiones se mantuvieron cerca de 1,2–1,4 mil req/s; con ocho conexiones persistentes la p50 subió a ~9 ms y el rendimiento bajó a ~0,86–0,89 mil req/s. El ensayo registra ese cambio pero no atribuye la causa.
