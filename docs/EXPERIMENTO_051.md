# Experimento 051 — radio de movimiento y correlación con padding

2026-12-10, Santiago. Experimento offline aislado, no punto operativo ni cierre de T02/O01/O02. Base de PR `10b46e312345322fe9b80b7bda9e78eb9f2fb493`. Código de referencia anterior a #207: blob `4920c090c5749ea8f771e27929ef68550238dee5` verificado localmente; ObservationRef reconstruido, sin checkout completo/lock. Linux x86_64, Python 3.13, OpenCV 4.13.0, NumPy 2.3.5, un hilo OpenCV y OpenCL off. No comparación con el backend integral de #207.

## Movimiento controlado

Se revisaron 36 muestras de seis vídeos privados comprimidos (2.124 frames declarados, 24 FPS). Las muestras de desplazamiento muestran contacto humano; no se ejecutó seguimiento humano ni se certificó continuidad. Se eligió un único parche de etiqueta de botella inmóvil de 32×40 píxeles tras resize a 360×640, sin persona ni fondo visible en el parche. Se copia el mismo parche sobre fondo uniforme sintético BGR 130, 440×200. Segundo parche sintético aleatorio RGB/BGR uint8, rng seed 20261210, integers(30,220,(40,32,3)). No publicar medios, identificadores, coordenadas privadas ni anotaciones. Los desplazamientos y sus centros son artificiales y exactos, no anotación real de vídeo.

Centro sintético inicial (100,100). Cuatro actualizaciones con paso horizontal constante de 4,8,12,16,24 o 32 px por frame, nueva inicialización por trayectoria. Radio 8/16/24/32; distinct_radius 3, max_error .12, min_separation .03, min_texture .025, max_gap_ns 100, timestamp 10i ns sintético, scene_valid=True. Detener al perder o errar el centro. Cada parche produce los mismos recuentos:

| Radio | Centros exactos / 24 oportunidades | Pérdidas por borde | Pérdidas por apariencia | Centros erróneos |
|---:|---:|---:|---:|---:|
| 8 | 4 | 1 | 4 | 0 |
| 16 | 12 | 1 | 2 | 0 |
| 24 | 16 | 1 | 1 | 0 |
| 32 | 20 | 1 | 0 | 0 |

El paso igual al radio causa abstención por borde en cada caso. Pasos menores probados se conservan; mayores ensayados pierden por apariencia. No aumentar radio indiscriminadamente, ni inferir velocidad física, precisión o tolerancia real a oclusión. La apariencia está fija y no hay distractores en estas secuencias.

## Correlación con dominio válido inalterado

Si un template mide (th,tw) y la salida original (oh,ow), rellenar por abajo/derecha con ceros hasta (th+64,tw+64). Calcular CCORR y devolver solo [:oh,:ow]. Para esas posiciones todos los productos usan exclusivamente píxeles originales; las posiciones nuevas se descartan, de modo que no se amplía el radio ni se cambian rivales en aritmética exacta. La implementación float32 no es bit idéntica. La hipótesis es una transición del coste interno de OpenCV por tamaño, no se ha demostrado el algoritmo nativo elegido. El helper aislado valida dimensiones, tipos y valores finitos acotados, sin conexión al tracker en el repositorio. Máximo array extendido 175²×4 = 122.500 bytes; salida nativa 65²×4 = 16.900 bytes y copia recortada hasta ese tamaño; sin RSS ni temporales nativos. No hay ahorro de memoria demostrado.

16/16 pruebas focales locales sobre los blobs exactos publicados; comparación con CCORR original, dos posiciones directas float64, constantes/máscara, dimensiones y entradas inválidas. CI oficial requerida.

Ensayo de update completo de la referencia #205, reemplazando localmente únicamente sus llamadas cv2.matchTemplate por padded_ccorr mediante proxy (otros atributos delegados a cv2). Se prueban las dos apariencias, paso 4 px por frame, cuatro actualizaciones por trayectoria, dos órdenes alternos referencia/candidato y candidato/referencia, 16 llamadas por radio y backend. Reinicio por trayectoria, creación de frame e inicialización fuera del cronómetro. Mismos parámetros de arriba. Todas las llamadas dan centro exacto y visual_candidate en ambos modos. No independientes. 

| Radio | Mediana referencia / padding ms | p95 referencia / padding ms | Divergencias centro/motivo | Máximo delta error / separación |
|---:|---:|---:|---:|---:|
| 8 | 99,525 / 4,582 | 109,783 / 5,651 | 0 | 9,84e-7 / 1,23e-6 |
| 16 | 119,088 / 4,914 | 152,387 / 6,311 | 0 | 1,52e-6 / 1,85e-6 |
| 24 | 151,105 / 5,456 | 184,285 / 7,764 | 0 | 2,09e-7 / 1,50e-7 |
| 32 | 3,868 / 4,865 | 5,381 / 7,887 | 0 | 0 / 0 |

No acelerar indiscriminadamente: radio 32 empeora, y no se sabe si esta discontinuidad existe en otros tamaños, builds o equipos. Comparar después con #207, ensayar casos de textura baja, igualdad de umbral, rivales, oclusiones y calibración de tamaño por hardware. No inferir latencia operativa ni generalización real, no cambiar defaults ni contratos. No cierre de criterio.
