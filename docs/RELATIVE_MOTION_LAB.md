# Laboratorio local de vídeo y movimiento relativo (12/12/2026)

Ampliación de #279, R2 offline. Reúne el lector existente PhysicalVideoSource, el adaptador YoloXDetector (verifica los bytes del peso aprobado), RelativeMotion, ActionTimeSegmenter y ActionTrial. No modifica sus contratos, el productor físico, modelos operativos, CI ni criterios. Sin nuevas dependencias. Procesa una fuente local no personal, explícitamente autorizada, de una sola pasada; no usa cámara, HTTP, persistencia, subida de datos o alertas. La CLI requiere una declaración del operador, no verifica por sí sola derechos, anonimización o autorización.

## Ejecución

Desde la raíz del repo en la rama candidata, en un entorno con las dependencias habituales, una vez disponibles el vídeo y el manifiesto independientes:

```powershell
python -m tools.relative_motion_lab --video "ruta-local/clip.mp4" --model "models/public/yolox_s.onnx" --manifest "ruta-local/manifest.json" --authorized-nonpersonal
```

No ejecutar en esta fase con medios personales ni escenas nuevas. El peso exacto (35.858.002 B, SHA-256 c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063) se obtiene y verifica según [DETECTORES.md](DETECTORES.md); no se descarga desde la CLI ni se acepta un sustituto. La ejecución local actual no dispone del peso: DNS directo a GitHub y descarga pública alternativa fallan. Los 23 originales privados de Drive siguen sin compartir; no se ha descargado ningún clip ni acreditado que contenga dos categorías distintas con referencias independientes adecuadas. No usar test sellado, no regrabar botella/cartulina.

## Manifiesto independiente

JSON local de hasta 65.536 B, con claves exactas, sin duplicados. Este ejemplo es exclusivamente un perfil generado de cuatro frames, **no una referencia de un vídeo real**; sustituir el digest por el del archivo autorizado y preparar las demás entradas independientemente antes de observar predicciones. No copiar los ceros de tolerancia a un vídeo real.

```json
{
  "video_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "timestamps_ns": [0, 100000000, 200000000, 300000000],
  "frame_shape": [100, 100, 3],
  "scene_valid": [true, true, true, true],
  "center_error_px": [0, 0, 0, 0],
  "motion": {"first_class": 41, "second_class": 73, "min_score": 0.5,
             "max_gap_ns": 150000000, "change_per_second": 0.1},
  "temporal": {"min_score": 0.5, "min_margin": 0.25, "min_span_ns": 100000000,
               "min_observations": 2, "max_gap_ns": 150000000},
  "duration_ns": 400000000,
  "reviewed": [[0, 400000000]],
  "observed": [[0, 400000000]],
  "reference": [[0, 100000000, 300000000]],
  "transition_gap_ns": 100000000
}
```

Archivo local hasta 64 MiB, 1–256 frames, forma BGR hasta 2.764.800 B por frame, marcas crecientes desde cero que deben coincidir exactamente con las posiciones informadas por FFmpeg y una duración independiente mayor que la última marca. No inventar PTS a partir de FPS ni certificar EOF a partir de una lectura fallida. Preparar un derivado autorizado y documentar correspondencia si el original no encaja en el perfil; no modificar originales. El SHA-256 se verifica antes y después; esto detecta cambios ordinarios, no garantiza atomicidad adversarial entre lector y fichero. Usar solo ficheros locales bajo control del operador. No se garantiza timeout de llamada nativa ni presupuesto de producción.

scene_valid y center_error_px (por observación, null si no hay tolerancia) son condiciones externas, no predicciones ni prueba física. Dos categorías inanimadas distintas; 0 aproximación, 1 distancia estable, 2 separación. La tolerancia debe justificarse con referencias independientes; una puntuación del detector no es cota de error. reviewed y observed son intervalos semiabiertos de adjudicación y cobertura aportados independientemente, no inferidos del último frame ni de los segmentos. reference contiene [clase,inicio,fin] con etiquetas revisadas y congeladas; conservar omisiones, no usar detecciones como verdad. El evaluador aplica IoU temporal racional 1/2 y gap de transición explícito. No certificar contacto, ocultación, identidad, acciones humanas ni intención.

## Salida y evidencias

