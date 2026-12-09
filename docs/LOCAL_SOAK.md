# Ensayo prolongado local

Desde el checkout, con una instalación sintética nueva y detenida para prestar el runtime:

```bash
python3.12 -m sanvic.local_ops.soak --runtime-state "$instalacion" \
  --seconds 600 --concurrency 4 --profile variable --max-mib 24 --output "$informe_nuevo"
```

La herramienta prepara configuración, puertos y credenciales nuevos y una SQLite vacía. No utiliza datos de la instalación prestada. Admite `--seconds 3600`, `28800` y `86400` para ensayos futuros y `--profile constant` para una sola intensidad. La carga es de circuito cerrado en tandas de hasta ocho trabajadores; lanza una tanda por segundo, omite tandas retrasadas sin acumularlas y usa un cupo de la tanda para la escritura cada diez segundos. El perfil variable alterna 30 s de concurrencia uno con 30 s de la concurrencia configurada. Las lecturas pasan por la consola; las altas, por el backend. No se inyectan fallos durante la carga. Los timeouts se contabilizan, sin reenviar escrituras.

El informe v1 incluye distribución de estados por tipo de petición, percentiles con resolución de 1 ms (incluidos errores), y series de RSS/CPU por rol, espacio y estado de SQLite cada 30 segundos. `restart_count` registra los intentos del supervisor; por sí solo no acredita una recuperación exitosa: contrástalo con `phase` y salud HTTP. El espacio se comprueba por tanda incluyendo los auxiliares que existan al medir; el archivo principal tiene un límite menor. El presupuesto no es una cuota a nivel del sistema de archivos. Tras parar, se verifica que ambos puertos queden libres, si quedan PIDs observados justo antes de parar y la integridad SQLite más claves foráneas. Una sospecha conserva el directorio desechable para investigar. No se recorren los procesos ajenos.

El RSS puede subir por calentamiento, caché y actividades concurrentes, y las páginas compartidas pueden aparecer en varios procesos. Compara muestras de una carga equivalente y repeticiones largas antes de inferir una fuga. No se mide energía ni rendimiento de inferencia.

## Ensayo inicial — 8 de diciembre de 2026

Apple M3, 16 GiB, macOS 27.2.1 ARM64, Python 3.12.15, Node 26.14.0 y SQLite 3.53.1. Una ejecución del comando anterior duró 600,06 s (21 observaciones de recursos), sin tandas omitidas. El informe local tiene SHA-256 `23a44cca1cea439a0e2be212a00eef4fad2dd6c2f97684849ed93f000e36738a`.

| Operación | HTTP correcto | Errores HTTP/transporte | p50 / p95 / p99, ms |
|---|---:|---:|---:|
| Lectura por proxy | 1.440 × 200 | 0 | 14 / 22 / 24 |
| Alta directa | 60 × 201 | 0 | 8 / 16 / 17 |

El backend registró RSS de 34.848–53.600 KiB, con 46.752 KiB al final y 7,89 s de CPU acumulada; el frontend, 84.928–124.224 KiB, 92.960 KiB al final y 3,06 s de CPU. Ninguna serie creció de forma monotónica; una ejecución breve no excluye fugas. Se conservaron los 60 eventos, SQLite terminó en 53.248 bytes con integridad y claves foráneas correctas, ambos puertos quedaron libres y no quedaron PIDs observados. No hubo reinicios durante esta carga; la recuperación ante fallo se verificó en el ciclo operativo por separado. Véanse los [ensayos de 1 h y 8 h y el procedimiento de 24 h](LOCAL_STABILITY_3600.md).
