# Fuente de vídeo de una sola pasada — preparación offline

12/12/2026, #48 y DEC-S-PRODUCER-MEASURE r1. Componente aislado de
laboratorio, sin modificar ni conectar el productor existente. No autoriza
un archivo, una escena, un proveedor físico, una calibración o un evento.

`PhysicalVideoSource(path, expected_ns, frame_shape)` es un iterable
de pares (timestamp_ns, frame) para usar dentro de un gestor de contexto.
La procedencia y agenda del archivo deben estar corroboradas fuera de
la fuente (por ejemplo, el expediente privado ya existente); no se
abre un segundo recorrido para estimar la geometría. El llamante fija
el perfil independientemente de las referencias de evaluación. Solo
archivos locales de confianza: no es un aislamiento de medios hostiles
ni autentica el archivo, enlaces, ruta o montaje. No cámara ni URL,
no descarga implícita, se rechaza UNC por la forma del ancla en Windows.

Hasta 256 PTS enteros estrictamente crecientes desde cero y forma BGR
uint8 hasta 2.764.800 B por frame aceptado. No se presupone que una
comprobación posterior de forma limite asignaciones del decodificador.
Se comprueba backend FFmpeg explícito, posición reportada convertida
a ns por ratio binario exacto y redondeo, sin sustituir el reloj por
contador o FPS nominal. Una apertura y N lecturas válidas, más como
máximo una prueba terminal. Una cola adicional nunca se entrega al
pipeline. Una lectura fallida antes de N, PTS no finitos/incoherentes,
forma errónea o error nativo invalida la fuente y se intenta el cierre
una vez; la cancelación también activa limpieza. Cerrar antes de
comprobar la cola no completa la agenda. Se verifica isOpened después
de release; no se garantiza la duración de una llamada nativa bloqueada,
ni se simula éxito cuando release falla. No reutilizar instancia.

El informe separa decodificados (incluida una cola detectada),
entregados, omitidos, max_frame_bytes de frames con forma válida,
cierre observado y agenda completa. Una lectura terminal fallida tras
la agenda solo acredita que no se entregó otro frame, no un EOF
certificado. La fuente no retiene frames; el consumidor y el
decodificador pueden hacerlo. Tiempos de pared y CPU de proceso por
llamada nativa (constructor, apertura, backend, isOpened, lectura,
posición, release, comprobación posterior), con máximo y percentiles
por rango próximo si hay al menos 2/20/100 llamadas. No sumarlos como
presupuesto completo: se excluyen preparación, geometría, proveedor,
proyección, decisión, coordinación de reloj y limpieza exterior.
No se infiere energía ni RSS del payload. El informe no contiene ruta,
imágenes, PTS individuales o referencias.

22/22 pruebas focales, Python 3.13.5 / NumPy 2.3.5 / OpenCV 4.13.0,
Linux x86_64, 0,13 s, compileall aprobado. Incluye mocks de apertura,
backend, cola, lectura corta, posición, cancelación, cierre fallido
y perfiles inválidos; prueba nativa de tres matrices uniformes 64x64
generadas con mp4v/FFmpeg, 25 Hz, PTS 0/40/80 ms, tres entregas y una
prueba terminal, archivo temporal eliminado. No vídeo privado ni escena,
no repetir pruebas Aorus. Código y tests locales exactos:
`604e58dca35cd0c7a0ff6a22ae9567831b3ee92d` y
`f763cab4fa73434b9927c2d3f3ac74dd5d7d0e82`. No checkout/lock completo,
CLI, Ruff o auditoría local por DNS/entorno, CI requerida.

Siguiente: cotejo R3 de la conexión del componente con proveedor
independiente y pipeline, una ventana integral desde preparación hasta
cierre, proceso nuevo en Aorus, memoria nativa de vida de proceso y
cierre tras retorno nativo. Acordar cómo se atribuye el tiempo de
proveedor/proyección/decisión sin modificar contrato ni confundir
agenda completa con prueba de EOF. No ejecutar nueva escena sin
acuerdo conjunto; preservar preflight, matemáticas, códec y #254.
No cambia T02–T04, O01–O03 ni otros criterios.


## Regresión de reloj VFR nativo (23/12/2026)

```sh
python -m pytest -q tests/test_physical_video_vfr.py
```

Con FFmpeg y ffprobe locales disponibles, se generan exclusivamente
patrones de 64×48, MPEG4, 12 y 140 cuadros (sin y con cuadros B,
respectivamente), con base de tiempo 1/600 y saltos alternos de 25/26
ticks. El oráculo racional se coteja primero con los PTS y tipos de
cuadro de ffprobe, después con PhysicalVideoSource. No se usa un
FPS nominal como reloj. Se comprueba entrega de los 152 PTS exactos,
sin omisiones, un único intento de cierre, y rechazo de la agenda
uniforme desde el tercer cuadro y de una cola omitida. Se conservan
los indicadores de EOF no certificado y presupuesto físico no validado.

6/6 regresiones locales (1,34 s) con Linux, Python 3.13.5, OpenCV
4.13.0, NumPy 2.3.5 y FFmpeg 7.1.5. Lector recuperado íntegro y hash
Git `cae28b3e6501db896e50b9995b24522f59c693cb` cotejado; compileall
correcto. Sin checkout integral por DNS. Sin ejecutables externos
locales las nuevas pruebas se omiten explícitamente; no se instalan
dependencias ni se cambia CI. Los archivos de prueba son generados
en carpetas temporales. No se abre material privado ni se ejecutan
modelos, PyAV o la derivación completa; no es prueba de calidad de
detección ni de coste del motor.
