# Auditoría previa de resiliencia de captura — #49

**Estado:** auditoría y pruebas locales contra `dfa1d2d` (PR #59 integrada). [#49](https://github.com/SantiagoMB7766/Sanvic/issues/49) depende de [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48), que sigue abierta. Esta auditoría no implementa plazos, reconexión, cancelación ni métricas nuevas.

## Comportamiento que hay que conservar

`sanvic/sources.py` entrega `VideoSource.frames` como iterador de `(timestamp_s, ndarray BGR)`. Generadores sintéticos, archivo local y webcam comparten la entrada; solo captura real usa `VideoCapture`. La CLI consume por demanda dentro de `ExitStack`: no hay hilo productor, proceso de lectura ni cola de fotogramas Python. El búfer JPEG y la retención de episodios/objetos tienen límites propios. No acotan la asignación nativa del decodificador antes del preprocesado, ni su RSS. `sanvic/resources.py` mide el pico de RSS del proceso en macOS/Linux; en Windows devuelve `None`.

| Ruta | Estado actual y riesgo |
|---|---|
| Validación y apertura | `validate_source()` revisa ruta y duración; no reserva el archivo ni abre el dispositivo. `VideoCapture(...)` y consultas del backend son síncronos. Si la construcción no retorna, todavía no existe un objeto en el `finally` del adaptador. Una apertura que retorna sin abrir se rechaza y se libera; no hay reintento. |
| Lectura | `read()` se ejecuta en el hilo del consumidor. La duración de webcam se comprueba antes y después; no es un plazo de operación. La latencia registrada solo aparece cuando la llamada retorna. Una lectura fallida o un frame inválido abortan en directo; en archivos, tras frames válidos, el backend puede no distinguir EOF y fallo de decodificación. Se conserva `likely_eof`, `possible_truncation` o `eof_or_decode_failure` como diagnóstico, sin presentar certeza. |
| Tiempo e índices | Webcam usa tiempo monotónico relativo local; archivos usan posición del backend o estimación nominal y cuentan qué método se usó. Los índices JSONL son de frames procesados en orden; reabrir un archivo automáticamente podría duplicarlos. Para directo, una reconexión debe conservar huecos reales o acordar el cambio de sesión, sin sintetizar evidencia. |
| Cancelación y cierre | Salir del contexto cierra el iterador antes de `release()`, incluso si falla el consumidor. Esto funciona si el control vuelve a Python; `release()` también puede bloquear, y un error de cierre puede ocultar un error anterior. No hay un supervisor para interrumpir llamadas nativas ni una API de cancelación desde otro ejecutor. |
| Métricas | Lecturas realizadas, duración total/máxima, frames decodificados y timestamps estimados; la CLI distingue procesamiento, RSS y JPEG. Aún no hay contadores de aperturas fallidas, invalidez, recuperaciones, backoff ni estado; un fallo fatal no publica informe de éxito. |

## Opciones a evaluar después del desbloqueo

- **Timeouts nativos.** OpenCV 4.14 documenta [open/read timeout](https://github.com/opencv/opencv/blob/4.14.0/modules/videoio/include/opencv2/videoio.hpp) solo para FFmpeg y GStreamer y como parámetros de apertura. En el wheel local, un AVI abre vía `CAP_FFMPEG` con ambos parámetros de 100 ms; `set()` posterior devuelve `False` para los dos. Eso no demuestra que todos los demuxers o `release()` cancelen ante bloqueo. AVFoundation en macOS, V4L2 en Linux y MSMF/DirectShow en Windows no están cubiertos por esa garantía. El wheel del Mac tiene FFmpeg y AVFoundation, sin GStreamer. No se usaron webcam ni equipos Linux o Windows para estas mediciones.
- **Hilo y plazo en el consumidor.** Esperar con un límite no cancela código nativo; no usar esto como garantía de cancelación. Tampoco llamar a `release()` desde otro hilo basándose en una suposición de seguridad del backend.
- **Aislamiento local.** Si un plazo efectivo debe cubrir apertura, lectura y cierre entre backends, evaluar un único proceso hijo propietario de la captura en modo opt-in. Mantener el camino actual para sintéticos y evitar colas ilimitadas; medir el coste del transporte. El supervisor debe acotar inicio, respuesta y cierre, intentar parada cooperativa, terminar y recoger al hijo si no responde, y cerrar sus extremos de comunicación. No tratar la disponibilidad de bytes en un pipe como prueba de que un frame completo puede leerse sin bloquear; probar transferencia parcial y cancelación. Usar un mecanismo compatible con `spawn` para no depender de `fork` con hilos de OpenCV. Sin dependencia nueva propuesta para este ensayo.
- **FFmpeg como subproceso.** Es una alternativa si hay un backend objetivo y el proceso existente no cumple los plazos; implicaría gestionar un binario separado, negociación de formatos, tiempo de decodificación y tratamiento de errores. No es requisito para la primera fuente local/simulada ni sustituye la supervisión y recolección del proceso.

En directo, diseñar reintentos limitados con backoff configurable y cancellable, sin alterar el camino de un archivo reproducible ni confundirse con EOF. La política exacta, valores predeterminados y efectos en sesión/relojes quedan pendientes. No se requiere RTSP, ONVIF ni multicámara para probar esto.

## Referencia medida

Apple M3 ARM64, macOS 27.2.1, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14.0. AVI/MJPEG **sintético** a 25 FPS, 12 s, misma entrada en **tres procesos aislados** con CLI sin vista previa ni inferencia. Se solicitó un hilo OpenCV y GCD reportó 8. Los tres ensayos procesaron 300 frames, seleccionaron 58 y terminaron `likely_eof`.

| Medición | Mediana | Rango observado |
|---|---:|---:|
| Lectura media dentro de cada ejecución, incluido intento final | 0,166 ms | 0,164–0,167 ms |
| Lectura máxima dentro de cada ejecución | 0,455 ms | 0,448–0,768 ms |
| Tiempo de pared de la CLI | 76,5 ms | 75,9–113,7 ms |
| Tiempo de CPU de la CLI | 121,5 ms | 119,8–128,4 ms |
| Throughput offline | 3.923,49 FPS | 2.637,85–3.953,82 FPS |
| RSS pico de proceso | 67,67 MB | 67,60–67,68 MB |

Una lectura de webcam **simulada** que tardó 75,2 ms excedió una duración solicitada de 20 ms; el descarte ocurrió al retornar. En un ensayo aparte, una espera deliberadamente bloqueante se introdujo durante apertura, lectura o cierre, tres veces por caso. Las nueve llamadas seguían atrapadas al llegar al límite externo de 800 ms. El arnés de prueba, ajeno a Sanvic, envió `kill` y recogió los nueve procesos; medianas desde `kill` hasta recolección: 6,30 ms (apertura), 5,07 ms (lectura) y 5,32 ms (cierre). Esto no mide cancelación ni liberación cooperativa del backend de producto; el cierre nativo no se ejecuta tras una terminación forzada.

Al truncar a la mitad el AVI sintético, la CLI publicó 150 de los 300 frames declarados con `possible_truncation`. Una copia de solo 48 bytes no pudo abrirse: salida 1, sin informe. Ambos resultados corresponden al comportamiento existente de esta versión del backend.

No hay medición posterior ni recuperación implementada. Para reproducir la referencia sana, generar el mismo rectángulo de `sanvic.synthetic.frames(12)` como AVI/MJPEG de 25 FPS y ejecutar `python -m sanvic.cli --source <archivo-local> --seconds 12` tres veces en procesos nuevos. Comparar después con la misma entrada, entorno y política. Los FPS son offline, no capacidad en directo ni resultados de un piloto.
