# Fase 9 · Reconocimiento offline de una escena

## Probar la herramienta

Usar desde la raíz el entorno DINOv2 de [fase 6](EXPERIMENTO_RECONOCIMIENTO_006.md)
y un [catálogo local DINOv2](EXPERIMENTO_RECONOCIMIENTO_008.md). Trabajar
con imágenes autorizadas de objetos inanimados y mantener todos los
archivos de entrada y salida fuera de Git. Usar **la misma imagen** que
generó el [export de predicciones](IMAGE_CORPUS_INFERENCE.md), con la misma
orientación y sin previsualizaciones dibujadas. El comando registra las
huellas de ambos insumos; no puede comprobar por sí solo que correspondan.
Por ejemplo, tras exportar una imagen preparada en la sesión `scene`:

```bash
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
umask 077
python -m tools.dino_scene_lab \
  --image "$IMAGE" --predictions "$PREDICTIONS" --session scene --frame 0 \
  --catalog "$CATALOG" --weights "$DINO" \
  --min-similarity 0.49145429360033016 --min-margin 0.15954938658274787 \
  --annotated "$OUT/scene-annotated.png" > "$OUT/scene-result.json"
```

`$OUT` es un directorio privado existente. Escoger un nombre PNG nuevo;
omitir `--annotated` para obtener solo JSON. Para una única foto nueva sin
corpus preparado, este ejemplo genera el export desde el directorio raíz
en **otro proceso**, usando los pesos locales aprobados de YOLOX-S:

```bash
python - "$IMAGE" "$YOLOX" "$PREDICTIONS" <<'PY'
import sys
from pathlib import Path
from sanvic.detection import DetectionSettings, YoloXDetector
from sanvic.object_dataset import PredictionWriter, new_output
from sanvic.object_evaluation import Box, ObjectBox, ObjectPrediction
from sanvic.predict_image_corpus import _objects
from tools.recognition_lab import _decode_image, _read_local, _set_opencv

image, weights, output = map(Path, sys.argv[1:])
_set_opencv()
settings = DetectionSettings()
frame = _decode_image(_read_local(image, 16 * 1024 * 1024))
detector = YoloXDetector(weights, settings)
rows = _objects(detector, frame, settings)
with new_output(output) as handle:
    writer = PredictionWriter(handle, "scene", {"model": "yolox-s"}, score_floor=settings.score_threshold)
    writer.write(0, tuple(ObjectPrediction(
        ObjectBox(row["class_id"], Box(*row["box"])), row["score"],
    ) for row in rows))
    writer.finish()
PY
```

En cada caja el JSON conserva índice (desde cero), sesión/fotograma en
la cabecera, etiqueta y score originales, caja normalizada y recorte
en píxeles. La leyenda PNG usa el mismo índice desde uno. El recorte
redondea hacia fuera, conserva proporción y recorre el `letterbox224-v1`
del catálogo. El resultado distingue `accepted`, `ambiguous` (empate o
margen insuficiente), `unknown` (coseno insuficiente o falta de
prototipo), `invalid_crop` (lado menor de 16 px o sin detalle utilizable),
`skipped` (clase detector `person`) y `error` técnico por caja. Un error
por caja deja el informe disponible y devuelve 1. Un export malformado,
un frame ausente o un fallo de entrada dan código 2; una fila vacía
explícita produce cero propuestas. Se admiten JPG/PNG de confianza
(16 MiB de entrada, límites de dimensiones después de decodificar), y
exports completos de hasta 16 MiB y 50 cajas por fila. No se diagnostican
entradas hostiles. El coseno no es una probabilidad.

## Diagnóstico y catálogo candidato

En las mismas 234 consultas históricas de desarrollo (191 conocidas,
43 desconocidas), por coseno, el refuerzo de las mismas 53 clases dio
121→124 aciertos y 7→8 falsas aceptaciones. Añadir 11 categorías dejó
124 aciertos y subió a 11 falsas aceptaciones: `envase_carton` adelantó
a cuatro cajas, con un error aceptado; captó dos desconocidos
históricos, uno era un cartón de leche bajo una referencia antigua y
otro una caja de galletas. Hubo nuevas aceptaciones falsas también con
`bolsa_papel` y `vaso`. Vaso, cuenco y taza compiten en vistas cenitales;
el soporte original de vasos estaba dominado por transparentes aislados.
Entre las 64 clases, 18 tienen solo dos ejemplos, incluidas `alicates`,
`destornillador`, `nivel` y `multimetro`. En las 255 consultas del
ampliado, las primeras candidatas incluyen libro→cuaderno (2),
cuenco→plato, botella→vaso, alicates→tijeras y destornillador→linterna.
Con ambos cortes se aceptó una de cuatro consultas de teléfono y dos de
tres de calculadora, sin confusión directa entre ellas. `funda` no forma
parte del catálogo: no hay conclusión pareada con cartera. KITchen
aporta un solo grupo correlacionado.

