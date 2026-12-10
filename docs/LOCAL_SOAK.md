# Ensayo prolongado local

Desde el checkout, con una instalación sintética nueva y detenida para prestar el runtime:

```bash
python3.12 -m sanvic.local_ops.soak --runtime-state "$instalacion" \
  --seconds 600 --concurrency 4 --profile variable --max-mib 24 --output "$informe_nuevo"
```

La herramienta prepara configuración, puertos y credenciales nuevos y una SQLite vacía. No utiliza datos de la instalación prestada. Admite `--seconds 3600`, `28800` y `86400` para ensayos futuros y `--profile constant` para una sola intensidad. La carga es de circuito cerrado en tandas de hasta ocho trabajadores; lanza una tanda por segundo, omite tandas retrasadas sin acumularlas y usa un cupo de la tanda para la escritura cada diez segundos. El perfil variable alterna 30 s de concurrencia uno con 30 s de la concurrencia configurada. Las lecturas pasan por la consola; las altas, por el backend. No se inyectan fallos durante la carga. Los timeouts se contabilizan, sin reenviar escrituras.

El informe v1 incluye distribución de estados por tipo de petición, percentiles con resolución de 1 ms (incluidos errores), y series de RSS/CPU por rol, espacio y estado de SQLite cada 30 segundos. `restart_count` registra los intentos del supervisor; por sí solo no acredita una recuperación exitosa: contrástalo con `phase` y salud HTTP. El espacio se comprueba por tanda incluyendo los auxiliares que existan al medir; el archivo principal tiene un límite menor. El presupuesto no es una cuota a nivel del sistema de archivos. Tras parar, se verifica que ambos puertos queden libres, si quedan PIDs observados justo antes de parar y la integridad SQLite más claves foráneas. Una sospecha conserva el directorio desechable para investigar. No se recorren los procesos ajenos.

El RSS puede subir por calentamiento, caché y actividades concurrentes, y las páginas compartidas pueden aparecer en varios procesos. Compara muestras de una carga equivalente y repeticiones largas antes de inferir una fuga. No se mide energía ni rendimiento de inferencia.

En macOS y Linux la duración y las tandas se gobiernan por un reloj
monotónico que incluye la suspensión (`CLOCK_MONOTONIC_RAW` y
`CLOCK_BOOTTIME`, respectivamente). Una suspensión puede dejar tandas
omitidas; no se recuperan al reanudar. Las credenciales conservan su
caducidad de reloj civil y su vigencia de duración más 900 s. Si no queda
ventana suficiente para otra tanda, el informe indica
`credentials_unavailable`. Ese límite se comprueba al admitir la tanda y
otra vez en cada trabajador justo antes de enviar, porque una suspensión
puede ocurrir después de la admisión: las operaciones no enviadas se
cuentan en `omitted_operations` y la tanda se drena sin reintentos. Ante
un HTTP 401 se registra toda la tanda y termina con
`authentication_failed`; si en esa misma tanda coinciden un 401 y
operaciones omitidas por vigencia, prevalece el 401 porque es evidencia
del servidor. Ambas salidas conservan el informe y devuelven un código
distinto de cero. No hay renovación ni reintento automático.

`omitted_operations` es un campo aditivo dentro de `format: 1`: los
informes anteriores carecen de él y los consumidores deben tratarlo como
opcional (un mapa vacío cuando no hubo omisiones). No se ha modificado
ningún campo previo del informe.

## Ensayo de 24 horas — 10 de diciembre de 2026

[Evidencia agregada en #94](https://github.com/SantiagoMB7766/Sanvic/issues/94#issuecomment-7594294631).
`source.commit` y el checkout coincidieron en `7757ccd9dc77cbe87e390f3de03f49766716de35`.
Carga sintética constante de cuatro peticiones/s, con 316.890 éxitos,
28.704 HTTP 401, dos errores de transporte de lectura y una tanda omitida:
345.596 operaciones en total. Cero reinicios; 7.923 altas persistidas,
integridad SQLite correcta y limpieza verificada por el arnés.

El arnés anterior midió 86.400,06 s con un reloj que excluía suspensión
en macOS; entre creación y modificación del informe transcurrieron unos
99.318 s civiles y se observaron suspensiones en la ventana. La vigencia
de 87.300 s y el patrón de rechazo de lectura y escritura son coherentes
con caducidad; no hay trazas por petición para confirmarlo individualmente
ni para atribuir los dos fallos de transporte o la tanda omitida. Esta
campaña no acredita 24 h continuas sin errores. El informe original
se conserva fuera de Git.

## Ensayo inicial — 8 de diciembre de 2026

Apple M3, 16 GiB, macOS 27.2.1 ARM64, Python 3.12.15, Node 26.14.0 y SQLite 3.53.1. Una ejecución del comando anterior duró 600,06 s (21 observaciones de recursos), sin tandas omitidas. El informe local tiene SHA-256 `23a44cca1cea439a0e2be212a00eef4fad2dd6c2f97684849ed93f000e36738a`.

| Operación | HTTP correcto | Errores HTTP/transporte | p50 / p95 / p99, ms |
|---|---:|---:|---:|
| Lectura por proxy | 1.440 × 200 | 0 | 14 / 22 / 24 |
| Alta directa | 60 × 201 | 0 | 8 / 16 / 17 |

El backend registró RSS de 34.848–53.600 KiB, con 46.752 KiB al final y 7,89 s de CPU acumulada; el frontend, 84.928–124.224 KiB, 92.960 KiB al final y 3,06 s de CPU. Ninguna serie creció de forma monotónica; una ejecución breve no excluye fugas. Se conservaron los 60 eventos, SQLite terminó en 53.248 bytes con integridad y claves foráneas correctas, ambos puertos quedaron libres y no quedaron PIDs observados. No hubo reinicios durante esta carga; la recuperación ante fallo se verificó en el ciclo operativo por separado. Véanse los [ensayos de 1 h y 8 h y el procedimiento de 24 h](LOCAL_STABILITY_3600.md).
