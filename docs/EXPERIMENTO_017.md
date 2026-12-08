# Experimento 017 — predicción escalar incremental (08/12/2026)

El cálculo de residuos descrito aquí corresponde a la implementación original.
La [revisión 019](EXPERIMENTO_019.md) conserva este ensayo y corrige su
cancelación numérica mediante factores de raíz cuadrada, sin cambiar el
ámbito ni los límites públicos. Consultar esa revisión para el algoritmo vigente.

Refs #114, #52 y #57. Preparación matemática independiente de corpus, eventos
y contratos pendientes. No inicia la fase de reconocimiento de incidentes.

## Modelo y ámbito

Para una señal escalar normalizada y observada de un objeto no personal,
por ejemplo la coordenada horizontal de una pelota en un experimento
controlado, ajustar y(t)=a+bt+error. El llamante suministra observaciones
correctamente asociadas a esa misma señal; no se implementa tracking, captura,
identificación, predicción de delitos ni conexión con alertas.

Se mantienen n, las medias de t e y y las sumas centradas Sxx, Sxy, Syy.
Al recibir una observación se actualizan incrementalmente con las diferencias
respecto de las medias anteriores y nuevas. No se retienen muestras ni imágenes.
El tiempo se calcula relativo al origen del segmento para evitar operar sobre
timestamps absolutos grandes. La pendiente es Sxy/Sxx; para el tiempo futuro,
u = (último tiempo relativo + horizonte) − media de tiempos:

- valor estimado: media_y + pendiente × u;
- varianza residual: (Syy − pendiente × Sxy)/(n − 2);
- desviación estándar de predicción: sqrt(varianza residual × (1 + 1/n + u²/Sxx)).

La fórmula clásica supone una tendencia lineal, errores independientes y
homocedásticos; no es una probabilidad calibrada ni un intervalo de cobertura
validado. Puede subestimar el error futuro con autocorrelación, aceleración,
cambios de régimen o cancelación numérica. El umbral 0.08 es experimental, no
un valor operativo calibrado. Se devuelve un resultado sin valor al faltar
historia, superar el umbral, salir del dominio o fallar el cálculo.

Máximo 64 muestras, 4 s por segmento y hueco de 0.5 s; al exceder uno de los
límites se descarta el segmento completo y se empieza otro. No es una ventana
deslizante. Requiere al menos 3 muestras y 0.1 s de extensión. Horizonte entre
0 y 1 s, referido al último tiempo observado, no al reloj de pared. No hacer
predicciones si el dato está obsoleto o fuera de su ámbito experimental.
No se modifica el estado con entrada inválida. Actualización y consulta
O(1) en tiempo y espacio respecto al número de observaciones; el modelo no
retiene la serie histórica. Sin nuevas dependencias.

## Evidencia reproducible

```bash
PYTHONPATH=. python docs/experiments/017-scalar-forecast.py
python -m pytest -q tests/test_scalar_forecast.py
```

Entorno local Linux x86_64, AMD EPYC 9V74, Python 3.13.5, pytest 9.0.2 (sin
lock completo). 19 pruebas aisladas aprobadas: línea exacta, señal estática,
oráculo batch con tiempos irregulares, huecos, límites de segmento, tiempos
grandes, rechazo e inputs inválidos. Blobs exactos comprobados en GitHub:
c1cf16948adf281c1d4d8aaa0a477ff93eb5c333 (módulo),
b2d064dccce0929fa5a11e0174128a84ab3503ff (tests),
d572c513c5348ab2278ca9e010b21fea3ac76b12 (benchmark).

Ensayo de coste: 100 segmentos de 32 observaciones, 20 Hz, ruido uniforme
±0.02, horizonte 0.2 s, semilla 42. Comparación de actualización y consulta,
incluida creación de segmentos y lista de resultados, frente a recomputar
regresión centrada con math.fsum sobre todas las muestras observadas.
3200 consultas, 2991 aceptadas en ambas variantes; diferencia absoluta
máxima de las cantidades comparadas 4.28e-15. Una ejecución previa de
cada variante verifica igualdad de aceptación y tolerancia 1e-10.
Siete repeticiones alternando orden:

| Variante | CPU ms por lote (mediana) | Rango ms |
| --- | ---: | ---: |
| Recomputación batch | 18.760228 | 18.092167–21.816427 |
| Incremental | 6.057105 | 5.803879–7.812061 |

Reducción mediana 67.7% frente a esa referencia experimental (no una versión
anterior de Sanvic). No se mide latencia de vídeo, RSS, energía, potencia
ni ahorro de inferencias neuronales. El ahorro no se extrapola al motor.

## Calidad sintética y contraejemplo

200 segmentos por condición, 20 muestras a 20 Hz con ruido uniforme ±0.02,
semilla 44, horizonte 0.2 s, valor futuro sin ruido conocido por el simulador.
Comparación sobre todos los casos aceptados (200/200 en cada condición).
RMSE en unidades normalizadas:

| Condición | Regresión incremental | Mantener última observación |
| --- | ---: | ---: |
| Velocidad constante | 0.00669824 | 0.02382908 |
| Inversión no observada tras última muestra | 0.04390124 | 0.02487237 |

La segunda condición es un fallo importante: la dispersión de residuos no
anticipa cambios no observados; el modelo no se abstuvo. No presentar
estos resultados como precisión sobre vídeo, personas, acciones o incidentes.
Evaluar cambios de régimen, selección de horizonte y cobertura con corpus
independiente antes de cualquier uso de producto. No se cambian defaults,
contratos ni módulos de Miguel.

## Estado

24% integrado del plan santiago-mvp-v1, sin nuevos criterios. Falta corpus
autorizado y aprobación de caso/criterios. DNS bloquea clonación directa;
suite completa, CLI, Ruff y auditoría con lock pendientes de CI. Este módulo
es experimental aislado y no se invoca desde el motor.
