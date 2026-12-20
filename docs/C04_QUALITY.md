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
es útil para desarrollo. La [selección exacta](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7775625162)
se conserva. Para el control interno rige [DEC-M-UNICA20 r1](decisions/SHARED_OPS.md#control-individual-del-corpus).
La representatividad sigue requiriendo justificación según el [protocolo](CORPUS_PROTOCOL.md).
La [recepción de corpus 002](REVIEW_INTAKE.md) y el [auditor v1](CORPUS.md)
usan otro vocabulario. No convertir índices Y16 en COCO por posición ni
crear una referencia definitiva a partir de este informe.

## QA11 individual · DEC-M-UNICA20 r1

El custodio autorizado ejecuta desde la raíz con Python 3.12. Mantener todos los archivos privados fuera del repositorio y de carpetas sincronizadas no autorizadas. Verificar de nuevo permisos, retirada, origen, vigencia, plan sellado y titular antes de emitir, al abrir y al recibir. El HTML local no recibe revocaciones en tiempo real. Ante retirada, cerrar el visor y retirar las copias conforme al expediente.

```sh
python3 -m tools.c04_individual /ruta/privada/registro.json --emit /ruta/privada/QA11.html
open /ruta/privada/QA11.html
python3 -m tools.c04_individual /ruta/privada/registro.json --check /ruta/privada/qa11-individual.json
```

Crear un registro nuevo, privado y autenticado a partir de custodia. El programa comprueba estructura y coherencia. Un JSON escrito a mano no acredita identidad, autorización o autenticidad. No reutilizar concesiones limitadas al modo ciego.

- `mode` vale `individual`, `reviewer` es un alias de sesión único y `verified` solo puede valer true tras el cotejo externo.
- `images` contiene los 38 objetos con campos de Image indicados arriba. Usar split train15 o validation15 en minúsculas. `classes` es el vocabulario ordenado de 14 clases sin Ignorar.
- `frozen` son los 11 digest en orden exacto del plan. `grants` es un objeto indexado por esos digest. Cada valor contiene `reviewer`, `mode`, `authorized` booleano, `expires` en segundos UNIX enteros y `exposure` (known, uncertain o none_verified según conste). Se aplica la caducidad más próxima. No ampliar ni inventar plazos.
- Ejemplo de estructura fabricada en tests/test_c04_individual.py. Nunca trasladar permisos del ejemplo al lote real.

Seleccionar las once copias JPEG a la vez. Arrastrar una caja por instancia, decidir el alcance y guardar cada posición en memoria. Exportar antes de salir o caducar. Sin recuperación automática de la sesión. La exportación es privada y puede contener observaciones. Verificar que se ha descargado y protegerla antes de cerrar.

La comprobación devuelve código 2 para filas ausentes, parciales, rechazadas o con notas por resolver. Código 0 solo indica cobertura estructural. Contrastar las hojas mediante inspect_review y compare con las referencias autorizadas después de guardar. Documentar discrepancias y resolución, conservar estados y sellar aparte. Ninguna exportación acredita independencia, autoría, cierre ni puntuación por sí sola.

## Recepción individual del 20/12/2026

Miguel confirmó la entrega de las once hojas. Se cotejaron sesión, recibo dentro
del plazo, permisos, exposición, plan sellado, identidad y decodificación de las
copias, vocabulario, geometría y cierre B. La modalidad fue individual, con
exposición previa. Las once decisiones fueron exhaustivas; ninguna fila ausente,
parcial, rechazada, con nota, caja duplicada o solape interno ≥ 0,90.

| Ámbito del plan | Hojas | Cajas B | Cajas de revisión | Pares por clase a IoU ≥ 0,50 | Solo B |
| --- | ---: | ---: | ---: | ---: | ---: |
| VALIDATION15 | 4 | 39 | 17 | 17 | 22 |
| TRAIN15 | 7 | 54 | 21 | 21 | 33 |
| Total | 11 | 93 | 38 | 38 | 55 |

Las 38 parejas difieren en al menos un borde. En ocho fotografías hay
cajas sin pareja. Como contraste, se enumeraron todas las asignaciones de
las cajas de revisión a cajas distintas de B de igual clase con IoU ≥ 0,50,
usando áreas enteras y fracciones exactas. Es exhaustivo para este lote
porque todas las cajas de revisión encuentran pareja simultáneamente.
En nueve fotos hay una sola asignación y en dos hay cuatro por foto.
Se mantienen 34 parejas y 51 cajas solo B en todas las soluciones; las ocho
cajas B restantes compiten por cuatro de revisión. No interpretar las 55
como omisiones demostradas ni la coincidencia geométrica como adjudicación.

El plan cubre 4/4 grupos declarados de validación y 7/34 de entrenamiento.
Es una muestra dirigida de desarrollo. B presenta 11 de las 14 clases en
38 imágenes y siete en la selección; la revisión presenta cinco. La única
ausencia global de B está fuera del plan y requiere resolución. En validación
una imagen concentra 35 de las 39 cajas B. Los grupos declarados no acreditan
independencia física ni cobertura de condiciones del contexto objetivo.

**C04 pendiente.** Preservar ambas hojas, resolver presencia, identidad y
contornos por caso con motivo trazable, mantener como desconocido lo que no
se resuelva y conciliar también las alertas históricas. Antes de congelar
referencias, justificar cobertura por origen, condiciones, negativos y
distractores. No repetir QA11 ni sumar el autocontrol como otra muestra.
