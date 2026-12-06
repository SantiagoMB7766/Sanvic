# Anotaciones, exportación y evaluación JSONL

Se puede evaluar un corpus ordenado sin cargarlo completo. `sanvic.object_dataset` valida un registro por línea y `sanvic.evaluate_objects` alinea dos flujos por `(session_id, frame_index)`. Se mantienen un registro de cada entrada, los contadores por clase y las estructuras acotadas del frame que se compara; no un historial de sesiones o imágenes.

## Ejemplo ejecutable sin pesos

```bash
python -m sanvic.evaluate_objects --annotations examples/objects/reference.jsonl --predictions examples/objects/predictions.jsonl
```

Son datos matemáticos construidos, no predicciones neuronales. El resultado esperado es 1 TP, 1 FP, 1 FN y precisión/recall/F1 de 0.5. La fila 1 anotada no tiene predicción; la fila 2 declara fondo sin objetos y recibe una predicción falsa. Los archivos de ejemplo no contienen imágenes ni personas.

## Formato versión 1

Referencia:

```jsonl
{"kind":"manifest","schema_version":1,"role":"reference"}
{"kind":"frame","session_id":"scene01","frame_index":0,"objects":[{"class_id":11,"box":[0.2,0.1,0.8,0.7]}]}
{"kind":"end","records":1}
```

Predicciones:

```jsonl
{"kind":"manifest","schema_version":1,"role":"predictions","score_floor":0.4}
{"kind":"frame","session_id":"scene01","frame_index":0,"objects":[{"class_id":11,"box":[0.21,0.1,0.79,0.7],"score":0.9}]}
{"kind":"end","records":1}
```

Cada línea es un objeto JSON UTF-8. El manifiesto admite además un diccionario `metadata`; los demás campos son estrictos. `score_floor` declara el umbral mínimo aplicado al exportar. No se permite evaluar por debajo de él ni escribir predicciones con score inferior: los objetos ya descartados no pueden recuperarse cambiando un umbral de evaluación.

`PredictionWriter` valida ese diccionario antes de escribir el manifiesto. Rechaza tipos no JSON, números no finitos y conversiones de claves que crearían duplicados, también dentro de listas/diccionarios anidados. Esta comprobación se hace una vez por flujo, no por frame; se conserva el límite de bytes de la línea completa.

Las cajas son xyxy normalizadas a [0,1], finitas y de área positiva. Clase entera entre 0 y 79 por defecto, no booleana; score numérico finito en [0,1]. Se usan índices contiguos del modelo (0 = person, 11 = stop sign), no los category_id dispersos del dataset COCO original; cualquier importador debe convertirlos explícitamente. Cada frame contiene una lista `objects`, que puede estar vacía para declarar fondo o una inferencia sin detecciones.

Los registros deben estar estrictamente ordenados por ID de sesión y número entero de frame. El orden de sesiones es lexicográfico, no numérico natural. No se admiten duplicados, retrocesos, campos desconocidos, claves JSON duplicadas, NaN/inf o líneas vacías. Los IDs de grabación son seudónimos técnicos de 1–64 caracteres ASCII (letras, números, punto, guion o guion bajo; el primero alfanumérico). No usar nombres, DNI ni identidades personales. El índice es entero no negativo inferior a 2**63, con origen cero para exportaciones de la CLI.

Límite por línea: 262144 bytes incluyendo su terminador si existe; por frame, 500 objetos por defecto. La API puede reducir el límite de línea y configurar hasta 1000 clases/cajas dentro de los límites del evaluador. Se limita la lectura antes del parser. El footer `end` es obligatorio, su contador debe coincidir y no puede haber datos posteriores. Se rechazan archivos truncados; un lector que falla no se puede reanudar como si la validación hubiese sido correcta.

## Exportar inferencias completas

Tras obtener explícitamente el modelo local aprobado:

