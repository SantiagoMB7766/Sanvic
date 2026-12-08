# Experimento 022 — evaluación geométrica y comparación de informes

8 de diciembre de 2026 · Santiago · mantenimiento independiente de #50.
Base: main `266b1f1936cd0386d26bf8c99d9d62bae35ee970`. Revisión inicial de #134: `f578ad921213d8e8b752fa2e11af5c80d4f5296d`.
La repetición de esta sesión sustituye las cifras de la revisión inicial, cuya
ejecución local no se ha podido corroborar. La CI verde de ese SHA no demuestra
la ejecución del benchmark. No se modifican inferencia, umbrales, matching,
esquema JSONL v1 ni módulos de Miguel.

## Causas y cambios

- Dos rectángulos de ancho 1 y alto q, y ancho q y alto 1, con origen común,
  tienen IoU q/(2−q). El producto q² puede subdesbordar pese a que el cociente
  sea representable. Se mantiene la ruta ordinaria; si el producto normalizado
  es subnormal o cero con solapamiento positivo, las áreas se descomponen
  con frexp/ldexp y se aplica la escala al cociente final.
- La revisión de la PR reutiliza iw e ih ya calculados y fija el mínimo normal
  una vez al importar. Evita repetir cuatro comparaciones y dos restas en
  la ruta extrema, sin alterar el orden de las operaciones geométricas.
- El comparador comprueba frames y TP+FN por clase sobre filas validadas por
  SessionReportReader y crea deltas solo para el resumen o sesiones solicitadas.
  Conserva schema, soporte, capacidad, hashes, footer, cobertura, orden y
  ratios null. Los ratios se recalculan desde conteos.

## Reproducción matemática

1.000 pares ordinarios (semilla 20261208) conservan exactamente los
floats de main y de la revisión inicial. Para rectángulos cruzados:

| q | IoU esperado (Fraction) | Main | Candidato |
| --- | ---: | ---: | ---: |
| 1e−150 | 5e−151 | 5e−151 | 5e−151 |
| 1e−160 | 5e−161 | 4.999944335913415e−161 | 5e−161 |
| 1e−170 | 5e−171 | 0 | 5e−171 |
| 1e−200 | 5e−201 | 0 | 5e−201 |
| 1e−300 | 5e−301 | 0 | 5e−301 |
| 4 ulp(0) | 2 ulp(0) | 0 | 2 ulp(0) |

400 combinaciones de exponentes con Fraction, igualdad con la revisión
inicial, simetría y tolerancia de hasta cuatro ulps o 3e−15 relativos.
Además, pytest local aislado: 9 aprobadas (cinco escalas desplazadas
del origen y borde tangente, igualdad de 1.000 pares, comparación de
filas de 1/16/80 clases y rechazo de soporte discrepante); compileall
de ambos scripts aprobado. Son transcripciones funcionales de los helpers
en Python 3.13.5, no el checkout completo ni su lock. Se añaden cinco
casos desplazados al test existente del repositorio. La CI de la revisión
inicial de #134 aprobó los checks 48087944339 y 48087944104.

## Medición repetida en esta sesión

Linux x86_64/glibc 2.41, Intel Xeon Platinum 8573C, CPython 3.13.5.
Copias funcionales aisladas de los helpers: siete pares alternos,
calentamiento por variante, CPU de proceso; 100 llamadas a lotes de
1.000 IoU o 500 comparaciones de una fila por repetición. Pico Python
medido en una llamada separada. No se mide parsing JSON, E/S, RSS,
memoria nativa, energía, inferencia ni hardware del usuario.

| Bloque, mediana CPU por llamada | Main | Candidato |
| --- | ---: | ---: |
| 1.000 IoU ordinarios | 0.295514 ms | 0.288693 ms |
| 1.000 IoU extremos q=1e−200 | 0.319140 ms | 1.158906 ms |
| Solo soporte, 1 clase | 16.871 µs | 0.304 µs |
| Solo soporte, 16 clases | 104.654 µs | 2.225 µs |
| Solo soporte, 80 clases | 489.588 µs | 10.638 µs |
| Deltas con salida, 1 clase | 17.449 µs | 6.053 µs |
| Deltas con salida, 16 clases | 105.371 µs | 39.041 µs |
| Deltas con salida, 80 clases | 484.245 µs | 184.083 µs |

IoU ordinario: −2,3%, rangos solapados; pico Python 17.320 bytes
en ambas variantes. IoU extremo: +263,1%, pico 8.848→30.864 bytes,
incluyendo 1.000 resultados; main devuelve ceros incorrectos en ese lote.
La corrección no es una aceleración respecto a main en casos extremos.
Comparación con la revisión anterior de #134, ya correcta, en otros siete
pares: ordinario 0.301692→0.282535 ms (−6,4%), extremo
1.309862→1.163947 ms (−11,1%); picos iguales, rangos ordinarios
sin solapamiento en esta serie. No extrapolar a imágenes reales.

80 clases: soporte sin deltas −97,8% CPU, pico 23.656→4.464 bytes;
con deltas −62,0% CPU, 23.656→23.336 bytes. Son bloques posteriores a
la validación, no aceleración de toda la comparación.

[Datos crudos de esta repetición](experiments/022-evaluation-results.json).
[Script del checkout](experiments/022-evaluation-cost.py) reproduce el
protocolo con los módulos completos y carga las dos revisiones anteriores
mediante git show. Desde la raíz:
`PYTHONPATH=. python docs/experiments/022-evaluation-cost.py`.
El script de checkout no se ejecutó localmente: git ls-remote falló por
DNS. El ensayo ejecutado empleó transcripciones funcionales equivalentes
sin las dependencias del repositorio; no afirmar comparación del pipeline.

## Estado y continuidad

Corpus 001: 16 huecos, un grupo train, sin test reservado; expediente
externo no accesible. #131/#132/#136 CI aprobada en sus SHA comprobados,
sin merge. #133 de Miguel sigue pendiente de acuerdo D1–D6.
Santiago: 28% integrado (F01–F05 y C01–C02), 0 puntos preparados completos,
72 pendientes, sin nuevos criterios. Registro JSON no editado mientras
#131 reserva su actualización. Continuidad en #50, #134 y buzón #135.
Recuperar expediente, anotar/revisar, ampliar grupos y reservar particiones.