JSON agregado a stdout, sin imágenes, cajas, rutas privadas ni hash del vídeo. Mantener el reporte local. Contiene llamadas y tiempos por etapa (inferencia, geometría, segmentación, evaluación, preparación y fuente), motivos de abstención, confirmaciones, métricas por clase/transición, cobertura adjudicada/observada y retardo causal; tiempo total de pared y CPU y pico RSS de proceso donde el sistema lo permite (null si no disponible). No confundir retardo de vídeo con latencia de procesamiento. No sumar etapas a totales que ya las contienen; las mediciones de preparación incluyen dos lecturas del hash de vídeo, no otra decodificación. Fallo de decodificación, cola inesperada, posición diferente, cierre incompleto o manifiesto inválido produce error, no métricas de una sesión supuestamente completa. En CLI los errores se muestran por tipo sin rutas privadas. OpenCV un hilo y OpenCL desactivado solo en la CLI.

19 nuevas pruebas locales +18 anteriores (37/37, 0,18 s), compileall. Entorno Linux Python 3.13.5/OpenCV 4.13.0; módulos exactos de segmentación/evaluación/movimiento comprobados por blob, lector y recursos reconstruidos y cotejados; extractos de Detection/ObservationRef/Interval, YoloXDetector sustituido por doble que no carga pesos. No checkout completo por DNS ni Ruff/suite/auditoría local. Incluye fallo de horario, integridad, omisión con escena inválida, cierre, validación y ausencia de ruta privada en error. Ejecución adicional con archivo AVI FFV1 generado (4 frames 100x100, 10 fps, 6.910 B), lector FFmpeg real y detector de componentes de color de prueba: 4/4 posiciones, 1 confirmación, TP=1 FP=0 FN=0, retardo causal 100 ms, cierre completo, EOF no certificado; pared 9,404 ms, CPU 9,912 ms del recorrido run_lab en una ejecución. Son resultados de un caso generado, no precisión de YOLOX, vídeo real, optimización comparativa ni generalización. No afirmar cumplimiento del presupuesto Aorus ni nuevos criterios.

Próximo paso: autorización de integración y disponibilidad real de YOLOX-S exacto y de un clip autorizado compatible con referencia independiente; primero evaluar el baseline sin redes adicionales. MediaPipe Pose Landmarker/MoViNet siguen candidatos, no instalados ni entrenados; verificar artefactos, derechos, dominio, coste y acuerdo de reparto antes de utilizar. Mantener 25 criterios, 48 históricos, 8/25 y acuerdos R3 intactos.


## Ejecución neuronal real — 12/12/2026, evidencia exploratoria

El fundador aportó el ONNX existente: 35.858.002 B, SHA-256 c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063, ambos verificados antes de cargar. Adaptador íntegro `sanvic/detection.py` blob fc2ef46832c7d70684b66d0f3153748cb7babe85 reconstruido byte a byte; los módulos temporal experimental, evaluación, movimiento, lector, recursos y CLI conservan sus blobs exactos. Contratos ObservationRef/Interval, images y función _finite_number recuperados como extractos; no checkout completo. Linux x86_64, Python 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, un hilo OpenCV y OpenCL desactivado; CPU de laboratorio, no Aorus. 37/37 pruebas focales repetidas con adaptador real presente (0,11 s). No nueva suite local ni entrenamiento.

Control reproducible: fotografía de taza de scikit-image 0.26.0, `data/coffee.png`, CC0 según docstring de `skimage.data.coffee` (Rachel Michetti), SHA-256 cc02f8ca188b167c775a7101b5d767d1e71792cf762c33d6fa15a4599b5a8de7, 400×600. Inferencia original: taza 0,835707 y mesa 0,520513; imagen negra sin detecciones; dos repeticiones idénticas de la foto con iguales resultados. No calibración de scores. Construir AVI FFV1, 5 fps, 11 frames: repetir la fotografía 5 veces, 1 negro, 5 fotografía. Sin movimientos reales. Manifiesto congelado antes de ejecutar la CLI (SHA-256 d225957ceb543457f019436f08a175ae80d62640a459a2f5a2616eb6cad6ad0b; vídeo generado f8b84544eefb7849ef0644b1c3dadbde47d904ce7cf442ed5f52de0ff234e1eb, 3.480.808 B; hash puede variar si cambia codificador/contenedor). Perfil: categorías 41/60, min_score 0,5, gap 250 ms, change_per_second 0,1, temporal 0,5/0,25/200 ms/2 observaciones/250 ms. Marcas 0–2 s cada 200 ms, duración 2,2 s. Scene_valid true, tolerancia experimental 2 px por centro (supuesto de control, no cota certificada), reviewed [0,2,2 s), observed [0,1 s) y [1,2 s,2,2 s); referencias de distancia estable en esos dos tramos, gap de transición 200 ms. Sustituir notación decimal de segundos por nanosegundos enteros en JSON. No se modificaron referencias tras inferencia.

