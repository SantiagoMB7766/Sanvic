# Optimización de tramos de máscara offline

11/12/2026 · Santiago · R2 · base `c028dec82deab34ab0a454913b2309b92edb6c4e`. No se modifica la webcam, el detector, la asociación física, el perfil de contornos, la cadencia ni los contratos. El laboratorio de etapas del Aorus está reservado por Miguel.

Para cada fila con foreground, el número de píxeles debe coincidir con la distancia entre el primero y el último (más uno). Se calculan conteos y extremos por filas con reducciones NumPy; solo se fusionan intervalos iguales de filas consecutivas, nunca a través de filas vacías. La descomposición y el orden son exactos, `count` es un entero Python, no se retiene la máscara. Se conserva el bucle original para alturas inferiores a 40, evitando el coste fijo de reducciones. No se altera IntegralMoments ni el orden de sus operaciones de coma flotante. Hay temporales NumPy acotados, incluyendo posibles copias de vistas invertidas; no se midió RSS.

## Regresiones

52/52 pytest focales en 0,45 s: 29 existentes del módulo y 23 nuevas, con 18 combinaciones de tamaño × 24 máscaras × 4 vistas = 1.728 comprobaciones de aceptación/rectángulos/cuenta y ausencia de mutación; cuatro casos inválidos de fila partida y un control de huecos y momentos directos. Compileall correcto. Linux CPython 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, pytest 9.0.2. Módulo base `dbd3c79a4f8ec686cf4c0955cdabd2d3efe79357`, tests existentes `280702988e6812dd1289f6e3f1f7490a17027450`, reconstruidos localmente con hash exacto, sin sustituciones. Candidato código `c5a57ede474565e36f392212e1d67d8fed386da8`, tests `35feaacb0bfb821f77c57df7426183cba398f09b`. DNS Git directo fallido; no checkout, lock, suite integral, CLI, Ruff o auditoría local; CI del candidato necesaria. No se repiten preflight, 33 pruebas matemáticas ni códec Aorus.

## Comparación de CPU y pared

Un proceso Linux; mismo entorno, OpenBLAS/OMP un hilo, OpenCV un hilo. Generador NumPy 20261211, tamaños en orden de tabla; para cada tamaño, máscara llena, una sola fila central llena, y tramos aleatorios (inicio uniforme entero en [0,w), fin uniforme entero en [inicio+1,w+1), extremo exclusivo). 100 llamadas de calentamiento por implementación, cinco pares de 600 llamadas por caso, orden alterno. Medianas por llamada en microsegundos. Se verifica igualdad de rectángulos y cuenta antes de cronometrar. Medidas descriptivas, no intervalos de confianza.

| Tamaño | Perfil | CPU antes | CPU después | Reducción | Pared antes | Pared después |
|---|---|---:|---:|---:|---:|---:|
| 8×8 | llena | 12,143 | 15,252 | -25,60 % | 12,135 | 15,247 |
| 8×8 | una fila | 9,067 | 9,143 | -0,84 % | 9,066 | 9,140 |
| 8×8 | variada | 12,229 | 12,307 | -0,64 % | 12,227 | 12,305 |
| 39×111 | llena | 55,039 | 55,299 | -0,47 % | 55,033 | 55,293 |
| 39×111 | una fila | 37,499 | 37,671 | -0,46 % | 37,520 | 37,664 |
| 39×111 | variada | 56,817 | 56,911 | -0,17 % | 56,811 | 56,904 |
| 40×111 | llena | 57,210 | 28,229 | 50,66 % | 57,202 | 28,224 |
| 40×111 | una fila | 38,627 | 30,155 | 21,93 % | 38,622 | 30,149 |
| 40×111 | variada | 59,532 | 31,421 | 47,22 % | 59,519 | 31,453 |
| 59×59 | llena | 82,558 | 28,759 | 65,16 % | 82,618 | 28,752 |
| 59×59 | una fila | 56,181 | 29,898 | 46,78 % | 56,174 | 29,892 |
| 59×59 | variada | 85,425 | 32,776 | 61,63 % | 85,414 | 32,770 |
| 111×111 | llena | 161,215 | 36,537 | 77,34 % | 161,215 | 36,530 |
| 111×111 | una fila | 107,738 | 41,546 | 61,44 % | 107,728 | 41,540 |
| 111×111 | variada | 162,706 | 45,513 | 72,03 % | 162,694 | 45,507 |

La ruta pequeña conserva el algoritmo y añade una rama; la medida 8×8 llena mostró una regresión puntual de 3,109 us, no se oculta ni se atribuye causalmente sin más repeticiones. La ganancia en los nueve casos de la nueva ruta fue 21,93–77,34 %. Esta optimización solo afecta la construcción del soporte geométrico offline, no la captura/inferencia/presentación en vivo. No demuestra reducción de RSS o energía, precisión real, continuidad física ni mejora de FPS. No cambia los 25 criterios, 8 integrados (32 %), ni permite activar el productor físico.
