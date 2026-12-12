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
