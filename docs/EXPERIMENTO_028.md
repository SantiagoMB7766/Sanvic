# Experimento 028 — media ponderada estable al combinar presencia

8 de diciembre de 2026 · Santiago · #144.
Base: main `d2cd5e3d48d1f7a4f754675401ad49bfd6b49ca0`.

El merge anterior calculaba a + (b-a)*m/(n+m), con el cociente
calculado primero. Si m domina a n, ese cociente puede redondear a 1.
Con a=1e308, n=1, b=0 y m=2**54, el resultado anterior es cero,
aunque el oráculo racional sobre los valores binarios de entrada da
5,551115123125783e291. Es un caso matemático extremo, no una duración
observada de un vídeo. El cambio ancla la media en el grupo de mayor
peso: el cociente de actualización queda como máximo en 0,5. Si el
acumulador está vacío, copia la media. Conserva los conteos y máximos,
no modifica el esquema ni las unidades y mantiene O(1) en grupos.
No demuestra redondeo correcto universal ni elimina toda pérdida
de precisión para cantidades arbitrariamente pequeñas.

## Validación local

CPython 3.13.5, Linux x86_64/glibc 2.41. Se ejecutaron 15 pruebas pytest
aisladas sobre la transcripción del bloque aritmético (0,08 s), no un
checkout de producción: nueve combinaciones de retraso/grupo desigual,
cinco casos frontera y 2000 comparaciones aleatorias de pesos y medias
contra Fraction. La fórmula nueva queda dentro del intervalo de entrada
en esos casos; tolerancia relativa 2e-15. Nueve regresiones nuevas en
test_presence.py ejercitan la API real mediante duplicación de resúmenes
hipotéticos disjuntos, sin afirmar procesamiento de 2**63 sesiones.
CI del commit publicado pendiente; git ls-remote sigue bloqueado por DNS.

## Coste medido

Siete repeticiones alternando orden, 100000 llamadas por variante,
CPU de proceso; calentamiento antes de cada medición. Datos de entrada
preconstruidos. 1000 casos ordinarios (medias 0–5, pesos 1–999) y
1000 extremos (dos órdenes del contraejemplo). Se mide solo el cálculo
aritmético, no merge completo, captura o inferencia.

| Escenario | CPU anterior | CPU nueva | Error relativo máximo antes | Después |
| --- | ---: | ---: | ---: | ---: |
| Ordinario | 77,38 ns | 101,82 ns | 6,65e-16 | 2,19e-16 |
| Extremo | 134,78 ns | 155,18 ns | 1 | 0 |

La CPU aumenta 24,44 ns en el caso ordinario y 20,40 ns en el extremo.
Se acepta este coste para evitar un resultado numéricamente incorrecto.
No se afirma aceleración, ahorro de RSS, energía, almacenamiento o calidad
de detección. El error relativo se refiere a estas entradas y al oráculo
racional; no es una métrica de precisión de modelos o eventos.

Reproducción: `python docs/experiments/028-presence-weighted-mean.py`.
[Datos crudos](experiments/028-presence-weighted-mean-results.json).
No se modifica el plan santiago-mvp-v1 ni se reabren #50/#51/#52.
