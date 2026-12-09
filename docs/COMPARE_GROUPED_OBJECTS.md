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
