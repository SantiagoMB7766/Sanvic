# Momentos de máscara mediante imágenes integrales — laboratorio offline

Candidato independiente posterior a #205. No cambia el banco geométrico, sus valores predeterminados ni la salida de eventos. No usar como prueba de identidad, seguimiento o precisión de un detector.

## Método

Para cada máscara binaria con un único tramo contiguo por fila, se descompone el soporte en rectángulos disjuntos, fusionando filas adyacentes de igual tramo. Las dos imágenes integrales de la región y de su cuadrado se comparten entre todas las variantes. Cada rectángulo desplazado aporta cuatro consultas de esquina a cada tabla. Con n píxeles válidos, la varianza no normalizada es Q - S²/n; el numerador de correlación no cambia. El cálculo usa float64; no es paridad bit a bit con CCORR float32. No admite máscaras con agujeros por fila; no descartar silenciosamente esos píxeles.

Referencia de la técnica para soportes rectangulares: J. P. Lewis, Fast Template Matching (1995), https://www.scribblethink.org/Work/nvisionInterface/vi95_lewis.pdf. Fórmulas de correlación: https://docs.opencv.org/4.x/df/dfb/group__imgproc__object.html. La extensión a una unión disjunta de rectángulos se deriva de la aditividad de las sumas. No se incorporan dependencias ni código de terceros.

Región ≤175×175, máscara ≤111×111 y superficie ≤65×65. A lo sumo 111 rectángulos por máscara. Dos tablas float64 ≤2×176²×8 = 495.616 bytes; dos salidas ≤2×65²×8 = 67.600 bytes por máscara. Son límites de payload, no RSS, ni prueba de reducción global de RAM. Complejidad por región O(HW) para tablas, por variante O(Rhw) para R rectángulos y h×w posiciones. No promete acelerar máscaras arbitrarias ni las correlaciones del numerador.

## Evidencia local, 10 de diciembre de 2026

CPython 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, Linux x86_64; OpenCV un hilo, OpenCL desactivado; sin checkout/lock completo por DNS. 29/29 pruebas del nuevo módulo, comparación con sumas directas float64 y regresiones de máscara, tamaño máximo, superficie, constancia y entradas inválidas. Blobs exactos del código y tests comprobables. CI oficial requerida.

Ensayo A (solo momentos): RNG default_rng(42), 25 regiones float32 uniformes por tamaño, dos órdenes alternados por región, 50 llamadas por método y tamaño. Tamaño de soporte impar 2*ceil(1.15*hypot(s,s)/2)+3, nueve poses (0,-15,15 grados) × (1,.85,1.15), radio 16. Máscara por warpAffine de unos float32 con umbral >=.999, ancla (s//2,s//2), sin incluir inicialización de las máscaras en los tiempos. Base: calcular region*region y dos matchTemplate TM_CCORR por máscara. Candidato: integral2 una vez y moments nueve veces. Se retuvieron las nueve parejas de superficies en ambos métodos para comparar. Medianas por llamada al banco, milisegundos:

| Parche | CCORR | Integrales | Diferencia absoluta máxima de suma o cuadrado |
| --- | ---: | ---: | ---: |
| 20 | 49,1239 | 1,6176 | 0,0000152588 |
| 48 | 84,3631 | 3,7089 | 0,0000610352 |
| 64 | 103,4439 | 4,8306 | 0,0001220703 |

Ensayo B (incluye numerador, guardas de textura y error normalizado, no update completo): mismo banco, plantilla sintética uniforme RNG default_rng(42), 12 regiones sintéticas y 12 ventanas de imágenes privadas de desarrollo visualmente inspeccionadas sin personas visibles, sin referencias de objeto ni admisión al corpus. Dos órdenes por región, 48 llamadas por método/tamaño terminado; máscaras y plantilla centrada preparadas antes. Comparación conserva las nueve superficies, usa umbral de varianza n*.025², error (1-clip(r,-1,1))/2, inválidos +inf. Misma correlación de numerador CCORR en ambos. El banco original mantiene float32 en momentos; candidato usa float64. Ventanas privadas redimensionadas a 175×175 y recorte central de tamaño soporte+32, solo para comparar aritmética. No publicar imágenes, identificadores, anotaciones, rutas ni hashes de medios.

| Parche | Mediana base ms | Mediana candidato ms | p95 base / candidato ms | Diferencia máx. de error |
| --- | ---: | ---: | ---: | ---: |
| 20 | 80,80601 | 28,91080 | 96,70978 / 33,51767 | 6,233671e-7 |
| 48 | 133,36983 | 49,08232 | 144,98204 / 62,59612 | 5,730809e-8 |

En cada tamaño terminado: 470.448 comparaciones de puntuaciones finitas (se repiten regiones en los dos órdenes), cero discrepancias de validez y del índice de mínimo global. El ensayo B de tamaño 64 no terminó dentro del límite local y no se reporta. No equivalencia de decisión cerca de umbrales, rival espacial, seguimiento ni eficacia. Los tiempos dependen del entorno y las comparaciones incluyen retención de superficies; no son tiempos de cámara ni ahorro energético. Aún no se ha conectado este helper al banco; siguiente paso: ensayo opt-in con regresiones de centros, pérdida, rivales, umbrales y datos autorizados con referencias independientes, memoria y coste medidos.

Receta pública del núcleo A:
```python
import cv2
import numpy as np
from math import ceil, hypot
from statistics import median
from time import perf_counter_ns
from sanvic.offline_mask_moments import IntegralMoments, RectangularMask

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)
rng = np.random.default_rng(42)
for size in (20, 48, 64):
    side = 2*ceil(1.15*hypot(size, size)/2)+3
    masks = []
    for angle in (0, -15, 15):
        for scale in (1., .85, 1.15):
            matrix = cv2.getRotationMatrix2D((size//2, size//2), angle, scale)
            matrix[:, 2] += (side//2-size//2, side//2-size//2)
            mask = cv2.warpAffine(np.ones((size, size), np.float32),
                                  matrix, (side, side)) >= .999
            masks.append(mask)
    supports = [RectangularMask(m) for m in masks]
    floats = [m.astype(np.float32) for m in masks]
    regions = [rng.random((side+32, side+32), dtype=np.float32)
               for _ in range(25)]
    times = [[], []]
    worst = 0.
    for region in regions:
        for order in ((0, 1), (1, 0)):
            results = [None, None]
            for k in order:
                start = perf_counter_ns()
                if k == 0:
                    squared = region*region
                    results[k] = [(cv2.matchTemplate(region, m, cv2.TM_CCORR),
                                   cv2.matchTemplate(squared, m, cv2.TM_CCORR))
                                  for m in floats]
                else:
                    tables = IntegralMoments(region)
                    results[k] = [tables.moments(m) for m in supports]
                times[k].append((perf_counter_ns()-start)/1e6)
            worst = max(worst, max(float(np.max(np.abs(a-b)))
                        for p, q in zip(*results) for a, b in zip(p, q)))
    print(size, [median(t) for t in times], worst)
```

No cierre de T02/O01/O02, no cambio de criterios, sin entrenamiento ni publicación de datos privados.
