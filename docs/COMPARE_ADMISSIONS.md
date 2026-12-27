# Cotejo de admisiones exportadas

Herramienta offline para preparar #51, sin modificar los criterios de aceptación
ni el contrato JSONL v1. Antes de interpretar diferencias de precisión, comparar
las claves exactas (sesión, índice de frame) de las dos predicciones sobre la
misma referencia. Dos informes con los mismos recuentos marginales pueden haber
procesado conjuntos distintos. Una fila de predicción vacía se conserva como
presente; una fila ausente se conserva como omisión.

```bash
python -m sanvic.compare_admissions \
  --annotations private/references.jsonl \
  --baseline private/yolox-predictions.jsonl \
  --candidate private/nanodet-predictions.jsonl \
  --report private/admissions.json
```

Usar ficheros locales ya exportados, ordenados y completos. La salida requiere
un nombre nuevo. Se rechazan predicciones sin referencia, claves duplicadas,
entradas inválidas y cierres incompletos; se consumen y validan los tres finales
y se conservan SHA-256 de las entradas. El diagnóstico no interpreta scores
como probabilidades, no calcula calidad, no abre medios ni ejecuta modelos.

## Matemáticas

Sea R el conjunto de claves anotadas, A y B los conjuntos de claves de
predicción exportadas, subconjuntos de R. La partición disjunta de R es
A∩B, A∖B, B∖A, R∖(A∪B). Las cardinalidades marginales pueden coincidir
sin que coincidan los conjuntos: A=B si y solo si ambas diferencias son
vacías. La igualdad de dos conjuntos vacíos es cierta, pero no aporta
evidencia; con R vacío, cobertura total se informa null. La existencia de
una fila no verifica que hubiera una inferencia nativa ni que se decodificara
el mismo contenido. El informe no sustituye un cotejo de bytes, admisiones
del scheduler ni un estudio de calidad. Un resultado desigual es un
diagnóstico, no un fallo de formato.

El merge de tres flujos ordenados consume cada registro exactamente una vez:
O(R+A+B) registros y O(1) filas simultáneas, además de los objetos por fila y
sus límites existentes. Frente a materializar los conjuntos, no se retiene
historial de claves. No es una medición de memoria nativa o de RSS.

