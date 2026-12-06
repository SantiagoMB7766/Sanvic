# Revisión transversal 001

Fecha: 2026-12-06. Base: main `324e3427396e5de129820af84183293261f42529`. Registro de trabajo #34. Se revisaron README, reglas de colaboración, roadmap, los 17 módulos Python de ejecución y las pruebas relacionadas. El objetivo fue reproducir fallos y corregirlos, conservando el procesamiento local y los límites existentes.

## Alcance

| Área | Comprobaciones |
| --- | --- |
| Fuentes, imágenes y escenas | Contrato BGR uint8, dimensiones, EOF/cierre de captura, timestamps, duración y referencias geométricas. |
| Motor y búfer | Límites por ejes/bytes/ítems/edad, estado temporal, muestreo, JPEG y contadores de descartes. |
| Detector | Integridad de pesos, preprocesado, validación de salida, clipping, NMS por clase, colas y presupuesto. |
| Episodios y métricas temporales | Corte por huecos, cierre sin extrapolación, IoU, matching, retrasos y tasa horaria. |
| Objetos y datasets | Matching por clase/score, ratios indefinidos, orden/cierre/capacidades JSONL, cobertura y hashes. |
| Informes y comparador | Coherencia por sesión/global, partición/umbrales/referencia, errores tardíos y publicación. |
| CLI y experimentos | Escrituras, recursos al fallar, medición de memoria, aislamiento/orden de ensayos y significado de sus estadísticas. |
| Configuración y versión | Dependencias/CI, comandos vigentes y controles aún pendientes en SECURITY.md. |

La lectura y los tests no cubren todos los estados posibles de OpenCV, decodificadores, cámaras, sistemas de archivos o hardware. No se ha medido cobertura porcentual de código ni se certifica ausencia de defectos. Se mantienen pendientes los controles adicionales de seguridad y las pruebas físicas descritos en SECURITY/roadmap.

## Fallos reproducidos y correcciones

| Caso | Antes | Resultado corregido |
| --- | --- | --- |
| `--report` de CLI/benchmark apunta a un archivo existente | Escritura directa podía destruir métricas, vídeo u otro archivo. | Se rechaza antes del trabajo costoso y se conserva el contenido. Se exige ruta nueva. |
| Falla el cierre del episodio o la serialización del resumen tras completar el export | El export podía haberse publicado antes del fallo del resultado final. | Exports e informe permanecen temporales hasta terminar y serializar. Un fallo de procesamiento/serialización limpia ambos; stdout no anuncia éxito. |
| Una escritura concurrente ocupa el destino | La escritura directa podía reemplazarla. | Publicación exclusiva mediante enlace duro; se conserva el archivo concurrente. |
| El llamante ya había iniciado tracemalloc | La CLI detenía ese perfil al terminar/fallar. | Conserva el perfil y declara `python_trace_scope=caller_trace`; no atribuye su pico a una medición aislada. |
| IoU de [0,1e308) consigo mismo | Devolvía 0 por desbordamiento de un intermedio. | Devuelve 1 con el denominador del casco; casos extremos contrastados con fracciones racionales. |
| Tasa horaria con FP y una duración mínima positiva | Devolvía infinito. | `ValueError` explícito si no cabe en float finito; cero FP sigue permitiendo tasa cero. |
| Repeticiones de benchmark `True` | Se trataba como una repetición. | Se exige entero no booleano. |
| Rectángulo sintético de 0.001/0.1 s | Generaba 0/2 frames en vez de 1/3 a 25 FPS. | Incluye todos los timestamps estrictamente anteriores al final, sin añadir el frame del límite. Las duraciones enteras de ensayos históricos conservan su corpus. |

Se retiró también la comprobación duplicada de fuente vacía, manteniendo el rechazo antes de finalizar los exports. La publicación de dos archivos no es una transacción atómica: ante una carrera o fallo de E/S al publicar puede aparecer uno completo antes de fallar el otro. Se requieren enlaces duros; no se garantiza durabilidad eléctrica. Los tiempos CLI incluyen el vaciado de los datos del export, pero excluyen serialización de métricas y publicación final.

