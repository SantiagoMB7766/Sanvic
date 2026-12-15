# Evaluación offline de acciones y transiciones (12/12/2026)

Candidato R2 independiente. Mide un único flujo de acciones mutuamente excluyentes por sesión, no personas ni incidentes. Complementa #276, sin depender de que se fusione, ni modificarlo. Reutiliza Interval de temporal.py, en nanosegundos enteros. evaluation.py conserva su función general de emparejamiento para intervalos posiblemente solapados en segundos; no convertir estos tiempos a float. offline_crossing_evaluation.py sigue reservado para la prueba física T01.

## Entradas, métricas y límites

ActionTrial exige una sesión única, grupo, duración, intervalos revisados exhaustivamente, cobertura de observación independiente, referencias congeladas y predicciones ordenadas disjuntas. Etiquetas locales enteras 0..31, sin vocabulario normativo. No admite reconocimiento simultáneo multietiqueta. El bracket experimental de #279 representa [first.timestamp_ns,last.timestamp_ns) y permite confirmation_ns en su extremo; mide amplitud de observaciones, no continuidad física. No es el intervalo de entrega de acciones acordado posteriormente en DEC-M-ACTION-DELIVERY r1 (véase abajo). La confirmación debe estar dentro de cobertura semiabierta. No generar cobertura a partir de los extremos ni de las puntuaciones. Si una predicción no está íntegramente adjudicada (incluido el instante de confirmación), conservarla como unknown; no premiarla ni tratarla como falso positivo conocido. Si está adjudicada pero carece de soporte observado, es FP y unsupported. Los desconocidos también pueden carecer de soporte. Todas las referencias deben estar revisadas y cuentan aun si no hubo observación.

Igual clase, intersección positiva y umbral racional IoU por productos cruzados de enteros. Emparejamiento máximo uno a uno por primer solape elegible cronológico, no máximo de IoU ni de latencia; el criterio solo vale para listas internamente disjuntas. Un candidato elegible sobrante es duplicado y FP. Precisión y F1 sobre predicciones adjudicadas; precision_lower penaliza todos los unknown (cota de rendimiento de las emisiones bajo esta política de evaluación, no cota estadística ni precisión poblacional). Recall incluye todas las referencias; denominadores vacíos producen None. Reportar siempre desconocidos, soporte, exposición revisada y observada, intersección de cobertura y métricas por clase/grupo. false_confirmations_per_reviewed_hour usa toda la exposición revisada, no equivale a FP/hora negativa de T01. El retardo con signo conserva confirmaciones tempranas; cuantil de tardanza usa max(0,retardo), opcionalmente coloca omisiones al final (None cuando el rango las alcanza). No equivale a latencia de procesamiento. Las listas de retardos agregadas no son cronológicas.

Transiciones: pares consecutivos separados como máximo por gap explícito, con revisión íntegra para referencia y observación íntegra para predicción. Nunca saltar una acción intermedia ni unir huecos de observación. Cada par predicho se acredita solo si ambos segmentos emparejan un par de referencia consecutivo. Transiciones fuera de revisión son unknown; sin observación no se emite transición. Las omisiones permanecen. Es una métrica de pares locales, no de historias arbitrarias. Agregados por grupos no demuestran independencia ni generalización; reservar escenas/grupos desconocidos antes del ajuste y mantener test sellado. No afirmar intervalos de confianza sin diseño muestral.


## Cotejo de la entrega de acciones r1 (12/12/2026)

La [propuesta](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7660194905) y [conformidad explícita de Santiago](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7660303035) son normativas para la demo. Este apartado explica cómo reutilizar el evaluador existente, no añade otro contrato ni sustituye el cotejo independiente del productor de Miguel.

- Para evaluar una entrega, solo proyectar un episodio cerrado con borde exclusivo corroborado y cobertura de inferencia; conservar inicio, último PTS admitido, confirmación y motivo en la evidencia original. `start_ns <= confirmation_ns <= last_admitted_ns < end_ns`. No usar el último PTS como fin, ni last+1, FPS nominal o duración del contenedor como prueba de cobertura. PredictedAction genérico admite el bracket anterior, por compatibilidad: la puerta de entrega r1 corresponde al productor.
- El evaluador fusiona coberturas adyacentes; ante un corte/reset explícito sin hueco de duración positiva, evaluar bloques en ActionTrial separados, identificadores locales únicos y mismo grupo del clip. Si se usan offsets locales, sustraer el origen del bloque a todos los PTS, cobertura y referencias, conservar el mapeo exacto al clip y usar duración de cada bloque (no el PTS absoluto del final). Mantener exposición de huecos/no observados en el balance del clip, sin solapar ni duplicar duraciones. No dividir una referencia que cruza un corte en dos positivos artificiales ni descartarla silenciosamente: registrar su condición incompatible/no adjudicable según el acuerdo, conservar las referencias originales y el denominador independiente. Un positivo adjudicado omitido sigue siendo FN; un desconocido no es fondo negativo.
- No alimentar las etiquetas de movimiento relativo (0 aproximación, 1 estable, 2 separación) como levantar/depositar (0/1). Las cajas y su movimiento aparente pueden ayudar al diagnóstico de visibilidad y continuidad, pero no certifican contacto, identidad, soporte o semántica. No aplicar filtros geométricos operativos sin evaluación independiente y acuerdo. Medir por separado retardo de confirmación y tiempo hasta entrega/cierre. La tasa por hora negativa revisada exige su propia exposición independiente; no sustituirla por false_confirmations_per_reviewed_hour.

