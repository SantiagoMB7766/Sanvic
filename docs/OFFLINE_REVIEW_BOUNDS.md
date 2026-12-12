# Cotas exactas de revisión parcial

12/12/2026 · R2 · base 123f6243 · RES-S-REVIEW-BOUNDS-20261212

Utilidad estadística genérica para un atributo binario de una población finita
declarada. No modifica criterios, modelos, productor ni procedimientos de
validación física. No calcula una probabilidad de eventos futuros.

## Definición y condiciones

Cada grupo disjunto y exhaustivo aporta p positivos revisados, n negativos
revisados y u elementos pendientes, con N=p+n+u>0. Los conteos de revisión
deben ser correctos para el atributo y la población declarados; el llamante
es responsable de su procedencia, unicidad y exhaustividad. Los pendientes
no se imputan y no se supone que los revisados sean representativos.

Para un grupo, los extremos alcanzables de la proporción son p/N y
(p+u)/N: basta completar todos los pendientes como negativos o positivos,
respectivamente. Para micro, sumar primero p, n y u entre grupos. Para
macro, promediar los extremos individuales con peso 1/G por grupo.
Ambos extremos son simultáneamente alcanzables. No son intervalos de
confianza. La proporción entre revisados se devuelve separada y es
indefinida cuando no hay revisados.

`summarize_review_bounds(dict[str, ReviewCounts])` utiliza Fraction de
la biblioteca estándar, sin pérdida por redondeo, sin nuevas dependencias,
hasta 128 grupos y hasta un millón de elementos por grupo. Rechaza
conteos negativos, booleanos, no enteros y grupos vacíos. Recorre una sola
vez los G grupos con acumuladores, sin enumerar completados ni almacenar
observaciones individuales. El coste aritmético depende también del tamaño
de los enteros de las fracciones, especialmente los denominadores macro.

Ejemplo generado: grupos (1,0,0) y (0,1,8). Micro [1/10,9/10],
macro [1/2,17/18]; cobertura 1/5 y proporción entre revisados 1/2.

## Evidencia local

Python 3.13.5 en Linux, 18/18 pruebas focales en 0,09 s, compileall.
361 pares de grupos de hasta tres elementos; 1.681 completados binarios
enumerados y extremos micro/macro idénticos al oráculo. Se comprueban
entradas inválidas, ausencia de revisión, revisión completa, orden,
grupos desiguales y límite de tamaño con conteos agregados.

Comparación aislada con enumeración de todas las parejas de conteos
pendientes positivos (no es un algoritmo anterior de producción).
Dos grupos sintéticos (5,3,k) y (1,8,k). Siete bloques alternos por
variante, una ejecución del oráculo y 1.000 del cálculo directo por
bloque; mediana CPU por llamada en ms, igualdad exacta de extremos
antes de medir:

| k | Completados de conteos | Oráculo | Cálculo directo |
|---:|---:|---:|---:|
| 10 | 121 | 0.459123 | 0.008014 |
| 30 | 961 | 3.702182 | 0.008216 |
| 100 | 10201 | 39.001807 | 0.008138 |

El oráculo recorre i=0..k, j=0..k; para cada par calcula con Fraction
(6+i+j)/(17+2*k) y ((5+i)/(8+k)+(1+j)/(9+k))/2 y toma mínimos y
máximos. La medición solo compara métodos matemáticos, no inferencia,
RAM, energía ni rendimiento de Sanvic. No hay mejora atribuible a un
runtime existente.

Blobs locales cotejados: código 5b226b72362f861d165035a71b359d5993cf5fe0,
pruebas 81c0e3be6b713a4b9edace49f3e81aef728211a0.
Git directo falla por DNS; no se ejecutó suite integral, lock, Ruff,
CLI o auditoría local. CI requerida. Sin nueva evidencia física ni
acceso a datos privados. T02–T04 pendientes; 8/25 sin cambios.
