# Estabilidad local sintética (#94)

## Ensayo de una hora

8 de diciembre de 2026, Apple M3 macOS ARM64, código `9ffbcc7`, perfil constante con cuatro trabajadores y presupuesto de estado de 24 MiB. Python 3.12.15, SQLite 3.53.1, FastAPI 0.165.2, Uvicorn 0.56.0, Node 26.14.0 y Vite 8.4.1.

| Medición | Resultado |
|---|---|
| Duración y cobertura | 3.600,04 s; 121 muestras; cero ticks omitidos. |
| Lecturas | 14.040 HTTP 200; p50/p95/p99 16/26/32 ms. |
| Escrituras | 360 HTTP 201; p50/p95/p99 12/21/26 ms. |
| Errores y reinicios | Cero errores HTTP o de transporte, cero reinicios, ambos servicios sanos en las 121 muestras. |
| Backend | RSS inicial/mínimo/pico/final 53.392/32.864/54.656/47.696 KiB. CPU acumulada final 70,92 s. |
| Frontend | RSS 123.536/72.064/123.536/80.256 KiB. CPU acumulada final 23,89 s. |
| Gestión | CPU acumulada supervisor 7,79 s y guardianes 2,03/2,04 s. |
| Almacenamiento | SQLite 32 → 192 KiB; archivos medidos del estado 34.263 → 198.103 bytes; 360 eventos; integridad y FK correctas. |
| Parada | Puertos liberados y cero procesos sospechosos del ensayo. |

Percentiles en intervalos de 1 ms redondeados hacia arriba. RSS viene de `ps`; CPU acumulada no mide energía. El host compartió demos anteriores, pruebas Python/ONNX, navegador, compilaciones, preparación de wheels y auditorías; con prioridad reducida cuando fue viable. Descendió el espacio libre del volumen mientras el estado de la prueba creció 163.840 bytes: la variación del volumen no es consumo de SQLite del ensayo. No comparar como referencia aislada ni inferir capacidad del piloto, deriva de largo plazo o semántica.