Tres regresiones focales del evaluador existente: corte entre dos acciones adyacentes con 2 TP, 0 transiciones y exposición conservada (el caso unido produciría 1 transición); partición con FN=1 y unknown=1, sin confundir cobertura; extremo exclusivo con PTS >2^53 y diferencia de 1 ns a IoU exacta 1. 3/3 locales, 0,09 s, Python 3.13.5 y pytest 9.0.2, blob del evaluador c562c743 exacto y extracto local del contrato Interval, no checkout integral por DNS. compileall correcto. No suite general, Ruff, CLI, auditoría, productor, red neuronal, vídeo ni API ejecutados aquí. Estas regresiones preparan el cotejo, no acreditan el nuevo contrato, precisión real, un criterio o una mejora de rendimiento.

## Complejidad, comprobaciones y coste

Dos listas internamente disjuntas: si una arista (i,j) y otra (k,l) tienen i<k, no puede ser j>l porque los extremos de ambos intervalos están ordenados. Se puede seleccionar la primera arista elegible y sustituir una arista posterior incidente en cualquier solución máxima sin perder cardinalidad; si no había ninguna, se añadiría una. Repetir. Barrido O(R+P) de emparejamiento, con memoria O(R+P) para resultados. Consulta de cobertura O(log C); el evaluador completo y su agregación no son O(1). El comparador general existente no se altera.

22/22 pytest focales, 0,28 s; 2.500 instancias aleatorias de listas cortas contrastadas con enumeración exhaustiva independiente de asignaciones, cuatro umbrales racionales; límites de nanosegundos, huecos, duplicados, desconocidos, orden, transiciones y grupos. compileall correcto. Linux, Python 3.13.5, extracto local de Interval/validación del SHA base (DNS impide checkout); Ruff no instalado, suite/CLI/auditoría no ejecutadas localmente. CI pendiente al publicar.

Microbenchmark aislado de _match frente a enumerar todos los pares con la misma regla de selección, 3 clases alternadas, R=P=n, referencias [20i,20i+12), predicciones [20i+2,20i+14), confirmación 20i+7, umbral 1/2, todas elegibles. Tres repeticiones CPU ns por variante, paridad de mapa y candidatos antes de medir:
- n=256: directo 4837610/4726363/4844028; barrido 359634/202959/167450.
- n=1024: directo 77338250/77094567/93602535; barrido 656252/1049847/1010000.
- n=2048: directo 317882536/312726529/319870907; barrido 1661447/1468551/1354340.

Medianas 4,838/0,203 ms; 77,338/1,010 ms; 317,883/1,469 ms. Aceleración aislada ~23,8/76,6/216,5x en entradas dispersas generadas; no comparación contra la implementación general optimizada ni medida de vídeo, inferencia, hardware destino, energía o memoria real. No cambia criterio oficial.

## Siguiente capacidad visual

Propuesta de comparación a igual clip y presupuesto: (A) detector aprobado + movimiento relativo de cajas/contornos y ventanas temporales ligeras; (B) A + puntos corporales 2D con calidad/oclusiones explícitas; (C) modelo streaming de vídeo MoViNet A0 u otro equivalente autorizado. A sirve como baseline interpretable de aproximación, separación y desplazamiento, no certifica coger/guardar. B añade postura, no identidad ni intención. C puede aportar semántica pero requiere verificar artefacto exacto, licencias, dominio y recursos. Ninguno se activa ni entrena aquí. Evaluar primero A contra referencias independientes; después B/C con mismas particiones, cobertura, umbral congelado, latencia, memoria y CPU. No usar test para ajustar.

Fuentes de investigación: Qualcomm SSv2 https://www.qualcomm.com/developer/software/something-something-v-2-dataset (licencia de investigación; no autoriza automáticamente producto); TensorFlow https://www.tensorflow.org/hub/tutorials/movinet (estado streaming causal; pesos Kinetics-600, revisar licencia exacta); https://epic-kitchens.github.io/2020-100 (dominio egocéntrico, revisar derechos antes de uso). Mantener reparto r2: no duplicar adquisición/entrenamiento de Miguel. No descargar datos/pesos, promover modelos, modificar runtime, criterios, ni activar escenas. 8/25 permanece sin cambios.


## Acumulación por clase (15/12/2026)

La evaluación conserva un acumulador privado por clase y los retardos de
aciertos en orden de predicción. Antes retenía un objeto Counts por acción o
referencia omitida. No cambia el matching, las omisiones, los desconocidos,
la exposición, las transiciones ni el orden de clases/retardos. Los resultados
públicos siguen siendo Counts inmutables. Espacio auxiliar de esta etapa:
O(K + TP) frente a O(R + P + TP), donde K <= 32; otras etapas no cambian.

Sonda aislada del bloque exacto de main 1c11a557 (698 caracteres, FNV-1a
b1d9412) y de Counts/_sum_counts (1579, cf7ab993), Python 3.13.5 Linux:
2500 casos generados con paridad exacta por clase, orden y agregado. Para
50 000 referencias y 50 000 predicciones generadas por perfil, 7 repeticiones
CPU por variante alternadas, entradas fuera de la medición; pico Python
tracemalloc en una pasada separada, no RSS:

| Perfil | Pico anterior / nuevo (B) | CPU mediana anterior / nueva (ms) |
| --- | ---: | ---: |
| Todos aciertos | 7648568 / 838064 | 96.646 / 12.103 |
| Sin aciertos | 9670048 / 15376 | 164.372 / 16.182 |
| Mixto | 9391556 / 143888 | 193.897 / 23.664 |

Se usan dobles mínimos de entradas para aislar la acumulación, no una
evaluación de vídeo. Sin checkout integral por DNS: suite, CLI, Ruff y
auditoría locales no ejecutadas; CI requerida. Sin inferencia, datos privados,
cambios de criterios ni mejora de FPS/RSS/precisión acreditada.