## Optimización del evaluador espacial

Antes se calculaba y ordenaba una lista de todos los candidatos y se descartaban después los de IoU insuficiente. Ahora se filtran antes de ordenar, calculando cada IoU una sola vez. Se conserva el mismo criterio de arista, orden por IoU/índice, algoritmo de cardinalidad máxima y conteos. Para P candidatos y K elegibles por referencia se evita ordenar P cuando basta ordenar K; el peor caso denso se conserva.

Comparación del método `ObjectEvaluator.update` anterior extraído del commit base y el nuevo, en el mismo intérprete Python 3.12.16/Linux x86_64. Se usaron 128 referencias y 128 predicciones de clase 0, score 0.9, IoU mínimo 0.5 y 3 actualizaciones por ensayo. Cinco repeticiones por versión, alternando orden, tras una actualización de calentamiento por método/caso. Se excluyeron construcción de entradas y serialización. Los resúmenes completos coincidieron en todos los ensayos. La memoria se midió en pasadas separadas con tracemalloc para no distorsionar los tiempos.

| Grafo artificial | CPU antes mediana [mín, máx] ms | CPU después mediana [mín, máx] ms | Pico Python antes/después bytes |
| --- | --- | --- | --- |
| Sin aristas elegibles | 43.695 [42.750, 44.413] | 38.989 [38.254, 40.033] | 15144 / 12912 |
| Matching disperso | 45.370 [43.310, 45.750] | 39.488 [38.660, 40.156] | 29064 / 27832 |
| Todos contra todos | 53.872 [52.962, 54.320] | 54.258 [53.224, 54.459] | 173112 / 173064 |

En los dos casos dispersos, CPU mediana aproximadamente 11 % y 13 % menor. En el denso no hay mejora: la mediana aumenta 0.386 ms y los rangos se solapan. Son estadísticas descriptivas de este host, sin intervalos de confianza. No miden inferencia, energía, RSS, multicámara o precisión neuronal. Las entradas son grafos construidos, no un dataset representativo.

Reproducción de las entradas: para i en 0..127, x=(i % 16)/40, y=(i // 16)/10, caja (x,y,x+0.01,y+0.02). En el caso disperso se predicen las mismas cajas; en el disjunto se desplazan x1/x2 en +0.6. En el denso se usan 128 copias de (0,0,1,1) a cada lado. Estado nuevo por ensayo, tres updates, mediciones de CPU/pared separadas, mismo orden de cajas. [004-evaluator-cost.json](experiments/004-evaluator-cost.json) conserva tiempos individuales, calentamiento, huellas de ambos módulos y resultados. El método anterior se ejecutó con las mismas clases/funciones auxiliares, cuyo comportamiento no cambia en la evaluación espacial.

## Validación y continuidad

- 452 pruebas locales aprobadas con el modelo local aprobado explícito; CLI sintética de 12 s y benchmark CLI de 1 s correctos.
- Export/informe con modelo real para la escena breve de 2 s: 8 inferencias, con registros y predicciones idénticos al export del ensayo previo. La protección de salida no cambia las observaciones neuronales.
- Oráculos de IoU temporal racional y matching exhaustivo de cajas pequeñas con clases/scores; casos límite y desfavorables, fallos tardíos, recursos liberados y escritura concurrente.
- Ruff E9/F y auditoría estricta de todas las distribuciones instaladas aprobados. No se añadieron dependencias ni se desactivaron checks. La integración requiere también el CI obligatorio de la PR.

Los experimentos históricos permanecen asociados a su código y protocolo; no se cambian sus números para aparentar una mejora. La siguiente tarea sigue siendo implementar/ensayar la ráfaga neuronal acotada al inicio de cambio visual, con presupuesto/enfriamiento y ampliación de escenarios antes de cambiar valores por defecto. Precisión sobre datos reales, energía/RSS y validación de hardware continúan pendientes.
