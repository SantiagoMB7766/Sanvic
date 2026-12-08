# Experimento 039 — barrido espacial offline

Candidato de mantenimiento de #161. El evaluador conserva la IoU anterior, el
umbral inclusivo, la cardinalidad máxima, el orden por (-IoU, índice) y las
omisiones; no cambia el detector, sus umbrales ni sus salidas.

Para n referencias y m predicciones, el cálculo directo examina n*m parejas.
El barrido ordena los extremos de una proyección (x; y si x es densa) y solo
enumera las k parejas con solapamiento positivo en esa proyección. Los finales
preceden a los inicios al empatar. Una caja disjunta en esa proyección tiene IoU
cero y no puede superar un umbral estrictamente positivo. El cálculo de cada
candidata restante es el mismo, incluso para cajas subnormales. Ordenar las
filas conserva exactamente las aristas y su orden.

Coste previo a ordenar las filas: O((n+m) log(n+m)+k), memoria auxiliar
O(n+m+e), donde e son las aristas elegibles. Si n*m < 4096 o ambas proyecciones
superan n*m/4 solapamientos, se utiliza la vía directa (con coste adicional
de ordenar hasta dos listas de extremos). No es una cota de todo el matching.

## Comprobación preliminar aislada

CPython 3.13.5, Linux, siete repeticiones alternando las funciones, mediana
de CPU en ms. Se reprodujo el código del barrido y la rama de IoU de escala
ordinaria de forma aislada (no un checkout del repositorio ni el lock).
240 grafos aleatorios de escala ordinaria coincidieron exactamente.

| Perfil | Cajas por lado | Directo (ms) | Barrido (ms) |
| --- | ---: | ---: | ---: |
| Franjas x | 32 | 0.152326 | 0.143613 |
| Franjas x | 100 | 1.270878 | 0.192807 |
| Franjas x | 500 | 31.522463 | 1.008808 |
| Franjas y | 500 | 45.774162 | 1.633626 |
| Denso | 100 | 6.304675 | 6.496009 |
| Denso | 500 | 168.785210 | 165.771455 |

Para reproducir el patrón de franjas, usar cajas con proyección
[i/(n+1), (i+0.6)/(n+1)] y dimensión perpendicular [0,1]; desplazar
las predicciones 0.1/(n+1) en el eje de la franja. Para denso, usar
Box(0,0,0.9+i/(10*n),0.9) y Box(0.01,0,0.9+i/(10*n),0.95).
Comparar las funciones privadas _direct_box_adjacency y _box_adjacency
con umbral 0.5, después de comprobar igualdad de las listas completas.
Medir process_time_ns alternando el orden en siete repeticiones.

## Regresiones del candidato

`python -m pytest -q tests/test_object_evaluation.py`

Incluye franjas x/y, empates, tangencias, duplicados, subnormales, fallback
denso y 40 grafos pseudoaleatorios contra referencia por parejas. La CI del
commit publicado debe ejecutarse antes de integrar. La prueba aislada no
acredita precisión real, ahorro de RSS/energía ni reducción de tiempo de
inferencia. No se completan criterios del MVP.
