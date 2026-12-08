# Experimento 022 — evaluación geométrica y comparación de informes

8 de diciembre de 2026 · Santiago · mantenimiento independiente de #50.
Base: main `266b1f1936cd0386d26bf8c99d9d62bae35ee970`.
No modifica inferencia, umbrales, matching, esquema JSONL v1 ni módulos de Miguel.

## Causas y cambios

1. Dos rectángulos normalizados, uno de ancho 1 y alto q, otro de ancho q
   y alto 1, comparten el origen. Su IoU es q/(2−q). El producto q² puede
   subdesbordar antes de la división, aunque el IoU sea representable.
   Se conserva la ruta de geometría ordinaria y, cuando el producto es
   subnormal o cero pese a solapamiento positivo, se descomponen áreas
   mediante frexp/ldexp. Se escala la unión por el mayor exponente de área
   y se aplica el exponente relativo al cociente al final. No se promete
   redondeo exacto para cualquier float ni una mejora de precisión neuronal.
2. El comparador construía diferencias por clase/sesión aun sin sink.
   Ahora comprueba frames y TP+FN por clase sobre filas ya validadas por
   SessionReportReader y crea diferencias solo para el resumen o para
   sesiones solicitadas. Reutiliza conteos validados sin repetir validación
   de sus ratios; recalcula ratios desde enteros, preserva null y no elimina
   comprobaciones de esquema, soporte, capacidad, hashes ni footer.
   El orden de clases de los resultados permanece estable.

## Reproducción matemática

En el helper aislado: 1.000 pares ordinarios pseudoaleatorios (semilla
20261208) dan exactamente los mismos floats. Para rectángulos cruzados:

| q | IoU esperado (Fraction) | Anterior | Candidato |
| --- | ---: | ---: | ---: |
| 1e−150 | 5e−151 | 5e−151 | 5e−151 |
| 1e−160 | 5e−161 | 4.999944335913415e−161 | 5e−161 |
| 1e−170 | 5e−171 | 0 | 5e−171 |
| 1e−200 | 5e−201 | 0 | 5e−201 |
| 1e−300 | 5e−301 | 0 | 5e−301 |
| 4 ulp(0) | 2 ulp(0) | 0 | 2 ulp(0) |

Pruebas locales aisladas: 15 aprobadas, incluidas 400 combinaciones de
exponentes con oráculo racional, simetría y rango; igualdad de deltas,
clase presente solo en predicciones, ratios indefinidos y rechazo de
soporte discrepante. Las regresiones añadidas al repositorio prueban
también el matching en el umbral extremo y el siguiente float, y el
comparador completo con/sin JSONL, soporte intercambiado entre sesiones
con mismos totales y ratios manipulados.

## Coste aislado

Linux x86_64/glibc 2.41, Intel Xeon Platinum 8573C, CPython 3.13.5;
fuera del lock, copias aisladas de los helpers. Siete pares alternos,
calentamiento por variante, CPU de proceso; 100 llamadas a lotes de
1.000 IoU o 500 comparaciones de una fila por repetición. Pico Python
medido en una llamada separada. No se mide JSON parsing, I/O, RSS,
memoria nativa, energía, inferencia ni hardware del usuario.

| Bloque, mediana CPU por llamada | Anterior | Candidato |
| --- | ---: | ---: |
| 1.000 IoU ordinarios | 0.317859 ms | 0.324108 ms |
| 1.000 IoU extremos q=1e−200 | 0.342121 ms | 1.383003 ms |
| Solo soporte, 1 clase | 19.294 µs | 0.314 µs |
| Solo soporte, 16 clases | 111.566 µs | 2.193 µs |
| Solo soporte, 80 clases | 532.337 µs | 11.555 µs |
| Deltas con salida, 1 clase | 18.490 µs | 6.399 µs |
| Deltas con salida, 16 clases | 111.284 µs | 42.925 µs |
| Deltas con salida, 80 clases | 519.712 µs | 194.855 µs |

IoU ordinario +2.0% en esta medición, con rangos solapados y pico
Python igual (17.320 bytes). Extremo: +304% de CPU y pico de 8.848 a
30.864 bytes, incluyendo la lista de 1.000 resultados; el anterior
devolvía ceros incorrectos en ese lote. Es coste de corregir geometría
artificial, no aceleración. En 80 clases, comprobación de soporte sin
deltas: −97.8% CPU y pico de 23.656 a 4.464 bytes. Con deltas:
−62.5% CPU y 23.656→23.336 bytes. No extrapolar a tiempo total de
comparación; la validación JSONL completa sigue ejecutándose.

[Datos crudos](experiments/022-evaluation-results.json).
[Script reproducible](experiments/022-evaluation-cost.py), que carga las
funciones del commit base y las actuales desde un checkout confiable
(no descarga ni ejecuta código de terceros). Ejecutar desde la raíz con
`PYTHONPATH=. python docs/experiments/022-evaluation-cost.py`.
El ensayo local usó las mismas operaciones y fixtures en copias aisladas
porque Git no resuelve github.com en esta sesión; el script versionado
repite el ensayo con los módulos completos.

## Estado y continuidad

No hay corpus privado accesible, evaluación real ni hardware del usuario;
suite/CLI/Ruff/auditoría local del lock no disponibles por DNS. La CI del
commit publicado se comprueba aparte. El corpus 001 sigue con 16 huecos,
un grupo train y sin test reservado. #131 y #132 ya tienen CI aprobada en
sus commits exactos, sin merge. #133 es una propuesta de Miguel pendiente
de aprobación conjunta D1–D6, no una autorización de integración real.

Santiago: F01–F05 y C01–C02, 28% integrado, 0 puntos preparados completos,
72 pendientes, sin nuevos criterios. No se cambia SANTIAGO_PROGRESS.json
mientras #131 reserva su actualización. Continuidad y resultados de esta
entrega en #50 y su PR. Siguiente entregable principal: recuperar el
expediente privado, anotar/revisar, ampliar grupos y reservar particiones.
