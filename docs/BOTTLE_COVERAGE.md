# Cobertura de Bottle en la preparación TRAIN

¿Cuántas familias faltan si cada una solo puede cubrir una plaza? Por
ejemplo, buscamos una foto con botella pequeña, otra con botella en luz
baja y una tercera de un grupo sin botellas. Una única familia aporta los
dos tipos de positivo. Hay otras dos familias sin botellas. Cada columna
tiene soporte y contamos tres familias para tres plazas, pero **falta una
familia positiva**. Para identificar esta situación antes de recoger más
material se pueden combinar la [preparación de referencias por foto](BOTTLE_REFERENCE.md)
y el [presupuesto de familias](GROUP_BUDGET.md).

## Alcance de `tools.bottle_coverage`

Diagnóstico optativo sobre una agenda TRAIN de imágenes. La unidad de
conteo es la familia declarada en el manifiesto tras las comprobaciones de
linaje. Una familia puede tener muchas fotos y varias opciones. Cada opción
debe estar acreditada por una sola foto. Unir atributos observados en fotos
distintas crearía ejemplos inexistentes. La función devuelve agregados y el
déficit de plazas, sin elegir ejemplos, asignar particiones o fijar cuotas
oficiales. No abre fotografías, vídeos, pesos ni predicciones.

El custodio define de antemano de 1 a 16 necesidades distintas (`Need`).
Cada una tiene cuota entre 1 y 10.000, todas las etiquetas de foto requeridas
y uno de estos signos:

|`sign`|Cuándo aporta una opción|
|---|---|
|`positive`|La foto está adjudicada y contiene al menos una botella visible que cumpla el límite de altura, si se indicó.|
|`negative`|La foto tiene una ausencia explícita de Bottle. Se admite que otra foto de su grupo tenga botellas.|
|`negative_only`|La foto declara ausencia y todas las posiciones de su grupo en la agenda tienen ausencia explícita.|

Un hueco en **cualquier posición del grupo** excluye sus fotos de todas las
opciones, aunque el hueco quede fuera de la condición consultada. Un retiro
vigente en una familia seleccionada detiene el análisis entero. La ausencia
de Bottle solo se refiere a esta clase y a los fotogramas revisados. Para
distinguir, por ejemplo, un vaso de una escena vacía, se necesitaría una
etiqueta explícita, revisada y vinculada al recibo de la imagen.

Las etiquetas se comparan literalmente, con mayúsculas y acentos. Deben
estar ordenadas, sin repetición, y proceder de la agenda acreditada. La
tupla vacía permite cualquier foto. Se puede consultar una combinación
ausente y obtener cero coincidencias. Una etiqueta de imagen como
`oclusion:Sí` no identifica por sí sola cuál de varios objetos está ocluido.
No convertir una etiqueta desconocida en evidencia de ausencia.

`max_height=(a, b)` significa que la altura de al menos una caja es como
máximo `a/b` de la altura **de la imagen nativa**. Usar fracción positiva
reducida, a lo sumo uno y denominador ≤ 1.000.000. La comparación usa
píxeles enteros y admite igualdad. Este diagnóstico no califica si una
botella es alcanzable por un detector.

## Invocación en custodia

Primero confirmar operador y permisos para las operaciones, el intervalo
vigente y los cuatro flujos ya autorizados, según la preparación de
referencias. La consulta tiene compromiso propio. Antes de ejecutar,
registrar en custodia el compromiso de referencia y el del plan de cobertura,
con operador, versión y propósito. `current` debe verificar cada compromiso
en su registro independiente, incluidos los plazos y retiradas. Calcular un
hash del material candidato no concede permiso. Se consulta al host durante
la preparación, en cada foto y después de calcular el déficit. Los cálculos
en curso pueden terminar antes de la siguiente comprobación.

```python
from tools.bottle_coverage import CoveragePlan, Need, audit_coverage

plan = CoveragePlan(
    reference_scope=prior_reference_commitment,
    needs=(
        Need("positive", 1, max_height=(1, 60)),
        Need("positive", 1, labels=("luz:Baja",)),
        Need("negative_only", 1),
    ),
)
report = audit_coverage(
    manifest, media_index, provenance, schedule, plan=plan, recipient=operator,
    resolve=custodian.reference_scope, current=custodian.current,
    clock=custodian.utc_seconds,
)
```

El ejemplo requiere el host de confianza y cuatro `bytes` privados.
Conservar los informes en custodia. `plan_sha256` y `reference_sha256`
identifican respectivamente la consulta y la referencia generada en memoria.
`stills`, `gaps`, `groups`, `incomplete_groups` son los totales del inventario.
`mixed_groups` cuenta los grupos completos con ambos signos y
`competing_groups`, los que podrían cubrir más de una necesidad.

En cada posición de `support`, `matching_labels` cuenta las fotos con las
etiquetas requeridas, antes de exigir el signo o la escala; `gaps_with_labels`
es el subconjunto sin dictamen completo. `usable_stills` y `usable_groups`
aplican todas las restricciones de la consulta. Estos recuentos se solapan.
`budget.shortfall` resuelve la competencia entre columnas y
`budget.bottleneck.conditions` indica posiciones del plan desde cero. Para
la situación inicial usar `withdrawals=0`. Un plan distinto con `withdrawals=k`
estudia el peor déficit si se pierden hasta `k` de los grupos declarados y
se permite reasignar las plazas. El soporte por columna sigue describiendo
el inventario anterior a esas retiradas hipotéticas.

La independencia material, el acierto de las etiquetas y la representatividad
requieren comprobación externa. Un déficit cero puede coexistir con huecos.
Para el plan de inferencia se exige [la cobertura completa de la entrega](BOTTLE_HANDOFF.md).

```sh
python -m pytest -q tests/test_bottle_coverage.py
```

El ensayo usa datos fabricados y compara las 81 combinaciones de cuatro
decisiones en dos grupos con la asignación directa de plazas, antes y
después de perder una familia. También cubre cambios de agenda, límites
exactos de escala, retiradas y consultas sin soporte.
