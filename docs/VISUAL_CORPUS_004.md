# Fase 4 · corpus experimental de objetos cotidianos

Se adquirieron **722 fotografías candidatas** y se prepararon **375 referencias de
objeto**: 305 fotos de ABO/Commons, 62 vistas YCB y ocho recortes de cuatro fotos
KITchen. El catálogo en memoria cubrió **17 categorías**: se compararon 17,
51 y 172 ejemplos, sin repetir grupo dentro de cada clase. El único revisor
de este lote fue la IA, antes de inferir
sobre las imágenes correspondientes. Todo es desarrollo; no se creó una
validación representativa ni se abrió el test reservado. No se conectó el
reconocedor al detector, productor o interfaz; no se necesita #238.

## Evidencia y procedencia

| Fuente | Fotos adquiridas | Referencias admitidas | Derechos y controles |
|---|---:|---:|---|
| [Amazon Berkeley Objects (ABO)](https://amazon-berkeley-objects.s3.amazonaws.com/index.html) | 416 | 224 | CC BY 4.0 para las **fotos de catálogo** de Amazon.com. [Atribución y alcance](https://amazon-berkeley-objects.s3.amazonaws.com/listings/README.md); imágenes `small` originales del export. Se cotejaron largo y ETag de una sola parte de S3, formato y SHA-256 local. |
| [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) | 240 | 81 | 78 CC BY-SA 4.0, tres CC BY 4.0. Licencia, autoría declarada, obra propia, revisión y atribución por archivo; SHA-1 del original publicado, longitud, dimensiones y SHA-256 local. La primera pasada recibió 429; las pasadas espaciadas completaron sin 429 y excluyeron los errores de integridad. |
| [YCB Berkeley RGB](https://ycb-benchmarks.s3.amazonaws.com/index.html) | 62 | 62 | Datos CC BY 4.0, Calli et al. Dos vistas por 31 objetos; 31 prefijos de 8 MiB con `206`, rango y ETag cotejados con HEAD. Se registraron huellas de prefijo y miembro; no se verificó el checksum de los archivos completos. Cinco claves adicionales devolvieron 404. |
| [KITchen `2f635db`](https://github.com/KITchen-Dataset/KITchen/tree/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6) | 4 | 8 | CC BY-SA 4.0 explícita para las imágenes y anotaciones, Younes y Asfour. Solo JPEG del visor `train`, hashes de blobs cotejados. Etiquetas de producto y cajas fuente contrastadas con recortes; una caja ambigua descartada. |

Crédito ABO por compilar el conjunto: Matthieu Guillaumin, Thomas Dideriksen,
Kenan Deng, Himanshu Arora, Jasmine Collins y Jitendra Malik. Se preservan
atribuciones, URL, licencias y transformaciones por archivo en el expediente
local; no se republican medios, datos derivados ni pesos. Las declaraciones
de licencia de imágenes son separadas de las de anotaciones y no resuelven
derechos de terceros. Se retiraron 351 originales que no pasaron selección
visual o de calidad (personas, manos, documentos, render, múltiples objetos,
etiquetas ambiguas o variantes prescindibles). Permanecen 371 originales
y los recortes estrictamente necesarios. Colección y expediente:
aproximadamente **200 MiB** por bytes únicos locales, con enlaces duros
contados una vez. Los candidatos descartados conservan solo el expediente.
Las descargas de corpus se mantuvieron por debajo del presupuesto de 2 GiB;
los prefijos YCB aceptados sumaron 248 MiB. No hubo servicios de pago.

**Fuentes consideradas:** [BeerBB y su expediente](CORPUS_BOTTLE_REVIEW.md)
(CC BY-SA 4.0) quedan como evidencia histórica de SEM-01: las cuatro
fotografías provienen de un solo grupo. Los [46 candidatos de Open Images](SANTIAGO.md)
y [COCO](https://cocodataset.org/#termsofuse) quedan fuera por falta de
admisión por archivo; una licencia de etiquetas no cubre automáticamente
imágenes de Flickr. [Fruits-360](PUBLIC_CORPUS_001.md) tiene un subconjunto
ya autorizado, pero no cubre estas categorías. El [RGB-D Object Dataset de
Washington](https://rgbd-dataset.cs.washington.edu/dataset.html) restringe
el uso a investigación/educación no comercial y se excluyó. [CUTE](https://purl.stanford.edu/gj714cj0414)
tiene CC BY 4.0 y diversidad por instancia; su ZIP de 31,4 GB y la
orientación original a evaluación hicieron preferible ABO y las vistas
selectivas de YCB en este lote. No se abrió ninguno de esos archivos de test.

## Vocabulario y separación

Las clases son locales al experimento; conservan los identificadores COCO y
la taxonomía del MVP. `botella` agrupa PET, vidrio y otros materiales, con
dispensadores y spray cuando la botella se ve; `taza` tiene asa y `vaso` no
la tiene. Copas con pie son distractores. `lata` incluye metal para comida
y bebida; los tubos de cartón no son latas. `reloj` agrupa pulsera, pared y
digital; `zapato`, los tipos de calzado visibles de la muestra. «Misma
instancia» en un catálogo es una agrupación conservadora por familia de
producto y similitud visible, no identidad física certificada.

Además de las 17 clases de la tabla de resultados, quedaron referencias
de cargador, cable, mando, caja, portátil, libro, teléfono, llaves, gafas,
cuchara, tenedor, jarra, rotulador, herramienta y otros distractores.
Las clases pendientes como cuaderno, bolígrafo, regla, cinta o grapadora
carecen de soporte revisado en este lote. El soporte por clase varía; no
se añadió una clase al catálogo solo para llegar a un recuento.

ABO/Commons: **291 IDs conservadores de instancia o familia, 276 grupos**,
192 fotos asignadas a aprendizaje y 113 a desarrollo. Los vínculos por
instancia, autor/subidor (Commons), familia (ABO), hash exacto o dHash
próximo se cierran transitivamente antes de separar particiones. La revisión
manual de variantes complementa al hash. YCB: 31 objetos verificados por
ID de fuente en un único grupo de montaje; sus dos vistas permanecen
juntas y se evalúa una por objeto. KITchen: ocho productos en un grupo de
escena, una caja por producto. Total: 330 IDs de instancia/familia y 278
grupos conservadores en cuatro fuentes. La evidencia de grupos correlacionados
no acredita independencia estadística ni instancia física entre fuentes.

## Resultados de desarrollo

Mismo MobileNetV3-Small ONNX de [SEM-01](OFFLINE_OBJECT_RECOGNITION.md) y
`ObjectPrototypes`, 1.024 dimensiones, margen 0,08 y puntos históricos
de coseno 0,30 y 0,60. Solo se evaluaron recortes de un objeto, no detección
de objetos en frames completos. `Candidata` cuenta la clase correcta aunque
se abstenga. La cobertura incluye toda aceptación, y la precisión divide
los aciertos por todas las aceptaciones, incluidos los desconocidos.

| Catálogo y consultas | Coseno | Candidata correcta / conocidas | Aciertos | Errores conocidos aceptados | Abstenciones (conocidas / desconocidas) | Desconocidos aceptados | Cobertura | Precisión aceptadas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 17 clases × 1 · 73 conocidas + 40 desconocidas | 0,30 | 59/73 | 49 | 2 | 22 / 22 | 18/40 | 69/113 | 49/69 |
| 17 clases × 3 · mismas consultas | 0,30 | 63/73 | 52 | 3 | 18 / 26 | 14/40 | 69/113 | 52/69 |
| 17 clases × 1 | 0,60 | 59/73 | 22 | 0 | 51 / 39 | 1/40 | 23/113 | 22/23 |
| 17 clases × 3 | 0,60 | 63/73 | 27 | 2 | 44 / 37 | 3/40 | 32/113 | 27/32 |
| 17 clases, 172 ejemplos · mismas 113 consultas | 0,30 | 63/73 | 58 | 3 | 12 / 30 | 10/40 | 71/113 | 58/71 |
| 17 clases, 172 ejemplos | 0,60 | 63/73 | 42 | 1 | 30 / 38 | 2/40 | 45/113 | 42/45 |
| 3 clases × 3 · 16 conocidas + 40 desconocidas | 0,30 | 15/16 | 14 | 0 | 2 / 30 | 10/40 | 24/56 | 14/24 |
| 17 clases × 3 · mismas 56 consultas | 0,30 | 12/16 | 10 | 2 | 4 / 26 | 14/40 | 26/56 | 10/26 |
| 9 clases × 2 · solo ABO · 43 conocidas + 57 desconocidas | 0,30 | 39/43 | 36 | 2 | 5 / 36 | 21/57 | 59/100 | 36/59 |
| 9 clases × 2 · ABO + Commons · mismas consultas y primer ejemplo | 0,30 | 36/43 | 29 | 2 | 12 / 36 | 21/57 | 52/100 | 29/52 |
| YCB, catálogo ×1 · 12 conocidas + 19 desconocidas | 0,30 | 6/12 | 4 | 3 | 5 / 13 | 6/19 | 13/31 | 4/13 |
| YCB, catálogo ×3 · mismas consultas | 0,30 | 9/12 | 4 | 1 | 7 / 12 | 7/19 | 12/31 | 4/12 |
| YCB, 172 ejemplos · mismas consultas | 0,30 | 9/12 | 5 | 1 | 6 / 11 | 8/19 | 14/31 | 5/14 |
| KITchen, catálogo ×1 · 4 conocidas + 4 desconocidas | 0,30 | 1/4 | 0 | 1 | 3 / 4 | 0/4 | 1/8 | 0/1 |
| KITchen, catálogo ×3 · mismas consultas | 0,30 | 2/4 | 0 | 1 | 3 / 4 | 0/4 | 1/8 | 0/1 |
| KITchen, 172 ejemplos · mismas consultas | 0,30 | 2/4 | 0 | 1 | 3 / 4 | 0/4 | 1/8 | 0/1 |

A 0,60, en el subconjunto de 56 consultas las tres clases se abstienen
siempre, y 17 clases obtienen 0 aciertos y cuatro aceptaciones erróneas
(una de categoría conocida, tres desconocidos). ABO solo → mixto pasa
de 16 a 11 aciertos sobre 43 a 0,60, sin falsas aceptaciones en ninguno.
En YCB a 0,60 se acierta un conocido con ×3 y con 172 ejemplos, y ninguno
con ×1; la galería de 172 añade una confusión conocida. No hay falsas
aceptaciones de desconocidos. En KITchen a 0,60 los ocho recortes se
abstienen en las tres condiciones. Cambiar una foto por otra de distinta fuente no aísla
causalmente la procedencia; añade cambio de instancia y de apariencia.

**Soporte y matriz resumida** (ABO/Commons, 17 clases × 3 a 0,30; cada fila
completa su total con abstenciones y, si figura, error a otra clase).

| Clase | Fotos admitidas ABO/Commons | Candidata correcta / consultas | Aciertos | Error aceptado |
|---|---:|---:|---:|---|
| Auriculares | 27 | 5/6 | 4 | — |
| Botella | 21 | 3/5 | 2 | Vaso: 1 |
| Calculadora | 8 | 3/3 | 2 | — |
| Cartera | 14 | 3/3 | 3 | — |
| Cuenco | 8 | 2/3 | 1 | — |
| Lata | 9 | 1/3 | 1 | — |
| Mochila | 27 | 6/6 | 5 | — |
| Paraguas | 10 | 7/7 | 7 | — |
| Pelota | 9 | 3/3 | 2 | — |
| Plato | 13 | 1/3 | 1 | Cartera: 1 |
| Ratón | 12 | 3/3 | 3 | — |
| Reloj | 33 | 8/8 | 7 | — |
| Taza | 12 | 1/3 | 1 | Vaso: 1 |
| Teclado | 9 | 3/3 | 3 | — |
| Tijeras | 7 | 3/3 | 1 | — |
| Vaso | 16 | 4/4 | 3 | — |
| Zapato | 29 | 7/7 | 6 | — |
| Desconocido | — | —/40 | — | Cartera 4, calculadora 3, ratón 2, vaso 2, plato 1, teclado 1, tijeras 1 |

Ampliar las clases añadió competencia. Al ampliar **los ejemplos** de 51
a 172, un contraste secundario sobre las mismas consultas redujo las
abstenciones con candidata correcta de 11 a 5 a 0,30 (margen bajo) y de 36 a
21 a 0,60 (20 por coseno bajo); el ranking global quedó en 63/73. Botella
subió de 2/5 a 4/5 aciertos y tijeras de 1/3 a 2/3; plato bajó de 1/3 a
0/3, y taza y lata siguieron en 1/3. En YCB los aciertos subieron solo
de 4/12 a 5/12 a 0,30, con más falsas aceptaciones; en KITchen ninguna
conocida se aceptó correctamente. Son particularmente útiles contrastes
visuales como taza/vaso, mando/calculadora, cargador/ratón y caja/cartera.
La muestra indica dónde ampliar fondos, recortes difíciles e instancias
antes de fijar umbrales. No justifica promover el modelo ni certificar
rechazo de desconocidos.

## Reproducir

Desde el checkout con el entorno fijado, usar directorios privados nuevos
para adquirir o el expediente local para repetir exactamente los resultados:

```bash
# Nueva muestra: la consulta vigente a Commons puede devolver otras revisiones.
python -m tools.commons_recognition_corpus acquire "$NUEVO_COMMONS" --per-label 22 \
  --labels botella lata taza vaso cuchara tenedor telefono calculadora teclado raton \
  auriculares tijeras mochila reloj cuenco plato mando libro cuaderno llaves
python -m tools.abo_recognition_corpus "$NUEVO_ABO" --shards 16 --per-label 30 \
  --labels botella taza vaso plato cuenco tenedor cuchara teclado raton auriculares \
  reloj mochila cartera paraguas zapato gafas pelota caja cable portatil cargador tijeras
python -m tools.commons_recognition_corpus sheets "$NUEVO_COMMONS"
# Solo filas inspeccionadas: learn/development, ID de instancia, full o x0 y0 x1 y1.
python -m tools.commons_recognition_corpus prepare "$NUEVO_COMMONS" "$CSV_REVISADO"
```

El descargador Commons espacia peticiones y se detiene ante 429/503. Por
ejecución: como máximo 36 fotos por clase, 1 MiB por foto/respuesta de
metadatos y 12 MP por foto según el índice. ABO obtiene hasta 16 shards
(6 MiB por shard), un índice de 8 MiB y fotos de hasta 128 KiB; nunca
descarga el TAR ni imágenes grandes. La receta YCB usa tres prefijos de
8 MiB en paralelo como máximo; no descarga modelos 3D ni RGBD. Los tamaños
de entrada acotan las fases de lectura; no son límites de RSS ni un
sandbox de decodificación. El expediente conserva las recetas y los CSV
exactos. En Apple Silicon, Python 3.12.15, OpenCV 4.14.0, una repetición
`broad3`, 0,30/0,08, reprodujo el JSON byte a byte; 1,38 s de pared y
334.790.656 B de RSS pico del proceso completo, sin medir energía.

`$CORPUS` es el directorio privado consolidado con los CSV y los recortes;
`$ONNX` apunta al export local ya verificado. Los resultados detallados
(incluida la matriz completa) quedan en JSON local. Los nombres de los
CSV fijan las comparaciones: pocos/más, estrecho/amplio, una/dos fuentes,
YCB y KITchen con los mismos ejemplos de los lotes amplios.

```bash
for arm in broad1 broad3 narrow3 same2 mixed2 ycb1 ycb3 kitchen1 kitchen3; do
  for cos in 0.30 0.60; do
    python -m tools.recognition_lab --weights "$ONNX" --batch "$CORPUS/$arm.csv" \
      --min-similarity "$cos" --min-margin 0.08
  done
done
```

El contraste de 172 ejemplos usa el evaluador original en memoria mediante
la receta local, porque el CLI normal limita el lote a 64 ejemplos:

```bash
PYTHONPATH="$PWD" python "$CORPUS/recipes/visual4-broadmax.py" \
  --corpus "$CORPUS" --weights "$ONNX" --output "$CORPUS/broadmax-repeticion.json"
```

Esa pasada calculó 324 embeddings únicos, reutilizados en memoria entre
dominios y puntos; 5,00 s de pared y 328.630.272 B de RSS pico en una sola
ejecución. No se guardaron los embeddings.

Los informes y manifiestos de trabajo separan candidatos, decisiones,
ejemplos y consultas. Una evaluación independiente requiere otra revisión
de cajas, nuevas procedencias y un test sellado antes del ajuste.
