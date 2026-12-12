# Comparación independiente de propuestas por imagen y grupo

12 de diciembre de 2026 · #51 · complemento a [#264](OFFLINE_SPATIAL_BUDGET.md).

## Qué se puede comprobar ahora

Miguel [comunicó](https://github.com/SantiagoMB7766/Sanvic/issues/51#issuecomment-7649101299)
que conserva localmente las tres primeras propuestas de cinco perfiles
para 1031 registros de desarrollo, 41 revisados antes del corte, 28
rechazados y 962 provisionales. No se han leído esos registros. La cifra
de 26 frente a 24 en los 41 revisados da un saldo de dos. Por sí sola,
si fueran 41 objetivos distintos y comparables, permitiría desde dos
ganancias y ninguna pérdida hasta 17 ganancias y 15 pérdidas. Tampoco
demuestra que los registros sean grupos independientes. El aumento de
343 a 351 sobre 620 y la caída a 341 con la ampliación son resultados
exploratorios de Miguel, no una evaluación de esta implementación.

No abrir test ni reservas, no transferir por GitHub. Antes de comparar,
confirmar permisos y separar grupos de ajuste, entrenamiento y evaluación.
Congelar identificadores locales, artefactos, orden de perfiles, desempates,
cajas, costes y criterios de revisión. Adjudicar sin ver predicciones.
Confirmar si cada registro es una imagen o un objetivo. Si hay varios
objetivos en la misma imagen, agruparlos antes de emparejar. No reutilizar
la misma propuesta para acertar dos objetivos.

## Uso en memoria sobre desarrollo autorizado

`compare_development` recibe dos iterables ordenados por clave de imagen.
El inventario DevelopmentImage contiene grupo, estado y objetivos. Solo
usar reviewed con adjudicación suficiente para el contraste. Enviar como
provisional todo registro incierto incluso si ya tuvo una primera revisión.
Las filas provisional y rejected se cuentan aparte, sin puntuación.
Un fondo sin objetos solo es admisible si se revisó exhaustivamente.
RankedImage contiene las predicciones congeladas en el orden de profiles.
None o una fila ausente conservan las omisiones. Una tupla vacía significa
que el modelo sí se ejecutó. No incluir ninguna referencia como propuesta.

Caso de comprobación mínimo, sin medios ni modelo:

```python
from sanvic.object_evaluation import Box
from sanvic.offline_spatial_contrast import DevelopmentImage, RankedImage, compare_development

a = Box(0, 0, .5, 1)
b = Box(.5, 0, 1, 1)
images = [DevelopmentImage('sample', 'group', 'reviewed', (a, b))]
outputs = [RankedImage('sample', ((a,), (b,)))]
report = compare_development(images, outputs, profiles=('base', 'candidate'),
                             budget=3, min_iou=.5)
assert report.total['candidate'].gains == report.total['candidate'].losses == (1, 1)
```

Para visual14 conservar COCO primero y el orden exacto acordado de
multiclase inicial, genérica inicial, multiclase ampliada y genérica
ampliada. Confirmar el orden de origen antes de convertir. Aplicar el
protocolo ya fijado de tres propuestas e IoU ≥ 0,5, con diagnósticos a
una propuesta e IoU ≥ 0,75. Repetir por separado para Bottle, contexto y
objetos pequeños conforme al inventario. Si se restringen los objetivos,
exhaustive debe ser falso salvo adjudicación completa conforme a esa
definición. Mantener el coste de inferencia aparte. El código no certifica
el origen, el orden, la revisión, el modelo ni la independencia de grupos.

Por cada comparación, informar cobertura, aciertos, propuestas efectivas,
omisiones, intervalo de ganancias y pérdidas, y cambio de recall conjunto.
leave_one_group_out recalcula el cambio sin cada grupo en tiempo lineal
en los grupos. Sin soporte devuelve None. Un recuento de FP pareados
solo se interpreta junto a paired_exhaustive_images, limitado a imágenes
exhaustivas con salida de ambos modelos. Cero imágenes pareadas significa
que no hay estimación. Las propuestas restantes en imágenes parciales
quedan sin adjudicar. No mide clasificación, AP ni seguridad de despliegue.

## Límites exactos cuando hay varias asignaciones posibles

Sean a y b las cardinalidades máximas de los dos emparejamientos de una
imagen. Buscamos cuántos objetivos cubren ambos perfiles, sin elegir una
asignación arbitraria en un empate. Para un solapamiento c las ganancias
son b−c y las pérdidas a−c. Los extremos de ambos intervalos están
vinculados. Los intervalos son combinatorios, no de confianza estadística.

1. Unir las propuestas como vértices distintos y calcular la cardinalidad
   máxima u. La unión de objetivos cubiertos no puede superar u. A la
   inversa, una solución de tamaño u se separa en dos emparejamientos.
   Cada uno se puede ampliar hasta su máximo sin perder objetivos ya
   emparejados, mediante caminos aumentantes. Por tanto el mínimo común
   es a+b−u.
2. Para el máximo común, recorrer los objetivos. Para cada uno se puede
   omitir o gastar una propuesta libre de cada lado que lo alcance.
   Se guardan los subconjuntos de propuestas ya usadas en seis bits.
   Cada transición utiliza el estado previo al objetivo, así que nunca
   lo consume dos veces. El máximo de bits activos dividido por dos da
   el mayor subconjunto simultáneamente alcanzable. La misma ampliación
   por caminos aumentantes completa ambos emparejamientos.
3. Los extremos son alcanzables por imagen. Se suman porque no se
   comparten propuestas entre imágenes. Para una misma imagen, varias
   comparaciones contra COCO son marginales. Sus extremos no tienen por
   qué corresponder a una única asignación conjunta de los cinco perfiles.

Con k ≤ 3, T ≤ 256 objetivos y dos perfiles, la programación dinámica
usa como máximo 64 estados y nueve transiciones por estado y objetivo.
O(T·k²·2^(2k)) en el peor caso más el emparejamiento de #264 y la unión.
Se omite si una asignación cubre todo o nada. Se conservan contadores por
grupo y perfil, hasta 10000 grupos y ocho perfiles. No se guardan las
imágenes ni las asignaciones del lote completo.

## Comprobaciones generadas

Enumeración independiente de todos los pares de grafos 2×3 (4096) y 500
pares con tres propuestas y hasta siete objetivos. Comparación de cinco
perfiles sobre 100 imágenes generadas a dos presupuestos y dos IoU contra
#264. Casos de empate, omisión, fondo negativo, cambio al excluir grupos,
filas duplicadas y ausencia de soporte. Ejecutar:

```bash
python -m pytest -q tests/test_offline_spatial_budget.py tests/test_offline_spatial_contrast.py
```

Microprueba de CPU (µs por par de grafos, mediana y rango de nueve bloques
alternos) frente a enumerar las asignaciones mediante maximum_sets del test
y cruzar todos los conjuntos máximos. Ambos cálculos incluyen la obtención
de a y b. Linux x86_64, Python 3.12.16, Random(52) reiniciado por tamaño,
128 parejas, tres propuestas por lado. Para cada pareja y cada lado en
orden, recorrer propuestas y objetivos, añadir arista cuando randrange(2)
vale 1. Paridad de extremos comprobada antes de cronometrar. Solo se mide
el cálculo del solapamiento. No es una comparación de velocidad de redes.

| Objetivos | Enumeración | Cotas | Reducción |
|---:|---:|---:|---:|
| 1 | 3,09 (2,95–3,16) | 1,75 (1,71–1,93) | 43,2 % |
| 3 | 9,99 (9,48–11,36) | 4,33 (3,88–5,08) | 56,7 % |
| 7 | 86,15 (84,04–89,82) | 12,87 (12,51–13,57) | 85,1 % |
| 10 | 472,98 (461,82–541,18) | 15,48 (14,77–16,38) | 96,7 % |
