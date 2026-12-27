# Preparar propuestas para el clasificador de Bottle

Una fotografía puede tener dos botellas adjudicadas y diez propuestas que
solo cubren la primera. El clasificador recibiría diez ejemplos de una botella
y ninguno de la otra. `tools.bottle_batch.prepare_batch` comprueba la agenda
completa y permite encontrar esas omisiones antes de extraer características.

## Alcance

Solo se admiten vistas nativas TRAIN con [referencia focal completa](BOTTLE_REFERENCE.md)
y propuestas enteras congeladas por imagen. El lote conserva todas las fotos,
también las que tienen cero propuestas. Un hueco bloquea todo el lote. Para
examinar primero un conjunto incompleto usar [cobertura](BOTTLE_COVERAGE.md).
Esta vía no procesa zonas ignoradas, positivos parciales, recortes ni cambios
de escala. El supervisor directo conserva su tratamiento de
[referencias parciales](LEARNING_DATA.md#propuestas-para-el-clasificador-experimental-bottle-39).

Antes de invocar la función, confirmar en custodia los siguientes puntos:

1. Identidad, autorización y linaje de cada foto y sus variantes. Verificar los
   píxeles y la geometría contra la copia revisada, el dictamen de todas las
   botellas visibles y cada ausencia explícita. Congelar la referencia completa
   y su `ReferenceScope` con sus cuatro flujos. El acceso a los materiales debe
   estar autorizado antes de entregarlos al proceso.
2. Fijar por separado el procedimiento de propuestas, su versión, configuración,
   orden, recibos y permisos. Para cada foto guardar un `ProposalView(copy, boxes)`.
   `copy` es la `CopyEvidence` de la preparación exacta, incluido su campo de
   permiso de preparación. Las autorizaciones del generador, del cotejo del
   lote y del entrenamiento se controlan por separado. Las cajas `xyxy` son
   tuplas enteras con extremo derecho e inferior excluidos. No redondear una
   salida subpíxel para hacerla pasar. Conservar propuestas repetidas y `()`
   si no hay ninguna. No escoger propuestas a la vista de las referencias.
3. En el host de confianza registrar el compromiso del `BatchPlan` y el de
   referencia. `current` comprueba ambas autorizaciones contra ese registro,
   incluida la ventana de uso más corta y las retiradas por familia. No basta
   con calcular el compromiso de los datos recibidos. `clock` devuelve segundos
   UTC enteros. Las verificaciones continúan hasta devolver el lote; no
   interrumpen una operación que ya ha empezado.

```python
from tools.bottle_batch import BatchPlan, prepare_batch

plan = BatchPlan(
    reference_scope=prior_scope_commitment,
    reference_sha256=frozen_reference_sha256,
    recipe_sha256=proposal_record_sha256,
    views=ordered_proposal_views,
)
batch = prepare_batch(
    manifest, media_index, provenance, schedule, plan=plan, recipient=operator,
    resolve=custodian.reference_scope, current=custodian.current,
    clock=custodian.utc_seconds,
)
missing = sum(n == 0 for row in batch.support for n in row.positives)
positive_groups = {
    f.family for f, row in zip(batch.frames, batch.support, strict=True)
    if any(row.positives)
}
```

`custodian` representa las funciones externas del host. El resultado contiene
datos privados; no publicar identificadores, huellas, posiciones ni cajas.
La función regenera la referencia usando los cuatro flujos y exige el mismo
SHA-256 de los bytes. Las vistas se numeran desde cero en orden de manifiesto.
Las familias reciben enteros locales consecutivos según su primera aparición
en la agenda comprobada. El manifiesto debe mantener un grupo por familia
material. El programa solo puede contrastar relaciones documentadas.

## Cómo interpretar `batch.support`

|Campo por vista|Interpretación|
|---|---|
|`positives`|Número de propuestas positivas para cada referencia, en su orden original. `(0, 0)` significa dos botellas sin soporte; `()` corresponde a una ausencia explícita.|
|`negatives`|Propuestas disjuntas de todas las botellas. Una vista positiva también puede aportarlas. No acreditan una vista vacía.|
|`ambiguous`|Propuestas que tocan más de una botella o se solapan con una sin alcanzar IoU 0,50. Peso cero.|
|`ties`|Índices desde cero de las propuestas positivas con IoU exactamente 0,50 en píxeles. Ya están incluidas en `positives`.|

Se reutiliza `supervise_pixels` sobre todo el lote. Si una sola asignación
difiere al normalizar las coordenadas, la operación falla sin devolver ejemplos.
Incluso con bordes representables de forma exacta, el cálculo de IoU vuelve
a escalar cada eje. En una imagen de 24 × 16, `(0, 0, 9, 4)` y `(0, 0, 15, 3)`
comparten 27 píxeles de una unión de 54. El cociente normalizado queda justo
por debajo de 0,50. Conservar el conflicto sin aplicar tolerancia.
Los conteos describen soporte para el aprendizaje. Un emparejamiento uno a
uno de evaluación tiene otra finalidad. Comprobar aparte si hay grupos
suficientes de cada signo y si cada condición cuenta con soporte material.

Conservar `batch.frames` y `batch.sizes` juntos, con su compromiso
`batch.plan_sha256`. Solo con autorización específica, alcance activo y
receta de ajuste congelada, se pueden pasar a `tools.bottle_fit.fit_pixels`.
La preparación no lee archivos, calcula características o ajusta pesos.
Puede devolver un lote sin positivos, sin negativos o vacío de propuestas:
el ajuste exige ambos signos y comprueba su presupuesto de matriz.

Máximos: 1.000 vistas, 500 referencias por vista, 20.000 referencias en
total, 8.400 propuestas por vista, 65.536 propuestas **antes** de excluir
ambiguas, y 16.800.000 comparaciones de propuestas con referencias. Se aplican
también los límites de los flujos de referencia.

```sh
python -m pytest -q tests/test_bottle_batch.py tests/test_bottle_pixels.py tests/test_bottle_fit.py
```
