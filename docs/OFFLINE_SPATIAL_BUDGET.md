# Evaluación espacial independiente de propuestas

12 de diciembre de 2026 · #51 · DEC-M-DETECTOR-TRAINING r2

## Protocolo previo al acceso a resultados privados

Para el corte de desarrollo visual14, comparar COCO, multiclase y genérico
sobre las mismas imágenes y grupos autorizados. Fijar primero versiones,
orden estable de las propuestas y desempates, preprocesado, grupos,
objetivos evaluables y protocolo de revisión. No acceder al test ni a las
768 reservas. Sin transferencia de material por GitHub. Separar Bottle,
objetivos conocidos y desconocidos cuando haya referencias revisadas.
Un desglose por subconjunto requiere tratar el resto como no adjudicado.
El corte de Miguel es exploratorio y conocido. No acredita independencia
del conjunto ni validación del modelo.

Para cada imagen del manifiesto, incluso las omitidas, ejecutar en memoria
`spatial_curve(targets, ranked, budgets=(1, 3), min_iou=.5)`. El contraste
principal es localización sin clase a tres propuestas por imagen e IoU
≥ 0,5. Repetir a 0,75 como diagnóstico de precisión espacial. Comparar por
grupo el número de aciertos y omisiones, sumar aciertos sobre objetivos
anotados y declarar el número de imágenes omitidas y las propuestas
efectivas. Denominador cero queda sin estimación. No inferir significación
de diferencias agregadas sin el pareado por grupos. Separar el coste de
inferencia y la clasificación DINOv2. Faltan exportaciones congeladas
autorizadas, revisión de referencias y desglose de coste para aplicarlo.

Las entradas son tuplas de hasta 256 Box xyxy normalizadas por lado,
ordenadas externamente por predicción. None indica ausencia de salida,
() una predicción vacía. Ambas conservan todas las omisiones. Con referencias
parciales, ignorados o dudas, las propuestas sin pareja quedan sin adjudicar.
Solo usar exhaustive=True si se ha revisado toda la imagen, incluidos los
fondos, sin zonas ignoradas. El módulo no certifica el manifiesto, el orden,
la separación, los derechos ni la exhaustividad. No calcula AP ni valida
clases. La [evaluación COCO](https://cocodataset.org/dataset/detection-eval.htm)
también distingue presupuestos y categorías, pero su protocolo es distinto.

## Cálculo y coste

Situamos las propuestas por orden de rango a la izquierda del grafo y los
objetivos a la derecha. Por el [teorema de Berge](https://www.math.lsu.edu/~bogdan/7410/handout.pdf#page=32),
si el prefijo anterior era máximo, una mejora al añadir una propuesta
requiere un camino aumentante que empiece en ella. El algoritmo existente
recorre las raíces en orden y nunca despareja una raíz anterior al aumentar.
Por inducción, basta contar las claves emparejadas de cada prefijo en una
sola solución. Las parejas concretas sí pueden cambiar. Un algoritmo que
reordene las raíces invalidaría esta propiedad incluso si el total fuera
máximo. Se comprueban los 4096 grafos 4×3 por enumeración de subconjuntos,
1600 conteos con cajas generadas y extremos densos y dispersos.

Para P propuestas consideradas, T objetivos, E aristas y K presupuestos,
un grafo y una resolución más O(P+K) para extraer conteos. Espacio
O(P+T+E+K). En la vía directa, como máximo PT cálculos de IoU en vez de
T por la suma de prefijos. El emparejamiento conserva el límite
O(P·(P+T+E)) y la ordenación de vecinos O(E log(T+1)).

CPU de proceso en µs por imagen, Linux x86_64, Python 3.12.16. Mediana
de nueve bloques alternos, rangos entre paréntesis. Referencia con
`len(_maximum_matching(_box_adjacency(targets, ranked[:k], .5)))` por k.
Mismas 64 imágenes generadas con Random(51), 12 objetivos seguidos de 32
propuestas por imagen, cada caja con x,y sucesivos randrange(8) divididos
por 10 y extremo opuesto (entero+3)/10. Igualdad exacta de 2496 conteos.
La medición incluye validación y filas en la variante nueva.

| Límites k | Referencia | Una resolución |
|---|---:|---:|
| 3 | 19,27 (18,66–21,52) | 20,85 (20,30–22,30) |
| 1,3,5,10,20,32 | 404,65 (385–580) | 189,54 (185–209) |
| 1 a 32 | 2828,96 (2791–3503) | 211,75 (210–308) |

Con un solo límite hubo sobrecoste del 8,2 %. Con seis y 32, el tiempo
bajó un 53,2 % y un 92,5 %. No extrapolar a inferencia, a Windows ni a
precisión en datos reales.
