# Experimento 007 — Fase, duración y fondo

7 de diciembre de 2026. Base main `fe921b73497ca58f4cc4996a03ebedfe08b9bbf9`; código medido con los módulos nuevos de presencia/escenarios/barrido. No se modifican el detector, el motor o la cadencia por defecto.

## Protocolo previo a los resultados

Cuadrícula de 200 casos: fases 0..24, duraciones 2/5/10/25 frames y fondos estático/parpadeante. Cada caso contiene 100 frames a 25 FPS, 640 × 640. La señal aparece en `10 + phase` y desaparece tras la duración indicada: 80 ms, 200 ms, 400 ms o 1 s. El fondo parpadeante alterna gris 235/190 cada cinco frames, antes y durante la aparición; no cambia los píxeles de la señal ni crea etiquetas positivas. Son variantes correlacionadas del mismo dibujo, no 200 muestras independientes.

Anotaciones de clase 11 obtenidas de la geometría del renderizador, con borde y sin poste. Hay 20.000 frames y 2.100 instancias positivas por frame. Un motor compartido por caso entrega movimiento/selección JPEG a las tres políticas existentes: máximo 1 FPS, máximo 5 FPS y base 1 con ráfaga acotada. Los máximos no son frecuencias exactas; la rejilla temporal y la selección JPEG pueden espaciar más los intentos fijos. La ráfaga puede admitir frames no seleccionados para JPEG. Se conservan todos los índices.

Primero se ejecutó toda la cuadrícula sin cargar una red. El contraste neuronal se fijó antes: fases 0/24, duraciones 5/25, ambos fondos, ocho casos. Límite 160 forwards únicos; el barrido de admisión confirmó que requería 143. No se eligieron casos según aciertos o errores ni se cambiaron umbrales después de observarlos. Este estudio sigue siendo exploratorio, sin partición independiente de ajuste/test.

