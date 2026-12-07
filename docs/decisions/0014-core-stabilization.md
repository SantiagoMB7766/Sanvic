# 0014 — Captura, recursos y reproducibilidad del núcleo

**Referencia:** [issue #46](https://github.com/SantiagoMB7766/Sanvic/issues/46).

## Captura y tiempo

El adaptador de webcam toma tiempo monotónico local al finalizar cada lectura. Para archivos intenta `CAP_PROP_POS_MSEC` de OpenCV tras decodificar. Ancla la primera posición disponible en el tiempo nominal de ese fotograma y acepta avances estrictos; si la posición no está disponible, se repite o retrocede, estima con el FPS nominal (25 si es desconocido). El informe separa los fotogramas entregados con posición del backend de los estimados. Permite conservar intervalos VFR cuando el backend los ofrece. No garantiza acceso a PTS originales ni al tiempo de exposición. Puede decodificar un fotograma al alcanzar el límite de duración para observar su posición; se cuenta en `decoded_frames` pero no se entrega.

`capture.termination` tiene los siguientes significados:

| Valor | Significado |
|---|---|
| `duration_limit` | Se alcanzó el límite solicitado. |
| `consumer_stopped` | El consumidor dejó de pedir frames, por ejemplo al cerrar la vista previa. |
| `likely_eof` | `read()` devolvió falso y coincide con el total anunciado por el backend. El total puede ser aproximado. |
| `possible_truncation` | `read()` devolvió falso antes del total anunciado. La CLI conserva los fotogramas entregados. También puede ocurrir en VFR válido si el backend calcula un total incorrecto. |
| `eof_or_decode_failure` | OpenCV no permite distinguir EOF de fallo de decodificación con los datos disponibles. |

Un fallo de primera lectura, fallo de webcam, error explícito de decodificación o fotograma inválido produce un error; no se publica el informe de esa ejecución. La fuente cierra el iterador y libera la captura al salir, incluso si falla el consumidor.

## Recursos y diagnóstico

El flujo es síncrono: se lee al solicitar el siguiente fotograma y no se mantiene una cola de entradas en Python. El búfer acota edad, elementos y JPEG retenido; las colas de episodios y detecciones siguen acotadas por separado. Tras cada iteración se sueltan las referencias de la CLI al fotograma y a su copia de vista previa. Las asignaciones internas del decodificador y de la red no quedan sujetas a esos límites.

`capture` mide número, tiempo de pared acumulado y máximo de llamadas completadas a `read()`, incluidos EOF y lecturas para comprobar el límite. `resources` mide bytes del mayor fotograma entregado, media y máximo del procesamiento aguas abajo (incluida la vista previa si se usa), y RSS pico del proceso antes de la ejecución y al preparar el resultado. RSS es el máximo de la vida del proceso, en bytes en macOS/Linux; `null` en Windows. El pico JPEG y `tracemalloc` tienen ámbitos diferentes. Estas mediciones no estiman latencia de alertas ni detienen una llamada nativa que no retorna. Captura en otro proceso con plazo y reconexión queda para el trabajo con fuentes de red, si las pruebas del piloto lo requieren.

`setNumThreads(1)` se conserva como solicitud. CLI y benchmark distinguen solicitud y valor reportado; GCD en macOS puede devolver el límite del pool. Esto no es una medición de los hilos activos.

## Reproducibilidad y corpus

El lock de desarrollo fija wheels por versión y hash con marcadores por versión de Python/plataforma; se instala con pip y se construye el editable con las herramientas del mismo entorno. Así no se añaden resoluciones de dependencias durante el build local. CI reutiliza los checks Linux obligatorios e incorpora una sola configuración macOS arm64 con Python 3.12; no descarga modelos. El runtime del paquete mantiene sus rangos de compatibilidad. Actualizar el lock requiere revisión y auditoría de las versiones realmente instaladas.

La [auditoría de corpus](../CORPUS.md) reutiliza el lector de referencias local, conserva las omisiones y no interpreta hashes como evidencia de independencia. Se mantiene separada de la inferencia.

## Comprobación local

En Apple M3/arm64, los entornos nuevos de Python 3.11.18 y 3.12.15 completaron 745 pruebas cada uno con ambos ONNX. Un MKV VFR sintético conservó sus ocho posiciones irregulares y el corte exclusivo; el total reportado de 520 mostró que `possible_truncation` es un aviso, no un veredicto. Un MP4 sintético completo entregó 25 fotogramas y uno recortado físicamente entregó 16 de los 25 anunciados. Un MP4 que no se pudo abrir falló sin publicar informe.

Benchmark `--seconds 12 --repeats 3` por versión, en el mismo Mac, Python 3.12.15, NumPy 2.5.5 y OpenCV 4.14.0, comparando `402ddce` y la rama local. CPU mediana fijo: 35,10 → 35,10 ms; adaptativo: 17,07 → 17,12 ms. RSS pico mediana fijo: 63,70 → 63,65 MB; adaptativo: 63,21 → 63,31 MB. El pico JPEG (496.976 y 108.580 bytes) y los fotogramas seleccionados (300 y 58) no variaron. Son medidas descriptivas del motor sintético offline; no miden el coste de lectura de archivos, webcam, inferencia ni alertas.
