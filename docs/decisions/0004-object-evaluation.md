# ADR 0004 — Evaluación incremental de objetos

Reutilizar el matching de cardinalidad máxima de evaluación temporal, restringido a frame y clase. Medir precisión/recall/F1 para un punto fijo de score e IoU, sin presentarlo como COCO AP. La comparación de modelos requiere explicitar el protocolo para evitar resultados no comparables.

Usar cajas normalizadas validadas e IoU reescalado antes de multiplicar áreas. Limitar vocabulario y cajas por frame; conservar únicamente contadores agregados, sin imágenes ni anotaciones históricas. Validar el frame completo antes de modificar acumulados.

La selección de frames forma parte del sistema evaluado: los frames anotados omitidos aportan FN. No estimar intervalos de confianza asumiendo independencia de los fotogramas correlacionados. El lector de anotaciones/alineación y la incertidumbre agrupada por sesión quedan como próximos pasos explícitos.
