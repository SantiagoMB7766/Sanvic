# Evaluación temporal

IoU temporal: intersección de intervalos dividida por unión. Umbral 0.3 por defecto. Se construye un grafo bipartito entre eventos de referencia y predicciones; existe una arista cuando el IoU alcanza el umbral.

Para intervalos solapados, la unión es el intervalo entre el menor inicio y el mayor final. Se usa directamente su longitud en el denominador, evitando sumar duraciones que pueden desbordar aunque los extremos sean finitos. Para intervalos disjuntos o que solo se tocan, el numerador es cero. Los extremos no negativos y finitos garantizan que la longitud del casco sea positiva y finita. Dos intervalos [0,1e308) idénticos dan IoU 1; también se comprueban subnormales, intervalos desplazados grandes y un oráculo racional independiente. La precisión sigue limitada por float.

El emparejamiento uno a uno maximiza el número de pares válidos mediante caminos aumentantes iterativos (teorema de Berge). Así no se pierden aciertos por elegir primero la arista con mayor IoU. El orden local favorece mayor IoU y es determinista, pero no maximiza la suma de IoU ni minimiza el retraso. El retraso puede depender de la asignación elegida.

Ejemplo reproducible: referencias [0,10), [5,15); predicciones [0,12), [0,4); umbral 0.3. El algoritmo voraz previo daba un acierto. El nuevo devuelve dos, sin falsos positivos ni omisiones. Los tests contrastan el algoritmo con búsqueda exhaustiva en los 512 grafos bipartitos de tamaño 3+3 y verifican un camino de longitud grande sin recursión.

Complejidad: O(RP) para evaluar pares de R referencias y P predicciones, más ordenación de vecinos y O(R(E+R+P)) como cota conservadora de las búsquedas en un grafo con E aristas. Memoria O(E+R+P). Destinado a evaluación offline de conjuntos pequeños; para corpus grandes, segmentar por sesión o estudiar algoritmos más eficientes.

Las métricas son por evento, no por fotograma. Predicciones no emparejadas son falsos positivos. La tasa de falsos positivos usa horas observadas. El retraso de inicio solo se calcula para aciertos, con anticipaciones truncadas a cero. No extrapolar tasas a partir de pruebas cortas. El método no mide por sí mismo la precisión de un detector ni el tiempo real de entrega de alertas. Los tests usan intervalos artificiales.

Si una duración positiva tan pequeña produce una tasa horaria fuera del rango finito de float, se lanza `ValueError` en vez de devolver infinito o un valor truncado. Una duración subnormal sin falsos positivos puede dar tasa cero válida. No se convierten tasas no representables en ausencia de errores.
