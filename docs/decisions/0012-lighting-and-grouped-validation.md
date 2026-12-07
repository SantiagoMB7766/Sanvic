# 0012 — Compensación opcional y validación por grupos

Estado: implementada el 7 de diciembre de 2026.

Los cambios globales de brillo pueden consumir muestreo/ráfagas sin aportar una aparición relevante. Se añade una mediana inferior de diferencias en rejilla de hasta 1024 puntos, usando aritmética con signo, para compensar el indicio de movimiento. No altera píxeles entregados al detector ni el umbral previo de 24. Supone mayoría de fondo y puede cancelar un cambio dominante de primer plano; se conserva apagada por defecto.

El reset por hueco es opcional en el motor y se comparte en CLI con episodios/ráfagas. El evaluador de presencia permite un umbral explícito, cierra con censura ante huecos y rechaza fusiones con configuraciones distintas. No se infieren frames o continuidad dentro del intervalo desconocido.

Se añade un corpus por grupos, separado en validation y test antes de los resultados, con negativos, distractores, apariciones repetidas y huecos. Se rechazan grupos compartidos, IDs duplicados y streams de timestamps/píxeles idénticos renombrados. Las relaciones entre variantes del mismo dibujo permanecen; no se afirma IID, ajuste neuronal o precisión real.

Los perfiles se comparan con el mismo reset de huecos y reglas; solo cambia la compensación. Parámetros fijos antes del test. Un subconjunto neuronal predeclarado comparte resultados únicamente dentro del mismo frame y tiene un máximo de intentos; agotar presupuesto invalida el resultado completo.

Las mediciones muestran menos JPEG/admisiones y mayor CPU ligera. Se documentan ambos, sin presentar una optimización uniforme. Para futuros cambios de modelo se mantendrán comparaciones aisladas, anotaciones/particiones compatibles y controles de recursos. La corrección del manifest público del lector protege la estabilidad del contrato de validación; no convierte sus hashes en firmas autenticadas.