El [resultado publicado en #94](https://github.com/SantiagoMB7766/Sanvic/issues/94#issuecomment-7515110539) conserva el SHA-256 del JSON completo de `reports/soak-miguel-3600s-2026-12-08.json`.

## Ensayo nocturno de ocho horas

8–9 de diciembre de 2026, Apple M3 macOS ARM64, perfil `constant`,
concurrencia 4 y presupuesto de estado de 24 MiB. Python 3.12.15,
SQLite 3.53.1, FastAPI 0.165.2, Uvicorn 0.56.0, Node 26.14.0 y Vite 8.4.1.
El worktree local del ensayo confirma el commit
`5ba04742ddffea6c14f8f3ecbe23ee108bf762f0`; el informe v1 no incorpora
el SHA del código. El JSON original se conserva localmente, SHA-256
`1b5bb12ae37816338b4185d00e4aefb0c29fef1b941544be65729858b73552ce`.
El [resultado en #94](https://github.com/SantiagoMB7766/Sanvic/issues/94#issuecomment-7546163467)
incluye la solicitud de cotejo independiente.

| Operación | HTTP correcto | p50 / p95 / p99, ms |
|---|---:|---:|
| Lectura por consola | 112.320 × 200 | 20 / 24 / 29 |
| Alta directa | 2.880 × 201 | 14 / 18 / 25 |

28.800,06 s, terminación `duration`, 115.200 respuestas correctas, cero errores,
reinicios, ticks omitidos y peticiones por encima del límite de latencia.
Los dos servicios estuvieron saludables en las 961 muestras. SQLite terminó
con 2.880 eventos e integridad y claves foráneas correctas; puertos liberados
y cero procesos sospechosos observados tras la parada.

| Proceso | RSS inicial / mínimo / máximo / final (KiB) | CPU acumulada final (s) | RSS mediano por hora, horas 1–8 (KiB) |
|---|---|---:|---|
| Backend | 53.440 / 30.448 / 53.440 / 33.008 | 690,68 | 32.784 / 34.280 / 33.136 / 33.104 / 33.984 / 33.048 / 33.080 / 33.368 |
| Frontend | 124.160 / 36.192 / 124.160 / 47.520 | 239,97 | 47.016 / 48.216 / 49.272 / 48.360 / 47.648 / 47.600 / 47.360 / 47.504 |
| Supervisor | 26.800 / 13.584 / 26.800 / 13.600 | 71,99 | 13.648 / 13.600 / 13.600 / 13.600 / 13.600 / 13.600 / 13.600 / 13.600 |
| Guardián backend | 26.480 / 9.344 / 26.480 / 9.344 | 15,26 | 9.392 / 9.344 / 9.344 / 9.344 / 9.344 / 9.344 / 9.344 / 9.344 |
| Guardián frontend | 26.352 / 9.344 / 26.352 / 9.344 | 15,01 | 9.392 / 9.344 / 9.344 / 9.344 / 9.344 / 9.344 / 9.344 / 9.344 |

Las medianas usan intervalos `[h, h+1)` de tiempo transcurrido, 120 muestras por hora;
la muestra final se usa para los extremos y el cierre. La CPU acumulada de
los cinco procesos observados suma 1.032,91 s al cierre (1.032,43 s entre la
primera y última muestra); no incluye toda la máquina ni mide energía.
Los percentiles HTTP son globales, en intervalos de 1 ms redondeados hacia
arriba: el JSON no conserva latencias individuales ni percentiles por hora.

SQLite, bytes en arranque y al borde de cada hora:
32.768 → 196.608 → 356.352 → 512.000 → 675.840 → 847.872 → 999.424 →
1.163.264 → 1.323.008 (+1.290.240). Los archivos de estado medidos
siguen la misma evolución con 1.530 bytes adicionales: máximo 1.324.538 B
(5,26 % de 24 MiB). El espacio libre del volumen aumentó 49.631.232 B por
variaciones ajenas al recuento de archivos de estado; no se atribuye al ensayo.

Una ejecución valida infraestructura sintética local bajo esta carga.
Quedan fuera inferencia neuronal, cámaras físicas, capacidad multicámara,
producción y eficacia comercial. Revisar el mismo JSON de forma independiente
no constituye una segunda ejecución.

## Procedimiento para 24 horas (pendiente)

En una terminal macOS convencional, desde un clon de Sanvic, con Python 3.12
y Node/npm de `frontend/.nvmrc` en `PATH`, conectado a corriente y con espacio
para el checkout, el runtime y los informes. Se prepara un worktree desechable
del `origin/main` recién consultado; la demo instalada no interviene. El
directorio `run` debe permanecer privado. Ejecutar el bloque de preparación
en Bash; el último bloque es el lanzamiento manual, en esa misma terminal.

```bash
set +x
set -e
umask 077
git fetch origin
main=$(git rev-parse origin/main)
run=$(mktemp -d "${TMPDIR:-/tmp}/sanvic-24h.XXXXXX")
git worktree add --detach "$run/source" "$main"
cd "$run/source"
printf '%s\n' "$main" > "$run/source.commit"
test "v$(cat frontend/.nvmrc)" = "$(node --version)"
command -v caffeinate
df -h "$run"
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
python -m pip check
mkdir "$run/tmp"
runtime="$run/runtime"
python -m tools.unified_demo --state-dir "$runtime"
python -m sanvic.local_ops --state-dir "$runtime" stop

soak() {
  TMPDIR="$run/tmp" caffeinate -i nice -n 10 python -m sanvic.local_ops.soak \
    --runtime-state "$runtime" --seconds "$1" --concurrency 4 \
    --profile constant --max-mib 24 --output "$run/$2.json"
}
soak 12 smoke
python - "$run/smoke.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as file:
    report = json.load(file)
http = report["http"]
if not (
    report["termination"] == "duration"
    and report["elapsed_seconds"] >= 12
    and report["skipped_ticks"] == 0
    and report["samples"]
    and all(
        sample["restart_count"] == 0
        and sample["state_file_bytes"] <= 24 * 1024**2
        and all(sample["services"][role]["http_healthy"] for role in ("backend", "frontend"))
        for sample in report["samples"]
    )
    and http["read"]["status_counts"] == {"200": 46}
    and http["write"]["status_counts"] == {"201": 2}
    and all(http[operation]["samples_over_latency_limit"] == 0 for operation in ("read", "write"))
    and report["final_database"] == {"events": 2, "integrity_ok": True}
    and report["cleanup"] == {"ports_released": True, "suspected_remaining_processes": 0}
):
    sys.exit("El smoke no cumple los criterios; no iniciar las 24 horas.")
PY
printf 'Directorio privado del ensayo: %s\n' "$run"
set +e
```

Cuando se autorice la ventana:

```bash
soak 86400 24h
```

Son cuatro solicitudes por segundo planificado, una escritura cada diez segundos, máximo 10.000 eventos, SQLite limitada a 12 MiB, presupuesto de 24 MiB para archivos directos del estado y mínimo de espacio libre comprobado por el ensayo. El presupuesto no incluye el runtime instalado ni es un tope de RSS, CPU o espacio total. `nice` baja prioridad. Las credenciales efímeras del ensayo incluyen 15 minutos para preparar el arranque.

El informe JSON se publica al terminar. Desde otra terminal, `find "$run/tmp" -maxdepth 1 -type d -name 'sanvic-soak-*'` localiza la instancia efímera; usa `python3.12 -m sanvic.local_ops --state-dir "$estado" status` para supervisarla. Registra cambios de salud, reinicios, RSS y espacio libre. Detén con `Ctrl-C` en la terminal del ensayo si el host entra en presión sostenida, hay fallos de salud repetidos, el espacio libre cae por debajo del presupuesto o interfiere con el desarrollo. El ensayo termina la tanda admitida, para sus servicios y publica `termination: interrupted` con recuentos, integridad y limpieza; devuelve 1 porque no completó la duración. Si advierte que conservó el estado, usa esa ruta para ejecutar `python3.12 -m sanvic.local_ops --state-dir "$estado" stop` y registrar el diagnóstico.

El criterio de aceptación exige duración completa, cero ticks omitidos y reinicios,
336.960 lecturas HTTP 200 y 8.640 altas HTTP 201, sin otros estados ni errores
de transporte, 8.640 eventos finales y ambos servicios sanos en las muestras.
Comprueba también los contadores de peticiones por encima del límite de latencia,
el máximo de espacio, `final_database.integrity_ok` (integridad y FK),
`cleanup.ports_released` y cero `suspected_remaining_processes`. Un código de
salida cero por sí solo no implica cumplir cobertura, disponibilidad o latencia.
Conserva el SHA de código y el JSON en privado; calcula su huella con
`shasum -a 256 "$run/24h.json"`. La campaña de 24 h no se ha iniciado.

Verificación en macOS ARM64 sobre `7702add`: smoke con `caffeinate` de
12,03 s, 46 lecturas y dos escrituras, p95 de 8/5 ms, integridad correcta,
cero ticks omitidos y puertos liberados. Otra prueba corta envió SIGINT al
grupo del ensayo con `caffeinate`: salida 1, informe `interrupted` en 1,02 s
desde la señal, tres lecturas y una escritura íntegra, ambos puertos libres
y cero procesos sospechosos remanentes.
