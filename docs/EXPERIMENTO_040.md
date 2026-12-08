# Experimento 040 — preprocesado y memoria de NanoDet

Mantenimiento #161. El tamaño de entrada exacto (640×640 YOLOX, 416×416
NanoDet) evita crear un canvas de identidad y llamar a resize. OpenCV recibe
el frame BGR de solo lectura y crea el blob float32 independiente. Los demás
tamaños conservan la ruta original. NanoDet reutiliza el buffer float64
privado creado por _select_candidates para calcular exp y normalización
in situ; no modifica los tensores de la red. Mismo orden de operaciones,
mismos pesos y misma expectativa de distancias.

## Ensayo aislado ejecutado

Linux, CPython 3.13.5, NumPy 2.3.5, OpenCV 4.13.0, un hilo OpenCV y
OPENBLAS_NUM_THREADS=1. Código anterior y candidato reproducidos localmente
(sin checkout ni lock). Siete repeticiones alternando orden, 40 llamadas
por repetición de preprocesado, mediana de process_time_ns por llamada.
Blobs y geometrías idénticos para cuatro variantes por modelo (contigua,
vista invertida, Fortran, copia); entradas intactas.

| Tamaño | CPU anterior ms | CPU candidata ms | Pico trazado anterior B | Pico trazado candidato B |
| --- | ---: | ---: | ---: | ---: |
| 640×640 | 0.736876 | 0.633805 | 6144376 | 4916816 |
| 416×416 | 0.417139 | 0.366439 | 2597444 | 2078092 |

Softmax: cuatro tamaños (1/50/300/1000) con logits uniformes aleatorios
en [-10000,10000], distancias idénticas. A 300 candidatos pico trazado
153136→76240 B; a 1000, 354736→98640 B. El buffer de entrada ya existía
antes de iniciar tracemalloc. El tiempo de softmax quedó próximo al
anterior y osciló entre repeticiones; no se atribuye ahorro de CPU.
Los picos son asignaciones trazadas, no RSS ni memoria nativa completa.

NMS candidato alternativo de gather único, operaciones in situ y corte
al alcanzar límite: 600 equivalencias exactas aisladas, pero regresiones
de CPU en varios perfiles densos y dispersos. Se descarta; NMS no se edita.

## Reproducción en checkout

`python docs/experiments/040-preprocess-memory.py` desde la raíz con
el entorno fijado, y `python -m pytest -q tests/test_detection.py tests/test_nanodet.py`.
La receta compara las funciones de producción contra la ruta anterior
y mide CPU y memoria trazada; no confundir sus resultados futuros con
las cifras del ensayo aislado. No se ha medido webcam, forward, energía
ni RSS. CI del candidato pendiente al publicar; no completa criterios MVP.
