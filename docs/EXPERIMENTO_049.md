# Experimento 049 — coste de asociación visual a dos resoluciones

Diagnóstico offline exploratorio, 2026-12-10, base `0dcf55f75be1fc0a814fe2cb7c003d019f59de14`.
No es evaluación independiente, corpus admitido ni decisión de despliegue. Los medios y referencias privadas se conservan fuera de Git. No se publican rutas, nombres, hashes de datos, imágenes, coordenadas ni predicciones individuales.

## Admisión técnica y método

Un único clip real de un objeto inanimado estático, sin pista de audio. Revisión visual inicial de ocho muestras repartidas a lo largo del clip; no es una anotación exhaustiva independiente. No se analizó audio ni se ejecutaron modelos en el resto del material privado, que requiere revisión de admisibilidad. Para el clip ensayado, FFprobe reporta 494 paquetes de vídeo y 489 no marcados para descarte. La secuencia de PTS no descartados ordenados coincide exactamente con los 489 best_effort_timestamp de fotogramas decodificados; diferencia explicada por cinco paquetes descartados, no por una pérdida demostrada de cinco observaciones. Intervalos positivos de 41,67–43,33 ms. No modificar la política conservadora de diagnóstico de captura ni generalizar esta equivalencia a otros archivos.

Se usa una reconstrucción local byte a byte de `sanvic/offline_association.py` de la base, cuyo blob Git coincide (`22f151d504213e075d5f01f480137fdfdb737273`). El tipo ObservationRef y MAX_NS se reprodujeron localmente para esta prueba focal, sin checkout completo (DNS local no resuelve github.com). CPython 3.13.5, x86_64, OpenCV 4.13.0, NumPy 2.3.5, un hilo OpenCV y OpenCL desactivado; no es el lock del repositorio. FFmpeg decodifica solo vídeo, aplica orientación y escala a 144 × 256 BGR uint8, sin remuestreo temporal. Se reduce ese mismo frame a 72 × 128 con INTER_AREA. Cada ejecución comprueba 489 frames de salida y la secuencia temporal de referencia verificada. Sin guardar frames; tiempos exactos derivados de PTS/time_base.

Inicialización manual de la caja del objeto, proporcional entre resoluciones (redondeo a píxeles). Parámetros de laboratorio: radios de búsqueda 10/5, de separación espacial 2/1, max_error 0,02, min_separation 0,005, min_texture 0,03, max_gap_ns 100.000.000. Scene_valid=True como condición experimental de la escena, no predicción del sistema. No ejecutar clasificador de cruces. Dos pasadas completas, dos asociaciones por frame y orden A/B alternado por índice e invertido entre pasadas. Cronómetro perf_counter_ns alrededor de update, no incluye lectura, redimensionamiento ni construcción de referencias. La mediana separada de INTER_AREA se registra para no ocultar su coste. Las coordenadas normalizadas del centro se comparan respecto al centro inicial; el máximo es desplazamiento estimado, no error respecto a una referencia por frame ni movimiento físico.

## Resultados

| Resolución | Repetición | Actualizaciones aceptadas/intentos | Mediana update (ms) | p95 update (ms) | Máximo desplazamiento normalizado del centro (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 144 × 256 | 1 | 488/488 | 0,276297 | 0,431344 | 1,709871 |
| 144 × 256 | 2 | 488/488 | 0,252658 | 0,435459 | 1,709871 |
| 72 × 128 | 1 | 488/488 | 0,126913 | 0,284762 | 2,090555 |
| 72 × 128 | 2 | 488/488 | 0,133061 | 0,285969 | 2,090555 |

Ninguna pérdida terminal en el ensayo. Media de las dos medianas de update: 0,264477 → 0,129987 ms (−50,85%). INTER_AREA añade medianas separadas de 0,049734 y 0,048842 ms; no sumar medianas como si fueran medición extremo a extremo. BGR de trabajo: 110.592 → 27.648 bytes por frame (−75% de payload, no RSS). El desplazamiento normalizado máximo aumenta de 1,71% a 2,09%. Ambas configuraciones mantienen hipótesis de caja pero no prueban identidad ni exactitud. Repetir el mismo clip no crea dos grupos independientes.

## Decisión

Mantener parámetros y resolución de producción intactos. La resolución reducida es un candidato a explorar, no una recomendación operativa. Medir con trayectorias autorizadas, referencias independientes, objetos pequeños, escala/rotación, distractores, oclusión, entrada/salida de campo y huecos. Comparar omisiones, geometría, cobertura, latencia completa y RSS en procesos aislados sobre el hardware objetivo; no inferir energía a partir de tiempos. No reducir la cadencia si se pierde evidencia temporal; no inferir cruces por asociación aparente. El decodificador aún procesa la entrada original, por lo que la reducción de payload de trabajo no demuestra menor coste de decodificación.

No se ejecutaron pesos neuronales, suite completa, lock, Ruff ni auditoría local; solo diagnóstico focal anterior. La CI de la PR documental se comprueba por separado. Sin nuevos criterios del MVP: T02/O01/O02/C03–C05 siguen pendientes. No modificar contrato, productor ni defaults.
