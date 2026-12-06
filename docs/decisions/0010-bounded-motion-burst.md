# 0010 — Ráfaga opt-in con presupuesto compartido

Fecha: 2026-12-06. Estado: implementado como opción experimental.

El experimento 003 mostró que el presupuesto fijo de 1 FPS omitía una aparición breve. Mantener 5 FPS captaba un frame de esa aparición, con mayor coste de CPU. Se necesita comprobar una política que reserve capacidad para el inicio de cambio visual sin sostener continuamente esa frecuencia.

Se añade `BurstCadence`, un controlador O(1) sin imágenes ni historial de frames. Observa todos los timestamps y la fracción de cambio del motor. Una transición de movimiento bajo a alto abre una ventana semiabierta de 0.4 s, con enfriamiento de 2 s entre aperturas. Un hueco mayor de 1 s cierra la ventana y reinicia el estado de movimiento; el presupuesto y el enfriamiento se conservan. Duplicados usan la primera observación y las entradas inválidas no mutan el estado.

Inferencias base y ráfaga comparten un depósito de capacidad 2, inicialmente lleno y con reposición de 1 crédito/s por defecto. Un intento consume un crédito; además, ambos respetan un techo de 5 FPS, con tolerancia numérica de comparación de 1 ns. En cualquier intervalo de duración T el depósito acota admisiones por C+rT, salvo redondeo de float. Son tiempos de vídeo/observación; no son un límite de potencia, memoria nativa o utilización de CPU en tiempo de pared. No se reembolsan intentos fallidos.

La inferencia base requiere selección JPEG; la ráfaga puede admitir un frame original no seleccionado. `DetectionSession` conserva su segundo límite temporal, configurado al pico efectivo, y al terminar se comprueba igualdad entre admisiones y forwards realizados. No se modifica el modelo. El contador de admisiones base/ráfaga describe qué regla permitió cada intento; no calcula forwards adicionales respecto a otra ejecución. Una ráfaga desplaza el calendario de futuras inferencias base y puede omitir observaciones diferentes.

`--detection-burst` exige modelo y base <=5 FPS; el modo anterior y su valor por defecto permanecen como antes. El informe y el manifiesto JSONL registran política y parámetros; el informe añade contadores de presupuesto, separación, enfriamiento, duplicados y huecos. Inferir no fuerza retención JPEG: no se afirma disponibilidad de una imagen de evidencia para todos los frames extra.

El experimento existente admite `--include-burst`, conserva el ensayo de dos modos por defecto y separa resultados por `configuration`, no por el pico compartido de 5 FPS. Con tres repeticiones rota 1/5/ráfaga, 5/ráfaga/1, ráfaga/1/5. El experimento 005 documenta datos y límites.

Se mantienen pendientes diversidad de fases/duraciones, fondo cambiante, presencia/latencia temporal definida y validación real antes de adoptar un nuevo valor por defecto. No se estima significación ni se extrapola precisión poblacional de variantes correlacionadas.