```bash
python -m sanvic.cli --source synthetic_stop_sign --seconds 2 --model models/public/yolox_s.onnx --objects-jsonl reports/stop-inferences.jsonl --session-id stop-sign-demo --max-object-frames 1
```

Crear previamente `reports/`. La salida JSONL conserva cada frame realmente inferido, incluso si no contiene objetos, con índice del frame decodificado original; no depende de la cola acotada del informe. Los frames descartados por muestreo/cadencia no generan registros. No son cajas interpoladas ni observaciones de los frames omitidos.

El manifiesto conserva metadatos del modelo, configuración del motor y cadencia sin rutas privadas. El registro no incluye vídeo ni identidades. `--session-id` debe identificar exactamente la misma grabación/cámara que las anotaciones. Los índices no alinean automáticamente grabaciones diferentes, frames perdidos antes de decodificar o vídeo de frecuencia variable; esto requiere preparar/validar el corpus. No se ha implementado alineación por PTS ni asociación entre cámaras.

Los exports y los informes del nuevo evaluador exigen rutas nuevas: no reemplazan archivos existentes. Se escriben temporalmente junto al destino y se publican completos mediante enlace duro exclusivo. Un error manejado elimina el temporal y no publica el archivo parcial; una carrera con otro escritor conserva el destino que ya exista. El sistema de archivos debe soportar enlaces duros; si no, se falla sin sobrescribir. No se garantiza durabilidad ante pérdida eléctrica ni limpieza de temporales tras terminar el proceso de forma abrupta.

Un enlace simbólico colgante también ocupa el destino y se rechaza antes del trabajo de CLI/evaluación/comparación. La CLI reserva el temporal del export antes de cargar el modelo; una carpeta inexistente o no escribible no provoca una carga neuronal inútil. La publicación sigue esperando al resultado completo.

## Política de cobertura y métricas

Toda anotación se evalúa. Si falta un registro predicho, se usan predicciones vacías y los objetos anotados cuentan como FN. `missing_prediction_frames` no distingue por sí solo muestreo, pérdida de captura o parada anticipada. Una predicción sin anotación correspondiente causa error; no se presupone que una fila no anotada sea fondo ni se omite silenciosamente de la evaluación.

Para un corpus anotado de forma dispersa, preparar explícitamente el flujo de predicciones para ese ámbito y declarar la cobertura. Nunca sustituir una exportación completa por la cola truncada del JSON de métricas. El resultado incluye el ámbito `all_annotated_frames`, sesiones contadas, frames alineados/ausentes y SHA-256 de ambos archivos completos. Los hashes permiten identificar las entradas utilizadas; no certifican la calidad de las anotaciones ni autentican su autor.

Los resultados son instancias de objetos por frame anotado. Si un objeto permanece 50 frames y solo hay inferencia en dos, puede resultar frame recall 2/50 aunque ambos frames inferidos sean correctos. Eso no es recall de acontecimientos ni conteo de individuos. Ver protocolo de matching y límites estadísticos en [EVALUACION_OBJETOS.md](EVALUACION_OBJETOS.md).

El evaluador solo devuelve el resultado global y publica archivos después de validar ambos flujos completos. La comparación de configuraciones ya está implementada mediante [COMPARACION_OBJETOS.md](COMPARACION_OBJETOS.md). No calcula incertidumbre suponiendo que los frames son independientes. Los ensayos 1/5 FPS y ráfaga están registrados en EXPERIMENTO_003/005; sigue pendiente ampliar fases/duraciones/fondos y, con muestras adecuadas, incertidumbre agrupada por sesiones.

## Informes incrementales por sesión

```bash
python -m sanvic.evaluate_objects --annotations examples/objects/reference.jsonl --predictions examples/objects/predictions.jsonl --sessions-report reports/sessions.jsonl --partition test
```

