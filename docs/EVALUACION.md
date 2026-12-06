# Evaluación temporal
IoU temporal: intersección de intervalos dividida por unión. Emparejamiento uno a uno por IoU descendente; umbral 0.3 por defecto. Los duplicados son falsos positivos. El método voraz es reproducible pero no garantiza máxima cardinalidad; investigar emparejamiento bipartito óptimo para eventos solapados.

Las métricas son por evento, no por fotograma. La tasa de falsos positivos usa horas observadas. El retraso de inicio solo se calcula para aciertos, con anticipaciones truncadas a cero. No extrapolar tasas a partir de pruebas cortas. Los tests usan intervalos artificiales.
