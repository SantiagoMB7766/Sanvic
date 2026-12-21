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
