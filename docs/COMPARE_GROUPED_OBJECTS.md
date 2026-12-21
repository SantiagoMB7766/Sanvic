# Comparación reproducible de objetos agrupada

Conecta las herramientas offline de #177, #178 y #182. Recibe el manifiesto
completo, las referencias de una única partición completa y los dos JSONL
de predicción canónicos. No admite informes de métricas suministrados por
terceros: los regenera con el evaluador existente, coteja soporte, huellas
y cobertura, y solo entonces calcula diferencias descriptivas pareadas.

```bash
python -m sanvic.compare_grouped_objects --manifest private/manifest.jsonl \
  --annotations private/references.jsonl --baseline private/yolox.jsonl \
  --candidate private/nanodet.jsonl --partition validation --seed 31 \
  --resamples 1000 --report private/group-comparison.json
```

Fijar parámetros con validation antes de acceder al test. Se mantiene la
taxonomía de 80 clases y el límite de 500 cajas por frame del evaluador
por defecto. Se conservan las métricas por clase, la sensibilidad al
excluir grupos, los intervalos descriptivos y los denominadores indefinidos.
Los recuentos de admisiones separan coincidencias, omisiones y filas
explícitamente vacías. Igual número de predicciones no significa las
mismas claves: con admisiones distintas se compara el pipeline exportado
en todas las referencias, no el detector aislado en entradas idénticas.

Se realizan cinco pasadas de referencias, dos de manifiesto y dos por
export de predicciones. SHA-256 verifica consistencia de las entradas
entre pasadas; se requieren archivos locales estables. Los informes
de sesión son temporales privados, con los límites de los lectores y
10.000 sesiones por manifiesto. Se cierran al terminar; no se garantiza
borrado físico ni RSS total. El remuestreo conserva el presupuesto
existente de hasta un millón de extracciones. No es una optimización
medida: hay un coste adicional de E/S y validación respecto al evaluador
solo. No requiere dependencias adicionales ni ejecuta inferencia.

Conservar fuera de Git las entradas y la salida, que contienen IDs,
huellas y métricas privadas. La publicación del informe es exclusiva
y posterior a las comprobaciones. No se verifican derechos, píxeles,
procedencia de la inferencia, anotación humana ni independencia real
de grupos. Ver GROUP_COMPARISON_MATH.md para el estimando y sus límites;
un intervalo descriptivo no acredita cobertura poblacional. C03–C05,
M01–M03 y O02 siguen pendientes.

Pruebas: python -m pytest -q tests/test_compare_grouped_objects.py
(cinco casos sintéticos, incluyendo diferencia de claves con igual
cardinalidad, modificación entre pasadas, partición incompleta y
publicación exclusiva). Al preparar el candidato se comprobó sintaxis
Python 3.13.5 y el paso de texto UTF-8 a lectura binaria de temporales;
suite focal y completa pendientes de CI por DNS local.

## Referencias parciales por clase

Open Images y otras fuentes pueden verificar una clase sin anotar todas
las demás. No puntuar como falsos positivos los objetos de clases sin
referencia. La herramienta opt-in de proyección reutiliza el comparador
anterior y requiere que **todas** las filas de referencia de la partición
tengan cobertura explícita para la clase indicada, y contengan solamente
esa clase. Una fila vacía significa ausencia verificada de esa clase,
no ausencia de todos los objetos. No convertir una etiqueta desconocida
en negativo ni inferir exhaustividad a partir de este comando.

```bash
python -m sanvic.compare_class_projection --class-id 39 \
  --manifest private/manifest.jsonl --annotations private/bottle-only.jsonl \
  --baseline private/yolox.jsonl --candidate private/nanodet.jsonl \
  --partition train --seed 31 --resamples 1000 \
  --report private/bottle-comparison.json
```

La clase 39 es Bottle en el vocabulario COCO actual. Se validan todas las
cajas y scores de los exports originales, incluso las clases descartadas.
Se preservan claves y pisos de score; un frame con otras clases puede
quedar vacío tras proyectar, pero nunca se convierte en una omisión ni se
crea una fila para una inferencia ausente. El informe conserva huellas de
los exports originales, contadores de objetos descartados y vacíos antes
y después de proyectar. Las métricas micro dentro de `projected_comparison`
corresponden exclusivamente a la clase indicada. No son mAP oficial de
Open Images ni métricas COCO globales. La comparación agrupada conserva
sus límites y exige una partición completa; la cobertura de la clase es
una declaración externa que el software no certifica.

Límite adicional de 100.000 frames por stream y 128 MiB por temporal de
proyección; no se retienen imágenes ni el conjunto de cajas en RAM. La
salida es privada y exclusiva. No habilita test reservado ni sustituye
la revisión de derechos, anotaciones y grupos. Pruebas focales en
`tests/test_compare_class_projection.py`.


## Falsas detecciones sobre negativos DEV, con cobertura explícita

La función opt-in `sanvic.negative_group_support.compare_negative_groups`
complementa la evaluación de objetos, sin cambiar su informe ni repetir
matching. Requiere manifiesto completo de **una sola partición train o
validation**, referencias exhaustivas para la clase objetivo y exports
originales completos con filas ordenadas. No admite TEST, mezcla de
particiones, medios duplicados, huecos de referencia ni predicciones
fuera de agenda. Máximo 100.000 frames y 10.000 sesiones. El operador
debe comprobar autoridad y alineación de los cuatro flujos antes de abrirlos.

```python
from sanvic.negative_group_support import compare_negative_groups

# Flujos binarios autorizados, desde byte cero, mantenidos en custodia.
result = compare_negative_groups(
    manifest, annotations, baseline, candidate,
    partition="validation", class_id=39, score_threshold=0.4,
)
```

Por grupo declarado y en total, cada referencia sin la clase objetivo
se clasifica por modelo como omitida, observada sin detección objetivo
o con al menos una detección objetivo por encima o igual al umbral.
Se conservan los nueve estados pareados, las cajas falsas (pueden ser
varias por frame), los negativos con otras cajas anotadas y las filas
sin cajas. Las últimas no certifican ausencia global. Las referencias
positivas también validan la agenda, pero no puntúan aquí.

Si hay N negativos revisados, O omitidos y A con alguna falsa detección:
cobertura = (N−O)/N, tasa observada = A/(N−O), cotas descriptivas
[A/N, (A+O)/N] si todas las omisiones pudieran resultar limpias o con
alarma. No son intervalos estadísticos ni tasas de eventos por hora.
El delta pareado usa solo negativos presentes en ambos exports:
(alarma solo candidato − alarma solo base) / observaciones comunes.
Con denominador cero se conserva null. No seleccionar un modelo por
una tasa condicionada a cobertura diferente; conservar las cotas,
el soporte común y el informe general de TP/FP/FN.

El recorrido consume cada flujo una vez, conserva una fila por export
y nueve contadores por grupo más contadores auxiliares. Sin pesos,
temporales ni red. Se devuelven huellas de los cuatro flujos completos;
no se certifican permisos, independencia, revisión humana ni que el
export proceda de una inferencia nativa. El informe y sus IDs son privados.
No confundir detecciones de objetos con alertas físicas.

Pruebas: `python -m pytest -q tests/test_negative_group_support.py`.
