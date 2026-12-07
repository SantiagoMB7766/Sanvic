# Experimento 008 — Validación por grupos y compensación de brillo

7 de diciembre de 2026. Base main `0c5acedb4e5ac707e51549d72c94b5ff4c478f1e`. Hipótesis derivada del estudio exploratorio 007: compensar una variación global de luz puede evitar consumir recursos de muestreo/ráfaga antes del objeto. No se cambia el modelo o la configuración predeterminada.

## Protocolo fijado antes del test

Seis grupos, cinco patrones por grupo, 100 frames a 25 FPS nominales por caso. Grupos 0/1/2: `validation` para ajuste; 3/4/5: `test`. Negativo sin señal, distractor local, señal breve, dos apariciones próximas y señal con hueco de captura. Cada partición contiene 15 casos, 1500 frames y 15 fragmentos positivos evaluables: el hueco divide una aparición en dos fragmentos censurados, no dos eventos físicos demostrados.

Traslaciones del dibujo por grupo: (-60,-30), (-30,-18), (0,-6), (30,6), (60,18), (90,30). Textura de fondo: 160+3g+10*((x//(40+3g)+y//(35+2g))%2). El dibujo se remapea a [40,215]; los saltos globales 28/32/36/30/34/38 se alternan cada ocho frames sin saturación. El distractor se mueve fuera de la cara de la señal. El caso con hueco añade 1.4 s desde el frame registrado 50, sin etiquetar frames inexistentes.

Comparación de dos perfiles: crudo y compensado por mediana de hasta 1024 diferencias muestreadas. Ambos usan reset/censura por hueco a 1 s, umbral de píxel 24 y el mismo motor/cadencias. No hay entrenamiento ni elección de parámetros según resultados del test. Esta separación por grupos comprueba el procedimiento; las variantes del mismo dibujo no son muestras independientes ni una prueba real de generalización.

Tres repeticiones sin red, cada una en proceso nuevo, ejecutadas secuencialmente. Un frame alimenta ambos perfiles y se alterna su orden por frame/caso. Dos frames constantes de 64 × 64 por perfil sirven de calentamiento fuera de las métricas del corpus. OpenCV un hilo/OpenCL desactivado; OPENBLAS_NUM_THREADS, OMP_NUM_THREADS y MKL_NUM_THREADS a 1. No hubo otra batería propia de CPU simultánea; no se controla toda la carga del host.

Contraste neuronal predeclarado: grupos test 3/5, patrones negativo/único/repetido (seis casos, 600 frames, 48 instancias positivas por frame). Máximo 240 forwards únicos, compartiendo el resultado del mismo frame entre políticas. Modelo aprobado YOLOX-S de OpenCV Zoo, 35.858.002 bytes, SHA-256 c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063; score .4, NMS .5, evaluación IoU .5 y máximo 50 objetos. No se descarga nada durante la ejecución.

Python 3.12.16, NumPy 2.5.5, OpenCV 4.14.0, Linux x86_64. Huella del código medido: `b6115a8c5ae829f15052bc17413a16749ddba3ecf2afc60327c0753351e2a4d0`, con ruta relativa sanvic/*.py, NUL, contenido y NUL en orden; verificada antes/después. Referencia completa SHA-256 `febf717be9fb4c065af80aabb24db137e2056e897078d9ed37729f14f1296b17`; neuronal `8a16c635c253f3ff327c8616c20998de1870c38225c83196494b12e7f5ea1cd0`.

## Recursos y oportunidades de observación

| Perfil, 3000 frames | CPU Engine.process mediana [mín, máx] ms | Pared mediana [mín, máx] ms | JPEG seleccionados |
| --- | --- | --- | --- |
| Crudo | 819.203 [808.927, 829.390] | 820.032 [809.777, 830.360] | 954 |
| Compensado | 889.451 [865.815, 892.507] | 891.143 [867.222, 894.060] | 690 |

El estimador añade aproximadamente 8.6 % de CPU al motor ligero y reduce los JPEG un 27.7 %. No es un ahorro de CPU en esa etapa. Son medianas/rangos descriptivos de tres ejecuciones, no intervalos de confianza. Se excluyen generación, hashing, evaluación y red; no se mide energía o RSS. Los tiempos neuronales por política no son comparables al compartir forwards.

| Partición/perfil | Tramos observados con base / 5 FPS / ráfaga, sobre 15 | Admisiones base / 5 FPS / ráfaga |
| --- | --- | --- |
| Validation crudo | 10 / 15 / 6 | 60 / 255 / 78 |
| Validation compensado | 10 / 15 / 9 | 60 / 205 / 75 |
| Test crudo | 13 / 15 / 7 | 60 / 255 / 78 |
| Test compensado | 13 / 15 / 10 | 60 / 205 / 75 |

Estas son oportunidades por admisión, no detecciones. Los negativos/distractores sin señal no añaden presencias verdaderas al denominador; sus admisiones sí consumen trabajo. En el patrón negativo global, la actividad visual compensada es cero; los cambios locales continúan activando el motor. Los contadores, índices y censuras coinciden entre las tres repeticiones y el ensayo neuronal.

## Contraste con red, seis casos test

155 forwards únicos sirvieron 283 admisiones entre los seis controles. Límite 240 respetado. La compensación no modifica la imagen entregada a la red: cambia qué frames se admiten. Todos los frames del subconjunto se evalúan, con omitidos en FN.

| Perfil/política | Admisiones | Tramos detectados / 6 | TP | FP | FN |
| --- | --- | --- | --- | --- | --- |
| Crudo base | 24 | 5 | 5 | 0 | 43 |
| Compensado base | 24 | 5 | 5 | 0 | 43 |
| Crudo 5 FPS | 102 | 6 | 8 | 0 | 40 |
| Compensado 5 FPS | 75 | 6 | 9 | 0 | 39 |
| Crudo ráfaga | 30 | 1 | 1 | 0 | 47 |
| Compensado ráfaga | 28 | 3 | 5 | 0 | 43 |

En este subconjunto, 5 FPS mantiene seis tramos detectados con 27 admisiones menos. La ráfaga mejora, pero sigue omitiendo tres tramos; no alcanza la cobertura de 5 FPS. El cero FP y las fracciones del dibujo no son precisión real, incidentes detectados o personas únicas. Las demoras son condicionales a aciertos y usan tiempo de vídeo, no entrega de alertas.

La mediana presupone mayoría de fondo estable en su rejilla. Un primer plano dominante puede cancelarse como si fuese iluminación; la prueba unitaria conserva explícitamente ese contraejemplo. No se promueve la opción a predeterminada ni se afirma mejora uniforme de recursos/calidad.

## Validación y reproducción

- 671 pruebas locales con pesos explícitos, Ruff E9/F, CLI normal y compensada de 12 s y auditoría estricta aprobados. No hay dependencias nuevas. Los controles administrativos y scanners adicionales pendientes siguen declarados en SECURITY.md.
- JSONL completos validados: 3000 referencias, 600 del subconjunto y 155 predicciones de la unión. Exports reconstruidos por perfil/política; el evaluador JSONL independiente coincide exactamente en todos los campos espaciales.
- Índices TP comprobados por clase/score/IoU contra referencia geométrica. Un oráculo offline reconstruye todos los tramos, censuras y primeras observaciones a partir de etiquetas/timestamps/índices.
- No se comparten grupos entre particiones ni hay flujos de timestamps/píxeles idénticos renombrados. Esto no detecta toda relación entre variantes ni certifica independencia real.
- Configuración anterior con modelo real: ocho inferencias de la escena breve idénticas al ensayo histórico, incluidas cajas/scores/índices.
- Reproducido y corregido el contrato mutable del manifest de SessionReportReader: el lector conserva parámetros privados y expone una copia plana. Mutar la copia no permite aceptar filas con otros umbrales ni invalidar una entrada correcta. Es integridad de la API, no autenticación del autor.

[008-results.json](experiments/008-results.json) conserva tiempos individuales, configuración, manifiesto de particiones, timestamps/índices/tramos por caso, unión de predicciones y verificación independiente. No incluye imágenes, rutas privadas ni pesos. Los JSONL completos se generan al ejecutar:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m sanvic.validation_experiment --output-dir reports/validation-new-r1
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m sanvic.validation_experiment --output-dir reports/validation-new-neural --model models/public/yolox_s.onnx --max-neural-forwards 240
```

Para repetir tiempos, ejecutar el primer comando en tres procesos con nombres r1/r2/r3. Crear reports/ y elegir directorios nuevos. En PowerShell definir las variables mediante `$env:NOMBRE="1"`. Contratos en [ILUMINACION_VALIDACION.md](ILUMINACION_VALIDACION.md).

Siguiente entregable: comparar un modelo menor con YOLOX-S, verificando artefacto/licencia y midiendo calidad, tiempo y RSS en procesos aislados sobre las mismas particiones. Ampliar después con recreaciones consentidas y contextos distintos del dibujo antes de validar comprensión semántica o despliegue.
