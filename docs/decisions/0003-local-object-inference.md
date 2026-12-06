# ADR 0003 — Inferencia de objetos local y selectiva

Usar inicialmente OpenCV DNN CPU, ya disponible en las dependencias, para un único export raw de YOLOX-S de OpenCV Zoo. La elección permite validar una integración reproducible con contrato y licencia declarados; no demuestra que YOLOX-S sea el mejor modelo para el producto. No se añaden Torch, ONNX Runtime ni servicios externos.

Exigir tamaño y SHA-256 del archivo local antes del parser. Pasar al parser los bytes ya verificados. No descargar automáticamente, aceptar modelos arbitrarios ni subir pesos al repositorio. Registrar la procedencia y la licencia del artefacto exacto.

Mantener el motor ligero, el segmentador temporal y el detector separados. La red recibe fotogramas seleccionados, con presupuesto independiente de 1 inferencia/s por defecto. Un ensayo mostró que aplicar la red a las 58 muestras de 12 s sintéticos tardaba más que el tiempo de vídeo; se incorpora y mide el presupuesto sin afirmar conservación de recall.

Acotar candidatos de NMS, detecciones por fotograma y cola de metadatos. Rechazar salidas incompatibles/no finitas. No convertir scores en probabilidades calibradas ni conteos acumulados por fotograma en individuos únicos. No conservar imágenes o identidades en el registro de objetos.

Mantener CI sin descargas de pesos. Probar contratos con datos matemáticos y ejecutar una prueba opt-in del modelo real cuando se proporciona explícitamente. Documentar el ensayo local, la falta de corpus anotado y los recursos no medidos. El siguiente paso será evaluación por clase y comparación con un modelo menor, bajo métricas conjuntas de precisión y recursos.
