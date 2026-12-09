# Lote Bottle 39: revisión humana de datos de desarrollo

Estado: candidato para revisión, **no corpus final ni test**. Santiago, 9-12-2026.
Esta hoja se refiere a imágenes ya públicas y no republica sus bytes, datos
privados, derivados ni referencias de test. Las cajas de BeerBB proceden de
sus autores; los negativos de scikit-image son propuestas de inspección visual
de IA, todavía sin revisión humana independiente. No utilizar esta hoja como
certificado de representatividad o de licencia de terceros.

## Fuentes y agrupación

- [BeerBB-1K, revisión fija](https://github.com/devfoo-one/BeerBB-1K/tree/b105166f6d80db18dbe6733ee1aa38150be8e87b):
  Christopher Kümmel, Robin Mehlitz y Tom Oberhauser, 2017, CC BY-SA 4.0
  declarada. Cuatro fotos del diagnóstico anterior, una caja fuente por foto.
  Los autores anotan botellas de cerveza, no todas las botellas. La inspección
  visual de IA de las cuatro muestras no observó otras botellas; comprobarlo
  independientemente. Conservar todas las fotos de esta fuente en un único
  grupo conservador, `beerbb-source`.
- [scikit-image v0.26.0, licencia por imagen](https://scikit-image.org/docs/0.26.x/api/skimage.data.html):
  seis originales recuperados en [#191](https://github.com/SantiagoMB7766/Sanvic/pull/191)
  (cinco CC0 y reloj declarado de dominio público), sin botellas visibles según
  inspección IA. La licencia, la procedencia y las huellas ya están registradas
  en esa propuesta; no adelantar su aprobación R3. Mantener los cuatro grupos
  conservadores de procedencia del inventario de #191.

Todos los ejemplos ya se han examinado y pertenecen a desarrollo (`train`).
Cinco grupos declarados, cuatro positivos de un único grupo, seis negativos
preliminares de cuatro grupos. No se ha demostrado independencia entre grupos
ni soporte positivo fuera del grupo BeerBB. No promover este lote a validation
o test, ni realizar una partición aleatoria de sus diez fotos para cumplir mínimos.

## Revisión (sin consultar predicciones)

Un revisor humano que no haya generado las propuestas abre cada original
y cuenta las botellas visibles antes de consultar la caja fuente. La clase
es Bottle (39, COCO), no marca, bebida ni tipo de envase. Incluir instancias
físicas visibles, no reflejos ni dibujos. Marcar duda cuando la forma,
oclusión, truncamiento, resolución o cobertura impidan decidir. Para los
positivos contrastar la caja xywh en píxeles de la fuente (1000 × 750);
debe delimitar la botella visible según la convención acordada.
Para negativos, verificar todo el frame, no solo el objeto principal.
No convertir un desconocido en negativo.

| ID de revisión | Original (enlace a fuente pública) | Grupo | Propuesta inicial (solo Bottle) |
| --- | --- | --- | --- |
| B01 | [0000.jpg](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0000.jpg) · [etiqueta original](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0000.json) | beerbb-source | 1; xywh 664,553,47,114; objeto pequeño |
| B02 | [0167.jpg](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0167.jpg) · [etiqueta original](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0167.json) | beerbb-source | 1; xywh 431,96,152,593; desenfoque |
| B03 | [0501.jpg](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0501.jpg) · [etiqueta original](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0501.json) | beerbb-source | 1; xywh 358,317,58,126; objeto pequeño y distractores |
| B04 | [0835.jpg](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0835.jpg) · [etiqueta original](https://github.com/devfoo-one/BeerBB-1K/blob/b105166f6d80db18dbe6733ee1aa38150be8e87b/BeerBB-1K/0835.json) | beerbb-source | 1; xywh 447,59,173,665; invertida |
| N01 | [brick.png](https://github.com/scikit-image/scikit-image/blob/v0.26.0/src/skimage/data/brick.png) | g-textures | 0, textura |
| N02 | [chelsea.png](https://github.com/scikit-image/scikit-image/blob/v0.26.0/src/skimage/data/chelsea.png) | g-stefan | 0, animal |
| N03 | [clock_motion.png](https://github.com/scikit-image/scikit-image/blob/v0.26.0/src/skimage/data/clock_motion.png) | g-stefan | 0, desenfoque |
| N04 | [coffee.png](https://github.com/scikit-image/scikit-image/blob/v0.26.0/src/skimage/data/coffee.png) | g-rachel | 0, taza y cuchara |
| N05 | [grass.png](https://github.com/scikit-image/scikit-image/blob/v0.26.0/src/skimage/data/grass.png) | g-grass | 0, textura |
| N06 | [gravel.png](https://github.com/scikit-image/scikit-image/blob/v0.26.0/src/skimage/data/gravel.png) | g-textures | 0, textura |

**Registro del revisor** (conservar en el expediente autorizado; comunicar
solo conformidad agregada o ID público y motivo de corrección):
fecha, responsable, versión de esta hoja, número de botellas observado por
muestra, caja conforme/corregir/no aplica/duda, otras botellas no anotadas,
condición difícil y decisión admitir/corregir/excluir. Si hay discrepancia,
resolverla antes de congelar referencias. La IA de Miguel no sustituye al
revisor humano; su cometido es comprobar el protocolo y la agrupación.

## Trabajo de C03–C05 que falta

1. Acordar alcance y población objetivo con el caso de uso: una colección
   de botellas no representa todos los objetos ni el comportamiento.
2. Obtener positivos y negativos representativos de fuentes independientes,
   con licencias de uso individualmente verificadas cuando corresponda.
   Open Images: 46 medios espejo recuperados y auditados, pero no admitidos
   por falta de verificación individual y revisión visual. No convertir sus
   etiquetas de persona en prueba de ausencia de personas.
3. Reservar por origen/contexto, no por fichero, validation y test nuevos
   con soporte positivo y negativo en varios grupos. Un grupo conocido no
   puede reutilizarse en test. Custodiar test fuera de Git si su publicación
   compromete la reserva. No abrir predicciones de test hasta congelar
   protocolo y punto operativo.
4. Completar revisión humana y expediente de licencia, grupos, condiciones
   y anotaciones; ejecutar verificador de bytes, preparación, auditoría,
   soporte y preflight sobre el lote final. La aprobación de esta hoja de
   desarrollo sola no cierra #50.

## Fuente difícil descartada por ahora

[Plastic-Bottles-Dataset](https://github.com/m0-n/Plastic-Bottles-Dataset/tree/76b84abc4c8180f7ee0a67abfee917185d925776)
declara dominio público, 34 sesiones y segunda revisión por otra persona.
Su taxonomía se limita a plástico en ríos. Cuatro pares de imagen y XML
inspeccionados: discrepancia potencial entre orientación de presentación y
dimensiones XML, objetos pequeños/ambiguos y posibles botellas no anotadas.
No se incorporó ni se ejecutó inferencia. Confirmar orientación de los bytes
decodificados y convención de cajas, cobertura de clase y derechos antes de
utilizar; no atribuir representatividad comercial ni agrupar por fichero.
Las diferencias de dominios se estudiarán solo después de admitir los datos.

## Diagnóstico de desarrollo

La receta aislada [d325606](https://github.com/SantiagoMB7766/Sanvic/tree/d325606bac71bbb86da10585da8e4871532bad36)
reconstruye los diez originales con blobs fijos, prepara y verifica píxeles y
anota provisionalmente solo Bottle. [Run 48411099644](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48411099644)
es diagnóstico exploratorio, no test ni autorización de modelo, y no reemplaza
la revisión anterior. El primer diagnóstico positivo ya ejecutado se registra
en [run 48409603007](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48409603007).

Resultado comprobado: [run 48411099644, job 148686608731](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48411099644/job/148686608731)
**success**, base `f8780d6`, receta `d325606`, Ubuntu 24.04, AMD EPYC 9V45,
Python 3.12.16/NumPy 2.5.5/OpenCV 4.14.0, lock y pesos exactos, 24 focales.
Diez originales (1.675.099 B), diez PNG (7.060.772 B), igualdad de píxeles
10/10. Dos procesos por modelo ABBA, 40 forwards, 10/10 admisiones comunes
y filas frame/end idénticas intra-modelo; score 0,4 e IoU 0,5.

| Modelo | TP/FP/FN clase 39 | Detecciones Bottle en los seis negativos preliminares | CPU ms/imagen | Pared ms/imagen | Pico RSS MiB |
| --- | --- | --- | --- | --- | --- |
| YOLOX-S | 4/0/0 | 0 | 282,26 | 282,28 | 364,34 |
| NanoDet | 2/0/2 | 0 | 62,89 | 48,42 | 134,82 |

Los tiempos son medias de dos procesos divididas entre diez imágenes,
incluyen la primera inferencia y excluyen carga, E/S y decodificación.
No se midió energía. El bootstrap por cinco grupos, semilla 31 y 1.000
réplicas, produjo 334 réplicas indefinidas para precisión, recall y F1
porque el soporte positivo está concentrado en un grupo; **no** se publica
intervalo percentil 95% ni se interpreta cobertura poblacional. El ensayo
no acredita ausencia de falsos positivos en comercios: negativos preliminares,
no representativos. Conservar YOLOX por defecto, no ajustar umbrales con test,
no completar C03–C05/M01–M03/O02. No se publicaron imágenes o predicciones.

## Ampliación de revisión: KITchen, escenas interiores densas

Fuente: Abdelrahman Younes y Tamim Asfour, *KITchen: A Real-World Benchmark and Dataset for 6D Object Pose Estimation in Kitchen Environments*,
DOI [10.1109/Humanoids58906.2024.10769947](https://doi.org/10.1109/Humanoids58906.2024.10769947).
[Repositorio y licencia CC BY-SA 4.0 de imágenes y anotaciones](https://github.com/KITchen-Dataset/KITchen/tree/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6).
Los JPEG son exportaciones oficiales del visor, no los PNG originales.
[Etiquetas de producto del visor](https://github.com/KITchen-Dataset/KITchen/blob/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/data/explorer_frames.json)
redondeadas a cuatro decimales. Seis ejemplos upstream train, tres de upstream test excluidos.
Los seis corresponden al mismo entorno de laboratorio: grupo conservador único
`kitchen-lab`, no tres grupos independientes por las secuencias.

La inspección visual IA detectó que `LivioSunflowerOil` (108) corresponde a una **lata rectangular de aceite**, no a una botella.
Además, aparecen recipientes que podrían ser botellas en el fondo fuera del
conjunto de productos objetivo de los autores. Por tanto, **ninguna fila de
referencia COCO Bottle se considera completa**, ni siquiera cuando no hay
etiquetas de producto relacionadas con bebidas. No convertir la ausencia de
SKU en negativos. Las seis imágenes son nuevas candidatas de revisión, no
evaluación ni material de test.

| ID | JPEG público de origen | Propuesta de revisión IA, no referencia final |
| --- | --- | --- |
| K01 | [016892](https://github.com/KITchen-Dataset/KITchen/blob/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/static/samples/016892.jpg) | Lata de aceite, tazas y cajas; revisar borde inferior izquierdo y todo el fondo antes de afirmar negativo. |
| K02 | [035813](https://github.com/KITchen-Dataset/KITchen/blob/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/static/samples/035813.jpg) | Candidato negativo difícil: tazas, latas y cartones con tapón; comprobar el fondo. |
| K03 | [021209](https://github.com/KITchen-Dataset/KITchen/blob/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/static/samples/021209.jpg) | Posibles botellas no etiquetadas en caja del fondo izquierdo; no admitir como negativo. |
| K04 | [059563](https://github.com/KITchen-Dataset/KITchen/blob/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/static/samples/059563.jpg) | Lata de aceite tumbada, posibles botellas de fondo; requiere recuento y cajas exhaustivos. |
| K05 | [034293](https://github.com/KITchen-Dataset/KITchen/blob/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/static/samples/034293.jpg) | Lata de aceite vertical, posibles botellas en caja del fondo; no negativo. |
| K06 | [062327](https://github.com/KITchen-Dataset/KITchen/blob/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/static/samples/062327.jpg) | Desenfoque de movimiento; lata de aceite y envase cilíndrico blanco; comprobar si puede descartarse botella y marcar duda si no. |

La persona revisora debe comprobar los JPEG completos sin predicciones,
anotar todas las botellas físicas visibles con cajas normalizadas, excluir
latas, cartones y reflejos, y registrar duda/exclusión si no puede resolver
la clase o el fondo. Para cada ID: número de botellas, cajas xyxy, condiciones
difíciles, motivo de desacuerdo y decisión. Las seis imágenes comparten grupo
conservador, incluso si hay varios positivos y negativos tras la revisión.
Conservar el expediente y resultado humano fuera de Git según el protocolo;
no se solicita publicar datos del revisor. La fuente de evaluación final y
su reserva siguen pendientes.

[Auditoría corregida 48420267608/job 148719293080](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48420267608/job/148719293080)
success, receta [b6030eed](https://github.com/SantiagoMB7766/Sanvic/blob/b6030eed7a0a4cd0aadd3d2946cb4dda36f802e4/docs/experiments/kitchen_dev.py).
Seis blobs de medios y metadatos exactos, dimensiones 1920 × 1080 y
orientación concordantes, 1.433.467 B JPEG y 6.891.109 B PNG preparados,
paridad de píxeles tras resize 6/6; 157 etiquetas fuente con flag ok,
74 SKU distintos, cuatro cajas de lata de aceite. La referencia COCO queda
vacía: seis huecos, cero negativos verificados. El primer run 48420107190
tenía una proyección provisional de SKU 108 que se descarta por inspección
visual; no se ejecutó inferencia. Ninguna imagen o referencia derivada se
publicó en Sanvic. No completar C03–C05 ni M01 por estos ejemplos.

HoloSelecta no se adquirió: API web 404, API oficial 401 y enlace separado
de autores 404 en [run 48419507361](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48419507361).
No se descargaron archivos de participantes ni archivos combinados.
