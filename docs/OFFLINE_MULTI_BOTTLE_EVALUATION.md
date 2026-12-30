# Evaluación de asociaciones multibotella (laboratorio)

Extensión aislada del tracker de #548, sin inferencia ni medios. El custodio debe congelar agenda, lotes de propuestas y adjudicación independiente por semilla/cuadro antes de comparar enlaces. El módulo no certifica el origen, los permisos, la independencia ni la identidad física de esas referencias.

Cada cuadro posterior a la inicialización conserva el índice nativo y PTS exacto (incluidas marcas iguales), todas las propuestas Bottle del lote y una referencia por semilla. Cuatro categorías: visible con propuesta adjudicada, visible sin propuesta, ausencia confirmada, desconocido. Una propuesta puede corresponder a una sola semilla. Ausencia de anotación o identidad no adjudicable es desconocido, nunca ausencia confirmada.

Cada slot se cuenta exactamente una vez: enlace correcto, enlace incorrecto, enlace no adjudicable (solo desconocido), abstención explícita o salida ausente. El enlace incorrecto a un positivo es a la vez un falso enlace y una omisión del enlace correcto. La falta de propuesta no reduce el denominador de positivos. La salida ausente no se premia como abstención ni ausencia correcta. Se comprueba que las cajas/enlaces corresponden al lote congelado y que unused/duplicates son coherentes y exclusivos; no se vuelve a inferir ni se certifica el umbral IoU de duplicación.

Se ofrecen precisión de enlaces adjudicados, recall extremo a extremo (todos los positivos), recall condicionado a propuesta adjudicada y cobertura de salida por cuadros. Denominadores vacíos devuelven None. Los enlaces sobre desconocidos quedan separados, no se ocultan ni se usan para calcular precisión. La agregación por grupo suma recuentos, no promedia ratios; rechaza repetir una sesión. Los grupos declarados no acreditan independencia estadística. No se convierte ningún resultado en criterio T03/T04/I02 o M01.

Validación de todas las referencias antes de consumir predicciones; recorrido único con cierre del iterador si procede. Límites: 4096 cuadros por sesión, 64 semillas y 128 propuestas por cuadro, 4096 sesiones y 32768 cuadros en agregación. Memoria adicional acotada por un cuadro más los grupos/sesiones y referencias proporcionadas; no se almacenan imágenes o predicciones. No se alteran #548 tracker, contrato, perfiles, TEST, V4, M2 ni activación.

```sh
python -m pytest -q tests/test_offline_multi_bottle.py tests/test_offline_multi_bottle_evaluation.py
```

Pruebas generadas de reloj, contabilidad de propuestas, pérdidas, negativos explícitos, omisiones, ambigüedad, entrada corrupta y agregación. El resultado sobre secuencias fabricadas no mide calidad real ni sustituye una evaluación prospectiva autorizada.

Los motivos experimentales `motion_inconsistent` y
`motion_clock_uncertain` son abstenciones explícitas, no negativos.
Si la referencia registra un objeto visible, se mantiene su omisión y
el denominador completo.
