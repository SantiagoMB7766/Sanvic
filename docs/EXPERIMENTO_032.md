# Experimento 032: reloj, cadencia y memoria del historial temporal

Laboratorio de [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48), dependiente de [#141](https://github.com/SantiagoMB7766/Sanvic/pull/141). Tres repeticiones por condición, Apple M3 (16 GiB), macOS 27.2.1 ARM64, CPython 3.12.15, OpenCV 4.14.0, lock del candidato `0ca82a5`. No requiere cámara, pesos ni archivos externos. Desde el checkout con las dependencias fijadas:

```bash
mkdir -p reports
.venv/bin/python docs/experiments/032-temporal-profile.py > reports/temporal-profile.json
```

La salida JSON conserva cada repetición. Tiempos enteros en ns, percentiles por rango más próximo superior y dispersión por desviación absoluta mediana. Se redondea una vez con las funciones del ADR 0034.

Para añadir el MKV VFR, pasar un **ejecutable local** de FFmpeg. Es una herramienta del laboratorio: el arnés no lo instala, descarga ni distribuye. El ensayo usó FFmpeg 7.1 ARM64, SHA-256 `6d175a4743ca50256e89a8cdd731100f9cee33bd79aeea46894d209410dc6617`.

```bash
.venv/bin/python docs/experiments/032-temporal-profile.py \
  --ffmpeg "$FFMPEG" > reports/temporal-profile-vfr.json
.venv/bin/python docs/experiments/032-temporal-memory.py > reports/temporal-memory.json
```

## Reloj y posición de archivo

- **Monotónico del host:** tres tandas de 10.001 lecturas inmediatas. Resolución declarada por Python: 42 ns tras redondeo. Mínimo observado 0, p50 42 ns, p95 42–83 ns, p99 83 ns, máximos 791–2.625 ns. La distribución incluye coste de llamada y planificación. No mide cadencia de captura ni error respecto a un reloj externo.
- **Archivo CFR:** tres AVI MJPG efímeros a 30 FPS, 300 fotogramas de 64 × 48 por archivo. `open_source` con FFmpeg entregó 300 posiciones reportadas y 0 estimadas por archivo; p50 de los incrementos 33.333.333 ns, p95/p99 33.333.334 ns, y error absoluto máximo 0 ns respecto a `round(index × 10⁹ / 30)` al par. Esto comprueba esa rejilla y ruta de conversión; la alternancia de 1 ns es aritmética. No acredita resolución efectiva de 1 ns, VFR, precisión de exposición ni otro backend.
- **Archivo VFR reportado:** tres MKV/FFV1 generados, de cuatro fotogramas de 64 × 48. FFmpeg `showinfo` cotejó los PTS del contenedor con el vector de Santiago `[0, 33, 83, 116]` ms sobre base de 1 ms. OpenCV/FFmpeg devolvió 4 reportadas y 0 estimadas en cada repetición, error de posición 0 ns, incrementos `[33, 50, 33]` ms. El valor FPS consultado fue 60; no reproduce esas posiciones. La resolución de 1 ms declarada para este perfil de laboratorio viene de la base verificada del archivo y las posiciones observadas, no de la magnitud expresada en ns. Es un vector corto de fidelidad, no una caracterización estadística del decodificador.
- **Fallback estimado:** misma lectura de píxeles, en sesión aparte, ocultando `CAP_PROP_POS_MSEC` y `CAP_PROP_FPS` de forma controlada. Resultado reproducido 3/3: 0 reportadas, 4 estimadas a `[0, 40, 80, 120]` ms. Coincide con la rejilla artificial de 25 FPS, pero tiene error máximo de **7 ms** frente a los PTS reales de este archivo. La rejilla declarada de 40 ms caracteriza el estimador, no la resolución del archivo original. La prueba no depende de encontrar incidentalmente un archivo con metadatos averiados.

## Jitter, omisiones y reinicio

Traza generada de 500 posiciones a 25 FPS, con jitter uniforme entero ±2 ms, semillas 0–2, un bloque de tres posiciones perdidas y dos omisiones aisladas (cinco posiciones en total). Se añade un empate con abstención. Cada ejecución conserva 496 observaciones, un empate y 494 incrementos positivos. El p95 de los incrementos es 42,718–42,882 ms, el p99 43,591–43,674 ms y el máximo 158,742–160,305 ms. Por sí solo, el p99 no identifica las pérdidas excepcionales. El retroceso solicita un reset; la sesión anterior queda censurada y la nueva, con un único punto, tiene cobertura cero.

| `max_gap_ns` experimental | Huecos cerrados | Cobertura de captura (s) | Inferencia simulada (s) |
|---:|---:|---:|---:|
| 40.000.000 | 250–257 | 9,161–9,416 | 1,816–2,011 |
| 80.000.000 | 2–3 | 19,640–19,720 | 3,873–3,886 |
| 84.000.000 | 1 | 19,799–19,802 | 3,873–3,886 |

Se declara inferencia simulada en uno de cada cinco índices si la posición anterior llegó y el intervalo está cubierto. El intervalo refleja el protocolo del ensayo, no duración de cómputo ni detección. Un umbral de 40 ms parte centenares de observaciones consecutivas por jitter; 84 ms ya no marca las omisiones aisladas como hueco temporal, aunque los cinco índices ausentes se conservan en el denominador de origen. Cuando el perfil futuro necesite distinguir esas omisiones, conservar los indicadores explícitos de pérdida además del umbral de silencio. Para esta traza sí hay separación entre los incrementos consecutivos (hasta 44 ms por construcción) y los afectados por pérdida (desde 76 ms); la separación de un perfil real queda por medir.

El vector exacto de Santiago también se ejecuta en `SessionTimeline` con umbral experimental de 100.000.000 ns: igualdad no corta, `+1 ns` abre un hueco de **100.000.001 ns**. Se midieron **235.000.000 ns de captura**, **80.000.000 ns de inferencia explícita**, un empate, una omisión de fuente etiquetada en el índice 6, estados de admisión/fallo/abstención separados y cola censurada por reset. La sesión nueva tiene cobertura cero con una única observación.

## Coste del historial completo

Misma traza adversa que la referencia de `INFRASTRUCTURE_READINESS.md`: por cada `k`, dos observaciones `(4k, 2k)` y `(4k+1, 2k+1)`, inferencia `[4k, 4k+1)`, umbral de 2 ns y cierre `cancelled`. Se comprueba que cada informe retiene `n` intervalos de captura, `n` de inferencia, `n` huecos incluida la cola censurada y exactamente `n` ns por tipo de cobertura. `tracemalloc` mide antes del cierre, con informe y línea retenidos, y el pico tras reiniciar el contador antes de cerrar. La CPU del cierre se mide aparte, sin trazado.

| `n` | Antes (B) | Retenido tras cierre (B) | Pico (B) | CPU de cierre `c7e8037` → `0ca82a5`, mediana [mín–máx] (ms) |
|---:|---:|---:|---:|---:|
| 1.000 | 277.096 | 413.672 | 438.836 | 0,335 [0,327–0,396] → 0,333 [0,322–0,381] |
| 10.000 | 2.810.056 | 3.162.688 | 4.416.116 | 7,382 [4,157–7,479] → 7,153 [4,099–7,340] |
| 100.000 | 27.997.400 | 30.510.032 | 43.999.268 | 45,526 [44,595–63,381] → 44,606 [44,481–60,549] |

Las tres columnas de bytes coinciden entre los dos SHA con este script: se ejecutó el mismo código temporal. La referencia previa registró 31.195.352 B antes y 47.197.220 B de pico con otro arnés; la diferencia no se atribuye a un ahorro de código. Estas cifras son asignaciones Python, no RSS ni memoria auxiliar aislada.

La [propuesta de Santiago](https://github.com/SantiagoMB7766/Sanvic/pull/141#issuecomment-7527773371) cambia la validación de la partición de captura por un recorrido lineal sin copia. Su comparación aislada a 100.000 intervalos por secuencia midió 13.601.072 → 188 B auxiliares y 26,737 → 27,086 ms de CPU. Es una candidata para después de #141: requerir equivalencia del módulo completo con errores, empates y censura, medir el cierre completo y preservar el historial. No resuelve la retención O(n) ni el presupuesto de RAM de sesiones largas.

### Comparación del cierre completo

El arnés de memoria sustituye **solo dentro de un proceso de ensayo** el bloque de validación de partición por el recorrido de Santiago; el resto de `CoverageReport` y `SessionTimeline` son los del checkout. Compara los informes completos con igualdad de dataclasses, incluido un historial de 100.000 spans por componente, empates, recuentos de abstenciones/omisiones/errores y reset con censura. Se cotejan además rechazos por solape, huecos, extremos inválidos e inferencia fuera de captura, y 1.000 combinaciones deterministas de secuencias incompletas: **1.008 comparaciones coincidentes**. No se modifica la implementación de producción.

Tres procesos nuevos por variante y tamaño en Apple M3/macOS 27.2.1/CPython 3.12.15, alternando el orden de las parejas. CPU y reloj se miden con trazado desactivado; la memoria Python se mide en otra pasada con línea e informe retenidos. RSS instantáneo se obtiene con `ps`; el máximo es el de todo el proceso al salir de `close`, no una muestra exclusivamente bajo el validador. Medianas; MB decimales. Los JSON incluyen los rangos de cada magnitud.

| Intervalos por componente | Auxiliar Python de partición (B) | CPU cierre (ms) | Reloj cierre (ms) | Pico Python cierre (MB) | RSS máximo al cerrar (MB) |
|---:|---:|---:|---:|---:|---:|
| 1.000 | 136.856 → 204 | 0,926 → 0,445 | 0,924 → 0,442 | 0,439 → 0,366 | 29,311 → 29,164 |
| 10.000 | 1.365.176 → 204 | 4,101 → 4,095 | 4,098 → 4,092 | 4,416 → 3,691 | 33,735 → 32,670 |
| 100.000 | 13.600.984 → 204 | 46,541 → 43,843 | 46,577 → 43,933 | 44,000 → 36,798 | 77,152 → 68,043 |

Con 100.000, se midieron 27,998 MB Python antes del cierre en ambas variantes; después se retuvieron **30,510 MB Python en ambas**, y el RSS retenido pasó de **67,715 a 63,537 MB**. El rango CPU fue 45,986–49,316 ms actual frente a 43,557–52,407 ms candidato: no hay evidencia sólida de aceleración en el caso grande. El descenso del pico es compatible con eliminar la copia transitoria; el historial y otras materializaciones del informe siguen creciendo con el número de intervalos.

### Reproducción independiente en Linux

[Run 48169640812 de Santiago](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48169640812), candidato `d88d60b`, Linux x86_64, CPython 3.12.16, OpenCV 4.14 y FFmpeg 8.0.1. Confirmó los PTS VFR en las tres repeticiones, el error máximo de fallback de 7 ms, la cobertura 235/80 ms y las 1.008 equivalencias. A 100.000 spans por componente coincidieron el pico auxiliar (13.600.984 → 204 B), el pico Python de cierre (43.999.516 → 36.797.960 B) y los bytes Python retenidos (30.510.280 → 30.510.048 B). CPU mediana de cierre: 86,951 → 80,943 ms. El RSS máximo del proceso fue 91.316.224 B en ambas variantes; ya se había alcanzado antes del cierre. La reducción del pico Python es reproducible en ambos entornos; la del RSS máximo solo se observó en el ensayo macOS.

## Propuesta técnica para revisión

Para cada plataforma/perfil, acordar la fuente y el significado de `resolution_ns`, medir por separado granularidad del reloj, variación entre observaciones y error respecto a una referencia si existe. Para `max_gap_ns`, cruzar distribuciones etiquetadas de intervalos sanos y pérdidas, registrar huecos falsos y pérdidas absorbidas, y verificar empates, censura y reset sin mezclar bases ni sesiones. Si ambas distribuciones se solapan, explicitar qué casos se censuran y preservar las pérdidas declaradas. Los datos de este ensayo sirven para comparar métodos; ningún valor de la tabla pasa a ser un default operativo.

Para aceptar un perfil reportado, exigir cotejo contra PTS explícitos y contabilizar por separado cualquier posición estimada. Para el perfil estimado, declarar el origen de la rejilla y medir también el error frente a PTS cuando estén disponibles: coincidir con la rejilla no prueba fidelidad temporal. Para adoptar el recorrido, exigir reproducción independiente, igualdad de informes y errores, y comparar CPU/pico/RSS sobre el mismo arnés. El presupuesto total se debe fijar por tamaño de historial de cada perfil; reducir un temporal no autoriza truncar información.
