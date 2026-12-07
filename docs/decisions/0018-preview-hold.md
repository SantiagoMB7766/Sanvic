# 0018 - Caché gráfica acotada entre inferencias

Fecha: 2026-12-07. Solicitud explícita de Santiago, #63. Pendiente de integración.

La CLI convertía `None` en `()` y dibujaba cajas solo en fotogramas inferidos. A 1 inferencia/s con una webcam fluida esto causaba destellos demasiado breves para leer los scores. Se conserva exclusivamente la última detección en una caché de presentación; no se aumenta cadencia, no se hace tracking y no se reutilizan cajas como predicciones del siguiente frame.

Caducidad por fuente y reloj monotónico, 1,5 s por defecto y máximo 5 s; 0 recupera la visualización solo en frames inferidos. Un vacío explícito borra, y tamaño/hueco invalidan posiciones antiguas. La edad aparece en pantalla y los scores se identifican como no calibrados. La caché no retiene frames/historial y respeta la capacidad de detecciones existente.

La modificación mínima de cli.py y la nueva preview.py mantienen contratos de captura/JSONL y pruebas de omisiones. Se registró su alcance frente a la PR #62 y se verificó compatibilidad sin modificar la rama de Miguel. El frontend de producto sigue siendo su responsabilidad.

El lanzador se entrega con código propio en una carpeta aislada y usa el entorno/modelo Windows ya preparado, para que la caché del lanzador anterior no siga ejecutando silenciosamente el código viejo. No se descarga o reinstala software, ni se alteran su copia, accesos o protecciones del sistema.