Modelo local aprobado YOLOX-S de OpenCV Zoo: 35.858.002 bytes, SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`. Score .4, NMS .5, evaluación IoU .5, máximo 50 objetos. Una sola carga; el resultado de un frame se comparte entre políticas que lo admiten. No se comparte entre frames ni se simula el detector como si hubiese observado los omitidos.

Python 3.12.16, NumPy 2.5.5, OpenCV 4.14.0, Linux x86_64; OpenCV un hilo/OpenCL desactivado. OPENBLAS_NUM_THREADS, OMP_NUM_THREADS y MKL_NUM_THREADS a 1. Huella del código `695b7e818a708e1e34df8277e2bbd5081a0e4cbf0b02efeb0209db7d4b2aa4e1`, con ruta relativa sanvic/*.py, NUL, contenido y NUL en orden; comprobada antes/después.

Referencia completa SHA-256 `88b4a2845ea9a0dc0e8b8557f30566398ceb981ac443c2a603dbb986e5a82c6b`. Referencia neuronal SHA-256 `422ed7400f8998b9403dbb17a1f23f6c673ef0a7c9354459940abae2dc98c9bb`. Los dos barridos produjeron exactamente las mismas anotaciones, admisiones, contadores y oportunidades por caso.

## Admisión sin red: oportunidades de observación

| Política | Frames admitidos | Presencias con algún frame admitido / 200 | Frames positivos admitidos / 2100 | Retraso medio entre tramos observados, s |
| --- | --- | --- | --- | --- |
| Base máximo 1 FPS | 800 | 81 (40.5 %) | 81 (3.86 %) | 0.3156 |
| Máximo 5 FPS | 2931 | 170 (85.0 %) | 379 (18.05 %) | 0.0584 |
| Base 1 + ráfaga | 996 | 139 (69.5 %) | 163 (7.76 %) | 0.1102 |

Son oportunidades, no detecciones neuronales. El retraso se condiciona a los 81/170/139 tramos observados; los demás no reciben un retraso cero artificial. Tampoco es tiempo de procesamiento o entrega. No hay tramos censurados en esta cuadrícula porque todas las apariciones empiezan y terminan dentro del clip.

| Fondo y duración | Presencias observadas a 1 / 5 / ráfaga, sobre 25 |
| --- | --- |
| Estático, 2 frames | 2 / 17 / 22 |
| Estático, 5 frames | 5 / 23 / 25 |
| Estático, 10 frames | 11 / 25 / 25 |
| Estático, 25 frames | 23 / 25 / 25 |
| Parpadeante, 2 frames | 2 / 9 / 2 |
| Parpadeante, 5 frames | 5 / 21 / 5 |
| Parpadeante, 10 frames | 10 / 25 / 10 |
| Parpadeante, 25 frames | 23 / 25 / 25 |

La ráfaga mejora algunas apariciones sobre fondo quieto y pierde esa ventaja ante el fondo cambiante. Los cambios globales anteriores al objeto pueden activar ventanas, consumir créditos y desplazar la base: es un mecanismo coherente con los índices/contadores registrados, no una prueba de que el movimiento describa el objeto relevante. Tampoco 5 FPS garantiza observar toda aparición de dos frames: depende de fase, duración y la selección previa.

## Contraste con red sobre ocho casos predeclarados

800 frames y 120 instancias positivas por frame. Se ejecutaron 143 forwards únicos para servir 192 admisiones entre políticas: 32/120/40. Este ahorro de llamadas pertenece al ensayo compartido; no mide ahorro de energía o velocidad del producto.

| Política | Presencias detectadas / 8 | TP | FP | FN | Recall por frame | F1 | Retraso medio entre tramos detectados, s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Base máximo 1 FPS | 4 | 4 | 0 | 116 | 0.0333 | 0.0645 | 0.6800 |
| Máximo 5 FPS | 8 | 22 | 0 | 98 | 0.1833 | 0.3099 | 0.0200 |
| Base 1 + ráfaga | 6 | 6 | 0 | 114 | 0.0500 | 0.0952 | 0.2867 |

Una presencia detectada requiere al menos un TP espacial por clase/IoU en un frame admitido. Se cuentan todos los omitidos en FN. Los scores y el cero FP de este dibujo no estiman precisión real; no es una tasa de éxito de incidentes ni de personas únicas.

Se validaron los JSONL completos con FrameReader: 20.000 referencias completas, 800 del subconjunto y 143 predicciones de la unión. Se reconstruyeron exports por política filtrando sus índices y se ejecutó el evaluador JSONL independiente: coincidencia exacta de todos los campos del resumen espacial. Los índices TP y retrasos se comprobaron además contra la referencia de un solo objeto con clase, score e IoU. No se usaron las predicciones para generar las anotaciones.

## Recursos, datos y reproducción

El barrido sin red tardó 19.5042 s de pared/19.4731 s CPU; el que incorpora el contraste, 75.6113/75.5795 s. Son tiempos de una ejecución del estudio completo, incluyendo generación, JPEG, evaluación y carga/inferencia cuando procede. No se comparan como tiempos por política ni como benchmark repetido. No miden energía, RSS, capacidad multicámara o latencia de alertas. Pico de payload JPEG del motor: 108117 bytes; no es memoria total del proceso.

Los [datos numéricos](experiments/007-results.json) conservan configuración, hashes, todos los índices de las 200 variantes en tabla de columnas explícitas, resultados por grupo/caso neuronal, unión de predicciones y verificación independiente. No contienen imágenes, vídeo, rutas privadas ni pesos. Los JSONL completos se generan en cada ejecución y no se suben al repositorio.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m sanvic.presence_experiment --output-dir reports/presence-new
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m sanvic.presence_experiment --output-dir reports/presence-neural-new --model models/public/yolox_s.onnx --max-neural-forwards 160
```

Usar nombres nuevos y crear antes reports/. En PowerShell, definir esas tres variables con `$env:NOMBRE="1"` y ejecutar el comando con el Python del entorno. Contratos y API en [PRESENCIA.md](PRESENCIA.md).

594 pruebas locales aprobadas con pesos explícitos, Ruff E9/F, CLI de 12 s y auditoría estricta aprobados. Pruebas nuevas: todos los flujos binarios cortos de presencia/observación, censura, merge ponderado, valores extremos, estado tras rechazo, memoria sin historial, export/modelo compartido, presupuesto, fuente modificada y fallos tardíos sin publicación.

Siguiente entregable: separar escenarios de ajuste/test antes de tocar políticas; añadir controles negativos, distractores locales, dos apariciones próximas y huecos. Con ese protocolo, comparar una compensación de iluminación global o reserva de créditos sin elegir parámetros por aciertos del mismo test. Los valores por defecto permanecen iguales. Corpus real representativo, falsos episodios semánticos, energía/RSS y hardware del usuario siguen pendientes.
