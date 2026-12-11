# Fase 6 · extractor y aprendizaje de objetos offline

**Recomendación:** mantener MobileNetV3-Small como modelo por defecto y
continuar con DINOv2-Small con encuadre completo como candidato de
laboratorio. En la misma evaluación de desarrollo gana en ordenación,
especialmente en YCB, pero sigue fallando en
KITchen y su coste CPU y de memoria es mayor. No se modifican el detector,
el catálogo persistente r1, los umbrales de producto ni el test reservado.

## Extractor reproducible

[DINOv2-Small](https://huggingface.co/facebook/dinov2-small/tree/ed25f3a31f01632728cabb09d1542f84ab7b0056),
publicado en el espacio `facebook`, revisión
`ed25f3a31f01632728cabb09d1542f84ab7b0056`. La ficha de ese artefacto
declara Apache-2.0 y enlaza el [proyecto original](https://github.com/facebookresearch/dinov2).
Se descargó explícitamente `model.safetensors` FP32 y se comprobó tamaño
**88.249.960 B** y SHA-256
`ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1`.
No se ejecutó código remoto. El adaptador repite la verificación antes de
cargar, usa el modelo base de Transformers con configuración local fija y
rechaza claves incompatibles. Extrae el CLS de 384 dimensiones con norma
L2 unitaria. El preprocesado oficial (`lado corto 256 → centro 224`)
coincidió bit a bit con `BitImageProcessorPil` para cinco tamaños de
control, incluido 4:1. El contraste `letterbox224` reutiliza exactamente
el preprocesado de MobileNet, con todo el objeto visible y relleno.

Se usó un entorno experimental separado: macOS ARM64, Python 3.12.15,
Torch 2.15.0, Transformers 5.27.0, Safetensors 0.8.0, Pillow 13.0.0,
OpenCV 4.14.0.94 y NumPy 2.5.5. `pip check` y la auditoría estricta de
todas las distribuciones instaladas resultaron correctos. La resolución
exacta y hashes de wheels quedan en el expediente local; el entorno del
proyecto y su lock principal no se ampliaron.

```bash
# En un entorno separado Python 3.12, con este checkout y las versiones anteriores.
# Cada comando es un proceso independiente; el CSV es solo de desarrollo.
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
python -m tools.visual_embedding_benchmark --batch "$BATCH" \
  --model mobilenet --weights "$MOBILE"
python -m tools.visual_embedding_benchmark --batch "$BATCH" \
  --model dinov2 --weights "$DINO"
python -m tools.visual_embedding_benchmark --batch "$BATCH" \
  --model dinov2 --weights "$DINO" --dino-letterbox
```

El CSV usa el mismo esquema `id,split,group,label,path` del laboratorio;
las rutas relativas se resuelven dentro de su directorio. Este comando
admite hasta 512 ejemplos y 512 consultas, rechaza grupos cruzados y
duplicados, y solo exporta resultados y medidas a stdout. Los embeddings
de apoyo y consulta de un proceso se mantienen en memoria y pertenecen a
un solo extractor. No se escriben en el catálogo de MobileNet.

## Comparación controlada

Se congelaron 204 ejemplos, 29 categorías y los mismos 166 recortes de
consulta de la [fase 5](EXPERIMENTO_RECONOCIMIENTO_005.md): 147 conocidos
y 19 desconocidos para el vocabulario de 29 clases, en 120 grupos.
Se cotejaron los bytes y se conservaron grupos e identidades entre
extractores. Las consultas de las 12 clases nuevas de fase 5 suman 55.

`Primera` es la categoría mejor puntuada, sin rechazo. `75 %` acepta
hasta los 124 márgenes más altos por modelo. `4 FA` usa el coseno de la
mejor clase y fija **en desarrollo** un máximo de cuatro falsas
aceptaciones de 19, obteniendo un corte distinto por modelo. Ningún
punto se calibra para producto; el de 4 FA se obtiene de las mismas
consultas y es una comparación descriptiva. En empates de corte se
abstiene el bloque completo. Los cortes de coseno a 4 FA fueron
0,496798, 0,491768 y 0,478437; los de margen al 75 % fueron
0,033358, 0,099482 y 0,107945, respectivamente (redondeados).

| Extractor y media por clase | Primera correcta / 147 | Aciertos a 75 % por margen | Errores de clase / FA a 75 % | Aciertos a 4 FA | Error de clase / abstenciones conocidas a 4 FA |
|---|---:|---:|---:|---:|---:|
| MobileNet, encuadre completo | 104 | 90 | 26 / 8 | 84 | 16 / 47 |
| DINOv2, centro oficial | 118 | 108 | 7 / 9 | 95 | 6 / 46 |
| DINOv2, encuadre completo | 126 | 110 | 7 / 7 | 112 | 6 / 29 |

En las 55 consultas de clases nuevas, el punto histórico de MobileNet
dio 17 aciertos; al igualar el presupuesto descriptivo de 4 FA en este
estudio, **21 → 29 → 35**. El promedio de exactitud de primera candidata,
dando el mismo peso a cada grupo con alguna conocida (119 grupos), fue
**74,7 % → 79,9 % → 85,8 %**. A igual presupuesto de 4 FA **ordenando por
margen en lugar de coseno**, la fila oficial de DINOv2 baja a 70 aciertos
frente a 83 de MobileNet: la elección de regla de rechazo importa.

| Procedencia | Conocidas / desconocidas | Primera correcta: MobileNet → DINOv2 oficial → DINOv2 completo | Aciertos a 4 FA globales |
|---|---:|---:|---:|
| ABO/Commons anteriores | 110 / 3 | 85 → 90 → 97 | 75 → 80 → 93 |
| YCB | 19 / 12 | 8 → 16 → 17 | 4 → 7 → 10 |
| KITchen | 4 / 4 | 2 → 1 → 1 | 1 → 0 → 1 |
| Nuevas escenas de fase 5 | 14 / 0 | 9 → 11 → 11 | 4 → 8 → 8 |

YCB y KITchen constituyen un grupo de montaje cada uno. Como control
adicional se congeló, para cada procedencia, un umbral de coseno
calculado solo con los desconocidos de las otras tres, permitiendo hasta
`floor(n/5)` falsas aceptaciones en ellas. Al trasladarlo a la procedencia
omitida y sumar las cuatro evaluaciones, se obtuvieron 85, 94 y 111
aciertos de 147 y 11, 4 y 5 falsas aceptaciones de 19, respectivamente.
Los presupuestos de origen no garantizan la tasa en procedencias nuevas.

**Casos confundibles.** Con el mismo encuadre, taza/vaso/cuenco/plato
pasan de **11/20 a 15/20** primeras candidatas correctas; plato pasa de
2/5 a 5/5. Llaves pasa de 0/5 a 4/5 y caja de 3/7 a 6/7. El margen
mediano clase correcta menos rival sube para taza (−0,106 a +0,182),
plato (−0,018 a +0,158) y llaves (−0,151 a +0,199); en libro sigue siendo
negativo y en cuaderno empeora. Son márgenes descriptivos dentro de
cada espacio, no probabilidades. Reducir las consultas hasta 48 px de
lado corto antes del extractor, con el apoyo intacto, redujo las
primeras correctas de 104 a 100 en MobileNet y de 118 a 117 en DINOv2
oficial; a 4 FA por coseno, de 84 a 79 y de 95 a 84. La resolución afecta
al rechazo; no reproduce el fondo, la oclusión o el movimiento de KITchen.

## Regla de aprendizaje

Con los mismos embeddings, se contrastaron la suma normalizada
(`ObjectPrototypes`), dos centros esféricos deterministas si hay al
menos tres ejemplos y el máximo de coseno por clase (vecino más próximo).
Los dos centros arrancan con el par de apoyo menos similar, con cinco
asignaciones/actualizaciones, sin etiquetas de consulta. Cada celda
indica **primera correcta / aciertos a 4 FA / errores de clase a 4 FA**
sobre 147 conocidas:

| Modelo | Media | Dos centros | Vecino |
|---|---:|---:|---:|
| MobileNet | 104 / 84 / 16 | 100 / 83 / 23 | 97 / 82 / 32 |
| DINOv2 oficial | 118 / 95 / 6 | 117 / 101 / 8 | 119 / 100 / 9 |
| DINOv2 encuadre completo | 126 / 112 / 6 | 125 / 110 / 10 | 123 / 114 / 17 |

Con DINOv2 completo, el vecino consigue dos aciertos extra a ese punto,
con once confusiones aceptadas adicionales. No hay un beneficio estable
de sustituir la media: conservarla y revisar modos solo en clases con
soporte suficiente. El contraste con preprocesado idéntico muestra un
efecto del extractor; el contraste dentro de DINOv2 muestra otro del
encuadre. Los grupos escasos y la transferencia pendiente de KITchen
impiden atribuir todo el déficit al extractor.

## Recursos en CPU

Apple M3, tres procesos nuevos por perfil, 370 extracciones medidas por
proceso tras un calentamiento, una solicitud de hilo para OpenCV,
OpenCL desactivado y un hilo de Torch. Las latencias incluyen
preprocesado y forward, excluyen decode/lectura. RSS es el pico de toda
la vida del proceso, incluidas las dependencias, la verificación y carga
del checkpoint. Mediana de tres pasadas (rango mínimo–máximo):

| Perfil | P50 de extracción (ms) | P95 (ms) | CPU para 370 (s) | RSS pico (MiB) |
|---|---:|---:|---:|---:|
| MobileNet | 5,26 (5,14–5,26) | 5,66 (5,54–5,73) | 1,93 (1,90–1,94) | 313,9 (309,5–314,5) |
| DINOv2 oficial | 28,83 (28,81–29,43) | 65,59 (65,53–66,21) | 12,85 (12,85–13,02) | 673,5 (636,9–703,3) |
| DINOv2 completo | 28,17 (28,16–28,27) | 31,47 (31,19–31,57) | 10,59 (10,57–10,66) | 661,6 (624,3–670,6) |

Las predicciones, cosenos y decisiones se reprodujeron exactamente en
las tres repeticiones de cada perfil. La mediana de carga fría del
extractor, que incluye imports diferidos, fue 16 ms, 2,35 s y 2,26 s
respectivamente. No se midieron energía, un presupuesto en el host del
producto ni latencia de alertas. El candidato no tiene aún un perfil de
despliegue acreditado.

## Expansión selectiva

Se descargaron 113 candidatas de Commons en dos pasadas acotadas (sin
adquisición de catálogo). Se cotejaron los bytes y la procedencia por
archivo; dos candidatos con discrepancia entre las dimensiones declaradas
y las decodificadas no se admitieron. La revisión visual conservó 57
candidatas, de las cuales ocho tenían vínculos con grupos previos y se
excluyeron antes de escoger ejemplos. Quedaron **49 imágenes de 49
instancias o familias conservadoras, en 48 grupos**, de 49 autores
declarados; **38 con contexto visible**, 45 CC BY-SA 4.0 y cuatro CC BY
4.0. Son datos de desarrollo revisados por una IA. Fuente, revisión,
atribución, licencia, huellas y recortes se conservan en el expediente
privado. Las fotos descargadas suman **49.518.343 B**; fotos, metadatos,
checkpoint y descargas de entorno quedaron por debajo de 2 GiB, sin gastos.

Se añadieron 12 ejemplos de grupos nuevos a las mismas 29 clases: tres
tazas, dos latas, dos libros, dos grupos de llaves, un plato, un
teléfono y un portátil. El brazo ampliado añade otras ocho clases con
al menos dos grupos de apoyo y uno de consulta: **cepillo de dientes,
cubo, destornillador, espátula, grapadora, pluma, rollo de cinta y
tarro**. El resultado es un catálogo **de laboratorio en memoria** de
37 clases, con 236 ejemplos; no se promocionó al catálogo persistente.
Regla, linterna, bandeja y pinzas quedaron en el corpus sin incorporar
al catálogo por falta de suficientes grupos disjuntos. El objetivo
orientativo de 40–50 queda pendiente de ese soporte y de más escenas
revisadas.

Con el refuerzo de 216 ejemplos y las mismas 166 consultas, MobileNet
mantuvo **104/147** primeras correctas y **84/147** aciertos a 4 FA.
DINOv2 completo pasó de **126 a 128** primeras correctas y de **112 a
111** aciertos a 4 FA. En las 30 consultas de las clases que recibieron
ejemplos, la primera correcta cambió de 11 a 12 con MobileNet y de 22
a 24 con DINOv2. Añadir ejemplos ayudó a algunas primeras candidatas,
pero no reprodujo el salto al cambiar de extractor.

Con las 37 clases se añaden ocho consultas de grupos separados, una por
clase nueva. En esas ocho, MobileNet obtuvo **1/8** primeras correctas y
**1/8** aciertos a 4 FA globales; DINOv2 completo obtuvo **7/8** primeras
correctas y **4/8** aciertos. Sobre las 147 conocidas anteriores,
las primeras correctas fueron 103 y 127, y a 4 FA se aceptaron
correctamente 84 y 110 respectivamente. Una consulta por clase permite
comprobar el flujo de aprendizaje, pero no estimar una tasa fiable de
generalización de esas categorías.
