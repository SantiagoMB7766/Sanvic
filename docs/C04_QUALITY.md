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

El informe de recepción anterior a la adjudicación se conserva como evidencia.
No sumar el autocontrol como otra muestra ni repetir la selección.

## Referencia conciliada REF20

El 20/12 Miguel confirmó la entrega final. En **C04-REF20-QA11-r1** se
verificaron los 101 estados consecutivos, sus vínculos al expediente de
recepción y a la revisión inicial, la secuencia temporal y los motivos por
conjunto. Las nueve entregas concuerdan. Se aplicó la última una sola vez:
**89/89 conjuntos, cero dudas**. Control individual completo según
[DEC-M-UNICA20 r1](decisions/SHARED_OPS.md#control-individual-del-corpus),
con exposición previa. No acredita revisión ciega. La vía de laboratorio
de [#378, integrada mediante #441](https://github.com/SantiagoMB7766/Sanvic/pull/441)
no interviene en esta conciliación.

Se cotejaron de nuevo los permisos, orden, huellas de copia y píxeles
decodificados, geometría, exposición y cierre original. La referencia vincula
cada decisión con los índices de B y de la revisión de Miguel. Se preservan
ambas hojas. Dos reconstrucciones, una por solape directo con áreas enteras
y otra por enumeración de asignaciones, dieron las mismas cajas por foto
con la misma multiplicidad.

| Conjuntos | Decisión aplicada | Cajas conservadas |
| --- | --- | ---: |
| 34 parejas fijas | 33 originales y una de revisión | 34 |
| 51 sin pareja en todas las soluciones | 51 originales | 51 |
| 4 grupos de dos originales por una de revisión | En tres mantener ambas originales; en uno solo la de revisión | 7 |

Resultado: **90 cajas de B y dos de revisión**. Hay 39 en las cuatro hojas
VALIDATION15 y 53 en las siete TRAIN15. Se revisaron las 14 clases:
60 botellas, 19 latas, nueve cuencos, una taza, un plato, un teléfono y un
teclado. No quedan filas parciales, decisiones sin aplicar, cajas fuera de
límites, duplicados ni solapes internos ≥ 0,90. Esto no detectaría por sí
solo un objeto que ambas anotaciones hubieran omitido. El expediente
privado se selló y se verificó la copia de Drive por descarga, igualdad
de bytes y SHA-256. No repetir la entrega ni el depósito.

## Cobertura y límites de C03 y C04

La selección predeclarada acredita el control de QA11. No representa por
sí sola las condiciones del [protocolo del corpus](CORPUS_PROTOCOL.md).

- Se vincularon las 38 filas de preparación a original, copia, píxeles,
  dimensiones, grupo, partición y respuesta B. Once tienen además referencia
  conciliada. En las otras 27 se contrastaron registros de custodia. De ellas,
  16 solo tienen primaria sin alerta identificada y 11 se retienen por
  diferencias o consultas históricas. De 58 diferencias del autocontrol,
  23 enlazan con 22 conjuntos adjudicados; 35 quedan fuera del plan, como
  cinco consultas prioritarias que se solapan parcialmente con ellas. La
  única ausencia global declarada sigue impugnada y excluida.
- Al combinar **solo para descripción** las once conciliadas con las otras
  primarias resultan 322 cajas y 11 clases en 38 imágenes, 239 de botella.
  En QA11 hay seis imágenes con botella (dos con otras clases) y cinco sin
  botella con distractores. Ningún vacío de las 14 clases. Una sola imagen
  sostiene las 18 botellas de validación. La fuente señala oclusión en siete
  fotos y truncamiento en cuatro. Tamaño aparente, gris y contraste de bordes
  medidos no acreditan distancia, iluminación de captura, ángulo, desenfoque
  ni montaje de cámara fija.
- En el inventario de 224 grupos quedan 184 sin admitir y dos rechazados.
  Entre los 184 se recuperaron indicios de libro en siete, ratón de ordenador
  en uno y cuatro negaciones de botella. Entre 13 fichas Commons DEV hay
  cuatro de libro y tres de calculadora. Son pistas de fuente o de recorte:
  no hay hojas exhaustivas habilitadas para trasladarlas a Y16. La ausencia
  de esas tres clases describe una limitación; no fija una cuota nueva.
- Se recuperaron los dos controles humanos del [lote 002](REVIEW_INTAKE.md)
  con sus recibos. Coinciden en tres vacíos de dos grupos train. Se cotejaron
  los píxeles de los seis preparados frente a los originales públicos y se
  reprodujeron los cinco incumplimientos estructurales de la vista parcial
  con el inventario de originales: dos filas ausentes y soporte insuficiente
  en cuatro clases. Se conserva el alcance COCO; no convertir vacíos de otro
  vocabulario en negativos de Y16. [001](PUBLIC_CORPUS_001.md) tiene 16 huecos.

**C04 pendiente** de soporte representativo por origen, condiciones y
negativos fiables, con resolución o exclusión trazable de las alertas
externas. **C03 pendiente**: las 38 imágenes han estado expuestas en DEV;
no hay reserva inédita acreditada ni revisión suficiente de relaciones
materiales entre grupos. Los 581 registros pendientes de Y14 y el plan
prospectivo sin admisiones no cubren esa necesidad. Mantener el índice de
acceso y apertura y validar la alineación del manifiesto final antes de C05.

## Alcance y soporte por origen r1

Para el [evento T01](SANTIAGO.md#Acuerdo-T01--DEC-M-EVENT-ACCEPTANCE-r1-9-de-diciembre-de-2026)
el objeto es Bottle (COCO 39). Un distractor ayuda a observar confusiones;
una escena sin botella no prueba ausencia de todos los objetos ni un
negativo temporal. Las 14 categorías rigen la exhaustividad de cada hoja
Y16, sin una cuota acordada de positivos por categoría para T01. Un estudio
generalista necesitaría soporte propio por clase. Las pistas de recortes
experimentales no amplían la referencia del evento.

El [control transitivo](CORPUS_PROTOCOL.md#parentesco-antes-de-congelar)
aplicado al candidato de preparación une 224 registros de selección y 1.116
antecedentes (48 grupos comunes). Dos métodos, unión por raíces y recorrido
de adyacencias, devuelven las mismas 1.292 familias. Siete conservan indicios
pendientes fuera de la selección. Los 38 enlaces seleccionados permanecen en
38 familias sin cruce detectado **en ese índice**; no se certifica independencia
material. No hay constancia de reserva inédita.

Se reutilizó la vista parcial 002, con los tres vacíos coincidentes, una fila
con gato y dos desconocidas. `audit_group_support` para la clase 39 da dos
grupos TRAIN completos sin esa clase y dos desconocidos. Es soporte negativo
específico de la vista COCO, no una nueva adjudicación, ni validación, ni
evidencia de montaje. No importar las filas a Y16.

Entre las 161 fichas que pasan el filtro documental, cuatro señales prioritarias
son disjuntas: botella en validación, mesa y botella, una botella de fuente sin
marca de oclusión o truncamiento, y negación de botella con lata. Se identificó
una ficha sin alertas de cribado por señal. Cuatro es el mínimo **documental**
para ese subconjunto, no un número de fotos que baste para cerrar C04. Ni
siquiera las 64 fichas sin señal directa garantizan un vacío. No hay permisos
individuales acreditados para incorporar esas cuatro. Mantener el índice y la
selección en custodia, sin emitir sesiones de revisión.


## Corte operativo del 21/12

[Actualización de linaje](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7911605385):
de las 1292 familias, 663 quedan excluidas de reserva por exposición y
629 siguen indeterminadas (581 pendientes y 48 con variantes). Ninguna
está acreditada como inédita. No equivale a exclusión universal de DEV.

[Auditoría puntual](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7907745348):
diez referencias conciliadas autorizadas exclusivamente para aquella
auditoría de soporte, con 5+1 grupos TRAIN y 1+3 VALIDATION
(positivos Bottle + distractores). Retirar un solo grupo puede eliminar
todo el soporte positivo de validación. No hay vacío global Y16 acreditado
en ese subconjunto. No ampliar estos datos a COCO 80.

[Respuesta de custodia](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7914696349):
el permiso `dev_reference_audit` ya fue retirado y cerrado; no consta
par de exports compatible autorizado para evaluación de calidad.
Para aprovechar el material existente, proceder exclusivamente según
la [ruta focal DEV](IMAGE_CORPUS_INFERENCE.md#ruta-de-diagnóstico-dev-focal-2112)
tras verificar una nueva autorización específica. Esta carencia no
invalida la conciliación QA11 ni justifica repetirla. C03/C04/C05 pendientes,
sin cambio de denominador ni apertura de TEST.
