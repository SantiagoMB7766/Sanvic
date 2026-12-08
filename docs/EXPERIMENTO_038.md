# Experimento 038 — selección parcial estable de candidatos

YOLOX y NanoDet conservan solo los primeros k candidatos por score.
Cuando existen al menos 2048 candidatos y más de 4k, se obtiene el
score de corte mediante partición, se conservan todos los superiores
y se eligen los primeros empates necesarios según índice original.
Si todas las puntuaciones son iguales, se devuelven directamente los primeros k índices, sin partición ni ordenación. Después se ordena el subconjunto de forma estable en los demás casos. La partición no
decide el desempate. El camino directo permanece para listas pequeñas.

Se preserva exactamente el orden anterior, incluidos empates en el
corte, dtype y puntuaciones. No se modifica la geometría, NMS,
frecuencia de inferencia, red neuronal, clases ni umbrales.
Coste esperado lineal de selección más O(k log k) de ordenación;
memoria auxiliar O(n). No equivale a una reducción de memoria global.

Reproducir con el lock y `python docs/experiments/038-stable-topk.py`.
Siete repeticiones alternando orden, cien llamadas por repetición;
100/3549/8400 puntuaciones aleatorias, discretas y todas iguales,
k=50/300/1000; mil comparaciones adicionales de índices exactos.
El primer candidato 0484868 pasó 623 pruebas focales y 1000 rankings equivalentes; en puntuaciones constantes la partición fue más lenta. Se añade el atajo exacto para ese caso y se repite el ensayo. Se ensaya ranking aislado, no forward, FPS físico ni energía. Las
regresiones prueban además float16/32/64, filtrado y salidas completas
de ambos decodificadores con tensores sintéticos.
