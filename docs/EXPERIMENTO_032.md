# Experimento 032: reloj, cadencia y memoria del historial temporal

Laboratorio de [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48), dependiente de [#141](https://github.com/SantiagoMB7766/Sanvic/pull/141). Tres repeticiones por condición, Apple M3 (16 GiB), macOS 27.2.1 ARM64, CPython 3.12.15, OpenCV 4.14.0, lock del candidato `0ca82a5`. No requiere cámara, pesos ni archivos externos. Desde el checkout con las dependencias fijadas:

```bash
mkdir -p reports
.venv/bin/python docs/experiments/032-temporal-profile.py > reports/temporal-profile.json
```

La salida JSON conserva cada repetición. Tiempos enteros en ns, percentiles por rango más próximo superior y dispersión por desviación absoluta mediana. Se redondea una vez con las funciones del ADR 0034.

## Reloj y posición de archivo

- **Monotónico del host:** tres tandas de 10.001 lecturas inmediatas. Resolución declarada por Python: 42 ns tras redondeo. Mínimo observado 0, p50 42 ns, p95 42–83 ns, p99 83 ns, máximos 791–2.625 ns. La distribución incluye coste de llamada y planificación. No mide cadencia de captura ni error respecto a un reloj externo.
- **Archivo CFR:** tres AVI MJPG efímeros a 30 FPS, 300 fotogramas de 64 × 48 por archivo. `open_source` con FFmpeg entregó 300 posiciones reportadas y 0 estimadas por archivo; p50 de los incrementos 33.333.333 ns, p95/p99 33.333.334 ns, y error absoluto máximo 0 ns respecto a `round(index × 10⁹ / 30)` al par. Esto comprueba esa rejilla y ruta de conversión; la alternancia de 1 ns es aritmética. No acredita resolución efectiva de 1 ns, VFR, precisión de exposición ni otro backend.

## Jitter, omisiones y reinicio

Traza generada de 500 posiciones a 25 FPS, con jitter uniforme entero ±2 ms, semillas 0–2, un bloque de tres posiciones perdidas y dos omisiones aisladas (cinco posiciones en total). Se añade un empate con abstención. Cada ejecución conserva 496 observaciones, un empate y 494 incrementos positivos. El p95 de los incrementos es 42,718–42,882 ms, el p99 43,591–43,674 ms y el máximo 158,742–160,305 ms. Por sí solo, el p99 no identifica las pérdidas excepcionales. El retroceso solicita un reset; la sesión anterior queda censurada y la nueva, con un único punto, tiene cobertura cero.

| `max_gap_ns` experimental | Huecos cerrados | Cobertura de captura (s) | Inferencia simulada (s) |
|---:|---:|---:|---:|
| 40.000.000 | 250–257 | 9,161–9,416 | 1,816–2,011 |
| 80.000.000 | 2–3 | 19,640–19,720 | 3,873–3,886 |
| 84.000.000 | 1 | 19,799–19,802 | 3,873–3,886 |

Se declara inferencia simulada en uno de cada cinco índices si la posición anterior llegó y el intervalo está cubierto. El intervalo refleja el protocolo del ensayo, no duración de cómputo ni detección. Un umbral de 40 ms parte centenares de observaciones consecutivas por jitter; 84 ms ya no marca las omisiones aisladas como hueco temporal, aunque los cinco índices ausentes se conservan en el denominador de origen. Cuando el perfil futuro necesite distinguir esas omisiones, conservar los indicadores explícitos de pérdida además del umbral de silencio. Para esta traza sí hay separación entre los incrementos consecutivos (hasta 44 ms por construcción) y los afectados por pérdida (desde 76 ms); la separación de un perfil real queda por medir.

## Coste del historial completo

Misma traza adversa que la referencia de `INFRASTRUCTURE_READINESS.md`: por cada `k`, dos observaciones `(4k, 2k)` y `(4k+1, 2k+1)`, inferencia `[4k, 4k+1)`, umbral de 2 ns y cierre `cancelled`. Se comprueba que cada informe retiene `n` intervalos de captura, `n` de inferencia, `n` huecos incluida la cola censurada y exactamente `n` ns por tipo de cobertura. `tracemalloc` mide antes del cierre, con informe y línea retenidos, y el pico tras reiniciar el contador antes de cerrar. La CPU del cierre se mide aparte, sin trazado.

| `n` | Antes (B) | Retenido tras cierre (B) | Pico (B) | CPU de cierre `c7e8037` → `0ca82a5`, mediana [mín–máx] (ms) |
|---:|---:|---:|---:|---:|
| 1.000 | 277.096 | 413.672 | 438.836 | 0,335 [0,327–0,396] → 0,333 [0,322–0,381] |
| 10.000 | 2.810.056 | 3.162.688 | 4.416.116 | 7,382 [4,157–7,479] → 7,153 [4,099–7,340] |
| 100.000 | 27.997.400 | 30.510.032 | 43.999.268 | 45,526 [44,595–63,381] → 44,606 [44,481–60,549] |

Las tres columnas de bytes coinciden entre los dos SHA con este script: se ejecutó el mismo código temporal. La referencia previa registró 31.195.352 B antes y 47.197.220 B de pico con otro arnés; la diferencia no se atribuye a un ahorro de código. Estas cifras son asignaciones Python, no RSS ni memoria auxiliar aislada.

La [propuesta de Santiago](https://github.com/SantiagoMB7766/Sanvic/pull/141#issuecomment-7527773371) cambia la validación de la partición de captura por un recorrido lineal sin copia. Su comparación aislada a 100.000 intervalos por secuencia midió 13.601.072 → 188 B auxiliares y 26,737 → 27,086 ms de CPU. Es una candidata para después de #141: requerir equivalencia del módulo completo con errores, empates y censura, medir el cierre completo y preservar el historial. No resuelve la retención O(n) ni el presupuesto de RAM de sesiones largas.

## Propuesta técnica para revisión

Para cada plataforma/perfil, acordar la fuente y el significado de `resolution_ns`, medir por separado granularidad del reloj, variación entre observaciones y error respecto a una referencia si existe. Para `max_gap_ns`, cruzar distribuciones etiquetadas de intervalos sanos y pérdidas, registrar huecos falsos y pérdidas absorbidas, y verificar empates, censura y reset sin mezclar bases ni sesiones. Si ambas distribuciones se solapan, explicitar qué casos se censuran y preservar las pérdidas declaradas. Los datos de este ensayo sirven para comparar métodos; ningún valor de la tabla pasa a ser un default operativo.
