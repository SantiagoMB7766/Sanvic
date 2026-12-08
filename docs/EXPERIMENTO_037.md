# Experimento 037 — barrido de intervalos para evaluación temporal offline

El IoU temporal de intervalos disjuntos o tangentes es cero. Dado el
umbral estrictamente positivo, estas parejas jamás son elegibles.
Ordenar los extremos y mantener conjuntos activos permite enumerar
cada solapamiento positivo exactamente una vez, con final antes de
inicio en empates. Se calcula el mismo IoU y se ordenan las mismas
tuplas (-IoU, índice) por referencia, preservando incluso las elecciones
deterministas de matching y el retardo condicionado a aciertos.

Para n*m < 4096 se conserva el camino anterior. En conjuntos mayores,
un recorrido de extremos cuenta solapamientos y vuelve al camino
directo si superan n*m/4, antes de acumular candidatos. Son límites
internos de coste, no umbrales de evaluación ni parámetros operativos.
En el caso disperso el coste antes de ordenar las filas es
O((n+m) log(n+m) + k), k solapamientos positivos, y el espacio es
O(n+m+e), e aristas elegibles. El caso denso conserva el coste original
más la preparación del barrido. No se modifica matching ni temporal.py.

Reproducir con el lock y `python docs/experiments/037-event-sweep.py`.
Siete repeticiones alternando orden, seis condiciones (dispersas y
densas), comparación de la misma construcción del grafo y mil
comparaciones adicionales exactas de grafo y matching. Las medidas
no incluyen inferencia, captura ni consumo de energía. No se
acredita eficacia de detección de incidentes.