Crear previamente `reports/` y elegir una ruta nueva. `--partition` es obligatorio con `--sessions-report` y admite `train`, `validation` o `test`; no se admite sin ese informe. Es una declaración de quien prepara el corpus, no una verificación de que no haya sesiones compartidas entre particiones. Para comparar configuraciones habrá que conservar exactamente las mismas anotaciones, partición y umbrales.

El JSONL de salida tiene un manifiesto con `role=session_object_evaluation`, `schema_version=1`, partición, ámbito y parámetros del evaluador; una fila `kind=session` por sesión anotada, en orden lexicográfico; y un footer `kind=end` con el número de sesiones y `summary`, idéntico al resumen global mostrado en stdout. Ese resumen contiene SHA-256 de ambas entradas completas y el suelo de score exportado. No se incluyen rutas, cajas ni imágenes. Los IDs siguen siendo los seudónimos del corpus. Un corpus vacío produce manifiesto y footer, sin inventar una sesión vacía.

Cada sesión contiene `session_id`, `frames_evaluated`, `aligned_prediction_frames`, `missing_prediction_frames`, protocolo/umbrales, conteos y ratios `micro` y `per_class`. Un frame inferido sin objetos cuenta como alineado; un frame sin registro predicho cuenta como ausente, incluso si su anotación está vacía. Una sesión sin predicciones conserva todos sus FN. Un denominador cero da `null`, no un cero artificial.

Los totales se obtienen sumando TP/FP/FN y calculando después los ratios; no se promedian precisiones de sesiones de distinto tamaño. El matching se ejecuta una sola vez por frame. Se conservan contadores globales y de la sesión actual, más una fila de cada entrada: la memoria del evaluador no crece con el número de sesiones o frames. El almacenamiento del informe sí crece con el número de sesiones/clases presentes. El informe es opt-in y no cambia el esquema del resumen global anterior.

API: `evaluate_streams(..., session_report=handle, partition="test")`. Las filas escritas al `handle` son provisionales hasta que la llamada termine correctamente y escriba el footer. La API no controla la publicación del sink proporcionado: para archivos usar `new_output`, como hace la CLI. Ante un fallo tardío de validación la CLI elimina el temporal y no publica el informe. Si se piden también `--report` y `--sessions-report`, las rutas deben ser distintas; cada archivo se publica de forma exclusiva, pero no existe una transacción atómica entre ambos ante una carrera o fallo de E/S al publicarlos. No usar informes sin footer como evidencia completa.

`ObjectEvaluator.merge(other)` suma acumuladores con los mismos IoU, umbral, vocabulario y capacidad; rechaza configuraciones incompatibles y la fusión consigo mismo antes de modificar conteos. Corresponde al llamante garantizar que los frames sean disjuntos: no se retienen sus IDs para detectar solapamientos.

Las sesiones pueden compartir contexto y no ser independientes. Este informe no estima intervalos, significación estadística ni precisión real del detector. Tampoco crea un corpus representativo ni sustituye anotaciones revisadas. Decisión y límites en [0006-session-object-reports.md](decisions/0006-session-object-reports.md).

## Prueba de integración con el modelo real

Se ejecutó la demo STOP de 2 s (50 frames a 25 FPS) con presupuesto neuronal de 1 FPS, modelo YOLOX-S verificado y cola de informe limitada a un frame. Se exportaron dos filas inferidas completas, aunque el informe solo retuvo una. La referencia de 50 filas se creó a partir de los píxeles rojos/blancos dibujados de la cara de la señal, sin usar cajas predichas y excluyendo el poste. Caja normalizada: (0.23125,0.16875,0.76875,0.70625).

Con score 0.4 e IoU 0.5 se obtuvieron 2 TP, 0 FP y 48 FN: precisión por frame 1.0, recall 0.04 y F1 0.076923. Son medidas de este dibujo repetido y de esta política de muestreo; no una estimación de precisión real, incidentes, personas únicas o independencia estadística. No se ha medido energía ni RSS del modelo en esta tarea.
