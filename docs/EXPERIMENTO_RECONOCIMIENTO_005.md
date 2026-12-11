# Fase 5 · expansión del reconocimiento offline

El catálogo de desarrollo pasa de **17 a 29 categorías**. Con MobileNetV3-Small,
sustituir diez ejemplos por otros con más variedad de escena no aumentó los
aciertos al punto histórico `0,30 / 0,08`. Ampliar el vocabulario permitió
acertar 17 de las 55 consultas de las clases nuevas en ese punto. La muestra
sigue siendo de desarrollo: las revisiones visuales las hizo una sola IA, el
test reservado permaneció cerrado y los umbrales de producto no se tocaron.

## Corpus y procedencia

Se descargaron 177 fotografías candidatas (162 [Commons][] y 15
[Amazon Berkeley Objects][ABO]). Tras revisión visual quedaron **67
imágenes/67 instancias o familias conservadoras en 65 grupos**: 62 Commons
de 60 autores declarados y cinco de catálogo ABO. En 40 se observa el
objeto en un entorno (p. ej., encimera, escritorio, playa o estantería);
las restantes son objetos aislados o con fondo poco informativo. Se
buscaron cambios de escala, material, ángulo e iluminación. Se excluyeron
personas, manos visibles, logos usados como imágenes, objetos ambiguos y
una referencia ligada a un grupo previo. Los nombres de categoría de las
fuentes solo sirvieron para descubrir candidatos.

| Clase | Nuevas fotos | Con contexto visible |
|---|---:|---:|
| Taza | 12 | 8 |
| Lata | 7 | 5 |
| Plato | 4 | 2 |
| Teléfono | 6 | 5 |
| Portátil | 4 | 1 |
| Cargador | 3 | 0 |
| Mando | 2 | 1 |
| Libro | 3 | 3 |
| Cuaderno | 3 | 2 |
| Llaves | 3 | 2 |
| Gafas | 4 | 3 |
| Caja | 5 | 4 |
| Cable | 4 | 1 |
| Cuchara | 4 | 2 |
| Jarra | 3 | 1 |

El corpus acumulado de las fases 4 y 5 queda en 438 fotos originales,
442 referencias, 397 instancias/familias y 343 grupos conservadores. El
expediente privado mantiene URL/revisión, atribución, licencia, huella,
decisión y recorte por archivo. El lote nuevo admitido incluye 57 CC BY-SA
4.0 y diez CC BY 4.0; en ABO se verificó la licencia de las fotografías,
y en Commons la licencia declarada por cada obra propia. No se publican
imágenes, recortes ni manifiestos. Los 177 originales descargados con
integridad verificada sumaron 64.429.625 B; contando los topes de respuestas,
descargas fallidas e índices de las pasadas, el presupuesto quedó por
debajo de 1 GiB. Hubo dos señales `429`: se detuvieron sendas pasadas y
después se completó un pase corto más espaciado. Sin gastos.

El descubridor de Commons admite más categorías de objetos y
`--pages-per-category 1..3` (una por defecto). Conserva metadatos de cada
página, filtros por archivo, verificación previa a admitir los originales
y parada ante sobrecarga. Las páginas adicionales no sustituyen la revisión.

[Commons]: https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia
[ABO]: https://amazon-berkeley-objects.s3.amazonaws.com/index.html

## Comparación pareada

Se reutilizaron los 152 recortes de desarrollo de la
[fase 4](VISUAL_CORPUS_004.md) con los mismos recuentos y se añadieron 14
consultas en 14 grupos de Commons/ABO. En total: 166 consultas, 120 grupos.
Se separaron aprendizaje y consulta por instancia/familia, autor o
subidor, SHA y dHash cercano con enlace transitivo. YCB y KITchen
conservan un grupo de montaje cada uno. Al añadir una clase se exigieron
dos grupos nuevos de aprendizaje como mínimo y una consulta de otro
grupo. Cada catálogo usa los mismos recortes, extractor y regla de
abstención. La persistencia integrada en #238 conservó las sumas y los
recuentos exactamente; las predicciones tras reabrir cada catálogo en
disco coincidieron con las de memoria para todas las consultas.

Los dos catálogos de 172 ejemplos mantienen el mismo número por clase.
En el diverso se reemplazaron cuatro tazas, cuatro latas y dos platos por
ejemplos de otros grupos (nueve con contexto visible); se prefirió retirar
ejemplos ABO cuando los había. La variante de 182 conserva todos los
originales y suma esos mismos diez ejemplos como diagnóstico posterior,
sin cambiar las consultas. A `0,30 / 0,08`:

