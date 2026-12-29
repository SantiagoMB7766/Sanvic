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
