# 0013 — NanoDet verificado y comparación aislada

Estado: implementada el 7 de diciembre de 2026.

Un archivo menor no asegura menor coste total ni calidad suficiente. Se añade NanoDet FP32 como alternativa explícita, después de verificar licencia, puntero LFS y contrato del artefacto exacto. Los seis tensores reales tienen tres cabezas; no se presupone que una lista de anchors de un ejemplo describa todas sus salidas. Hash/tamaño preceden al parser nativo y se pasan los mismos bytes verificados. No se añade entrenamiento, servicio remoto ni dependencia de ejecución.

Se conserva el preprocesado RGB/normalización/letterbox del demo fijado, con límites para imágenes finas. Sanvic cambia el postprocesado a top-k global antes de geometría, softmax estable y NMS por clase, coherente con su detector previo. Las modificaciones y atribuciones se documentan; no se afirma equivalencia bit a bit con OpenCV Zoo.

La comparación usa tres repeticiones alternadas, un proceso nuevo por modelo/repetición, una carga y un warmup, presupuesto de intentos y timeout. Separamos tiempo de carga, warmup, inferencia, pipeline completo y arranque; RSS es el pico de todo el proceso, no tamaño del archivo ni memoria Python. No se mide energía. Cada worker conserva todas las referencias y omisiones, presencia emparejada y particiones por grupo, con exports que el padre vuelve a evaluar y comparar. Se rechazan cambios de código/entrada/admisión, deriva de predicciones y errores de cierre. No se acumula vídeo; solo resúmenes acotados del ensayo fijo.

El protocolo se registró en issue #44 antes de ejecutar: grupos0/3/5, negativos/single/repeat, raw/max5FPS, score0.4, IoU0.5 y máximo50/top300; 200 intentos por proceso incluyendo warmup. Son variantes relacionadas de un dibujo ya usado en ensayos; la etiqueta test no lo convierte en un test independiente de selección de modelos. Los scores tampoco están calibrados entre redes. No se ajustan umbrales mirando esos resultados.

NanoDet queda disponible para futuras evaluaciones, sin sustituir YOLOX-S. El siguiente entregable debe facilitar revisar un corpus externo local con anotaciones independientes, particiones por grupos y cobertura declarada; después incorporar recreaciones consentidas y contextos diversos. No se puede validar semántica de incidentes ni rendimiento general a partir del dibujo. Método y resultados en [EXPERIMENTO_009.md](../EXPERIMENTO_009.md).
