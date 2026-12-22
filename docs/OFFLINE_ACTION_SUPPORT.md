# Soporte observado de referencias de acción

Diagnóstico offline optativo para [la evaluación temporal](OFFLINE_ACTION_EVALUATION.md)
y [su comparación emparejada](OFFLINE_ACTION_COMPARISON.md). No modifica el
productor ni los criterios de aceptación.

```python
from sanvic.offline_action_support import summarize_reference_support

support = summarize_reference_support(
    original_trials, cuts_by_session=independent_cuts,
    iou_numerator=1, iou_denominator=2,
)
```

El ejemplo no selecciona un punto operativo ni autoriza una evaluación.
El custodio acredita originales, referencias congeladas, intervalos
observados, cortes y permisos antes de usarlo.

Para cada referencia, se calcula la duración exacta de su intersección
con la cobertura observada, en nanosegundos enteros. El diagnóstico
agrupa las referencias sin observación, parcialmente observadas y
completamente observadas. Cada grupo conserva los aciertos, omisiones,
duración de referencia y duración observada, en el total, por clase
y por grupo de origen. Se conserva incluso un grupo sin positivos.

El matching es el mismo uno a uno del evaluador con el IoU racional
predeclarado y la cobertura revisada y observada de las predicciones.
Una referencia parcialmente observada puede ser un TP; una referencia
totalmente observada puede ser un FN. No se suprimen omisiones. Los
marginales de aciertos y omisiones deben coincidir con los TP y FN
de la evaluación con los mismos cortes y parámetros. El barrido de
intersección conserva los huecos; la complejidad de ese barrido es
lineal en referencias e intervalos observados por bloque.

Ausencia de observación no implica abstención explícita ni demuestra
la causa de un FN. Este diagnóstico no mide calibración, precisión
condicionada, riesgo poblacional, latencia ni significación estadística.
No sustituye los falsos positivos, desconocidos, negativos o retardos.
No autoriza TEST, no descongela V4 ni activa M2.

## Validación de laboratorio

10 pruebas focales sobre el nuevo módulo y sus pruebas exactas, con
reproducción aislada del evaluador (dataclasses mínimas y funciones de
cobertura, matching y partición). 4096 combinaciones discretas de
cobertura y emisiones verificadas con un oráculo independiente, además
de casos de acierto parcial, omisión con observación completa, grupo
sin positivos, cortes, tiempos por encima de 2^53 y rechazos.
No se ejecutó el checkout completo local por DNS. CI completa requerida
antes de integrar. Sin datos reales, modelos, nuevos permisos ni cierre
de T03/T04.