Se reconstruyó un candidato separado de **64 categorías / 348 ejemplos**:
se retiraron ocho vasos de estudio redundantes y una vista frontal de
envase de cartón; se conservaron las vistas de forma y materiales
diversos. Se reprodujeron exactamente las 255 filas históricas en el
original, y las 255 predicciones del candidato concordaron con su
catálogo reabierto. Ambos cortes se mantuvieron fijos. Evaluación de
desarrollo (255 consultas, 208 conocidas / 47 desconocidas, 189 grupos):

| Variante | Primeras correctas | Solo coseno: acierto / error / falsa aceptación | Ambos cortes: acierto / error / falsa aceptación |
|---|---:|---:|---:|
| 64 / 357 original | 166 | 133 / 9 / 11 | 103 / 3 / 6 |
| 64 / 348 reconstruido | 168 | 133 / 6 / 9 | 104 / 1 / 4 |
| 64 / 357, lado corto reducido a 32 px y reescalado | 147 | 90 / 8 / 9 | 80 / 4 / 8 |
| 64 / 357, desenfoque gaussiano simulado | 136 | 84 / 8 / 7 | 71 / 4 / 6 |

El candidato pierde el acierto por coseno de la única consulta nueva
de `envase_carton`. Mejora la selectividad global en datos ya usados
para el diagnóstico; se preservan ambas referencias originales y el
test reservado. Los dos últimos controles degradaron cada consulta por
separado con soporte idéntico: reducción por área y restitución lineal;
gaussiano con sigma `max(1, lado_corto/45)`. La caída mide sensibilidad,
no una solución ni un umbral de calidad. Fase 8 ya midió pérdida de
36→34 aciertos sobre 73 recortes tras truncar artificialmente el 25 %
derecho. El encuadre y el fondo de los catálogos comerciales y las
escenas cambian junto con escala, material y punto de vista; ninguna
de esas comparaciones mide oclusión o desenfoque natural por separado.
Se reutilizaron referencias, recortes y resultados históricos; no se
descargaron fotos ni se añadieron instancias nuevas.

## Comparación espacial y coste

YOLOX-S produjo 2 y 8 propuestas sobre dos imágenes de desarrollo
KITchen previamente revisadas (un grupo). Emparejamiento uno a uno
por IoU ≥ 0,5 sobre el subconjunto de **20 referencias revisadas**:
15 sin caja coincidente, 5 localizadas y 5 propuestas fuera del
subconjunto, sin adjudicar. Entre las localizadas: dos `cup` correctas
a granularidad COCO, un `bowl` sobre un vaso, y dos casos sin mapeo
comparable. Ambos catálogos se abstuvieron en las cinco: cuatro
conocidas y un distractor. No hubo mejoras de clase, sustituciones
incorrectas ni falsas aceptaciones entre las cinco adjudicadas. Se
repitió `recognition_diagnosis` de SEM-01 para las referencias únicas
de taza y cuenco de la primera imagen: sin solapamiento. Las cajas
provienen del detector; las referencias se usaron después. No todas
las categorías DINOv2 tienen propuestas espaciales utilizables.

En un montaje demostrativo local de seis consultas históricas
seleccionadas, YOLOX-S propuso tres cajas: botella, taza y tijeras. El
catálogo reconstruido aceptó las tres categorías. Teléfono, libro y
mochila no recibieron una caja. El montaje verifica el recorrido y
su representación visual; no estima rendimiento en escenas reales.

Apple M3/macOS ARM64, DINOv2 CPU, tres procesos nuevos para cada
imagen y catálogo (12 en total; PNG en la primera repetición de cada
combinación). Filas semánticas exactas entre repeticiones. En el
catálogo de 64, medianas por escena: carga de DINOv2 (incluye imports)
2,16–2,29 s; extracción inicial 46,75–52,58 ms y posteriores 29,78–31,62 ms;
clasificación por caja 0,12–0,18 ms; reconocimiento de 2/8 propuestas
83/261 ms; pared total del proceso medida dentro de la CLI 2,45–2,47 s;
medianas de RSS pico 498–536 MiB (máximo observado de las 12 pasadas:
540 MiB). El tiempo total incluye leer el export,
decodificar y abrir el catálogo, y PNG cuando se solicitó. No incluye
el proceso detector ni acredita el presupuesto físico.

## Próximo paso experimental

Conservar separados el export espacial y la semántica. Priorizar
unos pocos grupos autorizados de desarrollo con botellas/latas, vasos
opacos y cajas/envases en contexto; revisar también negativos
difíciles y objetos no localizados antes de evaluar. Para vídeo, la
extensión a acordar es un replay offline de fotogramas explícitos y
exports ya disponibles: unir por sesión y fotograma (PTS conservado,
sin estimarlo a partir de la etiqueta), separar ausencias y errores,
medir extracción y cierre y abstenerse en recortes insuficientes.
Queda fuera de esta CLI; sin inferencia temporal, identidad física
ni alertas. Cualquier acoplamiento al productor requerirá la decisión
y el cotejo separados de `DEC-M-SEMANTIC-RECROP r1`.