CLI exacta: 11/11 decodificados/inferidos, 2 confirmaciones, TP=2 FP=0 FN=0 duplicados=0 unknown=0; 2 initialization, 1 missing_or_low_score, 8 supported. Cobertura externa 2/2,2 s=90,91%, retardo causal de ambos 400 ms. Transiciones TP=0 FP=0 FN=1 (referencia consecutiva dentro de gap y revisión, pero hueco sin observación); no ocultar ni reinterpretar este fallo. Cierre completo, EOF no certificado. Pared total 5.766.985.895 ns, CPU 6.225.988.486 ns, inferencia 11 llamadas pared 5.580.302.711 ns y CPU 5.700.208.502 ns; RSS proceso 400.580.608 B, carga modelo pared 150.049.065 ns. Geometría CPU 449.197 ns y segmento CPU 185.645 ns. No comparación de velocidad, ni vídeo de movimiento real, ni estimación de generalización: foto repetida y control negativo.

Diagnóstico de vídeo privado autorizado ya existente: recuperado por conector Drive con descarga binaria autenticada; sin modificar originales ni permisos. Inspección visual previa a predicciones: cinco fotogramas preseleccionados (tres vistas parciales y dos completas de una categoría), no referencias exhaustivas de otras clases, no segundo objeto claro. Decodificación secuencial 103 frames, inferencia en 5 seleccionados, 0/5 detecciones de la categoría de referencia con configuración operativa 0,40 (sin otras detecciones); 0/3 parciales y 0/2 completas. Sin estimar precisión o recall poblacional ni reclamar independencia de frames. Mediana inferencia pared 491.385.989 ns, CPU 504.675.294 ns; tiempo de decodificación e inferencia muestreada 3.984.924.938 ns pared, 6.139.155.151 ns CPU; pico RSS proceso 546.643.968 B (supera 512 MiB en este entorno y resolución, no prueba del presupuesto oficial Aorus). Fuente cerrada. Dos vistas completas, diagnóstico posterior no ciego a umbrales 0,10/0,20/0,40: máximos brutos para la categoría esperada 0,037700526 y 0,013385486; máximos cuando gana argmax 0,009876737 y 0,003376617. Umbral inferior produce categorías incorrectas, no recupera objetivo. No ajustar defaults ni entrenar; compartir con Miguel para evaluación de dominio y categorías, preservar particiones y no contar estos frames como observaciones independientes. No validar relaciones de dos categorías sobre este clip ni atribuir contacto o continuidad física. No repetir escena física.

## Recuperación de recursos

El código, las instrucciones, el origen exacto del peso, tamaño/hash y evidencia reproducible se mantienen en GitHub. No incluir vídeos privados ni rutas/IDs de Drive en el repositorio público. La API autenticada de GitHub funcionó incluso sin DNS directo en el entorno de ejecución; el conector Drive también permitió recuperar bytes del original, no solo listar metadatos. Los 23 originales siguen privados. La falta de modelo local se resolvió con el adjunto del fundador, no con modificación del repositorio. El adjunto no garantiza disponibilidad entre entornos futuros: conservar copia verificada en Aorus y proponer espejo versionado del peso público (release con licencias/atribución y checksum o almacén privado autorizado) antes de distribución. El conector disponible no ofrece creación/subida de assets de release ni transferencia del archivo local a blob sin bytes de entrada; no simular una publicación. Verificar licencia del artefacto exacto y acuerdo de distribución con Miguel, mantener el modelo fuera de historial Git ordinario; usar el origen fijado de DETECTORES.md y validar SHA-256 al recuperar. No cambiar protecciones, permisos, CI, ni copiar binarios privados. No se requiere nueva captura.


## Diagnóstico de percepción y coste — 12/12/2026

Se reutilizó el ONNX adjunto verificado (35.858.002 B, SHA-256 c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063) y el mismo original privado recuperado anteriormente (digest coincide con referencia local congelada). No nueva captura ni descarga de medios. Adaptador detection.py íntegro blob fc2ef46832c7d70684b66d0f3153748cb7babe85, sin cambios de código ni de ajustes. DNS directo a GitHub sigue fallando, API funcional. No se hallaron pesos adicionales ONNX/PT/PTH/safetensors en /mnt/data ni en los dos laboratorios temporales inspeccionados; Y17 y NanoDet no contrastados en esta sesión. El relevo #278 indica E5 Y17 como candidato, no promoción, y regresiones en material nuevo; no sustituir COCO ni abrir reservas. 37/37 pruebas focales repetidas en 0,14 s sobre reconstrucción parcial del mismo código.

### Contraste exploratorio de escala y orientación

