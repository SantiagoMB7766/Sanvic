# C04 · Diagnóstico de hojas Y16/v1 ya selladas

`tools.c04_quality` es una biblioteca para el custodio. Funciona sin red,
visor, medios ni predicciones. La selección y las respuestas son privadas.
Usar solo después de comprobar autorización, lote, versión, original y copia,
orden, dimensiones, plazo, recibo, compromisos y autoría en custodia.
Los alias son de sesión. Dos alias o roles distintos no prueban independencia.

1. Construir un `Image(task, digest, group, split, width, height)` por imagen
   admitida; `digest` corresponde al JPEG sin metadatos. Pasar a
   `verify_selection(images, frozen)` los digest **en el orden del plan
   sellado**. Contraste específico de [r2](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7743028156):
   VALIDATION15 por tarea y luego `ceil(n/5)` TRAIN15 por SHA-256 de
   `Y16-QA-r1:` + digest ASCII. No sustituir el compromiso por este cálculo.
2. Para cada cierre, `read_sheets(expected, classes, config, rows)` recibe
   las imágenes esperadas de esa emisión, la tupla ordenada de 14 clases,
   `lote.json` ya validado y las filas en **orden de recibo**. Si proceden
   de un progreso indexado, usar las posiciones cotejadas, nunca el orden
   del diccionario. Rechazar referencias huérfanas, duplicadas o incompatibles.
   Preservar el vocabulario lateral, `Ignorar`, notas y parciales. Una
   ausencia explícita no admite cajas; una fila ausente no es un negativo.
3. Cruzar por digest. Registrar intersección, faltantes y extras por partición
   antes de comparar. `compare(primary[d], review[d], min_iou=0.5)` recibe
   hojas del mismo origen; informar aparte la procedencia acreditada por
   custodia. La biblioteca no certifica independencia ni adjudica.
4. `support(list(primary.values()))` cuenta instancias, imágenes y grupos
   declarados, incluidas clases sin soporte. Repetir por partición y selección.
   Cuenta cajas observadas incluso en parciales: informar aparte los casos
   `unresolved`. No mide independencia física ni representatividad.

Coordenadas xyxy enteras sobre la copia decodificada, extremos superiores
permitidos hasta ancho/alto. Índices de caja desde cero. El cambio literal
incluye el orden; `same_multiset` lo ignora. El emparejamiento existente de
`sanvic.evaluation` maximiza la cardinalidad uno a uno por clase. Se prioriza
IoU alta al explorar vecinos; ante competencia se marca `competing`, sin
garantizar máxima suma de IoU ni unicidad. `delta_xywh` es revisión menos
primaria, en píxeles. Los candidatos de otra clase no se cuentan como pares.
`overlaps(sheet, min_iou=0.9)` señala solapes internos sin suprimir cajas.
Ambos umbrales son diagnósticos. Conservar también diferencias por debajo
de los umbrales y resolverlas en acta humana o dejar incertidumbre explícita.

Las hojas admiten hasta 2.000 cajas; los diagnósticos por pares se limitan a
500 por hoja y fallan sin truncar. Geometría cuadrática en el peor caso más
el coste del matching. Reproducir con `python -m pytest -q tests/test_c04_quality.py`.

El [autocontrol r3](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7750745682)
es útil para desarrollo. Para C04 queda el [control independiente de la selección
exacta](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7775625162)
y justificar representatividad según el [protocolo](CORPUS_PROTOCOL.md).
La [recepción de corpus 002](REVIEW_INTAKE.md) y el [auditor v1](CORPUS.md)
usan otro vocabulario. No convertir índices Y16 en COCO por posición ni
crear una referencia definitiva a partir de este informe.
