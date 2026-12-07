# 0011 — Separar presencia anotada, admisión y detección

Estado: implementada el 7 de diciembre de 2026.

El recall por frame mezcla la frecuencia de inferencia con los errores del detector. Una aparición breve puede omitirse entera o detectarse una vez con muchos frames positivos omitidos. Se necesita medir esas diferencias sin convertirlas en reconocimiento semántico de incidentes.

Se añade un acumulador incremental de tramos binarios anotados. Conserva una sola presencia abierta, devuelve los tramos cerrados y registra cobertura, primera observación y censura en límites de clip. Exige todos los frames consecutivos y tiempos crecientes; no interpola huecos. La media condicionada a observación se acompaña siempre de aciertos/omisiones y se fusiona con el peso correcto. `null` representa ratios o retrasos no definidos.

El barrido compara oportunidades de observación de 1 FPS, 5 FPS y ráfaga usando las reglas existentes. Solo un subconjunto predeclarado admite inferencia real; un límite explícito de forwards impide trabajo neuronal abierto y una ejecución truncada no produce un resultado completo. Los forwards del mismo frame se comparten entre políticas de un detector sin estado temporal, sin afirmar tiempos por política. No se comparte una predicción entre frames.

Se conservan los evaluadores de objetos para contar TP/FP/FN en todos los frames del subconjunto, incluidos los no inferidos. Se exportan referencia completa, referencia del subconjunto y unión de predicciones, para reconstruir cada política por sus índices y contrastarla de forma independiente.

No se cambia el motor ni la cadencia por defecto. Los escenarios no constituyen test independiente de una política ajustada sobre ellos, y la presencia binaria no cuenta personas u objetos únicos. Antes de ajustar políticas se necesita una partición de ajuste/test explícita y escenarios con distractores, controles negativos y apariciones repetidas; los resultados reales representativos siguen pendientes.
