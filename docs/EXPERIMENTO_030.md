# Experimento 030 — selección NanoDet por nivel

8 de diciembre de 2026 · Santiago · #146. Base `f102183847be4aae6098fba99f7a3e90cac595ae`.
NanoDet validaba las tres cabezas y concatenaba las matrices completas de
clases (3549 × 80) y regresión (3549 × 32) antes de extraer las candidatas.
Se calcula el máximo y argmax por cabeza, concatena solo los scores y las
etiquetas y conserva el ranking global estable. NumPy promociona los
scores a un tipo común antes de comparar el umbral, como antes. Se reúne
la regresión de las filas elegidas en float64 directamente en su posición
del ranking global. Se conserva el filtro de finitud de TODOS los
tensores, el rango de scores, control de logits seleccionados, DFL,
geometría, NMS, umbrales, formato y modelo por defecto.

## Medición y equivalencia

Se ejecutó localmente el script de bloques aislados, no un checkout
completo. CPython 3.13.5, NumPy 2.3.5, Linux x86_64/glibc 2.41.
Tensores artificiales de las formas del export, FP32 y semilla 30.
Umbral 0,4; top-k 300. Comparación exacta de índices, etiquetas, scores,
logits float64 y sus dtypes. Siete pares alternos de 100 llamadas,
calentamiento por variante, CPU de proceso; tracemalloc en llamada
separada, entradas preconstruidas. No se incluyen validación inicial,
DFL/NMS, inferencia, captura ni E/S. En el caso vacío el bloque medido
devuelve una matriz vacía para poder comparar las cuatro salidas.

| Escenario | CPU anterior (µs) | CPU nueva (µs) | Pico trazado anterior (B) | Pico nuevo (B) |
| --- | ---: | ---: | ---: | ---: |
| 0 candidatas | 235,674 | 191,987 | 1210108 | 93184 |
| 19 candidatas | 323,922 | 211,198 | 1638932 | 93184 |
| 300 candidatas | 606,459 | 506,261 | 1677148 | 186080 |

En 19 candidatas, reducción mediana de CPU del 34,8% y de pico trazado
del 94,3%; en 300, 16,5% y 88,9%, respectivamente. En el caso vacío
los intervalos de CPU se solapan; no se afirma aceleración concluyente
ahí. No es ahorro de RSS ni RAM nativa de todo Sanvic. No se midieron
energía, throughput real, latencia end-to-end o calidad neuronal.
No se cambian los datos, los pesos ni el punto operativo.

28 pruebas locales aisladas aprobadas (0,22 s): 27 combinaciones de
escenarios, dtypes (FP32, FP64 y mezcla FP16/32/64) y top-k; empate
global y memoria no contigua. Se añaden 30 casos al repositorio,
incluida comparación de detecciones completas con el bloque anterior
inyectado y preservación de buffers. Estas regresiones requieren CI
de la PR; no se declara ejecución local de la suite completa.

Reproducir: `python docs/experiments/030-nanodet-level-selection.py`.
[Datos crudos](experiments/030-nanodet-level-selection-results.json).
No completa O02: faltan modelos/datos/hardware representativos y
evaluación de calidad/coste en el flujo real.
