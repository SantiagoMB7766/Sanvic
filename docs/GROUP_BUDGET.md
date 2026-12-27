# Planificar la adquisición sin contar dos veces una familia

Antes de recoger más ejemplos, comprobar si las mismas familias tendrían
que cubrir varias necesidades a la vez. Este diagnóstico offline de C03/C04
calcula cuántas plazas quedarían sin cubrir **si cada familia pudiera aportar
un único ejemplo**. Sirve para estudiar escenarios de adquisición, incluido
el efecto de perder familias antes de congelar el plan.

## Ejemplo reproducible

Supongamos que se busca un ejemplo para cada condición: botella pequeña,
botella con oclusión y distractor sin botella. Una familia puede aportar
una imagen para cualquiera de las dos primeras; otras dos solo tienen
distractores. Hay tres familias y todas las columnas tienen soporte.
Sin embargo, falta una familia para poder cubrir ambas condiciones positivas.

```python
from tools.group_budget import group_budget

quotas = (1, 1, 1)
families = (0b011, 0b100, 0b100)
report = group_budget(quotas, families)
assert report.shortfall == 1
assert report.bottleneck.conditions == (0, 1)
assert (report.bottleneck.required, report.bottleneck.available) == (2, 1)

# Dos familias positivas más permiten tolerar una retirada cualquiera.
expanded = families + (0b001, 0b010)
assert group_budget(quotas, expanded, withdrawals=1).shortfall == 0
```

`quotas` contiene entre 1 y 16 enteros de 1 a 10.000. Omitir las condiciones
sin demanda y renumerar las restantes. En `families`, cada entero representa
una familia distinta; el bit menos significativo corresponde a la posición
0. Registrar una sola máscara por familia, reuniendo las opciones acreditadas
de sus variantes. Familias distintas pueden tener máscaras iguales. El cero
representa una familia sin opciones utilizables. Se admiten hasta 10.000
familias y de cero a ese número de retiradas, sin superar las declaradas.

El custodio debe resolver parentesco, exposición, versiones, permisos y
exhaustividad antes de aportar datos reales. Ante una duda de independencia,
retener la familia afectada hasta resolverla. Una referencia ausente o
parcial no acredita un negativo. Usar condiciones y cuotas fijadas antes de
ver resultados. El ejemplo es ficticio; las cuotas carecen de valor normativo.

## Cómo interpretar el resultado

- `required` suma todas las plazas. `shortfall` es el déficit mínimo después
  de reorganizar las opciones restantes en el peor caso de retirada. Un déficit
  de dos requiere al menos dos familias adicionales de tipos adecuados. Dos
  familias cualesquiera podrían ser insuficientes.
- `bottleneck` identifica un conjunto de condiciones que explica el déficit,
  o el de menor holgura cuando todo cabe. Indica cuántas plazas piden juntas
  y cuántas familias podrían atender alguna de ellas tras la peor retirada.
  Los empates favorecen menos condiciones y luego la máscara de menor valor.
  Puede haber otros conjuntos igual de limitantes.
- Se permite reasignar **antes** de comprometer los grupos. No simula la
  retirada de un manifiesto ya congelado ni autoriza mover datos entre
  particiones. La función no asigna familias ni lee datos, medios o resultados.
  La [cobertura por grupo](CORPUS_GROUP_SUPPORT.md) describe el corpus anotado;
  la planificación tampoco acredita su representatividad ni abre TEST.

## Cálculo y contraste

En un grafo bipartito, cada plaza es un vértice con las mismas familias
vecinas que las demás plazas de su condición. Por el teorema de Hall,
el máximo déficit sobre subconjuntos de plazas, incluido el vacío, es el
número de plazas que quedan libres: añadir ese número de vecinos universales
permite cubrir todo y cualquier asignación necesita al menos tantos.
Incluir las demás plazas de una condición ya representada solo aumenta la
demanda y mantiene los vecinos. Basta examinar subconjuntos de condiciones.

Para una unión con `u` familias vecinas, tras retirar hasta `k` quedan como
mínimo `max(0, u-k)`. Ese mínimo puede alcanzarse retirando primero vecinas.
Maximizar el déficit sobre subconjuntos y sobre retiradas en cualquier orden
da el mismo resultado. Las sumas por subconjunto cuentan las opciones que
quedan enteramente fuera de cada unión y evitan recorrer todas las familias
por cada combinación. Para `s` condiciones y `g` familias el coste es
`O(g + s·2^s)` en tiempo y `O(2^s)` en memoria auxiliar.

`python -m pytest -q tests/test_group_budget.py` contrasta el cálculo con
enumeración directa de asignaciones y de los posibles grupos retirados.
