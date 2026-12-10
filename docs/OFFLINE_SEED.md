# Selección de semilla de textura dentro de una ROI verificada

Santiago · 2026-12-10 · base `93805ce54b736cee4187e3895360edac282e46cc`. R2 de laboratorio, no detección, identidad, continuidad física ni runtime. La ROI rectangular completa debe haber sido comprobada como objeto inanimado visible; no seleccionar a partir de una caja que mezcle fondo, personas u oclusiones. No se adapta el template después de la pérdida. No cambia el tracker #209 ni sus umbrales.

El tensor de gradiente local se forma con las diferencias hacia delante horizontales y verticales normalizadas, usando exclusivamente la rejilla interior (s-1)^2 del parche. Se maximiza su menor autovalor, (a+c-hypot(a-c,2b))/2, para preferir textura en ambas direcciones; es un criterio local inspirado en la selección de puntos de Shi-Tomasi, no una prueba de discriminación global o estabilidad futura. Se filtra por varianza mínima y soporte geométrico del tracker; desempates por varianza, distancia al centro de ROI y orden de raster. La desviación estándar del parche se vuelve a calcular en float32 con la misma normalización que el tracker. Este último conserva su validación de variantes, error, rival y pérdida terminal. La condición de autovalor positivo no garantiza robustez frente a redondeo, ruido o bordes diagonales casi degenerados; estudiar márgenes y distractores antes de uso operativo. No se puede garantizar continuidad, unicidad ni recuperación por la sola textura.

ROI máximo 128×128, parche cuadrado 8–64, radio 2–32, textura .01–1, sin nueva dependencia. Cinco integrales float64 de sumas y productos internos calculadas sucesivamente. Para A píxeles de ROI y K posiciones válidas, O(A+K log K+K s²) peor caso por ordenación y verificaciones directas, normalmente una sola comprobación; memoria O(A+K). Máximo 14.641 posiciones (ROI128, s8). Sin medir RSS ni energía. No se modifica la imagen.

## Validación local

19/19 pytest de selector, incluyendo tensor frente a búsqueda directa mediante eigvalsh, límites, textura plana, unidireccional, fuera de ROI, parámetros inválidos, determinismo, ROI máximo. Blobs exactos `3c29d0b6248841ae378874ce2c859787963164dd` y `2c4a3542d3e8f47c3244af391a990203e2fa36a5`. CPython 3.13.5 Linux x86_64, OpenCV 4.13.0, NumPy 2.3.5. DNS impide checkout/lock completo; CI requerida.

## Diagnóstico privado de desarrollo

Se repiten las tres ventanas de #216, mismas referencias aproximadas del punto de etiqueta, 12 frames cada una, a 360×640, selector 24×24, radio12 y min_texture .025; asociación con padding opt-in en ambos brazos, demás parámetros idénticos a #216. Módulos exactos geométrico 5a54fc5f5adfa3707c6707d9fda37564a7600696, momentos dbd3c79a4f8ec686cf4c0955cdabd2d3efe79357, padding b0eb13a01a670af8751e5ff8641b3e3e6e986d75, ObservationRef reconstruido. El centro de la semilla automática no coincide necesariamente con la referencia: para la comparación se suma a la anotación antigua el desplazamiento inicial entre ambas semillas. Es un proxy de traslación, no referencia independiente de la nueva ancla, y puede fallar con rotación/deformación. Mismo criterio de 6px, no test independiente. Inicializaciones y pérdidas cuentan como oportunidades omitidas; no reintentos. Las ROI se eligen manualmente a partir de imágenes reales vistas en desarrollo; no se publican coordenadas ni medios.

