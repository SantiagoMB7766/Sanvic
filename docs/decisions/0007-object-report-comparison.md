# 0007 — Comparar informes completos sin retener sesiones

Fecha: 2026-12-06. Estado: implementado.

Los informes por sesión permiten observar errores, pero comparar porcentajes de archivos con distinta cobertura o referencia puede producir conclusiones engañosas. Se necesita comprobar el contrato de evaluación antes de calcular diferencias y conservar el procesamiento incremental.

Se añade `SessionReportReader`, reutilizando el parser JSONL acotado extraído del lector de frames sin modificar su formato. Valida schemas, conteos, ratios, clases, orden, cobertura, capacidades y suma de sesiones contra el footer. Un fallo impide reanudar el lector como si el resultado fuese completo. Solo una finalización válida habilita el resumen y el hash del informe.

El comparador alinea las sesiones de ambos lectores y exige los mismos parámetros, partición, hash de anotaciones y soportes anotados por sesión/clase. Devuelve diferencias candidato−base a partir de conteos y permite escribir un JSONL incremental por sesión. No conserva listas de sesiones ni vuelve a ejecutar matching o el detector. Los hashes del informe y las predicciones conservan trazabilidad; no autentican sus autores ni la calidad del corpus.

El resultado no decide un ganador ni estima intervalos/p-valores: los frames y las sesiones pueden compartir contexto y no ser independientes. Los ratios indefinidos y sus diferencias siguen siendo `null`. La partición declarada y el tamaño del vocabulario no verifican ausencia de contaminación ni equivalencia semántica entre adaptadores.

La publicación exclusiva reutiliza `new_output`. Se validan ambos archivos antes de publicar el resultado o imprimirlo; las filas del sink de API son provisionales. No hay transacción atómica entre varios destinos ante un fallo de publicación. Las pruebas incluyen diferencias matemáticas conocidas, casos incompatibles/corruptos, fallos tardíos sin publicación, corpus vacío, 1000 clases, 10.000 sesiones y regresión del lector de frames. No se añaden dependencias ni se afirma una mejora neuronal real o un ahorro de energía.

Pendiente: aplicar el comparador a ensayos reproducibles de frecuencias sobre escenas sintéticas con referencias independientes de las predicciones, ampliar corpus y diseñar incertidumbre agrupada con datos adecuados.
