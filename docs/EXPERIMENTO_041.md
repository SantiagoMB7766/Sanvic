# Experimento 041 — intermediarios de imagen

Mantenimiento sin cambios de contrato. El motor calcula la diferencia de la
rejilla de iluminación directamente en int16 y selecciona la mediana inferior
mediante partición in situ sobre un array privado. Conserva la rejilla, el
umbral, el redondeo y la hipótesis de mayoría de fondo. En los detectores, un
rectángulo que ya tiene tamaño correcto se copia directamente al canvas; de
lo contrario resize recibe como destino la ROI. Si OpenCV devuelve otro
objeto, se copia el resultado por seguridad. Padding y geometría intactos.

## Ensayo aislado ejecutado

Linux, Python 3.13.5, NumPy 2.3.5, OpenCV 4.13.0, un hilo de OpenCV. Se
reprodujeron las operaciones de las funciones, no el checkout completo ni
el lock. 1200 comparaciones de mediana exactas (incluidas vistas invertidas
y Fortran); 60 comparaciones exactas de blob y geometría, dos detectores
y diez tamaños por tres disposiciones de memoria. El ensayo de ROI comprobó
que el resultado de resize comparte memoria con el destino.

Medianas CPU de siete repeticiones alternando las funciones, 1000 llamadas
por repetición de mediana (microsegundos) y 40 por repetición de letterbox
(milisegundos):

| Operación | Antes | Candidata aislada |
|---|---:|---:|
| Mediana 64×128 (µs) | 7.965 | 7.062 |
| Mediana 320×320 (µs) | 8.271 | 7.290 |
| Mediana 1080×1920 (µs) | 8.683 | 7.550 |
| YOLOX 720×1280 (ms) | 2.168288 | 2.127840 |
| YOLOX 1280×720 (ms) | 2.198512 | 2.189310 |
| YOLOX 480×640 (ms) | 1.959697 | 1.928118 |
| NanoDet 720×1280 (ms) | 4.013876 | 3.946779 |
| NanoDet 1280×720 (ms) | 4.022565 | 3.982302 |
| NanoDet 312×416 (ms) | 0.376485 | 0.359322 |

La candidata aislada de ROI no incluye la comprobación de identidad del
objeto devuelto de la implementación final; no presentar las cifras como
medida del commit exacto. Los picos trazados de preprocesado fueron iguales
(el blob domina); los de mediana fueron 7312→7448 B. No atribuir ahorro
de RSS ni de energía, ni mejora de inferencia. Se descarta cv2.compare +
countNonZero por mayor coste aislado frente a count_nonzero.

## Reproducción en checkout

`python docs/experiments/041-image-intermediates.py` desde la raíz con
el entorno fijado. El script compara la ruta de producción con las
operaciones anteriores y mide CPU. Las regresiones verifican mediana
inferior contra ordenación, geometría, blobs y preservación de entradas.
CI pendiente al publicar, sin nuevos criterios del MVP.
