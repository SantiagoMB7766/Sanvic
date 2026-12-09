# Evaluación de objetos por clase

API sin dependencias nuevas: `sanvic.object_evaluation`. Recibe pares de anotaciones y predicciones sincronizadas de un mismo fotograma; acumula exclusivamente contadores por clase. No conserva imágenes, cajas anteriores ni identidades.

```python
from sanvic.object_evaluation import Box, ObjectBox, ObjectPrediction, ObjectEvaluator

reference = ObjectBox(11, Box(.2, .1, .8, .7))
predicted = ObjectPrediction(ObjectBox(11, Box(.21, .1, .79, .7)), .9)
evaluator = ObjectEvaluator(min_iou=.5, score_threshold=.4)
evaluator.update([reference], [predicted])
result = evaluator.summary()
assert result['micro']['true_positives'] == 1
```

Box usa coordenadas xyxy normalizadas a [0,1], finitas y de área positiva. En la API offline, coordenadas, score y umbrales admiten exclusivamente int/float nativos; bool, cadenas, complejos, valores fuera de rango y no finitos se rechazan con ValueError. La comprobación de rango precede a cualquier conversión a float, por lo que un entero arbitrariamente grande no produce OverflowError. Los escalares de bibliotecas externas deben convertirse explícitamente a números nativos antes de invocar la API. Se conservan cero con signo, subnormales positivos y límites inclusivos de score/IoU (IoU estrictamente positivo). No cambia el matching ni la semántica JSONL para entradas válidas. Referencia: [tipos numéricos de Python](https://docs.python.org/3/library/stdtypes.html#numeric-types-int-float-complex). Para normalizar una caja expresada en píxeles, dividir sus coordenadas x por el ancho original y las y por la altura original. Para recuperar píxeles, multiplicar. ObjectBox lleva clase entera no negativa; ObjectPrediction añade score finito en [0,1]. Cada update corresponde al mismo frame de una misma sesión/cámara en referencia y predicción; la alineación está implementada mediante flujos JSONL completos en [ANOTACIONES.md](ANOTACIONES.md). La cola truncada del informe de la CLI no se usa como corpus.

IoU es área de intersección dividida por área de unión. Se reescala cada eje por la extensión conjunta antes de multiplicar áreas, evitando underflow en cajas diminutas coincidentes. Cuando el producto de intersección normalizado es subnormal o cero pese al solapamiento, se separan mantisas/exponentes de las áreas y se aplica la escala al cociente final. Se recupera así un IoU representable en rectángulos extremadamente anisótropos sin cambiar el cálculo ordinario ni el matching; la precisión sigue limitada por float. Costes, regresiones y límites en [EXPERIMENTO_022.md](EXPERIMENTO_022.md). Se prueban solapamiento conocido, bordes y geometría extrema.

Se filtran predicciones por score >= umbral. Una arista de emparejamiento requiere misma clase, mismo frame e IoU >= umbral. Se reutiliza el algoritmo iterativo de caminos aumentantes de evaluación temporal. Maximiza el número de pares elegibles; no maximiza la suma de IoU. El orden de vecinos favorece IoU alto con desempate estable. No es el protocolo COCO AP ni un emparejamiento voraz por confianza. No presentar estos resultados como mAP de COCO.

Predicciones duplicadas sin pareja cuentan como FP; referencias sin pareja como FN. La clase incorrecta genera FP en la clase predicha y FN en la real. Se devuelven precisión TP/(TP+FP), recall TP/(TP+FN) y F1 2TP/(2TP+FP+FN), con null cuando el denominador es cero. Las métricas micro suman contadores antes de dividir; no son la media de ratios por clase. Las clases sin referencias ni predicciones aceptadas no aparecen. El resumen es una copia independiente y serializable sin NaN.

Por defecto se admiten 80 clases y hasta 500 cajas de referencia y 500 predicciones por frame, verificando el límite antes del filtrado. Ambas capacidades son configurables hasta 1000. El estado permanente es O(C), con C clases configuradas; el trabajo temporal de matching depende de las cajas del frame actual, con grafo de hasta R×P aristas y coste de caminos aumentantes descrito en EVALUACION.md. No se afirma límite global de RSS. Las entradas inválidas no modifican contadores.

Para medir el sistema completo, un frame anotado omitido por el muestreador debe entrar con predicciones vacías. Si solo se evalúan frames inferidos, etiquetar el resultado como evaluación condicionada a esos frames y no como recall de la sesión. No usar la cola truncada de metadatos de la CLI como si fuera un registro completo.

No se calculan intervalos binomiales suponiendo independientes los frames de un vídeo. El siguiente paso estadístico requiere sesiones identificadas y particiones por escena; estimar incertidumbre por sesiones independientes o remuestreo por grupos cuando haya datos suficientes. Separar ajuste del umbral y test. No se afirma mejora de precisión del detector, reducción de energía ni calidad operativa por verificar el evaluador con ejemplos matemáticos.