| Recorte de laboratorio | Manual dentro de proxy / oportunidades | Automática dentro de proxy / oportunidades | Inicializaciones manual / auto |
| --- | ---: | ---: | ---: |
| Original (#216) | 22/33 | 23/33 | 2/3 / 3/3 |
| Ampliado (post hoc) | 22/33 | 33/33 | 2/3 / 3/3 |

En el recorte original, la ventana previamente rechazada por textura .021095 inicializa con textura .028232, pero se pierde después de un candidato por search_outside_frame. Se amplió a posteriori el recorte de laboratorio, igual para ambos métodos, y la ROI verificada de esa ventana; la nueva semilla (.053392) conserva once candidatos, desviación máxima respecto del proxy 5,099px. Las otras dos ventanas mantienen 11/11 cada una y máximos 0 y 5,385px. No atribuir el segundo resultado solo al algoritmo: interviene la ampliación de contexto/ROI. No es recall de eventos, ni evidencia de que se resolvió el problema general. Contacto y oclusión continúan ambiguos para cruce físico. No se siguieron personas. Medianas de selección (50 repeticiones por ROI, seis celdas, un hilo OpenCV y OpenCL off) 0,137–0,398ms, sin decodificación ni inicialización; no latencia de sistema.

Además se revisaron las otras seis grabaciones originales, cinco muestras distribuidas por vídeo (30 muestras), acceso por índices aproximados del decodificador, no auditoría PTS. Escenarios estático, desplazamientos en ambos sentidos, retorno, oclusión y distractor doble; no se observa marca de línea en dichas muestras. Sirven para apariencia y pérdidas, no certifican positivos físicos del protocolo. Se conserva expediente privado de esta sesión (scripts, anotaciones previas y resultados, sin medios), verificado no compartido en Drive. No publicar identificadores, coordenadas ni hashes de grabaciones.

No cerrar T02–T04; siguiente: ampliar anotaciones de desplazamientos de objetos en las ventanas restantes, definir un proxy de ancla con incertidumbre explícita, contrastar repetición y estabilidad con distractores, preparar integración experimental de geometría con abstención, sin promover una asociación de apariencia a continuidad certificada. No cambiar el funcionamiento predeterminado.


## Ranking perezoso de anclas — 2026-12-10

RES-S-SEED-RANK-20261210. Para k candidatos válidos, el máximo por
tensor/varianza, mínimo por distancia y primer índice de fila se
obtienen con hasta tres filtrados lineales. Si el primer parche supera
la comprobación existente de desviación típica float32, no se ordena
el resto: O(k) ranking en el caso común frente a O(k log k). Si falla,
se ordenan los restantes con el criterio original, O(k log k) peor
caso. Se mantienen los desempates, los umbrales, el cálculo de momentos
y las comprobaciones exactas de textura. Memoria auxiliar O(k);
no se ha medido RSS ni ahorro total de memoria.

99 pruebas focales aprobadas (4,42 s): selector, evaluación de anclas y
geometría, incluidas seis pruebas nuevas de orden con empates,
equivalencia de orden completo y evaluación perezosa. Fuentes del
ZIP #214 con blobs de base cotejados con GitHub; Python 3.13.5 Linux
x86_64, NumPy 2.3.5, OpenCV 4.13.0. No checkout integral, lock, Ruff ni
auditoría local; CI exigida.

Ensayo sintético: semilla RNG 20261210; 240 casos de imágenes 280x280,
ROI cuadradas de lado 32/64/96/128, parche 8/16/24/32/64, radio 2/12/32,
textura .01/.025/.1/.3, variantes de ruido, plano, gradiente, textura
débil y damero. Resultados exactos en 240/240 (73 semillas, 167
abstenciones), incluida caja, textura y puntuación tensorial.
Medición del selector completo, un hilo OpenCV y OpenCL off, ruido
aleatorio fijo por tamaño, parche 16, radio 12, textura .025, 9 tandas
de 100 llamadas por variante, orden alterno, mediana por llamada:

| Lado ROI | Antes (ms) | Después (ms) | Factor |
| --- | ---: | ---: | ---: |
| 32 | .149903 | .136243 | 1.10 |
| 64 | .521020 | .239601 | 2.17 |
| 96 | 1.727107 | .477006 | 3.62 |
| 128 | 3.467575 | .682423 | 5.08 |

No se midieron consumo energético, RSS, inferencia neuronal ni
precisión real del seguimiento. No se usaron las anotaciones humanas
para ajustar el selector. No cambia runtime, contrato ni criterios.
