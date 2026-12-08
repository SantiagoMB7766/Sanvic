# Experimento 027 — coincidencia exacta de cajas

8 de diciembre de 2026 · Santiago · #50/#137.
Base: bf2e70f4272723485cd3982878e2ec6fe95dba69, main 6c73ff9.
El evaluador agrupa por clase y filtra scores antes de emparejar. Si ambas
listas no vacías son iguales en el mismo orden, cada caja tiene una pareja
distinta con IoU=1, aun si hay duplicados o cajas subnormales. Existe un
emparejamiento de cardinalidad igual al tamaño de la lista, cota máxima
posible; basta devolver ese conteo. Solo se exponen conteos, no parejas.
Para cualquier otra entrada se conserva el algoritmo general, sin modificar
umbrales, clases, filtrado, omisiones, precisión/recall/F1 ni contratos.
El atajo es lineal en las listas ya construidas; evita el grafo cuadrático
en ese caso. No pretende resolver en tiempo lineal el problema general.

## Medición ejecutada

CPython 3.13.5, Linux x86_64/glibc 2.41, Xeon Platinum 8573C. Script
aislado con transcripción funcional de la aritmética IoU y matching
de producción, dataclass Box sin validación (entradas válidas
preconstruidas). No es un checkout/lock del repositorio. CPU de proceso,
7 pares de repeticiones alternando el orden, calentamiento por variante,
1000 llamadas para una caja y 30 para cada caso de 64; tracemalloc
en llamada separada. IoU 0,5. Conteos idénticos antes/después.

| Caso | CPU anterior (µs) | CPU nueva (µs) | Pico Python anterior (B) | Pico nuevo (B) |
| --- | ---: | ---: | ---: | ---: |
| 1 igual | 1,354 | 0,221 | 608 | 0 |
| 64 iguales, mismo orden | 557,097 | 7,416 | 8288 | 0 |
| 64 reordenadas | 544,594 | 553,808 | 8288 | 8288 |
| 64 desplazadas | 553,223 | 536,882 | 8288 | 8288 |
| 64 duplicadas iguales | 2120,247 | 6,918 | 40256 | 0 |

El pico cero significa ninguna asignación trazada adicional en ese bloque
y ensayo, no memoria cero. Para 64 iguales se reduce el tiempo mediano
98,7%; los casos reordenados y desplazados presentan intervalos
min–max solapados (variación mediana +1,7% y −3,0%, respectivamente).
No se afirma mejora de todos los frames ni de la inferencia.
No se midieron RSS, energía, almacenamiento o calidad representativa.
Las cajas artificiales repetidas son un caso límite, no datos de campo.

18 pruebas aisladas aprobadas localmente: cinco escenarios a dos umbrales,
cinco tamaños con duplicados subnormales y 300 casos pequeños con oráculo
exhaustivo de asignación (eligibilidad mediante el mismo IoU).
13 regresiones añadidas al repositorio para comprobar el atajo, filtrado
por clase/score, límites y fallback. La suite original conserva también
su oráculo geométrico racional; la CI de esta revisión debe validarse.
No se ejecutó el checkout completo, por DNS; no se declara nuevo criterio.

Reproducir: `python docs/experiments/027-equal-box-matching.py`.
[Datos crudos](experiments/027-equal-box-matching-results.json).
