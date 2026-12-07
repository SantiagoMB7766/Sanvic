# 0017 — Captura supervisada local (#49)

**Alcance aprobado:** [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48) autoriza el contrato mínimo y [#49](https://github.com/SantiagoMB7766/Sanvic/issues/49) lo implementa sin aprobar el contrato v1 completo. El modo predeterminado sigue en el proceso principal. El modo supervisado está disponible para archivos locales y generadores sintéticos; no cubre webcam física, RTSP ni ONVIF.

## Activación y ciclo de vida

Ejecutar desde un módulo o script con guardia `__main__`, compatible con `spawn`:

```python
from threading import Event

from sanvic.sources import CaptureOptions, open_source


if __name__ == "__main__":
    cancel = Event()  # Otro hilo del consumidor puede solicitar la parada.
    with open_source(
        "synthetic", 2, supervision=CaptureOptions(), cancel=cancel
    ) as source:
        for timestamp, frame in source.frames:
            pass
    print(source.diagnostics)
```

Un hijo posee el decodificador y el supervisor solicita un solo frame a la vez. Un socket local transporta una cabecera JSON acotada a 4 KiB y bytes BGR continuos. El supervisor valida dimensiones, forma y longitud antes de reservar el frame y aplica el mismo plazo absoluto a cabecera y carga. Los frames incompletos no se entregan. Cada array entregado posee su contenido a través del búfer recibido y no se sobrescribe al solicitar otro frame. El límite de transporte no es un límite para la memoria que el decodificador pueda usar antes de entregar el frame.

- `CaptureOptions` fija plazos de apertura, lectura y cierre de 5, 2 y 2 s por defecto, y un máximo de 32 MiB por frame. La lectura supervisada mide petición y transporte además de la lectura; no es la misma métrica que `cap.read()` directo.
- En una parada normal se solicita liberar la captura, se verifica la salida y se recoge al hijo. Ante una operación colgada se cierra el canal y se escala de `terminate` a `kill` si hace falta; los plazos de recolección son adicionales. La cancelación con `Event` se atiende durante apertura, lectura, cierre pendiente y backoff. La muerte del padre se vigila desde un hilo del hijo ligado a ese proceso. La terminación forzada recupera los recursos del proceso que controla el SO; no ejecuta `release()` ni garantiza una parada instantánea de un controlador nativo. Si el hijo no se puede recoger, se informa del fallo y no se abre otro.
- `simulated_live=True` elige tiempo monotónico relativo al primer arranque válido y permite recuperar la fuente sintética manteniendo la misma sesión. El máximo de reintentos es por sesión (2 por defecto), con backoff de 0,1 s exponencial hasta 1 s, presupuesto de recuperación de 10 s y límite de duración de la sesión cuando ya está activa. Cada nuevo hijo empieza solo después de recoger al anterior. Archivos y sintéticos en modo offline conservan sus propios timestamps y no se reabren. Se preserva la distinción entre EOF probable, posible truncamiento y fin ambiguo.
- `source.diagnostics` añade estado, códigos de error agregados, fallos de apertura/lectura/cierre, reintentos, tiempo de recuperación, huecos y pérdida conocida/desconocida. Una recuperación registra el intervalo desde el último frame entregado hasta el siguiente frame válido (o fin desconocido). Los frames inválidos confirmados se cuentan; no se calcula un número perdido suponiendo FPS nominal. Los códigos de diagnóstico no incluyen rutas, mensajes de backend ni contenido de vídeo.

El contrato `VideoSource.frames` sigue entregando `(timestamp_s, ndarray BGR)`. La evaluación y los índices de exportación JSONL no cambian. CI prueba el ciclo de vida con fuentes sintéticas; la detección de muerte abrupta del padre se comprobó adicionalmente en macOS, sin extrapolar a controladores de cámara ni prometer plazos de tiempo real.

## Coste observado en un AVI sintético

Apple M3 ARM64/macOS 27.2.1, Python 3.12.15, NumPy 2.5.5, OpenCV 4.14.0. Tres procesos por modo, orden alternado; misma entrada AVI/MJPEG de 12 s a 25 FPS, sin inferencia ni vista previa. Se usó el mismo consumidor de CLI con la fuente supervisada inyectada solo en el segundo modo. Ambos procesaron 300 frames, seleccionaron 58, conservaron un pico JPEG de 108.588 bytes y notificaron EOF probable.

| Mediana | Directo | Supervisado |
|---|---:|---:|
| Lectura media (incluye IPC solo en supervisado) | 0,167 ms | 0,891 ms |
| Pared, con apertura y cierre | 76,9 ms | 420,4 ms |
| CPU supervisora/CLI | 128,3 ms | 218,6 ms |
| CPU del hijo ya recogido | — | 260,4 ms |
| RSS pico CLI / hijo por separado | 67,81 MB / — | 64,68 MB / 63,36 MB |
| Throughput offline | 3.902 FPS | 714 FPS |

El coste de arranque, transferencia y supervisión justifica mantener la opción desactivada por defecto. Los picos RSS de procesos distintos no son un pico simultáneo sumable. El benchmark no mide calidad de inferencia, energía ni capacidad en directo.
