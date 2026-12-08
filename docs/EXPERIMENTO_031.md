# Experimento 031 — validación lineal de inclusión de cobertura

8 de diciembre de 2026 · Santiago · #48/#141.
Base de la propuesta: PR #141, `d09fe88a45920020b3bbcc1c1d3dba882040b27f`.
La rama deriva de la de Miguel, no de main, para entregar un parche aislado.
No modifica el contrato temporal aprobado, unidades, umbrales, política de
censura, formatos, ni productores/consumidores.

El validador CoverageReport ya comprueba que las listas de captura e
inferencia son positivas, ordenadas y no solapadas. El algoritmo anterior
volvía a recorrer todos los intervalos de captura desde el comienzo por
cada intervalo de inferencia. El nuevo índice monotónico descarta un
intervalo cuando su extremo derecho no supera el extremo izquierdo del
intervalo de inferencia actual. Ningún intervalo descartado puede contener
ese intervalo ni uno posterior. Solo el primer intervalo no descartado
puede contenerlo: si comienza demasiado tarde, los siguientes también;
si acaba demasiado pronto, los siguientes empiezan después del inicio
buscado. Se conserva el requisito de estar dentro de UN intervalo de
captura, incluso si hay dos intervalos contiguos. El recorrido pasa de
O(n*m) a O(n+m) con O(1) espacio auxiliar; no elimina el almacenamiento
de intervalos ni la ordenación previa del informe.

## Evidencia local y reproducción

CPython 3.13.5, Linux x86_64/glibc 2.41. Script de comparación aislado
con una dataclass equivalente en campos a Interval; ambos bloques se
transcriben con retorno booleano en vez de lanzar TemporalError.
10.000 comparaciones deterministas con casos válidos, inválidos y vacíos,
todas iguales. CPU de proceso; 7 pares alternos, calentamiento, 100
llamadas por repetición para 10/100 intervalos y rechazo temprano,
10 para 1000 coincidencias y 1000 para inferencia vacía.
Entradas preconstruidas; pico tracemalloc por llamada separada.

| Captura/inferencia | CPU anterior (µs) | CPU nueva (µs) | Pico trazado anterior (B) | Nuevo (B) |
| --- | ---: | ---: | ---: | ---: |
| 10/10 | 3,934 | 1,541 | 504 | 48 |
| 100/100 | 214,140 | 15,326 | 504 | 48 |
| 1000/1000 | 20318,874 | 164,516 | 504 | 112 |
| 1000/1, rechazo al principio | 28,085 | 0,174 | 504 | 76 |
| 1000/0 | 0,048 | 0,042 | 88 | 48 |

En 1000 coincidencias, 99,19% menos CPU mediana del bloque; en 100,
92,84%. Los rangos de CPU no se solapan para los casos no vacíos de
este ensayo; sí para el vacío. No se incluyen validación inicial,
construcción/ordenación de informes, captura, inferencia, almacenamiento
ni E/S. No se afirma ahorro equivalente del sistema, RSS o energía.
La memoria de las listas de sesión permanece O(n+m).

13 regresiones añadidas a tests/test_temporal.py para intervalos exactos,
contiguos, huecos, límites, múltiples inferencias y 1000 tramos.
No se ejecutaron localmente los tests originales completos de temporal.py
ni la suite del repositorio con lock; CI de esta rama debe verificarse.
No se activan cámaras ni se completa I01, O02 ni otro criterio del MVP.

Reproducir: `python docs/experiments/031-temporal-linear-coverage.py`.
[Datos crudos](experiments/031-temporal-linear-coverage-results.json).