| Consultas | Base 172: aciertos / falsas aceptaciones | Diverso 172 | Aditivo 182 |
|---|---:|---:|---:|
| ABO/Commons anteriores (73 conocidas, 40 desconocidas) | 58 / 10 | 58 / 11 | 58 / 10 |
| YCB (12, 19) | 5 / 8 | 4 / 9 | 5 / 8 |
| KITchen (4, 4) | 0 / 0 | 0 / 0 | 0 / 0 |
| Nuevas (3, 11) | 1 / 4 | 1 / 4 | 1 / 3 |
| **Total (92, 74)** | **64 / 22** | **63 / 24** | **64 / 21** |

A `0,60 / 0,08` la misma comparación dio 43, 45 y 45 aciertos de 92,
con dos falsas aceptaciones de 74 en cada catálogo. A `0,30 / 0,08`,
taza quedó en 1/4 y lata en 4/7 en las tres variantes. Para plato el
diverso elevó la primera candidata correcta de 0/5 a 2/5, pero ninguna
se aceptó. Los recuentos pequeños y los grupos correlacionados no
permiten trasladar ese resultado a un punto operativo.

El catálogo de **29 clases y 204 ejemplos** añade cable, caja, cargador,
cuaderno, cuchara, gafas, jarra, libro, llaves, mando, portátil y teléfono.
Con las mismas consultas, 55 objetos pasan de desconocidos a clases
incorporadas y se contabilizan aparte: **17/55** aciertos a `0,30 / 0,08`
(12/37 ABO/Commons históricos, 0/7 YCB, 5/11 nuevos), y **4/55** a
`0,60 / 0,08`. A `0,30 / 0,08`, en el conjunto común de 92 objetos de las
clases anteriores y 19 desconocidos para ambos vocabularios, base → ampliado
dio 64→62 aciertos y 4→4 falsas aceptaciones. Por clase nueva: cable 3/6,
caja 2/7, cargador 8/16, cuaderno 0/1, cuchara 1/3, gafas 1/2, jarra 0/2,
libro 0/3, llaves 0/5, mando 1/4, portátil 1/3 y teléfono 0/3. El catálogo
ampliado ocupó 608.607 B como JSON; no es una medición de memoria residente.

## Qué explica la caída fuera de ABO/Commons

- **YCB:** 6 de las 12 conocidas son pelotas; se acierta 1/6 frente a 4/6
  del resto. Las cajas de YCB eran grandes (mediana del lado corto: 598 px
  en las conocidas), así que la falta de píxeles por sí sola no explica
  la caída. Con los mismos 172 ejemplos, pasar de un prototipo por clase a
  ordenar por el ejemplo individual más cercano, solo como diagnóstico
  sin abstención, cambió el primer puesto correcto de 9/12 a 8/12.
- **KITchen:** lado corto mediano de 148 px en las cuatro conocidas;
  recortes oblicuos, algunos con movimiento, color del fondo y objetos
  adyacentes. El prototipo ordenó bien 2/4, que se abstuvieron por margen,
  y el ejemplo más cercano no ordenó bien ninguna. Es un solo montaje y
  no se ha aislado qué parte corresponde a la escena, al soporte o al modelo.
- **Resolución:** reducir por área el lado corto de las consultas
  ABO/Commons hasta 32 px antes del preprocesado, con el mismo catálogo,
  dejó la primera candidata correcta en 62/73 frente a 63/73 y los
  aciertos aceptados en 47/73 frente a 58/73. Demuestra sensibilidad a
  resolución y rechazo en ese control, no que emule KITchen.

La evidencia no separa todavía una limitación significativa del extractor
de la cobertura de clases, la variación de dominio y el uso de un único
prototipo. Se verificó la opción
[DINOv2-Small de Meta](https://huggingface.co/facebook/dinov2-small/tree/ed25f3a31f01632728cabb09d1542f84ab7b0056):
Apache-2.0 declarado, pesos `model.safetensors` FP32 de 88.249.960 B,
SHA-256 `ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1`,
384 dimensiones. No se descargaron pesos ni se ejecutó el modelo. Si
persiste el déficit con más grupos en escena, el contraste acotado sería
ordenación y recuperación de clases en los mismos recortes y grupos, con
coste CPU/RSS medido en procesos aislados; los cosenos de dos extractores
no definen por sí solos un umbral común. DINOv2 no encaja en el catálogo
persistente r1 ligado al extractor de 1.024 dimensiones.
