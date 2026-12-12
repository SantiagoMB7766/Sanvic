# Evidencia de movimiento relativo y composición temporal (12/12/2026)

Candidato R2 aislado. Esta rama reúne los seis archivos exactos de #276 y #277 (ambas con 12/12 controles sobre sus heads originales) y cuatro rutas nuevas, para probar una composición funcional sin tocar main, los candidatos anteriores ni el contrato de detección. La PR es una candidatura conjunta, no integración ni autorización de merge. Si se autoriza el bundle, no integrar también las mismas entregas por separado; si se elige integración secuencial, reconciliar la base y comprobar árboles y CI nuevos. Se mantienen los criterios oficiales y pendientes R3.

## Entrada visual y limitaciones

RelativeMotion recibe Detection y ObservationRef existentes, o un frame BGR mediante observe_frame con un ObjectDetector explícitamente construido (el adaptador YOLOX-S aprobado es compatible con el protocolo). No descarga pesos ni cambia defaults. Solo dos categorías COCO de objetos distintos (24..79) en un plano de imagen, una detección única por categoría; no seguimiento de personas, identificación, contacto, ocultación, reidentificación ni interpretación de intención. Un competidor incluso de baja puntuación exige abstención. No hay asociación de identidad: la unicidad visible no descarta sustituciones no observadas. No reutilizar estas hipótesis como evidencia de continuidad física.

Normaliza centros de cajas por la diagonal fija de imagen. A partir de tolerancia externa por centro, la desigualdad triangular da un intervalo de distancia aparente [max(0,d-2e),min(1,d+2e)], condicional a dicha tolerancia. Delta = [nuevo inferior - anterior superior, nuevo superior - anterior inferior]. Se compara con el umbral temporal tau * dt: aproximación si el intervalo queda estrictamente debajo de -tau*dt; separación si queda estrictamente encima de +tau*dt; distancia estable si queda dentro de ambos límites. En otro caso, desconocido. Desplazamientos individuales son intervalos aparentes, no trayectorias verificadas. No es una cota certificada de error físico, no hay redondeo dirigido, la tolerancia se debe justificar externamente y no se infiere de la confianza del detector. Distancia estable no significa inmovilidad. Perspectiva, movimiento de cámara, escala, cambios de caja y oclusión pueden invalidar la interpretación. scene_valid exige confirmación externa de estabilidad y visibilidad; no hay comprobación automática. No declarar la escena válida por defecto. Los huecos, índices no consecutivos, timestamp repetido, cambio de tamaño, baja puntuación, pérdida o ambigüedad interrumpen soporte. No se conserva imagen ni modelo; coste O(D) en las detecciones, memoria constante respecto a duración (dos categorías).

## Composición experimental

```python
from sanvic.offline_relative_motion import MotionSettings, RelativeMotion
from sanvic.offline_action_time import ActionTimeSettings, ActionTimeSegmenter

motion = RelativeMotion(MotionSettings(41, 73, .5, 150_000_000, .1))
segmenter = ActionTimeSegmenter(ActionTimeSettings(3,.5,.25,100_000_000,2,150_000_000))
# Por cada oportunidad de observación con ref, frame, detector local aprobado,
# estabilidad y tolerancia suministradas explícitamente por el laboratorio:
# evidence = motion.observe_frame(ref,frame,detector,scene_valid=valid,center_error_px=error)
# update = segmenter.update(evidence.ref,evidence.scores)
```

Índices locales 0 aproximación, 1 distancia estable, 2 separación. Los vectores one-hot son soporte categórico, no probabilidades. El consumidor debe pasar también ausencias como None y conservar las causas. Los ActionRun se convierten en PredictedAction con bracket [first.timestamp_ns,last.timestamp_ns) y confirmation_ns exacto, sin derivar cobertura de ellos; usar referencias/observación independientes con ActionTrial. La prueba tests/test_offline_relative_motion_composition.py conecta los tres módulos exactos en fotogramas generados mediante un detector de componentes de color de prueba, sin red neuronal. La referencia y el tramo oculto se fijan en el guion. No equivale a evaluación de vídeos reales, calibración, precisión de YOLOX, acciones humanas ni validación del MVP. No usar test sellado ni material privado, no activar alertas.

18/18 pruebas focales locales (0,13 s, Python 3.13.5 Linux, OpenCV 4.13.0, pytest 9.0.2) y compileall; se usaron extractos de los contratos Detection/ObservationRef e images.py, no checkout completo por DNS. Incluyen píxeles generados, duplicados, incertidumbre, escala y huecos. Prueba de composición publicada para CI del árbol completo, no ejecutada localmente. Sin pesos aprobados disponibles aquí, sin inferencia YOLOX ni benchmark integral. No afirmar mejora de CPU/RAM, generalización o métrica de producto. Las comparaciones de postura y MoViNet deben esperar fuentes autorizadas, referencias y presupuesto común; no duplicar entrenamiento de Miguel.

Siguiente: ejecución opt-in del pipeline visual sobre material autorizado no personal existente que tenga referencias independientes, verificar primero la disponibilidad del peso exacto y el host, contrastar baseline sin geometría frente a este extractor con iguales oportunidades y cobertura. No solicitar nuevas grabaciones ni repetir Aorus si se puede cubrir con recursos existentes. Mantener T01–T04, I02, 25 criterios, 48 registros y 8/25.
