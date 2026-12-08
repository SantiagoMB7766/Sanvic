# Experimento 036 — estabilidad numérica y evaluación de multiconjuntos

La predicción escalar mantiene el factor de raíz cuadrada del residuo.
Calcular primero el factor adimensional de incertidumbre evita una
división subnormal prematura; se comprueba un caso contra el oráculo
Decimal de ajuste por lotes. No implica calibración de predicciones reales.

En la evaluación de objetos, si los dos multiconjuntos de cajas de una
clase son exactamente iguales tras filtrar el score, existe un
emparejamiento perfecto de IoU 1, aunque el orden sea distinto. Se
conservan duplicados (Counter, no set), umbral inclusivo y los recuentos.
El camino general se conserva para multiconjuntos distintos. No se
modifica la función de emparejamiento temporal, que expone retardos.

Reproducir con el lock y `python docs/experiments/036-math-baseline.py`.
Siete repeticiones alternando orden por tamaño, entradas sintéticas
de 16/64/256/500 cajas distintas permutadas, 1500 comparaciones
adicionales de cardinalidad con el grafo anterior, y caso subnormal.
La variante grafo mide el cálculo previo sin envoltorio del evaluador;
la variante nueva incluye construcción de objetos y resumen, por lo
que el tiempo no es una comparación exacta del evaluador completo.
El caso idéntico ordenado sigue usando la comparación lineal. El
camino de multiconjunto cuesta memoria O(n) y tiempo esperado O(n);
el camino general conserva su coste. Las mediciones no describen
inferencia ni rendimiento en cámara. No se cambia ningún contrato
de evaluación, modelo, dato autorizado ni umbral operativo.
