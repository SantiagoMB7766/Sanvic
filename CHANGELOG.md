# Historial

## En preparación - línea Santiago, corpus (#50)

- Verificación explícita de bytes locales mediante índice privado, lectura por bloques/presupuestos, rechazo de cambios y publicación completa; no acredita decodificación, derechos o independencia. Ensayo de costes en EXPERIMENTO_010.md frente a una referencia de lectura completa.

- Comprobación offline separada de mínimos estructurales por clase/partición, con cobertura completa y diagnóstico de bloqueos; conserva el auditor y los JSONL vigentes.
- Protocolo de preparación y revisión manual del corpus, contexto de responsabilidades y registro versionado de progreso. No completa #50 ni valida modelos sobre datos representativos.
- Pruebas de requisitos, datos parciales/ausentes, soporte incorrecto, cierres inválidos y publicación exclusiva; sin nuevas dependencias, cambios de defaults ni módulos de Miguel.
## En desarrollo
- Fase 1.5: propuesta de reparto, arquitectura lógica y contratos versionados para trabajar en paralelo; guía de coordinación y backlog por fases. No modifica el comportamiento del motor.
- Estabilización del núcleo: hilos de OpenCV solicitados y reportados por separado; timestamps de archivos compatibles con VFR cuando el backend los facilita, diagnóstico de fin incierto y métricas separadas de lectura, procesamiento y RSS.
- Instalación de desarrollo con lock de versiones/hashes y comprobación de macOS 3.12 en CI sin alterar los nombres de los checks Linux obligatorios.
- Auditoría local de manifiestos y referencias JSONL: separación de grupos, huellas declaradas duplicadas, cobertura, negativos completos y soporte por clase reproducible sin decodificar vídeo.
- NanoDet FP32 local opt-in con contrato/licencia/tamaño/hash verificados antes de aprovisionar; decodificación DFL estable, validación de seis tensores, canvas acotado y NMS por clase. Selector explícito de CLI y comprobación de bytes compartida; YOLOX-S sigue por defecto, sin descargas o dependencias nuevas.
- Comparación de modelos en procesos nuevos con presupuesto/timeout, tres repeticiones alternadas, CPU/pared/RSS y calidad completa por frame/presencia. Exports reevaluados por partición, entradas/admisiones y predicciones estables; errores no anuncian comparación completa. EXPERIMENTO_009.md registra menor coste de NanoDet junto a pérdida de detecciones en el dibujo al umbral fijado, sin adoptar otro default.
- Compensación de iluminación global opt-in mediante mediana en rejilla acotada; reset de comparación temporal configurable y compartido en CLI con episodios/ráfaga. Defaults conservados; menos actividad/JPEG a cambio de más CPU ligera en el ensayo, con límites explícitos.
- Presencia con censura por huecos y merge compatible; corpus con validation/test por grupos, negativos, distractores, apariciones repetidas y huecos. Hashes rechazan streams idénticos renombrados. Tres repeticiones y contraste neuronal acotado registrados en EXPERIMENTO_008.md.
- Corregida la mutabilidad pública del manifest de SessionReportReader: copia de consulta y parámetros privados para impedir cambios accidentales del contrato durante validación.
- Evaluador incremental de presencia anotada: cobertura de tramos y frames, primera observación en tiempo de vídeo, censura y fusión ponderada sin historial. Admisión y detección emparejada se mantienen separadas de alertas e incidentes.
- Barrido reproducible de fase/duración/fondo, 200 casos sin red y ocho casos neuronales predeclarados, con presupuesto de forwards y salidas completas. Una carga del modelo y reutilización del resultado por frame entre políticas; métricas verificadas desde JSONL. Resultados y límites en EXPERIMENTO_007.md; defaults conservados.
- Segunda revisión transversal: validación de fuentes y reserva de outputs antes del modelo, rechazo de destinos que son enlaces simbólicos colgantes, limpieza de tracemalloc independiente del cierre de preview y conservación del error inicial. El exportador rechaza metadata no válida antes de escribir el manifest.
- Límite racional exacto para los generadores sintéticos: evita perder un último frame válido por redondeo de duración × FPS y rechaza configuraciones no representables antes de dibujar.
- Evaluación de objetos sin grafos cuando falta un lado del emparejamiento, con FN/FP completos. Medición pareada y límites en REVISION_002.md; precisión y cadencia sin cambios.
- Ráfaga neuronal opt-in con presupuesto compartido, pico, enfriamiento y estado O(1), observable en cada frame; parámetros/contadores en informes y exports. Comparación 1/5/ráfaga con orden rotado y modelo real en EXPERIMENTO_005.md. Valor por defecto conservado y menor cobertura global que 5 FPS declarada.
- Revisión transversal: CLI y benchmark protegen informes existentes y publican resultados completos; la CLI conserva el perfil tracemalloc externo y declara su ámbito. Los exports se mantienen provisionales hasta serializar métricas, sin anunciar éxito antes de publicar.
- IoU temporal estable mediante longitud del casco; tasas horarias no representables fallan explícitamente. Repeticiones booleanas rechazadas y frames sintéticos fraccionales completos con cierre temporal exclusivo.
- Evaluador de cajas filtra aristas por IoU antes de ordenarlas; mismos conteos, con menor CPU en los casos dispersos artificiales medidos. Método, regresiones y límites en REVISION_001.md.
- Corpus sintético anotado desde geometría (fondo, señal breve, desplazada y estática) y experimento de cadencia 1/5 FPS con procesos nuevos, repeticiones alternadas, exports completos y evaluación/comparación. Resultados reales y límites en EXPERIMENTO_003.md; no cambia el presupuesto por defecto.
- Comparador incremental de informes de objetos por sesión, con diferencias candidato−base por clase/global/sesión, cobertura y hashes. Lector estricto que valida parámetros, conteos, ratios, orden y totales sin retener el historial; publicación solo tras completar ambos informes.
- Actualizadas Actions checkout a 7.0.1 y setup-python a 7.1.0, fijadas por SHA, con revisión de cambios y CI conjunto en Python 3.11/3.12; se conservan permisos y protecciones.
- Informe opt-in por sesión con partición declarada, conteos por clase y cobertura; salida JSONL completa tras validar ambas entradas. Suma de conteos sin repetir matching ni promediar porcentajes, memoria independiente del número de sesiones y sin dependencias nuevas.
- Anotaciones y predicciones JSONL validadas por línea, alineación incremental por sesión/frame, cobertura explícita, hashes y evaluación CLI sin cargar el corpus completo.
- Exportación opt-in completa de inferencias, independiente de la cola de metadatos; suelo de score declarado y salidas completas sin sobrescribir archivos existentes.
- Evaluador incremental de objetos por clase: IoU espacial estable, emparejamiento uno a uno de cardinalidad máxima, precisión/recall/F1 micro y por clase; acumulación acotada sin imágenes ni historial de frames.
- Detector ONNX local opcional de objetos con OpenCV CPU, verificación de tamaño/SHA-256, decodificación raw YOLOX-S, clipping y NMS por clase sin dependencias de ejecución nuevas.
- Presupuesto neuronal independiente (1 inferencia/s por defecto), colas de metadatos acotadas, métricas y demo STOP dibujada; sin identificación ni clasificación de incidentes.
- README reorganizado como punto de continuidad con estado comprobado, comandos, límites, próximo entregable y autoinstrucciones; experimento de recursos y avisos de terceros documentados.
- Pendientes de issues y actualizaciones mayores consolidados en docs/ROADMAP.md por limpieza administrativa; se distingue el trabajo completado del pendiente y se conservan los enlaces de seguimiento.
- CI añade Ruff (E9/F) y auditoría estricta de dependencias con pip-audit dentro de los checks existentes; Actions fijadas por SHA y jobs limitados a 10 minutos.
- CI usa un entorno virtual aislado y versiones corregidas de setuptools (>=84.1.0, también en el backend de construcción) y pip (>=26.2), tras detectar vulnerabilidades de las herramientas preinstaladas.
- Episodios incrementales de actividad visual, corte por huecos de captura y cierre sin extrapolar al terminar la fuente; metadatos acotados en los informes de la CLI.
- Límites de ancho y altura en preprocesado, validación de fotogramas BGR y rechazo de capacidades no enteras/no finitas que podían eludir límites del búfer.
- Las entradas rechazadas y los errores de preprocesado no adelantan el estado temporal del motor.
- Benchmark reproducible de recursos con ensayos aislados, orden alternado, métricas CPU/RSS/payload y resumen JSON; sin dependencias nuevas.
- Evaluación temporal: emparejamiento bipartito de cardinalidad máxima mediante caminos aumentantes iterativos; sin dependencias nuevas.
- Pruebas de eventos solapados, oráculo exhaustivo de grafos pequeños y caminos largos.

## Alpha 0.1 — 2026-12-06
- Captura local, muestreo adaptativo y búfer limitado.
- Separación de fuentes de vídeo y liberación de captura.
- Evaluación temporal de eventos con métricas por evento.
- Documentación de TFG, seguridad y coordinación; pruebas y CI.
- Protocolo de colaboración autónoma: integración propia tras CI, reserva de tareas y comprobación de conflictos.
- Sin redes neuronales ni validación de incidentes reales.
