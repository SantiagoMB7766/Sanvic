# Experimento 014 — matching determinista

Refs #71. Base e7e7f7d7d164a8cf1bd26773353d8295fb184faa. La primera arista directa libre coincide con la que encontraría BFS. Tras BFS fallida todos los derechos alcanzados están ocupados y sus propietarios no tienen camino a un derecho libre. Se marcan con -1 en el mapa inverso; futuras rutas aumentantes no pueden salir de esa región hacia un derecho libre. El mapa directo de parejas queda intacto, el orden de rutas útiles se conserva y no se retiene estado entre llamadas.

## Reproducción

Desde el checkout con Sanvic instalado en editable: `python -m pytest -q tests/test_evaluation.py` y `python docs/experiments/014-matching/experiment71.py`. Las copias históricas son fixtures exclusivos del experimento, no módulos del motor. El script comprueba 65.536 grafos 4×4 exhaustivos y 10.000 aleatorios con duplicados, 1.000 informes temporales y 1.000 frames por cada módulo espacial (main y #67, verificados por hash; 200 frames sin predicciones por módulo). Se comparan pares y orden exactos e informes acumulados. Dos series locales con 12 rondas de tres variantes; seis permutaciones de orden repetidas dos veces, misma entrada y equipo; CPU por llamada y tracemalloc separados. [Medianas de ambas series](experiments/014-matching/summary.json).

Denso saturado: CPU mediana -92,8% a -93,3%, pico Python 10.952 → 9.160 bytes (borrador previo 13.464). Aleatorio disperso -80%; componentes saturadas -77,5 a -77,6%; pequeño -34,8 a -38,2%. Frente al borrador hay pequeñas regresiones CPU en vacío/disperso mixto/denso libre y mayor pico en contención de arista única. No se midió RSS, energía, calidad neuronal, Windows ni piloto. Son controles sintéticos, no evidencia de reconocimiento de incidentes.

## Estado de validación

41 pruebas focalizadas aprobadas localmente (29 anteriores y 12 nuevas; Python 3.13.5), hash y aplicación del parche comprobados. Sin checkout completo ni instalación del lock por DNS; no se ejecutaron localmente suite total, CLI, Ruff ni auditoría estricta. Publicación de borrador expresamente autorizada por Santiago para ejecutar CI remoto; no autoriza merge ni relaja protecciones. Mantener el borrador hasta comprobar CI exacta y resolver controles pendientes. F02/F04 mantenimiento, ningún criterio nuevo; 20% integrado, C01 preparado (4 puntos), 76 pendientes. Corpus autorizado sigue siendo dependencia de #50/#51/#52.

Nota de integración: CI del head #72 f38297b aprobada en run 47881960400. La CI conjunta de #76 es requisito adicional; no se repiten ni se atribuyen los tiempos del ensayo a esta nueva base.
