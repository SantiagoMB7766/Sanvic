# Estimación de similitud y consenso multi-ancla (offline)

RES-S-T02-MULTI-20261210 · Santiago · base ca1e001bef60942a765139445634819540ddaee9.

Referencias: [Umeyama 1991](https://doi.org/10.1109/34.88573), ajuste de similitud por mínimos cuadrados, y [Fischler y Bolles 1981](https://doi.org/10.1145/358669.358692), RANSAC. Variante propia de consenso exhaustivo determinista de pares (máximo 16 puntos, 120 hipótesis), ajuste cerrado centrado, escala acotada .25–4, soporte mínimo tres y mayoría estricta de pares disponibles, separación mínima en fuente, abstención ante empate de conjuntos máximos distintos o refit inconsistente. El comparador LS usa todos los puntos y no rechaza atípicos. Residuo RMS/máximo de los inliers es diagnóstico, no incertidumbre calibrada ni evidencia de continuidad. No rellenar pares perdidos; el llamante conserva el denominador programado y gestiona pérdida terminal. Consenso no demuestra identidad física.

## Sintéticos y coste

200 casos semilla NumPy 42, ocho puntos uniformes [-50,50]^2, rotación uniforme [-.5,.5] rad, escala [.8,1.2], traslación (5,-3), ruido normal .2px por coordenada, dos últimos puntos contaminados con desplazamiento uniforme [20,40] por coordenada. Tolerancia 2px y separación 12px. Error en proyección del origen: LS mediana 10.674278px, p95 15.001645px, consenso mediana .105905px, p95 .223185px; ambos 200/200 resultados, 0/400 y 400/400 atípicos descartados respectivamente. No acredita precisión de eventos ni representatividad.

Optimización: detener enumeración si una hipótesis contiene todos los puntos (conjunto máximo único); refit idéntico. 240 casos semilla 118, 120 limpios y 120 con dos atípicos, ocho puntos, ruido .15px: igualdad exacta de matrices, razones y conjuntos antes/después en 240/240. Siete repeticiones por bloque con orden alterno, mediana por 120 ajustes: limpios 181.351→40.896ms (4.43×); contaminados 175.182→174.238ms, diferencia marginal. Linux x86_64, Python3.13, NumPy2.3.5, OpenCV4.13; no incluye decodificación ni energía/RSS.

## Doce ventanas privadas (desarrollo)

144 frames redecodificados como #219, ocho ventanas elegibles con ROI objeto previamente verificada, cuatro inhabilitadas manualmente (44 oportunidades post-inicialización omitidas), sin segunda anotación nueva. Por ventana, ancla previa y hasta siete esquinas Shi-Tomasi (maxCorners 12, qualityLevel .01, distancia 8px, blockSize 5, máscara ROI); ocho semillas en las ocho. LK local ida-vuelta de #219 por punto, sin reseed. Umbrales de laboratorio previos al ensayo: desplazamiento 12px, ciclo 1.5px, minEig .0001, radio 48; similitud 2px y separación 12px. No referencias como entrada; estimar posición visual del ancla previa solo si ésta sigue observada, pérdida terminal del ajuste. 693/704 candidatos de ancla, 11 omisiones. LS y consenso directo desde inicio: ambos 88/88 ajustes visuales admitidos. Comparación exploratoria con 24 referencias rectangulares anteriores (tolerancia 6px):

| Método | Dentro | Indeterminado | Fuera | Omitido |
| --- | ---: | ---: | ---: | ---: |
| Correlación #218 (histórico) | 6 | 9 | 1 | 8 |
| LK #219 (histórico) | 6 | 14 | 4 | 0 |
| LS multi | 6 | 15 | 3 | 0 |
| Consenso multi | 6 | 15 | 3 | 0 |

Ajuste directo vs composición incremental robusta: 88 pares de estimaciones, desacuerdo máximo .105943px; no error acumulado verdadero, ambos usan las mismas observaciones, no independencia ni detección de toda deriva. Coste aislado una pasada 88 frames: flujo 93.213ms, LS 32.310ms, consenso optimizado 34.346ms; no comparación end-to-end con históricos. No mejora concluyente en vídeos; no reemplazar tracker, no calibrar con desarrollo. No medir falsa asociación física sin referencia. Referencias y script privado no publicados. En estas ventanas no hay estimación validada de incertidumbre espacial; no inferir ocupación, contacto ni continuidad. T02–T04 siguen pendientes.

12 pruebas nuevas + 17 previas, 29/29 local. Blobs locales 5e45e0ea55a2b4eb6561d33b3201a32b60ac7235 y dacf50e077f985187aab4378008e616dfc156ddb. Sin checkout/lock completo por DNS. Sin cambios de runtime, defaults, contratos, dependencias o criterios.


## Enumeración perezosa de pares — 2026-12-10

RES-S-SIM-PAIR-LAZY-20261210. La versión anterior formaba la lista de
todos los pares elegibles incluso cuando bastaba el primero. Se conserva
el mismo orden y la misma norma; LS se detiene al encontrar un par
elegible, y consenso deja de calcular separaciones cuando alcanza
soporte completo. Si no alcanza soporte completo conserva los pares
recorridos para la comprobación de separación de los inliers. No se
cambian umbrales, ajuste, desempates ni razones. Coste de enumeración
hasta el primer par cuando basta; peor caso O(n²), con lista de pares
O(n²) acotada a 120 en consenso. No implica mejora de RSS.

Cotejo exacto con código base blob 5e45e0ea55a2b4eb6561d33b3201a32b60ac7235:
960/960 casos (480 pares de arrays, robust y LS), semilla NumPy
20261210, 3–16 puntos, seis variantes alternas: ruido normal .15,
atípicos en último cuarto, escala espacial .001, target duplicado,
targets aleatorios y puntos colineales. Tolerancia 2 y separación 12.
Coinciden matrices exactas, inliers, razones, RMS y máximo.
547 ajustes, 85 consenso insuficiente, 160 separación insuficiente,
160 duplicados y 8 ajustes degenerados. 16/16 pytest (12 previas y
4 nuevas), compileall OK; módulos aislados de blobs exactos, no
checkout integral, lock, Ruff ni auditoría local.

Medición sintética local en Python 3.13.5, NumPy 2.3.5, Linux x86_64,
OPENBLAS_NUM_THREADS=1, siete tandas de 60 llamadas por variante,
orden alterno, una entrada fija por tamaño y condición, mediana
por ajuste en ms. Dos atípicos desplazados (30,25) en casos contaminados.

| n | Variante | Antes | Después |
| --- | --- | ---: | ---: |
| 8 | consenso limpio | .350008 | .260175 |
| 8 | consenso contaminado | 1.607554 | 1.563574 |
| 8 | LS | .235129 | .155894 |
| 16 | consenso limpio | .550163 | .233467 |
| 16 | consenso contaminado | 5.360929 | 5.387207 |
| 16 | LS | .438491 | .145929 |

Diferencias pequeñas en contaminados no acreditan mejora. No se
midieron RSS, energía, calidad en vídeo ni latencia end-to-end.
No se usaron anotaciones humanas para ajuste. CI exigida.


## Duplicados en grupos pequeños (24/12/2026)

Para arrays ordinarios ya convertidos a float64 y validados como finitos,
hasta 16 pares, se comprueba unicidad con un conjunto de tuplas de
coordenadas en vez de ordenar filas con np.unique. Se conserva la igualdad
numérica de ceros con signo, las colisiones por conversión y la ruta
anterior para subclases u otros tipos. No se altera el orden de los pares,
ajuste, selección, umbrales, residuos, razones ni abstención. No se añade
paralelismo, procesos ni dependencias.

Contraste local Linux, Python 3.13.5, NumPy 2.3.5, OPENBLAS_NUM_THREADS=1:
base recuperada íntegra (blob 0c8087b2), candidato b3168470. 1200/1200
ajustes robustos/LS iguales (600 entradas de semilla 20261224, 0–16
puntos, limpios, contaminados, duplicados, escala pequeña, targets
aleatorios, float32, int16, ceros con signo), incluida matriz byte a
byte y todos los campos. 4000/4000 cotejos de duplicados contra np.unique.
13 regresiones nuevas aisladas aprobadas (0,04 s), compileall correcto.
No checkout integral ni suite completa local; CI requerida.

Medianas de siete tandas alternadas AB/BA por perfil; 25 llamadas por
tanda contaminada y 150 para las demás, una entrada generada fija por
perfil, ms por ajuste:

| Puntos | Variante | Antes | Después |
| --- | --- | ---: | ---: |
| 8 | consenso limpio | 0,169980 | 0,102697 |
| 8 | consenso contaminado | 1,343143 | 1,164347 |
| 8 | LS | 0,120235 | 0,060005 |
| 8 | duplicado | 0,053723 | 0,014194 |
| 16 | consenso limpio | 0,175588 | 0,102699 |
| 16 | consenso contaminado | 4,893363 | 4,660559 |
| 16 | LS | 0,120516 | 0,061807 |
| 16 | duplicado | 0,058899 | 0,014250 |

Solo coste del ajuste offline, no latencia del motor ni FPS; la variación
en casos contaminados es menor y requiere más perfiles para generalizar.
No se mide RSS ni se abre vídeo real, ni se cambian criterios.


## Hipótesis de dos puntos (24/12/2026)

Para dos filas de arrays ordinarios float64 se conserva la reducción
NumPy por eje seguida de división in-place entre dos (no se sustituye
por suma escalar de filas, que difiere con ceros negativos). Se usan
las sumas de ndarray sin despacho genérico y se construye directamente
la matriz final de 2×3, manteniendo el producto matricial original.
La ruta general y la de subclases conserva el ajuste anterior.
No se cambian normas, orden de hipótesis, umbrales, inliers, refit,
abstenciones ni límites. No se añade paralelismo o dependencias.

Contraste aislado Linux/Python 3.13.5, NumPy 2.3.5, OpenBLAS 1 hilo,
base exacta b3168470 y candidato 0fd6292a: 6000 ajustes internos
(2/3/8/16 puntos; escalas, ruido, degeneración y disposiciones variadas),
1875 casos de ceros con signo, subnormal y escalas límite, 1080 informes
completos robustos/LS: matrices byte a byte, razones, inliers y residuos
iguales en todos. 13 regresiones nuevas aisladas (0,07 s), incluidos
layouts C/F, strides, subclases y excepción underflow; compileall
correcto. Sin checkout ni suite integral locales; CI requerida.

Medianas de nueve tandas alternadas AB/BA por perfil (ms por ajuste
completo, 30 llamadas por tanda contaminada, 150 en limpio y LS):

| Puntos | Variante | Antes | Después |
| --- | --- | ---: | ---: |
| 8 | consenso limpio | 0,096309 | 0,091952 |
| 8 | consenso contaminado | 1,117258 | 0,951489 |
| 8 | LS | 0,057088 | 0,057976 |
| 16 | consenso limpio | 0,102986 | 0,098464 |
| 16 | consenso contaminado | 4,638643 | 3,853863 |
| 16 | LS | 0,060959 | 0,060617 |

Delta mediano por par en contaminados −14,99/−16,79 %, con una
entrada generada fija por tamaño. En LS la diferencia no es relevante.
No se mide FPS, RSS, energía, calidad en vídeo ni rendimiento integral.
La optimización anterior explorada en la construcción de cobertura
no se integra: no aportó mejora relevante del evaluador completo.
Sin medios privados, inferencia ni cambios de criterio.
