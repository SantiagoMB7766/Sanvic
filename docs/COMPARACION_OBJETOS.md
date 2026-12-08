# Comparación de configuraciones por sesión

`sanvic.compare_objects` compara dos informes completos generados por `sanvic.evaluate_objects --sessions-report`. Funciona localmente sin pesos, imágenes, descargas ni dependencias nuevas. Lee una sesión de cada archivo y mantiene contadores por clase, sin acumular todo el corpus.

## Uso

Evaluar cada flujo de predicciones frente al mismo archivo de anotaciones y con los mismos umbrales, conservando las omisiones por muestreo:

```bash
python -m sanvic.evaluate_objects --annotations annotations.jsonl --predictions predictions-base.jsonl --sessions-report reports/base.jsonl --partition test
python -m sanvic.evaluate_objects --annotations annotations.jsonl --predictions predictions-candidate.jsonl --sessions-report reports/candidate.jsonl --partition test
python -m sanvic.compare_objects --baseline reports/base.jsonl --candidate reports/candidate.jsonl --report reports/comparison.json --sessions-report reports/deltas.jsonl
```

Crear `reports/` antes. Las salidas requieren rutas nuevas y distintas. Sin opciones de salida, el resumen se imprime en stdout; `--sessions-report` añade JSONL con diferencias por sesión. Para probar el recorrido sin pesos, sustituir anotaciones/predicciones por los ejemplos matemáticos de `examples/objects/` en ambos comandos: comparar el mismo resultado produce diferencias cero en los ratios definidos. Eso comprueba integración, no una mejora del detector.

## Condiciones para comparar

`SessionReportReader` valida schemas exactos versión 1, números finitos, enteros no booleanos no negativos, clases canónicas en el vocabulario declarado, orden lexicográfico sin duplicados, sesiones con al menos un frame, cobertura alineada+ausente=anotada, capacidades por frame y conteos micro iguales a la suma por clase. Los ratios deben coincidir con los conteos, con tolerancia relativa 1e-12 y absoluta 1e-15 para serialización numérica; los ratios sin denominador deben ser `null`. Se validan footer, ausencia de datos posteriores y totales por clase/cobertura iguales a la suma de las sesiones.

Se exige la misma partición, ámbito, IoU, umbral de score, número de clases y capacidad por frame, así como las mismas sesiones y número de frames anotados en cada una. Se comprueba también que TP+FN por clase coincida entre configuraciones en cada sesión. El SHA-256 de referencia debe ser idéntico: archivos semánticamente equivalentes pero serializados de forma diferente se rechazan. Los suelos de score exportados pueden diferir si ambos permiten evaluar al umbral común; se registran ambos.

La partición es declarada, no demuestra que ajuste y test sean disjuntos. Los índices de clase deben significar lo mismo en ambos modelos; igual número de clases no certifica una conversión correcta de vocabulario. Los hashes comprueban identidad declarada/reproducibilidad, no autoría, calidad de anotaciones ni ausencia de manipulación deliberada. Conservar los archivos originales, configuración/modelo y procedencia autorizada.

## Resultados e interpretación

Las diferencias siempre son **candidato menos base**. Se incluyen resultados micro de ambos, diferencias de TP/FP/FN, precisión/recall/F1, frames alineados/ausentes y diferencias por clase. Los ratios se recalculan desde conteos validados. Si no se solicita JSONL por sesión, se comprueba igualmente el soporte de referencia por clase en cada sesión, pero solo se construyen deltas para el resumen global. Con o sin JSONL se validan los dos flujos completos y no se reutilizan ratios almacenados sin recalcular. Medición del bloque posterior a la validación en [EXPERIMENTO_022.md](EXPERIMENTO_022.md). Si un ratio es indefinido en cualquiera de los lados, su diferencia es `null`; las diferencias de conteos siguen disponibles. Una diferencia de recall de 0.1 equivale a 10 puntos porcentuales, no a una mejora relativa del 10 %.

El resumen incluye parámetros, protocolo, ámbito, partición, número de sesiones y huellas SHA-256 de las anotaciones, predicciones e informes completos. El JSONL opcional contiene un manifiesto de comparación, una fila `session` por sesión y un footer `end` con el resumen global. Las filas por sesión conservan resultados micro/cobertura de ambos y diferencias por clase; los resultados absolutos por clase permanecen en los informes originales.

Se mantiene la cobertura: inferir más frames puede aumentar TP y reducir FN a cambio de más procesamiento. Inferir menos puede ocultar detecciones y también FP; comparar solo precisión puede favorecer una configuración que omite casi todo. No se elige un ganador automáticamente ni se afirma significación estadística. Los resultados son instancias por frame, no individuos únicos, acontecimientos ni culpabilidad.

## Recursos y publicación

El estado de lectura/comparación es O(C) con C clases (hasta 1000), independiente del número de sesiones. Se reutilizan el parser JSONL y las funciones de conteos existentes; no se vuelve a ejecutar matching ni inferencia neuronal. Se mantiene el límite de 262144 bytes por línea y lectura previa al parser. El disco del informe opcional crece con sesiones y clases presentes. Las pruebas de 10.000 sesiones usan un sink que descarta filas y `tracemalloc`; no miden RSS, buffers nativos ni energía.

La API `compare_reports(baseline, candidate, session_report=handle)` devuelve un resumen únicamente tras validar ambos archivos completos. Sus filas de sink son provisionales hasta que retorne correctamente y escriba el footer; envolver archivos de API en `new_output`. La CLI publica desde un temporal exclusivo y no imprime resultados parciales ante fallos de validación, incluso si difieren los hashes descubiertos al final. No sobrescribe archivos existentes. Las dos salidas son publicaciones independientes: una carrera o fallo de E/S puede publicar una antes de fallar la otra. Se requieren enlaces duros; no se garantiza durabilidad eléctrica ni limpieza tras terminación abrupta.

Siguiente paso: experimento reproducible de frecuencias neuronales sobre varias escenas sintéticas anotadas desde su geometría, seguido de recreaciones consentidas. Estimar incertidumbre agrupada solo con un diseño y sesiones adecuados; dividir un vídeo en fragmentos no los hace independientes. Decisión: [0007-object-report-comparison.md](decisions/0007-object-report-comparison.md).
