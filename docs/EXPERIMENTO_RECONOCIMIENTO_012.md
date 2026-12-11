# Fase 12: más instancias para el lineal DINOv2 congelado

En desarrollo nuevo, entrenar con 113 originales adicionales subió el
lineal de **37 a 47 primeras clases correctas de 51**, y de **27 a 34
aciertos aceptados de 51** con rechazo por coseno. En las mismas cajas
de YOLOX-S de escenas nuevas, pasó de **13 a 20 aciertos aceptados de
28 objetos localizados**; los prototipos ampliados también llegaron a
20. Mantener el lineal de originales como candidato experimental y los
prototipos medios como referencia. Las transformaciones no dieron una
mejora consistente. Test reservado sellado, sin cambios operativos.

## Adquisición y separación

Se adquirieron **520 fotos de bytes distintos (140.184.495 B)**: 472 de
[Open Images](https://storage.googleapis.com/openimages/web/download_v7.html)
y 48 de Wikimedia Commons, sin gasto. El expediente local completo,
incluidas anotaciones de origen y derivados, ocupó aproximadamente
536 MB al cierre de los ensayos. Open Images se seleccionó por consulta
de sus índices públicos de cajas V5 y metadatos de imagen; las particiones
del proveedor llamadas `validation` y `test` son fuentes públicas y
ajenas al test reservado de Sanvic. Se comprobó en cada registro de
Open Images autor, enlace de procedencia, licencia de foto CC BY 2.0 y
digest de la copia del mirror; las anotaciones tienen licencia separada
CC BY 4.0. La licencia de la foto se basa en lo declarado por el proveedor,
no en una verificación jurídica independiente. En Commons se reutilizó
la adquisición por categorías y búsqueda enfocada, incluidas las comprobaciones
de licencia CC BY/CC BY-SA 4.0 o CC0, obra propia, revisión y hash.

Se cotejaron las fotos y sus cajas antes de ver predicciones. Se excluyeron
representaciones, objetos ambiguos, cajas de grupos y familias repetidas
identificables. Por ejemplo, las copas con pie no fueron admitidas como
vasos, las cabinas no contaron como teléfonos y un cartón de bebida se
separó de las cajas. Se eliminaron otros dos duplicados probables comparando
bytes y una firma visual con el corpus anterior y el nuevo. La unidad
informada es un objeto de una foto distinta tras ese filtro, con una
instancia por autor y clase para Open Images. La identidad física de
instancias parecidas entre fuentes no puede certificarse.

| Clase | Nuevas para entrenar | Nuevas para calibrar | Nuevas en desarrollo | Soporte de entrenamiento anterior → final |
|---|---:|---:|---:|---:|
| Teléfono | 7 | 7 | 5 | 9 → 16 |
| Calculadora | 14 | 10 | 10 | 7 → 21 |
| Llaves | 2 | 0 | 0 | 5 → 7 |
| Vaso | 3 | 1 | 1 | 19 → 22 |
| Taza | 16 | 9 | 8 | 16 → 32 |
| Cuenco | 18 | 7 | 8 | 8 → 26 |
| Botella | 10 | 4 | 5 | 20 → 30 |
| Lata | 17 | 7 | 5 | 15 → 32 |
| Caja | 13 | 4 | 5 | 5 → 18 |
| Envase de cartón | 0 | 1 | 0 | 4 → 4 |
| Libro | 12 | 4 | 4 | 9 → 21 |
| Cuaderno | 1 | 0 | 0 | 5 → 6 |
| **Conocidos** | **113** | **54** | **51** | |
| Desconocidos | 0 | 15 | 16 | — |

En total se admitieron 249 fotos nuevas en 244 grupos declarados, 234 de
Open Images y 15 de Commons. Se separó por autor/procedencia y se conservó
la asignación de grupos anteriores. No se admitieron fotos de desconocidos
en entrenamiento. Entre los negativos hay cuatro grupos de barajas, dos
por partición, además de juguetes, sobres, estuches e interruptores. Siete
categorías llegan a 20–32 originales en el **soporte acumulado**, siete
lotes nuevos tienen 10 o más originales de entrenamiento y ninguna
categoría llega aún a 20 altas nuevas de entrenamiento. Quedan especialmente
cortos los cartones, cuadernos, llaves, vasos sin pie y móviles antiguos
fuera de tomas de producto. Las fuentes y etiquetas públicas no acreditan
representatividad para las cámaras de Sanvic.

## Curva y rechazo

Se reutilizaron el extractor DINOv2-Small FP32 y `tools.dino_supervised_lab`
de la [fase 11](EXPERIMENTO_RECONOCIMIENTO_011.md), con vectores CLS
normalizados de 384 dimensiones, y los 365 originales de sus 64 clases.
La receta fija del lineal conservó pérdida ponderada por frecuencia
inversa, AdamW (LR 0,01, weight decay 0,02), CPU a un hilo y semilla
`20261211`. La selección de época usó los mismos 77 conocidos históricos
(52 grupos); todos los ajustes eligieron la última época permitida, 200.
Las ampliaciones fueron anidadas por clase (hasta 5, hasta 12, todos).
No se amplió la MLP ni se ajustó el extractor.

Para cada candidato y cada regla, el umbral experimental se eligió en
los **69 recortes nuevos de calibración** (68 grupos), con un presupuesto
empírico del 10% de falsas aceptaciones, `>` y 1/15 desconocidos aceptados
en cada variante. Se probó sin reajustar en las mismas 67 consultas nuevas
de desarrollo (66 grupos). `cosine_10` contrasta el parecido al prototipo
de la clase predicha; `combined_10` lo combina con el margen. La tabla
principal usa `cosine_10`.

| Originales / grupos de entrenamiento | Método | Primera correcta / 51 | Acierto / error aceptado | FA / 16 | Abst. conocido / desconocido | Cobertura | Precisión al aceptar |
|---|---|---:|---:|---:|---:|---:|---:|
| 365 / 362 | Prototipos | 38 | 27 / 4 | 0 | 20 / 16 | 46,3% | 87,1% |
| 365 / 362 | Lineal | 37 | 27 / 4 | 0 | 20 / 16 | 46,3% | 87,1% |
| 411 / 408 | Prototipos | 39 | 31 / 4 | 0 | 16 / 16 | 52,2% | 88,6% |
| 411 / 408 | Lineal | 42 | 32 / 3 | 0 | 16 / 16 | 52,2% | 91,4% |
| 460 / 454 | Prototipos | 44 | 33 / 3 | 0 | 15 / 16 | 53,7% | 91,7% |
| 460 / 454 | Lineal | 47 | 33 / 3 | 0 | 15 / 16 | 53,7% | 91,7% |
| 478 / 472 | Prototipos | 44 | 34 / 3 | 0 | 14 / 16 | 55,2% | 91,9% |
| 478 / 472 | Lineal | 47 | 34 / 3 | 0 | 14 / 16 | 55,2% | 91,9% |
| 478 / 472 + 113 variantes | Lineal | 46 | 34 / 3 | 0 | 14 / 16 | 55,2% | 91,9% |

Las últimas 18 altas añadieron una aceptación correcta y ningún acierto
de primer puesto en este lote; eso no fija un techo general. El lineal
ganó 11 primeras clases y perdió una frente a su propio punto de partida;
ganó siete aciertos aceptados sin perder ninguno. Un bootstrap descriptivo
pareado por grupo (10.000 muestras, solo conocidos) dio intervalos del
95% de +7,8 a +31,4 puntos para primer puesto y de +5,9 a +23,5 para
correctos aceptados. No cubre el sesgo de muestreo. 0/16 FA tampoco
acredita una tasa baja fuera de la muestra.

Con `combined_10`, el lineal obtuvo 33/6/3 → 35/1/0 (aciertos/errores/FA);
la cobertura bajó de 62,7% a 53,7%, y la precisión al aceptar subió de
78,6% a 97,2%. Con 411 originales ese corte aceptó 38 correctos, dos
erróneos y un desconocido. La diferencia entre cortes y etapas es una
señal para validar el rechazo en más grupos, sin elegir un corte operativo
con estas consultas.

### Contraste de transformaciones

Después de congelar los grupos, se creó una variante por cada original
nuevo de entrenamiento: 28 de luz moderada (0,83× brillo + 9), 25 de
reducción al 40% y desenfoque suave, 31 de giro de 8° con reencuadre y
29 de oclusión inferior de hasta 4,2% del área. Ninguna variante de
validación o desarrollo; las 113 heredaron el grupo de su original. Los
prototipos de referencia y el respaldo por coseno se calcularon sobre
originales en ambos ensayos. Con más transformaciones hubo un acierto
menos de primera clase y las mismas aceptaciones por coseno. Por margen
combinado se ganó una aceptación (35→36), con un error y sin FA en ambas
variantes. No hay evidencia consistente para preferir el aumento.

## Categorías, transferencia y diagnóstico

| Clase en desarrollo nuevo | Consultas | Top-1 prototipos antes → después | Top-1 lineal antes → después | Aciertos aceptados lineal antes → después |
|---|---:|---:|---:|---:|
| Teléfono | 5 | 2 → 2 | 2 → 3 | 1 → 2 |
| Calculadora | 10 | 10 → 10 | 10 → 10 | 10 → 10 |
| Vaso | 1 | 0 → 0 | 1 → 1 | 0 → 0 |
| Taza | 8 | 8 → 8 | 8 → 8 | 6 → 8 |
| Cuenco | 8 | 3 → 6 | 1 → 7 | 0 → 3 |
| Botella | 5 | 5 → 5 | 5 → 5 | 1 → 2 |
| Lata | 5 | 5 → 5 | 5 → 5 | 5 → 5 |
| Caja | 5 | 2 → 5 | 2 → 5 | 2 → 2 |
| Libro | 4 | 3 → 3 | 3 → 3 | 2 → 2 |

No hay consultas de desarrollo nuevas de llaves, cuadernos ni cartones.
Cuenco pasó de cinco confusiones con taza a una; teléfono conservó dos
confusiones con calculadora. Cajas pasaron a 5/5 primeras etiquetas pero
solo 2/5 se aceptaron: ahí el rechazo limita más que el ranking. Las
copas, envases y libros de canto mostraron ambigüedad de etiqueta o
encuadre. Los datos no aíslan una insuficiencia intrínseca del extractor.

**Escenas en contexto.** Se eligieron antes de inferir 46 fotos públicas
con varios objetos anotados y el objetivo pequeño en área (<20%) u
ocluido según la fuente. Incluyen mesas, encimeras y estanterías, pero
no se certificó altura de cámara ni se midió vídeo. Referencias de origen
cotejadas antes de usar YOLOX-S. En los 46 recortes de referencia (39
conocidos y 7 desconocidos), el lineal subió de 27 a 36 primeros puestos
y de 18 a 25 aciertos aceptados (errores 3→2, FA 0/7 en ambos).

Un export inalterado de YOLOX-S emparejó por IoU ≥ 0,5 sin usar clase
**28/46 objetivos**. Quedaron **18 omisiones**: siete desconocidos,
cinco cajas, dos cuencos, dos libros, un teléfono y una lata. De las
28 cajas, 23 fueron comparables con COCO y el detector acertó las 23;
las cinco restantes no tenían correspondencia de clase predefinida.
Otras 153 propuestas quedaron sin adjudicar y no se contabilizan como
falsos positivos. Las 28 cajas localizadas eran de objetos conocidos:
el ensayo no mide aceptación falsa sobre cajas de detector desconocidas.

En las cajas de detector, prototipos y lineal pasaron de 13 a 20 aciertos
aceptados, de dos a cero errores y de 13 a 8 abstenciones. El lineal
mejoró de 22/28 a 28/28 primeras candidatas (26/28 con transformaciones).
En esos mismos 28 objetos las cajas de referencia dieron 26/28 primeras
y 20 correctos aceptados con el lineal ampliado; cambiaron dos primeras
clases y una decisión de aceptación al sustituir las cajas. El detector
ya era correcto donde las clases eran comparables: no se acredita un
beneficio de reemplazarlo, y el clasificador no recupera lo no localizado.
El lote ciego de ocho grupos de fase 10 se recuperó como inventario y
sigue esperando adjudicación independiente de cajas, clases y negativos.

**Generalización acotada.** El lineal acertó 478/478 primeros puestos en
entrenamiento frente a 47/51 en grupos nuevos y 108/137 en el desarrollo
histórico (replay en caché, de 110/137 antes). En este último conservó
77 aciertos aceptados, con 1→2 errores aceptados y 2→3 FA de 29,
usando el corte de esta fase. Se demuestra transferencia a estas fotos
nuevas, con brecha de ajuste y regresión histórica leve. No se ha medido
generalización a escenas continuas ni a todas las categorías.

## Coste y reproducción

Apple M3 ARM64/macOS 27.2.1, Python 3.12.15, NumPy 2.5.5, OpenCV
4.14.0 y Torch 2.15.0. En preparación, 442/691 vectores originales
reusados con identidad de caché exacta, 249 nuevos; ampliación a 804
filas con 691 reusadas y 113 extraídas. El proceso de ambas preparaciones
fue 22,63 s pared, 21,18 s CPU total y 588 MB RSS pico. Cinco ajustes
del lineal: 85–110 ms pared cada uno en la primera ejecución; el proceso
de ajuste y métricas completo fue 2,62 s pared, 2,33 s CPU y 401 MB
RSS pico. Una repetición con la misma caché reprodujo parámetros,
centros, cortes y métricas exactos, excluyendo tiempos.

Export de 46 fotos con YOLOX-S: 9,26 s pared en la ventana medida,
9,23 s CPU y 469 MB RSS pico. Comparación sobre 28 recortes emparejados
en otro proceso, incluida carga de DINOv2: 3,76 s pared, 2,99 s CPU y
536 MB RSS pico. Picos de procesos separados; no representan una medida
de latencia de cámara ni energía.

Desde el checkout con #257 integrado, el expediente local conserva
`acquire_oi.py`, `adjudicate.py`, `experiment.py`, `scenes.py`,
`diagnostic.py`, manifiestos, referencias, registros de derechos y matrices.
Con `$LAB` apuntando a ese expediente y `$PY` al entorno neuronal
documentado en fase 11, se pueden repetir los ajustes sin extraer de nuevo:

```bash
PYTHONPATH="$PWD" "$PY" "$LAB/experiment.py" train curve-reproduction.json
```

Los medios, pesos, referencias, embeddings y capas ajustadas se mantienen
locales. Foco del siguiente lote: llaveros, cuadernos, envases de cartón,
vasos de cocina y teléfonos con teclado, con vistas elevadas y negativos
que sí se localicen.
