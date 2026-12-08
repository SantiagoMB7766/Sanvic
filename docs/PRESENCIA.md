# Presencia anotada, observación y retraso

`sanvic.presence.PresenceEvaluator` mide si una secuencia contigua de frames positivos llegó a observarse. No reconoce acciones, incidentes, identidades ni objetos únicos. La etiqueta binaria procede de las anotaciones, no del modelo.

La API recibe `update(frame_index, timestamp, present, observed)` para cada frame anotado. Los índices empiezan en cero y son consecutivos; el tiempo de vídeo es finito, no negativo y estrictamente creciente. No se rellenan huecos o etiquetas desconocidas. Si falta un frame, preparar la alineación o separar la grabación antes de evaluar.

Con índices registrados consecutivos y saltos de tiempo, `PresenceEvaluator(max_gap_seconds=1)` corta y censura la continuidad desconocida. El tramo anterior cierra con `end_reason=observation_gap`; uno positivo al reanudar queda censurado a la izquierda. Se registran `observation_gaps`, el umbral y la nueva base de límites; el merge exige el mismo umbral. No se crean etiquetas/FN de frames no observados ni se cuentan automáticamente dos eventos físicos. Con `None` se conserva el comportamiento anterior. Ver [ILUMINACION_VALIDACION.md](ILUMINACION_VALIDACION.md).

`observed` tiene dos usos separados en el experimento:

- **Admisión**: la política decidió procesar ese frame. Mide una oportunidad de observar, aunque todavía no se haya ejecutado una red o la red falle al detectar el objeto.
- **Detección emparejada**: al menos una predicción de ese frame se emparejó con la referencia según clase, score e IoU del evaluador espacial. Los FP y objetos omitidos se conservan también en sus métricas de cajas.

No mezclar ambos usos en un acumulador o al fusionar resultados. El evaluador no puede deducir qué significa el booleano proporcionado por el llamante. La cobertura de presencia no mide falsas alarmas; estas requieren una evaluación aparte. Tampoco resuelve sustituciones de objetos dentro de un tramo positivo.

## Qué devuelve

Un tramo empieza con la primera etiqueta positiva tras un frame negativo y termina antes del siguiente negativo. Se devuelve un `PresenceRun` inmutable al cerrarse; `finish()` emite el último si sigue abierto. No se retienen tramos anteriores ni imágenes.

| Medida | Definición |
| --- | --- |
| `presence_observation_fraction` | Tramos positivos con al menos una observación / tramos positivos anotados. |
| `positive_frame_observation_fraction` | Frames positivos observados / frames positivos anotados. |
| Retraso de primera observación | Timestamp de la primera observación positiva menos timestamp de la primera etiqueta positiva del tramo. |
| Media del retraso | Media entre los tramos observados; los omitidos siguen en sus contadores y tienen retraso `null`. |

Observar una sola vez un objeto presente durante 50 frames puede dar cobertura de presencia 1 y fracción de frames positivos 1/50. No significa precisión 100 % ni recall de incidentes. Un retraso de vídeo cero solo indica que se eligió el frame del comienzo anotado: faltan captura, inferencia, comunicación y entrega de la alerta.

Los tramos que empiezan en el primer frame están censurados a la izquierda; los que siguen abiertos al terminar, a la derecha. Se conservan y se contabilizan explícitamente. Su inicio medido sigue siendo el primer positivo disponible, no un inicio físico demostrado fuera del clip. `end_frame_exclusive` es un límite de índices; no extrapola un timestamp futuro.

Un denominador vacío da `null`. La media incremental evita desbordar una suma de retrasos grandes finitos. `merge(other)` solo admite evaluadores distintos y terminados: suma conteos y pondera la media por tramos observados, no por sesiones. Corresponde al llamante garantizar datos disjuntos y la misma semántica. Para evitar cancelación cuando los pesos son muy desiguales, el merge toma como base el grupo con más tramos observados; si el acumulador está vacío, copia la media. El [experimento 028](EXPERIMENTO_028.md) reproduce el caso extremo y mide el pequeño coste adicional, sin modificar tiempos ni unidades. Los contadores son de tamaño fijo; no hay historial de frames o tramos. El límite de memoria probado con tracemalloc no representa RSS.

## Barrido reproducible

```bash
python -m sanvic.presence_experiment --output-dir reports/presence-run
```

Procesa 200 escenarios de 100 frames a 25 FPS: 25 fases, cuatro duraciones y dos fondos. Sin `--model` no se carga una red. Las reglas fijas se reutilizan desde `DetectionSession` con un adaptador sin inferencia; su contador interno no se presenta como forwards neuronales. El control de ráfaga y su segundo límite de pico son los mismos que en la CLI.

Contraste neuronal opcional, con archivo aprobado proporcionado explícitamente:

```bash
python -m sanvic.presence_experiment --output-dir reports/presence-neural --model models/public/yolox_s.onnx --max-neural-forwards 160
```

El subconjunto está fijado antes de los resultados: fases 0/24, duraciones 5/25 frames, ambos fondos. Se carga un solo modelo. Si varias políticas admiten un frame, comparten el resultado de ese forward; no se reutiliza en otro frame. El estudio no permite comparar tiempos neuronales entre políticas. Si se agota el presupuesto antes de completar el subconjunto, falla el estudio: no devuelve una evaluación truncada favorable.

El directorio debe ser nuevo y su padre existir. Las salidas se preparan antes de cargar el modelo y se publican tras completar y serializar el estudio:

- `experiment.json`: configuración, versiones, hashes, agregados y grupos por duración/fondo.
- `cases.jsonl`: configuración y una fila por caso, índices admitidos, tramos, contadores y contraste neuronal cuando corresponda; footer obligatorio.
- `reference.jsonl`: todos los frames del barrido con anotaciones geométricas independientes del detector.
- Con modelo, `neural-reference.jsonl`: solo los frames de los ocho casos del contraste; `predictions.jsonl`: todas las inferencias únicas de la unión de políticas, incluidas las vacías.

La unión de predicciones no es el export de una política individual. Para contrastar su evaluación, filtrar esa unión por los índices admitidos de la política en `cases.jsonl`, conservar manifiesto y footer correcto, y evaluar contra `neural-reference.jsonl` con el evaluador JSONL existente. No compararla con la referencia completa de 200 casos para presentar resultados del subconjunto.

Las APIs con sinks escriben filas provisionales hasta un retorno correcto. La CLI usa temporales exclusivos y no anuncia éxito ante un fallo. Se mantienen los límites de enlaces duros y ausencia de transacción entre varios destinos ante una carrera o fallo de E/S. Una ejecución fallida puede dejar el directorio vacío; elegir otro nombre al reintentar.

Los casos son variantes correlacionadas de un dibujo. Sus fracciones son descriptivas de esa cuadrícula: no intervalos de confianza, muestras independientes ni precisión real. Los recursos del estudio compartido incluyen generación, JPEG, evaluación y, si se activa, carga/inferencia; no miden energía o RSS. Protocolo y resultados en [EXPERIMENTO_007.md](EXPERIMENTO_007.md).
