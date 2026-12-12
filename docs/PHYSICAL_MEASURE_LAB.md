# Medición del productor físico en laboratorio

12/12/2026 · #48 · [detalle acordado](https://github.com/SantiagoMB7766/Sanvic/commit/6247d1cd4616a5d9c7025543b6b1505f2b21c774) · [rutas confirmadas](https://github.com/SantiagoMB7766/Sanvic/commit/6081475a1dd51bea42b3f221cd5a480fd97ecd4a).

## Alcance y uso

`tools.physical_measure_lab.measure_physical` compone en una pasada la
[fuente local #262](PHYSICAL_VIDEO_SOURCE.md), la [calibración de franja](OFFLINE_STRIP_CALIBRATION.md),
el proveedor inyectado y la decisión offline. Solo admite el perfil
de laboratorio de confianza. No hay CLI de activación ni salida a la API.
No ejecutar una escena nueva. Para repetir solo las pruebas generadas:

```bash
python -m pytest -q tests/test_physical_measure_lab.py tests/test_offline_physical_pipeline.py tests/test_physical_video_source.py tests/test_offline_strip_calibration.py tests/test_offline_projection_certificate.py
```

El diccionario calibration contiene los argumentos de calibrate_strip.
El [certificado #263](OFFLINE_PROJECTION_CERTIFICATE.md) se calcula una
vez por perfil a profundidad 2, sin sustituir el error total de la
proyección. Un ajuste nominal no habilita calibration_verified. La cota
de los coeficientes presupone errores externos defendibles y no cubre
por sí sola distorsión o contacto. El proveedor recibe una vista prestada
de solo lectura. Debe justificar extremos, apoyo, huella y continuidad
independientemente de las referencias. Sin ello procede abstención.
El proveedor de pruebas codifica posiciones en matrices uniformes.
No sirve para vídeo real ni se entrega como proveedor operativo.

## Contabilidad

instrument=False llama al punto de entrada público. instrument=True
usa el mismo algoritmo con un observador privado síncrono. Se mantiene
la semántica de close_reason, incluido cancelled. No se añade cancelación
asíncrona de una llamada nativa. Una interrupción del proceso por
KeyboardInterrupt o SystemExit se propaga tras intentar cerrar. Si el cierre
lanza a la vez una excepción ordinaria, se conserva la interrupción original
y se encadena el fallo de limpieza como causa. Se intenta liberar una vez.
El [cotejo de Miguel](https://github.com/SantiagoMB7766/Sanvic/pull/265#issuecomment-7648716125)
detectó que la primera versión ocultaba la interrupción al fallar release.
Se reprodujo con ambos modos. Las 22 regresiones añadidas cubren la fuente,
el cuerpo del contexto, el proveedor y el diagnóstico, incluido el cierre
de un generador suspendido.

Los dos relojes empiezan antes de construir el perfil y acaban después
de cerrar la fuente y resolver la decisión. Cada cambio de etapa atribuye
el intervalo transcurrido solo a la etapa más interna. Incluso al salir
por error, la suma de nanosegundos de las etapas es exactamente el total
para cada reloj. El diagnóstico incluye la coordinación de las filas y
excluye las llamadas anidadas a fuente, proveedor y proyección. La decisión
excluye el diagnóstico. El residual recoge tiempo fuera de las etapas.
El coste del observador también afecta a las etapas. Para estimarlo se
compara con el recorrido sin desglose. La memoria auxiliar del contador
es constante. El informe de la fuente y las filas siguen acotados por
las 256 observaciones y una lectura terminal.

Las distribuciones nativas de la fuente se solapan con el desglose y
no se suman de nuevo. through_close_ns va desde el último retorno de
la fuente anterior a release hasta el final, incluyendo cierre y trabajo
restante. after_last_source_call_ns empieza tras la última llamada,
incluida la comprobación de cierre. No miden por separado las posibles
llamadas internas del proveedor. CPU de proceso incluye hilos, un cero
puede ser falta de resolución. El informe, la consulta de memoria, los
argumentos preconstruidos y la inicialización externa del proveedor
quedan fuera de la ventana. No inferir energía.

Inspeccionar failure para excepciones externas, source.failure y
schedule_complete para el decodificador y result.physical.reason,
abstentions y verified_coverage para la decisión. Una lectura terminal
fallida no prueba EOF. La ausencia de una excepción externa no acredita
éxito. Un fallo de fuente, proveedor o cierre impide liberar candidato.

## Evidencia generada

140 pruebas focales en Linux x86_64 con Python 3.12.16, OpenCV 4.14.
Veinte perfiles con captura simulada, incluido fallo después de un cruce,
1/256/257 observaciones, PTS, cola, cancelación, errores de lectura,
apertura y liberación, ausencia de apoyo y de calibración. Se comparan
la decisión completa, los diagnósticos sin tiempos y el estado de la
fuente. Comprobación adicional con relojes deterministas, dos interrupciones
y FFmpeg mp4v real sobre tres matrices uniformes de 100×60 a 25 Hz.

Microprueba de ese último caso en la revisión 5a7d698 previa al ajuste de doble fallo, un hilo OpenCV y OpenCL desactivado,
una pareja de calentamiento y 31 parejas alternando orden en un proceso.
Igualdad en las 31 parejas. Medianas y extremos en ms.

| Desglose | Pared | CPU |
|---|---:|---:|
| Sin desglose | 4,509 (4,165–5,721) | 4,684 (4,239–5,851) |
| Exclusivo | 4,510 (4,091–5,972) | 4,673 (4,245–5,845) |

No hay ahorro demostrado. La mediana de through_close_ns fue 875783 ns.
La cota superior de coeficientes en estas entradas afines coincidió con
la original (0,042476 mm aprox.). El pico RSS del proceso de microprueba
fue 122900480 bytes, incluyendo importaciones, escritor y repeticiones.

## Pendiente antes de aceptar T02–T04

Cotejo independiente R3 de cambios y evidencia, proveedor físico verificado,
calibración y límites de error independientes, continuidad y acuerdo
conjunto de escena. Para la medición integral futura se requiere proceso
nuevo Windows nativo, preparación completa del proveedor en la ventana,
hilos y OpenCL verificados, PeakWorkingSetSize del proceso completo
≤512 MiB y cierre ≤2 s tras retorno nativo. Falta validar el recorrido
Windows API/consola por separado. Mantener el protocolo T01, la revisión
independiente de omisiones, falsos avisos y abstenciones y los límites
de uso. No repetir el preflight ni dar por aceptado el presupuesto.
