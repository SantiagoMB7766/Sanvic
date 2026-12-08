# Estabilidad local sintética: 3.600 segundos (#94)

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

Percentiles en intervalos de 1 ms redondeados hacia arriba. RSS viene de `ps`; CPU acumulada no mide energía. El host compartió demos anteriores, pruebas Python/ONNX, navegador, compilaciones, preparación de wheels y auditorías; con prioridad reducida cuando fue viable. Descendió el espacio libre del volumen mientras el estado de la prueba creció 163.840 bytes: la variación del volumen no es consumo de SQLite del ensayo. No comparar como referencia aislada ni inferir capacidad del piloto, deriva de largo plazo o semántica. No se ejecutaron ensayos de 8 ni 24 horas.

El [resultado publicado en #94](https://github.com/SantiagoMB7766/Sanvic/issues/94#issuecomment-7515110539) conserva el SHA-256 del JSON completo de `reports/soak-miguel-3600s-2026-12-08.json`.

## Ensayos opcionales de 8 y 24 horas

Ejecutar desde este checkout, con Python 3.12 y Node/npm de `frontend/.nvmrc`. Usar un runtime sintético nuevo por campaña y elegir **un** ensayo en una terminal dedicada. El directorio `run` debe permanecer privado. No usar la demo ni su estado. Preparación y control de 12 segundos:

```bash
set +x
umask 077
mkdir -p reports
run=$(mktemp -d "$PWD/reports/soak.XXXXXX")
mkdir "$run/tmp"
runtime="$run/runtime"
python3.12 -m tools.unified_demo --state-dir "$runtime"
python3.12 -m sanvic.local_ops --state-dir "$runtime" stop

soak() {
  TMPDIR="$run/tmp" nice -n 10 python3.12 -m sanvic.local_ops.soak \
    --runtime-state "$runtime" --seconds "$1" --concurrency 4 \
    --profile constant --max-mib 24 --output "$run/$2.json"
}
soak 12 smoke
```

Cuando se autorice la ventana:

```bash
soak 28800 8h
# O bien, en una ventana separada:
soak 86400 24h
```

Son cuatro solicitudes por segundo planificado, una escritura cada diez segundos, máximo 10.000 eventos, SQLite limitada a 12 MiB, presupuesto de 24 MiB para archivos directos del estado y mínimo de espacio libre comprobado por el ensayo. El presupuesto no incluye el runtime instalado ni es un tope de RSS, CPU o espacio total. `nice` baja prioridad. Las credenciales efímeras del ensayo incluyen 15 minutos para preparar el arranque.

El informe JSON se publica al terminar. Desde otra terminal, `find "$run/tmp" -maxdepth 1 -type d -name 'sanvic-soak-*'` localiza la instancia efímera; usa `python3.12 -m sanvic.local_ops --state-dir "$estado" status` para supervisarla. Registra cambios de salud, reinicios, RSS y espacio libre. Detén con `Ctrl-C` en la terminal del ensayo si el host entra en presión sostenida, hay fallos de salud repetidos, el espacio libre cae por debajo del presupuesto o interfiere con el desarrollo. El ensayo termina la tanda admitida, para sus servicios y publica `termination: interrupted` con recuentos, integridad y limpieza; devuelve 1 porque no completó la duración. Si advierte que conservó el estado, usa esa ruta para ejecutar `python3.12 -m sanvic.local_ops --state-dir "$estado" stop` y registrar el diagnóstico.

El criterio de aceptación exige duración completa, cero ticks omitidos y reinicios, solo HTTP 200/201, 2.880/8.640 eventos respectivamente y coincidencia con el número de escrituras HTTP 201. Comprueba en el JSON `final_database.integrity_ok` (integridad y FK), `cleanup.ports_released` y cero `suspected_remaining_processes`. Un código de salida cero por sí solo no implica cumplir cobertura, disponibilidad o latencia. El ensayo breve obtuvo 46 lecturas/2 escrituras, integridad correcta y puertos liberados; las duraciones completas quedan sin ejecutar.

Verificación de parada en macOS ARM64: un SIGINT al grupo del ensayo tras observar `running` conservó el informe con tres lecturas HTTP 200 y una escritura HTTP 201. La parada tardó 1,14 s desde la señal; SQLite íntegra con esa fila, ambos puertos liberados y cero procesos observados remanentes. No se usó la demo instalada.
