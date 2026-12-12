# Segmentación temporal de acciones (laboratorio, 12/12/2026)

Primera pieza autónoma de análisis temporal genérico: una secuencia de puntuaciones externas se transforma en tramos observados y confirmaciones causales. No clasifica vídeo, personas, intenciones ni incidentes. No modifica EpisodeSegmenter (cambio visual), Detection, productor, vocabulario compartido ni criterios oficiales. Se reutiliza ObservationRef y el reloj entero de temporal.py. El entrenamiento/adquisición siguen a cargo de Miguel según TEAM.md.

## Uso y semántica

```python
from sanvic.offline_action_time import ActionTimeSettings, ActionTimeSegmenter
from sanvic.temporal import ObservationRef

decoder = ActionTimeSegmenter(ActionTimeSettings(
    classes=3, min_score=.75, min_margin=.25, min_span_ns=200_000_000,
    min_observations=3, max_gap_ns=120_000_000,
))
for i in range(3):
    result = decoder.update(ObservationRef("lab", i * 100_000_000, i),
                            (.875, .125, 0.))
    # result.confirmed only on the first causal confirmation.
run = decoder.finish()
```

Los índices son locales a un flujo offline, sin semántica fija. La clase máxima gana si supera o iguala el umbral y su margen respecto a la segunda alcanza el mínimo. No son probabilidades calibradas. Exigir tanto número de observaciones con tiempo distinto como amplitud temporal observada; no confundir repetición de fotogramas con evidencia independiente. El tiempo de confirmación es el de la observación que satisface ambos mínimos, nunca se retrodata. Se emite una confirmación por tramo y, al cerrarlo, sus extremos observados, cantidad de soporte y causa. Un hueco superior al máximo, puntuación insuficiente, cambio de clase o empate conflictivo cierra el tramo; no se rellena ni se fusiona. Los empates temporales compatibles no cuentan; uno incompatible cierra y no permite reinicio en ese mismo instante. No se mezcla sesión, no se permite regresión temporal o de índice. Los errores de validación no mutan el estado. finish es idempotente y no prolonga la última observación.

El llamador debe suministrar todas las oportunidades de observación, usando None para ausencias, no filtrar negativos ni omisiones. Los índices discontinuos no son por sí solos evidencia de ausencia: la cadencia y los huecos deben declararse. La amplitud entre extremos no acredita cobertura continua ni identidad, y los segmentos pueden contener hipótesis erróneas. Una confirmación ya emitida no puede anticipar evidencia futura; el consumidor puede observar la causa de cierre. No conectar a alertas sin validación y acuerdo R3.

## Coste y pruebas

Dos máximos por recorrido, O(K) por observación para 2–32 clases, sin ordenar ni guardar puntuaciones o imágenes, O(1) memoria respecto a la duración. No se afirma ahorro medido frente a una alternativa de producto. 22 pruebas focales pasan en Linux en entorno aislado (0,25 s), incluido oráculo por agrupación independiente sobre 3.125 secuencias de cinco símbolos, y compileall. Se usó un extracto local de ObservationRef, MAX_NS y validadores del SHA base; no checkout completo (DNS directo falla). Ruff no instalado en ese entorno; suite completa, CLI, auditoría de dependencias y CI remotas pendientes al publicar. Las pruebas no miden calidad de reconocimiento ni precisión física.

## Datos y siguiente bloque

- Something-Something v2: https://www.qualcomm.com/developer/software/something-something-v-2-dataset — acciones básicas con objetos, licencia de investigación; no presumir derecho comercial.
- EPIC-KITCHENS: https://epic-kitchens.github.io/2020-100 — acciones egocéntricas y anotaciones útiles, no comercial sin licencia separada; diferencia de dominio respecto a CCTV.
- Kubric/MOVi: https://github.com/google-research/kubric — geometría, flujo y oclusión sintéticos, no aprendizaje semántico humano; licencia del código no acredita cada asset.
- MoViNet: https://www.tensorflow.org/hub/tutorials/movinet — candidato a inferencia streaming, revisar licencia exacta de pesos/datos y coste antes de importar.

No descargar ni entrenar desde esta PR. Explorar comparación de referencia temporal congelada por clip/grupo y por clase: precisión/recall/F1 de segmentos, cobertura, tasa de abstención, latencia causal, falsas confirmaciones y duplicados; reutilizar evaluation.py cuando la representación temporal sea compatible sin perder resolución. Evaluar primero baseline sencillo y compararlo con características temporales sobre detecciones/postura o un modelo de vídeo ligero, con splits por escena/sujeto/instancia cuando estén permitidos y documentados. No reutilizar referencias como predicciones ni etiquetar culpabilidad. El usuario ha pedido suspender nuevos ensayos físicos de botella/cartulina; no cambiar T01 ni progreso oficial. Integración de modelos y contratos requiere coordinación.
