# Comparación offline emparejada de acciones r1 (14/12/2026)

Complemento interno R2 de [evaluación de acciones](OFFLINE_ACTION_EVALUATION.md),
[exposición negativa](OFFLINE_ACTION_NEGATIVE.md) y [bloques físicos](OFFLINE_ACTION_BLOCKS.md).
No cambia sus métricas, el productor, la admisión, los modelos ni sus contratos.

## Procedimiento

El custodio debe verificar antes de llamar a `compare_action_trials` la identidad
externa de los candidatos congelados, entradas y originales, perfil/semántica,
partición, permisos, manifest y referencias selladas. La igualdad de los objetos
Python no acredita esas condiciones. Para TEST se requiere autorización específica
previa; no se abren predicciones ni se seleccionan parámetros desde esta utilidad.

```python
from sanvic.offline_action_comparison import compare_action_trials

result = compare_action_trials(
    baseline_trials, candidate_trials,
    cuts_by_session=independent_cuts,
    iou_numerator=1, iou_denominator=2, max_transition_gap_ns=0,
)
```

Los valores del ejemplo no constituyen una selección ni autorización para V4.
Cada entrada es una tupla no vacía de `ActionTrial` con exactamente un ensayo por
original, nunca originales y sus bloques simultáneamente. Se exige el mismo
inventario de sesiones, grupo, duración, referencias y representación exacta de
exposición revisada. Un original omitido sigue presente con cobertura y
predicciones vacías; no se elimina. El mapa común exige una tupla de cortes
físicos independientes para cada sesión, incluso vacía. Se aplica el segmentador
r1 de forma idéntica a ambos, rechazando cruces incompatibles y confirmaciones
sin fin exclusivo estricto. No se deducen cortes de los scores ni se convierte
una costura de archivo en corte físico.

La cobertura observada puede ser distinta. La comparación conserva toda la
exposición y todas las referencias, y nunca recorta al soporte común. Reutiliza
los informes completos de acciones/transiciones (TP, FP, FN, desconocidos,
duplicados, no soportados, retardos y clase) y de exposición negativa, totales y
por grupo. No se deducen abstenciones del número de FN o cuadros sin emisión:
conservar los registros de abstención, causas y procedencia por separado.
Para el denominador negativo, la revisión debe ser exhaustiva para todas las
clases; aplicar la censura r1 acordada antes de llamar. No certificarla aquí.

## Cobertura emparejada

Sea R la exposición revisada y A/B la cobertura observada de cada candidato.
El resultado separa cuatro duraciones exactas, en ns:

- `both_ns` = |R ∩ A ∩ B|;
- `baseline_only_ns` = |R ∩ A| menos `both_ns`;
- `candidate_only_ns` = |R ∩ B| menos `both_ns`;
- `neither_ns` = |R| menos las tres anteriores.

Las cuatro celdas suman |R| y conservan ambos marginales. Dos candidatos con
igual porcentaje de cobertura pueden haber observado regiones diferentes. Las
métricas de acciones se calculan sobre la referencia completa, no sobre esta
intersección. Se suman numeradores y duraciones exactos por grupo, nunca tasas
medias de clips. Un denominador vacío sigue indefinido. No se atribuye
independencia estadística a grupos declarados, ni se calculan intervalos de
confianza ni una elección automática del candidato.

La intersección triple avanza todos los intervalos que terminan en el menor
extremo, O(R+A+B) tiempo y O(1) memoria auxiliar para ese barrido; las restantes
operaciones conservan los costes del evaluador/segmentador. La comparación
acumula informes en orden de sesión y conserva solo la partición de un original
por vez, sin retener todos los bloques de ambos métodos. Los originales de
entrada, los acumuladores por grupo y los retardos de cada acierto siguen en
memoria; no es una cota constante para el informe entero. El contraste con la
versión materializada incluye informes completos, negativos, cortes, grupos
intercalados y orden exacto de retardos. No se afirma ahorro de inferencia,
memoria del motor, energía o FPS.

## Comprobaciones y límites

23 pruebas focales locales en Python 3.13.5/pytest 9.0.2 (0,18 s), incluida una
comparación exhaustiva de 4.096 triples de conjuntos discretos contra bitmask,
exposición completa, omisión, desconocido/no soportado, grupos, cortes,
transiciones, denominador cero, precisión de 1 ns sobre 2^53 y rechazos.
`compileall` correcto. Reconstruidos los módulos de evaluación y negativos con
Git blob SHA exactos 73d4b443 y 86bcd55b; extracto local de Interval/uint63 del
contrato temporal. Sin checkout integral por DNS, Ruff no instalado, suite
completa/CLI/auditoría locales no ejecutadas; CI integral requerida.

Sin datos, inferencia ni evaluación real: V4 sigue pendiente de recuperación y
compatibilidad. TEST no autorizado. No se acredita un nuevo criterio oficial.

## Aciertos emparejados por referencia

El diagnóstico optativo `compare_reference_outcomes` separa las acciones
de referencia en cuatro celdas: detectadas por ambos métodos, solo por
la línea base, solo por el candidato o por ninguno. Aplica la misma
admisibilidad (cobertura revisada y observada), IoU entera, matching uno
a uno y cortes explícitos del evaluador. No compara meros solapamientos.

```python
from sanvic.offline_action_comparison import compare_reference_outcomes

hits = compare_reference_outcomes(
    baseline_trials, candidate_trials, cuts_by_session=independent_cuts,
    iou_numerator=1, iou_denominator=2,
)
```

Las celdas suman todas las referencias independientes, incluso los
originales omitidos. Los marginales son los TP y FN de cada método
sobre esas mismas referencias. Se conservan totales, grupos (incluidos
los que no contienen referencias) y clases de referencia. Los FP,
desconocidos, retardos y exposición siguen en `compare_action_trials`;
no se sustituyen con este diagnóstico ni se modifican sus resultados.
El contraste es descriptivo: no implica independencia entre acciones,
significación estadística, calibración, elección de modelo ni permisos
de evaluación. Para TEST se mantiene la autorización específica previa.