Referencia metodológica: [MLPerf Inference Edge](https://mlcommons.org/benchmarks/inference-edge/)
separa calidad y rendimiento y controla la comparabilidad de los ensayos.
Adaptación propia al contrato Sanvic, sin incorporar código ni dependencia de
MLPerf. No se afirma conformidad MLPerf. Mantener la validación del corpus,
las huellas de medios, la política de admisión, los parámetros, la comparación
de informes y el análisis agrupado como comprobaciones complementarias.


## Calidad sobre la agenda y sobre claves comunes (DEV)

`sanvic.compare_paired_objects` añade un diagnóstico optativo sin cambiar
los informes anteriores. Requiere manifiesto completo de una única
partición train o validation y referencias exhaustivas revisadas para
todo el vocabulario evaluado, con una fila por frame de la agenda. Se
exige permiso externo antes de abrir cualquier flujo. No admite TEST.

```bash
python -m sanvic.compare_paired_objects \
  --manifest private/manifest.jsonl --annotations private/references.jsonl \
  --baseline private/yolox.jsonl --candidate private/nanodet.jsonl \
  --partition validation --seed 31 --resamples 1000 \
  --report private/paired-quality.json
```

- `full_agenda`: conserva todas las referencias; una predicción omitida
  aporta cero cajas y sus objetos anotados siguen contando como FN.
- `common_export_keys`: puntúa solamente las claves presentes en los
  dos exports, incluidas las filas explícitamente vacías. No significa
  que sean píxeles idénticos o que las inferencias estén autenticadas.
- `admissions` y `groups`: los cuatro estados disjuntos, vacíos explícitos
  y soporte de instancias de referencia completo y común por grupo.
  Un grupo sin claves comunes no entra en el remuestreo común, pero
  sigue apareciendo en el informe y en el análisis de agenda completa.

Ambos ámbitos conservan TP/FP/FN, precisión, recall y F1 micro y por
clase, además de deltas micro, exclusión de un grupo y bootstrap pareado
descriptivo cuando hay soporte. Se usa el evaluador existente, el mismo
IoU y umbral para ambos modelos y los presupuestos del núcleo agrupado.
Si no existe intersección, sus métricas sin denominador y sus estadísticas
agrupadas son null. Las métricas sobre claves comunes no sustituyen la
evaluación de agenda ni acreditan independencia, selección representativa,
derechos, exhaustividad de referencia, eficacia real o equivalencia
del detector aislado.

El recorrido consume una vez cada flujo. Por grupo acumula pares de
evaluadores para claves comunes y restantes; suma conteos disjuntos
sin repetir matching. Máximo 100.000 frames, 10.000 sesiones y un
millón de extracciones por ámbito (hasta dos millones conjuntamente).
Memoria de conteos O(G × C), además de las filas y los objetos por frame,
los contadores de cobertura y la salida agrupada. No se retienen imágenes
ni se generan informes intermedios. No es una medición de mejora de
rendimiento: el análisis agrupado adicional tiene un coste. Se conservan
las cuatro huellas, la versión Python y los pisos de exportación; se
rechazan agendas mixtas, huellas de vídeo duplicadas, referencias
incompletas, claves sobrantes y finales incorrectos. Publicación exclusiva
y privada, sin sobrescribir; los IDs de grupo no se publican en Git.

Pruebas: `python -m pytest -q tests/test_compare_paired_objects.py`.


### Diagnóstico focal en una sola pasada

Añadir `--class-id 39` (o `class_id=39` en la función) únicamente si la
referencia es exhaustiva para Bottle y contiene **solo** esa clase.
El lector valida las cajas y scores de todas las clases de los exports
originales, conserva sus claves y huellas, y proyecta las detecciones
en memoria por fila. No crea dos JSONL temporales ni repite el matching.
El modo general sin clase mantiene su informe anterior.

El ámbito `dev_paired_single_class_export_quality` distingue los vacíos
originales en `admissions` de los vacíos de clase y objetos ignorados en
`source_projection`. `full_agenda` y `common_export_keys` puntúan solo
la clase objetivo. `target_negative_support` reutiliza las nueve celdas
pareadas del [diagnóstico de negativos](COMPARE_GROUPED_OBJECTS.md#falsas-detecciones-sobre-negativos-dev-con-cobertura-explícita),
sus cotas de omisión y deltas por grupo. La referencia vacía es negativa
solo de la clase declarada; no certifica ausencia global. Los grupos sin
negativos siguen visibles, con tasas sin denominador null.

Se preservan los umbrales en cada resumen, las huellas originales y los
límites existentes. El presupuesto adicional es de contadores por grupo;
no hay nuevas lecturas, modelos, proyecciones en disco ni autorización de
datos. No se afirma mejora de latencia medida ni eficacia. Contrastar con
el comparador general sobre proyección independiente y con
`compare_negative_groups` sobre exports originales. No admite TEST.


### Reutilización exacta del remuestreo

Cuando las asignaciones completas de pares TP/FP/FN por grupo coinciden
entre agenda y claves comunes, con la misma semilla y número de réplicas,
se calcula una sola vez el informe estadístico y se copia en profundidad.
No basta la igualdad de las sumas micro ni del número de grupos. Los
resúmenes por frame siguen siendo independientes, incluso si se omiten
negativos que no alteran los conteos de objetos. Si cambia un grupo, su
identidad o sus conteos, se conserva el cálculo independiente; si no hay
intersección, las estadísticas comunes siguen siendo null.

Contraste aislado, datos generados, Python 3.13.5, 1000 réplicas por
ámbito, siete pares alternados y mediana de tiempo CPU. Se usó el blob
`78090ce72a3cc94309025aaa36f7b0da9a3139ec` exacto de
`group_comparison_math.py` y la clase Counts extraída, sin checkout
integral. El candidato compara asignaciones completas y copia el
informe; igualdad exacta frente a dos llamadas independientes.

| Grupos | Dos cálculos (ms) | Reutilización (ms) | Reducción CPU |
| ---: | ---: | ---: | ---: |
| 10 | 9,624 | 4,891 | 49,19 % |
| 100 | 57,995 | 29,526 | 49,09 % |
| 1000 | 631,497 | 317,018 | 49,80 % |

Son medidas de la etapa estadística, no del comparador integral ni del
motor, GPU, consumo energético o RSS. La copia mantiene las dos salidas
sin alias; no se afirma reducción del tamaño del informe. Se conservan
los presupuestos previos y no se cambia el algoritmo de remuestreo.


### Soporte positivo por brazo (optativo)

Añadir `--positive-support` al comando DEV anterior para obtener
`positive_reference_support` en la misma pasada. La salida por defecto
no cambia. Por grupo y en el total, separa las instancias de referencia
según las cuatro admisiones disjuntas; por brazo informa:

- Cobertura de instancias de referencia y recall condicionado a filas
  observadas; ambos conservan null sin denominador.
- FN por ausencia de fila (todas sus instancias anotadas) y FN en filas
  presentes, incluso cuando la fila está vacía o los scores no alcanzan
  el umbral. La suma coincide con los FN de la agenda completa.
- Grupos con instancias positivas y grupos con soporte positivo común.

Un FN observado no demuestra por sí solo un fallo de la red: puede
proceder de preprocesado, filtrado o de la referencia. La cobertura de
instancias no es cobertura temporal ni prueba de ejecución nativa.
El recall condicionado puede ser mayor por selección de cuadros
fáciles; no sustituye al recall de agenda completa. No se repite
matching ni decodificación, no se incorporan pesos, no se concede
permiso para datos y no se cambia ningún criterio de aceptación.

Ejemplo generado: tres instancias positivas, una procesada por ambos
brazos y dos solo por el candidato. El baseline acierta una, omite dos
y no falla en la fila observada: recall condicionado 1/1, recall de
agenda 1/3. El candidato acierta una de tres observadas: mismo recall
de agenda, pero cero omisiones de admisión y dos FN observados. No
atribuir esta diferencia a un modelo real sin la evaluación autorizada.


## Soporte por instancia y ambigüedad de emparejamiento (27/12)

La opción `--instance-support` de `sanvic.compare_paired_objects` y
`tools.bottle_evaluation` distingue aciertos agregados iguales que cubren
referencias diferentes. En cada cuadro y clase se conserva el matching máximo
del evaluador habitual: una referencia es forzosa si está emparejada en todos
los matchings máximos, ambigua si lo está solo en algunos, imposible si no
puede estarlo, u omitida si falta la fila. Un recorrido alternante desde las
referencias libres identifica el conjunto ambiguo sin recalcular el matching
ni ejecutar otra inferencia. Las cajas idénticas con matching perfecto
conservan su atajo exacto.

La matriz 4 × 4 se agrega por grupo y en total. Solo en filas observadas por
ambos brazos se cuentan ganancias y pérdidas ciertas y posibles. Un cambio
de forzosa a imposible es una pérdida cierta; una referencia ambigua puede
permitir cambios diferentes según el matching. La suma de cambios posibles
por instancia es una cota superior, no una afirmación de que todos sean
simultáneamente alcanzables. Las omisiones quedan fuera de ese contraste.
No se conservan identificadores de instancia ni se infiere continuidad física
entre cuadros. No equivale a COCO AP o a una nueva métrica de aceptación.

Sin opción, el informe y el matching oficial mantienen su contrato. Usarla
solo sobre el expediente DEV autorizado y con parámetros predeclarados.
Prueba independiente por enumeración de todos los grafos 3 × 3, 4 × 3 y
3 × 4, más casos vacíos; regresiones de multiclase, omisión, sustitución y
entrega verificada. La herramienta no otorga permisos ni abre TEST.

## Riesgo de métricas indefinidas en el remuestreo por grupos

Añadir `--denominator-support` a `sanvic.compare_paired_objects` o
`tools.bottle_evaluation` estima qué fracción de todas las réplicas posibles
dejaría sin definir el delta de precisión, recall o F1. Los cálculos usan
los conteos ya conciliados para la agenda completa y para las claves comunes
por separado. No se repiten inferencias ni emparejamientos.

Con G grupos, una réplica extrae G grupos uniformemente con reemplazo.
Sean A y B los números de grupos con denominador cero en cada modelo y C
el número de grupos donde ambos denominadores son cero. El denominador
agregado de un modelo solo es cero si todas las extracciones caen en sus
grupos sin soporte. Por inclusión y exclusión, la probabilidad por réplica es

    (A/G)^G + (B/G)^G - (C/G)^G

El informe conserva G, A, B y C. Usar `undefined_possible` para saber si el
riesgo existe, incluso si `undefined_probability_approx` redondea a cero.
Con menos de dos grupos, no hay bootstrap y `metrics` queda vacío. Este
diagnóstico no cambia los intervalos observados ni acredita independencia.

En el [ensayo exploratorio de diez imágenes](CORPUS_BOTTLE_REVIEW.md),
hay un único grupo positivo de cinco y cero falsos positivos. Para las
tres métricas, A = B = C = 4. De las 3125 réplicas ordenadas, 1024 dejan el
delta indefinido (32,768 %). La semilla 31 produjo 334 de 1000. Añadir más
imágenes del mismo grupo positivo no resuelve esa concentración. Esta
relectura usa solo los conteos publicados, sin abrir imágenes ni predicciones.
