# Diagnóstico de memoria/CPU para concurrencia r3 (DIAG-M-R3-MEM-20261209)

**Estado:** diseño aceptado por Santiago ([#48 comentario 7555658309](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7555658309)), implementación en curso.
**Base:** main `80efc41ff6fb076023fc9e3a6890575e3630fd86`
**Rama:** `test/48-miguel-r3-memory-diag` (desde main, nunca desde #176)
**Ejecución:** solo CI hospedada (`ubuntu-24.04`, x86_64, CPython 3.12.16, lock exacto)

## Objetivo

Descomponer el coste fijo de memoria y CPU del candidato r3 (`spawn` + OpenCV + modelo ONNX) midiendo en **ambos procesos** (padre e hijo) por **fase**, y comparar cuatro metodologías de agregación:

1. **Suma de picos RSS** (actual, no simultánea): `VmHWM(padre) + VmHWM(hijo)`
2. **RSS simultáneo**: `VmRSS(padre) + VmRSS(hijo)` en el mismo instante
3. **Suma PSS**: `PSS(padre) + PSS(hijo)` (reparte páginas compartidas)
4. **Suma USS**: `Private_Clean + Private_Dirty (+ Private_Hugetlb)` de ambos (excluye compartidas)

No es criterio de aceptación de r3; **no modifica** el presupuesto +64 MiB, no autoriza +128 MiB, no cambia runtime/defaults/contratos, no interfiere con la campaña de 24 h.

## Escenas y parámetros (idénticos a r3)

| Escena | Frames | Resolución | Tamaño frame | Pool slots (6) | Pico BGR propio declarado |
|--------|--------|------------|--------------|----------------|---------------------------|
| STOP   | 100    | 640×640×3  | 1.228.800 B  | 7.372.800 B    | 9.830.400 B               |
| Rectángulo | 100 | 640×360×3  | 691.200 B    | 4.147.200 B    | 5.529.600 B               |

- FPS: 25, duración: 4 s
- Modelo: YOLOX-S OpenCV Zoo, 35.858.002 B, SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`
- Entrada 640×640, score 0.4, NMS 0.5, IoU eval 0.5, max 50 objetos
- CPU: 1 hilo solicitado y verificado, OpenCL desactivado
- Tres repeticiones por condición y variante

## Variantes de hijo (descomposición del coste fijo)

| Variante | Qué mide |
|----------|----------|
| `spawn_bare` | Solo `fork`/`spawn` + intérprete vacío |
| `imports_only` | + `import numpy`, `import cv2`, config 1 hilo |
| `imports_model` | + lectura bytes modelo + `readNetFromONNX` |
| `full_candidate` | Candidato completo: slots + 100 frames + 100 inferencias |
| `parent_with_model` | Padre: misma carga de modelo (para comparar) |

## Fases medidas (padre e hijo)

1. `pre_spawn` — antes de `fork`/`spawn`
2. `post_spawn` / `spawn_bare` / `imports_only` / `imports_model` — tras inicialización del hijo
3. `model_load` — padre tras cargar modelo (variante `parent_with_model`)
4. `frame_25`, `frame_50`, `frame_75`, `frame_100` — hitos de ofertas (25%, 50%, 75%, 100%)
5. `drain` — tras última oferta, antes de cierre
6. `post_close` — tras `waitpid` / recogida
7. `post_all` — final del padre

En cada fase, para **cada PID**:
- `/proc/<pid>/status`: `VmRSS`, `VmHWM` (KiB)
- `/proc/<pid>/smaps_rollup`: `Rss`, `Pss`, `Pss_Anon`, `Pss_File`, `Pss_Shmem`, `Private_Clean`, `Private_Dirty`, `Shared_Clean`, `Shared_Dirty`, `Private_Hugetlb` (KiB; `null` si no disponible)
- `/proc/<pid>/stat`: `utime`, `stime`, `cutime`, `cstime` (ticks; CLK_TCK documentado)

## Métricas CPU

- **CPU por forward completado**: diferencia de `utime+stime` antes/después de cada `forward()`, separado padre/hijo; mediana e IQR por forward; coste de arranque (imports + carga modelo) reportado aparte.
- **Coste de instrumentación/supervisor**: muestreo `smaps_rollup` y `stat` medido por separado.
- **CPU total**: `utime+stime+cutime+cstime` del padre + hijo al cierre.

## IPC y memoria compartida

- Bytes IPC declarados (tamaño de mensajes JSON por frame)
- Memoria compartida anónima (`Pss_Shmem`, `Shared_*`) y file-backed (`Pss_File`) desde `smaps_rollup`

## Salida

Artefacto JSON en `docs/experiments/concurrency_r3_memory_diag.json` con:

```json
{
  "metadata": { ... },
  "measurements": {
    "stop": {
      "spawn_bare": { "phases": [...], "attribution": {...} },
      "imports_only": { ... },
      "imports_model": { ... },
      "full_candidate": { ... },
      "parent_with_model": { ... }
    },
    "rectangle": { ... }
  }
}
```

Tabla de atribución por fase con comparación explícita de las cuatro lecturas (suma de picos, RSS simultáneo, PSS, USS), incertidumbre de tres repeticiones (min/mean/max).

## Criterio del diagnóstico

**Completitud y reproducibilidad del artefacto**, no aprobación de r3. Sus resultados solo informan una futura decisión bilateral de metodología; no reabren presupuestos ni autorizan cambios de runtime.

## Reservas y coordinación

- **RES-M-R3-DIAG-20261209** activa: rutas `docs/experiments/concurrency_r3_memory_diag.py`, `.github/workflows/miguel-concurrency-r3-memory-diag.yml`, `docs/CONCURRENCY_R3_MEMORY_DIAG.md`, `tests/test_concurrency_r3_memory_diag.py`
- No edita `sanvic/` runtime, #176, campaña de 24 h
- Sin merge; PR de diagnóstico separado si procede