# Experimento 029 — evitar evaluadores temporales en revisiones vacías

8 de diciembre de 2026 · Santiago · #144/#145. Base main `d2cd5e3d48d1f7a4f754675401ad49bfd6b49ca0`.
Si A y B han anotado explícitamente cero cajas, no puede existir
discrepancia de clase o geometría entre ambas. Antes se creaba un
ObjectEvaluator temporal, se construía su resumen y se fusionaba con
el agregado. Ahora el agregado recibe directamente un frame vacío,
con el mismo incremento de reviewed_both, both_empty y
all_boxes_matched_frames. No se toca el camino de filas ausentes
ni de frames con cajas. Se conserva el conteo interno de frames,
clases, hashes, salida de discrepancias y esquema.

## Medición local

Python 3.13.5, Linux x86_64/glibc 2.41. Se ejecutó el script de
comparación con una transcripción funcional de ObjectEvaluator/Counts
para la ruta de frames vacíos (no un checkout completo: DNS bloqueado).
Los resultados del agregado y los contadores fueron iguales, incluidas
las métricas indefinidas. Cinco pytest aisladas aprobadas (0,10 s):
0, 1, 2, 1000 y 10000 frames. Dos regresiones añadidas a los tests del
repositorio verifican la CLI/API de cotejo con y sin informe, 20
frames comunes vacíos y tres omisiones (una por cada categoría).
CI de esas regresiones pendiente al publicar.

CPU de proceso: siete pares alternando orden, una llamada de
calentamiento por variante, 1000/10/1 llamadas por repetición según
tamaño. Pico tracemalloc en llamada separada. No se incluyen los
lectores JSONL, hashes, I/O, captura ni inferencia neuronal.

| Frames | CPU anterior por frame | CPU nueva | Pico Python anterior | Pico nuevo |
| --- | ---: | ---: | ---: | ---: |
| 1 | 5,196 µs | 2,652 µs | 1288 B | 696 B |
| 1000 | 3,298 µs | 0,771 µs | 1448 B | 856 B |
| 10000 | 3,368 µs | 0,786 µs | 1448 B | 856 B |

Para 10000 frames, reducción mediana de CPU del bloque 76,7% y del
pico Python 40,9%. Los rangos de CPU no se solapan en este ensayo.
No se afirma ahorro equivalente del cotejo completo, RSS, energía,
almacenamiento o precisión real. La prueba no aporta referencias
humanas reales, ni criterios nuevos del MVP.

Desde raíz del repositorio:
`PYTHONPATH=. python docs/experiments/029-empty-review.py`
(usa el ObjectEvaluator original, no la transcripción local).
[Datos crudos del ensayo](experiments/029-empty-review-results.json).
