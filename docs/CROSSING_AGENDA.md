# Agenda prospectiva de cruce físico

Preparación de T03/T04 e I02, sin apertura de TEST ni cambio del protocolo
[T01](SANTIAGO.md#acuerdo-t01--dec-m-event-acceptance-r1-9-de-diciembre-de-2026).
El evaluador existente ya cuenta emisiones durante abstención obligatoria.
La nueva utilidad detecta antes de grabar una agenda cuya exposición
ambigua o no asignada hace inalcanzable la cobertura prevista. No sustituye
la autorización, el protocolo de referencia ni la evaluación de resultados.

```python
from fractions import Fraction
from sanvic.offline_crossing_agenda import ScheduledSession, crossing_agenda
from sanvic.offline_crossing_evaluation import Reference, Span, Trial

second = 10**9
schedule = {}
plans = []
for i in range(12):
    group = f"g{i:02}"
    for j in range(13):
        session = f"{group}-{j:02}"
        label = "positive" if j < 5 else "negative" if j < 10 else "ambiguous"
        duration = (910 if label == "negative" else 10) * second
        schedule[session] = ScheduledSession(group, duration)
        window = Span(0, duration)
        reference = (Reference(Span(4*second, 6*second), (-1)**(i+j))
                     if label == "positive" else None)
        plans.append(Trial(session, group, window, label, (), (), reference))
report = crossing_agenda(tuple(plans), scheduled=schedule)
assert report.total.positive_windows == 60
assert report.total.negative_windows == 60
assert report.total.ambiguous_windows == 36
assert report.total.negative_ns == 54600 * second
print(report.total.coverage_ceiling, report.total.loss_budget_ns(Fraction(19, 20)))
print(min(row.coverage_ceiling for row in report.without_group.values()))
```

Ejemplo de planificación, no agenda autorizada ni evidencia real. La
duración negativa incluye 900 s de fondo programado y 10 s de ejemplo por
ventana; se propone para ilustrar el cálculo, no se presume revisada.
Los 36 intervalos ambiguos tienen cobertura evaluable nula por contrato.
El techo es (tiempo positivo + negativo) / tiempo programado completo.
Los huecos y las sesiones enteras no asignadas permanecen en el denominador.
El presupuesto de pérdida adicional es exacto en ns; un valor negativo
significa que ni cobertura perfecta de los intervalos conocidos alcanzaría
el objetivo. Un presupuesto positivo no prueba que se consiga. Los recuentos
por sentido y grupo son descriptivos; no acreditan independencia material.
La retirada de un grupo no se utiliza para elegir una reserva tras ver
resultados. No confundir retardo en PTS con latencia de procesamiento.

Antes de fijar agenda o grabar, confirmar procedencia, independencia,
permisos, finalidad y referencia física. Mantener el cruce neutral de un
objeto inanimado, cámara fija, sin personas ni audio. Una referencia
que no acredita continuidad queda retenida o ambigua. Conservar
metadatos y archivos en custodia autorizada. Después usar el evaluador
existente y contrastar el recorrido físico, sin promover una demo a I02.

Pruebas: `python -m pytest -q tests/test_offline_crossing_agenda.py`.

## Sesiones largas en laboratorio

A 5 Hz, 910 s representan 4550 marcas. A 30 Hz son 27 300. Las entradas
anteriores siguen limitadas a 256 y 4096 marcas. Para metadatos ya admitidos,
`evaluate_physical_evidence_long_lab` de `sanvic.offline_physical_decision`
acepta hasta 128 bloques de hasta 256 marcas globales por sesión. Conserva
un único índice y estado de cruce. No cortar una sesión en grupos para
hacerla caber. Los ejemplos de frecuencia sirven para dimensionar, nunca
para reconstruir PTS ausentes. Este límite no amplía los de decodificación
ni autoriza el uso de una fuente.

Congelar antes de la predicción la agenda, el reloj nativo por sesión y
las referencias independientes. Una ventana desde cero por sesión asignada.
Entregar al productor solo observaciones, reloj y parámetros físicos. En la
evaluación, usar los mismos bloques congelados y los resultados en orden.

```python
from sanvic.offline_physical_trial import BlockPlan, assess_physical_agenda_lab

frozen = tuple(BlockPlan(p, clocks[p.session]) for p in plans)
result = assess_physical_agenda_lab(
    frozen, runs, scheduled=schedule, tolerance_ns=tolerance_ns,
)
global_ns, negative_ns = result.exposure_margins_ns(
    coverage=Fraction(19, 20), negative_ns=15 * 3600 * second,
)
```

Aquí `clocks` contiene tuplas de bloques, `runs` entrega objetos
`PhysicalRun` y la tolerancia se fija por protocolo. Un margen negativo
indica déficit. Las colas sin observación y las sesiones sin asignar siguen
en el denominador global y por grupo, también al usar `group_sensitivity`
sobre `result.assessment.by_group`. Una predicción ausente conserva su
ventana. Revisar también `result.outcomes`, omisiones, ambigüedad y
violaciones. Los márgenes por sí solos no validan la calibración, los
permisos, la procedencia de los ticks ni el ensayo.

Pruebas con metadatos generados en `tests/test_physical_long_agenda.py`.
