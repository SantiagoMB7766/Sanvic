# Episodios de actividad visual

`EpisodeSegmenter` convierte fracciones de cambio del motor en intervalos. Consume todos los fotogramas procesados, aunque el muestreo adaptativo no los seleccione para almacenar JPEG. No conserva fotogramas ni una lista de episodios: mantiene un único candidato con estado O(1). El consumidor recibe cada episodio terminado una sola vez.

## Contrato temporal

Valores por defecto: umbral de cambio 0.004, quietud de 1.5 s, hueco máximo entre observaciones de 1 s y al menos dos observaciones de cambio con tiempos distintos.

- El candidato comienza con la primera observación que alcanza el umbral. Una nueva observación por encima del umbral reinicia el tiempo de quietud.
- Se cierra con el primer fotograma por debajo del umbral cuyo tiempo desde el último cambio alcanza la quietud configurada. El intervalo incluye esa cola de observación; su fin es el tiempo de ese fotograma, con convención semiabierta.
- Si el hueco entre fotogramas supera el máximo, se cierra en el último tiempo observado, antes del hueco. La nueva observación puede iniciar otro candidato. No se presupone continuidad durante una pérdida de captura.
- Al terminar la fuente, pulsar Q o llamar a `finish()`, el fin es el último tiempo observado, aunque no se haya completado la quietud. Se marca `stream_end`, para distinguir censura de cierre por quietud. No se amplía hasta la duración solicitada ni se inventa el tiempo del siguiente fotograma.
- Se descartan candidatos con menos observaciones que el mínimo o duración nula. Los tiempos duplicados se ignoran, conservando la primera observación. Los tiempos deben ser finitos, no negativos y no decrecientes; las fracciones, finitas en [0,1]. Las observaciones inválidas no modifican el estado.

Los motivos de cierre son `quiet`, `observation_gap` y `stream_end`. Después de `finish()` no se admiten nuevas observaciones; llamadas adicionales a `finish()` no emiten nada.

## Informe e integración

```bash
python -m sanvic.cli --seconds 24 --max-episodes 128
```

El JSON conserva las métricas previas y añade `visual_activity`, con versión de esquema 1, observación `visual_change`, clasificación `null`, configuración del segmentador y episodios terminados. Cada episodio contiene `interval` (`start`, `end`), `peak_motion`, `motion_observations` y `end_reason`. La CLI retiene solo los últimos N episodios (128 por defecto, máximo configurable 4096); `completed_episodes`, `retained_episodes` y `evicted_episodes` permiten detectar truncamiento. No contiene rutas de la fuente, identidades ni imágenes.

La API devuelve un `Interval` directamente compatible con `evaluate_events`. Para evaluación completa se necesita un consumidor que conserve todos los intervalos pertinentes o una sesión con `evicted_episodes == 0`. No calcular métricas del experimento completo sobre una cola truncada. No inferir las horas de cámara a partir del tiempo de ejecución offline ni de la duración solicitada cuando hay EOF anticipado o huecos.

## Límites de interpretación

`peak_motion` es la mayor fracción de píxeles con cambio suficiente, no una probabilidad de hurto, violencia o accidente. Un cambio de luz o de cámara puede producir episodios. El filtro por número de observaciones depende de la frecuencia de entrada y no demuestra una reducción real de falsas alarmas. Un cambio de escena tras un hueco tampoco demuestra movimiento durante el hueco.

La cola acotada limita el número de metadatos retenidos; el búfer JPEG tiene sus propios límites. Un episodio continuo puede permanecer abierto hasta finalizar la fuente. No hay todavía notificaciones en directo, interfaz de revisión, almacenamiento persistente de evidencias ni clasificador semántico. Las pruebas son sintéticas y verifican contratos temporales, no precisión de detección de incidentes.