Plan local congelado antes de ejecutar: mismos 5 fotogramas revisados (3 parciales, 2 completos), 103 decodificados, umbral 0,40 y NMS 0,50 originales, un hilo y OpenCL off; una inferencia de calentamiento con foto CC0 de taza. Cuatro perfiles: original, giro 180°, cuatro regiones fijas de ceil(0,6 ancho) × ceil(0,6 alto) ancladas en las cuatro esquinas (20% de solape de la dimensión original), regiones + giro 180° de cada región. Orden cíclico por frame, coordenadas invertidas y trasladadas a imagen original, sin utilizar anotaciones para seleccionar regiones. Sin fusión entre regiones ni criterio de detección espacial independiente: contar presencia de clase esperada por frame, no TP por caja, y no considerar otras propuestas como FP adjudicados. Sin ajustar parámetros tras el resultado. Secuencia diagnóstica del mismo clip, no muestra independiente ni estimación poblacional.

| Perfil | Presencia esperada | Vistas completas | Otras propuestas brutas | Llamadas en 5 frames | Mediana pared aprox. ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 0/5 | 0/2 | 0 | 5 | 497,9 |
| Giro 180° | 1/5 | 1/2 | 1 | 5 | 507,8 |
| 4 regiones | 0/5 | 0/2 | 8 | 20 | 1991,0 |
| 4 regiones + giro | 2/5 | 2/2 | 10 | 20 | 1945,9 |

Las tres vistas parciales siguieron omitidas en todos los perfiles. En cada vista completa con regiones+giro hubo dos propuestas de la clase esperada antes de fusión. No acreditar identidad, localización, contacto, continuidad ni precisión. Los tiempos se recuperaron de la salida de consola redondeada a 0,1 ms: original 532,7/498,1/477,0/482,3/497,9; giro 532,7/507,8/503,5/486,0/512,0; regiones 2040,5/1994,5/1899,2/1946,5/1991,0; regiones+giro 1971,1/1945,9/1913,2/1927,0/1988,4. Coste aprox. 3,91 veces original en regiones+giro. El control de foto CC0 conservó taza/mesa en original (0,836/0,521); giro produjo dos cucharas (0,872/0,435); regiones produjo dos tazas y mesa; regiones+giro produjo taza, mesa, copa y dos cucharas. El proceso agotó el timeout después del control de foto, antes del negativo factorial completo y del JSON final. Se preserva solo la salida realmente observada; no afirmar negativos, CPU/RSS factoriales ni paridad espacial no obtenida. No repetir ese barrido para completar datos de bajo valor. Hipótesis de sensibilidad a orientación/escala, no causalidad aislada ni mejora general. No incorporar regiones o rotación global al runtime.

### Coste de hilos en inferencia

Tres procesos separados, Linux x86_64, Python 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, afinidad 5 CPU lógicas, cuota cgroup 4 CPU, OpenCL off. Misma foto CC0 coffee.png, mismo detector/settings, un calentamiento, tres repeticiones medidas, una imagen negra fuera de medición; sin decodificación ni medición integral. Los resultados (clases, scores y cajas) coincidieron exactamente entre repeticiones y los tres perfiles para esa foto; negro vacío en los tres. No es una prueba de equivalencia en corpus.

| Hilos | Pared mediana ms | CPU mediana ms | RSS pico proceso B |
| ---: | ---: | ---: | ---: |
| 1 | 503,419859 | 503,414071 | 410525696 |
| 2 | 296,484283 | 534,615040 | 410509312 |
| 4 | 201,259545 | 680,862315 | 410664960 |

Pared/CPU ns por repetición: 1 hilo 493709068/493413464, 503419859/503414071, 534570243/534274459; 2 hilos 296484283/534615040, 304141613/554028796, 283248888/524176444; 4 hilos 201259545/680862315, 187216191/618612042, 203647605/695453302. Cuatro hilos: ~2,50x velocidad pared, ~35,25% CPU adicional; dos hilos ~1,70x y ~6,20% CPU adicional. RSS es pico de proceso, no memoria incremental del detector. Sin medida de energía, latencia bajo carga, concurrencia, cámara, ni host Aorus. No modificar defaults globales, presupuesto ni contratos; comparar primero con corpus representativo y recursos concurrentes, y acordar cambios R3 cuando proceda.

Decisión: no promover ningún perfil exploratorio. Enviar resultados agregados a Miguel, priorizar contraste ciego existente sobre nuevas categorías y fondos (relevo #278, herramientas #269/#273). El peso aprobado sigue disponible en el entorno actual, no se ha creado espejo permanente ni se han publicado binarios: sigue pendiente capacidad de subida de assets y autorización de distribución. No hay criterio nuevo acreditado, 8/25 y 48 históricos preservados.
