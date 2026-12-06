# 0006 — Informes incrementales por sesión

Fecha: 2026-12-06. Estado: implementado.

El resultado global de objetos no muestra en qué sesiones se concentran los errores. Guardar una lista de resultados de todas las sesiones en memoria rompería el procesamiento incremental del corpus. Volver a ejecutar el matching para cada nivel de agregación duplicaría trabajo innecesario.

Se añade un sink JSONL opt-in al evaluador y `--sessions-report` a la CLI. Un acumulador contiene la sesión actual y se fusiona con el global al terminarla. La fusión exige la misma configuración y suma conteos, sin recalcular el matching ni promediar ratios. Después se descarta la sesión. Las omisiones por muestreo se mantienen como predicciones vacías y se informa de cobertura por sesión.

La partición se declara expresamente con `train`, `validation` o `test`. No se infiere del nombre del archivo ni se considera una garantía de ausencia de contaminación. Los hashes completos de anotaciones/predicciones se conservan en el resumen del footer. La futura comparación de configuraciones deberá validar referencia, partición, parámetros, sesiones y totales antes de calcular diferencias.

La CLI escribe provisionalmente junto al destino y publica solo cuando ambas entradas y el footer se han validado, reutilizando la salida exclusiva existente. La API de sink permite archivos o consumidores propios, pero sus filas previas al retorno son provisionales. No hay transacción de publicación entre dos archivos diferentes, ni garantía de durabilidad eléctrica. La memoria del evaluador depende de las clases y capacidad por frame, no del número de sesiones; el informe en disco crece con sus filas. La infraestructura de salida conserva los límites de bytes por fila existentes.

La validación cubre sumas por clase/micro, cobertura con frames omitidos o inferidos vacíos, ratios indefinidos, corpus vacío, partición explícita, incompatibilidad de acumuladores, errores de cierre tardíos sin publicación, protección de salidas y 10.000 sesiones generadas sin historial retenido. El test de memoria usa `tracemalloc`, no mide RSS, memoria nativa ni energía. Las pruebas matemáticas no estiman precisión neuronal real. No se añaden dependencias.

Quedan pendientes el comparador de configuraciones y la estimación de incertidumbre por grupos cuando existan sesiones suficientes y un diseño de muestreo adecuado; no se asume independencia de frames ni de sesiones por su simple etiqueta.
