# 0009 — Informes exclusivos y evaluación numérica estable

Fecha: 2026-12-06. Estado: implementado. Base de la revisión: main 324e342.

La revisión transversal reprodujo sobrescritura de archivos al guardar métricas, publicación de exports antes de terminar el resumen, detención de un perfil tracemalloc iniciado por otro llamante, IoU temporal incorrecto por desbordamiento y tasas horarias infinitas. También detectó booleanos aceptados como repeticiones y frames válidos omitidos al redondear duraciones sintéticas.

La CLI separa ejecución de publicación mediante una pila de contextos de salida: prepara temporales exclusivos, termina la fuente y el cálculo, serializa métricas y finalmente publica. Se reutiliza `new_output`; no se implementa una segunda política de sobrescritura. Benchmark adopta el mismo mecanismo. Se imprime el resultado tras publicar. Los errores de procesamiento/serialización revierten los temporales. Las publicaciones de dos destinos siguen siendo independientes ante errores de E/S.

La CLI solo detiene tracemalloc si lo inició ella. `python_trace_scope` distingue `run` y `caller_trace`; el segundo pico pertenece al perfil externo, que no se reinicia ni se detiene. El vaciado del export forma parte del tiempo de procesamiento; serialización de métricas y publicación posterior quedan fuera. Los experimentos históricos conservan su propio código/definición de tiempos y no se reescriben.

Para IoU temporal se usa la longitud del casco de intervalos solapados, equivalente a la unión y finita con extremos no negativos/representables. Se rechazan tasas horarias no representables en vez de ocultarlas. El generador rectangular usa techo y corte t < duración, coherente con las demás fuentes sintéticas.

El evaluador espacial filtra candidatos por IoU antes de ordenarlos, conservando el matching y sus desempates. Se reduce la lista temporal de candidatos, sin cambiar el peor caso denso. La medición comparativa y el oráculo exhaustivo de matching quedan en REVISION_001.md.

No se añaden dependencias ni se cambia el modelo o la política neuronal. Se mantiene como siguiente entregable la ráfaga neuronal acotada ya descrita en README. La revisión manual y las regresiones no prueban ausencia de todos los defectos ni sustituyen validación en hardware/corpus real y análisis de seguridad adicional.
