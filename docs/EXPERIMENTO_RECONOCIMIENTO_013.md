# Fase 13: escala de corpus y transferencia a escenas

Campaña offline sobre las mismas 64 clases y DINOv2-Small congelado.
El clasificador lineal conserva su papel de candidato experimental;
los prototipos medios usan exactamente los mismos originales en cada
escalón. Los resultados nuevos se separan de los replays históricos y
del test reservado, que no se puntúa.

En el desarrollo nuevo, el lineal pasó de **293 a 374 primeras clases
correctas de 418** y de **151 a 240 aciertos aceptados**; los errores
aceptados de clase bajaron de 32 a 15, mientras que las falsas
aceptaciones de desconocidos subieron de **36 a 68 de 593** al corte
principal. Las mejoras no compensan por sí solas el riesgo de rechazo.
En las mismas cajas de YOLOX-S se pasó de **58 a 90 aciertos
aceptados**, con 348 de 620 objetivos sin localizar.

## Procedencia y criterios de admisión

Se recuperó la referencia de 478 originales de entrenamiento de la
[fase 12](EXPERIMENTO_RECONOCIMIENTO_012.md), sus manifiestos y cachés,
el laboratorio [supervisado](EXPERIMENTO_RECONOCIMIENTO_011.md) y los
exports anteriores. Las fuentes y sus límites se contrastaron antes de
la adquisición:

| Fuente | Licencia, alcance y decisión |
|---|---|
| [Open Images](https://storage.googleapis.com/openimages/web/download_v7.html) | Anotaciones CC BY 4.0. Solo fotos con CC BY 2.0 declarada, autor y enlace individual en los metadatos oficiales. Se reutilizaron los índices heredados de validación y test del proveedor y se adquirieron dos índices públicos V4 del conjunto `train` (cajas y metadatos; 1.832.441.175 B), sin bajar archivos de imágenes completos. Las particiones del proveedor son ajenas al test de Sanvic. La licencia declarada por el proveedor no acredita por sí sola derechos de terceros. |
| [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Licensing) | Admisión por fichero, con obra propia, atribución, licencia CC BY 4.0, CC BY-SA 4.0 o CC0 y verificación de revisión, bytes y digest. La búsqueda y las categorías solo generan candidatos; se revisó el contenido antes de adjudicar. Se excluyeron representaciones, material ajeno al objeto y contenido identificativo o con derechos incompatibles o no acreditados. |
| [COCO](https://cocodataset.org/dataset/termsofuse.htm) y [LVIS](https://www.lvisdataset.org/dataset) | Anotaciones CC BY 4.0; LVIS reutiliza fotos de COCO. Los consorcios no son titulares de las fotos; se requiere expediente individual. Sin nueva adquisición. |
| [Objects365](https://www.objects365.org/download.html) y [SKU-110K](https://github.com/eg4000/SKU110K_CVPR19) | Descartados para esta campaña: uso académico en Objects365 aunque sus anotaciones sean CC BY 4.0, y académico/no comercial en SKU-110K. La licencia del código no amplía la de los datos. |
| [Amazon Berkeley Objects](https://amazon-berkeley-objects.s3.amazonaws.com/index.html) y [Open Food Facts](https://world.openfoodfacts.org/terms-of-use) | ABO declara CC BY 4.0 con atribución; fotos de catálogo, familias de producto y posibles derechos de terceros. Open Food Facts distingue ODbL para la base, DbCL para su contenido y CC BY-SA 3.0 para fotos; revisar por separado el arte de los envases. Sin nuevas fotos de estas fuentes. |
| [YCB](https://ycb-benchmarks.s3.amazonaws.com/index.html), [YCB-V en BOP](https://bop.felk.cvut.cz/datasets/) y [KITchen](https://kitchen-dataset.github.io/KITchen/explore.html) | YCB declara datos CC BY 4.0 y código MIT; BOP indica MIT para su paquete YCB-V. KITchen declara datos CC BY-SA 4.0, separados del código. Útiles para perspectivas y oclusión, pero muchas vistas por instancia y pocos entornos; se reaprovechan dos escenas históricas KITchen para diagnóstico. No se descargó vídeo. |
| [Objectron](https://github.com/google-research-datasets/Objectron/blob/master/LICENSE) y [HOPE](https://github.com/swtyree/hope-dataset#license) | C-UDA 1.0 de Objectron permite uso computacional y distingue resultados de datos; no garantiza derechos sobre los datos. HOPE original declara CC BY-NC-SA 4.0; BOP ofrece ediciones con condiciones distintas que exigirían verificar el artefacto exacto. Ninguno se incorporó. |

El primer lote favoreció clases con poco soporte y ejemplos en escena.
El segundo amplió familias de negativos para estabilizar el rechazo y
buscó más ejemplos en las confusiones entre recipientes, cubiertos y
electrónica. El tercero seleccionó fotos del índice de entrenamiento,
con cupos por clase y autor. Se descargó un solo original por foto
seleccionada, con concurrencia máxima de cinco en Open Images y
checkpoint por imagen. Se cotejaron digest y firmas de recorte contra
el historial accesible y entre lotes. Se descartó la equivalencia
genérica `Pen`→`pluma`: la clase histórica representa plumas
estilográficas, no cualquier bolígrafo.

Los grupos aproximan independencia por autor y foto; las familias de
negativos de esta campaña se asignaron por separado a calibración,
desarrollo o reserva. Las fotos casi idénticas reconocibles se
excluyeron, pero la identidad física no se deduce de los hashes.
Los negativos de fuente son provisionales. Las referencias nuevas
conservan el estado de adjudicación: las etiquetas de Open Images no
se convirtieron automáticamente en etiquetas verificadas.

## Protocolo experimental

- DINOv2-Small FP32 bajo licencia Apache 2.0, pesos locales ya fijados
  por SHA-256 en `tools.dinov2_lab`; *letterbox* de 224 px y CLS de
  384 componentes normalizado en L2. Identidad de caché por bytes del
  recorte, extractor, preprocesamiento y versiones. CPU a un hilo
  en la extracción combinada con el historial.
- Entrenamiento con pérdida ponderada por frecuencia inversa, AdamW,
  LR 0,01, weight decay 0,02 y semilla `20261211`, con hasta 200 épocas
  y validación histórica separada para seleccionar época. Se midieron
  dos regularizaciones adicionales y la ponderación por raíz inversa,
  sin retocar el extractor ni introducir aumentos.
- Coseno, margen, máximo y regla combinada comparados con cortes en
  calibración y presupuestos empíricos del 5 % y 10 %. El resultado
  principal usa coseno al 10 %; el presupuesto en calibración no es
  una garantía sobre desarrollo.
- Cada lote de escenas se exportó una vez con YOLOX-S. El matching
  espacial usa IoU ≥ 0,5 sin consultar clase. Las cajas de referencia
  de todos los objetos se puntúan aparte de las cajas emparejadas.
  Las propuestas sobrantes se mantienen sin adjudicar y una omisión
  no se convierte en un rechazo semántico correcto.
- Se cotejaron visualmente cajas y etiquetas de una muestra
  estratificada de desarrollo sin consultar sus predicciones por
  imagen: 41 adjudicadas y 28 excluidas o ambiguas entre 69. Solo
  ese subconjunto se presenta como revisado; sigue siendo desarrollo
  y sus fotos, autores y entornos no acreditan un test independiente.

## Datos resultantes

| Adquisición | Candidatas solicitadas | Fotos recuperadas | Bytes de fotos recuperadas |
|---|---:|---:|---:|
| Open Images, primer lote | 1.648 | 1.643 | 414.598.082 |
| Open Images, segundo lote | 674 | 674 | 160.247.954 |
| Open Images, índice de entrenamiento | 2.507 | 2.505 | 660.878.250 |
| Commons, tres búsquedas | 86 | 84 | 35.157.628 |
| **Total** | **4.915** | **4.906** | **1.270.881.914** |

El índice V4 generó una preselección acotada de 27.033 IDs; la tabla
cuenta las solicitudes de fotos, no las filas del índice. Tras el
refinamiento final, **4.734 fotos nuevas** quedaron admitidas para
alguna partición experimental (4.533 grupos declarados), **166
candidatas** excluidas, incluidos nueve fallos de admisión, y **15**
de Commons pendientes. Las 84 fotos de Commons recuperadas se
distribuyen en 82 CC BY-SA 4.0 y 2 CC BY 4.0. Se añadieron además
17 fotos de ABO que ya estaban descargadas, sin contabilizarlas como
adquisición. Esta cifra aproxima fuentes y fotos distintas, no
instancias físicas identificadas.

El corpus final alcanza **3.006 recortes originales de entrenamiento,
2.901 grupos**, desde 478/472. El escalón principal es 2.981/2.876; un
último ajuste controlado rescató ocho estilográficas inequívocas de
las 108 fotos `Pen` rechazadas inicialmente y admitió 17 fotos ABO
revisadas. Añadió 8 plumas, 9 cargadores, 5 vasos, 2 regletas y 1 cable.
Los conteos de desarrollo no cambiaron en ese último escalón. No se
reutilizó una misma familia de negativos de Open Images entre
particiones de la campaña: **213** consultas negativas de calibración,
**593** de desarrollo y **441** reservadas. En reserva quedan además
327 recortes conocidos. Los tres manifiestos reservados se
congelaron por lote y se comprobó su ausencia de las matrices de
características.

| Clase prioritaria o dirigida por error | Originales antes → final |
|---|---:|
| Teléfono | 16 → 186 |
| Calculadora | 21 → 40 |
| Llaves | 7 → 8 |
| Vaso sin pie | 22 → 29 |
| Taza | 32 → 170 |
| Cuenco | 26 → 124 |
| Botella | 30 → 124 |
| Lata | 32 → 124 |
| Caja | 18 → 125 |
| Envase de cartón | 4 → 4 |
| Libro | 21 → 124 |
| Cuaderno | 6 → 7 |
| Mando | 2 → 36 |
| Plato | 12 → 110 |
| Bandeja | 4 → 35 |

Veintitrés clases todavía tienen menos de diez ejemplos. El inventario
local desglosa las 64 por soporte, grupos y fuente, tamaño de recorte,
marcas de escena y oclusión, rendimiento histórico y de desarrollo,
confusiones y brecha de ajuste. La perspectiva de cámara, marcas,
material y desenfoque natural no están anotados sistemáticamente; los
indicadores de tamaño y nitidez no prueban esas condiciones.

## Curva y rechazo en desarrollo

Mismas 1.011 consultas para todos los escalones (418 conocidas y 593
desconocidas, en su mayoría con etiquetas de origen o provisionales).
Las métricas principales se muestran como **primera clase correcta /
acierto aceptado / error de clase aceptado / falsa aceptación**.

| Originales / grupos | Prototipos medios | Lineal |
|---|---:|---:|
| 478 / 472 | 291 / 146 / 35 / 35 | 293 / 151 / 32 / 36 |
| 750 / 729 | 333 / 209 / 31 / 70 | 346 / 217 / 27 / 73 |
| 1.000 / 948 | 340 / 216 / 28 / 68 | 355 / 224 / 26 / 72 |
| 1.349 / 1.244 | 343 / 221 / 27 / 68 | 373 / 229 / 17 / 68 |
| 1.430 / 1.325 | 342 / 221 / 27 / 68 | 375 / 230 / 15 / 70 |
| 1.500 / 1.395 | 340 / 224 / 29 / 72 | 373 / 236 / 17 / 71 |
| 2.000 / 1.895 | 346 / 216 / 24 / 62 | 372 / 230 / 16 / 65 |
| 2.981 / 2.876 | 346 / 228 / 27 / 68 | 374 / 240 / 15 / 68 |
| 3.006 / 2.901 | 346 / 228 / 27 / 68 | 374 / 240 / 15 / 68 |

La cobertura del lineal pasa de 21,7 % a 31,9 % y la precisión entre
aceptaciones de 69,0 % a 74,3 %. Las abstenciones pasan de 235 a 163
en conocidos y de 557 a 525 en desconocidos. Por fuente a 2.981:
Open Images 372/416 primeras correctas, 239 aciertos aceptados, 15
errores y 68/592 falsas aceptaciones; Commons revisado 2/2 primeras,
1 acierto aceptado y 0/1 falsa aceptación. El soporte de Commons es
demasiado pequeño para comparar fuentes.

| Regla, presupuesto de calibración | 478: correctos / errores / FA | 2.981: correctos / errores / FA |
|---|---:|---:|
| Coseno 5 % | 133 / 26 / 26 | 187 / 11 / 33 |
| Coseno 10 % | 151 / 32 / 36 | 240 / 15 / 68 |
| Margen 5 % | 117 / 12 / 28 | 182 / 1 / 43 |
| Margen 10 % | 136 / 16 / 54 | 232 / 1 / 79 |
| Máximo 5 % | 115 / 13 / 28 | 195 / 1 / 54 |
| Máximo 10 % | 155 / 19 / 65 | 237 / 2 / 82 |
| Combinada 5 % | 119 / 14 / 22 | 191 / 2 / 41 |
| Combinada 10 % | 138 / 16 / 42 | 234 / 2 / 74 |

Todos los métodos de la tabla admiten 10/213 o 21/213 negativos en
calibración, según presupuesto. En desarrollo cambian la combinación
de errores y la mezcla de familias: a coseno 10 %, el remuestreo
exploratorio por familia de Open Images (1.000 repeticiones, 16
familias en desarrollo) da un intervalo percentil de 95 % de
**0,2–16,6 %** para el anterior y **0,7–23,4 %** para el ampliado.
Esto mide sensibilidad a la composición de familias observadas, no
riesgo en cámara ni independencia física.

El lineal acierta 478/478 en entrenamiento de referencia frente a
2.908/3.006 al final (96,7 %), mientras el primero correcto en desarrollo
sube de 70,1 % a 89,5 %. La brecha baja, pero persiste. Todos los
escalones principales seleccionaron la época 200; el límite impide
concluir que la parada temprana sea óptima. A 2.981, subir weight decay
a 0,08 o 0,20 no mejora la pérdida de validación; raíz inversa cambia
positivamente un acierto de desarrollo y una falsa aceptación, pero
empeora validación (0,966 frente a 0,872) y el replay histórico. Se
conserva la receta histórica para el candidato y el escalón 2.000 como
comparación (pérdida de validación 0,850).

En las 51 consultas conocidas de fase 12, 47/51 primeras correctas
se mantienen y los aciertos aceptados suben 34→36; siguen 0/16
falsas aceptaciones, con soporte bajo. En el replay histórico más
antiguo, 108→107/137 primeras y 77→75 aciertos aceptados, 2→4
errores de clase aceptados y 3/29 falsas aceptaciones en ambos. Las
regresiones y las clases sin cobertura impiden seleccionar por un
agregado de Open Images.

## Escenas y diagnóstico espacial

Se procesaron **620 fotografías** con un objetivo de referencia por
foto: 252 conocidos y 368 desconocidos provisionales. YOLOX-S localizó
152 conocidos y 120 desconocidos. De las **348 omisiones**, 54 tenían
alguna superposición de 0,1 a <0,5 y 294 no llegaban a 0,1. Una
superposición baja no identifica por sí sola el motivo físico. Entre
las 272 cajas emparejadas, 117 tenían equivalencia COCO predefinida
(108 correctas y 9 incorrectas), 155 no eran comparables. Se
conservaron las 1.832 propuestas de origen; las 1.560 sin adjudicar
no cuentan como falsos positivos del detector.

| Evaluación | Lineal 478: primeras / correctos / errores / FA | Lineal 2.981: primeras / correctos / errores / FA | Prototipos 2.981 |
|---|---:|---:|---:|
| Cajas YOLOX-S localizadas | 105 / 58 / 15 / 7 | 132 / 90 / 8 / 13 | 131 / 89 / 11 / 13 |
| Cajas de referencia de esos mismos objetivos | 107 / 55 / 13 / 9 | 133 / 92 / 6 / 15 | 131 / 90 / 10 / 15 |
| Todas las cajas de referencia, incluidas omisiones | 171 / 79 / 15 / 17 | 223 / 133 / 7 / 29 | 210 / 129 / 13 / 29 |

En las cajas de detector, se recuperaron 35 aciertos aceptados y se
perdieron tres. La cobertura subió de 29,4 % a 40,8 % y la precisión
entre aceptaciones de 72,5 % a 81,1 %. Sobre los objetos pequeños
(<5 % del área, 51 conocidos localizados), 22→32 aciertos aceptados;
en los 84 conocidos localizados con oclusión anotada, 32→47. Son
subgrupos observacionales que se solapan. De los 41 casos revisados
visualmente se localizaron 19: el lineal obtuvo 6→13 aciertos
aceptados, con 0/3 falsas aceptaciones en ambos extremos. Añadir 10 %
de margen por lado a esas 41 cajas de referencia redujo 17→16
aciertos aceptados y produjo una falsa aceptación adicional en el
lineal ampliado; se conserva el recorte histórico.

La inspección de la galería después de puntuar mostró, por ejemplo,
una calculadora etiquetada en origen como teléfono y una pintura
tratada como escena. Se conserva el resultado provisional y se
señalan las discrepancias: no se adjudicaron retrospectivamente para
mejorar su métrica.

En las dos escenas KITchen históricas, con contraste por fuente,
solo se emparejaron 5/20 referencias y el lineal se abstuvo en las
cinco, antes y después. Sobre las 20 cajas de referencia completas,
las primeras clases correctas fueron 6→5 de 10 conocidas y un
acierto aceptado en ambos. La magnitud del beneficio de Open Images
no se traslada automáticamente a cocinas, estanterías ni montaje
operativo. La adjudicación independiente de las escenas ciegas de
fase 10 sigue pendiente.

## Coste y reproducción

Mac Apple M3, 8 CPU y 16 GiB físicos; cero gasto. Los originales y los
dos índices sumaron 2,89 GiB de payload retenido. El área privada
completa, incluidos recortes, diagnósticos y entorno de calidad,
ocupó aproximadamente 4,9 GiB y el volumen conservó 71 GiB libres.
Las descargas Open Images instrumentadas sumaron unos 13 minutos
de pared; las tres preparaciones de embeddings unos 138 s pared y
134 s CPU, reutilizando 691 filas históricas y, en el escalón de
escala, 1.917 de los lotes previos. En escala hubo 2.041 extracciones
nuevas; un recorte del corpus combinado no se pudo representar.
El proceso de curva final tomó 5,88 s pared y 5,61 s CPU (817 MB
RSS pico); los ajustes lineales principales tomaron 0,10–0,21 s de
pared cada uno. Export de detector: 125,21 s pared, 124,44 s CPU
y 527 MB RSS pico. Clasificación de escenas: 12,13 s pared,
11,23 s CPU y 731 MB RSS pico. Los picos son por proceso.

En 24 recortes con tres repeticiones, CPU lote 1 tuvo mediana 0,659 s,
MPS lote 4 0,271 s (2,4× en el recorrido neuronal medido).
Coincidieron las 24 primeras clases y decisiones, con diferencia
absoluta máxima de 1,43×10⁻⁶ por componente en MPS. Se conservó CPU
para reutilizar las cachés históricas sin mezclar perfiles.

En el expediente privado se conservan los manifiestos con derechos y
revisiones, los checkpoints, los diagnósticos por grupo, los JSON
numéricos del modelo, los CSV de inventario y curva, y `report.html`
con ejemplos de aciertos, errores, abstenciones y cajas omitidas.
Desde un checkout con fase 12 integrada, `campaign.py train scale`
reproduce la curva a partir de las características preparadas.
`verify_results.py` comprobó igualdad exacta del lineal y prototipos
de 2.981 y la separación de grupos y familias. `refine.py` reproduce
el escalón revisado. Los medios, pesos, parámetros y vectores
permanecen fuera de GitHub.

Validación del checkout: 2.848 pruebas aprobadas, siete omitidas,
11 focales con Torch, CLI sintética de 12 segundos, Ruff, `pip check`
y auditoría estricta del entorno fijado. El siguiente paso es cotejar de forma independiente
negativos difíciles y escenas elevadas, y reforzar llaves, cuadernos,
vasos y envases de cartón antes de estudiar una eventual promoción.
